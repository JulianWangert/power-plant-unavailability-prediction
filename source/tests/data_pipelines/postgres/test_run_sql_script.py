from __future__ import annotations

from pathlib import Path

import pytest


from data_pipelines.postgres.tools import run_sql_script as sql_runner


class _FakeCursor:
    def __init__(self) -> None:
        self.executed: list[str] = []

    def execute(self, statement: str) -> None:
        self.executed.append(statement)


class _FakeDriverConnection:
    def __init__(self) -> None:
        self.autocommit = False
        self.notices: list[str] = []
        self.cursor_instance = _FakeCursor()

    def cursor(self) -> _FakeCursor:
        return self.cursor_instance


class _FakeRawConnection:
    def __init__(self) -> None:
        self.autocommit = False
        self.driver_connection = _FakeDriverConnection()
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _FakeEngine:
    def __init__(self) -> None:
        self.connection = _FakeRawConnection()
        self.disposed = False

    def raw_connection(self) -> _FakeRawConnection:
        return self.connection

    def dispose(self) -> None:
        self.disposed = True


def test_run_sql_script_executes_selected_blocks_in_separate_autocommit_calls(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sql_path = tmp_path / "refresh.sql"
    sql_path.write_text(
        "-- pegel_online.first\nREFRESH MATERIALIZED VIEW first;\n"
        "-- pegel_online.second\nREFRESH MATERIALIZED VIEW second;\n",
        encoding="utf-8",
    )
    engine = _FakeEngine()
    monkeypatch.setattr(sql_runner, "create_engine", lambda *_args, **_kwargs: engine)
    monkeypatch.setattr(
        sql_runner,
        "get_postgres_url",
        lambda **_kwargs: "postgresql://test",
    )

    sql_runner.run_sql_script(
        sql_path,
        section="test",
        block_names=("pegel_online.first", "pegel_online.second"),
        full_source_audit=True,
    )

    assert engine.connection.autocommit is False
    assert engine.connection.driver_connection.autocommit is True
    assert engine.connection.driver_connection.cursor_instance.executed == [
        "SET pipeline.full_source_audit = 'on'",
        "-- pegel_online.first\nREFRESH MATERIALIZED VIEW first;",
        "-- pegel_online.second\nREFRESH MATERIALIZED VIEW second;",
    ]
    assert engine.connection.closed is True
    assert engine.disposed is True


def test_select_sql_blocks_fails_closed_for_unknown_or_conflicting_selection() -> None:
    blocks = [("pegel_online.first", "SELECT 1")]

    with pytest.raises(ValueError, match="Unknown SQL block"):
        sql_runner.select_sql_blocks(blocks, block_names=("missing",))
    with pytest.raises(ValueError, match="mutually exclusive"):
        sql_runner.select_sql_blocks(
            blocks,
            max_blocks=1,
            block_names=("pegel_online.first",),
        )
