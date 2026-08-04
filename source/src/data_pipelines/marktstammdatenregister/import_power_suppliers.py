"""Import Marktstammdatenregister power suppliers."""

from __future__ import annotations


from pathlib import Path

import pandas as pd
from sqlalchemy.engine import Engine

from environment.configloader import get_postgres_engine
from database.table_refresh import (
    replace_table_rows as _refresh_table_data,
)

TARGET_TABLE_NAME = "geo.mastr_units"
UNIT_ID_COLUMN = "MaStR-Nr. der Einheit"
LATITUDE_COLUMN = "Koordinate: Breitengrad (WGS84)"
LONGITUDE_COLUMN = "Koordinate: Längengrad (WGS84)"

SOURCE_COLUMNS = (
    UNIT_ID_COLUMN,
    "Anzeige-Name der Einheit",
    "Betriebs-Status",
    "Energieträger",
    "Bruttoleistung der Einheit",
    "Nettonennleistung der Einheit",
    "Inbetriebnahmedatum der Einheit",
    "Inbetriebnahmedatum der Einheit am aktuellen Standort",
    "Registrierungsdatum der Einheit",
    "Bundesland",
    "Postleitzahl",
    "Ort",
    "Straße",
    "Hausnummer",
    "Gemarkung",
    "Flurstück",
    "Gemeindeschlüssel",
    "Gemeinde",
    "Landkreis",
    LATITUDE_COLUMN,
    LONGITUDE_COLUMN,
    "Überwiegende Nutzungsart der Fläche vor Errichtung",
    "Bereich der überwiegenden Nutzungsart der Fläche vor Errichtung",
    "Größe der in Anspruch genommenen Fläche in Hektar",
    "Zusätzliche Merkmale der Fläche und der aktuellen Flächennutzung",
    "Technologie der Stromerzeugung",
    "Volleinspeisung oder Teileinspeisung",
    "Art der Solaranlage",
    "Anzahl der Solar-Module",
    "Hauptausrichtung der Solar-Module",
    "Hauptneigungswinkel der Solar-Module",
    "Nutzungsbereich des Gebäudes mit Solaranlage",
    "Name des Solarparks",
    "Lichte Höhe in Meter",
    "Name des Windparks",
    "Wind an Land oder auf See",
    "Nabenhöhe der Windenergieanlage",
    "Rotordurchmesser der Windenergieanlage",
    "Hersteller der Windenergieanlage",
    "Typenbezeichnung",
    "Hauptbrennstoff der Einheit",
    "MaStR-Nr. der Speichereinheit",
    "Speichertechnologie",
    "Nutzbare Speicherkapazität in kWh",
    "Letzte Aktualisierung",
    "Datum der endgültigen Stilllegung",
    "Datum der geplanten Inbetriebnahme",
    "Name des Anlagenbetreibers (nur Org.)",
    "\tMaStR-Nr. des Anlagenbetreibers",
    "MaStR-Nr. der Genehmigung",
    "Name des Anschluss-Netzbetreibers",
    "MaStR-Nr. des Anschluss-Netzbetreibers",
    "Netzbetreiberprüfung",
    "Spannungsebene",
    "MaStR-Nr. der Lokation",
    "MaStR-Nr. der EEG-Anlage",
    "EEG-Anlagenschlüssel",
    "Inbetriebnahmedatum der EEG-Anlage",
    "Installierte Leistung der EEG-Anlage",
    "Zuschlagnummer (EEG/KWK-Ausschreibung)",
    "MaStR-Nr. der KWK-Anlage",
    "Inbetriebnahmedatum der KWK-Anlage",
    "Elektrische KWK-Leistung",
    "Thermische Nutzleistung in kW",
)

COLUMN_RENAMES = {
    "Bereich der überwiegenden Nutzungsart der Fläche vor Errichtung": (
        "Bereich der überwiegenden Nutzungsart der Fläche vor Errichtu"
    ),
    "Zusätzliche Merkmale der Fläche und der aktuellen Flächennutzung": (
        "Zusätzliche Merkmale der Fläche und der aktuellen Flächennut"
    ),
}
TARGET_COLUMNS = tuple(COLUMN_RENAMES.get(column, column) for column in SOURCE_COLUMNS)


def _get_project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _find_source_directory() -> Path:
    project_root = _get_project_root()
    candidates = [
        project_root / "data" / "marktstammdatenregister",
    ]

    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate

    raise FileNotFoundError(
        "No source directory for Marktstammdatenregister found. Expected one of: "
        + ", ".join(str(path) for path in candidates)
    )


def _get_target_engine() -> Engine:
    return get_postgres_engine()


def _read_tabular_file(file_path: Path) -> pd.DataFrame:
    suffix = file_path.suffix.lower()

    if suffix == ".csv":
        parsed_frames: list[pd.DataFrame] = []
        for separator in (";", ",", "\t"):
            try:
                dataframe = pd.read_csv(
                    file_path,
                    sep=separator,
                    encoding="utf-8-sig",
                    dtype="string",
                )
            except (UnicodeDecodeError, pd.errors.ParserError):
                continue
            if tuple(dataframe.columns) == SOURCE_COLUMNS:
                return dataframe
            parsed_frames.append(dataframe)

        if parsed_frames:
            dataframe = max(parsed_frames, key=lambda frame: len(frame.columns))
            _validate_source_columns(dataframe, file_path.name)
        raise ValueError(
            f"Could not read the documented MaStR source schema from {file_path.name}."
        )

    if suffix in {".xlsx", ".xls"}:
        dataframe = pd.read_excel(file_path, dtype="string")
        _validate_source_columns(dataframe, file_path.name)
        return dataframe

    raise ValueError(f"Unsupported file format: {file_path.name}")


def _validate_source_columns(dataframe: pd.DataFrame, source_label: str) -> None:
    actual_columns = tuple(str(column) for column in dataframe.columns)
    if actual_columns == SOURCE_COLUMNS:
        return

    missing_columns = [
        column for column in SOURCE_COLUMNS if column not in actual_columns
    ]
    unexpected_columns = [
        column for column in actual_columns if column not in SOURCE_COLUMNS
    ]
    raise ValueError(
        f"{source_label} does not match the documented 64-column MaStR source "
        f"contract. Missing columns: {missing_columns}; unexpected columns: "
        f"{unexpected_columns}; column order must also match exactly."
    )


def _normalize_coordinate_column(
    series: pd.Series,
    *,
    column_name: str,
    source_label: str,
) -> pd.Series:
    text_values = series.astype("string").str.strip()
    nonblank_mask = text_values.notna() & text_values.ne("")
    normalized_values = text_values.str.strip("'").str.replace(
        ",",
        ".",
        regex=False,
    )
    numeric_values = pd.to_numeric(normalized_values, errors="coerce")
    invalid_mask = nonblank_mask & numeric_values.isna()
    if invalid_mask.any():
        invalid_values = (
            text_values.loc[invalid_mask].drop_duplicates().astype(str).head(5).tolist()
        )
        raise ValueError(
            f"{source_label} contains invalid nonblank values in {column_name}: "
            f"{invalid_values}."
        )
    return numeric_values


def _prepare_source_frame(
    dataframe: pd.DataFrame,
    *,
    source_label: str,
) -> pd.DataFrame:
    _validate_source_columns(dataframe, source_label)
    prepared = dataframe.copy().rename(columns=COLUMN_RENAMES)
    for coordinate_column in (LATITUDE_COLUMN, LONGITUDE_COLUMN):
        prepared[coordinate_column] = _normalize_coordinate_column(
            prepared[coordinate_column],
            column_name=coordinate_column,
            source_label=source_label,
        )
    return prepared.loc[:, TARGET_COLUMNS]


def _combine_source_frames(frames: list[pd.DataFrame]) -> pd.DataFrame:
    combined = pd.concat(frames, ignore_index=True, sort=False)
    unit_ids = combined[UNIT_ID_COLUMN].astype("string").str.strip()
    blank_mask = unit_ids.isna() | unit_ids.eq("")
    if blank_mask.any():
        invalid_rows = combined.index[blank_mask].tolist()[:5]
        raise ValueError(
            f"{UNIT_ID_COLUMN} must be nonblank. Invalid row indices: {invalid_rows}."
        )

    combined[UNIT_ID_COLUMN] = unit_ids
    duplicate_mask = unit_ids.duplicated(keep=False)
    if duplicate_mask.any():
        duplicate_ids = (
            unit_ids.loc[duplicate_mask].drop_duplicates().astype(str).head(5).tolist()
        )
        raise ValueError(
            f"{UNIT_ID_COLUMN} must be unique across the complete import. "
            f"Duplicate values: {duplicate_ids}."
        )
    return combined


def import_marktstammdatenregister() -> None:
    """Import Marktstammdatenregister source files."""
    source_dir = _find_source_directory()
    target_engine = _get_target_engine()

    files = sorted(
        file_path
        for file_path in source_dir.rglob("*")
        if file_path.is_file() and file_path.suffix.lower() in {".csv", ".xlsx", ".xls"}
    )
    if not files:
        print(f"No importable files found in {source_dir}.")
        return

    frames: list[pd.DataFrame] = []
    for file_path in files:
        df = _read_tabular_file(file_path)
        if df.empty:
            continue
        frames.append(
            _prepare_source_frame(
                df,
                source_label=str(file_path.relative_to(source_dir)),
            )
        )

    if not frames:
        print(f"All files in {source_dir} were empty.")
        return

    combined_df = _combine_source_frames(frames)
    _refresh_table_data(target_engine, combined_df, TARGET_TABLE_NAME)

    print(f"Import finished: {len(combined_df)} rows from {len(files)} file(s).")
    print(f"Target table: {TARGET_TABLE_NAME}")


def main() -> None:
    """Run the module command-line workflow."""
    import_marktstammdatenregister()


if __name__ == "__main__":
    main()
