"""Transactional helpers for refreshing existing PostgreSQL tables."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from database.postgres_relations import (
    dataframe_to_sql_on_conflict_do_nothing,
    inspector_has_table,
    relation_sql,
)


def clear_table_rows(connection: Connection, table_name: str) -> None:
    """Clear a table using TRUNCATE with a savepoint-protected DELETE fallback.

    PostgreSQL marks a transaction as failed after an unsuccessful statement.
    The nested transaction rolls the failed ``TRUNCATE`` back to a savepoint so
    the fallback ``DELETE`` can execute in the still-valid outer transaction.
    """

    try:
        with connection.begin_nested():
            connection.execute(text(f"TRUNCATE TABLE {relation_sql(table_name)}"))
    except SQLAlchemyError:
        connection.execute(text(f"DELETE FROM {relation_sql(table_name)}"))


def replace_table_rows(
    engine: Engine,
    dataframe: pd.DataFrame,
    table_name: str,
    *,
    conflict_columns: list[str] | None = None,
) -> int:
    """Replace all rows of an existing table in one transaction."""

    if not inspector_has_table(inspect(engine), table_name):
        raise ValueError(
            f"Target table does not exist: {table_name}. "
            "Provision the documented current schema before replacing rows."
        )
    with engine.begin() as connection:
        clear_table_rows(connection, table_name)
        return dataframe_to_sql_on_conflict_do_nothing(
            dataframe,
            table_name,
            connection,
            conflict_columns=conflict_columns,
        )
