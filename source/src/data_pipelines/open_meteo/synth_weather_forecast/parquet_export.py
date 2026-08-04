"""Shared streaming Parquet export utilities for synthetic weather data."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import text
from sqlalchemy.engine import Engine

from data_pipelines.open_meteo.synth_weather_forecast.weather_schema import (
    OPEN_METEO_KEY_COLUMNS,
)


PrepareChunk = Callable[[pd.DataFrame], pd.DataFrame]


def normalize_open_meteo_keys(
    dataframe: pd.DataFrame,
    *,
    context: str,
) -> pd.DataFrame:
    """Normalize and validate the shared Open-Meteo row key."""

    missing_columns = sorted(set(OPEN_METEO_KEY_COLUMNS).difference(dataframe.columns))
    if missing_columns:
        raise ValueError(
            f"Missing key columns in {context}: {', '.join(missing_columns)}"
        )

    prepared = dataframe.copy()
    prepared["timestamp"] = pd.to_datetime(
        prepared["timestamp"],
        utc=True,
        errors="raise",
    )
    prepared["date"] = pd.to_datetime(prepared["date"], errors="raise").dt.date

    null_counts = prepared[list(OPEN_METEO_KEY_COLUMNS)].isna().sum()
    details = ", ".join(
        f"{column}={count}" for column, count in null_counts.items() if count
    )
    if details:
        raise ValueError(
            f"{context} contains null values in required key columns "
            f"after normalization: {details}."
        )
    return prepared


def export_query_to_parquet(
    *,
    engine: Engine,
    query: str,
    output_path: Path,
    prepare_chunk: PrepareChunk,
    chunk_rows: int,
    timezone: str = "UTC",
    compression: str = "zstd",
) -> int:
    """Stream one repeatable-read SQL result into an atomically replaced Parquet."""

    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be greater than 0.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(f"{output_path.suffix}.tmp")
    temporary_path.unlink(missing_ok=True)
    writer: pq.ParquetWriter | None = None
    row_count = 0

    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            connection.execute(text(f"SET LOCAL TIME ZONE '{timezone}'"))
            chunks = pd.read_sql_query(
                query,
                connection.execution_options(
                    stream_results=True,
                    max_row_buffer=chunk_rows,
                ),
                parse_dates=["timestamp"],
                chunksize=chunk_rows,
            )
            for dataframe in chunks:
                prepared = prepare_chunk(dataframe)
                table = pa.Table.from_pandas(
                    prepared,
                    schema=None if writer is None else writer.schema,
                    preserve_index=False,
                )
                if writer is None:
                    writer = pq.ParquetWriter(
                        temporary_path,
                        table.schema,
                        compression=compression,
                    )
                writer.write_table(table)
                row_count += len(dataframe)

            if writer is None:
                empty_frame = pd.read_sql_query(
                    f"SELECT * FROM ({query}) AS export_query WHERE false",
                    connection,
                    parse_dates=["timestamp"],
                )
                table = pa.Table.from_pandas(
                    prepare_chunk(empty_frame),
                    preserve_index=False,
                )
                writer = pq.ParquetWriter(
                    temporary_path,
                    table.schema,
                    compression=compression,
                )
                writer.write_table(table)
    except Exception:
        if writer is not None:
            writer.close()
        temporary_path.unlink(missing_ok=True)
        raise

    if writer is None:  # pragma: no cover - guarded by the empty-schema branch.
        raise RuntimeError("Parquet writer was not initialized.")
    writer.close()
    temporary_path.replace(output_path)
    return row_count
