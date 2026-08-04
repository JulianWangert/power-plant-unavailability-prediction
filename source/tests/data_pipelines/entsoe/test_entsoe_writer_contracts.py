from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import DateTime
from sqlalchemy.exc import SQLAlchemyError


from data_pipelines.entsoe.api_requests import (
    actual_generation_per_psr_type as actual_generation,
)
from data_pipelines.entsoe.api_requests import (
    day_ahead_load_forecast_dedicated_renewables as day_ahead_load,
)
from data_pipelines.entsoe.api_requests import day_ahead_prices
from data_pipelines.entsoe.api_requests import entsoe_completeness
from data_pipelines.entsoe.api_requests import (
    week_ahead_load_forecast as week_ahead_load,
)
from data_pipelines.entsoe.api_requests.frame_contracts import (
    normalize_timestamp_column,
    require_target_table_contract,
)
from data_pipelines.failure_reporting import (
    raise_collected_errors,
    redact_sensitive_text,
)


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)


def _a31_frame(*, timezone: str | None = "Europe/Berlin") -> pd.DataFrame:
    index = pd.date_range(
        "2024-01-01", periods=2, freq="1D", tz=timezone, name="timestamp"
    )
    return pd.DataFrame(
        {
            "Min Forecasted Load": [40_000.0, 40_100.0],
            "Max Forecasted Load": [41_000.0, 41_100.0],
        },
        index=index,
    )


def test_a31_prepare_preserves_explicit_min_max_mw_contract() -> None:
    prepared = week_ahead_load.prepare_load_forecast_frame(_a31_frame())

    assert prepared.columns.tolist() == [
        "timestamp",
        "min_forecasted_load_mw",
        "max_forecasted_load_mw",
    ]
    assert prepared["timestamp"].dt.tz is not None
    assert prepared["min_forecasted_load_mw"].tolist() == [40_000.0, 40_100.0]
    assert prepared["max_forecasted_load_mw"].tolist() == [41_000.0, 41_100.0]
    assert week_ahead_load.EXPECTED_TIMESTAMP_FREQUENCY == "1D"


@pytest.mark.parametrize(
    "defect", ["extra", "missing", "null", "reversed", "naive", "intraday"]
)
def test_a31_prepare_rejects_contract_defects(defect: str) -> None:
    frame = _a31_frame(timezone=None if defect == "naive" else "Europe/Berlin")
    if defect == "extra":
        frame["unexpected"] = 1.0
    elif defect == "missing":
        frame = frame.drop(columns="Max Forecasted Load")
    elif defect == "null":
        frame.iloc[0, 0] = None
    elif defect == "reversed":
        frame.iloc[0] = [42_000.0, 41_000.0]
    elif defect == "intraday":
        frame.index = frame.index + pd.Timedelta(hours=5)

    with pytest.raises(ValueError):
        week_ahead_load.prepare_load_forecast_frame(frame)


def test_a31_normalizes_historical_dst_daily_anchors() -> None:
    frame = pd.DataFrame(
        {
            "Min Forecasted Load": [35_718.6, 38_473.05],
            "Max Forecasted Load": [53_747.09, 67_204.71],
        },
        index=pd.DatetimeIndex(
            [
                pd.Timestamp("2015-10-25 00:00", tz="Europe/Berlin"),
                pd.Timestamp("2015-10-25 23:00", tz="Europe/Berlin"),
            ],
            name="timestamp",
        ),
    )

    prepared = week_ahead_load.prepare_load_forecast_frame(frame)
    local_dates = prepared["timestamp"].dt.tz_convert("Europe/Berlin").dt.date

    assert [str(value) for value in local_dates] == ["2015-10-25", "2015-10-26"]


def test_a31_expected_dates_preserve_documented_source_gaps() -> None:
    assert len(week_ahead_load.expected_a31_local_dates(2015)) == 325
    assert len(week_ahead_load.expected_a31_local_dates(2016)) == 345
    assert len(week_ahead_load.expected_a31_local_dates(2019)) == 350
    assert len(week_ahead_load.expected_a31_local_dates(2025)) == 365
    assert pd.Timestamp("2015-01-01", tz="Europe/Berlin") not in (
        week_ahead_load.expected_a31_local_dates(2015)
    )


def test_a01_uses_load_endpoint_and_does_not_fill_raw_load_in_python() -> None:
    calls: list[tuple[str, str | None]] = []
    hourly_index = pd.date_range("2024-01-01", periods=2, freq="1h", tz="UTC")
    quarter_hour_index = pd.date_range("2024-01-01", periods=5, freq="15min", tz="UTC")

    class Client:
        def query_load_forecast(
            self, country_code: str, **kwargs: object
        ) -> pd.DataFrame:
            calls.append(("load", str(kwargs.get("process_type"))))
            return pd.DataFrame(
                {"Forecasted Load": [50_000.0, 50_100.0]}, index=hourly_index
            )

        def query_wind_and_solar_forecast(
            self,
            country_code: str,
            **kwargs: object,
        ) -> pd.DataFrame:
            calls.append(("renewables", None))
            return pd.DataFrame(
                {
                    "Solar": [0.0, 1.0, 2.0, 3.0, 4.0],
                    "Wind Offshore": [5.0] * 5,
                    "Wind Onshore": [10.0] * 5,
                },
                index=quarter_hour_index,
            )

    result = day_ahead_load.query_day_ahead_forecast_with_retries(
        Client(),
        "DE",
        pd.Timestamp("2024-01-01", tz="UTC"),
        pd.Timestamp("2024-01-01T01:00:00Z"),
        max_attempts=1,
    )

    assert calls == [("load", "A01"), ("renewables", None)]
    assert result is not None
    assert result.index.max() == pd.Timestamp("2024-01-01T00:45:00Z")
    assert result.columns.tolist() == list(day_ahead_load.TARGET_DATA_COLUMNS)
    assert pd.isna(
        result.loc[pd.Timestamp("2024-01-01T00:15:00Z"), "total_forecast_mw"]
    )


def test_a01_writer_rejects_undocumented_renewable_nulls_and_missing_load_anchors() -> (
    None
):
    index = pd.date_range(
        "2024-01-01", periods=4, freq="15min", tz="UTC", name="timestamp"
    )
    frame = pd.DataFrame(
        {
            "total_forecast_mw": [50_000.0, None, None, None],
            "solar_forecast_mw": [1.0, 2.0, 3.0, 4.0],
            "wind_offshore_forecast_mw": [5.0] * 4,
            "wind_onshore_forecast_mw": [10.0] * 4,
        },
        index=index,
    )

    missing_renewable = frame.copy()
    missing_renewable.iloc[
        1, missing_renewable.columns.get_loc("solar_forecast_mw")
    ] = None
    with pytest.raises(ValueError, match="outside the documented"):
        day_ahead_load.write_forecast_to_table(missing_renewable)

    missing_anchor = frame.copy()
    missing_anchor.iloc[0, missing_anchor.columns.get_loc("total_forecast_mw")] = None
    with pytest.raises(ValueError, match="full hour"):
        day_ahead_load.write_forecast_to_table(missing_anchor)


def test_a01_documented_offshore_source_gap_remains_nullable() -> None:
    index = pd.date_range(
        "2015-01-04",
        periods=4,
        freq="15min",
        tz="Europe/Berlin",
        name="timestamp",
    )
    prepared = pd.DataFrame(
        {
            "timestamp": index,
            "total_forecast_mw": [50_000.0, None, None, None],
            "solar_forecast_mw": [1.0, 2.0, 3.0, 4.0],
            "wind_offshore_forecast_mw": [None] * 4,
            "wind_onshore_forecast_mw": [10.0] * 4,
        }
    )

    day_ahead_load.require_documented_renewable_null_contract(prepared)

    prepared.loc[0, "timestamp"] = pd.Timestamp("2015-01-05", tz="Europe/Berlin")
    with pytest.raises(ValueError, match="outside the documented"):
        day_ahead_load.require_documented_renewable_null_contract(prepared)


def test_a01_completeness_uses_renewable_and_hourly_anchor_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    monkeypatch.setattr(day_ahead_load, "get_postgres_engine", lambda: object())

    def complete(*_args: object, **kwargs: object) -> bool:
        captured.update(kwargs)
        return True

    monkeypatch.setattr(day_ahead_load, "year_has_complete_timestamp_grid", complete)
    monkeypatch.setattr(
        day_ahead_load,
        "year_has_only_documented_renewable_nulls",
        lambda *_args: True,
    )

    assert day_ahead_load.year_exists_in_db(2024)
    assert captured == {
        "required_non_null_columns": (
            day_ahead_load.REQUIRED_NON_NULL_RENEWABLE_TARGET_COLUMNS
        ),
        "required_anchor_column": "total_forecast_mw",
        "anchor_frequency": "1 hour",
    }


def test_day_ahead_price_requires_the_documented_series_response() -> None:
    series = pd.Series(
        [100.0],
        index=pd.DatetimeIndex([pd.Timestamp("2024-01-01", tz="UTC")]),
    )
    normalized = day_ahead_prices.normalize_day_ahead_price_series(series)

    assert normalized.columns.tolist() == ["price_eur_mwh"]
    with pytest.raises(TypeError, match="pandas Series"):
        day_ahead_prices.normalize_day_ahead_price_series(series.to_frame())  # type: ignore[arg-type]


def test_entsoe_queries_exclude_the_inclusive_api_end_boundary() -> None:
    period_start = pd.Timestamp("2024-01-01T00:00:00Z")
    period_end = pd.Timestamp("2024-01-01T01:00:00Z")
    response_index = pd.DatetimeIndex([period_start, period_end])

    class WeekClient:
        def query_load_forecast(
            self, *_args: object, **_kwargs: object
        ) -> pd.DataFrame:
            return pd.DataFrame(
                {
                    "Min Forecasted Load": [40_000.0, 40_100.0],
                    "Max Forecasted Load": [41_000.0, 41_100.0],
                },
                index=response_index,
            )

    class GenerationClient:
        def query_generation(self, *_args: object, **_kwargs: object) -> pd.DataFrame:
            return pd.DataFrame(
                {"Biomass_Actual Aggregated": [1.0, 2.0]},
                index=response_index,
            )

    class PriceClient:
        def query_day_ahead_prices(
            self, *_args: object, **_kwargs: object
        ) -> pd.Series:
            return pd.Series([100.0, 101.0], index=response_index)

    week = week_ahead_load.query_load_forecast_with_retries(
        WeekClient(), "DE", period_start, period_end, max_attempts=1
    )
    generation = actual_generation.query_generation_with_retries(
        GenerationClient(), "DE", period_start, period_end, max_attempts=1
    )
    prices = day_ahead_prices.query_day_ahead_prices_with_retries(
        PriceClient(), "DE_LU", period_start, period_end, max_attempts=1
    )

    for frame in (week, generation, prices):
        assert frame is not None
        assert frame.index.tolist() == [period_start]


def test_entsoe_retry_and_aggregate_errors_redact_credentials(
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret_message = (
        "GET https://example.invalid/api?securityToken=TOPSECRET&api_key=SECOND "
        "token=THIRD password:FOUR {'access_token': 'FIFTH'}"
    )
    secrets = ("TOPSECRET", "SECOND", "THIRD", "FOUR", "FIFTH")
    period_start = pd.Timestamp("2024-01-01T00:00:00Z")
    period_end = pd.Timestamp("2024-01-01T01:00:00Z")

    class Client:
        def query_load_forecast(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError(secret_message)

        def query_wind_and_solar_forecast(
            self, *_args: object, **_kwargs: object
        ) -> None:
            raise RuntimeError(secret_message)

        def query_generation(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError(secret_message)

        def query_day_ahead_prices(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError(secret_message)

    requests = [
        lambda: week_ahead_load.query_load_forecast_with_retries(
            Client(), "DE", period_start, period_end, max_attempts=1
        ),
        lambda: day_ahead_load.query_day_ahead_forecast_with_retries(
            Client(), "DE", period_start, period_end, max_attempts=1
        ),
        lambda: actual_generation.query_generation_with_retries(
            Client(), "DE", period_start, period_end, max_attempts=1
        ),
        lambda: day_ahead_prices.query_day_ahead_prices_with_retries(
            Client(), "DE_LU", period_start, period_end, max_attempts=1
        ),
    ]

    for request in requests:
        with pytest.raises(RuntimeError) as error_info:
            request()
        rendered = f"{capsys.readouterr().out}\n{error_info.value}"
        assert "[REDACTED]" in rendered
        for secret in secrets:
            assert secret not in rendered

    assert "TOPSECRET" not in redact_sensitive_text(secret_message)
    with pytest.raises(RuntimeError) as aggregate_error:
        raise_collected_errors("ENTSO-E batch", [secret_message])
    for secret in secrets:
        assert secret not in str(aggregate_error.value)


def test_day_ahead_price_completeness_switches_to_native_quarter_hours(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[pd.Timestamp, pd.Timestamp, str]] = []
    monkeypatch.setattr(day_ahead_prices, "get_postgres_engine", lambda: object())

    def complete(
        _engine: object,
        period_start: pd.Timestamp,
        period_end: pd.Timestamp,
        _table_name: str,
        frequency: str,
        **_kwargs: object,
    ) -> bool:
        calls.append((period_start, period_end, frequency))
        return True

    monkeypatch.setattr(
        day_ahead_prices, "period_has_complete_timestamp_grid", complete
    )

    assert day_ahead_prices.year_exists_in_db(2025)
    assert calls == [
        (
            pd.Timestamp("2025-01-01T00:00:00Z"),
            pd.Timestamp("2025-09-30T22:00:00Z"),
            "1 hour",
        ),
        (
            pd.Timestamp("2025-09-30T22:00:00Z"),
            pd.Timestamp("2026-01-01T00:00:00Z"),
            "15 minutes",
        ),
    ]


def test_day_ahead_price_market_area_switch_uses_local_delivery_day() -> None:
    periods = day_ahead_prices.get_country_periods_for_year(2018)

    assert periods == [
        (
            day_ahead_prices.COUNTRY_CODE_OLD,
            pd.Timestamp("2018-01-01T00:00:00Z"),
            pd.Timestamp("2018-09-30T22:00:00Z"),
        ),
        (
            day_ahead_prices.COUNTRY_CODE_NEW,
            pd.Timestamp("2018-09-30T22:00:00Z"),
            pd.Timestamp("2019-01-01T00:00:00Z"),
        ),
    ]

    mtu_periods = day_ahead_prices.get_country_periods_for_year(2025)
    assert mtu_periods == [
        (
            day_ahead_prices.COUNTRY_CODE_NEW,
            pd.Timestamp("2025-01-01T00:00:00Z"),
            pd.Timestamp("2025-09-30T22:00:00Z"),
        ),
        (
            day_ahead_prices.COUNTRY_CODE_NEW,
            pd.Timestamp("2025-09-30T22:00:00Z"),
            pd.Timestamp("2026-01-01T00:00:00Z"),
        ),
    ]


def test_day_ahead_price_coverage_starts_on_platform_delivery_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[pd.Timestamp, pd.Timestamp, str]] = []
    monkeypatch.setattr(day_ahead_prices, "get_postgres_engine", lambda: object())

    def complete(
        _engine: object,
        period_start: pd.Timestamp,
        period_end: pd.Timestamp,
        _table_name: str,
        frequency: str,
        **_kwargs: object,
    ) -> bool:
        calls.append((period_start, period_end, frequency))
        return True

    monkeypatch.setattr(
        day_ahead_prices, "period_has_complete_timestamp_grid", complete
    )

    assert day_ahead_prices.year_exists_in_db(2015)
    assert calls == [
        (
            pd.Timestamp("2015-01-04T23:00:00Z"),
            pd.Timestamp("2016-01-01T00:00:00Z"),
            "1 hour",
        )
    ]
    with pytest.raises(ValueError, match="unavailable before"):
        day_ahead_prices.year_exists_in_db(2014)
    assert day_ahead_prices.get_country_periods_for_year(2015)[0][1] == pd.Timestamp(
        "2015-01-04T23:00:00Z"
    )


def test_timestamp_contract_rejects_naive_and_duplicate_instants() -> None:
    with pytest.raises(ValueError, match="timezone-naive"):
        normalize_timestamp_column(
            pd.DataFrame({"timestamp": [pd.Timestamp("2024-01-01")]}),
            context="test source",
        )

    with pytest.raises(ValueError, match="duplicate timestamps"):
        normalize_timestamp_column(
            pd.DataFrame(
                {
                    "timestamp": [
                        pd.Timestamp("2024-01-01T01:00:00+01:00"),
                        pd.Timestamp("2024-01-01T00:00:00Z"),
                    ]
                }
            ),
            context="test source",
        )


class _Inspector:
    def __init__(self, columns: list[str], *, exists: bool = True) -> None:
        self.columns = columns
        self.exists = exists

    def has_table(self, name: str, schema: str | None = None) -> bool:
        return self.exists

    def get_columns(self, name: str, schema: str | None = None) -> list[dict[str, str]]:
        return [{"name": column} for column in self.columns]


def test_target_writer_contract_rejects_missing_and_extra_database_columns() -> None:
    with pytest.raises(RuntimeError, match="does not exist"):
        require_target_table_contract(
            _Inspector([], exists=False),
            "entsoe.test",
            ("timestamp", "value"),
        )

    with pytest.raises(RuntimeError, match="unexpected=.*legacy"):
        require_target_table_contract(
            _Inspector(["timestamp", "value", "legacy"]),
            "entsoe.test",
            ("timestamp", "value"),
        )


def test_target_writer_contract_rejects_nullable_values_and_naive_timestamp_types() -> (
    None
):
    class Inspector:
        def has_table(self, name: str, schema: str | None = None) -> bool:
            return True

        def get_columns(
            self, name: str, schema: str | None = None
        ) -> list[dict[str, object]]:
            return [
                {
                    "name": "timestamp",
                    "nullable": False,
                    "type": DateTime(timezone=False),
                },
                {"name": "value", "nullable": True, "type": object()},
            ]

    with pytest.raises(
        RuntimeError,
        match="nullable_required_non_null=.*value.*non_timestamptz=.*timestamp",
    ):
        require_target_table_contract(
            Inspector(),
            "entsoe.test",
            ("timestamp", "value"),
            required_non_null_columns=("timestamp", "value"),
            required_timestamptz_columns=("timestamp",),
        )


@contextmanager
def _connection_context(connection: object) -> Iterator[object]:
    yield connection


class _ScalarResult:
    def __init__(self, value: bool) -> None:
        self.value = value

    def scalar_one(self) -> bool:
        return self.value


def test_completeness_builds_all_any_and_anchor_value_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class Connection:
        def execute(
            self, statement: object, parameters: dict[str, object]
        ) -> _ScalarResult:
            captured["sql"] = str(statement)
            captured["parameters"] = parameters
            return _ScalarResult(True)

    class Engine:
        def connect(self) -> AbstractContextManager[object]:
            return _connection_context(Connection())

    monkeypatch.setattr(entsoe_completeness, "inspect", lambda _engine: object())
    monkeypatch.setattr(entsoe_completeness, "inspector_has_table", lambda *_args: True)
    monkeypatch.setattr(
        entsoe_completeness,
        "inspector_get_columns",
        lambda *_args: [
            {"name": "timestamp"},
            {"name": "minimum"},
            {"name": "load"},
            {"name": "solar"},
        ],
    )

    assert entsoe_completeness.year_has_complete_timestamp_grid(
        Engine(),  # type: ignore[arg-type]
        2024,
        "entsoe.test",
        "15 minutes",
        required_non_null_columns=("minimum",),
        required_any_non_null_columns=("load", "solar"),
        required_anchor_column="load",
        anchor_frequency="1 hour",
    )
    sql = str(captured["sql"])
    assert 'actual."minimum" IS NOT NULL' in sql
    assert 'actual."load" IS NOT NULL OR actual."solar" IS NOT NULL' in sql
    assert 'anchor."timestamp" = anchor_period.period_start' in sql
    assert 'anchor."load" IS NOT NULL' in sql
    assert captured["parameters"] == {
        "year_start": pd.Timestamp("2024-01-01", tz="UTC"),
        "year_end": pd.Timestamp("2025-01-01", tz="UTC"),
        "frequency": "15 minutes",
        "anchor_frequency": "1 hour",
    }


def test_completeness_does_not_treat_database_errors_as_missing_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Connection:
        def execute(self, *_args: object, **_kwargs: object) -> None:
            raise SQLAlchemyError("database unavailable")

    class Engine:
        def connect(self) -> AbstractContextManager[object]:
            return _connection_context(Connection())

    monkeypatch.setattr(entsoe_completeness, "inspect", lambda _engine: object())
    monkeypatch.setattr(entsoe_completeness, "inspector_has_table", lambda *_args: True)
    monkeypatch.setattr(
        entsoe_completeness,
        "inspector_get_columns",
        lambda *_args: [{"name": "timestamp"}],
    )

    with pytest.raises(RuntimeError, match="database error must be resolved"):
        entsoe_completeness.year_has_complete_timestamp_grid(
            Engine(),  # type: ignore[arg-type]
            2024,
            "entsoe.test",
            "1 hour",
        )


def test_actual_generation_rejects_an_empty_psr_row() -> None:
    frame = pd.DataFrame(
        {"Biomass_Actual Aggregated": [1.0, None]},
        index=pd.date_range(
            "2024-01-01", periods=2, freq="15min", tz="UTC", name="timestamp"
        ),
    )

    with pytest.raises(ValueError, match="for every timestamp"):
        actual_generation.write_generation_to_table(frame)


def test_actual_generation_allows_missing_known_psr_columns_but_rejects_unknown_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[pd.DataFrame] = []

    class Engine:
        def begin(self) -> AbstractContextManager[object]:
            return _connection_context(object())

    monkeypatch.setattr(actual_generation, "get_postgres_engine", Engine)
    monkeypatch.setattr(actual_generation, "inspect", lambda _engine: object())
    monkeypatch.setattr(
        actual_generation,
        "require_target_table_contract",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        actual_generation,
        "dataframe_to_sql_on_conflict_do_update",
        lambda frame, *_args, **_kwargs: captured.append(frame.copy()) or len(frame),
    )
    frame = pd.DataFrame(
        {"Biomass_Actual Aggregated": [1.0]},
        index=pd.DatetimeIndex(
            [pd.Timestamp("2024-01-01", tz="UTC")], name="timestamp"
        ),
    )

    assert actual_generation.write_generation_to_table(frame) == 1
    assert captured[0].columns.tolist() == list(actual_generation.TARGET_COLUMNS)
    assert captured[0]["Biomass_Actual Aggregated"].tolist() == [1.0]
    assert captured[0]["Fossil Gas_Actual Aggregated"].isna().all()

    unknown = frame.rename(
        columns={"Biomass_Actual Aggregated": "Unknown PSR_Actual Aggregated"}
    )
    with pytest.raises(ValueError, match="unexpected"):
        actual_generation.write_generation_to_table(unknown)


def test_model_sql_contracts_keep_derivations_in_postgresql() -> None:
    scripts = PROJECT_ROOT / "src/data_pipelines/postgres/model_views"
    timeseries = (scripts / "mv_timeseries.sql").read_text(encoding="utf-8")
    feature_sql = (scripts / "mv_timeseries_features.sql").read_text(encoding="utf-8")
    analytics_entry = (scripts / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )

    assert (
        "(wal_1.min_forecasted_load_mw + wal_1.max_forecasted_load_mw) / 2.0"
        in timeseries
    )
    assert "week_ahead_load_forecast_daily AS MATERIALIZED" in timeseries
    assert "AT TIME ZONE 'Europe/Berlin'" in timeseries
    assert "avg(dap_1.price_eur_mwh) AS day_ahead_price_eur_mwh" in timeseries
    assert "date_trunc('hour'::text, dap_1.\"timestamp\", 'UTC'::text)" in timeseries
    for sql in (timeseries, feature_sql, analytics_entry):
        assert "dedicated_renewables_" not in sql
        assert "day_ahead_load_solar_mw" not in sql
    assert timeseries.count("FROM entsoe.day_ahead_load_processed") == 1
    assert "day_ahead_solar_generation_forecast_mw" in timeseries
    assert "day_ahead_residual_load_forecast_mw" in timeseries
