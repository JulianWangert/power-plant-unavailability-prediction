from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import numpy as np
import pandas as pd
import pytest
from sqlalchemy.exc import SQLAlchemyError


from database import table_refresh
from data_pipelines.postgres.matching import (
    build_mastr_name_matches as mastr_matching,
)
from data_pipelines.postgres.matching import (
    build_smard_name_matches as smard_matching,
)
from data_pipelines.postgres.model_views import rebuild_model_views
from data_pipelines.entsoe.api_requests import week_ahead_load_forecast
from data_pipelines.open_meteo.api import historical_weather_forecast
from data_pipelines.open_meteo.api import open_meteo_common
from data_pipelines.pegel_online.api_requests import get_stations as pegel_stations
from data_pipelines.pegel_online.api_requests import (
    get_time_series_air_temperature as pegel_air_temperature,
)
from data_pipelines.pegel_online.api_requests import (
    get_time_series_water_levels as pegel_water_levels,
)
from data_pipelines.pegel_online.api_requests import (
    get_time_series_water_temperature as pegel_water_temperature,
)
from data_pipelines.pegel_online.api_requests import pegel_online_api_main
from data_pipelines.pegel_online.api_requests import (
    measurement_sync as pegel_measurement_sync,
)
from data_pipelines.pegel_online.api_requests.measurement_time import (
    format_api_start,
    normalize_api_timestamps,
)
from data_pipelines.pegel_online.web_scraper import historical_archive
from data_pipelines.pegel_online.web_scraper import water_levels_webscraper
from data_pipelines.smard import import_generation_time_series as smard_import
from data_pipelines.smard.import_generation_time_series import _parse_smard_timestamps


def test_week_ahead_query_uses_entsoe_process_type_a31() -> None:
    calls: list[dict[str, object]] = []

    class FakeClient:
        def query_load_forecast(
            self, country_code: str, **kwargs: object
        ) -> pd.DataFrame:
            calls.append({"country_code": country_code, **kwargs})
            return pd.DataFrame(
                {"Forecasted Load": [1.0]},
                index=pd.DatetimeIndex([pd.Timestamp("2024-01-01", tz="UTC")]),
            )

    result = week_ahead_load_forecast.query_load_forecast_with_retries(
        FakeClient(),
        "DE",
        pd.Timestamp("2024-01-01", tz="UTC"),
        pd.Timestamp("2025-01-01", tz="UTC"),
        max_attempts=1,
    )

    assert result is not None
    assert calls[0]["process_type"] == "A31"


def test_current_open_meteo_client_does_not_use_persistent_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uncached_session = object()
    cached_session = object()
    monkeypatch.setattr(open_meteo_common.requests, "Session", lambda: uncached_session)
    monkeypatch.setattr(
        open_meteo_common.requests_cache,
        "CachedSession",
        lambda *args, **kwargs: cached_session,
    )
    monkeypatch.setattr(open_meteo_common, "retry", lambda session, **kwargs: session)
    monkeypatch.setattr(
        open_meteo_common.openmeteo_requests,
        "Client",
        lambda session: session,
    )

    assert (
        open_meteo_common.create_openmeteo_client(cache_responses=False)
        is uncached_session
    )
    assert open_meteo_common.create_openmeteo_client() is cached_session


def test_recursive_historical_forecast_split_covers_every_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requested_ranges: list[tuple[str, str]] = []

    def fake_fetch(
        lat: float,
        lon: float,
        resource_eic: str,
        start_date: str,
        end_date: str,
        openmeteo_client: object,
    ) -> pd.DataFrame:
        requested_ranges.append((start_date, end_date))
        if start_date != end_date:
            raise RuntimeError("504 Gateway Timeout")
        return pd.DataFrame({"date": [date.fromisoformat(start_date)]})

    monkeypatch.setattr(
        historical_weather_forecast,
        "_fetch_historical_forecast_chunk",
        fake_fetch,
    )
    result = historical_weather_forecast._fetch_historical_forecast_recursive(
        0.0,
        0.0,
        "resource",
        "2024-01-01",
        "2024-01-03",
        object(),
    )

    assert result is not None
    assert result["date"].tolist() == [
        date(2024, 1, 1),
        date(2024, 1, 2),
        date(2024, 1, 3),
    ]
    assert ("2024-01-01", "2024-01-01") in requested_ranges
    assert ("2024-01-03", "2024-01-03") in requested_ranges


def test_pegel_timestamps_preserve_distinct_dst_offsets() -> None:
    parsed = normalize_api_timestamps(
        pd.Series(
            [
                "2024-10-27T02:30:00+02:00",
                "2024-10-27T02:30:00+01:00",
            ]
        )
    )

    assert str(parsed.dtype) == "datetime64[us, UTC]"
    assert parsed.iloc[0] == pd.Timestamp("2024-10-27T00:30:00Z")
    assert parsed.iloc[1] == pd.Timestamp("2024-10-27T01:30:00Z")
    with pytest.raises(ValueError, match="TIMESTAMPTZ"):
        format_api_start(pd.Timestamp("2024-01-01"), "P1D")


class _ScalarResult:
    def scalar(self) -> None:
        return None


class _FakeConnection:
    def execute(self, *_args: object, **_kwargs: object) -> _ScalarResult:
        return _ScalarResult()

    def commit(self) -> None:
        return None


class _FakeEngine:
    @contextmanager
    def connect(self) -> Iterator[_FakeConnection]:
        yield _FakeConnection()

    @contextmanager
    def begin(self) -> Iterator[_FakeConnection]:
        yield _FakeConnection()


class _MeasurementResponse:
    def __init__(self, status_code: int, payload: object) -> None:
        self.status_code = status_code
        self.payload = payload

    def json(self) -> object:
        return self.payload


@pytest.mark.parametrize(
    ("module", "sync_name"),
    [
        (pegel_water_levels, "sync_water_levels"),
        (pegel_water_temperature, "sync_water_temperature"),
        (pegel_air_temperature, "sync_air_temperature"),
    ],
)
def test_pegel_measurement_sync_collects_http_and_parse_errors(
    module: object,
    sync_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    station_uuids = ["http-error", "parse-error", "valid-empty"]
    responses = iter(
        [
            _MeasurementResponse(500, None),
            _MeasurementResponse(200, {"unexpected": "object"}),
            _MeasurementResponse(200, []),
        ]
    )
    requested_urls: list[str] = []

    class FakeSession:
        def __init__(self) -> None:
            self.closed = False

        def __enter__(self) -> FakeSession:
            return self

        def __exit__(self, *_args: object) -> None:
            self.closed = True

        def get(self, url: str, **_kwargs: object) -> _MeasurementResponse:
            requested_urls.append(url)
            return next(responses)

    session = FakeSession()
    monkeypatch.setattr(
        pegel_measurement_sync.pd,
        "read_sql",
        lambda *_args, **_kwargs: pd.DataFrame({"uuid": station_uuids}),
    )
    monkeypatch.setattr(pegel_measurement_sync.requests, "Session", lambda: session)

    sync_function = getattr(module, sync_name)
    api_config = SimpleNamespace(
        base_url="https://example.invalid", fallback_timespan="P1D"
    )
    with pytest.raises(RuntimeError) as error_info:
        sync_function(_FakeEngine(), api_config)

    error_message = str(error_info.value)
    assert "2 error(s)" in error_message
    assert "station http-error: HTTP 500" in error_message
    assert "station parse-error: ValueError" in error_message
    assert "valid-empty" not in error_message
    assert len(requested_urls) == 3
    assert session.closed is True


def test_pegel_station_sync_distinguishes_empty_payload_from_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class EmptyResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> list[object]:
            return []

    monkeypatch.setattr(
        pegel_stations.requests, "get", lambda *_args, **_kwargs: EmptyResponse()
    )
    pegel_stations.sync_stations(
        object(), SimpleNamespace(base_url="https://example.invalid")
    )

    class FailedResponse:
        def raise_for_status(self) -> None:
            raise RuntimeError("HTTP 503")

    monkeypatch.setattr(
        pegel_stations.requests, "get", lambda *_args, **_kwargs: FailedResponse()
    )
    with pytest.raises(RuntimeError, match="station endpoint.*HTTP 503"):
        pegel_stations.sync_stations(
            object(), SimpleNamespace(base_url="https://example.invalid")
        )


def test_pegel_station_sync_reports_every_malformed_station_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class MalformedResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> list[object]:
            return [{"uuid": ""}, "not-an-object", {"uuid": "valid"}]

    monkeypatch.setattr(
        pegel_stations.requests, "get", lambda *_args, **_kwargs: MalformedResponse()
    )
    with pytest.raises(RuntimeError) as error_info:
        pegel_stations.sync_stations(
            object(), SimpleNamespace(base_url="https://example.invalid")
        )

    error_message = str(error_info.value)
    assert "2 error(s)" in error_message
    assert "station row 0" in error_message
    assert "station row 1" in error_message


@pytest.mark.parametrize(
    ("module", "sync_name"),
    [
        (pegel_stations, "sync_stations"),
        (pegel_water_levels, "sync_water_levels"),
        (pegel_water_temperature, "sync_water_temperature"),
        (pegel_air_temperature, "sync_air_temperature"),
    ],
)
def test_pegel_standalone_main_propagates_sync_errors(
    module: object,
    sync_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class ExpectedFailure(RuntimeError):
        pass

    def fail_sync(*_args: object, **_kwargs: object) -> None:
        raise ExpectedFailure("sync failed")

    monkeypatch.setattr(module, "get_pegelonline_api_config", lambda: object())
    monkeypatch.setattr(module, "get_postgres_engine", lambda: object())
    monkeypatch.setattr(module, sync_name, fail_sync)

    with pytest.raises(ExpectedFailure, match="sync failed"):
        module.main()


def test_pegel_pipeline_does_not_print_success_after_failure(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        pegel_online_api_main, "get_pegelonline_api_config", lambda: object()
    )
    monkeypatch.setattr(pegel_online_api_main, "get_postgres_engine", lambda: object())
    monkeypatch.setattr(
        pegel_online_api_main,
        "sync_stations",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("station failure")
        ),
    )

    with pytest.raises(RuntimeError, match="station failure"):
        pegel_online_api_main.main()

    assert "finished successfully" not in capsys.readouterr().out


def test_smard_parser_preserves_both_dst_fallback_hours() -> None:
    parsed = _parse_smard_timestamps(
        pd.Series(["27.10.2024 02:00", "27.10.2024 02:00"])
    )

    assert parsed.iloc[0] == pd.Timestamp("2024-10-27T00:00:00Z")
    assert parsed.iloc[1] == pd.Timestamp("2024-10-27T01:00:00Z")
    assert parsed.nunique() == 2


def _disable_smard_database_contract_checks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(smard_import, "get_postgres_engine", lambda: object())
    monkeypatch.setattr(
        smard_import, "_validate_generation_target_contract", lambda *_args: None
    )


def test_smard_import_fails_when_no_zip_exists(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _disable_smard_database_contract_checks(monkeypatch)

    with pytest.raises(RuntimeError, match="No SMARD ZIP files"):
        smard_import.process_smard_zips(tmp_path)


def test_smard_import_fails_when_zip_has_no_usable_csv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _disable_smard_database_contract_checks(monkeypatch)
    with zipfile.ZipFile(tmp_path / "smard.zip", "w") as archive:
        archive.writestr("readme.txt", "no csv data")

    with pytest.raises(RuntimeError, match="No usable SMARD CSV data"):
        smard_import.process_smard_zips(tmp_path)


def _prepare_smard_csv_for_empty_stage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _disable_smard_database_contract_checks(monkeypatch)
    with zipfile.ZipFile(tmp_path / "smard.zip", "w") as archive:
        archive.writestr("Plant_202401010000.csv", "placeholder")
    normalized_frame = pd.DataFrame(
        {
            "Datum von": [pd.Timestamp("2024-01-01T00:00:00Z")],
            "Plant|||Block": [1.0],
        }
    )
    monkeypatch.setattr(
        smard_import, "_read_csv_from_bytes", lambda _raw: pd.DataFrame({"raw": [1]})
    )
    monkeypatch.setattr(
        smard_import,
        "_normalize_powerplant_frame",
        lambda _raw_frame, _prefix: normalized_frame.copy(),
    )


def test_smard_import_fails_when_reshaped_frame_is_empty(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_smard_csv_for_empty_stage(tmp_path, monkeypatch)
    monkeypatch.setattr(
        smard_import, "_reshape_generation_frame", lambda _frame: pd.DataFrame()
    )

    with pytest.raises(RuntimeError, match="No non-null SMARD generation rows"):
        smard_import.process_smard_zips(tmp_path)


def test_smard_import_fails_when_long_generation_frame_is_empty(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _prepare_smard_csv_for_empty_stage(tmp_path, monkeypatch)
    empty_generation_frame = pd.DataFrame(
        {
            "Datum von": [pd.Timestamp("2024-01-01T00:00:00Z")],
            "Plant|||Block": [np.nan],
        }
    )
    monkeypatch.setattr(
        smard_import,
        "_normalize_powerplant_frame",
        lambda _raw_frame, _prefix: empty_generation_frame.copy(),
    )

    with pytest.raises(RuntimeError, match="No non-null SMARD generation rows"):
        smard_import.process_smard_zips(tmp_path)


def test_smard_fuzzy_evidence_preserves_equal_runner_up_score() -> None:
    evidence = smard_matching._fuzzy_match_evidence(
        "alpha beta",
        ["alpha beta one", "alpha beta two"],
    )

    assert evidence.name == "alpha beta one"
    assert evidence.score == pytest.approx(95.0)
    assert evidence.runner_up_score == pytest.approx(evidence.score)


def test_smard_match_builder_preserves_normalized_ambiguity_as_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = object()
    captured: list[pd.DataFrame] = []
    monkeypatch.setattr(smard_matching, "_get_target_engine", lambda: engine)
    monkeypatch.setattr(
        smard_matching,
        "_read_geo_names",
        lambda _engine: pd.DataFrame(
            {
                "geo_resource_eic": ["10YTEST"],
                "geo_resource_name": ["Plant A"],
            }
        ),
    )
    monkeypatch.setattr(
        smard_matching,
        "_read_smard_names",
        lambda _engine: pd.DataFrame(
            {
                "smard_power_plant_raw": ["Plant A", "Plant_A", "Plant B"],
                "smard_power_plant_display": ["Plant A", "Plant A", "Plant B"],
            }
        ),
    )

    def capture_refresh(
        _engine: object,
        dataframe: pd.DataFrame,
        _table: str,
    ) -> int:
        captured.append(dataframe.copy())
        return 0

    monkeypatch.setattr(smard_matching, "_refresh_table_data", capture_refresh)

    total, accepted = smard_matching.build_smard_matchtable()

    assert (total, accepted) == (1, 0)
    assert len(captured) == 1
    evidence = captured[0].iloc[0]
    assert evidence["candidate_count"] == 2
    assert evidence["match_score"] == pytest.approx(100.0)
    assert evidence["runner_up_score"] < evidence["match_score"]
    assert tuple(captured[0].columns) == smard_matching.SMARD_MATCH_WRITE_COLUMNS
    assert "accepted_by_policy" not in captured[0].columns


def _entsoe_match_context() -> SimpleNamespace:
    return SimpleNamespace(
        entsoe_resource_location="Duisburg",
        entsoe_long_name="Kraftwerk Duisburg",
        entsoe_display_name="Duisburg",
        entsoe_psr_type="Fossil Gas",
        entsoe_nominal_power_mw=100.0,
    )


def _mastr_candidate(
    unit_id: str,
    *,
    city: str,
    fuel: str,
    capacity_kw: float,
) -> dict[str, object]:
    return {
        "mastr_einheit_id": unit_id,
        "mastr_energy_carrier": "Nicht erneuerbare Energieträger",
        "mastr_main_fuel": fuel,
        "mastr_net_capacity": capacity_kw,
        "mastr_gross_capacity": None,
        "mastr_state": "Nordrhein-Westfalen",
        "mastr_postal_code": None,
        "mastr_city": city,
        "mastr_municipality": city,
        "mastr_district": None,
    }


def test_ambiguous_mastr_name_requires_unique_context_evidence() -> None:
    candidates = pd.DataFrame(
        [
            _mastr_candidate(
                "SEE1", city="Duisburg", fuel="Erdgas", capacity_kw=100_000
            ),
            _mastr_candidate(
                "SEE2", city="München", fuel="Steinkohle", capacity_kw=500_000
            ),
        ]
    )

    matched, _, accepted, reason = mastr_matching._select_candidate(
        _entsoe_match_context(),
        candidates,
        95.0,
        80.0,
    )

    assert matched is not None and matched["mastr_einheit_id"] == "SEE1"
    assert accepted is True
    assert reason == "ambiguous_name_resolved_by_context"

    unresolved = pd.DataFrame(
        [
            _mastr_candidate(
                "SEE1", city="Duisburg", fuel="Erdgas", capacity_kw=100_000
            ),
            _mastr_candidate(
                "SEE3", city="Duisburg", fuel="Erdgas", capacity_kw=100_000
            ),
        ]
    )
    _, _, accepted, reason = mastr_matching._select_candidate(
        _entsoe_match_context(),
        unresolved,
        95.0,
        80.0,
    )
    assert accepted is False
    assert reason == "ambiguous_name_requires_manual_review"


def test_table_clear_rolls_back_failed_truncate_before_delete() -> None:
    statements: list[str] = []

    class Savepoint:
        def __enter__(self) -> None:
            return None

        def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool:
            return False

    class FakeConnection:
        def begin_nested(self) -> Savepoint:
            return Savepoint()

        def execute(self, statement: object) -> None:
            sql = str(statement)
            statements.append(sql)
            if sql.startswith("TRUNCATE"):
                raise SQLAlchemyError("truncate blocked")

    table_refresh.clear_table_rows(FakeConnection(), "entsoe.unavailability_metadata")

    assert statements[0].startswith("TRUNCATE TABLE")
    assert statements[1].startswith("DELETE FROM")


def test_model_rebuild_commits_geo_before_weather_sync_and_model_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    begin_count = 0
    orders: list[tuple[str, ...]] = []
    timezone_statements: list[str] = []

    class FakeConnection:
        def exec_driver_sql(self, statement: str) -> None:
            timezone_statements.append(statement)

    connection = FakeConnection()

    class FakeEngine:
        @contextmanager
        def begin(self) -> Iterator[FakeConnection]:
            nonlocal begin_count
            begin_count += 1
            yield connection

        def dispose(self) -> None:
            return None

    monkeypatch.setattr(
        rebuild_model_views, "get_postgres_engine", lambda section: FakeEngine()
    )
    monkeypatch.setattr(
        rebuild_model_views, "drop_dependent_model_views", lambda *args, **kwargs: None
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_script_order_on_connection",
        lambda active_connection, order: orders.append(order),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "synchronize_location_changed_historical_weather",
        lambda _engine: (orders.append(("weather-sync",)), True)[1],
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "refresh_open_meteo_derived_materializations",
        lambda _engine: orders.append(("weather-derived",)),
    )

    rebuild_model_views.rebuild_model_views(
        "test",
        rebuild_outage_views=True,
    )

    assert begin_count == 2
    assert timezone_statements == [
        rebuild_model_views.LOCAL_TIME_ZONE_STATEMENT,
        rebuild_model_views.LOCAL_TIME_ZONE_STATEMENT,
    ]
    assert orders == [
        rebuild_model_views.SMARD_MATCH_CONTRACT_BOOTSTRAP_ORDER,
        rebuild_model_views.OPEN_METEO_SYNC_STATE_BOOTSTRAP_ORDER,
        rebuild_model_views.OUTAGE_VIEW_SCRIPT_ORDER,
        rebuild_model_views.GEO_LOCATION_SCRIPT_ORDER,
        ("weather-sync",),
        ("weather-derived",),
        rebuild_model_views.MODEL_VIEW_SCRIPT_ORDER,
    ]


def test_model_rebuild_refreshes_weather_derivatives_without_coordinate_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    class FakeConnection:
        def exec_driver_sql(self, _statement: str) -> None:
            return None

    class FakeEngine:
        @contextmanager
        def begin(self) -> Iterator[FakeConnection]:
            yield FakeConnection()

    monkeypatch.setattr(
        rebuild_model_views,
        "drop_dependent_model_views",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_script_order_on_connection",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "synchronize_location_changed_historical_weather",
        lambda _engine: (events.append("sync-no-change"), False)[1],
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "refresh_open_meteo_derived_materializations",
        lambda _engine: events.append("derived-refresh"),
    )

    rebuild_model_views.rebuild_geo_and_sync_location_weather(FakeEngine())

    assert events == ["sync-no-change", "derived-refresh"]


def _write_water_level_archive(
    path: Path,
    payload: list[dict[str, object]],
    *,
    station_number: str = "123",
    end: str = "2024-01-01T00:00:00+01:00",
) -> None:
    metadata = "\n".join(
        [
            f"station_number={station_number}",
            "station_uuid=915d76e1-3bf9-4e37-9a9a-4d144cd771cc",
            "timeseries_name=W",
            "timeseries_unit=cm",
            "timeseries_equidistance=15",
            "start=2024-01-01T00:00:00+01:00",
            f"end={end}",
            "quality=unchecked",
        ]
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("zeitreiheninformation.txt", metadata)
        archive.writestr("measurements.json", json.dumps(payload))


def _version_water_level_archive(
    archive_path: Path,
    *,
    station_number: str = "123",
    end: str = "2024-01-01T00:00:00+01:00",
) -> Path:
    archive_contract = historical_archive
    digest = archive_contract.archive_sha256(archive_path)
    target_path = archive_path.with_name(
        archive_contract.versioned_archive_filename(
            water_levels_webscraper.WATER_LEVEL_SPEC,
            station_number=station_number,
            end=pd.Timestamp(end),
            digest=digest,
        )
    )
    archive_path.replace(target_path)
    return target_path


def test_pegel_archive_default_reimports_and_upserts_existing_station(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unversioned_path = tmp_path / "download.zip"
    _write_water_level_archive(
        unversioned_path,
        [{"timestamp": "2024-01-01T00:00:00+01:00", "value": 12.0}],
    )
    zip_path = _version_water_level_archive(unversioned_path)

    class FakeEngine:
        @contextmanager
        def begin(self) -> Iterator[object]:
            yield object()

    captured: list[pd.DataFrame] = []
    monkeypatch.setattr(
        historical_archive,
        "is_already_in_db",
        lambda *args, **kwargs: pytest.fail(
            "default incremental import must not skip the station"
        ),
    )
    monkeypatch.setattr(
        historical_archive,
        "dataframe_to_sql_on_conflict_do_update",
        lambda dataframe, *args, **kwargs: (
            captured.append(dataframe.copy()) or len(dataframe)
        ),
    )

    assert water_levels_webscraper.process_single_zip_to_db(
        zip_path.name,
        engine=FakeEngine(),
        download_path=tmp_path,
    )
    assert len(captured) == 1
    assert captured[0]["timestamp"].dt.tz is not None


def test_pegel_archive_download_mode_requires_explicit_cli_flag() -> None:
    default_args = water_levels_webscraper.parse_args([])
    download_args = water_levels_webscraper.parse_args(
        ["--download", "--start-from-file-number", "3"]
    )

    assert default_args.download is False
    assert default_args.start_from_file_number is None
    assert download_args.download is True
    assert download_args.start_from_file_number == 3


def test_pegel_archive_process_only_mode_does_not_construct_browser(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        water_levels_webscraper.webdriver,
        "ChromeOptions",
        lambda: pytest.fail("process-only mode must not configure a browser"),
    )
    monkeypatch.setattr(
        water_levels_webscraper.webdriver,
        "Chrome",
        lambda *args, **kwargs: pytest.fail(
            "process-only mode must not launch a browser"
        ),
    )

    assert (
        water_levels_webscraper.setup_driver(download=False, download_path=tmp_path)
        is None
    )


def test_pegel_archive_validates_then_persists_new_immutable_zip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incoming_path = tmp_path / ".incoming"
    incoming_path.mkdir()
    unversioned_target = tmp_path / "existing.zip"
    _write_water_level_archive(
        unversioned_target,
        [{"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0}],
    )
    target_path = _version_water_level_archive(unversioned_target)
    downloaded_path = incoming_path / "download.zip"
    _write_water_level_archive(
        downloaded_path,
        [
            {"timestamp": "2024-01-01T00:00:00+01:00", "value": 2.0},
            {"timestamp": "2024-01-01T00:15:00+01:00", "value": 3.0},
        ],
        end="2024-01-01T00:15:00+01:00",
    )

    monkeypatch.setattr(historical_archive.time, "sleep", lambda _seconds: None)

    saved_path = historical_archive.wait_for_and_replace(
        "123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        previous_files={},
        timeout=1,
        download_path=tmp_path,
    )
    assert saved_path is not None
    assert saved_path != target_path
    with zipfile.ZipFile(saved_path) as archive:
        assert json.loads(archive.read("measurements.json"))[0]["value"] == 2.0
    with zipfile.ZipFile(target_path) as archive:
        assert json.loads(archive.read("measurements.json"))[0]["value"] == 1.0
    assert not downloaded_path.exists()


def test_pegel_archive_invalid_download_preserves_existing_zip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incoming_path = tmp_path / ".incoming"
    incoming_path.mkdir()
    unversioned_target = tmp_path / "existing.zip"
    _write_water_level_archive(
        unversioned_target,
        [{"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0}],
    )
    target_path = _version_water_level_archive(unversioned_target)
    original_bytes = target_path.read_bytes()
    (incoming_path / "invalid.zip").write_bytes(b"not a ZIP archive")

    monkeypatch.setattr(historical_archive.time, "sleep", lambda _seconds: None)

    assert not historical_archive.wait_for_and_replace(
        "123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        previous_files={},
        timeout=1,
        download_path=tmp_path,
    )
    assert target_path.read_bytes() == original_bytes


def test_pegel_archive_download_mode_refreshes_existing_zip_before_import(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unversioned_path = tmp_path / "existing.zip"
    _write_water_level_archive(
        unversioned_path,
        [{"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0}],
    )
    existing_path = _version_water_level_archive(unversioned_path)
    setup_calls: list[tuple[bool, Path]] = []
    download_calls: list[str] = []
    processed_files: list[str] = []

    class FakeDriver:
        def __init__(self) -> None:
            self.quit_called = False

        def quit(self) -> None:
            self.quit_called = True

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> list[dict[str, str]]:
            return [
                {
                    "number": "123",
                    "uuid": "915d76e1-3bf9-4e37-9a9a-4d144cd771cc",
                    "timeseries": [
                        {"shortname": "W", "unit": "cm", "equidistance": 15}
                    ],
                }
            ]

    driver = FakeDriver()

    def fake_setup_driver(*, download: bool, download_path: Path) -> FakeDriver:
        setup_calls.append((download, download_path))
        return driver

    def fake_download(_driver: object, station_number: str, **_kwargs: object) -> Path:
        download_calls.append(station_number)
        return existing_path

    def fake_process(zip_name: str, **_kwargs: object) -> bool:
        processed_files.append(zip_name)
        return True

    monkeypatch.setattr(water_levels_webscraper, "DOWNLOAD_PATH", tmp_path)
    monkeypatch.setattr(water_levels_webscraper, "get_target_engine", _FakeEngine)
    monkeypatch.setattr(
        historical_archive,
        "validate_history_target_contract",
        lambda *_args: None,
    )
    monkeypatch.setattr(water_levels_webscraper, "setup_driver", fake_setup_driver)
    monkeypatch.setattr(
        historical_archive.requests, "get", lambda *args, **kwargs: FakeResponse()
    )
    monkeypatch.setattr(
        water_levels_webscraper, "download_station_archive", fake_download
    )
    monkeypatch.setattr(
        water_levels_webscraper, "process_single_zip_to_db", fake_process
    )

    water_levels_webscraper.main(download=True)

    assert setup_calls == [(True, tmp_path)]
    assert download_calls == ["123"]
    assert processed_files == [existing_path.name]
    assert driver.quit_called


def test_pegel_archive_failed_refresh_does_not_import_stale_zip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unversioned_path = tmp_path / "existing.zip"
    _write_water_level_archive(
        unversioned_path,
        [{"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0}],
    )
    _version_water_level_archive(unversioned_path)

    class FakeDriver:
        def quit(self) -> None:
            return None

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> list[dict[str, str]]:
            return [
                {
                    "number": "123",
                    "uuid": "915d76e1-3bf9-4e37-9a9a-4d144cd771cc",
                    "timeseries": [
                        {"shortname": "W", "unit": "cm", "equidistance": 15}
                    ],
                }
            ]

    monkeypatch.setattr(water_levels_webscraper, "DOWNLOAD_PATH", tmp_path)
    monkeypatch.setattr(water_levels_webscraper, "get_target_engine", _FakeEngine)
    monkeypatch.setattr(
        historical_archive,
        "validate_history_target_contract",
        lambda *_args: None,
    )
    monkeypatch.setattr(
        water_levels_webscraper,
        "setup_driver",
        lambda **_kwargs: FakeDriver(),
    )
    monkeypatch.setattr(
        historical_archive.requests, "get", lambda *args, **kwargs: FakeResponse()
    )
    monkeypatch.setattr(
        water_levels_webscraper,
        "download_station_archive",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        water_levels_webscraper,
        "process_single_zip_to_db",
        lambda *args, **kwargs: pytest.fail(
            "stale ZIP must not be imported after a failed refresh"
        ),
    )

    with pytest.raises(
        RuntimeError, match="station 123: fresh download failed or timed out"
    ):
        water_levels_webscraper.main(download=True)


def test_pegel_archive_main_collects_zip_failures_before_raising(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archive_paths: list[Path] = []
    for station_number in ("100", "200"):
        unversioned_path = tmp_path / f"download_{station_number}.zip"
        _write_water_level_archive(
            unversioned_path,
            [
                {
                    "timestamp": "2024-01-01T00:00:00+01:00",
                    "value": 1.0,
                }
            ],
            station_number=station_number,
        )
        archive_paths.append(
            _version_water_level_archive(
                unversioned_path, station_number=station_number
            )
        )

    processed_files: list[str] = []

    def process_zip(zip_name: str, **_kwargs: object) -> bool:
        processed_files.append(zip_name)
        return not zip_name.startswith("pegel_100_")

    monkeypatch.setattr(water_levels_webscraper, "DOWNLOAD_PATH", tmp_path)
    monkeypatch.setattr(water_levels_webscraper, "get_target_engine", _FakeEngine)
    monkeypatch.setattr(
        historical_archive,
        "validate_history_target_contract",
        lambda *_args: None,
    )
    monkeypatch.setattr(water_levels_webscraper, "setup_driver", lambda **_kwargs: None)
    monkeypatch.setattr(
        water_levels_webscraper, "process_single_zip_to_db", process_zip
    )

    with pytest.raises(RuntimeError, match="ZIP pegel_100_.*: import failed"):
        water_levels_webscraper.main()

    assert processed_files == [path.name for path in archive_paths]


def test_pegel_archive_existence_check_propagates_database_errors() -> None:
    class FailingEngine:
        @contextmanager
        def connect(self) -> Iterator[None]:
            raise SQLAlchemyError("database unavailable")
            yield

    with pytest.raises(SQLAlchemyError, match="database unavailable"):
        historical_archive.is_already_in_db(
            "100",
            spec=water_levels_webscraper.WATER_LEVEL_SPEC,
            engine=FailingEngine(),
        )


def test_timeseries_base_separates_canonical_and_event_capacity() -> None:
    project_root = next(
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "pyproject.toml").is_file()
    )
    scripts_dir = project_root / "src" / "data_pipelines" / "postgres" / "model_views"
    matching_dir = project_root / "src" / "data_pipelines" / "postgres" / "matching"
    sql_text = (scripts_dir / "mv_timeseries.sql").read_text(encoding="utf-8")
    geo_sql = (matching_dir / "rebuild_geo_location_views.sql").read_text(
        encoding="utf-8"
    )

    assert "geo.nominal_power_mw," in sql_text
    assert "geo.nominal_power_mw_source," in sql_text
    assert "geo.nominal_power_mw_missing," in sql_text
    assert "geo.opsd_match_level," in sql_text
    assert "geo.opsd_match_eic," in sql_text
    assert "analytics.static_resource_capacity" not in sql_text
    assert "COALESCE(oh.nominal_power_mw, geo.nominal_power_mw)" not in sql_text
    assert "END AS available_mw" not in sql_text
    assert "END AS available_mw_percent" not in sql_text

    assert "oh.resource_eic IS NOT NULL AS outage_event_active" in sql_text
    assert "oh.business_type AS outage_business_type" in sql_text
    assert "oh.nominal_power_mw AS outage_nominal_power_mw" in sql_text
    assert "oh.available_mw AS outage_available_power_mw" in sql_text
    assert "oh.capacity_consistent AS outage_capacity_consistent" in sql_text
    assert "END AS outage_unavailable_power_mw" in sql_text
    assert "END AS outage_available_power_percent" in sql_text

    assert "outage_hour_candidates.nominal_power_mw > 0::numeric" in sql_text
    assert "outage_hour_candidates.available_mw >= 0::numeric" in sql_text
    assert "<= outage_hour_candidates.nominal_power_mw" in sql_text
    assert "false\n                    ) AS capacity_consistent" in sql_text
    assert "true AS is_history_warmup_hour" in sql_text
    assert "true AS is_observed_study_hour" in sql_text
    assert "JOIN panel_hours panel" in sql_text
    assert "ON panel.resource_eic = geo.resource_eic" in sql_text
    assert "LEFT JOIN real_weather_hourly rw" in sql_text
    assert "ON rw.resource_eic = panel.resource_eic" in sql_text
    assert 'AND rw."timestamp" = panel."timestamp"' in sql_text
    assert "LEFT JOIN weather_forecast_hourly w" in sql_text
    assert "ON w.resource_eic = panel.resource_eic" in sql_text
    assert 'AND w."timestamp" = panel."timestamp"' in sql_text
    assert (
        "JOIN weather_forecast_hourly w ON w.resource_eic = geo.resource_eic"
        not in sql_text
    )
    assert "weather_forecast_daily AS MATERIALIZED" in sql_text
    assert (
        "weather_forecast_daily.local_date = "
        "weather_forecast_union.local_date" in sql_text
    )
    assert (
        "analytics.timeseries contains non-constant forecast_daily_* values" in sql_text
    )
    assert "max(synthetic_weather_sanitized.daily_weather_code)" not in sql_text
    assert "WHEN p.status = 'original'::text THEN p.value" in sql_text
    assert "p.value AS pegel_wert_including_interpolation" in sql_text
    assert "p.status AS pegel_wert_status" in sql_text
    assert "exposes a non-original water level as a model value" in sql_text
    assert (
        "CREATE UNIQUE INDEX IF NOT EXISTS timeseries_resource_timestamp_uidx"
        in sql_text
    )
    assert "IS DISTINCT FROM identity.nominal_power_mw" in sql_text
    assert "IS DISTINCT FROM identity.nominal_power_mw_source" in sql_text
    assert "IS DISTINCT FROM identity.nominal_power_mw_missing" in sql_text
    assert "IS DISTINCT FROM identity.opsd_match_level" in sql_text
    assert "IS DISTINCT FROM identity.opsd_match_eic" in sql_text
    assert "is_history_warmup_hour = is_observed_study_hour" in sql_text
    assert "count(*) <> 96432" in sql_text
    assert "count(*) FILTER (WHERE is_observed_study_hour) <> 87672" in sql_text
    assert "6,750,240-row panel contract" in sql_text
    assert (
        "contains a gap or invalid boundary in the warm-up/study resource grid"
        in sql_text
    )
    assert "analytics.timeseries contains outage-event payload" in sql_text
    assert "analytics.timeseries contains an invalid outage-capacity" in sql_text
    assert "analytics.timeseries contains an ungated or incorrect" in sql_text

    assert "sum(opsd.capacity_net_bnetza) AS nominal_power_mw" in geo_sql
    assert "opsd.commissioned <= 2016" in geo_sql
    assert "opsd.shutdown >= 2016" in geo_sql
    assert "resource_gen_units.gen_unit_count = 1" in geo_sql
    assert "HAVING count(*) = 1" in geo_sql
    assert "canonical_opsd_identity AS (" in geo_sql
    assert "opsd_plant_identities AS (" in geo_sql
    assert "latest_unavailability_metadata AS (" in geo_sql
    assert "SELECT DISTINCT ON (metadata.m_rid)" in geo_sql
    assert "metadata.revision_number DESC NULLS LAST" in geo_sql
    assert "identity.opsd_match_level" in geo_sql
    assert "identity.opsd_match_eic" in geo_sql
    identity_sql = geo_sql[
        geo_sql.index("canonical_opsd_identity AS (") : geo_sql.index(
            "unique_opsd_blocks_2016 AS ("
        )
    ]
    assert identity_sql.index("WHEN plant_identity.resource_eic IS NOT NULL") < (
        identity_sql.index("WHEN resource_gen_units.gen_unit_count = 1")
    )
    assert "'opsd_plant_2016'::text" in geo_sql
    assert "'opsd_single_block_2016'::text" in geo_sql
    assert "expected 70/55/2/13" in geo_sql
    assert "11W0-0000-0708-1" in geo_sql
    assert "11WD7HERN2S--KWU" in geo_sql
    assert "A frozen post-W-refresh resource unexpectedly re-entered" in geo_sql
    assert "11WD2WILK000286V" in geo_sql
    assert "11WD2WILH0001255" in geo_sql
    assert "731::numeric" in geo_sql
    assert "11WD7MITB1C----N" in geo_sql
    assert "11WD7MITB1C---A1" in geo_sql
    assert "726::numeric" in geo_sql
