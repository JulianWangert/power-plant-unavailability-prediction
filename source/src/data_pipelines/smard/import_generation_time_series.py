"""Import SMARD generation time series."""

import gc
import io
import logging
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import DateTime, Double, Text, inspect, text
from sqlalchemy.engine import Engine

from database.postgres_relations import (
    inspector_get_columns,
    inspector_has_table,
    parse_relation,
    relation_sql,
)
from environment.configloader import get_postgres_engine

LOGGER = logging.getLogger(__name__)


# Known SMARD filename mojibake patterns.
REPLACEMENTS = {
    "Kraftwerk_J_nschwalde": "Kraftwerk_Jänschwalde",
    "Kraftwerk_L_nen": "Kraftwerk_Lünen",
    "Kraftwerk_Mittelsb_ren": "Kraftwerk_Mittelsbüren",
    "Kraftwerk_Niederau_em": "Kraftwerk_Niederaußem",
    "Kraftwerk_R_merbr_cke": "Kraftwerk_Römerbrücke",
    "Gemeinschaftskraftwerk_St_cken": "Gemeinschaftskraftwerk_Stöcken",
    "GuD_M_nchen_S_d_1": "GuD_München_S_d_1",
    "GuD_M_nchen_S_d_2": "GuD_München_S_d_2",
    "Heizkraftwerk_Stuttgart-M_nster": "Heizkraftwerk_Stuttgart-Münster",
    "Heizkraftwerk_M_nchen_Nord": "Heizkraftwerk_München_Nord",
    "Heizkraftwerk_K_ln-Niehl": "Heizkraftwerk_Köln-Niehl",
}
SMARD_TIMEZONE = "Europe/Berlin"
SMARD_TARGET_BOOTSTRAP_SQL = (
    "src/data_pipelines/postgres/source_preparation/"
    "bootstrap_smard_power_plant_generation.sql"
)


def _apply_prefix_replacements(prefix: str) -> str:
    for k, v in REPLACEMENTS.items():
        if k in prefix:
            prefix = prefix.replace(k, v)
    return prefix


def _detect_sep(sample: bytes) -> str:
    text = sample.decode("utf-8", errors="ignore")
    for sep in [",", ";", "\t"]:
        if sep in text.splitlines()[0]:
            return sep
    return ","


def _extract_prefix_from_filename(name: str) -> str:
    m = re.search(r"\d{8,14}", name)
    if not m:
        return _apply_prefix_replacements(name)
    prefix = name[: m.start()]
    return _apply_prefix_replacements(prefix.rstrip("._-"))


def _clean_column(col: str) -> str | None:
    s = col.strip()
    if s.lower() == "datum von":
        return "Datum von"
    if "generation" not in s.lower():
        return None
    s = re.sub(r"(?i)^generation(?:_?de)?\s*", "", s).strip()
    s = re.sub(r"\s*\[MW\].*", "", s).strip()
    return s


def _read_csv_from_bytes(data: bytes) -> pd.DataFrame:
    parse_errors: list[Exception] = []
    for enc in ("utf-8", "latin-1"):
        try:
            sample = data[:2048]
            sep = _detect_sep(sample)
            return pd.read_csv(
                io.BytesIO(data), sep=sep, encoding=enc, engine="python"
            )
        except (UnicodeDecodeError, pd.errors.ParserError) as exc:
            parse_errors.append(exc)
            LOGGER.debug("Could not parse SMARD CSV as %s: %s", enc, exc)
    raise ValueError(
        "Could not parse SMARD CSV with the supported encodings: utf-8, latin-1."
    ) from parse_errors[-1]


def _parse_smard_timestamps(values: pd.Series) -> pd.Series:
    """Parse SMARD wall-clock timestamps and preserve both DST-fold hours."""

    parsed = pd.to_datetime(values, errors="coerce", dayfirst=True)
    if parsed.isna().any():
        invalid = values[parsed.isna()].astype(str).unique().tolist()
        raise ValueError(f"Invalid SMARD timestamps: {invalid[:5]}")

    naive_index = pd.DatetimeIndex(parsed)
    ambiguity_probe = naive_index.tz_localize(
        SMARD_TIMEZONE,
        ambiguous="NaT",
        nonexistent="raise",
    )
    ambiguous_mask = ambiguity_probe.isna()
    if ambiguous_mask.any():
        ambiguous_values = pd.Series(naive_index[ambiguous_mask])
        occurrence_counts = ambiguous_values.value_counts()
        invalid_counts = occurrence_counts[occurrence_counts != 2]
        if not invalid_counts.empty:
            sample = {
                str(key): int(value) for key, value in invalid_counts.head().items()
            }
            raise ValueError(
                "SMARD DST fallback timestamps must occur exactly twice; "
                f"ambiguous source rows: {sample}"
            )

    occurrence_number = (
        pd.Series(naive_index).groupby(pd.Series(naive_index)).cumcount()
    )
    ambiguous_flags = (~ambiguous_mask) | (occurrence_number.to_numpy() == 0)
    localized = naive_index.tz_localize(
        SMARD_TIMEZONE,
        ambiguous=ambiguous_flags,
        nonexistent="raise",
    )
    return pd.Series(localized.tz_convert("UTC"), index=values.index, name=values.name)


def _normalize_powerplant_frame(raw_df: pd.DataFrame, prefix: str) -> pd.DataFrame:
    if not raw_df.empty:
        first_value = str(raw_df.iloc[0, 0]).strip().lower()
        if first_value == "keine daten für gegebene anfrage":
            return pd.DataFrame()

    new_columns = {}
    keep_cols = []
    for col in raw_df.columns:
        cleaned = _clean_column(col)
        if cleaned is None:
            continue
        if cleaned == "Datum von":
            new_columns[col] = "Datum von"
            keep_cols.append(col)
        else:
            # Use a delimiter that does not occur in SMARD labels.
            new_name = f"{prefix}|||{cleaned}"
            new_columns[col] = new_name
            keep_cols.append(col)

    if not keep_cols or "Datum von" not in new_columns.values():
        return pd.DataFrame()

    df = raw_df[keep_cols].rename(columns=new_columns)
    df["Datum von"] = _parse_smard_timestamps(df["Datum von"])
    df = df.loc[:, ~df.columns.duplicated()]

    for column in df.columns:
        if column != "Datum von":
            if not pd.api.types.is_numeric_dtype(df[column]):
                df[column] = (
                    df[column].astype("string").str.replace(",", ".", regex=False)
                )
            df[column] = pd.to_numeric(df[column], errors="coerce")

    all_null_columns = [
        column
        for column in df.columns
        if column != "Datum von" and df[column].isna().all()
    ]
    if all_null_columns:
        print(
            f"   WARNING: {prefix} has {len(all_null_columns)} all-NULL columns after normalization"
        )
        print(f"     Sample raw row 0: {raw_df.iloc[0, :5].tolist()}")

    return df


def _reshape_generation_frame(normalized_frame: pd.DataFrame) -> pd.DataFrame:
    """Reshape one normalized SMARD CSV without retaining other archives in memory."""

    frame = normalized_frame.rename(columns={"Datum von": "Timestamp"})
    long_frame = frame.melt(
        id_vars=["Timestamp"],
        var_name="unit_label",
        value_name="generation_mw",
    )
    split_data = long_frame["unit_label"].str.partition("|||")
    long_frame["Kraftwerk"] = split_data[0]
    long_frame["Block"] = split_data[2].str.strip()
    long_frame = long_frame.drop(columns=["unit_label"])
    long_frame = long_frame.dropna(subset=["generation_mw"])
    if not long_frame.empty and not np.isfinite(long_frame["generation_mw"]).all():
        raise ValueError("SMARD generation contains non-finite MW values.")
    long_frame = long_frame.sort_values("Timestamp").drop_duplicates(
        subset=["Timestamp", "Kraftwerk", "Block"],
        keep="first",
    )
    long_frame = long_frame.rename(columns={"generation_mw": "Leistung_MW"})
    long_frame = long_frame[["Timestamp", "Kraftwerk", "Block", "Leistung_MW"]]
    if not long_frame.empty:
        long_frame["Kraftwerk"] = long_frame["Kraftwerk"].astype(str)
        long_frame["Block"] = long_frame["Block"].astype("string")
    return long_frame


def _copy_generation_frame(
    engine: Engine,
    frame: pd.DataFrame,
    table_name: str,
) -> int:
    """COPY one frame through a temporary table and ignore existing target keys."""

    if frame.empty:
        return 0

    target_sql = relation_sql(table_name)
    stage_sql = '"smard_generation_import_stage"'
    columns_sql = '"Timestamp", "Kraftwerk", "Block", "Leistung_MW"'
    csv_buffer = io.StringIO()
    frame.to_csv(csv_buffer, index=False, header=False, na_rep=r"\N")
    csv_buffer.seek(0)

    raw_connection = engine.raw_connection()
    try:
        with raw_connection.cursor() as cursor:
            cursor.execute(
                f"CREATE TEMP TABLE {stage_sql} "
                f"(LIKE {target_sql} INCLUDING DEFAULTS) ON COMMIT DROP"
            )
            cursor.copy_expert(
                f"COPY {stage_sql} ({columns_sql}) FROM STDIN "
                "WITH (FORMAT CSV, NULL '\\N')",
                csv_buffer,
            )
            cursor.execute(
                f"INSERT INTO {target_sql} ({columns_sql}) "
                f"SELECT {columns_sql} FROM {stage_sql} "
                "ON CONFLICT DO NOTHING"
            )
            written_rows = max(int(cursor.rowcount), 0)
        raw_connection.commit()
        return written_rows
    except Exception:
        raw_connection.rollback()
        raise
    finally:
        raw_connection.close()


def _generation_target_contract_error(
    table_name: str,
    detail: str,
) -> ValueError:
    return ValueError(
        f"Target relation {table_name} is not import-ready: {detail} "
        f"Create a missing target or rebuild an incompatible target from "
        f"{SMARD_TARGET_BOOTSTRAP_SQL}; existing relations are not migrated."
    )


def _validate_generation_target_contract(
    engine: Engine,
    table_name: str,
) -> None:
    """Require the exact current SMARD generation target contract."""

    inspector = inspect(engine)
    if not inspector_has_table(inspector, table_name):
        raise _generation_target_contract_error(
            table_name,
            "relation is missing.",
        )

    columns = inspector_get_columns(inspector, table_name)
    actual_names = tuple(str(column.get("name")) for column in columns)
    expected_names = ("Timestamp", "Kraftwerk", "Block", "Leistung_MW")
    if actual_names != expected_names:
        raise _generation_target_contract_error(
            table_name,
            f"expected exact columns {expected_names}, found {actual_names}.",
        )

    timestamp_column, plant_column, block_column, value_column = columns
    timestamp_type = timestamp_column.get("type")
    column_types_are_valid = (
        isinstance(timestamp_type, DateTime)
        and bool(getattr(timestamp_type, "timezone", False))
        and getattr(timestamp_type, "precision", None) is None
        and isinstance(plant_column.get("type"), Text)
        and getattr(plant_column.get("type"), "length", None) is None
        and isinstance(block_column.get("type"), Text)
        and getattr(block_column.get("type"), "length", None) is None
        and isinstance(value_column.get("type"), Double)
        and getattr(value_column.get("type"), "precision", None) is None
    )
    actual_nullability = tuple(
        bool(column.get("nullable")) for column in columns
    )
    if not column_types_are_valid or actual_nullability != (
        False,
        False,
        False,
        True,
    ):
        raise _generation_target_contract_error(
            table_name,
            "expected TIMESTAMPTZ, TEXT, TEXT, DOUBLE PRECISION with only "
            "Leistung_MW nullable.",
        )

    relation = parse_relation(table_name)
    primary_key = inspector.get_pk_constraint(
        relation.name,
        schema=relation.schema,
    )
    primary_key_columns = tuple(primary_key.get("constrained_columns") or ())
    expected_primary_key = ("Timestamp", "Kraftwerk", "Block")
    if primary_key_columns != expected_primary_key:
        raise _generation_target_contract_error(
            table_name,
            f"expected primary key {expected_primary_key}, found "
            f"{primary_key_columns}.",
        )


def process_smard_zips(
    data_dir: Path, table_name: str = "smard.power_plant_generation"
) -> None:
    """Process SMARD ZIP archives with bounded per-CSV memory usage."""
    data_dir = Path(data_dir)
    engine = get_postgres_engine()
    _validate_generation_target_contract(engine, table_name)

    zip_paths = sorted(data_dir.rglob("*.zip"))
    if not zip_paths:
        raise RuntimeError(f"No SMARD ZIP files found in {data_dir}.")

    usable_csv_count = 0
    source_row_count = 0
    written_row_count = 0

    for zpath in zip_paths:
        print("Processing", zpath, flush=True)
        with zipfile.ZipFile(zpath, "r") as zf:
            for member in zf.namelist():
                if not member.lower().endswith(".csv"):
                    continue
                print(" - reading", member, flush=True)
                raw = zf.read(member)
                raw_df = _read_csv_from_bytes(raw)

                stem = Path(member).stem
                prefix = _extract_prefix_from_filename(stem)

                df = _normalize_powerplant_frame(raw_df, prefix)
                if df.empty:
                    print(
                        "   no usable columns (missing Datum von / generation cols) -> skipping",
                        flush=True,
                    )
                    continue

                usable_csv_count += 1
                long_df = _reshape_generation_frame(df)
                if long_df.empty:
                    print("   no non-null generation rows -> skipping", flush=True)
                    continue

                current_source_rows = len(long_df)
                print(
                    f"   writing {current_source_rows:,} rows to {table_name}...",
                    flush=True,
                )
                current_written_rows = _copy_generation_frame(
                    engine,
                    long_df,
                    table_name,
                )
                source_row_count += current_source_rows
                written_row_count += current_written_rows
                print(
                    f"   wrote {current_written_rows:,}; "
                    f"{current_source_rows - current_written_rows:,} duplicates skipped",
                    flush=True,
                )
                del raw, raw_df, df, long_df
                gc.collect()

    if usable_csv_count == 0:
        raise RuntimeError(f"No usable SMARD CSV data found in {data_dir}.")
    if source_row_count == 0:
        raise RuntimeError(
            "No non-null SMARD generation rows remain after reshaping the source data."
        )

    with engine.begin() as connection:
        if (
            connection.execute(
                text("SELECT to_regclass('smard.power_plant_blocks')")
            ).scalar_one_or_none()
            is not None
        ):
            print("Refreshing smard.power_plant_blocks...", flush=True)
            connection.exec_driver_sql(
                "REFRESH MATERIALIZED VIEW smard.power_plant_blocks"
            )

    print(
        f"Appended {written_row_count:,} rows to table {table_name} "
        f"({source_row_count - written_row_count:,} duplicate rows skipped)",
        flush=True,
    )


def main() -> None:
    """Import generation time series from the repository's SMARD data directory."""

    base = Path(__file__).resolve().parents[3] / "data" / "smard"
    process_smard_zips(base)


if __name__ == "__main__":
    main()
