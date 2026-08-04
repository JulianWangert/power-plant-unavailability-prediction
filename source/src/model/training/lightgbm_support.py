"""Implementation support for the repository's single LightGBM model."""

from __future__ import annotations

from collections.abc import Iterable
import gc
import importlib
import math
import os
import warnings

import numpy as np
import pandas as pd

from model.evaluation.binary_decision import (
    THRESHOLD_SELECTION_OBJECTIVE_METRICS,
    _threshold_selection_metrics,
)
from model.data_io.preprocessing import (
    FeaturePreprocessor,
    balanced_sample_weights,
    build_features_and_target,
    build_native_features_and_target,
    coerce_target,
    split_train_test_by_time,
)
from model.data_io.streaming.contracts import (
    CASE_CONTROL_NEGATIVES_PER_POSITIVE,
    CASE_CONTROL_SAMPLING_STRATEGY,
    OPTUNA_OBJECTIVE_DIRECTION,
    OPTUNA_OBJECTIVE_METRIC,
    optuna_search_early_stopping_metric,
)
from model.evaluation.metrics import (
    compute_classification_metrics,
    normalize_probabilities,
)
from model.training.gpu_lock import exclusive_lightgbm_gpu_fit


DEFAULT_LIGHTGBM_DEVICE_TYPE = "gpu"
DEFAULT_LIGHTGBM_FEATURE_MODE = "native"
DEFAULT_LIGHTGBM_MAX_BIN = 63
DEFAULT_LIGHTGBM_MIN_AVAILABLE_MEMORY_GB = 16.0
DEFAULT_OPTUNA_TRIALS = 100
DEFAULT_THRESHOLD_TUNING_ROWS = 200_000
DEFAULT_OPTUNA_TRAINING_ROWS = 160_000
DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS = 100_000
DEFAULT_OPTUNA_CONFIRMATION_VALIDATION_ROWS = 0
DEFAULT_OPTUNA_CONFIRMATION_TOP_K = 5
DEFAULT_OPTUNA_SAMPLING_STRATEGY = "reservoir"
DEFAULT_OPTUNA_MIN_POSITIVE_ROWS = 500
DEFAULT_OPTUNA_EARLY_STOPPING_ROUNDS = 100
DEFAULT_CLASS_BALANCE_STRENGTH = 1.0
DEFAULT_POSITIVE_WEIGHT_MULTIPLIER = 1.0
OPTUNA_SEARCH_SPACE_VERSION = 2
OPTUNA_TPE_STARTUP_TRIALS = 20
OPTUNA_MAX_ITER_RANGE = (200, 2_000)
OPTUNA_LEARNING_RATE_RANGE = (0.005, 0.10)
OPTUNA_MAX_DEPTH_RANGE = (3, 12)
OPTUNA_MAX_LEAF_NODES_RANGE = (8, 256)
OPTUNA_MIN_CHILD_SAMPLES_RANGE = (5, 1_000)
OPTUNA_MIN_SPLIT_GAIN_POSITIVE_RANGE = (1e-4, 20.0)
OPTUNA_SUBSAMPLE_RANGE = (0.60, 1.00)
OPTUNA_COLSAMPLE_BYTREE_RANGE = (0.50, 1.00)
OPTUNA_FRACTION_STEP = 0.05
OPTUNA_REG_ALPHA_POSITIVE_RANGE = (1e-6, 10.0)
OPTUNA_REG_LAMBDA_POSITIVE_RANGE = (1e-3, 500.0)
OPTUNA_CLASS_BALANCE_STRENGTH_STEP = 0.05
LIGHTGBM_WEIGHT_PARAM_NAMES = frozenset(
    {"class_balance_strength", "positive_weight_multiplier"}
)


def _import_lightgbm_module() -> object:
    return importlib.import_module("lightgbm")


def _import_lightgbm_classifier() -> type:
    lightgbm_module = _import_lightgbm_module()
    try:
        return lightgbm_module.LGBMClassifier
    except AttributeError as exc:
        raise ImportError(
            "The installed lightgbm package does not expose LGBMClassifier."
        ) from exc


def _import_optuna() -> object:
    try:
        import optuna
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "optuna is required for Optuna tuning. Install it in the active project environment."
        ) from exc
    return optuna


def _validate_class_balance_strength(class_balance_strength: float) -> float:
    value = float(class_balance_strength)
    if not 0.0 <= value <= 1.0:
        raise ValueError("class_balance_strength must be between 0.0 and 1.0.")
    return value


def _validate_positive_weight_multiplier(positive_weight_multiplier: float) -> float:
    value = float(positive_weight_multiplier)
    if value <= 0.0:
        raise ValueError("positive_weight_multiplier must be greater than 0.0.")
    return value


def _optuna_sample_issue(
    tuning_target: np.ndarray,
    validation_target: np.ndarray,
    *,
    class_count: int,
) -> tuple[str | None, dict[str, list[int]]]:
    """Describe fixed tuning samples that cannot support model selection."""

    sample_counts: dict[str, list[int]] = {}
    issues: list[str] = []
    for sample_name, target in (
        ("train", tuning_target),
        ("validation", validation_target),
    ):
        labels = np.asarray(target, dtype=int)
        counts = np.bincount(labels, minlength=class_count)[:class_count]
        sample_counts[sample_name] = [int(count) for count in counts]
        if np.count_nonzero(counts) < 2:
            issues.append(f"{sample_name} counts={sample_counts[sample_name]}")
    if not issues:
        return None, sample_counts
    return (
        "Optuna requires at least two observed target classes in both fixed "
        f"samples; {'; '.join(issues)}.",
        sample_counts,
    )


def _validate_positive_class_threshold(threshold: float | None) -> float | None:
    if threshold is None:
        return None
    threshold_value = float(threshold)
    if not 0.0 <= threshold_value <= 1.0:
        raise ValueError("decision_threshold must be between 0.0 and 1.0.")
    return threshold_value


def _imbalance_sample_weights(
    target: np.ndarray,
    *,
    class_count: int,
    class_balance_strength: float,
    positive_weight_multiplier: float,
) -> np.ndarray:
    """Return normalized sample weights with tunable rare-class pressure."""

    labels = np.asarray(target, dtype=int)
    if labels.size == 0:
        return np.array([], dtype=float)

    balance_strength = _validate_class_balance_strength(class_balance_strength)
    positive_multiplier = _validate_positive_weight_multiplier(
        positive_weight_multiplier
    )
    if balance_strength == 0.0:
        weights = np.ones(labels.shape[0], dtype=float)
    else:
        weights = np.power(
            balanced_sample_weights(labels, class_count=class_count).astype(
                float, copy=False
            ),
            balance_strength,
        )
    if class_count == 2:
        weights[labels == 1] *= positive_multiplier
    mean_weight = float(np.mean(weights))
    if mean_weight > 0.0 and np.isfinite(mean_weight):
        weights = weights / mean_weight
    return weights


def _model_params_only(params: dict[str, float | int]) -> dict[str, float | int]:
    """Remove fit-only parameters before constructing a LightGBM model."""

    return {
        key: value
        for key, value in params.items()
        if key not in LIGHTGBM_WEIGHT_PARAM_NAMES
    }


def _build_tree_model(
    *,
    class_count: int,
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
    max_bin: int,
    device_type: str,
    random_state: int,
) -> tuple[object, str]:
    """Return the configured LightGBM classifier."""

    LGBMClassifier = _import_lightgbm_classifier()
    objective = "multiclass" if class_count > 2 else "binary"
    return (
        LGBMClassifier(
            n_estimators=max_iter,
            learning_rate=learning_rate,
            num_leaves=max_leaf_nodes,
            max_depth=max_depth,
            min_child_samples=min_child_samples,
            min_split_gain=min_split_gain,
            subsample=subsample,
            subsample_freq=1 if subsample < 1.0 else 0,
            colsample_bytree=colsample_bytree,
            reg_alpha=reg_alpha,
            reg_lambda=reg_lambda,
            max_bin=max_bin,
            objective=objective,
            device_type=device_type,
            random_state=random_state,
            n_jobs=-1,
            verbose=-1,
        ),
        "LightGBM",
    )


def _is_lightgbm_device_failure(exc: Exception) -> bool:
    message = str(exc).lower()
    return any(
        pattern in message
        for pattern in (
            "cuda",
            "gpu",
            "opencl",
            "device",
            "rocm",
            "gpu tree learner",
        )
    )


def _is_lightgbm_gpu_split_count_failure(exc: Exception) -> bool:
    """Return whether OpenCL produced a numerically invalid empty split."""

    message = str(exc).lower()
    return any(
        pattern in message
        for pattern in (
            "best_split_info.left_count",
            "best_split_info.right_count",
        )
    )


def _lightgbm_failure_summary(exc: Exception) -> str:
    message = " ".join(str(exc).split()) or "<no message>"
    return f"{type(exc).__name__}: {message}"


def _fit_tree_model_with_cpu_fallback(
    model: object,
    model_name: str,
    features: pd.DataFrame | np.ndarray,
    target: np.ndarray,
    *,
    sample_weight: np.ndarray | None,
    requested_device_type: str,
    target_column: str,
    validation_data: tuple[pd.DataFrame | np.ndarray, np.ndarray] | None = None,
    early_stopping_rounds: int | None = None,
    class_count: int | None = None,
    early_stopping_metric: str | None = None,
) -> str:
    def fit_kwargs() -> dict[str, object]:
        kwargs: dict[str, object] = {}
        if sample_weight is not None:
            kwargs["sample_weight"] = sample_weight
        if (
            model_name == "LightGBM"
            and validation_data is not None
            and early_stopping_rounds is not None
            and early_stopping_rounds > 0
        ):
            if class_count is None:
                raise ValueError(
                    "class_count is required when LightGBM early stopping is enabled."
                )
            lightgbm_module = _import_lightgbm_module()
            kwargs["eval_set"] = [validation_data]
            kwargs["eval_metric"] = early_stopping_metric or (
                "multi_logloss" if class_count > 2 else "binary_logloss"
            )
            kwargs["callbacks"] = [
                lightgbm_module.early_stopping(
                    early_stopping_rounds,
                    first_metric_only=True,
                    verbose=False,
                )
            ]
        return kwargs

    try:
        with exclusive_lightgbm_gpu_fit(
            requested_device_type=requested_device_type,
            target_column=target_column,
        ):
            model.fit(features, target, **fit_kwargs())
        return requested_device_type
    except Exception as exc:
        recoverable_device_failure = _is_lightgbm_device_failure(
            exc
        ) or _is_lightgbm_gpu_split_count_failure(exc)
        if (
            model_name != "LightGBM"
            or requested_device_type == "cpu"
            or not recoverable_device_failure
            or not hasattr(model, "set_params")
        ):
            raise
        print(
            f"LightGBM {requested_device_type} fit failed for {target_column}; "
            f"cause={_lightgbm_failure_summary(exc)}; "
            "retrying with device_type=cpu.",
            flush=True,
        )
        model.set_params(device_type="cpu")
        model.fit(features, target, **fit_kwargs())
        return "cpu"


def _log_scaled_integer(
    position: float,
    *,
    low: int,
    high: int,
) -> int:
    """Map a unit-interval position to a rounded log-scaled integer."""

    if low <= 0 or high < low:
        raise ValueError("Log-scaled integer bounds must satisfy 0 < low <= high.")
    if not 0.0 <= position <= 1.0:
        raise ValueError("Log-scaled integer position must be between 0.0 and 1.0.")
    if low == high:
        return low
    value = math.exp(math.log(low) + position * (math.log(high) - math.log(low)))
    return min(high, max(low, int(round(value))))


def _log_scaled_integer_position(value: int, *, low: int, high: int) -> float:
    """Return the unit-interval position of an integer in a logarithmic range."""

    if low <= 0 or high < low or not low <= value <= high:
        raise ValueError("Value must lie inside valid positive logarithmic bounds.")
    if low == high:
        return 0.0
    return (math.log(value) - math.log(low)) / (math.log(high) - math.log(low))


def _positive_or_zero_log_parameter(
    trial: object,
    *,
    parameter_name: str,
    low: float,
    high: float,
) -> float:
    """Sample an exact zero or a positive log-scaled value without mixing scales."""

    enabled = trial.suggest_categorical(f"{parameter_name}_enabled", [False, True])
    if not enabled:
        return 0.0
    return float(
        trial.suggest_float(
            f"{parameter_name}_positive",
            low,
            high,
            log=True,
        )
    )


def _suggest_lightgbm_params(
    trial: object, *, class_count: int
) -> dict[str, float | int]:
    """Return one effective candidate from the versioned Optuna search space."""

    max_depth = int(trial.suggest_int("max_depth", *OPTUNA_MAX_DEPTH_RANGE))
    leaf_upper = min(OPTUNA_MAX_LEAF_NODES_RANGE[1], 2**max_depth)
    leaf_position = float(trial.suggest_float("max_leaf_nodes_log_position", 0.0, 1.0))
    params: dict[str, float | int] = {
        "max_iter": trial.suggest_int(
            "max_iter",
            *OPTUNA_MAX_ITER_RANGE,
            log=True,
        ),
        "learning_rate": trial.suggest_float(
            "learning_rate",
            *OPTUNA_LEARNING_RATE_RANGE,
            log=True,
        ),
        "max_leaf_nodes": _log_scaled_integer(
            leaf_position,
            low=OPTUNA_MAX_LEAF_NODES_RANGE[0],
            high=leaf_upper,
        ),
        "max_depth": max_depth,
        "min_child_samples": trial.suggest_int(
            "min_child_samples",
            *OPTUNA_MIN_CHILD_SAMPLES_RANGE,
            log=True,
        ),
        "min_split_gain": _positive_or_zero_log_parameter(
            trial,
            parameter_name="min_split_gain",
            low=OPTUNA_MIN_SPLIT_GAIN_POSITIVE_RANGE[0],
            high=OPTUNA_MIN_SPLIT_GAIN_POSITIVE_RANGE[1],
        ),
        "subsample": trial.suggest_float(
            "subsample",
            *OPTUNA_SUBSAMPLE_RANGE,
            step=OPTUNA_FRACTION_STEP,
        ),
        "colsample_bytree": trial.suggest_float(
            "colsample_bytree",
            *OPTUNA_COLSAMPLE_BYTREE_RANGE,
            step=OPTUNA_FRACTION_STEP,
        ),
        "reg_alpha": _positive_or_zero_log_parameter(
            trial,
            parameter_name="reg_alpha",
            low=OPTUNA_REG_ALPHA_POSITIVE_RANGE[0],
            high=OPTUNA_REG_ALPHA_POSITIVE_RANGE[1],
        ),
        "reg_lambda": _positive_or_zero_log_parameter(
            trial,
            parameter_name="reg_lambda",
            low=OPTUNA_REG_LAMBDA_POSITIVE_RANGE[0],
            high=OPTUNA_REG_LAMBDA_POSITIVE_RANGE[1],
        ),
    }
    if class_count == 2:
        params["class_balance_strength"] = trial.suggest_float(
            "class_balance_strength",
            0.0,
            1.0,
            step=OPTUNA_CLASS_BALANCE_STRENGTH_STEP,
        )
    return params


def _reference_optuna_search_params(*, class_count: int) -> dict[str, object]:
    """Return the raw Optuna parameters for the documented reference model."""

    max_depth = 6
    leaf_upper = min(OPTUNA_MAX_LEAF_NODES_RANGE[1], 2**max_depth)
    params: dict[str, object] = {
        "max_depth": max_depth,
        "max_leaf_nodes_log_position": _log_scaled_integer_position(
            31,
            low=OPTUNA_MAX_LEAF_NODES_RANGE[0],
            high=leaf_upper,
        ),
        "max_iter": 300,
        "learning_rate": 0.05,
        "min_child_samples": 20,
        "min_split_gain_enabled": False,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "reg_alpha_enabled": False,
        "reg_lambda_enabled": True,
        "reg_lambda_positive": 1.0,
    }
    if class_count == 2:
        params["class_balance_strength"] = DEFAULT_CLASS_BALANCE_STRENGTH
    return params


def _reference_lightgbm_effective_params(
    *,
    class_balance_strength: float,
    positive_weight_multiplier: float,
) -> dict[str, float | int]:
    """Return safe documented parameters when no Optuna trial completes."""

    return {
        "max_iter": 300,
        "learning_rate": 0.05,
        "max_leaf_nodes": 31,
        "max_depth": 6,
        "min_child_samples": 20,
        "min_split_gain": 0.0,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "reg_alpha": 0.0,
        "reg_lambda": 1.0,
        "class_balance_strength": _validate_class_balance_strength(
            class_balance_strength
        ),
        "positive_weight_multiplier": _validate_positive_weight_multiplier(
            positive_weight_multiplier
        ),
    }


def _optuna_search_space_metadata(*, class_count: int) -> dict[str, object]:
    """Describe effective parameters, raw distributions, and transformations."""

    metadata: dict[str, object] = {
        "version": OPTUNA_SEARCH_SPACE_VERSION,
        "max_iter": {
            "distribution": "integer_log",
            "low": OPTUNA_MAX_ITER_RANGE[0],
            "high": OPTUNA_MAX_ITER_RANGE[1],
        },
        "learning_rate": {
            "distribution": "float_log",
            "low": OPTUNA_LEARNING_RATE_RANGE[0],
            "high": OPTUNA_LEARNING_RATE_RANGE[1],
        },
        "max_depth": {
            "distribution": "integer_step",
            "low": OPTUNA_MAX_DEPTH_RANGE[0],
            "high": OPTUNA_MAX_DEPTH_RANGE[1],
            "step": 1,
        },
        "max_leaf_nodes": {
            "distribution": "derived_log",
            "raw_parameter": "max_leaf_nodes_log_position",
            "low": OPTUNA_MAX_LEAF_NODES_RANGE[0],
            "high": "min(256, 2**max_depth)",
            "transformation": "round(exp(log(low) + position * log(high / low)))",
        },
        "min_child_samples": {
            "distribution": "integer_log",
            "low": OPTUNA_MIN_CHILD_SAMPLES_RANGE[0],
            "high": OPTUNA_MIN_CHILD_SAMPLES_RANGE[1],
        },
        "min_split_gain": {
            "distribution": "zero_hurdle_then_float_log",
            "positive_low": OPTUNA_MIN_SPLIT_GAIN_POSITIVE_RANGE[0],
            "positive_high": OPTUNA_MIN_SPLIT_GAIN_POSITIVE_RANGE[1],
        },
        "subsample": {
            "distribution": "float_step",
            "low": OPTUNA_SUBSAMPLE_RANGE[0],
            "high": OPTUNA_SUBSAMPLE_RANGE[1],
            "step": OPTUNA_FRACTION_STEP,
            "activation": "subsample_freq=1 when subsample < 1",
        },
        "colsample_bytree": {
            "distribution": "float_step",
            "low": OPTUNA_COLSAMPLE_BYTREE_RANGE[0],
            "high": OPTUNA_COLSAMPLE_BYTREE_RANGE[1],
            "step": OPTUNA_FRACTION_STEP,
        },
        "reg_alpha": {
            "distribution": "zero_hurdle_then_float_log",
            "positive_low": OPTUNA_REG_ALPHA_POSITIVE_RANGE[0],
            "positive_high": OPTUNA_REG_ALPHA_POSITIVE_RANGE[1],
        },
        "reg_lambda": {
            "distribution": "zero_hurdle_then_float_log",
            "positive_low": OPTUNA_REG_LAMBDA_POSITIVE_RANGE[0],
            "positive_high": OPTUNA_REG_LAMBDA_POSITIVE_RANGE[1],
        },
        "positive_weight_multiplier": {
            "distribution": "fixed",
            "reason": (
                "Avoids non-identifiability with class_balance_strength; the caller "
                "may still set a fixed multiplier."
            ),
        },
    }
    if class_count == 2:
        metadata["class_balance_strength"] = {
            "distribution": "float_step",
            "low": 0.0,
            "high": 1.0,
            "step": OPTUNA_CLASS_BALANCE_STRENGTH_STEP,
        }
    else:
        metadata["class_balance_strength"] = {"distribution": "fixed"}
    return metadata


def _build_lightgbm_features_and_target(
    frame: pd.DataFrame,
    *,
    feature_mode: str,
    preprocessor: FeaturePreprocessor | None = None,
    fit_preprocessor: bool = False,
    for_prediction: bool = False,
    target_column: str,
    feature_columns: Iterable[str] | None = None,
) -> tuple[pd.DataFrame | np.ndarray, np.ndarray, FeaturePreprocessor]:
    if feature_mode == "native":
        return build_native_features_and_target(
            frame,
            preprocessor=preprocessor,
            fit_preprocessor=fit_preprocessor,
            for_prediction=for_prediction,
            target_column=target_column,
            scale_features=False,
            feature_columns=feature_columns,
        )
    if feature_mode == "onehot":
        return build_features_and_target(
            frame,
            preprocessor=preprocessor,
            fit_preprocessor=fit_preprocessor,
            for_prediction=for_prediction,
            target_column=target_column,
            scale_features=False,
            feature_columns=feature_columns,
        )
    raise ValueError("feature_mode must be 'native' or 'onehot'.")


def _predict_normalized_probabilities(
    model: object, features: object, *, class_count: int
) -> np.ndarray:
    probabilities = np.asarray(model.predict_proba(features), dtype=float)
    if probabilities.shape[1] < class_count and hasattr(model, "classes_"):
        padded = np.zeros((probabilities.shape[0], class_count), dtype=float)
        for index, class_label in enumerate(model.classes_):
            padded[:, int(class_label)] = probabilities[:, index]
        probabilities = padded
    return normalize_probabilities(probabilities, class_count)


def _select_decision_threshold_for_params(
    train_frame: pd.DataFrame,
    *,
    target_column: str,
    class_count: int,
    validation_fraction: float,
    validation_frame: pd.DataFrame | None = None,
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
    max_bin: int,
    device_type: str,
    feature_mode: str,
    class_balance_strength: float,
    positive_weight_multiplier: float,
    objective_metric: str,
    min_precision: float,
    min_true_positives: int,
    min_predicted_positives: int,
    feature_columns: Iterable[str] | None = None,
) -> tuple[float | None, dict[str, float], str]:
    """Select a binary decision threshold from validation data without full analysis plots."""

    if objective_metric not in THRESHOLD_SELECTION_OBJECTIVE_METRICS:
        valid_metrics = ", ".join(THRESHOLD_SELECTION_OBJECTIVE_METRICS)
        raise ValueError(
            f"objective_metric must be a threshold-selection metric: {valid_metrics}."
        )
    if class_count != 2:
        return None, {}, device_type

    if validation_frame is None:
        threshold_train_frame, validation_frame = split_train_test_by_time(
            train_frame,
            test_fraction=validation_fraction,
            target_column=target_column,
        )
    else:
        threshold_train_frame = train_frame
    tuning_features, tuning_target, tuning_preprocessor = (
        _build_lightgbm_features_and_target(
            threshold_train_frame,
            fit_preprocessor=True,
            target_column=target_column,
            feature_mode=feature_mode,
            feature_columns=feature_columns,
        )
    )
    validation_features, validation_target, _ = _build_lightgbm_features_and_target(
        validation_frame,
        preprocessor=tuning_preprocessor,
        for_prediction=True,
        target_column=target_column,
        feature_mode=feature_mode,
    )
    if np.unique(tuning_target).size < 2 or np.unique(validation_target).size < 2:
        return (
            None,
            {
                "decision_threshold": float("nan"),
                "threshold_strict_constraints_satisfied": 0.0,
            },
            device_type,
        )

    model, model_name = _build_tree_model(
        class_count=class_count,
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
        random_state=42,
    )
    sample_weight = _imbalance_sample_weights(
        tuning_target,
        class_count=class_count,
        class_balance_strength=class_balance_strength,
        positive_weight_multiplier=positive_weight_multiplier,
    )
    effective_device_type = _fit_tree_model_with_cpu_fallback(
        model,
        model_name,
        tuning_features,
        tuning_target,
        sample_weight=sample_weight,
        requested_device_type=device_type,
        target_column=target_column,
    )
    probabilities = _predict_normalized_probabilities(
        model, validation_features, class_count=class_count
    )
    threshold, metrics = _threshold_selection_metrics(
        validation_target,
        probabilities,
        objective_metric=objective_metric,
        min_precision=min_precision,
        min_true_positives=min_true_positives,
        min_predicted_positives=min_predicted_positives,
    )
    return threshold, metrics, effective_device_type


def _sort_tuning_frame(frame: pd.DataFrame) -> pd.DataFrame:
    sort_columns = [
        column for column in ("timestamp", "resource_eic") if column in frame.columns
    ]
    if not sort_columns:
        return frame.reset_index(drop=True)
    return frame.sort_values(sort_columns, kind="mergesort").reset_index(drop=True)


def _apply_tuning_training_sampling(
    frame: pd.DataFrame,
    *,
    target_column: str,
    class_count: int,
    sampling_strategy: str | None,
    random_state: int = 42,
) -> pd.DataFrame:
    """Apply the final fit's training-only sampling policy to an Optuna frame."""

    if sampling_strategy is None or class_count != 2:
        return frame.reset_index(drop=True)
    if sampling_strategy != CASE_CONTROL_SAMPLING_STRATEGY:
        raise ValueError(
            f"Unsupported Optuna training sampling strategy: {sampling_strategy!r}."
        )

    target = coerce_target(frame, target_column=target_column).astype(int, copy=False)
    positive_positions = np.flatnonzero(target == 1)
    negative_positions = np.flatnonzero(target != 1)
    if positive_positions.size == 0:
        return frame.iloc[0:0].copy()

    negative_rows = min(
        negative_positions.size,
        CASE_CONTROL_NEGATIVES_PER_POSITIVE * positive_positions.size,
    )
    if negative_rows < negative_positions.size:
        rng = np.random.default_rng(random_state)
        negative_positions = rng.choice(
            negative_positions,
            size=negative_rows,
            replace=False,
        )
    selected_positions = np.sort(
        np.concatenate([positive_positions, negative_positions]).astype(
            np.int64,
            copy=False,
        )
    )
    return frame.iloc[selected_positions].reset_index(drop=True)


def _split_tuning_row_budget(
    max_rows: int | None,
    *,
    validation_fraction: float,
) -> tuple[int | None, int | None]:
    if max_rows is None:
        return None, None
    if max_rows <= 1:
        raise ValueError(
            "max_rows must be greater than 1 when explicit validation is used."
        )
    if not 0.0 < validation_fraction < 1.0:
        raise ValueError("validation_fraction must be between 0 and 1.")

    validation_rows = max(1, int(round(max_rows * validation_fraction)))
    train_rows = max(1, max_rows - validation_rows)
    if train_rows + validation_rows > max_rows:
        validation_rows = max(1, max_rows - train_rows)
    return train_rows, validation_rows


def _memory_status_gib() -> tuple[float | None, float | None]:
    rss_gib: float | None = None
    available_gib: float | None = None
    try:
        page_size = os.sysconf("SC_PAGE_SIZE")
        with open("/proc/self/statm", encoding="utf-8") as file:
            fields = file.read().split()
        if len(fields) >= 2:
            rss_gib = int(fields[1]) * page_size / (1024.0**3)
    except (AttributeError, FileNotFoundError, OSError, ValueError):
        pass

    try:
        with open("/proc/meminfo", encoding="utf-8") as file:
            for line in file:
                if line.startswith("MemAvailable:"):
                    available_gib = int(line.split()[1]) / (1024.0**2)
                    break
    except (FileNotFoundError, OSError, ValueError):
        pass
    return rss_gib, available_gib


def _format_memory_status(rss_gib: float | None, available_gib: float | None) -> str:
    parts: list[str] = []
    if rss_gib is not None:
        parts.append(f"process_rss={rss_gib:.1f}GiB")
    if available_gib is not None:
        parts.append(f"system_available={available_gib:.1f}GiB")
    return ", ".join(parts) if parts else "memory_status=unavailable"


def _optuna_candidate_metrics(
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    class_count: int,
) -> dict[str, float]:
    """Evaluate one AP-ranked Search or Confirmation candidate consistently."""

    from sklearn.metrics import average_precision_score, log_loss

    metrics = compute_classification_metrics(target, probabilities)
    metrics["log_loss"] = float(
        log_loss(target, probabilities, labels=np.arange(class_count))
    )
    if class_count != 2 or np.unique(target).size != 2:
        metrics["average_precision"] = float("nan")
        return {name: float(value) for name, value in metrics.items()}

    metrics["average_precision"] = float(
        average_precision_score(target, probabilities[:, 1])
    )
    return {name: float(value) for name, value in metrics.items()}


def optimize_lightgbm_hyperparameters(
    train_frame: pd.DataFrame,
    *,
    target_column: str,
    class_count: int,
    n_trials: int,
    timeout: int | None = None,
    validation_fraction: float = 0.2,
    validation_frame: pd.DataFrame | None = None,
    device_type: str = DEFAULT_LIGHTGBM_DEVICE_TYPE,
    feature_mode: str = DEFAULT_LIGHTGBM_FEATURE_MODE,
    max_bin: int = DEFAULT_LIGHTGBM_MAX_BIN,
    class_balance_strength: float = DEFAULT_CLASS_BALANCE_STRENGTH,
    positive_weight_multiplier: float = DEFAULT_POSITIVE_WEIGHT_MULTIPLIER,
    early_stopping_rounds: int = DEFAULT_OPTUNA_EARLY_STOPPING_ROUNDS,
    training_sampling_strategy: str | None = None,
    training_frame_is_pre_sampled: bool = False,
    feature_columns: Iterable[str] | None = None,
) -> tuple[dict[str, float | int], object]:
    """Tune LightGBM hyperparameters with Optuna on a validation split."""

    if n_trials <= 0:
        raise ValueError("n_trials must be a positive integer.")
    if early_stopping_rounds <= 0:
        raise ValueError("early_stopping_rounds must be a positive integer.")
    early_stopping_metric = optuna_search_early_stopping_metric(
        class_count=class_count,
    )
    _validate_class_balance_strength(class_balance_strength)
    _validate_positive_weight_multiplier(positive_weight_multiplier)

    optuna = _import_optuna()
    if validation_frame is None:
        tuning_train_frame, validation_frame = split_train_test_by_time(
            train_frame,
            test_fraction=validation_fraction,
            target_column=target_column,
        )
    else:
        tuning_train_frame = train_frame
    tuning_source_rows = len(tuning_train_frame)
    if not training_frame_is_pre_sampled:
        tuning_train_frame = _apply_tuning_training_sampling(
            tuning_train_frame,
            target_column=target_column,
            class_count=class_count,
            sampling_strategy=training_sampling_strategy,
        )
    if tuning_train_frame.empty:
        raise ValueError(
            "Optuna's training frame is empty after applying the training "
            "sampling strategy."
        )
    tuning_features, tuning_target, tuning_preprocessor = (
        _build_lightgbm_features_and_target(
            tuning_train_frame,
            fit_preprocessor=True,
            target_column=target_column,
            feature_mode=feature_mode,
            feature_columns=feature_columns,
        )
    )
    validation_features, validation_target, _ = _build_lightgbm_features_and_target(
        validation_frame,
        preprocessor=tuning_preprocessor,
        for_prediction=True,
        target_column=target_column,
        feature_mode=feature_mode,
    )
    sample_issue, sample_class_counts = _optuna_sample_issue(
        tuning_target,
        validation_target,
        class_count=class_count,
    )
    del tuning_train_frame, validation_frame
    gc.collect()

    def objective(trial: object) -> float:
        if sample_issue is not None:
            trial.set_user_attr("prune_reason", sample_issue)
            raise optuna.TrialPruned(sample_issue)
        effective_params = _suggest_lightgbm_params(trial, class_count=class_count)
        trial_class_balance_strength = float(
            effective_params.get("class_balance_strength", class_balance_strength)
        )
        effective_params["class_balance_strength"] = trial_class_balance_strength
        effective_params["positive_weight_multiplier"] = positive_weight_multiplier
        model_params = _model_params_only(effective_params)
        model, model_name = _build_tree_model(
            class_count=class_count,
            max_bin=max_bin,
            device_type=device_type,
            random_state=42,
            **model_params,
        )
        effective_device_type = _fit_tree_model_with_cpu_fallback(
            model,
            model_name,
            tuning_features,
            tuning_target,
            sample_weight=_imbalance_sample_weights(
                tuning_target,
                class_count=class_count,
                class_balance_strength=trial_class_balance_strength,
                positive_weight_multiplier=positive_weight_multiplier,
            ),
            requested_device_type=device_type,
            target_column=target_column,
            validation_data=(validation_features, validation_target),
            early_stopping_rounds=early_stopping_rounds,
            class_count=class_count,
            early_stopping_metric=early_stopping_metric,
        )
        best_iteration = getattr(model, "best_iteration_", None)
        if model_name == "LightGBM" and best_iteration is not None:
            best_iteration_value = int(best_iteration)
            if best_iteration_value > 0:
                effective_params["max_iter"] = best_iteration_value
        trial.set_user_attr("effective_params", dict(effective_params))
        trial.set_user_attr("effective_device_type", effective_device_type)
        probabilities = _predict_normalized_probabilities(
            model, validation_features, class_count=class_count
        )
        if not bool(np.isfinite(probabilities).all()):
            reason = "Validation probabilities contain non-finite values."
            trial.set_user_attr("prune_reason", reason)
            raise optuna.TrialPruned(reason)
        metrics = _optuna_candidate_metrics(
            validation_target,
            probabilities,
            class_count=class_count,
        )
        for metric_name, metric_value in metrics.items():
            trial.set_user_attr(metric_name, float(metric_value))
        objective_value = float(metrics[OPTUNA_OBJECTIVE_METRIC])
        if not np.isfinite(objective_value):
            reason = f"Objective '{OPTUNA_OBJECTIVE_METRIC}' is not finite."
            trial.set_user_attr("prune_reason", reason)
            raise optuna.TrialPruned(reason)
        return objective_value

    sampler_config = {
        "name": "TPESampler",
        "seed": 42,
        "n_startup_trials": OPTUNA_TPE_STARTUP_TRIALS,
        "multivariate": True,
        "group": True,
    }
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=optuna.exceptions.ExperimentalWarning)
        sampler = optuna.samplers.TPESampler(
            seed=42,
            n_startup_trials=OPTUNA_TPE_STARTUP_TRIALS,
            multivariate=True,
            group=True,
        )
    study = optuna.create_study(direction=OPTUNA_OBJECTIVE_DIRECTION, sampler=sampler)
    search_space_metadata = _optuna_search_space_metadata(class_count=class_count)
    positive_multiplier_metadata = search_space_metadata["positive_weight_multiplier"]
    if isinstance(positive_multiplier_metadata, dict):
        positive_multiplier_metadata["value"] = positive_weight_multiplier
    class_balance_metadata = search_space_metadata["class_balance_strength"]
    if class_count != 2 and isinstance(class_balance_metadata, dict):
        class_balance_metadata["value"] = class_balance_strength
    study.set_user_attr("search_space", search_space_metadata)
    study.set_user_attr("sampler", sampler_config)
    study.set_user_attr("early_stopping_rounds", early_stopping_rounds)
    study.set_user_attr("early_stopping_metric", early_stopping_metric)
    study.set_user_attr("objective_metric", OPTUNA_OBJECTIVE_METRIC)
    study.set_user_attr("objective_direction", OPTUNA_OBJECTIVE_DIRECTION)
    study.set_user_attr("training_sampling_strategy", training_sampling_strategy)
    study.set_user_attr(
        "training_frame_is_pre_sampled",
        training_frame_is_pre_sampled,
    )
    study.set_user_attr("tuning_source_rows", tuning_source_rows)
    study.set_user_attr("tuning_training_rows", len(tuning_target))
    study.set_user_attr("tuning_validation_rows", len(validation_target))
    study.set_user_attr("sample_class_counts", sample_class_counts)
    if sample_issue is not None:
        study.set_user_attr("sample_issue", sample_issue)
    study.enqueue_trial(
        _reference_optuna_search_params(class_count=class_count),
        user_attrs={"candidate_origin": "reference_configuration"},
        skip_if_exists=True,
    )
    effective_trial_count = 1 if sample_issue is not None else n_trials
    study.optimize(
        objective,
        n_trials=effective_trial_count,
        timeout=timeout,
        show_progress_bar=False,
    )
    completed_trials = [
        trial
        for trial in study.trials
        if trial.state == optuna.trial.TrialState.COMPLETE
    ]
    if not completed_trials:
        fallback_params = _reference_lightgbm_effective_params(
            class_balance_strength=class_balance_strength,
            positive_weight_multiplier=positive_weight_multiplier,
        )
        fallback_reason = sample_issue or "No Optuna trial completed successfully."
        study.set_user_attr("optimization_status", "fallback_no_complete_trials")
        study.set_user_attr("fallback_reason", fallback_reason)
        study.set_user_attr("fallback_effective_params", fallback_params)
        del tuning_preprocessor
        gc.collect()
        return fallback_params, study
    study.set_user_attr("optimization_status", "completed")
    best_effective_params = study.best_trial.user_attrs.get("effective_params")
    if not isinstance(best_effective_params, dict):
        raise RuntimeError("Optuna's best trial has no effective parameter metadata.")
    best_params = dict(best_effective_params)
    del tuning_preprocessor
    gc.collect()
    return best_params, study


def _rank_completed_optuna_trials(
    study: object,
) -> list[object]:
    """Return finite completed Search trials in deterministic best-first order."""

    candidates: list[object] = []
    for trial in getattr(study, "trials", ()):  # Optuna FrozenTrial or a test double.
        state = getattr(trial, "state", None)
        state_name = getattr(state, "name", str(state).rsplit(".", maxsplit=1)[-1])
        value = getattr(trial, "value", None)
        effective_params = getattr(trial, "user_attrs", {}).get("effective_params")
        if (
            state_name == "COMPLETE"
            and value is not None
            and np.isfinite(float(value))
            and isinstance(effective_params, dict)
        ):
            candidates.append(trial)

    return sorted(
        candidates,
        key=lambda trial: (-float(trial.value), int(trial.number)),
    )


def confirm_lightgbm_hyperparameters(
    train_frame: pd.DataFrame,
    confirmation_frame: pd.DataFrame,
    *,
    study: object,
    search_best_params: dict[str, float | int],
    target_column: str,
    class_count: int,
    top_k: int = DEFAULT_OPTUNA_CONFIRMATION_TOP_K,
    device_type: str = DEFAULT_LIGHTGBM_DEVICE_TYPE,
    feature_mode: str = DEFAULT_LIGHTGBM_FEATURE_MODE,
    max_bin: int = DEFAULT_LIGHTGBM_MAX_BIN,
    training_sampling_strategy: str | None = None,
    training_frame_is_pre_sampled: bool = False,
    feature_columns: Iterable[str] | None = None,
) -> tuple[dict[str, float | int], dict[str, object]]:
    """Confirm the best Search trials on a later, disjoint validation block.

    Every candidate is refit on the same fixed training sample. Its Search-time
    ``max_iter`` is treated as a regular fixed hyperparameter: Confirmation is
    never supplied to ``fit`` and cannot trigger early stopping.
    """

    if top_k <= 0:
        raise ValueError("top_k must be a positive integer.")

    ranked_trials = _rank_completed_optuna_trials(study)
    selected_trials = ranked_trials[:top_k]
    metadata: dict[str, object] = {
        "protocol_version": 1,
        "status": "pending",
        "objective_metric": OPTUNA_OBJECTIVE_METRIC,
        "objective_direction": OPTUNA_OBJECTIVE_DIRECTION,
        "requested_top_k": int(top_k),
        "available_complete_trials": len(ranked_trials),
        "confirmed_trial_count": 0,
        "confirmation_uses_early_stopping": False,
        "candidates": [],
    }
    if not selected_trials:
        metadata.update(
            {
                "status": "skipped_no_complete_search_trials",
                "fallback": "unconfirmed_search_or_reference_parameters",
                "winner_trial_number": None,
            }
        )
        return dict(search_best_params), metadata

    training_source_rows = len(train_frame)
    if not training_frame_is_pre_sampled:
        train_frame = _apply_tuning_training_sampling(
            train_frame,
            target_column=target_column,
            class_count=class_count,
            sampling_strategy=training_sampling_strategy,
        )
    if train_frame.empty or confirmation_frame.empty:
        metadata.update(
            {
                "status": "skipped_empty_confirmation_inputs",
                "fallback": "unconfirmed_search_parameters",
                "winner_trial_number": None,
                "training_source_rows": int(training_source_rows),
                "training_rows": int(len(train_frame)),
                "confirmation_rows": int(len(confirmation_frame)),
            }
        )
        return dict(search_best_params), metadata

    train_features, train_target, preprocessor = _build_lightgbm_features_and_target(
        train_frame,
        fit_preprocessor=True,
        target_column=target_column,
        feature_mode=feature_mode,
        feature_columns=feature_columns,
    )
    confirmation_features, confirmation_target, _ = _build_lightgbm_features_and_target(
        confirmation_frame,
        preprocessor=preprocessor,
        for_prediction=True,
        target_column=target_column,
        feature_mode=feature_mode,
    )
    sample_issue, sample_class_counts = _optuna_sample_issue(
        train_target,
        confirmation_target,
        class_count=class_count,
    )
    metadata.update(
        {
            "training_source_rows": int(training_source_rows),
            "training_rows": int(len(train_target)),
            "confirmation_rows": int(len(confirmation_target)),
            "sample_class_counts": sample_class_counts,
        }
    )
    del train_frame, confirmation_frame
    gc.collect()
    if sample_issue is not None:
        metadata.update(
            {
                "status": "skipped_invalid_confirmation_sample",
                "fallback": "unconfirmed_search_parameters",
                "reason": sample_issue,
                "winner_trial_number": None,
            }
        )
        del preprocessor, train_features, confirmation_features
        gc.collect()
        return dict(search_best_params), metadata

    candidate_rows: list[dict[str, object]] = []
    for search_rank, trial in enumerate(selected_trials, start=1):
        effective_params = dict(trial.user_attrs["effective_params"])
        row: dict[str, object] = {
            "trial_number": int(trial.number),
            "search_rank": int(search_rank),
            "search_value": float(trial.value),
            "search_decision_threshold": trial.user_attrs.get("decision_threshold"),
            "status": "pending",
            "effective_params": effective_params,
        }
        try:
            model, model_name = _build_tree_model(
                class_count=class_count,
                max_bin=max_bin,
                device_type=device_type,
                random_state=42,
                **_model_params_only(effective_params),
            )
            effective_device_type = _fit_tree_model_with_cpu_fallback(
                model,
                model_name,
                train_features,
                train_target,
                sample_weight=_imbalance_sample_weights(
                    train_target,
                    class_count=class_count,
                    class_balance_strength=float(
                        effective_params.get(
                            "class_balance_strength",
                            DEFAULT_CLASS_BALANCE_STRENGTH,
                        )
                    ),
                    positive_weight_multiplier=float(
                        effective_params.get(
                            "positive_weight_multiplier",
                            DEFAULT_POSITIVE_WEIGHT_MULTIPLIER,
                        )
                    ),
                ),
                requested_device_type=device_type,
                target_column=target_column,
            )
            probabilities = _predict_normalized_probabilities(
                model,
                confirmation_features,
                class_count=class_count,
            )
            if not bool(np.isfinite(probabilities).all()):
                raise ValueError(
                    "Confirmation probabilities contain non-finite values."
                )
            metrics = _optuna_candidate_metrics(
                confirmation_target,
                probabilities,
                class_count=class_count,
            )
            confirmation_value = float(metrics[OPTUNA_OBJECTIVE_METRIC])
            if not np.isfinite(confirmation_value):
                raise ValueError(
                    f"Confirmation objective '{OPTUNA_OBJECTIVE_METRIC}' is not finite."
                )
            row.update(
                {
                    "status": "completed",
                    "confirmation_value": float(confirmation_value),
                    "effective_device_type": effective_device_type,
                    "metrics": metrics,
                }
            )
        except Exception as exc:
            row.update(
                {
                    "status": "failed",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            )
        candidate_rows.append(row)
        if "model" in locals():
            del model
        gc.collect()

    completed_rows = [row for row in candidate_rows if row.get("status") == "completed"]
    completed_rows.sort(
        key=lambda row: (
            -float(row["confirmation_value"]),
            int(row["search_rank"]),
            int(row["trial_number"]),
        )
    )
    for confirmation_rank, row in enumerate(completed_rows, start=1):
        row["confirmation_rank"] = int(confirmation_rank)
        row["selected"] = confirmation_rank == 1
    for row in candidate_rows:
        if row.get("status") != "completed":
            row["confirmation_rank"] = None
            row["selected"] = False

    metadata["candidates"] = candidate_rows
    metadata["confirmed_trial_count"] = len(completed_rows)
    del preprocessor, train_features, confirmation_features
    gc.collect()
    if not completed_rows:
        metadata.update(
            {
                "status": "failed_no_valid_confirmation_candidate",
                "fallback": "unconfirmed_search_parameters",
                "winner_trial_number": None,
            }
        )
        return dict(search_best_params), metadata

    winner = completed_rows[0]
    metadata.update(
        {
            "status": "completed",
            "winner_trial_number": int(winner["trial_number"]),
            "winner_search_rank": int(winner["search_rank"]),
            "winner_confirmation_value": float(winner["confirmation_value"]),
        }
    )
    return dict(winner["effective_params"]), metadata


def _booster_predict_normalized_probabilities(
    model: object,
    features: np.ndarray,
    *,
    class_count: int,
) -> np.ndarray:
    probabilities = np.asarray(model.predict(features), dtype=float)
    if probabilities.ndim == 1:
        probabilities = np.column_stack([1.0 - probabilities, probabilities])
    return normalize_probabilities(probabilities, class_count)


def _lightgbm_train_params(
    *,
    class_count: int,
    learning_rate: float,
    max_leaf_nodes: int,
    max_depth: int,
    min_child_samples: int,
    min_split_gain: float,
    subsample: float,
    colsample_bytree: float,
    reg_alpha: float,
    reg_lambda: float,
    max_bin: int,
    device_type: str,
) -> dict[str, float | int | str]:
    params: dict[str, float | int | str] = {
        "objective": "multiclass" if class_count > 2 else "binary",
        "metric": "multi_logloss" if class_count > 2 else "binary_logloss",
        "learning_rate": learning_rate,
        "num_leaves": max_leaf_nodes,
        "max_depth": max_depth,
        "min_data_in_leaf": min_child_samples,
        "min_gain_to_split": min_split_gain,
        "bagging_fraction": subsample,
        "bagging_freq": 1 if subsample < 1.0 else 0,
        "feature_fraction": colsample_bytree,
        "lambda_l1": reg_alpha,
        "lambda_l2": reg_lambda,
        "max_bin": max_bin,
        "device_type": device_type,
        "seed": 42,
        "verbosity": -1,
        "num_threads": -1,
    }
    if class_count > 2:
        params["num_class"] = class_count
    return params


def _train_native_lightgbm_with_cpu_fallback(
    lightgbm_module: object,
    train_params: dict[str, float | int | str],
    train_set: object,
    *,
    num_boost_round: int,
    requested_device_type: str,
    target_column: str,
) -> tuple[object, str]:
    try:
        with exclusive_lightgbm_gpu_fit(
            requested_device_type=requested_device_type,
            target_column=target_column,
        ):
            try:
                return lightgbm_module.train(
                    train_params, train_set, num_boost_round=num_boost_round
                ), requested_device_type
            except Exception as exc:
                gpu_split_count_failure = (
                    requested_device_type == "gpu"
                    and _is_lightgbm_gpu_split_count_failure(exc)
                )
                if gpu_split_count_failure and not bool(
                    train_params.get("gpu_use_dp", False)
                ):
                    print(
                        "Native LightGBM GPU produced an invalid empty split for "
                        f"{target_column}; cause={_lightgbm_failure_summary(exc)}; "
                        "retrying with gpu_use_dp=true.",
                        flush=True,
                    )
                    double_precision_params = {**train_params, "gpu_use_dp": True}
                    try:
                        return lightgbm_module.train(
                            double_precision_params,
                            train_set,
                            num_boost_round=num_boost_round,
                        ), requested_device_type
                    except Exception as double_precision_exc:
                        exc = double_precision_exc

                raise exc
    except Exception as exc:
        gpu_split_count_failure = (
            requested_device_type == "gpu" and _is_lightgbm_gpu_split_count_failure(exc)
        )
        if requested_device_type == "cpu" or not (
            _is_lightgbm_device_failure(exc) or gpu_split_count_failure
        ):
            raise
        print(
            f"Native LightGBM {requested_device_type} fit failed for {target_column}; "
            f"cause={_lightgbm_failure_summary(exc)}; "
            "retrying with device_type=cpu.",
            flush=True,
        )
        fallback_params = {**train_params, "device_type": "cpu"}
        return lightgbm_module.train(
            fallback_params, train_set, num_boost_round=num_boost_round
        ), "cpu"
