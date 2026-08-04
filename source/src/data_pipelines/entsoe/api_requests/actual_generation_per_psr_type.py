"""Data pipeline workflow for actual generation per psr type."""

from __future__ import annotations

import time

from entsoe import EntsoePandasClient
import pandas as pd
from sqlalchemy import inspect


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
    require_allowed_columns,
    require_target_table_contract,
)
from database.postgres_relations import dataframe_to_sql_on_conflict_do_update


TARGET_TABLE = "entsoe.actual_generation"
MAX_REQUEST_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5
EXPECTED_TIMESTAMP_FREQUENCY = "15 minutes"
ACTUAL_GENERATION_DATA_COLUMNS = (
    "Biomass_Actual Aggregated",
    "Fossil Brown coal/Lignite_Actual Aggregated",
    "Fossil Brown coal/Lignite_Actual Consumption",
    "Fossil Coal-derived gas_Actual Aggregated",
    "Fossil Coal-derived gas_Actual Consumption",
    "Fossil Gas_Actual Aggregated",
    "Fossil Gas_Actual Consumption",
    "Fossil Hard coal_Actual Aggregated",
    "Fossil Hard coal_Actual Consumption",
    "Fossil Oil_Actual Aggregated",
    "Fossil Oil_Actual Consumption",
    "Geothermal_Actual Aggregated",
    "Hydro Pumped Storage_Actual Aggregated",
    "Hydro Pumped Storage_Actual Consumption",
    "Hydro Run-of-river and poundage_Actual Aggregated",
    "Hydro Run-of-river and poundage_Actual Consumption",
    "Hydro Water Reservoir_Actual Aggregated",
    "Hydro Water Reservoir_Actual Consumption",
    "Nuclear_Actual Aggregated",
    "Nuclear_Actual Consumption",
    "Other_Actual Aggregated",
    "Other renewable_Actual Aggregated",
    "Solar_Actual Aggregated",
    "Waste_Actual Aggregated",
    "Waste_Actual Consumption",
    "Wind Offshore_Actual Aggregated",
    "Wind Onshore_Actual Aggregated",
    "Solar_Actual Consumption",
    "Other renewable_Actual Consumption",
    "Wind Onshore_Actual Consumption",
)
TARGET_COLUMNS = ("timestamp", *ACTUAL_GENERATION_DATA_COLUMNS)


def year_exists_in_db(
    year: int,
    table_name: str = TARGET_TABLE,
) -> bool:
    """Return whether the complete expected timestamp grid exists for a year."""
    return year_has_complete_timestamp_grid(
        get_postgres_engine(),
        year,
        table_name,
        EXPECTED_TIMESTAMP_FREQUENCY,
        required_any_non_null_columns=ACTUAL_GENERATION_DATA_COLUMNS,
    )


def query_generation_with_retries(
    client: EntsoePandasClient,
    country_code: str,
    chunk_start: pd.Timestamp,
    chunk_end: pd.Timestamp,
    max_attempts: int = MAX_REQUEST_ATTEMPTS,
) -> pd.DataFrame | None:
    """Query generation with retries."""
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.query_generation(
                country_code,
                start=chunk_start,
                end=chunk_end,
                psr_type=None,
            )
            return clip_time_index_to_half_open_period(
                response,
                chunk_start,
                chunk_end,
                context="entsoe-py actual-generation response",
            )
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
            f"ENTSO-E actual-generation request failed: {redact_sensitive_text(last_error)}"
        ) from None
    return None


def process_generation_by_year(
    client: EntsoePandasClient,
    country_code: str,
    start_year: int,
    end_year: int,
    table_name: str = TARGET_TABLE,
) -> int:
    """Process yearly data and fail after writing if any requested year failed."""
    frames: list[pd.DataFrame] = []
    failures: list[str] = []
    attempted_years: list[int] = []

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
            df_year = query_generation_with_retries(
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

        frames.append(df_year.copy())
        print(f"Year {year}: loaded successfully ({len(df_year)} rows)")

    written_rows = 0
    if frames:
        written_rows = write_generation_to_table(pd.concat(frames), table_name)
    for year in attempted_years:
        if not year_exists_in_db(year=year, table_name=table_name):
            failures.append(
                f"Year {year}: database still has an incomplete 15-minute timestamp grid"
            )
    raise_collected_errors(
        f"Actual-generation reimport (written_rows={written_rows})",
        failures,
    )
    return written_rows


def write_generation_to_table(df: pd.DataFrame, table_name: str = TARGET_TABLE) -> int:
    """Write the DataFrame to the target table."""
    if df.empty:
        print(f"No data to write to {table_name}")
        return 0

    prepared = normalize_dataframe_columns(df.reset_index())
    if "timestamp" not in prepared.columns and "index" in prepared.columns:
        prepared.rename(columns={"index": "timestamp"}, inplace=True)
    present_columns = require_allowed_columns(
        prepared.columns,
        required_columns=("timestamp",),
        allowed_columns=TARGET_COLUMNS,
        context="entsoe-py actual-generation response",
    )
    present_data_columns = [
        column for column in present_columns if column in ACTUAL_GENERATION_DATA_COLUMNS
    ]
    if not present_data_columns:
        raise ValueError(
            "entsoe-py actual-generation response must contain timestamp and at least one documented PSR value column."
        )
    empty_value_rows = prepared.loc[:, present_data_columns].isna().all(axis=1)
    if bool(empty_value_rows.any()):
        raise ValueError(
            "entsoe-py actual-generation response requires at least one non-null documented PSR value "
            "for every timestamp."
        )
    prepared = normalize_timestamp_column(
        prepared, context="entsoe-py actual-generation response"
    )
    prepared = prepared.reindex(columns=list(TARGET_COLUMNS))

    engine = get_postgres_engine()
    inspector = inspect(engine)
    require_target_table_contract(
        inspector,
        table_name,
        TARGET_COLUMNS,
        required_non_null_columns=("timestamp",),
        required_timestamptz_columns=("timestamp",),
    )

    with engine.begin() as conn:
        written_rows = dataframe_to_sql_on_conflict_do_update(
            prepared,
            table_name,
            conn,
            conflict_columns=["timestamp"],
            update_columns=list(ACTUAL_GENERATION_DATA_COLUMNS),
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

    total_written = process_generation_by_year(
        client=client,
        country_code=country_code,
        start_year=start_year,
        end_year=end_year,
        table_name=TARGET_TABLE,
    )
    print(f"\nTotal processing finished: {total_written} rows written")


if __name__ == "__main__":
    main()
