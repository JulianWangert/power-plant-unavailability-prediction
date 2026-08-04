from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sklearn.preprocessing import LabelEncoder


from data_pipelines.open_meteo.synth_weather_forecast.inference import (
    predict_synth_forecasts_to_parquet as synth_predict,
)
from data_pipelines.open_meteo.synth_weather_forecast.inference import (
    write_synth_forecasts_to_db as synth_writer,
)
from data_pipelines.open_meteo.synth_weather_forecast.weather_schema import (
    CATEGORICAL_TARGET_COLUMNS,
    ERROR_TARGET_COLUMNS,
    MODEL_TARGET_COLUMNS,
    OPEN_METEO_TABLE_COLUMNS,
    OPEN_METEO_WEATHER_COLUMNS,
)


def _empty_inference_source_frame() -> pd.DataFrame:
    columns: dict[str, pd.Series] = {
        "resource_eic": pd.Series(dtype="string"),
        "date": pd.Series(dtype="datetime64[ns]"),
        "timestamp": pd.Series(dtype="datetime64[ns, UTC]"),
    }
    columns.update(
        {
            f"real_{column}": pd.Series(dtype="float64")
            for column in OPEN_METEO_WEATHER_COLUMNS
        }
    )
    return pd.DataFrame(columns)


def _dst_local_timestamps() -> pd.DatetimeIndex:
    spring = pd.date_range(
        "2025-03-30 00:00",
        "2025-03-31 00:00",
        inclusive="left",
        freq="h",
        tz=synth_predict.LOCAL_TIMEZONE,
    )
    autumn = pd.date_range(
        "2025-10-26 00:00",
        "2025-10-27 00:00",
        inclusive="left",
        freq="h",
        tz=synth_predict.LOCAL_TIMEZONE,
    )
    return spring.append(autumn)


def _inference_source_frame(local_timestamps: pd.DatetimeIndex) -> pd.DataFrame:
    day_values = np.where(local_timestamps.month == 3, 1.0, 2.0)
    values: dict[str, object] = {
        "resource_eic": ["A"] * len(local_timestamps),
        "date": local_timestamps.date,
        "timestamp": local_timestamps.tz_convert("UTC"),
    }
    values.update(
        {
            f"real_{column}": day_values.copy()
            for column in OPEN_METEO_WEATHER_COLUMNS
        }
    )
    values["real_daily_weather_code"] = np.where(
        local_timestamps.month == 3,
        3,
        61,
    )
    return pd.DataFrame(values)


def _synthetic_output_frame(local_timestamps: pd.DatetimeIndex) -> pd.DataFrame:
    values: dict[str, object] = {
        "resource_eic": ["A"] * len(local_timestamps),
        "date": local_timestamps.date,
        "timestamp": local_timestamps.tz_convert("UTC"),
    }
    values.update(
        {column: np.ones(len(local_timestamps)) for column in OPEN_METEO_WEATHER_COLUMNS}
    )
    values["daily_weather_code"] = np.where(
        local_timestamps.month == 3,
        3,
        61,
    )
    return pd.DataFrame(values)[list(OPEN_METEO_TABLE_COLUMNS)]


def test_empty_synth_inference_preserves_row_count_without_custom_metadata(
    tmp_path: Path,
) -> None:
    input_path = tmp_path / "source.parquet"
    output_path = tmp_path / "synth.parquet"
    source_table = pa.Table.from_pandas(
        _empty_inference_source_frame(),
        preserve_index=False,
    )
    pq.write_table(source_table, input_path)

    row_count = synth_predict.write_predictions_to_parquet(
        input_path=input_path,
        output_path=output_path,
        models={},
        metadata={
            "target_columns": list(MODEL_TARGET_COLUMNS),
            "feature_columns": ["real_hourly_temperature_2m"],
            "label_encoder": LabelEncoder().fit(["A"]),
            "resource_eic_freq_map": {"A": 1},
            "categorical_label_encoders": {
                target: LabelEncoder().fit([0, 45])
                for target in CATEGORICAL_TARGET_COLUMNS
            },
        },
        row_group_batch_size=1,
    )

    output_file = pq.ParquetFile(output_path)
    metadata_keys = {
        key.decode("utf-8") for key in (output_file.metadata.metadata or {})
    }

    assert row_count == 0
    assert output_file.metadata.num_rows == 0
    assert not any(key.startswith("open_meteo.") for key in metadata_keys)


def test_streaming_inference_predicts_daily_targets_once_across_dst_row_groups(
    tmp_path: Path,
) -> None:
    class ConstantModel:
        def __init__(self, value: float) -> None:
            self.value = value

        def predict(self, feature_frame: pd.DataFrame) -> np.ndarray:
            return np.full(len(feature_frame), self.value)

    class TrackingDailyModel:
        def __init__(self, *, categorical: bool = False) -> None:
            self.categorical = categorical
            self.call_sizes: list[int] = []

        def predict(self, feature_frame: pd.DataFrame) -> np.ndarray:
            self.call_sizes.append(len(feature_frame))
            if self.categorical:
                return (feature_frame.iloc[:, 0].to_numpy() > 1.5).astype(float)
            return np.zeros(len(feature_frame))

    local_timestamps = _dst_local_timestamps()
    source_frame = _inference_source_frame(local_timestamps)
    input_path = tmp_path / "source.parquet"
    output_path = tmp_path / "synthetic.parquet"
    pq.write_table(
        pa.Table.from_pandas(source_frame, preserve_index=False),
        input_path,
        row_group_size=10,
    )

    daily_models = {
        target: TrackingDailyModel(
            categorical=target == "forecast_daily_weather_code"
        )
        for target in synth_predict.DAILY_MODEL_TARGET_COLUMNS
    }
    models = {
        **{
            target: (
                daily_models[target]
                if target in daily_models
                else ConstantModel(0.0)
            )
            for target in ERROR_TARGET_COLUMNS
        },
        "forecast_hourly_weather_code": ConstantModel(0.0),
        "forecast_daily_weather_code": daily_models[
            "forecast_daily_weather_code"
        ],
    }
    metadata = {
        "target_columns": list(MODEL_TARGET_COLUMNS),
        "target_grains": synth_predict.TARGET_GRAIN_BY_COLUMN.copy(),
        "feature_columns": ["real_hourly_temperature_2m"],
        "label_encoder": LabelEncoder().fit(["A"]),
        "resource_eic_freq_map": {"A": len(source_frame)},
        "model_paths": {},
        "categorical_label_encoders": {
            "forecast_hourly_weather_code": LabelEncoder().fit([0, 45]),
            "forecast_daily_weather_code": LabelEncoder().fit([3, 61]),
        },
    }

    row_count = synth_predict.write_predictions_to_parquet(
        input_path=input_path,
        output_path=output_path,
        models=models,
        metadata=metadata,
        row_group_batch_size=1,
    )
    output = pd.read_parquet(output_path)
    output_local_dates = output["timestamp"].dt.tz_convert(
        synth_predict.LOCAL_TIMEZONE
    ).dt.date

    assert row_count == 48
    assert output_local_dates.value_counts().sort_index().tolist() == [23, 25]
    assert output.groupby(["resource_eic", output_local_dates])[
        "daily_weather_code"
    ].nunique().eq(1).all()
    assert output.groupby(output_local_dates)["daily_weather_code"].first().tolist() == [
        3,
        61,
    ]
    assert all(model.call_sizes == [2] for model in daily_models.values())


def test_streaming_inference_rejects_daily_source_conflict_across_row_groups(
    tmp_path: Path,
) -> None:
    local_timestamps = pd.date_range(
        "2025-01-01 00:00",
        periods=24,
        freq="h",
        tz=synth_predict.LOCAL_TIMEZONE,
    )
    source_frame = _inference_source_frame(local_timestamps)
    source_frame.loc[12:, "real_daily_sunshine_duration"] = 99.0
    input_path = tmp_path / "conflicting_source.parquet"
    pq.write_table(
        pa.Table.from_pandas(source_frame, preserve_index=False),
        input_path,
        row_group_size=12,
    )
    parquet_file = pq.ParquetFile(input_path)
    metadata = {
        "feature_columns": ["real_hourly_temperature_2m"],
        "label_encoder": LabelEncoder().fit(["A"]),
        "resource_eic_freq_map": {"A": len(source_frame)},
    }

    with pytest.raises(ValueError, match="across Parquet row groups"):
        synth_predict.collect_resource_day_feature_rows(
            parquet_file,
            None,
            metadata,
            1,
            context=str(input_path),
        )


@pytest.mark.parametrize(
    "daily_column",
    [
        "daily_weather_code",
        "daily_sunshine_duration",
        "daily_shortwave_radiation_sum",
    ],
)
def test_database_writer_rejects_conflicting_daily_values(
    daily_column: str,
) -> None:
    output = _synthetic_output_frame(_dst_local_timestamps())
    output.loc[1, daily_column] = 99

    with pytest.raises(ValueError, match="conflicting resource-day values"):
        synth_writer.validate_output_frame(output)


def test_database_writer_requires_europe_berlin_local_date() -> None:
    output = _synthetic_output_frame(_dst_local_timestamps())
    output.loc[0, "date"] = pd.Timestamp("2025-03-29").date()

    with pytest.raises(ValueError, match="Europe/Berlin"):
        synth_writer.validate_output_frame(output)


def test_synth_output_contract_rejects_unexpected_columns() -> None:
    dataframe = pd.DataFrame(columns=[*OPEN_METEO_TABLE_COLUMNS, "unexpected"])

    with pytest.raises(ValueError, match="unexpected columns: unexpected"):
        synth_writer.validate_output_frame(dataframe)


def test_database_contract_requires_exact_columns_and_primary_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_columns = {"resource_eic": "text", "timestamp": "timestamp with time zone"}
    monkeypatch.setattr(
        synth_writer,
        "get_relation_column_types",
        lambda connection, relation_name: {**expected_columns, "legacy": "text"},
    )
    monkeypatch.setattr(
        synth_writer,
        "get_relation_not_null_columns",
        lambda connection, relation_name: {"resource_eic", "timestamp"},
    )
    monkeypatch.setattr(
        synth_writer,
        "get_relation_primary_keys",
        lambda connection, relation_name: [],
    )

    with pytest.raises(ValueError, match="unexpected columns: legacy") as exc_info:
        synth_writer.validate_relation_column_contract(
            object(),
            "open_meteo.example",
            expected_columns,
            migration_hint="Run migration.",
            required_not_null_columns={"resource_eic", "timestamp"},
            primary_key_columns=("resource_eic", "timestamp"),
        )

    assert "expected primary key: (resource_eic, timestamp)" in str(exc_info.value)


class _ScalarResult:
    def __init__(self, value: int) -> None:
        self.value = value

    def scalar_one(self) -> int:
        return self.value


class _CountConnection:
    def __init__(self, row_count: int) -> None:
        self.row_count = row_count

    def execute(self, _statement: object) -> _ScalarResult:
        return _ScalarResult(self.row_count)


def test_database_writer_checks_current_source_row_count() -> None:
    synth_writer.validate_source_row_count(_CountConnection(3), 3)

    with pytest.raises(ValueError, match="current inference source"):
        synth_writer.validate_source_row_count(_CountConnection(3), 2)
