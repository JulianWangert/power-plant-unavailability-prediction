"""Import reBAP point-cloud CSV snapshots into market.rebap_imbalance_prices.

Timezone: CET/CEST as reported by the source file
Units: reBAP in EUR/MWh, NRV balance in MW
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from sqlalchemy import inspect
from sqlalchemy.engine import Engine


from environment.configloader import get_postgres_engine
from database.postgres_relations import (
    inspector_get_columns,
    inspector_has_table,
)
from database.table_refresh import replace_table_rows

TARGET_TABLE_NAME = "market.rebap_imbalance_prices"
SOURCE_FILE_PATTERN = "reBAP Punktewolke*.csv"
TARGET_COLUMNS = ["timestamp", "rebap_preis", "nrv_saldo_mw"]
EXPECTED_COLUMNS = {
    "Datum",
    "Zeitzone",
    "von",
    "bis",
    "reBAP (EUR/MWh)",
    "NRV-Saldo (in MW)",
}
TIMEZONE_OFFSETS = {
    "CET": "+0100",
    "CEST": "+0200",
}


def _get_project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _get_source_directory() -> Path:
    source_dir = _get_project_root() / "data" / "netztransparenz"
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")
    return source_dir


def _get_csv_files(source_dir: Path) -> list[Path]:
    files = sorted(
        source_dir.glob(SOURCE_FILE_PATTERN),
        key=lambda file_path: file_path.stat().st_mtime,
    )
    if not files:
        raise FileNotFoundError(
            f"No CSV files matching {SOURCE_FILE_PATTERN!r} found in {source_dir}"
        )
    return [files[-1]]


def _validate_required_columns(df: pd.DataFrame, file_path: Path) -> None:
    missing = EXPECTED_COLUMNS.difference(df.columns)
    if missing:
        missing_str = ", ".join(sorted(missing))
        raise ValueError(f"Missing expected columns in {file_path.name}: {missing_str}")


def _parse_decimal_series(series: pd.Series) -> pd.Series:
    values = series.astype("string").str.strip()
    values = values.str.replace("\u00a0", "", regex=False)
    comma_decimal = values.str.contains(",", na=False)
    values.loc[comma_decimal] = (
        values.loc[comma_decimal]
        .str.replace(".", "", regex=False)
        .str.replace(",", ".", regex=False)
    )
    return pd.to_numeric(values, errors="coerce")


def _build_timestamp_series(df: pd.DataFrame, file_path: Path) -> pd.Series:
    timezone_labels = df["Zeitzone"].astype("string").str.strip().str.upper()
    unknown_timezones = sorted(set(timezone_labels.dropna()) - set(TIMEZONE_OFFSETS))
    if unknown_timezones:
        unknown_str = ", ".join(unknown_timezones)
        raise ValueError(
            f"Unexpected Zeitzone values in {file_path.name}: {unknown_str}"
        )

    timezone_offsets = timezone_labels.map(TIMEZONE_OFFSETS)
    wall_times = df["von"].astype("string").str.strip().str.upper()
    dst_markers = wall_times.str.extract(
        r"^\d{2}([AB]):\d{2}$",
        expand=False,
    )
    invalid_dst_marker = (
        dst_markers.eq("A") & timezone_labels.ne("CEST")
    ) | (
        dst_markers.eq("B") & timezone_labels.ne("CET")
    )
    if bool(invalid_dst_marker.fillna(False).any()):
        examples = (
            df.loc[invalid_dst_marker.fillna(False), ["Datum", "Zeitzone", "von"]]
            .head(5)
            .to_dict(orient="records")
        )
        raise ValueError(
            f"DST fallback markers in {file_path.name} contradict their CET/CEST labels: {examples}"
        )
    wall_times = wall_times.str.replace(
        r"^(\d{2})[AB]:(\d{2})$",
        r"\1:\2",
        regex=True,
    )
    timestamp_text = (
        df["Datum"].astype("string").str.strip()
        + " "
        + wall_times
        + " "
        + timezone_offsets.astype("string")
    )

    parsed = pd.to_datetime(
        timestamp_text,
        format="%d.%m.%Y %H:%M %z",
        errors="coerce",
        utc=True,
    )
    if bool(parsed.isna().any()):
        examples = timestamp_text.loc[parsed.isna()].head(5).tolist()
        raise ValueError(
            f"Invalid reBAP timestamps remain in {file_path.name}: {examples}"
        )
    return parsed


def _read_rebap_csv(file_path: Path, source_root: Path) -> pd.DataFrame:
    df = pd.read_csv(file_path, sep=";", encoding="utf-8-sig", dtype="string")
    _validate_required_columns(df, file_path)

    return pd.DataFrame(
        {
            "timestamp": _build_timestamp_series(df, file_path),
            "rebap_preis": _parse_decimal_series(df["reBAP (EUR/MWh)"]),
            "nrv_saldo_mw": _parse_decimal_series(df["NRV-Saldo (in MW)"]),
            "source_file": str(file_path.relative_to(source_root)),
            "source_mtime": pd.to_datetime(file_path.stat().st_mtime, unit="s"),
        }
    )


def _load_combined_rebap(source_dir: Path) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for csv_file in _get_csv_files(source_dir):
        frame = _read_rebap_csv(csv_file, source_dir)
        if not frame.empty:
            frames.append(frame)

    if not frames:
        raise ValueError(f"All CSV files in {source_dir} are empty.")

    combined = pd.concat(frames, ignore_index=True, sort=False)
    combined = combined.sort_values("source_mtime")

    dedupe_keys = ["timestamp"]
    combined = combined.drop_duplicates(subset=dedupe_keys, keep="last").reset_index(
        drop=True
    )

    combined = combined.drop(columns=["source_mtime", "source_file"])
    combined = combined.dropna(subset=["timestamp", "rebap_preis"])
    combined = combined.sort_values("timestamp").reset_index(drop=True)

    return combined[TARGET_COLUMNS]


def _get_target_engine() -> Engine:
    return get_postgres_engine()


def _refresh_target_table(engine: Engine, df: pd.DataFrame, table_name: str) -> None:
    inspector = inspect(engine)
    table_exists = inspector_has_table(inspector, table_name)

    if table_exists:
        existing_columns = [
            column["name"] for column in inspector_get_columns(inspector, table_name)
        ]
        missing_columns = set(TARGET_COLUMNS).difference(existing_columns)
        if missing_columns:
            missing_str = ", ".join(sorted(missing_columns))
            raise ValueError(
                f"Existing {table_name} is missing required columns: {missing_str}"
            )

    replace_table_rows(engine, df, table_name)


def import_rebap() -> None:
    """Import rebap."""
    source_dir = _get_source_directory()
    df = _load_combined_rebap(source_dir)
    engine = _get_target_engine()

    _refresh_target_table(engine, df, TARGET_TABLE_NAME)

    print(f"Import finished: {len(df)} rows written to {TARGET_TABLE_NAME}.")
    print(f"Source directory: {source_dir}")


def main() -> None:
    """Run the module command-line workflow."""
    import_rebap()


if __name__ == "__main__":
    main()
