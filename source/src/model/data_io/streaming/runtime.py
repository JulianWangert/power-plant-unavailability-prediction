"""Streaming split, sampling, and prediction runtime helpers."""

from __future__ import annotations

import gc
import json
import logging
from collections.abc import Iterable, Mapping
from math import ceil
from pathlib import Path
from typing import Callable, Iterator, Literal

import numpy as np
import pandas as pd

from model.artifact_contract import contract_digest
from model.data_io.contracts import (
    DEFAULT_PARQUET_CHUNK_ROWS,
    DEFAULT_TARGET_COLUMN,
    MODEL_SAFE_PURGE_HOURS,
    RESOURCE_GROUP_ID_COLUMN,
)
from model.data_io.parquet_io import (
    infer_outage_time_split_boundaries_from_parquet,
    iter_outage_parquet_frame_batches,
    load_parquet_split_metadata,
    resolve_project_path,
)
from model.data_io.preprocessing import coerce_target
from model.data_io.streaming.contracts import (
    CASE_CONTROL_NEGATIVES_PER_POSITIVE,
    CASE_CONTROL_SAMPLING_STRATEGY,
    CASE_CONTROL_SELECTION_RANDOM_STATE,
    MODEL_CALIBRATION_FRACTION,
    MODEL_OPTUNA_VALIDATION_FRACTION,
    MODEL_TEST_FRACTION,
    MODEL_THRESHOLD_FRACTION,
    MODEL_TRAIN_FRACTION,
    OPTUNA_CASE_CONTROL_NEGATIVE_STRATIFICATION,
    OPTUNA_SAMPLE_KEY_COLUMN,
    OPTUNA_SAMPLING_STRATEGIES,
    RESOURCE_PARTITION_CACHE_VERSION,
    RESOURCE_PARTITION_MAX_SHUFFLE_ATTEMPTS,
    RESOURCE_PARTITION_RANDOM_STATE,
    SPLIT_PARTITIONS,
    SPLIT_STRATEGY_CHOICES,
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    StreamingHeldoutPredictions,
    StreamingSplit,
    StreamingSplitPlan,
    normalize_time_window_timestamp,
    validate_resource_partitions,
    validate_resource_split_plan,
)
from model.evaluation.binary_decision import (
    DEFAULT_PROBABILITY_CALIBRATION_MIN_NEGATIVE_ROWS,
    DEFAULT_PROBABILITY_CALIBRATION_MIN_POSITIVE_ROWS,
)
from model.model_matrix_contract import MIN_PAIRED_CLUSTER_COUNT

LOGGER = logging.getLogger(__name__)


def infer_model_streaming_split_plan(
    *,
    input_parquet: str | Path,
    target_column: str = DEFAULT_TARGET_COLUMN,
    limit: int | None = None,
    chunk_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    internal_validation_fraction: float = MODEL_OPTUNA_VALIDATION_FRACTION,
    validate_class_coverage: bool = True,
) -> StreamingSplitPlan:
    """Infer the repository-standard model split plan.

    The CLI may choose the split strategy, but the actual fractions are fixed
    here so all model implementations share one split policy.
    """

    if split_strategy == SPLIT_STRATEGY_TIME:
        if not 0.0 < internal_validation_fraction < 1.0:
            raise ValueError("internal_validation_fraction must be between 0 and 1.")
        purge_hours = MODEL_SAFE_PURGE_HOURS
        validation_fraction_start = MODEL_TRAIN_FRACTION * (
            1.0 - internal_validation_fraction
        )
        calibration_fraction_end = MODEL_TRAIN_FRACTION
        threshold_fraction_end = MODEL_TRAIN_FRACTION + MODEL_CALIBRATION_FRACTION
        test_fraction_start = 1.0 - MODEL_TEST_FRACTION
        boundaries = infer_outage_time_split_boundaries_from_parquet(
            input_parquet=input_parquet,
            target_column=target_column,
            boundary_fractions=(
                validation_fraction_start,
                calibration_fraction_end,
                threshold_fraction_end,
                test_fraction_start,
            ),
            limit=limit,
            batch_rows=chunk_rows,
        )
        calibration_start = boundaries[calibration_fraction_end]
        validation_start = boundaries[validation_fraction_start]
        threshold_start = boundaries[threshold_fraction_end]
        test_start = boundaries[test_fraction_start]
        plan = StreamingSplitPlan(
            split_strategy=split_strategy,
            test_split=StreamingSplit(
                split_strategy=split_strategy,
                split_timestamp=test_start,
                purge_hours=purge_hours,
                source_row_limit=limit,
            ),
            calibration_start_timestamp=calibration_start,
            threshold_start_timestamp=threshold_start,
            validation_start_timestamp=validation_start,
            test_start_timestamp=test_start,
            purge_hours=purge_hours,
            source_row_limit=limit,
        )
        _validate_time_split_plan_span(plan)
        if limit is not None and validate_class_coverage:
            validate_limited_split_plan_class_coverage(
                input_parquet=input_parquet,
                target_column=target_column,
                split_plan=plan,
                chunk_rows=chunk_rows,
            )
        return plan
    if split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        resource_partitions = _load_or_create_resource_partitions(
            input_parquet=input_parquet,
            target_column=target_column,
            limit=limit,
            chunk_rows=chunk_rows,
            require_class_coverage=validate_class_coverage,
        )
        plan = StreamingSplitPlan(
            split_strategy=split_strategy,
            test_split=StreamingSplit(
                split_strategy=split_strategy,
                test_resources=resource_partitions["test"],
                source_row_limit=limit,
            ),
            train_resources=resource_partitions["train"],
            calibration_resources=resource_partitions["calibration"],
            threshold_resources=resource_partitions["threshold"],
            source_row_limit=limit,
        )
        if validate_class_coverage:
            resource_class_counts = load_resource_class_counts(
                input_parquet=input_parquet,
                target_column=target_column,
                limit=limit,
                chunk_rows=chunk_rows,
            )
            partition_class_counts = summarize_resource_partition_class_counts(
                {
                    "train": plan.train_resources,
                    "calibration": plan.calibration_resources,
                    "threshold": plan.threshold_resources,
                    "test": plan.test_split.test_resources,
                },
                resource_class_counts=resource_class_counts,
            )
            validate_partition_class_counts(
                partition_class_counts,
                target_column=target_column,
                context="Resource split preflight",
            )
        return plan
    valid_values = ", ".join(SPLIT_STRATEGY_CHOICES)
    raise ValueError(
        f"Unsupported split_strategy '{split_strategy}'. Expected one of: {valid_values}."
    )


def _validate_time_split_plan_span(plan: StreamingSplitPlan) -> None:
    boundaries = (
        plan.calibration_start_timestamp,
        plan.threshold_start_timestamp,
        plan.test_start_timestamp,
    )
    if any(boundary is None for boundary in boundaries):
        raise RuntimeError("Chronological split preflight is missing a boundary.")
    calibration_start, threshold_start, test_start = boundaries
    if not calibration_start < threshold_start < test_start:
        raise RuntimeError("Chronological split boundaries must be strictly ordered.")
    purge_delta = pd.Timedelta(hours=plan.purge_hours)
    if calibration_start >= threshold_start - purge_delta:
        raise RuntimeError(
            "Calibration is empty after the leakage purge. Increase the source "
            "time span; a row-count-only smoke sample is too short."
        )
    if threshold_start >= test_start - purge_delta:
        raise RuntimeError(
            "Threshold selection is empty after the leakage purge. Increase the "
            "source time span; a row-count-only smoke sample is too short."
        )


def validate_limited_split_plan_class_coverage(
    *,
    input_parquet: str | Path,
    target_column: str,
    split_plan: StreamingSplitPlan,
    chunk_rows: int,
) -> dict[str, dict[str, int]]:
    """Fail fast when a bounded split lacks calibration-grade class support."""

    partition_counts = {
        name: np.zeros(2, dtype=np.int64)
        for name in ("train", "calibration", "threshold", "test")
    }
    if split_plan.split_strategy == SPLIT_STRATEGY_TIME:
        _validate_time_split_plan_span(split_plan)
        calibration_start = split_plan.calibration_start_timestamp
        threshold_start = split_plan.threshold_start_timestamp
        test_start = split_plan.test_start_timestamp
        if calibration_start is None or threshold_start is None or test_start is None:
            raise RuntimeError(
                "Chronological split plan is missing a required boundary."
            )
        purge_delta = pd.Timedelta(hours=split_plan.purge_hours)
        train_end = calibration_start - purge_delta
        calibration_end = threshold_start - purge_delta
        threshold_end = test_start - purge_delta
    elif split_plan.split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        validate_resource_split_plan(split_plan)
    else:
        raise ValueError(
            f"Unsupported split_strategy '{split_plan.split_strategy}' for preflight."
        )

    for chunk in iter_outage_parquet_frame_batches(
        input_parquet=input_parquet,
        target_column=target_column,
        limit=split_plan.source_row_limit,
        batch_rows=chunk_rows,
        include_all_targets=False,
    ):
        target = coerce_target(chunk, target_column=target_column).astype(
            np.int8, copy=False
        )
        if split_plan.split_strategy == SPLIT_STRATEGY_TIME:
            timestamps = chunk["timestamp"]
            masks = {
                "train": timestamps < train_end,
                "calibration": (timestamps >= calibration_start)
                & (timestamps < calibration_end),
                "threshold": (timestamps >= threshold_start)
                & (timestamps < threshold_end),
                "test": timestamps >= test_start,
            }
        else:
            resources = chunk["resource_eic"].astype("string")
            masks = {
                "train": resources.isin(split_plan.train_resources),
                "calibration": resources.isin(split_plan.calibration_resources),
                "threshold": resources.isin(split_plan.threshold_resources),
                "test": resources.isin(split_plan.test_split.test_resources),
            }
        for partition_name, mask in masks.items():
            selected_target = target[np.asarray(mask, dtype=bool)]
            if selected_target.size:
                partition_counts[partition_name] += np.bincount(
                    selected_target, minlength=2
                )[:2]

    summaries = {
        name: {
            "negatives": int(counts[0]),
            "positives": int(counts[1]),
        }
        for name, counts in partition_counts.items()
    }
    validate_partition_class_counts(
        summaries,
        target_column=target_column,
        context="Bounded split preflight",
    )
    return summaries


def insufficient_partition_class_counts(
    partition_class_counts: Mapping[str, Mapping[str, int]],
    *,
    min_positive_rows: int = DEFAULT_PROBABILITY_CALIBRATION_MIN_POSITIVE_ROWS,
    min_negative_rows: int = DEFAULT_PROBABILITY_CALIBRATION_MIN_NEGATIVE_ROWS,
) -> dict[str, dict[str, int]]:
    """Return partitions below the inclusive binary class-support contract."""

    if min_positive_rows <= 0 or min_negative_rows <= 0:
        raise ValueError("Minimum positive and negative row counts must be positive.")
    return {
        str(name): {
            "positives": int(counts["positives"]),
            "negatives": int(counts["negatives"]),
        }
        for name, counts in partition_class_counts.items()
        if int(counts["positives"]) < min_positive_rows
        or int(counts["negatives"]) < min_negative_rows
    }


def validate_partition_class_counts(
    partition_class_counts: Mapping[str, Mapping[str, int]],
    *,
    target_column: str,
    context: str,
    min_positive_rows: int = DEFAULT_PROBABILITY_CALIBRATION_MIN_POSITIVE_ROWS,
    min_negative_rows: int = DEFAULT_PROBABILITY_CALIBRATION_MIN_NEGATIVE_ROWS,
) -> None:
    """Require inclusive minimum support for both classes in every partition."""

    if not partition_class_counts:
        raise RuntimeError(f"{context} for '{target_column}' produced no partitions.")
    invalid = insufficient_partition_class_counts(
        partition_class_counts,
        min_positive_rows=min_positive_rows,
        min_negative_rows=min_negative_rows,
    )
    if invalid:
        raise RuntimeError(
            f"{context} for '{target_column}' requires both classes in every "
            f"partition with positives>={min_positive_rows} and "
            f"negatives>={min_negative_rows}; invalid partitions: {invalid}."
        )


def fit_split_from_plan(plan: StreamingSplitPlan) -> StreamingSplit:
    """Return the exact base-fit partition for a four-block model split plan."""

    if plan.split_strategy == SPLIT_STRATEGY_TIME:
        if plan.calibration_start_timestamp is None:
            raise ValueError("Time split plan is missing the calibration boundary.")
        return StreamingSplit(
            split_strategy=SPLIT_STRATEGY_TIME,
            split_timestamp=plan.calibration_start_timestamp,
            purge_hours=plan.purge_hours,
            source_row_limit=plan.source_row_limit,
        )
    if plan.split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        validate_resource_split_plan(plan)
        heldout_resources = (
            plan.calibration_resources
            | plan.threshold_resources
            | plan.test_split.test_resources
        )
        return StreamingSplit(
            split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
            test_resources=heldout_resources,
            source_row_limit=plan.source_row_limit,
        )
    valid_values = ", ".join(SPLIT_STRATEGY_CHOICES)
    raise ValueError(
        f"Unsupported split_strategy '{plan.split_strategy}'. Expected one of: {valid_values}."
    )


def iter_streaming_partition_chunks(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    split_partition: Literal["train", "test"],
    chunk_rows: int,
    partition_limit: int | None = None,
    include_all_targets: bool = False,
    allowed_feature_columns: Iterable[str] | None = None,
) -> Iterator[pd.DataFrame]:
    """Yield chunks for a streaming train/test partition."""

    if split_partition not in SPLIT_PARTITIONS:
        raise ValueError("split_partition must be 'train' or 'test'.")
    if partition_limit is not None and partition_limit <= 0:
        raise ValueError("partition_limit must be a positive integer.")

    emitted_rows = 0
    if split.split_strategy == SPLIT_STRATEGY_TIME:
        if split.split_timestamp is None:
            raise ValueError("split_timestamp is required for a time split.")
        effective_split_timestamp = split.split_timestamp
        if split_partition == "train" and split.purge_hours > 0:
            effective_split_timestamp = effective_split_timestamp - pd.Timedelta(
                hours=split.purge_hours
            )
        source_chunks = iter_outage_parquet_frame_batches(
            input_parquet=input_parquet,
            target_column=target_column,
            limit=split.source_row_limit,
            batch_rows=chunk_rows,
            include_all_targets=include_all_targets,
            allowed_feature_columns=allowed_feature_columns,
            split_timestamp=effective_split_timestamp,
            split_partition=split_partition,
        )
    elif split.split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        source_chunks = _iter_resource_partition_chunks(
            input_parquet=input_parquet,
            target_column=target_column,
            split=split,
            split_partition=split_partition,
            chunk_rows=chunk_rows,
            include_all_targets=include_all_targets,
            allowed_feature_columns=allowed_feature_columns,
        )
    else:
        valid_values = ", ".join(SPLIT_STRATEGY_CHOICES)
        raise ValueError(
            f"Unsupported split_strategy '{split.split_strategy}'. Expected one of: {valid_values}."
        )

    for chunk in source_chunks:
        if partition_limit is not None:
            remaining_rows = partition_limit - emitted_rows
            if remaining_rows <= 0:
                break
            if len(chunk) > remaining_rows:
                chunk = chunk.head(remaining_rows).copy()
        emitted_rows += len(chunk)
        if not chunk.empty:
            yield chunk.reset_index(drop=True)
        if partition_limit is not None and emitted_rows >= partition_limit:
            break


def iter_streaming_time_window_chunks(
    *,
    input_parquet: str | Path,
    target_column: str,
    start_timestamp: pd.Timestamp | None,
    end_timestamp: pd.Timestamp | None,
    chunk_rows: int,
    partition_limit: int | None = None,
    include_all_targets: bool = False,
    allowed_feature_columns: Iterable[str] | None = None,
    purge_hours: int | None = None,
    source_row_limit: int | None = None,
) -> Iterator[pd.DataFrame]:
    """Yield chunks whose timestamps fall in ``[start_timestamp, end_timestamp)``."""

    if partition_limit is not None and partition_limit <= 0:
        raise ValueError("partition_limit must be a positive integer.")
    normalized_start = (
        None
        if start_timestamp is None
        else normalize_time_window_timestamp(start_timestamp)
    )
    normalized_end = (
        None
        if end_timestamp is None
        else normalize_time_window_timestamp(end_timestamp)
    )
    effective_purge_hours = (
        MODEL_SAFE_PURGE_HOURS if purge_hours is None else int(purge_hours)
    )
    if effective_purge_hours < 0:
        raise ValueError("purge_hours must be non-negative.")
    if normalized_end is not None and effective_purge_hours > 0:
        normalized_end = normalized_end - pd.Timedelta(hours=effective_purge_hours)
    if (
        normalized_start is not None
        and normalized_end is not None
        and normalized_start >= normalized_end
    ):
        raise ValueError("start_timestamp must be earlier than end_timestamp.")

    source_chunks = iter_outage_parquet_frame_batches(
        input_parquet=input_parquet,
        target_column=target_column,
        limit=source_row_limit,
        batch_rows=chunk_rows,
        include_all_targets=include_all_targets,
        allowed_feature_columns=allowed_feature_columns,
        split_timestamp=normalized_end,
        split_partition="train" if normalized_end is not None else None,
    )
    emitted_rows = 0
    for chunk in source_chunks:
        if normalized_start is not None:
            if "timestamp" not in chunk.columns:
                raise RuntimeError(
                    "timestamp column is required for chronological window loading."
                )
            chunk = chunk.loc[chunk["timestamp"] >= normalized_start].copy()
        if partition_limit is not None:
            remaining_rows = partition_limit - emitted_rows
            if remaining_rows <= 0:
                break
            if len(chunk) > remaining_rows:
                chunk = chunk.head(remaining_rows).copy()
        emitted_rows += len(chunk)
        if not chunk.empty:
            yield chunk.reset_index(drop=True)
        if partition_limit is not None and emitted_rows >= partition_limit:
            break


def case_control_sampling_enabled(
    sampling_strategy: str | None, class_count: int | None
) -> bool:
    """Return whether the selected strategy should undersample no-outage rows."""

    return sampling_strategy == CASE_CONTROL_SAMPLING_STRATEGY and class_count == 2


def iter_sampled_streaming_partition_chunks(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    split_partition: Literal["train", "test"],
    chunk_rows: int,
    partition_limit: int | None = None,
    include_all_targets: bool = False,
    allowed_feature_columns: Iterable[str] | None = None,
    sampling_strategy: str | None = None,
    class_count: int | None = None,
    max_rows: int | None = None,
    random_state: int = CASE_CONTROL_SELECTION_RANDOM_STATE,
    min_positive_rows: int = 0,
    sample_label: str | None = None,
) -> Iterator[pd.DataFrame]:
    """Yield partition chunks, optionally with 1:9 case-control undersampling."""

    fixed_allowed_feature_columns = (
        None
        if allowed_feature_columns is None
        else tuple(allowed_feature_columns)
    )
    if not case_control_sampling_enabled(sampling_strategy, class_count):
        yield from iter_streaming_partition_chunks(
            input_parquet=input_parquet,
            target_column=target_column,
            split=split,
            split_partition=split_partition,
            chunk_rows=chunk_rows,
            partition_limit=partition_limit,
            include_all_targets=include_all_targets,
            allowed_feature_columns=fixed_allowed_feature_columns,
        )
        return

    yield from iter_case_control_partition_chunks(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition=split_partition,
        chunk_rows=chunk_rows,
        partition_limit=partition_limit,
        include_all_targets=include_all_targets,
        allowed_feature_columns=fixed_allowed_feature_columns,
        max_rows=max_rows,
        random_state=random_state,
        min_positive_rows=min_positive_rows,
        sample_label=sample_label,
    )


def iter_case_control_partition_chunks(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    split_partition: Literal["train", "test"],
    chunk_rows: int,
    partition_limit: int | None = None,
    include_all_targets: bool = False,
    allowed_feature_columns: Iterable[str] | None = None,
    max_rows: int | None = None,
    random_state: int = CASE_CONTROL_SELECTION_RANDOM_STATE,
    min_positive_rows: int = 0,
    sample_label: str | None = None,
    negative_stratification: str | None = None,
) -> Iterator[pd.DataFrame]:
    """Yield a partition with all/sampled positives and up to 9 negatives per positive."""

    fixed_allowed_feature_columns = (
        None
        if allowed_feature_columns is None
        else tuple(allowed_feature_columns)
    )
    if max_rows is not None and max_rows <= 0:
        max_rows = None
    if min_positive_rows < 0:
        raise ValueError("min_positive_rows must be non-negative.")

    selected_positions, stats = _select_case_control_partition_positions(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition=split_partition,
        chunk_rows=chunk_rows,
        partition_limit=partition_limit,
        include_all_targets=include_all_targets,
        allowed_feature_columns=fixed_allowed_feature_columns,
        max_rows=max_rows,
        random_state=random_state,
        negative_stratification=negative_stratification,
    )
    label = f" {sample_label}" if sample_label else ""
    if stats["source_positives"] < min_positive_rows:
        LOGGER.warning(
            "Only %s positive%s rows were available for %s; requested at least %s.",
            stats["source_positives"],
            label,
            target_column,
            min_positive_rows,
        )
    LOGGER.info(
        "Case-control 1:9%s sample for %s: %s rows, positives=%s, "
        "negatives=%s, source_positives=%s, source_negatives=%s, "
        "negative_strata=%s, selected_negative_strata=%s, zero_quota_strata=%s",
        label,
        target_column,
        stats["selected_rows"],
        stats["selected_positives"],
        stats["selected_negatives"],
        stats["source_positives"],
        stats["source_negatives"],
        stats["source_negative_strata"],
        stats["selected_negative_strata"],
        stats["zero_quota_negative_strata"],
    )
    if selected_positions.size == 0:
        return

    selected_position_set = set(int(position) for position in selected_positions)
    row_offset = 0
    for chunk in iter_streaming_partition_chunks(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition=split_partition,
        chunk_rows=chunk_rows,
        partition_limit=partition_limit,
        include_all_targets=include_all_targets,
        allowed_feature_columns=fixed_allowed_feature_columns,
    ):
        positions = np.arange(row_offset, row_offset + len(chunk), dtype=np.int64)
        keep_mask = np.fromiter(
            (int(position) in selected_position_set for position in positions),
            dtype=bool,
            count=len(positions),
        )
        row_offset += len(chunk)
        if bool(keep_mask.any()):
            yield chunk.loc[keep_mask].reset_index(drop=True)


def update_feature_reservoir(
    reservoir: np.ndarray | None,
    fill_count: int,
    seen_count: int,
    features: np.ndarray,
    *,
    max_rows: int,
    rng: np.random.Generator,
) -> tuple[np.ndarray | None, int, int]:
    """Update a fixed-size feature reservoir sample."""

    if max_rows <= 0 or len(features) == 0:
        return reservoir, fill_count, seen_count + len(features)
    if reservoir is None:
        reservoir = np.empty((max_rows, features.shape[1]), dtype=np.float32)

    offset = 0
    if fill_count < max_rows:
        take_count = min(max_rows - fill_count, len(features))
        reservoir[fill_count : fill_count + take_count] = features[:take_count]
        fill_count += take_count
        offset = take_count

    remaining = features[offset:]
    if len(remaining) > 0:
        item_indexes = np.arange(
            seen_count + offset + 1, seen_count + len(features) + 1
        )
        slots = rng.integers(0, item_indexes)
        replace_mask = slots < max_rows
        if bool(replace_mask.any()):
            reservoir[slots[replace_mask]] = remaining[replace_mask]

    return reservoir, fill_count, seen_count + len(features)


def _stratified_sample_capacities(
    *, max_rows: int, class_count: int
) -> np.ndarray:
    """Allocate a fixed sample budget evenly, prioritizing higher rare labels."""

    if class_count <= 0:
        raise ValueError("class_count must be positive.")
    if max_rows <= 0:
        return np.zeros(class_count, dtype=np.int64)
    capacities = np.full(class_count, max_rows // class_count, dtype=np.int64)
    remainder = max_rows % class_count
    if remainder:
        capacities[class_count - remainder :] += 1
    return capacities


def _update_stratified_feature_reservoir(
    reservoir: np.ndarray | None,
    fill_counts: np.ndarray,
    seen_counts: np.ndarray,
    features: np.ndarray,
    target: np.ndarray,
    *,
    capacities: np.ndarray,
    rngs: list[np.random.Generator],
) -> tuple[np.ndarray | None, np.ndarray, np.ndarray]:
    """Update independent fixed-capacity feature reservoirs for every class."""

    if len(features) != len(target):
        raise ValueError("features and target must contain the same number of rows.")
    if len(capacities) != len(fill_counts) or len(capacities) != len(seen_counts):
        raise ValueError("Class reservoir state does not match its capacities.")
    if len(rngs) != len(capacities):
        raise ValueError("One random generator is required per class reservoir.")
    max_rows = int(capacities.sum())
    if max_rows <= 0 or len(features) == 0:
        if len(target):
            seen_counts += np.bincount(
                np.asarray(target, dtype=np.int64), minlength=len(capacities)
            )[: len(capacities)]
        return reservoir, fill_counts, seen_counts
    if reservoir is None:
        reservoir = np.empty((max_rows, features.shape[1]), dtype=np.float32)
    elif reservoir.shape != (max_rows, features.shape[1]):
        raise ValueError(
            "Existing stratified feature reservoir has an incompatible shape."
        )

    offsets = np.concatenate(([0], np.cumsum(capacities, dtype=np.int64)))
    target_values = np.asarray(target, dtype=np.int64)
    if bool(((target_values < 0) | (target_values >= len(capacities))).any()):
        raise ValueError("Target contains a class outside the configured class range.")

    for class_index, capacity_value in enumerate(capacities):
        class_features = features[target_values == class_index]
        row_count = len(class_features)
        if row_count == 0:
            continue
        capacity = int(capacity_value)
        seen_count = int(seen_counts[class_index])
        fill_count = int(fill_counts[class_index])
        if capacity <= 0:
            seen_counts[class_index] = seen_count + row_count
            continue

        reservoir_start = int(offsets[class_index])
        offset = 0
        if fill_count < capacity:
            take_count = min(capacity - fill_count, row_count)
            reservoir[
                reservoir_start + fill_count : reservoir_start + fill_count + take_count
            ] = class_features[:take_count]
            fill_count += take_count
            offset = take_count

        remaining = class_features[offset:]
        if len(remaining) > 0:
            item_indexes = np.arange(
                seen_count + offset + 1,
                seen_count + row_count + 1,
                dtype=np.int64,
            )
            slots = rngs[class_index].integers(0, item_indexes)
            replace_mask = slots < capacity
            if bool(replace_mask.any()):
                reservoir[reservoir_start + slots[replace_mask]] = remaining[
                    replace_mask
                ]

        fill_counts[class_index] = fill_count
        seen_counts[class_index] = seen_count + row_count

    return reservoir, fill_counts, seen_counts


def _finalize_stratified_feature_reservoir(
    reservoir: np.ndarray | None,
    *,
    capacities: np.ndarray,
    fill_counts: np.ndarray,
    feature_count: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return compact aligned feature and class arrays from partitioned storage."""

    if reservoir is None:
        return (
            np.empty((0, feature_count), dtype=np.float32),
            np.empty(0, dtype=np.int32),
        )
    offsets = np.concatenate(([0], np.cumsum(capacities, dtype=np.int64)))
    feature_parts: list[np.ndarray] = []
    target_parts: list[np.ndarray] = []
    for class_index, fill_count_value in enumerate(fill_counts):
        fill_count = int(fill_count_value)
        if fill_count <= 0:
            continue
        start = int(offsets[class_index])
        feature_parts.append(reservoir[start : start + fill_count])
        target_parts.append(np.full(fill_count, class_index, dtype=np.int32))
    if not feature_parts:
        return (
            np.empty((0, feature_count), dtype=np.float32),
            np.empty(0, dtype=np.int32),
        )
    return np.vstack(feature_parts), np.concatenate(target_parts)


def load_streaming_tuning_frame(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None,
    max_rows: int | None,
    sampling_strategy: str,
    allowed_feature_columns: Iterable[str] | None = None,
) -> pd.DataFrame:
    """Load a bounded train-partition tuning sample without materializing the full Parquet."""

    if sampling_strategy not in OPTUNA_SAMPLING_STRATEGIES:
        valid_strategies = ", ".join(OPTUNA_SAMPLING_STRATEGIES)
        raise ValueError(f"sampling_strategy must be one of: {valid_strategies}.")
    if max_rows is not None and max_rows <= 0:
        max_rows = None

    if sampling_strategy == "reservoir" and max_rows is not None:
        effective_max_rows = (
            min(max_rows, train_limit) if train_limit is not None else max_rows
        )
        return _load_reservoir_tuning_frame(
            input_parquet=input_parquet,
            target_column=target_column,
            split=split,
            chunk_rows=chunk_rows,
            train_limit=train_limit,
            max_rows=effective_max_rows,
            allowed_feature_columns=allowed_feature_columns,
        )

    tuning_limit = max_rows
    if train_limit is not None:
        tuning_limit = (
            train_limit if tuning_limit is None else min(tuning_limit, train_limit)
        )

    chunks = list(
        iter_streaming_partition_chunks(
            input_parquet=input_parquet,
            target_column=target_column,
            split=split,
            split_partition="train",
            chunk_rows=chunk_rows,
            partition_limit=tuning_limit,
            include_all_targets=False,
            allowed_feature_columns=allowed_feature_columns,
        )
    )
    if not chunks:
        raise RuntimeError(f"No tuning rows could be sampled for '{target_column}'.")
    return _sort_tuning_frame(pd.concat(chunks, ignore_index=True))


def load_optuna_case_control_time_window_frame(
    *,
    input_parquet: str | Path,
    target_column: str,
    end_timestamp: pd.Timestamp,
    chunk_rows: int,
    max_rows: int | None,
    min_positive_rows: int,
    sample_label: str,
    allowed_feature_columns: Iterable[str] | None = None,
    purge_hours: int | None = None,
    source_row_limit: int | None = None,
) -> pd.DataFrame:
    """Load an Optuna train window with case-control selection before its cap."""

    effective_purge_hours = (
        MODEL_SAFE_PURGE_HOURS if purge_hours is None else int(purge_hours)
    )
    if effective_purge_hours < 0:
        raise ValueError("purge_hours must be non-negative.")
    split = StreamingSplit(
        split_strategy=SPLIT_STRATEGY_TIME,
        split_timestamp=normalize_time_window_timestamp(end_timestamp),
        purge_hours=effective_purge_hours,
        source_row_limit=source_row_limit,
    )
    chunks = list(
        iter_case_control_partition_chunks(
            input_parquet=input_parquet,
            target_column=target_column,
            split=split,
            split_partition="train",
            chunk_rows=chunk_rows,
            include_all_targets=False,
            allowed_feature_columns=allowed_feature_columns,
            max_rows=max_rows,
            min_positive_rows=min_positive_rows,
            sample_label=sample_label,
            negative_stratification=(OPTUNA_CASE_CONTROL_NEGATIVE_STRATIFICATION),
        )
    )
    if not chunks:
        raise RuntimeError(
            f"No {sample_label} rows could be sampled for '{target_column}'."
        )
    return _sort_tuning_frame(pd.concat(chunks, ignore_index=True))


def load_streaming_time_window_frame(
    *,
    input_parquet: str | Path,
    target_column: str,
    start_timestamp: pd.Timestamp | None,
    end_timestamp: pd.Timestamp | None,
    chunk_rows: int,
    max_rows: int | None,
    sampling_strategy: str,
    min_positive_rows: int,
    class_count: int,
    sample_label: str,
    allowed_feature_columns: Iterable[str] | None = None,
    purge_hours: int | None = None,
    source_row_limit: int | None = None,
) -> pd.DataFrame:
    """Load a bounded tuning frame from one chronological time window."""

    if sampling_strategy not in OPTUNA_SAMPLING_STRATEGIES:
        valid_strategies = ", ".join(OPTUNA_SAMPLING_STRATEGIES)
        raise ValueError(f"sampling_strategy must be one of: {valid_strategies}.")
    if max_rows is not None and max_rows <= 0:
        max_rows = None

    if sampling_strategy == "reservoir" and max_rows is not None:
        rng = np.random.default_rng(42)
        reservoir: pd.DataFrame | None = None
        row_count = 0
        for chunk in iter_streaming_time_window_chunks(
            input_parquet=input_parquet,
            target_column=target_column,
            start_timestamp=start_timestamp,
            end_timestamp=end_timestamp,
            chunk_rows=chunk_rows,
            include_all_targets=False,
            allowed_feature_columns=allowed_feature_columns,
            purge_hours=purge_hours,
            source_row_limit=source_row_limit,
        ):
            row_count += len(chunk)
            reservoir = _update_frame_reservoir(
                reservoir, chunk, max_rows=max_rows, rng=rng
            )
            del chunk
            gc.collect()
        frame = _drop_sample_key(reservoir)
        if frame.empty:
            raise RuntimeError(
                f"No {sample_label} rows could be sampled for '{target_column}'."
            )
        LOGGER.info(
            "Reservoir %s sample for %s: %s rows from %s source rows",
            sample_label,
            target_column,
            len(frame),
            row_count,
        )
    else:
        chunks = list(
            iter_streaming_time_window_chunks(
                input_parquet=input_parquet,
                target_column=target_column,
                start_timestamp=start_timestamp,
                end_timestamp=end_timestamp,
                chunk_rows=chunk_rows,
                partition_limit=max_rows,
                include_all_targets=False,
                allowed_feature_columns=allowed_feature_columns,
                purge_hours=purge_hours,
                source_row_limit=source_row_limit,
            )
        )
        if not chunks:
            raise RuntimeError(
                f"No {sample_label} rows could be sampled for '{target_column}'."
            )
        frame = pd.concat(chunks, ignore_index=True)
        LOGGER.info(
            "Loaded %s window for %s: %s rows",
            sample_label,
            target_column,
            len(frame),
        )

    if class_count == 2 and min_positive_rows > 0:
        target = coerce_target(frame, target_column=target_column).astype(
            int, copy=False
        )
        positive_rows = int(np.count_nonzero(target == 1))
        if positive_rows < min_positive_rows:
            LOGGER.warning(
                "Only %s positive %s rows were available for %s; requested at least %s.",
                positive_rows,
                sample_label,
                target_column,
                min_positive_rows,
            )
    return _sort_tuning_frame(frame)


def collect_streaming_heldout_predictions(
    *,
    input_parquet: str | Path,
    target_column: str,
    split_plan: StreamingSplitPlan,
    chunk_rows: int,
    class_count: int,
    transform_chunk: Callable[[pd.DataFrame], np.ndarray],
    predict_features: Callable[[np.ndarray], np.ndarray],
    allowed_feature_columns: Iterable[str] | None = None,
    max_feature_sample_rows: int = 0,
) -> StreamingHeldoutPredictions:
    """Predict all three held-out blocks in one source-Parquet pass."""

    calibration_start: pd.Timestamp | None = None
    calibration_end: pd.Timestamp | None = None
    threshold_start: pd.Timestamp | None = None
    threshold_end: pd.Timestamp | None = None
    test_start: pd.Timestamp | None = None
    if split_plan.split_strategy == SPLIT_STRATEGY_TIME:
        if (
            split_plan.calibration_start_timestamp is None
            or split_plan.threshold_start_timestamp is None
            or split_plan.test_start_timestamp is None
        ):
            raise ValueError("Time split plan is missing held-out boundaries.")
        calibration_start = normalize_time_window_timestamp(
            split_plan.calibration_start_timestamp
        )
        threshold_start = normalize_time_window_timestamp(
            split_plan.threshold_start_timestamp
        )
        test_start = normalize_time_window_timestamp(split_plan.test_start_timestamp)
        calibration_end = threshold_start - pd.Timedelta(hours=split_plan.purge_hours)
        threshold_end = test_start - pd.Timedelta(hours=split_plan.purge_hours)
        if not (
            calibration_start
            < calibration_end
            <= threshold_start
            < threshold_end
            <= test_start
        ):
            raise ValueError(
                "Held-out boundaries and purge interval do not define non-empty ordered windows."
            )
    elif split_plan.split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        validate_resource_split_plan(split_plan)
    else:
        valid_values = ", ".join(SPLIT_STRATEGY_CHOICES)
        raise ValueError(
            f"Unsupported split_strategy '{split_plan.split_strategy}'. Expected one of: {valid_values}."
        )

    target_parts: dict[str, list[np.ndarray]] = {
        "calibration": [],
        "threshold": [],
        "test": [],
    }
    probability_parts: dict[str, list[np.ndarray]] = {
        "calibration": [],
        "threshold": [],
        "test": [],
    }
    test_resource_parts: list[np.ndarray] = []
    test_resource_group_parts: list[np.ndarray] = []
    test_timestamp_parts: list[np.ndarray] = []
    feature_capacities = _stratified_sample_capacities(
        max_rows=max_feature_sample_rows,
        class_count=class_count,
    )
    feature_rngs = [
        np.random.default_rng(np.random.SeedSequence([42, class_index]))
        for class_index in range(class_count)
    ]
    feature_reservoir: np.ndarray | None = None
    feature_fill_counts = np.zeros(class_count, dtype=np.int64)
    feature_seen_counts = np.zeros(class_count, dtype=np.int64)
    observed_feature_count = 0
    for chunk in iter_outage_parquet_frame_batches(
        input_parquet=input_parquet,
        target_column=target_column,
        limit=split_plan.source_row_limit,
        batch_rows=chunk_rows,
        include_all_targets=False,
        allowed_feature_columns=allowed_feature_columns,
    ):
        if split_plan.split_strategy == SPLIT_STRATEGY_TIME:
            timestamps = chunk["timestamp"]
            partition_masks = {
                "calibration": (timestamps >= calibration_start)
                & (timestamps < calibration_end),
                "threshold": (timestamps >= threshold_start)
                & (timestamps < threshold_end),
                "test": timestamps >= test_start,
            }
        else:
            if "resource_eic" not in chunk.columns:
                raise RuntimeError(
                    "resource_eic column is required for resource held-out partitions."
                )
            resource_values = chunk["resource_eic"].astype("string")
            partition_masks = {
                "calibration": resource_values.isin(split_plan.calibration_resources),
                "threshold": resource_values.isin(split_plan.threshold_resources),
                "test": resource_values.isin(split_plan.test_split.test_resources),
            }
        for partition_name, partition_mask in partition_masks.items():
            if not bool(partition_mask.any()):
                continue
            partition_frame = chunk.loc[partition_mask].reset_index(drop=True)
            target = coerce_target(partition_frame, target_column=target_column).astype(
                np.int32, copy=False
            )
            features = np.asarray(transform_chunk(partition_frame), dtype=np.float32)
            observed_feature_count = features.shape[1]
            probabilities = np.asarray(predict_features(features), dtype=np.float64)
            if probabilities.shape != (len(partition_frame), class_count):
                raise RuntimeError(
                    f"Predictions for {partition_name} have shape {probabilities.shape}; "
                    f"expected {(len(partition_frame), class_count)}."
                )
            target_parts[partition_name].append(target.copy())
            probability_parts[partition_name].append(probabilities)

            if partition_name == "test":
                test_resources = partition_frame["resource_eic"].astype("string")
                test_resource_groups = (
                    partition_frame[RESOURCE_GROUP_ID_COLUMN].astype("string")
                    if RESOURCE_GROUP_ID_COLUMN in partition_frame.columns
                    else test_resources
                )
                if bool(test_resource_groups.isna().any()) or bool(
                    test_resource_groups.str.strip().eq("").any()
                ):
                    raise RuntimeError(
                        f"{RESOURCE_GROUP_ID_COLUMN} contains missing or blank values "
                        "in the final test partition."
                    )
                test_resource_parts.append(test_resources.to_numpy(dtype=object))
                test_resource_group_parts.append(
                    test_resource_groups.to_numpy(dtype=object)
                )
                test_timestamp_parts.append(
                    pd.DatetimeIndex(partition_frame["timestamp"])
                    .tz_convert(None)
                    .to_numpy(dtype="datetime64[ns]")
                )
                (
                    feature_reservoir,
                    feature_fill_counts,
                    feature_seen_counts,
                ) = (
                    _update_stratified_feature_reservoir(
                        feature_reservoir,
                        feature_fill_counts,
                        feature_seen_counts,
                        features,
                        target,
                        capacities=feature_capacities,
                        rngs=feature_rngs,
                    )
                )
            del partition_frame, target, features, probabilities
        del chunk
        gc.collect()

    for partition_name in ("calibration", "threshold", "test"):
        if not target_parts[partition_name]:
            raise RuntimeError(
                f"No {partition_name} rows were available for target '{target_column}'."
            )
    test_feature_sample, test_feature_sample_target = (
        _finalize_stratified_feature_reservoir(
            feature_reservoir,
            capacities=feature_capacities,
            fill_counts=feature_fill_counts,
            feature_count=observed_feature_count,
        )
    )
    return StreamingHeldoutPredictions(
        calibration_target=np.concatenate(target_parts["calibration"]),
        calibration_probabilities=np.vstack(probability_parts["calibration"]),
        threshold_target=np.concatenate(target_parts["threshold"]),
        threshold_probabilities=np.vstack(probability_parts["threshold"]),
        test_target=np.concatenate(target_parts["test"]),
        test_probabilities=np.vstack(probability_parts["test"]),
        test_feature_sample=test_feature_sample,
        test_feature_sample_target=test_feature_sample_target,
        test_resource_eic=np.concatenate(test_resource_parts),
        test_resource_group_id=np.concatenate(test_resource_group_parts),
        test_timestamp=np.concatenate(test_timestamp_parts),
    )


def _resource_partition_cache_path(
    input_path: Path,
    *,
    target_column: str,
    limit: int | None,
    cache_contract: Mapping[str, object],
) -> Path:
    cache_key = contract_digest(
        {
            "target_column": target_column,
            "limit": limit,
            "cache_contract": dict(cache_contract),
        }
    )[:16]
    return input_path.with_name(
        f"{input_path.name}.resource_partitions.{cache_key}.json"
    )


def _resource_partition_counts(resource_count: int) -> dict[str, int]:
    if resource_count < 4:
        raise RuntimeError(
            "At least four distinct resource groups are required for train, "
            "calibration, threshold, and test partitions."
        )
    nominal_test_count = resource_count * MODEL_TEST_FRACTION
    rounded_test_count = max(1, int(round(nominal_test_count)))
    minimum_count_floor = max(
        1,
        ceil((MIN_PAIRED_CLUSTER_COUNT - 1) / MODEL_TEST_FRACTION),
    )
    if (
        rounded_test_count < MIN_PAIRED_CLUSTER_COUNT
        and resource_count >= minimum_count_floor
    ):
        rounded_test_count = MIN_PAIRED_CLUSTER_COUNT
    counts = {
        "calibration": max(1, int(round(resource_count * MODEL_CALIBRATION_FRACTION))),
        "threshold": max(1, int(round(resource_count * MODEL_THRESHOLD_FRACTION))),
        "test": rounded_test_count,
    }
    while sum(counts.values()) >= resource_count:
        reducible_partition = next(
            (name for name in ("test", "threshold", "calibration") if counts[name] > 1),
            None,
        )
        if reducible_partition is None:
            raise RuntimeError(
                "Resource partitions leave no resources for model fitting."
            )
        counts[reducible_partition] -= 1
    counts["train"] = resource_count - sum(counts.values())
    return counts


def _normalize_resource_group_mapping(
    value: object,
    *,
    expected_resources: frozenset[str],
) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise RuntimeError("Cached resource-group metadata is invalid.")
    if any(
        resource is None or resource_group is None
        for resource, resource_group in value.items()
    ):
        raise RuntimeError("Cached resource-group metadata contains null IDs.")
    normalized = {
        str(resource): str(resource_group)
        for resource, resource_group in value.items()
    }
    if frozenset(normalized) != expected_resources:
        raise RuntimeError(
            "Cached resource-group metadata does not cover the indexed resources "
            "exactly."
        )
    blank_resources = sorted(
        resource
        for resource, resource_group in normalized.items()
        if not resource_group.strip()
    )
    if blank_resources:
        raise RuntimeError(
            "Cached resource-group metadata contains blank group IDs for resources: "
            f"{blank_resources[:10]}."
        )
    return normalized


def load_resource_group_mapping(
    *,
    input_parquet: str | Path,
    target_column: str,
    limit: int | None,
    chunk_rows: int,
) -> dict[str, str]:
    """Load the validated resource-to-split-group map for one target cohort."""

    metadata = load_parquet_split_metadata(
        input_parquet,
        target_column=target_column,
        limit=limit,
        batch_rows=chunk_rows,
    )
    cached_resources = metadata.get("resources")
    if not isinstance(cached_resources, list):
        raise RuntimeError(
            f"Cached resource metadata for '{target_column}' is invalid."
        )
    resources = frozenset(str(value) for value in cached_resources)
    return _normalize_resource_group_mapping(
        metadata.get("resource_group_by_resource"),
        expected_resources=resources,
    )


def resource_groups_for_resources(
    resources: frozenset[str],
    *,
    resource_group_by_resource: Mapping[str, str],
) -> frozenset[str]:
    """Return complete resource groups represented by an EIC-resource subset."""

    missing_resources = sorted(resources.difference(resource_group_by_resource))
    if missing_resources:
        raise RuntimeError(
            "Resource-group metadata is missing selected resources: "
            f"{missing_resources[:10]}."
        )
    members_by_group: dict[str, set[str]] = {}
    for resource, resource_group in resource_group_by_resource.items():
        members_by_group.setdefault(resource_group, set()).add(resource)
    selected_groups = frozenset(
        resource_group_by_resource[resource] for resource in resources
    )
    partial_groups = {
        resource_group: {
            "selected": sorted(resources.intersection(group_members)),
            "all": sorted(group_members),
        }
        for resource_group, group_members in members_by_group.items()
        if resource_group in selected_groups
        and resources.intersection(group_members) != group_members
    }
    if partial_groups:
        raise RuntimeError(
            "The selected resource subset splits one or more resource groups: "
            f"{partial_groups}."
        )
    return selected_groups


def _aggregate_resource_class_counts_by_group(
    resource_class_counts: Mapping[str, Mapping[str, int]],
    *,
    resource_group_by_resource: Mapping[str, str],
) -> dict[str, dict[str, int]]:
    grouped_counts: dict[str, dict[str, int]] = {}
    for resource, resource_group in resource_group_by_resource.items():
        counts = resource_class_counts.get(resource)
        if counts is None:
            raise RuntimeError(
                f"Resource class counts are missing resource '{resource}'."
            )
        accumulated = grouped_counts.setdefault(
            resource_group,
            {"rows": 0, "positives": 0, "negatives": 0},
        )
        for count_name in ("rows", "positives", "negatives"):
            accumulated[count_name] += int(counts[count_name])
    return grouped_counts


def _expand_resource_group_partitions(
    group_partitions: Mapping[str, frozenset[str]],
    *,
    resource_group_by_resource: Mapping[str, str],
) -> dict[str, frozenset[str]]:
    return {
        partition_name: frozenset(
            resource
            for resource, resource_group in resource_group_by_resource.items()
            if resource_group in partition_groups
        )
        for partition_name, partition_groups in group_partitions.items()
    }


def _validate_resource_groups_are_not_split(
    partitions: Mapping[str, frozenset[str]],
    *,
    resource_group_by_resource: Mapping[str, str],
) -> None:
    group_partition: dict[str, str] = {}
    for partition_name, partition_resources in partitions.items():
        for resource in partition_resources:
            resource_group = resource_group_by_resource[resource]
            previous_partition = group_partition.get(resource_group)
            if (
                previous_partition is not None
                and previous_partition != partition_name
            ):
                raise ValueError(
                    f"Resource group '{resource_group}' crosses resource partitions "
                    f"'{previous_partition}' and '{partition_name}'."
                )
            group_partition[resource_group] = partition_name


def load_resource_class_counts(
    *,
    input_parquet: str | Path,
    target_column: str,
    limit: int | None,
    chunk_rows: int,
) -> dict[str, dict[str, int]]:
    """Return validated per-resource binary target counts from split metadata."""

    metadata = load_parquet_split_metadata(
        input_parquet,
        target_column=target_column,
        limit=limit,
        batch_rows=chunk_rows,
    )
    raw_counts = metadata.get("resource_class_counts")
    if not isinstance(raw_counts, dict) or not raw_counts:
        raise RuntimeError(
            f"Cached resource class counts for '{target_column}' are invalid."
        )

    normalized: dict[str, dict[str, int]] = {}
    for resource_eic, raw_resource_counts in raw_counts.items():
        if not isinstance(raw_resource_counts, Mapping):
            raise RuntimeError(
                f"Cached class counts for resource '{resource_eic}' are invalid."
            )
        rows = int(raw_resource_counts.get("rows", -1))
        positives = int(raw_resource_counts.get("positives", -1))
        negatives = int(raw_resource_counts.get("negatives", -1))
        if (
            rows <= 0
            or positives < 0
            or negatives < 0
            or positives + negatives != rows
        ):
            raise RuntimeError(
                f"Cached class counts for resource '{resource_eic}' are inconsistent: "
                f"rows={rows}, positives={positives}, negatives={negatives}."
            )
        normalized[str(resource_eic)] = {
            "rows": rows,
            "positives": positives,
            "negatives": negatives,
        }
    return normalized


def summarize_resource_partition_class_counts(
    partitions: Mapping[str, frozenset[str]],
    *,
    resource_class_counts: Mapping[str, Mapping[str, int]],
) -> dict[str, dict[str, int]]:
    """Aggregate resource-level binary target counts for named partitions."""

    summaries: dict[str, dict[str, int]] = {}
    for partition_name, partition_resources in partitions.items():
        missing_resources = sorted(
            resource
            for resource in partition_resources
            if resource not in resource_class_counts
        )
        if missing_resources:
            raise RuntimeError(
                f"Resource class counts are missing {partition_name!r} resources: "
                f"{missing_resources[:10]}."
            )
        rows = sum(
            int(resource_class_counts[resource]["rows"])
            for resource in partition_resources
        )
        positives = sum(
            int(resource_class_counts[resource]["positives"])
            for resource in partition_resources
        )
        negatives = sum(
            int(resource_class_counts[resource]["negatives"])
            for resource in partition_resources
        )
        summaries[partition_name] = {
            "resources": len(partition_resources),
            "rows": rows,
            "positives": positives,
            "negatives": negatives,
        }
    return summaries


def _validate_resource_partition_class_coverage(
    partition_class_counts: Mapping[str, Mapping[str, int]],
    *,
    target_column: str,
) -> None:
    invalid_partitions = {
        name: dict(counts)
        for name, counts in partition_class_counts.items()
        if int(counts["positives"]) <= 0 or int(counts["negatives"]) <= 0
    }
    if invalid_partitions:
        raise RuntimeError(
            f"Resource partitions for '{target_column}' must contain both target "
            f"classes; invalid partitions: {invalid_partitions}."
        )


def partition_resources_with_class_coverage(
    resources: frozenset[str],
    *,
    partition_counts: Mapping[str, int],
    resource_class_counts: Mapping[str, Mapping[str, int]],
    target_column: str,
    random_state: int = RESOURCE_PARTITION_RANDOM_STATE,
    max_attempts: int = RESOURCE_PARTITION_MAX_SHUFFLE_ATTEMPTS,
    require_class_coverage: bool = True,
) -> tuple[dict[str, frozenset[str]], dict[str, dict[str, int]], int]:
    """Create one deterministic target-blind resource split and preflight its classes."""

    if max_attempts != 1:
        raise ValueError(
            "Resource partitioning permits exactly one target-blind seeded shuffle; "
            "outcome-conditioned retries are not allowed."
        )
    normalized_counts = {
        str(name): int(count) for name, count in partition_counts.items()
    }
    if not normalized_counts or any(count <= 0 for count in normalized_counts.values()):
        raise ValueError("Every resource partition must request at least one resource.")
    if sum(normalized_counts.values()) != len(resources):
        raise ValueError(
            "Resource partition counts must cover the provided resources exactly."
        )

    missing_resources = sorted(resources - frozenset(resource_class_counts))
    if missing_resources:
        raise RuntimeError(
            f"Resource class counts are missing resources: {missing_resources[:10]}."
        )
    required_groups = len(normalized_counts)
    positive_resources = sum(
        int(resource_class_counts[resource]["positives"]) > 0
        for resource in resources
    )
    negative_resources = sum(
        int(resource_class_counts[resource]["negatives"]) > 0
        for resource in resources
    )
    if require_class_coverage and (
        positive_resources < required_groups or negative_resources < required_groups
    ):
        raise RuntimeError(
            f"Cannot create {required_groups} class-complete resource partitions for "
            f"'{target_column}': positive-bearing resources={positive_resources}, "
            f"negative-bearing resources={negative_resources}."
        )

    shuffled_resources = np.array(sorted(resources), dtype=object)
    np.random.default_rng(random_state).shuffle(shuffled_resources)
    partitions: dict[str, frozenset[str]] = {}
    offset = 0
    for partition_name, partition_count in normalized_counts.items():
        partition_end = offset + partition_count
        partitions[partition_name] = frozenset(
            str(resource) for resource in shuffled_resources[offset:partition_end]
        )
        offset = partition_end
    partition_class_counts = summarize_resource_partition_class_counts(
        partitions,
        resource_class_counts=resource_class_counts,
    )
    if require_class_coverage:
        _validate_resource_partition_class_coverage(
            partition_class_counts,
            target_column=target_column,
        )
    return partitions, partition_class_counts, 0


def partition_resources_by_group_with_class_coverage(
    resources: frozenset[str],
    *,
    group_partition_counts: Mapping[str, int],
    resource_class_counts: Mapping[str, Mapping[str, int]],
    resource_group_by_resource: Mapping[str, str],
    target_column: str,
    random_state: int = RESOURCE_PARTITION_RANDOM_STATE,
    require_class_coverage: bool = True,
) -> tuple[
    dict[str, frozenset[str]],
    dict[str, frozenset[str]],
    dict[str, dict[str, int]],
    dict[str, dict[str, int]],
    int,
]:
    """Partition complete groups once, then expand them to resource-ID sets."""

    resource_groups = resource_groups_for_resources(
        resources,
        resource_group_by_resource=resource_group_by_resource,
    )
    selected_group_mapping = {
        resource: resource_group_by_resource[resource] for resource in resources
    }
    resource_group_class_counts = _aggregate_resource_class_counts_by_group(
        resource_class_counts,
        resource_group_by_resource=selected_group_mapping,
    )
    group_partitions, group_partition_class_counts, shuffle_attempt = (
        partition_resources_with_class_coverage(
            resource_groups,
            partition_counts=group_partition_counts,
            resource_class_counts=resource_group_class_counts,
            target_column=target_column,
            random_state=random_state,
            require_class_coverage=require_class_coverage,
        )
    )
    partitions = _expand_resource_group_partitions(
        group_partitions,
        resource_group_by_resource=selected_group_mapping,
    )
    if any(not partition_resources for partition_resources in partitions.values()):
        raise RuntimeError("A grouped resource partition expanded to no resources.")
    assigned_resources = frozenset().union(*partitions.values())
    if assigned_resources != resources:
        raise RuntimeError(
            "Grouped resource partitions do not cover the selected resources exactly."
        )
    partition_items = tuple(partitions.items())
    for index, (partition_name, partition_resources) in enumerate(partition_items):
        for other_name, other_resources in partition_items[index + 1 :]:
            if partition_resources.intersection(other_resources):
                raise RuntimeError(
                    "Grouped resource partitions are not disjoint: "
                    f"'{partition_name}' and '{other_name}'."
                )
    _validate_resource_groups_are_not_split(
        partitions,
        resource_group_by_resource=selected_group_mapping,
    )
    partition_class_counts = summarize_resource_partition_class_counts(
        partitions,
        resource_class_counts=resource_class_counts,
    )
    if require_class_coverage:
        _validate_resource_partition_class_coverage(
            partition_class_counts,
            target_column=target_column,
        )
    return (
        partitions,
        group_partitions,
        partition_class_counts,
        group_partition_class_counts,
        shuffle_attempt,
    )


def _load_or_create_resource_partitions(
    *,
    input_parquet: str | Path,
    target_column: str,
    limit: int | None,
    chunk_rows: int,
    random_state: int = RESOURCE_PARTITION_RANDOM_STATE,
    require_class_coverage: bool = True,
) -> dict[str, frozenset[str]]:
    """Return a deterministic group split expanded to disjoint resource-ID sets."""

    input_path = resolve_project_path(input_parquet)
    metadata = load_parquet_split_metadata(
        input_path,
        target_column=target_column,
        limit=limit,
        batch_rows=chunk_rows,
    )
    cached_resources = metadata.get("resources")
    if not isinstance(cached_resources, list):
        raise RuntimeError(
            f"Cached resource metadata for '{target_column}' is invalid."
        )
    resources = frozenset(str(value) for value in cached_resources)
    resource_group_by_resource = _normalize_resource_group_mapping(
        metadata.get("resource_group_by_resource"),
        expected_resources=resources,
    )
    resource_groups = resource_groups_for_resources(
        resources,
        resource_group_by_resource=resource_group_by_resource,
    )
    counts = _resource_partition_counts(len(resource_groups))
    resource_class_counts = load_resource_class_counts(
        input_parquet=input_path,
        target_column=target_column,
        limit=limit,
        chunk_rows=chunk_rows,
    )
    cache_contract: dict[str, object] = {
        "version": RESOURCE_PARTITION_CACHE_VERSION,
        "input_signature": metadata.get("input_signature"),
        "target_column": target_column,
        "limit": limit,
        "resources": sorted(resources),
        "resource_group_source": metadata.get("resource_group_source"),
        "resource_group_by_resource": dict(sorted(resource_group_by_resource.items())),
        "resource_groups": sorted(resource_groups),
        "random_state": int(random_state),
        "partition_policy": (
            "target_blind_seeded_resource_group_shuffle_attempt_0"
        ),
        "partition_count_policy": (
            "rounded_nominal_with_eight_cluster_floor_at_one_cluster_shortfall"
        ),
        "required_test_cluster_count": MIN_PAIRED_CLUSTER_COUNT,
        "partition_counts": dict(counts),
        "train_fraction": MODEL_TRAIN_FRACTION,
        "calibration_fraction": MODEL_CALIBRATION_FRACTION,
        "threshold_fraction": MODEL_THRESHOLD_FRACTION,
        "test_fraction": MODEL_TEST_FRACTION,
    }
    cache_path = _resource_partition_cache_path(
        input_path,
        target_column=target_column,
        limit=limit,
        cache_contract=cache_contract,
    )
    if cache_path.is_file():
        try:
            with cache_path.open(encoding="utf-8") as file:
                cached = json.load(file)
            if (
                isinstance(cached, dict)
                and cached.get("contract") == cache_contract
                and isinstance(cached.get("partitions"), dict)
            ):
                partitions = validate_resource_partitions(
                    cached["partitions"],
                    expected_resources=resources,
                )
                _validate_resource_groups_are_not_split(
                    partitions,
                    resource_group_by_resource=resource_group_by_resource,
                )
                cached_group_counts = {
                    partition_name: len(
                        resource_groups_for_resources(
                            partition_resources,
                            resource_group_by_resource=resource_group_by_resource,
                        )
                    )
                    for partition_name, partition_resources in partitions.items()
                }
                if cached_group_counts != counts:
                    raise RuntimeError(
                        "Cached resource-group partition counts do not match the "
                        f"current allocation contract: cached={cached_group_counts}, "
                        f"expected={counts}."
                    )
                partition_class_counts = summarize_resource_partition_class_counts(
                    partitions,
                    resource_class_counts=resource_class_counts,
                )
                if require_class_coverage:
                    _validate_resource_partition_class_coverage(
                        partition_class_counts,
                        target_column=target_column,
                    )
                LOGGER.info("Reusing cached resource partitions from %s", cache_path)
                LOGGER.info(
                    "Resource target counts for %s: %s",
                    target_column,
                    partition_class_counts,
                )
                return partitions
        except (
            OSError,
            RuntimeError,
            TypeError,
            ValueError,
            json.JSONDecodeError,
        ) as exc:
            LOGGER.warning(
                "Ignoring invalid resource partition cache %s: %s", cache_path, exc
            )

    (
        partitions,
        group_partitions,
        partition_class_counts,
        group_partition_class_counts,
        shuffle_attempt,
    ) = partition_resources_by_group_with_class_coverage(
        resources,
        group_partition_counts={
            "train": counts["train"],
            "calibration": counts["calibration"],
            "threshold": counts["threshold"],
            "test": counts["test"],
        },
        resource_class_counts=resource_class_counts,
        resource_group_by_resource=resource_group_by_resource,
        target_column=target_column,
        random_state=random_state,
        require_class_coverage=require_class_coverage,
    )
    partitions = validate_resource_partitions(
        partitions,
        expected_resources=resources,
    )
    _validate_resource_groups_are_not_split(
        partitions,
        resource_group_by_resource=resource_group_by_resource,
    )
    temporary_path = cache_path.with_suffix(f"{cache_path.suffix}.tmp")
    temporary_path.unlink(missing_ok=True)
    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "contract": cache_contract,
                "partitions": {
                    name: sorted(partition_resources)
                    for name, partition_resources in partitions.items()
                },
                "resource_group_partitions": {
                    name: sorted(partition_groups)
                    for name, partition_groups in group_partitions.items()
                },
                "target_class_counts": partition_class_counts,
                "resource_group_target_class_counts": group_partition_class_counts,
                "shuffle_attempt": shuffle_attempt,
            },
            file,
            indent=2,
        )
    temporary_path.replace(cache_path)
    LOGGER.info("Cached resource partitions at %s", cache_path)
    LOGGER.info(
        "Resource target counts for %s: %s",
        target_column,
        partition_class_counts,
    )
    return partitions


def _iter_resource_partition_chunks(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    split_partition: Literal["train", "test"],
    chunk_rows: int,
    include_all_targets: bool,
    allowed_feature_columns: Iterable[str] | None,
) -> Iterator[pd.DataFrame]:
    if not split.test_resources:
        raise ValueError("test_resources are required for a resource_eic split.")

    for chunk in iter_outage_parquet_frame_batches(
        input_parquet=input_parquet,
        target_column=target_column,
        limit=split.source_row_limit,
        batch_rows=chunk_rows,
        include_all_targets=include_all_targets,
        allowed_feature_columns=allowed_feature_columns,
    ):
        if "resource_eic" not in chunk.columns:
            raise RuntimeError(
                "resource_eic column is required for a resource_eic split."
            )
        resource_values = chunk["resource_eic"].astype("string")
        in_test = resource_values.isin(split.test_resources)
        partition_mask = ~in_test if split_partition == "train" else in_test
        if bool(partition_mask.any()):
            yield chunk.loc[partition_mask].copy()


def _sort_tuning_frame(frame: pd.DataFrame) -> pd.DataFrame:
    sort_columns = [
        column for column in ("timestamp", "resource_eic") if column in frame.columns
    ]
    if sort_columns:
        return frame.sort_values(sort_columns, kind="mergesort").reset_index(drop=True)
    return frame.reset_index(drop=True)


def _update_frame_reservoir(
    reservoir: pd.DataFrame | None,
    frame: pd.DataFrame,
    *,
    max_rows: int,
    rng: np.random.Generator,
) -> pd.DataFrame | None:
    if max_rows <= 0 or frame.empty:
        return reservoir
    keyed_frame = frame.copy()
    keyed_frame[OPTUNA_SAMPLE_KEY_COLUMN] = rng.random(len(keyed_frame))
    combined = (
        keyed_frame
        if reservoir is None
        else pd.concat([reservoir, keyed_frame], ignore_index=True)
    )
    if len(combined) > max_rows:
        combined = combined.nsmallest(max_rows, OPTUNA_SAMPLE_KEY_COLUMN)
    return combined.reset_index(drop=True)


def _drop_sample_key(frame: pd.DataFrame | None) -> pd.DataFrame:
    if frame is None:
        return pd.DataFrame()
    if OPTUNA_SAMPLE_KEY_COLUMN not in frame.columns:
        return frame.reset_index(drop=True)
    return frame.drop(columns=[OPTUNA_SAMPLE_KEY_COLUMN]).reset_index(drop=True)


def _case_control_sample_sizes(
    *,
    positive_count: int,
    negative_count: int,
    max_rows: int | None,
) -> tuple[int, int]:
    if positive_count <= 0:
        return 0, 0
    case_control_negative_count = min(
        negative_count,
        CASE_CONTROL_NEGATIVES_PER_POSITIVE * positive_count,
    )
    case_control_rows = positive_count + case_control_negative_count
    if max_rows is None or case_control_rows <= max_rows:
        return positive_count, case_control_negative_count
    if max_rows <= 0:
        raise ValueError("max_rows must be positive when provided.")

    positive_rows = max_rows * positive_count // case_control_rows
    negative_rows = max_rows * case_control_negative_count // case_control_rows
    remaining_rows = max_rows - positive_rows - negative_rows
    if remaining_rows:
        positive_remainder = max_rows * positive_count % case_control_rows
        negative_remainder = max_rows * case_control_negative_count % case_control_rows
        if positive_remainder >= negative_remainder:
            positive_rows += remaining_rows
        else:
            negative_rows += remaining_rows
    if positive_rows == 0:
        positive_rows = 1
        negative_rows = max(0, negative_rows - 1)
    return positive_rows, negative_rows


def _negative_sampling_strata(
    chunk: pd.DataFrame,
    target: np.ndarray,
) -> pd.MultiIndex:
    """Return UTC year-quarter and resource-group strata for negative rows."""

    negative_mask = target != 1
    if not bool(negative_mask.any()):
        return pd.MultiIndex.from_arrays(
            [[], [], []],
            names=["utc_year", "quarter", "resource_group"],
        )
    if "timestamp" not in chunk.columns:
        raise RuntimeError(
            "timestamp is required for stratified Optuna case-control sampling."
        )
    resource_column = (
        RESOURCE_GROUP_ID_COLUMN
        if RESOURCE_GROUP_ID_COLUMN in chunk.columns
        else "resource_eic"
    )
    if resource_column not in chunk.columns:
        raise RuntimeError(
            "resource_group_id or resource_eic is required for stratified "
            "Optuna case-control sampling."
        )

    negative_frame = chunk.loc[negative_mask]
    groups = negative_frame[resource_column].astype("string")
    if bool(groups.isna().any()) or bool(groups.str.strip().eq("").any()):
        raise RuntimeError(
            f"{resource_column} contains missing or blank values in the Optuna "
            "training window."
        )
    timestamps = pd.to_datetime(
        negative_frame["timestamp"],
        utc=True,
        errors="raise",
    )
    return pd.MultiIndex.from_arrays(
        [
            timestamps.dt.year.to_numpy(dtype=np.int32),
            timestamps.dt.quarter.to_numpy(dtype=np.int8),
            groups.astype(str).to_numpy(),
        ],
        names=["utc_year", "quarter", "resource_group"],
    )


def _proportional_stratum_capacities(
    stratum_counts: Mapping[tuple[int, int, str], int],
    *,
    sample_rows: int,
    random_state: int = CASE_CONTROL_SELECTION_RANDOM_STATE,
) -> dict[tuple[int, int, str], int]:
    """Allocate rows proportionally with seeded largest-remainder ties."""

    if sample_rows < 0:
        raise ValueError("sample_rows must be non-negative.")
    normalized_counts = {
        key: int(count) for key, count in stratum_counts.items() if int(count) > 0
    }
    total_rows = sum(normalized_counts.values())
    if sample_rows > total_rows:
        raise ValueError("sample_rows cannot exceed the available stratum rows.")
    if total_rows == 0:
        return {}
    if sample_rows == total_rows:
        return dict(normalized_counts)

    capacities = {
        key: sample_rows * count // total_rows
        for key, count in normalized_counts.items()
    }
    remainders = {
        key: sample_rows * count % total_rows
        for key, count in normalized_counts.items()
    }
    remaining_rows = sample_rows - sum(capacities.values())
    ranked_strata = sorted(
        normalized_counts,
        key=lambda key: (
            -remainders[key],
            _stratum_random_state(random_state, key),
        ),
    )
    for key in ranked_strata[:remaining_rows]:
        capacities[key] += 1
    return capacities


def _stratum_random_state(
    random_state: int,
    stratum: tuple[int, int, str],
) -> int:
    payload = {
        "random_state": int(random_state),
        "utc_year": stratum[0],
        "quarter": stratum[1],
        "resource_group": stratum[2],
    }
    return int(contract_digest(payload)[:16], 16)


def _update_position_reservoir(
    reservoir: np.ndarray | None,
    fill_count: int,
    seen_count: int,
    positions: np.ndarray,
    *,
    max_rows: int,
    rng: np.random.Generator,
) -> tuple[np.ndarray | None, int, int]:
    if max_rows <= 0 or positions.size == 0:
        return reservoir, fill_count, seen_count + int(positions.size)
    if reservoir is None:
        reservoir = np.empty(max_rows, dtype=np.int64)

    offset = 0
    if fill_count < max_rows:
        take_count = min(max_rows - fill_count, int(positions.size))
        reservoir[fill_count : fill_count + take_count] = positions[:take_count]
        fill_count += take_count
        offset = take_count

    remaining = positions[offset:]
    if remaining.size > 0:
        item_indexes = np.arange(
            seen_count + offset + 1, seen_count + int(positions.size) + 1
        )
        slots = rng.integers(0, item_indexes)
        replace_mask = slots < max_rows
        if bool(replace_mask.any()):
            reservoir[slots[replace_mask]] = remaining[replace_mask]

    return reservoir, fill_count, seen_count + int(positions.size)


def _count_partition_classes(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    split_partition: Literal["train", "test"],
    chunk_rows: int,
    partition_limit: int | None,
    include_all_targets: bool,
    allowed_feature_columns: Iterable[str] | None,
    negative_stratification: str | None,
) -> tuple[int, int, dict[tuple[int, int, str], int]]:
    if negative_stratification not in {
        None,
        OPTUNA_CASE_CONTROL_NEGATIVE_STRATIFICATION,
    }:
        raise ValueError(
            f"Unsupported negative stratification: {negative_stratification!r}."
        )
    positive_count = 0
    negative_count = 0
    negative_stratum_counts: dict[tuple[int, int, str], int] = {}
    for chunk in iter_streaming_partition_chunks(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition=split_partition,
        chunk_rows=chunk_rows,
        partition_limit=partition_limit,
        include_all_targets=include_all_targets,
        allowed_feature_columns=allowed_feature_columns,
    ):
        target = coerce_target(chunk, target_column=target_column).astype(
            int, copy=False
        )
        positives = int(np.count_nonzero(target == 1))
        positive_count += positives
        negative_count += len(chunk) - positives
        if negative_stratification is not None:
            strata = _negative_sampling_strata(chunk, target)
            codes, unique_strata = pd.factorize(strata, sort=False)
            counts = np.bincount(codes, minlength=len(unique_strata))
            for raw_key, count in zip(unique_strata.tolist(), counts, strict=True):
                key = (int(raw_key[0]), int(raw_key[1]), str(raw_key[2]))
                negative_stratum_counts[key] = negative_stratum_counts.get(
                    key, 0
                ) + int(count)
        del chunk, target
        gc.collect()
    return positive_count, negative_count, negative_stratum_counts


def _select_case_control_partition_positions(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    split_partition: Literal["train", "test"],
    chunk_rows: int,
    partition_limit: int | None,
    include_all_targets: bool,
    allowed_feature_columns: Iterable[str] | None,
    max_rows: int | None,
    random_state: int,
    negative_stratification: str | None,
) -> tuple[np.ndarray, dict[str, int]]:
    positive_count, negative_count, negative_stratum_counts = _count_partition_classes(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition=split_partition,
        chunk_rows=chunk_rows,
        partition_limit=partition_limit,
        include_all_targets=include_all_targets,
        allowed_feature_columns=allowed_feature_columns,
        negative_stratification=negative_stratification,
    )
    positive_rows, negative_rows = _case_control_sample_sizes(
        positive_count=positive_count,
        negative_count=negative_count,
        max_rows=max_rows,
    )
    negative_stratum_capacities = (
        _proportional_stratum_capacities(
            negative_stratum_counts,
            sample_rows=negative_rows,
            random_state=random_state,
        )
        if negative_stratification is not None
        else {}
    )
    zero_quota_negative_strata = sum(
        capacity == 0 for capacity in negative_stratum_capacities.values()
    )
    if zero_quota_negative_strata:
        LOGGER.warning(
            "%s of %s negative Optuna strata receive a zero-row proportional "
            "quota for %s.",
            zero_quota_negative_strata,
            len(negative_stratum_capacities),
            target_column,
        )
    if positive_rows == 0:
        return np.empty(0, dtype=np.int64), {
            "source_positives": positive_count,
            "source_negatives": negative_count,
            "selected_positives": 0,
            "selected_negatives": 0,
            "selected_rows": 0,
            "source_negative_strata": len(negative_stratum_counts),
            "selected_negative_strata": 0,
            "zero_quota_negative_strata": zero_quota_negative_strata,
        }

    rng = np.random.default_rng(random_state)
    positive_reservoir: np.ndarray | None = None
    negative_reservoir: np.ndarray | None = None
    negative_stratum_reservoirs: dict[tuple[int, int, str], np.ndarray | None] = {}
    negative_stratum_fill: dict[tuple[int, int, str], int] = {}
    negative_stratum_seen: dict[tuple[int, int, str], int] = {}
    negative_stratum_rngs: dict[tuple[int, int, str], np.random.Generator] = {}
    positive_fill = 0
    negative_fill = 0
    positive_seen = 0
    negative_seen = 0
    row_offset = 0
    for chunk in iter_streaming_partition_chunks(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition=split_partition,
        chunk_rows=chunk_rows,
        partition_limit=partition_limit,
        include_all_targets=include_all_targets,
        allowed_feature_columns=allowed_feature_columns,
    ):
        target = coerce_target(chunk, target_column=target_column).astype(
            int, copy=False
        )
        positions = np.arange(row_offset, row_offset + len(chunk), dtype=np.int64)
        positive_positions = positions[target == 1]
        negative_positions = positions[target != 1]
        positive_reservoir, positive_fill, positive_seen = _update_position_reservoir(
            positive_reservoir,
            positive_fill,
            positive_seen,
            positive_positions,
            max_rows=positive_rows,
            rng=rng,
        )
        if negative_stratification is None:
            negative_reservoir, negative_fill, negative_seen = (
                _update_position_reservoir(
                    negative_reservoir,
                    negative_fill,
                    negative_seen,
                    negative_positions,
                    max_rows=negative_rows,
                    rng=rng,
                )
            )
        elif negative_positions.size:
            strata = _negative_sampling_strata(chunk, target)
            codes, unique_strata = pd.factorize(strata, sort=False)
            for code, raw_key in enumerate(unique_strata.tolist()):
                key = (int(raw_key[0]), int(raw_key[1]), str(raw_key[2]))
                capacity = negative_stratum_capacities[key]
                stratum_positions = negative_positions[codes == code]
                stratum_rng = negative_stratum_rngs.get(key)
                if stratum_rng is None:
                    stratum_rng = np.random.default_rng(
                        _stratum_random_state(random_state, key)
                    )
                    negative_stratum_rngs[key] = stratum_rng
                (
                    negative_stratum_reservoirs[key],
                    negative_stratum_fill[key],
                    negative_stratum_seen[key],
                ) = _update_position_reservoir(
                    negative_stratum_reservoirs.get(key),
                    negative_stratum_fill.get(key, 0),
                    negative_stratum_seen.get(key, 0),
                    stratum_positions,
                    max_rows=capacity,
                    rng=stratum_rng,
                )
        row_offset += len(chunk)
        del chunk, target, positions, positive_positions, negative_positions
        gc.collect()

    selected_parts = []
    if positive_reservoir is not None:
        selected_parts.append(positive_reservoir[:positive_fill])
    if negative_reservoir is not None:
        selected_parts.append(negative_reservoir[:negative_fill])
    for key in sorted(negative_stratum_reservoirs):
        reservoir = negative_stratum_reservoirs[key]
        fill_count = negative_stratum_fill[key]
        if reservoir is not None and fill_count:
            selected_parts.append(reservoir[:fill_count])
    if negative_stratification is not None:
        negative_fill = sum(negative_stratum_fill.values())
    selected_positions = (
        np.sort(np.concatenate(selected_parts))
        if selected_parts
        else np.empty(0, dtype=np.int64)
    )
    return selected_positions, {
        "source_positives": positive_count,
        "source_negatives": negative_count,
        "selected_positives": positive_fill,
        "selected_negatives": negative_fill,
        "selected_rows": int(selected_positions.size),
        "source_negative_strata": len(negative_stratum_counts),
        "selected_negative_strata": sum(
            fill_count > 0 for fill_count in negative_stratum_fill.values()
        ),
        "zero_quota_negative_strata": zero_quota_negative_strata,
    }


def _load_reservoir_tuning_frame(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None,
    max_rows: int,
    allowed_feature_columns: Iterable[str] | None,
    random_state: int = 42,
) -> pd.DataFrame:
    if max_rows <= 0:
        raise ValueError("max_rows must be positive for reservoir Optuna sampling.")

    rng = np.random.default_rng(random_state)
    reservoir: pd.DataFrame | None = None
    row_count = 0
    for chunk in iter_streaming_partition_chunks(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition="train",
        chunk_rows=chunk_rows,
        partition_limit=train_limit,
        include_all_targets=False,
        allowed_feature_columns=allowed_feature_columns,
    ):
        row_count += len(chunk)
        reservoir = _update_frame_reservoir(
            reservoir, chunk, max_rows=max_rows, rng=rng
        )
        del chunk
        gc.collect()

    sampled_frame = _drop_sample_key(reservoir)
    if sampled_frame.empty:
        raise RuntimeError(f"No tuning rows could be sampled for '{target_column}'.")
    LOGGER.info(
        "Reservoir tuning sample for %s: %s rows from %s train rows",
        target_column,
        len(sampled_frame),
        row_count,
    )
    return _sort_tuning_frame(sampled_frame)
