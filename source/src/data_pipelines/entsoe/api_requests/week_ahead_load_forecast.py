"""Import ENTSO-E week-ahead load forecasts into the raw database."""

from __future__ import annotations

import time

from entsoe import EntsoePandasClient
import pandas as pd
from sqlalchemy import inspect, text


from environment.configloader import get_entsoe_api_key, get_postgres_engine
from data_pipelines.failure_reporting import (
    raise_collected_errors,
    redact_sensitive_text,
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


TARGET_TABLE = "entsoe.week_ahead_load_forecast"
DEFAULT_CHUNK_MONTHS = 1
MAX_REQUEST_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 5
PROCESS_TYPE_WEEK_AHEAD = "A31"
A31_TIMEZONE = "Europe/Berlin"
EXPECTED_TIMESTAMP_FREQUENCY = "1D"
KNOWN_A31_MISSING_LOCAL_DATE_RANGES = (
    ("2015-01-01", "2015-01-18"),
    ("2015-03-02", "2015-03-08"),
    ("2015-05-17", "2015-05-24"),
    ("2015-09-28", "2015-10-04"),
    ("2016-03-21", "2016-03-27"),
    ("2016-05-30", "2016-06-05"),
    ("2016-08-08", "2016-08-14"),
    ("2019-06-02", "2019-06-09"),
    ("2019-12-23", "2019-12-29"),
)
SOURCE_DATA_COLUMNS = ("Min Forecasted Load", "Max Forecasted Load")
TARGET_DATA_COLUMNS = ("min_forecasted_load_mw", "max_forecasted_load_mw")
TARGET_COLUMNS = ("timestamp", *TARGET_DATA_COLUMNS)
SOURCE_TO_TARGET_COLUMNS = dict(
    zip(SOURCE_DATA_COLUMNS, TARGET_DATA_COLUMNS, strict=True)
)
A31_SCHEMA_HINT = "the documented current ENTSO-E A31 table schema"


def expected_a31_local_dates(year: int) -> pd.DatetimeIndex:
    """Return the documented available A31 local-date keys for one year."""

    year_start = pd.Timestamp(year=year, month=1, day=1, tz=A31_TIMEZONE)
    year_end = pd.Timestamp(year=year + 1, month=1, day=1, tz=A31_TIMEZONE)
    expected = pd.date_range(
        year_start,
        year_end,
        freq=EXPECTED_TIMESTAMP_FREQUENCY,
        inclusive="left",
    )
    for first_date, last_date in KNOWN_A31_MISSING_LOCAL_DATE_RANGES:
        range_start = pd.Timestamp(first_date, tz=A31_TIMEZONE)
        range_end = pd.Timestamp(last_date, tz=A31_TIMEZONE)
        expected = expected[(expected < range_start) | (expected > range_end)]
    return expected


def year_exists_in_db(
    year: int,
    table_name: str = TARGET_TABLE,
) -> bool:
    """Return whether one complete A31 Min/Max row exists per Berlin-local day."""

    engine = get_postgres_engine()
    inspector = inspect(engine)
    require_target_table_contract(
        inspector,
        table_name,
        TARGET_COLUMNS,
        migration_hint=A31_SCHEMA_HINT,
        required_non_null_columns=TARGET_COLUMNS,
        required_timestamptz_columns=("timestamp",),
    )
    year_start = pd.Timestamp(year=year, month=1, day=1, tz=A31_TIMEZONE)
    year_end = pd.Timestamp(year=year + 1, month=1, day=1, tz=A31_TIMEZONE)
    expected_index = expected_a31_local_dates(year)
    with engine.connect() as connection:
        rows = (
            connection.execute(
                text(
                    f"""
				SELECT "timestamp", min_forecasted_load_mw, max_forecasted_load_mw
				FROM {relation_sql(table_name)}
				WHERE "timestamp" >= :year_start
				  AND "timestamp" < :year_end
				ORDER BY "timestamp"
				"""
                ),
                {"year_start": year_start, "year_end": year_end},
            )
            .mappings()
            .all()
        )
    if len(rows) != len(expected_index):
        return False
    actual = pd.DataFrame(rows)
    actual_index = pd.DatetimeIndex(
        pd.to_datetime(actual["timestamp"], utc=True)
    ).tz_convert(A31_TIMEZONE)
    return bool(
        actual_index.equals(expected_index)
        and actual.loc[:, list(TARGET_DATA_COLUMNS)].notna().all(axis=None)
        and (actual["min_forecasted_load_mw"] <= actual["max_forecasted_load_mw"]).all()
    )


def query_load_forecast_with_retries(
    client: EntsoePandasClient,
    country_code: str,
    start_time: pd.Timestamp,
    end_time: pd.Timestamp,
    max_attempts: int = MAX_REQUEST_ATTEMPTS,
) -> pd.DataFrame | None:
    """Query load forecast with retries."""
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.query_load_forecast(
                country_code,
                start=start_time,
                end=end_time,
                process_type=PROCESS_TYPE_WEEK_AHEAD,
            )
            return clip_time_index_to_half_open_period(
                response,
                start_time,
                end_time,
                context="entsoe-py A31 load forecast response",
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
            f"ENTSO-E A31 request failed: {redact_sensitive_text(last_error)}"
        ) from None
    return None


def process_load_forecast_by_year(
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
        year_start = pd.Timestamp(year=year, month=1, day=1, tz=A31_TIMEZONE)
        year_end = pd.Timestamp(year=year + 1, month=1, day=1, tz=A31_TIMEZONE)

        print(f"\nYear {year}: Checking complete timestamp coverage...", end=" ")
        if year_exists_in_db(year=year, table_name=table_name):
            print("complete, skipping")
            continue

        print("incomplete, starting repair request...")
        attempted_years.append(year)
        try:
            df_year = query_load_forecast_with_retries(
                client=client,
                country_code=country_code,
                start_time=year_start,
                end_time=year_end,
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
        written_rows = write_load_forecast_to_table(pd.concat(frames), table_name)
    for year in attempted_years:
        if not year_exists_in_db(year=year, table_name=table_name):
            failures.append(
                f"Year {year}: database still violates the complete daily Europe/Berlin A31 Min/Max contract"
            )
    raise_collected_errors(
        f"Week-ahead A31 reimport (written_rows={written_rows})",
        failures,
    )
    return written_rows


def prepare_load_forecast_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize one entsoe-py A31 frame to the database column contract."""

    prepared = normalize_dataframe_columns(df.reset_index())
    if "timestamp" not in prepared.columns and "index" in prepared.columns:
        prepared.rename(columns={"index": "timestamp"}, inplace=True)
    require_exact_columns(
        prepared.columns,
        ("timestamp", *SOURCE_DATA_COLUMNS),
        context="entsoe-py A31 load forecast response",
    )
    prepared.rename(columns=SOURCE_TO_TARGET_COLUMNS, inplace=True)
    prepared = normalize_timestamp_column(
        prepared, context="entsoe-py A31 load forecast response"
    )
    local_timestamps = prepared["timestamp"].dt.tz_convert(A31_TIMEZONE)
    if not bool(local_timestamps.dt.hour.isin((0, 1, 23)).all()) or not bool(
        ((local_timestamps.dt.minute == 0) & (local_timestamps.dt.second == 0)).all()
    ):
        raise ValueError(
            "entsoe-py A31 load forecast response must contain supported daily anchor timestamps."
        )
    logical_dates = pd.to_datetime(local_timestamps.dt.date)
    logical_dates = logical_dates + pd.to_timedelta(
        (local_timestamps.dt.hour >= 12).astype(int), unit="D"
    )
    canonical_timestamps = (
        pd.DatetimeIndex(logical_dates).tz_localize(A31_TIMEZONE).tz_convert("UTC")
    )
    if bool(canonical_timestamps.duplicated().any()):
        raise ValueError(
            "entsoe-py A31 load forecast response contains duplicate logical forecast dates."
        )
    prepared["timestamp"] = canonical_timestamps
    missing_value_rows = prepared.loc[:, list(TARGET_DATA_COLUMNS)].isna().any(axis=1)
    if bool(missing_value_rows.any()):
        raise ValueError(
            "entsoe-py A31 load forecast response requires non-null Min/Max values for every timestamp."
        )
    if bool(
        (prepared["min_forecasted_load_mw"] > prepared["max_forecasted_load_mw"]).any()
    ):
        raise ValueError(
            "entsoe-py A31 load forecast response contains Min values above Max values."
        )
    return prepared.loc[:, list(TARGET_COLUMNS)]


def write_load_forecast_to_table(
    df: pd.DataFrame, table_name: str = TARGET_TABLE
) -> int:
    """Write the DataFrame to the target table."""
    if df.empty:
        print(f"No data to write to {table_name}")
        return 0

    prepared = prepare_load_forecast_frame(df)

    engine = get_postgres_engine()
    inspector = inspect(engine)
    require_target_table_contract(
        inspector,
        table_name,
        TARGET_COLUMNS,
        migration_hint=A31_SCHEMA_HINT,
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
    country_code = "DE"

    total_written = process_load_forecast_by_year(
        client=client,
        country_code=country_code,
        start_year=start_year,
        end_year=end_year,
        table_name=TARGET_TABLE,
    )
    print(f"\nTotal processing finished: {total_written} rows written")


if __name__ == "__main__":
    main()
