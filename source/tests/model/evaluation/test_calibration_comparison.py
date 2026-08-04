from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace

import joblib
import numpy as np
import pandas as pd
import pytest

from model.artifact_contract import input_file_signature
from model.data_io.streaming.contracts import (
    SPLIT_STRATEGY_TIME,
    StreamingHeldoutPredictions,
    StreamingSplit,
    StreamingSplitPlan,
    serialize_streaming_split_plan,
)
from model.evaluation import binary_decision
from model.evaluation import calibration_comparison
from model.output_paths import ModelRunLayout
from model.run_generation_contract import RunGenerationContext, publish_run_generation
from model.training import lightgbm, lightgbm_cli


def _binary_probabilities(positive: np.ndarray) -> np.ndarray:
    return np.column_stack([1.0 - positive, positive])


def _comparison_arrays() -> dict[str, np.ndarray]:
    calibration_target = np.tile(np.array([0, 1], dtype=np.int32), 60)
    threshold_target = np.tile(np.array([0, 1], dtype=np.int32), 50)
    test_target = np.tile(np.array([0, 1], dtype=np.int32), 70)
    calibration_positive = np.where(calibration_target == 1, 0.62, 0.18)
    threshold_positive = np.where(threshold_target == 1, 0.58, 0.22)
    test_positive = np.where(test_target == 1, 0.60, 0.20)
    return {
        "calibration_target": calibration_target,
        "raw_calibration_probabilities": _binary_probabilities(
            calibration_positive
        ),
        "threshold_target": threshold_target,
        "raw_threshold_probabilities": _binary_probabilities(threshold_positive),
        "test_target": test_target,
        "raw_test_probabilities": _binary_probabilities(test_positive),
    }


def test_comparison_fits_both_methods_on_shared_partitions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_analysis_dir = tmp_path / "default" / "analysis"
    source_analysis_dir.mkdir(parents=True)
    primary_sentinel = source_analysis_dir / "probability_calibration.json"
    primary_sentinel.write_text('{"method": "isotonic"}', encoding="utf-8")
    monkeypatch.setattr(
        calibration_comparison,
        "_write_calibration_plot",
        lambda _points, path: path.write_bytes(b"\x89PNG\r\n\x1a\nplot"),
    )

    result = calibration_comparison.write_probability_calibration_comparison(
        source_analysis_dir,
        target_column="target",
        **_comparison_arrays(),
        partition_metadata={"split_strategy": "time"},
        device_type="cpu",
        objective_metric="matthews_corrcoef",
        min_precision=0.0,
        min_true_positives=0,
        min_predicted_positives=0,
        source_context={
            "model_family": "analytics_lightgbm",
            "model_profile": "baseline",
            "model_name": "lightgbm",
            "information_set": "known_at_t",
            "split_strategy": "time",
            "run_label": None,
            "optuna_trials": 0,
            "source_mode": "fresh_fit_shared_heldout_predictions",
        },
    )

    assert tuple(result.metrics) == ("isotonic", "sigmoid")
    assert tuple(result.calibrators) == ("isotonic", "sigmoid")
    assert tuple(result.decision_thresholds) == ("isotonic", "sigmoid")
    assert result.output_dir == source_analysis_dir.parent / "calibrations"
    assert (result.output_dir / "isotonic").is_dir()
    assert (result.output_dir / "sigmoid").is_dir()
    assert primary_sentinel.read_text(encoding="utf-8") == '{"method": "isotonic"}'
    completion_path = result.output_dir / "calibration_comparison.json"
    assert not completion_path.exists()
    assert all(
        path.is_file() and path.stat().st_size > 0
        for path in calibration_comparison.calibration_comparison_artifact_paths(
            source_analysis_dir
        )
        if path != completion_path
    )

    input_parquet = tmp_path / "source.parquet"
    input_parquet.write_bytes(b"current input parquet")
    input_signature = input_file_signature(input_parquet)
    model_path = source_analysis_dir.parent / "model" / "lightgbm_model.joblib"
    model_path.parent.mkdir(parents=True)
    joblib.dump(
        {"data_contract": {"input_signature": input_signature}},
        model_path,
    )
    for filename in ("test_predictions.parquet", "metrics.json", "metrics.csv"):
        (source_analysis_dir / filename).write_bytes(filename.encode("utf-8"))
    manifest_path = publish_run_generation(
        source_analysis_dir.parent,
        run_id="1" * 32,
        context=RunGenerationContext(
            family="analytics_lightgbm",
            profile="baseline",
            target="target",
            split="time",
            information_set="known_at_t",
            run_variant="default",
            input_batch=None,
        ),
        model_bundle=model_path,
        test_predictions=source_analysis_dir / "test_predictions.parquet",
        metrics_json=source_analysis_dir / "metrics.json",
        metrics_csv=source_analysis_dir / "metrics.csv",
    )
    calibration_comparison.seal_probability_calibration_comparison(
        result,
        input_parquet=input_parquet,
        expected_input_parquet_sha256=input_signature,
        model_path=model_path,
        run_manifest_path=manifest_path,
    )
    assert all(
        path.is_file() and path.stat().st_size > 0
        for path in calibration_comparison.calibration_comparison_artifact_paths(
            source_analysis_dir
        )
    )

    completion = json.loads(
        completion_path.read_text(encoding="utf-8")
    )
    assert (
        set(completion)
        == calibration_comparison.CALIBRATION_COMPARISON_COMPLETION_FIELDS
    )
    assert (
        set(completion["seal"])
        == calibration_comparison.CALIBRATION_COMPARISON_SEAL_FIELDS
    )
    assert completion["status"] == "complete"
    assert completion["methods"] == ["isotonic", "sigmoid"]
    assert completion["shared_calibration_rows"] == 120
    assert completion["shared_threshold_rows"] == 100
    assert completion["shared_test_rows"] == 140
    assert completion["seal"]["run_generation_id"] == "1" * 32
    assert set(completion["seal"]["artifacts"]) == set(
        calibration_comparison.calibration_comparison_sealed_artifact_paths(
            source_analysis_dir
        )
    )

    persisted = joblib.load(result.output_dir / "calibrators.joblib")
    assert persisted["methods"] == ["isotonic", "sigmoid"]
    sigmoid = persisted["calibrators"]["sigmoid"]
    raw = _comparison_arrays()["raw_test_probabilities"]
    calibrated = binary_decision.apply_probability_calibration(
        raw,
        sigmoid,
        class_count=2,
    )
    assert np.isfinite(calibrated).all()
    assert np.allclose(calibrated.sum(axis=1), 1.0)

    points = pd.read_csv(result.output_dir / "calibration_curve_points.csv")
    assert set(points["method"]) == {"uncalibrated", "isotonic", "sigmoid"}
    metrics = pd.read_csv(result.output_dir / "calibration_metrics.csv")
    assert metrics["calibration_method"].tolist() == ["isotonic", "sigmoid"]
    assert set(
        [
            "calibrated_test_brier_score",
            "calibrated_test_log_loss",
            "test_expected_calibration_error",
        ]
    ).issubset(metrics.columns)

    input_parquet.write_bytes(b"changed input parquet")
    with pytest.raises(ValueError, match="input Parquet"):
        calibration_comparison.seal_probability_calibration_comparison(
            result,
            input_parquet=input_parquet,
            expected_input_parquet_sha256=input_signature,
            model_path=model_path,
            run_manifest_path=manifest_path,
        )
    assert not completion_path.exists()


def test_comparison_rejects_duplicate_or_unsupported_methods(
    tmp_path: Path,
) -> None:
    source_analysis_dir = tmp_path / "default" / "analysis"
    source_analysis_dir.mkdir(parents=True)
    common = {
        "source_analysis_dir": source_analysis_dir,
        "target_column": "target",
        **_comparison_arrays(),
        "partition_metadata": {"split_strategy": "time"},
        "device_type": "cpu",
        "objective_metric": "matthews_corrcoef",
        "min_precision": 0.0,
        "min_true_positives": 0,
        "min_predicted_positives": 0,
        "source_context": {},
    }

    with pytest.raises(ValueError, match="duplicates"):
        calibration_comparison.write_probability_calibration_comparison(
            **common,
            methods=("sigmoid", "sigmoid"),
        )
    with pytest.raises(ValueError, match="Unsupported"):
        calibration_comparison.write_probability_calibration_comparison(
            **common,
            methods=("beta",),
        )


def test_comparison_artifact_validator_rejects_nonempty_placeholders(
    tmp_path: Path,
) -> None:
    source_analysis_dir = tmp_path / "default" / "analysis"
    for path in calibration_comparison.calibration_comparison_sealed_artifact_paths(
        source_analysis_dir
    ).values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test artifact")

    assert not calibration_comparison.calibration_comparison_artifacts_valid(
        source_analysis_dir,
        completion={
            "target_column": "target",
            "partition_metadata": {"split_strategy": "time"},
            "source_context": {"source_mode": "test"},
        },
    )


def test_comparison_failure_removes_old_completion_marker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_analysis_dir = tmp_path / "default" / "analysis"
    completion_path = (
        source_analysis_dir.parent / "calibrations" / "calibration_comparison.json"
    )
    completion_path.parent.mkdir(parents=True)
    completion_path.write_text('{"status":"complete"}', encoding="utf-8")
    monkeypatch.setattr(
        calibration_comparison,
        "_write_calibration_plot",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("crash")),
    )

    with pytest.raises(RuntimeError, match="crash"):
        calibration_comparison.write_probability_calibration_comparison(
            source_analysis_dir,
            target_column="target",
            **_comparison_arrays(),
            partition_metadata={"split_strategy": "time"},
            device_type="cpu",
            objective_metric="matthews_corrcoef",
            min_precision=0.0,
            min_true_positives=0,
            min_predicted_positives=0,
            source_context={
                "model_family": "analytics_lightgbm",
                "model_profile": "baseline",
                "model_name": "lightgbm",
                "information_set": "known_at_t",
                "split_strategy": "time",
                "run_label": None,
                "optuna_trials": 0,
                "source_mode": "fresh_fit_shared_heldout_predictions",
            },
        )

    assert not completion_path.exists()


def test_existing_model_comparison_reuses_bundle_split_without_training(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calibration_start = pd.Timestamp("2021-01-01T00:00:00Z")
    threshold_start = pd.Timestamp("2022-01-01T00:00:00Z")
    test_start = pd.Timestamp("2023-01-01T00:00:00Z")
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_TIME,
        test_split=StreamingSplit(
            split_strategy=SPLIT_STRATEGY_TIME,
            split_timestamp=test_start,
        ),
        calibration_start_timestamp=calibration_start,
        threshold_start_timestamp=threshold_start,
        test_start_timestamp=test_start,
    )
    arrays = _comparison_arrays()
    heldout = StreamingHeldoutPredictions(
        calibration_target=arrays["calibration_target"],
        calibration_probabilities=arrays["raw_calibration_probabilities"],
        threshold_target=arrays["threshold_target"],
        threshold_probabilities=arrays["raw_threshold_probabilities"],
        test_target=arrays["test_target"],
        test_probabilities=arrays["raw_test_probabilities"],
        test_feature_sample=np.empty((0, 1), dtype=np.float32),
        test_feature_sample_target=np.empty(0, dtype=np.int32),
        test_resource_eic=np.full(len(arrays["test_target"]), "resource", dtype=object),
        test_resource_group_id=np.full(
            len(arrays["test_target"]), "group", dtype=object
        ),
        test_timestamp=(
            np.datetime64("2023-01-01T00:00:00")
            + np.arange(len(arrays["test_target"])).astype("timedelta64[h]")
        ),
    )

    class Preprocessor:
        def get_native_feature_names(self) -> list[str]:
            return ["feature"]

    source_parquet = tmp_path / "source.parquet"
    run_layout = ModelRunLayout(tmp_path / "run" / "default")
    bundle = {
        "class_count": 2,
        "model": object(),
        "preprocessor": Preprocessor(),
        "data_contract": {
            "input_signature": "a" * 64,
            "split_plan": serialize_streaming_split_plan(split_plan),
        },
        "hyperparameters": {"device_type": "gpu"},
    }
    calls: dict[str, object] = {"collector_count": 0}

    monkeypatch.setattr(
        lightgbm,
        "validate_parquet_input_for_profile",
        lambda *_args, **_kwargs: source_parquet,
    )
    monkeypatch.setattr(
        lightgbm,
        "target_run_layout",
        lambda *_args, **_kwargs: run_layout,
    )
    monkeypatch.setattr(
        lightgbm,
        "load_current_model_bundle",
        lambda *_args, **kwargs: calls.setdefault("bundle_validation", kwargs)
        and bundle,
    )
    def collect_predictions(**kwargs: object) -> StreamingHeldoutPredictions:
        calls["collector_count"] = int(calls["collector_count"]) + 1
        calls["collector_split_plan"] = kwargs["split_plan"]
        return heldout

    monkeypatch.setattr(
        lightgbm,
        "data_io_collect_streaming_heldout_predictions",
        collect_predictions,
    )

    def write_comparison(
        source_analysis_dir: Path,
        **kwargs: object,
    ) -> calibration_comparison.CalibrationComparisonResult:
        calls["source_analysis_dir"] = source_analysis_dir
        calls["comparison_kwargs"] = kwargs
        return calibration_comparison.CalibrationComparisonResult(
            output_dir=tmp_path / "comparison",
            metrics={"sigmoid": {"calibrated_test_log_loss": 0.1}},
            calibrators={},
            decision_thresholds={},
        )

    monkeypatch.setattr(
        lightgbm,
        "write_probability_calibration_comparison",
        write_comparison,
    )
    monkeypatch.setattr(
        lightgbm,
        "seal_probability_calibration_comparison",
        lambda comparison, **kwargs: calls.update(
            {"sealed_comparison": comparison, "seal_kwargs": kwargs}
        ),
    )
    monkeypatch.setattr(
        lightgbm,
        "_fit_streaming_lightgbm",
        lambda **_kwargs: pytest.fail("Base-model training must not run."),
    )

    result = lightgbm.compare_existing_model_calibrations(
        input_parquet=source_parquet,
        information_set="known_at_t",
        model_type="baseline",
        target_column="new_unplanned_outage_start_next_0_1h",
        split_strategy="time",
        chunk_rows=100,
    )

    assert result.metrics["sigmoid"]["calibrated_test_log_loss"] == 0.1
    assert calls["collector_count"] == 1
    assert calls["collector_split_plan"] == split_plan
    assert calls["source_analysis_dir"] == run_layout.analysis_dir
    comparison_kwargs = calls["comparison_kwargs"]
    assert isinstance(comparison_kwargs, dict)
    assert comparison_kwargs["calibration_target"] is heldout.calibration_target
    assert comparison_kwargs["threshold_target"] is heldout.threshold_target
    assert comparison_kwargs["test_target"] is heldout.test_target
    source_context = comparison_kwargs["source_context"]
    assert isinstance(source_context, dict)
    assert source_context["source_mode"] == "existing_bundle_calibration_only"
    assert "input_signature" not in source_context
    assert "source_model_signature" not in source_context
    assert calls["sealed_comparison"] is result
    seal_kwargs = calls["seal_kwargs"]
    assert isinstance(seal_kwargs, dict)
    assert seal_kwargs["input_parquet"] == source_parquet
    assert seal_kwargs["expected_input_parquet_sha256"] == "a" * 64
    assert seal_kwargs["model_path"] == run_layout.model_path(
        "lightgbm_model.joblib"
    )
    validation = calls["bundle_validation"]
    assert isinstance(validation, dict)
    assert validation["require_full_run"] is True


def test_lightgbm_cli_routes_grid_to_calibration_only_without_preflight(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    monkeypatch.setattr(
        lightgbm_cli,
        "compare_existing_model_calibration_grid",
        lambda **kwargs: captured.update(kwargs),
    )
    monkeypatch.setattr(
        lightgbm_cli,
        "train_exponential_grid",
        lambda **_kwargs: pytest.fail("Calibration-only CLI must not train models."),
    )
    monkeypatch.setattr(
        lightgbm_cli,
        "enforce_model_matrix_preflight",
        lambda *_args, **_kwargs: pytest.fail(
            "Calibration-only CLI must reuse the bundle split without preflight."
        ),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "lightgbm_cli",
            "--calibration-only",
            "--grid-targets",
            "target_a",
            "target_b",
            "--model-type",
            "paired_baseline",
            "--input-parquet",
            "source.parquet",
            "--split-strategy",
            "time",
            "--downsampled",
        ],
    )

    lightgbm_cli.main()

    assert captured["target_columns"] == ("target_a", "target_b")
    assert captured["input_parquet"] == "source.parquet"
    assert captured["model_type"] == "paired_baseline"
    assert captured["downsampled"] is True
    assert captured["run_label"] == "downsampled_1_to_9"


def test_fresh_fit_seals_comparison_only_after_model_and_manifest_publish(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_root = tmp_path / "default"
    output_dir = run_root / "analysis"
    output_dir.mkdir(parents=True)
    model_path = run_root / "model" / "lightgbm_model.joblib"
    input_parquet = tmp_path / "source.parquet"
    input_parquet.write_bytes(b"parquet")
    comparison = calibration_comparison.CalibrationComparisonResult(
        output_dir=run_root / "calibrations",
        metrics={},
        calibrators={},
        decision_thresholds={},
    )
    evaluation = lightgbm.LightGBMEvaluationResult(
        metrics={"n_samples": 1.0},
        probability_calibrator=object(),
        selected_decision_threshold=0.5,
        fixed_threshold_evaluation_written=True,
        calibration_comparison=comparison,
    )
    fit = lightgbm.LightGBMFitArtifacts(
        model=object(),
        preprocessor=object(),
        feature_names=["feature"],
        train_dataset_path=tmp_path / "unused.bin",
        train_feature_sample_path=tmp_path / "unused.npy",
        row_count=1,
        effective_device_type="cpu",
    )
    events: list[str] = []
    monkeypatch.setattr(
        lightgbm,
        "target_model_path",
        lambda *_args, **_kwargs: model_path,
    )
    monkeypatch.setattr(
        lightgbm,
        "build_training_data_contract",
        lambda **_kwargs: {"input_signature": "a" * 64},
    )

    def publish_bundle(**_kwargs: object) -> Path:
        model_path.parent.mkdir(parents=True)
        model_path.write_bytes(b"model")
        booster_path = model_path.with_suffix(".txt")
        booster_path.write_bytes(b"booster")
        events.append("model")
        return booster_path

    def publish_manifest(*_args: object, **_kwargs: object) -> Path:
        assert model_path.is_file()
        manifest_path = run_root / "run_manifest.json"
        manifest_path.write_text("{}", encoding="utf-8")
        events.append("manifest")
        return manifest_path

    def seal(
        sealed_comparison: calibration_comparison.CalibrationComparisonResult,
        **kwargs: object,
    ) -> Path:
        assert sealed_comparison is comparison
        manifest_path = kwargs["run_manifest_path"]
        assert isinstance(manifest_path, Path) and manifest_path.is_file()
        events.append("seal")
        return comparison.output_dir / "calibration_comparison.json"

    monkeypatch.setattr(lightgbm, "publish_lightgbm_bundle", publish_bundle)
    monkeypatch.setattr(lightgbm, "publish_run_generation", publish_manifest)
    monkeypatch.setattr(lightgbm, "seal_probability_calibration_comparison", seal)

    lightgbm._save_lightgbm_artifacts(
        fit=fit,
        evaluation=evaluation,
        input_parquet=input_parquet,
        input_batch=None,
        target_column="new_unplanned_outage_start_next_0_1h",
        split_plan=StreamingSplitPlan(
            split_strategy=SPLIT_STRATEGY_TIME,
            test_split=StreamingSplit(split_strategy=SPLIT_STRATEGY_TIME),
        ),
        split_strategy=SPLIT_STRATEGY_TIME,
        run_label=None,
        optuna_trials=0,
        information_set="known_at_t",
        model_type="baseline",
        output_dir=output_dir,
        information_set_metadata={"model_type": "baseline"},
        train_limit=None,
        training_sampling_strategy=None,
        hyperparameters={},
    )

    assert events == ["model", "manifest", "seal"]


def test_fresh_lightgbm_evaluation_reuses_one_heldout_pass_for_comparison(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arrays = _comparison_arrays()
    heldout = StreamingHeldoutPredictions(
        calibration_target=arrays["calibration_target"],
        calibration_probabilities=arrays["raw_calibration_probabilities"],
        threshold_target=arrays["threshold_target"],
        threshold_probabilities=arrays["raw_threshold_probabilities"],
        test_target=arrays["test_target"],
        test_probabilities=arrays["raw_test_probabilities"],
        test_feature_sample=np.zeros((1, 1), dtype=np.float32),
        test_feature_sample_target=np.array([0], dtype=np.int32),
        test_resource_eic=np.full(len(arrays["test_target"]), "resource", dtype=object),
        test_resource_group_id=np.full(
            len(arrays["test_target"]), "group", dtype=object
        ),
        test_timestamp=(
            np.datetime64("2023-01-01T00:00:00")
            + np.arange(len(arrays["test_target"])).astype("timedelta64[h]")
        ),
    )
    calibration_start = pd.Timestamp("2021-01-01T00:00:00Z")
    threshold_start = pd.Timestamp("2022-01-01T00:00:00Z")
    test_start = pd.Timestamp("2023-01-01T00:00:00Z")
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_TIME,
        test_split=StreamingSplit(
            split_strategy=SPLIT_STRATEGY_TIME,
            split_timestamp=test_start,
        ),
        calibration_start_timestamp=calibration_start,
        threshold_start_timestamp=threshold_start,
        test_start_timestamp=test_start,
    )
    train_sample_path = tmp_path / "train_sample.npy"
    np.save(train_sample_path, np.zeros((1, 1), dtype=np.float32))
    fit = lightgbm.LightGBMFitArtifacts(
        model=object(),
        preprocessor=object(),
        feature_names=["feature"],
        train_dataset_path=tmp_path / "train.bin",
        train_feature_sample_path=train_sample_path,
        row_count=1,
        effective_device_type="cpu",
    )

    class IdentityEstimator:
        def predict(self, positive_probability: np.ndarray) -> np.ndarray:
            return np.asarray(positive_probability, dtype=float)

    primary_calibrator = binary_decision.BinaryProbabilityCalibrator(
        method="isotonic",
        estimator=IdentityEstimator(),
        sample_count=len(heldout.calibration_target),
        positive_count=int(np.count_nonzero(heldout.calibration_target == 1)),
        negative_count=int(np.count_nonzero(heldout.calibration_target == 0)),
    )
    calls: dict[str, object] = {"collector_count": 0}

    def collect(**_kwargs: object) -> StreamingHeldoutPredictions:
        calls["collector_count"] = int(calls["collector_count"]) + 1
        return heldout

    monkeypatch.setattr(
        lightgbm,
        "data_io_collect_streaming_heldout_predictions",
        collect,
    )
    monkeypatch.setattr(
        lightgbm,
        "fit_streaming_probability_calibrator",
        lambda **_kwargs: (primary_calibrator, 0.5),
    )
    monkeypatch.setattr(lightgbm, "write_test_predictions", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(
        lightgbm,
        "run_model_analytics",
        lambda **_kwargs: {"n_samples": float(len(heldout.test_target))},
    )
    monkeypatch.setattr(
        lightgbm,
        "write_fixed_threshold_evaluation",
        lambda *_args, **_kwargs: SimpleNamespace(
            output_analysis_dir="evaluations/threshold_0_5"
        ),
    )
    def compare(source_analysis_dir: Path, **kwargs: object) -> object:
        calls["comparison_source"] = source_analysis_dir
        calls["comparison_kwargs"] = kwargs
        return SimpleNamespace(output_dir=tmp_path / "comparison")

    monkeypatch.setattr(
        lightgbm,
        "write_probability_calibration_comparison",
        compare,
    )
    output_dir = tmp_path / "default" / "analysis"
    output_dir.mkdir(parents=True)

    lightgbm._evaluate_streaming_lightgbm(
        fit=fit,
        input_parquet=tmp_path / "source.parquet",
        target_column="new_unplanned_outage_start_next_0_1h",
        split_plan=split_plan,
        split=split_plan.test_split,
        split_strategy="time",
        chunk_rows=100,
        class_count=2,
        output_dir=output_dir,
        information_set="known_at_t",
        model_type="baseline",
        model_run_name="lightgbm",
        use_probability_calibration=True,
        use_threshold_partition=True,
        calibration_split_timestamp=calibration_start,
        threshold_split_timestamp=threshold_start,
        selected_decision_threshold=None,
        optuna_min_precision=0.0,
        optuna_min_true_positives=0,
        optuna_min_predicted_positives=0,
        shap_samples=1,
        shap_background_samples=1,
        kernel_shap_nsamples=1,
        run_label=None,
        optuna_trials=0,
    )

    assert calls["collector_count"] == 1
    assert calls["comparison_source"] == output_dir
    comparison_kwargs = calls["comparison_kwargs"]
    assert isinstance(comparison_kwargs, dict)
    assert (
        comparison_kwargs["raw_calibration_probabilities"]
        is heldout.calibration_probabilities
    )
    assert comparison_kwargs["raw_threshold_probabilities"] is heldout.threshold_probabilities
    assert comparison_kwargs["raw_test_probabilities"] is heldout.test_probabilities
