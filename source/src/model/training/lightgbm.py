"""Model training and data utilities for LightGBM."""

from __future__ import annotations

import gc
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
import sys
import traceback

import numpy as np
import pandas as pd

from model.artifact_contract import (
    build_bundle_contract,
    build_training_data_contract,
    load_current_model_bundle,
    publish_lightgbm_bundle,
)
from model.data_io.contracts import (
    CATEGORICAL_FEATURE_COLUMNS,
    DEFAULT_INFORMATION_SET,
    DEFAULT_TARGET_COLUMN,
    START_TARGET_COLUMNS,
    parquet_path_for_model_profile,
    validate_information_set,
)
from model.data_io.feature_sets import (
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_NO_PEGEL_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    get_model_feature_set,
)
from model.data_io.parquet_io import validate_parquet_input_for_profile
from model.data_io.preprocessing import (
    FeaturePreprocessor,
    coerce_target,
    get_target_class_count,
)
from model.data_io.streaming.cache import (
    DEFAULT_LIGHTGBM_SELECTION_RANDOM_STATE,
    load_or_create_lightgbm_tuning_frames as data_io_load_or_create_lightgbm_tuning_frames,
)
from model.data_io.streaming.cache import (
    write_streaming_train_lightgbm_binary as data_io_write_streaming_train_lightgbm_binary,
)
from model.data_io.streaming.contracts import (
    CASE_CONTROL_SAMPLING_STRATEGY,
    MODEL_OPTUNA_VALIDATION_FRACTION,
    OPTUNA_OBJECTIVE_METRIC,
    OPTUNA_SEARCH_VALIDATION_TIME_SHARE,
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    StreamingSplit,
    StreamingSplitPlan,
    build_optuna_selection_contract,
    deserialize_streaming_split_plan,
    serialize_streaming_split_plan,
)
from model.data_io.streaming.preprocessing import (
    chunk_to_streaming_matrix as data_io_chunk_to_streaming_matrix,
)
from model.data_io.streaming.preprocessing import (
    fit_native_streaming_preprocessor as data_io_fit_native_streaming_preprocessor,
)
from model.data_io.streaming.runtime import (
    collect_streaming_heldout_predictions as data_io_collect_streaming_heldout_predictions,
)
from model.data_io.streaming.runtime import (
    fit_split_from_plan as data_io_fit_split_from_plan,
)
from model.data_io.streaming.runtime import (
    infer_model_streaming_split_plan,
)
from model.data_io.streaming.runtime import (
    iter_streaming_partition_chunks as data_io_iter_streaming_partition_chunks,
)
from model.data_io.streaming.runtime import (
    load_optuna_case_control_time_window_frame as data_io_load_optuna_case_control_time_window_frame,
)
from model.data_io.streaming.runtime import (
    load_streaming_time_window_frame as data_io_load_streaming_time_window_frame,
)
from model.data_io.streaming.runtime import (
    load_streaming_tuning_frame as data_io_load_streaming_tuning_frame,
)
from model.data_io.streaming.runtime import (
    update_feature_reservoir as data_io_update_feature_reservoir,
)
from model.evaluation import binary_decision
from model.evaluation.calibration_comparison import (
    CalibrationComparisonResult,
    seal_probability_calibration_comparison,
    write_probability_calibration_comparison,
)
from model.evaluation.fixed_threshold import (
    fixed_threshold_artifact_paths,
    write_fixed_threshold_evaluation,
)
from model.evaluation.grid_summary import write_grid_summary
from model.evaluation.metrics import summarize_result
from model.evaluation.probability_calibration import (
    BinaryProbabilityCalibrator,
    fit_streaming_probability_calibrator,
    streaming_partition_metadata,
)
from model.evaluation.reporting import (
    DEFAULT_KERNEL_SHAP_NSAMPLES,
    DEFAULT_SHAP_BACKGROUND_ROWS,
    DEFAULT_SHAP_SAMPLE_ROWS,
    build_model_variant_label,
    run_model_analytics,
    write_test_predictions,
)
from model.model_matrix_contract import MODEL_FAMILY_LIGHTGBM as OUTPUT_MODEL_FAMILY
from model.output_paths import (
    DATASET_CACHE_SCOPE,
    DOWNSAMPLED_RUN_LABEL,
    NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL,
    OPTUNA_RUN_LABEL,
    TUNING_CACHE_SCOPE,
    grid_summary_output_dir,
    normalize_run_label,
    run_variant_slug,
)
from model.run_generation_contract import (
    InputBatchContext,
    RunGenerationContext,
    input_batch_context,
    new_run_id,
    publish_run_generation,
)
from model.training import lightgbm_support
from model.training.common import (
    information_set_exclusions_from_parquet,
    output_dir_for_information_set,
    resolve_model_run_name,
    save_information_set_metadata,
    shared_streaming_cache_dir,
    target_model_path,
    target_run_layout,
)

BASELINE_MODEL_RUN_NAME = "lightgbm"
CALENDAR_HISTORY_MODEL_RUN_NAME = "lightgbm_calendar_history"
NO_PEGEL_BASELINE_MODEL_RUN_NAME = "lightgbm_no_pegel_baseline"
PAIRED_BASELINE_MODEL_RUN_NAME = "lightgbm_paired_baseline"
PAIRED_CALENDAR_HISTORY_MODEL_RUN_NAME = "lightgbm_paired_calendar_history"
SMARD_MODEL_RUN_NAME = "lightgbm_smard"
MODEL_FILENAME = "lightgbm_model.joblib"
MODEL_FAMILY = "analytics_lightgbm"


class LightGBMGridTrainingError(RuntimeError):
    """Report target failures after the remaining grid targets were attempted."""

    def __init__(self, failures: list[tuple[str, Exception]]) -> None:
        details = "; ".join(
            f"{target_column}: {type(exc).__name__}: {exc}"
            for target_column, exc in failures
        )
        super().__init__(
            f"LightGBM training failed for {len(failures)} target(s): {details}"
        )
        self.failures = tuple(failures)


DEFAULT_LIGHTGBM_DEVICE_TYPE = lightgbm_support.DEFAULT_LIGHTGBM_DEVICE_TYPE
DEFAULT_LIGHTGBM_FEATURE_MODE = "native"
DEFAULT_LIGHTGBM_MAX_BIN = 63
DEFAULT_LIGHTGBM_BIN_CONSTRUCT_SAMPLE_COUNT = 200_000
DEFAULT_LIGHTGBM_DATA_RANDOM_SEED = 1
DEFAULT_LIGHTGBM_MIN_AVAILABLE_MEMORY_GB = 4.0


def _resolve_lightgbm_model_run_name(model_type: str) -> str:
    """Resolve LightGBM metadata names without expanding legacy model families."""

    if model_type in {
        MODEL_TYPE_CALENDAR_HISTORY,
        MODEL_TYPE_NO_PEGEL_BASELINE,
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    }:
        return {
            MODEL_TYPE_CALENDAR_HISTORY: CALENDAR_HISTORY_MODEL_RUN_NAME,
            MODEL_TYPE_NO_PEGEL_BASELINE: NO_PEGEL_BASELINE_MODEL_RUN_NAME,
            MODEL_TYPE_PAIRED_CALENDAR_HISTORY: (
                PAIRED_CALENDAR_HISTORY_MODEL_RUN_NAME
            ),
        }[model_type]
    return resolve_model_run_name(
        model_type,
        baseline_name=BASELINE_MODEL_RUN_NAME,
        paired_baseline_name=PAIRED_BASELINE_MODEL_RUN_NAME,
        smard_name=SMARD_MODEL_RUN_NAME,
    )


DEFAULT_LIGHTGBM_PARQUET_BATCH_ROWS = 500_000
DEFAULT_OPTUNA_TRIALS = lightgbm_support.DEFAULT_OPTUNA_TRIALS
DEFAULT_THRESHOLD_TUNING_ROWS = lightgbm_support.DEFAULT_THRESHOLD_TUNING_ROWS
DEFAULT_OPTUNA_TRAINING_ROWS = lightgbm_support.DEFAULT_OPTUNA_TRAINING_ROWS
DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS = (
    lightgbm_support.DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS
)
DEFAULT_OPTUNA_CONFIRMATION_VALIDATION_ROWS = (
    lightgbm_support.DEFAULT_OPTUNA_CONFIRMATION_VALIDATION_ROWS
)
DEFAULT_OPTUNA_CONFIRMATION_TOP_K = lightgbm_support.DEFAULT_OPTUNA_CONFIRMATION_TOP_K
DEFAULT_OPTUNA_SAMPLING_STRATEGY = lightgbm_support.DEFAULT_OPTUNA_SAMPLING_STRATEGY
DEFAULT_OPTUNA_MIN_POSITIVE_ROWS = lightgbm_support.DEFAULT_OPTUNA_MIN_POSITIVE_ROWS
DEFAULT_OPTUNA_EARLY_STOPPING_ROUNDS = (
    lightgbm_support.DEFAULT_OPTUNA_EARLY_STOPPING_ROUNDS
)
DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC = (
    binary_decision.DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC
)
DEFAULT_OPTUNA_MIN_PRECISION = binary_decision.DEFAULT_OPTUNA_MIN_PRECISION
DEFAULT_OPTUNA_MIN_TRUE_POSITIVES = binary_decision.DEFAULT_OPTUNA_MIN_TRUE_POSITIVES
DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES = (
    binary_decision.DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES
)
DEFAULT_CLASS_BALANCE_STRENGTH = 1.0
DEFAULT_POSITIVE_WEIGHT_MULTIPLIER = 1.0
OPTUNA_SAMPLING_STRATEGIES = ("head", "reservoir")
LIGHTGBM_WEIGHT_PARAM_NAMES = frozenset(
    {"class_balance_strength", "positive_weight_multiplier"}
)


def _normalize_optional_row_cap(value: int | None, *, name: str) -> int | None:
    """Normalize public ``0 = unbounded`` row-cap semantics."""

    if value is None or value == 0:
        return None
    if value < 0:
        raise ValueError(f"{name} must be non-negative.")
    return int(value)


def _resolve_optuna_row_caps(
    *,
    training_rows: int | None,
    search_validation_rows: int | None,
    confirmation_validation_rows: int | None,
) -> tuple[int | None, int | None, int | None]:
    """Resolve the independent Optuna row caps."""

    resolved_training = _normalize_optional_row_cap(
        training_rows,
        name="optuna_training_rows",
    )
    resolved_search = _normalize_optional_row_cap(
        search_validation_rows,
        name="optuna_search_validation_rows",
    )
    resolved_confirmation = _normalize_optional_row_cap(
        confirmation_validation_rows,
        name="optuna_confirmation_validation_rows",
    )
    return (
        resolved_training,
        resolved_search,
        resolved_confirmation,
    )


def resolve_lightgbm_run_configuration(
    *,
    run_label: str | None,
    downsampled: bool,
    optuna_trials: int,
    disable_probability_calibration: bool,
    split_strategy: str,
) -> tuple[str | None, bool]:
    """Resolve one semantically consistent LightGBM run identity."""

    if optuna_trials < 0:
        raise ValueError("optuna_trials must be non-negative.")
    normalized_label = normalize_run_label(run_label)
    optuna_enabled = optuna_trials > 0
    if optuna_enabled and split_strategy != SPLIT_STRATEGY_TIME:
        raise ValueError(
            "Two-stage Optuna selection is supported only with split_strategy='time'."
        )

    if downsampled:
        if normalized_label not in (None, DOWNSAMPLED_RUN_LABEL):
            raise ValueError(
                "downsampled training cannot be combined with a different run_label."
            )
        normalized_label = DOWNSAMPLED_RUN_LABEL
    elif normalized_label == DOWNSAMPLED_RUN_LABEL:
        raise ValueError("run_label='downsampled_1_to_9' requires downsampled=True.")

    if normalized_label == OPTUNA_RUN_LABEL and not optuna_enabled:
        raise ValueError("run_label='optuna' requires optuna_trials > 0.")

    no_calibration_requested = (
        disable_probability_calibration
        or normalized_label == NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL
    )
    if no_calibration_requested:
        if downsampled or optuna_enabled:
            raise ValueError(
                "The no-calibration threshold run cannot be combined with "
                "downsampling or Optuna."
            )
        if normalized_label not in (
            None,
            NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL,
        ):
            raise ValueError(
                "Disabling probability calibration conflicts with the selected "
                "run_label."
            )
        if split_strategy != SPLIT_STRATEGY_TIME:
            raise ValueError(
                "Uncalibrated LightGBM runs are supported only with "
                "--split-strategy time."
            )
        normalized_label = NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL
        disable_probability_calibration = True

    return normalized_label, disable_probability_calibration


@dataclass(frozen=True)
class LightGBMFitConfig:
    """Resolved parameters for one native streaming LightGBM fit."""

    max_iter: int
    learning_rate: float
    max_leaf_nodes: int
    max_depth: int
    min_child_samples: int
    min_split_gain: float
    subsample: float
    colsample_bytree: float
    reg_alpha: float
    reg_lambda: float
    device_type: str
    max_bin: int
    min_available_memory_gb: float
    class_balance_strength: float
    positive_weight_multiplier: float


@dataclass(frozen=True)
class LightGBMFitArtifacts:
    """Model and immutable preprocessing artifacts produced by one fit."""

    model: object
    preprocessor: FeaturePreprocessor
    feature_names: list[str]
    train_dataset_path: Path
    train_feature_sample_path: Path
    row_count: int
    effective_device_type: str


@dataclass(frozen=True)
class LightGBMEvaluationResult:
    """Metrics and decision artifacts produced from held-out partitions."""

    metrics: dict[str, float]
    probability_calibrator: BinaryProbabilityCalibrator | None
    selected_decision_threshold: float | None
    fixed_threshold_evaluation_written: bool = False
    calibration_comparison: CalibrationComparisonResult | None = None


def _drop_excluded_information_columns(
    frame: pd.DataFrame,
    excluded_columns: tuple[str, ...],
    *,
    target_column: str,
) -> pd.DataFrame:
    """Remove forbidden predictors while retaining the active Optuna target."""

    columns_to_drop = [
        column
        for column in excluded_columns
        if column != target_column and column in frame.columns
    ]
    if not columns_to_drop:
        return frame
    return frame.drop(columns=columns_to_drop)


def _study_best_trial_or_none(study: object) -> object | None:
    """Return the best completed trial, or None when every trial was pruned."""

    try:
        return study.best_trial
    except ValueError:
        return None


def _save_optuna_study(
    study: object,
    output_dir: Path,
    best_params: dict[str, float | int],
    *,
    min_precision: float,
    min_true_positives: int,
    min_predicted_positives: int,
    decision_threshold: float | None,
    tuning_sampling_contract: Mapping[str, object],
    selection_contract: Mapping[str, object],
    confirmation_metadata: Mapping[str, object],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    study.trials_dataframe().to_csv(output_dir / "optuna_trials.csv", index=False)
    search_best_trial = _study_best_trial_or_none(study)
    search_best_value = (
        None if search_best_trial is None else float(search_best_trial.value)
    )
    raw_candidates = confirmation_metadata.get("candidates", [])
    candidates = raw_candidates if isinstance(raw_candidates, list) else []
    confirmation_rows: list[dict[str, object]] = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        row = {
            key: value
            for key, value in candidate.items()
            if key not in {"effective_params", "metrics"}
        }
        effective_params = candidate.get("effective_params", {})
        if isinstance(effective_params, Mapping):
            row.update(
                {f"param_{key}": value for key, value in effective_params.items()}
            )
        metrics = candidate.get("metrics", {})
        if isinstance(metrics, Mapping):
            row.update({f"metric_{key}": value for key, value in metrics.items()})
        confirmation_rows.append(row)
    confirmation_columns = [
        "trial_number",
        "search_rank",
        "search_value",
        "confirmation_rank",
        "confirmation_value",
        "status",
        "selected",
    ]
    pd.DataFrame(confirmation_rows).reindex(
        columns=(
            confirmation_columns
            + sorted(
                {
                    key
                    for row in confirmation_rows
                    for key in row
                    if key not in confirmation_columns
                }
            )
        )
    ).to_csv(output_dir / "optuna_confirmation.csv", index=False)

    winner_trial_number = confirmation_metadata.get("winner_trial_number")
    confirmation_best_value = confirmation_metadata.get("winner_confirmation_value")
    with (output_dir / "optuna_best_params.json").open("w", encoding="utf-8") as file:
        json.dump(
            {
                "objective_metric": OPTUNA_OBJECTIVE_METRIC,
                f"best_value_{OPTUNA_OBJECTIVE_METRIC}": confirmation_best_value,
                "best_trial_number": winner_trial_number,
                "search_best_trial_number": (
                    None if search_best_trial is None else int(search_best_trial.number)
                ),
                f"search_best_value_{OPTUNA_OBJECTIVE_METRIC}": search_best_value,
                "confirmation_winner_trial_number": winner_trial_number,
                f"confirmation_best_value_{OPTUNA_OBJECTIVE_METRIC}": (
                    confirmation_best_value
                ),
                "min_precision": float(min_precision),
                "min_true_positives": int(min_true_positives),
                "min_predicted_positives": int(min_predicted_positives),
                "decision_threshold": decision_threshold,
                "tuning_sampling_contract": dict(tuning_sampling_contract),
                "selection_contract": dict(selection_contract),
                "search_best_trial_metrics": {
                    key: float(value)
                    for key, value in (
                        {}
                        if search_best_trial is None
                        else search_best_trial.user_attrs
                    ).items()
                    if isinstance(value, (float, int, np.floating, np.integer))
                },
                "best_params": best_params,
                "search_best_effective_params": (
                    {}
                    if search_best_trial is None
                    else dict(search_best_trial.user_attrs.get("effective_params", {}))
                ),
                "search_best_params": (
                    {} if search_best_trial is None else dict(search_best_trial.params)
                ),
                "search_best_trial_distributions": {
                    key: str(distribution)
                    for key, distribution in (
                        {}
                        if search_best_trial is None
                        else search_best_trial.distributions
                    ).items()
                },
                "confirmation": dict(confirmation_metadata),
                "study_metadata": dict(study.user_attrs),
            },
            file,
            indent=2,
            default=lambda value: (
                value.item() if isinstance(value, np.generic) else str(value)
            ),
        )


def _predict_streaming_test_partition(
    *,
    model: object,
    preprocessor: FeaturePreprocessor,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    test_limit: int | None,
    class_count: int,
    max_feature_sample_rows: int = 0,
    probability_calibrator: BinaryProbabilityCalibrator | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    target_parts: list[np.ndarray] = []
    probability_parts: list[np.ndarray] = []
    rng = np.random.default_rng(42)
    feature_reservoir: np.ndarray | None = None
    feature_fill_count = 0
    feature_seen_count = 0
    for chunk in data_io_iter_streaming_partition_chunks(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition="test",
        chunk_rows=chunk_rows,
        partition_limit=test_limit,
        allowed_feature_columns=preprocessor.get_native_feature_names(),
    ):
        test_target = coerce_target(chunk, target_column=target_column).astype(
            np.int32, copy=False
        )
        test_features = data_io_chunk_to_streaming_matrix(chunk, preprocessor)
        feature_reservoir, feature_fill_count, feature_seen_count = (
            data_io_update_feature_reservoir(
                feature_reservoir,
                feature_fill_count,
                feature_seen_count,
                test_features,
                max_rows=max_feature_sample_rows,
                rng=rng,
            )
        )
        probabilities = _booster_predict_normalized_probabilities(
            model,
            test_features,
            class_count=class_count,
        )
        probabilities = apply_probability_calibration(
            probabilities,
            probability_calibrator,
            class_count=class_count,
        )
        target_parts.append(test_target.copy())
        probability_parts.append(probabilities.astype(np.float64, copy=False))
        del chunk, test_features, probabilities
        gc.collect()

    if not target_parts:
        raise RuntimeError(
            f"No test rows with non-null target '{target_column}' were streamed."
        )
    feature_sample = (
        np.empty((0, len(preprocessor.get_native_feature_names())), dtype=np.float32)
        if feature_reservoir is None
        else feature_reservoir[:feature_fill_count]
    )
    return np.concatenate(target_parts), np.vstack(probability_parts), feature_sample


_import_lightgbm_module = lightgbm_support._import_lightgbm_module
_imbalance_sample_weights = lightgbm_support._imbalance_sample_weights
_validate_positive_class_threshold = lightgbm_support._validate_positive_class_threshold
_binary_threshold_metrics = binary_decision._binary_threshold_metrics
apply_probability_calibration = binary_decision.apply_probability_calibration
_save_threshold_selection = binary_decision._save_threshold_selection
_select_decision_threshold_for_params = (
    lightgbm_support._select_decision_threshold_for_params
)
_split_tuning_row_budget = lightgbm_support._split_tuning_row_budget
_memory_status_gib = lightgbm_support._memory_status_gib
_format_memory_status = lightgbm_support._format_memory_status
optimize_lightgbm_hyperparameters = lightgbm_support.optimize_lightgbm_hyperparameters
confirm_lightgbm_hyperparameters = lightgbm_support.confirm_lightgbm_hyperparameters
_booster_predict_normalized_probabilities = (
    lightgbm_support._booster_predict_normalized_probabilities
)
_lightgbm_train_params = lightgbm_support._lightgbm_train_params
_train_native_lightgbm_with_cpu_fallback = (
    lightgbm_support._train_native_lightgbm_with_cpu_fallback
)


def _optuna_frame_class_counts(
    frame: pd.DataFrame,
    *,
    target_column: str,
    class_count: int,
) -> dict[str, int]:
    """Return class counts for Optuna train/validation provenance."""

    target = coerce_target(frame, target_column=target_column).astype(int, copy=False)
    counts = np.bincount(target, minlength=class_count)[:class_count]
    return {
        f"class_{class_index}": int(class_rows)
        for class_index, class_rows in enumerate(counts)
    }


def _load_optuna_frames(
    *,
    input_parquet: str | Path,
    target_column: str,
    split_plan: StreamingSplitPlan,
    chunk_rows: int,
    train_partition_limit: int | None,
    training_rows: int | None,
    search_validation_rows: int | None,
    confirmation_validation_rows: int | None,
    sampling_strategy: str,
    min_positive_rows: int,
    class_count: int,
    selection_contract: Mapping[str, object],
    feature_columns: tuple[str, ...] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, object]]:
    """Load disjoint Optuna train, Search, and Confirmation time windows."""

    del train_partition_limit  # The two-stage protocol is time-only.
    if split_plan.split_strategy != SPLIT_STRATEGY_TIME:
        raise ValueError(
            "Two-stage Optuna frame loading requires split_strategy='time'."
        )
    raw_sampling_contract = selection_contract.get("tuning_sampling_contract")
    if not isinstance(raw_sampling_contract, Mapping):
        raise ValueError(
            "The Optuna selection contract is missing its tuning sampling contract."
        )
    sampling_contract = dict(raw_sampling_contract)
    validation_start = split_plan.validation_start_timestamp
    calibration_start = split_plan.calibration_start_timestamp
    if validation_start is None or calibration_start is None:
        raise RuntimeError(
            "Time-based Optuna selection requires validation and calibration "
            "boundaries in the split plan."
        )
    confirmation_start = validation_start + (
        (calibration_start - validation_start) * OPTUNA_SEARCH_VALIDATION_TIME_SHARE
    )
    purge = pd.Timedelta(hours=split_plan.purge_hours)
    if not (
        validation_start < confirmation_start - purge
        and confirmation_start < calibration_start - purge
    ):
        raise RuntimeError(
            "The Optuna Search and Confirmation windows must remain non-empty "
            "after their configured purges."
        )

    if bool(sampling_contract["training_frame_pre_sampled"]):
        tuning_frame = data_io_load_optuna_case_control_time_window_frame(
            input_parquet=input_parquet,
            target_column=target_column,
            end_timestamp=validation_start,
            chunk_rows=chunk_rows,
            max_rows=training_rows,
            min_positive_rows=min_positive_rows,
            sample_label="Optuna train",
            allowed_feature_columns=feature_columns,
            purge_hours=split_plan.purge_hours,
            source_row_limit=split_plan.source_row_limit,
        )
    else:
        tuning_frame = data_io_load_streaming_time_window_frame(
            input_parquet=input_parquet,
            target_column=target_column,
            start_timestamp=None,
            end_timestamp=validation_start,
            chunk_rows=chunk_rows,
            max_rows=training_rows,
            sampling_strategy=sampling_strategy,
            min_positive_rows=min_positive_rows,
            class_count=class_count,
            sample_label="Optuna train",
            allowed_feature_columns=feature_columns,
            purge_hours=split_plan.purge_hours,
            source_row_limit=split_plan.source_row_limit,
        )
    search_validation_frame = data_io_load_streaming_time_window_frame(
        input_parquet=input_parquet,
        target_column=target_column,
        start_timestamp=validation_start,
        end_timestamp=confirmation_start,
        chunk_rows=chunk_rows,
        max_rows=search_validation_rows,
        sampling_strategy=sampling_strategy,
        min_positive_rows=0,
        class_count=class_count,
        sample_label="Optuna Search validation",
        allowed_feature_columns=feature_columns,
        purge_hours=split_plan.purge_hours,
        source_row_limit=split_plan.source_row_limit,
    )
    confirmation_frame = data_io_load_streaming_time_window_frame(
        input_parquet=input_parquet,
        target_column=target_column,
        start_timestamp=confirmation_start,
        end_timestamp=calibration_start,
        chunk_rows=chunk_rows,
        max_rows=confirmation_validation_rows,
        sampling_strategy=sampling_strategy,
        min_positive_rows=0,
        class_count=class_count,
        sample_label="Optuna Confirmation validation",
        allowed_feature_columns=feature_columns,
        purge_hours=split_plan.purge_hours,
        source_row_limit=split_plan.source_row_limit,
    )
    split_metadata: dict[str, object] = {
        "strategy": SPLIT_STRATEGY_TIME,
        "search_validation_time_share": OPTUNA_SEARCH_VALIDATION_TIME_SHARE,
        "train_end_timestamp_nominal": str(validation_start),
        "train_end_timestamp_effective": str(validation_start - purge),
        "search_validation_start_timestamp": str(validation_start),
        "search_validation_end_timestamp_nominal": str(confirmation_start),
        "search_validation_end_timestamp_effective": str(confirmation_start - purge),
        "confirmation_validation_start_timestamp": str(confirmation_start),
        "confirmation_validation_end_timestamp_nominal": str(calibration_start),
        "confirmation_validation_end_timestamp_effective": str(
            calibration_start - purge
        ),
        "purge_hours": split_plan.purge_hours,
        "row_caps": {
            "train": training_rows,
            "search_validation": search_validation_rows,
            "confirmation_validation": confirmation_validation_rows,
        },
        "sampling_contract": sampling_contract,
        "selection_contract": dict(selection_contract),
    }
    split_metadata["sample_class_counts"] = {
        "train": _optuna_frame_class_counts(
            tuning_frame,
            target_column=target_column,
            class_count=class_count,
        ),
        "search_validation": _optuna_frame_class_counts(
            search_validation_frame,
            target_column=target_column,
            class_count=class_count,
        ),
        "confirmation_validation": _optuna_frame_class_counts(
            confirmation_frame,
            target_column=target_column,
            class_count=class_count,
        ),
    }
    print(f"Optuna inner split for {target_column}: {split_metadata}")
    return (
        tuning_frame,
        search_validation_frame,
        confirmation_frame,
        split_metadata,
    )


def _fit_streaming_lightgbm(
    *,
    input_parquet: str | Path,
    target_column: str,
    fit_split: StreamingSplit,
    split_strategy: str,
    chunk_rows: int,
    train_limit: int | None,
    training_sampling_strategy: str | None,
    class_count: int,
    excluded_information_columns: tuple[str, ...],
    expected_feature_columns: tuple[str, ...],
    cache_dir: Path,
    config: LightGBMFitConfig,
    feature_sample_rows: int,
) -> LightGBMFitArtifacts:
    """Prepare the native cache and fit one streaming LightGBM booster."""

    print(
        f"Streaming pre-scan for {target_column}: counting rows and categorical levels."
    )
    preprocessor_fit = data_io_fit_native_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=target_column,
        split=fit_split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        sampling_strategy=training_sampling_strategy,
        class_count=class_count,
        excluded_feature_columns=excluded_information_columns,
        expected_feature_columns=expected_feature_columns,
        selection_random_state=DEFAULT_LIGHTGBM_SELECTION_RANDOM_STATE,
        cache_dir=(
            cache_dir
            / "preprocessor"
            / (
                f"source_batch_rows_{chunk_rows}."
                f"random_state_{DEFAULT_LIGHTGBM_SELECTION_RANDOM_STATE}"
            )
        ),
    )
    row_count = preprocessor_fit.row_count
    preprocessor = preprocessor_fit.preprocessor
    feature_names = preprocessor.get_native_feature_names()
    lightgbm_module = _import_lightgbm_module()
    dataset_params = {
        "max_bin": config.max_bin,
        "bin_construct_sample_cnt": DEFAULT_LIGHTGBM_BIN_CONSTRUCT_SAMPLE_COUNT,
        "data_random_seed": DEFAULT_LIGHTGBM_DATA_RANDOM_SEED,
        "feature_pre_filter": False,
    }

    def build_sample_weight(target: np.ndarray) -> np.ndarray:
        return _imbalance_sample_weights(
            target,
            class_count=class_count,
            class_balance_strength=config.class_balance_strength,
            positive_weight_multiplier=config.positive_weight_multiplier,
        ).astype(np.float32, copy=False)

    print(
        f"Building native LightGBM Dataset for {target_column}: "
        f"{row_count} rows, {len(feature_names)} features, output={cache_dir}"
    )
    native_cache = data_io_write_streaming_train_lightgbm_binary(
        lightgbm_module=lightgbm_module,
        input_parquet=input_parquet,
        target_column=target_column,
        split=fit_split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        row_count=row_count,
        preprocessor=preprocessor,
        cache_dir=cache_dir,
        dataset_params=dataset_params,
        feature_sample_rows=feature_sample_rows,
        sampling_strategy=training_sampling_strategy,
        class_count=class_count,
        selection_random_state=DEFAULT_LIGHTGBM_SELECTION_RANDOM_STATE,
    )

    rss_gib, available_gib = _memory_status_gib()
    if (
        config.min_available_memory_gb > 0.0
        and available_gib is not None
        and available_gib < config.min_available_memory_gb
    ):
        raise RuntimeError(
            "Insufficient memory before streaming LightGBM fit: "
            f"system_available={available_gib:.1f}GiB, "
            f"required_minimum={config.min_available_memory_gb:.1f}GiB."
        )

    train_target = np.load(native_cache.target_path, mmap_mode="r")
    sample_weight = build_sample_weight(train_target)
    train_set = lightgbm_module.Dataset(
        str(native_cache.dataset_path),
        params=dataset_params,
        free_raw_data=True,
    )
    train_set.construct()
    if train_set.num_data() != row_count:
        raise RuntimeError(
            "Cached native LightGBM Dataset row count does not match the current "
            f"training selection: dataset={train_set.num_data()}, expected={row_count}."
        )
    if train_set.num_feature() != len(feature_names):
        raise RuntimeError(
            "Cached native LightGBM Dataset feature count does not match the fitted "
            f"preprocessor: dataset={train_set.num_feature()}, "
            f"expected={len(feature_names)}."
        )
    train_set.set_label(train_target)
    train_set.set_weight(sample_weight)
    train_params = _lightgbm_train_params(
        class_count=class_count,
        learning_rate=config.learning_rate,
        max_leaf_nodes=config.max_leaf_nodes,
        max_depth=config.max_depth,
        min_child_samples=config.min_child_samples,
        min_split_gain=config.min_split_gain,
        subsample=config.subsample,
        colsample_bytree=config.colsample_bytree,
        reg_alpha=config.reg_alpha,
        reg_lambda=config.reg_lambda,
        max_bin=config.max_bin,
        device_type=config.device_type,
    )
    print(
        f"Fitting streaming LightGBM for {target_column}: "
        f"{row_count} train rows, {len(feature_names)} features, "
        f"split_strategy={split_strategy}, device_type={config.device_type}, "
        f"max_bin={config.max_bin}, native_dataset={native_cache.dataset_path}, "
        f"{_format_memory_status(rss_gib, available_gib)}"
    )
    model, effective_device_type = _train_native_lightgbm_with_cpu_fallback(
        lightgbm_module,
        train_params,
        train_set,
        num_boost_round=config.max_iter,
        requested_device_type=config.device_type,
        target_column=target_column,
    )
    del train_target, sample_weight, train_set
    gc.collect()
    return LightGBMFitArtifacts(
        model=model,
        preprocessor=preprocessor,
        feature_names=feature_names,
        train_dataset_path=native_cache.dataset_path,
        train_feature_sample_path=native_cache.feature_sample_path,
        row_count=row_count,
        effective_device_type=effective_device_type,
    )


def _evaluate_streaming_lightgbm(
    *,
    fit: LightGBMFitArtifacts,
    input_parquet: str | Path,
    target_column: str,
    split_plan: StreamingSplitPlan,
    split: StreamingSplit,
    split_strategy: str,
    chunk_rows: int,
    class_count: int,
    output_dir: Path,
    information_set: str,
    model_type: str,
    model_run_name: str,
    use_probability_calibration: bool,
    use_threshold_partition: bool,
    calibration_split_timestamp: pd.Timestamp | None,
    threshold_split_timestamp: pd.Timestamp | None,
    selected_decision_threshold: float | None,
    optuna_min_precision: float,
    optuna_min_true_positives: int,
    optuna_min_predicted_positives: int,
    shap_samples: int,
    shap_background_samples: int,
    kernel_shap_nsamples: int,
    run_label: str | None,
    optuna_trials: int,
    threshold_selection_artifact_written: bool = False,
) -> LightGBMEvaluationResult:
    """Calibrate, evaluate, and report one fitted LightGBM model."""

    probability_calibrator: BinaryProbabilityCalibrator | None = None
    comparison: CalibrationComparisonResult | None = None
    # Final evaluation always uses the four-way collector so row identifiers and
    # raw scores cannot be lost when calibration or threshold fitting is disabled.
    use_heldout_predictions = True
    if use_heldout_predictions:
        heldout_predictions = data_io_collect_streaming_heldout_predictions(
            input_parquet=input_parquet,
            target_column=target_column,
            split_plan=split_plan,
            chunk_rows=chunk_rows,
            class_count=class_count,
            allowed_feature_columns=fit.feature_names,
            transform_chunk=lambda chunk: data_io_chunk_to_streaming_matrix(
                chunk, fit.preprocessor
            ),
            predict_features=lambda features: _booster_predict_normalized_probabilities(
                fit.model,
                features,
                class_count=class_count,
            ),
            max_feature_sample_rows=shap_samples,
        )
        if use_probability_calibration:
            probability_calibrator, selected_decision_threshold = (
                fit_streaming_probability_calibrator(
                    target_column=target_column,
                    calibration_target=heldout_predictions.calibration_target,
                    raw_calibration_probabilities=(
                        heldout_predictions.calibration_probabilities
                    ),
                    threshold_target=heldout_predictions.threshold_target,
                    raw_threshold_probabilities=(
                        heldout_predictions.threshold_probabilities
                    ),
                    class_count=class_count,
                    output_dir=output_dir,
                    partition_metadata=streaming_partition_metadata(
                        split_plan=split_plan,
                        calibration_start_timestamp=calibration_split_timestamp,
                        threshold_start_timestamp=threshold_split_timestamp,
                        test_start_timestamp=split.split_timestamp,
                    ),
                    device_type=fit.effective_device_type,
                    objective_metric=DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
                    min_precision=optuna_min_precision,
                    min_true_positives=optuna_min_true_positives,
                    min_predicted_positives=optuna_min_predicted_positives,
                )
            )
        elif selected_decision_threshold is None and use_threshold_partition:
            selected_decision_threshold, threshold_metrics = (
                binary_decision._threshold_selection_metrics(
                    heldout_predictions.threshold_target,
                    heldout_predictions.threshold_probabilities,
                    objective_metric=DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
                    min_precision=optuna_min_precision,
                    min_true_positives=optuna_min_true_positives,
                    min_predicted_positives=optuna_min_predicted_positives,
                )
            )
            _save_threshold_selection(
                output_dir,
                objective_metric=DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
                decision_threshold=selected_decision_threshold,
                metrics=threshold_metrics,
                requested_device_type=fit.effective_device_type,
                effective_device_type=fit.effective_device_type,
            )
            threshold_label = (
                str(selected_decision_threshold)
                if selected_decision_threshold is not None
                else "none"
            )
            print(
                f"Selected raw-probability threshold for {target_column}: "
                f"{threshold_label}"
            )
        elif selected_decision_threshold is None:
            raise ValueError(
                "A final LightGBM evaluation without threshold selection requires "
                "an explicit decision threshold."
            )
        elif not threshold_selection_artifact_written:
            threshold_metrics = (
                _binary_threshold_metrics(
                    heldout_predictions.threshold_target,
                    heldout_predictions.threshold_probabilities[:, 1],
                    selected_decision_threshold,
                )
                if class_count == 2
                else {}
            )
            _save_threshold_selection(
                output_dir,
                objective_metric="explicit_threshold",
                decision_threshold=selected_decision_threshold,
                metrics=threshold_metrics,
                requested_device_type=fit.effective_device_type,
                effective_device_type=fit.effective_device_type,
            )
        test_target = heldout_predictions.test_target
        raw_probabilities = heldout_predictions.test_probabilities
        probabilities = (
            apply_probability_calibration(
                raw_probabilities,
                probability_calibrator,
                class_count=class_count,
            )
            if probability_calibrator is not None
            else raw_probabilities
        )
        write_test_predictions(
            output_dir,
            resource_eic=heldout_predictions.test_resource_eic,
            resource_group_id=heldout_predictions.test_resource_group_id,
            timestamp=heldout_predictions.test_timestamp,
            target=test_target,
            raw_probabilities=raw_probabilities,
            calibrated_probabilities=probabilities,
            class_count=class_count,
            positive_class_threshold=selected_decision_threshold,
            target_name=target_column,
            input_parquet=input_parquet,
            split_strategy=split_strategy,
            information_set=information_set,
            model_type=model_type,
            model_name=model_run_name,
            extra_context={"run_label": run_label, "optuna_trials": optuna_trials},
        )
        shap_test_features = heldout_predictions.test_feature_sample
    else:
        print(f"Evaluating streaming test partition for {target_column}")
        test_target, probabilities, shap_test_features = (
            _predict_streaming_test_partition(
                model=fit.model,
                preprocessor=fit.preprocessor,
                input_parquet=input_parquet,
                target_column=target_column,
                split=split,
                chunk_rows=chunk_rows,
                test_limit=None,
                class_count=class_count,
                max_feature_sample_rows=shap_samples,
            )
        )
        raw_probabilities = probabilities

    shap_train_features = np.asarray(
        np.load(fit.train_feature_sample_path, mmap_mode="r"),
        dtype=np.float32,
    )
    expected_sample_shape = (
        min(fit.row_count, shap_background_samples),
        len(fit.feature_names),
    )
    if shap_train_features.shape != expected_sample_shape:
        raise RuntimeError(
            "Cached LightGBM feature reservoir does not match the evaluation "
            f"contract: sample={shap_train_features.shape}, "
            f"expected={expected_sample_shape}."
        )
    model_name = f"LightGBM outage-type model ({split_strategy})"
    model_variant = build_model_variant_label(
        downsampled=run_label == DOWNSAMPLED_RUN_LABEL,
        optuna=optuna_trials > 0,
        no_calibration_threshold=run_label
        == NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL,
    )
    metrics = run_model_analytics(
        model_name=model_name,
        output_dir=output_dir,
        target=test_target,
        probabilities=probabilities,
        class_count=class_count,
        feature_names=fit.feature_names,
        test_features=shap_test_features,
        categorical_feature_names=getattr(
            fit.preprocessor,
            "categorical_feature_columns",
            CATEGORICAL_FEATURE_COLUMNS,
        ),
        test_feature_sample_target=heldout_predictions.test_feature_sample_target,
        train_features=shap_train_features,
        model=fit.model,
        model_kind="tree",
        max_shap_samples=shap_samples,
        max_background_samples=shap_background_samples,
        kernel_nsamples=kernel_shap_nsamples,
        target_name=target_column,
        model_variant=model_variant,
        positive_class_threshold=selected_decision_threshold,
        raw_probabilities=raw_probabilities,
    )
    print(summarize_result(model_name, metrics))
    if use_probability_calibration:
        fixed_threshold_result = write_fixed_threshold_evaluation(
            output_dir,
            target_column=target_column,
            target=test_target,
            probabilities=probabilities,
            raw_probabilities=raw_probabilities,
            model_name=model_name,
            source_model_variant=model_variant,
        )
        print(
            "Calibrated fixed-threshold evaluation: "
            f"{fixed_threshold_result.output_analysis_dir}"
        )
        comparison = write_probability_calibration_comparison(
            output_dir,
            target_column=target_column,
            calibration_target=heldout_predictions.calibration_target,
            raw_calibration_probabilities=(
                heldout_predictions.calibration_probabilities
            ),
            threshold_target=heldout_predictions.threshold_target,
            raw_threshold_probabilities=heldout_predictions.threshold_probabilities,
            test_target=test_target,
            raw_test_probabilities=raw_probabilities,
            partition_metadata=streaming_partition_metadata(
                split_plan=split_plan,
                calibration_start_timestamp=calibration_split_timestamp,
                threshold_start_timestamp=threshold_split_timestamp,
                test_start_timestamp=split.split_timestamp,
            ),
            device_type=fit.effective_device_type,
            objective_metric=DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
            min_precision=optuna_min_precision,
            min_true_positives=optuna_min_true_positives,
            min_predicted_positives=optuna_min_predicted_positives,
            source_context={
                "model_family": MODEL_FAMILY,
                "model_profile": model_type,
                "model_name": model_run_name,
                "information_set": information_set,
                "split_strategy": split_strategy,
                "run_label": run_label,
                "optuna_trials": optuna_trials,
                "source_mode": "fresh_fit_shared_heldout_predictions",
            },
        )
        print(f"Calibration comparison saved to {comparison.output_dir}")
    return LightGBMEvaluationResult(
        metrics=metrics,
        probability_calibrator=probability_calibrator,
        selected_decision_threshold=selected_decision_threshold,
        fixed_threshold_evaluation_written=use_probability_calibration,
        calibration_comparison=comparison,
    )


def _save_lightgbm_artifacts(
    *,
    fit: LightGBMFitArtifacts,
    evaluation: LightGBMEvaluationResult,
    input_parquet: str | Path,
    input_batch: InputBatchContext | None,
    target_column: str,
    split_plan: StreamingSplitPlan,
    split_strategy: str,
    run_label: str | None,
    optuna_trials: int,
    information_set: str,
    model_type: str,
    output_dir: Path,
    information_set_metadata: dict[str, object],
    train_limit: int | None,
    training_sampling_strategy: str | None,
    hyperparameters: dict[str, object],
) -> None:
    """Persist the native booster and the complete versioned model bundle."""

    if evaluation.fixed_threshold_evaluation_written != (
        evaluation.probability_calibrator is not None
    ):
        raise RuntimeError(
            "LightGBM calibration and fixed-threshold artifact state disagree."
        )

    model_path = target_model_path(
        target_column,
        split_strategy,
        run_label,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=model_type,
        filename=MODEL_FILENAME,
        optuna=optuna_trials > 0,
        information_set=information_set,
    )
    expected_run_variant = run_variant_slug(
        run_label,
        optuna=optuna_trials > 0,
    )
    if model_path.parent.parent.name != expected_run_variant:
        raise RuntimeError(
            "LightGBM model path does not match the resolved run variant: "
            f"expected {expected_run_variant!r}, found "
            f"{model_path.parent.parent.name!r}."
        )
    class_count = get_target_class_count(target_column)
    no_calibration_variant = (
        expected_run_variant == NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL
    )
    calibrated = evaluation.probability_calibrator is not None
    if no_calibration_variant and class_count != 2:
        raise RuntimeError(
            "The uncalibrated LightGBM threshold variant requires a binary fit."
        )
    if no_calibration_variant and calibrated:
        raise RuntimeError(
            "The uncalibrated LightGBM threshold variant cannot publish a "
            "probability calibrator."
        )
    if class_count == 2 and not no_calibration_variant and not calibrated:
        raise RuntimeError(
            "A calibrated binary LightGBM run variant requires a probability "
            "calibrator."
        )
    data_contract = build_training_data_contract(
        input_parquet=input_parquet,
        target_column=target_column,
        split_plan=serialize_streaming_split_plan(split_plan),
        preprocessor=fit.preprocessor,
        source_limit=split_plan.source_row_limit,
        train_limit=train_limit,
        training_sampling_strategy=training_sampling_strategy,
    )
    input_signature = data_contract.get("input_signature")
    if not isinstance(input_signature, str):
        raise RuntimeError("Current training data contract has no input SHA-256.")
    booster_path = publish_lightgbm_bundle(
        booster=fit.model,
        bundle={
            "artifact_format": "joblib",
            "bundle_contract": build_bundle_contract(model_family=MODEL_FAMILY),
            "data_contract": data_contract,
            "information_set": information_set,
            "information_set_metadata": information_set_metadata,
            "model_name": "LightGBM",
            "split_strategy": split_strategy,
            "model": fit.model,
            "probability_calibrator": evaluation.probability_calibrator,
            "preprocessor": fit.preprocessor,
            "target_column": target_column,
            "class_count": class_count,
            "input_parquet": str(input_parquet),
            "hyperparameters": hyperparameters,
            "metrics": evaluation.metrics,
        },
        model_path=model_path,
        compress=3,
    )
    additional_artifacts: dict[str, Path] = {
        "native_booster": booster_path,
        "classification_report_json": output_dir / "classification_report.json",
        "threshold_selection_json": output_dir / "threshold_selection.json",
    }
    if optuna_trials > 0:
        additional_artifacts.update(
            {
                "optuna_best_params_json": output_dir / "optuna_best_params.json",
                "optuna_trials_csv": output_dir / "optuna_trials.csv",
                "optuna_confirmation_csv": output_dir / "optuna_confirmation.csv",
            }
        )
    if evaluation.fixed_threshold_evaluation_written:
        additional_artifacts.update(
            {
                "probability_calibration_json": (
                    output_dir / "probability_calibration.json"
                ),
                **fixed_threshold_artifact_paths(output_dir),
            }
        )
    manifest_path = publish_run_generation(
        model_path.parent.parent,
        run_id=new_run_id(),
        context=RunGenerationContext(
            family=MODEL_FAMILY,
            profile=model_type,
            target=target_column,
            split=split_strategy,
            information_set=information_set,
            run_variant=expected_run_variant,
            input_batch=input_batch,
        ),
        model_bundle=model_path,
        test_predictions=output_dir / "test_predictions.parquet",
        metrics_json=output_dir / "metrics.json",
        metrics_csv=output_dir / "metrics.csv",
        additional_artifacts=additional_artifacts,
    )
    if evaluation.calibration_comparison is not None:
        seal_probability_calibration_comparison(
            evaluation.calibration_comparison,
            input_parquet=input_parquet,
            expected_input_parquet_sha256=input_signature,
            model_path=model_path,
            run_manifest_path=manifest_path,
        )
    print(f"Model bundle saved to {model_path}")
    print(f"Native LightGBM booster saved to {booster_path}")


def _train_and_analyze_streaming(
    *,
    input_parquet: str | Path,
    input_batch: InputBatchContext | None,
    target_column: str,
    split_plan: StreamingSplitPlan,
    calibration_split_timestamp: pd.Timestamp | None,
    threshold_split_timestamp: pd.Timestamp | None,
    split_strategy: str,
    train_limit: int | None,
    chunk_rows: int,
    max_iter: int,
    learning_rate: float,
    max_leaf_nodes: int,
    max_depth: int,
    min_child_samples: int,
    min_split_gain: float,
    subsample: float,
    colsample_bytree: float,
    reg_alpha: float,
    reg_lambda: float,
    device_type: str,
    feature_mode: str,
    max_bin: int,
    min_available_memory_gb: float,
    optuna_trials: int,
    optuna_timeout: int | None,
    optuna_early_stopping_rounds: int,
    optuna_validation_fraction: float,
    threshold_validation_fraction: float,
    threshold_tuning_rows: int | None,
    optuna_training_rows: int | None,
    optuna_search_validation_rows: int | None,
    optuna_confirmation_validation_rows: int | None,
    optuna_confirmation_top_k: int,
    optuna_sampling_strategy: str,
    optuna_min_positive_rows: int,
    optuna_min_precision: float,
    optuna_min_true_positives: int,
    optuna_min_predicted_positives: int,
    class_balance_strength: float,
    positive_weight_multiplier: float,
    decision_threshold: float | None,
    disable_probability_calibration: bool,
    shap_samples: int,
    shap_background_samples: int,
    kernel_shap_nsamples: int,
    training_sampling_strategy: str | None,
    run_label: str | None = None,
    information_set: str = DEFAULT_INFORMATION_SET,
    model_type: str = MODEL_TYPE_BASELINE,
    model_run_name: str = BASELINE_MODEL_RUN_NAME,
) -> dict[str, float]:
    """Train LightGBM from streamed rows and a native binary Dataset cache."""

    run_label = normalize_run_label(run_label)
    information_set = validate_information_set(information_set)
    if feature_mode != "native":
        raise ValueError(
            "The streaming backend currently supports feature_mode='native' only."
        )

    class_count = get_target_class_count(target_column)
    split = split_plan.test_split
    excluded_information_columns = information_set_exclusions_from_parquet(
        input_parquet,
        information_set=information_set,
        model_type=model_type,
    )
    expected_feature_columns = get_model_feature_set(
        information_set, model_type
    ).feature_columns
    dataset_cache_dir = shared_streaming_cache_dir(
        target_column,
        split_strategy,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=model_type,
        cache_scope=DATASET_CACHE_SCOPE,
        information_set=information_set,
    )
    tuning_cache_dir = shared_streaming_cache_dir(
        target_column,
        split_strategy,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=model_type,
        cache_scope=TUNING_CACHE_SCOPE,
        information_set=information_set,
    )
    train_partition_limit = train_limit
    tuned_params: dict[str, float | int] = {}
    optuna_selection_contract_metadata: dict[str, object] = {}
    optuna_confirmation_metadata: dict[str, object] = {}
    probability_calibrator: BinaryProbabilityCalibrator | None = None
    selected_decision_threshold = _validate_positive_class_threshold(decision_threshold)
    threshold_selection_artifact_written = False
    if optuna_sampling_strategy not in OPTUNA_SAMPLING_STRATEGIES:
        valid_strategies = ", ".join(OPTUNA_SAMPLING_STRATEGIES)
        raise ValueError(
            f"optuna_sampling_strategy must be one of: {valid_strategies}."
        )
    run_layout = target_run_layout(
        target_column,
        split_strategy,
        run_label,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=model_type,
        optuna=optuna_trials > 0,
        information_set=information_set,
    )
    run_layout.prepare()
    output_dir = run_layout.analysis_dir
    information_set_metadata = save_information_set_metadata(
        output_dir,
        information_set=information_set,
        model_type=model_type,
        excluded_columns=excluded_information_columns,
    )
    cache_dir = dataset_cache_dir
    use_explicit_validation = (
        split.split_strategy == SPLIT_STRATEGY_TIME
        and calibration_split_timestamp is not None
        and threshold_split_timestamp is not None
        and split.split_timestamp is not None
    ) or (
        split.split_strategy == SPLIT_STRATEGY_RESOURCE_EIC
        and bool(split_plan.calibration_resources)
        and bool(split_plan.threshold_resources)
        and bool(split.test_resources)
    )
    use_probability_calibration = (
        not disable_probability_calibration
        and use_explicit_validation
        and class_count == 2
    )
    if use_probability_calibration:
        selected_decision_threshold = None
    use_no_calibration_threshold_block = (
        disable_probability_calibration
        and split.split_strategy == SPLIT_STRATEGY_TIME
        and use_explicit_validation
        and class_count == 2
    )
    base_train_split_timestamp = (
        threshold_split_timestamp
        if use_no_calibration_threshold_block
        else calibration_split_timestamp
    )
    fit_split = (
        StreamingSplit(
            split_strategy=SPLIT_STRATEGY_TIME,
            split_timestamp=base_train_split_timestamp,
            purge_hours=split_plan.purge_hours,
            source_row_limit=split_plan.source_row_limit,
        )
        if use_no_calibration_threshold_block
        else data_io_fit_split_from_plan(split_plan)
    )

    if optuna_trials > 0:
        training_rows = (
            None
            if optuna_training_rows is None or optuna_training_rows <= 0
            else optuna_training_rows
        )
        search_validation_rows = (
            None
            if optuna_search_validation_rows is None
            or optuna_search_validation_rows <= 0
            else optuna_search_validation_rows
        )
        confirmation_validation_rows = (
            None
            if optuna_confirmation_validation_rows is None
            or optuna_confirmation_validation_rows <= 0
            else optuna_confirmation_validation_rows
        )
        selection_contract = build_optuna_selection_contract(
            split_strategy=split_plan.split_strategy,
            training_sampling_strategy=training_sampling_strategy,
            frame_sampling_strategy=optuna_sampling_strategy,
            class_count=class_count,
            n_trials=optuna_trials,
            timeout_seconds=optuna_timeout,
            early_stopping_rounds=optuna_early_stopping_rounds,
            training_rows=training_rows,
            search_validation_rows=search_validation_rows,
            confirmation_validation_rows=confirmation_validation_rows,
            confirmation_top_k=optuna_confirmation_top_k,
            min_precision=optuna_min_precision,
            min_true_positives=optuna_min_true_positives,
            min_predicted_positives=optuna_min_predicted_positives,
            search_space_version=lightgbm_support.OPTUNA_SEARCH_SPACE_VERSION,
        )
        optuna_selection_contract_metadata = dict(selection_contract)
        print(
            f"Loading two-stage Optuna frames for {target_column}: "
            f"train={'all' if training_rows is None else training_rows}, "
            "Search-validation="
            f"{'all' if search_validation_rows is None else search_validation_rows}, "
            "Confirmation-validation="
            f"{'all' if confirmation_validation_rows is None else confirmation_validation_rows}, "
            f"top_k={optuna_confirmation_top_k}, strategy={optuna_sampling_strategy}"
        )
        (
            tuning_frame,
            search_validation_frame,
            confirmation_frame,
            optuna_split_metadata,
        ) = data_io_load_or_create_lightgbm_tuning_frames(
            cache_dir=tuning_cache_dir,
            input_parquet=input_parquet,
            target_column=target_column,
            split_plan=split_plan,
            chunk_rows=chunk_rows,
            train_partition_limit=train_partition_limit,
            training_rows=training_rows,
            search_validation_rows=search_validation_rows,
            confirmation_validation_rows=confirmation_validation_rows,
            sampling_strategy=optuna_sampling_strategy,
            min_positive_rows=optuna_min_positive_rows,
            class_count=class_count,
            feature_columns=expected_feature_columns,
            optuna_selection_contract=selection_contract,
            frame_loader=lambda: _load_optuna_frames(
                input_parquet=input_parquet,
                target_column=target_column,
                split_plan=split_plan,
                chunk_rows=chunk_rows,
                train_partition_limit=train_partition_limit,
                training_rows=training_rows,
                search_validation_rows=search_validation_rows,
                confirmation_validation_rows=confirmation_validation_rows,
                sampling_strategy=optuna_sampling_strategy,
                min_positive_rows=optuna_min_positive_rows,
                class_count=class_count,
                selection_contract=selection_contract,
                feature_columns=expected_feature_columns,
            ),
        )
        raw_tuning_sampling_contract = optuna_split_metadata.get("sampling_contract")
        if not isinstance(raw_tuning_sampling_contract, Mapping):
            raise RuntimeError(
                "Optuna split metadata is missing its tuning sampling contract."
            )
        tuning_sampling_contract = dict(raw_tuning_sampling_contract)
        training_frame_is_pre_sampled = bool(
            tuning_sampling_contract.get("training_frame_pre_sampled")
        )
        tuning_frame = _drop_excluded_information_columns(
            tuning_frame,
            excluded_information_columns,
            target_column=target_column,
        )
        search_validation_frame = _drop_excluded_information_columns(
            search_validation_frame,
            excluded_information_columns,
            target_column=target_column,
        )
        confirmation_frame = _drop_excluded_information_columns(
            confirmation_frame,
            excluded_information_columns,
            target_column=target_column,
        )
        search_best_params, study = optimize_lightgbm_hyperparameters(
            tuning_frame,
            target_column=target_column,
            class_count=class_count,
            n_trials=optuna_trials,
            timeout=optuna_timeout,
            validation_fraction=optuna_validation_fraction,
            validation_frame=search_validation_frame,
            device_type=device_type,
            feature_mode=feature_mode,
            max_bin=max_bin,
            class_balance_strength=class_balance_strength,
            positive_weight_multiplier=positive_weight_multiplier,
            early_stopping_rounds=optuna_early_stopping_rounds,
            training_sampling_strategy=training_sampling_strategy,
            training_frame_is_pre_sampled=training_frame_is_pre_sampled,
            feature_columns=expected_feature_columns,
        )
        tuned_params, confirmation_metadata = confirm_lightgbm_hyperparameters(
            tuning_frame,
            confirmation_frame,
            study=study,
            search_best_params=search_best_params,
            target_column=target_column,
            class_count=class_count,
            top_k=optuna_confirmation_top_k,
            device_type=device_type,
            feature_mode=feature_mode,
            max_bin=max_bin,
            training_sampling_strategy=training_sampling_strategy,
            training_frame_is_pre_sampled=training_frame_is_pre_sampled,
            feature_columns=expected_feature_columns,
        )
        optuna_confirmation_metadata = dict(confirmation_metadata)
        study.set_user_attr("selection_split", optuna_split_metadata)
        study.set_user_attr("selection_contract", selection_contract)
        study.set_user_attr("confirmation_status", confirmation_metadata.get("status"))
        _save_optuna_study(
            study,
            output_dir,
            tuned_params,
            min_precision=optuna_min_precision,
            min_true_positives=optuna_min_true_positives,
            min_predicted_positives=optuna_min_predicted_positives,
            decision_threshold=selected_decision_threshold,
            tuning_sampling_contract=tuning_sampling_contract,
            selection_contract=selection_contract,
            confirmation_metadata=confirmation_metadata,
        )
        search_best_trial = _study_best_trial_or_none(study)
        search_value_label = (
            f"{float(search_best_trial.value):.4f}"
            if search_best_trial is not None
            else "no completed trial; using reference fallback"
        )
        confirmation_value = confirmation_metadata.get("winner_confirmation_value")
        confirmation_value_label = (
            f"{float(confirmation_value):.4f}"
            if confirmation_value is not None
            else str(confirmation_metadata.get("status"))
        )
        threshold_status = (
            f"explicit threshold={selected_decision_threshold}"
            if selected_decision_threshold is not None
            else "threshold deferred to held-out block"
        )
        print(
            f"Optuna Search best {OPTUNA_OBJECTIVE_METRIC}={search_value_label}; "
            f"Confirmation winner={confirmation_value_label}; "
            f"{threshold_status}; params={tuned_params}"
        )
        confirmation_status = str(confirmation_metadata.get("status"))
        if confirmation_status in {
            "skipped_empty_confirmation_inputs",
            "skipped_invalid_confirmation_sample",
            "failed_no_valid_confirmation_candidate",
        }:
            raise RuntimeError(
                "Optuna Confirmation did not produce a valid winner: "
                f"{confirmation_status}. See optuna_best_params.json."
            )
        max_iter = int(tuned_params.get("max_iter", max_iter))
        learning_rate = float(tuned_params.get("learning_rate", learning_rate))
        max_leaf_nodes = int(tuned_params.get("max_leaf_nodes", max_leaf_nodes))
        max_depth = int(tuned_params.get("max_depth", max_depth))
        min_child_samples = int(
            tuned_params.get("min_child_samples", min_child_samples)
        )
        min_split_gain = float(tuned_params.get("min_split_gain", min_split_gain))
        subsample = float(tuned_params.get("subsample", subsample))
        colsample_bytree = float(tuned_params.get("colsample_bytree", colsample_bytree))
        reg_alpha = float(tuned_params.get("reg_alpha", reg_alpha))
        reg_lambda = float(tuned_params.get("reg_lambda", reg_lambda))
        class_balance_strength = float(
            tuned_params.get("class_balance_strength", class_balance_strength)
        )
        positive_weight_multiplier = float(
            tuned_params.get("positive_weight_multiplier", positive_weight_multiplier)
        )
        del (
            tuning_frame,
            search_validation_frame,
            confirmation_frame,
            study,
        )
        gc.collect()
    elif (
        selected_decision_threshold is None
        and class_count == 2
        and not use_probability_calibration
    ):
        tuning_limit = (
            None
            if threshold_tuning_rows is None or threshold_tuning_rows <= 0
            else threshold_tuning_rows
        )
        print(
            f"Selecting decision threshold for {target_column} without Optuna: "
            f"objective={DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC}, "
            f"{'all train rows' if tuning_limit is None else tuning_limit} tuning rows, "
            f"validation_fraction={threshold_validation_fraction}, "
            f"strategy={optuna_sampling_strategy}"
        )
        if split.split_strategy == SPLIT_STRATEGY_TIME and use_explicit_validation:
            threshold_train_end_timestamp = (
                threshold_split_timestamp
                if use_no_calibration_threshold_block
                else calibration_split_timestamp
            )
            threshold_validation_start_timestamp = (
                threshold_split_timestamp
                if use_no_calibration_threshold_block
                else calibration_split_timestamp
            )
            train_rows, validation_rows = _split_tuning_row_budget(
                tuning_limit,
                validation_fraction=threshold_validation_fraction,
            )
            tuning_frame = data_io_load_streaming_time_window_frame(
                input_parquet=input_parquet,
                target_column=target_column,
                start_timestamp=None,
                end_timestamp=threshold_train_end_timestamp,
                chunk_rows=chunk_rows,
                max_rows=train_rows,
                sampling_strategy=optuna_sampling_strategy,
                min_positive_rows=optuna_min_positive_rows,
                class_count=class_count,
                sample_label="threshold train",
                allowed_feature_columns=expected_feature_columns,
                purge_hours=split_plan.purge_hours,
                source_row_limit=split_plan.source_row_limit,
            )
            validation_frame = data_io_load_streaming_time_window_frame(
                input_parquet=input_parquet,
                target_column=target_column,
                start_timestamp=threshold_validation_start_timestamp,
                end_timestamp=split.split_timestamp,
                chunk_rows=chunk_rows,
                max_rows=validation_rows,
                sampling_strategy=optuna_sampling_strategy,
                min_positive_rows=optuna_min_positive_rows,
                class_count=class_count,
                sample_label="threshold validation",
                allowed_feature_columns=expected_feature_columns,
                purge_hours=split_plan.purge_hours,
                source_row_limit=split_plan.source_row_limit,
            )
        else:
            tuning_frame = data_io_load_streaming_tuning_frame(
                input_parquet=input_parquet,
                target_column=target_column,
                split=fit_split,
                chunk_rows=chunk_rows,
                train_limit=train_partition_limit,
                max_rows=tuning_limit,
                sampling_strategy=optuna_sampling_strategy,
                allowed_feature_columns=expected_feature_columns,
            )
            validation_frame = None
        tuning_frame = _drop_excluded_information_columns(
            tuning_frame,
            excluded_information_columns,
            target_column=target_column,
        )
        if validation_frame is not None:
            validation_frame = _drop_excluded_information_columns(
                validation_frame,
                excluded_information_columns,
                target_column=target_column,
            )
        selected_decision_threshold, threshold_metrics, threshold_device_type = (
            _select_decision_threshold_for_params(
                tuning_frame,
                target_column=target_column,
                class_count=class_count,
                validation_fraction=threshold_validation_fraction,
                validation_frame=validation_frame,
                max_iter=max_iter,
                learning_rate=learning_rate,
                max_leaf_nodes=max_leaf_nodes,
                max_depth=max_depth,
                min_child_samples=min_child_samples,
                min_split_gain=min_split_gain,
                subsample=subsample,
                colsample_bytree=colsample_bytree,
                reg_alpha=reg_alpha,
                reg_lambda=reg_lambda,
                max_bin=max_bin,
                device_type=device_type,
                feature_mode=feature_mode,
                class_balance_strength=class_balance_strength,
                positive_weight_multiplier=positive_weight_multiplier,
                objective_metric=DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
                min_precision=optuna_min_precision,
                min_true_positives=optuna_min_true_positives,
                min_predicted_positives=optuna_min_predicted_positives,
                feature_columns=expected_feature_columns,
            )
        )
        _save_threshold_selection(
            output_dir,
            objective_metric=DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
            decision_threshold=selected_decision_threshold,
            metrics=threshold_metrics,
            requested_device_type=device_type,
            effective_device_type=threshold_device_type,
        )
        threshold_selection_artifact_written = True
        print(
            f"Selected threshold for {target_column}: "
            f"{selected_decision_threshold if selected_decision_threshold is not None else 'none'} "
            f"({DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC}="
            f"{threshold_metrics.get(f'selection_value_{DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC}', float('nan')):.4f})"
        )
        del tuning_frame
        if validation_frame is not None:
            del validation_frame
        gc.collect()

    fit = _fit_streaming_lightgbm(
        input_parquet=input_parquet,
        target_column=target_column,
        fit_split=fit_split,
        split_strategy=split_strategy,
        chunk_rows=chunk_rows,
        train_limit=train_partition_limit,
        training_sampling_strategy=training_sampling_strategy,
        class_count=class_count,
        excluded_information_columns=excluded_information_columns,
        expected_feature_columns=expected_feature_columns,
        cache_dir=cache_dir,
        feature_sample_rows=shap_background_samples,
        config=LightGBMFitConfig(
            max_iter=max_iter,
            learning_rate=learning_rate,
            max_leaf_nodes=max_leaf_nodes,
            max_depth=max_depth,
            min_child_samples=min_child_samples,
            min_split_gain=min_split_gain,
            subsample=subsample,
            colsample_bytree=colsample_bytree,
            reg_alpha=reg_alpha,
            reg_lambda=reg_lambda,
            device_type=device_type,
            max_bin=max_bin,
            min_available_memory_gb=min_available_memory_gb,
            class_balance_strength=class_balance_strength,
            positive_weight_multiplier=positive_weight_multiplier,
        ),
    )
    device_type = fit.effective_device_type
    evaluation = _evaluate_streaming_lightgbm(
        fit=fit,
        input_parquet=input_parquet,
        target_column=target_column,
        split_plan=split_plan,
        split=split,
        split_strategy=split_strategy,
        chunk_rows=chunk_rows,
        class_count=class_count,
        output_dir=output_dir,
        information_set=information_set,
        model_type=model_type,
        model_run_name=model_run_name,
        use_probability_calibration=use_probability_calibration,
        use_threshold_partition=use_explicit_validation,
        calibration_split_timestamp=calibration_split_timestamp,
        threshold_split_timestamp=threshold_split_timestamp,
        selected_decision_threshold=selected_decision_threshold,
        optuna_min_precision=optuna_min_precision,
        optuna_min_true_positives=optuna_min_true_positives,
        optuna_min_predicted_positives=optuna_min_predicted_positives,
        shap_samples=shap_samples,
        shap_background_samples=shap_background_samples,
        kernel_shap_nsamples=kernel_shap_nsamples,
        run_label=run_label,
        optuna_trials=optuna_trials,
        threshold_selection_artifact_written=(threshold_selection_artifact_written),
    )
    probability_calibrator = evaluation.probability_calibrator
    selected_decision_threshold = evaluation.selected_decision_threshold

    hyperparameters = {
        "max_iter": max_iter,
        "learning_rate": learning_rate,
        "max_leaf_nodes": max_leaf_nodes,
        "max_depth": max_depth,
        "min_child_samples": min_child_samples,
        "min_split_gain": min_split_gain,
        "subsample": subsample,
        "colsample_bytree": colsample_bytree,
        "reg_alpha": reg_alpha,
        "reg_lambda": reg_lambda,
        "class_balance_strength": class_balance_strength,
        "positive_weight_multiplier": positive_weight_multiplier,
        "device_type": device_type,
        "feature_mode": feature_mode,
        "max_bin": max_bin,
        "split_strategy": split_strategy,
        "train_limit": train_limit,
        "source_limit": split_plan.source_row_limit,
        "training_sampling_strategy": training_sampling_strategy,
        "chunk_rows": chunk_rows,
        "base_train_split_timestamp": str(fit_split.split_timestamp)
        if fit_split.split_timestamp is not None
        else None,
        "calibration_split_timestamp": str(calibration_split_timestamp)
        if calibration_split_timestamp is not None
        else None,
        "threshold_split_timestamp": str(threshold_split_timestamp)
        if threshold_split_timestamp is not None
        else None,
        "test_split_timestamp": str(split.split_timestamp)
        if split.split_timestamp is not None
        else None,
        "cache_dir": str(cache_dir),
        "optuna_tuning_cache_dir": (
            str(tuning_cache_dir) if optuna_trials > 0 else None
        ),
        "train_dataset_path": str(fit.train_dataset_path),
        "train_feature_sample_path": str(fit.train_feature_sample_path),
        "threshold_tuning_rows": threshold_tuning_rows,
        "optuna_training_rows": optuna_training_rows,
        "optuna_search_validation_rows": optuna_search_validation_rows,
        "optuna_confirmation_validation_rows": (optuna_confirmation_validation_rows),
        "optuna_confirmation_top_k": optuna_confirmation_top_k,
        "optuna_early_stopping_rounds": optuna_early_stopping_rounds,
        "threshold_validation_fraction": threshold_validation_fraction,
        "disable_probability_calibration": disable_probability_calibration,
        "no_calibration_threshold_block": use_no_calibration_threshold_block,
        "optuna_sampling_strategy": optuna_sampling_strategy,
        "run_label": run_label,
        "optuna_min_positive_rows": optuna_min_positive_rows,
        "optuna_objective_metric": OPTUNA_OBJECTIVE_METRIC,
        "optuna_min_precision": optuna_min_precision,
        "optuna_min_true_positives": optuna_min_true_positives,
        "optuna_min_predicted_positives": optuna_min_predicted_positives,
        "decision_threshold": selected_decision_threshold,
        "probability_calibration": {
            "enabled": bool(use_probability_calibration),
            "applied": probability_calibrator is not None,
            "method": probability_calibrator.method
            if probability_calibrator is not None
            else None,
        },
        "optuna_best_params": tuned_params,
        "optuna_selection_contract": optuna_selection_contract_metadata,
        "optuna_confirmation": optuna_confirmation_metadata,
        "information_set": information_set,
    }

    _save_lightgbm_artifacts(
        fit=fit,
        evaluation=evaluation,
        input_parquet=input_parquet,
        input_batch=input_batch,
        target_column=target_column,
        split_plan=split_plan,
        split_strategy=split_strategy,
        run_label=run_label,
        optuna_trials=optuna_trials,
        information_set=information_set,
        model_type=model_type,
        output_dir=output_dir,
        information_set_metadata=information_set_metadata,
        train_limit=train_limit,
        training_sampling_strategy=training_sampling_strategy,
        hyperparameters=hyperparameters,
    )
    return evaluation.metrics


def train_and_analyze_model(
    *,
    input_parquet: str | Path | None = None,
    information_set: str = DEFAULT_INFORMATION_SET,
    model_type: str = MODEL_TYPE_BASELINE,
    target_column: str = DEFAULT_TARGET_COLUMN,
    limit: int | None = None,
    train_limit: int | None = None,
    chunk_rows: int = DEFAULT_LIGHTGBM_PARQUET_BATCH_ROWS,
    max_iter: int = 300,
    learning_rate: float = 0.05,
    max_leaf_nodes: int = 31,
    max_depth: int = 6,
    min_child_samples: int = 20,
    min_split_gain: float = 0.0,
    subsample: float = 0.85,
    colsample_bytree: float = 0.85,
    reg_alpha: float = 0.0,
    reg_lambda: float = 1.0,
    device_type: str = DEFAULT_LIGHTGBM_DEVICE_TYPE,
    feature_mode: str = DEFAULT_LIGHTGBM_FEATURE_MODE,
    max_bin: int = DEFAULT_LIGHTGBM_MAX_BIN,
    min_available_memory_gb: float = DEFAULT_LIGHTGBM_MIN_AVAILABLE_MEMORY_GB,
    optuna_trials: int = 0,
    optuna_timeout: int | None = None,
    optuna_early_stopping_rounds: int = DEFAULT_OPTUNA_EARLY_STOPPING_ROUNDS,
    threshold_tuning_rows: int | None = DEFAULT_THRESHOLD_TUNING_ROWS,
    optuna_training_rows: int | None = DEFAULT_OPTUNA_TRAINING_ROWS,
    optuna_search_validation_rows: int | None = (DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS),
    optuna_confirmation_validation_rows: int | None = (
        DEFAULT_OPTUNA_CONFIRMATION_VALIDATION_ROWS
    ),
    optuna_confirmation_top_k: int = DEFAULT_OPTUNA_CONFIRMATION_TOP_K,
    threshold_validation_fraction: float = MODEL_OPTUNA_VALIDATION_FRACTION,
    optuna_sampling_strategy: str = DEFAULT_OPTUNA_SAMPLING_STRATEGY,
    optuna_min_positive_rows: int = DEFAULT_OPTUNA_MIN_POSITIVE_ROWS,
    optuna_min_precision: float = DEFAULT_OPTUNA_MIN_PRECISION,
    optuna_min_true_positives: int = DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
    optuna_min_predicted_positives: int = DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
    class_balance_strength: float = DEFAULT_CLASS_BALANCE_STRENGTH,
    positive_weight_multiplier: float = DEFAULT_POSITIVE_WEIGHT_MULTIPLIER,
    decision_threshold: float | None = None,
    disable_probability_calibration: bool = False,
    shap_samples: int = DEFAULT_SHAP_SAMPLE_ROWS,
    shap_background_samples: int = DEFAULT_SHAP_BACKGROUND_ROWS,
    kernel_shap_nsamples: int = DEFAULT_KERNEL_SHAP_NSAMPLES,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    run_label: str | None = None,
    downsampled: bool = False,
) -> dict[str, float]:
    """Train LightGBM for one target under an explicit information set."""

    model_run_name = _resolve_lightgbm_model_run_name(model_type)
    information_set = validate_information_set(information_set)
    run_label, disable_probability_calibration = resolve_lightgbm_run_configuration(
        run_label=run_label,
        downsampled=downsampled,
        optuna_trials=optuna_trials,
        disable_probability_calibration=disable_probability_calibration,
        split_strategy=split_strategy,
    )
    if optuna_confirmation_top_k <= 0:
        raise ValueError("optuna_confirmation_top_k must be positive.")
    (
        optuna_training_rows,
        optuna_search_validation_rows,
        optuna_confirmation_validation_rows,
    ) = _resolve_optuna_row_caps(
        training_rows=optuna_training_rows,
        search_validation_rows=optuna_search_validation_rows,
        confirmation_validation_rows=optuna_confirmation_validation_rows,
    )
    threshold_tuning_rows = _normalize_optional_row_cap(
        threshold_tuning_rows,
        name="threshold_tuning_rows",
    )
    parquet_path = validate_parquet_input_for_profile(
        parquet_path_for_model_profile(information_set, model_type)
        if input_parquet is None
        else input_parquet,
        information_set=information_set,
        model_type=model_type,
    )
    run_input_batch = input_batch_context(
        parquet_path,
        information_set=information_set,
        model_type=model_type,
    )
    split_plan = infer_model_streaming_split_plan(
        input_parquet=parquet_path,
        target_column=target_column,
        limit=limit,
        chunk_rows=chunk_rows,
        split_strategy=split_strategy,
    )
    split = split_plan.test_split
    calibration_split_timestamp = split_plan.calibration_start_timestamp
    threshold_split_timestamp = split_plan.threshold_start_timestamp
    if split.split_timestamp is not None:
        print(
            f"LightGBM split for {target_column}: test starts at {split.split_timestamp}"
        )
        print(
            f"LightGBM calibration split for {target_column}: "
            f"calibration starts at {calibration_split_timestamp}, "
            f"threshold starts at {threshold_split_timestamp}"
        )
    elif split.test_resources:
        print(
            f"LightGBM resource split for {target_column}: "
            f"train={len(split_plan.train_resources)}, "
            f"calibration={len(split_plan.calibration_resources)}, "
            f"threshold={len(split_plan.threshold_resources)}, "
            f"test={len(split.test_resources)} resource_eic values"
        )
    if train_limit is not None:
        if train_limit <= 0:
            raise ValueError("train_limit must be a positive integer.")
        print(
            f"Limiting training partition for {target_column} to {train_limit} loaded rows."
        )
    return _train_and_analyze_streaming(
        input_parquet=parquet_path,
        input_batch=run_input_batch,
        target_column=target_column,
        split_plan=split_plan,
        calibration_split_timestamp=calibration_split_timestamp,
        threshold_split_timestamp=threshold_split_timestamp,
        split_strategy=split_strategy,
        train_limit=train_limit,
        chunk_rows=chunk_rows,
        max_iter=max_iter,
        learning_rate=learning_rate,
        max_leaf_nodes=max_leaf_nodes,
        max_depth=max_depth,
        min_child_samples=min_child_samples,
        min_split_gain=min_split_gain,
        subsample=subsample,
        colsample_bytree=colsample_bytree,
        reg_alpha=reg_alpha,
        reg_lambda=reg_lambda,
        device_type=device_type,
        feature_mode=feature_mode,
        max_bin=max_bin,
        min_available_memory_gb=min_available_memory_gb,
        optuna_trials=optuna_trials,
        optuna_timeout=optuna_timeout,
        optuna_early_stopping_rounds=optuna_early_stopping_rounds,
        optuna_validation_fraction=MODEL_OPTUNA_VALIDATION_FRACTION,
        threshold_validation_fraction=threshold_validation_fraction,
        threshold_tuning_rows=threshold_tuning_rows,
        optuna_training_rows=optuna_training_rows,
        optuna_search_validation_rows=optuna_search_validation_rows,
        optuna_confirmation_validation_rows=(optuna_confirmation_validation_rows),
        optuna_confirmation_top_k=optuna_confirmation_top_k,
        optuna_sampling_strategy=optuna_sampling_strategy,
        optuna_min_positive_rows=optuna_min_positive_rows,
        optuna_min_precision=optuna_min_precision,
        optuna_min_true_positives=optuna_min_true_positives,
        optuna_min_predicted_positives=optuna_min_predicted_positives,
        class_balance_strength=class_balance_strength,
        positive_weight_multiplier=positive_weight_multiplier,
        decision_threshold=decision_threshold,
        disable_probability_calibration=disable_probability_calibration,
        shap_samples=shap_samples,
        shap_background_samples=shap_background_samples,
        kernel_shap_nsamples=kernel_shap_nsamples,
        training_sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY
        if downsampled
        else None,
        run_label=run_label,
        information_set=information_set,
        model_type=model_type,
        model_run_name=model_run_name,
    )


def compare_existing_model_calibrations(
    *,
    input_parquet: str | Path | None = None,
    information_set: str = DEFAULT_INFORMATION_SET,
    model_type: str = MODEL_TYPE_BASELINE,
    target_column: str = DEFAULT_TARGET_COLUMN,
    chunk_rows: int = DEFAULT_LIGHTGBM_PARQUET_BATCH_ROWS,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    run_label: str | None = None,
    downsampled: bool = False,
    optuna_trials: int = 0,
    optuna_min_precision: float = DEFAULT_OPTUNA_MIN_PRECISION,
    optuna_min_true_positives: int = DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
    optuna_min_predicted_positives: int = DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
) -> CalibrationComparisonResult:
    """Compare calibrators for one validated fitted model without retraining it."""

    model_run_name = _resolve_lightgbm_model_run_name(model_type)
    information_set = validate_information_set(information_set)
    run_label, calibration_disabled = resolve_lightgbm_run_configuration(
        run_label=run_label,
        downsampled=downsampled,
        optuna_trials=optuna_trials,
        disable_probability_calibration=False,
        split_strategy=split_strategy,
    )
    if calibration_disabled:
        raise ValueError(
            "Calibration comparison cannot reuse the no-calibration training variant "
            "because its nominal calibration block was part of model fitting."
        )
    parquet_path = validate_parquet_input_for_profile(
        parquet_path_for_model_profile(information_set, model_type)
        if input_parquet is None
        else input_parquet,
        information_set=information_set,
        model_type=model_type,
    )
    run_layout = target_run_layout(
        target_column,
        split_strategy,
        run_label,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=model_type,
        optuna=optuna_trials > 0,
        information_set=information_set,
    )
    model_path = run_layout.model_path(MODEL_FILENAME)
    training_sampling_strategy = CASE_CONTROL_SAMPLING_STRATEGY if downsampled else None
    bundle = load_current_model_bundle(
        model_path,
        expected_model_family=MODEL_FAMILY,
        expected_input_parquet=parquet_path,
        expected_target_column=target_column,
        expected_split_strategy=split_strategy,
        expected_information_set=information_set,
        expected_model_profile=model_type,
        require_full_run=True,
        expected_training_sampling_strategy=training_sampling_strategy,
    )
    class_count = int(bundle.get("class_count", 0))
    if class_count != 2:
        raise ValueError("Calibration comparison requires a binary model bundle.")
    model = bundle.get("model")
    preprocessor = bundle.get("preprocessor")
    if model is None or preprocessor is None:
        raise ValueError("The LightGBM bundle has no fitted model or preprocessor.")
    get_feature_names = getattr(preprocessor, "get_native_feature_names", None)
    if not callable(get_feature_names):
        raise TypeError(
            "The LightGBM preprocessor has no native feature-name contract."
        )
    feature_names = list(get_feature_names())
    data_contract = bundle.get("data_contract")
    if not isinstance(data_contract, Mapping):
        raise ValueError("The LightGBM bundle has no training-data contract.")
    serialized_split_plan = data_contract.get("split_plan")
    if not isinstance(serialized_split_plan, Mapping):
        raise ValueError("The LightGBM bundle has no serialized split plan.")
    input_signature = data_contract.get("input_signature")
    if not isinstance(input_signature, str):
        raise ValueError(
            "The validated LightGBM bundle has no normalized input SHA-256."
        )
    split_plan = deserialize_streaming_split_plan(serialized_split_plan)

    print(
        f"Collecting held-out predictions for calibration-only LightGBM target: "
        f"{target_column}"
    )
    heldout_predictions = data_io_collect_streaming_heldout_predictions(
        input_parquet=parquet_path,
        target_column=target_column,
        split_plan=split_plan,
        chunk_rows=chunk_rows,
        class_count=class_count,
        allowed_feature_columns=feature_names,
        transform_chunk=lambda chunk: data_io_chunk_to_streaming_matrix(
            chunk,
            preprocessor,
        ),
        predict_features=lambda features: _booster_predict_normalized_probabilities(
            model,
            features,
            class_count=class_count,
        ),
        max_feature_sample_rows=0,
    )
    hyperparameters = bundle.get("hyperparameters")
    device_type = (
        str(hyperparameters.get("device_type", "existing_bundle"))
        if isinstance(hyperparameters, Mapping)
        else "existing_bundle"
    )
    comparison = write_probability_calibration_comparison(
        run_layout.analysis_dir,
        target_column=target_column,
        calibration_target=heldout_predictions.calibration_target,
        raw_calibration_probabilities=heldout_predictions.calibration_probabilities,
        threshold_target=heldout_predictions.threshold_target,
        raw_threshold_probabilities=heldout_predictions.threshold_probabilities,
        test_target=heldout_predictions.test_target,
        raw_test_probabilities=heldout_predictions.test_probabilities,
        partition_metadata=streaming_partition_metadata(
            split_plan=split_plan,
            calibration_start_timestamp=split_plan.calibration_start_timestamp,
            threshold_start_timestamp=split_plan.threshold_start_timestamp,
            test_start_timestamp=split_plan.test_start_timestamp,
        ),
        device_type=device_type,
        objective_metric=DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
        min_precision=optuna_min_precision,
        min_true_positives=optuna_min_true_positives,
        min_predicted_positives=optuna_min_predicted_positives,
        source_context={
            "model_family": MODEL_FAMILY,
            "model_profile": model_type,
            "model_name": model_run_name,
            "information_set": information_set,
            "split_strategy": split_strategy,
            "run_variant": run_variant_slug(
                run_label,
                optuna=optuna_trials > 0,
            ),
            "split_plan": dict(serialized_split_plan),
            "source_mode": "existing_bundle_calibration_only",
        },
    )
    seal_probability_calibration_comparison(
        comparison,
        input_parquet=parquet_path,
        expected_input_parquet_sha256=input_signature,
        model_path=model_path,
        run_manifest_path=model_path.parent.parent / "run_manifest.json",
    )
    print(f"Calibration comparison saved to {comparison.output_dir}")
    return comparison


def compare_existing_model_calibration_grid(
    *,
    target_columns: tuple[str, ...],
    input_parquet: str | Path | None = None,
    information_set: str = DEFAULT_INFORMATION_SET,
    model_type: str = MODEL_TYPE_BASELINE,
    chunk_rows: int = DEFAULT_LIGHTGBM_PARQUET_BATCH_ROWS,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    run_label: str | None = None,
    downsampled: bool = False,
    optuna_trials: int = 0,
    optuna_min_precision: float = DEFAULT_OPTUNA_MIN_PRECISION,
    optuna_min_true_positives: int = DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
    optuna_min_predicted_positives: int = DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
) -> dict[str, dict[str, dict[str, float | str]]]:
    """Compare calibrators for existing target bundles without fitting base models."""

    if not target_columns:
        raise ValueError("target_columns must contain at least one target column.")
    results: dict[str, dict[str, dict[str, float | str]]] = {}
    for target_column in target_columns:
        print(f"Calibration-only LightGBM target: {target_column}")
        comparison = compare_existing_model_calibrations(
            input_parquet=input_parquet,
            information_set=information_set,
            model_type=model_type,
            target_column=target_column,
            chunk_rows=chunk_rows,
            split_strategy=split_strategy,
            run_label=run_label,
            downsampled=downsampled,
            optuna_trials=optuna_trials,
            optuna_min_precision=optuna_min_precision,
            optuna_min_true_positives=optuna_min_true_positives,
            optuna_min_predicted_positives=optuna_min_predicted_positives,
        )
        results[target_column] = comparison.metrics
        gc.collect()
    return results


def train_exponential_grid(
    *,
    input_parquet: str | Path | None = None,
    information_set: str = DEFAULT_INFORMATION_SET,
    model_type: str = MODEL_TYPE_BASELINE,
    target_columns: tuple[str, ...] = START_TARGET_COLUMNS,
    limit: int | None = None,
    train_limit: int | None = None,
    chunk_rows: int = DEFAULT_LIGHTGBM_PARQUET_BATCH_ROWS,
    max_iter: int = 300,
    learning_rate: float = 0.05,
    max_leaf_nodes: int = 31,
    max_depth: int = 6,
    min_child_samples: int = 20,
    min_split_gain: float = 0.0,
    subsample: float = 0.85,
    colsample_bytree: float = 0.85,
    reg_alpha: float = 0.0,
    reg_lambda: float = 1.0,
    device_type: str = DEFAULT_LIGHTGBM_DEVICE_TYPE,
    feature_mode: str = DEFAULT_LIGHTGBM_FEATURE_MODE,
    max_bin: int = DEFAULT_LIGHTGBM_MAX_BIN,
    min_available_memory_gb: float = DEFAULT_LIGHTGBM_MIN_AVAILABLE_MEMORY_GB,
    optuna_trials: int = 0,
    optuna_timeout: int | None = None,
    optuna_early_stopping_rounds: int = DEFAULT_OPTUNA_EARLY_STOPPING_ROUNDS,
    threshold_tuning_rows: int | None = DEFAULT_THRESHOLD_TUNING_ROWS,
    optuna_training_rows: int | None = DEFAULT_OPTUNA_TRAINING_ROWS,
    optuna_search_validation_rows: int | None = (DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS),
    optuna_confirmation_validation_rows: int | None = (
        DEFAULT_OPTUNA_CONFIRMATION_VALIDATION_ROWS
    ),
    optuna_confirmation_top_k: int = DEFAULT_OPTUNA_CONFIRMATION_TOP_K,
    threshold_validation_fraction: float = MODEL_OPTUNA_VALIDATION_FRACTION,
    optuna_sampling_strategy: str = DEFAULT_OPTUNA_SAMPLING_STRATEGY,
    optuna_min_positive_rows: int = DEFAULT_OPTUNA_MIN_POSITIVE_ROWS,
    optuna_min_precision: float = DEFAULT_OPTUNA_MIN_PRECISION,
    optuna_min_true_positives: int = DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
    optuna_min_predicted_positives: int = DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
    class_balance_strength: float = DEFAULT_CLASS_BALANCE_STRENGTH,
    positive_weight_multiplier: float = DEFAULT_POSITIVE_WEIGHT_MULTIPLIER,
    decision_threshold: float | None = None,
    disable_probability_calibration: bool = False,
    shap_samples: int = DEFAULT_SHAP_SAMPLE_ROWS,
    shap_background_samples: int = DEFAULT_SHAP_BACKGROUND_ROWS,
    kernel_shap_nsamples: int = DEFAULT_KERNEL_SHAP_NSAMPLES,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    run_label: str | None = None,
    downsampled: bool = False,
    defer_grid_summary: bool = False,
) -> dict[str, dict[str, float]]:
    """Train LightGBM across the target grid for one information set.

    Args:
        defer_grid_summary: Leave the canonical grid summary unchanged so a
            coordinating launcher can refresh it after all target runs finish.
    """

    model_run_name = _resolve_lightgbm_model_run_name(model_type)
    information_set = validate_information_set(information_set)
    parquet_path = (
        parquet_path_for_model_profile(information_set, model_type)
        if input_parquet is None
        else input_parquet
    )
    run_label, disable_probability_calibration = resolve_lightgbm_run_configuration(
        run_label=run_label,
        downsampled=downsampled,
        optuna_trials=optuna_trials,
        disable_probability_calibration=disable_probability_calibration,
        split_strategy=split_strategy,
    )
    if not target_columns:
        raise ValueError("target_columns must contain at least one target column.")

    results: dict[str, dict[str, float]] = {}
    failures: list[tuple[str, Exception]] = []
    for target_column in target_columns:
        print(f"Training LightGBM target: {target_column}")
        try:
            results[target_column] = train_and_analyze_model(
                input_parquet=parquet_path,
                information_set=information_set,
                model_type=model_type,
                target_column=target_column,
                limit=limit,
                train_limit=train_limit,
                chunk_rows=chunk_rows,
                max_iter=max_iter,
                learning_rate=learning_rate,
                max_leaf_nodes=max_leaf_nodes,
                max_depth=max_depth,
                min_child_samples=min_child_samples,
                min_split_gain=min_split_gain,
                subsample=subsample,
                colsample_bytree=colsample_bytree,
                reg_alpha=reg_alpha,
                reg_lambda=reg_lambda,
                device_type=device_type,
                feature_mode=feature_mode,
                max_bin=max_bin,
                min_available_memory_gb=min_available_memory_gb,
                optuna_trials=optuna_trials,
                optuna_timeout=optuna_timeout,
                optuna_early_stopping_rounds=optuna_early_stopping_rounds,
                threshold_tuning_rows=threshold_tuning_rows,
                optuna_training_rows=optuna_training_rows,
                optuna_search_validation_rows=optuna_search_validation_rows,
                optuna_confirmation_validation_rows=(
                    optuna_confirmation_validation_rows
                ),
                optuna_confirmation_top_k=optuna_confirmation_top_k,
                threshold_validation_fraction=threshold_validation_fraction,
                optuna_sampling_strategy=optuna_sampling_strategy,
                optuna_min_positive_rows=optuna_min_positive_rows,
                optuna_min_precision=optuna_min_precision,
                optuna_min_true_positives=optuna_min_true_positives,
                optuna_min_predicted_positives=optuna_min_predicted_positives,
                class_balance_strength=class_balance_strength,
                positive_weight_multiplier=positive_weight_multiplier,
                decision_threshold=decision_threshold,
                disable_probability_calibration=disable_probability_calibration,
                shap_samples=shap_samples,
                shap_background_samples=shap_background_samples,
                kernel_shap_nsamples=kernel_shap_nsamples,
                split_strategy=split_strategy,
                run_label=run_label,
                downsampled=downsampled,
            )
        except Exception as exc:  # noqa: BLE001 - targets are isolated grid units
            failures.append((target_column, exc))
            print(
                f"LightGBM target failed: {target_column}; continuing with the "
                "remaining grid targets.",
                file=sys.stderr,
                flush=True,
            )
            traceback.print_exception(exc, file=sys.stderr)
        finally:
            gc.collect()

    if not defer_grid_summary:
        grid_output_dir = grid_summary_output_dir(
            output_dir_for_information_set(information_set),
            model_family=OUTPUT_MODEL_FAMILY,
            model_profile=model_type,
            split_strategy=split_strategy,
            run_label=run_label,
            optuna=optuna_trials > 0,
        )
        grid_output_dir.mkdir(parents=True, exist_ok=True)
        save_information_set_metadata(
            grid_output_dir,
            information_set=information_set,
            model_type=model_type,
            excluded_columns=information_set_exclusions_from_parquet(
                parquet_path,
                information_set=information_set,
                model_type=model_type,
            ),
        )
        write_grid_summary(
            grid_output_dir,
            results,
            metadata={
                "model_family": OUTPUT_MODEL_FAMILY,
                "model_profile": model_type,
                "model_name": model_run_name,
                "information_set": information_set,
                "split_strategy": split_strategy,
                "run_variant": run_variant_slug(run_label, optuna=optuna_trials > 0),
                "input_parquet": str(parquet_path),
                "target_columns": list(results),
            },
        )
    if failures:
        raise LightGBMGridTrainingError(failures)
    return results
