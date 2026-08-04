from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from sklearn.preprocessing import LabelEncoder

from data_pipelines.open_meteo.synth_weather_forecast.inference import (
    predict_synth_forecasts_to_parquet as synth_predict,
)
from data_pipelines.open_meteo.synth_weather_forecast.training import xgb
from data_pipelines.open_meteo.synth_weather_forecast.weather_schema import (
    CATEGORICAL_TARGET_COLUMNS,
    CATEGORICAL_WEATHER_COLUMNS,
    DATABASE_DERIVED_WEATHER_COLUMNS,
    ERROR_TARGET_COLUMNS,
    MODEL_TARGET_COLUMNS,
    MODELLED_WEATHER_COLUMNS,
    OPEN_METEO_WEATHER_COLUMNS,
)


def test_time_split_keeps_complete_local_date_groups_separate() -> None:
    local_timestamps = pd.date_range(
        "2025-01-01 12:00",
        periods=20,
        freq="D",
        tz=xgb.LOCAL_TIMEZONE,
    )
    timestamps = local_timestamps.tz_convert("UTC")
    frame = pd.DataFrame(
        {
            "timestamp": np.repeat(timestamps, 2),
            "date": np.repeat(local_timestamps.date, 2),
            "resource_eic": ["A", "B"] * len(timestamps),
        }
    )

    train, validation, test, contract = xgb.build_time_split(frame)
    local_date_sets = [
        set(partition["date"]) for partition in (train, validation, test)
    ]

    assert local_date_sets[0].isdisjoint(local_date_sets[1])
    assert local_date_sets[0].isdisjoint(local_date_sets[2])
    assert local_date_sets[1].isdisjoint(local_date_sets[2])
    assert set.union(*local_date_sets) == set(local_timestamps.date)
    assert contract["strategy"] == "europe_berlin_local_date_70_15_15"
    assert contract["timezone"] == xgb.LOCAL_TIMEZONE
    assert contract["train_rows"] + contract["validation_rows"] + contract[
        "test_rows"
    ] == len(frame)


def test_shap_display_marks_all_unordered_xgboost_features_categorical() -> None:
    features = pd.DataFrame(
        {
            "real_hourly_weather_code": [0.0, 61.0],
            "real_daily_weather_code": [1.0, 63.0],
            "resource_eic_encoded": [0.0, 1.0],
            "resource_eic_freq": [120.0, 240.0],
            "hour": [0.0, 23.0],
        }
    )

    display = xgb._shap_summary_feature_frame(features)

    for feature_name in (
        "real_hourly_weather_code",
        "real_daily_weather_code",
        "resource_eic_encoded",
    ):
        assert str(display[feature_name].dtype) == "category"
    assert str(display["resource_eic_freq"].dtype) != "category"
    assert str(display["hour"].dtype) != "category"


def test_open_meteo_beeswarm_uses_neutral_categorical_display(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    features = pd.DataFrame(
        {
            "real_hourly_weather_code": [0.0, 61.0],
            "resource_eic_encoded": [0.0, 1.0],
            "resource_eic_freq": [120.0, 240.0],
        }
    )
    calls: list[dict[str, object]] = []

    class FakeExplainer:
        def shap_values(self, sample: pd.DataFrame) -> np.ndarray:
            return np.ones(sample.shape, dtype=float)

    def fake_summary_plot(
        shap_values: np.ndarray,
        display_features: pd.DataFrame,
        **kwargs: object,
    ) -> None:
        calls.append(
            {
                "shap_values": shap_values,
                "features": display_features.copy(),
                **kwargs,
            }
        )
        import matplotlib.pyplot as plt

        _, axis = plt.subplots()
        axis.scatter([0.0], [0.0])

    monkeypatch.setitem(
        sys.modules,
        "joblib",
        SimpleNamespace(load=lambda _path: object()),
    )
    monkeypatch.setitem(
        sys.modules,
        "shap",
        SimpleNamespace(
            TreeExplainer=lambda _model: FakeExplainer(),
            summary_plot=fake_summary_plot,
        ),
    )
    output_path = tmp_path / "shap_summary.png"

    xgb.save_shap_summary(
        {"target": "model.joblib"},
        features,
        ["target"],
        len(features),
        tmp_path,
        output_path,
    )

    assert len(calls) == 1
    display = calls[0]["features"]
    assert isinstance(display, pd.DataFrame)
    assert str(display["real_hourly_weather_code"].dtype) == "category"
    assert str(display["resource_eic_encoded"].dtype) == "category"
    assert str(display["resource_eic_freq"].dtype) != "category"
    assert calls[0]["max_display"] == xgb.SHAP_SUMMARY_MAX_DISPLAY
    assert calls[0]["color_bar_label"] == "Numerical feature value"
    assert isinstance(calls[0]["rng"], np.random.Generator)
    assert output_path.is_file()


def test_daily_target_partition_has_one_row_per_dst_resource_day() -> None:
    spring = pd.date_range(
        "2025-03-30 00:00",
        "2025-03-31 00:00",
        inclusive="left",
        freq="h",
        tz=xgb.LOCAL_TIMEZONE,
    )
    autumn = pd.date_range(
        "2025-10-26 00:00",
        "2025-10-27 00:00",
        inclusive="left",
        freq="h",
        tz=xgb.LOCAL_TIMEZONE,
    )
    local_timestamps = spring.append(autumn)
    frame = pd.DataFrame(
        {
            "resource_eic": "A",
            "date": local_timestamps.date,
            "timestamp": local_timestamps.tz_convert("UTC"),
        }
    )
    features = pd.DataFrame(
        {"feature": np.arange(len(frame), dtype=np.float32)},
        index=frame.index,
    )
    target = xgb.DAILY_MODEL_TARGET_COLUMNS[0]
    targets = pd.DataFrame(
        {target: [1.0] * len(spring) + [2.0] * len(autumn)},
        index=frame.index,
    )

    daily_features, daily_targets = xgb.collapse_resource_day_target_partition(
        features,
        targets,
        frame,
        target,
        partition_name="test",
    )

    assert (len(spring), len(autumn)) == (23, 25)
    assert daily_features["feature"].tolist() == [0.0, 23.0]
    assert daily_targets[target].tolist() == [1.0, 2.0]


def test_daily_target_partition_rejects_conflicting_resource_day_values() -> None:
    local_timestamps = pd.date_range(
        "2025-03-30 00:00",
        "2025-03-31 00:00",
        inclusive="left",
        freq="h",
        tz=xgb.LOCAL_TIMEZONE,
    )
    frame = pd.DataFrame(
        {
            "resource_eic": "A",
            "date": local_timestamps.date,
            "timestamp": local_timestamps.tz_convert("UTC"),
        }
    )
    features = pd.DataFrame({"feature": 1.0}, index=frame.index)
    target = xgb.DAILY_MODEL_TARGET_COLUMNS[-1]
    targets = pd.DataFrame({target: 45.0}, index=frame.index)
    targets.loc[targets.index[-1], target] = 61.0

    with pytest.raises(ValueError, match="conflicting values"):
        xgb.collapse_resource_day_target_partition(
            features,
            targets,
            frame,
            target,
            partition_name="train",
        )


def _feature_frame(resources: list[str]) -> pd.DataFrame:
    row_count = len(resources)
    values = {
        column: np.arange(row_count, dtype=float)
        for column in xgb.TRAINING_INPUT_COLUMNS
    }
    values["resource_eic"] = resources
    values["timestamp"] = pd.date_range(
        "2025-01-01", periods=row_count, freq="h", tz="UTC"
    )
    values["date"] = pd.date_range("2025-01-01", periods=row_count, freq="h").date
    return pd.DataFrame(values)


def test_database_derived_daily_aggregates_are_not_model_targets() -> None:
    expected_columns = (
        "daily_temperature_2m_mean",
        "daily_temperature_2m_max",
        "daily_temperature_2m_min",
        "daily_precipitation_sum",
        "daily_rain_sum",
        "daily_snowfall_sum",
        "daily_et0_fao_evapotranspiration",
        "daily_wind_speed_10m_max",
    )

    assert DATABASE_DERIVED_WEATHER_COLUMNS == expected_columns
    assert set(expected_columns).isdisjoint(MODELLED_WEATHER_COLUMNS)
    assert {
        "daily_sunshine_duration_error",
        "daily_shortwave_radiation_sum_error",
    }.issubset(ERROR_TARGET_COLUMNS)
    assert CATEGORICAL_WEATHER_COLUMNS == (
        "hourly_weather_code",
        "daily_weather_code",
    )
    assert CATEGORICAL_TARGET_COLUMNS == (
        "forecast_hourly_weather_code",
        "forecast_daily_weather_code",
    )


def test_training_schema_contract_is_explicit_and_unique() -> None:
    assert len(xgb.TRAINING_INPUT_COLUMNS) == len(set(xgb.TRAINING_INPUT_COLUMNS))
    assert xgb.TRAINING_TARGET_COLUMNS == MODEL_TARGET_COLUMNS
    assert set(xgb.TRAINING_TARGET_COLUMNS) < set(xgb.TRAINING_INPUT_COLUMNS)
    assert xgb.MODEL_FEATURE_COLUMNS == (
        *xgb.RAW_MODEL_FEATURE_COLUMNS,
        "resource_eic_encoded",
        "resource_eic_freq",
    )
    assert xgb.DAILY_MODEL_TARGET_COLUMNS == (
        "daily_sunshine_duration_error",
        "daily_shortwave_radiation_sum_error",
        "forecast_daily_weather_code",
    )
    assert {
        target
        for target, grain in xgb.TARGET_GRAIN_BY_COLUMN.items()
        if grain == xgb.RESOURCE_LOCAL_DATE_GRAIN
    } == set(xgb.DAILY_MODEL_TARGET_COLUMNS)


def test_feature_contract_excludes_forecast_columns_and_uses_train_only_resources() -> (
    None
):
    train_frame = _feature_frame(["A", "A", "A"])
    (
        _x_train,
        _y_train,
        target_columns,
        feature_columns,
        encoder,
        frequency_map,
    ) = xgb.build_feature_sets(train_frame)

    assert target_columns == list(xgb.TRAINING_TARGET_COLUMNS)
    assert feature_columns == list(xgb.MODEL_FEATURE_COLUMNS)
    assert not any(column.startswith("forecast_") for column in feature_columns)
    validation_frame = _feature_frame(["B"])
    x_validation, _ = xgb.transform_feature_sets(
        validation_frame,
        feature_columns,
        target_columns,
        encoder,
        frequency_map,
    )
    assert x_validation["resource_eic_encoded"].tolist() == [-1.0]
    assert x_validation["resource_eic_freq"].tolist() == [0.0]


def test_training_input_schema_rejects_missing_and_unexpected_columns() -> None:
    valid_frame = _feature_frame(["A"])
    xgb.validate_input_frame(valid_frame)

    with pytest.raises(ValueError, match="real_hourly_temperature_2m"):
        xgb.validate_input_frame(
            valid_frame.drop(columns=["real_hourly_temperature_2m"])
        )

    unexpected_frame = valid_frame.assign(unexpected_numeric_feature=1.0)
    with pytest.raises(ValueError, match="unexpected_numeric_feature"):
        xgb.build_feature_sets(unexpected_frame)


def test_target_partition_filters_invalid_labels_and_fails_when_too_small() -> None:
    features = pd.DataFrame({"feature": [1.0, 2.0, 3.0]})
    targets = pd.DataFrame({"target": [1.0, np.nan, np.inf]})

    filtered_x, filtered_y = xgb.filter_finite_target_partition(
        features,
        targets,
        "target",
        partition_name="validation",
        minimum_rows=1,
    )
    assert filtered_x.index.tolist() == [0]
    assert filtered_y.tolist() == [1.0]

    with pytest.raises(ValueError, match="insufficient finite labels"):
        xgb.filter_finite_target_partition(
            features,
            targets,
            "target",
            partition_name="train",
            minimum_rows=2,
        )


def test_categorical_partition_requires_integer_train_known_labels() -> None:
    features = pd.DataFrame({"feature": [1.0, 2.0, 3.0, 4.0]})
    targets = pd.DataFrame({"target": [0.0, 45.0, 99.0, np.nan]})

    with pytest.raises(ValueError, match="classes absent from train"):
        xgb.filter_categorical_target_partition(
            features,
            targets,
            "target",
            partition_name="validation",
            minimum_rows=1,
            known_classes=np.array([0, 45]),
        )

    filtered_x, filtered_y = xgb.filter_categorical_target_partition(
        features.iloc[:2],
        targets.iloc[:2],
        "target",
        partition_name="validation",
        minimum_rows=1,
        known_classes=np.array([0, 45]),
    )
    assert filtered_x.index.tolist() == [0, 1]
    assert filtered_y.tolist() == [0, 45]
    assert filtered_y.dtype == np.int32

    with pytest.raises(ValueError, match="non-integer labels"):
        xgb.filter_categorical_target_partition(
            features.iloc[:1],
            pd.DataFrame({"target": [1.5]}),
            "target",
            partition_name="train",
            minimum_rows=1,
        )


def test_train_model_fits_sparse_weather_code_classifier(tmp_path: Path) -> None:
    target = CATEGORICAL_TARGET_COLUMNS[0]
    feature_columns = ["feature"]
    x_train = pd.DataFrame({"feature": np.arange(9, dtype=np.float32)})
    y_train = pd.DataFrame({target: [0, 45, 99, 0, 45, 99, 0, 45, 99]})
    x_validation = pd.DataFrame({"feature": [9.0, 10.0, 11.0]})
    y_validation = pd.DataFrame({target: [0, 45, 99]})
    x_test = pd.DataFrame({"feature": [12.0, 13.0, 14.0]})
    y_test = pd.DataFrame({target: [0, 45, 99]})
    component_dir = tmp_path / "components"
    partial_model_path = tmp_path / "model.partial.joblib"

    model_paths, target_encoders, metrics, importance = xgb.train_model(
        x_train,
        y_train,
        x_validation,
        y_validation,
        x_test,
        y_test,
        [target],
        feature_columns,
        LabelEncoder().fit(["A"]),
        {"A": 9},
        {"strategy": "test"},
        device="cpu",
        n_estimators=3,
        max_depth=2,
        learning_rate=0.1,
        early_stopping_rounds=2,
        max_bin=16,
        max_delta_step=1.0,
        component_dir=component_dir,
        partial_model_path=partial_model_path,
    )

    assert list(model_paths) == [target]
    assert target_encoders[target].classes_.tolist() == [0, 45, 99]
    assert metrics.loc[0, "task_type"] == "classification"
    assert metrics.loc[0, "class_count"] == 3
    assert 0.0 <= metrics.loc[0, "accuracy"] <= 1.0
    assert importance[0]["target"].eq(target).all()
    assert (tmp_path / model_paths[target]).is_file()
    assert partial_model_path.is_file()


def test_model_bundle_contains_only_runtime_contract() -> None:
    bundle = xgb.build_model_bundle(
        model_paths={"target": "component.joblib"},
        feature_cols=["feature"],
        target_cols=["target"],
        label_encoder=LabelEncoder().fit(["A"]),
        resource_eic_freq_map={"A": 1},
        categorical_label_encoders={},
        split_contract={"strategy": "europe_berlin_local_date_70_15_15"},
        is_partial=False,
    )

    assert set(bundle) == {
        "model_paths",
        "feature_columns",
        "target_columns",
        "trained_target_columns",
        "label_encoder",
        "resource_eic_freq_map",
        "categorical_label_encoders",
        "split_contract",
        "parquet_time_feature_columns",
        "modelled_weather_columns",
        "categorical_target_columns",
        "daily_target_columns",
        "target_grains",
        "daily_target_timezone",
        "daily_representative_row",
        "partial",
    }
    assert bundle["target_grains"] == xgb.TARGET_GRAIN_BY_COLUMN
    assert bundle["daily_target_columns"] == list(xgb.DAILY_MODEL_TARGET_COLUMNS)


def test_training_test_metrics_are_persisted_with_auditable_contract(
    tmp_path: Path,
) -> None:
    input_path = tmp_path / "forecast_error_features.parquet"
    input_path.write_bytes(b"training-input")
    input_signature = xgb._stable_file_signature(input_path)

    component_dir = tmp_path / "xgb_weather_error_model_components"
    component_dir.mkdir()
    model_paths: dict[str, str] = {}
    metric_rows = []
    for index, target in enumerate(xgb.TRAINING_TARGET_COLUMNS):
        component_path = component_dir / f"{target}.joblib"
        component_path.write_bytes(f"component-{index}".encode())
        model_paths[target] = component_path.relative_to(tmp_path).as_posix()
        is_classification = target in CATEGORICAL_TARGET_COLUMNS
        metric_rows.append(
            {
                "target": target,
                "task_type": (
                    "classification" if is_classification else "regression"
                ),
                "evaluation_grain": xgb.TARGET_GRAIN_BY_COLUMN[target],
                "test_rows": 12,
                "mae": None if is_classification else float(index + 1),
                "rmse": None if is_classification else float(index + 2),
                "accuracy": 0.5 if is_classification else None,
                "balanced_accuracy": 0.4 if is_classification else None,
                "macro_f1": 0.3 if is_classification else None,
                "class_count": 3 if is_classification else None,
                "best_iteration": index,
                "training_device": "cpu",
                "evaluation_device": "cpu",
            }
        )

    model_path = tmp_path / "xgb_weather_error_models.joblib"
    model_path.write_bytes(b"model-bundle")
    output_dir = tmp_path / "metrics"
    output_dir.mkdir()
    for name in (
        "test_metrics.csv",
        "test_metrics.csv.tmp",
        "test_metrics.json",
        "test_metrics.json.tmp",
    ):
        (output_dir / name).write_text("stale", encoding="utf-8")

    metrics_frame = pd.DataFrame(metric_rows)
    split_contract = {
        "strategy": "europe_berlin_local_date_70_15_15",
        "timezone": xgb.LOCAL_TIMEZONE,
        "test_cutoff": "2025-01-01T00:00:00+00:00",
        "test_rows": 12,
        "test_unique_local_dates": 12,
    }
    test_partition = {
        "rows": 12,
        "unique_timestamps": 12,
        "minimum_timestamp": "2025-01-01T00:00:00+00:00",
        "maximum_timestamp": "2025-01-01T11:00:00+00:00",
    }
    payload = xgb.persist_training_test_metrics(
        metrics_frame,
        input_signature=input_signature,
        model_path=model_path,
        model_paths=model_paths,
        output_dir=output_dir,
        split_contract=split_contract,
        test_partition=test_partition,
        feature_cols=["feature"],
        device="cpu",
        training_parameters={"device": "cpu", "n_estimators": 10},
    )

    csv_metrics = pd.read_csv(output_dir / "test_metrics.csv")
    json_payload = json.loads(
        (output_dir / "test_metrics.json").read_text(encoding="utf-8")
    )
    assert csv_metrics["target"].tolist() == list(xgb.TRAINING_TARGET_COLUMNS)
    assert csv_metrics["test_rows"].eq(12).all()
    assert json_payload == payload
    assert json_payload["status"] == "complete"
    assert json_payload["evaluation_kind"] == "training_run_untouched_test"
    assert json_payload["retrained"] is True
    assert json_payload["split_contract"] == split_contract
    assert json_payload["test_partition"] == test_partition
    assert json_payload["target_count"] == len(xgb.TRAINING_TARGET_COLUMNS)
    assert len(json_payload["input_parquet"]["sha256"]) == 64
    assert len(json_payload["model_bundle"]["sha256"]) == 64
    assert len(json_payload["components"]) == len(xgb.TRAINING_TARGET_COLUMNS)
    assert not list(output_dir.glob("*.tmp"))


def test_metrics_pair_is_removed_when_atomic_staging_fails(tmp_path: Path) -> None:
    metrics_frame = pd.DataFrame([{"target": "target", "mae": 1.0}])

    with pytest.raises(ValueError, match="Out of range float values"):
        xgb._write_test_metrics_outputs(
            metrics_frame,
            {"invalid": float("nan")},
            tmp_path,
        )

    assert not (tmp_path / "test_metrics.csv").exists()
    assert not (tmp_path / "test_metrics.json").exists()
    assert not list(tmp_path.glob("*.tmp"))


def test_predictor_rejects_missing_model_component(tmp_path: Path) -> None:
    import joblib

    component_dir = tmp_path / "xgb_weather_error_model_components"
    component_dir.mkdir()
    model_paths: dict[str, str] = {}
    for target in MODEL_TARGET_COLUMNS:
        component_path = component_dir / f"{target}.joblib"
        joblib.dump({"target": target}, component_path)
        model_paths[target] = str(component_path.relative_to(tmp_path))

    missing_target = MODEL_TARGET_COLUMNS[0]
    (tmp_path / model_paths[missing_target]).unlink()
    encoder = LabelEncoder().fit(["A"])
    artifact = {
        "model_paths": model_paths,
        "feature_columns": ["real_hourly_temperature_2m", "resource_eic_encoded"],
        "target_columns": list(MODEL_TARGET_COLUMNS),
        "label_encoder": encoder,
        "resource_eic_freq_map": {"A": 1},
        "categorical_label_encoders": {
            target: LabelEncoder().fit([0, 45])
            for target in CATEGORICAL_TARGET_COLUMNS
        },
        "categorical_target_columns": list(CATEGORICAL_TARGET_COLUMNS),
        "daily_target_columns": list(xgb.DAILY_MODEL_TARGET_COLUMNS),
        "target_grains": xgb.TARGET_GRAIN_BY_COLUMN.copy(),
        "daily_target_timezone": xgb.LOCAL_TIMEZONE,
        "daily_representative_row": (
            "earliest_utc_timestamp_within_resource_local_date"
        ),
        "split_contract": {
            "strategy": "europe_berlin_local_date_70_15_15",
            "timezone": xgb.LOCAL_TIMEZONE,
            "validation_cutoff": "2025-01-02T00:00:00+00:00",
            "test_cutoff": "2025-01-03T00:00:00+00:00",
            "validation_local_date": "2025-01-02",
            "test_local_date": "2025-01-03",
            "train_unique_local_dates": 10,
            "validation_unique_local_dates": 2,
            "test_unique_local_dates": 2,
        },
    }

    stale_artifact = artifact.copy()
    stale_artifact.pop("target_grains")
    with pytest.raises(ValueError, match="resource-day target-grain contract"):
        synth_predict.unpack_model_artifact(stale_artifact, tmp_path)

    with pytest.raises(FileNotFoundError, match="Model component is missing"):
        synth_predict.unpack_model_artifact(artifact, tmp_path)


def test_categorical_predictions_are_decoded_to_weather_codes() -> None:
    encoder = LabelEncoder().fit([0, 45, 99])

    decoded = synth_predict.decode_categorical_predictions(
        np.array([1, 2]),
        encoder,
        "forecast_hourly_weather_code",
    )

    assert decoded.tolist() == [45, 99]

    with pytest.raises(ValueError, match="Out-of-range class predictions"):
        synth_predict.decode_categorical_predictions(
            np.array([3]),
            encoder,
            "forecast_hourly_weather_code",
        )


def test_prediction_dispatch_decodes_both_categorical_targets() -> None:
    class ConstantModel:
        def __init__(self, value: float) -> None:
            self.value = value

        def predict(self, feature_frame: pd.DataFrame) -> np.ndarray:
            return np.full(len(feature_frame), self.value)

    models = {
        **{target: ConstantModel(0.0) for target in ERROR_TARGET_COLUMNS},
        CATEGORICAL_TARGET_COLUMNS[0]: ConstantModel(1.0),
        CATEGORICAL_TARGET_COLUMNS[1]: ConstantModel(0.0),
    }
    metadata = {
        "target_columns": list(MODEL_TARGET_COLUMNS),
        "target_grains": synth_predict.TARGET_GRAIN_BY_COLUMN.copy(),
        "model_paths": {},
        "categorical_label_encoders": {
            CATEGORICAL_TARGET_COLUMNS[0]: LabelEncoder().fit([0, 45]),
            CATEGORICAL_TARGET_COLUMNS[1]: LabelEncoder().fit([3, 61]),
        },
    }
    raw = pd.DataFrame(
        {
            "resource_eic": ["A", "A"],
            "date": [pd.Timestamp("2025-01-01").date()] * 2,
            "timestamp": pd.date_range("2025-01-01", periods=2, freq="h", tz="UTC"),
        }
    )

    predictions = synth_predict.predict_targets(
        models,
        pd.DataFrame({"feature": [1.0, 2.0]}),
        metadata,
        raw_frame=raw,
    )

    assert predictions[CATEGORICAL_TARGET_COLUMNS[0]].tolist() == [45, 45]
    assert predictions[CATEGORICAL_TARGET_COLUMNS[1]].tolist() == [3, 3]


def test_synthetic_weather_codes_use_class_predictions() -> None:
    raw = pd.DataFrame(
        {
            "resource_eic": ["A"],
            "date": [pd.Timestamp("2025-01-01").date()],
            "timestamp": [pd.Timestamp("2025-01-01", tz="UTC")],
            **{f"real_{column}": [1.0] for column in OPEN_METEO_WEATHER_COLUMNS},
        }
    )
    predictions = pd.DataFrame(
        {
            **{target: [0.0] for target in ERROR_TARGET_COLUMNS},
            "forecast_hourly_weather_code": [45],
            "forecast_daily_weather_code": [61],
        }
    )

    output = synth_predict.build_output_frame(raw, predictions)

    assert output.loc[0, "hourly_weather_code"] == 45
    assert output.loc[0, "daily_weather_code"] == 61
    assert output[list(DATABASE_DERIVED_WEATHER_COLUMNS)].isna().all().all()
    assert output.loc[0, "hourly_temperature_2m"] == 1.0
    assert output.loc[0, "daily_sunrise"] == 1.0
