"""Public metrics, calibration, threshold, and reporting utilities."""

from model.evaluation import binary_decision
from model.evaluation.binary_decision import (
    BinaryProbabilityCalibrator,
    apply_probability_calibration,
    fit_binary_probability_calibrator,
)
from model.evaluation.calibration_comparison import (
    CalibrationComparisonResult,
    calibration_comparison_artifact_paths,
    write_probability_calibration_comparison,
)
from model.evaluation.fixed_threshold import (
    FixedThresholdEvaluationResult,
    fixed_threshold_artifact_paths,
    write_fixed_threshold_evaluation,
)
from model.evaluation.grid_summary import write_grid_summary
from model.evaluation.metrics import (
    compute_classification_metrics,
    normalize_probabilities,
    prediction_to_labels,
    summarize_result,
)
from model.evaluation.probability_calibration import (
    fit_streaming_probability_calibrator,
    streaming_partition_metadata,
)
from model.evaluation.reporting import (
    build_model_variant_label,
    compute_extended_metrics,
    run_model_analytics,
    write_test_predictions,
)

__all__ = [
    "BinaryProbabilityCalibrator",
    "CalibrationComparisonResult",
    "FixedThresholdEvaluationResult",
    "apply_probability_calibration",
    "binary_decision",
    "build_model_variant_label",
    "calibration_comparison_artifact_paths",
    "compute_classification_metrics",
    "compute_extended_metrics",
    "fit_binary_probability_calibrator",
    "fit_streaming_probability_calibrator",
    "fixed_threshold_artifact_paths",
    "normalize_probabilities",
    "prediction_to_labels",
    "run_model_analytics",
    "streaming_partition_metadata",
    "summarize_result",
    "write_fixed_threshold_evaluation",
    "write_grid_summary",
    "write_probability_calibration_comparison",
    "write_test_predictions",
]
