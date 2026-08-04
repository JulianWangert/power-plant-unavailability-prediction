"""Shared binary calibration and decision-threshold evaluation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from model.evaluation.metrics import (
    compute_classification_metrics,
    normalize_probabilities,
)


DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC = "matthews_corrcoef"
DEFAULT_OPTUNA_MIN_PRECISION = 0.05
DEFAULT_OPTUNA_MIN_TRUE_POSITIVES = 5
DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES = 50
DEFAULT_PROBABILITY_CALIBRATION_METHOD = "isotonic"
PROBABILITY_CALIBRATION_METHODS = ("isotonic", "sigmoid")
DEFAULT_PROBABILITY_CALIBRATION_MIN_POSITIVE_ROWS = 20
DEFAULT_PROBABILITY_CALIBRATION_MIN_NEGATIVE_ROWS = 20
THRESHOLD_SELECTION_OBJECTIVE_METRICS = (
    "positive_f1",
    "matthews_corrcoef",
    "cohen_kappa",
    "balanced_accuracy",
)


@dataclass
class BinaryProbabilityCalibrator:
    """Post-hoc calibrator for binary class probabilities."""

    method: str
    estimator: object
    sample_count: int
    positive_count: int
    negative_count: int


@dataclass
class SigmoidProbabilityEstimator:
    """Serializable Platt-style sigmoid model for one probability score."""

    coefficient: float
    intercept: float

    def predict(self, positive_probability: np.ndarray) -> np.ndarray:
        """Return calibrated positive-class probabilities."""

        values = np.asarray(positive_probability, dtype=float)
        linear_prediction = self.coefficient * values + self.intercept
        calibrated = np.empty_like(linear_prediction, dtype=float)
        non_negative = linear_prediction >= 0.0
        calibrated[non_negative] = 1.0 / (
            1.0 + np.exp(-linear_prediction[non_negative])
        )
        negative_exponential = np.exp(linear_prediction[~non_negative])
        calibrated[~non_negative] = negative_exponential / (
            1.0 + negative_exponential
        )
        return calibrated


def _fit_sigmoid_probability_estimator(
    positive_probability: np.ndarray,
    target: np.ndarray,
) -> SigmoidProbabilityEstimator:
    """Fit unpenalized Platt scaling with its finite-sample target smoothing."""

    from sklearn.linear_model import LogisticRegression

    scores = np.asarray(positive_probability, dtype=float)
    y_true = np.asarray(target, dtype=int)
    positive_count = int(np.count_nonzero(y_true == 1))
    negative_count = int(np.count_nonzero(y_true == 0))
    smoothed_positive_target = np.where(
        y_true == 1,
        (positive_count + 1.0) / (positive_count + 2.0),
        1.0 / (negative_count + 2.0),
    )
    expanded_scores = np.concatenate([scores, scores]).reshape(-1, 1)
    expanded_target = np.concatenate(
        [np.ones(scores.size, dtype=np.int8), np.zeros(scores.size, dtype=np.int8)]
    )
    expanded_weights = np.concatenate(
        [smoothed_positive_target, 1.0 - smoothed_positive_target]
    )
    classifier = LogisticRegression(
        C=np.inf,
        solver="lbfgs",
        max_iter=1_000,
        tol=1e-10,
    )
    classifier.fit(
        expanded_scores,
        expanded_target,
        sample_weight=expanded_weights,
    )
    return SigmoidProbabilityEstimator(
        coefficient=float(classifier.coef_[0, 0]),
        intercept=float(classifier.intercept_[0]),
    )


def _binary_threshold_metrics(
    target: np.ndarray,
    positive_probability: np.ndarray,
    threshold: float,
) -> dict[str, float]:
    y_true = np.asarray(target, dtype=int)
    y_pred = (np.asarray(positive_probability, dtype=float) >= threshold).astype(int)
    true_positive = float(np.sum((y_true == 1) & (y_pred == 1)))
    false_positive = float(np.sum((y_true != 1) & (y_pred == 1)))
    false_negative = float(np.sum((y_true == 1) & (y_pred != 1)))
    true_negative = float(np.sum((y_true != 1) & (y_pred != 1)))

    positive_precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive
        else 0.0
    )
    positive_recall = (
        true_positive / (true_positive + false_negative)
        if true_positive + false_negative
        else 0.0
    )
    positive_f1 = (
        2.0
        * positive_precision
        * positive_recall
        / (positive_precision + positive_recall)
        if positive_precision + positive_recall
        else 0.0
    )
    negative_recall = (
        true_negative / (true_negative + false_positive)
        if true_negative + false_positive
        else 0.0
    )
    balanced_accuracy = (positive_recall + negative_recall) / 2.0
    accuracy = (true_positive + true_negative) / max(float(y_true.size), 1.0)
    sample_count = max(float(y_true.size), 1.0)
    actual_positive = true_positive + false_negative
    actual_negative = true_negative + false_positive
    predicted_positive = true_positive + false_positive
    predicted_negative = true_negative + false_negative
    expected_accuracy = (
        (actual_positive * predicted_positive) + (actual_negative * predicted_negative)
    ) / (sample_count * sample_count)
    cohen_kappa = (
        (accuracy - expected_accuracy) / (1.0 - expected_accuracy)
        if expected_accuracy < 1.0
        else 0.0
    )
    mcc_denominator = np.sqrt(
        (true_positive + false_positive)
        * (true_positive + false_negative)
        * (true_negative + false_positive)
        * (true_negative + false_negative)
    )
    matthews_corrcoef = (
        ((true_positive * true_negative) - (false_positive * false_negative))
        / mcc_denominator
        if mcc_denominator > 0.0
        else 0.0
    )
    return {
        "decision_threshold": float(threshold),
        "threshold_positive_precision": float(positive_precision),
        "threshold_positive_recall": float(positive_recall),
        "threshold_positive_f1": float(positive_f1),
        "threshold_balanced_accuracy": float(balanced_accuracy),
        "threshold_matthews_corrcoef": float(matthews_corrcoef),
        "threshold_cohen_kappa": float(cohen_kappa),
        "threshold_accuracy": float(accuracy),
        "threshold_true_positive": true_positive,
        "threshold_false_positive": false_positive,
        "threshold_false_negative": false_negative,
        "threshold_true_negative": true_negative,
    }


def _best_binary_decision_threshold(
    target: np.ndarray,
    positive_probability: np.ndarray,
    *,
    objective_metric: str,
    min_precision: float,
    min_true_positives: int,
    min_predicted_positives: int,
) -> tuple[float, dict[str, float]]:
    """Choose a validation threshold for the configured threshold-aware metric."""

    from sklearn.metrics import precision_recall_curve

    if objective_metric not in THRESHOLD_SELECTION_OBJECTIVE_METRICS:
        valid_metrics = ", ".join(THRESHOLD_SELECTION_OBJECTIVE_METRICS)
        raise ValueError(
            f"objective_metric must be a threshold-selection metric: {valid_metrics}."
        )
    if min_true_positives < 0:
        raise ValueError("min_true_positives must be non-negative.")
    if min_predicted_positives < 0:
        raise ValueError("min_predicted_positives must be non-negative.")

    y_true = np.asarray(target, dtype=int)
    positive_scores = np.asarray(positive_probability, dtype=float)
    if y_true.size == 0 or np.unique(y_true).size < 2:
        threshold = 0.5
        metrics = _binary_threshold_metrics(y_true, positive_scores, threshold)
        metrics["threshold_min_precision_satisfied"] = 0.0
        metrics["threshold_min_true_positives_satisfied"] = 0.0
        metrics["threshold_min_predicted_positives_satisfied"] = 0.0
        metrics["threshold_strict_constraints_satisfied"] = 0.0
        return threshold, metrics

    precision, recall, thresholds = precision_recall_curve(y_true, positive_scores)
    if thresholds.size == 0:
        threshold = 0.5
        metrics = _binary_threshold_metrics(y_true, positive_scores, threshold)
        metrics["threshold_min_precision_satisfied"] = 0.0
        metrics["threshold_min_true_positives_satisfied"] = 0.0
        metrics["threshold_min_predicted_positives_satisfied"] = 0.0
        metrics["threshold_strict_constraints_satisfied"] = 0.0
        return threshold, metrics

    precision = precision[:-1]
    recall = recall[:-1]
    f1 = np.divide(
        2.0 * precision * recall,
        precision + recall,
        out=np.zeros_like(precision, dtype=float),
        where=(precision + recall) > 0.0,
    )
    positive_count = float(np.sum(y_true == 1))
    negative_count = float(np.sum(y_true == 0))
    sample_count = max(float(y_true.size), 1.0)
    true_positive = recall * positive_count
    false_positive = (
        np.divide(
            true_positive,
            precision,
            out=np.zeros_like(true_positive, dtype=float),
            where=precision > 0.0,
        )
        - true_positive
    )
    false_negative = positive_count - true_positive
    true_negative = negative_count - false_positive
    accuracy = (true_positive + true_negative) / sample_count
    predicted_positive = true_positive + false_positive
    predicted_negative = true_negative + false_negative
    expected_accuracy = (
        (positive_count * predicted_positive) + (negative_count * predicted_negative)
    ) / (sample_count * sample_count)
    kappa = np.divide(
        accuracy - expected_accuracy,
        1.0 - expected_accuracy,
        out=np.zeros_like(accuracy, dtype=float),
        where=expected_accuracy < 1.0,
    )
    mcc_denominator = np.sqrt(
        (true_positive + false_positive)
        * (true_positive + false_negative)
        * (true_negative + false_positive)
        * (true_negative + false_negative)
    )
    matthews_corrcoef = np.divide(
        (true_positive * true_negative) - (false_positive * false_negative),
        mcc_denominator,
        out=np.zeros_like(mcc_denominator, dtype=float),
        where=mcc_denominator > 0.0,
    )
    balanced_accuracy = (
        recall
        + np.divide(
            true_negative,
            negative_count,
            out=np.zeros_like(true_negative, dtype=float),
            where=negative_count > 0.0,
        )
    ) / 2.0

    if objective_metric == "cohen_kappa":
        objective_values = kappa
    elif objective_metric == "matthews_corrcoef":
        objective_values = matthews_corrcoef
    elif objective_metric == "balanced_accuracy":
        objective_values = balanced_accuracy
    elif objective_metric == "positive_f1":
        objective_values = f1
    else:  # pragma: no cover - validated above
        raise AssertionError(f"Unhandled threshold objective: {objective_metric}")

    valid_mask = (
        np.isfinite(objective_values)
        & (precision >= min_precision)
        & (true_positive >= float(min_true_positives))
        & (predicted_positive >= float(min_predicted_positives))
    )
    strict_candidate_found = bool(valid_mask.any())
    if not bool(valid_mask.any()):
        valid_mask = np.isfinite(objective_values)
    candidate_indexes = np.flatnonzero(valid_mask)
    if candidate_indexes.size == 0:
        threshold = 0.5
        metrics = _binary_threshold_metrics(y_true, positive_scores, threshold)
        metrics["threshold_min_precision_satisfied"] = 0.0
        metrics["threshold_min_true_positives_satisfied"] = 0.0
        metrics["threshold_min_predicted_positives_satisfied"] = 0.0
        metrics["threshold_strict_constraints_satisfied"] = 0.0
        return threshold, metrics

    order = np.lexsort(
        (
            recall[candidate_indexes],
            precision[candidate_indexes],
            objective_values[candidate_indexes],
        )
    )
    best_index = int(candidate_indexes[order[-1]])
    threshold = float(thresholds[best_index])
    metrics = _binary_threshold_metrics(y_true, positive_scores, threshold)
    metrics["threshold_min_precision_satisfied"] = float(
        metrics["threshold_positive_precision"] >= min_precision
    )
    metrics["threshold_min_true_positives_satisfied"] = float(
        metrics["threshold_true_positive"] >= float(min_true_positives)
    )
    metrics["threshold_min_predicted_positives_satisfied"] = float(
        metrics["threshold_true_positive"] + metrics["threshold_false_positive"]
        >= float(min_predicted_positives)
    )
    metrics["threshold_strict_constraints_satisfied"] = float(strict_candidate_found)
    return threshold, metrics


def _threshold_objective_value(
    metrics: dict[str, float],
    objective_metric: str,
) -> float:
    """Return one explicitly supported threshold-selection score."""

    if objective_metric == "positive_f1":
        value = float(metrics.get("threshold_positive_f1", 0.0))
        return value if np.isfinite(value) else 0.0
    if objective_metric == "cohen_kappa":
        value = float(metrics.get("threshold_cohen_kappa", 0.0))
        return value if np.isfinite(value) else 0.0
    if objective_metric == "matthews_corrcoef":
        value = float(
            metrics.get(
                "threshold_matthews_corrcoef", metrics.get("matthews_corrcoef", 0.0)
            )
        )
        return value if np.isfinite(value) else 0.0
    if objective_metric == "balanced_accuracy":
        value = float(
            metrics.get(
                "threshold_balanced_accuracy", metrics.get("balanced_accuracy", 0.0)
            )
        )
        return value if np.isfinite(value) else 0.0
    valid_metrics = ", ".join(THRESHOLD_SELECTION_OBJECTIVE_METRICS)
    raise ValueError(
        f"objective_metric must be a threshold-selection metric: {valid_metrics}."
    )


def _threshold_selection_metrics(
    validation_target: np.ndarray,
    probabilities: np.ndarray,
    *,
    objective_metric: str,
    min_precision: float,
    min_true_positives: int,
    min_predicted_positives: int,
) -> tuple[float | None, dict[str, float]]:
    if probabilities.shape[1] < 2 or np.unique(validation_target).size < 2:
        return None, {
            "decision_threshold": float("nan"),
            "threshold_strict_constraints_satisfied": 0.0,
        }

    from sklearn.metrics import average_precision_score

    threshold, threshold_metrics = _best_binary_decision_threshold(
        validation_target,
        probabilities[:, 1],
        objective_metric=objective_metric,
        min_precision=min_precision,
        min_true_positives=min_true_positives,
        min_predicted_positives=min_predicted_positives,
    )
    thresholded_metrics = compute_classification_metrics(
        validation_target,
        probabilities,
        positive_class_threshold=threshold,
    )
    metrics = compute_classification_metrics(validation_target, probabilities)
    metrics.update(threshold_metrics)
    metrics["threshold_macro_f1"] = float(thresholded_metrics["macro_f1"])
    metrics["threshold_macro_precision"] = float(thresholded_metrics["macro_precision"])
    metrics["threshold_macro_recall"] = float(thresholded_metrics["macro_recall"])
    metrics["average_precision"] = float(
        average_precision_score(validation_target, probabilities[:, 1])
    )
    metrics[f"selection_value_{objective_metric}"] = _threshold_objective_value(
        metrics, objective_metric
    )
    return threshold, metrics


def _binary_probability_metrics(
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    prefix: str,
) -> dict[str, float]:
    from sklearn.metrics import (
        average_precision_score,
        brier_score_loss,
        log_loss,
        roc_auc_score,
    )

    y_true = np.asarray(target, dtype=int)
    positive_probability = np.asarray(probabilities[:, 1], dtype=float)
    metrics: dict[str, float] = {}
    metrics[f"{prefix}_brier_score"] = float(
        brier_score_loss(y_true, positive_probability)
    )
    labels = [0, 1]
    metrics[f"{prefix}_log_loss"] = float(
        log_loss(y_true, probabilities, labels=labels)
    )
    try:
        metrics[f"{prefix}_roc_auc"] = float(
            roc_auc_score(y_true, positive_probability)
        )
    except ValueError:
        metrics[f"{prefix}_roc_auc"] = float("nan")
    try:
        metrics[f"{prefix}_average_precision"] = float(
            average_precision_score(y_true, positive_probability)
        )
    except ValueError:
        metrics[f"{prefix}_average_precision"] = float("nan")
    return metrics


def fit_binary_probability_calibrator(
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    method: str = DEFAULT_PROBABILITY_CALIBRATION_METHOD,
    min_positive_rows: int = DEFAULT_PROBABILITY_CALIBRATION_MIN_POSITIVE_ROWS,
    min_negative_rows: int = DEFAULT_PROBABILITY_CALIBRATION_MIN_NEGATIVE_ROWS,
) -> tuple[BinaryProbabilityCalibrator | None, dict[str, float | str]]:
    """Fit a post-hoc binary probability calibrator on held-out validation predictions."""

    if method not in PROBABILITY_CALIBRATION_METHODS:
        valid_methods = ", ".join(PROBABILITY_CALIBRATION_METHODS)
        raise ValueError(f"method must be one of: {valid_methods}.")
    y_true = np.asarray(target, dtype=int)
    normalized_probabilities = normalize_probabilities(probabilities, 2)
    positive_count = int(np.count_nonzero(y_true == 1))
    negative_count = int(np.count_nonzero(y_true == 0))
    metrics = {
        "calibration_sample_count": float(y_true.size),
        "calibration_positive_count": float(positive_count),
        "calibration_negative_count": float(negative_count),
        "calibration_method": method,
    }
    metrics.update(
        _binary_probability_metrics(
            y_true, normalized_probabilities, prefix="raw_validation"
        )
    )
    if positive_count < min_positive_rows or negative_count < min_negative_rows:
        metrics["calibration_applied"] = 0.0
        return None, metrics

    if method == "isotonic":
        from sklearn.isotonic import IsotonicRegression

        estimator: object = IsotonicRegression(
            y_min=0.0,
            y_max=1.0,
            out_of_bounds="clip",
        )
        estimator.fit(normalized_probabilities[:, 1], y_true)
    else:
        estimator = _fit_sigmoid_probability_estimator(
            normalized_probabilities[:, 1],
            y_true,
        )
        metrics.update(
            {
                "calibration_sigmoid_coefficient": estimator.coefficient,
                "calibration_sigmoid_intercept": estimator.intercept,
                "calibration_sigmoid_solver": "lbfgs",
                "calibration_sigmoid_regularization": "none",
                "calibration_sigmoid_target_smoothing": "platt",
            }
        )
    calibrator = BinaryProbabilityCalibrator(
        method=method,
        estimator=estimator,
        sample_count=int(y_true.size),
        positive_count=positive_count,
        negative_count=negative_count,
    )
    calibrated_probabilities = apply_probability_calibration(
        normalized_probabilities,
        calibrator,
        class_count=2,
    )
    metrics.update(
        _binary_probability_metrics(
            y_true, calibrated_probabilities, prefix="calibrated_validation"
        )
    )
    metrics["calibration_applied"] = 1.0
    return calibrator, metrics


def apply_probability_calibration(
    probabilities: np.ndarray,
    calibrator: BinaryProbabilityCalibrator | None,
    *,
    class_count: int,
) -> np.ndarray:
    """Apply a fitted binary calibrator and return normalized probabilities."""

    normalized_probabilities = normalize_probabilities(probabilities, class_count)
    if calibrator is None or class_count != 2:
        return normalized_probabilities
    calibrated_positive = np.asarray(
        calibrator.estimator.predict(normalized_probabilities[:, 1]), dtype=float
    )
    calibrated_positive = np.clip(calibrated_positive, 0.0, 1.0)
    calibrated = np.column_stack([1.0 - calibrated_positive, calibrated_positive])
    return normalize_probabilities(calibrated, class_count)


def _probability_calibration_metadata(
    calibrator: BinaryProbabilityCalibrator | None,
) -> dict[str, object]:
    if calibrator is None:
        return {"applied": False}
    metadata: dict[str, object] = {
        "applied": True,
        "method": calibrator.method,
        "sample_count": calibrator.sample_count,
        "positive_count": calibrator.positive_count,
        "negative_count": calibrator.negative_count,
    }
    if isinstance(calibrator.estimator, SigmoidProbabilityEstimator):
        metadata["sigmoid_parameters"] = {
            "coefficient": calibrator.estimator.coefficient,
            "intercept": calibrator.estimator.intercept,
            "solver": "lbfgs",
            "regularization": "none",
            "target_smoothing": "platt",
        }
    return metadata


def save_probability_calibration(
    output_dir: Path,
    *,
    calibrator: BinaryProbabilityCalibrator | None,
    metrics: dict[str, float | str],
    decision_threshold: float | None,
) -> None:
    """Persist probability calibration metadata and validation diagnostics."""

    output_dir.mkdir(parents=True, exist_ok=True)
    with open(
        output_dir / "probability_calibration.json", "w", encoding="utf-8"
    ) as file:
        json.dump(
            {
                **_probability_calibration_metadata(calibrator),
                "decision_threshold": decision_threshold,
                "metrics": {
                    key: (
                        float(value)
                        if isinstance(value, (float, int, np.floating, np.integer))
                        else value
                    )
                    for key, value in metrics.items()
                    if isinstance(value, (float, int, np.floating, np.integer, str))
                },
            },
            file,
            indent=2,
        )


def _save_threshold_selection(
    output_dir: Path,
    *,
    objective_metric: str,
    decision_threshold: float | None,
    metrics: dict[str, float],
    requested_device_type: str,
    effective_device_type: str,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    with open(output_dir / "threshold_selection.json", "w", encoding="utf-8") as file:
        json.dump(
            {
                "objective_metric": objective_metric,
                "decision_threshold": decision_threshold,
                "requested_device_type": requested_device_type,
                "effective_device_type": effective_device_type,
                "metrics": {
                    key: float(value)
                    for key, value in metrics.items()
                    if isinstance(value, (float, int, np.floating, np.integer))
                },
            },
            file,
            indent=2,
        )
