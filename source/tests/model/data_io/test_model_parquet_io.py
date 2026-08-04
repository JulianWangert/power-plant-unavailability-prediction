from __future__ import annotations

from collections.abc import Iterator
import logging
import os
from pathlib import Path

import pandas as pd
import pytest

from model.data_io import parquet_io as parquet_io_module
from model.data_io.streaming import runtime as streaming_runtime_module
from model.data_io.contracts import (
    ANALYTICS_ACTIVE_TARGET_COLUMNS,
    CATEGORICAL_FEATURE_COLUMNS,
    DEFAULT_INFORMATION_SET,
    DEFAULT_PARQUET_CHUNK_ROWS,
    DEFAULT_PARQUET_PATH,
    DEFAULT_TARGET_COLUMN,
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
    KNOWN_AT_T_PARQUET_PATH,
    KNOWN_AT_T_SMARD_PARQUET_PATH,
    KNOWN_FUTURES_PARQUET_PATH,
    KNOWN_FUTURES_SMARD_PARQUET_PATH,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_NO_PEGEL_BASELINE,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    MODEL_TYPE_SMARD,
    RESOURCE_GROUP_ID_COLUMN,
    excluded_future_feature_columns,
    parquet_path_for_information_set,
    parquet_path_for_model_profile,
)
from model.data_io.parquet_io import (
    infer_outage_time_split_from_parquet,
    infer_outage_time_validation_split_from_parquet,
    iter_outage_parquet_frame_batches,
    iter_parquet_frame_batches,
    load_parquet_split_metadata,
    parquet_schema_columns,
    validate_parquet_input_for_profile,
)
from model.data_io.streaming.contracts import (
    OPTUNA_SAMPLING_STRATEGIES,
    StreamingSplit,
)
from model.data_io.streaming.runtime import (
    load_optuna_case_control_time_window_frame,
    load_streaming_time_window_frame,
    load_streaming_tuning_frame,
)

PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)


def _write_parquet(
    path: Path,
    frame: pd.DataFrame,
    *,
    row_group_size: int = 2,
) -> None:
    parquet_frame = frame.copy()
    for column in CATEGORICAL_FEATURE_COLUMNS:
        if column in parquet_frame.columns:
            parquet_frame[column] = parquet_frame[column].astype("string")
    parquet_frame.to_parquet(
        path,
        index=False,
        engine="pyarrow",
        row_group_size=row_group_size,
    )


def test_default_parquet_paths_are_under_model_outputs() -> None:
    expected_output_dir = PROJECT_ROOT / "outputs" / "model" / "data_io"

    assert DEFAULT_INFORMATION_SET == INFORMATION_SET_KNOWN_AT_T
    assert KNOWN_AT_T_PARQUET_PATH == expected_output_dir / "known_at_t.parquet"
    assert KNOWN_FUTURES_PARQUET_PATH == expected_output_dir / "known_futures.parquet"
    assert DEFAULT_PARQUET_PATH == KNOWN_AT_T_PARQUET_PATH
    assert (
        parquet_path_for_information_set(INFORMATION_SET_KNOWN_AT_T)
        == KNOWN_AT_T_PARQUET_PATH
    )
    assert (
        parquet_path_for_information_set(INFORMATION_SET_KNOWN_FUTURES)
        == KNOWN_FUTURES_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(INFORMATION_SET_KNOWN_AT_T, MODEL_TYPE_BASELINE)
        == KNOWN_AT_T_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(
            INFORMATION_SET_KNOWN_AT_T,
            MODEL_TYPE_CALENDAR_HISTORY,
        )
        == KNOWN_AT_T_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(
            INFORMATION_SET_KNOWN_FUTURES,
            MODEL_TYPE_CALENDAR_HISTORY,
        )
        == KNOWN_FUTURES_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(
            INFORMATION_SET_KNOWN_AT_T,
            MODEL_TYPE_NO_PEGEL_BASELINE,
        )
        == KNOWN_AT_T_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(
            INFORMATION_SET_KNOWN_FUTURES,
            MODEL_TYPE_NO_PEGEL_BASELINE,
        )
        == KNOWN_FUTURES_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(
            INFORMATION_SET_KNOWN_AT_T,
            MODEL_TYPE_PAIRED_BASELINE,
        )
        == KNOWN_AT_T_SMARD_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(INFORMATION_SET_KNOWN_AT_T, MODEL_TYPE_SMARD)
        == KNOWN_AT_T_SMARD_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(
            INFORMATION_SET_KNOWN_FUTURES,
            MODEL_TYPE_PAIRED_BASELINE,
        )
        == KNOWN_FUTURES_SMARD_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(
            INFORMATION_SET_KNOWN_AT_T,
            MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
        )
        == KNOWN_AT_T_SMARD_PARQUET_PATH
    )
    assert (
        parquet_path_for_model_profile(
            INFORMATION_SET_KNOWN_FUTURES,
            MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
        )
        == KNOWN_FUTURES_SMARD_PARQUET_PATH
    )
    assert DEFAULT_PARQUET_CHUNK_ROWS == 25_000


def test_known_at_t_excludes_observed_future_predictors_but_keeps_targets() -> None:
    columns = (
        "available_mw_lag_1h",
        "forecast_hourly_temperature_2m_lead_168h",
        "actual_generation_gas_lead_1h",
        "rebap_preis_avg_next_24h",
        "new_unplanned_outage_start_next_0_1h",
    )

    assert excluded_future_feature_columns(
        columns,
        information_set=INFORMATION_SET_KNOWN_AT_T,
    ) == (
        "actual_generation_gas_lead_1h",
        "rebap_preis_avg_next_24h",
    )
    assert (
        excluded_future_feature_columns(
            columns,
            information_set=INFORMATION_SET_KNOWN_FUTURES,
        )
        == ()
    )


def test_projected_parquet_batches_are_bounded_and_keep_source_order(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    frame = pd.DataFrame(
        {
            "resource_eic": [f"r{index}" for index in range(7)],
            "timestamp": pd.date_range("2024-01-01", periods=7, freq="h", tz="UTC"),
            "feature": list(range(7)),
            "ignored": list(range(10, 17)),
        }
    )
    _write_parquet(input_parquet, frame, row_group_size=3)

    batches = list(
        iter_parquet_frame_batches(
            input_parquet,
            columns=("timestamp", "feature"),
            batch_rows=2,
        )
    )

    assert all(0 < len(batch) <= 2 for batch in batches)
    loaded = pd.concat(batches, ignore_index=True)
    assert list(loaded.columns) == ["timestamp", "feature"]
    assert loaded["feature"].tolist() == list(range(7))


def test_parquet_batch_generator_closes_file_when_consumer_stops_early(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "early_stop.parquet"
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "timestamp": pd.date_range(
                    "2024-01-01",
                    periods=4,
                    freq="h",
                    tz="UTC",
                ),
                "resource_eic": ["r1", "r2", "r3", "r4"],
            }
        ),
    )
    class TrackingParquetFile:
        def __init__(self, path: Path) -> None:
            self.delegate = parquet_io_module.pq.ParquetFile(path)
            self.closed = False

        def __getattr__(self, name: str) -> object:
            return getattr(self.delegate, name)

        def close(self) -> None:
            self.closed = True
            self.delegate.close()

    opened_files: list[TrackingParquetFile] = []

    def open_tracking_file(path: Path) -> TrackingParquetFile:
        opened_file = TrackingParquetFile(path)
        opened_files.append(opened_file)
        return opened_file

    monkeypatch.setattr(
        parquet_io_module,
        "_open_parquet_file",
        open_tracking_file,
    )
    batches = iter_parquet_frame_batches(
        input_parquet,
        columns=("timestamp", "resource_eic"),
        batch_rows=1,
    )

    next(batches)
    assert not opened_files[0].closed
    batches.close()

    assert opened_files[0].closed


def test_adjacent_manifest_is_mandatory_and_validated(tmp_path: Path) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "timestamp": [pd.Timestamp("2024-01-01T00:00:00Z")],
                "resource_eic": ["r1"],
            }
        ),
    )
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")

    with pytest.raises(RuntimeError, match="Model-data manifest has invalid keys"):
        parquet_schema_columns(input_parquet)


def test_profile_validation_keeps_standalone_parquet_schema_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "standalone_fixture.parquet"
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "timestamp": [pd.Timestamp("2024-01-01T00:00:00Z")],
                "resource_eic": ["r1"],
            }
        ),
    )
    monkeypatch.setattr(
        parquet_io_module,
        "validate_parquet_file_for_profile",
        lambda *_args, **_kwargs: pytest.fail(
            "standalone Parquet unexpectedly required an official profile"
        ),
    )

    validated_path = validate_parquet_input_for_profile(
        input_parquet,
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_BASELINE,
    )

    assert validated_path == input_parquet


@pytest.mark.parametrize(
    ("file_name", "information_set", "model_type", "passes"),
    [
        (
            "known_at_t_smard.parquet",
            INFORMATION_SET_KNOWN_AT_T,
            MODEL_TYPE_BASELINE,
            False,
        ),
        (
            "known_futures.parquet",
            INFORMATION_SET_KNOWN_AT_T,
            MODEL_TYPE_BASELINE,
            False,
        ),
        (
            "known_at_t_smard.parquet",
            INFORMATION_SET_KNOWN_AT_T,
            MODEL_TYPE_PAIRED_BASELINE,
            True,
        ),
        (
            "known_at_t_smard.parquet",
            INFORMATION_SET_KNOWN_AT_T,
            MODEL_TYPE_SMARD,
            True,
        ),
        (
            "known_at_t_smard.parquet",
            INFORMATION_SET_KNOWN_AT_T,
            MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
            True,
        ),
    ],
)
def test_profile_validation_enforces_manifest_profile_mapping(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    file_name: str,
    information_set: str,
    model_type: str,
    passes: bool,
) -> None:
    input_parquet = tmp_path / file_name
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "timestamp": [pd.Timestamp("2024-01-01T00:00:00Z")],
                "resource_eic": ["r1"],
            }
        ),
    )
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text("{}", encoding="utf-8")

    def validate_profile_mapping(
        path: Path,
        *,
        information_set: str,
        model_type: str,
        manifest_path: Path,
    ) -> dict[str, object]:
        expected_name = parquet_path_for_model_profile(
            information_set,
            model_type,
        ).name
        if path.name != expected_name:
            raise RuntimeError("Model profile path does not match its manifest mapping")
        assert manifest_path == tmp_path / "manifest.json"
        return {}

    monkeypatch.setattr(
        parquet_io_module,
        "validate_parquet_file_for_profile",
        validate_profile_mapping,
    )

    if passes:
        assert validate_parquet_input_for_profile(
            input_parquet,
            information_set=information_set,
            model_type=model_type,
        ) == input_parquet
    else:
        with pytest.raises(RuntimeError, match="profile path"):
            validate_parquet_input_for_profile(
                input_parquet,
                information_set=information_set,
                model_type=model_type,
            )


def test_outage_parquet_reader_filters_metadata_and_normalizes_utc(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": ["r1", "r2", "r3"],
                "timestamp": pd.date_range(
                    "2024-01-01", periods=3, freq="h", tz="UTC"
                ),
                "doc_type": ["A", "B", "C"],
                "business_type": ["x", "y", "z"],
                "lat": [51.0, 52.0, 53.0],
                "state": ["NW", "BY", "NW"],
                "unplanned_outage": [False, False, False],
                DEFAULT_TARGET_COLUMN: [False, True, False],
            }
        ),
    )

    batches = list(
        iter_outage_parquet_frame_batches(
            input_parquet=input_parquet,
            target_column=DEFAULT_TARGET_COLUMN,
            batch_rows=2,
            include_all_targets=False,
        )
    )

    loaded = pd.concat(batches, ignore_index=True)
    assert len(batches) == 2
    assert "doc_type" not in loaded.columns
    assert "business_type" not in loaded.columns
    assert {"resource_eic", "timestamp", "lat", "state"}.issubset(loaded.columns)
    assert str(loaded["timestamp"].dt.tz) == "UTC"


def test_outage_parquet_reader_uses_fixed_feature_allowlist(tmp_path: Path) -> None:
    input_parquet = tmp_path / "allowlisted.parquet"
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": ["r1", "r2"],
                "timestamp": pd.date_range(
                    "2024-01-01", periods=2, freq="h", tz="UTC"
                ),
                "unplanned_outage": [False, False],
                "lat": [51.0, 52.0],
                "unexpected_extra": [100.0, 200.0],
                DEFAULT_TARGET_COLUMN: [False, True],
            }
        ),
    )

    loaded = pd.concat(
        iter_outage_parquet_frame_batches(
            input_parquet=input_parquet,
            target_column=DEFAULT_TARGET_COLUMN,
            batch_rows=2,
            include_all_targets=False,
            allowed_feature_columns=("resource_eic", "lat", "unplanned_outage"),
        ),
        ignore_index=True,
    )

    assert list(loaded.columns) == [
        "resource_eic",
        "timestamp",
        "unplanned_outage",
        "lat",
        DEFAULT_TARGET_COLUMN,
    ]
    assert "unexpected_extra" not in loaded.columns


def test_outage_parquet_reader_rejects_missing_allowlisted_feature(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "missing_allowlisted.parquet"
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": ["r1"],
                "timestamp": [pd.Timestamp("2024-01-01T00:00:00Z")],
                "unplanned_outage": [False],
                DEFAULT_TARGET_COLUMN: [False],
            }
        ),
    )

    with pytest.raises(RuntimeError, match="absent from the Parquet schema"):
        list(
            iter_outage_parquet_frame_batches(
                input_parquet=input_parquet,
                target_column=DEFAULT_TARGET_COLUMN,
                allowed_feature_columns=("resource_eic", "lat", "unplanned_outage"),
            )
        )


def test_categorical_parquet_values_keep_one_representation_across_batches(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "categorical.parquet"
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": ["r1", "r2", "r3", "r4"],
                "timestamp": pd.date_range(
                    "2024-01-01", periods=4, freq="h", tz="UTC"
                ),
                "nearest_station_number": ["100", "101", "100", None],
                "unplanned_outage": [False] * 4,
                DEFAULT_TARGET_COLUMN: [False, True, False, True],
            }
        ),
    )

    batches = list(
        iter_outage_parquet_frame_batches(
            input_parquet=input_parquet,
            target_column=DEFAULT_TARGET_COLUMN,
            batch_rows=2,
            include_all_targets=False,
        )
    )

    assert all(
        isinstance(batch["nearest_station_number"].dtype, pd.CategoricalDtype)
        for batch in batches
    )
    values = pd.concat(
        [batch["nearest_station_number"].astype("string") for batch in batches],
        ignore_index=True,
    )
    assert values.dropna().tolist() == ["100", "101", "100"]
    assert int(values.isna().sum()) == 1


def test_start_riskset_and_limit_are_applied_before_time_partition(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "riskset.parquet"
    timestamps = pd.date_range("2024-01-01", periods=6, freq="h", tz="UTC")
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": ["r1"] * 6,
                "timestamp": timestamps,
                "unplanned_outage": [True, False, True, False, False, False],
                DEFAULT_TARGET_COLUMN: [False, False, True, True, False, True],
            }
        ),
    )

    heldout = pd.concat(
        iter_outage_parquet_frame_batches(
            input_parquet=input_parquet,
            target_column=DEFAULT_TARGET_COLUMN,
            limit=3,
            batch_rows=2,
            split_timestamp=timestamps[4],
            split_partition="test",
        ),
        ignore_index=True,
    )

    assert heldout["timestamp"].tolist() == [timestamps[4]]
    all_eligible = pd.concat(
        iter_outage_parquet_frame_batches(
            input_parquet=input_parquet,
            target_column=DEFAULT_TARGET_COLUMN,
            batch_rows=2,
        ),
        ignore_index=True,
    )
    assert all_eligible["timestamp"].tolist() == [
        timestamps[1],
        timestamps[3],
        timestamps[4],
        timestamps[5],
    ]


def test_active_target_does_not_apply_start_riskset(tmp_path: Path) -> None:
    input_parquet = tmp_path / "active.parquet"
    active_target = ANALYTICS_ACTIVE_TARGET_COLUMNS[0]
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": ["r1"] * 4,
                "timestamp": pd.date_range(
                    "2024-01-01", periods=4, freq="h", tz="UTC"
                ),
                "unplanned_outage": [False, True, False, True],
                DEFAULT_TARGET_COLUMN: [False, False, True, False],
                active_target: [True, True, False, True],
            }
        ),
    )

    rows = pd.concat(
        iter_outage_parquet_frame_batches(
            input_parquet=input_parquet,
            target_column=active_target,
            batch_rows=2,
            include_all_targets=False,
        ),
        ignore_index=True,
    )

    assert len(rows) == 4


def test_outage_parquet_reader_logs_invalid_timestamp_rows(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    input_parquet = tmp_path / "invalid_timestamp.parquet"
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": ["r1", "r_bad"],
                "timestamp": ["2024-01-01T00:00:00Z", "not-a-timestamp"],
                "feature": [1.0, 2.0],
                "unplanned_outage": [False, False],
                DEFAULT_TARGET_COLUMN: [False, True],
            }
        ),
    )

    with caplog.at_level(logging.ERROR, logger="model.data_io.parquet_io"):
        with pytest.raises(ValueError, match="Invalid timestamp value"):
            list(
                iter_outage_parquet_frame_batches(
                    input_parquet=input_parquet,
                    target_column=DEFAULT_TARGET_COLUMN,
                    batch_rows=2,
                )
            )

    assert "row_index" in caplog.text
    assert "r_bad" in caplog.text
    assert "not-a-timestamp" in caplog.text


def test_split_metadata_indexes_all_targets_once_and_resource_groups(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    active_target = ANALYTICS_ACTIVE_TARGET_COLUMNS[0]
    timestamps = pd.date_range("2024-01-01", periods=6, freq="h", tz="UTC")
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": [f"r{index % 2}" for index in range(6)],
                RESOURCE_GROUP_ID_COLUMN: [f"plant_{index % 2}" for index in range(6)],
                "timestamp": timestamps,
                "unplanned_outage": [False] * 6,
                DEFAULT_TARGET_COLUMN: [False, True] * 3,
                active_target: [True, False] * 3,
            }
        ),
    )
    monkeypatch.setattr(
        parquet_io_module,
        "_write_split_metadata_cache",
        lambda *_args, **_kwargs: None,
    )
    signature_paths: list[Path] = []
    input_file_signature = parquet_io_module.input_file_signature

    def tracking_input_file_signature(path: str | Path) -> str:
        signature_paths.append(Path(path).resolve())
        return input_file_signature(path)

    monkeypatch.setattr(
        parquet_io_module,
        "input_file_signature",
        tracking_input_file_signature,
    )

    first = load_parquet_split_metadata(
        input_parquet,
        target_column=DEFAULT_TARGET_COLUMN,
        limit=None,
        batch_rows=2,
    )
    assert signature_paths == [input_parquet.resolve()] * 2
    monkeypatch.setattr(
        parquet_io_module,
        "_build_parquet_split_metadata",
        lambda *args, **kwargs: pytest.fail("split metadata cache was rebuilt"),
    )
    monkeypatch.setattr(
        parquet_io_module,
        "_read_split_metadata_cache",
        lambda *args, **kwargs: pytest.fail("split metadata JSON was reparsed"),
    )
    second = load_parquet_split_metadata(
        input_parquet,
        target_column=active_target,
        limit=None,
        batch_rows=2,
    )

    expected_hash_count = 3 if parquet_io_module._FULL_HASH_MEMORY_CACHE_HITS else 2
    assert signature_paths == [input_parquet.resolve()] * expected_hash_count
    assert first["ordered_by_timestamp"] is True
    assert second["ordered_by_timestamp"] is True
    assert first["resource_class_counts"]["r0"] == {
        "rows": 3,
        "positives": 0,
        "negatives": 3,
    }
    assert second["resource_class_counts"]["r0"]["positives"] == 3
    assert first["resource_group_source"] == RESOURCE_GROUP_ID_COLUMN
    assert first["resource_group_by_resource"] == {
        "r0": "plant_0",
        "r1": "plant_1",
    }


def test_split_metadata_posix_memory_cache_uses_file_state_without_rehashing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_path = tmp_path / "analytics.parquet"
    input_path.write_bytes(b"original")
    metadata: dict[str, object] = {
        "input_signature": parquet_io_module.input_file_signature(input_path),
        "targets": {},
    }
    signature_paths: list[Path] = []
    input_file_signature = parquet_io_module.input_file_signature

    def tracking_input_file_signature(path: str | Path) -> str:
        signature_paths.append(Path(path).resolve())
        return input_file_signature(path)

    monkeypatch.setattr(
        parquet_io_module,
        "_FULL_HASH_MEMORY_CACHE_HITS",
        False,
    )
    monkeypatch.setattr(
        parquet_io_module,
        "input_file_signature",
        tracking_input_file_signature,
    )
    assert parquet_io_module._cache_split_metadata_in_memory(input_path, None, metadata)

    assert parquet_io_module._memory_cached_split_metadata(input_path, None) is metadata
    assert signature_paths == [input_path.resolve()]

    input_path.write_bytes(b"changed-size")

    assert parquet_io_module._memory_cached_split_metadata(input_path, None) is None
    assert signature_paths == [input_path.resolve()]


def test_split_metadata_windows_memory_cache_hashes_same_size_rewrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_path = tmp_path / "analytics.parquet"
    input_path.write_bytes(b"original")
    original_stat = input_path.stat()
    metadata: dict[str, object] = {
        "input_signature": parquet_io_module.input_file_signature(input_path),
        "targets": {},
    }
    signature_paths: list[Path] = []
    input_file_signature = parquet_io_module.input_file_signature

    def tracking_input_file_signature(path: str | Path) -> str:
        signature_paths.append(Path(path).resolve())
        return input_file_signature(path)

    monkeypatch.setattr(
        parquet_io_module,
        "_FULL_HASH_MEMORY_CACHE_HITS",
        True,
    )
    monkeypatch.setattr(
        parquet_io_module,
        "_file_state",
        lambda _path: (1, 2, len(b"original"), 3, 4),
    )
    monkeypatch.setattr(
        parquet_io_module,
        "input_file_signature",
        tracking_input_file_signature,
    )
    assert parquet_io_module._cache_split_metadata_in_memory(input_path, None, metadata)
    assert parquet_io_module._memory_cached_split_metadata(input_path, None) is metadata

    input_path.write_bytes(b"modified")
    os.utime(
        input_path,
        ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns),
    )

    changed_stat = input_path.stat()
    assert changed_stat.st_size == original_stat.st_size
    assert changed_stat.st_mtime_ns == original_stat.st_mtime_ns
    assert parquet_io_module._memory_cached_split_metadata(input_path, None) is None
    assert signature_paths == [input_path.resolve()] * 3


def test_split_metadata_cache_rejects_atomic_replace_during_hash(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_path = tmp_path / "analytics.parquet"
    input_path.write_bytes(b"original")
    replacement_path = tmp_path / "replacement.parquet"
    metadata: dict[str, object] = {
        "input_signature": parquet_io_module.input_file_signature(input_path),
        "targets": {},
    }
    input_file_signature = parquet_io_module.input_file_signature
    file_states = iter(
        (
            (1, 2, len(b"original"), 3, 4),
            (1, 5, len(b"replaced"), 3, 4),
        )
    )

    monkeypatch.setattr(
        parquet_io_module,
        "_file_state",
        lambda _path: next(file_states),
    )

    def replace_during_hash(path: str | Path) -> str:
        signature = input_file_signature(path)
        replacement_path.write_bytes(b"replaced")
        replacement_path.replace(input_path)
        return signature

    monkeypatch.setattr(
        parquet_io_module,
        "input_file_signature",
        replace_during_hash,
    )

    with pytest.raises(RuntimeError, match="changed while split metadata"):
        parquet_io_module._cache_split_metadata_in_memory(input_path, None, metadata)

    assert parquet_io_module._memory_cached_split_metadata(input_path, None) is None


def test_split_metadata_cache_rejects_atomic_replace_during_metadata_build(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_path = tmp_path / "analytics.parquet"
    input_path.write_bytes(b"original")
    original_stat = input_path.stat()
    replacement_path = tmp_path / "replacement.parquet"
    monkeypatch.setattr(
        parquet_io_module,
        "_file_state",
        lambda _path: (1, 2, len(b"original"), 3, 4),
    )

    def build_after_rewrite(
        *_args: object,
        **_kwargs: object,
    ) -> dict[str, object]:
        replacement_path.write_bytes(b"modified")
        os.utime(
            replacement_path,
            ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns),
        )
        replacement_path.replace(input_path)
        return {
            "version": parquet_io_module.SPLIT_METADATA_CACHE_VERSION,
            "input_signature": None,
            "limit": None,
            "ordered_by_timestamp": True,
            "targets": {DEFAULT_TARGET_COLUMN: {}},
        }

    monkeypatch.setattr(
        parquet_io_module,
        "_build_parquet_split_metadata",
        build_after_rewrite,
    )

    with pytest.raises(
        RuntimeError, match="changed while split metadata was being built"
    ):
        load_parquet_split_metadata(
            input_path,
            target_column=DEFAULT_TARGET_COLUMN,
            limit=None,
            batch_rows=1,
        )

    assert parquet_io_module._memory_cached_split_metadata(input_path, None) is None


def test_split_metadata_rejects_conflicting_resource_groups(tmp_path: Path) -> None:
    input_parquet = tmp_path / "conflicting.parquet"
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": ["r1", "r1"],
                RESOURCE_GROUP_ID_COLUMN: ["plant_a", "plant_b"],
                "timestamp": pd.date_range(
                    "2024-01-01", periods=2, freq="h", tz="UTC"
                ),
                "unplanned_outage": [False, False],
                DEFAULT_TARGET_COLUMN: [False, True],
            }
        ),
        row_group_size=1,
    )

    with pytest.raises(RuntimeError, match="maps to multiple resource_group_id"):
        load_parquet_split_metadata(
            input_parquet,
            target_column=DEFAULT_TARGET_COLUMN,
            limit=None,
            batch_rows=1,
        )


def test_ordered_train_reader_prunes_row_groups(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "ordered.parquet"
    timestamps = pd.date_range("2024-01-01", periods=10, freq="h", tz="UTC")
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": [f"r{index % 2}" for index in range(10)],
                "timestamp": timestamps,
                "unplanned_outage": [False] * 10,
                DEFAULT_TARGET_COLUMN: [False, True] * 5,
            }
        ),
        row_group_size=2,
    )
    split_timestamp = infer_outage_time_split_from_parquet(
        input_parquet,
        target_column=DEFAULT_TARGET_COLUMN,
        test_fraction=0.5,
        batch_rows=2,
    )
    observed_row_groups: list[tuple[int, ...] | None] = []
    original_iterator = parquet_io_module.iter_parquet_frame_batches

    def recording_iterator(
        *args: object, **kwargs: object
    ) -> Iterator[pd.DataFrame]:
        row_groups = kwargs.get("row_groups")
        observed_row_groups.append(
            None if row_groups is None else tuple(row_groups)  # type: ignore[arg-type]
        )
        yield from original_iterator(*args, **kwargs)

    monkeypatch.setattr(
        parquet_io_module,
        "iter_parquet_frame_batches",
        recording_iterator,
    )

    train = pd.concat(
        iter_outage_parquet_frame_batches(
            input_parquet=input_parquet,
            target_column=DEFAULT_TARGET_COLUMN,
            split_timestamp=split_timestamp,
            split_partition="train",
            batch_rows=2,
        ),
        ignore_index=True,
    )

    assert train["timestamp"].tolist() == timestamps[:5].tolist()
    assert observed_row_groups == [(0, 1, 2)]


def test_validation_split_and_streaming_runtime_use_parquet(tmp_path: Path) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    timestamps = pd.date_range("2024-01-01", periods=10, freq="h", tz="UTC")
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": [f"r{index % 2}" for index in range(10)],
                "timestamp": timestamps,
                "feature": list(range(10)),
                "unplanned_outage": [False] * 10,
                DEFAULT_TARGET_COLUMN: [False, True] * 5,
            }
        ),
        row_group_size=3,
    )

    validation_start = infer_outage_time_validation_split_from_parquet(
        input_parquet,
        target_column=DEFAULT_TARGET_COLUMN,
        test_fraction=0.2,
        validation_fraction=0.25,
        batch_rows=3,
    )
    test_start = infer_outage_time_split_from_parquet(
        input_parquet,
        target_column=DEFAULT_TARGET_COLUMN,
        test_fraction=0.2,
        batch_rows=3,
    )
    validation = load_streaming_time_window_frame(
        input_parquet=input_parquet,
        target_column=DEFAULT_TARGET_COLUMN,
        start_timestamp=validation_start,
        end_timestamp=test_start,
        chunk_rows=3,
        max_rows=None,
        sampling_strategy="head",
        min_positive_rows=0,
        class_count=2,
        sample_label="validation",
        purge_hours=0,
    )

    assert validation_start == timestamps[6]
    assert test_start == timestamps[8]
    assert validation["timestamp"].tolist() == [timestamps[6], timestamps[7]]


def test_reservoir_tuning_sample_can_exclude_positive_rows(tmp_path: Path) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    timestamps = pd.date_range("2024-01-01", periods=8, freq="h", tz="UTC")
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": [f"r{index}" for index in range(8)],
                "timestamp": timestamps,
                "feature": list(range(8)),
                "unplanned_outage": [False] * 8,
                DEFAULT_TARGET_COLUMN: [
                    False,
                    False,
                    False,
                    False,
                    False,
                    True,
                    False,
                    False,
                ],
            }
        ),
    )

    tuning_frame = load_streaming_tuning_frame(
        input_parquet=input_parquet,
        target_column=DEFAULT_TARGET_COLUMN,
        split=StreamingSplit(split_strategy="time", split_timestamp=timestamps[6]),
        chunk_rows=2,
        train_limit=None,
        max_rows=3,
        sampling_strategy="reservoir",
    )

    assert "reservoir" in OPTUNA_SAMPLING_STRATEGIES
    assert len(tuning_frame) == 3
    assert int(tuning_frame[DEFAULT_TARGET_COLUMN].sum()) == 0


@pytest.mark.parametrize(
    ("positive_count", "negative_count", "max_rows", "expected"),
    (
        (5, 1_000, 80, (5, 45)),
        (25, 1_000, 80, (8, 72)),
        (20_000, 10_000, 160_000, (20_000, 10_000)),
    ),
)
def test_optuna_case_control_pool_is_capped_after_class_sampling(
    positive_count: int,
    negative_count: int,
    max_rows: int,
    expected: tuple[int, int],
) -> None:
    assert (
        streaming_runtime_module._case_control_sample_sizes(
            positive_count=positive_count,
            negative_count=negative_count,
            max_rows=max_rows,
        )
        == expected
    )


def test_optuna_negative_strata_use_proportional_largest_remainder() -> None:
    capacities = streaming_runtime_module._proportional_stratum_capacities(
        {
            (2024, 1, "plant-a"): 5,
            (2024, 1, "plant-b"): 3,
            (2024, 2, "plant-c"): 2,
        },
        sample_rows=2,
    )

    assert capacities == {
        (2024, 1, "plant-a"): 1,
        (2024, 1, "plant-b"): 1,
        (2024, 2, "plant-c"): 0,
    }


def test_optuna_negative_strata_use_utc_and_fallback_only_when_group_absent() -> None:
    chunk = pd.DataFrame(
        {
            "timestamp": [
                "2024-03-31T23:30:00-01:00",
                "2024-04-01T00:30:00+01:00",
            ],
            "resource_eic": ["resource-a", "resource-b"],
        }
    )
    target = pd.Series([0, 0]).to_numpy()

    fallback_strata = streaming_runtime_module._negative_sampling_strata(
        chunk,
        target,
    )

    assert fallback_strata.tolist() == [
        (2024, 2, "resource-a"),
        (2024, 1, "resource-b"),
    ]

    chunk[RESOURCE_GROUP_ID_COLUMN] = ["plant-a", "plant-b"]
    grouped_strata = streaming_runtime_module._negative_sampling_strata(
        chunk,
        target,
    )
    assert grouped_strata.tolist() == [
        (2024, 2, "plant-a"),
        (2024, 1, "plant-b"),
    ]

    chunk.loc[1, RESOURCE_GROUP_ID_COLUMN] = ""
    with pytest.raises(RuntimeError, match="blank values"):
        streaming_runtime_module._negative_sampling_strata(chunk, target)


def test_optuna_time_train_scans_full_window_before_stratified_case_control_cap(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    q1_group_a = pd.date_range("2024-01-01", periods=10, freq="h", tz="UTC")
    q1_group_b = pd.date_range("2024-02-01", periods=20, freq="h", tz="UTC")
    q2_group_a = pd.date_range("2024-04-01", periods=30, freq="h", tz="UTC")
    positive_timestamps = pd.to_datetime(
        ["2024-06-29T00:00:00Z", "2024-06-30T00:00:00Z"]
    )
    timestamps = (
        q1_group_a.append(q1_group_b)
        .append(q2_group_a)
        .append(pd.DatetimeIndex(positive_timestamps))
    )
    resource_groups = ["plant-a"] * 10 + ["plant-b"] * 20 + ["plant-a"] * 30
    resource_groups += ["plant-b"] * 2
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": [f"resource-{group}" for group in resource_groups],
                RESOURCE_GROUP_ID_COLUMN: resource_groups,
                "timestamp": timestamps,
                "feature": range(len(timestamps)),
                "unplanned_outage": [False] * len(timestamps),
                DEFAULT_TARGET_COLUMN: [False] * 60 + [True, True],
            }
        ),
        row_group_size=7,
    )

    tuning_frame = load_optuna_case_control_time_window_frame(
        input_parquet=input_parquet,
        target_column=DEFAULT_TARGET_COLUMN,
        end_timestamp=pd.Timestamp("2024-07-01T00:00:00Z"),
        chunk_rows=8,
        max_rows=20,
        min_positive_rows=0,
        sample_label="Optuna train",
        purge_hours=0,
    )
    differently_chunked_frame = load_optuna_case_control_time_window_frame(
        input_parquet=input_parquet,
        target_column=DEFAULT_TARGET_COLUMN,
        end_timestamp=pd.Timestamp("2024-07-01T00:00:00Z"),
        chunk_rows=11,
        max_rows=20,
        min_positive_rows=0,
        sample_label="Optuna train",
        purge_hours=0,
    )

    positives = tuning_frame.loc[tuning_frame[DEFAULT_TARGET_COLUMN]]
    negatives = tuning_frame.loc[~tuning_frame[DEFAULT_TARGET_COLUMN]].copy()
    negatives["utc_year"] = negatives["timestamp"].dt.year
    negatives["quarter"] = negatives["timestamp"].dt.quarter
    observed_strata = (
        negatives.groupby(
            ["utc_year", "quarter", RESOURCE_GROUP_ID_COLUMN],
            observed=True,
        )
        .size()
        .to_dict()
    )

    assert len(tuning_frame) == 20
    assert positives["timestamp"].tolist() == positive_timestamps.tolist()
    assert observed_strata == {
        (2024, 1, "plant-a"): 3,
        (2024, 1, "plant-b"): 6,
        (2024, 2, "plant-a"): 9,
    }
    pd.testing.assert_frame_equal(tuning_frame, differently_chunked_frame)


def test_optuna_validation_sampling_preserves_natural_class_counts_when_uncapped(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    timestamps = pd.date_range("2024-01-01", periods=31, freq="h", tz="UTC")
    _write_parquet(
        input_parquet,
        pd.DataFrame(
            {
                "resource_eic": ["resource-a"] * len(timestamps),
                "timestamp": timestamps,
                "feature": range(len(timestamps)),
                "unplanned_outage": [False] * len(timestamps),
                DEFAULT_TARGET_COLUMN: [False] * 30 + [True],
            }
        ),
    )

    validation_frame = load_streaming_time_window_frame(
        input_parquet=input_parquet,
        target_column=DEFAULT_TARGET_COLUMN,
        start_timestamp=None,
        end_timestamp=timestamps[-1] + pd.Timedelta(hours=1),
        chunk_rows=5,
        max_rows=100,
        sampling_strategy="reservoir",
        min_positive_rows=0,
        class_count=2,
        sample_label="Optuna validation",
        purge_hours=0,
    )

    assert len(validation_frame) == 31
    assert int(validation_frame[DEFAULT_TARGET_COLUMN].sum()) == 1


def test_optuna_sampling_strategies_do_not_include_input_downsampling() -> None:
    assert "case_control_1_to_9" not in OPTUNA_SAMPLING_STRATEGIES
