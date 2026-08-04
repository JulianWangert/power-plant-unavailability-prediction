from __future__ import annotations

import re
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import pytest


from data_pipelines.open_meteo.api import historical_sync
from data_pipelines.open_meteo.api import historical_weather
from data_pipelines.open_meteo.api import historical_weather_forecast
from data_pipelines.open_meteo.api import open_meteo_common
from data_pipelines.open_meteo.api import weather_forecast


def _weather_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "resource_eic": ["EIC-1", "EIC-1"],
            "date": [pd.Timestamp("2024-01-01").date()] * 2,
            "timestamp": [
                pd.Timestamp("2024-01-01T00:00:00Z"),
                pd.Timestamp("2024-01-01T01:00:00Z"),
            ],
            "hourly_temperature_2m": [5.0, 6.0],
        }
    )


def _complete_current_forecast_frame(
    *,
    grid_origin: pd.Timestamp = pd.Timestamp("2023-12-31T12:00:00Z"),
) -> pd.DataFrame:
    forecast_timestamp = grid_origin + pd.Timedelta(minutes=27)
    timestamps = pd.date_range(
        grid_origin,
        periods=weather_forecast.FORECAST_HOURS,
        freq="h",
    )
    return pd.DataFrame(
        {
            "resource_eic": "EIC-1",
            "date": timestamps.tz_convert("Europe/Berlin").date,
            "timestamp": timestamps,
            "forecast_timestamp": forecast_timestamp,
            **{
                column: 5.0
                for column in weather_forecast.CONTINUOUS_FORECAST_LEAD_SOURCE_COLUMNS
            },
            "daily_weather_code": 0,
        }
    )


def test_weather_source_frame_requires_timezone_eic_and_local_date() -> None:
    validated = open_meteo_common.validate_weather_source_frame(
        _weather_frame(),
        context="weather test",
        expected_resource_eic="EIC-1",
    )
    assert str(validated["timestamp"].dt.tz) == "UTC"

    naive = _weather_frame()
    naive["timestamp"] = naive["timestamp"].dt.tz_localize(None)
    with pytest.raises(ValueError, match="timezone-naive"):
        open_meteo_common.validate_weather_source_frame(naive, context="weather test")

    wrong_resource = _weather_frame()
    wrong_resource.loc[0, "resource_eic"] = "EIC-2"
    with pytest.raises(ValueError, match="other than"):
        open_meteo_common.validate_weather_source_frame(
            wrong_resource,
            context="weather test",
            expected_resource_eic="EIC-1",
        )


def test_weather_source_frame_rejects_duplicate_keys_and_wrong_local_dates() -> None:
    duplicate = _weather_frame()
    duplicate.loc[1, "timestamp"] = duplicate.loc[0, "timestamp"]
    with pytest.raises(ValueError, match="duplicate"):
        open_meteo_common.validate_weather_source_frame(
            duplicate, context="weather test"
        )

    invalid = _weather_frame()
    invalid.loc[0, "date"] = pd.Timestamp("2024-01-02").date()
    with pytest.raises(ValueError, match="Europe/Berlin"):
        open_meteo_common.validate_weather_source_frame(invalid, context="weather test")


def test_invalid_existing_weather_schema_is_rejected_before_comment_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Inspector:
        def has_table(self, name: str, schema: str | None = None) -> bool:
            return True

        def get_columns(self, name: str, schema: str | None = None) -> list[object]:
            return []

        def get_pk_constraint(
            self, name: str, schema: str | None = None
        ) -> dict[str, list[str]]:
            return {"constrained_columns": []}

    class Connection:
        def execute(self, *_args: object, **_kwargs: object) -> None:
            pytest.fail("An invalid Open-Meteo table must fail before comment update")

    monkeypatch.setattr(open_meteo_common, "inspect", lambda _connection: Inspector())

    with pytest.raises(RuntimeError, match="documented current schema"):
        open_meteo_common.ensure_weather_table(
            Connection(),  # type: ignore[arg-type]
            "open_meteo.historical_weather",
        )


@pytest.mark.parametrize(
    "table_name",
    [
        "open_meteo.forecast",
        "open_meteo.historical_weather",
        "open_meteo.historical_weather_forecast",
    ],
)
def test_weather_table_contract_sets_current_resource_location_comment(
    table_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    statements: list[tuple[str, dict[str, str]]] = []

    class Inspector:
        def has_table(self, name: str, schema: str | None = None) -> bool:
            return True

    class Connection:
        def execute(self, statement: object, parameters: dict[str, str]) -> None:
            statements.append((str(statement), parameters))

    monkeypatch.setattr(open_meteo_common, "inspect", lambda _connection: Inspector())
    monkeypatch.setattr(
        open_meteo_common,
        "_validate_weather_table_contract",
        lambda *_args, **_kwargs: None,
    )

    open_meteo_common.ensure_weather_table(
        Connection(),  # type: ignore[arg-type]
        table_name,
    )

    qualified_table = '"' + table_name.replace(".", '"."') + '"'
    assert statements == [
        (
            f'COMMENT ON COLUMN {qualified_table}."resource_eic" IS :description',
            {"description": open_meteo_common.RESOURCE_EIC_COLUMN_COMMENT},
        )
    ]
    assert "geo.resource_locations" in statements[0][1]["description"]
    assert "geo.power_plant_locations" not in statements[0][1]["description"]


@pytest.mark.parametrize("defect", ["wrong_pk", "wrong_order"])
def test_weather_schema_contract_requires_exact_pk_and_column_order(
    defect: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    definitions = list(open_meteo_common.WEATHER_COLUMN_DEFINITIONS)
    columns = [
        {
            "name": name,
            "type": object(),
            "nullable": not (
                definition.endswith(" NOT NULL")
                or name in {"resource_eic", "timestamp"}
            ),
        }
        for name, definition in definitions
    ]
    if defect == "wrong_order":
        columns[0], columns[1] = columns[1], columns[0]

    class Inspector:
        def has_table(self, name: str, schema: str | None = None) -> bool:
            return True

        def get_columns(
            self, name: str, schema: str | None = None
        ) -> list[dict[str, object]]:
            return columns

        def get_pk_constraint(
            self, name: str, schema: str | None = None
        ) -> dict[str, list[str]]:
            primary_key = (
                ["timestamp"] if defect == "wrong_pk" else ["resource_eic", "timestamp"]
            )
            return {"constrained_columns": primary_key}

    class Connection:
        def execute(self, *_args: object, **_kwargs: object) -> None:
            pytest.fail("An existing Open-Meteo table must not be altered from Python")

    monkeypatch.setattr(open_meteo_common, "inspect", lambda _connection: Inspector())
    monkeypatch.setattr(open_meteo_common, "_weather_type_matches", lambda *_args: True)

    expected_error = "primary key" if defect == "wrong_pk" else "column order"
    with pytest.raises(RuntimeError, match=expected_error):
        open_meteo_common.ensure_weather_table(
            Connection(),  # type: ignore[arg-type]
            "open_meteo.historical_weather",
        )


class _ScalarResult:
    def scalar_one(self) -> bool:
        return True


def test_hourly_completeness_is_scoped_to_eic_and_local_date() -> None:
    captured: dict[str, object] = {}

    class Connection:
        def execute(
            self, statement: object, parameters: dict[str, object]
        ) -> _ScalarResult:
            captured["sql"] = str(statement)
            captured["parameters"] = parameters
            return _ScalarResult()

    assert open_meteo_common.hourly_period_is_complete(
        Connection(),  # type: ignore[arg-type]
        "open_meteo.historical_weather",
        "EIC-1",
        "2024-01-01",
        "2024-01-02",
    )
    sql = str(captured["sql"])
    assert "source_lat" not in sql and "source_lon" not in sql
    assert (
        "actual.date = (expected.\"timestamp\" AT TIME ZONE 'Europe/Berlin')::date"
        in sql
    )
    assert captured["parameters"] == {
        "resource_eic": "EIC-1",
        "period_start": pd.Timestamp("2023-12-31T23:00:00Z"),
        "period_end_exclusive": pd.Timestamp("2024-01-02T23:00:00Z"),
    }


@pytest.mark.parametrize(
    ("local_date", "expected_hours"),
    [
        ("2025-03-30", 23),
        ("2025-10-26", 25),
    ],
)
def test_complete_historical_period_uses_berlin_dst_grid(
    local_date: str,
    expected_hours: int,
) -> None:
    start, end = open_meteo_common.local_date_period_utc_bounds(
        local_date,
        local_date,
    )
    timestamps = pd.date_range(start, end, inclusive="left", freq="h")
    frame = pd.DataFrame(
        {
            "resource_eic": "EIC-1",
            "date": timestamps.tz_convert("Europe/Berlin").date,
            "timestamp": timestamps,
        }
    )

    validated = historical_sync.validate_complete_historical_period(
        frame,
        resource_eic="EIC-1",
        start_date=local_date,
        end_date=local_date,
        context="historical test",
    )

    assert len(validated) == expected_hours


def test_historical_sync_state_requires_exact_source_location() -> None:
    state = historical_sync.HistoricalSourceSyncState(
        source_relation="open_meteo.historical_weather",
        resource_eic="EIC-1",
        source_latitude=51.25,
        source_longitude=6.75,
    )
    common = {
        "state": state,
        "source_relation": "open_meteo.historical_weather",
        "resource_eic": "EIC-1",
        "latitude": 51.25,
        "longitude": 6.75,
    }

    assert historical_sync.historical_sync_state_matches(**common)
    assert not historical_sync.historical_sync_state_matches(
        **{**common, "latitude": 52.44}
    )
    assert not historical_sync.historical_sync_state_matches(
        **{**common, "source_relation": "open_meteo.historical_weather_forecast"}
    )


def test_historical_fetch_retries_open_meteo_minute_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = pd.DataFrame({"value": [1]})
    calls: list[int] = []
    sleeps: list[float] = []

    def fetch_period(*_args: object) -> pd.DataFrame:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError(
                "{'error': True, 'reason': 'Minutely API request limit "
                "exceeded. Please try again in one minute.'}"
            )
        return expected

    monkeypatch.setattr(historical_sync.time, "sleep", sleeps.append)

    actual = historical_sync.fetch_historical_period_with_rate_limit_retry(
        fetch_period,
        51.0,
        7.0,
        "EIC-1",
        "2024-01-01",
        "2024-12-31",
        object(),
    )

    assert actual is expected
    assert len(calls) == 2
    assert sum(sleeps) == pytest.approx(
        historical_sync.OPEN_METEO_MINUTE_LIMIT_BACKOFF_SECONDS
    )
    assert max(sleeps) <= historical_sync.OPEN_METEO_RATE_LIMIT_SLEEP_CHUNK_SECONDS


def test_historical_fetch_waits_until_next_hour_for_hour_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = pd.DataFrame({"value": [1]})
    calls: list[int] = []
    sleeps: list[float] = []
    seconds_into_hour = 1_800.0

    def fetch_period(*_args: object) -> pd.DataFrame:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError(
                "Hourly API request limit exceeded. Please try again in the next hour."
            )
        return expected

    monkeypatch.setattr(
        historical_sync.time,
        "time",
        lambda: 10 * historical_sync.SECONDS_PER_HOUR + seconds_into_hour,
    )
    monkeypatch.setattr(historical_sync.time, "sleep", sleeps.append)

    actual = historical_sync.fetch_historical_period_with_rate_limit_retry(
        fetch_period,
        51.0,
        7.0,
        "EIC-1",
        "2024-01-01",
        "2024-12-31",
        object(),
    )

    assert actual is expected
    assert len(calls) == 2
    assert sum(sleeps) == pytest.approx(
        historical_sync.SECONDS_PER_HOUR
        - seconds_into_hour
        + historical_sync.OPEN_METEO_RATE_LIMIT_RESET_BUFFER_SECONDS
    )
    assert max(sleeps) <= historical_sync.OPEN_METEO_RATE_LIMIT_SLEEP_CHUNK_SECONDS


def test_historical_fetch_rate_limit_retry_is_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []
    sleeps: list[float] = []

    def fetch_period(*_args: object) -> pd.DataFrame:
        calls.append(1)
        raise RuntimeError(
            "Minutely API request limit exceeded. Please try again in one minute."
        )

    monkeypatch.setattr(historical_sync.time, "sleep", sleeps.append)

    with pytest.raises(RuntimeError, match="Minutely API request limit exceeded"):
        historical_sync.fetch_historical_period_with_rate_limit_retry(
            fetch_period,
            51.0,
            7.0,
            "EIC-1",
            "2024-01-01",
            "2024-12-31",
            object(),
        )

    assert len(calls) == historical_sync.OPEN_METEO_RATE_LIMIT_MAX_ATTEMPTS
    assert sum(sleeps) == pytest.approx(
        2 * historical_sync.OPEN_METEO_MINUTE_LIMIT_BACKOFF_SECONDS
    )
    assert max(sleeps) <= historical_sync.OPEN_METEO_RATE_LIMIT_SLEEP_CHUNK_SECONDS


@pytest.mark.parametrize(
    "message",
    (
        "429 Too Many Requests",
        "Daily API request limit exceeded",
        "Monthly API request limit exceeded",
        "invalid response schema",
    ),
)
def test_historical_fetch_does_not_retry_other_errors(
    monkeypatch: pytest.MonkeyPatch,
    message: str,
) -> None:
    sleeps: list[float] = []
    calls: list[int] = []
    monkeypatch.setattr(historical_sync.time, "sleep", sleeps.append)

    def fetch_period(*_args: object) -> pd.DataFrame:
        calls.append(1)
        raise ValueError(message)

    with pytest.raises(ValueError, match=message):
        historical_sync.fetch_historical_period_with_rate_limit_retry(
            fetch_period,
            51.0,
            7.0,
            "EIC-1",
            "2024-01-01",
            "2024-12-31",
            object(),
        )

    assert calls == [1]
    assert sleeps == []


def test_location_sync_planner_returns_only_coordinate_changed_resources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Result:
        def mappings(self) -> Result:
            return self

        def all(self) -> list[dict[str, object]]:
            return [
                {
                    "resource_eic": "EIC-MATCH",
                    "has_location_state": True,
                    "has_weather_rows": True,
                    "location_state_matches": True,
                },
                {
                    "resource_eic": "EIC-CHANGED",
                    "has_location_state": True,
                    "has_weather_rows": True,
                    "location_state_matches": False,
                },
                {
                    "resource_eic": "EIC-NEW",
                    "has_location_state": False,
                    "has_weather_rows": False,
                    "location_state_matches": False,
                },
            ]

    class Connection:
        def execute(self, statement: object, parameters: dict[str, object]) -> Result:
            assert 'FROM "open_meteo"."historical_weather" weather' in str(statement)
            assert parameters == {"source_relation": "open_meteo.historical_weather"}
            return Result()

    class Engine:
        @contextmanager
        def connect(self) -> object:
            yield Connection()

    monkeypatch.setattr(
        historical_sync,
        "require_historical_sync_state_contract",
        lambda *_args: None,
    )

    assert historical_sync.list_historical_resources_with_location_changes(
        Engine(),  # type: ignore[arg-type]
        source_relation="open_meteo.historical_weather",
    ) == ("EIC-CHANGED",)


def test_location_sync_planner_rejects_unproven_existing_weather(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Result:
        def mappings(self) -> Result:
            return self

        def all(self) -> list[dict[str, object]]:
            return [
                {
                    "resource_eic": "EIC-UNPROVEN",
                    "has_location_state": False,
                    "has_weather_rows": True,
                    "location_state_matches": False,
                }
            ]

    class Connection:
        def execute(self, *_args: object, **_kwargs: object) -> Result:
            return Result()

    class Engine:
        @contextmanager
        def connect(self) -> object:
            yield Connection()

    monkeypatch.setattr(
        historical_sync,
        "require_historical_sync_state_contract",
        lambda *_args: None,
    )

    with pytest.raises(RuntimeError) as error:
        historical_sync.list_historical_resources_with_location_changes(
            Engine(),  # type: ignore[arg-type]
            source_relation="open_meteo.historical_weather",
        )

    assert "rebuild and reimport" in str(error.value)
    assert "untraceable location refresh" in str(error.value)


def test_resource_replacement_publishes_state_only_after_complete_insert(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    class Connection:
        def execute(
            self,
            statement: object,
            _parameters: dict[str, object],
        ) -> object:
            sql = str(statement)
            events.append("delete" if sql.startswith("DELETE") else "state")
            return object()

    monkeypatch.setattr(
        historical_sync,
        "upsert_dataframe",
        lambda *_args, **_kwargs: events.append("insert"),
    )
    monkeypatch.setattr(
        historical_sync,
        "hourly_period_is_complete",
        lambda *_args, **_kwargs: events.append("verify") or True,
    )

    historical_sync.replace_historical_resource(
        Connection(),  # type: ignore[arg-type]
        source_relation="open_meteo.historical_weather",
        dataframe=_weather_frame(),
        resource_eic="EIC-1",
        latitude=51.25,
        longitude=6.75,
        start_date="2024-01-01",
        end_date="2024-01-01",
    )

    assert events == ["delete", "insert", "verify", "state"]


def test_only_changed_location_forces_full_range_replacement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    locations = pd.DataFrame(
        {
            "resource_eic": ["EIC-UNCHANGED", "EIC-CHANGED"],
            "resource_name": ["Unchanged plant", "Changed plant"],
            "lat": [51.25, 51.50],
            "lon": [6.75, 7.00],
        }
    )
    fetch_calls: list[tuple[str, str, str]] = []
    replacements: list[tuple[object, int]] = []

    class Engine:
        def __init__(self) -> None:
            self.transaction_number = 0

        @contextmanager
        def begin(self) -> object:
            self.transaction_number += 1
            yield f"transaction-{self.transaction_number}"

        @contextmanager
        def connect(self) -> object:
            yield "read-connection"

    states = {
        "EIC-UNCHANGED": historical_sync.HistoricalSourceSyncState(
            source_relation="open_meteo.historical_weather",
            resource_eic="EIC-UNCHANGED",
            source_latitude=51.25,
            source_longitude=6.75,
        ),
        "EIC-CHANGED": historical_sync.HistoricalSourceSyncState(
            source_relation="open_meteo.historical_weather",
            resource_eic="EIC-CHANGED",
            source_latitude=52.44,
            source_longitude=10.76,
        ),
    }

    monkeypatch.setattr(
        historical_sync,
        "load_power_plant_locations",
        lambda *_args, **_kwargs: locations,
    )
    monkeypatch.setattr(
        historical_sync,
        "validate_location_frame",
        lambda frame, **_kwargs: frame,
    )
    monkeypatch.setattr(historical_sync, "ensure_weather_table", lambda *_args: None)
    monkeypatch.setattr(
        historical_sync,
        "require_historical_sync_state_contract",
        lambda *_args: None,
    )
    monkeypatch.setattr(
        historical_sync,
        "load_historical_sync_state",
        lambda *_args, resource_eic, **_kwargs: states[resource_eic],
    )
    monkeypatch.setattr(
        historical_sync,
        "replace_historical_resource",
        lambda connection, *, dataframe, **_kwargs: replacements.append(
            (connection, len(dataframe))
        ),
    )
    monkeypatch.setattr(
        historical_sync,
        "hourly_period_is_complete",
        lambda *_args, **_kwargs: True,
    )

    def fetch_period(
        _latitude: float,
        _longitude: float,
        resource_eic: str,
        start_date: str,
        end_date: str,
        _client: object,
    ) -> pd.DataFrame:
        fetch_calls.append((resource_eic, start_date, end_date))
        period_start, period_end_exclusive = (
            historical_sync.local_date_period_utc_bounds(start_date, end_date)
        )
        timestamps = pd.date_range(
            period_start,
            period_end_exclusive,
            inclusive="left",
            freq="h",
        )
        return pd.DataFrame(
            {
                "resource_eic": resource_eic,
                "date": timestamps.tz_convert("Europe/Berlin").date,
                "timestamp": timestamps,
            }
        )

    historical_sync.sync_historical_source(
        engine=Engine(),  # type: ignore[arg-type]
        openmeteo_client=object(),
        fetch_period=fetch_period,
        config=historical_sync.HistoricalSyncConfig(
            table="open_meteo.historical_weather",
            start_date="2024-01-01",
            end_date="2024-01-02",
            request_label="historical",
            empty_result_label="historical weather",
            operation_label="Historical test",
            request_delay_seconds=0,
        ),
    )

    assert fetch_calls == [("EIC-CHANGED", "2024-01-01", "2024-01-02")]
    assert replacements == [("transaction-2", 48)]


def test_missing_location_state_fails_closed_without_api_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    locations = pd.DataFrame(
        {
            "resource_eic": ["EIC-1"],
            "resource_name": ["Plant"],
            "lat": [51.25],
            "lon": [6.75],
        }
    )
    fetch_calls: list[object] = []

    class Engine:
        @contextmanager
        def begin(self) -> object:
            yield "transaction"

        @contextmanager
        def connect(self) -> object:
            yield "read-connection"

    monkeypatch.setattr(
        historical_sync,
        "load_power_plant_locations",
        lambda *_args, **_kwargs: locations,
    )
    monkeypatch.setattr(
        historical_sync,
        "validate_location_frame",
        lambda frame, **_kwargs: frame,
    )
    monkeypatch.setattr(historical_sync, "ensure_weather_table", lambda *_args: None)
    monkeypatch.setattr(
        historical_sync,
        "require_historical_sync_state_contract",
        lambda *_args: None,
    )
    monkeypatch.setattr(
        historical_sync,
        "load_historical_sync_state",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        historical_sync,
        "historical_resource_has_rows",
        lambda *_args, **_kwargs: True,
    )

    with pytest.raises(RuntimeError, match="no open_meteo.historical_weather location"):
        historical_sync.sync_historical_source(
            engine=Engine(),  # type: ignore[arg-type]
            openmeteo_client=object(),
            fetch_period=lambda *_args: fetch_calls.append(_args),
            config=historical_sync.HistoricalSyncConfig(
                table="open_meteo.historical_weather",
                start_date="2024-01-01",
                end_date="2024-01-02",
                request_label="historical",
                empty_result_label="historical weather",
                operation_label="Historical test",
                request_delay_seconds=0,
            ),
        )

    assert fetch_calls == []


def test_new_resource_without_weather_rows_is_loaded_in_year_blocks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    locations = pd.DataFrame(
        {
            "resource_eic": ["EIC-NEW"],
            "resource_name": ["New plant"],
            "lat": [51.25],
            "lon": [6.75],
        }
    )
    fetch_calls: list[tuple[str, str, str]] = []
    replacements: list[tuple[object, int]] = []

    class Engine:
        def __init__(self) -> None:
            self.transaction_number = 0

        @contextmanager
        def begin(self) -> object:
            self.transaction_number += 1
            yield f"transaction-{self.transaction_number}"

        @contextmanager
        def connect(self) -> object:
            yield "read-connection"

    monkeypatch.setattr(
        historical_sync,
        "load_power_plant_locations",
        lambda *_args, **_kwargs: locations,
    )
    monkeypatch.setattr(
        historical_sync,
        "validate_location_frame",
        lambda frame, **_kwargs: frame,
    )
    monkeypatch.setattr(historical_sync, "ensure_weather_table", lambda *_args: None)
    monkeypatch.setattr(
        historical_sync,
        "require_historical_sync_state_contract",
        lambda *_args: None,
    )
    monkeypatch.setattr(
        historical_sync,
        "load_historical_sync_state",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        historical_sync,
        "historical_resource_has_rows",
        lambda *_args, **_kwargs: False,
    )
    monkeypatch.setattr(
        historical_sync,
        "replace_historical_resource",
        lambda connection, *, dataframe, **_kwargs: replacements.append(
            (connection, len(dataframe))
        ),
    )

    def fetch_period(
        _latitude: float,
        _longitude: float,
        resource_eic: str,
        start_date: str,
        end_date: str,
        _client: object,
    ) -> pd.DataFrame:
        fetch_calls.append((resource_eic, start_date, end_date))
        period_start, period_end = historical_sync.local_date_period_utc_bounds(
            start_date,
            end_date,
        )
        timestamps = pd.date_range(
            period_start,
            period_end,
            inclusive="left",
            freq="h",
        )
        return pd.DataFrame(
            {
                "resource_eic": resource_eic,
                "date": timestamps.tz_convert("Europe/Berlin").date,
                "timestamp": timestamps,
            }
        )

    historical_sync.sync_historical_source(
        engine=Engine(),  # type: ignore[arg-type]
        openmeteo_client=object(),
        fetch_period=fetch_period,
        config=historical_sync.HistoricalSyncConfig(
            table="open_meteo.historical_weather",
            start_date="2023-12-31",
            end_date="2024-01-01",
            request_label="historical",
            empty_result_label="historical weather",
            operation_label="Historical test",
            request_delay_seconds=0,
        ),
    )

    assert fetch_calls == [
        ("EIC-NEW", "2023-12-31", "2023-12-31"),
        ("EIC-NEW", "2024-01-01", "2024-01-01"),
    ]
    assert replacements == [("transaction-2", 48)]


def test_location_state_bootstrap_defines_empty_current_contract() -> None:
    project_root = next(
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "pyproject.toml").is_file()
    )
    source_preparation_dir = (
        project_root / "src/data_pipelines/postgres/source_preparation"
    )
    sql = source_preparation_dir.joinpath(
        "bootstrap_open_meteo_historical_sync_state.sql"
    ).read_text(encoding="utf-8")

    assert (
        "CREATE TABLE IF NOT EXISTS open_meteo.historical_source_sync_state" in sql
    )
    assert "actual_relation_kind" in sql
    assert "actual_columns" in sql
    assert "actual_primary_key" in sql
    assert "actual_constraints" in sql
    assert "pg_get_constraintdef(constraint_record.oid, true)" in sql
    assert "constraint contract mismatch" in sql
    assert sql.count("historical_source_sync_state_source_check") == 2
    assert sql.count("historical_source_sync_state_latitude_check") == 2
    assert sql.count("historical_source_sync_state_longitude_check") == 2
    assert not re.search(
        r"(?im)^\s*(?:INSERT|UPDATE|DELETE|TRUNCATE|DROP|ALTER)\b",
        sql,
    )
    assert "geo.power_plant_gauge_station_matches" not in sql
    assert "geo.resource_locations" not in sql
    assert "BEGIN;" not in sql
    assert "COMMIT;" not in sql
    assert not source_preparation_dir.joinpath(
        "provision_open_meteo_historical_sync_state.sql"
    ).exists()
    for obsolete_token in ("MIGRAT", "BACKFILL", "PROVISION", "MERGE "):
        assert obsolete_token not in sql.upper()


def test_missing_location_state_contract_points_to_current_bootstrap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inspector = object()
    monkeypatch.setattr(historical_sync, "inspect", lambda _connection: inspector)
    monkeypatch.setattr(
        historical_sync,
        "inspector_has_table",
        lambda actual_inspector, _relation: actual_inspector is not inspector,
    )

    with pytest.raises(RuntimeError) as error:
        historical_sync.require_historical_sync_state_contract(object())  # type: ignore[arg-type]

    assert "bootstrap_open_meteo_historical_sync_state.sql" in str(error.value)
    assert "migration" not in str(error.value).casefold()


def test_current_forecast_rejects_partial_database_writes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Result:
        def one(self) -> tuple[int, int]:
            return (0, 0)

    class Connection:
        def execute(self, *_args: object, **_kwargs: object) -> Result:
            return Result()

    frame = _complete_current_forecast_frame()
    monkeypatch.setattr(
        weather_forecast,
        "dataframe_to_sql_on_conflict_do_nothing",
        lambda *_args, **_kwargs: len(frame) - 1,
    )

    with pytest.raises(RuntimeError, match="write was incomplete"):
        weather_forecast.replace_forecast_rows(Connection(), frame)  # type: ignore[arg-type]


def test_current_forecast_validation_requires_exact_local_horizon() -> None:
    complete = _complete_current_forecast_frame()
    validated = weather_forecast.validate_complete_forecast_frame(complete)
    assert len(validated) == len(complete)

    with pytest.raises(ValueError, match="grid mismatch"):
        weather_forecast.validate_complete_forecast_frame(complete.iloc[:-1].copy())


def test_current_forecast_horizon_remains_complete_across_spring_dst() -> None:
    grid_origin = pd.Timestamp(
        "2025-03-23T23:00:00",
        tz="Europe/Berlin",
    ).tz_convert("UTC")
    complete = _complete_current_forecast_frame(grid_origin=grid_origin)

    validated = weather_forecast.validate_complete_forecast_frame(complete)

    local_dates = validated["timestamp"].dt.tz_convert("Europe/Berlin").dt.date
    assert local_dates.nunique() == weather_forecast.DAILY_FORECAST_DAYS
    assert validated["timestamp"].max() - validated["timestamp"].min() == pd.Timedelta(
        hours=weather_forecast.MAX_FORECAST_LEAD_HOURS
    )


def test_current_forecast_rejects_hourly_rows_without_daily_payload() -> None:
    incomplete = _complete_current_forecast_frame()
    incomplete.loc[incomplete.index[-1], "daily_weather_code"] = pd.NA

    with pytest.raises(ValueError, match="without joined daily forecast data"):
        weather_forecast.validate_complete_forecast_frame(incomplete)


def test_current_forecast_continuous_lead_sources_match_request_contract() -> None:
    expected_columns = {
        f"hourly_{variable}"
        for variable in open_meteo_common.HOURLY_REQUEST_VARIABLES
        if variable != "weather_code"
    }

    assert len(weather_forecast.CONTINUOUS_FORECAST_LEAD_SOURCE_COLUMNS) == 17
    assert (
        set(weather_forecast.CONTINUOUS_FORECAST_LEAD_SOURCE_COLUMNS)
        == expected_columns
    )
    assert (
        "hourly_weather_code"
        not in weather_forecast.CONTINUOUS_FORECAST_LEAD_SOURCE_COLUMNS
    )


def test_current_forecast_requires_every_continuous_lead_source() -> None:
    incomplete = _complete_current_forecast_frame().drop(
        columns=["hourly_soil_moisture_100_to_255cm"]
    )

    with pytest.raises(ValueError, match="missing continuous forecast-lead source"):
        weather_forecast.validate_complete_forecast_frame(incomplete)


@pytest.mark.parametrize(
    "invalid_value",
    [None, float("nan"), float("inf"), float("-inf")],
)
def test_current_forecast_rejects_nonfinite_continuous_lead_sources(
    invalid_value: float | None,
) -> None:
    invalid = _complete_current_forecast_frame()
    invalid.loc[invalid.index[-1], "hourly_temperature_2m"] = invalid_value

    with pytest.raises(ValueError, match="null, NaN, or infinite"):
        weather_forecast.validate_complete_forecast_frame(invalid)


def test_current_forecast_rejects_nonnumeric_continuous_lead_sources() -> None:
    invalid = _complete_current_forecast_frame()
    invalid["hourly_temperature_2m"] = invalid["hourly_temperature_2m"].astype(object)
    invalid.loc[invalid.index[-1], "hourly_temperature_2m"] = "not-a-number"

    with pytest.raises(ValueError, match="non-numeric continuous"):
        weather_forecast.validate_complete_forecast_frame(invalid)


def test_current_forecast_does_not_treat_weather_code_as_continuous() -> None:
    frame = _complete_current_forecast_frame()
    frame["hourly_weather_code"] = pd.NA

    validated = weather_forecast.validate_complete_forecast_frame(frame)

    assert validated["hourly_weather_code"].isna().all()


def test_current_forecast_allows_only_an_hour_boundary_retrieval_delay() -> None:
    invalid = _complete_current_forecast_frame()
    invalid["forecast_timestamp"] += pd.Timedelta(hours=2)

    with pytest.raises(ValueError, match="hour-boundary predecessor"):
        weather_forecast.validate_complete_forecast_frame(invalid)


def test_current_forecast_request_is_hour_anchored_through_168h(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    response = object()
    expected = pd.DataFrame({"resource_eic": ["EIC-1"]})

    class Client:
        def weather_api(
            self,
            url: str,
            *,
            params: dict[str, object],
        ) -> list[object]:
            captured["url"] = url
            captured["params"] = params
            return [response]

    def fake_build_joined_weather_frame(
        actual_response: object,
        resource_eic: str,
        *,
        forecast_timestamp: object,
    ) -> pd.DataFrame:
        assert actual_response is response
        assert resource_eic == "EIC-1"
        assert forecast_timestamp is not None
        return expected

    monkeypatch.setattr(
        weather_forecast,
        "build_joined_weather_frame",
        fake_build_joined_weather_frame,
    )

    actual = weather_forecast.fetch_forecast_for_location(
        51.25,
        6.75,
        "EIC-1",
        Client(),
    )

    assert actual is expected
    assert captured["url"] == "https://api.open-meteo.com/v1/forecast"
    params = captured["params"]
    assert isinstance(params, dict)
    assert params["forecast_hours"] == 169
    assert params["forecast_days"] == 9
    assert params["timezone"] == "Europe/Berlin"


@pytest.mark.parametrize(
    "fetch",
    [
        lambda client: historical_weather.fetch_historical_weather_for_location(
            51.25,
            6.75,
            "EIC-1",
            "2024-01-01",
            "2024-01-02",
            client,
        ),
        lambda client: (
            historical_weather_forecast.fetch_historical_forecast_for_location(
                51.25,
                6.75,
                "EIC-1",
                "2024-01-01",
                "2024-01-02",
                client,
            )
        ),
        lambda client: weather_forecast.fetch_forecast_for_location(
            51.25,
            6.75,
            "EIC-1",
            client,
        ),
    ],
)
def test_public_weather_fetchers_propagate_api_errors(fetch: object) -> None:
    class Client:
        def weather_api(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError("Open-Meteo unavailable")

    with pytest.raises(RuntimeError, match="Open-Meteo unavailable"):
        fetch(Client())  # type: ignore[operator]
