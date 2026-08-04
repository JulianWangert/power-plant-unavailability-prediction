from __future__ import annotations

from collections.abc import Iterator

import pandas as pd
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from database.table_refresh import replace_table_rows


@pytest.fixture
def engine() -> Iterator[Engine]:
    database_engine = create_engine("sqlite:///:memory:")
    try:
        yield database_engine
    finally:
        database_engine.dispose()


def test_replace_table_rows_replaces_existing_rows(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE measurements (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        )
        connection.execute(
            text("INSERT INTO measurements (id, value) VALUES (1, 'old')")
        )

    written = replace_table_rows(
        engine,
        pd.DataFrame({"id": [2], "value": ["new"]}),
        "measurements",
        conflict_columns=["id"],
    )

    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT id, value FROM measurements ORDER BY id")
        ).all()
    assert written == 1
    assert rows == [(2, "new")]


def test_replace_table_rows_rejects_missing_table_even_for_empty_frame(
    engine: Engine,
) -> None:
    with pytest.raises(ValueError, match="Provision the documented current schema"):
        replace_table_rows(
            engine,
            pd.DataFrame(columns=["id", "value"]),
            "missing_measurements",
            conflict_columns=["id"],
        )
