"""Data pipeline workflow for import."""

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


TARGET_TABLE_NAME = "geo.manual_power_plant_location_matches"
SOURCE_FILE_NAME = "kraftwerksmatching_geo.xlsx"
MATCH_SHEET_NAME = "Tabelle1"
PROVENANCE_SHEET_NAME = "Prüfquellen"
RESOURCE_EIC_COLUMN = "Resource EIC"
MATCH_SOURCE_COLUMNS = (
    RESOURCE_EIC_COLUMN,
    "Kraftwerk Name",
    "Ort",
    "Breitengrad (Lat)",
    "Längengrad (Long)",
)
PROVENANCE_SOURCE_COLUMNS = (
    RESOURCE_EIC_COLUMN,
    "Kraftwerk",
    "Prüfstatus",
    "Begründung",
    "Quelle 1",
    "Quelle 2",
)
PROVENANCE_COLUMN_MAPPING = {
    "Quelle 1": "source_url_1",
    "Quelle 2": "source_url_2",
}
TARGET_COLUMNS = (
    *MATCH_SOURCE_COLUMNS,
    *PROVENANCE_COLUMN_MAPPING.values(),
)


def _get_project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _get_source_file_path() -> Path:
    source_path = _get_project_root() / "data" / "manual_matching" / SOURCE_FILE_NAME
    if not source_path.exists():
        raise FileNotFoundError(f"Source file not found: {source_path}")
    return source_path


def _get_target_engine() -> Engine:
    return get_postgres_engine()


def _require_exact_columns(
    df: pd.DataFrame,
    expected_columns: tuple[str, ...],
    *,
    source_label: str,
) -> None:
    actual_columns = tuple(str(column) for column in df.columns)
    if actual_columns == expected_columns:
        return

    missing_columns = [
        column for column in expected_columns if column not in actual_columns
    ]
    unexpected_columns = [
        column for column in actual_columns if column not in expected_columns
    ]
    raise ValueError(
        f"{source_label} does not match the exact ordered column contract. "
        f"Missing columns: {missing_columns}; unexpected columns: "
        f"{unexpected_columns}; column order must also match exactly."
    )


def _merge_source_provenance(
    match_df: pd.DataFrame,
    provenance_df: pd.DataFrame,
) -> pd.DataFrame:
    provenance_columns = [RESOURCE_EIC_COLUMN, *PROVENANCE_COLUMN_MAPPING]
    _require_exact_columns(
        match_df,
        MATCH_SOURCE_COLUMNS,
        source_label=MATCH_SHEET_NAME,
    )
    _require_exact_columns(
        provenance_df,
        PROVENANCE_SOURCE_COLUMNS,
        source_label=PROVENANCE_SHEET_NAME,
    )

    if match_df[RESOURCE_EIC_COLUMN].isna().any():
        raise ValueError(
            f"{MATCH_SHEET_NAME}.{RESOURCE_EIC_COLUMN} must not contain null values"
        )
    if match_df[RESOURCE_EIC_COLUMN].duplicated().any():
        raise ValueError(f"{MATCH_SHEET_NAME}.{RESOURCE_EIC_COLUMN} must be unique")

    provenance = provenance_df.loc[:, provenance_columns].dropna(how="all")
    if provenance[RESOURCE_EIC_COLUMN].isna().any():
        raise ValueError(
            f"{PROVENANCE_SHEET_NAME}.{RESOURCE_EIC_COLUMN} must not contain null values"
        )
    if provenance[RESOURCE_EIC_COLUMN].duplicated().any():
        raise ValueError(
            f"{PROVENANCE_SHEET_NAME}.{RESOURCE_EIC_COLUMN} must be unique"
        )

    unmatched_eics = sorted(
        set(provenance[RESOURCE_EIC_COLUMN]).difference(match_df[RESOURCE_EIC_COLUMN])
    )
    if unmatched_eics:
        raise ValueError(
            f"{PROVENANCE_SHEET_NAME} contains unknown Resource EIC values: {unmatched_eics}"
        )

    provenance = provenance.rename(columns=PROVENANCE_COLUMN_MAPPING)
    merged = match_df.merge(
        provenance,
        on=RESOURCE_EIC_COLUMN,
        how="left",
        validate="one_to_one",
    )
    return merged.loc[:, list(TARGET_COLUMNS)]


def _load_source_dataframe(source_path: Path) -> pd.DataFrame:
    suffix = source_path.suffix.lower()

    if suffix in {".xlsx", ".xls"}:
        worksheets = pd.read_excel(
            source_path,
            sheet_name=[MATCH_SHEET_NAME, PROVENANCE_SHEET_NAME],
        )
        return _merge_source_provenance(
            worksheets[MATCH_SHEET_NAME],
            worksheets[PROVENANCE_SHEET_NAME],
        )

    if suffix == ".csv":
        parsed_frames: list[pd.DataFrame] = []
        for separator in (";", ",", "\t"):
            try:
                dataframe = pd.read_csv(
                    source_path,
                    sep=separator,
                    encoding="utf-8-sig",
                )
            except (UnicodeDecodeError, pd.errors.ParserError):
                continue
            if tuple(dataframe.columns) == TARGET_COLUMNS:
                return dataframe.loc[:, list(TARGET_COLUMNS)]
            parsed_frames.append(dataframe)

        if parsed_frames:
            dataframe = max(parsed_frames, key=lambda frame: len(frame.columns))
            _require_exact_columns(
                dataframe,
                TARGET_COLUMNS,
                source_label=source_path.name,
            )
        raise ValueError(
            f"Could not read the exact manual-location contract from "
            f"{source_path.name}."
        )

    raise ValueError(f"Unsupported file format: {source_path.name}")


def _refresh_table_data(engine: Engine, df: pd.DataFrame, table_name: str) -> None:
    _require_exact_columns(
        df,
        TARGET_COLUMNS,
        source_label="manual-location import frame",
    )
    inspector = inspect(engine)
    table_exists = inspector_has_table(inspector, table_name)
    if table_exists:
        target_columns = tuple(
            str(column["name"])
            for column in inspector_get_columns(inspector, table_name)
        )
        if target_columns != TARGET_COLUMNS:
            raise RuntimeError(
                f"Target table {table_name} does not match the exact ordered "
                f"manual-location contract. Found columns: {target_columns}. "
                "Run bootstrap_manual_location_match_contract.sql before importing."
            )

    replace_table_rows(engine, df, table_name)


def import_manual_geo_matching() -> None:
    """Import manual geo matching."""
    source_path = _get_source_file_path()
    engine = _get_target_engine()

    df = _load_source_dataframe(source_path)
    if df.empty:
        raise ValueError(f"Source file is empty: {source_path}")

    _refresh_table_data(engine, df, TARGET_TABLE_NAME)

    print(f"Import finished: {len(df)} rows")
    print(f"Source: {source_path}")
    print(f"Target table: {TARGET_TABLE_NAME}")


def main() -> None:
    """Run the module command-line workflow."""
    import_manual_geo_matching()


if __name__ == "__main__":
    main()
