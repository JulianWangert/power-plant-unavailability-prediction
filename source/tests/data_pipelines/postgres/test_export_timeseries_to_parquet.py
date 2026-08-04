from __future__ import annotations

from contextlib import nullcontext
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import data_pipelines.postgres.tools.export_timeseries_to_parquet as parquet_export
from data_pipelines.postgres.tools.export_timeseries_to_parquet import (
    DEFAULT_OUTPUT_PARQUET,
    EXPORT_QUERY,
    PROJECT_ROOT,
    RelationColumn,
    _prepare_chunk_for_parquet,
    build_arrow_schema,
)


class _FakeResult:
    def __init__(self, rows: list[dict[str, str]]) -> None:
        self.rows = rows

    def mappings(self) -> _FakeResult:
        return self

    def all(self) -> list[dict[str, str]]:
        return self.rows


class _FakeConnection:
    def __init__(self, column_rows: list[dict[str, str]]) -> None:
        self.column_rows = column_rows
        self.statements: list[str] = []

    def execute(
        self, statement: object, parameters: object | None = None
    ) -> _FakeResult:
        statement_text = str(statement)
        self.statements.append(statement_text)
        if "pg_catalog.pg_attribute" in statement_text:
            return _FakeResult(self.column_rows)
        return _FakeResult([])

    def execution_options(self, **options: object) -> _FakeConnection:
        return self


class _FakeEngine:
    def __init__(self, connection: _FakeConnection) -> None:
        self.connection = connection
        self.disposed = False

    def begin(self) -> nullcontext[_FakeConnection]:
        return nullcontext(self.connection)

    def dispose(self) -> None:
        self.disposed = True


def _relation_columns() -> tuple[RelationColumn, ...]:
    return (
        RelationColumn("resource_eic", "text"),
        RelationColumn("timestamp", "timestamp with time zone"),
        RelationColumn("commissioned_on", "date"),
        RelationColumn("measurement", "numeric"),
        RelationColumn("row_count", "bigint"),
        RelationColumn("available", "boolean"),
    )


def test_default_export_is_feature_free_timeseries() -> None:
    assert DEFAULT_OUTPUT_PARQUET == (
        PROJECT_ROOT / "outputs" / "data_exports" / "analytics_timeseries.parquet"
    )
    assert "FROM analytics.timeseries" in EXPORT_QUERY
    assert "timeseries_features" not in EXPORT_QUERY
    assert 'ORDER BY resource_eic, "timestamp"' in EXPORT_QUERY


def test_build_arrow_schema_uses_stable_parquet_types() -> None:
    schema = build_arrow_schema(_relation_columns())

    assert schema.field("resource_eic").type == pa.string()
    assert schema.field("timestamp").type == pa.timestamp("us", tz="UTC")
    assert schema.field("commissioned_on").type == pa.date32()
    assert schema.field("measurement").type == pa.float64()
    assert schema.field("row_count").type == pa.int64()
    assert schema.field("available").type == pa.bool_()
    assert schema.metadata is not None
    assert schema.metadata[b"source_relation"] == b"analytics.timeseries"


def test_prepare_chunk_normalizes_database_values() -> None:
    dataframe = pd.DataFrame(
        {
            "resource_eic": ["11WD7Q------------"],
            "timestamp": ["2024-01-01T00:00:00+01:00"],
            "commissioned_on": [date(1980, 1, 2)],
            "measurement": [Decimal("12.25")],
            "row_count": [3],
            "available": [True],
        }
    )

    prepared = _prepare_chunk_for_parquet(dataframe, _relation_columns())

    assert prepared["timestamp"].iloc[0] == pd.Timestamp("2023-12-31T23:00:00Z")
    assert str(prepared["timestamp"].dt.tz) == "UTC"
    assert prepared["measurement"].dtype == "float64"
    assert prepared["measurement"].iloc[0] == pytest.approx(12.25)
    assert str(prepared["row_count"].dtype) == "Int64"
    assert str(prepared["available"].dtype) == "boolean"


def test_prepare_chunk_rejects_null_export_keys() -> None:
    dataframe = pd.DataFrame(
        {
            "resource_eic": [None],
            "timestamp": ["2024-01-01T00:00:00Z"],
            "commissioned_on": [None],
            "measurement": [None],
            "row_count": [None],
            "available": [None],
        }
    )

    with pytest.raises(ValueError, match="resource_eic=1"):
        _prepare_chunk_for_parquet(dataframe, _relation_columns())


def test_export_streams_chunks_with_one_stable_schema(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    columns = _relation_columns()
    column_rows = [
        {"column_name": column.name, "data_type": column.postgres_type}
        for column in columns
    ]
    connection = _FakeConnection(column_rows)
    engine = _FakeEngine(connection)
    chunks = [
        pd.DataFrame(
            {
                "resource_eic": ["A"],
                "timestamp": ["2024-01-01T00:00:00Z"],
                "commissioned_on": [None],
                "measurement": [None],
                "row_count": [None],
                "available": [None],
            }
        ),
        pd.DataFrame(
            {
                "resource_eic": ["B"],
                "timestamp": ["2024-01-01T01:00:00Z"],
                "commissioned_on": [date(1990, 5, 1)],
                "measurement": [Decimal("7.5")],
                "row_count": [4],
                "available": [True],
            }
        ),
    ]

    monkeypatch.setattr(
        parquet_export,
        "get_postgres_engine",
        lambda *, section: engine,
    )

    def fake_read_sql_query(
        query: object,
        active_connection: object,
        *,
        chunksize: int,
    ) -> object:
        assert "FROM analytics.timeseries" in str(query)
        assert active_connection is connection
        assert chunksize == 1
        return iter(chunks)

    monkeypatch.setattr(parquet_export.pd, "read_sql_query", fake_read_sql_query)

    output_path = tmp_path / "nested" / "timeseries.parquet"
    row_count = parquet_export.export_timeseries_to_parquet(
        output_path,
        section="test section",
        chunk_rows=1,
    )

    parquet_file = pq.ParquetFile(output_path)
    table = parquet_file.read()
    assert row_count == 2
    assert parquet_file.metadata.num_row_groups == 2
    assert table.schema.field("measurement").type == pa.float64()
    assert table.column("measurement").to_pylist() == [None, 7.5]
    assert table.column("row_count").to_pylist() == [None, 4]
    assert table.schema.metadata is not None
    assert table.schema.metadata[b"source_relation"] == b"analytics.timeseries"
    assert not output_path.with_name("timeseries.parquet.tmp").exists()
    assert engine.disposed
    assert any("REPEATABLE READ" in statement for statement in connection.statements)


def test_export_rejects_non_positive_chunk_size(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="greater than 0"):
        parquet_export.export_timeseries_to_parquet(
            tmp_path / "timeseries.parquet",
            chunk_rows=0,
        )


def test_export_does_not_replace_existing_file_with_empty_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    columns = _relation_columns()
    connection = _FakeConnection(
        [
            {"column_name": column.name, "data_type": column.postgres_type}
            for column in columns
        ]
    )
    engine = _FakeEngine(connection)
    monkeypatch.setattr(
        parquet_export,
        "get_postgres_engine",
        lambda *, section: engine,
    )
    monkeypatch.setattr(
        parquet_export.pd,
        "read_sql_query",
        lambda query, active_connection, *, chunksize: iter(()),
    )

    output_path = tmp_path / "timeseries.parquet"
    original_content = b"existing-good-export"
    output_path.write_bytes(original_content)

    with pytest.raises(RuntimeError, match="empty analytics.timeseries export"):
        parquet_export.export_timeseries_to_parquet(
            output_path,
            section="test section",
            chunk_rows=1,
        )

    assert output_path.read_bytes() == original_content
    assert not output_path.with_name("timeseries.parquet.tmp").exists()
    assert engine.disposed
