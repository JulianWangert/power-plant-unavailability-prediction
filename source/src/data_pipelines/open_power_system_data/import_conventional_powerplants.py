"""Data pipeline workflow for import conventional powerplants."""

from __future__ import annotations


from pathlib import Path

import pandas as pd
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    Integer,
    Numeric,
    Text,
    inspect,
)
from sqlalchemy.engine import Engine
from sqlalchemy.sql.type_api import TypeEngine


from environment.configloader import get_postgres_engine
from database.postgres_relations import dataframe_to_sql, inspector_has_table
from database.table_refresh import clear_table_rows

TABLE_NAME = "geo.opsd_conventional_power_plants_de"
SOURCE_FILE = "conventional_power_plants_DE.csv"
TABLE_PROVISIONING_HINT = (
    "Run src/data_pipelines/postgres/source_preparation/"
    "bootstrap_opsd_conventional_power_plants.sql before the OPSD import."
)
SOURCE_COLUMNS = (
    "id",
    "name_bnetza",
    "block_bnetza",
    "name_uba",
    "company",
    "street",
    "postcode",
    "city",
    "state",
    "country",
    "capacity_net_bnetza",
    "capacity_gross_uba",
    "energy_source",
    "technology",
    "chp",
    "chp_capacity_uba",
    "commissioned",
    "commissioned_original",
    "retrofit",
    "shutdown",
    "status",
    "type",
    "lat",
    "lon",
    "eic_code_plant",
    "eic_code_block",
    "efficiency_data",
    "efficiency_source",
    "efficiency_estimate",
    "energy_source_level_1",
    "energy_source_level_2",
    "energy_source_level_3",
    "eeg",
    "network_node",
    "voltage",
    "network_operator",
    "merge_comment",
    "comment",
)

BOOLEAN_COLUMNS = {
    "chp",
    "eeg",
}

YEAR_COLUMNS = {
    "commissioned",
    "retrofit",
    "shutdown",
}

FLOAT_COLUMNS = {
    "capacity_net_bnetza",
    "capacity_gross_uba",
    "chp_capacity_uba",
    "lat",
    "lon",
    "efficiency_data",
    "efficiency_estimate",
}


def _get_project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _get_source_path() -> Path:
    return _get_project_root() / "data" / "open_power_system_data" / SOURCE_FILE


def _get_target_engine() -> Engine:
    return get_postgres_engine()


def _to_bool(series: pd.Series) -> pd.Series:
    mapping = {
        "yes": True,
        "no": False,
        "true": True,
        "false": False,
        "1": True,
        "0": False,
    }
    cleaned = series.astype("string").str.strip().str.lower()
    return cleaned.map(mapping).astype("boolean")


def _to_nullable_integer(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    return numeric.round().astype("Int64")


def _to_nullable_float(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").astype("Float64")


def _convert_column_types(df: pd.DataFrame) -> pd.DataFrame:
    converted = df.copy()

    for column in BOOLEAN_COLUMNS:
        if column in converted.columns:
            converted[column] = _to_bool(converted[column])

    for column in YEAR_COLUMNS:
        if column in converted.columns:
            converted[column] = _to_nullable_integer(converted[column])

    for column in FLOAT_COLUMNS:
        if column in converted.columns:
            converted[column] = _to_nullable_float(converted[column])

    # Ensure text columns use a nullable pandas string dtype.
    for column in converted.columns:
        if (
            column not in BOOLEAN_COLUMNS
            and column not in YEAR_COLUMNS
            and column not in FLOAT_COLUMNS
        ):
            converted[column] = converted[column].astype("string")

    return converted


def _build_sqlalchemy_dtype_map(df: pd.DataFrame) -> dict[str, TypeEngine]:
    dtype_map: dict[str, TypeEngine] = {}

    for column, dtype in df.dtypes.items():
        if pd.api.types.is_bool_dtype(dtype):
            dtype_map[column] = Boolean()
        elif pd.api.types.is_integer_dtype(dtype):
            dtype_map[column] = Integer()
        elif pd.api.types.is_float_dtype(dtype):
            dtype_map[column] = Float()
        elif pd.api.types.is_datetime64_any_dtype(dtype):
            dtype_map[column] = DateTime(timezone=True)
        else:
            dtype_map[column] = Text()

    # Precision-sensitive overrides.
    for column in ("lat", "lon"):
        if column in df.columns:
            dtype_map[column] = Numeric(10, 6)

    for column in ("capacity_net_bnetza", "capacity_gross_uba", "chp_capacity_uba"):
        if column in df.columns:
            dtype_map[column] = Numeric(14, 4)

    for column in ("efficiency_data", "efficiency_estimate"):
        if column in df.columns:
            dtype_map[column] = Numeric(8, 5)

    for column in YEAR_COLUMNS:
        if column in df.columns:
            dtype_map[column] = BigInteger()

    return dtype_map


def _validate_source_columns(df: pd.DataFrame, *, source_label: str) -> None:
    actual_columns = tuple(str(column) for column in df.columns)
    if actual_columns == SOURCE_COLUMNS:
        return

    missing_columns = [
        column for column in SOURCE_COLUMNS if column not in actual_columns
    ]
    unexpected_columns = [
        column for column in actual_columns if column not in SOURCE_COLUMNS
    ]
    raise ValueError(
        f"{source_label} does not match the exact ordered 38-column OPSD source "
        f"contract. Missing columns: {missing_columns}; unexpected columns: "
        f"{unexpected_columns}; column order must also match exactly."
    )


def _refresh_table_data(engine: Engine, df: pd.DataFrame, table_name: str) -> None:
    inspector = inspect(engine)
    if not inspector_has_table(inspector, table_name):
        raise ValueError(
            f"Target table does not exist: {table_name}. {TABLE_PROVISIONING_HINT}"
        )
    _validate_source_columns(df, source_label="OPSD import frame")
    dtype_map = _build_sqlalchemy_dtype_map(df)

    with engine.begin() as conn:
        clear_table_rows(conn, table_name)

        dataframe_to_sql(
            df,
            table_name,
            con=conn,
            if_exists="append",
            index=False,
            dtype=dtype_map,
        )


def load_opsd_conventional_power_plants(csv_path: Path | None = None) -> pd.DataFrame:
    """Load opsd conventional power plants."""
    if csv_path is None:
        csv_path = _get_source_path()

    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    # Read raw values as strings first, then convert selected columns deterministically.
    df = pd.read_csv(
        csv_path,
        dtype="string",
        encoding="utf-8-sig",
        keep_default_na=True,
    )

    _validate_source_columns(df, source_label=csv_path.name)
    return _convert_column_types(df)


def write_opsd_to_rawdb(df: pd.DataFrame, table_name: str = TABLE_NAME) -> None:
    """Write opsd to rawdb."""
    engine = _get_target_engine()
    _refresh_table_data(engine, df, table_name)


def import_opsd_conventional_power_plants() -> None:
    """Import opsd conventional power plants."""
    df = load_opsd_conventional_power_plants()
    write_opsd_to_rawdb(df, table_name=TABLE_NAME)

    print(f"Import finished: {len(df)} rows")
    print(f"Source: {_get_source_path()}")
    print(f"Target table: {TABLE_NAME}")


def main() -> None:
    """Run the module command-line workflow."""
    import_opsd_conventional_power_plants()


if __name__ == "__main__":
    main()
