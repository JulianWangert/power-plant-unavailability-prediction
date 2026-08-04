"""Load synthetic Open-Meteo forecasts from Parquet and refresh PostgreSQL."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection


from environment.configloader import get_postgres_engine
from data_pipelines.open_meteo.synth_weather_forecast.weather_schema import (
    INTEGER_WEATHER_COLUMNS,
    OPEN_METEO_KEY_COLUMNS,
    OPEN_METEO_TABLE_COLUMN_TYPES,
    OPEN_METEO_TABLE_COLUMNS,
)


PROJECT_ROOT = Path(__file__).resolve().parents[5]
OUTPUT_SCHEMA = "open_meteo"
OUTPUT_TABLE = "historical_weather_forecast_synth"
OUTPUT_RELATION = f"{OUTPUT_SCHEMA}.{OUTPUT_TABLE}"
INFERENCE_SOURCE_RELATION = "open_meteo.historical_rows_without_forecast"
DEFAULT_PARQUET_DIR = (
    PROJECT_ROOT
    / "outputs"
    / "data_pipelines"
    / "open_meteo"
    / "synth_weather_forecast"
    / "inference"
)
DEFAULT_INPUT_PARQUET = (
    DEFAULT_PARQUET_DIR / "synthetic_historical_weather_forecast.parquet"
)
DEFAULT_CHUNK_SIZE = 1000
POSTGRES_TYPE_BY_DECLARATION = {
    "VARCHAR(50)": "character varying(50)",
    "DATE": "date",
    "TIMESTAMPTZ": "timestamp with time zone",
    "INT": "integer",
    "BIGINT": "bigint",
    "DOUBLE PRECISION": "double precision",
}
OUTPUT_COLUMN_CONTRACT = {
    column: POSTGRES_TYPE_BY_DECLARATION[OPEN_METEO_TABLE_COLUMN_TYPES[column]]
    for column in OPEN_METEO_TABLE_COLUMNS
}
LOCAL_TIMEZONE = "Europe/Berlin"
DAILY_MODEL_OUTPUT_COLUMNS = (
    "daily_weather_code",
    "daily_sunshine_duration",
    "daily_shortwave_radiation_sum",
)


def _resolve_path(path_value: str) -> Path:
    candidate = Path(path_value)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def validate_output_frame(dataframe: pd.DataFrame) -> None:
    """Validate the synthetic forecast frame before refreshing PostgreSQL."""
    columns = [str(column) for column in dataframe.columns]
    duplicate_columns = sorted(
        {column for column in columns if columns.count(column) > 1}
    )
    missing_columns = sorted(set(OPEN_METEO_TABLE_COLUMNS).difference(columns))
    unexpected_columns = sorted(set(columns).difference(OPEN_METEO_TABLE_COLUMNS))
    if duplicate_columns or missing_columns or unexpected_columns:
        details: list[str] = []
        if duplicate_columns:
            details.append("duplicate columns: " + ", ".join(duplicate_columns))
        if missing_columns:
            details.append("missing columns: " + ", ".join(missing_columns))
        if unexpected_columns:
            details.append("unexpected columns: " + ", ".join(unexpected_columns))
        raise ValueError(
            "Invalid synthetic forecast output contract: " + "; ".join(details)
        )

    invalid_rows = dataframe[dataframe[list(OPEN_METEO_KEY_COLUMNS)].isna().any(axis=1)]
    if not invalid_rows.empty:
        raise ValueError("Output frame contains null values in required key columns.")

    timestamps = pd.to_datetime(dataframe["timestamp"], utc=True, errors="raise")
    dates = pd.to_datetime(dataframe["date"], errors="raise").dt.date
    local_dates = timestamps.dt.tz_convert(LOCAL_TIMEZONE).dt.date
    date_mismatch = dates.ne(local_dates)
    if date_mismatch.any():
        examples = dataframe.loc[
            date_mismatch,
            ["resource_eic", "date", "timestamp"],
        ].head(5)
        raise ValueError(
            "Synthetic forecast dates do not match timestamps in "
            f"{LOCAL_TIMEZONE}: {examples.to_dict(orient='records')}."
        )

    duplicate_keys = pd.DataFrame(
        {
            "resource_eic": dataframe["resource_eic"].astype(str),
            "timestamp": timestamps,
        }
    ).duplicated()
    if duplicate_keys.any():
        raise ValueError(
            "Synthetic forecast output contains duplicate "
            "(resource_eic, timestamp) keys."
        )

    if dataframe["daily_weather_code"].isna().any():
        raise ValueError("Synthetic forecast output contains null daily weather codes.")
    daily_values = pd.DataFrame(
        {
            "resource_eic": dataframe["resource_eic"].astype(str),
            "local_date": local_dates,
            **{
                column: dataframe[column]
                for column in DAILY_MODEL_OUTPUT_COLUMNS
            },
        }
    )
    for column in DAILY_MODEL_OUTPUT_COLUMNS:
        distinct_counts = daily_values.groupby(
            ["resource_eic", "local_date"],
            sort=False,
            dropna=False,
        )[column].nunique(dropna=False)
        conflicting_groups = distinct_counts.loc[distinct_counts > 1]
        if conflicting_groups.empty:
            continue
        examples = [
            {"resource_eic": resource_eic, "date": local_date.isoformat()}
            for resource_eic, local_date in conflicting_groups.index[:5]
        ]
        raise ValueError(
            f"Synthetic forecast daily column {column} contains conflicting "
            f"resource-day values: {examples}."
        )


def load_output_frame(input_path: Path) -> pd.DataFrame:
    """Load synthetic forecast rows from the prediction Parquet."""
    if not input_path.exists():
        raise FileNotFoundError(f"Parquet file not found: {input_path.resolve()}")

    dataframe = pd.read_parquet(input_path)
    validate_output_frame(dataframe)

    clean_frame = (
        dataframe[list(OPEN_METEO_TABLE_COLUMNS)].reset_index(drop=True).copy()
    )
    clean_frame["timestamp"] = pd.to_datetime(
        clean_frame["timestamp"],
        utc=True,
        errors="raise",
    )
    clean_frame["date"] = pd.to_datetime(clean_frame["date"], errors="raise").dt.date

    for column in INTEGER_WEATHER_COLUMNS:
        clean_frame[column] = (
            pd.to_numeric(
                clean_frame[column],
                errors="raise",
            )
            .round()
            .astype("Int64")
        )

    validate_output_frame(clean_frame)
    return clean_frame


def get_relation_column_types(
    connection: Connection, relation_name: str
) -> dict[str, str]:
    """Return PostgreSQL ``format_type`` values for a table-like relation."""

    rows = connection.execute(
        text(
            """
SELECT attribute.attname AS column_name,
       format_type(attribute.atttypid, attribute.atttypmod) AS column_type
FROM pg_attribute attribute
WHERE attribute.attrelid = to_regclass(:relation_name)
  AND attribute.attnum > 0
  AND NOT attribute.attisdropped
ORDER BY attribute.attnum
"""
        ),
        {"relation_name": relation_name},
    ).mappings()
    return {str(row["column_name"]): str(row["column_type"]) for row in rows}


def get_relation_not_null_columns(
    connection: Connection, relation_name: str
) -> set[str]:
    """Return columns carrying a PostgreSQL NOT NULL constraint."""

    rows = connection.execute(
        text(
            """
SELECT attribute.attname AS column_name
FROM pg_attribute attribute
WHERE attribute.attrelid = to_regclass(:relation_name)
  AND attribute.attnum > 0
  AND NOT attribute.attisdropped
  AND attribute.attnotnull
"""
        ),
        {"relation_name": relation_name},
    ).scalars()
    return {str(column) for column in rows}


def get_relation_primary_keys(
    connection: Connection, relation_name: str
) -> list[tuple[str, ...]]:
    """Return ordered PostgreSQL primary-key column tuples."""

    rows = connection.execute(
        text(
            """
SELECT array_agg(attribute.attname ORDER BY key_column.ordinality) AS key_columns
FROM pg_constraint constraint_definition
CROSS JOIN LATERAL unnest(constraint_definition.conkey)
    WITH ORDINALITY AS key_column(attnum, ordinality)
JOIN pg_attribute attribute
  ON attribute.attrelid = constraint_definition.conrelid
 AND attribute.attnum = key_column.attnum
WHERE constraint_definition.conrelid = to_regclass(:relation_name)
  AND constraint_definition.contype = 'p'
GROUP BY constraint_definition.oid
"""
        ),
        {"relation_name": relation_name},
    ).scalars()
    return [tuple(str(column) for column in columns) for columns in rows]


def validate_relation_column_contract(
    connection: Connection,
    relation_name: str,
    expected_columns: dict[str, str],
    *,
    migration_hint: str,
    required_not_null_columns: set[str],
    primary_key_columns: tuple[str, ...],
) -> None:
    """Require an existing relation to match its database-owned column contract."""

    actual_columns = get_relation_column_types(connection, relation_name)
    if not actual_columns:
        raise ValueError(
            f"Required table {relation_name} does not exist. {migration_hint}"
        )

    missing_columns = sorted(set(expected_columns).difference(actual_columns))
    unexpected_columns = sorted(set(actual_columns).difference(expected_columns))
    mismatched_types = sorted(
        f"{column}: expected {expected_type}, found {actual_columns[column]}"
        for column, expected_type in expected_columns.items()
        if column in actual_columns and actual_columns[column] != expected_type
    )
    not_null_columns = get_relation_not_null_columns(connection, relation_name)
    missing_not_null = sorted(required_not_null_columns.difference(not_null_columns))
    primary_keys = get_relation_primary_keys(connection, relation_name)
    has_expected_primary_key = primary_key_columns in primary_keys
    if (
        missing_columns
        or unexpected_columns
        or mismatched_types
        or missing_not_null
        or not has_expected_primary_key
    ):
        details: list[str] = []
        if missing_columns:
            details.append("missing columns: " + ", ".join(missing_columns))
        if unexpected_columns:
            details.append("unexpected columns: " + ", ".join(unexpected_columns))
        if mismatched_types:
            details.append("type mismatches: " + "; ".join(mismatched_types))
        if missing_not_null:
            details.append(
                "missing NOT NULL constraints: " + ", ".join(missing_not_null)
            )
        if not has_expected_primary_key:
            details.append(
                "expected primary key: (" + ", ".join(primary_key_columns) + ")"
            )
        raise ValueError(
            f"Database contract mismatch for {relation_name}: {'; '.join(details)}. "
            f"{migration_hint}"
        )


def ensure_output_table(connection: Connection) -> None:
    """Bootstrap a missing output table or validate the existing SQL contract."""

    relation_exists = connection.execute(
        text("SELECT to_regclass(:relation_name) IS NOT NULL"),
        {"relation_name": OUTPUT_RELATION},
    ).scalar_one()
    if relation_exists:
        validate_relation_column_contract(
            connection,
            OUTPUT_RELATION,
            OUTPUT_COLUMN_CONTRACT,
            migration_hint=(
                "Apply a reviewed SQL schema migration; the writer does not alter existing tables."
            ),
            required_not_null_columns={"resource_eic", "timestamp"},
            primary_key_columns=("resource_eic", "timestamp"),
        )
        return

    column_sql = ",\n\t".join(
        f"{column} {OPEN_METEO_TABLE_COLUMN_TYPES[column]}"
        for column in OPEN_METEO_TABLE_COLUMNS
    )

    connection.execute(
        text(
            f"""
CREATE TABLE {OUTPUT_SCHEMA}.{OUTPUT_TABLE} (
    {column_sql},
    PRIMARY KEY (resource_eic, timestamp)
);
"""
        )
    )
    validate_relation_column_contract(
        connection,
        OUTPUT_RELATION,
        OUTPUT_COLUMN_CONTRACT,
        migration_hint="The bootstrap table creation did not produce the documented schema.",
        required_not_null_columns={"resource_eic", "timestamp"},
        primary_key_columns=("resource_eic", "timestamp"),
    )


def validate_source_row_count(connection: Connection, output_row_count: int) -> None:
    """Require the output to cover every current inference-source row."""

    source_row_count = int(
        connection.execute(
            text(f"SELECT count(*)::bigint FROM {INFERENCE_SOURCE_RELATION}")
        ).scalar_one()
    )
    if output_row_count != source_row_count:
        raise ValueError(
            "Synthetic forecast row count does not match the current inference source: "
            f"source={source_row_count}, output={output_row_count}."
        )


def insert_frame(
    connection: Connection, dataframe: pd.DataFrame, chunk_size: int
) -> int:
    """Insert synthetic forecast rows into PostgreSQL in deterministic chunks."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0.")

    columns = list(dataframe.columns)
    column_sql = ", ".join(columns)
    value_sql = ", ".join(f":{column}" for column in columns)
    statement = text(
        f"INSERT INTO {OUTPUT_SCHEMA}.{OUTPUT_TABLE} ({column_sql}) VALUES ({value_sql});"
    )

    inserted_rows = 0
    for start_index in range(0, len(dataframe), chunk_size):
        chunk = dataframe.iloc[start_index : start_index + chunk_size]
        records = (
            chunk.astype(object).where(pd.notna(chunk), None).to_dict(orient="records")
        )
        result = connection.execute(statement, records)
        if result.rowcount and result.rowcount > 0:
            inserted_rows += result.rowcount

    return inserted_rows


def write_frame_to_db(
    dataframe: pd.DataFrame,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> int:
    """Refresh the synthetic forecast table from a prepared DataFrame."""
    validate_output_frame(dataframe)
    engine = get_postgres_engine()

    with engine.begin() as connection:
        ensure_output_table(connection)
        validate_source_row_count(connection, len(dataframe))
        connection.execute(text(f"TRUNCATE TABLE {OUTPUT_SCHEMA}.{OUTPUT_TABLE}"))
        inserted_rows = insert_frame(connection, dataframe, chunk_size)
        if inserted_rows != len(dataframe):
            raise RuntimeError(
                "Synthetic forecast insert count differs from the validated output frame: "
                f"expected={len(dataframe)}, inserted={inserted_rows}."
            )
        return inserted_rows


def main() -> None:
    """Run the module command-line workflow."""
    parser = argparse.ArgumentParser(
        description="Refresh the synthetic Open-Meteo forecast table from a Parquet file."
    )
    parser.add_argument(
        "--input",
        default=str(DEFAULT_INPUT_PARQUET.relative_to(PROJECT_ROOT)),
        help=(
            "Input synthetic forecast Parquet path relative to the project root "
            f"(default: {DEFAULT_INPUT_PARQUET.relative_to(PROJECT_ROOT)})."
        ),
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"Rows inserted per database batch (default: {DEFAULT_CHUNK_SIZE}).",
    )

    args = parser.parse_args()
    input_path = _resolve_path(args.input)
    output_frame = load_output_frame(input_path)
    inserted_rows = write_frame_to_db(
        output_frame,
        chunk_size=args.chunk_size,
    )

    print(f"Source Parquet: {input_path.resolve()}")
    print(f"Target table: {OUTPUT_SCHEMA}.{OUTPUT_TABLE}")
    print(f"Rows prepared: {len(output_frame):,}")
    print(f"Rows inserted: {inserted_rows:,}")


if __name__ == "__main__":
    main()
