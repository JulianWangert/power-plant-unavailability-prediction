"""Pure probability normalization, label conversion, and metric helpers."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np


def normalize_probabilities(
    probabilities: np.ndarray, class_count: int
) -> np.ndarray:
    """Return finite row-normalized probabilities for the requested classes."""

    values = np.asarray(probabilities, dtype=float)
    if values.ndim == 1:
        values = np.column_stack([1.0 - values, values])
    if values.ndim != 2:
        raise ValueError("probabilities must be a one- or two-dimensional array.")
    if class_count <= 0:
        raise ValueError("class_count must be a positive integer.")
    if values.shape[1] < class_count:
        padded = np.zeros((values.shape[0], class_count), dtype=float)
        padded[:, : values.shape[1]] = values
        values = padded
    values = np.nan_to_num(
        values[:, :class_count], nan=0.0, posinf=0.0, neginf=0.0
    )
    values = np.clip(values, 0.0, 1.0)
    row_sums = values.sum(axis=1, keepdims=True)
    return np.divide(
        values,
        row_sums,
        out=np.full_like(values, 1.0 / class_count),
        where=row_sums > 0.0,
    )


def _prediction_to_labels(
    prediction: np.ndarray,
    class_count: int,
    *,
    positive_class_threshold: float | None = None,
) -> np.ndarray:
    prediction = np.asarray(prediction)
    if prediction.ndim == 2:
        if class_count == 2 and positive_class_threshold is not None:
            return (prediction[:, 1] >= positive_class_threshold).astype(int)
        return np.argmax(prediction, axis=1).astype(int)
    if class_count <= 2 and np.issubdtype(prediction.dtype, np.floating):
        threshold = (
            0.5 if positive_class_threshold is None else positive_class_threshold
        )
        return (prediction >= threshold).astype(int)
    return np.rint(prediction).astype(int)


def prediction_to_labels(
    prediction: np.ndarray,
    class_count: int | None = None,
    *,
    positive_class_threshold: float | None = None,
) -> np.ndarray:
    """Return integer class labels from probabilities or direct predictions."""

    prediction_array = np.asarray(prediction)
    if class_count is None:
        class_count = prediction_array.shape[1] if prediction_array.ndim == 2 else 2
    return _prediction_to_labels(
        prediction_array,
        class_count,
        positive_class_threshold=positive_class_threshold,
    )


def compute_classification_metrics(
    target: np.ndarray,
    prediction: np.ndarray,
    *,
    positive_class_threshold: float | None = None,
) -> dict[str, float]:
    """Compute basic class-wise and macro classification metrics."""

    y_true = np.asarray(target, dtype=int)
    if y_true.size == 0:
        raise RuntimeError("Cannot compute metrics for an empty target vector.")

    prediction_array = np.asarray(prediction)
    class_count = max(
        int(y_true.max()) + 1,
        prediction_array.shape[1] if prediction_array.ndim == 2 else 2,
    )
    y_pred = _prediction_to_labels(
        prediction_array,
        class_count,
        positive_class_threshold=positive_class_threshold,
    )

    metrics: dict[str, float] = {
        "n_samples": float(y_true.size),
        "accuracy": float(np.mean(y_true == y_pred)),
        "n_classes": float(class_count),
    }
    precisions: list[float] = []
    recalls: list[float] = []
    f1_scores: list[float] = []
    for class_value in range(class_count):
        true_positive = float(np.sum((y_true == class_value) & (y_pred == class_value)))
        false_positive = float(
            np.sum((y_true != class_value) & (y_pred == class_value))
        )
        false_negative = float(
            np.sum((y_true == class_value) & (y_pred != class_value))
        )
        support = float(np.sum(y_true == class_value))
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        )
        recall = (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative
            else 0.0
        )
        f1 = (
            2.0 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )

        precisions.append(precision)
        recalls.append(recall)
        f1_scores.append(f1)
        metrics[f"precision_class_{class_value}"] = precision
        metrics[f"recall_class_{class_value}"] = recall
        metrics[f"f1_class_{class_value}"] = f1
        metrics[f"support_class_{class_value}"] = support

    metrics["macro_precision"] = float(np.mean(precisions))
    metrics["macro_recall"] = float(np.mean(recalls))
    metrics["macro_f1"] = float(np.mean(f1_scores))
    if class_count > 2:
        metrics["any_outage_accuracy"] = float(np.mean((y_true > 0) == (y_pred > 0)))
    return metrics


def _metric_float(
    metrics: Mapping[str, float | str], key: str, default: float = float("nan")
) -> float:
    value = metrics.get(key, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def summarize_result(model_name: str, metrics: Mapping[str, float | str]) -> str:
    """Return a concise human-readable metric summary."""

    n_samples = int(_metric_float(metrics, "n_samples", 0.0))
    n_classes = int(_metric_float(metrics, "n_classes", 0.0))
    if n_classes == 2:
        positive_support = int(_metric_float(metrics, "support_class_1", 0.0))
        positive_rate = positive_support / n_samples if n_samples else 0.0
        parts = [
            f"{model_name}:",
            f"ap={_metric_float(metrics, 'average_precision'):.4f}",
            f"roc_auc={_metric_float(metrics, 'roc_auc'):.4f}",
            f"pos_precision={_metric_float(metrics, 'precision_class_1'):.4f}",
            f"pos_recall={_metric_float(metrics, 'recall_class_1'):.4f}",
            f"pos_f1={_metric_float(metrics, 'f1_class_1'):.4f}",
            f"balanced_acc={_metric_float(metrics, 'balanced_accuracy'):.4f}",
            f"mcc={_metric_float(metrics, 'matthews_corrcoef'):.4f}",
            f"kappa={_metric_float(metrics, 'cohen_kappa'):.4f}",
        ]
        if "positive_class_threshold" in metrics:
            parts.append(
                f"threshold={_metric_float(metrics, 'positive_class_threshold'):.4f}"
            )
        parts.append(f"positives={positive_support}/{n_samples} ({positive_rate:.2%})")
        return " ".join(parts)

    return " ".join(
        [
            f"{model_name}:",
            f"accuracy={_metric_float(metrics, 'accuracy'):.4f}",
            f"macro_f1={_metric_float(metrics, 'macro_f1'):.4f}",
            f"macro_precision={_metric_float(metrics, 'macro_precision'):.4f}",
            f"macro_recall={_metric_float(metrics, 'macro_recall'):.4f}",
        ]
    )
