"""Helpers for schema-qualified PostgreSQL relation names."""

from __future__ import annotations

from dataclasses import dataclass
import re
import pandas as pd
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.engine.interfaces import ReflectedColumn
from sqlalchemy.engine.reflection import Inspector
from sqlalchemy.sql.elements import TextClause


SAFE_SQL_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class PostgresRelation:
    """A validated PostgreSQL relation name."""

    name: str
    schema: str | None = None

    @property
    def sql(self) -> str:
        """Return the SQL-quoted relation name."""

        table_sql = quote_identifier(self.name)
        if self.schema is None:
            return table_sql
        return f"{quote_identifier(self.schema)}.{table_sql}"


def quote_identifier(identifier: str) -> str:
    """Return a PostgreSQL-quoted identifier after validating the raw name."""

    if not SAFE_SQL_IDENTIFIER.fullmatch(identifier):
        raise ValueError(f"Unsafe SQL identifier: {identifier!r}")
    return '"' + identifier.replace('"', '""') + '"'


def quote_existing_identifier(identifier: str) -> str:
    """Return a PostgreSQL-quoted identifier for an existing column name."""

    return '"' + str(identifier).replace('"', '""') + '"'


def parse_relation(relation_name: str, default_schema: str | None = None) -> PostgresRelation:
    """Parse and validate an optional schema-qualified relation name."""

    parts = relation_name.split(".")
    if len(parts) == 1:
        schema = default_schema
        name = parts[0]
    elif len(parts) == 2:
        schema, name = parts
    else:
        raise ValueError(f"Expected relation name or schema.relation, got: {relation_name!r}")

    if schema is not None and not SAFE_SQL_IDENTIFIER.fullmatch(schema):
        raise ValueError(f"Unsafe SQL schema: {schema!r}")
    if not SAFE_SQL_IDENTIFIER.fullmatch(name):
        raise ValueError(f"Unsafe SQL relation: {name!r}")

    return PostgresRelation(name=name, schema=schema)


def relation_sql(relation_name: str, default_schema: str | None = None) -> str:
    """Return a SQL-quoted relation name."""

    return parse_relation(relation_name, default_schema=default_schema).sql


def inspector_has_table(
    inspector: Inspector,
    relation_name: str,
    default_schema: str | None = None,
) -> bool:
    """Return whether a table-like relation exists for SQLAlchemy inspectors."""

    relation = parse_relation(relation_name, default_schema=default_schema)
    return bool(inspector.has_table(relation.name, schema=relation.schema))


def inspector_get_columns(
    inspector: Inspector,
    relation_name: str,
    default_schema: str | None = None,
) -> list[ReflectedColumn]:
    """Return table columns for a schema-qualified relation."""

    relation = parse_relation(relation_name, default_schema=default_schema)
    return list(inspector.get_columns(relation.name, schema=relation.schema))


def dataframe_to_sql(
    dataframe: pd.DataFrame,
    relation_name: str,
    con: Engine | Connection,
    **kwargs: object,
) -> None:
    """Write a DataFrame to a possibly schema-qualified PostgreSQL relation."""

    relation = parse_relation(relation_name)
    dataframe.to_sql(
        relation.name,
        con=con,
        schema=relation.schema,
        **kwargs,
    )


def dataframe_to_sql_on_conflict_do_nothing(
    dataframe: pd.DataFrame,
    relation_name: str,
    con: Engine | Connection,
    *,
    conflict_columns: list[str] | None = None,
    chunksize: int | None = None,
    create_if_missing: bool = False,
    to_sql_kwargs: dict[str, object] | None = None,
) -> int:
    """Insert dataframe rows and let PostgreSQL ignore rejected PK/unique rows."""

    _validate_chunksize(chunksize)
    if dataframe.empty:
        return 0

    relation = parse_relation(relation_name)
    inspector = inspect(con)
    table_exists = bool(inspector.has_table(relation.name, schema=relation.schema))

    if not table_exists:
        _raise_missing_conflict_table(relation_name, create_if_missing, to_sql_kwargs)

    columns = [str(column) for column in dataframe.columns]
    if not columns:
        raise ValueError("DataFrame must contain at least one column.")
    if len(set(columns)) != len(columns):
        raise ValueError("DataFrame contains duplicate column names, cannot build deterministic INSERT.")
    missing_conflict_columns = set(conflict_columns or ()).difference(columns)
    if missing_conflict_columns:
        raise ValueError(f"Missing conflict columns in DataFrame: {sorted(missing_conflict_columns)}")

    column_sql = ", ".join(quote_existing_identifier(column) for column in columns)
    value_sql = ", ".join(f":value_{index}" for index, _ in enumerate(columns))
    conflict_sql = ""
    if conflict_columns:
        conflict_target = ", ".join(quote_existing_identifier(column) for column in conflict_columns)
        conflict_sql = f" ({conflict_target})"

    statement = text(
        f"INSERT INTO {relation.sql} ({column_sql}) "
        f"VALUES ({value_sql}) "
        f"ON CONFLICT{conflict_sql} DO NOTHING"
    )

    normalized = dataframe.astype(object).where(pd.notna(dataframe), None)
    records = [
        {f"value_{index}": value for index, value in enumerate(row)}
        for row in normalized.itertuples(index=False, name=None)
    ]

    return _execute_parameter_records(con, statement, records, chunksize=chunksize)


def dataframe_to_sql_on_conflict_do_update(
    dataframe: pd.DataFrame,
    relation_name: str,
    con: Engine | Connection,
    *,
    conflict_columns: list[str],
    update_columns: list[str],
    chunksize: int | None = None,
    create_if_missing: bool = False,
    to_sql_kwargs: dict[str, object] | None = None,
) -> int:
    """Insert dataframe rows and update selected columns on PK/unique conflicts."""

    _validate_chunksize(chunksize)
    if dataframe.empty:
        return 0

    if not conflict_columns:
        raise ValueError("conflict_columns must not be empty for ON CONFLICT DO UPDATE.")
    if not update_columns:
        raise ValueError("update_columns must not be empty for ON CONFLICT DO UPDATE.")

    relation = parse_relation(relation_name)
    inspector = inspect(con)
    table_exists = bool(inspector.has_table(relation.name, schema=relation.schema))

    if not table_exists:
        _raise_missing_conflict_table(relation_name, create_if_missing, to_sql_kwargs)

    columns = [str(column) for column in dataframe.columns]
    if not columns:
        raise ValueError("DataFrame must contain at least one column.")
    missing_conflict_columns = set(conflict_columns).difference(columns)
    missing_update_columns = set(update_columns).difference(columns)
    if missing_conflict_columns:
        raise ValueError(f"Missing conflict columns in DataFrame: {sorted(missing_conflict_columns)}")
    if missing_update_columns:
        raise ValueError(f"Missing update columns in DataFrame: {sorted(missing_update_columns)}")
    if len(set(columns)) != len(columns):
        raise ValueError("DataFrame contains duplicate column names, cannot build deterministic INSERT.")

    column_sql = ", ".join(quote_existing_identifier(column) for column in columns)
    value_sql = ", ".join(f":value_{index}" for index, _ in enumerate(columns))
    conflict_target = ", ".join(quote_existing_identifier(column) for column in conflict_columns)
    update_sql = ", ".join(
        f"{quote_existing_identifier(column)} = EXCLUDED.{quote_existing_identifier(column)}"
        for column in update_columns
    )

    statement = text(
        f"INSERT INTO {relation.sql} ({column_sql}) "
        f"VALUES ({value_sql}) "
        f"ON CONFLICT ({conflict_target}) DO UPDATE SET {update_sql}"
    )

    normalized = dataframe.astype(object).where(pd.notna(dataframe), None)
    records = [
        {f"value_{index}": value for index, value in enumerate(row)}
        for row in normalized.itertuples(index=False, name=None)
    ]

    return _execute_parameter_records(con, statement, records, chunksize=chunksize)


def _validate_chunksize(chunksize: int | None) -> None:
    if chunksize is not None and chunksize <= 0:
        raise ValueError("chunksize must be greater than 0 when provided.")


def _raise_missing_conflict_table(
    relation_name: str,
    create_if_missing: bool,
    to_sql_kwargs: dict[str, object] | None,
) -> None:
    if create_if_missing or to_sql_kwargs is not None:
        raise ValueError(
            f"Target table does not exist: {relation_name}. Conflict-aware helpers cannot safely create "
            "a table because pandas.to_sql does not define the required primary-key or unique constraints. "
            "Provision the documented table schema first."
        )
    raise ValueError(f"Target table does not exist: {relation_name}")


def _execute_parameter_records(
    con: Engine | Connection,
    statement: TextClause,
    records: list[dict[str, object]],
    *,
    chunksize: int | None,
) -> int:
    chunk_size = chunksize or len(records)

    def execute(connection: Connection) -> int:
        affected = 0
        for start in range(0, len(records), chunk_size):
            result = connection.execute(statement, records[start : start + chunk_size])
            if result.rowcount and result.rowcount > 0:
                affected += result.rowcount
        return affected

    if isinstance(con, Engine):
        with con.begin() as connection:
            return execute(connection)
    if isinstance(con, Connection):
        return execute(con)
    raise TypeError(f"con must be a SQLAlchemy Engine or Connection, got {type(con).__name__}.")
