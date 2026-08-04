"""Import unavailability periods from the external DSEE database."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from environment.configloader import get_mysql_engine, get_postgres_engine
from database.postgres_relations import inspector_get_columns, inspector_has_table
from database.table_refresh import replace_table_rows
from data_pipelines.dsee.timestamp_contracts import normalize_utc_timestamp_columns

SOURCE_TABLE_NAME = "unavailability_periods"
TARGET_METADATA_TABLE_NAME = "entsoe.unavailability_metadata"
TARGET_TABLE_NAME = "entsoe.unavailability_periods"
TABLE_PROVISIONING_HINT = (
    "Run src/data_pipelines/postgres/source_preparation/"
    "bootstrap_entsoe_source_tables.sql before the DSEE period import."
)
METADATA_KEY_COLUMNS = ("m_rid", "revision_number")
TARGET_COLUMNS = (
    *METADATA_KEY_COLUMNS,
    "period_start",
    "period_end",
    "available_mw",
)
UTC_TIMESTAMP_COLUMNS = ("period_start", "period_end")


def _get_mysql_engine_from_config() -> Engine:
    return get_mysql_engine()


def _get_target_engine_from_config() -> Engine:
    return get_postgres_engine()


def _normalize_revision_number(series: pd.Series) -> pd.Series:
    """Return revision numbers as nullable integers for metadata/period joins."""
    cleaned = series.astype("string").str.strip().str.replace(",", "", regex=False)
    numeric = pd.to_numeric(cleaned, errors="coerce")
    return numeric.astype("Int64")


def _validate_exact_columns(
    dataframe: pd.DataFrame,
    expected_columns: tuple[str, ...],
    *,
    source_label: str,
) -> None:
    actual_columns = tuple(str(column) for column in dataframe.columns)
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


def _validate_exact_target_columns(engine: Engine, table_name: str) -> None:
    inspector = inspect(engine)
    if not inspector_has_table(inspector, table_name):
        raise ValueError(
            f"Target table does not exist: {table_name}. {TABLE_PROVISIONING_HINT}"
        )

    actual_columns = tuple(
        str(column["name"]) for column in inspector_get_columns(inspector, table_name)
    )
    if actual_columns != TARGET_COLUMNS:
        raise ValueError(
            f"Target table {table_name} does not match the exact ordered "
            f"five-column unavailability-period contract. Found columns: "
            f"{actual_columns}. {TABLE_PROVISIONING_HINT}"
        )


def _refresh_table_data(
    engine: Engine,
    dataframe: pd.DataFrame,
    table_name: str,
) -> None:
    _validate_exact_columns(
        dataframe,
        TARGET_COLUMNS,
        source_label="unavailability-period import frame",
    )
    _validate_exact_target_columns(engine, table_name)
    replace_table_rows(engine, dataframe, table_name)


def copy_unavailability_periods() -> None:
    """Handle copy unavailability periods."""
    mysql_engine = _get_mysql_engine_from_config()
    target_engine = _get_target_engine_from_config()

    metadata_keys = pd.read_sql_query(
        f"SELECT DISTINCT m_rid, revision_number FROM {TARGET_METADATA_TABLE_NAME}",
        target_engine,
    )
    if metadata_keys.empty:
        print(f"No metadata keys found in target table {TARGET_METADATA_TABLE_NAME}.")
        print(f"Import {TARGET_METADATA_TABLE_NAME} first.")
        return

    _validate_exact_columns(
        metadata_keys,
        METADATA_KEY_COLUMNS,
        source_label=TARGET_METADATA_TABLE_NAME,
    )
    metadata_keys["m_rid"] = metadata_keys["m_rid"].astype("string").str.strip()
    metadata_keys["revision_number"] = _normalize_revision_number(
        metadata_keys["revision_number"]
    )
    metadata_keys = (
        metadata_keys.dropna(subset=["m_rid", "revision_number"])
        .drop_duplicates(subset=["m_rid", "revision_number"])
        .reset_index(drop=True)
    )
    if metadata_keys.empty:
        print("No valid (m_rid, revision_number) values found for the period import.")
        return

    periods_df = pd.read_sql_query(
        (
            "SELECT m_rid, revision_number, period_start, period_end, "
            f"available_mw FROM {SOURCE_TABLE_NAME}"
        ),
        mysql_engine,
    )
    if periods_df.empty:
        print(f"No records loaded from {SOURCE_TABLE_NAME}.")
        return
    total_period_rows = len(periods_df)

    _validate_exact_columns(
        periods_df,
        TARGET_COLUMNS,
        source_label=SOURCE_TABLE_NAME,
    )
    periods_df["m_rid"] = periods_df["m_rid"].astype("string").str.strip()
    periods_df["revision_number"] = _normalize_revision_number(
        periods_df["revision_number"]
    )
    periods_df = periods_df.dropna(subset=["m_rid", "revision_number"])
    filtered_df = periods_df.merge(
        metadata_keys,
        on=["m_rid", "revision_number"],
        how="inner",
    )
    if filtered_df.empty:
        print(f"No periods found for metadata keys from {TARGET_METADATA_TABLE_NAME}.")
        return

    selected_df = filtered_df.sort_values(
        by=["m_rid", "revision_number", "period_start"], ascending=[True, False, True]
    ).reset_index(drop=True)
    selected_df = selected_df.loc[:, list(TARGET_COLUMNS)]
    selected_df = normalize_utc_timestamp_columns(
        selected_df,
        UTC_TIMESTAMP_COLUMNS,
        source_label=SOURCE_TABLE_NAME,
    )

    _refresh_table_data(target_engine, selected_df, TARGET_TABLE_NAME)

    print(f"Periods loaded (total): {total_period_rows}")
    print(f"Periods after metadata-key filter: {len(filtered_df)}")
    print(f"Periods after metadata-key filter (all rows): {len(selected_df)}")
    print(f"Target table: {TARGET_TABLE_NAME}")


def main() -> None:
    """Run the module command-line workflow."""
    copy_unavailability_periods()


if __name__ == "__main__":
    main()
