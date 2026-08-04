"""In-run evaluation of calibrated binary probabilities at a fixed threshold."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path

import numpy as np

from model.data_io.preprocessing import get_target_class_count
from model.evaluation.reporting import run_model_analytics
from model.output_paths import (
    fixed_threshold_evaluation_dir,
    fixed_threshold_run_variant,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DECISION_THRESHOLD = 0.5
FIXED_THRESHOLD_ARTIFACT_FILENAMES = {
    "fixed_threshold_metrics_json": "metrics.json",
    "fixed_threshold_metrics_csv": "metrics.csv",
    "fixed_threshold_classification_report_json": "classification_report.json",
    "fixed_threshold_probability_calibration_json": "probability_calibration.json",
    "fixed_threshold_control_json": "threshold_control.json",
}


@dataclass(frozen=True)
class FixedThresholdEvaluationResult:
    """Compact metadata for one fixed-threshold sibling evaluation."""

    target_column: str
    target_slug: str
    model_name: str
    source_model_variant: str | None
    source_run_variant: str
    output_run_variant: str
    source_analysis_dir: str
    source_probability_calibration_path: str | None
    output_analysis_dir: str
    probability_calibration_applied: bool
    source_selected_decision_threshold: float | None
    n_samples: int
    n_classes: int
    average_precision: float
    roc_auc: float
    precision_class_1: float
    recall_class_1: float
    f1_class_1: float
    support_class_1: int
    balanced_accuracy: float
    matthews_corrcoef: float
    cohen_kappa: float
    positive_class_threshold: float


def _relative_path_label(path: Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def _validate_threshold(threshold: float) -> float:
    value = float(threshold)
    if not 0.0 <= value <= 1.0:
        raise ValueError("threshold must be between 0.0 and 1.0.")
    return value


def fixed_threshold_artifact_paths(
    source_analysis_dir: Path,
) -> dict[str, Path]:
    """Return manifest roles for the fixed-threshold control of one fit."""

    evaluation_dir = fixed_threshold_evaluation_dir(source_analysis_dir)
    paths = {
        role: evaluation_dir / filename
        for role, filename in FIXED_THRESHOLD_ARTIFACT_FILENAMES.items()
    }
    return paths


def _load_probability_calibration(
    source_analysis_dir: Path,
    *,
    require_calibrated_probabilities: bool,
) -> tuple[dict[str, object], Path | None]:
    calibration_path = source_analysis_dir / "probability_calibration.json"
    if not calibration_path.exists():
        if require_calibrated_probabilities:
            raise FileNotFoundError(
                f"A calibrated threshold comparison requires {calibration_path}."
            )
        return {}, None

    with calibration_path.open(encoding="utf-8") as file:
        metadata = json.load(file)
    if not isinstance(metadata, dict):
        raise ValueError(
            f"Probability calibration metadata must be a JSON object: {calibration_path}"
        )
    if require_calibrated_probabilities and metadata.get("applied") is not True:
        raise RuntimeError(
            "Probability calibration was not applied; refusing to write an "
            f"uncalibrated fixed-threshold control from {calibration_path}."
        )
    return metadata, calibration_path


def _write_control_calibration_metadata(
    output_analysis_dir: Path,
    *,
    source_metadata: dict[str, object],
    source_path: Path | None,
    source_run_variant: str,
    positive_class_threshold: float,
) -> None:
    if source_path is None:
        return

    output_metadata = dict(source_metadata)
    output_metadata.update(
        {
            "source_decision_threshold": source_metadata.get("decision_threshold"),
            "decision_threshold": float(positive_class_threshold),
            "source_run_variant": source_run_variant,
            "source_probability_calibration_path": _relative_path_label(source_path),
            "fixed_threshold_control": True,
        }
    )
    with (output_analysis_dir / "probability_calibration.json").open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(output_metadata, file, indent=2)


def write_fixed_threshold_evaluation(
    source_analysis_dir: Path,
    *,
    target_column: str,
    target: np.ndarray,
    probabilities: np.ndarray,
    raw_probabilities: np.ndarray,
    model_name: str,
    source_model_variant: str | None,
    output_run_variant: str | None = None,
    positive_class_threshold: float = DEFAULT_DECISION_THRESHOLD,
    require_calibrated_probabilities: bool = True,
) -> FixedThresholdEvaluationResult:
    """Evaluate one trained model at a fixed threshold without persisting rows."""

    threshold = _validate_threshold(positive_class_threshold)
    if threshold != DEFAULT_DECISION_THRESHOLD:
        raise ValueError(
            "positive_class_threshold must be 0.5 for the threshold_0_5 control."
        )
    source_analysis_dir = Path(source_analysis_dir)
    source_run_dir = source_analysis_dir.parent
    source_run_variant = source_run_dir.name
    resolved_output_run_variant = fixed_threshold_run_variant(source_run_variant)
    if (
        output_run_variant is not None
        and output_run_variant != resolved_output_run_variant
    ):
        raise ValueError(
            "output_run_variant must match the fixed threshold control identity "
            f"{resolved_output_run_variant!r}."
        )

    calibration_metadata, calibration_path = _load_probability_calibration(
        source_analysis_dir,
        require_calibrated_probabilities=require_calibrated_probabilities,
    )
    target_dir = source_run_dir.parent
    output_analysis_dir = fixed_threshold_evaluation_dir(source_analysis_dir)
    output_analysis_dir.mkdir(parents=True, exist_ok=True)
    for stale_artifact in (
        "probability_calibration.json",
        "threshold_control.json",
    ):
        (output_analysis_dir / stale_artifact).unlink(missing_ok=True)

    class_count = get_target_class_count(target_column)
    if class_count != 2:
        raise ValueError("A fixed positive-class threshold requires a binary target.")
    fixed_variant_label = f"Fixed threshold {threshold:g}"
    model_variant = (
        f"{source_model_variant}, {fixed_variant_label}"
        if source_model_variant
        else fixed_variant_label
    )
    metrics = run_model_analytics(
        model_name=model_name,
        target_name=target_column,
        output_dir=output_analysis_dir,
        target=target,
        probabilities=probabilities,
        raw_probabilities=raw_probabilities,
        class_count=class_count,
        feature_names=[],
        test_features=np.empty((0, 0), dtype=float),
        model=None,
        model_variant=model_variant,
        positive_class_threshold=threshold,
    )
    _write_control_calibration_metadata(
        output_analysis_dir,
        source_metadata=calibration_metadata,
        source_path=calibration_path,
        source_run_variant=source_run_variant,
        positive_class_threshold=threshold,
    )

    source_threshold_value = calibration_metadata.get("decision_threshold")
    source_selected_decision_threshold = (
        float(source_threshold_value)
        if isinstance(source_threshold_value, (float, int))
        else None
    )
    result = FixedThresholdEvaluationResult(
        target_column=target_column,
        target_slug=target_dir.name,
        model_name=model_name,
        source_model_variant=source_model_variant,
        source_run_variant=source_run_variant,
        output_run_variant=resolved_output_run_variant,
        source_analysis_dir=_relative_path_label(source_analysis_dir),
        source_probability_calibration_path=(
            _relative_path_label(calibration_path)
            if calibration_path is not None
            else None
        ),
        output_analysis_dir=_relative_path_label(output_analysis_dir),
        probability_calibration_applied=calibration_metadata.get("applied") is True,
        source_selected_decision_threshold=source_selected_decision_threshold,
        n_samples=int(metrics["n_samples"]),
        n_classes=int(metrics["n_classes"]),
        average_precision=float(metrics.get("average_precision", float("nan"))),
        roc_auc=float(metrics.get("roc_auc", float("nan"))),
        precision_class_1=float(metrics.get("precision_class_1", float("nan"))),
        recall_class_1=float(metrics.get("recall_class_1", float("nan"))),
        f1_class_1=float(metrics.get("f1_class_1", float("nan"))),
        support_class_1=int(metrics.get("support_class_1", 0.0)),
        balanced_accuracy=float(metrics.get("balanced_accuracy", float("nan"))),
        matthews_corrcoef=float(metrics["matthews_corrcoef"]),
        cohen_kappa=float(metrics.get("cohen_kappa", float("nan"))),
        positive_class_threshold=threshold,
    )
    with (output_analysis_dir / "threshold_control.json").open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(asdict(result), file, indent=2)
    return result
