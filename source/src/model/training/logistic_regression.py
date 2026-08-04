"""Model training and data utilities for logistic regression."""

from __future__ import annotations

from dataclasses import dataclass
import gc
import json
from pathlib import Path

import numpy as np
import pandas as pd


from model.data_io.contracts import (
    DEFAULT_PARQUET_CHUNK_ROWS,
    DEFAULT_INFORMATION_SET,
    DEFAULT_TARGET_COLUMN,
    DEFAULT_TEST_FRACTION,
    parquet_path_for_model_profile,
    START_TARGET_COLUMNS,
    validate_information_set,
)
from model.data_io.parquet_io import (
    parquet_schema_columns,
    validate_parquet_input_for_profile,
)
from model.data_io.preprocessing import (
    IMPUTATION_STRATEGY_MEAN,
    LogisticFeaturePreprocessor,
    decode_target_labels,
    get_target_class_count,
    infer_categorical_feature_columns,
    select_fitted_feature_preprocessor,
)
from model.data_io.feature_sets import (
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_NO_PEGEL_BASELINE,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_SMARD,
    get_model_feature_set,
)
from model.artifact_contract import (
    atomic_joblib_dump,
    build_bundle_contract,
    build_training_data_contract,
)
from model.data_io.streaming.cache import (
    sample_memmap_rows,
    write_streaming_time_window_arrays,
    write_streaming_train_arrays,
)
from model.data_io.streaming.contracts import (
    CASE_CONTROL_SAMPLING_STRATEGY,
    CASE_CONTROL_SELECTION_RANDOM_STATE,
    MODEL_INTERNAL_VALIDATION_RESOURCE_RANDOM_STATE,
    SPLIT_STRATEGY_CHOICES,
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    StreamingArrayCache,
    StreamingSplit,
    StreamingSplitPlan,
    serialize_streaming_split_plan,
)
from model.data_io.streaming.preprocessing import fit_onehot_streaming_preprocessor
from model.data_io.streaming.runtime import (
    collect_streaming_heldout_predictions,
    fit_split_from_plan,
    infer_model_streaming_split_plan,
    iter_streaming_partition_chunks,
    load_resource_class_counts,
    load_resource_group_mapping,
    partition_resources_by_group_with_class_coverage,
    resource_groups_for_resources,
)
from model.evaluation import binary_decision as common_binary_decision
from model.evaluation.fixed_threshold import (
    fixed_threshold_artifact_paths,
    write_fixed_threshold_evaluation,
)
from model.evaluation.grid_summary import write_grid_summary
from model.evaluation.metrics import normalize_probabilities, summarize_result
from model.evaluation.probability_calibration import (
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
from model.training.common import (
    information_set_exclusions_from_parquet,
    output_dir_for_information_set,
    resolve_model_run_name,
    save_information_set_metadata,
    streaming_cache_dir,
    streaming_statistics_cache_dir,
    target_model_path,
    target_run_layout,
)
from model.model_matrix_contract import (
    MODEL_FAMILY_LOGISTIC_REGRESSION as OUTPUT_MODEL_FAMILY,
)
from model.output_paths import (
    DOWNSAMPLED_RUN_LABEL,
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


BASELINE_MODEL_RUN_NAME = "logistic_regression"
NO_PEGEL_BASELINE_MODEL_RUN_NAME = "logistic_regression_no_pegel_baseline"
PAIRED_BASELINE_MODEL_RUN_NAME = "logistic_regression_paired_baseline"
SMARD_MODEL_RUN_NAME = "logistic_regression_smard"
MODEL_FILENAME = "logistic_regression_model.joblib"
LOGISTIC_IMPUTATION_STRATEGY = IMPUTATION_STRATEGY_MEAN
MODEL_FAMILY = "analytics_logistic_regression"
DEFAULT_LOGISTIC_STREAMING_EPOCHS = 20
DEFAULT_LOGISTIC_MIN_EPOCHS = 3
DEFAULT_LOGISTIC_EARLY_STOPPING_PATIENCE = 5
DEFAULT_LOGISTIC_EARLY_STOPPING_MIN_DELTA = 1e-4
DEFAULT_LOGISTIC_EARLY_STOPPING_VALIDATION_FRACTION = 0.2
DEFAULT_LOGISTIC_EARLY_STOPPING_METRIC = "log_loss"
LOGISTIC_EARLY_STOPPING_METRICS = ("log_loss", "average_precision")
DEFAULT_LOGISTIC_PENALTY = "l2"
DEFAULT_LOGISTIC_ALPHA = 1e-4
DEFAULT_LOGISTIC_L1_RATIO = 0.15
LOGISTIC_PENALTY_CHOICES = ("l1", "l2", "elasticnet")
DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC = (
    common_binary_decision.DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC
)
DEFAULT_THRESHOLD_MIN_PRECISION = common_binary_decision.DEFAULT_OPTUNA_MIN_PRECISION
DEFAULT_THRESHOLD_MIN_TRUE_POSITIVES = (
    common_binary_decision.DEFAULT_OPTUNA_MIN_TRUE_POSITIVES
)
DEFAULT_THRESHOLD_MIN_PREDICTED_POSITIVES = (
    common_binary_decision.DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES
)
DEFAULT_STREAMING_BATCH_ROWS = 100_000
DEFAULT_LOGISTIC_SELECTION_RANDOM_STATE = CASE_CONTROL_SELECTION_RANDOM_STATE


def _resolve_logistic_model_run_name(model_type: str) -> str:
    """Resolve Logistic metadata names for every supported feature profile."""

    if model_type == MODEL_TYPE_NO_PEGEL_BASELINE:
        return NO_PEGEL_BASELINE_MODEL_RUN_NAME
    return resolve_model_run_name(
        model_type,
        baseline_name=BASELINE_MODEL_RUN_NAME,
        paired_baseline_name=PAIRED_BASELINE_MODEL_RUN_NAME,
        smard_name=SMARD_MODEL_RUN_NAME,
    )


def resolve_logistic_run_label(
    *,
    run_label: str | None,
    downsampled: bool,
) -> str | None:
    """Resolve a logistic run label that matches its sampling behavior."""

    normalized_label = normalize_run_label(run_label)
    if downsampled:
        if normalized_label not in (None, DOWNSAMPLED_RUN_LABEL):
            raise ValueError(
                "downsampled logistic training cannot be combined with a "
                "different run_label."
            )
        return DOWNSAMPLED_RUN_LABEL
    if normalized_label is not None:
        raise ValueError(
            "Logistic run_label values are reserved for matching training modes; "
            "set downsampled=True for the downsampled variant."
        )
    return None


def _publish_logistic_run_generation(
    *,
    model_path: Path,
    output_dir: Path,
    input_batch: InputBatchContext | None,
    target_column: str,
    split_strategy: str,
    information_set: str,
    model_type: str,
    run_variant: str,
) -> Path:
    """Publish the final primary logistic run after every artifact is closed."""

    if model_path.parent.parent.name != run_variant:
        raise RuntimeError(
            "Logistic model path does not match the resolved run variant: "
            f"expected {run_variant!r}, found "
            f"{model_path.parent.parent.name!r}."
        )
    additional_artifacts = {
        "classification_report_json": output_dir / "classification_report.json",
        "probability_calibration_json": output_dir / "probability_calibration.json",
        "threshold_selection_json": output_dir / "threshold_selection.json",
        "coefficients_csv": output_dir / "coefficients.csv",
        "early_stopping_json": output_dir / "early_stopping.json",
        "early_stopping_csv": output_dir / "early_stopping.csv",
    }
    additional_artifacts.update(fixed_threshold_artifact_paths(output_dir))
    return publish_run_generation(
        model_path.parent.parent,
        run_id=new_run_id(),
        context=RunGenerationContext(
            family=MODEL_FAMILY,
            profile=model_type,
            target=target_column,
            split=split_strategy,
            information_set=information_set,
            run_variant=run_variant,
            input_batch=input_batch,
        ),
        model_bundle=model_path,
        test_predictions=output_dir / "test_predictions.parquet",
        metrics_json=output_dir / "metrics.json",
        metrics_csv=output_dir / "metrics.csv",
        additional_artifacts=additional_artifacts,
    )


apply_probability_calibration = common_binary_decision.apply_probability_calibration


@dataclass(frozen=True)
class EarlyStoppingResult:
    """Selected epoch count and validation history for one logistic fit."""

    selected_epochs: int
    stopped_early: bool
    validation_start_timestamp: pd.Timestamp | None
    validation_resources: frozenset[str]
    best_metric: float | None
    history: tuple[dict[str, float], ...]


def _save_coefficients(
    model: object, feature_names: list[str], output_path: Path
) -> pd.DataFrame:
    coefficients = np.asarray(
        getattr(model, "coef_", np.empty((0, len(feature_names)))), dtype=float
    )
    model_classes = [
        int(value) for value in getattr(model, "classes_", range(len(coefficients)))
    ]
    if coefficients.shape[0] == 1 and len(model_classes) == 2:
        coefficient_class_codes = [model_classes[1]]
    else:
        coefficient_class_codes = model_classes[: len(coefficients)]
    rows: list[dict[str, float | str | int]] = []
    for class_code, class_coefficients in zip(
        coefficient_class_codes, coefficients, strict=False
    ):
        for feature_name, coefficient in zip(
            feature_names, class_coefficients, strict=False
        ):
            rows.append(
                {
                    "target_class_code": class_code,
                    "target_class": decode_target_labels([class_code])[0],
                    "feature": feature_name,
                    "coefficient": float(coefficient),
                    "absolute_coefficient": float(abs(coefficient)),
                }
            )
    coefficient_frame = pd.DataFrame(rows)
    if not coefficient_frame.empty:
        coefficient_frame = coefficient_frame.sort_values(
            "absolute_coefficient", ascending=False
        ).reset_index(drop=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    coefficient_frame.to_csv(output_path, index=False)
    return coefficient_frame


def _prepare_logistic_features(
    features: np.ndarray, scaler: object | None = None
) -> np.ndarray:
    values = np.nan_to_num(
        np.asarray(features, dtype=np.float32),
        nan=0.0,
        posinf=0.0,
        neginf=0.0,
        copy=True,
    )
    if scaler is None:
        return values
    return np.asarray(scaler.transform(values), dtype=np.float32)


def _validate_logistic_training_config(
    *,
    max_iter: int,
    min_epochs: int,
    early_stopping_patience: int,
    early_stopping_min_delta: float,
    early_stopping_validation_fraction: float,
    early_stopping_metric: str,
    penalty: str,
    alpha: float,
    l1_ratio: float,
    threshold_objective_metric: str,
    threshold_min_precision: float,
    threshold_min_true_positives: int,
    threshold_min_predicted_positives: int,
    early_stopping: bool = True,
) -> None:
    """Validate the configurable logistic optimization and decision policy."""

    if max_iter <= 0:
        raise ValueError("max_iter must be a positive integer.")
    if min_epochs <= 0 or (early_stopping and min_epochs > max_iter):
        raise ValueError(
            "min_epochs must be positive and no greater than max_iter "
            "when early stopping is enabled."
        )
    if early_stopping_patience <= 0:
        raise ValueError("early_stopping_patience must be a positive integer.")
    if early_stopping_min_delta < 0.0:
        raise ValueError("early_stopping_min_delta must be non-negative.")
    if not 0.0 < early_stopping_validation_fraction < 1.0:
        raise ValueError("early_stopping_validation_fraction must be between 0 and 1.")
    if early_stopping_metric not in LOGISTIC_EARLY_STOPPING_METRICS:
        valid_metrics = ", ".join(LOGISTIC_EARLY_STOPPING_METRICS)
        raise ValueError(f"early_stopping_metric must be one of: {valid_metrics}.")
    if penalty not in LOGISTIC_PENALTY_CHOICES:
        valid_penalties = ", ".join(LOGISTIC_PENALTY_CHOICES)
        raise ValueError(f"penalty must be one of: {valid_penalties}.")
    if alpha <= 0.0:
        raise ValueError("alpha must be greater than 0.0.")
    if not 0.0 <= l1_ratio <= 1.0:
        raise ValueError("l1_ratio must be between 0 and 1.")
    if (
        threshold_objective_metric
        not in common_binary_decision.THRESHOLD_SELECTION_OBJECTIVE_METRICS
    ):
        valid_metrics = ", ".join(
            common_binary_decision.THRESHOLD_SELECTION_OBJECTIVE_METRICS
        )
        raise ValueError(f"threshold_objective_metric must be one of: {valid_metrics}.")
    if not 0.0 <= threshold_min_precision <= 1.0:
        raise ValueError("threshold_min_precision must be between 0 and 1.")
    if threshold_min_true_positives < 0:
        raise ValueError("threshold_min_true_positives must be non-negative.")
    if threshold_min_predicted_positives < 0:
        raise ValueError("threshold_min_predicted_positives must be non-negative.")


def _build_streaming_logistic_model(
    *,
    penalty: str,
    alpha: float,
    l1_ratio: float,
) -> object:
    """Build one single-pass SGD logistic estimator with explicit regularization."""

    from sklearn.linear_model import SGDClassifier

    model_kwargs: dict[str, object] = {
        "loss": "log_loss",
        "penalty": penalty,
        "alpha": float(alpha),
        "max_iter": 1,
        "tol": None,
        "random_state": 42,
        "learning_rate": "optimal",
        "fit_intercept": True,
    }
    if penalty == "elasticnet":
        model_kwargs["l1_ratio"] = float(l1_ratio)
    return SGDClassifier(**model_kwargs)


def _statistics_feature_columns_for_profile(
    *,
    input_parquet: str | Path,
    information_set: str,
    model_type: str,
    expected_feature_columns: tuple[str, ...],
) -> tuple[str, ...]:
    """Return the largest safe feature contract shared by one physical dataset."""

    if model_type not in {MODEL_TYPE_PAIRED_BASELINE, MODEL_TYPE_SMARD}:
        return expected_feature_columns
    smard_columns = get_model_feature_set(
        information_set, MODEL_TYPE_SMARD
    ).feature_columns
    input_columns = set(parquet_schema_columns(input_parquet))
    if set(smard_columns).issubset(input_columns):
        return smard_columns
    return expected_feature_columns


def _fit_streaming_logistic_preprocessor(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None,
    training_sampling_strategy: str | None,
    class_count: int,
    excluded_information_columns: tuple[str, ...] = (),
    expected_feature_columns: tuple[str, ...] | None = None,
    statistics_feature_columns: tuple[str, ...] | None = None,
    cache_dir: Path | None = None,
    selection_random_state: int = DEFAULT_LOGISTIC_SELECTION_RANDOM_STATE,
) -> tuple[int, object, np.ndarray]:
    """Fit the one-hot contract and derive inverse-frequency class weights."""

    fitted_statistics_columns = (
        statistics_feature_columns or expected_feature_columns
    )
    preprocessor_fit = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        scale_features=True,
        sampling_strategy=training_sampling_strategy,
        class_count=class_count,
        excluded_feature_columns=excluded_information_columns,
        expected_feature_columns=fitted_statistics_columns,
        cache_dir=cache_dir,
        selection_random_state=selection_random_state,
        imputation_strategy=LOGISTIC_IMPUTATION_STRATEGY,
    )
    base_preprocessor = preprocessor_fit.preprocessor
    if expected_feature_columns is not None and tuple(
        base_preprocessor.feature_columns
    ) != tuple(expected_feature_columns):
        base_preprocessor = select_fitted_feature_preprocessor(
            base_preprocessor,
            expected_feature_columns,
        )
    input_columns = parquet_schema_columns(input_parquet)
    categorical_missing_columns = infer_categorical_feature_columns(
        pd.DataFrame(columns=input_columns),
        target_column,
        excluded_feature_columns=excluded_information_columns,
    )
    preprocessor = LogisticFeaturePreprocessor.from_fitted(
        base_preprocessor,
        numeric_missing_indicator_source_columns=(
            column
            for column in preprocessor_fit.numeric_missing_feature_columns
            if column in base_preprocessor.numeric_feature_columns
        ),
        categorical_missing_indicator_columns=categorical_missing_columns,
    )
    observed_classes = np.flatnonzero(preprocessor_fit.class_counts[:class_count] > 0)
    if observed_classes.size < 2:
        raise RuntimeError(
            "Streaming logistic regression requires both target classes in the training partition. "
            f"Observed classes for '{target_column}': {observed_classes.tolist()}."
        )
    counts = preprocessor_fit.class_counts[:class_count].astype(float)
    class_weights = np.ones(class_count, dtype=float)
    nonzero = counts > 0
    class_weights[nonzero] = counts.sum() / (float(np.sum(nonzero)) * counts[nonzero])
    return preprocessor_fit.row_count, preprocessor, class_weights


def _fit_one_streaming_logistic_epoch(
    *,
    model: object,
    feature_path: Path,
    target_path: Path,
    row_count: int,
    feature_count: int,
    batch_rows: int,
    class_count: int,
    class_weights: np.ndarray,
) -> int:
    """Apply one SGD epoch to contract-keyed disk-backed training arrays."""

    classes = np.arange(class_count, dtype=np.int32)
    feature_array = np.memmap(
        feature_path,
        dtype=np.float32,
        mode="r",
        shape=(row_count, feature_count),
    )
    target_array = np.load(target_path, mmap_mode="r")
    batch_count = 0
    for start in range(0, row_count, batch_rows):
        stop = min(start + batch_rows, row_count)
        train_features = np.asarray(feature_array[start:stop], dtype=np.float32)
        train_target = np.asarray(target_array[start:stop], dtype=np.int32)
        sample_weight = class_weights[train_target]
        if hasattr(model, "classes_"):
            model.partial_fit(train_features, train_target, sample_weight=sample_weight)
        else:
            model.partial_fit(
                train_features,
                train_target,
                classes=classes,
                sample_weight=sample_weight,
            )
        batch_count += 1
        del train_features, train_target, sample_weight
    del feature_array, target_array
    if batch_count == 0:
        raise RuntimeError(
            "No cached train rows were available for logistic regression."
        )
    return batch_count


def _streaming_validation_metrics(
    *,
    model: object,
    feature_path: Path,
    target_path: Path,
    row_count: int,
    feature_count: int,
    batch_rows: int,
    class_count: int,
) -> dict[str, float]:
    """Compute epoch-selection metrics from a cached chronological block."""

    from sklearn.metrics import average_precision_score, log_loss

    feature_array = np.memmap(
        feature_path,
        dtype=np.float32,
        mode="r",
        shape=(row_count, feature_count),
    )
    target_array = (
        np.load(target_path, mmap_mode="r")
        if target_path.suffix == ".npy"
        else np.memmap(target_path, dtype=np.int32, mode="r", shape=(row_count,))
    )
    validation_target = np.asarray(target_array, dtype=np.int32)
    probability_parts = [
        normalize_probabilities(
            np.asarray(model.predict_proba(feature_array[start:stop]), dtype=float),
            class_count,
        ).astype(np.float64, copy=False)
        for start in range(0, row_count, batch_rows)
        for stop in (min(start + batch_rows, row_count),)
    ]
    validation_probabilities = np.vstack(probability_parts)
    average_precision = (
        float(
            average_precision_score(validation_target, validation_probabilities[:, 1])
        )
        if class_count == 2 and np.unique(validation_target).size == 2
        else float("nan")
    )
    metrics = {
        "log_loss": float(
            log_loss(
                validation_target,
                validation_probabilities,
                labels=list(range(class_count)),
            )
        ),
        "average_precision": average_precision,
        "sample_count": float(validation_target.size),
        "positive_count": float(np.count_nonzero(validation_target == 1)),
    }
    del (
        feature_array,
        target_array,
        validation_target,
        validation_probabilities,
        probability_parts,
    )
    return metrics


def _metric_improved(
    current_value: float,
    best_value: float | None,
    *,
    metric_name: str,
    min_delta: float,
) -> bool:
    if not np.isfinite(current_value):
        return False
    if best_value is None:
        return True
    if metric_name == "log_loss":
        return current_value < best_value - min_delta
    return current_value > best_value + min_delta


def _resource_early_stopping_splits(
    split_plan: StreamingSplitPlan,
    *,
    input_parquet: str | Path,
    target_column: str,
    chunk_rows: int,
    validation_fraction: float,
) -> tuple[StreamingSplit, StreamingSplit, frozenset[str]]:
    """Return deterministic grouped fit/validation splits within outer training."""

    train_resources = split_plan.train_resources
    resource_group_by_resource = load_resource_group_mapping(
        input_parquet=input_parquet,
        target_column=target_column,
        limit=split_plan.source_row_limit,
        chunk_rows=chunk_rows,
    )
    train_resource_groups = resource_groups_for_resources(
        train_resources,
        resource_group_by_resource=resource_group_by_resource,
    )
    if len(train_resource_groups) < 2:
        raise RuntimeError(
            "Resource-based logistic early stopping requires at least two "
            "resource groups in the training partition."
        )
    validation_count = min(
        len(train_resource_groups) - 1,
        max(1, int(round(len(train_resource_groups) * validation_fraction))),
    )
    resource_class_counts = load_resource_class_counts(
        input_parquet=input_parquet,
        target_column=target_column,
        limit=split_plan.source_row_limit,
        chunk_rows=chunk_rows,
    )
    inner_partitions, _, _, _, _ = partition_resources_by_group_with_class_coverage(
        train_resources,
        group_partition_counts={
            "validation": validation_count,
            "train": len(train_resource_groups) - validation_count,
        },
        resource_class_counts=resource_class_counts,
        resource_group_by_resource=resource_group_by_resource,
        target_column=target_column,
        random_state=MODEL_INTERNAL_VALIDATION_RESOURCE_RANDOM_STATE,
    )
    validation_resources = inner_partitions["validation"]
    selection_train_resources = inner_partitions["train"]
    all_resources = (
        train_resources
        | split_plan.calibration_resources
        | split_plan.threshold_resources
        | split_plan.test_split.test_resources
    )
    selection_split = StreamingSplit(
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        test_resources=all_resources - selection_train_resources,
        source_row_limit=split_plan.source_row_limit,
    )
    validation_split = StreamingSplit(
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        test_resources=all_resources - validation_resources,
        source_row_limit=split_plan.source_row_limit,
    )
    return selection_split, validation_split, validation_resources


def _count_streaming_train_rows(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    allowed_feature_columns: tuple[str, ...] | list[str] | None = None,
) -> int:
    """Count rows selected as training data by one streaming split."""

    return sum(
        len(chunk)
        for chunk in iter_streaming_partition_chunks(
            input_parquet=input_parquet,
            target_column=target_column,
            split=split,
            split_partition="train",
            chunk_rows=chunk_rows,
            allowed_feature_columns=allowed_feature_columns,
        )
    )


def _select_early_stopping_epochs(
    *,
    input_parquet: str | Path,
    target_column: str,
    split_plan: StreamingSplitPlan,
    train_limit: int | None,
    chunk_rows: int,
    max_iter: int,
    min_epochs: int,
    patience: int,
    min_delta: float,
    validation_fraction: float,
    metric_name: str,
    penalty: str,
    alpha: float,
    l1_ratio: float,
    training_sampling_strategy: str | None,
    class_count: int,
    cache_dir: Path,
    excluded_information_columns: tuple[str, ...] = (),
    expected_feature_columns: tuple[str, ...] | None = None,
    statistics_feature_columns: tuple[str, ...] | None = None,
    statistics_cache_dir: Path | None = None,
) -> EarlyStoppingResult:
    """Select an epoch count without touching calibration, threshold, or test rows."""

    validation_start_timestamp: pd.Timestamp | None = None
    validation_resources: frozenset[str] = frozenset()
    resource_validation_split: StreamingSplit | None = None
    if split_plan.split_strategy == SPLIT_STRATEGY_TIME:
        calibration_start_timestamp = split_plan.calibration_start_timestamp
        validation_start_timestamp = split_plan.validation_start_timestamp
        if calibration_start_timestamp is None or validation_start_timestamp is None:
            raise RuntimeError(
                "The time split plan has no internal validation boundary for early stopping."
            )
        if validation_start_timestamp >= calibration_start_timestamp:
            raise RuntimeError(
                "The internal early-stopping boundary must precede the calibration boundary."
            )
        selection_split = StreamingSplit(
            split_strategy=SPLIT_STRATEGY_TIME,
            split_timestamp=validation_start_timestamp,
            purge_hours=split_plan.purge_hours,
            source_row_limit=split_plan.source_row_limit,
        )
        validation_description = (
            f"{validation_start_timestamp}..{calibration_start_timestamp}"
        )
    elif split_plan.split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        (
            selection_split,
            resource_validation_split,
            validation_resources,
        ) = _resource_early_stopping_splits(
            split_plan,
            input_parquet=input_parquet,
            target_column=target_column,
            chunk_rows=chunk_rows,
            validation_fraction=validation_fraction,
        )
        validation_description = (
            f"{len(validation_resources)} held-out training resource_eic values"
        )
    else:
        valid_values = ", ".join(SPLIT_STRATEGY_CHOICES)
        raise ValueError(
            f"Unsupported split strategy '{split_plan.split_strategy}'. "
            f"Expected one of: {valid_values}."
        )

    selection_row_count, selection_preprocessor, selection_class_weights = (
        _fit_streaming_logistic_preprocessor(
            input_parquet=input_parquet,
            target_column=target_column,
            split=selection_split,
            chunk_rows=chunk_rows,
            train_limit=train_limit,
            training_sampling_strategy=training_sampling_strategy,
            class_count=class_count,
            excluded_information_columns=excluded_information_columns,
            expected_feature_columns=expected_feature_columns,
            statistics_feature_columns=statistics_feature_columns,
            cache_dir=(
                statistics_cache_dir
                if statistics_cache_dir is not None
                else cache_dir / "selection" / "preprocessor"
            ),
            selection_random_state=DEFAULT_LOGISTIC_SELECTION_RANDOM_STATE,
        )
    )
    selection_feature_names = selection_preprocessor.get_feature_names()
    selection_feature_path, selection_target_path = write_streaming_train_arrays(
        input_parquet=input_parquet,
        target_column=target_column,
        split=selection_split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        row_count=selection_row_count,
        preprocessor=selection_preprocessor,
        cache_dir=cache_dir / "selection" / "train_arrays",
        sampling_strategy=training_sampling_strategy,
        class_count=class_count,
        feature_representation="onehot",
        selection_random_state=DEFAULT_LOGISTIC_SELECTION_RANDOM_STATE,
    )
    if split_plan.split_strategy == SPLIT_STRATEGY_TIME:
        if validation_start_timestamp is None or calibration_start_timestamp is None:
            raise RuntimeError("Time-based early-stopping boundaries are missing.")
        validation_cache = write_streaming_time_window_arrays(
            input_parquet=input_parquet,
            target_column=target_column,
            start_timestamp=validation_start_timestamp,
            end_timestamp=calibration_start_timestamp,
            chunk_rows=chunk_rows,
            preprocessor=selection_preprocessor,
            cache_dir=cache_dir / "selection" / "validation_arrays",
            purge_hours=split_plan.purge_hours,
            source_row_limit=split_plan.source_row_limit,
            feature_representation="onehot",
        )
    else:
        if resource_validation_split is None:
            raise RuntimeError("Resource-based early-stopping split is missing.")
        validation_row_count = _count_streaming_train_rows(
            input_parquet=input_parquet,
            target_column=target_column,
            split=resource_validation_split,
            chunk_rows=chunk_rows,
            allowed_feature_columns=expected_feature_columns,
        )
        if validation_row_count == 0:
            raise RuntimeError(
                "The resource-based early-stopping validation partition has no rows."
            )
        validation_feature_path, validation_target_path = write_streaming_train_arrays(
            input_parquet=input_parquet,
            target_column=target_column,
            split=resource_validation_split,
            chunk_rows=chunk_rows,
            train_limit=None,
            row_count=validation_row_count,
            preprocessor=selection_preprocessor,
            cache_dir=cache_dir / "selection" / "validation_arrays",
            sampling_strategy=None,
            class_count=class_count,
            feature_representation="onehot",
        )
        validation_cache = StreamingArrayCache(
            feature_path=validation_feature_path,
            target_path=validation_target_path,
            row_count=validation_row_count,
            feature_count=len(selection_feature_names),
        )
    selection_model = _build_streaming_logistic_model(
        penalty=penalty,
        alpha=alpha,
        l1_ratio=l1_ratio,
    )
    history: list[dict[str, float]] = []
    best_metric: float | None = None
    best_epoch = min_epochs
    epochs_without_improvement = 0
    print(
        f"Selecting logistic epochs for {target_column}: rows={selection_row_count}, "
        f"validation={validation_description}, "
        f"metric={metric_name}, max_epochs={max_iter}, patience={patience}"
    )
    for epoch in range(1, max_iter + 1):
        _fit_one_streaming_logistic_epoch(
            model=selection_model,
            feature_path=selection_feature_path,
            target_path=selection_target_path,
            row_count=selection_row_count,
            feature_count=len(selection_feature_names),
            batch_rows=DEFAULT_STREAMING_BATCH_ROWS,
            class_count=class_count,
            class_weights=selection_class_weights,
        )
        epoch_metrics = _streaming_validation_metrics(
            model=selection_model,
            feature_path=validation_cache.feature_path,
            target_path=validation_cache.target_path,
            row_count=validation_cache.row_count,
            feature_count=validation_cache.feature_count,
            batch_rows=DEFAULT_STREAMING_BATCH_ROWS,
            class_count=class_count,
        )
        current_metric = float(epoch_metrics[metric_name])
        if not np.isfinite(current_metric):
            raise RuntimeError(
                f"Early-stopping metric '{metric_name}' is undefined on the internal validation block."
            )
        is_best = False
        if epoch >= min_epochs:
            if _metric_improved(
                current_metric,
                best_metric,
                metric_name=metric_name,
                min_delta=min_delta,
            ):
                best_metric = current_metric
                best_epoch = epoch
                epochs_without_improvement = 0
                is_best = True
            else:
                epochs_without_improvement += 1
        history.append(
            {
                "epoch": float(epoch),
                **epoch_metrics,
                "selection_metric": current_metric,
                "is_best": float(is_best),
                "epochs_without_improvement": float(epochs_without_improvement),
            }
        )
        print(
            f"Logistic early stopping epoch {epoch}/{max_iter} for {target_column}: "
            f"{metric_name}={current_metric:.6f}, best_epoch={best_epoch}"
        )
        if epoch >= min_epochs and epochs_without_improvement >= patience:
            break

    result = EarlyStoppingResult(
        selected_epochs=best_epoch,
        stopped_early=len(history) < max_iter,
        validation_start_timestamp=validation_start_timestamp,
        validation_resources=validation_resources,
        best_metric=best_metric,
        history=tuple(history),
    )
    del selection_model, selection_preprocessor, selection_class_weights
    gc.collect()
    return result


def _save_early_stopping_result(
    output_dir: Path,
    result: EarlyStoppingResult,
    *,
    enabled: bool,
    max_iter: int,
    min_epochs: int,
    patience: int,
    min_delta: float,
    validation_fraction: float,
    metric_name: str,
) -> None:
    """Persist the selected epoch count and complete validation history."""

    output_dir.mkdir(parents=True, exist_ok=True)
    history_frame = pd.DataFrame(
        result.history,
        columns=(
            "epoch",
            "log_loss",
            "average_precision",
            "sample_count",
            "positive_count",
            "selection_metric",
            "is_best",
            "epochs_without_improvement",
        ),
    )
    history_frame.to_csv(output_dir / "early_stopping.csv", index=False)

    def json_number(value: float) -> float | None:
        return float(value) if np.isfinite(value) else None

    json_history = [
        {key: json_number(value) for key, value in row.items()}
        for row in result.history
    ]
    with (output_dir / "early_stopping.json").open("w", encoding="utf-8") as file:
        json.dump(
            {
                "enabled": enabled,
                "selected_epochs": result.selected_epochs,
                "stopped_early": result.stopped_early,
                "validation_start_timestamp": (
                    str(result.validation_start_timestamp)
                    if result.validation_start_timestamp is not None
                    else None
                ),
                "validation_resources": sorted(result.validation_resources),
                "validation_resource_count": len(result.validation_resources),
                "best_metric": (
                    json_number(result.best_metric)
                    if result.best_metric is not None
                    else None
                ),
                "config": {
                    "max_epochs": max_iter,
                    "min_epochs": min_epochs,
                    "patience": patience,
                    "min_delta": min_delta,
                    "validation_fraction_within_training": validation_fraction,
                    "metric": metric_name,
                },
                "history": json_history,
            },
            file,
            indent=2,
            allow_nan=False,
        )


def _train_and_analyze_streaming(
    *,
    input_parquet: str | Path,
    input_batch: InputBatchContext | None,
    target_column: str,
    split_plan: StreamingSplitPlan,
    train_limit: int | None,
    chunk_rows: int,
    max_iter: int,
    min_epochs: int,
    early_stopping: bool,
    early_stopping_patience: int,
    early_stopping_min_delta: float,
    early_stopping_validation_fraction: float,
    early_stopping_metric: str,
    penalty: str,
    alpha: float,
    l1_ratio: float,
    threshold_objective_metric: str,
    threshold_min_precision: float,
    threshold_min_true_positives: int,
    threshold_min_predicted_positives: int,
    shap_samples: int,
    shap_background_samples: int,
    kernel_shap_nsamples: int,
    training_sampling_strategy: str | None,
    run_label: str | None = None,
    information_set: str = DEFAULT_INFORMATION_SET,
    model_type: str = MODEL_TYPE_BASELINE,
    model_run_name: str = BASELINE_MODEL_RUN_NAME,
) -> dict[str, float]:
    """Train, calibrate, and evaluate an incremental one-hot logistic baseline."""

    run_label = normalize_run_label(run_label)
    information_set = validate_information_set(information_set)
    _validate_logistic_training_config(
        max_iter=max_iter,
        min_epochs=min_epochs,
        early_stopping_patience=early_stopping_patience,
        early_stopping_min_delta=early_stopping_min_delta,
        early_stopping_validation_fraction=early_stopping_validation_fraction,
        early_stopping_metric=early_stopping_metric,
        penalty=penalty,
        alpha=alpha,
        l1_ratio=l1_ratio,
        threshold_objective_metric=threshold_objective_metric,
        threshold_min_precision=threshold_min_precision,
        threshold_min_true_positives=threshold_min_true_positives,
        threshold_min_predicted_positives=threshold_min_predicted_positives,
        early_stopping=early_stopping,
    )

    class_count = get_target_class_count(target_column)
    split_strategy = split_plan.split_strategy
    run_layout = target_run_layout(
        target_column,
        split_strategy,
        run_label=run_label,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=model_type,
        information_set=information_set,
    )
    run_layout.prepare()
    output_dir = run_layout.analysis_dir
    cache_dir = streaming_cache_dir(
        target_column,
        split_strategy,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=model_type,
        run_label=run_label,
        information_set=information_set,
    )
    excluded_information_columns = information_set_exclusions_from_parquet(
        input_parquet,
        information_set=information_set,
        model_type=model_type,
    )
    expected_feature_columns = get_model_feature_set(
        information_set, model_type
    ).feature_columns
    statistics_feature_columns = _statistics_feature_columns_for_profile(
        input_parquet=input_parquet,
        information_set=information_set,
        model_type=model_type,
        expected_feature_columns=expected_feature_columns,
    )
    statistics_cache_dir = streaming_statistics_cache_dir(
        input_parquet,
        namespace="logistic_regression",
    )
    information_set_metadata = save_information_set_metadata(
        output_dir,
        information_set=information_set,
        model_type=model_type,
        excluded_columns=excluded_information_columns,
    )
    calibration_start_timestamp = split_plan.calibration_start_timestamp
    threshold_start_timestamp = split_plan.threshold_start_timestamp
    test_start_timestamp = split_plan.test_start_timestamp
    if split_strategy == SPLIT_STRATEGY_TIME and (
        calibration_start_timestamp is None
        or threshold_start_timestamp is None
        or test_start_timestamp is None
    ):
        raise ValueError(
            "Logistic calibration and threshold selection require chronological "
            "train/calibration/threshold/test boundaries."
        )
    if split_strategy not in SPLIT_STRATEGY_CHOICES:
        valid_values = ", ".join(SPLIT_STRATEGY_CHOICES)
        raise ValueError(
            f"Unsupported split strategy '{split_strategy}'. Expected one of: {valid_values}."
        )
    train_split = fit_split_from_plan(split_plan)
    if early_stopping:
        early_stopping_result = _select_early_stopping_epochs(
            input_parquet=input_parquet,
            target_column=target_column,
            split_plan=split_plan,
            train_limit=train_limit,
            chunk_rows=chunk_rows,
            max_iter=max_iter,
            min_epochs=min_epochs,
            patience=early_stopping_patience,
            min_delta=early_stopping_min_delta,
            validation_fraction=early_stopping_validation_fraction,
            metric_name=early_stopping_metric,
            penalty=penalty,
            alpha=alpha,
            l1_ratio=l1_ratio,
            training_sampling_strategy=training_sampling_strategy,
            class_count=class_count,
            cache_dir=cache_dir,
            excluded_information_columns=excluded_information_columns,
            expected_feature_columns=expected_feature_columns,
            statistics_feature_columns=statistics_feature_columns,
            statistics_cache_dir=statistics_cache_dir,
        )
    else:
        early_stopping_result = EarlyStoppingResult(
            selected_epochs=max_iter,
            stopped_early=False,
            validation_start_timestamp=None,
            validation_resources=frozenset(),
            best_metric=None,
            history=(),
        )
    _save_early_stopping_result(
        output_dir,
        early_stopping_result,
        enabled=early_stopping,
        max_iter=max_iter,
        min_epochs=min_epochs,
        patience=early_stopping_patience,
        min_delta=early_stopping_min_delta,
        validation_fraction=early_stopping_validation_fraction,
        metric_name=early_stopping_metric,
    )

    print(
        f"Streaming statistics for {target_column}: deriving leakage-free "
        "full-train preprocessing metadata."
    )
    row_count, preprocessor, class_weights = _fit_streaming_logistic_preprocessor(
        input_parquet=input_parquet,
        target_column=target_column,
        split=train_split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        training_sampling_strategy=training_sampling_strategy,
        class_count=class_count,
        excluded_information_columns=excluded_information_columns,
        expected_feature_columns=expected_feature_columns,
        statistics_feature_columns=statistics_feature_columns,
        cache_dir=statistics_cache_dir,
        selection_random_state=DEFAULT_LOGISTIC_SELECTION_RANDOM_STATE,
    )
    feature_names = preprocessor.get_feature_names()
    train_feature_path, train_target_path = write_streaming_train_arrays(
        input_parquet=input_parquet,
        target_column=target_column,
        split=train_split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        row_count=row_count,
        preprocessor=preprocessor,
        cache_dir=cache_dir / "full" / "train_arrays",
        sampling_strategy=training_sampling_strategy,
        class_count=class_count,
        feature_representation="onehot",
        selection_random_state=DEFAULT_LOGISTIC_SELECTION_RANDOM_STATE,
    )
    model = _build_streaming_logistic_model(
        penalty=penalty,
        alpha=alpha,
        l1_ratio=l1_ratio,
    )
    selected_epochs = early_stopping_result.selected_epochs
    print(
        f"Fitting streaming logistic regression for {target_column}: "
        f"{row_count} train rows, {len(feature_names)} features, epochs={selected_epochs}, "
        f"penalty={penalty}, alpha={alpha}, l1_ratio={l1_ratio}"
    )
    for epoch_index in range(selected_epochs):
        _fit_one_streaming_logistic_epoch(
            model=model,
            feature_path=train_feature_path,
            target_path=train_target_path,
            row_count=row_count,
            feature_count=len(feature_names),
            batch_rows=DEFAULT_STREAMING_BATCH_ROWS,
            class_count=class_count,
            class_weights=class_weights,
        )
        print(
            f"Finished streaming logistic epoch {epoch_index + 1}/{selected_epochs} "
            f"for {target_column}"
        )
    gc.collect()

    heldout_predictions = collect_streaming_heldout_predictions(
        input_parquet=input_parquet,
        target_column=target_column,
        split_plan=split_plan,
        chunk_rows=chunk_rows,
        class_count=class_count,
        allowed_feature_columns=expected_feature_columns,
        transform_chunk=lambda chunk: _prepare_logistic_features(
            preprocessor.transform(chunk)
        ),
        predict_features=lambda features: normalize_probabilities(
            np.asarray(model.predict_proba(features), dtype=float),
            class_count,
        ),
        max_feature_sample_rows=shap_samples,
    )
    probability_calibrator, selected_decision_threshold = (
        fit_streaming_probability_calibrator(
            target_column=target_column,
            calibration_target=heldout_predictions.calibration_target,
            raw_calibration_probabilities=heldout_predictions.calibration_probabilities,
            threshold_target=heldout_predictions.threshold_target,
            raw_threshold_probabilities=heldout_predictions.threshold_probabilities,
            class_count=class_count,
            output_dir=output_dir,
            partition_metadata=streaming_partition_metadata(
                split_plan=split_plan,
                calibration_start_timestamp=calibration_start_timestamp,
                threshold_start_timestamp=threshold_start_timestamp,
                test_start_timestamp=test_start_timestamp,
            ),
            device_type="cpu",
            objective_metric=threshold_objective_metric,
            min_precision=threshold_min_precision,
            min_true_positives=threshold_min_true_positives,
            min_predicted_positives=threshold_min_predicted_positives,
            fallback_threshold=0.5,
            include_partition_metadata_on_failure=False,
            include_partition_metadata_in_threshold=False,
        )
    )

    test_target = heldout_predictions.test_target
    raw_probabilities = heldout_predictions.test_probabilities
    probabilities = apply_probability_calibration(
        raw_probabilities,
        probability_calibrator,
        class_count=class_count,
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
        extra_context={"run_label": run_label},
    )
    shap_test_features = heldout_predictions.test_feature_sample
    shap_train_features = sample_memmap_rows(
        train_feature_path,
        row_count=row_count,
        feature_count=len(feature_names),
        max_rows=shap_background_samples,
    )
    model_name = f"Logistic regression outage-type model ({split_strategy})"
    model_variant = build_model_variant_label(
        downsampled=run_label == DOWNSAMPLED_RUN_LABEL
    )
    metrics = run_model_analytics(
        model_name=model_name,
        output_dir=output_dir,
        target=test_target,
        probabilities=probabilities,
        class_count=class_count,
        feature_names=feature_names,
        test_features=shap_test_features,
        categorical_feature_names=(
            preprocessor.base_preprocessor.categorical_feature_columns
        ),
        test_feature_sample_target=heldout_predictions.test_feature_sample_target,
        train_features=shap_train_features,
        model=model,
        model_kind="linear",
        max_shap_samples=shap_samples,
        max_background_samples=shap_background_samples,
        kernel_nsamples=kernel_shap_nsamples,
        target_name=target_column,
        model_variant=model_variant,
        positive_class_threshold=selected_decision_threshold,
        raw_probabilities=raw_probabilities,
    )
    print(summarize_result(model_name, metrics))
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

    _save_coefficients(model, feature_names, output_dir / "coefficients.csv")
    model_path = target_model_path(
        target_column,
        split_strategy,
        run_label=run_label,
        model_family=OUTPUT_MODEL_FAMILY,
        model_profile=model_type,
        filename=MODEL_FILENAME,
        information_set=information_set,
    )
    model_path.parent.mkdir(parents=True, exist_ok=True)
    serialized_split_plan = serialize_streaming_split_plan(split_plan)
    data_contract = build_training_data_contract(
        input_parquet=input_parquet,
        target_column=target_column,
        split_plan=serialized_split_plan,
        preprocessor=preprocessor,
        source_limit=split_plan.source_row_limit,
        train_limit=train_limit,
        training_sampling_strategy=training_sampling_strategy,
    )
    atomic_joblib_dump(
        {
            "artifact_format": "joblib",
            "bundle_contract": build_bundle_contract(model_family=MODEL_FAMILY),
            "data_contract": data_contract,
            "run_label": run_label,
            "information_set": information_set,
            "split_strategy": split_strategy,
            "imputation_strategy": LOGISTIC_IMPUTATION_STRATEGY,
            "information_set_metadata": information_set_metadata,
            "model": model,
            "probability_calibrator": probability_calibrator,
            "scaler": None,
            "preprocessor": preprocessor,
            "target_column": target_column,
            "class_count": class_count,
            "input_parquet": str(input_parquet),
            "hyperparameters": {
                "max_iter": max_iter,
                "max_epochs": max_iter,
                "selected_epochs": selected_epochs,
                "min_epochs": min_epochs,
                "early_stopping": early_stopping,
                "early_stopping_patience": early_stopping_patience,
                "early_stopping_min_delta": early_stopping_min_delta,
                "early_stopping_validation_fraction": early_stopping_validation_fraction,
                "early_stopping_metric": early_stopping_metric,
                "early_stopping_validation_start_timestamp": (
                    str(early_stopping_result.validation_start_timestamp)
                    if early_stopping_result.validation_start_timestamp is not None
                    else None
                ),
                "early_stopping_validation_resources": sorted(
                    early_stopping_result.validation_resources
                ),
                "penalty": penalty,
                "alpha": alpha,
                "l1_ratio": l1_ratio,
                "probability_calibration_method": (
                    common_binary_decision.DEFAULT_PROBABILITY_CALIBRATION_METHOD
                ),
                "probability_calibration_applied": probability_calibrator is not None,
                "threshold_objective_metric": threshold_objective_metric,
                "threshold_min_precision": threshold_min_precision,
                "threshold_min_true_positives": threshold_min_true_positives,
                "threshold_min_predicted_positives": threshold_min_predicted_positives,
                "decision_threshold": selected_decision_threshold,
                "split_strategy": split_strategy,
                "calibration_start_timestamp": (
                    str(calibration_start_timestamp)
                    if calibration_start_timestamp is not None
                    else None
                ),
                "threshold_start_timestamp": (
                    str(threshold_start_timestamp)
                    if threshold_start_timestamp is not None
                    else None
                ),
                "test_start_timestamp": (
                    str(test_start_timestamp)
                    if test_start_timestamp is not None
                    else None
                ),
                "chunk_rows": chunk_rows,
                "source_limit": split_plan.source_row_limit,
                "train_limit": train_limit,
                "training_sampling_strategy": training_sampling_strategy,
                "imputation_strategy": LOGISTIC_IMPUTATION_STRATEGY,
                "information_set": information_set,
            },
            "metrics": metrics,
        },
        model_path,
        compress=3,
    )
    _publish_logistic_run_generation(
        model_path=model_path,
        output_dir=output_dir,
        input_batch=input_batch,
        target_column=target_column,
        split_strategy=split_strategy,
        information_set=information_set,
        model_type=model_type,
        run_variant=run_variant_slug(run_label),
    )
    print(f"Model bundle saved to {model_path}")
    return metrics


def train_and_analyze_model(
    *,
    input_parquet: str | Path | None = None,
    target_column: str = DEFAULT_TARGET_COLUMN,
    test_fraction: float = DEFAULT_TEST_FRACTION,
    limit: int | None = None,
    train_limit: int | None = None,
    chunk_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
    max_iter: int = DEFAULT_LOGISTIC_STREAMING_EPOCHS,
    min_epochs: int = DEFAULT_LOGISTIC_MIN_EPOCHS,
    early_stopping: bool = True,
    early_stopping_patience: int = DEFAULT_LOGISTIC_EARLY_STOPPING_PATIENCE,
    early_stopping_min_delta: float = DEFAULT_LOGISTIC_EARLY_STOPPING_MIN_DELTA,
    early_stopping_validation_fraction: float = DEFAULT_LOGISTIC_EARLY_STOPPING_VALIDATION_FRACTION,
    early_stopping_metric: str = DEFAULT_LOGISTIC_EARLY_STOPPING_METRIC,
    penalty: str = DEFAULT_LOGISTIC_PENALTY,
    alpha: float = DEFAULT_LOGISTIC_ALPHA,
    l1_ratio: float = DEFAULT_LOGISTIC_L1_RATIO,
    threshold_objective_metric: str = DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
    threshold_min_precision: float = DEFAULT_THRESHOLD_MIN_PRECISION,
    threshold_min_true_positives: int = DEFAULT_THRESHOLD_MIN_TRUE_POSITIVES,
    threshold_min_predicted_positives: int = DEFAULT_THRESHOLD_MIN_PREDICTED_POSITIVES,
    shap_samples: int = DEFAULT_SHAP_SAMPLE_ROWS,
    shap_background_samples: int = DEFAULT_SHAP_BACKGROUND_ROWS,
    kernel_shap_nsamples: int = DEFAULT_KERNEL_SHAP_NSAMPLES,
    run_label: str | None = None,
    downsampled: bool = False,
    information_set: str = DEFAULT_INFORMATION_SET,
    model_type: str = MODEL_TYPE_BASELINE,
    split_strategy: str = SPLIT_STRATEGY_TIME,
) -> dict[str, float]:
    """Train a multinomial logistic-regression baseline on the feature MV."""

    model_run_name = _resolve_logistic_model_run_name(model_type)
    information_set = validate_information_set(information_set)
    run_label = resolve_logistic_run_label(
        run_label=run_label,
        downsampled=downsampled,
    )
    if input_parquet is None:
        input_parquet = parquet_path_for_model_profile(information_set, model_type)
    input_parquet = validate_parquet_input_for_profile(
        input_parquet,
        information_set=information_set,
        model_type=model_type,
    )
    run_input_batch = input_batch_context(
        input_parquet,
        information_set=information_set,
        model_type=model_type,
    )
    if test_fraction != DEFAULT_TEST_FRACTION:
        raise ValueError(
            f"test_fraction is fixed at {DEFAULT_TEST_FRACTION} by the shared model split policy."
        )
    if train_limit is not None and train_limit <= 0:
        raise ValueError("train_limit must be a positive integer.")
    split_plan = infer_model_streaming_split_plan(
        input_parquet=input_parquet,
        target_column=target_column,
        limit=limit,
        chunk_rows=chunk_rows,
        split_strategy=split_strategy,
        internal_validation_fraction=early_stopping_validation_fraction,
    )
    if split_strategy == SPLIT_STRATEGY_TIME:
        print(
            f"Chronological split for {target_column}: train ends before "
            f"{split_plan.calibration_start_timestamp} with a {split_plan.purge_hours}h purge; "
            f"test starts at {split_plan.test_start_timestamp}."
        )
    elif split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        print(
            f"Logistic resource split for {target_column}: "
            f"train={len(split_plan.train_resources)}, "
            f"calibration={len(split_plan.calibration_resources)}, "
            f"threshold={len(split_plan.threshold_resources)}, "
            f"test={len(split_plan.test_split.test_resources)} resource_eic values."
        )
    training_sampling_strategy = CASE_CONTROL_SAMPLING_STRATEGY if downsampled else None
    return _train_and_analyze_streaming(
        input_parquet=input_parquet,
        input_batch=run_input_batch,
        target_column=target_column,
        split_plan=split_plan,
        train_limit=train_limit,
        chunk_rows=chunk_rows,
        max_iter=max_iter,
        min_epochs=min_epochs,
        early_stopping=early_stopping,
        early_stopping_patience=early_stopping_patience,
        early_stopping_min_delta=early_stopping_min_delta,
        early_stopping_validation_fraction=early_stopping_validation_fraction,
        early_stopping_metric=early_stopping_metric,
        penalty=penalty,
        alpha=alpha,
        l1_ratio=l1_ratio,
        threshold_objective_metric=threshold_objective_metric,
        threshold_min_precision=threshold_min_precision,
        threshold_min_true_positives=threshold_min_true_positives,
        threshold_min_predicted_positives=threshold_min_predicted_positives,
        shap_samples=shap_samples,
        shap_background_samples=shap_background_samples,
        kernel_shap_nsamples=kernel_shap_nsamples,
        training_sampling_strategy=training_sampling_strategy,
        run_label=run_label,
        information_set=information_set,
        model_type=model_type,
        model_run_name=model_run_name,
    )


def train_exponential_grid(
    *,
    input_parquet: str | Path | None = None,
    target_columns: tuple[str, ...] = START_TARGET_COLUMNS,
    test_fraction: float = DEFAULT_TEST_FRACTION,
    limit: int | None = None,
    train_limit: int | None = None,
    chunk_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
    max_iter: int = DEFAULT_LOGISTIC_STREAMING_EPOCHS,
    min_epochs: int = DEFAULT_LOGISTIC_MIN_EPOCHS,
    early_stopping: bool = True,
    early_stopping_patience: int = DEFAULT_LOGISTIC_EARLY_STOPPING_PATIENCE,
    early_stopping_min_delta: float = DEFAULT_LOGISTIC_EARLY_STOPPING_MIN_DELTA,
    early_stopping_validation_fraction: float = DEFAULT_LOGISTIC_EARLY_STOPPING_VALIDATION_FRACTION,
    early_stopping_metric: str = DEFAULT_LOGISTIC_EARLY_STOPPING_METRIC,
    penalty: str = DEFAULT_LOGISTIC_PENALTY,
    alpha: float = DEFAULT_LOGISTIC_ALPHA,
    l1_ratio: float = DEFAULT_LOGISTIC_L1_RATIO,
    threshold_objective_metric: str = DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
    threshold_min_precision: float = DEFAULT_THRESHOLD_MIN_PRECISION,
    threshold_min_true_positives: int = DEFAULT_THRESHOLD_MIN_TRUE_POSITIVES,
    threshold_min_predicted_positives: int = DEFAULT_THRESHOLD_MIN_PREDICTED_POSITIVES,
    shap_samples: int = DEFAULT_SHAP_SAMPLE_ROWS,
    shap_background_samples: int = DEFAULT_SHAP_BACKGROUND_ROWS,
    kernel_shap_nsamples: int = DEFAULT_KERNEL_SHAP_NSAMPLES,
    run_label: str | None = None,
    downsampled: bool = False,
    information_set: str = DEFAULT_INFORMATION_SET,
    model_type: str = MODEL_TYPE_BASELINE,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    defer_grid_summary: bool = False,
) -> dict[str, dict[str, float]]:
    """Train logistic regression across the configured boolean target grid.

    Args:
        defer_grid_summary: Leave the canonical grid summary unchanged so a
            coordinating launcher can refresh it after all target runs finish.
    """

    model_run_name = _resolve_logistic_model_run_name(model_type)
    information_set = validate_information_set(information_set)
    run_label = resolve_logistic_run_label(
        run_label=run_label,
        downsampled=downsampled,
    )
    if input_parquet is None:
        input_parquet = parquet_path_for_model_profile(information_set, model_type)
    if not target_columns:
        raise ValueError("target_columns must contain at least one target column.")

    results: dict[str, dict[str, float]] = {}
    for target_column in target_columns:
        print(f"Training logistic regression target: {target_column}")
        results[target_column] = train_and_analyze_model(
            input_parquet=input_parquet,
            target_column=target_column,
            test_fraction=test_fraction,
            limit=limit,
            train_limit=train_limit,
            chunk_rows=chunk_rows,
            max_iter=max_iter,
            min_epochs=min_epochs,
            early_stopping=early_stopping,
            early_stopping_patience=early_stopping_patience,
            early_stopping_min_delta=early_stopping_min_delta,
            early_stopping_validation_fraction=early_stopping_validation_fraction,
            early_stopping_metric=early_stopping_metric,
            penalty=penalty,
            alpha=alpha,
            l1_ratio=l1_ratio,
            threshold_objective_metric=threshold_objective_metric,
            threshold_min_precision=threshold_min_precision,
            threshold_min_true_positives=threshold_min_true_positives,
            threshold_min_predicted_positives=threshold_min_predicted_positives,
            shap_samples=shap_samples,
            shap_background_samples=shap_background_samples,
            kernel_shap_nsamples=kernel_shap_nsamples,
            run_label=run_label,
            downsampled=downsampled,
            information_set=information_set,
            model_type=model_type,
            split_strategy=split_strategy,
        )
        gc.collect()

    if not defer_grid_summary:
        grid_output_dir = grid_summary_output_dir(
            output_dir_for_information_set(information_set),
            model_family=OUTPUT_MODEL_FAMILY,
            model_profile=model_type,
            split_strategy=split_strategy,
            run_label=run_label,
        )
        grid_output_dir.mkdir(parents=True, exist_ok=True)
        save_information_set_metadata(
            grid_output_dir,
            information_set=information_set,
            model_type=model_type,
            excluded_columns=information_set_exclusions_from_parquet(
                input_parquet,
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
                "run_variant": run_variant_slug(run_label),
                "input_parquet": str(input_parquet),
                "target_columns": list(results),
            },
        )
    return results
