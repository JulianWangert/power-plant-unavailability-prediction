"""Shared helpers for Open-Meteo ingestion scripts."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from typing import Final

import openmeteo_requests
import pandas as pd
import requests
import requests_cache
from retry_requests import retry
from sqlalchemy import Connection, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.sql.sqltypes import BigInteger, Date, DateTime, Float, Integer, String

from database.postgres_relations import (
    inspector_get_columns,
    inspector_has_table,
    parse_relation,
    quote_existing_identifier,
    relation_sql,
)
from environment.configloader import get_postgres_engine

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[4]
OPEN_METEO_CACHE_DIR: Final[Path] = PROJECT_ROOT / "outputs" / "cache" / "open_meteo"
OPEN_METEO_CACHE_NAME: Final[Path] = OPEN_METEO_CACHE_DIR / "requests"
OPEN_METEO_CACHE_MAX_BYTES: Final[int] = 1024**3
RESOURCE_EIC_COLUMN_COMMENT: Final[str] = (
    "Canonical power-plant identity whose API request coordinates are resolved "
    "from geo.resource_locations."
)

HOURLY_REQUEST_VARIABLES: Final[list[str]] = [
    "temperature_2m",
    "et0_fao_evapotranspiration",
    "rain",
    "snowfall",
    "snow_depth",
    "dew_point_2m",
    "relative_humidity_2m",
    "weather_code",
    "cloud_cover",
    "wind_speed_10m",
    "soil_temperature_0_to_7cm",
    "soil_moisture_0_to_7cm",
    "soil_moisture_7_to_28cm",
    "soil_temperature_7_to_28cm",
    "soil_moisture_28_to_100cm",
    "soil_moisture_100_to_255cm",
    "soil_temperature_28_to_100cm",
    "soil_temperature_100_to_255cm",
]

DAILY_REQUEST_VARIABLES: Final[list[str]] = [
    "weather_code",
    "temperature_2m_mean",
    "temperature_2m_max",
    "temperature_2m_min",
    "sunshine_duration",
    "sunrise",
    "sunset",
    "precipitation_sum",
    "rain_sum",
    "snowfall_sum",
    "shortwave_radiation_sum",
    "et0_fao_evapotranspiration",
    "wind_speed_10m_max",
]

DAILY_INTEGER_VARIABLES: Final[set[str]] = {"sunrise", "sunset"}

WEATHER_COLUMN_DEFINITIONS: Final[list[tuple[str, str]]] = [
    ("resource_eic", "VARCHAR(50)"),
    ("date", "DATE"),
    ("timestamp", "TIMESTAMPTZ"),
    ("hourly_temperature_2m", "FLOAT"),
    ("hourly_et0_fao_evapotranspiration", "FLOAT"),
    ("hourly_rain", "FLOAT"),
    ("hourly_snowfall", "FLOAT"),
    ("hourly_snow_depth", "FLOAT"),
    ("hourly_dew_point_2m", "FLOAT"),
    ("hourly_relative_humidity_2m", "FLOAT"),
    ("hourly_weather_code", "INT"),
    ("hourly_cloud_cover", "FLOAT"),
    ("hourly_wind_speed_10m", "FLOAT"),
    ("hourly_soil_temperature_0_to_7cm", "FLOAT"),
    ("hourly_soil_moisture_0_to_7cm", "FLOAT"),
    ("hourly_soil_moisture_7_to_28cm", "FLOAT"),
    ("hourly_soil_temperature_7_to_28cm", "FLOAT"),
    ("hourly_soil_moisture_28_to_100cm", "FLOAT"),
    ("hourly_soil_moisture_100_to_255cm", "FLOAT"),
    ("hourly_soil_temperature_28_to_100cm", "FLOAT"),
    ("hourly_soil_temperature_100_to_255cm", "FLOAT"),
    ("daily_weather_code", "INT"),
    ("daily_temperature_2m_mean", "FLOAT"),
    ("daily_temperature_2m_max", "FLOAT"),
    ("daily_temperature_2m_min", "FLOAT"),
    ("daily_sunshine_duration", "FLOAT"),
    ("daily_sunrise", "BIGINT"),
    ("daily_sunset", "BIGINT"),
    ("daily_precipitation_sum", "FLOAT"),
    ("daily_rain_sum", "FLOAT"),
    ("daily_snowfall_sum", "FLOAT"),
    ("daily_shortwave_radiation_sum", "FLOAT"),
    ("daily_et0_fao_evapotranspiration", "FLOAT"),
    ("daily_wind_speed_10m_max", "FLOAT"),
]


def _reset_oversized_request_cache(max_bytes: int) -> None:
    """Drop the disposable request cache when it exceeds its size budget."""

    cache_database = OPEN_METEO_CACHE_NAME.with_suffix(".sqlite")
    if not cache_database.exists() or cache_database.stat().st_size <= max_bytes:
        return
    for suffix in (".sqlite", ".sqlite-shm", ".sqlite-wal"):
        OPEN_METEO_CACHE_NAME.with_suffix(suffix).unlink(missing_ok=True)


def create_openmeteo_client(
    *,
    cache_responses: bool = True,
    cache_max_bytes: int = OPEN_METEO_CACHE_MAX_BYTES,
) -> openmeteo_requests.Client:
    """Create an Open-Meteo client with retry support.

    Args:
        cache_responses: Cache immutable archive responses indefinitely. Current
            forecast requests must pass ``False`` so a cached response cannot be
            stored with a new forecast run timestamp.
    """

    if cache_responses:
        if cache_max_bytes <= 0:
            raise ValueError("cache_max_bytes must be greater than 0.")
        OPEN_METEO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _reset_oversized_request_cache(cache_max_bytes)
        session: requests.Session = requests_cache.CachedSession(
            str(OPEN_METEO_CACHE_NAME),
            expire_after=-1,
        )
    else:
        session = requests.Session()
    retry_session = retry(session, retries=5, backoff_factor=0.2)
    return openmeteo_requests.Client(session=retry_session)


def get_open_meteo_engine() -> Engine:
    """Return the configured project PostgreSQL engine."""

    return get_postgres_engine()


def load_power_plant_locations(
    engine: Engine,
    resource_eic: str | None = None,
) -> pd.DataFrame:
    """Load all power-plant locations or one exact resource EIC."""

    query = """
        SELECT locations.resource_eic,
               locations.resource_name,
               locations.lat,
               locations.lon
        FROM geo.resource_locations AS locations
        WHERE locations.location_is_resolved
    """
    parameters: dict[str, str] = {}
    if resource_eic is not None:
        query += " AND locations.resource_eic = :resource_eic"
        parameters["resource_eic"] = resource_eic
    with engine.connect() as connection:
        return pd.read_sql(text(query), connection, params=parameters)


def parse_resource_eic_args(description: str) -> argparse.Namespace:
    """Parse the shared optional single-resource CLI scope."""

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--resource-eic",
        help="Process only the exact resource EIC instead of all geo locations.",
    )
    return parser.parse_args()


def local_date_period_utc_bounds(
    start_date: str,
    end_date: str,
    *,
    timezone: str = "Europe/Berlin",
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Return UTC bounds for an inclusive local-calendar date range."""

    local_start = pd.Timestamp(start_date).tz_localize(timezone)
    local_end_exclusive = (
        pd.Timestamp(end_date) + pd.Timedelta(days=1)
    ).tz_localize(timezone)
    return local_start.tz_convert("UTC"), local_end_exclusive.tz_convert("UTC")


def hourly_period_is_complete(
    connection: Connection,
    table_name: str,
    resource_eic: str,
    start_date: str,
    end_date: str,
) -> bool:
    """Check hourly coverage for one resource EIC and local-date period."""

    period_start, period_end_exclusive = local_date_period_utc_bounds(
        start_date, end_date
    )
    statement = text(
        f"""
        SELECT NOT EXISTS (
            SELECT 1
            FROM generate_series(
                :period_start,
                :period_end_exclusive - INTERVAL '1 hour',
                INTERVAL '1 hour'
            ) AS expected("timestamp")
            WHERE NOT EXISTS (
                SELECT 1
                FROM {relation_sql(table_name)} AS actual
                WHERE actual.resource_eic = :resource_eic
                  AND actual."timestamp" = expected."timestamp"
                  AND actual.date = (expected."timestamp" AT TIME ZONE 'Europe/Berlin')::date
            )
        )
        """
    )
    result = connection.execute(
        statement,
        {
            "resource_eic": resource_eic,
            "period_start": period_start,
            "period_end_exclusive": period_end_exclusive,
        },
    ).scalar_one()
    return bool(result)


def _build_time_index(time_block: object, timezone: str) -> pd.DatetimeIndex:
    return pd.date_range(
        start=pd.to_datetime(time_block.Time(), unit="s", utc=True),
        end=pd.to_datetime(time_block.TimeEnd(), unit="s", utc=True),
        freq=pd.Timedelta(seconds=time_block.Interval()),
        inclusive="left",
    ).tz_convert(timezone)


def _build_daily_index(
    time_block: object, timezone: str, periods: int
) -> pd.DatetimeIndex:
    start = (
        pd.to_datetime(time_block.Time(), unit="s", utc=True)
        .tz_convert(timezone)
        .normalize()
    )
    return pd.date_range(start=start, periods=periods, freq="D", tz=timezone)


def _request_variables_to_frame(
    block: object,
    variable_names: list[str],
    prefix: str,
    timezone: str,
) -> pd.DataFrame:
    values_by_name: dict[str, object] = {}
    for index, variable_name in enumerate(variable_names):
        if variable_name in DAILY_INTEGER_VARIABLES:
            values = block.Variables(index).ValuesInt64AsNumpy()
        else:
            values = block.Variables(index).ValuesAsNumpy()
        values_by_name[f"{prefix}{variable_name}"] = values

    if prefix == "hourly_":
        timestamps = _build_time_index(block, timezone)
        data: dict[str, object] = {
            "date": timestamps.date,
            "timestamp": timestamps,
        }
    else:
        first_values = next(iter(values_by_name.values()))
        date_index = _build_daily_index(block, timezone, len(first_values))
        data = {
            "date": date_index.date,
        }

    data.update(values_by_name)

    frame = pd.DataFrame(data=data)
    if prefix == "daily_":
        for column_name in ("daily_sunrise", "daily_sunset"):
            if column_name in frame.columns:
                frame[column_name] = frame[column_name].astype("Int64")

    return frame


def build_joined_weather_frame(
    response: object,
    resource_eic: str,
    *,
    forecast_timestamp: datetime | None = None,
) -> pd.DataFrame:
    """Convert an Open-Meteo response into a joined hourly/daily frame."""

    timezone = response.Timezone().decode()
    hourly_frame = _request_variables_to_frame(
        response.Hourly(), HOURLY_REQUEST_VARIABLES, "hourly_", timezone
    )
    hourly_frame.insert(0, "resource_eic", resource_eic)

    daily_frame = _request_variables_to_frame(
        response.Daily(), DAILY_REQUEST_VARIABLES, "daily_", timezone
    )

    joined_frame = pd.merge(
        hourly_frame, daily_frame, on="date", how="left", validate="many_to_one"
    )

    if forecast_timestamp is not None:
        joined_frame["forecast_timestamp"] = forecast_timestamp

    return validate_weather_source_frame(
        joined_frame,
        context=f"Open-Meteo response for {resource_eic}",
        expected_resource_eic=resource_eic,
    )


def validate_weather_source_frame(
    frame: pd.DataFrame,
    *,
    context: str,
    expected_resource_eic: str | None = None,
) -> pd.DataFrame:
    """Validate weather resource identity, timestamps, and local dates."""

    required_columns = ["resource_eic", "date", "timestamp"]
    missing_columns = sorted(set(required_columns).difference(frame.columns))
    if missing_columns:
        raise ValueError(f"{context} is missing required columns: {missing_columns}.")
    if frame.empty:
        return frame.copy()

    validated = frame.copy()
    if bool(validated[required_columns].isna().any(axis=None)):
        raise ValueError(
            f"{context} contains null resource identity, date, or timestamp values."
        )
    raw_timestamps = validated["timestamp"]
    parsed_timestamps = raw_timestamps.map(pd.Timestamp)
    naive_mask = parsed_timestamps.map(
        lambda value: value.tzinfo is None or value.utcoffset() is None
    )
    if bool(naive_mask.any()):
        raise ValueError(f"{context} contains timezone-naive timestamps.")
    validated["timestamp"] = pd.to_datetime(raw_timestamps, utc=True, errors="raise")

    duplicate_keys = validated.duplicated(
        subset=["resource_eic", "timestamp"], keep=False
    )
    if bool(duplicate_keys.any()):
        raise ValueError(
            f"{context} contains duplicate (resource_eic, timestamp) keys."
        )

    expected_dates = validated["timestamp"].dt.tz_convert("Europe/Berlin").dt.date
    actual_dates = pd.to_datetime(validated["date"], errors="raise").dt.date
    if not actual_dates.equals(expected_dates):
        raise ValueError(
            f"{context} contains dates inconsistent with Europe/Berlin timestamps."
        )
    validated["date"] = actual_dates

    if expected_resource_eic is not None:
        unexpected_resources = validated["resource_eic"].astype(str) != str(
            expected_resource_eic
        )
        if bool(unexpected_resources.any()):
            raise ValueError(
                f"{context} contains a resource other than {expected_resource_eic!r}."
            )
    return validated


def validate_location_frame(locations: pd.DataFrame, *, context: str) -> pd.DataFrame:
    """Validate the geo-owned source-location contract for weather requests."""

    required_columns = {"resource_eic", "resource_name", "lat", "lon"}
    missing_columns = sorted(required_columns.difference(locations.columns))
    if missing_columns:
        raise ValueError(f"{context} is missing required columns: {missing_columns}.")
    if locations.empty:
        raise RuntimeError(
            f"{context} returned no locations. Rebuild and validate geo relations before weather ingestion."
        )
    null_mask = locations[list(required_columns)].isna().any(axis=1)
    if bool(null_mask.any()):
        raise ValueError(
            f"{context} contains locations with null identity or coordinates."
        )
    duplicate_resources = locations["resource_eic"].astype(str).duplicated(keep=False)
    if bool(duplicate_resources.any()):
        duplicates = sorted(
            locations.loc[duplicate_resources, "resource_eic"].astype(str).unique()
        )
        raise ValueError(
            f"{context} contains duplicate resource_eic values: {duplicates[:10]}."
        )
    latitude = pd.to_numeric(locations["lat"], errors="raise")
    longitude = pd.to_numeric(locations["lon"], errors="raise")
    if bool((~latitude.between(-90.0, 90.0)).any()):
        raise ValueError(f"{context} contains latitude values outside [-90, 90].")
    if bool((~longitude.between(-180.0, 180.0)).any()):
        raise ValueError(f"{context} contains longitude values outside [-180, 180].")
    validated = locations.copy()
    validated["lat"] = latitude.astype(float)
    validated["lon"] = longitude.astype(float)
    return validated


def build_weather_table_sql(
    table_name: str,
    include_forecast_timestamp: bool = False,
    primary_key_columns: list[str] | None = None,
) -> str:
    """Build the SQL statement for a weather table."""

    columns = _weather_column_definitions(include_forecast_timestamp)

    column_sql = ",\n                ".join(
        f"{quote_existing_identifier(column_name)} {column_type}"
        for column_name, column_type in columns
    )
    if primary_key_columns is None:
        primary_key_columns = ["resource_eic", "timestamp"]
    primary_key = (
        "("
        + ", ".join(quote_existing_identifier(column) for column in primary_key_columns)
        + ")"
    )

    return (
        f"CREATE TABLE IF NOT EXISTS {relation_sql(table_name)} (\n"
        f"                {column_sql},\n"
        f"                PRIMARY KEY {primary_key}\n"
        f"            );"
    )


def _weather_column_definitions(
    include_forecast_timestamp: bool,
) -> list[tuple[str, str]]:
    columns = list(WEATHER_COLUMN_DEFINITIONS)
    if include_forecast_timestamp:
        columns.append(("forecast_timestamp", "TIMESTAMPTZ NOT NULL"))
    return columns


def _weather_type_matches(actual_type: object, expected_definition: str) -> bool:
    expected_type = expected_definition.removesuffix(" NOT NULL")
    actual_type_text = str(actual_type).upper()

    if expected_type == "VARCHAR(50)":
        return isinstance(actual_type, String) and actual_type.length == 50
    if expected_type == "DATE":
        return isinstance(actual_type, Date) and not isinstance(actual_type, DateTime)
    if expected_type == "TIMESTAMPTZ":
        return isinstance(actual_type, DateTime) and bool(actual_type.timezone)
    if expected_type in {"FLOAT", "DOUBLE PRECISION"}:
        return isinstance(actual_type, Float) and (
            actual_type_text == "DOUBLE PRECISION"
            or actual_type.__class__.__name__.upper() == "DOUBLE_PRECISION"
            or getattr(actual_type, "precision", None) == 53
        )
    if expected_type == "INT":
        return isinstance(actual_type, Integer) and not isinstance(
            actual_type, BigInteger
        )
    if expected_type == "BIGINT":
        return isinstance(actual_type, BigInteger)
    return False


def _validate_weather_table_contract(
    connection: Connection,
    table_name: str,
    *,
    include_forecast_timestamp: bool,
    primary_key_columns: list[str],
) -> None:
    inspector = inspect(connection)
    actual_columns = inspector_get_columns(inspector, table_name)
    expected_definitions = _weather_column_definitions(include_forecast_timestamp)
    actual_by_name = {str(column["name"]): column for column in actual_columns}
    expected_names = [name for name, _ in expected_definitions]
    actual_names = [str(column["name"]) for column in actual_columns]
    missing = sorted(set(expected_names).difference(actual_names))
    unexpected = sorted(set(actual_names).difference(expected_names))
    errors: list[str] = []
    if missing:
        errors.append(f"missing columns={missing}")
    if unexpected:
        errors.append(f"unexpected columns={unexpected}")
    if actual_names != expected_names:
        errors.append(f"column order={actual_names}, expected order={expected_names}")

    primary_key_column_set = set(primary_key_columns)
    for column_name, column_definition in expected_definitions:
        actual = actual_by_name.get(column_name)
        if actual is None:
            continue
        if not _weather_type_matches(actual["type"], column_definition):
            errors.append(
                f"{column_name} has type {actual['type']!s}, expected "
                f"{column_definition.removesuffix(' NOT NULL')}"
            )
        expected_nullable = not (
            column_definition.endswith(" NOT NULL")
            or column_name in primary_key_column_set
        )
        if bool(actual.get("nullable", True)) != expected_nullable:
            expected_nullability = "NULL" if expected_nullable else "NOT NULL"
            errors.append(f"{column_name} must be {expected_nullability}")

    relation = parse_relation(table_name)
    primary_key = inspector.get_pk_constraint(relation.name, schema=relation.schema)
    actual_primary_key = list(primary_key.get("constrained_columns") or [])
    if actual_primary_key != primary_key_columns:
        errors.append(
            f"primary key={actual_primary_key}, expected primary key={primary_key_columns}"
        )

    if errors:
        raise RuntimeError(
            f"PostgreSQL table {table_name} violates the Open-Meteo raw-table contract: "
            f"{'; '.join(errors)}. Provision the documented current schema before importing."
        )


def ensure_weather_table(
    connection: Connection,
    table_name: str,
    include_forecast_timestamp: bool = False,
    primary_key_columns: list[str] | None = None,
) -> None:
    """Create a missing table or validate an existing database-owned contract."""

    inspector = inspect(connection)
    expected_primary_key = primary_key_columns or ["resource_eic", "timestamp"]
    if not inspector_has_table(inspector, table_name):
        connection.execute(
            text(
                build_weather_table_sql(
                    table_name,
                    include_forecast_timestamp=include_forecast_timestamp,
                    primary_key_columns=expected_primary_key,
                )
            )
        )
    _validate_weather_table_contract(
        connection,
        table_name,
        include_forecast_timestamp=include_forecast_timestamp,
        primary_key_columns=expected_primary_key,
    )
    connection.execute(
        text(
            f"COMMENT ON COLUMN {relation_sql(table_name)}."
            f"{quote_existing_identifier('resource_eic')} IS :description"
        ),
        {"description": RESOURCE_EIC_COLUMN_COMMENT},
    )


def upsert_dataframe(
    connection: Connection,
    table_name: str,
    dataframe: pd.DataFrame,
    conflict_columns: list[str],
) -> None:
    """Insert or update a dataframe row-wise into a PostgreSQL table."""

    if dataframe.empty:
        return

    missing_conflict_columns = sorted(
        set(conflict_columns).difference(dataframe.columns)
    )
    if missing_conflict_columns:
        raise ValueError(
            f"Weather upsert frame is missing conflict columns: {missing_conflict_columns}."
        )
    if bool(dataframe[conflict_columns].isna().any(axis=None)):
        raise ValueError("Weather upsert frame contains null conflict-key values.")
    if bool(dataframe.duplicated(subset=conflict_columns, keep=False).any()):
        raise ValueError("Weather upsert frame contains duplicate conflict keys.")

    columns = list(dataframe.columns)
    column_sql = ", ".join(quote_existing_identifier(column) for column in columns)
    value_sql = ", ".join(f":{column}" for column in columns)
    update_columns = [column for column in columns if column not in conflict_columns]
    update_sql = ", ".join(
        f"{quote_existing_identifier(column)} = EXCLUDED.{quote_existing_identifier(column)}"
        for column in update_columns
    )
    conflict_sql = ", ".join(
        quote_existing_identifier(column) for column in conflict_columns
    )

    statement = text(
        f"INSERT INTO {relation_sql(table_name)} ({column_sql}) VALUES ({value_sql}) "
        f"ON CONFLICT ({conflict_sql}) DO UPDATE SET {update_sql};"
    )
    connection.execute(statement, dataframe.to_dict(orient="records"))
