from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
import json
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import model.data_io.export_features_to_parquet as parquet_export
from model.data_io.contracts import (
    CATEGORICAL_FEATURE_COLUMNS,
    DEFAULT_PARQUET_CHUNK_ROWS,
    KNOWN_AT_T_PARQUET_PATH,
    KNOWN_AT_T_SMARD_PARQUET_PATH,
    KNOWN_FUTURES_PARQUET_PATH,
    KNOWN_FUTURES_SMARD_PARQUET_PATH,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_NO_PEGEL_BASELINE,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_SMARD,
    RESOURCE_GROUP_ID_COLUMN,
    TARGET_COLUMNS,
    parquet_path_for_model_profile,
)
from model.data_io.export_features_to_parquet import (
    DEFAULT_PARQUET_EXPORT_JOBS,
    DEFAULT_PARQUET_EXPORT_PAIRS,
    ParquetExportJob,
    ParquetExportMetadata,
    RelationColumn,
    _footer_metadata,
    _prepare_chunk_for_parquet,
    _validate_chunk_key_order,
    build_arrow_schema,
    build_model_data_manifest,
    render_export_query,
    select_parquet_export_columns,
    validate_order_preserving_projection,
    validate_paired_export_metadata,
)
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
    ModelFeatureSet,
    get_model_feature_set,
)
from model.data_io.parquet_contract import (
    MODEL_DATA_COMPRESSION,
    MODEL_DATA_MANIFEST_VERSION,
    MODEL_DATA_PAGE_CHECKSUM,
    _expected_profile_columns,
    _validate_profile_arrow_schema,
    arrow_schema_fingerprint,
    validate_model_data_batch,
    validate_parquet_file_against_manifest,
    validate_parquet_file_for_profile,
)


class _FakeResult:
    def __init__(
        self,
        *,
        rows: list[dict[str, object]] | None = None,
        scalar: object = False,
    ) -> None:
        self.rows = [] if rows is None else rows
        self.scalar = scalar

    def mappings(self) -> _FakeResult:
        return self

    def all(self) -> list[dict[str, object]]:
        return self.rows

    def scalar_one(self) -> object:
        return self.scalar


class _FakeConnection:
    def __init__(
        self,
        column_rows: (
            list[dict[str, object]] | dict[str, list[dict[str, object]]]
        ),
    ) -> None:
        self.column_rows = column_rows
        self.statements: list[str] = []
        self.parameters: list[object | None] = []

    def execute(
        self,
        statement: object,
        parameters: object | None = None,
    ) -> _FakeResult:
        statement_text = str(statement)
        self.statements.append(statement_text)
        self.parameters.append(parameters)
        if "pg_catalog.pg_attribute" in statement_text:
            if isinstance(self.column_rows, dict):
                assert isinstance(parameters, dict)
                return _FakeResult(rows=self.column_rows[str(parameters["table_name"])])
            return _FakeResult(rows=self.column_rows)
        return _FakeResult(scalar=False)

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


def _small_feature_set() -> ModelFeatureSet:
    return ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_BASELINE,
        feature_columns=("resource_eic", "feature", "hourly_weather_code"),
    )


def _small_future_feature_set() -> ModelFeatureSet:
    return ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_FUTURES,
        model_type=MODEL_TYPE_BASELINE,
        feature_columns=(
            "resource_eic",
            "feature",
            "hourly_weather_code",
            "future_feature",
        ),
    )


def _small_relation_columns() -> tuple[RelationColumn, ...]:
    return (
        RelationColumn("resource_eic", "text"),
        RelationColumn("timestamp", "timestamp with time zone"),
        RelationColumn("feature", "double precision"),
        RelationColumn("hourly_weather_code", "integer"),
        RelationColumn("unplanned_outage", "boolean"),
        *(RelationColumn(target, "boolean") for target in TARGET_COLUMNS),
    )


def _small_future_relation_columns() -> tuple[RelationColumn, ...]:
    columns = list(_small_relation_columns())
    columns.insert(4, RelationColumn("future_feature", "double precision"))
    return tuple(columns)


def _small_export_columns() -> tuple[RelationColumn, ...]:
    return select_parquet_export_columns(
        _small_relation_columns(),
        feature_set=_small_feature_set(),
    )


def _small_chunk(resources: list[str], timestamps: list[str]) -> pd.DataFrame:
    frame: dict[str, object] = {
        "resource_eic": resources,
        "timestamp": timestamps,
        "feature": [1.5] * len(resources),
        "hourly_weather_code": ["3"] * len(resources),
        "unplanned_outage": [False] * len(resources),
    }
    frame.update({target: [False] * len(resources) for target in TARGET_COLUMNS})
    return pd.DataFrame(frame)[[column.name for column in _small_export_columns()]]


def _small_future_chunk(resources: list[str], timestamps: list[str]) -> pd.DataFrame:
    frame = _small_chunk(resources, timestamps)
    frame.insert(4, "future_feature", [2.5] * len(frame))
    selected = select_parquet_export_columns(
        _small_future_relation_columns(),
        feature_set=_small_future_feature_set(),
    )
    return frame[[column.name for column in selected]]


def _redirect_jobs(tmp_path: Path) -> tuple[ParquetExportJob, ...]:
    return tuple(
        ParquetExportJob(
            name=job.name,
            output_path=tmp_path / job.output_path.name,
            schema=job.schema,
            table_name=job.table_name,
            information_set=job.information_set,
            physical_model_type=job.physical_model_type,
            supported_model_types=job.supported_model_types,
        )
        for job in DEFAULT_PARQUET_EXPORT_JOBS
    )


def _write_valid_physical_export(
    path: Path,
    *,
    batch_id: str,
    source_relation: str,
    scan_relation: str,
    information_set: str,
    physical_model_type: str,
    supported_model_types: tuple[str, ...],
) -> ParquetExportMetadata:
    path.parent.mkdir(parents=True, exist_ok=True)
    feature_set = get_model_feature_set(information_set, physical_model_type)
    column_names = list(
        dict.fromkeys(
            (
                *feature_set.feature_columns,
                *TARGET_COLUMNS,
                "timestamp",
                "resource_eic",
                "unplanned_outage",
                *(
                    (RESOURCE_GROUP_ID_COLUMN,)
                    if physical_model_type == MODEL_TYPE_SMARD
                    else ()
                ),
            )
        )
    )
    required_non_null = {
        *feature_set.required_non_null_columns,
        *TARGET_COLUMNS,
        "timestamp",
        "resource_eic",
        "unplanned_outage",
    }
    if physical_model_type == MODEL_TYPE_SMARD:
        required_non_null.add(RESOURCE_GROUP_ID_COLUMN)

    def field_type(column_name: str) -> pa.DataType:
        if column_name == "timestamp":
            return pa.timestamp("us", tz="UTC")
        if column_name in TARGET_COLUMNS or column_name == "unplanned_outage":
            return pa.bool_()
        if column_name in CATEGORICAL_FEATURE_COLUMNS or column_name == (
            RESOURCE_GROUP_ID_COLUMN
        ):
            return pa.string()
        return pa.float64()

    schema = pa.schema(
        [
            pa.field(
                column_name,
                field_type(column_name),
                nullable=column_name not in required_non_null,
            )
            for column_name in column_names
        ]
    )
    fingerprint = arrow_schema_fingerprint(schema)
    first_key = {"timestamp": "2024-01-01T00:00:00Z", "resource_eic": "A"}
    last_key = {"timestamp": "2024-01-01T01:00:00Z", "resource_eic": "B"}
    arrays: list[pa.Array] = []
    for field in schema:
        if field.name == "resource_eic":
            values: list[object] = ["A", "B"]
        elif field.name == "timestamp":
            values = [
                pd.Timestamp("2024-01-01T00:00:00Z"),
                pd.Timestamp("2024-01-01T01:00:00Z"),
            ]
        elif pa.types.is_boolean(field.type):
            values = [False, True]
        elif pa.types.is_string(field.type):
            values = ["group-a", "group-b"]
        else:
            values = [1.0, 2.0]
        arrays.append(pa.array(values, type=field.type))
    table = pa.Table.from_arrays(arrays, schema=schema)
    writer = pq.ParquetWriter(
        path,
        schema,
        compression=MODEL_DATA_COMPRESSION,
        write_page_checksum=True,
    )
    writer.write_table(table, row_group_size=DEFAULT_PARQUET_CHUNK_ROWS)
    writer.add_key_value_metadata(
        _footer_metadata(
            batch_id=batch_id,
            source_relation=source_relation,
            scan_relation=scan_relation,
            information_set=information_set,
            physical_model_type=physical_model_type,
            supported_model_types=supported_model_types,
            row_count=2,
            schema_fingerprint=fingerprint,
            first_key=first_key,
            last_key=last_key,
        )
    )
    writer.close()
    parquet_file = pq.ParquetFile(path)
    try:
        return ParquetExportMetadata(
            path=path,
            source_relation=source_relation,
            scan_relation=scan_relation,
            information_set=information_set,
            physical_model_type=physical_model_type,
            supported_model_types=supported_model_types,
            row_count=2,
            column_count=parquet_file.metadata.num_columns,
            row_group_count=parquet_file.metadata.num_row_groups,
            schema_fingerprint=fingerprint,
            size_bytes=path.stat().st_size,
            first_key=first_key,
            last_key=last_key,
        )
    finally:
        parquet_file.close()


def _write_valid_batch(tmp_path: Path, *, batch_id: str = "batch-1") -> Path:
    exports = [
        _write_valid_physical_export(
            tmp_path / job.output_path.name,
            batch_id=batch_id,
            source_relation=job.source_relation,
            scan_relation=(
                "ml.known_futures_smard"
                if job.physical_model_type == MODEL_TYPE_SMARD
                else "ml.known_futures"
            ),
            information_set=job.information_set,
            physical_model_type=job.physical_model_type,
            supported_model_types=job.supported_model_types,
        )
        for job in DEFAULT_PARQUET_EXPORT_JOBS
    ]
    manifest = build_model_data_manifest(
        exports,
        batch_id=batch_id,
        row_group_rows=DEFAULT_PARQUET_CHUNK_ROWS,
    )
    manifest_path = tmp_path / "manifest.json"
    parquet_export._write_manifest(manifest_path, manifest)
    return manifest_path


def test_physical_path_contract_maps_paired_profiles_to_smard_files() -> None:
    assert DEFAULT_PARQUET_CHUNK_ROWS == 25_000
    assert KNOWN_AT_T_PARQUET_PATH.name == "known_at_t.parquet"
    assert KNOWN_FUTURES_PARQUET_PATH.name == "known_futures.parquet"
    assert KNOWN_AT_T_SMARD_PARQUET_PATH.name == "known_at_t_smard.parquet"
    assert KNOWN_FUTURES_SMARD_PARQUET_PATH.name == "known_futures_smard.parquet"
    for information_set in (
        INFORMATION_SET_KNOWN_AT_T,
        INFORMATION_SET_KNOWN_FUTURES,
    ):
        assert parquet_path_for_model_profile(
            information_set,
            MODEL_TYPE_PAIRED_BASELINE,
        ) == parquet_path_for_model_profile(information_set, MODEL_TYPE_SMARD)


def test_default_batch_has_four_physical_jobs_and_no_paired_file() -> None:
    assert [job.output_path.name for job in DEFAULT_PARQUET_EXPORT_JOBS] == [
        "known_at_t.parquet",
        "known_at_t_smard.parquet",
        "known_futures.parquet",
        "known_futures_smard.parquet",
    ]
    assert all(
        job.physical_model_type != MODEL_TYPE_PAIRED_BASELINE
        for job in DEFAULT_PARQUET_EXPORT_JOBS
    )
    assert all(
        "paired_baseline" not in job.output_path.name
        for job in DEFAULT_PARQUET_EXPORT_JOBS
    )
    assert [pair.name for pair in DEFAULT_PARQUET_EXPORT_PAIRS] == [
        "baseline",
        "smard",
    ]
    assert [pair.scan_job.source_relation for pair in DEFAULT_PARQUET_EXPORT_PAIRS] == [
        "ml.known_futures",
        "ml.known_futures_smard",
    ]


def test_select_columns_casts_categories_and_marks_required_fields() -> None:
    selected = _small_export_columns()
    selected_by_name = {column.name: column for column in selected}

    assert selected_by_name["hourly_weather_code"].postgres_type == "text"
    assert not selected_by_name["resource_eic"].nullable
    assert not selected_by_name["timestamp"].nullable
    assert not selected_by_name["unplanned_outage"].nullable
    assert all(not selected_by_name[target].nullable for target in TARGET_COLUMNS)
    assert selected_by_name["feature"].nullable


def test_narrow_schema_must_be_order_preserving_and_type_compatible() -> None:
    narrow = _small_export_columns()
    wide = select_parquet_export_columns(
        _small_future_relation_columns(),
        feature_set=_small_future_feature_set(),
    )

    validate_order_preserving_projection(
        narrow,
        wide,
        projected_relation="ml.known_at_t",
        scan_relation="ml.known_futures",
    )

    reordered = (wide[1], wide[0], *wide[2:])
    with pytest.raises(RuntimeError, match="order-preserving projection"):
        validate_order_preserving_projection(
            narrow,
            reordered,
            projected_relation="ml.known_at_t",
            scan_relation="ml.known_futures",
        )

    incompatible = tuple(
        RelationColumn(column.name, "integer", column.nullable)
        if column.name == "feature"
        else column
        for column in wide
    )
    with pytest.raises(RuntimeError, match="not type-compatible"):
        validate_order_preserving_projection(
            narrow,
            incompatible,
            projected_relation="ml.known_at_t",
            scan_relation="ml.known_futures",
        )


def test_render_query_is_chronological_and_casts_categories() -> None:
    query = render_export_query(
        _small_export_columns(),
        schema="ml",
        table_name="known_at_t",
    )

    assert 'FROM "ml"."known_at_t"' in query
    assert '"hourly_weather_code"::text AS "hourly_weather_code"' in query
    assert query.endswith('ORDER BY "timestamp", "resource_eic"')


def test_arrow_schema_uses_utc_and_stable_native_types() -> None:
    schema = build_arrow_schema(
        _small_export_columns(),
        batch_id="batch-1",
        source_relation="ml.known_at_t",
        scan_relation="ml.known_futures",
        information_set=INFORMATION_SET_KNOWN_AT_T,
        physical_model_type=MODEL_TYPE_BASELINE,
        supported_model_types=(MODEL_TYPE_BASELINE,),
    )

    assert schema.field("timestamp").type == pa.timestamp("us", tz="UTC")
    assert schema.field("resource_eic").type == pa.string()
    assert schema.field("hourly_weather_code").type == pa.string()
    assert schema.field("feature").type == pa.float64()
    assert schema.field(TARGET_COLUMNS[0]).type == pa.bool_()
    assert schema.metadata is not None
    assert schema.metadata[b"batch_id"] == b"batch-1"
    assert schema.metadata[b"source_relation"] == b"ml.known_at_t"
    assert schema.metadata[b"scan_relation"] == b"ml.known_futures"


def test_prepare_and_key_validation_reject_invalid_rows() -> None:
    valid = _prepare_chunk_for_parquet(
        _small_chunk(
            ["A", "B"],
            ["2024-01-01T00:00:00+01:00", "2024-01-01T00:00:00+01:00"],
        ),
        _small_export_columns(),
    )
    first_key, last_key, previous_key = _validate_chunk_key_order(
        valid,
        previous_key=None,
    )

    assert first_key == {
        "timestamp": "2023-12-31T23:00:00Z",
        "resource_eic": "A",
    }
    assert last_key["resource_eic"] == "B"
    assert previous_key[1] == "B"

    blank = _small_chunk([" "], ["2024-01-01T00:00:00Z"])
    with pytest.raises(ValueError, match="blank resource_eic"):
        _prepare_chunk_for_parquet(blank, _small_export_columns())

    null_required = _small_chunk(["A"], ["2024-01-01T00:00:00Z"])
    null_required[TARGET_COLUMNS[0]] = pd.Series([pd.NA], dtype="boolean")
    with pytest.raises(ValueError, match="null values in required columns"):
        _prepare_chunk_for_parquet(null_required, _small_export_columns())

    duplicate = _prepare_chunk_for_parquet(
        _small_chunk(
            ["A", "A"],
            ["2024-01-01T00:00:00Z", "2024-01-01T00:00:00Z"],
        ),
        _small_export_columns(),
    )
    with pytest.raises(ValueError, match="duplicate or non-monotonic"):
        _validate_chunk_key_order(duplicate, previous_key=None)


def test_single_export_streams_repeatable_read_zstd_row_groups(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    columns = _small_relation_columns()
    column_rows = [
        {
            "column_name": column.name,
            "data_type": column.postgres_type,
            "not_null": not column.nullable,
        }
        for column in columns
    ]
    connection = _FakeConnection(column_rows)
    engine = _FakeEngine(connection)
    chunks = [
        _small_chunk(
            ["A", "B"],
            ["2024-01-01T00:00:00Z", "2024-01-01T00:00:00Z"],
        ),
        _small_chunk(["A"], ["2024-01-01T01:00:00Z"]),
    ]
    monkeypatch.setattr(
        parquet_export,
        "get_model_feature_set",
        lambda *_args: _small_feature_set(),
    )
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
        assert str(query).endswith('ORDER BY "timestamp", "resource_eic"')
        assert active_connection is connection
        assert chunksize == 2
        return iter(chunks)

    monkeypatch.setattr(parquet_export.pd, "read_sql_query", fake_read_sql_query)
    real_writer = parquet_export.pq.ParquetWriter
    page_checksum_options: list[object] = []

    def recording_writer(*args: object, **kwargs: object) -> pq.ParquetWriter:
        page_checksum_options.append(kwargs.get("write_page_checksum"))
        return real_writer(*args, **kwargs)

    monkeypatch.setattr(parquet_export.pq, "ParquetWriter", recording_writer)
    output_path = tmp_path / "known_at_t.parquet"
    result = parquet_export.export_features_to_parquet(
        output_path,
        information_set=INFORMATION_SET_KNOWN_AT_T,
        physical_model_type=MODEL_TYPE_BASELINE,
        batch_id="batch-1",
        section="test section",
        table_name="known_at_t",
        chunk_rows=2,
    )

    parquet_file = pq.ParquetFile(output_path)
    assert result.row_count == 3
    assert page_checksum_options == [True]
    assert result.row_group_count == 2
    assert parquet_file.metadata.num_rows == 3
    assert parquet_file.schema_arrow.field("timestamp").type == pa.timestamp(
        "us", tz="UTC"
    )
    assert all(
        parquet_file.metadata.row_group(group).column(0).compression == "ZSTD"
        for group in range(parquet_file.metadata.num_row_groups)
    )
    assert not output_path.with_name("known_at_t.parquet.tmp").exists()
    assert engine.disposed
    assert any(
        "REPEATABLE READ READ ONLY" in statement
        for statement in connection.statements
    )


def test_pair_export_uses_one_snapshot_and_one_wide_scan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def column_rows(
        columns: tuple[RelationColumn, ...],
    ) -> list[dict[str, object]]:
        return [
            {
                "column_name": column.name,
                "data_type": column.postgres_type,
                "not_null": not column.nullable,
            }
            for column in columns
        ]

    connection = _FakeConnection(
        {
            "known_at_t": column_rows(_small_relation_columns()),
            "known_futures": column_rows(_small_future_relation_columns()),
        }
    )
    engine = _FakeEngine(connection)
    engine_calls: list[str] = []

    def fake_feature_set(information_set: str, _model_type: str) -> ModelFeatureSet:
        return (
            _small_feature_set()
            if information_set == INFORMATION_SET_KNOWN_AT_T
            else _small_future_feature_set()
        )

    monkeypatch.setattr(parquet_export, "get_model_feature_set", fake_feature_set)

    def fake_engine(*, section: str) -> _FakeEngine:
        engine_calls.append(section)
        return engine

    monkeypatch.setattr(parquet_export, "get_postgres_engine", fake_engine)
    chunks = [
        _small_future_chunk(
            ["A", "B"],
            ["2024-01-01T00:00:00Z", "2024-01-01T00:00:00Z"],
        ),
        _small_future_chunk(["A"], ["2024-01-01T01:00:00Z"]),
    ]
    read_queries: list[str] = []

    def fake_read_sql_query(
        query: object,
        active_connection: object,
        *,
        chunksize: int,
    ) -> object:
        read_queries.append(str(query))
        assert active_connection is connection
        assert chunksize == 2
        return iter(chunks)

    monkeypatch.setattr(parquet_export.pd, "read_sql_query", fake_read_sql_query)
    pair = DEFAULT_PARQUET_EXPORT_PAIRS[0]
    narrow_path = tmp_path / pair.projected_job.output_path.name
    wide_path = tmp_path / pair.scan_job.output_path.name
    exports = parquet_export._export_feature_pair_to_parquet(
        pair,
        output_paths={
            pair.projected_job.name: narrow_path,
            pair.scan_job.name: wide_path,
        },
        batch_id="batch-1",
        section="test section",
        chunk_rows=2,
    )

    assert engine_calls == ["test section"]
    assert len(read_queries) == 1
    assert 'FROM "ml"."known_futures"' in read_queries[0]
    assert 'FROM "ml"."known_at_t"' not in read_queries[0]
    assert sum(
        "REPEATABLE READ READ ONLY" in statement
        for statement in connection.statements
    ) == 1
    assert all("SELECT EXISTS" not in statement for statement in connection.statements)
    assert [metadata.row_count for metadata in exports] == [3, 3]
    assert exports[0].first_key == exports[1].first_key
    assert exports[0].last_key == exports[1].last_key
    assert exports[0].source_relation == "ml.known_at_t"
    assert exports[1].source_relation == "ml.known_futures"
    assert {metadata.scan_relation for metadata in exports} == {
        "ml.known_futures"
    }

    narrow_file = pq.ParquetFile(narrow_path)
    wide_file = pq.ParquetFile(wide_path)
    try:
        assert "future_feature" not in narrow_file.schema_arrow.names
        assert "future_feature" in wide_file.schema_arrow.names
        narrow_footer = {
            key.decode(): value.decode()
            for key, value in (narrow_file.metadata.metadata or {}).items()
        }
        assert narrow_footer["source_relation"] == "ml.known_at_t"
        assert narrow_footer["scan_relation"] == "ml.known_futures"
    finally:
        narrow_file.close()
        wide_file.close()
    assert engine.disposed


@pytest.mark.parametrize("chunk_rows", [0, -1])
def test_single_export_rejects_non_positive_chunk_rows(
    tmp_path: Path,
    chunk_rows: int,
) -> None:
    with pytest.raises(ValueError, match="greater than 0"):
        parquet_export.export_features_to_parquet(
            tmp_path / "features.parquet",
            information_set=INFORMATION_SET_KNOWN_AT_T,
            physical_model_type=MODEL_TYPE_BASELINE,
            chunk_rows=chunk_rows,
        )


def test_manifest_and_footers_validate_complete_batch(tmp_path: Path) -> None:
    manifest_path = _write_valid_batch(tmp_path)

    manifest = validate_model_data_batch(manifest_path)
    assert manifest["manifest_version"] == MODEL_DATA_MANIFEST_VERSION
    assert manifest["page_checksum"] == MODEL_DATA_PAGE_CHECKSUM
    assert set(manifest["files"]) == {
        "known_at_t.parquet",
        "known_at_t_smard.parquet",
        "known_futures.parquet",
        "known_futures_smard.parquet",
    }
    assert manifest["files"]["known_at_t.parquet"]["source_relation"] == (
        "ml.known_at_t"
    )
    assert manifest["files"]["known_at_t.parquet"]["scan_relation"] == (
        "ml.known_futures"
    )
    paired_entry = validate_parquet_file_for_profile(
        tmp_path / "known_at_t_smard.parquet",
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_PAIRED_BASELINE,
        manifest_path=manifest_path,
    )
    smard_entry = validate_parquet_file_against_manifest(
        tmp_path / "known_at_t_smard.parquet",
        manifest_path,
    )
    assert paired_entry == smard_entry
    assert paired_entry["supported_model_types"] == [
        MODEL_TYPE_PAIRED_BASELINE,
        MODEL_TYPE_SMARD,
    ]
    no_pegel_entry = validate_parquet_file_for_profile(
        tmp_path / "known_at_t.parquet",
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_NO_PEGEL_BASELINE,
        manifest_path=manifest_path,
    )
    calendar_history_entry = validate_parquet_file_for_profile(
        tmp_path / "known_at_t.parquet",
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_CALENDAR_HISTORY,
        manifest_path=manifest_path,
    )
    baseline_entry = validate_parquet_file_against_manifest(
        tmp_path / "known_at_t.parquet",
        manifest_path,
    )
    assert no_pegel_entry == baseline_entry
    assert calendar_history_entry == baseline_entry
    assert no_pegel_entry["supported_model_types"] == [MODEL_TYPE_BASELINE]


def test_profile_schema_validator_rejects_self_attested_partial_schema(
    tmp_path: Path,
) -> None:
    partial_schema = pa.schema(
        [
            pa.field("resource_eic", pa.string(), nullable=False),
            pa.field("timestamp", pa.timestamp("us", tz="UTC"), nullable=False),
            pa.field("unplanned_outage", pa.bool_(), nullable=False),
        ]
    )
    baseline_entry = {
        "information_set": INFORMATION_SET_KNOWN_AT_T,
        "physical_model_type": MODEL_TYPE_BASELINE,
    }
    with pytest.raises(RuntimeError, match="fixed feature contract"):
        _validate_profile_arrow_schema(
            partial_schema,
            file_entry=baseline_entry,
            path=tmp_path / "known_at_t.parquet",
        )

    smard_entry = {
        "information_set": INFORMATION_SET_KNOWN_AT_T,
        "physical_model_type": MODEL_TYPE_SMARD,
    }
    expected_smard_columns, required_smard_columns = _expected_profile_columns(
        smard_entry
    )
    assert RESOURCE_GROUP_ID_COLUMN in expected_smard_columns
    assert RESOURCE_GROUP_ID_COLUMN in required_smard_columns


def test_profile_schema_validator_enforces_feature_type_families(
    tmp_path: Path,
) -> None:
    baseline_entry = {
        "information_set": INFORMATION_SET_KNOWN_AT_T,
        "physical_model_type": MODEL_TYPE_BASELINE,
    }
    expected_columns, required_columns = _expected_profile_columns(baseline_entry)
    categorical_columns = set(CATEGORICAL_FEATURE_COLUMNS) | {"resource_eic"}

    def expected_type(column: str) -> pa.DataType:
        if column == "timestamp":
            return pa.timestamp("us", tz="UTC")
        if column in categorical_columns:
            return pa.string()
        if column in TARGET_COLUMNS or column == "unplanned_outage":
            return pa.bool_()
        return pa.float64()

    schema = pa.schema(
        [
            pa.field(
                column,
                expected_type(column),
                nullable=column not in required_columns,
            )
            for column in sorted(expected_columns)
        ]
    )
    path = tmp_path / "known_at_t.parquet"
    _validate_profile_arrow_schema(
        schema,
        file_entry=baseline_entry,
        path=path,
    )

    numeric_feature = next(
        column
        for column in expected_columns
        if column not in categorical_columns
        and column not in TARGET_COLUMNS
        and column not in {"timestamp", "unplanned_outage"}
    )
    numeric_index = schema.get_field_index(numeric_feature)
    string_numeric_schema = schema.set(
        numeric_index,
        pa.field(
            numeric_feature,
            pa.string(),
            nullable=numeric_feature not in required_columns,
        ),
    )
    with pytest.raises(RuntimeError, match="bool/int/float"):
        _validate_profile_arrow_schema(
            string_numeric_schema,
            file_entry=baseline_entry,
            path=path,
        )

    timestamp_index = schema.get_field_index("timestamp")
    naive_timestamp_schema = schema.set(
        timestamp_index,
        pa.field("timestamp", pa.timestamp("us"), nullable=False),
    )
    with pytest.raises(RuntimeError, match=r"timestamp\[us, tz=UTC\]"):
        _validate_profile_arrow_schema(
            naive_timestamp_schema,
            file_entry=baseline_entry,
            path=path,
        )


def test_manifest_validator_rejects_mixed_batch(tmp_path: Path) -> None:
    manifest_path = _write_valid_batch(tmp_path, batch_id="old-batch")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["batch_id"] = "new-batch"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(RuntimeError, match="footer batch_id mismatch"):
        validate_parquet_file_against_manifest(
            tmp_path / "known_at_t.parquet",
            manifest_path,
        )


def test_batch_validator_rechecks_persisted_pair_row_contract(tmp_path: Path) -> None:
    manifest_path = _write_valid_batch(tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["known_at_t.parquet"]["row_count"] += 1
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(RuntimeError, match="Paired model-data manifest entries"):
        validate_model_data_batch(manifest_path)


def test_paired_metadata_guard_rejects_row_or_key_drift(tmp_path: Path) -> None:
    metadata = _write_valid_physical_export(
        tmp_path / "known_at_t.parquet",
        batch_id="batch-1",
        source_relation="ml.known_at_t",
        scan_relation="ml.known_futures",
        information_set=INFORMATION_SET_KNOWN_AT_T,
        physical_model_type=MODEL_TYPE_BASELINE,
        supported_model_types=(MODEL_TYPE_BASELINE,),
    )

    with pytest.raises(RuntimeError, match="row count or key bounds"):
        validate_paired_export_metadata(
            (metadata, replace(metadata, row_count=metadata.row_count + 1))
        )
    with pytest.raises(RuntimeError, match="row count or key bounds"):
        validate_paired_export_metadata(
            (
                metadata,
                replace(
                    metadata,
                    last_key={
                        "timestamp": "2024-01-01T02:00:00Z",
                        "resource_eic": "B",
                    },
                ),
            )
        )


def test_default_batch_stages_four_files_and_publishes_manifest_last(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jobs = _redirect_jobs(tmp_path)
    manifest_path = tmp_path / "manifest.json"
    monkeypatch.setattr(parquet_export, "DEFAULT_PARQUET_EXPORT_JOBS", jobs)
    monkeypatch.setattr(parquet_export, "MODEL_DATA_MANIFEST_PATH", manifest_path)
    calls: list[str] = []
    shared_connections: list[object] = []
    connection = _FakeConnection([])
    engine = _FakeEngine(connection)
    engine_sections: list[str] = []

    def fake_engine(*, section: str) -> _FakeEngine:
        engine_sections.append(section)
        return engine

    monkeypatch.setattr(parquet_export, "get_postgres_engine", fake_engine)

    def fake_pair_export(
        pair: object,
        *,
        output_paths: dict[str, Path],
        **kwargs: object,
    ) -> tuple[ParquetExportMetadata, ParquetExportMetadata]:
        assert isinstance(pair, parquet_export.ParquetExportPair)
        calls.append(pair.name)
        shared_connections.append(kwargs["connection"])
        exports = tuple(
            _write_valid_physical_export(
                output_paths[job.name],
                batch_id=str(kwargs["batch_id"]),
                source_relation=job.source_relation,
                scan_relation=pair.scan_job.source_relation,
                information_set=job.information_set,
                physical_model_type=job.physical_model_type,
                supported_model_types=job.supported_model_types,
            )
            for job in (pair.projected_job, pair.scan_job)
        )
        return exports[0], exports[1]

    monkeypatch.setattr(
        parquet_export,
        "_export_feature_pair_to_parquet",
        fake_pair_export,
    )
    publication_order: list[str] = []
    synced_files: list[str] = []
    synced_directories: list[Path] = []
    monkeypatch.setattr(
        parquet_export,
        "_fsync_regular_file",
        lambda path: synced_files.append(Path(path).name),
    )
    monkeypatch.setattr(
        parquet_export,
        "_fsync_directory",
        lambda path: synced_directories.append(Path(path)),
    )
    real_publish = parquet_export._publish_staged_batch

    def recording_publish(
        staged_paths: dict[Path, Path],
        *,
        sync_parent_directory: bool = False,
    ) -> None:
        publication_order.extend(path.name for path in staged_paths)
        real_publish(
            staged_paths,
            sync_parent_directory=sync_parent_directory,
        )

    monkeypatch.setattr(parquet_export, "_publish_staged_batch", recording_publish)
    row_counts = parquet_export.export_default_feature_sets_to_parquet(
        section="test section"
    )

    assert calls == ["baseline", "smard"]
    assert engine_sections == ["test section"]
    assert shared_connections == [connection, connection]
    assert sum(
        "REPEATABLE READ READ ONLY" in statement
        for statement in connection.statements
    ) == 1
    assert engine.disposed
    assert row_counts == {
        "known_at_t": 2,
        "known_at_t_smard": 2,
        "known_futures": 2,
        "known_futures_smard": 2,
    }
    assert publication_order[-1] == "manifest.json"
    assert set(synced_files) == {
        "known_at_t.parquet",
        "known_at_t_smard.parquet",
        "known_futures.parquet",
        "known_futures_smard.parquet",
        "manifest.json",
    }
    assert synced_directories == [tmp_path.resolve()]
    assert manifest_path.is_file()
    validate_model_data_batch(manifest_path)
    assert not list(tmp_path.glob(".model-parquet-export-*"))


def test_publication_failure_restores_prior_batch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    final_paths = [tmp_path / f"file-{index}" for index in range(3)]
    staging = tmp_path / "staging"
    staging.mkdir()
    staged_paths: dict[Path, Path] = {}
    for index, final_path in enumerate(final_paths):
        final_path.write_text(f"old-{index}", encoding="utf-8")
        staged_path = staging / final_path.name
        staged_path.write_text(f"new-{index}", encoding="utf-8")
        staged_paths[final_path] = staged_path

    original_replace = Path.replace
    injected = False

    def fail_second_publish(self: Path, target: str | Path) -> Path:
        nonlocal injected
        if not injected and self == staged_paths[final_paths[1]]:
            injected = True
            raise OSError("synthetic publication failure")
        return original_replace(self, target)

    monkeypatch.setattr(Path, "replace", fail_second_publish)
    with pytest.raises(OSError, match="synthetic publication failure"):
        parquet_export._publish_staged_batch(staged_paths)

    assert injected
    assert [path.read_text(encoding="utf-8") for path in final_paths] == [
        "old-0",
        "old-1",
        "old-2",
    ]


def test_batch_export_lock_is_exclusive_and_released(tmp_path: Path) -> None:
    with parquet_export._exclusive_model_export_lock(tmp_path) as lock_path:
        assert lock_path.name == ".model-parquet-export.lock"
        with pytest.raises(RuntimeError, match="already holds the batch lock"):
            with parquet_export._exclusive_model_export_lock(tmp_path):
                pytest.fail("A concurrent batch lock must not be acquired.")

    with parquet_export._exclusive_model_export_lock(tmp_path):
        pass


def test_staged_file_fsync_accepts_closed_artifact(tmp_path: Path) -> None:
    staged_path = tmp_path / "staged.parquet"
    staged_path.write_bytes(b"closed parquet placeholder")

    parquet_export._fsync_regular_file(staged_path)


def test_default_windows_output_must_resolve_outside_project(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_root = tmp_path / "repo"
    internal_output = project_root / "outputs" / "model" / "data_io"
    external_output = tmp_path / "external-model-data"
    internal_output.mkdir(parents=True)
    external_output.mkdir()
    monkeypatch.setattr(parquet_export, "PROJECT_ROOT", project_root)

    with pytest.raises(RuntimeError, match="resolves inside PROJECT_ROOT"):
        parquet_export._validate_default_output_is_external(
            internal_output,
            platform_name="nt",
        )
    parquet_export._validate_default_output_is_external(
        external_output,
        platform_name="nt",
    )
    parquet_export._validate_default_output_is_external(
        external_output,
        platform_name="posix",
        mountinfo_path=tmp_path / "missing-mountinfo",
    )


def test_default_linux_output_rejects_data_io_only_mount(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_root = tmp_path / "repo"
    output_directory = project_root / "outputs" / "model" / "data_io"
    output_directory.mkdir(parents=True)
    monkeypatch.setattr(parquet_export, "PROJECT_ROOT", project_root)
    resolved_output = str(output_directory.resolve())
    encoded_output = resolved_output.replace("\\", "\\134").replace(" ", "\\040")
    mountinfo_path = tmp_path / "mountinfo"
    mountinfo_path.write_text(
        f"36 25 0:32 / {encoded_output} rw,relatime - ext4 /dev/test rw\n",
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="model output root is not an exact"):
        parquet_export._validate_default_output_is_external(
            output_directory,
            platform_name="posix",
            mountinfo_path=mountinfo_path,
        )
    mountinfo_path.write_text(
        "36 25 0:32 / /different rw,relatime - ext4 /dev/test rw\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="model output root is not an exact"):
        parquet_export._validate_default_output_is_external(
            output_directory,
            platform_name="posix",
            mountinfo_path=mountinfo_path,
        )


def test_default_linux_output_accepts_mounted_model_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_root = tmp_path / "repo"
    model_root = project_root / "outputs" / "model"
    output_directory = model_root / "data_io"
    output_directory.mkdir(parents=True)
    monkeypatch.setattr(parquet_export, "PROJECT_ROOT", project_root)
    encoded_model_root = str(model_root.resolve()).replace("\\", "\\134").replace(
        " ", "\\040"
    )
    mountinfo_path = tmp_path / "mountinfo"
    mountinfo_path.write_text(
        f"36 25 0:32 / {encoded_model_root} rw,relatime - ext4 /dev/test rw\n",
        encoding="utf-8",
    )

    parquet_export._validate_default_output_is_external(
        output_directory,
        platform_name="posix",
        mountinfo_path=mountinfo_path,
    )


def test_cli_defaults_to_fixed_four_file_contract() -> None:
    args = parquet_export.parse_args([])

    assert args.chunk_rows == 25_000
    assert args.section == "local PostgreSQL powerplant_unavailability"
