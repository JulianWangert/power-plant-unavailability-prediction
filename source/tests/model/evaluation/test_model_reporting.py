from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score, log_loss, roc_auc_score

from model.evaluation import reporting
from model.evaluation.grid_summary import write_grid_summary


def test_grid_summary_writes_the_shared_file_contract(tmp_path: Path) -> None:
    output_dir = tmp_path / "summaries" / "target_grid"
    paths = write_grid_summary(
        output_dir,
        {
            "target_a": {"raw_roc_auc": 0.7},
            "target_b": {"raw_roc_auc": 0.8},
        },
        metadata={
            "model_family": "lightgbm",
            "model_profile": "baseline",
            "split_strategy": "time",
        },
    )

    assert set(paths) == {"metrics_csv", "metrics_json", "metadata_json"}
    assert pd.read_csv(paths["metrics_csv"])["target_column"].tolist() == [
        "target_a",
        "target_b",
    ]
    assert json.loads(paths["metrics_json"].read_text(encoding="utf-8"))[
        "target_b"
    ]["raw_roc_auc"] == 0.8
    assert json.loads(paths["metadata_json"].read_text(encoding="utf-8"))[
        "model_profile"
    ] == "baseline"


def test_shap_artifacts_report_stratified_sample_composition(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeExplainer:
        def __call__(self, sample: pd.DataFrame) -> np.ndarray:
            return np.zeros(sample.shape, dtype=float)

    monkeypatch.setitem(
        sys.modules,
        "shap",
        SimpleNamespace(TreeExplainer=lambda _model, **_kwargs: FakeExplainer()),
    )
    monkeypatch.setattr(reporting, "_write_shap_outputs", lambda *args, **kwargs: None)
    features = np.arange(100, dtype=np.float32).reshape(-1, 1)
    target = np.zeros(100, dtype=np.int32)
    target[-1] = 1

    reporting.write_shap_analysis(
        tmp_path,
        model=object(),
        model_kind="tree",
        test_features=features,
        test_feature_sample_target=target,
        feature_names=["feature"],
        class_count=2,
        train_features=features[:10],
        max_shap_samples=10,
        max_background_samples=5,
    )

    composition = json.loads(
        (tmp_path / "shap" / reporting.SHAP_SAMPLE_COMPOSITION_FILENAME).read_text(
            encoding="utf-8"
        )
    )
    status = json.loads(
        (tmp_path / "shap" / "shap_status.json").read_text(encoding="utf-8")
    )
    assert composition["sampling_strategy"] == "deterministic_class_stratified"
    assert composition["sample_rows"] == 6
    assert [item["row_count"] for item in composition["classes"]] == [5, 1]
    assert status["sample_class_composition"] == composition["classes"]
    assert status["background_rows"] == 0
    assert status["background_rows_available"] == 5
    assert status["feature_perturbation"] == "tree_path_dependent"
    assert status["model_output"] == "raw"
    assert status["beeswarm_class_indexes"] == [1]
    assert status["beeswarm_max_display"] == 20


def test_binary_shap_output_writes_only_positive_class_beeswarm(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    feature_names = ["resource_eic", *[f"numeric_{index}" for index in range(20)]]
    sample = np.arange(84, dtype=np.float32).reshape(4, len(feature_names))
    positive_values = np.ones_like(sample, dtype=float)
    positive_values[:, 0] = 10.0
    calls: list[dict[str, object]] = []

    def fake_summary_plot(
        class_values: np.ndarray,
        features: pd.DataFrame,
        **kwargs: object,
    ) -> None:
        calls.append(
            {
                "class_values": class_values,
                "features": features.copy(),
                **kwargs,
            }
        )
        plt = reporting._import_matplotlib()
        _, axis = plt.subplots()
        axis.scatter([0.0], [0.0])

    monkeypatch.setitem(
        sys.modules,
        "shap",
        SimpleNamespace(summary_plot=fake_summary_plot),
    )

    reporting._write_shap_outputs(
        tmp_path,
        object(),
        [-positive_values, positive_values],
        sample,
        feature_names=feature_names,
        class_count=2,
    )

    assert len(calls) == 1
    assert np.array_equal(calls[0]["class_values"], positive_values)
    summary_features = calls[0]["features"]
    assert isinstance(summary_features, pd.DataFrame)
    assert str(summary_features["resource_eic"].dtype) == "category"
    assert str(summary_features["numeric_0"].dtype) != "category"
    assert calls[0]["max_display"] == reporting.SHAP_BEESWARM_FEATURE_COUNT
    assert calls[0]["color_bar_label"] == "Numerical feature value"
    assert isinstance(calls[0]["rng"], np.random.Generator)
    assert (
        tmp_path
        / "shap"
        / "shap_beeswarm_class_1_unplanned_outage.png"
    ).is_file()
    assert not (
        tmp_path
        / "shap"
        / "shap_beeswarm_class_0_no_unplanned_outage.png"
    ).exists()


def test_shap_display_marks_native_and_one_hot_categorical_features() -> None:
    feature_names = [
        "resource_eic",
        "forecast_daily_weather_code__61",
        "resource_eic__missing",
        "numeric_feature",
    ]
    sample = np.arange(12, dtype=np.float32).reshape(3, len(feature_names))

    display = reporting._shap_summary_feature_frame(
        sample,
        feature_names=feature_names,
        categorical_feature_names=(
            "resource_eic",
            "forecast_daily_weather_code",
        ),
    )

    assert str(display["resource_eic"].dtype) == "category"
    assert str(display["forecast_daily_weather_code__61"].dtype) == "category"
    assert str(display["resource_eic__missing"].dtype) == "category"
    assert str(display["numeric_feature"].dtype) != "category"


def test_model_analytics_uses_raw_ranking_and_calibrated_probability_metrics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = np.array([0, 0, 1, 1])
    raw_positive = np.array([0.10, 0.40, 0.35, 0.80])
    calibrated_positive = np.array([0.10, 0.50, 0.50, 0.90])
    raw = np.column_stack([1.0 - raw_positive, raw_positive])
    calibrated = np.column_stack(
        [1.0 - calibrated_positive, calibrated_positive]
    )

    monkeypatch.setattr(reporting, "_write_metrics_and_reports", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        reporting, "_remove_model_analysis_plot_outputs", lambda *args, **kwargs: None
    )
    monkeypatch.setattr(
        reporting, "_plot_scorer_view_confusion_matrix", lambda *args, **kwargs: None
    )
    monkeypatch.setattr(reporting, "_write_roc_curve_points", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        reporting, "_plot_precision_recall_curves", lambda *args, **kwargs: None
    )
    monkeypatch.setattr(reporting, "_plot_calibration_curves", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        reporting, "_plot_probability_distributions", lambda *args, **kwargs: None
    )

    metrics = reporting.run_model_analytics(
        model_name="test model",
        target_name="test target",
        output_dir=tmp_path,
        target=target,
        probabilities=calibrated,
        raw_probabilities=raw,
        class_count=2,
        feature_names=["feature"],
        test_features=np.zeros((4, 1), dtype=np.float32),
    )

    expected_raw_auc = roc_auc_score(target, raw_positive)
    expected_calibrated_auc = roc_auc_score(target, calibrated_positive)
    assert metrics["roc_auc"] == pytest.approx(expected_raw_auc)
    assert metrics["raw_roc_auc"] == pytest.approx(expected_raw_auc)
    assert metrics["calibrated_roc_auc"] == pytest.approx(expected_calibrated_auc)
    assert metrics["average_precision"] == pytest.approx(
        average_precision_score(target, raw_positive)
    )
    assert metrics["calibrated_average_precision"] == pytest.approx(
        average_precision_score(target, calibrated_positive)
    )
    assert metrics["log_loss"] == pytest.approx(log_loss(target, calibrated))
    assert metrics["ranking_probability_source"] == "raw"
    assert metrics["probability_metric_source"] == "calibrated"


def test_write_test_predictions_persists_atomic_compressed_parquet(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame(
        {
            "resource_eic": ["r1"],
            "timestamp": [pd.Timestamp("2025-01-01T00:00:00Z")],
            "target": [0],
        }
    ).to_parquet(input_parquet, index=False)
    raw = np.array([[0.8, 0.2], [0.4, 0.6]])
    calibrated = np.array([[0.9, 0.1], [0.3, 0.7]])

    prediction_path = reporting.write_test_predictions(
        tmp_path / "analysis",
        resource_eic=np.array(["r1", "r2"], dtype=object),
        timestamp=np.array(
            [
                pd.Timestamp("2025-01-01T00:00:00Z"),
                pd.Timestamp("2025-01-01T01:00:00Z"),
            ],
            dtype=object,
        ),
        target=np.array([0, 1]),
        raw_probabilities=raw,
        calibrated_probabilities=calibrated,
        class_count=2,
        positive_class_threshold=0.65,
        target_name="unplanned_outage_active_next_0_1h",
        input_parquet=input_parquet,
        split_strategy="time",
        information_set="known_at_t",
        model_type="baseline",
        model_name="lightgbm",
    )

    persisted = pd.read_parquet(prediction_path)
    assert prediction_path.name == "test_predictions.parquet"
    assert not prediction_path.with_suffix(".parquet.tmp").exists()
    assert persisted["resource_eic"].tolist() == ["r1", "r2"]
    assert persisted["resource_group_id"].tolist() == ["r1", "r2"]
    assert persisted["test_predictions_contract_version"].unique().tolist() == [2]
    assert persisted["target"].tolist() == [0, 1]
    assert persisted["raw_probability"].tolist() == pytest.approx([0.2, 0.6])
    assert persisted["calibrated_probability"].tolist() == pytest.approx([0.1, 0.7])
    assert persisted["selected_prediction"].tolist() == [0, 1]
    assert persisted["profile"].unique().tolist() == ["known_at_t/baseline"]
    assert persisted["split"].unique().tolist() == ["test"]
    assert persisted["input_signature"].str.len().unique().tolist() == [64]


@pytest.mark.parametrize(
    "reserved_column",
    ["test_predictions_contract_version", "resource_group_id"],
)
def test_write_test_predictions_rejects_reserved_extra_context_columns(
    reserved_column: str,
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame(
        {
            "resource_eic": ["r1"],
            "timestamp": [pd.Timestamp("2025-01-01T00:00:00Z")],
            "target": [0],
        }
    ).to_parquet(input_parquet, index=False)

    with pytest.raises(ValueError, match="cannot override reserved"):
        reporting.write_test_predictions(
            tmp_path / "analysis",
            resource_eic=np.array(["r1"], dtype=object),
            resource_group_id=np.array(["plant_1"], dtype=object),
            timestamp=np.array([pd.Timestamp("2025-01-01T00:00:00Z")], dtype=object),
            target=np.array([0]),
            raw_probabilities=np.array([[0.8, 0.2]]),
            calibrated_probabilities=np.array([[0.9, 0.1]]),
            class_count=2,
            positive_class_threshold=0.5,
            target_name="unplanned_outage_active_next_0_1h",
            input_parquet=input_parquet,
            split_strategy="time",
            information_set="known_at_t",
            model_type="baseline",
            model_name="lightgbm",
            extra_context={reserved_column: "override"},
        )

    assert not (tmp_path / "analysis" / "test_predictions.parquet").exists()
