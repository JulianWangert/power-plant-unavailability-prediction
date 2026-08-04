"""Batch-wide class-support preflight for the configured model matrix."""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from model.artifact_contract import (
    contract_digest,
    input_file_signature,
)
from model.data_io.contracts import (
    DEFAULT_PARQUET_CHUNK_ROWS,
    INFORMATION_SET_CHOICES,
    RESOURCE_GROUP_ID_COLUMN,
    TARGET_COLUMNS,
    is_start_target_column,
    validate_information_set,
)
from model.data_io.parquet_io import (
    iter_parquet_frame_batches,
    parquet_schema_columns,
    resolve_project_path,
    validate_parquet_input_for_profile,
)
from model.data_io.preprocessing import coerce_target
from model.data_io.streaming.contracts import (
    MODEL_OPTUNA_VALIDATION_FRACTION,
    MODEL_INTERNAL_VALIDATION_RESOURCE_RANDOM_STATE,
    SPLIT_STRATEGY_CHOICES,
    SPLIT_STRATEGY_TIME,
    StreamingSplitPlan,
    serialize_streaming_split_plan,
)
from model.data_io.streaming.runtime import (
    infer_model_streaming_split_plan,
    insufficient_partition_class_counts,
    load_resource_class_counts,
    load_resource_group_mapping,
    partition_resources_by_group_with_class_coverage,
    resource_groups_for_resources,
    summarize_resource_partition_class_counts,
)
from model.evaluation.binary_decision import (
    DEFAULT_PROBABILITY_CALIBRATION_MIN_NEGATIVE_ROWS,
    DEFAULT_PROBABILITY_CALIBRATION_MIN_POSITIVE_ROWS,
)
from model.model_matrix_contract import MIN_PAIRED_CLUSTER_COUNT


OUTER_PARTITIONS = ("train", "calibration", "threshold", "test")
EARLY_STOPPING_PARTITIONS = (
    "early_stopping_train",
    "early_stopping_validation",
)
PREFLIGHT_SCOPES = ("outer", "early_stopping")


@dataclass(frozen=True)
class ModelPreflightRequest:
    """One profile/target/split combination that must pass before training."""

    profile: str
    input_parquet: str | Path
    split_strategy: str
    target_column: str
    check_early_stopping: bool = False
    information_set: str | None = None


class ModelPreflightError(RuntimeError):
    """Raised after the complete matrix has been counted and found invalid."""

    def __init__(self, report: Mapping[str, object]) -> None:
        self.report = dict(report)
        failures = self.report.get("failures")
        failure_count = len(failures) if isinstance(failures, list) else 0
        super().__init__(
            f"Model matrix preflight failed with {failure_count} problem(s)."
        )


def _normalize_requests(
    requests: Iterable[ModelPreflightRequest],
) -> tuple[ModelPreflightRequest, ...]:
    merged: dict[tuple[str, str, str, str, str], ModelPreflightRequest] = {}
    for request in requests:
        profile = request.profile.strip()
        if not profile:
            raise ValueError("Preflight profile names must not be blank.")
        if request.split_strategy not in SPLIT_STRATEGY_CHOICES:
            valid_values = ", ".join(SPLIT_STRATEGY_CHOICES)
            raise ValueError(
                f"Unsupported split strategy '{request.split_strategy}'. "
                f"Expected one of: {valid_values}."
            )
        if request.target_column not in TARGET_COLUMNS:
            raise ValueError(
                f"Unsupported preflight target '{request.target_column}'."
            )
        information_set = (
            None
            if request.information_set is None
            else validate_information_set(request.information_set)
        )
        input_path = resolve_project_path(request.input_parquet).resolve()
        normalized = replace(
            request,
            profile=profile,
            input_parquet=input_path,
            information_set=information_set,
        )
        key = (
            profile,
            "" if information_set is None else information_set,
            str(input_path),
            request.split_strategy,
            request.target_column,
        )
        previous = merged.get(key)
        if previous is not None and previous.check_early_stopping:
            continue
        merged[key] = replace(
            normalized,
            check_early_stopping=(
                normalized.check_early_stopping
                or (previous is not None and previous.check_early_stopping)
            ),
        )
    if not merged:
        raise ValueError("The model matrix preflight requires at least one request.")
    return tuple(
        merged[key]
        for key in sorted(merged)
    )


def _plan_identity(
    request: ModelPreflightRequest,
) -> tuple[str, str, str]:
    return (
        str(request.input_parquet),
        request.split_strategy,
        request.target_column,
    )


def _profile_validation_identity(
    request: ModelPreflightRequest,
) -> tuple[str, str | None, str]:
    return (
        str(request.input_parquet),
        request.information_set,
        request.profile,
    )


def _time_partition_masks(
    timestamps: pd.Series,
    *,
    split_plan: StreamingSplitPlan,
    include_early_stopping: bool,
) -> dict[str, np.ndarray]:
    calibration_start = split_plan.calibration_start_timestamp
    threshold_start = split_plan.threshold_start_timestamp
    test_start = split_plan.test_start_timestamp
    if calibration_start is None or threshold_start is None or test_start is None:
        raise RuntimeError("Chronological preflight split boundaries are incomplete.")
    purge_delta = pd.Timedelta(hours=split_plan.purge_hours)
    masks = {
        "train": np.asarray(
            timestamps < calibration_start - purge_delta,
            dtype=bool,
        ),
        "calibration": np.asarray(
            (timestamps >= calibration_start)
            & (timestamps < threshold_start - purge_delta),
            dtype=bool,
        ),
        "threshold": np.asarray(
            (timestamps >= threshold_start)
            & (timestamps < test_start - purge_delta),
            dtype=bool,
        ),
        "test": np.asarray(timestamps >= test_start, dtype=bool),
    }
    if include_early_stopping:
        validation_start = split_plan.validation_start_timestamp
        if validation_start is None:
            raise RuntimeError(
                "Chronological preflight has no early-stopping validation boundary."
            )
        masks.update(
            {
                "early_stopping_train": np.asarray(
                    timestamps < validation_start - purge_delta,
                    dtype=bool,
                ),
                "early_stopping_validation": np.asarray(
                    (timestamps >= validation_start)
                    & (timestamps < calibration_start - purge_delta),
                    dtype=bool,
                ),
            }
        )
    return masks


def count_time_partition_class_counts(
    *,
    input_parquet: str | Path,
    split_plans: Mapping[str, StreamingSplitPlan],
    early_stopping_targets: frozenset[str] = frozenset(),
    limit: int | None = None,
    chunk_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
) -> dict[str, dict[str, dict[str, int]]]:
    """Count all requested time-split targets in one narrow Parquet pass."""

    if not split_plans:
        return {}
    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be greater than 0.")
    if limit is not None and limit <= 0:
        raise ValueError("limit must be a positive integer.")
    input_path = resolve_project_path(input_parquet)
    if not input_path.is_file():
        raise FileNotFoundError(
            f"Parquet training data not found: {input_path.resolve()}."
        )
    target_columns = tuple(sorted(split_plans))
    header_columns = set(parquet_schema_columns(input_path))
    required_columns = {"timestamp", "resource_eic", *target_columns}
    resource_group_source = (
        RESOURCE_GROUP_ID_COLUMN
        if RESOURCE_GROUP_ID_COLUMN in header_columns
        else "resource_eic"
    )
    required_columns.add(resource_group_source)
    if any(is_start_target_column(target) for target in target_columns):
        required_columns.add("unplanned_outage")
    missing_columns = sorted(required_columns.difference(header_columns))
    if missing_columns:
        raise RuntimeError(
            f"Parquet data is missing preflight columns: {missing_columns}."
        )

    partition_names = {
        target_column: (
            (*OUTER_PARTITIONS, *EARLY_STOPPING_PARTITIONS)
            if target_column in early_stopping_targets
            else OUTER_PARTITIONS
        )
        for target_column in target_columns
    }
    raw_counts = {
        target_column: {
            partition_name: np.zeros(2, dtype=np.int64)
            for partition_name in partition_names[target_column]
        }
        for target_column in target_columns
    }
    loaded_rows = {target_column: 0 for target_column in target_columns}
    test_resource_groups = {
        target_column: set() for target_column in target_columns
    }
    resource_group_by_resource: dict[str, str] = {}

    for raw_chunk in iter_parquet_frame_batches(
        input_path,
        columns=sorted(required_columns),
        batch_rows=chunk_rows,
    ):
        try:
            timestamps = pd.to_datetime(
                raw_chunk["timestamp"],
                utc=True,
                errors="raise",
            )
        except (TypeError, ValueError) as exc:
            raise RuntimeError(
                "Model preflight encountered an invalid timestamp."
            ) from exc
        chunk_resources = raw_chunk["resource_eic"].astype("string")
        chunk_resource_groups = raw_chunk[resource_group_source].astype(
            "string"
        )
        if bool(chunk_resources.isna().any()) or bool(
            chunk_resources.str.strip().eq("").any()
        ):
            raise RuntimeError(
                "Model preflight encountered missing or blank resource_eic "
                "values."
            )
        if bool(chunk_resource_groups.isna().any()) or bool(
            chunk_resource_groups.str.strip().eq("").any()
        ):
            raise RuntimeError(
                "Model preflight encountered missing or blank "
                f"{resource_group_source} values."
            )
        resource_group_pairs = pd.DataFrame(
            {
                "resource_eic": chunk_resources.astype(str).to_numpy(),
                RESOURCE_GROUP_ID_COLUMN: (
                    chunk_resource_groups.astype(str).to_numpy()
                ),
            }
        ).drop_duplicates()
        for resource_eic, resource_group_id in (
            resource_group_pairs.itertuples(index=False, name=None)
        ):
            previous_group = resource_group_by_resource.get(resource_eic)
            if (
                previous_group is not None
                and previous_group != resource_group_id
            ):
                raise RuntimeError(
                    f"Resource '{resource_eic}' maps to multiple "
                    f"{RESOURCE_GROUP_ID_COLUMN} values: "
                    f"'{previous_group}' and '{resource_group_id}'."
                )
            resource_group_by_resource[resource_eic] = resource_group_id
        anchor_state: np.ndarray | None = None
        if "unplanned_outage" in required_columns:
            anchor_state = coerce_target(
                raw_chunk,
                target_column="unplanned_outage",
            ).astype(np.int8, copy=False)

        for target_column in target_columns:
            if limit is not None and loaded_rows[target_column] >= limit:
                continue
            eligibility_mask = raw_chunk[target_column].notna().to_numpy(
                dtype=bool,
                copy=True,
            )
            if is_start_target_column(target_column):
                if anchor_state is None:
                    raise RuntimeError(
                        "Start-target preflight is missing the anchor state."
                    )
                eligibility_mask &= anchor_state == 0
            selected_indexes = np.flatnonzero(eligibility_mask)
            if limit is not None:
                remaining_rows = limit - loaded_rows[target_column]
                selected_indexes = selected_indexes[:remaining_rows]
            if selected_indexes.size == 0:
                continue
            selected_resource_groups = chunk_resource_groups.iloc[
                selected_indexes
            ]
            selected_frame = raw_chunk.iloc[selected_indexes][[target_column]]
            target = coerce_target(
                selected_frame,
                target_column=target_column,
            ).astype(np.int8, copy=False)
            selected_timestamps = timestamps.iloc[selected_indexes]
            masks = _time_partition_masks(
                selected_timestamps,
                split_plan=split_plans[target_column],
                include_early_stopping=(
                    target_column in early_stopping_targets
                ),
            )
            for partition_name, mask in masks.items():
                selected_target = target[mask]
                if selected_target.size:
                    raw_counts[target_column][partition_name] += np.bincount(
                        selected_target,
                        minlength=2,
                    )[:2]
                if partition_name == "test" and bool(np.any(mask)):
                    selected_groups = selected_resource_groups.iloc[
                        np.flatnonzero(mask)
                    ]
                    test_resource_groups[target_column].update(
                        str(value) for value in selected_groups
                    )
            loaded_rows[target_column] += int(selected_indexes.size)

        if limit is not None and all(
            rows >= limit for rows in loaded_rows.values()
        ):
            break

    return {
        target_column: {
            partition_name: {
                "rows": int(counts.sum()),
                "negatives": int(counts[0]),
                "positives": int(counts[1]),
                **(
                    {
                        "cluster_count": len(
                            test_resource_groups[target_column]
                        )
                    }
                    if partition_name == "test"
                    else {}
                ),
            }
            for partition_name, counts in target_counts.items()
        }
        for target_column, target_counts in raw_counts.items()
    }


def _count_resource_partition_class_counts(
    *,
    input_parquet: str | Path,
    target_column: str,
    split_plan: StreamingSplitPlan,
    include_early_stopping: bool,
    early_stopping_validation_fraction: float,
    limit: int | None,
    chunk_rows: int,
) -> dict[str, dict[str, int]]:
    resource_class_counts = load_resource_class_counts(
        input_parquet=input_parquet,
        target_column=target_column,
        limit=limit,
        chunk_rows=chunk_rows,
    )
    resource_group_by_resource = load_resource_group_mapping(
        input_parquet=input_parquet,
        target_column=target_column,
        limit=limit,
        chunk_rows=chunk_rows,
    )
    partitions = {
        "train": split_plan.train_resources,
        "calibration": split_plan.calibration_resources,
        "threshold": split_plan.threshold_resources,
        "test": split_plan.test_split.test_resources,
    }
    counts = summarize_resource_partition_class_counts(
        partitions,
        resource_class_counts=resource_class_counts,
    )
    counts["test"]["cluster_count"] = len(
        resource_groups_for_resources(
            split_plan.test_split.test_resources,
            resource_group_by_resource=resource_group_by_resource,
        )
    )
    if not include_early_stopping:
        return counts

    train_resource_groups = resource_groups_for_resources(
        split_plan.train_resources,
        resource_group_by_resource=resource_group_by_resource,
    )
    if len(train_resource_groups) < 2:
        raise RuntimeError(
            "Resource early-stopping preflight requires at least two training "
            "resource groups."
        )
    validation_count = min(
        len(train_resource_groups) - 1,
        max(
            1,
            int(
                round(
                    len(train_resource_groups)
                    * early_stopping_validation_fraction
                )
            ),
        ),
    )
    _, _, inner_counts, _, _ = partition_resources_by_group_with_class_coverage(
        split_plan.train_resources,
        group_partition_counts={
            "validation": validation_count,
            "train": len(train_resource_groups) - validation_count,
        },
        resource_class_counts=resource_class_counts,
        resource_group_by_resource=resource_group_by_resource,
        target_column=target_column,
        random_state=MODEL_INTERNAL_VALIDATION_RESOURCE_RANDOM_STATE,
        require_class_coverage=False,
    )
    counts.update(
        {
            "early_stopping_train": inner_counts["train"],
            "early_stopping_validation": inner_counts["validation"],
        }
    )
    return counts


def _write_report(path_value: str | Path, report: Mapping[str, object]) -> Path:
    report_path = resolve_project_path(path_value)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = report_path.with_suffix(f"{report_path.suffix}.tmp")
    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(dict(report), file, indent=2, sort_keys=True)
        file.write("\n")
    temporary_path.replace(report_path)
    return report_path


def preflight_model_matrix(
    requests: Iterable[ModelPreflightRequest],
    *,
    limit: int | None = None,
    chunk_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
    early_stopping_validation_fraction: float = MODEL_OPTUNA_VALIDATION_FRACTION,
    report_json: str | Path | None = None,
) -> dict[str, object]:
    """Count the complete configured matrix and fail once with all deficiencies."""

    normalized_requests = _normalize_requests(requests)
    if limit is not None and limit <= 0:
        raise ValueError("limit must be a positive integer.")
    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be greater than 0.")
    if not 0.0 < early_stopping_validation_fraction < 1.0:
        raise ValueError(
            "early_stopping_validation_fraction must be between 0 and 1."
        )
    profile_validation_results: dict[
        tuple[str, str | None, str],
        Exception | None,
    ] = {}
    for request in normalized_requests:
        validation_identity = _profile_validation_identity(request)
        if validation_identity in profile_validation_results:
            continue
        try:
            validate_parquet_input_for_profile(
                request.input_parquet,
                information_set=request.information_set,
                model_type=request.profile,
            )
        except Exception as exc:  # report every invalid profile with the matrix
            profile_validation_results[validation_identity] = exc
        else:
            profile_validation_results[validation_identity] = None
    valid_requests = tuple(
        request
        for request in normalized_requests
        if profile_validation_results[_profile_validation_identity(request)] is None
    )
    input_paths = sorted({Path(request.input_parquet) for request in normalized_requests})
    initial_input_signatures = {
        str(path): input_file_signature(path)
        for path in input_paths
        if path.is_file()
    }

    plan_results: dict[
        tuple[str, str, str],
        StreamingSplitPlan | Exception,
    ] = {}
    resource_early_stopping_identities = {
        _plan_identity(request)
        for request in valid_requests
        if request.split_strategy != SPLIT_STRATEGY_TIME
        and request.check_early_stopping
    }
    for request in valid_requests:
        identity = _plan_identity(request)
        if identity in plan_results:
            continue
        try:
            plan_results[identity] = infer_model_streaming_split_plan(
                input_parquet=request.input_parquet,
                target_column=request.target_column,
                limit=limit,
                chunk_rows=chunk_rows,
                split_strategy=request.split_strategy,
                internal_validation_fraction=early_stopping_validation_fraction,
                validate_class_coverage=False,
            )
        except Exception as exc:  # report all matrix planning failures together
            plan_results[identity] = exc

    count_results: dict[
        tuple[str, str, str],
        dict[str, dict[str, int]] | Exception,
    ] = {}
    time_requests_by_path: dict[Path, list[ModelPreflightRequest]] = {}
    for request in valid_requests:
        identity = _plan_identity(request)
        if isinstance(plan_results[identity], Exception):
            continue
        if request.split_strategy == SPLIT_STRATEGY_TIME:
            time_requests_by_path.setdefault(Path(request.input_parquet), []).append(request)

    for input_path, path_requests in time_requests_by_path.items():
        split_plans: dict[str, StreamingSplitPlan] = {}
        early_stopping_targets: set[str] = set()
        for request in path_requests:
            plan = plan_results[_plan_identity(request)]
            if not isinstance(plan, StreamingSplitPlan):
                raise RuntimeError(
                    "Model preflight did not produce a streaming split plan for "
                    f"{request.target_column}."
                )
            split_plans[request.target_column] = plan
            if request.check_early_stopping:
                early_stopping_targets.add(request.target_column)
        try:
            path_counts = count_time_partition_class_counts(
                input_parquet=input_path,
                split_plans=split_plans,
                early_stopping_targets=frozenset(early_stopping_targets),
                limit=limit,
                chunk_rows=chunk_rows,
            )
        except Exception as exc:  # one malformed source invalidates all its requests
            for request in path_requests:
                count_results[_plan_identity(request)] = exc
            continue
        for request in path_requests:
            count_results[_plan_identity(request)] = path_counts[
                request.target_column
            ]

    for request in valid_requests:
        identity = _plan_identity(request)
        plan = plan_results[identity]
        if isinstance(plan, Exception) or identity in count_results:
            continue
        try:
            count_results[identity] = _count_resource_partition_class_counts(
                input_parquet=request.input_parquet,
                target_column=request.target_column,
                split_plan=plan,
                include_early_stopping=(
                    identity in resource_early_stopping_identities
                ),
                early_stopping_validation_fraction=(
                    early_stopping_validation_fraction
                ),
                limit=limit,
                chunk_rows=chunk_rows,
            )
        except Exception as exc:
            count_results[identity] = exc

    checks: list[dict[str, object]] = []
    failures: list[dict[str, object]] = []
    for request in normalized_requests:
        request_context = {
            "profile": request.profile,
            "information_set": request.information_set,
            "input_parquet": str(request.input_parquet),
            "split_strategy": request.split_strategy,
            "target_column": request.target_column,
        }
        profile_validation = profile_validation_results[
            _profile_validation_identity(request)
        ]
        if profile_validation is not None:
            failures.append(
                {
                    **request_context,
                    "kind": "input_profile",
                    "error": str(profile_validation),
                }
            )
            continue
        identity = _plan_identity(request)
        plan = plan_results[identity]
        if isinstance(plan, Exception):
            failures.append(
                {
                    **request_context,
                    "kind": "split_plan",
                    "error": str(plan),
                }
            )
            continue
        result = count_results.get(identity)
        if isinstance(result, Exception) or result is None:
            failures.append(
                {
                    **request_context,
                    "kind": "class_count",
                    "error": str(result),
                }
            )
            continue
        required_partitions = list(OUTER_PARTITIONS)
        if request.check_early_stopping:
            required_partitions.extend(EARLY_STOPPING_PARTITIONS)
        missing_partitions = [
            partition
            for partition in required_partitions
            if partition not in result
        ]
        if missing_partitions:
            failures.append(
                {
                    **request_context,
                    "kind": "missing_partitions",
                    "partitions": missing_partitions,
                }
            )
            continue
        selected_counts = {
            partition: result[partition]
            for partition in required_partitions
        }
        invalid = insufficient_partition_class_counts(selected_counts)
        test_cluster_count = int(selected_counts["test"]["cluster_count"])
        plan_digest = contract_digest(serialize_streaming_split_plan(plan))
        for partition in required_partitions:
            partition_counts = selected_counts[partition]
            check = {
                **request_context,
                "partition": partition,
                "rows": int(partition_counts["rows"]),
                "positives": int(partition_counts["positives"]),
                "negatives": int(partition_counts["negatives"]),
                "plan_digest": plan_digest,
            }
            if partition == "test":
                check.update(
                    {
                        "cluster_count": test_cluster_count,
                        "required_cluster_count": MIN_PAIRED_CLUSTER_COUNT,
                        "cluster_unit": RESOURCE_GROUP_ID_COLUMN,
                    }
                )
            checks.append(check)
            if partition in invalid:
                failures.append(
                    {
                        **check,
                        "kind": "insufficient_class_support",
                        "required_positive_rows": (
                            DEFAULT_PROBABILITY_CALIBRATION_MIN_POSITIVE_ROWS
                        ),
                        "required_negative_rows": (
                            DEFAULT_PROBABILITY_CALIBRATION_MIN_NEGATIVE_ROWS
                        ),
                    }
                )
            if (
                partition == "test"
                and test_cluster_count < MIN_PAIRED_CLUSTER_COUNT
            ):
                failures.append(
                    {
                        **check,
                        "kind": "insufficient_test_clusters",
                    }
                )

    for input_path_value, initial_signature in initial_input_signatures.items():
        input_path = Path(input_path_value)
        try:
            final_signature = input_file_signature(input_path)
        except (FileNotFoundError, OSError) as exc:
            failures.append(
                {
                    "kind": "input_changed",
                    "input_parquet": input_path_value,
                    "error": str(exc),
                }
            )
            continue
        if final_signature != initial_signature:
            failures.append(
                {
                    "kind": "input_changed",
                    "input_parquet": input_path_value,
                    "initial_signature": initial_signature,
                    "final_signature": final_signature,
                }
            )

    report: dict[str, object] = {
        "status": "failed" if failures else "passed",
        "contract": {
            "minimum_positive_rows": (
                DEFAULT_PROBABILITY_CALIBRATION_MIN_POSITIVE_ROWS
            ),
            "minimum_negative_rows": (
                DEFAULT_PROBABILITY_CALIBRATION_MIN_NEGATIVE_ROWS
            ),
            "minimum_is_inclusive": True,
            "partitions": [*OUTER_PARTITIONS, *EARLY_STOPPING_PARTITIONS],
            "start_target_risk_set": "unplanned_outage == 0",
            "minimum_test_clusters": MIN_PAIRED_CLUSTER_COUNT,
            "cluster_unit": RESOURCE_GROUP_ID_COLUMN,
            "cluster_fallback": "resource_eic when resource_group_id is absent",
        },
        "source_row_limit": limit,
        "request_count": len(normalized_requests),
        "inputs": initial_input_signatures,
        "checks": sorted(
            checks,
            key=lambda value: (
                str(value["profile"]),
                str(value["split_strategy"]),
                str(value["target_column"]),
                str(value["partition"]),
            ),
        ),
        "failures": sorted(
            failures,
            key=lambda value: (
                str(value.get("profile", "")),
                str(value.get("split_strategy", "")),
                str(value.get("target_column", "")),
                str(value.get("partition", "")),
                str(value.get("kind", "")),
            ),
        ),
    }
    if report_json is not None:
        report["report_path"] = str(_write_report(report_json, report).resolve())
    if failures:
        raise ModelPreflightError(report)
    return report


def _print_report(report: Mapping[str, object]) -> None:
    checks = report.get("checks")
    if isinstance(checks, list):
        for check in checks:
            if not isinstance(check, Mapping):
                continue
            print(
                "PREFLIGHT COUNT "
                f"profile={check.get('profile')} "
                f"split={check.get('split_strategy')} "
                f"target={check.get('target_column')} "
                f"partition={check.get('partition')} "
                f"positives={check.get('positives')} "
                f"negatives={check.get('negatives')}"
                + (
                    f" clusters={check.get('cluster_count')}/"
                    f"{check.get('required_cluster_count')}"
                    if check.get("partition") == "test"
                    else ""
                )
            )
    failures = report.get("failures")
    if isinstance(failures, list) and failures:
        print(
            f"Model matrix preflight failed with {len(failures)} problem(s):",
            file=sys.stderr,
        )
        for failure in failures:
            print(
                "  " + json.dumps(failure, sort_keys=True),
                file=sys.stderr,
            )
    else:
        print(
            "Model matrix preflight passed: every checked partition contains "
            f">={DEFAULT_PROBABILITY_CALIBRATION_MIN_POSITIVE_ROWS} positives "
            f"and >={DEFAULT_PROBABILITY_CALIBRATION_MIN_NEGATIVE_ROWS} negatives."
            f" Test populations also contain >={MIN_PAIRED_CLUSTER_COUNT} "
            f"{RESOURCE_GROUP_ID_COLUMN} clusters."
        )
    report_path = report.get("report_path")
    if report_path:
        print(f"Preflight JSON report: {report_path}")


def enforce_model_matrix_preflight(
    requests: Iterable[ModelPreflightRequest],
    *,
    limit: int | None,
    chunk_rows: int,
    early_stopping_validation_fraction: float = MODEL_OPTUNA_VALIDATION_FRACTION,
) -> dict[str, object]:
    """Run a direct-CLI gate and render the same diagnostics as the batch CLI."""

    try:
        report = preflight_model_matrix(
            requests,
            limit=limit,
            chunk_rows=chunk_rows,
            early_stopping_validation_fraction=(
                early_stopping_validation_fraction
            ),
        )
    except ModelPreflightError as exc:
        _print_report(exc.report)
        raise SystemExit(1) from exc
    _print_report(report)
    return report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Count binary classes for the complete configured model matrix before "
            "the first fit."
        )
    )
    parser.add_argument(
        "--information-set",
        choices=INFORMATION_SET_CHOICES,
        help=(
            "Information set expected for every matrix entry. This is required "
            "when any input belongs to an official manifested model-data batch."
        ),
    )
    parser.add_argument(
        "--matrix-entry",
        action="append",
        nargs=5,
        metavar=("PROFILE", "SPLIT", "INPUT_PARQUET", "TARGET", "SCOPE"),
        help=(
            "Repeat for every configured profile/split/target. SCOPE is outer or "
            "early_stopping."
        ),
    )
    parser.add_argument(
        "--matrix-group",
        action="append",
        nargs=5,
        metavar=("PROFILE", "SPLIT", "INPUT_PARQUET", "TARGETS", "SCOPE"),
        help=(
            "Compact form of --matrix-entry with comma-separated TARGETS. Repeat "
            "for each configured profile/split/scope group."
        ),
    )
    parser.add_argument("--limit", type=int)
    parser.add_argument("--chunk-rows", type=int, default=DEFAULT_PARQUET_CHUNK_ROWS)
    parser.add_argument(
        "--early-stopping-validation-fraction",
        type=float,
        default=MODEL_OPTUNA_VALIDATION_FRACTION,
    )
    parser.add_argument("--report-json")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    requests: list[ModelPreflightRequest] = []
    raw_entries = list(args.matrix_entry or [])
    for profile, split_strategy, input_parquet, target_columns, scope in (
        args.matrix_group or []
    ):
        raw_entries.extend(
            (
                profile,
                split_strategy,
                input_parquet,
                target_column,
                scope,
            )
            for target_column in target_columns.split(",")
            if target_column
        )
    if not raw_entries:
        raise SystemExit(
            "At least one --matrix-entry or --matrix-group is required."
        )
    for profile, split_strategy, input_parquet, target_column, scope in raw_entries:
        if scope not in PREFLIGHT_SCOPES:
            valid_values = ", ".join(PREFLIGHT_SCOPES)
            raise SystemExit(
                f"Unsupported preflight scope '{scope}'. Expected: {valid_values}."
            )
        requests.append(
            ModelPreflightRequest(
                profile=profile,
                input_parquet=input_parquet,
                split_strategy=split_strategy,
                target_column=target_column,
                check_early_stopping=scope == "early_stopping",
                information_set=args.information_set,
            )
        )
    try:
        report = preflight_model_matrix(
            requests,
            limit=args.limit,
            chunk_rows=args.chunk_rows,
            early_stopping_validation_fraction=(
                args.early_stopping_validation_fraction
            ),
            report_json=args.report_json,
        )
    except ModelPreflightError as exc:
        _print_report(exc.report)
        return 1
    _print_report(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
