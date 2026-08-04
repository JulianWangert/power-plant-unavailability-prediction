"""Export source rows for synthetic Open-Meteo forecast inference to Parquet."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from data_pipelines.open_meteo.synth_weather_forecast.parquet_export import (
    export_query_to_parquet,
    normalize_open_meteo_keys,
)
from data_pipelines.open_meteo.synth_weather_forecast.weather_schema import (
    OPEN_METEO_KEY_COLUMNS,
    OPEN_METEO_WEATHER_COLUMNS,
    VALID_ERROR_TARGET_COLUMNS,
)
from environment.configloader import get_postgres_engine

PROJECT_ROOT = Path(__file__).resolve().parents[5]
OUTPUT_SCHEMA = "open_meteo"
SOURCE_VIEW = "historical_rows_without_forecast"
DATABASE_EXPORT_TIMEZONE = "UTC"
DEFAULT_PARQUET_DIR = (
    PROJECT_ROOT
    / "outputs"
    / "data_pipelines"
    / "open_meteo"
    / "synth_weather_forecast"
    / "inference"
)
DEFAULT_OUTPUT_PARQUET = (
    DEFAULT_PARQUET_DIR / "historical_rows_without_forecast.parquet"
)
DEFAULT_CHUNK_ROWS = 50_000
SOURCE_REQUIRED_COLUMNS = {
    *OPEN_METEO_KEY_COLUMNS,
    *(f"real_{column}" for column in OPEN_METEO_WEATHER_COLUMNS),
}
FORECAST_PLACEHOLDER_COLUMNS = tuple(
    f"forecast_{column}" for column in OPEN_METEO_WEATHER_COLUMNS
)
QUERY = f"""
SELECT *
FROM {OUTPUT_SCHEMA}.{SOURCE_VIEW}
ORDER BY resource_eic, "timestamp"
"""


def _resolve_path(path_value: str) -> Path:
    candidate = Path(path_value)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def validate_columns(
    dataframe: pd.DataFrame, required_columns: set[str], context: str
) -> None:
    """Validate that a DataFrame contains all columns required by the inference model."""
    missing_columns = sorted(required_columns.difference(dataframe.columns))
    if missing_columns:
        raise ValueError(f"Missing columns in {context}: {', '.join(missing_columns)}")


def _prepare_chunk_for_parquet(dataframe: pd.DataFrame) -> pd.DataFrame:
    validate_columns(
        dataframe, SOURCE_REQUIRED_COLUMNS, f"{OUTPUT_SCHEMA}.{SOURCE_VIEW}"
    )

    prepared_frame = dataframe.copy()
    for column in FORECAST_PLACEHOLDER_COLUMNS:
        if column not in prepared_frame.columns:
            prepared_frame[column] = pd.Series(float("nan"), index=prepared_frame.index)

    for column in VALID_ERROR_TARGET_COLUMNS:
        if column not in prepared_frame.columns:
            prepared_frame[column] = pd.Series(float("nan"), index=prepared_frame.index)

    return normalize_open_meteo_keys(
        prepared_frame,
        context="Inference source export",
    )


def export_source_to_parquet(
    output_path: Path, chunk_rows: int = DEFAULT_CHUNK_ROWS
) -> int:
    """Export the inference source view to Parquet without loading it fully into memory."""
    return export_query_to_parquet(
        engine=get_postgres_engine(),
        query=QUERY,
        output_path=output_path,
        prepare_chunk=_prepare_chunk_for_parquet,
        chunk_rows=chunk_rows,
        timezone=DATABASE_EXPORT_TIMEZONE,
    )


def main() -> None:
    """Run the module command-line workflow."""
    parser = argparse.ArgumentParser(
        description="Export source rows for synthetic Open-Meteo forecast inference to Parquet."
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_PARQUET.relative_to(PROJECT_ROOT)),
        help=(
            "Output Parquet path relative to the project root "
            f"(default: {DEFAULT_OUTPUT_PARQUET.relative_to(PROJECT_ROOT)})."
        ),
    )
    parser.add_argument(
        "--chunk-rows",
        type=int,
        default=DEFAULT_CHUNK_ROWS,
        help=f"Rows fetched and written per chunk (default: {DEFAULT_CHUNK_ROWS}).",
    )

    args = parser.parse_args()
    output_path = _resolve_path(args.output)
    row_count = export_source_to_parquet(output_path, chunk_rows=args.chunk_rows)
    print(f"Wrote Parquet: {output_path.resolve()}")
    print(f"Rows exported: {row_count:,}")


if __name__ == "__main__":
    main()
