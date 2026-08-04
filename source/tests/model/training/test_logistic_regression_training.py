from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import model.training.logistic_regression as logistic
from model.data_io.streaming.contracts import (
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    StreamingArrayCache,
    StreamingSplit,
    StreamingSplitPlan,
)



def test_no_pegel_profile_uses_distinct_logistic_artifact_namespace() -> None:
    assert (
        logistic._resolve_logistic_model_run_name("no_pegel_baseline")
        == "logistic_regression_no_pegel_baseline"
    )


def test_build_streaming_logistic_model_uses_configured_regularization() -> None:
    model = logistic._build_streaming_logistic_model(
        penalty="elasticnet",
        alpha=0.002,
        l1_ratio=0.35,
    )

    assert model.loss == "log_loss"
    assert model.penalty == "elasticnet"
    assert model.alpha == pytest.approx(0.002)
    assert model.l1_ratio == pytest.approx(0.35)
    assert model.max_iter == 1


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"max_iter": 0}, "max_iter"),
        ({"min_epochs": 6}, "min_epochs"),
        ({"penalty": "none"}, "penalty"),
        ({"alpha": 0.0}, "alpha"),
        ({"l1_ratio": 1.1}, "l1_ratio"),
    ],
)
def test_validate_logistic_training_config_rejects_invalid_values(
    overrides: dict[str, object],
    message: str,
) -> None:
    config: dict[str, object] = {
        "max_iter": 5,
        "min_epochs": 2,
        "early_stopping_patience": 2,
        "early_stopping_min_delta": 0.0,
        "early_stopping_validation_fraction": 0.2,
        "early_stopping_metric": "log_loss",
        "penalty": "l2",
        "alpha": 1e-4,
        "l1_ratio": 0.15,
        "threshold_objective_metric": "matthews_corrcoef",
        "threshold_min_precision": 0.05,
        "threshold_min_true_positives": 5,
        "threshold_min_predicted_positives": 50,
    }
    config.update(overrides)

    with pytest.raises(ValueError, match=message):
        logistic._validate_logistic_training_config(**config)


def test_disabled_early_stopping_allows_exact_epoch_count_below_minimum() -> None:
    logistic._validate_logistic_training_config(
        max_iter=1,
        min_epochs=3,
        early_stopping_patience=2,
        early_stopping_min_delta=0.0,
        early_stopping_validation_fraction=0.2,
        early_stopping_metric="log_loss",
        penalty="l2",
        alpha=1e-4,
        l1_ratio=0.15,
        threshold_objective_metric="matthews_corrcoef",
        threshold_min_precision=0.05,
        threshold_min_true_positives=5,
        threshold_min_predicted_positives=50,
        early_stopping=False,
    )


class _FakePreprocessor:
    def get_feature_names(self) -> list[str]:
        return ["feature"]


def _patch_epoch_training(
    monkeypatch: pytest.MonkeyPatch,
    model_state: dict[str, int],
    validation_losses: tuple[float, ...],
) -> None:
    def fake_fit_epoch(**_kwargs: object) -> int:
        model_state["epoch"] += 1
        return 1

    def fake_validation_metrics(**_kwargs: object) -> dict[str, float]:
        loss = validation_losses[model_state["epoch"] - 1]
        return {
            "log_loss": loss,
            "average_precision": 0.5,
            "sample_count": 100.0,
            "positive_count": 10.0,
        }

    monkeypatch.setattr(
        logistic,
        "_fit_streaming_logistic_preprocessor",
        lambda **_kwargs: (80, _FakePreprocessor(), np.array([1.0, 2.0])),
    )
    monkeypatch.setattr(
        logistic,
        "_build_streaming_logistic_model",
        lambda **_kwargs: model_state,
    )
    monkeypatch.setattr(logistic, "_fit_one_streaming_logistic_epoch", fake_fit_epoch)
    monkeypatch.setattr(
        logistic, "_streaming_validation_metrics", fake_validation_metrics
    )


def _run_early_stopping_selection(
    tmp_path: Path,
    split_plan: StreamingSplitPlan,
    *,
    max_iter: int,
    min_epochs: int,
    patience: int,
) -> logistic.EarlyStoppingResult:
    return logistic._select_early_stopping_epochs(
        input_parquet="unused.parquet",
        target_column="target",
        split_plan=split_plan,
        train_limit=None,
        chunk_rows=100,
        max_iter=max_iter,
        min_epochs=min_epochs,
        patience=patience,
        min_delta=0.0,
        validation_fraction=0.2,
        metric_name="log_loss",
        penalty="l2",
        alpha=1e-4,
        l1_ratio=0.15,
        training_sampling_strategy=None,
        class_count=2,
        cache_dir=tmp_path / "cache",
    )


def test_early_stopping_selects_best_epoch_and_respects_patience(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validation_start = pd.Timestamp("2025-01-01 04:00:00+00:00")
    model_state = {"epoch": 0}
    _patch_epoch_training(
        monkeypatch,
        model_state,
        validation_losses=(0.8, 0.6, 0.61, 0.62, 0.63),
    )
    monkeypatch.setattr(
        logistic,
        "write_streaming_train_arrays",
        lambda **_kwargs: (tmp_path / "train.features", tmp_path / "train.target"),
    )

    def fake_write_time_window_arrays(**kwargs: object) -> StreamingArrayCache:
        assert "selection_random_state" not in kwargs
        return StreamingArrayCache(
            feature_path=tmp_path / "validation.features",
            target_path=tmp_path / "validation.target",
            row_count=100,
            feature_count=1,
        )

    monkeypatch.setattr(
        logistic,
        "write_streaming_time_window_arrays",
        fake_write_time_window_arrays,
    )
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_TIME,
        test_split=StreamingSplit(
            split_strategy=SPLIT_STRATEGY_TIME,
            split_timestamp=pd.Timestamp("2025-01-01 08:00:00+00:00"),
            purge_hours=1,
            source_row_limit=500,
        ),
        calibration_start_timestamp=pd.Timestamp("2025-01-01 06:00:00+00:00"),
        validation_start_timestamp=validation_start,
        threshold_start_timestamp=pd.Timestamp("2025-01-01 07:00:00+00:00"),
        test_start_timestamp=pd.Timestamp("2025-01-01 08:00:00+00:00"),
        purge_hours=1,
        source_row_limit=500,
    )
    result = _run_early_stopping_selection(
        tmp_path,
        split_plan,
        max_iter=8,
        min_epochs=2,
        patience=2,
    )

    assert result.selected_epochs == 2
    assert result.stopped_early is True
    assert result.validation_start_timestamp == validation_start
    assert result.validation_resources == frozenset()
    assert result.best_metric == pytest.approx(0.6)
    assert len(result.history) == 4


@dataclass(frozen=True)
class _ResourceEarlyStoppingHarness:
    result: logistic.EarlyStoppingResult
    captured_splits: list[StreamingSplit]
    train_resources: frozenset[str]
    calibration_resources: frozenset[str]
    threshold_resources: frozenset[str]
    test_resources: frozenset[str]
    resource_group_by_resource: dict[str, str]


@pytest.fixture
def resource_early_stopping_harness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> _ResourceEarlyStoppingHarness:
    model_state = {"epoch": 0}
    captured_splits: list[StreamingSplit] = []
    _patch_epoch_training(
        monkeypatch,
        model_state,
        validation_losses=(0.4, 0.5),
    )

    def fake_write_arrays(**kwargs: object) -> tuple[Path, Path]:
        split = kwargs["split"]
        assert isinstance(split, StreamingSplit)
        captured_splits.append(split)
        index = len(captured_splits)
        return (
            tmp_path / f"features_{index}.memmap",
            tmp_path / f"target_{index}.npy",
        )

    monkeypatch.setattr(logistic, "write_streaming_train_arrays", fake_write_arrays)
    monkeypatch.setattr(
        logistic,
        "_count_streaming_train_rows",
        lambda **_kwargs: 40,
    )
    monkeypatch.setattr(
        logistic,
        "write_streaming_time_window_arrays",
        lambda **_kwargs: pytest.fail("resource split used a chronological cache"),
    )

    train_resources = frozenset(f"train_{index}" for index in range(10))
    calibration_resources = frozenset({"calibration"})
    threshold_resources = frozenset({"threshold"})
    test_resources = frozenset({"test_1", "test_2"})
    resource_group_by_resource = {
        resource: f"plant_{index // 2}"
        for index, resource in enumerate(sorted(train_resources))
    }
    resource_group_by_resource.update(
        {
            "calibration": "calibration",
            "threshold": "threshold",
            "test_1": "test_1",
            "test_2": "test_2",
        }
    )
    monkeypatch.setattr(
        logistic,
        "load_resource_group_mapping",
        lambda **_kwargs: resource_group_by_resource,
    )
    monkeypatch.setattr(
        logistic,
        "load_resource_class_counts",
        lambda **_kwargs: {
            resource: {"rows": 10, "positives": 1, "negatives": 9}
            for resource in train_resources
        },
    )
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        test_split=StreamingSplit(
            split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
            test_resources=test_resources,
        ),
        train_resources=train_resources,
        calibration_resources=calibration_resources,
        threshold_resources=threshold_resources,
    )
    result = _run_early_stopping_selection(
        tmp_path,
        split_plan,
        max_iter=3,
        min_epochs=1,
        patience=1,
    )

    return _ResourceEarlyStoppingHarness(
        result=result,
        captured_splits=captured_splits,
        train_resources=train_resources,
        calibration_resources=calibration_resources,
        threshold_resources=threshold_resources,
        test_resources=test_resources,
        resource_group_by_resource=resource_group_by_resource,
    )


def test_resource_early_stopping_selects_held_out_training_resources(
    resource_early_stopping_harness: _ResourceEarlyStoppingHarness,
) -> None:
    result = resource_early_stopping_harness.result

    assert result.selected_epochs == 1
    assert result.stopped_early is True
    assert result.validation_start_timestamp is None
    assert len(result.validation_resources) == 2
    assert result.validation_resources < resource_early_stopping_harness.train_resources


def test_resource_early_stopping_uses_disjoint_resource_groups(
    resource_early_stopping_harness: _ResourceEarlyStoppingHarness,
) -> None:
    harness = resource_early_stopping_harness
    result = harness.result
    assert len(harness.captured_splits) == 2
    all_resources = (
        harness.train_resources
        | harness.calibration_resources
        | harness.threshold_resources
        | harness.test_resources
    )
    selection_train_resources = (
        all_resources - harness.captured_splits[0].test_resources
    )
    validation_train_resources = (
        all_resources - harness.captured_splits[1].test_resources
    )
    assert (
        selection_train_resources
        == harness.train_resources - result.validation_resources
    )
    assert validation_train_resources == result.validation_resources
    selection_groups = {
        harness.resource_group_by_resource[resource]
        for resource in selection_train_resources
    }
    validation_groups = {
        harness.resource_group_by_resource[resource]
        for resource in validation_train_resources
    }
    assert selection_groups.isdisjoint(validation_groups)


def test_logistic_run_manifest_binds_all_required_primary_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_root = tmp_path / "default"
    model_path = run_root / "model" / "logistic_regression_model.joblib"
    output_dir = run_root / "analysis"
    model_path.parent.mkdir(parents=True)
    output_dir.mkdir(parents=True)
    model_path.write_bytes(b"committed logistic model")
    for filename in (
        "test_predictions.parquet",
        "metrics.json",
        "metrics.csv",
        "classification_report.json",
        "probability_calibration.json",
        "threshold_selection.json",
        "coefficients.csv",
        "early_stopping.json",
        "early_stopping.csv",
    ):
        (output_dir / filename).write_bytes(f"artifact:{filename}".encode())
    fixed_evaluation_dir = run_root / "evaluations" / "threshold_0_5"
    fixed_evaluation_dir.mkdir(parents=True)
    for filename in (
        "metrics.json",
        "metrics.csv",
        "classification_report.json",
        "probability_calibration.json",
        "threshold_control.json",
    ):
        (fixed_evaluation_dir / filename).write_bytes(
            f"fixed:{filename}".encode()
        )
    monkeypatch.setattr(logistic, "new_run_id", lambda: "2" * 32)

    manifest_path = logistic._publish_logistic_run_generation(
        model_path=model_path,
        output_dir=output_dir,
        input_batch=None,
        target_column="new_unplanned_outage_start_next_0_1h",
        split_strategy=SPLIT_STRATEGY_TIME,
        information_set="known_at_t",
        model_type="smard",
        run_variant="default",
    )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert set(manifest["artifacts"]) == {
        "model_bundle",
        "test_predictions",
        "metrics_json",
        "metrics_csv",
        "classification_report_json",
        "probability_calibration_json",
        "threshold_selection_json",
        "coefficients_csv",
        "early_stopping_json",
        "early_stopping_csv",
        "fixed_threshold_metrics_json",
        "fixed_threshold_metrics_csv",
        "fixed_threshold_classification_report_json",
        "fixed_threshold_probability_calibration_json",
        "fixed_threshold_control_json",
    }
    assert manifest["context"]["family"] == "analytics_logistic_regression"
    assert manifest["context"]["profile"] == "smard"
    assert manifest["context"]["run_variant"] == "default"


def test_logistic_run_label_matches_downsampling_mode() -> None:
    assert (
        logistic.resolve_logistic_run_label(
            run_label=None,
            downsampled=False,
        )
        is None
    )
    assert logistic.resolve_logistic_run_label(
        run_label=None,
        downsampled=True,
    ) == logistic.DOWNSAMPLED_RUN_LABEL
    assert logistic.resolve_logistic_run_label(
        run_label=logistic.DOWNSAMPLED_RUN_LABEL,
        downsampled=True,
    ) == logistic.DOWNSAMPLED_RUN_LABEL

    with pytest.raises(ValueError, match="set downsampled=True"):
        logistic.resolve_logistic_run_label(
            run_label=logistic.DOWNSAMPLED_RUN_LABEL,
            downsampled=False,
        )
    with pytest.raises(ValueError, match="different run_label"):
        logistic.resolve_logistic_run_label(
            run_label="optuna",
            downsampled=True,
        )
