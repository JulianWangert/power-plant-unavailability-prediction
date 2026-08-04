"""Export Open-Meteo forecast error training features to Parquet."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from data_pipelines.open_meteo.synth_weather_forecast.parquet_export import (
    export_query_to_parquet,
    normalize_open_meteo_keys,
)
from environment.configloader import get_postgres_engine


PROJECT_ROOT = Path(__file__).resolve().parents[5]
DEFAULT_PARQUET_DIR = (
    PROJECT_ROOT
    / "outputs"
    / "data_pipelines"
    / "open_meteo"
    / "synth_weather_forecast"
    / "training"
)
DEFAULT_OUTPUT_PARQUET = DEFAULT_PARQUET_DIR / "forecast_error_features.parquet"
DATABASE_EXPORT_TIMEZONE = "UTC"
DEFAULT_CHUNK_ROWS = 50_000
QUERY = """
SELECT *
FROM open_meteo.forecast_error_features
ORDER BY resource_eic, timestamp
"""


def _resolve_path(path_value: str) -> Path:
    candidate = Path(path_value)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def _prepare_chunk_for_parquet(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Normalize chunk dtypes before writing to one Parquet schema."""
    return normalize_open_meteo_keys(
        dataframe,
        context="Training feature export",
    )


def export_features_to_parquet(
    output_path: Path, chunk_rows: int = DEFAULT_CHUNK_ROWS
) -> int:
    """Export the model feature view to Parquet without loading it fully into memory."""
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
        description="Export the open-meteo weather error feature view to a Parquet file."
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
    row_count = export_features_to_parquet(output_path, chunk_rows=args.chunk_rows)
    print(f"Wrote Parquet: {output_path.resolve()}")
    print(f"Rows exported: {row_count}")


if __name__ == "__main__":
    main()
