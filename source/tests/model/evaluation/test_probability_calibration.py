from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from model.data_io.streaming.contracts import (
    SPLIT_STRATEGY_RESOURCE_EIC,
    StreamingSplit,
    StreamingSplitPlan,
)
from model.evaluation.binary_decision import (
    apply_probability_calibration,
    fit_binary_probability_calibrator,
)
from model.evaluation.probability_calibration import (
    fit_streaming_probability_calibrator,
    streaming_partition_metadata,
)


def _binary_probabilities(positive_probability: np.ndarray) -> np.ndarray:
    positive = np.asarray(positive_probability, dtype=float)
    return np.column_stack([1.0 - positive, positive])


def _supported_sigmoid_sample() -> tuple[np.ndarray, np.ndarray]:
    positive_probability = np.linspace(0.02, 0.98, 100, dtype=float)
    target = (positive_probability >= 0.5).astype(np.int32)
    return target, _binary_probabilities(positive_probability)


def test_isotonic_probability_calibration_is_monotonic_and_clipped() -> None:
    positive_probability = np.repeat([0.1, 0.3, 0.6, 0.9], 20)
    target = np.concatenate(
        [
            np.zeros(20, dtype=np.int32),
            np.concatenate(
                [np.ones(5, dtype=np.int32), np.zeros(15, dtype=np.int32)]
            ),
            np.concatenate(
                [np.ones(15, dtype=np.int32), np.zeros(5, dtype=np.int32)]
            ),
            np.ones(20, dtype=np.int32),
        ]
    )

    calibrator, metrics = fit_binary_probability_calibrator(
        target,
        _binary_probabilities(positive_probability),
        method="isotonic",
    )

    assert calibrator is not None
    assert calibrator.method == "isotonic"
    assert metrics["calibration_method"] == "isotonic"
    query_positive = np.linspace(0.0, 1.0, 21)
    calibrated = apply_probability_calibration(
        _binary_probabilities(query_positive),
        calibrator,
        class_count=2,
    )
    assert np.all(np.diff(calibrated[:, 1]) >= 0.0)
    assert calibrated[0, 1] == pytest.approx(0.0)
    assert calibrated[-1, 1] == pytest.approx(1.0)
    np.testing.assert_allclose(calibrated.sum(axis=1), 1.0)


def test_sigmoid_probability_calibration_is_finite_monotonic_and_normalized() -> None:
    target, probabilities = _supported_sigmoid_sample()

    calibrator, metrics = fit_binary_probability_calibrator(
        target,
        probabilities,
        method="sigmoid",
    )

    assert calibrator is not None
    assert calibrator.method == "sigmoid"
    assert metrics["calibration_method"] == "sigmoid"
    assert metrics["calibration_sigmoid_regularization"] == "none"
    assert metrics["calibration_sigmoid_target_smoothing"] == "platt"
    query_positive = np.linspace(0.0, 1.0, 101)
    calibrated = apply_probability_calibration(
        _binary_probabilities(query_positive),
        calibrator,
        class_count=2,
    )
    assert np.isfinite(calibrated).all()
    assert np.all((calibrated >= 0.0) & (calibrated <= 1.0))
    assert np.all(np.diff(calibrated[:, 1]) >= 0.0)
    assert calibrated[-1, 1] > calibrated[0, 1]
    np.testing.assert_allclose(calibrated.sum(axis=1), 1.0)


def test_probability_calibration_rejects_unknown_method() -> None:
    target, probabilities = _supported_sigmoid_sample()

    with pytest.raises(ValueError, match="method must be one of: isotonic, sigmoid"):
        fit_binary_probability_calibrator(
            target,
            probabilities,
            method="unknown",
        )


@pytest.mark.parametrize("method", ("isotonic", "sigmoid"))
def test_probability_calibration_minimum_counts_apply_to_every_method(
    method: str,
) -> None:
    target = np.concatenate(
        [np.zeros(20, dtype=np.int32), np.ones(19, dtype=np.int32)]
    )
    positive_probability = np.linspace(0.05, 0.95, len(target))

    calibrator, metrics = fit_binary_probability_calibrator(
        target,
        _binary_probabilities(positive_probability),
        method=method,
    )

    assert calibrator is None
    assert metrics["calibration_method"] == method
    assert metrics["calibration_positive_count"] == 19.0
    assert metrics["calibration_negative_count"] == 20.0
    assert metrics["calibration_applied"] == 0.0


def test_sigmoid_probability_calibrator_survives_joblib_round_trip(
    tmp_path: Path,
) -> None:
    target, probabilities = _supported_sigmoid_sample()
    calibrator, _metrics = fit_binary_probability_calibrator(
        target,
        probabilities,
        method="sigmoid",
    )
    assert calibrator is not None
    expected = apply_probability_calibration(
        probabilities,
        calibrator,
        class_count=2,
    )

    artifact_path = tmp_path / "sigmoid_calibrator.joblib"
    joblib.dump(calibrator, artifact_path)
    restored = joblib.load(artifact_path)
    actual = apply_probability_calibration(
        probabilities,
        restored,
        class_count=2,
    )

    assert restored.method == "sigmoid"
    np.testing.assert_allclose(actual, expected, rtol=0.0, atol=0.0)


def test_streaming_sigmoid_calibration_persists_method_and_parameters(
    tmp_path: Path,
) -> None:
    calibration_target, calibration_probabilities = _supported_sigmoid_sample()
    threshold_positive = np.linspace(0.03, 0.97, 80)
    threshold_target = (threshold_positive >= 0.55).astype(np.int32)

    calibrator, threshold = fit_streaming_probability_calibrator(
        target_column="target",
        calibration_target=calibration_target,
        raw_calibration_probabilities=calibration_probabilities,
        threshold_target=threshold_target,
        raw_threshold_probabilities=_binary_probabilities(threshold_positive),
        class_count=2,
        output_dir=tmp_path,
        partition_metadata=streaming_partition_metadata(
            calibration_start_timestamp=pd.Timestamp("2025-01-01 06:00:00+00:00"),
            threshold_start_timestamp=pd.Timestamp("2025-01-01 07:00:00+00:00"),
            test_start_timestamp=pd.Timestamp("2025-01-01 08:00:00+00:00"),
        ),
        device_type="cpu",
        objective_metric="matthews_corrcoef",
        min_precision=0.0,
        min_true_positives=0,
        min_predicted_positives=0,
        method="sigmoid",
    )

    assert calibrator is not None
    assert threshold is not None
    metadata = json.loads(
        (tmp_path / "probability_calibration.json").read_text(encoding="utf-8")
    )
    parameters = metadata["sigmoid_parameters"]
    metrics = metadata["metrics"]
    assert metadata["applied"] is True
    assert metadata["method"] == "sigmoid"
    assert parameters["solver"] == "lbfgs"
    assert parameters["regularization"] == "none"
    assert parameters["target_smoothing"] == "platt"
    assert np.isfinite(parameters["coefficient"])
    assert np.isfinite(parameters["intercept"])
    assert parameters["coefficient"] > 0.0
    assert metrics["calibration_method"] == "sigmoid"
    assert metrics["calibration_sigmoid_coefficient"] == pytest.approx(
        parameters["coefficient"]
    )
    assert metrics["calibration_sigmoid_intercept"] == pytest.approx(
        parameters["intercept"]
    )


def test_probability_calibration_requires_both_classes(tmp_path: Path) -> None:
    calibration_target = np.array([0, 0, 0, 1], dtype=np.int32)
    calibration_positive = np.array([0.1, 0.2, 0.3, 0.8], dtype=float)
    threshold_target = np.tile(np.array([0, 1], dtype=np.int32), 10)
    threshold_positive = np.where(threshold_target == 1, 0.7, 0.3)
    partition_metadata = streaming_partition_metadata(
        calibration_start_timestamp=pd.Timestamp("2025-01-01 06:00:00+00:00"),
        threshold_start_timestamp=pd.Timestamp("2025-01-01 07:00:00+00:00"),
        test_start_timestamp=pd.Timestamp("2025-01-01 08:00:00+00:00"),
    )

    with pytest.raises(ValueError, match="Probability calibration is required"):
        fit_streaming_probability_calibrator(
            target_column="target",
            calibration_target=calibration_target,
            raw_calibration_probabilities=np.column_stack(
                [1.0 - calibration_positive, calibration_positive]
            ),
            threshold_target=threshold_target,
            raw_threshold_probabilities=np.column_stack(
                [1.0 - threshold_positive, threshold_positive]
            ),
            class_count=2,
            output_dir=tmp_path,
            partition_metadata=partition_metadata,
            device_type="cpu",
            objective_metric="matthews_corrcoef",
            min_precision=0.0,
            min_true_positives=0,
            min_predicted_positives=0,
        )

    calibration_metadata = json.loads(
        (tmp_path / "probability_calibration.json").read_text(encoding="utf-8")
    )
    assert calibration_metadata["applied"] is False
    assert calibration_metadata["decision_threshold"] is None
    assert calibration_metadata["metrics"]["split_strategy"] == "time"
    assert not (tmp_path / "threshold_selection.json").exists()


def test_probability_calibration_keeps_time_partitions_separate(
    tmp_path: Path,
) -> None:
    calibration_start = pd.Timestamp("2025-01-01 06:00:00+00:00")
    threshold_start = pd.Timestamp("2025-01-01 07:00:00+00:00")
    test_start = pd.Timestamp("2025-01-01 08:00:00+00:00")
    calibration_target = np.tile(np.array([0, 1], dtype=np.int32), 40)
    calibration_positive = np.where(calibration_target == 1, 0.75, 0.25)
    threshold_target = np.tile(np.array([0, 1], dtype=np.int32), 30)
    threshold_positive = np.where(threshold_target == 1, 0.7, 0.3)

    calibrator, threshold = fit_streaming_probability_calibrator(
        target_column="target",
        calibration_target=calibration_target,
        raw_calibration_probabilities=np.column_stack(
            [1.0 - calibration_positive, calibration_positive]
        ),
        threshold_target=threshold_target,
        raw_threshold_probabilities=np.column_stack(
            [1.0 - threshold_positive, threshold_positive]
        ),
        class_count=2,
        output_dir=tmp_path,
        partition_metadata=streaming_partition_metadata(
            calibration_start_timestamp=calibration_start,
            threshold_start_timestamp=threshold_start,
            test_start_timestamp=test_start,
        ),
        device_type="cpu",
        objective_metric="matthews_corrcoef",
        min_precision=0.0,
        min_true_positives=0,
        min_predicted_positives=0,
    )

    assert calibrator is not None
    assert threshold is not None
    assert 0.0 <= threshold <= 1.0
    calibration_metadata = json.loads(
        (tmp_path / "probability_calibration.json").read_text(encoding="utf-8")
    )
    threshold_metadata = json.loads(
        (tmp_path / "threshold_selection.json").read_text(encoding="utf-8")
    )
    metrics = calibration_metadata["metrics"]
    assert calibration_metadata["applied"] is True
    assert calibration_metadata["method"] == "isotonic"
    assert "sigmoid_parameters" not in calibration_metadata
    assert calibration_metadata["decision_threshold"] == pytest.approx(threshold)
    assert threshold_metadata["decision_threshold"] == pytest.approx(threshold)
    assert metrics["calibration_start_timestamp"] == str(calibration_start)
    assert metrics["threshold_start_timestamp"] == str(threshold_start)
    assert metrics["test_start_timestamp"] == str(test_start)


def test_probability_calibration_records_resource_partitions(tmp_path: Path) -> None:
    calibration_target = np.tile(np.array([0, 1], dtype=np.int32), 40)
    calibration_positive = np.where(calibration_target == 1, 0.75, 0.25)
    threshold_target = np.tile(np.array([0, 1], dtype=np.int32), 30)
    threshold_positive = np.where(threshold_target == 1, 0.7, 0.3)
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        test_split=StreamingSplit(
            split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
            test_resources=frozenset({"test_1", "test_2"}),
        ),
        train_resources=frozenset({"train_1", "train_2", "train_3"}),
        calibration_resources=frozenset({"calibration_1"}),
        threshold_resources=frozenset({"threshold_1"}),
    )

    calibrator, threshold = fit_streaming_probability_calibrator(
        target_column="target",
        calibration_target=calibration_target,
        raw_calibration_probabilities=np.column_stack(
            [1.0 - calibration_positive, calibration_positive]
        ),
        threshold_target=threshold_target,
        raw_threshold_probabilities=np.column_stack(
            [1.0 - threshold_positive, threshold_positive]
        ),
        class_count=2,
        output_dir=tmp_path,
        partition_metadata=streaming_partition_metadata(split_plan=split_plan),
        device_type="cpu",
        objective_metric="matthews_corrcoef",
        min_precision=0.0,
        min_true_positives=0,
        min_predicted_positives=0,
    )

    assert calibrator is not None
    assert threshold is not None
    calibration_metadata = json.loads(
        (tmp_path / "probability_calibration.json").read_text(encoding="utf-8")
    )
    metrics = calibration_metadata["metrics"]
    assert calibration_metadata["applied"] is True
    assert metrics["split_strategy"] == "resource_eic"
    assert metrics["train_resource_count"] == 3.0
    assert metrics["calibration_resource_count"] == 1.0
    assert metrics["threshold_resource_count"] == 1.0
    assert metrics["test_resource_count"] == 2.0
