"""Naive analytics baseline that predicts the current outage state."""

from __future__ import annotations

import argparse
import gc
from pathlib import Path
from typing import Iterator

import numpy as np
import pandas as pd


from model.artifact_contract import (
    MODEL_DATA_CONTRACT_VERSION,
    atomic_joblib_dump,
    build_bundle_contract,
    input_file_signature,
)
from model.data_io.contracts import (
    ANALYTICS_ACTIVE_TARGET_COLUMNS,
    ANALYTICS_START_TARGET_COLUMNS,
    ANALYTICS_TARGET_COLUMNS,
    DEFAULT_INFORMATION_SET,
    DEFAULT_PARQUET_CHUNK_ROWS,
    INFORMATION_SET_CHOICES,
    RESOURCE_GROUP_ID_COLUMN,
    parquet_path_for_model_profile,
    validate_information_set,
)
from model.data_io.parquet_io import (
    iter_parquet_frame_batches,
    parquet_schema_columns,
    resolve_project_path,
    validate_parquet_input_for_profile,
)
from model.data_io.preprocessing import coerce_target, get_target_class_count
from model.data_io.streaming.contracts import (
    DEFAULT_SMOKE_TEST_ROW_LIMIT,
    SPLIT_STRATEGY_CHOICES,
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    StreamingSplit,
    serialize_streaming_split_plan,
)
from model.data_io.streaming.runtime import infer_model_streaming_split_plan
from model.evaluation.metrics import summarize_result
from model.evaluation.grid_summary import write_grid_summary
from model.evaluation.reporting import run_model_analytics, write_test_predictions
from model.model_matrix_contract import (
    MODEL_FAMILY_PERSISTENCE as OUTPUT_MODEL_FAMILY,
    MODEL_PROFILE_BASELINE,
    MODEL_PROFILE_PAIRED_BASELINE,
)
from model.output_paths import (
    DEFAULT_RUN_VARIANT,
    ModelRunLayout,
    grid_summary_output_dir,
    model_run_layout,
)
from model.preflight import (
    ModelPreflightRequest,
    enforce_model_matrix_preflight,
)
from model.run_generation_contract import (
    RunGenerationContext,
    input_batch_context,
    new_run_id,
    publish_run_generation,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
MODEL_OUTPUT_DIR = MODEL_OUTPUT_ROOT / DEFAULT_INFORMATION_SET
MODEL_RUN_NAME = "naive_current_state"
MODEL_FILENAME = "naive_current_state_model.joblib"
MODEL_FAMILY = "analytics_naive_current_state"
CURRENT_STATE_COLUMN = "unplanned_outage"
DEFAULT_BASELINE_CHUNK_ROWS = DEFAULT_PARQUET_CHUNK_ROWS
COHORT_PROFILE_BASELINE = MODEL_PROFILE_BASELINE
COHORT_PROFILE_PAIRED_BASELINE = MODEL_PROFILE_PAIRED_BASELINE
COHORT_PROFILE_CHOICES = (
    COHORT_PROFILE_BASELINE,
    COHORT_PROFILE_PAIRED_BASELINE,
)


def _model_run_name(cohort_profile: str) -> str:
    if cohort_profile == COHORT_PROFILE_BASELINE:
        return MODEL_RUN_NAME
    if cohort_profile == COHORT_PROFILE_PAIRED_BASELINE:
        return f"{MODEL_RUN_NAME}_{COHORT_PROFILE_PAIRED_BASELINE}"
    valid_values = ", ".join(COHORT_PROFILE_CHOICES)
    raise ValueError(f"cohort_profile must be one of: {valid_values}.")


def _model_display_name(cohort_profile: str) -> str:
    if cohort_profile == COHORT_PROFILE_BASELINE:
        return "Naive current-state baseline (full cohort)"
    _model_run_name(cohort_profile)
    return "Naive current-state baseline (paired SMARD cohort)"


def _target_run_layout(
    base_dir: Path,
    *,
    target_column: str,
    split_strategy: str,
    model_profile: str = COHORT_PROFILE_BASELINE,
) -> ModelRunLayout:
    return model_run_layout(
        base_dir,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=model_profile,
        target_column=target_column,
        split_strategy=split_strategy,
    )


def _target_model_path(
    base_dir: Path,
    *,
    target_column: str,
    split_strategy: str,
    model_profile: str = COHORT_PROFILE_BASELINE,
) -> Path:
    return _target_run_layout(
        base_dir,
        target_column=target_column,
        split_strategy=split_strategy,
        model_profile=model_profile,
    ).model_path(MODEL_FILENAME)


def _target_columns_for_group(target_group: str) -> tuple[str, ...]:
    if target_group == "active":
        return ANALYTICS_ACTIVE_TARGET_COLUMNS
    if target_group == "all":
        return (*ANALYTICS_START_TARGET_COLUMNS, *ANALYTICS_ACTIVE_TARGET_COLUMNS)
    if target_group == "start":
        return ANALYTICS_TARGET_COLUMNS
    raise ValueError("target_group must be one of: start, active, all.")


def _baseline_read_columns_from_header(
    header_columns: list[str],
    *,
    target_columns: tuple[str, ...],
    current_state_column: str,
    require_resource_group_id: bool,
) -> list[str]:
    required_columns = {
        "timestamp",
        "resource_eic",
        current_state_column,
        *target_columns,
    }
    missing_columns = sorted(required_columns.difference(header_columns))
    if missing_columns:
        missing = ", ".join(missing_columns)
        raise RuntimeError(
            "Parquet data is missing required columns for the naive baseline: "
            f"{missing}"
        )
    if require_resource_group_id and RESOURCE_GROUP_ID_COLUMN not in header_columns:
        raise RuntimeError(
            "Paired current-state evaluation requires the non-feature split "
            f"metadata column '{RESOURCE_GROUP_ID_COLUMN}'. Re-export the current "
            "SMARD Parquet dataset."
        )
    read_columns = set(required_columns)
    if RESOURCE_GROUP_ID_COLUMN in header_columns:
        read_columns.add(RESOURCE_GROUP_ID_COLUMN)
    return [column for column in header_columns if column in read_columns]


def _normalize_timestamp_column(frame: pd.DataFrame) -> None:
    original_timestamp = frame["timestamp"].copy()
    parsed_timestamp = pd.to_datetime(original_timestamp, utc=True, errors="coerce")
    invalid_mask = parsed_timestamp.isna()
    if bool(invalid_mask.any()):
        invalid_rows = (
            frame.loc[invalid_mask, ["resource_eic", "timestamp"]].head(20).copy()
        )
        invalid_rows["timestamp"] = (
            original_timestamp.loc[invalid_mask].head(20).astype("string")
        )
        raise ValueError(
            "Invalid timestamp value(s) while loading naive baseline data:\n"
            f"{invalid_rows.to_string(index=False)}"
        )
    frame["timestamp"] = parsed_timestamp


def _normalize_split_timestamp(timestamp: pd.Timestamp) -> pd.Timestamp:
    normalized = pd.Timestamp(timestamp)
    if normalized.tzinfo is None:
        return normalized.tz_localize("UTC")
    return normalized.tz_convert("UTC")


def _filter_test_partition(chunk: pd.DataFrame, split: StreamingSplit) -> pd.DataFrame:
    if split.split_strategy == SPLIT_STRATEGY_TIME:
        if split.split_timestamp is None:
            raise ValueError("split_timestamp is required for a time split.")
        test_mask = chunk["timestamp"] >= _normalize_split_timestamp(
            split.split_timestamp
        )
    elif split.split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        if not split.test_resources:
            raise ValueError("test_resources are required for a resource_eic split.")
        resource_values = chunk["resource_eic"].astype("string")
        if resource_values.isna().any():
            raise RuntimeError(
                "resource_eic contains missing values in naive baseline data."
            )
        test_mask = resource_values.isin(split.test_resources)
    else:
        valid_values = ", ".join(SPLIT_STRATEGY_CHOICES)
        raise ValueError(
            f"Unsupported split_strategy '{split.split_strategy}'. Expected one of: {valid_values}."
        )

    if bool(test_mask.all()):
        return chunk
    return chunk.loc[test_mask].copy()


def _iter_baseline_test_chunks(
    *,
    input_parquet: str | Path,
    target_columns: tuple[str, ...],
    current_state_column: str,
    split: StreamingSplit,
    limit: int | None,
    chunk_rows: int,
    require_resource_group_id: bool,
) -> Iterator[pd.DataFrame]:
    input_path = resolve_project_path(input_parquet)
    if not input_path.exists():
        raise FileNotFoundError(
            f"Parquet training data not found: {input_path.resolve()}. "
            "Export it first with `python -m model.data_io.export_features_to_parquet`."
        )
    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be greater than 0.")
    if limit is not None and limit <= 0:
        raise ValueError("limit must be a positive integer.")

    header_columns = parquet_schema_columns(input_path)
    read_columns = _baseline_read_columns_from_header(
        header_columns,
        target_columns=target_columns,
        current_state_column=current_state_column,
        require_resource_group_id=require_resource_group_id,
    )

    loaded_rows = 0
    scanned_rows = 0
    emitted_rows = 0
    for raw_chunk in iter_parquet_frame_batches(
        input_path,
        columns=read_columns,
        batch_rows=chunk_rows,
    ):
        scanned_rows += len(raw_chunk)
        chunk = raw_chunk
        if limit is not None:
            remaining_rows = limit - loaded_rows
            if remaining_rows <= 0:
                break
            if len(chunk) > remaining_rows:
                chunk = chunk.head(remaining_rows).copy()
        loaded_rows += len(chunk)

        _normalize_timestamp_column(chunk)
        chunk = _filter_test_partition(chunk, split)
        if not chunk.empty:
            emitted_rows += len(chunk)
            print(
                "Naive current-state baseline processed "
                f"{scanned_rows:,} Parquet rows; emitted {emitted_rows:,} test rows."
            )
            yield chunk.reset_index(drop=True)

        if limit is not None and loaded_rows >= limit:
            break


def _current_state_probabilities(
    predicted_codes: np.ndarray, *, class_count: int
) -> np.ndarray:
    """Return deterministic class probabilities for current-state predictions."""

    labels = np.asarray(predicted_codes, dtype=int)
    probabilities = np.zeros((labels.size, class_count), dtype=np.float64)
    if labels.size == 0:
        return probabilities
    clipped_labels = np.clip(labels, 0, class_count - 1)
    probabilities[np.arange(labels.size), clipped_labels] = 1.0
    return probabilities


def _split_metadata(split: StreamingSplit) -> dict[str, object]:
    return {
        "split_strategy": split.split_strategy,
        "split_timestamp": None
        if split.split_timestamp is None
        else str(_normalize_split_timestamp(split.split_timestamp)),
        "test_resource_count": len(split.test_resources),
        "test_resources": sorted(split.test_resources),
    }


def evaluate_target_grid(
    *,
    input_parquet: str | Path | None = None,
    information_set: str = DEFAULT_INFORMATION_SET,
    target_columns: tuple[str, ...] = ANALYTICS_ACTIVE_TARGET_COLUMNS,
    current_state_column: str = CURRENT_STATE_COLUMN,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    limit: int | None = None,
    chunk_rows: int = DEFAULT_BASELINE_CHUNK_ROWS,
    output_base_dir: Path | None = None,
    cohort_profile: str = COHORT_PROFILE_BASELINE,
) -> dict[str, dict[str, float | str]]:
    """Evaluate the current-state baseline under one information set."""

    information_set = validate_information_set(information_set)
    model_run_name = _model_run_name(cohort_profile)
    model_display_name = _model_display_name(cohort_profile)
    parquet_path = validate_parquet_input_for_profile(
        parquet_path_for_model_profile(information_set, cohort_profile)
        if input_parquet is None
        else input_parquet,
        information_set=information_set,
        model_type=cohort_profile,
    )
    run_input_batch = input_batch_context(
        parquet_path,
        information_set=information_set,
        model_type=cohort_profile,
    )
    if not target_columns:
        raise ValueError("target_columns must contain at least one target column.")
    if output_base_dir is None:
        output_base_dir = MODEL_OUTPUT_ROOT / information_set

    split_target_column = next(
        (
            target_column
            for target_column in target_columns
            if target_column in ANALYTICS_ACTIVE_TARGET_COLUMNS
        ),
        target_columns[0],
    )
    split_plan = infer_model_streaming_split_plan(
        input_parquet=parquet_path,
        target_column=split_target_column,
        limit=limit,
        chunk_rows=chunk_rows,
        split_strategy=split_strategy,
    )
    split = split_plan.test_split
    serialized_split_plan = serialize_streaming_split_plan(split_plan)
    source_signature = input_file_signature(resolve_project_path(parquet_path))
    if split.split_timestamp is not None:
        print(
            "Naive current-state analytics split: "
            f"test starts at {_normalize_split_timestamp(split.split_timestamp)}"
        )
    elif split.test_resources:
        print(
            f"Naive current-state analytics split: {len(split.test_resources)} held-out resource_eic values"
        )

    run_layouts = {
        target_column: _target_run_layout(
            output_base_dir,
            target_column=target_column,
            split_strategy=split_strategy,
            model_profile=cohort_profile,
        )
        for target_column in target_columns
    }
    for run_layout in run_layouts.values():
        run_layout.prepare()
    output_dirs = {
        target_column: run_layout.analysis_dir
        for target_column, run_layout in run_layouts.items()
    }
    target_parts: dict[str, list[np.ndarray]] = {
        target_column: [] for target_column in target_columns
    }
    prediction_parts: dict[str, list[np.ndarray]] = {
        target_column: [] for target_column in target_columns
    }
    row_position_parts: dict[str, list[np.ndarray]] = {
        target_column: [] for target_column in target_columns
    }
    test_resource_parts: list[np.ndarray] = []
    test_resource_group_parts: list[np.ndarray] = []
    test_timestamp_parts: list[np.ndarray] = []
    test_row_offset = 0

    for chunk in _iter_baseline_test_chunks(
        input_parquet=parquet_path,
        target_columns=target_columns,
        current_state_column=current_state_column,
        split=split,
        limit=limit,
        chunk_rows=chunk_rows,
        require_resource_group_id=(
            cohort_profile == COHORT_PROFILE_PAIRED_BASELINE
        ),
    ):
        chunk_positions = np.arange(
            test_row_offset,
            test_row_offset + len(chunk),
            dtype=np.int64,
        )
        test_resource_parts.append(
            chunk["resource_eic"].astype("string").to_numpy(dtype=object)
        )
        test_resource_group_parts.append(
            (
                chunk[RESOURCE_GROUP_ID_COLUMN]
                if RESOURCE_GROUP_ID_COLUMN in chunk.columns
                else chunk["resource_eic"]
            )
            .astype("string")
            .to_numpy(dtype=object)
        )
        test_timestamp_parts.append(
            pd.DatetimeIndex(chunk["timestamp"])
            .tz_convert(None)
            .to_numpy(dtype="datetime64[ns]")
        )
        test_row_offset += len(chunk)
        current_valid_mask = chunk[current_state_column].notna().to_numpy(dtype=bool)
        current_codes_all = coerce_target(
            chunk, target_column=current_state_column, binary=True
        )
        for target_column in target_columns:
            valid_mask = current_valid_mask & chunk[target_column].notna().to_numpy(
                dtype=bool
            )
            if target_column in ANALYTICS_START_TARGET_COLUMNS:
                valid_mask &= current_codes_all == 0
            if not bool(valid_mask.any()):
                continue

            if bool(valid_mask.all()):
                target_frame = chunk
                current_codes = current_codes_all
            else:
                target_frame = chunk.loc[valid_mask].reset_index(drop=True)
                current_codes = current_codes_all[valid_mask]

            target = coerce_target(target_frame, target_column=target_column)
            target_parts[target_column].append(target.astype(np.int8, copy=False))
            prediction_parts[target_column].append(
                current_codes.astype(np.int8, copy=False)
            )
            row_position_parts[target_column].append(chunk_positions[valid_mask])

        del chunk
        gc.collect()

    results: dict[str, dict[str, float | str]] = {}
    if not test_resource_parts:
        raise RuntimeError("No rows were available in the final test partition.")
    test_resources = np.concatenate(test_resource_parts)
    test_resource_groups = np.concatenate(test_resource_group_parts)
    test_timestamps = np.concatenate(test_timestamp_parts)
    for target_column in target_columns:
        if not target_parts[target_column]:
            raise RuntimeError(
                f"No test rows were available for target '{target_column}'."
            )

        target = np.concatenate(target_parts[target_column]).astype(
            np.int32, copy=False
        )
        predicted_codes = np.concatenate(prediction_parts[target_column]).astype(
            np.int32, copy=False
        )
        class_count = get_target_class_count(target_column)
        probabilities = _current_state_probabilities(
            predicted_codes, class_count=class_count
        )
        target_row_positions = np.concatenate(row_position_parts[target_column])
        write_test_predictions(
            output_dirs[target_column],
            resource_eic=test_resources[target_row_positions],
            resource_group_id=test_resource_groups[target_row_positions],
            timestamp=test_timestamps[target_row_positions],
            target=target,
            raw_probabilities=probabilities,
            calibrated_probabilities=probabilities,
            class_count=class_count,
            positive_class_threshold=0.5,
            target_name=target_column,
            input_parquet=resolve_project_path(parquet_path),
            split_strategy=split_strategy,
            information_set=information_set,
            model_type=f"persistence_{cohort_profile}",
            model_name=model_run_name,
            extra_context={
                "current_state_column": current_state_column,
                "cohort_profile": cohort_profile,
            },
        )
        metrics = run_model_analytics(
            model_name=model_display_name,
            output_dir=output_dirs[target_column],
            target=target,
            probabilities=probabilities,
            class_count=class_count,
            feature_names=[current_state_column],
            test_features=predicted_codes.reshape(-1, 1),
            target_name=target_column,
            model_variant=(
                f"predicts {current_state_column}; cohort={cohort_profile}"
            ),
            raw_probabilities=probabilities,
        )
        print(summarize_result(model_display_name, metrics))

        model_path = _target_model_path(
            output_base_dir,
            target_column=target_column,
            split_strategy=split_strategy,
            model_profile=cohort_profile,
        )
        if model_path.parent.parent.name != DEFAULT_RUN_VARIANT:
            raise RuntimeError(
                "Persistence model path does not use the default run variant: "
                f"{model_path.parent.parent}."
            )
        model_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_joblib_dump(
            {
                "artifact_format": "joblib",
                "bundle_contract": build_bundle_contract(model_family=MODEL_FAMILY),
                "data_contract": {
                    "version": MODEL_DATA_CONTRACT_VERSION,
                    "input_signature": source_signature,
                    "target_column": target_column,
                    "split_plan": serialized_split_plan,
                    "source_limit": split_plan.source_row_limit,
                    "train_limit": None,
                    "training_sampling_strategy": None,
                    "preprocessor_signature": None,
                },
                "information_set": information_set,
                "model_name": model_run_name,
                "cohort_profile": cohort_profile,
                "target_column": target_column,
                "current_state_column": current_state_column,
                "class_count": class_count,
                "input_parquet": str(parquet_path),
                "split_strategy": split_strategy,
                "split": _split_metadata(split),
                "metrics": metrics,
            },
            model_path,
            compress=3,
        )
        publish_run_generation(
            model_path.parent.parent,
            run_id=new_run_id(),
            context=RunGenerationContext(
                family=MODEL_FAMILY,
                profile=cohort_profile,
                target=target_column,
                split=split_strategy,
                information_set=information_set,
                run_variant=DEFAULT_RUN_VARIANT,
                input_batch=run_input_batch,
            ),
            model_bundle=model_path,
            test_predictions=output_dirs[target_column] / "test_predictions.parquet",
            metrics_json=output_dirs[target_column] / "metrics.json",
            metrics_csv=output_dirs[target_column] / "metrics.csv",
        )
        results[target_column] = metrics
        del target, predicted_codes, probabilities
        gc.collect()

    grid_output_dir = grid_summary_output_dir(
        output_base_dir,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=cohort_profile,
        split_strategy=split_strategy,
    )
    write_grid_summary(
        grid_output_dir,
        results,
        metadata={
            "model_family": OUTPUT_MODEL_FAMILY,
            "model_profile": cohort_profile,
            "model_name": model_run_name,
            "information_set": information_set,
            "split_strategy": split_strategy,
            "run_variant": "default",
            "current_state_column": current_state_column,
            "input_parquet": str(parquet_path),
            "target_columns": list(target_columns),
            "split": _split_metadata(split),
            "limit": limit,
            "chunk_rows": chunk_rows,
        },
    )
    return results


def evaluate_target(
    *,
    input_parquet: str | Path | None = None,
    information_set: str = DEFAULT_INFORMATION_SET,
    target_column: str,
    current_state_column: str = CURRENT_STATE_COLUMN,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    limit: int | None = None,
    chunk_rows: int = DEFAULT_BASELINE_CHUNK_ROWS,
    output_base_dir: Path | None = None,
    cohort_profile: str = COHORT_PROFILE_BASELINE,
) -> dict[str, float | str]:
    """Evaluate the current-state naive baseline for one analytics target."""

    return evaluate_target_grid(
        input_parquet=input_parquet,
        information_set=information_set,
        target_columns=(target_column,),
        current_state_column=current_state_column,
        split_strategy=split_strategy,
        limit=limit,
        chunk_rows=chunk_rows,
        output_base_dir=output_base_dir,
        cohort_profile=cohort_profile,
    )[target_column]


def main() -> None:
    """Run the module command-line workflow."""

    parser = argparse.ArgumentParser(
        description=(
            "Evaluate a naive analytics baseline that predicts each future analytics "
            "target from the current unplanned_outage state."
        )
    )
    parser.add_argument(
        "--information-set",
        choices=INFORMATION_SET_CHOICES,
        default=DEFAULT_INFORMATION_SET,
        help=(
            "Predictor information set. Defaults to known_at_t; "
            "known_futures must be selected explicitly."
        ),
    )
    parser.add_argument(
        "--input-parquet",
        type=Path,
        default=None,
        help="Optional Parquet override; otherwise the selected model export is used.",
    )
    parser.add_argument(
        "--cohort-profile",
        choices=COHORT_PROFILE_CHOICES,
        default=COHORT_PROFILE_BASELINE,
        help=(
            "Cohort represented by the input Parquet dataset. The paired_baseline profile writes "
            "to a distinct paired-SMARD-cohort run tree."
        ),
    )
    parser.add_argument(
        "--target", default=None, help="Evaluate one analytics target column."
    )
    parser.add_argument(
        "--grid-targets",
        nargs="*",
        default=None,
        help="Optional target columns for the analytics grid. Overrides --target-group.",
    )
    parser.add_argument(
        "--target-group",
        choices=("start", "active", "all"),
        default="active",
        help="Analytics grid to evaluate when --grid-targets is not supplied.",
    )
    parser.add_argument(
        "--split-strategy",
        choices=SPLIT_STRATEGY_CHOICES,
        default=SPLIT_STRATEGY_TIME,
        help="Held-out split strategy. The split fractions are fixed by the model code.",
    )
    parser.add_argument(
        "--chunk-rows",
        type=int,
        default=DEFAULT_BASELINE_CHUNK_ROWS,
        help=f"Rows read per Parquet batch. Defaults to {DEFAULT_BASELINE_CHUNK_ROWS:,}.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help=f"Run against a fixed {DEFAULT_SMOKE_TEST_ROW_LIMIT:,}-row smoke-test budget.",
    )
    parser.add_argument(
        "--matrix-preflight-complete",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args()
    limit = DEFAULT_SMOKE_TEST_ROW_LIMIT if args.smoke_test else None
    single_target = args.target is not None
    target_columns = (
        (args.target,)
        if single_target
        else (
            tuple(args.grid_targets)
            if args.grid_targets
            else _target_columns_for_group(args.target_group)
        )
    )
    if not args.matrix_preflight_complete:
        preflight_parquet = args.input_parquet or parquet_path_for_model_profile(
            args.information_set, args.cohort_profile
        )
        enforce_model_matrix_preflight(
            (
                ModelPreflightRequest(
                    profile=args.cohort_profile,
                    input_parquet=preflight_parquet,
                    split_strategy=args.split_strategy,
                    target_column=target_column,
                    information_set=args.information_set,
                )
                for target_column in target_columns
            ),
            limit=limit,
            chunk_rows=args.chunk_rows,
        )

    if single_target:
        evaluate_target(
            input_parquet=args.input_parquet,
            information_set=args.information_set,
            target_column=target_columns[0],
            split_strategy=args.split_strategy,
            limit=limit,
            chunk_rows=args.chunk_rows,
            cohort_profile=args.cohort_profile,
        )
    else:
        evaluate_target_grid(
            input_parquet=args.input_parquet,
            information_set=args.information_set,
            target_columns=target_columns,
            split_strategy=args.split_strategy,
            limit=limit,
            chunk_rows=args.chunk_rows,
            cohort_profile=args.cohort_profile,
        )


if __name__ == "__main__":
    main()
