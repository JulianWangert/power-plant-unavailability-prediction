"""Data pipeline workflow for day ahead load forecast dedicated renewables."""

from __future__ import annotations

import time

from entsoe import EntsoePandasClient
import pandas as pd
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


from environment.configloader import get_entsoe_api_key, get_postgres_engine
from data_pipelines.failure_reporting import (
    raise_collected_errors,
    redact_sensitive_text,
)
from data_pipelines.entsoe.api_requests.entsoe_completeness import (
    year_has_complete_timestamp_grid,
)
from data_pipelines.entsoe.api_requests.frame_contracts import (
    clip_time_index_to_half_open_period,
    normalize_dataframe_columns,
    normalize_timestamp_column,
    require_exact_columns,
    require_target_table_contract,
)
from database.postgres_relations import (
    dataframe_to_sql_on_conflict_do_update,
    relation_sql,
)


TARGET_TABLE = "entsoe.day_ahead_load_forecast_dedicated_renewables"
MAX_REQUEST_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5
PROCESS_TYPE_DAY_AHEAD = "A01"
EXPECTED_TIMESTAMP_FREQUENCY = "15 minutes"
TOTAL_LOAD_SOURCE_COLUMNS = ("Forecasted Load",)
RENEWABLE_SOURCE_COLUMNS = ("Solar", "Wind Offshore", "Wind Onshore")
RENEWABLE_TARGET_COLUMNS = (
    "solar_forecast_mw",
    "wind_offshore_forecast_mw",
    "wind_onshore_forecast_mw",
)
REQUIRED_NON_NULL_RENEWABLE_TARGET_COLUMNS = (
    "solar_forecast_mw",
    "wind_onshore_forecast_mw",
)
KNOWN_WIND_OFFSHORE_NULL_START = pd.Timestamp(
    "2015-01-04", tz="Europe/Berlin"
).tz_convert("UTC")
KNOWN_WIND_OFFSHORE_NULL_END = pd.Timestamp(
    "2015-01-05", tz="Europe/Berlin"
).tz_convert("UTC")
TARGET_DATA_COLUMNS = (
    "total_forecast_mw",
    *RENEWABLE_TARGET_COLUMNS,
)
TARGET_COLUMNS = ("timestamp", *TARGET_DATA_COLUMNS)
DAY_AHEAD_LOAD_SCHEMA_HINT = "the documented current ENTSO-E A01 table schema"


def extract_total_forecast_series(df_total_forecast: pd.DataFrame) -> pd.Series:
    """Extract the documented A01 total-load series from entsoe-py."""

    if not isinstance(df_total_forecast, pd.DataFrame):
        raise TypeError(
            "entsoe-py query_load_forecast(A01) must return a DataFrame with column 'Forecasted Load'."
        )
    normalized = normalize_dataframe_columns(df_total_forecast)
    require_exact_columns(
        normalized.columns,
        TOTAL_LOAD_SOURCE_COLUMNS,
        context="entsoe-py A01 total-load forecast response",
    )
    series = normalized["Forecasted Load"].copy()
    series.name = "total_forecast_mw"
    return series


def year_exists_in_db(
    year: int,
    table_name: str = TARGET_TABLE,
) -> bool:
    """Return whether the complete expected timestamp grid exists for a year."""
    engine = get_postgres_engine()
    has_complete_grid = year_has_complete_timestamp_grid(
        engine,
        year,
        table_name,
        EXPECTED_TIMESTAMP_FREQUENCY,
        required_non_null_columns=REQUIRED_NON_NULL_RENEWABLE_TARGET_COLUMNS,
        required_anchor_column="total_forecast_mw",
        anchor_frequency="1 hour",
    )
    if not has_complete_grid:
        return False
    return year_has_only_documented_renewable_nulls(engine, year, table_name)


def year_has_only_documented_renewable_nulls(
    engine: Engine,
    year: int,
    table_name: str = TARGET_TABLE,
) -> bool:
    """Return whether renewable nulls are limited to the documented source gap."""
    year_start = pd.Timestamp(year=year, month=1, day=1, tz="UTC")
    year_end = pd.Timestamp(year=year + 1, month=1, day=1, tz="UTC")
    with engine.connect() as connection:
        invalid_count = connection.execute(
            text(
                f"""
				SELECT count(*)
				FROM {relation_sql(table_name)} AS forecast
				WHERE forecast."timestamp" >= :year_start
				  AND forecast."timestamp" < :year_end
				  AND (
				      forecast.solar_forecast_mw IS NULL
				      OR forecast.wind_onshore_forecast_mw IS NULL
				      OR (
				          forecast.wind_offshore_forecast_mw IS NULL
				          AND NOT (
				              forecast."timestamp" >= :gap_start
				              AND forecast."timestamp" < :gap_end
				          )
				      )
				  )
				"""
            ),
            {
                "year_start": year_start,
                "year_end": year_end,
                "gap_start": KNOWN_WIND_OFFSHORE_NULL_START,
                "gap_end": KNOWN_WIND_OFFSHORE_NULL_END,
            },
        ).scalar_one()
    return int(invalid_count) == 0


def require_documented_renewable_null_contract(prepared: pd.DataFrame) -> None:
    """Reject renewable nulls outside the documented ENTSO-E source gap."""
    invalid_nulls = prepared.loc[:, list(RENEWABLE_TARGET_COLUMNS)].isna()
    allowed_offshore_gap = (prepared["timestamp"] >= KNOWN_WIND_OFFSHORE_NULL_START) & (
        prepared["timestamp"] < KNOWN_WIND_OFFSHORE_NULL_END
    )
    invalid_nulls.loc[allowed_offshore_gap, "wind_offshore_forecast_mw"] = False
    if bool(invalid_nulls.any(axis=None)):
        invalid_counts = {
            column: int(count)
            for column, count in invalid_nulls.sum().items()
            if int(count) > 0
        }
        raise ValueError(
            "Combined ENTSO-E A01 forecast frame contains renewable nulls outside the "
            "documented 2015-01-04 Wind Offshore source gap: "
            f"{invalid_counts}."
        )


def query_day_ahead_forecast_with_retries(
    client: EntsoePandasClient,
    country_code: str,
    chunk_start: pd.Timestamp,
    chunk_end: pd.Timestamp,
    max_attempts: int = MAX_REQUEST_ATTEMPTS,
) -> pd.DataFrame | None:
    """Query day ahead forecast with retries."""
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            df_total_forecast = client.query_load_forecast(
                country_code,
                start=chunk_start,
                end=chunk_end,
                process_type=PROCESS_TYPE_DAY_AHEAD,
            )
            df_wind_solar_forecast = client.query_wind_and_solar_forecast(
                country_code,
                start=chunk_start,
                end=chunk_end,
            )

            df_total_forecast = clip_time_index_to_half_open_period(
                extract_total_forecast_series(df_total_forecast).to_frame(),
                chunk_start,
                chunk_end,
                context="entsoe-py A01 total-load forecast response",
            )
            df_wind_solar_forecast = normalize_dataframe_columns(df_wind_solar_forecast)
            require_exact_columns(
                df_wind_solar_forecast.columns,
                RENEWABLE_SOURCE_COLUMNS,
                context="entsoe-py A01 wind/solar forecast response",
            )
            df_wind_solar_forecast = clip_time_index_to_half_open_period(
                df_wind_solar_forecast,
                chunk_start,
                chunk_end,
                context="entsoe-py A01 wind/solar forecast response",
            )

            df_combined = pd.concat(
                [df_total_forecast, df_wind_solar_forecast],
                axis=1,
                sort=False,
            )
            df_combined.rename(
                columns={
                    "Solar": "solar_forecast_mw",
                    "Wind Offshore": "wind_offshore_forecast_mw",
                    "Wind Onshore": "wind_onshore_forecast_mw",
                },
                inplace=True,
            )

            require_exact_columns(
                df_combined.columns,
                TARGET_DATA_COLUMNS,
                context="combined ENTSO-E A01 load and renewable forecast response",
            )
            df_combined = df_combined.loc[:, list(TARGET_DATA_COLUMNS)]
            return df_combined
        except Exception as exc:
            last_error = exc
            print(
                f"Request failed (attempt {attempt}/{max_attempts}): "
                f"{redact_sensitive_text(exc)}"
            )
            if attempt < max_attempts:
                time.sleep(RETRY_DELAY_SECONDS * attempt)

    if last_error is not None:
        raise RuntimeError(
            f"ENTSO-E A01 request failed: {redact_sensitive_text(last_error)}"
        ) from None
    return None


def process_forecast_by_year(
    client: EntsoePandasClient,
    country_code: str,
    start_year: int,
    end_year: int,
    table_name: str = TARGET_TABLE,
) -> int:
    """Process yearly data and fail after writing if any requested year failed."""
    failures: list[str] = []
    attempted_years: list[int] = []
    total_written = 0

    for year in range(start_year, end_year + 1):
        year_start = pd.Timestamp(year=year, month=1, day=1, tz="UTC")
        year_end = pd.Timestamp(year=year + 1, month=1, day=1, tz="UTC")

        print(f"\nYear {year}: Checking complete timestamp coverage...", end=" ")
        if year_exists_in_db(year=year, table_name=table_name):
            print("complete, skipping")
            continue

        print("incomplete, starting repair request...")
        attempted_years.append(year)
        try:
            df_year = query_day_ahead_forecast_with_retries(
                client=client,
                country_code=country_code,
                chunk_start=year_start,
                chunk_end=year_end,
            )
        except Exception as exc:
            message = f"Year {year}: request failed -> {redact_sensitive_text(exc)}"
            print(message)
            failures.append(message)
            continue

        if df_year is None or df_year.empty:
            message = f"Year {year}: no data returned"
            print(message)
            failures.append(message)
            continue

        try:
            written_rows = write_forecast_to_table(df_year, table_name)
        except Exception as exc:
            message = (
                f"Year {year}: database write failed -> {redact_sensitive_text(exc)}"
            )
            print(message)
            failures.append(message)
            continue
        total_written += written_rows
        print(f"Year {year}: loaded and written successfully ({written_rows} rows)")

    for year in attempted_years:
        if not year_exists_in_db(year=year, table_name=table_name):
            failures.append(
                f"Year {year}: database still has an incomplete 15-minute timestamp grid"
            )
    raise_collected_errors(
        f"Day-ahead load/renewables reimport (written_rows={total_written})",
        failures,
    )
    return total_written


def write_forecast_to_table(df: pd.DataFrame, table_name: str = TARGET_TABLE) -> int:
    """Write the DataFrame to the target table."""
    if df.empty:
        print(f"No data to write to {table_name}")
        return 0

    prepared = normalize_dataframe_columns(df.reset_index())
    if "timestamp" not in prepared.columns and "index" in prepared.columns:
        prepared.rename(columns={"index": "timestamp"}, inplace=True)
    require_exact_columns(
        prepared.columns,
        TARGET_COLUMNS,
        context="combined ENTSO-E A01 forecast frame",
    )
    prepared = normalize_timestamp_column(
        prepared, context="combined ENTSO-E A01 forecast frame"
    )
    require_documented_renewable_null_contract(prepared)
    full_hour_mask = (
        (prepared["timestamp"].dt.minute == 0)
        & (prepared["timestamp"].dt.second == 0)
        & (prepared["timestamp"].dt.microsecond == 0)
    )
    if bool(prepared.loc[full_hour_mask, "total_forecast_mw"].isna().any()):
        raise ValueError(
            "Combined ENTSO-E A01 forecast frame requires a non-null total-load anchor at every full hour."
        )
    prepared = prepared.loc[:, list(TARGET_COLUMNS)]

    engine = get_postgres_engine()
    inspector = inspect(engine)
    require_target_table_contract(
        inspector,
        table_name,
        TARGET_COLUMNS,
        migration_hint=DAY_AHEAD_LOAD_SCHEMA_HINT,
        required_non_null_columns=(
            "timestamp",
            *REQUIRED_NON_NULL_RENEWABLE_TARGET_COLUMNS,
        ),
        required_timestamptz_columns=("timestamp",),
    )

    with engine.begin() as conn:
        written_rows = dataframe_to_sql_on_conflict_do_update(
            prepared,
            table_name,
            conn,
            conflict_columns=["timestamp"],
            update_columns=list(TARGET_DATA_COLUMNS),
        )

    print(f"DB write finished: {written_rows} rows inserted/updated in {table_name}")
    return written_rows


def main() -> None:
    """Run the module command-line workflow."""
    api_key = get_entsoe_api_key()

    client = EntsoePandasClient(api_key=api_key)

    start_year = 2015
    end_year = 2025
    country_code = "DE"

    total_written = process_forecast_by_year(
        client=client,
        country_code=country_code,
        start_year=start_year,
        end_year=end_year,
        table_name=TARGET_TABLE,
    )
    print(f"\nTotal processing finished: {total_written} rows written")


if __name__ == "__main__":
    main()
