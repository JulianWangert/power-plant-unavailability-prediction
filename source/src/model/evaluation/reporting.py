"""Generate metrics, reports, and plots for one evaluated model run."""

from __future__ import annotations

import json
import re
import warnings
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd


from model.artifact_contract import input_file_signature
from model.data_io.contracts import CATEGORICAL_FEATURE_COLUMNS
from model.data_io.preprocessing import decode_target_labels
from model.evaluation.metrics import (
    compute_classification_metrics,
    normalize_probabilities,
    prediction_to_labels,
)


DEFAULT_SHAP_SAMPLE_ROWS = 1000
DEFAULT_SHAP_BACKGROUND_ROWS = 200
DEFAULT_KERNEL_SHAP_NSAMPLES = 500
TOP_FEATURE_COUNT = 30
SHAP_BEESWARM_FEATURE_COUNT = 20
SCORER_VIEW_FILENAME = "scorer_view_confusion_matrix.png"
MODEL_ANALYSIS_PLOT_FILENAMES = {
    SCORER_VIEW_FILENAME,
    "precision_recall_curves.png",
    "calibration_curves.png",
    "probability_distributions.png",
}
TEST_PREDICTIONS_FILENAME = "test_predictions.parquet"
TEST_PREDICTIONS_CONTRACT_VERSION = 2
TEST_PREDICTION_RESERVED_COLUMNS = frozenset(
    {
        "resource_eic",
        "resource_group_id",
        "timestamp",
        "target",
        "raw_probability",
        "calibrated_probability",
        "selected_prediction",
        "test_predictions_contract_version",
        "split",
        "split_strategy",
        "information_set",
        "model_type",
        "profile",
        "model_name",
        "target_name",
        "input_signature",
        "decision_threshold",
    }
)
SHAP_SAMPLE_COMPOSITION_FILENAME = "shap_sample_composition.json"
SHAP_SAMPLE_RANDOM_STATE = 42


def _import_matplotlib() -> object:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def _class_names(class_count: int) -> list[str]:
    return [str(label) for label in decode_target_labels(range(class_count))]


def _safe_filename(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_").lower() or "class"


def _remove_shap_plot_outputs(shap_dir: Path) -> None:
    for plot_path in shap_dir.glob("*.png"):
        if plot_path.is_file():
            plot_path.unlink()


def _remove_model_analysis_plot_outputs(output_dir: Path) -> None:
    for filename in MODEL_ANALYSIS_PLOT_FILENAMES:
        plot_path = output_dir / filename
        if plot_path.is_file():
            plot_path.unlink()


def _shorten_table_label(value: str, max_length: int = 32) -> str:
    if len(value) <= max_length:
        return value
    return f"{value[: max_length - 3].rstrip()}..."


def _format_model_evaluation_label(value: str | None) -> str | None:
    if value is None:
        return None
    label = re.sub(
        r"\b(streaming|sklearn)\b[\s-]*", "", str(value), flags=re.IGNORECASE
    )
    label = re.sub(r"\s+", " ", label).strip()
    return label or None


def _format_scorer_model_label(value: str) -> str:
    label = _format_model_evaluation_label(value) or value
    label = re.sub(r"\s*\([^)]*\)\s*$", "", label)
    label = re.sub(r"\boutage[- ]type\b", "", label, flags=re.IGNORECASE)
    label = re.sub(r"\b(model|baseline)\b", "", label, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", label).strip()


def _format_scorer_target_label(value: str) -> str:
    label = _format_model_evaluation_label(value) or value
    label = re.sub(r"^new_", "", label)
    label = label.replace("unplanned_outage", "outage")
    label = label.replace("_", " ")
    label = re.sub(r"\bnext (\d+) (\d+)h\b", r"next \1-\2h hours", label)
    label = re.sub(r"\bnext (\d+)h\b", r"next \1h hours", label)
    return re.sub(r"\s+", " ", label).strip()


def _format_scorer_view_label(
    model_name: str,
    target_name: str,
    model_variant: str | None = None,
) -> str:
    label = f"{_format_scorer_model_label(model_name)} {_format_scorer_target_label(target_name)}".strip()
    variant_label = _format_model_evaluation_label(model_variant)
    if variant_label:
        label = f"{label} ({variant_label})"
    return label


def build_model_variant_label(
    *,
    downsampled: bool = False,
    optuna: bool = False,
    no_calibration_threshold: bool = False,
) -> str | None:
    """Return the scorer-view variant label for special training runs."""

    labels: list[str] = []
    if downsampled:
        labels.append("Downsampled")
    if optuna:
        labels.append("Optuna")
    if no_calibration_threshold:
        labels.append("No calibration, 70/10/20 threshold")
    return ", ".join(labels) if labels else None


def _format_percent(value: float) -> str:
    if not np.isfinite(value):
        return "n/a"
    return f"{value * 100.0:.2f}%"


def _json_ready(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    if isinstance(value, np.generic):
        return _json_ready(value.item())
    if isinstance(value, float):
        return value if np.isfinite(value) else None
    return value


def _sample_rows(
    values: np.ndarray,
    max_rows: int,
    random_state: int = SHAP_SAMPLE_RANDOM_STATE,
) -> np.ndarray:
    indexes = _sample_row_indexes(
        len(values), max_rows=max_rows, random_state=random_state
    )
    return values[indexes]


def _sample_row_indexes(
    row_count: int, *, max_rows: int, random_state: int = SHAP_SAMPLE_RANDOM_STATE
) -> np.ndarray:
    if max_rows <= 0 or row_count <= max_rows:
        return np.arange(row_count, dtype=np.int64)
    rng = np.random.default_rng(random_state)
    return np.sort(rng.choice(row_count, size=max_rows, replace=False))


def _stratified_sample_row_indexes(
    target: np.ndarray,
    *,
    max_rows: int,
    class_count: int,
    random_state: int = SHAP_SAMPLE_RANDOM_STATE,
) -> np.ndarray:
    """Select a deterministic, evenly budgeted sample within target classes."""

    target_values = np.asarray(target, dtype=np.int64)
    if target_values.ndim != 1:
        raise ValueError("SHAP sample target must be one-dimensional.")
    if class_count <= 0:
        raise ValueError("class_count must be positive.")
    if bool(((target_values < 0) | (target_values >= class_count)).any()):
        raise ValueError("SHAP sample target contains an unsupported class label.")
    if max_rows <= 0 or len(target_values) <= max_rows:
        return np.arange(len(target_values), dtype=np.int64)

    capacities = np.full(class_count, max_rows // class_count, dtype=np.int64)
    remainder = max_rows % class_count
    if remainder:
        capacities[class_count - remainder :] += 1
    selected_parts: list[np.ndarray] = []
    for class_index, capacity_value in enumerate(capacities):
        class_indexes = np.flatnonzero(target_values == class_index)
        take_count = min(int(capacity_value), len(class_indexes))
        if take_count == 0:
            continue
        if take_count < len(class_indexes):
            rng = np.random.default_rng(
                np.random.SeedSequence([random_state, class_index])
            )
            class_indexes = np.sort(
                rng.choice(class_indexes, size=take_count, replace=False)
            )
        selected_parts.append(class_indexes)
    if not selected_parts:
        return np.empty(0, dtype=np.int64)
    return np.sort(np.concatenate(selected_parts)).astype(np.int64, copy=False)


def _shap_sample_composition(
    target: np.ndarray, *, class_count: int
) -> dict[str, object]:
    target_values = np.asarray(target, dtype=np.int64)
    names = _class_names(class_count)
    counts = np.bincount(target_values, minlength=class_count)[:class_count]
    row_count = int(len(target_values))
    return {
        "sampling_strategy": "deterministic_class_stratified",
        "random_state": SHAP_SAMPLE_RANDOM_STATE,
        "sample_rows": row_count,
        "classes": [
            {
                "class_index": class_index,
                "class_name": names[class_index],
                "row_count": int(counts[class_index]),
                "row_fraction": (
                    float(counts[class_index] / row_count) if row_count else 0.0
                ),
            }
            for class_index in range(class_count)
        ],
    }


def _probability_frame(probabilities: np.ndarray, class_count: int) -> pd.DataFrame:
    names = _class_names(class_count)
    return pd.DataFrame(
        {
            f"probability_class_{class_index}_{_safe_filename(names[class_index])}": probabilities[
                :, class_index
            ]
            for class_index in range(class_count)
        }
    )


def compute_extended_metrics(
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    class_count: int,
    positive_class_threshold: float | None = None,
) -> dict[str, float]:
    """Compute extended metrics."""
    from sklearn.metrics import (
        average_precision_score,
        balanced_accuracy_score,
        cohen_kappa_score,
        log_loss,
        matthews_corrcoef,
        roc_auc_score,
    )
    from sklearn.preprocessing import label_binarize

    y_true = np.asarray(target, dtype=int)
    y_prob = normalize_probabilities(probabilities, class_count)
    y_pred = prediction_to_labels(
        y_prob,
        class_count=class_count,
        positive_class_threshold=positive_class_threshold,
    )
    classes = list(range(class_count))

    metrics = compute_classification_metrics(
        y_true,
        y_prob,
        positive_class_threshold=positive_class_threshold,
    )
    if class_count == 2 and positive_class_threshold is not None:
        metrics["positive_class_threshold"] = float(positive_class_threshold)
    metrics["balanced_accuracy"] = float(balanced_accuracy_score(y_true, y_pred))
    metrics["cohen_kappa"] = float(cohen_kappa_score(y_true, y_pred, labels=classes))
    metrics["matthews_corrcoef"] = float(matthews_corrcoef(y_true, y_pred))
    metrics["mean_prediction_confidence"] = float(np.mean(np.max(y_prob, axis=1)))
    one_hot = np.eye(class_count, dtype=float)[np.clip(y_true, 0, class_count - 1)]
    metrics["brier_multiclass"] = float(
        np.mean(np.sum((one_hot - y_prob) ** 2, axis=1))
    )

    try:
        metrics["log_loss"] = float(log_loss(y_true, y_prob, labels=classes))
    except ValueError:
        metrics["log_loss"] = float("nan")

    unique_target = np.unique(y_true)
    if class_count == 2:
        if unique_target.size == 2:
            metrics["roc_auc"] = float(roc_auc_score(y_true, y_prob[:, 1]))
            metrics["average_precision"] = float(
                average_precision_score(y_true, y_prob[:, 1])
            )
        else:
            metrics["roc_auc"] = float("nan")
            metrics["average_precision"] = float("nan")
    else:
        y_binary = label_binarize(y_true, classes=classes)
        if unique_target.size > 1:
            try:
                metrics["roc_auc_ovr_macro"] = float(
                    roc_auc_score(
                        y_true,
                        y_prob,
                        labels=classes,
                        multi_class="ovr",
                        average="macro",
                    )
                )
                metrics["roc_auc_ovr_weighted"] = float(
                    roc_auc_score(
                        y_true,
                        y_prob,
                        labels=classes,
                        multi_class="ovr",
                        average="weighted",
                    )
                )
            except ValueError:
                metrics["roc_auc_ovr_macro"] = float("nan")
                metrics["roc_auc_ovr_weighted"] = float("nan")
            try:
                metrics["average_precision_macro"] = float(
                    average_precision_score(y_binary, y_prob, average="macro")
                )
                metrics["average_precision_weighted"] = float(
                    average_precision_score(y_binary, y_prob, average="weighted")
                )
            except ValueError:
                metrics["average_precision_macro"] = float("nan")
                metrics["average_precision_weighted"] = float("nan")
        else:
            metrics["roc_auc_ovr_macro"] = float("nan")
            metrics["roc_auc_ovr_weighted"] = float("nan")
            metrics["average_precision_macro"] = float("nan")
            metrics["average_precision_weighted"] = float("nan")

    return metrics


def _binary_ranking_metrics(
    target: np.ndarray,
    probabilities: np.ndarray,
) -> dict[str, float]:
    from sklearn.metrics import average_precision_score, roc_auc_score

    y_true = np.asarray(target, dtype=int)
    y_prob = normalize_probabilities(probabilities, 2)
    if np.unique(y_true).size < 2:
        return {"roc_auc": float("nan"), "average_precision": float("nan")}
    return {
        "roc_auc": float(roc_auc_score(y_true, y_prob[:, 1])),
        "average_precision": float(
            average_precision_score(y_true, y_prob[:, 1])
        ),
    }


def write_test_predictions(
    output_dir: str | Path,
    *,
    resource_eic: np.ndarray,
    resource_group_id: np.ndarray | None = None,
    timestamp: np.ndarray,
    target: np.ndarray,
    raw_probabilities: np.ndarray,
    calibrated_probabilities: np.ndarray,
    class_count: int,
    positive_class_threshold: float | None,
    target_name: str,
    input_parquet: str | Path,
    split_strategy: str,
    information_set: str,
    model_type: str,
    model_name: str,
    extra_context: Mapping[str, object] | None = None,
) -> Path:
    """Atomically persist row-level final-test predictions as compressed Parquet."""

    if class_count != 2:
        raise ValueError("Row-level prediction persistence currently requires binary targets.")
    y_true = np.asarray(target, dtype=np.int8)
    resources = np.asarray(resource_eic, dtype=object)
    resource_groups = (
        resources.copy()
        if resource_group_id is None
        else np.asarray(resource_group_id, dtype=object)
    )
    timestamps = pd.to_datetime(np.asarray(timestamp), utc=True, errors="coerce")
    raw = normalize_probabilities(raw_probabilities, class_count)
    calibrated = normalize_probabilities(calibrated_probabilities, class_count)
    row_count = len(y_true)
    lengths = {
        "resource_eic": len(resources),
        "resource_group_id": len(resource_groups),
        "timestamp": len(timestamps),
        "raw_probabilities": len(raw),
        "calibrated_probabilities": len(calibrated),
    }
    invalid_lengths = {name: length for name, length in lengths.items() if length != row_count}
    if invalid_lengths:
        raise ValueError(
            f"Prediction context lengths must match {row_count} targets: {invalid_lengths}."
        )
    if pd.isna(timestamps).any():
        raise ValueError("Test prediction timestamps contain missing or invalid values.")
    if pd.isna(resources).any():
        raise ValueError("Test prediction resource_eic values must not be missing.")
    if pd.isna(resource_groups).any() or bool(
        pd.Series(resource_groups, dtype="string").str.strip().eq("").any()
    ):
        raise ValueError(
            "Test prediction resource_group_id values must not be missing or blank."
        )

    threshold = 0.5 if positive_class_threshold is None else float(positive_class_threshold)
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("positive_class_threshold must be between 0.0 and 1.0.")
    selected_prediction = (calibrated[:, 1] >= threshold).astype(np.int8)
    signature = input_file_signature(input_parquet)
    context: dict[str, object] = {
        "test_predictions_contract_version": TEST_PREDICTIONS_CONTRACT_VERSION,
        "split": "test",
        "split_strategy": split_strategy,
        "information_set": information_set,
        "model_type": model_type,
        "profile": f"{information_set}/{model_type}",
        "model_name": model_name,
        "target_name": target_name,
        "input_signature": signature,
        "decision_threshold": threshold,
    }
    if extra_context is not None:
        normalized_extra_context = {
            str(key): value for key, value in extra_context.items()
        }
        reserved_collisions = sorted(
            TEST_PREDICTION_RESERVED_COLUMNS.intersection(normalized_extra_context)
        )
        if reserved_collisions:
            raise ValueError(
                "extra_context cannot override reserved test-prediction columns: "
                + ", ".join(reserved_collisions)
            )
        context.update(normalized_extra_context)

    frame = pd.DataFrame(
        {
            "resource_eic": pd.Series(resources, dtype="string"),
            "resource_group_id": pd.Series(resource_groups, dtype="string"),
            "timestamp": timestamps,
            "target": y_true,
            "raw_probability": raw[:, 1],
            "calibrated_probability": calibrated[:, 1],
            "selected_prediction": selected_prediction,
        }
    )
    for column, value in context.items():
        frame[column] = value

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    prediction_path = output_path / TEST_PREDICTIONS_FILENAME
    temporary_path = prediction_path.with_suffix(f"{prediction_path.suffix}.tmp")
    temporary_path.unlink(missing_ok=True)
    try:
        frame.to_parquet(
            temporary_path,
            index=False,
            engine="pyarrow",
            compression="zstd",
        )
        temporary_path.replace(prediction_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise
    return prediction_path


def _write_metrics_and_reports(
    output_dir: Path,
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    class_count: int,
    metrics: dict[str, float | str],
    positive_class_threshold: float | None = None,
) -> None:
    from sklearn.metrics import classification_report, confusion_matrix

    names = _class_names(class_count)
    classes = list(range(class_count))
    y_true = np.asarray(target, dtype=int)
    y_pred = prediction_to_labels(
        probabilities,
        class_count=class_count,
        positive_class_threshold=positive_class_threshold,
    )

    with open(output_dir / "metrics.json", "w", encoding="utf-8") as file:
        json.dump(_json_ready(metrics), file, indent=2)
    pd.DataFrame([metrics]).to_csv(output_dir / "metrics.csv", index=False)

    report = classification_report(
        y_true,
        y_pred,
        labels=classes,
        target_names=names,
        output_dict=True,
        zero_division=0,
    )
    with open(output_dir / "classification_report.json", "w", encoding="utf-8") as file:
        json.dump(_json_ready(report), file, indent=2)
    pd.DataFrame(report).transpose().to_csv(output_dir / "classification_report.csv")

    matrix = confusion_matrix(y_true, y_pred, labels=classes)
    pd.DataFrame(matrix, index=names, columns=names).to_csv(
        output_dir / "confusion_matrix.csv"
    )
    row_sums = matrix.sum(axis=1, keepdims=True)
    normalized = np.divide(
        matrix, row_sums, out=np.zeros_like(matrix, dtype=float), where=row_sums != 0
    )
    pd.DataFrame(normalized, index=names, columns=names).to_csv(
        output_dir / "confusion_matrix_normalized.csv"
    )

    prediction_counts = pd.DataFrame(
        {
            "class_code": classes,
            "class_name": names,
            "actual_count": np.bincount(
                np.clip(y_true, 0, class_count - 1), minlength=class_count
            ),
            "predicted_count": np.bincount(
                np.clip(y_pred, 0, class_count - 1), minlength=class_count
            ),
        }
    )
    prediction_counts.to_csv(output_dir / "class_counts.csv", index=False)


def _plot_scorer_view_confusion_matrix(
    output_dir: Path,
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    class_count: int,
    model_name: str,
    target_name: str,
    model_variant: str | None = None,
    positive_class_threshold: float | None = None,
) -> None:
    """Write a tabular scorer-view confusion matrix similar to KNIME's scorer view."""

    from sklearn.metrics import confusion_matrix

    names = _class_names(class_count)
    classes = list(range(class_count))
    y_true = np.asarray(target, dtype=int)
    y_pred = prediction_to_labels(
        probabilities,
        class_count=class_count,
        positive_class_threshold=positive_class_threshold,
    )
    matrix = confusion_matrix(y_true, y_pred, labels=classes)
    _render_scorer_view_confusion_matrix(
        output_dir,
        matrix,
        names,
        model_name=model_name,
        target_name=target_name,
        model_variant=model_variant,
    )


def _cohen_kappa_from_confusion_matrix(matrix: np.ndarray) -> float:
    total_count = float(matrix.sum())
    if total_count <= 0.0:
        return float("nan")
    observed_agreement = float(np.trace(matrix)) / total_count
    row_totals = matrix.sum(axis=1).astype(float)
    column_totals = matrix.sum(axis=0).astype(float)
    expected_agreement = float(np.dot(row_totals, column_totals)) / total_count**2
    denominator = 1.0 - expected_agreement
    if denominator <= 0.0:
        return float("nan")
    return (observed_agreement - expected_agreement) / denominator


def _matthews_corrcoef_from_confusion_matrix(matrix: np.ndarray) -> float:
    total_count = float(matrix.sum())
    if total_count <= 0.0:
        return float("nan")
    row_totals = matrix.sum(axis=1).astype(float)
    column_totals = matrix.sum(axis=0).astype(float)
    correct_count = float(np.trace(matrix))
    numerator = correct_count * total_count - float(np.dot(row_totals, column_totals))
    denominator = np.sqrt(
        (total_count**2 - float(np.dot(column_totals, column_totals)))
        * (total_count**2 - float(np.dot(row_totals, row_totals)))
    )
    if denominator <= 0.0:
        return float("nan")
    return numerator / denominator


def _render_scorer_view_confusion_matrix(
    output_dir: Path,
    matrix: np.ndarray,
    names: list[str],
    *,
    model_name: str,
    target_name: str,
    model_variant: str | None = None,
) -> None:
    matrix = np.asarray(matrix, dtype=int)
    if matrix.ndim != 2 or matrix.shape[0] != matrix.shape[1]:
        raise ValueError("Scorer-view confusion matrix must be square.")
    class_count = matrix.shape[0]
    if len(names) != class_count:
        raise ValueError(
            "Scorer-view labels must match the confusion matrix dimensions."
        )

    plt = _import_matplotlib()
    scorer_label = _format_scorer_view_label(model_name, target_name, model_variant)
    display_names = [_shorten_table_label(name) for name in names]
    diagonal = np.diag(matrix).astype(float)
    row_totals = matrix.sum(axis=1).astype(float)
    column_totals = matrix.sum(axis=0).astype(float)
    row_correct_rates = np.divide(
        diagonal,
        row_totals,
        out=np.full(class_count, np.nan, dtype=float),
        where=row_totals > 0.0,
    )
    column_precisions = np.divide(
        diagonal,
        column_totals,
        out=np.full(class_count, np.nan, dtype=float),
        where=column_totals > 0.0,
    )

    correct_count = int(diagonal.sum())
    total_count = int(matrix.sum())
    incorrect_count = total_count - correct_count
    overall_accuracy = correct_count / total_count if total_count else float("nan")
    finite_row_rates = row_correct_rates[np.isfinite(row_correct_rates)]
    balanced_accuracy = (
        float(np.mean(finite_row_rates)) if finite_row_rates.size else float("nan")
    )
    matthews_corrcoef = _matthews_corrcoef_from_confusion_matrix(matrix)
    kappa = _cohen_kappa_from_confusion_matrix(matrix)

    matrix_headers = ["Actual \\ Predicted", *display_names, "Correct class rate"]
    matrix_rows: list[list[str]] = []
    for actual_index, class_name in enumerate(display_names):
        matrix_rows.append(
            [
                f"Actual: {class_name}",
                *(str(int(value)) for value in matrix[actual_index]),
                _format_percent(row_correct_rates[actual_index]),
            ]
        )
    matrix_rows.append(
        [
            "Class precision",
            *(_format_percent(value) for value in column_precisions),
            "",
        ]
    )

    title_height = 0.42
    figure_width = max(11.2, 5.3 + 2.25 * class_count)
    figure_height = max(5.1, 3.35 + 0.55 * class_count)
    fig, (title_ax, matrix_ax, stats_ax) = plt.subplots(
        3,
        1,
        figsize=(figure_width, figure_height),
        gridspec_kw={"height_ratios": [title_height, 2.55 + 0.25 * class_count, 0.95]},
    )
    fig.patch.set_facecolor("white")
    fig.subplots_adjust(left=0.015, right=0.985, top=0.965, bottom=0.055, hspace=0.22)

    title_ax.axis("off")
    title_ax.text(
        0.0,
        0.76,
        "Model Evaluation",
        fontsize=17,
        fontweight="bold",
        ha="left",
        va="center",
        color="#111827",
        transform=title_ax.transAxes,
    )
    title_ax.text(
        0.0,
        0.22,
        _shorten_table_label(scorer_label, max_length=96),
        fontsize=9.5,
        ha="left",
        va="center",
        color="#4b5563",
        transform=title_ax.transAxes,
    )
    title_ax.plot(
        [0.0, 1.0],
        [0.02, 0.02],
        color="#d7dee8",
        linewidth=1.1,
        transform=title_ax.transAxes,
    )

    matrix_ax.axis("off")
    first_width = 0.25
    rate_width = 0.17
    class_width = (1.0 - first_width - rate_width) / max(class_count, 1)
    matrix_table = matrix_ax.table(
        cellText=matrix_rows,
        colLabels=matrix_headers,
        colWidths=[first_width, *([class_width] * class_count), rate_width],
        cellLoc="center",
        colLoc="center",
        loc="upper left",
        bbox=[0.0, 0.04, 1.0, 0.92],
    )
    matrix_table.auto_set_font_size(False)
    matrix_table.set_fontsize(8.7)

    header_color = "#26364a"
    label_color = "#e8edf4"
    diagonal_color = "#cde8dd"
    off_diagonal_color = "#fff4f2"
    rate_color = "#edf5ff"
    body_color = "#fbfcfe"
    edge_color = "#c5ced9"
    bottom_row = class_count + 1
    rate_column = class_count + 1
    for (row_index, column_index), cell in matrix_table.get_celld().items():
        cell.set_edgecolor(edge_color)
        cell.set_linewidth(0.65)
        cell.PAD = 0.055
        if row_index == 0:
            cell.set_facecolor(header_color)
            cell.get_text().set_color("white")
            cell.get_text().set_fontweight("bold")
        elif column_index == 0:
            cell.set_facecolor(label_color)
            cell.get_text().set_color("#111827")
            cell.get_text().set_fontweight("bold")
        else:
            cell.set_facecolor(body_color)
        if 1 <= row_index <= class_count and column_index == row_index:
            cell.set_facecolor(diagonal_color)
        elif 1 <= row_index <= class_count and 1 <= column_index <= class_count:
            cell.set_facecolor(off_diagonal_color)
        if row_index == bottom_row or column_index == rate_column:
            if row_index != 0 and column_index != 0:
                cell.set_facecolor(rate_color)
            cell.get_text().set_fontsize(8.2)
        if column_index == 0:
            cell.get_text().set_ha("left")

    stats_ax.axis("off")
    stats_ax.text(
        0.0,
        0.93,
        "Overall Statistics",
        fontsize=10,
        fontweight="bold",
        ha="left",
        va="top",
        color="#111827",
    )
    stats_headers = [
        "Overall Accuracy",
        "Balanced Accuracy",
        "MCC",
        "Cohen's kappa",
        "Correctly Classified",
        "Incorrectly Classified",
    ]
    stats_values = [
        [
            _format_percent(overall_accuracy),
            _format_percent(balanced_accuracy),
            f"{matthews_corrcoef:.3f}" if np.isfinite(matthews_corrcoef) else "n/a",
            f"{kappa:.3f}" if np.isfinite(kappa) else "n/a",
            str(correct_count),
            str(incorrect_count),
        ]
    ]
    stats_table = stats_ax.table(
        cellText=stats_values,
        colLabels=stats_headers,
        colWidths=[1.0 / len(stats_headers)] * len(stats_headers),
        cellLoc="center",
        colLoc="center",
        loc="upper left",
        bbox=[0.0, 0.1, 1.0, 0.62],
    )
    stats_table.auto_set_font_size(False)
    stats_table.set_fontsize(8.2)
    for (row_index, _column_index), cell in stats_table.get_celld().items():
        cell.set_edgecolor(edge_color)
        cell.set_linewidth(0.65)
        cell.PAD = 0.045
        if row_index == 0:
            cell.set_facecolor(header_color)
            cell.get_text().set_color("white")
            cell.get_text().set_fontweight("bold")
        else:
            cell.set_facecolor(body_color)

    fig.savefig(output_dir / SCORER_VIEW_FILENAME, dpi=170, bbox_inches="tight")
    plt.close(fig)


def _write_roc_curve_points(
    output_dir: Path,
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    class_count: int,
) -> None:
    from sklearn.metrics import roc_curve

    names = _class_names(class_count)
    y_true = np.asarray(target, dtype=int)
    rows: list[pd.DataFrame] = []

    for class_index, class_name in enumerate(names):
        binary_target = (y_true == class_index).astype(int)
        if np.unique(binary_target).size < 2:
            continue
        fpr, tpr, thresholds = roc_curve(binary_target, probabilities[:, class_index])
        rows.append(
            pd.DataFrame(
                {
                    "class_code": class_index,
                    "class_name": class_name,
                    "false_positive_rate": fpr,
                    "true_positive_rate": tpr,
                    "threshold": thresholds,
                }
            )
        )

    if rows:
        pd.concat(rows, ignore_index=True).to_csv(
            output_dir / "roc_curve_points.csv", index=False
        )


def _plot_precision_recall_curves(
    output_dir: Path,
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    class_count: int,
) -> None:
    from sklearn.metrics import average_precision_score, precision_recall_curve

    plt = _import_matplotlib()
    names = _class_names(class_count)
    y_true = np.asarray(target, dtype=int)
    rows: list[pd.DataFrame] = []

    fig, ax = plt.subplots(figsize=(7, 6))
    for class_index, class_name in enumerate(names):
        binary_target = (y_true == class_index).astype(int)
        if np.unique(binary_target).size < 2:
            continue
        precision, recall, thresholds = precision_recall_curve(
            binary_target, probabilities[:, class_index]
        )
        average_precision = average_precision_score(
            binary_target, probabilities[:, class_index]
        )
        ax.plot(
            recall,
            precision,
            linewidth=1.8,
            label=f"{class_name} AP={average_precision:.3f}",
        )
        padded_thresholds = np.append(thresholds, np.nan)
        rows.append(
            pd.DataFrame(
                {
                    "class_code": class_index,
                    "class_name": class_name,
                    "recall": recall,
                    "precision": precision,
                    "threshold": padded_thresholds,
                }
            )
        )

    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_title("One-vs-rest precision-recall curves")
    if rows:
        ax.legend(loc="lower left", fontsize=8)
        pd.concat(rows, ignore_index=True).to_csv(
            output_dir / "precision_recall_curve_points.csv", index=False
        )
    fig.tight_layout()
    fig.savefig(output_dir / "precision_recall_curves.png", dpi=170)
    plt.close(fig)


def _plot_calibration_curves(
    output_dir: Path,
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    class_count: int,
) -> None:
    from sklearn.calibration import calibration_curve

    plt = _import_matplotlib()
    names = _class_names(class_count)
    y_true = np.asarray(target, dtype=int)
    rows: list[pd.DataFrame] = []

    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot(
        [0.0, 1.0],
        [0.0, 1.0],
        linestyle="--",
        color="gray",
        linewidth=1,
        label="Perfect calibration",
    )
    for class_index, class_name in enumerate(names):
        binary_target = (y_true == class_index).astype(int)
        if np.unique(binary_target).size < 2:
            continue
        fraction_positive, mean_predicted_value = calibration_curve(
            binary_target,
            probabilities[:, class_index],
            n_bins=10,
            strategy="quantile",
        )
        ax.plot(
            mean_predicted_value,
            fraction_positive,
            marker="o",
            linewidth=1.5,
            label=class_name,
        )
        rows.append(
            pd.DataFrame(
                {
                    "class_code": class_index,
                    "class_name": class_name,
                    "mean_predicted_probability": mean_predicted_value,
                    "observed_fraction": fraction_positive,
                }
            )
        )

    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel("Mean predicted probability")
    ax.set_ylabel("Observed fraction")
    ax.set_title("Calibration curves")
    ax.legend(loc="upper left", fontsize=8)
    if rows:
        pd.concat(rows, ignore_index=True).to_csv(
            output_dir / "calibration_curve_points.csv", index=False
        )
    fig.tight_layout()
    fig.savefig(output_dir / "calibration_curves.png", dpi=170)
    plt.close(fig)


def _plot_probability_distributions(
    output_dir: Path,
    target: np.ndarray,
    probabilities: np.ndarray,
    *,
    class_count: int,
) -> None:
    plt = _import_matplotlib()
    names = _class_names(class_count)
    y_true = np.asarray(target, dtype=int)

    fig, axes = plt.subplots(
        class_count, 1, figsize=(8, max(3.0, 2.6 * class_count)), sharex=True
    )
    if class_count == 1:
        axes = [axes]

    for class_index, ax in enumerate(np.ravel(axes)):
        for actual_index, actual_name in enumerate(names):
            values = probabilities[y_true == actual_index, class_index]
            if values.size == 0:
                continue
            ax.hist(values, bins=30, alpha=0.45, density=True, label=actual_name)
        ax.set_title(f"Predicted probability for {names[class_index]}")
        ax.set_ylabel("Density")
        ax.set_xlim(0.0, 1.0)
        ax.legend(fontsize=8)

    axes[-1].set_xlabel("Predicted probability")
    fig.tight_layout()
    fig.savefig(output_dir / "probability_distributions.png", dpi=170)
    plt.close(fig)


def _build_shap_explainer(
    shap_module: object,
    model: object,
    *,
    model_kind: str,
    predict_proba_fn: Callable[[np.ndarray], np.ndarray] | None,
    background: np.ndarray,
    feature_names: list[str],
) -> object:
    background_frame = pd.DataFrame(background, columns=feature_names)
    if model_kind == "tree":
        return shap_module.TreeExplainer(
            model,
            model_output="raw",
            feature_perturbation="tree_path_dependent",
        )
    if model_kind == "linear":
        return shap_module.LinearExplainer(model, background_frame)
    if model_kind == "kernel":
        if predict_proba_fn is None:
            raise ValueError("Kernel SHAP requires predict_proba_fn.")
        return shap_module.KernelExplainer(
            lambda values: predict_proba_fn(np.asarray(values, dtype=np.float32)),
            background,
        )
    return shap_module.Explainer(model, background_frame)


def _compute_shap_values(
    explainer: object,
    sample: np.ndarray,
    *,
    model_kind: str,
    kernel_nsamples: int,
    feature_names: list[str],
) -> object:
    sample_frame = pd.DataFrame(sample, columns=feature_names)
    if model_kind == "kernel":
        return explainer.shap_values(sample, nsamples=kernel_nsamples)
    return explainer(sample_frame)


def _extract_shap_arrays(shap_values: object, class_count: int) -> list[np.ndarray]:
    values = getattr(shap_values, "values", shap_values)
    if isinstance(values, list):
        arrays = [np.asarray(value, dtype=float) for value in values]
        if class_count == 2 and len(arrays) == 1:
            return [-arrays[0], arrays[0]]
        return arrays

    values_array = np.asarray(values, dtype=float)
    if values_array.ndim == 2:
        if class_count == 2:
            return [-values_array, values_array]
        return [values_array]
    if values_array.ndim != 3:
        raise ValueError(f"Unsupported SHAP value shape: {values_array.shape}")

    if values_array.shape[2] <= max(class_count, 2):
        return [values_array[:, :, index] for index in range(values_array.shape[2])]
    if values_array.shape[0] <= max(class_count, 2):
        return [values_array[index, :, :] for index in range(values_array.shape[0])]
    raise ValueError(f"Cannot infer SHAP output axis from shape: {values_array.shape}")


def _beeswarm_class_indexes(
    shap_arrays: list[np.ndarray], *, class_count: int
) -> list[int]:
    """Return the informative output classes to render as beeswarm plots."""

    if class_count == 2:
        if len(shap_arrays) < 2:
            raise ValueError("Binary SHAP output does not contain a positive class.")
        return [1]
    return list(range(min(class_count, len(shap_arrays))))


def _shap_summary_feature_frame(
    sample: np.ndarray,
    *,
    feature_names: list[str],
    categorical_feature_names: Iterable[str],
) -> pd.DataFrame:
    """Build display values while marking unordered features as categorical."""

    sample_array = np.asarray(sample)
    if sample_array.ndim != 2 or sample_array.shape[1] != len(feature_names):
        raise ValueError("SHAP sample shape does not match the feature names.")
    frame = pd.DataFrame(sample_array, columns=feature_names)
    categorical_names = _categorical_shap_feature_names(
        feature_names,
        categorical_feature_names=categorical_feature_names,
    )
    for feature_name in feature_names:
        if feature_name in categorical_names:
            frame[feature_name] = pd.Categorical(frame[feature_name])
    return frame


def _categorical_shap_feature_names(
    feature_names: Iterable[str],
    *,
    categorical_feature_names: Iterable[str],
) -> set[str]:
    """Resolve native and one-hot output names derived from categoricals."""

    categorical_sources = {str(name) for name in categorical_feature_names}
    one_hot_prefixes = tuple(f"{name}__" for name in categorical_sources)
    return {
        str(feature_name)
        for feature_name in feature_names
        if feature_name in categorical_sources
        or (one_hot_prefixes and str(feature_name).startswith(one_hot_prefixes))
    }


def save_shap_beeswarm(
    output_path: Path,
    class_values: np.ndarray,
    sample: np.ndarray,
    *,
    feature_names: list[str],
    categorical_feature_names: Iterable[str],
    class_name: str,
    max_display: int = SHAP_BEESWARM_FEATURE_COUNT,
) -> Path:
    """Save one deterministic raw-margin SHAP beeswarm for an output class."""

    if max_display <= 0:
        raise ValueError("max_display must be positive.")
    values = np.asarray(class_values, dtype=float)
    if values.ndim != 2 or values.shape != np.asarray(sample).shape:
        raise ValueError("SHAP values and feature sample must have the same 2D shape.")

    import shap

    plt = _import_matplotlib()
    categorical_names = _categorical_shap_feature_names(
        feature_names,
        categorical_feature_names=categorical_feature_names,
    )
    sample_frame = _shap_summary_feature_frame(
        sample,
        feature_names=feature_names,
        categorical_feature_names=categorical_names,
    )
    display_count = min(max_display, len(feature_names))
    shap.summary_plot(
        values,
        sample_frame,
        feature_names=feature_names,
        max_display=display_count,
        show=False,
        plot_type="dot",
        plot_size=(10.5, max(5.0, 0.36 * display_count + 1.4)),
        color_bar_label="Numerical feature value",
        rng=np.random.default_rng(SHAP_SAMPLE_RANDOM_STATE),
    )
    figure = plt.gcf()
    axis = figure.axes[0]
    axis.set_xlabel(f"SHAP value for {class_name} (raw margin)")

    top_indexes = np.argsort(np.mean(np.abs(values), axis=0))[-display_count:]
    if any(feature_names[index] in categorical_names for index in top_indexes):
        axis.scatter(
            [],
            [],
            color="#777777",
            s=18,
            label="Categorical feature (unordered)",
        )
        axis.legend(
            loc="upper left",
            bbox_to_anchor=(0.0, -0.12),
            frameon=False,
            fontsize=8,
        )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(figure)
    return output_path


def _write_shap_outputs(
    output_dir: Path,
    shap_values: object,
    shap_arrays: list[np.ndarray],
    sample: np.ndarray,
    *,
    feature_names: list[str],
    class_count: int,
    categorical_feature_names: Iterable[str] = CATEGORICAL_FEATURE_COLUMNS,
) -> None:
    plt = _import_matplotlib()
    names = _class_names(class_count)
    shap_dir = output_dir / "shap"
    shap_dir.mkdir(parents=True, exist_ok=True)
    _remove_shap_plot_outputs(shap_dir)

    stacked = np.stack([np.abs(array) for array in shap_arrays], axis=0)
    mean_abs_by_class = stacked.mean(axis=1)
    mean_abs_all = mean_abs_by_class.mean(axis=0)
    summary_frame = pd.DataFrame(
        {
            "feature": feature_names,
            "mean_abs_shap": mean_abs_all,
        }
    )
    for class_index, class_values in enumerate(mean_abs_by_class[:class_count]):
        summary_frame[
            f"mean_abs_shap_class_{class_index}_{_safe_filename(names[class_index])}"
        ] = class_values
    summary_frame = summary_frame.sort_values(
        "mean_abs_shap", ascending=False
    ).reset_index(drop=True)
    summary_frame.to_csv(shap_dir / "shap_feature_importance.csv", index=False)

    top_features = summary_frame.head(TOP_FEATURE_COUNT).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, max(5.0, 0.25 * len(top_features) + 1.5)))
    ax.barh(top_features["feature"], top_features["mean_abs_shap"], color="#4c78a8")
    ax.set_xlabel("Mean absolute SHAP value")
    ax.set_title("Global SHAP feature importance")
    fig.tight_layout()
    fig.savefig(shap_dir / "shap_global_bar.png", dpi=180)
    plt.close(fig)

    try:
        for class_index in _beeswarm_class_indexes(
            shap_arrays, class_count=class_count
        ):
            beeswarm_path = (
                shap_dir
                / f"shap_beeswarm_class_{class_index}_{_safe_filename(names[class_index])}.png"
            )
            save_shap_beeswarm(
                beeswarm_path,
                shap_arrays[class_index],
                sample,
                feature_names=feature_names,
                categorical_feature_names=categorical_feature_names,
                class_name=names[class_index],
            )
        warning_path = shap_dir / "shap_summary_plot_warning.txt"
        if warning_path.exists():
            warning_path.unlink()
    except Exception as exc:
        with open(
            shap_dir / "shap_summary_plot_warning.txt", "w", encoding="utf-8"
        ) as file:
            file.write(str(exc))

    if hasattr(shap_values, "base_values"):
        with open(
            shap_dir / "shap_base_values_shape.json", "w", encoding="utf-8"
        ) as file:
            json.dump(
                {"base_values_shape": list(np.asarray(shap_values.base_values).shape)},
                file,
                indent=2,
            )


def write_shap_analysis(
    output_dir: Path,
    *,
    model: object,
    model_kind: str,
    test_features: np.ndarray,
    test_feature_sample_target: np.ndarray | None,
    feature_names: list[str],
    class_count: int,
    categorical_feature_names: Iterable[str] = CATEGORICAL_FEATURE_COLUMNS,
    predict_proba_fn: Callable[[np.ndarray], np.ndarray] | None = None,
    train_features: np.ndarray | None = None,
    max_shap_samples: int = DEFAULT_SHAP_SAMPLE_ROWS,
    max_background_samples: int = DEFAULT_SHAP_BACKGROUND_ROWS,
    kernel_nsamples: int = DEFAULT_KERNEL_SHAP_NSAMPLES,
) -> None:
    """Write SHAP analysis with a traceable class-stratified test sample."""
    categorical_sources = tuple(str(name) for name in categorical_feature_names)
    shap_dir = output_dir / "shap"
    shap_dir.mkdir(parents=True, exist_ok=True)
    composition_path = shap_dir / SHAP_SAMPLE_COMPOSITION_FILENAME
    if max_shap_samples <= 0:
        _remove_shap_plot_outputs(shap_dir)
        composition_path.unlink(missing_ok=True)
        with open(shap_dir / "shap_status.json", "w", encoding="utf-8") as file:
            json.dump(
                {"status": "skipped", "reason": "max_shap_samples <= 0"}, file, indent=2
            )
        return

    test_feature_matrix = np.asarray(test_features, dtype=np.float32)
    if test_feature_matrix.ndim != 2:
        raise ValueError("SHAP test_features must be a two-dimensional matrix.")
    composition_path.unlink(missing_ok=True)
    if test_feature_sample_target is None:
        sample_indexes = _sample_row_indexes(
            len(test_feature_matrix), max_rows=max_shap_samples
        )
        sample_target = None
        sample_composition: dict[str, object] | None = None
    else:
        test_sample_target = np.asarray(test_feature_sample_target, dtype=np.int64)
        if test_sample_target.ndim != 1 or len(test_sample_target) != len(
            test_feature_matrix
        ):
            raise ValueError(
                "test_feature_sample_target must be one-dimensional and aligned "
                "with test_features."
            )
        sample_indexes = _stratified_sample_row_indexes(
            test_sample_target,
            max_rows=max_shap_samples,
            class_count=class_count,
        )
        sample_target = test_sample_target[sample_indexes]
        sample_composition = _shap_sample_composition(
            sample_target, class_count=class_count
        )
        with open(composition_path, "w", encoding="utf-8") as file:
            json.dump(sample_composition, file, indent=2)

    sample = test_feature_matrix[sample_indexes]

    try:
        import shap
    except ModuleNotFoundError as exc:
        _remove_shap_plot_outputs(shap_dir)
        with open(shap_dir / "shap_status.json", "w", encoding="utf-8") as file:
            json.dump(
                {
                    "status": "skipped",
                    "reason": str(exc),
                    "sample_rows": int(len(sample)),
                    "sample_class_composition": (
                        None
                        if sample_composition is None
                        else sample_composition["classes"]
                    ),
                },
                file,
                indent=2,
            )
        return

    background_source = train_features if train_features is not None else test_features
    background = _sample_rows(
        np.asarray(background_source, dtype=np.float32), max_background_samples
    )

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            explainer = _build_shap_explainer(
                shap,
                model,
                model_kind=model_kind,
                predict_proba_fn=predict_proba_fn,
                background=background,
                feature_names=feature_names,
            )
            shap_values = _compute_shap_values(
                explainer,
                sample,
                model_kind=model_kind,
                kernel_nsamples=kernel_nsamples,
                feature_names=feature_names,
            )
        shap_arrays = _extract_shap_arrays(shap_values, class_count)
        _write_shap_outputs(
            output_dir,
            shap_values,
            shap_arrays,
            sample,
            feature_names=feature_names,
            class_count=class_count,
            categorical_feature_names=categorical_sources,
        )
        with open(shap_dir / "shap_status.json", "w", encoding="utf-8") as file:
            json.dump(
                {
                    "status": "ok",
                    "model_kind": model_kind,
                    "sample_rows": int(len(sample)),
                    "background_rows": (
                        0 if model_kind == "tree" else int(len(background))
                    ),
                    "background_rows_available": (
                        int(len(background)) if model_kind == "tree" else None
                    ),
                    "feature_perturbation": (
                        "tree_path_dependent" if model_kind == "tree" else None
                    ),
                    "model_output": "raw" if model_kind == "tree" else None,
                    "beeswarm_class_indexes": _beeswarm_class_indexes(
                        shap_arrays, class_count=class_count
                    ),
                    "beeswarm_max_display": SHAP_BEESWARM_FEATURE_COUNT,
                    "beeswarm_categorical_features": sorted(
                        _categorical_shap_feature_names(
                            feature_names,
                            categorical_feature_names=categorical_sources,
                        )
                    ),
                    "kernel_nsamples": int(kernel_nsamples)
                    if model_kind == "kernel"
                    else None,
                    "sample_class_composition": (
                        None
                        if sample_composition is None
                        else sample_composition["classes"]
                    ),
                },
                file,
                indent=2,
            )
    except Exception as exc:
        _remove_shap_plot_outputs(shap_dir)
        with open(shap_dir / "shap_status.json", "w", encoding="utf-8") as file:
            json.dump(
                {
                    "status": "failed",
                    "reason": str(exc),
                    "model_kind": model_kind,
                    "sample_rows": int(len(sample)),
                    "sample_class_composition": (
                        None
                        if sample_composition is None
                        else sample_composition["classes"]
                    ),
                },
                file,
                indent=2,
            )


def run_model_analytics(
    *,
    model_name: str,
    target_name: str,
    output_dir: str | Path,
    target: np.ndarray,
    probabilities: np.ndarray,
    class_count: int,
    feature_names: list[str],
    test_features: np.ndarray,
    categorical_feature_names: Iterable[str] = CATEGORICAL_FEATURE_COLUMNS,
    test_feature_sample_target: np.ndarray | None = None,
    model: object | None = None,
    model_kind: str = "auto",
    train_features: np.ndarray | None = None,
    predict_proba_fn: Callable[[np.ndarray], np.ndarray] | None = None,
    max_shap_samples: int = DEFAULT_SHAP_SAMPLE_ROWS,
    max_background_samples: int = DEFAULT_SHAP_BACKGROUND_ROWS,
    kernel_nsamples: int = DEFAULT_KERNEL_SHAP_NSAMPLES,
    model_variant: str | None = None,
    positive_class_threshold: float | None = None,
    raw_probabilities: np.ndarray | None = None,
) -> dict[str, float | str]:
    """Run analytics using calibrated scores except for raw ranking metrics."""
    if _format_model_evaluation_label(model_name) is None:
        raise ValueError(
            "model_name must be a non-empty label for model analytics outputs."
        )
    if _format_model_evaluation_label(target_name) is None:
        raise ValueError(
            "target_name must be a non-empty target label for model analytics outputs."
        )

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    y_true = np.asarray(target, dtype=int)
    y_prob = normalize_probabilities(probabilities, class_count)
    raw_y_prob = normalize_probabilities(
        y_prob if raw_probabilities is None else raw_probabilities,
        class_count,
    )
    metrics: dict[str, float | str] = dict(
        compute_extended_metrics(
            y_true,
            y_prob,
            class_count=class_count,
            positive_class_threshold=positive_class_threshold,
        )
    )
    if class_count == 2:
        calibrated_roc_auc = float(metrics["roc_auc"])
        calibrated_average_precision = float(metrics["average_precision"])
        raw_ranking = _binary_ranking_metrics(
            y_true,
            raw_y_prob,
        )
        metrics.update(
            {
                "raw_roc_auc": raw_ranking["roc_auc"],
                "raw_average_precision": raw_ranking["average_precision"],
                "calibrated_roc_auc": calibrated_roc_auc,
                "calibrated_average_precision": calibrated_average_precision,
                "roc_auc": raw_ranking["roc_auc"],
                "average_precision": raw_ranking["average_precision"],
                "ranking_probability_source": "raw",
                "probability_metric_source": "calibrated",
            }
        )
    metrics["model_name"] = model_name
    metrics["target_name"] = target_name
    if model_variant is not None:
        metrics["model_variant"] = model_variant

    _write_metrics_and_reports(
        output_path,
        y_true,
        y_prob,
        class_count=class_count,
        metrics=metrics,
        positive_class_threshold=positive_class_threshold,
    )
    _remove_model_analysis_plot_outputs(output_path)
    _plot_scorer_view_confusion_matrix(
        output_path,
        y_true,
        y_prob,
        class_count=class_count,
        model_name=model_name,
        target_name=target_name,
        model_variant=model_variant,
        positive_class_threshold=positive_class_threshold,
    )
    _write_roc_curve_points(output_path, y_true, raw_y_prob, class_count=class_count)
    _plot_precision_recall_curves(
        output_path, y_true, raw_y_prob, class_count=class_count
    )
    _plot_calibration_curves(output_path, y_true, y_prob, class_count=class_count)
    _plot_probability_distributions(
        output_path, y_true, y_prob, class_count=class_count
    )
    _probability_frame(y_prob, class_count).describe().to_csv(
        output_path / "probability_summary.csv"
    )

    if model is not None:
        resolved_sample_target = test_feature_sample_target
        if resolved_sample_target is None and len(test_features) == len(y_true):
            resolved_sample_target = y_true
        write_shap_analysis(
            output_path,
            model=model,
            model_kind=model_kind,
            test_features=test_features,
            test_feature_sample_target=resolved_sample_target,
            feature_names=feature_names,
            class_count=class_count,
            categorical_feature_names=categorical_feature_names,
            predict_proba_fn=predict_proba_fn,
            train_features=train_features,
            max_shap_samples=max_shap_samples,
            max_background_samples=max_background_samples,
            kernel_nsamples=kernel_nsamples,
        )

    return metrics
