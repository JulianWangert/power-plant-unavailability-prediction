"""Load resource-level outage and water-level time series."""

from __future__ import annotations

import argparse
from typing import Iterator

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection


from exploratory_data_analysis.common import (
    DEFAULT_MIN_ANALYSIS_YEAR,
    DEFAULT_MAX_ANALYSIS_YEAR,
    LOCAL_TIMEZONE,
    get_target_engine,
    normalize_business_type,
    normalize_scalar,
)


POWER_PLANT_VIEW = "entsoe.unplanned_outage_power_plants"
TIME_SERIES_SOURCE = "analytics.timeseries_features"


def load_plants(conn: Connection) -> pd.DataFrame:
    """Load all plants that should be plotted."""
    query = text(
        f"""
        SELECT resource_eic, resource_name
        FROM {POWER_PLANT_VIEW}
        WHERE resource_eic IS NOT NULL
        """
    )
    plants = pd.read_sql_query(query, conn)
    if plants.empty:
        return plants

    plants["resource_eic"] = plants["resource_eic"].astype(str).str.strip()
    if "resource_name" in plants.columns:
        plants["resource_name"] = plants["resource_name"].astype("string").str.strip()
    else:
        plants["resource_name"] = pd.NA

    plants = plants[plants["resource_eic"] != ""]
    plants = plants.drop_duplicates(subset=["resource_eic"], keep="first")
    return plants.sort_values("resource_eic", kind="mergesort").reset_index(drop=True)


def load_timeseries_for_resource(
    conn: Connection,
    resource_eic: str,
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
) -> pd.DataFrame:
    """Load time series records for a single resource EIC."""
    query = text(
        f"""
        SELECT src.resource_eic,
               src."timestamp",
               src.pegel_wert,
               src.pegel_relativer_rang,
               src.outage_business_type AS business_type
        FROM {TIME_SERIES_SOURCE} AS src
        WHERE src.resource_eic = :resource_eic
          AND src.is_observed_study_hour IS TRUE
          AND EXTRACT(YEAR FROM src."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        ORDER BY src.resource_eic, src."timestamp"
        """
    )
    return pd.read_sql_query(
        query,
        conn,
        params={"resource_eic": resource_eic, "max_analysis_year": max_analysis_year},
    )


def _normalize_timestamp_value(value: object) -> pd.Timestamp:
    """Convert a single timestamp value to a naive local timestamp."""
    if pd.isna(value):
        return pd.NaT

    try:
        timestamp = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError):
        return pd.NaT

    if timestamp.tzinfo is not None:
        timestamp = timestamp.tz_convert(LOCAL_TIMEZONE).tz_localize(None)

    return timestamp


def normalize_timeseries_columns(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Normalize source columns to the schema expected by the plotting layer."""
    if raw_df.empty:
        return pd.DataFrame(
            columns=[
                "resource_eic",
                "resource_name",
                "timestamp",
                "water_level",
                "business_type_normalized",
                "water_level_relative_rank",
                "water_level_percent",
            ]
        )

    df = raw_df.copy()

    required_columns = {
        "resource_eic",
        "timestamp",
        "pegel_wert",
        "pegel_relativer_rang",
        "business_type",
    }
    missing_columns = required_columns.difference(df.columns)
    if missing_columns:
        raise KeyError(
            f"Missing analytics time-series columns: {sorted(missing_columns)}"
        )

    df = df.rename(columns={"pegel_wert": "water_level"})

    df["resource_eic"] = df["resource_eic"].astype(str).str.strip()
    df["timestamp"] = pd.Series(
        df["timestamp"].map(_normalize_timestamp_value),
        index=df.index,
    )
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df["water_level"] = pd.to_numeric(df["water_level"], errors="coerce")
    df["water_level_relative_rank"] = pd.to_numeric(
        df["pegel_relativer_rang"], errors="coerce"
    )
    df["water_level_percent"] = pd.NA
    df["business_type_normalized"] = df["business_type"].apply(normalize_business_type)

    if "resource_name" not in df.columns:
        df["resource_name"] = pd.NA

    df = df.dropna(subset=["timestamp", "water_level"])
    df = df[df["resource_eic"] != ""]
    df = df.sort_values(["resource_eic", "timestamp"], kind="mergesort").reset_index(
        drop=True
    )

    return df[
        [
            "resource_eic",
            "resource_name",
            "timestamp",
            "water_level",
            "business_type_normalized",
            "water_level_relative_rank",
            "water_level_percent",
        ]
    ]


def get_resource_timeseries_data(
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
) -> list[tuple[str, str, pd.DataFrame]]:
    """Load and prepare all plotting data grouped by resource EIC.

    Returns:
        List of tuples: (resource_eic, resource_name, dataframe_for_resource)
    """
    return list(iter_resource_timeseries_data(max_analysis_year=max_analysis_year))


def iter_resource_timeseries_data(
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
) -> Iterator[tuple[str, str, pd.DataFrame]]:
    """Yield plotting data one resource EIC at a time.

    This avoids loading all resources into memory before plotting.
    """
    engine = get_target_engine()

    try:
        with engine.connect() as conn:
            plants = load_plants(conn)
            if plants.empty:
                return

            for row in plants.itertuples(index=False):
                resource_eic = normalize_scalar(getattr(row, "resource_eic", ""))
                if not resource_eic:
                    continue

                resource_name = normalize_scalar(getattr(row, "resource_name", ""))
                raw_timeseries = load_timeseries_for_resource(
                    conn, resource_eic, max_analysis_year
                )
                if raw_timeseries.empty:
                    continue

                raw_timeseries["resource_name"] = resource_name
                normalized = normalize_timeseries_columns(raw_timeseries)
                if normalized.empty:
                    continue

                yield (resource_eic, resource_name, normalized.reset_index(drop=True))
    finally:
        engine.dispose()


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Load per-resource water-level time-series data."
    )
    parser.add_argument(
        "--max-analysis-year", type=int, default=DEFAULT_MAX_ANALYSIS_YEAR
    )
    return parser.parse_args()


def main() -> None:
    """Run the module command-line workflow."""
    args = parse_args()
    if args.max_analysis_year < DEFAULT_MIN_ANALYSIS_YEAR:
        raise ValueError(
            "--max-analysis-year must be at least "
            f"{DEFAULT_MIN_ANALYSIS_YEAR}"
        )
    resource_data = get_resource_timeseries_data(
        max_analysis_year=args.max_analysis_year
    )
    print(f"Loaded datasets: {len(resource_data)}")


if __name__ == "__main__":
    main()
