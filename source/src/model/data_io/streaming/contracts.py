"""Immutable streaming split contracts and serialization helpers."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from model.data_io.contracts import DEFAULT_TEST_FRACTION
from model.data_io.preprocessing import FeaturePreprocessor

SPLIT_STRATEGY_TIME = "time"
SPLIT_STRATEGY_RESOURCE_EIC = "resource_eic"
SPLIT_STRATEGY_CHOICES = (SPLIT_STRATEGY_TIME, SPLIT_STRATEGY_RESOURCE_EIC)
SPLIT_PARTITIONS = ("train", "test")
CASE_CONTROL_NEGATIVES_PER_POSITIVE = 9
CASE_CONTROL_SAMPLING_STRATEGY = "case_control_1_to_9"
CASE_CONTROL_SELECTION_RANDOM_STATE = 42
OPTUNA_SAMPLING_STRATEGIES = ("head", "reservoir")
OPTUNA_SAMPLE_KEY_COLUMN = "__optuna_sample_key"
OPTUNA_TUNING_SAMPLING_CONTRACT_VERSION = 3
OPTUNA_SELECTION_CONTRACT_VERSION = 2
OPTUNA_CASE_CONTROL_SAMPLING_ORDER = "case_control_before_row_cap_v1"
OPTUNA_CASE_CONTROL_NEGATIVE_STRATIFICATION = (
    "utc_year_quarter_x_resource_group_proportional_v1"
)
OPTUNA_CASE_CONTROL_STRATUM_ALLOCATION = "largest_remainder_seeded_ties_no_minimum_v1"
OPTUNA_VALIDATION_CLASS_POLICY = "natural_target_agnostic_v1"
OPTUNA_SELECTION_POLICY = "disjoint_search_then_top_k_confirmation_v1"
OPTUNA_SEARCH_VALIDATION_TIME_SHARE = 0.25
OPTUNA_OBJECTIVE_METRIC = "average_precision"
OPTUNA_OBJECTIVE_DIRECTION = "maximize"
DEFAULT_SMOKE_TEST_ROW_LIMIT = 500_000
MODEL_TRAIN_FRACTION = 0.6
MODEL_CALIBRATION_FRACTION = 0.1
MODEL_THRESHOLD_FRACTION = 0.1
MODEL_TEST_FRACTION = DEFAULT_TEST_FRACTION
MODEL_OPTUNA_VALIDATION_FRACTION = 0.2
RESOURCE_PARTITION_CACHE_VERSION = 6
RESOURCE_PARTITION_RANDOM_STATE = 42
MODEL_INTERNAL_VALIDATION_RESOURCE_RANDOM_STATE = 42
RESOURCE_PARTITION_MAX_SHUFFLE_ATTEMPTS = 1
STREAMING_SPLIT_CONTRACT_VERSION = 1
STREAMING_SPLIT_PLAN_CONTRACT_VERSION = 2


def optuna_search_early_stopping_metric(
    *,
    class_count: int,
) -> str:
    """Return the AP-aligned LightGBM metric for the fixed Optuna protocol."""

    if class_count <= 0:
        raise ValueError("class_count must be positive.")
    if class_count != 2:
        raise ValueError(
            "Average-precision early stopping requires binary classification."
        )
    return OPTUNA_OBJECTIVE_METRIC


def build_optuna_tuning_sampling_contract(
    *,
    split_strategy: str,
    training_sampling_strategy: str | None,
    frame_sampling_strategy: str,
    class_count: int,
) -> dict[str, object]:
    """Describe the class and row-selection policies for cached Optuna frames."""

    if split_strategy not in SPLIT_STRATEGY_CHOICES:
        valid_values = ", ".join(SPLIT_STRATEGY_CHOICES)
        raise ValueError(f"split_strategy must be one of: {valid_values}.")
    if frame_sampling_strategy not in OPTUNA_SAMPLING_STRATEGIES:
        valid_values = ", ".join(OPTUNA_SAMPLING_STRATEGIES)
        raise ValueError(f"frame_sampling_strategy must be one of: {valid_values}.")
    if class_count <= 0:
        raise ValueError("class_count must be positive.")

    case_control_preloaded = (
        split_strategy == SPLIT_STRATEGY_TIME
        and training_sampling_strategy == CASE_CONTROL_SAMPLING_STRATEGY
        and class_count == 2
    )
    return {
        "version": OPTUNA_TUNING_SAMPLING_CONTRACT_VERSION,
        "class_count": class_count,
        "training_class_policy": training_sampling_strategy,
        "training_frame_pre_sampled": case_control_preloaded,
        "training_sampling_order": (
            OPTUNA_CASE_CONTROL_SAMPLING_ORDER
            if case_control_preloaded
            else "row_cap_before_optimizer_sampling_v1"
        ),
        "training_row_selection": (
            "stratified_reservoir_v1"
            if case_control_preloaded
            else frame_sampling_strategy
        ),
        "case_control_negatives_per_positive": (
            CASE_CONTROL_NEGATIVES_PER_POSITIVE if case_control_preloaded else None
        ),
        "negative_stratification": (
            OPTUNA_CASE_CONTROL_NEGATIVE_STRATIFICATION
            if case_control_preloaded
            else None
        ),
        "negative_stratum_allocation": (
            OPTUNA_CASE_CONTROL_STRATUM_ALLOCATION if case_control_preloaded else None
        ),
        "resource_group_fallback": (
            "resource_eic_only_when_resource_group_id_absent"
            if case_control_preloaded
            else None
        ),
        "training_selection_random_state": CASE_CONTROL_SELECTION_RANDOM_STATE,
        "row_budget_policy": "independent_train_search_confirmation_caps_v2",
        "validation_class_policy": OPTUNA_VALIDATION_CLASS_POLICY,
        "search_validation_row_selection": frame_sampling_strategy,
        "confirmation_validation_row_selection": frame_sampling_strategy,
        "validation_selection_random_state": CASE_CONTROL_SELECTION_RANDOM_STATE,
    }


def build_optuna_selection_contract(
    *,
    split_strategy: str,
    training_sampling_strategy: str | None,
    frame_sampling_strategy: str,
    class_count: int,
    n_trials: int,
    timeout_seconds: int | None,
    early_stopping_rounds: int,
    training_rows: int | None,
    search_validation_rows: int | None,
    confirmation_validation_rows: int | None,
    confirmation_top_k: int,
    min_precision: float,
    min_true_positives: int,
    min_predicted_positives: int,
    search_space_version: int,
) -> dict[str, object]:
    """Describe the complete two-stage Optuna model-selection contract."""

    if split_strategy != SPLIT_STRATEGY_TIME:
        raise ValueError("Two-stage Optuna selection requires split_strategy='time'.")
    if n_trials <= 0:
        raise ValueError("n_trials must be positive.")
    if timeout_seconds is not None and timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive when provided.")
    if early_stopping_rounds <= 0:
        raise ValueError("early_stopping_rounds must be positive.")
    for name, value in (
        ("training_rows", training_rows),
        ("search_validation_rows", search_validation_rows),
        ("confirmation_validation_rows", confirmation_validation_rows),
    ):
        if value is not None and value <= 0:
            raise ValueError(f"{name} must be positive when bounded.")
    if confirmation_top_k <= 0:
        raise ValueError("confirmation_top_k must be positive.")
    if not 0.0 <= min_precision <= 1.0:
        raise ValueError("min_precision must be between 0.0 and 1.0.")
    if min_true_positives < 0 or min_predicted_positives < 0:
        raise ValueError("Optuna minimum-count constraints must be non-negative.")
    if search_space_version <= 0:
        raise ValueError("search_space_version must be positive.")

    search_early_stopping_metric = optuna_search_early_stopping_metric(
        class_count=class_count,
    )
    # Preserve the v2 payload exactly so existing AP studies and tuning caches
    # remain valid after removing objective configurability.
    return {
        "version": OPTUNA_SELECTION_CONTRACT_VERSION,
        "selection_policy": OPTUNA_SELECTION_POLICY,
        "split_strategy": split_strategy,
        "n_trials": n_trials,
        "timeout_seconds": timeout_seconds,
        "early_stopping_rounds": early_stopping_rounds,
        "search_early_stopping_metric": search_early_stopping_metric,
        "training_rows": training_rows,
        "search_validation_rows": search_validation_rows,
        "confirmation_validation_rows": confirmation_validation_rows,
        "confirmation_top_k": confirmation_top_k,
        "objective_metric": OPTUNA_OBJECTIVE_METRIC,
        "min_precision": float(min_precision),
        "min_true_positives": min_true_positives,
        "min_predicted_positives": min_predicted_positives,
        "search_space_version": search_space_version,
        "search_validation_time_share": OPTUNA_SEARCH_VALIDATION_TIME_SHARE,
        "purge_before_search_validation": True,
        "purge_before_confirmation_validation": True,
        "purge_before_outer_calibration": True,
        "confirmation_early_stopping": False,
        "confirmation_threshold_policy": "reuse_search_threshold_v1",
        "tuning_sampling_contract": build_optuna_tuning_sampling_contract(
            split_strategy=split_strategy,
            training_sampling_strategy=training_sampling_strategy,
            frame_sampling_strategy=frame_sampling_strategy,
            class_count=class_count,
        ),
    }


@dataclass(frozen=True)
class StreamingSplit:
    """Definition of a streaming train/test partition."""

    split_strategy: str
    split_timestamp: pd.Timestamp | None = None
    test_resources: frozenset[str] = frozenset()
    purge_hours: int = 0
    source_row_limit: int | None = None


@dataclass(frozen=True)
class StreamingSplitPlan:
    """Fixed model split plan for train, calibration, threshold, and final test."""

    split_strategy: str
    test_split: StreamingSplit
    calibration_start_timestamp: pd.Timestamp | None = None
    threshold_start_timestamp: pd.Timestamp | None = None
    validation_start_timestamp: pd.Timestamp | None = None
    test_start_timestamp: pd.Timestamp | None = None
    train_resources: frozenset[str] = frozenset()
    calibration_resources: frozenset[str] = frozenset()
    threshold_resources: frozenset[str] = frozenset()
    train_fraction: float = MODEL_TRAIN_FRACTION
    calibration_fraction: float = MODEL_CALIBRATION_FRACTION
    threshold_fraction: float = MODEL_THRESHOLD_FRACTION
    test_fraction: float = MODEL_TEST_FRACTION
    purge_hours: int = 0
    source_row_limit: int | None = None


@dataclass
class StreamingPreprocessorFit:
    """Streaming preprocessor fit results."""

    row_count: int
    preprocessor: FeaturePreprocessor
    class_counts: np.ndarray
    numeric_missing_feature_columns: tuple[str, ...] = ()
    imputation_strategy: str = "median"


@dataclass(frozen=True)
class StreamingArrayCache:
    """Disk-backed feature/target arrays for one immutable data partition."""

    feature_path: Path
    target_path: Path
    row_count: int
    feature_count: int


@dataclass(frozen=True)
class StreamingHeldoutPredictions:
    """Raw predictions collected from all held-out blocks in one source pass."""

    calibration_target: np.ndarray
    calibration_probabilities: np.ndarray
    threshold_target: np.ndarray
    threshold_probabilities: np.ndarray
    test_target: np.ndarray
    test_probabilities: np.ndarray
    test_feature_sample: np.ndarray
    test_feature_sample_target: np.ndarray
    test_resource_eic: np.ndarray = field(
        default_factory=lambda: np.empty(0, dtype=object)
    )
    test_resource_group_id: np.ndarray = field(
        default_factory=lambda: np.empty(0, dtype=object)
    )
    test_timestamp: np.ndarray = field(
        default_factory=lambda: np.empty(0, dtype="datetime64[ns]")
    )


def serialize_streaming_split(split: StreamingSplit) -> dict[str, object]:
    """Serialize a split into a stable model-artifact representation."""

    return {
        "version": STREAMING_SPLIT_CONTRACT_VERSION,
        "split_strategy": split.split_strategy,
        "split_timestamp": str(split.split_timestamp)
        if split.split_timestamp is not None
        else None,
        "test_resources": sorted(split.test_resources),
        "purge_hours": int(split.purge_hours),
        "source_row_limit": split.source_row_limit,
    }


def deserialize_streaming_split(value: Mapping[str, object]) -> StreamingSplit:
    """Deserialize a split stored in a current model data contract."""

    required_keys = {
        "version",
        "split_strategy",
        "split_timestamp",
        "test_resources",
        "purge_hours",
        "source_row_limit",
    }
    if set(value) != required_keys:
        missing = sorted(required_keys.difference(value))
        unexpected = sorted(set(value).difference(required_keys))
        raise ValueError(
            "Serialized split does not match the current contract; "
            f"missing={missing}, unexpected={unexpected}."
        )
    if value["version"] != STREAMING_SPLIT_CONTRACT_VERSION:
        raise ValueError(
            f"Serialized split version must be {STREAMING_SPLIT_CONTRACT_VERSION}."
        )
    split_strategy = str(value["split_strategy"])
    if split_strategy not in SPLIT_STRATEGY_CHOICES:
        raise ValueError(
            f"Serialized split has unsupported strategy: {split_strategy!r}."
        )
    timestamp_value = value["split_timestamp"]
    split_timestamp = (
        None
        if timestamp_value is None
        else normalize_time_window_timestamp(str(timestamp_value))
    )
    resources_value = value["test_resources"]
    if not isinstance(resources_value, list):
        raise ValueError("Serialized split test_resources must be a list.")
    purge_hours = int(value["purge_hours"])
    source_limit_value = value["source_row_limit"]
    source_row_limit = None if source_limit_value is None else int(source_limit_value)
    if purge_hours < 0:
        raise ValueError("Serialized split purge_hours must be non-negative.")
    if source_row_limit is not None and source_row_limit <= 0:
        raise ValueError("Serialized split source_row_limit must be positive.")
    return StreamingSplit(
        split_strategy=split_strategy,
        split_timestamp=split_timestamp,
        test_resources=frozenset(str(resource) for resource in resources_value),
        purge_hours=purge_hours,
        source_row_limit=source_row_limit,
    )


def serialize_streaming_split_plan(plan: StreamingSplitPlan) -> dict[str, object]:
    """Serialize the complete train/calibration/threshold/test split plan."""

    return {
        "version": STREAMING_SPLIT_PLAN_CONTRACT_VERSION,
        "split_strategy": plan.split_strategy,
        "test_split": serialize_streaming_split(plan.test_split),
        "calibration_start_timestamp": (
            str(plan.calibration_start_timestamp)
            if plan.calibration_start_timestamp is not None
            else None
        ),
        "threshold_start_timestamp": (
            str(plan.threshold_start_timestamp)
            if plan.threshold_start_timestamp is not None
            else None
        ),
        "validation_start_timestamp": (
            str(plan.validation_start_timestamp)
            if plan.validation_start_timestamp is not None
            else None
        ),
        "test_start_timestamp": str(plan.test_start_timestamp)
        if plan.test_start_timestamp is not None
        else None,
        "train_resources": sorted(plan.train_resources),
        "calibration_resources": sorted(plan.calibration_resources),
        "threshold_resources": sorted(plan.threshold_resources),
        "train_fraction": float(plan.train_fraction),
        "calibration_fraction": float(plan.calibration_fraction),
        "threshold_fraction": float(plan.threshold_fraction),
        "test_fraction": float(plan.test_fraction),
        "purge_hours": int(plan.purge_hours),
        "source_row_limit": plan.source_row_limit,
    }


def deserialize_streaming_split_plan(value: Mapping[str, object]) -> StreamingSplitPlan:
    """Deserialize a complete split plan from a model data contract."""

    required_keys = {
        "version",
        "split_strategy",
        "test_split",
        "calibration_start_timestamp",
        "threshold_start_timestamp",
        "validation_start_timestamp",
        "test_start_timestamp",
        "train_resources",
        "calibration_resources",
        "threshold_resources",
        "train_fraction",
        "calibration_fraction",
        "threshold_fraction",
        "test_fraction",
        "purge_hours",
        "source_row_limit",
    }
    if set(value) != required_keys:
        missing = sorted(required_keys.difference(value))
        unexpected = sorted(set(value).difference(required_keys))
        raise ValueError(
            "Serialized split plan does not match the current contract; "
            f"missing={missing}, unexpected={unexpected}."
        )
    if value["version"] != STREAMING_SPLIT_PLAN_CONTRACT_VERSION:
        raise ValueError(
            "Serialized split-plan version must be "
            f"{STREAMING_SPLIT_PLAN_CONTRACT_VERSION}."
        )
    test_split_value = value["test_split"]
    if not isinstance(test_split_value, Mapping):
        raise ValueError("Serialized split plan has no valid test_split.")

    def parse_timestamp(key: str) -> pd.Timestamp | None:
        timestamp_value = value[key]
        return (
            None
            if timestamp_value is None
            else normalize_time_window_timestamp(str(timestamp_value))
        )

    def parse_resources(key: str) -> frozenset[str]:
        resources_value = value[key]
        if not isinstance(resources_value, list):
            raise ValueError(f"Serialized split-plan {key} must be a list.")
        return frozenset(str(resource) for resource in resources_value)

    split_strategy = str(value["split_strategy"])
    test_split = deserialize_streaming_split(test_split_value)
    if split_strategy != test_split.split_strategy:
        raise ValueError(
            "Serialized split plan and test split use different strategies."
        )
    purge_hours = int(value["purge_hours"])
    source_row_limit = (
        None if value["source_row_limit"] is None else int(value["source_row_limit"])
    )
    if (
        purge_hours != test_split.purge_hours
        or source_row_limit != test_split.source_row_limit
    ):
        raise ValueError(
            "Serialized split plan and test split use different purge/limit contracts."
        )
    plan = StreamingSplitPlan(
        split_strategy=split_strategy,
        test_split=test_split,
        calibration_start_timestamp=parse_timestamp("calibration_start_timestamp"),
        threshold_start_timestamp=parse_timestamp("threshold_start_timestamp"),
        validation_start_timestamp=parse_timestamp("validation_start_timestamp"),
        test_start_timestamp=parse_timestamp("test_start_timestamp"),
        train_resources=parse_resources("train_resources"),
        calibration_resources=parse_resources("calibration_resources"),
        threshold_resources=parse_resources("threshold_resources"),
        train_fraction=float(value["train_fraction"]),
        calibration_fraction=float(value["calibration_fraction"]),
        threshold_fraction=float(value["threshold_fraction"]),
        test_fraction=float(value["test_fraction"]),
        purge_hours=purge_hours,
        source_row_limit=source_row_limit,
    )
    if plan.split_strategy == SPLIT_STRATEGY_TIME:
        boundaries = [
            plan.calibration_start_timestamp,
            plan.threshold_start_timestamp,
            plan.test_start_timestamp,
        ]
        if any(boundary is None for boundary in boundaries):
            raise ValueError(
                "Serialized time split plan is missing chronological boundaries."
            )
        if not boundaries[0] < boundaries[1] < boundaries[2]:
            raise ValueError(
                "Serialized time split boundaries are not strictly increasing."
            )
        if (
            plan.validation_start_timestamp is not None
            and not plan.validation_start_timestamp < plan.calibration_start_timestamp
        ):
            raise ValueError(
                "Serialized internal validation boundary must precede calibration."
            )
    elif plan.split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        validate_resource_split_plan(plan)
    return plan


def normalize_time_window_timestamp(timestamp: pd.Timestamp | str) -> pd.Timestamp:
    """Normalize a time-window boundary to a UTC-aware timestamp.

    Args:
        timestamp: Timestamp-like boundary to normalize.

    Returns:
        A timezone-aware UTC timestamp.
    """

    normalized = pd.Timestamp(timestamp)
    if normalized.tzinfo is None:
        return normalized.tz_localize("UTC")
    return normalized.tz_convert("UTC")


def validate_resource_partitions(
    partitions: Mapping[str, Iterable[str]],
    *,
    expected_resources: frozenset[str] | None = None,
) -> dict[str, frozenset[str]]:
    """Validate and normalize the four resource split partitions.

    Args:
        partitions: Resource identifiers grouped by required partition name.
        expected_resources: Optional exact set that the partitions must cover.

    Returns:
        Normalized, non-empty, pairwise-disjoint resource sets.

    Raises:
        ValueError: If a partition is missing, empty, overlapping, or incomplete.
    """

    required_partitions = ("train", "calibration", "threshold", "test")
    normalized: dict[str, frozenset[str]] = {}
    for partition_name in required_partitions:
        if partition_name not in partitions:
            raise ValueError(
                f"Resource split is missing the {partition_name!r} partition."
            )
        resources = frozenset(str(resource) for resource in partitions[partition_name])
        if not resources:
            raise ValueError(
                f"Resource split partition {partition_name!r} must not be empty."
            )
        normalized[partition_name] = resources

    for index, partition_name in enumerate(required_partitions):
        for other_name in required_partitions[index + 1 :]:
            overlap = normalized[partition_name] & normalized[other_name]
            if overlap:
                raise ValueError(
                    "Resource split partitions must be disjoint; "
                    f"{partition_name!r} and {other_name!r} overlap."
                )
    if expected_resources is not None:
        assigned_resources = frozenset().union(*normalized.values())
        if assigned_resources != expected_resources:
            raise ValueError(
                "Cached resource split does not cover the indexed resources exactly."
            )
    return normalized


def validate_resource_split_plan(plan: StreamingSplitPlan) -> None:
    """Validate the resource partitions embedded in a streaming split plan.

    Args:
        plan: Resource-based split plan to validate.

    Raises:
        ValueError: If the plan is not resource-based or its partitions are invalid.
    """

    if plan.split_strategy != SPLIT_STRATEGY_RESOURCE_EIC:
        raise ValueError(
            "Resource split validation requires split_strategy='resource_eic'."
        )
    if plan.test_split.split_strategy != SPLIT_STRATEGY_RESOURCE_EIC:
        raise ValueError("Resource split plan and test split use different strategies.")
    validate_resource_partitions(
        {
            "train": plan.train_resources,
            "calibration": plan.calibration_resources,
            "threshold": plan.threshold_resources,
            "test": plan.test_split.test_resources,
        }
    )
