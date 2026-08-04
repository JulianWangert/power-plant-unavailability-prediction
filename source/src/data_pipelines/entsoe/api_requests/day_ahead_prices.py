"""Data pipeline workflow for day ahead prices."""

from __future__ import annotations

import time

from entsoe import EntsoePandasClient
from entsoe.exceptions import NoMatchingDataError
import pandas as pd
from sqlalchemy import inspect


from environment.configloader import get_entsoe_api_key, get_postgres_engine
from data_pipelines.failure_reporting import (
    raise_collected_errors,
    redact_sensitive_text,
)
from data_pipelines.entsoe.api_requests.entsoe_completeness import (
    period_has_complete_timestamp_grid,
)
from data_pipelines.entsoe.api_requests.frame_contracts import (
    clip_time_index_to_half_open_period,
    normalize_dataframe_columns,
    normalize_timestamp_column,
    require_exact_columns,
    require_target_table_contract,
)
from database.postgres_relations import dataframe_to_sql_on_conflict_do_update


TARGET_TABLE = "entsoe.day_ahead_prices"
MAX_REQUEST_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5

MARKET_AREA_SWITCH_TS = pd.Timestamp("2018-10-01", tz="Europe/Berlin").tz_convert("UTC")
COUNTRY_CODE_OLD = "DE_AT_LU"
COUNTRY_CODE_NEW = "DE_LU"
DAY_AHEAD_PRICE_START_TS = pd.Timestamp("2015-01-05", tz="Europe/Berlin").tz_convert(
    "UTC"
)
PRICE_MTU_SWITCH_TS = pd.Timestamp("2025-10-01", tz="Europe/Berlin").tz_convert("UTC")
TARGET_DATA_COLUMNS = ("price_eur_mwh",)
TARGET_COLUMNS = ("timestamp", *TARGET_DATA_COLUMNS)


def normalize_day_ahead_price_series(response: pd.Series) -> pd.DataFrame:
    """Normalize the explicit entsoe-py price-Series contract."""

    if not isinstance(response, pd.Series):
        raise TypeError(
            "entsoe-py query_day_ahead_prices must return a pandas Series; "
            f"received {type(response).__name__}."
        )
    series = response.copy()
    series.name = "price_eur_mwh"
    return series.to_frame()


def year_exists_in_db(year: int, table_name: str = TARGET_TABLE) -> bool:
    """Return whether prices follow the delivery-date MTU contract for a year."""

    year_start = pd.Timestamp(year=year, month=1, day=1, tz="UTC")
    year_end = pd.Timestamp(year=year + 1, month=1, day=1, tz="UTC")
    if year_end <= DAY_AHEAD_PRICE_START_TS:
        raise ValueError(
            "ENTSO-E day-ahead price coverage is unavailable before delivery day 2015-01-05."
        )
    coverage_start = max(year_start, DAY_AHEAD_PRICE_START_TS)
    periods: list[tuple[pd.Timestamp, pd.Timestamp, str]] = []
    if coverage_start < PRICE_MTU_SWITCH_TS:
        periods.append((coverage_start, min(year_end, PRICE_MTU_SWITCH_TS), "1 hour"))
    if year_end > PRICE_MTU_SWITCH_TS:
        periods.append(
            (max(coverage_start, PRICE_MTU_SWITCH_TS), year_end, "15 minutes")
        )

    engine = get_postgres_engine()
    return all(
        period_has_complete_timestamp_grid(
            engine,
            period_start,
            period_end,
            table_name,
            frequency,
            required_non_null_columns=TARGET_DATA_COLUMNS,
        )
        for period_start, period_end, frequency in periods
    )


def query_day_ahead_prices_with_retries(
    client: EntsoePandasClient,
    country_code: str,
    chunk_start: pd.Timestamp,
    chunk_end: pd.Timestamp,
    max_attempts: int = MAX_REQUEST_ATTEMPTS,
) -> pd.DataFrame | None:
    """Query day ahead prices with retries."""
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.query_day_ahead_prices(
                country_code, start=chunk_start, end=chunk_end
            )
            return clip_time_index_to_half_open_period(
                normalize_day_ahead_price_series(response),
                chunk_start,
                chunk_end,
                context="entsoe-py day-ahead price response",
            )
        except NoMatchingDataError:
            # Empty market periods should not be retried.
            print(
                f"No data for period {chunk_start} - {chunk_end} (NoMatchingDataError)"
            )
            return pd.DataFrame(columns=list(TARGET_DATA_COLUMNS))
        except Exception as exc:
            last_error = exc
            print(
                f"Request failed (attempt {attempt}/{max_attempts}, {exc.__class__.__name__}): "
                f"{redact_sensitive_text(exc)}"
            )
            if attempt < max_attempts:
                time.sleep(RETRY_DELAY_SECONDS * attempt)

    if last_error is not None:
        raise RuntimeError(
            f"ENTSO-E day-ahead price request failed: {redact_sensitive_text(last_error)}"
        ) from None
    return None


def get_country_periods_for_year(
    year: int,
) -> list[tuple[str, pd.Timestamp, pd.Timestamp]]:
    """Return country periods for year."""
    year_start = max(
        pd.Timestamp(year=year, month=1, day=1, tz="UTC"),
        DAY_AHEAD_PRICE_START_TS,
    )
    year_end = pd.Timestamp(year=year + 1, month=1, day=1, tz="UTC")
    if year_start >= year_end:
        raise ValueError(
            "ENTSO-E day-ahead price queries are unavailable before delivery day 2015-01-05."
        )

    if year_end <= MARKET_AREA_SWITCH_TS:
        country_periods = [(COUNTRY_CODE_OLD, year_start, year_end)]
    elif year_start >= MARKET_AREA_SWITCH_TS:
        country_periods = [(COUNTRY_CODE_NEW, year_start, year_end)]
    else:
        country_periods = [
            (COUNTRY_CODE_OLD, year_start, MARKET_AREA_SWITCH_TS),
            (COUNTRY_CODE_NEW, MARKET_AREA_SWITCH_TS, year_end),
        ]

    periods: list[tuple[str, pd.Timestamp, pd.Timestamp]] = []
    for country_code, period_start, period_end in country_periods:
        if period_start < PRICE_MTU_SWITCH_TS < period_end:
            periods.extend(
                [
                    (country_code, period_start, PRICE_MTU_SWITCH_TS),
                    (country_code, PRICE_MTU_SWITCH_TS, period_end),
                ]
            )
        else:
            periods.append((country_code, period_start, period_end))
    return periods


def process_prices_by_year(
    client: EntsoePandasClient,
    start_year: int,
    end_year: int,
    table_name: str = TARGET_TABLE,
) -> int:
    """Process prices by year and fail after writing if any requested year failed."""
    failures: list[str] = []
    attempted_years: list[int] = []
    total_written = 0

    for year in range(start_year, end_year + 1):
        print(f"\nYear {year}: Checking complete timestamp coverage...", end=" ")
        if year_exists_in_db(year=year, table_name=table_name):
            print("complete, skipping")
            continue

        print("incomplete, starting repair request...")
        attempted_years.append(year)
        year_frames: list[pd.DataFrame] = []
        for (
            period_country_code,
            period_start,
            period_end,
        ) in get_country_periods_for_year(year):
            print(
                f"Year {year}: request {period_country_code} "
                f"({period_start:%Y-%m-%d} to {period_end:%Y-%m-%d}, end exclusive)"
            )
            try:
                df_period = query_day_ahead_prices_with_retries(
                    client=client,
                    country_code=period_country_code,
                    chunk_start=period_start,
                    chunk_end=period_end,
                )
            except Exception as exc:
                message = (
                    f"Year {year}: request failed for {period_country_code} "
                    f"({period_start:%Y-%m-%d} to {period_end:%Y-%m-%d}) -> "
                    f"{redact_sensitive_text(exc)}"
                )
                print(message)
                failures.append(message)
                continue

            if df_period is None or df_period.empty:
                message = (
                    f"Year {year}: no data for {period_country_code} "
                    f"({period_start:%Y-%m-%d} to {period_end:%Y-%m-%d})"
                )
                print(message)
                failures.append(message)
                continue

            year_frames.append(df_period.copy())
            print(f"Year {year}: loaded successfully ({len(df_period)} rows)")

        if year_frames:
            df_year = pd.concat(year_frames)
            try:
                written_rows = write_prices_to_table(df_year, table_name)
            except Exception as exc:
                message = f"Year {year}: database write failed -> {redact_sensitive_text(exc)}"
                print(message)
                failures.append(message)
                continue
            total_written += written_rows
            print(f"Year {year}: loaded and written successfully ({written_rows} rows)")

    for year in attempted_years:
        if not year_exists_in_db(year=year, table_name=table_name):
            failures.append(
                f"Year {year}: database still violates the delivery-date price MTU grid"
            )
    raise_collected_errors(
        f"Day-ahead price reimport (written_rows={total_written})",
        failures,
    )
    return total_written


def write_prices_to_table(df: pd.DataFrame, table_name: str = TARGET_TABLE) -> int:
    """Write prices to table."""
    if df.empty:
        print(f"No data to write to {table_name}")
        return 0

    prepared = normalize_dataframe_columns(df.reset_index())
    if "timestamp" not in prepared.columns and "index" in prepared.columns:
        prepared.rename(columns={"index": "timestamp"}, inplace=True)
    require_exact_columns(
        prepared.columns,
        TARGET_COLUMNS,
        context="normalized entsoe-py day-ahead price response",
    )
    prepared = normalize_timestamp_column(
        prepared, context="normalized entsoe-py day-ahead price response"
    )
    if prepared["price_eur_mwh"].isna().any():
        raise ValueError(
            "Normalized entsoe-py day-ahead price response contains null prices."
        )
    prepared = prepared.loc[:, list(TARGET_COLUMNS)]

    engine = get_postgres_engine()
    inspector = inspect(engine)
    require_target_table_contract(
        inspector,
        table_name,
        TARGET_COLUMNS,
        migration_hint="the documented current ENTSO-E day-ahead-price table schema",
        required_non_null_columns=TARGET_COLUMNS,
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

    total_written = process_prices_by_year(
        client=client, start_year=start_year, end_year=end_year, table_name=TARGET_TABLE
    )
    print(f"\nTotal processing finished: {total_written} rows written")


if __name__ == "__main__":
    main()
