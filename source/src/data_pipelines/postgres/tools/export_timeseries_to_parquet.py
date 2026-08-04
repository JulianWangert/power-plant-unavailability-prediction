"""Export the feature-free hourly PostgreSQL time series to Parquet.

The source is ``analytics.timeseries``. Derived targets, lags, deltas, and
rolling-window features from ``analytics.timeseries_features`` are not read.
"""

from __future__ import annotations

import argparse
from contextlib import suppress
from dataclasses import dataclass
import logging
from pathlib import Path
from typing import Sequence

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import text
from sqlalchemy.engine import Connection

from environment.configloader import get_postgres_engine


LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[4]
SOURCE_SCHEMA = "analytics"
SOURCE_RELATION = "timeseries"
SOURCE_QUALIFIED_NAME = f"{SOURCE_SCHEMA}.{SOURCE_RELATION}"
DEFAULT_POSTGRES_SECTION = "local PostgreSQL powerplant_unavailability"
DEFAULT_OUTPUT_PARQUET = (
    PROJECT_ROOT / "outputs" / "data_exports" / "analytics_timeseries.parquet"
)
DEFAULT_CHUNK_ROWS = 50_000
DATABASE_EXPORT_TIMEZONE = "UTC"
PARQUET_COMPRESSION = "zstd"
REQUIRED_KEY_COLUMNS = ("resource_eic", "timestamp")

EXPORT_QUERY = f"""
SELECT *
FROM {SOURCE_QUALIFIED_NAME}
ORDER BY resource_eic, "timestamp"
"""

RELATION_COLUMNS_QUERY = text(
    """
    SELECT
        a.attname AS column_name,
        pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type
    FROM pg_catalog.pg_attribute AS a
    JOIN pg_catalog.pg_class AS c
      ON c.oid = a.attrelid
    JOIN pg_catalog.pg_namespace AS n
      ON n.oid = c.relnamespace
    WHERE n.nspname = :schema_name
      AND c.relname = :relation_name
      AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
      AND a.attnum > 0
      AND NOT a.attisdropped
    ORDER BY a.attnum
    """
)


@dataclass(frozen=True)
class RelationColumn:
    """PostgreSQL column metadata needed for a stable Parquet schema."""

    name: str
    postgres_type: str


def fetch_relation_columns(connection: Connection) -> tuple[RelationColumn, ...]:
    """Return columns of the fixed export relation in database order."""

    rows = (
        connection.execute(
            RELATION_COLUMNS_QUERY,
            {
                "schema_name": SOURCE_SCHEMA,
                "relation_name": SOURCE_RELATION,
            },
        )
        .mappings()
        .all()
    )
    if not rows:
        raise RuntimeError(
            f"PostgreSQL relation {SOURCE_QUALIFIED_NAME} was not found. "
            "Build the materialized time-series view before exporting it."
        )

    columns = tuple(
        RelationColumn(
            name=str(row["column_name"]),
            postgres_type=str(row["data_type"]),
        )
        for row in rows
    )
    available_columns = {column.name for column in columns}
    missing_keys = sorted(set(REQUIRED_KEY_COLUMNS).difference(available_columns))
    if missing_keys:
        raise RuntimeError(
            f"{SOURCE_QUALIFIED_NAME} is missing required export keys: "
            + ", ".join(missing_keys)
        )
    return columns


def _normalize_postgres_type(postgres_type: str) -> str:
    return " ".join(postgres_type.strip().lower().split())


def _type_family(postgres_type: str) -> str:
    normalized = _normalize_postgres_type(postgres_type)
    if normalized == "boolean":
        return "boolean"
    if normalized == "smallint":
        return "int16"
    if normalized == "integer":
        return "int32"
    if normalized == "bigint":
        return "int64"
    if normalized == "real":
        return "float32"
    if normalized == "double precision" or normalized.startswith(
        ("numeric", "decimal")
    ):
        return "float64"
    if normalized == "date":
        return "date"
    if normalized.startswith("timestamp") and normalized.endswith(
        "with time zone"
    ):
        return "timestamp_utc"
    if normalized.startswith("timestamp") and normalized.endswith(
        "without time zone"
    ):
        return "timestamp"
    if normalized == "text" or normalized.startswith(
        ("character varying", "character(")
    ):
        return "string"
    raise RuntimeError(
        f"Unsupported PostgreSQL type in {SOURCE_QUALIFIED_NAME}: {postgres_type}."
    )


def _arrow_type(postgres_type: str) -> pa.DataType:
    family = _type_family(postgres_type)
    arrow_types: dict[str, pa.DataType] = {
        "boolean": pa.bool_(),
        "int16": pa.int16(),
        "int32": pa.int32(),
        "int64": pa.int64(),
        "float32": pa.float32(),
        "float64": pa.float64(),
        "date": pa.date32(),
        "timestamp": pa.timestamp("us"),
        "timestamp_utc": pa.timestamp("us", tz="UTC"),
        "string": pa.string(),
    }
    return arrow_types[family]


def build_arrow_schema(columns: Sequence[RelationColumn]) -> pa.Schema:
    """Build a stable Arrow schema from PostgreSQL relation metadata.

    Unconstrained PostgreSQL ``numeric`` columns are represented as float64.
    The source view uses these columns for continuous measurements, while
    Parquet decimal columns require one fixed precision and scale.
    """

    if not columns:
        raise ValueError("At least one relation column is required.")
    return pa.schema(
        [
            pa.field(column.name, _arrow_type(column.postgres_type), nullable=True)
            for column in columns
        ],
        metadata={
            b"source_relation": SOURCE_QUALIFIED_NAME.encode("utf-8"),
            b"database_export_timezone": DATABASE_EXPORT_TIMEZONE.encode("ascii"),
            b"postgres_numeric_encoding": b"float64",
        },
    )


def _prepare_chunk_for_parquet(
    dataframe: pd.DataFrame,
    columns: Sequence[RelationColumn],
) -> pd.DataFrame:
    """Normalize one database chunk to the fixed Parquet schema."""

    expected_columns = [column.name for column in columns]
    actual_columns = [str(column) for column in dataframe.columns]
    if actual_columns != expected_columns:
        missing_columns = sorted(set(expected_columns).difference(actual_columns))
        unexpected_columns = sorted(set(actual_columns).difference(expected_columns))
        details: list[str] = []
        if missing_columns:
            details.append("missing=" + ", ".join(missing_columns))
        if unexpected_columns:
            details.append("unexpected=" + ", ".join(unexpected_columns))
        if not details:
            details.append("column order differs from PostgreSQL metadata")
        raise ValueError("Export query schema mismatch: " + "; ".join(details))

    prepared = dataframe.copy()
    integer_dtypes = {"int16": "Int16", "int32": "Int32", "int64": "Int64"}
    float_dtypes = {"float32": "float32", "float64": "float64"}

    for column in columns:
        family = _type_family(column.postgres_type)
        series = prepared[column.name]
        if family == "boolean":
            prepared[column.name] = series.astype("boolean")
        elif family in integer_dtypes:
            prepared[column.name] = pd.to_numeric(
                series, errors="raise"
            ).astype(integer_dtypes[family])
        elif family in float_dtypes:
            prepared[column.name] = pd.to_numeric(
                series, errors="raise"
            ).astype(float_dtypes[family])
        elif family == "date":
            prepared[column.name] = pd.to_datetime(
                series, errors="raise"
            ).dt.date
        elif family == "timestamp_utc":
            prepared[column.name] = pd.to_datetime(
                series,
                utc=True,
                errors="raise",
            )
        elif family == "timestamp":
            prepared[column.name] = pd.to_datetime(series, errors="raise")
        elif family == "string":
            prepared[column.name] = series.astype("string")

    null_counts = prepared[list(REQUIRED_KEY_COLUMNS)].isna().sum()
    null_details = ", ".join(
        f"{column}={count}" for column, count in null_counts.items() if count
    )
    if null_details:
        raise ValueError(
            f"{SOURCE_QUALIFIED_NAME} contains null export keys: {null_details}."
        )
    return prepared


def export_timeseries_to_parquet(
    output_path: Path,
    *,
    section: str = DEFAULT_POSTGRES_SECTION,
    chunk_rows: int = DEFAULT_CHUNK_ROWS,
) -> int:
    """Stream ``analytics.timeseries`` to one atomically replaced Parquet file."""

    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be greater than 0.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_output_path = output_path.with_name(f"{output_path.name}.tmp")
    temporary_output_path.unlink(missing_ok=True)

    engine = get_postgres_engine(section=section)
    writer: pq.ParquetWriter | None = None
    row_count = 0
    try:
        with engine.begin() as connection:
            connection.execute(
                text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            )
            connection.execute(
                text(f"SET LOCAL TIME ZONE '{DATABASE_EXPORT_TIMEZONE}'")
            )
            columns = fetch_relation_columns(connection)
            arrow_schema = build_arrow_schema(columns)
            writer = pq.ParquetWriter(
                temporary_output_path,
                arrow_schema,
                compression=PARQUET_COMPRESSION,
            )

            streaming_connection = connection.execution_options(
                stream_results=True,
                max_row_buffer=chunk_rows,
            )
            chunks = pd.read_sql_query(
                text(EXPORT_QUERY),
                streaming_connection,
                chunksize=chunk_rows,
            )
            for dataframe in chunks:
                prepared = _prepare_chunk_for_parquet(dataframe, columns)
                table = pa.Table.from_pandas(
                    prepared,
                    schema=arrow_schema,
                    preserve_index=False,
                    safe=True,
                )
                writer.write_table(table, row_group_size=chunk_rows)
                row_count += len(prepared)
                LOGGER.info("Exported rows: %s", f"{row_count:,}")

        if writer is None:  # pragma: no cover - set after relation inspection.
            raise RuntimeError("Parquet writer was not initialized.")
        if row_count <= 0:
            raise RuntimeError(
                f"Refusing to replace {output_path} with an empty "
                f"{SOURCE_QUALIFIED_NAME} export."
            )
        writer.close()
        writer = None
        temporary_output_path.replace(output_path)
    except Exception:
        if writer is not None:
            with suppress(Exception):
                writer.close()
        temporary_output_path.unlink(missing_ok=True)
        raise
    finally:
        engine.dispose()

    return row_count


def _resolve_output_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for the time-series export."""

    parser = argparse.ArgumentParser(
        description=(
            "Export analytics.timeseries without derived feature columns to "
            "a Zstd-compressed Parquet file."
        )
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PARQUET.relative_to(PROJECT_ROOT),
        help=(
            "Output path relative to the project root or an absolute path "
            f"(default: {DEFAULT_OUTPUT_PARQUET.relative_to(PROJECT_ROOT)})."
        ),
    )
    parser.add_argument(
        "--section",
        default=DEFAULT_POSTGRES_SECTION,
        help=f"PostgreSQL config section (default: {DEFAULT_POSTGRES_SECTION}).",
    )
    parser.add_argument(
        "--chunk-rows",
        type=int,
        default=DEFAULT_CHUNK_ROWS,
        help=f"Rows fetched per chunk (default: {DEFAULT_CHUNK_ROWS}).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Run the command-line time-series export."""

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parse_args(argv)
    output_path = _resolve_output_path(args.output)
    row_count = export_timeseries_to_parquet(
        output_path,
        section=args.section,
        chunk_rows=args.chunk_rows,
    )
    print(f"Wrote Parquet: {output_path.resolve()}")
    print(f"Rows exported: {row_count:,}")


if __name__ == "__main__":
    main()
