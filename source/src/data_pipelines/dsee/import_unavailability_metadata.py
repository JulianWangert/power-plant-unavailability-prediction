"""Import unavailability metadata from the external DSEE database."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from environment.configloader import get_mysql_engine, get_postgres_engine
from database.postgres_relations import inspector_get_columns, inspector_has_table
from database.table_refresh import replace_table_rows
from data_pipelines.dsee.timestamp_contracts import normalize_utc_timestamp_columns

SOURCE_TABLE_NAME = "unavailability_metadata"
TARGET_TABLE_NAME = "entsoe.unavailability_metadata"
TABLE_PROVISIONING_HINT = (
    "Run src/data_pipelines/postgres/source_preparation/"
    "bootstrap_entsoe_source_tables.sql before the DSEE metadata import."
)
TARGET_COLUMNS = (
    "m_rid",
    "revision_number",
    "doc_type",
    "created_at",
    "doc_status",
    "ts_start",
    "ts_end",
    "business_type",
    "MapCode",
    "MapTypeCode",
    "EIC",
    "resource_eic",
    "resource_name",
    "resource_location",
    "psr_type",
    "gen_unit_eic",
    "gen_unit_name",
    "nominal_power_mw",
)
UTC_TIMESTAMP_COLUMNS = ("created_at", "ts_start", "ts_end")


def _get_mysql_engine_from_config() -> Engine:
    return get_mysql_engine()


def _get_target_engine_from_config() -> Engine:
    return get_postgres_engine()


def _normalize_revision_number(series: pd.Series) -> pd.Series:
    """Return revision numbers as nullable integers for PostgreSQL storage."""
    cleaned = series.astype("string").str.strip().str.replace(",", "", regex=False)
    numeric = pd.to_numeric(cleaned, errors="coerce")
    if numeric.isna().any():
        bad_values = series[numeric.isna()].dropna().astype(str).unique().tolist()
        raise ValueError(f"Invalid revision_number values: {bad_values[:10]}")
    return numeric.astype("Int64")


def _validate_exact_columns(
    dataframe: pd.DataFrame,
    *,
    source_label: str,
) -> None:
    actual_columns = tuple(str(column) for column in dataframe.columns)
    if actual_columns == TARGET_COLUMNS:
        return

    missing_columns = [
        column for column in TARGET_COLUMNS if column not in actual_columns
    ]
    unexpected_columns = [
        column for column in actual_columns if column not in TARGET_COLUMNS
    ]
    raise ValueError(
        f"{source_label} does not match the exact ordered 18-column "
        f"unavailability-metadata contract. Missing columns: {missing_columns}; "
        f"unexpected columns: {unexpected_columns}; column order must also "
        "match exactly."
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
            f"18-column unavailability-metadata contract. Found columns: "
            f"{actual_columns}. {TABLE_PROVISIONING_HINT}"
        )


def _refresh_table_data(
    engine: Engine,
    dataframe: pd.DataFrame,
    table_name: str,
) -> None:
    _validate_exact_columns(
        dataframe,
        source_label="unavailability-metadata import frame",
    )
    _validate_exact_target_columns(engine, table_name)
    replace_table_rows(engine, dataframe, table_name)


def copy_unavailability_metadata() -> None:
    """Handle copy unavailability metadata."""
    mysql_engine = _get_mysql_engine_from_config()
    target_engine = _get_target_engine_from_config()

    query = text(
        """
        SELECT
            m_rid,
            revision_number,
            doc_type,
            created_at,
            doc_status,
            ts_start,
            ts_end,
            business_type,
            MapCode,
            MapTypeCode,
            EIC,
            resource_eic,
            resource_name,
            resource_location,
            psr_type,
            gen_unit_eic,
            gen_unit_name,
            nominal_power_mw
        FROM unavailability_metadata
        WHERE doc_status = :doc_status
          AND LEFT(resource_eic, 3) = :country_code
        """
    )

    metadata_df = pd.read_sql_query(
        query,
        mysql_engine,
        params={"doc_status": "Active", "country_code": "11W"},
    )
    if metadata_df.empty:
        print(f"No records loaded from {SOURCE_TABLE_NAME}.")
        return

    _validate_exact_columns(
        metadata_df,
        source_label=SOURCE_TABLE_NAME,
    )
    metadata_df = normalize_utc_timestamp_columns(
        metadata_df,
        UTC_TIMESTAMP_COLUMNS,
        source_label=SOURCE_TABLE_NAME,
    )
    metadata_df["revision_number"] = _normalize_revision_number(
        metadata_df["revision_number"]
    )
    metadata_df = metadata_df.loc[:, list(TARGET_COLUMNS)]

    _refresh_table_data(target_engine, metadata_df, TARGET_TABLE_NAME)

    print(f"Unavailability metadata copied: {len(metadata_df)} rows.")
    print(f"Target table: {TARGET_TABLE_NAME}")


def main() -> None:
    """Run the module command-line workflow."""
    copy_unavailability_metadata()


if __name__ == "__main__":
    main()
