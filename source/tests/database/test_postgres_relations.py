from __future__ import annotations

from collections.abc import Iterator

import pandas as pd
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


from database.postgres_relations import (
    dataframe_to_sql_on_conflict_do_nothing,
    dataframe_to_sql_on_conflict_do_update,
)


def _engine_with_unique_table() -> Engine:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(
            text('CREATE TABLE "items" ("id" INTEGER PRIMARY KEY, "value" TEXT)')
        )
    return engine


@pytest.fixture
def unique_table_engine() -> Iterator[Engine]:
    engine = _engine_with_unique_table()
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def empty_engine() -> Iterator[Engine]:
    engine = create_engine("sqlite:///:memory:")
    try:
        yield engine
    finally:
        engine.dispose()


def test_conflict_do_nothing_supports_sqlalchemy_engine(
    unique_table_engine: Engine,
) -> None:
    engine = unique_table_engine

    inserted = dataframe_to_sql_on_conflict_do_nothing(
        pd.DataFrame({"id": [1, 1, 2], "value": ["first", "duplicate", "second"]}),
        "items",
        engine,
        conflict_columns=["id"],
        chunksize=2,
    )

    rows = pd.read_sql_query(text('SELECT id, value FROM "items" ORDER BY id'), engine)
    assert inserted == 2
    assert rows.to_dict(orient="records") == [
        {"id": 1, "value": "first"},
        {"id": 2, "value": "second"},
    ]


def test_conflict_do_update_supports_sqlalchemy_connection(
    unique_table_engine: Engine,
) -> None:
    engine = unique_table_engine
    with engine.begin() as connection:
        connection.execute(text('INSERT INTO "items" (id, value) VALUES (1, "old")'))
        affected = dataframe_to_sql_on_conflict_do_update(
            pd.DataFrame({"id": [1], "value": ["new"]}),
            "items",
            connection,
            conflict_columns=["id"],
            update_columns=["value"],
        )

    rows = pd.read_sql_query(text('SELECT id, value FROM "items"'), engine)
    assert affected == 1
    assert rows.to_dict(orient="records") == [{"id": 1, "value": "new"}]


def test_conflict_helper_refuses_constraintless_implicit_table_creation(
    empty_engine: Engine,
) -> None:
    with pytest.raises(ValueError, match="cannot safely create"):
        dataframe_to_sql_on_conflict_do_nothing(
            pd.DataFrame({"id": [1]}),
            "missing_items",
            empty_engine,
            conflict_columns=["id"],
            create_if_missing=True,
        )


def test_conflict_helper_rejects_invalid_chunksize(
    unique_table_engine: Engine,
) -> None:
    with pytest.raises(ValueError, match="chunksize"):
        dataframe_to_sql_on_conflict_do_nothing(
            pd.DataFrame({"id": [1]}),
            "items",
            unique_table_engine,
            chunksize=-1,
        )
