"""Shared probability calibration and decision-threshold workflow."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
import gc

import numpy as np
import pandas as pd

from model.data_io.streaming.contracts import (
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    StreamingSplitPlan,
)
from model.evaluation import binary_decision


BinaryProbabilityCalibrator = binary_decision.BinaryProbabilityCalibrator


def streaming_partition_metadata(
    *,
    split_plan: StreamingSplitPlan | None = None,
    calibration_start_timestamp: pd.Timestamp | None = None,
    threshold_start_timestamp: pd.Timestamp | None = None,
    test_start_timestamp: pd.Timestamp | None = None,
) -> dict[str, float | str]:
    """Describe chronological or resource-based held-out partitions."""

    split_strategy = (
        split_plan.split_strategy if split_plan is not None else SPLIT_STRATEGY_TIME
    )
    metadata: dict[str, float | str] = {"split_strategy": split_strategy}
    if split_plan is not None and split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        metadata.update(
            {
                "train_resource_count": float(len(split_plan.train_resources)),
                "calibration_resource_count": float(
                    len(split_plan.calibration_resources)
                ),
                "threshold_resource_count": float(len(split_plan.threshold_resources)),
                "test_resource_count": float(len(split_plan.test_split.test_resources)),
            }
        )
        return metadata

    metadata.update(
        {
            "calibration_start_timestamp": str(calibration_start_timestamp),
            "threshold_start_timestamp": str(threshold_start_timestamp),
            "test_start_timestamp": str(test_start_timestamp),
        }
    )
    return metadata


def fit_streaming_probability_calibrator(
    *,
    target_column: str,
    calibration_target: np.ndarray,
    raw_calibration_probabilities: np.ndarray,
    threshold_target: np.ndarray,
    raw_threshold_probabilities: np.ndarray,
    class_count: int,
    output_dir: Path,
    partition_metadata: Mapping[str, float | str],
    device_type: str,
    objective_metric: str,
    min_precision: float,
    min_true_positives: int,
    min_predicted_positives: int,
    method: str = binary_decision.DEFAULT_PROBABILITY_CALIBRATION_METHOD,
    fallback_threshold: float | None = None,
    include_partition_metadata_on_failure: bool = True,
    include_partition_metadata_in_threshold: bool = True,
) -> tuple[BinaryProbabilityCalibrator | None, float | None]:
    """Fit calibration and select a threshold on separate held-out blocks."""

    if class_count != 2:
        raise ValueError(
            "Probability calibration is required and currently supports binary targets only."
        )
    calibrator, calibration_metrics = binary_decision.fit_binary_probability_calibrator(
        calibration_target,
        raw_calibration_probabilities,
        method=method,
    )
    if include_partition_metadata_on_failure:
        calibration_metrics.update(partition_metadata)
    if calibrator is None:
        binary_decision.save_probability_calibration(
            output_dir,
            calibrator=None,
            metrics=calibration_metrics,
            decision_threshold=None,
        )
        raise ValueError(
            f"Probability calibration is required for {target_column}, but the "
            "calibration block does not contain enough positive and negative rows."
        )

    threshold_probabilities = binary_decision.apply_probability_calibration(
        raw_threshold_probabilities,
        calibrator,
        class_count=class_count,
    )
    selected_threshold, threshold_metrics = binary_decision._threshold_selection_metrics(
        threshold_target,
        threshold_probabilities,
        objective_metric=objective_metric,
        min_precision=min_precision,
        min_true_positives=min_true_positives,
        min_predicted_positives=min_predicted_positives,
    )
    fallback_used = selected_threshold is None and fallback_threshold is not None
    if fallback_used:
        selected_threshold = fallback_threshold
    if fallback_threshold is not None:
        threshold_metrics["threshold_fallback_used"] = float(fallback_used)
        threshold_metrics["decision_threshold"] = float(selected_threshold)

    threshold_output_metrics = dict(threshold_metrics)
    if include_partition_metadata_in_threshold:
        threshold_output_metrics.update(partition_metadata)
    calibration_metrics.update(threshold_metrics)
    calibration_metrics.update(partition_metadata)
    binary_decision._save_threshold_selection(
        output_dir,
        objective_metric=objective_metric,
        decision_threshold=selected_threshold,
        metrics=threshold_output_metrics,
        requested_device_type=device_type,
        effective_device_type=device_type,
    )
    binary_decision.save_probability_calibration(
        output_dir,
        calibrator=calibrator,
        metrics=calibration_metrics,
        decision_threshold=selected_threshold,
    )
    print(
        f"Probability calibration ({method}) for {target_column}: "
        f"applied=True, threshold={selected_threshold}"
    )
    del (
        calibration_target,
        raw_calibration_probabilities,
        threshold_target,
        raw_threshold_probabilities,
        threshold_probabilities,
    )
    gc.collect()
    return calibrator, selected_threshold
