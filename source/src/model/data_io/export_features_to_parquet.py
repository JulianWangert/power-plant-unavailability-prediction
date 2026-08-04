"""Export final PostgreSQL model views as one validated Parquet batch."""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO, Iterator
from uuid import uuid4

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import text
from sqlalchemy.engine import Connection

from environment.configloader import get_postgres_engine
from model.data_io.contracts import (
    CATEGORICAL_FEATURE_COLUMNS,
    DEFAULT_PARQUET_CHUNK_ROWS,
    KNOWN_AT_T_PARQUET_PATH,
    KNOWN_AT_T_SMARD_PARQUET_PATH,
    KNOWN_FUTURES_PARQUET_PATH,
    KNOWN_FUTURES_SMARD_PARQUET_PATH,
    MODEL_DATA_MANIFEST_PATH,
    RESOURCE_GROUP_ID_COLUMN,
    TARGET_COLUMNS,
)
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_SMARD,
    ModelFeatureSet,
    get_model_feature_set,
)
from model.data_io.parquet_contract import (
    MODEL_DATA_COMPRESSION,
    MODEL_DATA_FORMAT,
    MODEL_DATA_MANIFEST_VERSION,
    MODEL_DATA_PAGE_CHECKSUM,
    MODEL_DATA_SORT_ORDER,
    arrow_schema_fingerprint,
    validate_model_data_batch,
)


LOGGER = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CANONICAL_MODEL_DATA_OUTPUT_DIR = PROJECT_ROOT / "outputs" / "model" / "data_io"
DEFAULT_POSTGRES_SECTION = "local PostgreSQL powerplant_unavailability"
DATABASE_EXPORT_TIMEZONE = "UTC"
DEFAULT_SCHEMA = "ml"
KNOWN_AT_T_TABLE_NAME = "known_at_t"
KNOWN_FUTURES_TABLE_NAME = "known_futures"
KNOWN_AT_T_SMARD_TABLE_NAME = "known_at_t_smard"
KNOWN_FUTURES_SMARD_TABLE_NAME = "known_futures_smard"
DEFAULT_EXPORT_METADATA_COLUMNS = ("timestamp", "unplanned_outage")
REQUIRED_KEY_COLUMNS = ("timestamp", "resource_eic")
PHYSICAL_MODEL_TYPES = frozenset({MODEL_TYPE_BASELINE, MODEL_TYPE_SMARD})
MODEL_DATA_EXPORT_LOCK_NAME = ".model-parquet-export.lock"


@dataclass(frozen=True)
class RelationColumn:
    """PostgreSQL metadata for one selected Parquet output column."""

    name: str
    postgres_type: str
    nullable: bool = True


@dataclass(frozen=True)
class ParquetExportJob:
    """One physical model-view export in the fixed four-file batch."""

    name: str
    output_path: Path
    schema: str
    table_name: str
    information_set: str
    physical_model_type: str
    supported_model_types: tuple[str, ...]

    @property
    def source_relation(self) -> str:
        return f"{self.schema}.{self.table_name}"


@dataclass(frozen=True)
class ParquetExportMetadata:
    """Validated footer metadata for one physical Parquet export."""

    path: Path
    source_relation: str
    scan_relation: str
    information_set: str
    physical_model_type: str
    supported_model_types: tuple[str, ...]
    row_count: int
    column_count: int
    row_group_count: int
    schema_fingerprint: str
    size_bytes: int
    first_key: Mapping[str, str]
    last_key: Mapping[str, str]

    def manifest_entry(self) -> dict[str, object]:
        """Return this file's stable JSON manifest entry."""

        return {
            "path": self.path.name,
            "source_relation": self.source_relation,
            "scan_relation": self.scan_relation,
            "information_set": self.information_set,
            "physical_model_type": self.physical_model_type,
            "supported_model_types": list(self.supported_model_types),
            "row_count": self.row_count,
            "column_count": self.column_count,
            "row_group_count": self.row_group_count,
            "schema_fingerprint": self.schema_fingerprint,
            "size_bytes": self.size_bytes,
            "first_key": dict(self.first_key),
            "last_key": dict(self.last_key),
        }


@dataclass(frozen=True)
class ParquetExportPair:
    """Two logical outputs derived from one wider physical source scan."""

    name: str
    projected_job: ParquetExportJob
    scan_job: ParquetExportJob


DEFAULT_PARQUET_EXPORT_JOBS: tuple[ParquetExportJob, ...] = (
    ParquetExportJob(
        name="known_at_t",
        output_path=KNOWN_AT_T_PARQUET_PATH,
        schema=DEFAULT_SCHEMA,
        table_name=KNOWN_AT_T_TABLE_NAME,
        information_set=INFORMATION_SET_KNOWN_AT_T,
        physical_model_type=MODEL_TYPE_BASELINE,
        supported_model_types=(MODEL_TYPE_BASELINE,),
    ),
    ParquetExportJob(
        name="known_at_t_smard",
        output_path=KNOWN_AT_T_SMARD_PARQUET_PATH,
        schema=DEFAULT_SCHEMA,
        table_name=KNOWN_AT_T_SMARD_TABLE_NAME,
        information_set=INFORMATION_SET_KNOWN_AT_T,
        physical_model_type=MODEL_TYPE_SMARD,
        supported_model_types=(MODEL_TYPE_PAIRED_BASELINE, MODEL_TYPE_SMARD),
    ),
    ParquetExportJob(
        name="known_futures",
        output_path=KNOWN_FUTURES_PARQUET_PATH,
        schema=DEFAULT_SCHEMA,
        table_name=KNOWN_FUTURES_TABLE_NAME,
        information_set=INFORMATION_SET_KNOWN_FUTURES,
        physical_model_type=MODEL_TYPE_BASELINE,
        supported_model_types=(MODEL_TYPE_BASELINE,),
    ),
    ParquetExportJob(
        name="known_futures_smard",
        output_path=KNOWN_FUTURES_SMARD_PARQUET_PATH,
        schema=DEFAULT_SCHEMA,
        table_name=KNOWN_FUTURES_SMARD_TABLE_NAME,
        information_set=INFORMATION_SET_KNOWN_FUTURES,
        physical_model_type=MODEL_TYPE_SMARD,
        supported_model_types=(MODEL_TYPE_PAIRED_BASELINE, MODEL_TYPE_SMARD),
    ),
)

_PARQUET_EXPORT_JOBS_BY_NAME = {
    job.name: job for job in DEFAULT_PARQUET_EXPORT_JOBS
}
DEFAULT_PARQUET_EXPORT_PAIRS: tuple[ParquetExportPair, ...] = (
    ParquetExportPair(
        name="baseline",
        projected_job=_PARQUET_EXPORT_JOBS_BY_NAME["known_at_t"],
        scan_job=_PARQUET_EXPORT_JOBS_BY_NAME["known_futures"],
    ),
    ParquetExportPair(
        name="smard",
        projected_job=_PARQUET_EXPORT_JOBS_BY_NAME["known_at_t_smard"],
        scan_job=_PARQUET_EXPORT_JOBS_BY_NAME["known_futures_smard"],
    ),
)


def quote_identifier(identifier: str) -> str:
    """Return a PostgreSQL quoted identifier."""

    return '"' + identifier.replace('"', '""') + '"'


def qualified_name(schema: str, object_name: str) -> str:
    """Return a schema-qualified PostgreSQL object name."""

    return f"{quote_identifier(schema)}.{quote_identifier(object_name)}"


def fetch_relation_columns(
    connection: Connection,
    *,
    schema: str,
    table_name: str,
) -> tuple[RelationColumn, ...]:
    """Return live PostgreSQL columns in physical view order."""

    rows = (
        connection.execute(
            text(
                """
                SELECT
                    attribute.attname AS column_name,
                    pg_catalog.format_type(
                        attribute.atttypid,
                        attribute.atttypmod
                    ) AS data_type,
                    attribute.attnotnull AS not_null
                FROM pg_catalog.pg_attribute AS attribute
                JOIN pg_catalog.pg_class AS relation
                  ON relation.oid = attribute.attrelid
                JOIN pg_catalog.pg_namespace AS namespace
                  ON namespace.oid = relation.relnamespace
                WHERE namespace.nspname = :schema_name
                  AND relation.relname = :table_name
                  AND relation.relkind IN ('r', 'p', 'v', 'm', 'f')
                  AND attribute.attnum > 0
                  AND NOT attribute.attisdropped
                ORDER BY attribute.attnum
                """
            ),
            {"schema_name": schema, "table_name": table_name},
        )
        .mappings()
        .all()
    )
    if not rows:
        raise RuntimeError(
            "No columns were found for the configured model view: "
            f"{schema}.{table_name}. Rebuild the final model views first."
        )
    return tuple(
        RelationColumn(
            name=str(row["column_name"]),
            postgres_type=str(row["data_type"]),
            nullable=not bool(row["not_null"]),
        )
        for row in rows
    )


def select_parquet_export_columns(
    columns: Sequence[RelationColumn],
    *,
    feature_set: ModelFeatureSet,
) -> tuple[RelationColumn, ...]:
    """Select one fixed physical profile and derive its Arrow nullability."""

    available_columns = {column.name: column for column in columns}
    export_metadata_columns = set(DEFAULT_EXPORT_METADATA_COLUMNS)
    if feature_set.model_type == MODEL_TYPE_SMARD:
        export_metadata_columns.add(RESOURCE_GROUP_ID_COLUMN)
    required_columns = {
        *feature_set.feature_columns,
        *TARGET_COLUMNS,
        *export_metadata_columns,
    }
    contract_columns = {
        *required_columns,
        *feature_set.required_non_null_columns,
    }
    missing_columns = sorted(contract_columns.difference(available_columns))
    if missing_columns:
        raise RuntimeError(
            f"Model view is missing {len(missing_columns)} fixed "
            f"{feature_set.information_set}/{feature_set.model_type} "
            "profile-contract columns: "
            + ", ".join(missing_columns[:10])
        )

    non_null_columns = {
        *REQUIRED_KEY_COLUMNS,
        *TARGET_COLUMNS,
        "unplanned_outage",
        *feature_set.required_non_null_columns,
    }
    if feature_set.model_type == MODEL_TYPE_SMARD:
        non_null_columns.add(RESOURCE_GROUP_ID_COLUMN)

    selected: list[RelationColumn] = []
    for column in columns:
        if column.name not in required_columns:
            continue
        selected.append(
            RelationColumn(
                name=column.name,
                postgres_type=(
                    "text"
                    if column.name in CATEGORICAL_FEATURE_COLUMNS
                    else column.postgres_type
                ),
                nullable=column.name not in non_null_columns,
            )
        )
    return tuple(selected)


def validate_order_preserving_projection(
    projected_columns: Sequence[RelationColumn],
    scan_columns: Sequence[RelationColumn],
    *,
    projected_relation: str,
    scan_relation: str,
) -> None:
    """Fail unless one logical schema is an exact typed subsequence of the scan."""

    scan_positions = {column.name: index for index, column in enumerate(scan_columns)}
    if len(scan_positions) != len(scan_columns):
        raise RuntimeError(f"Scan relation has duplicate columns: {scan_relation}.")
    previous_position = -1
    for projected_column in projected_columns:
        position = scan_positions.get(projected_column.name)
        if position is None:
            raise RuntimeError(
                f"{projected_relation} is not a projection of {scan_relation}; "
                f"missing scan column {projected_column.name}."
            )
        if position <= previous_position:
            raise RuntimeError(
                f"{projected_relation} is not an order-preserving projection of "
                f"{scan_relation}; column {projected_column.name} is out of order."
            )
        scan_column = scan_columns[position]
        if _arrow_type(projected_column.postgres_type) != _arrow_type(
            scan_column.postgres_type
        ):
            raise RuntimeError(
                f"{projected_relation}.{projected_column.name} is not type-compatible "
                f"with {scan_relation}.{scan_column.name}."
            )
        if projected_column.nullable != scan_column.nullable:
            raise RuntimeError(
                f"{projected_relation}.{projected_column.name} has incompatible "
                f"nullability with {scan_relation}.{scan_column.name}."
            )
        previous_position = position


def _normalize_postgres_type(postgres_type: str) -> str:
    return " ".join(postgres_type.strip().lower().split())


def _type_family(postgres_type: str) -> str:
    normalized = _normalize_postgres_type(postgres_type)
    if normalized == "boolean":
        return "boolean"
    if normalized == "smallint":
        return "int16"
    if normalized == "integer":
        return "int32"
    if normalized == "bigint":
        return "int64"
    if normalized == "real":
        return "float32"
    if normalized == "double precision" or normalized.startswith(
        ("numeric", "decimal")
    ):
        return "float64"
    if normalized == "date":
        return "date"
    if normalized.startswith("timestamp") and normalized.endswith("with time zone"):
        return "timestamp_utc"
    if normalized.startswith("timestamp") and normalized.endswith(
        "without time zone"
    ):
        return "timestamp"
    if normalized == "text" or normalized.startswith(
        ("character varying", "character(")
    ):
        return "string"
    raise RuntimeError(f"Unsupported PostgreSQL model-export type: {postgres_type}.")


def _arrow_type(postgres_type: str) -> pa.DataType:
    family = _type_family(postgres_type)
    arrow_types: dict[str, pa.DataType] = {
        "boolean": pa.bool_(),
        "int16": pa.int16(),
        "int32": pa.int32(),
        "int64": pa.int64(),
        "float32": pa.float32(),
        "float64": pa.float64(),
        "date": pa.date32(),
        "timestamp": pa.timestamp("us"),
        "timestamp_utc": pa.timestamp("us", tz="UTC"),
        "string": pa.string(),
    }
    return arrow_types[family]


def build_arrow_schema(
    columns: Sequence[RelationColumn],
    *,
    batch_id: str,
    source_relation: str,
    scan_relation: str,
    information_set: str,
    physical_model_type: str,
    supported_model_types: Sequence[str],
) -> pa.Schema:
    """Build a stable UTC Arrow schema for one physical model profile."""

    if not columns:
        raise ValueError("At least one export column is required.")
    schema = pa.schema(
        [
            pa.field(
                column.name,
                _arrow_type(column.postgres_type),
                nullable=column.nullable,
            )
            for column in columns
        ]
    )
    if schema.get_field_index("timestamp") < 0 or schema.field("timestamp").type != (
        pa.timestamp("us", tz="UTC")
    ):
        raise RuntimeError(
            f"{source_relation} must expose timestamp with time zone for UTC Parquet."
        )
    metadata = {
        b"manifest_version": str(MODEL_DATA_MANIFEST_VERSION).encode("ascii"),
        b"batch_id": batch_id.encode("utf-8"),
        b"source_relation": source_relation.encode("utf-8"),
        b"scan_relation": scan_relation.encode("utf-8"),
        b"information_set": information_set.encode("utf-8"),
        b"physical_model_type": physical_model_type.encode("utf-8"),
        b"supported_model_types": json.dumps(
            list(supported_model_types), separators=(",", ":")
        ).encode("utf-8"),
        b"sort_order": json.dumps(
            list(MODEL_DATA_SORT_ORDER), separators=(",", ":")
        ).encode("utf-8"),
        b"database_export_timezone": DATABASE_EXPORT_TIMEZONE.encode("ascii"),
        b"compression": MODEL_DATA_COMPRESSION.encode("ascii"),
        b"page_checksum": MODEL_DATA_PAGE_CHECKSUM.encode("ascii"),
        b"postgres_numeric_encoding": b"float64",
    }
    return schema.with_metadata(metadata)


def render_export_query(
    columns: Iterable[RelationColumn],
    *,
    schema: str,
    table_name: str,
) -> str:
    """Render a fixed-profile query in deterministic chronological order."""

    selected_sql = ", ".join(
        (
            f"{quote_identifier(column.name)}::text AS "
            f"{quote_identifier(column.name)}"
            if column.name in CATEGORICAL_FEATURE_COLUMNS
            else quote_identifier(column.name)
        )
        for column in columns
    )
    return (
        f"SELECT {selected_sql}\n"
        f"FROM {qualified_name(schema, table_name)}\n"
        f"ORDER BY {quote_identifier('timestamp')}, "
        f"{quote_identifier('resource_eic')}"
    )


def _prepare_chunk_for_parquet(
    dataframe: pd.DataFrame,
    columns: Sequence[RelationColumn],
) -> pd.DataFrame:
    expected_columns = [column.name for column in columns]
    actual_columns = [str(column) for column in dataframe.columns]
    if actual_columns != expected_columns:
        missing = sorted(set(expected_columns).difference(actual_columns))
        unexpected = sorted(set(actual_columns).difference(expected_columns))
        details: list[str] = []
        if missing:
            details.append("missing=" + ", ".join(missing))
        if unexpected:
            details.append("unexpected=" + ", ".join(unexpected))
        if not details:
            details.append("column order differs from PostgreSQL metadata")
        raise ValueError("Model Parquet query schema mismatch: " + "; ".join(details))

    prepared = dataframe.copy()
    integer_dtypes = {"int16": "Int16", "int32": "Int32", "int64": "Int64"}
    float_dtypes = {"float32": "float32", "float64": "float64"}
    for column in columns:
        family = _type_family(column.postgres_type)
        series = prepared[column.name]
        if family == "boolean":
            prepared[column.name] = series.astype("boolean")
        elif family in integer_dtypes:
            prepared[column.name] = pd.to_numeric(series, errors="raise").astype(
                integer_dtypes[family]
            )
        elif family in float_dtypes:
            prepared[column.name] = pd.to_numeric(series, errors="raise").astype(
                float_dtypes[family]
            )
        elif family == "date":
            prepared[column.name] = pd.to_datetime(series, errors="raise").dt.date
        elif family == "timestamp_utc":
            prepared[column.name] = pd.to_datetime(series, utc=True, errors="raise")
        elif family == "timestamp":
            prepared[column.name] = pd.to_datetime(series, errors="raise")
        elif family == "string":
            prepared[column.name] = series.astype("string")

    required_columns = [column.name for column in columns if not column.nullable]
    null_counts = prepared[required_columns].isna().sum()
    null_details = ", ".join(
        f"{column}={count}" for column, count in null_counts.items() if count
    )
    if null_details:
        raise ValueError(
            "Model Parquet export contains null values in required columns: "
            f"{null_details}."
        )
    for column in ("resource_eic", RESOURCE_GROUP_ID_COLUMN):
        if column not in prepared.columns:
            continue
        blank_mask = prepared[column].astype("string").str.strip().eq("")
        if bool(blank_mask.any()):
            raise ValueError(
                f"Model Parquet export contains blank {column} values."
            )
    return prepared


def _key_from_values(timestamp_value: object, resource_eic: object) -> dict[str, str]:
    timestamp = pd.Timestamp(timestamp_value)
    if timestamp.tzinfo is None:
        raise ValueError("Model Parquet keys must contain timezone-aware timestamps.")
    timestamp = timestamp.tz_convert("UTC")
    return {
        "timestamp": timestamp.isoformat().replace("+00:00", "Z"),
        "resource_eic": str(resource_eic),
    }


def _validate_chunk_key_order(
    dataframe: pd.DataFrame,
    *,
    previous_key: tuple[int, str] | None,
) -> tuple[dict[str, str], dict[str, str], tuple[int, str]]:
    if dataframe.empty:
        raise ValueError("Database streaming returned an empty Parquet chunk.")
    timestamp_index = pd.DatetimeIndex(dataframe["timestamp"])
    timestamp_ns = timestamp_index.as_unit("ns").asi8
    resources = dataframe["resource_eic"].astype("string")
    prior_timestamps = timestamp_ns[:-1]
    current_timestamps = timestamp_ns[1:]
    prior_resources = resources.iloc[:-1].reset_index(drop=True)
    current_resources = resources.iloc[1:].reset_index(drop=True)
    invalid_order = (current_timestamps < prior_timestamps) | (
        (current_timestamps == prior_timestamps)
        & current_resources.le(prior_resources).to_numpy(dtype=bool)
    )
    if bool(invalid_order.any()):
        invalid_offset = int(invalid_order.nonzero()[0][0]) + 1
        raise ValueError(
            "Model Parquet export query returned a duplicate or non-monotonic key "
            f"inside a chunk at row offset {invalid_offset:,}."
        )

    first_internal_key = (int(timestamp_ns[0]), str(resources.iloc[0]))
    last_internal_key = (int(timestamp_ns[-1]), str(resources.iloc[-1]))
    if previous_key is not None and first_internal_key <= previous_key:
        raise ValueError(
            "Model Parquet export query returned a duplicate or non-monotonic key "
            "across chunk boundaries."
        )
    return (
        _key_from_values(timestamp_index[0], resources.iloc[0]),
        _key_from_values(timestamp_index[-1], resources.iloc[-1]),
        last_internal_key,
    )


def _footer_metadata(
    *,
    batch_id: str,
    source_relation: str,
    scan_relation: str,
    information_set: str,
    physical_model_type: str,
    supported_model_types: Sequence[str],
    row_count: int,
    schema_fingerprint: str,
    first_key: Mapping[str, str],
    last_key: Mapping[str, str],
) -> dict[str, str]:
    return {
        "manifest_version": str(MODEL_DATA_MANIFEST_VERSION),
        "batch_id": batch_id,
        "source_relation": source_relation,
        "scan_relation": scan_relation,
        "information_set": information_set,
        "physical_model_type": physical_model_type,
        "supported_model_types": json.dumps(
            list(supported_model_types), separators=(",", ":")
        ),
        "sort_order": json.dumps(
            list(MODEL_DATA_SORT_ORDER), separators=(",", ":")
        ),
        "page_checksum": MODEL_DATA_PAGE_CHECKSUM,
        "row_count": str(row_count),
        "schema_fingerprint": schema_fingerprint,
        "first_key": json.dumps(
            dict(first_key), separators=(",", ":"), sort_keys=True
        ),
        "last_key": json.dumps(
            dict(last_key), separators=(",", ":"), sort_keys=True
        ),
    }


def _inspect_exported_parquet(
    path: Path,
    *,
    source_relation: str,
    scan_relation: str,
    information_set: str,
    physical_model_type: str,
    supported_model_types: tuple[str, ...],
    row_count: int,
    schema_fingerprint: str,
    first_key: Mapping[str, str],
    last_key: Mapping[str, str],
    chunk_rows: int,
) -> ParquetExportMetadata:
    parquet_file = pq.ParquetFile(path)
    try:
        metadata = parquet_file.metadata
        exported_schema = parquet_file.schema_arrow
    finally:
        parquet_file.close()
    if metadata.num_rows != row_count:
        raise RuntimeError(
            f"Parquet footer row count differs from streamed rows for {path}."
        )
    if arrow_schema_fingerprint(exported_schema) != schema_fingerprint:
        raise RuntimeError(f"Parquet schema changed while writing {path}.")
    for row_group_index in range(metadata.num_row_groups):
        row_group = metadata.row_group(row_group_index)
        if row_group.num_rows <= 0 or row_group.num_rows > chunk_rows:
            raise RuntimeError(f"Invalid Parquet row-group size in {path}.")
        for column_index in range(row_group.num_columns):
            if row_group.column(column_index).compression.lower() != (
                MODEL_DATA_COMPRESSION
            ):
                raise RuntimeError(f"Parquet column is not Zstd-compressed in {path}.")
    return ParquetExportMetadata(
        path=path,
        source_relation=source_relation,
        scan_relation=scan_relation,
        information_set=information_set,
        physical_model_type=physical_model_type,
        supported_model_types=supported_model_types,
        row_count=row_count,
        column_count=metadata.num_columns,
        row_group_count=metadata.num_row_groups,
        schema_fingerprint=schema_fingerprint,
        size_bytes=path.stat().st_size,
        first_key=dict(first_key),
        last_key=dict(last_key),
    )


def validate_paired_export_metadata(
    exports: Sequence[ParquetExportMetadata],
) -> None:
    """Fail unless two logical files have the same physical row/key contract."""

    if len(exports) != 2:
        raise ValueError("A paired export contract requires exactly two files.")
    projected, scanned = exports
    if (
        projected.row_count != scanned.row_count
        or dict(projected.first_key) != dict(scanned.first_key)
        or dict(projected.last_key) != dict(scanned.last_key)
    ):
        raise RuntimeError("Paired Parquet outputs differ in row count or key bounds.")


def _validate_single_scan_configuration(
    logical_jobs: Sequence[ParquetExportJob],
    *,
    scan_job: ParquetExportJob,
    output_paths: Mapping[str, Path],
) -> dict[str, Path]:
    if not logical_jobs:
        raise ValueError("At least one logical Parquet output is required.")
    job_names = [job.name for job in logical_jobs]
    if len(set(job_names)) != len(job_names):
        raise ValueError("Logical Parquet output names must be unique.")
    if scan_job not in logical_jobs:
        raise ValueError("The physical scan job must also be a logical output job.")
    if set(output_paths) != set(job_names):
        raise ValueError("Output paths must match the logical Parquet jobs exactly.")
    if len(logical_jobs) > 1:
        if len(logical_jobs) != 2:
            raise ValueError("A shared physical scan must produce exactly two outputs.")
        projected_job = next(job for job in logical_jobs if job != scan_job)
        if (
            projected_job.information_set != INFORMATION_SET_KNOWN_AT_T
            or scan_job.information_set != INFORMATION_SET_KNOWN_FUTURES
            or projected_job.physical_model_type != scan_job.physical_model_type
            or projected_job.supported_model_types != scan_job.supported_model_types
            or projected_job.schema != scan_job.schema
        ):
            raise ValueError(
                "Shared scans require one known-at-t projection and its matching "
                "known-futures physical cohort."
            )

    normalized_paths = {name: Path(path) for name, path in output_paths.items()}
    if len(set(normalized_paths.values())) != len(normalized_paths):
        raise ValueError("Logical Parquet outputs must use distinct paths.")
    if len(normalized_paths) > 1 and len(
        {path.parent.resolve() for path in normalized_paths.values()}
    ) != 1:
        raise ValueError("Paired Parquet outputs must share one directory.")
    for path in normalized_paths.values():
        if path.suffix.lower() != ".parquet":
            raise ValueError("Model feature exports must use a .parquet suffix.")
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise RuntimeError(f"Invalid Parquet output path: {path}.")
        path.parent.mkdir(parents=True, exist_ok=True)
    return normalized_paths


def _export_logical_jobs_from_single_scan(
    logical_jobs: Sequence[ParquetExportJob],
    *,
    scan_job: ParquetExportJob,
    output_paths: Mapping[str, Path],
    batch_id: str,
    section: str,
    chunk_rows: int,
    connection: Connection | None = None,
) -> tuple[ParquetExportMetadata, ...]:
    """Stream one ordered DB relation into one or two compatible Parquets."""

    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be greater than 0.")
    if not str(batch_id).strip():
        raise ValueError("batch_id must be non-blank.")
    normalized_paths = _validate_single_scan_configuration(
        logical_jobs,
        scan_job=scan_job,
        output_paths=output_paths,
    )
    temporary_paths = {
        name: path.with_name(f"{path.name}.tmp")
        for name, path in normalized_paths.items()
    }
    for temporary_path in temporary_paths.values():
        temporary_path.unlink(missing_ok=True)

    scan_relation = scan_job.source_relation
    engine = None if connection is not None else get_postgres_engine(section=section)
    connection_context = (
        nullcontext(connection) if connection is not None else engine.begin()
    )
    writers: dict[str, pq.ParquetWriter] = {}
    selected_columns: dict[str, tuple[RelationColumn, ...]] = {}
    arrow_schemas: dict[str, pa.Schema] = {}
    schema_fingerprints: dict[str, str] = {}
    row_count = 0
    first_key: dict[str, str] | None = None
    last_key: dict[str, str] | None = None
    previous_key: tuple[int, str] | None = None
    try:
        with connection_context as active_connection:
            if engine is not None:
                active_connection.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                )
                active_connection.execute(
                    text(f"SET LOCAL TIME ZONE '{DATABASE_EXPORT_TIMEZONE}'")
                )

            relation_columns: dict[str, tuple[RelationColumn, ...]] = {}
            for job in logical_jobs:
                if job.source_relation not in relation_columns:
                    relation_columns[job.source_relation] = fetch_relation_columns(
                        active_connection,
                        schema=job.schema,
                        table_name=job.table_name,
                    )
                feature_set = get_model_feature_set(
                    job.information_set,
                    job.physical_model_type,
                )
                selected_columns[job.name] = select_parquet_export_columns(
                    relation_columns[job.source_relation],
                    feature_set=feature_set,
                )

            scan_columns = selected_columns[scan_job.name]
            for job in logical_jobs:
                validate_order_preserving_projection(
                    selected_columns[job.name],
                    scan_columns,
                    projected_relation=job.source_relation,
                    scan_relation=scan_relation,
                )

            for job in logical_jobs:
                arrow_schema = build_arrow_schema(
                    selected_columns[job.name],
                    batch_id=batch_id,
                    source_relation=job.source_relation,
                    scan_relation=scan_relation,
                    information_set=job.information_set,
                    physical_model_type=job.physical_model_type,
                    supported_model_types=job.supported_model_types,
                )
                arrow_schemas[job.name] = arrow_schema
                schema_fingerprints[job.name] = arrow_schema_fingerprint(arrow_schema)
                writers[job.name] = pq.ParquetWriter(
                    temporary_paths[job.name],
                    arrow_schema,
                    compression=MODEL_DATA_COMPRESSION,
                    write_page_checksum=True,
                )

            query = render_export_query(
                scan_columns,
                schema=scan_job.schema,
                table_name=scan_job.table_name,
            )
            streaming_connection = active_connection.execution_options(
                stream_results=True,
                max_row_buffer=chunk_rows,
            )
            chunks = pd.read_sql_query(
                text(query),
                streaming_connection,
                chunksize=chunk_rows,
            )
            for dataframe in chunks:
                prepared = _prepare_chunk_for_parquet(dataframe, scan_columns)
                chunk_first_key, chunk_last_key, previous_key = (
                    _validate_chunk_key_order(
                        prepared,
                        previous_key=previous_key,
                    )
                )
                if first_key is None:
                    first_key = chunk_first_key
                last_key = chunk_last_key
                for job in logical_jobs:
                    column_names = [
                        column.name for column in selected_columns[job.name]
                    ]
                    projected = (
                        prepared
                        if column_names == list(prepared.columns)
                        else prepared.loc[:, column_names]
                    )
                    if len(projected) != len(prepared):  # pragma: no cover
                        raise RuntimeError(
                            "Logical Parquet projection changed the physical row set."
                        )
                    table = pa.Table.from_pandas(
                        projected,
                        schema=arrow_schemas[job.name],
                        preserve_index=False,
                        safe=True,
                    )
                    writers[job.name].write_table(
                        table,
                        row_group_size=chunk_rows,
                    )
                row_count += len(prepared)
                LOGGER.info(
                    "Exported %s paired rows: %s",
                    scan_relation,
                    f"{row_count:,}",
                )

        if row_count <= 0 or first_key is None or last_key is None:
            raise RuntimeError(f"Physical model Parquet export is empty: {scan_relation}.")
        for job in logical_jobs:
            writers[job.name].add_key_value_metadata(
                _footer_metadata(
                    batch_id=batch_id,
                    source_relation=job.source_relation,
                    scan_relation=scan_relation,
                    information_set=job.information_set,
                    physical_model_type=job.physical_model_type,
                    supported_model_types=job.supported_model_types,
                    row_count=row_count,
                    schema_fingerprint=schema_fingerprints[job.name],
                    first_key=first_key,
                    last_key=last_key,
                )
            )
        for writer in writers.values():
            writer.close()
        writers.clear()

        inspected: list[ParquetExportMetadata] = []
        for job in logical_jobs:
            inspected.append(
                _inspect_exported_parquet(
                    temporary_paths[job.name],
                    source_relation=job.source_relation,
                    scan_relation=scan_relation,
                    information_set=job.information_set,
                    physical_model_type=job.physical_model_type,
                    supported_model_types=job.supported_model_types,
                    row_count=row_count,
                    schema_fingerprint=schema_fingerprints[job.name],
                    first_key=first_key,
                    last_key=last_key,
                    chunk_rows=chunk_rows,
                )
            )
        if len(logical_jobs) == 2:
            validate_paired_export_metadata(inspected)

        _publish_staged_batch(
            {
                normalized_paths[job.name]: temporary_paths[job.name]
                for job in logical_jobs
            }
        )
        return tuple(
            replace(metadata, path=normalized_paths[job.name])
            for job, metadata in zip(logical_jobs, inspected, strict=True)
        )
    except BaseException:
        for writer in writers.values():
            with suppress(BaseException):
                writer.close()
        for temporary_path in temporary_paths.values():
            temporary_path.unlink(missing_ok=True)
        raise
    finally:
        if engine is not None:
            engine.dispose()


def export_features_to_parquet(
    output_path: Path,
    *,
    information_set: str,
    physical_model_type: str,
    supported_model_types: Sequence[str] | None = None,
    batch_id: str | None = None,
    section: str = DEFAULT_POSTGRES_SECTION,
    schema: str = DEFAULT_SCHEMA,
    table_name: str | None = None,
    chunk_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
) -> ParquetExportMetadata:
    """Stream one physical final model profile to an atomically replaced Parquet."""

    if physical_model_type not in PHYSICAL_MODEL_TYPES:
        raise ValueError("physical_model_type must be baseline or smard.")
    get_model_feature_set(information_set, physical_model_type)
    if table_name is None:
        table_name = (
            KNOWN_AT_T_TABLE_NAME
            if information_set == INFORMATION_SET_KNOWN_AT_T
            and physical_model_type == MODEL_TYPE_BASELINE
            else KNOWN_AT_T_SMARD_TABLE_NAME
            if information_set == INFORMATION_SET_KNOWN_AT_T
            else KNOWN_FUTURES_TABLE_NAME
            if physical_model_type == MODEL_TYPE_BASELINE
            else KNOWN_FUTURES_SMARD_TABLE_NAME
        )
    if supported_model_types is None:
        supported_model_types = (
            (MODEL_TYPE_BASELINE,)
            if physical_model_type == MODEL_TYPE_BASELINE
            else (MODEL_TYPE_PAIRED_BASELINE, MODEL_TYPE_SMARD)
        )
    supported_model_types = tuple(supported_model_types)
    expected_supported_types = (
        (MODEL_TYPE_BASELINE,)
        if physical_model_type == MODEL_TYPE_BASELINE
        else (MODEL_TYPE_PAIRED_BASELINE, MODEL_TYPE_SMARD)
    )
    if supported_model_types != expected_supported_types:
        raise ValueError(
            "supported_model_types does not match the physical Parquet profile."
        )
    batch_id = uuid4().hex if batch_id is None else str(batch_id)
    job = ParquetExportJob(
        name="single",
        output_path=Path(output_path),
        schema=schema,
        table_name=table_name,
        information_set=information_set,
        physical_model_type=physical_model_type,
        supported_model_types=supported_model_types,
    )
    return _export_logical_jobs_from_single_scan(
        (job,),
        scan_job=job,
        output_paths={job.name: output_path},
        batch_id=batch_id,
        section=section,
        chunk_rows=chunk_rows,
    )[0]


def _export_feature_pair_to_parquet(
    pair: ParquetExportPair,
    *,
    output_paths: Mapping[str, Path],
    batch_id: str,
    section: str,
    chunk_rows: int,
    connection: Connection | None = None,
) -> tuple[ParquetExportMetadata, ParquetExportMetadata]:
    exports = _export_logical_jobs_from_single_scan(
        (pair.projected_job, pair.scan_job),
        scan_job=pair.scan_job,
        output_paths=output_paths,
        batch_id=batch_id,
        section=section,
        chunk_rows=chunk_rows,
        connection=connection,
    )
    return exports[0], exports[1]


def _profile_file_manifest() -> dict[str, dict[str, str]]:
    return {
        INFORMATION_SET_KNOWN_AT_T: {
            MODEL_TYPE_BASELINE: KNOWN_AT_T_PARQUET_PATH.name,
            MODEL_TYPE_PAIRED_BASELINE: KNOWN_AT_T_SMARD_PARQUET_PATH.name,
            MODEL_TYPE_SMARD: KNOWN_AT_T_SMARD_PARQUET_PATH.name,
        },
        INFORMATION_SET_KNOWN_FUTURES: {
            MODEL_TYPE_BASELINE: KNOWN_FUTURES_PARQUET_PATH.name,
            MODEL_TYPE_PAIRED_BASELINE: KNOWN_FUTURES_SMARD_PARQUET_PATH.name,
            MODEL_TYPE_SMARD: KNOWN_FUTURES_SMARD_PARQUET_PATH.name,
        },
    }


def build_model_data_manifest(
    exports: Sequence[ParquetExportMetadata],
    *,
    batch_id: str,
    row_group_rows: int,
) -> dict[str, object]:
    """Build the current four-file model-data manifest."""

    expected_names = {job.output_path.name for job in DEFAULT_PARQUET_EXPORT_JOBS}
    exports_by_name = {export.path.name: export for export in exports}
    if set(exports_by_name) != expected_names or len(exports) != len(expected_names):
        raise RuntimeError(
            "A model-data manifest requires exactly the four physical Parquet files."
        )
    return {
        "manifest_version": MODEL_DATA_MANIFEST_VERSION,
        "batch_id": batch_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat().replace(
            "+00:00", "Z"
        ),
        "format": MODEL_DATA_FORMAT,
        "compression": MODEL_DATA_COMPRESSION,
        "page_checksum": MODEL_DATA_PAGE_CHECKSUM,
        "row_group_rows": row_group_rows,
        "sort_order": list(MODEL_DATA_SORT_ORDER),
        "files": {
            file_name: exports_by_name[file_name].manifest_entry()
            for file_name in sorted(exports_by_name)
        },
        "profile_files": _profile_file_manifest(),
    }


def _write_manifest(path: Path, manifest: Mapping[str, object]) -> None:
    temporary_path = path.with_name(f"{path.name}.tmp")
    temporary_path.unlink(missing_ok=True)
    try:
        temporary_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise


def _normalized_absolute_path(path: Path) -> str:
    return os.path.normcase(os.path.abspath(path))


def _decode_linux_mountinfo_path(encoded_path: str) -> str:
    decoded_path = encoded_path
    for escaped, decoded in (
        ("\\040", " "),
        ("\\011", "\t"),
        ("\\012", "\n"),
        ("\\134", "\\"),
    ):
        decoded_path = decoded_path.replace(escaped, decoded)
    return decoded_path


def _validate_default_output_is_external(
    output_directory: Path,
    *,
    platform_name: str | None = None,
    mountinfo_path: Path = Path("/proc/self/mountinfo"),
) -> None:
    """Fail unless the canonical large-output path is externally backed."""

    output_directory = Path(output_directory)
    if not output_directory.is_dir():
        raise RuntimeError(
            "Default model-data output must already be an external link/mount: "
            f"{output_directory}."
        )
    active_platform = os.name if platform_name is None else platform_name
    try:
        resolved_output = output_directory.resolve(strict=True)
    except OSError as exc:
        raise RuntimeError(
            f"Could not resolve default model-data output {output_directory}: {exc}"
        ) from exc
    try:
        resolved_model_root = output_directory.parent.resolve(strict=True)
    except OSError as exc:
        raise RuntimeError(
            "Could not resolve the model output root containing the default "
            f"model-data output {output_directory}: {exc}"
        ) from exc
    expected_output = (resolved_model_root / output_directory.name).resolve(
        strict=False
    )
    if resolved_output != expected_output:
        raise RuntimeError(
            "Default model-data output must be contained by the complete model "
            f"output root: {output_directory} resolves to {resolved_output}."
        )

    resolved_project = PROJECT_ROOT.resolve(strict=True)
    if active_platform == "nt":
        try:
            resolved_model_root.relative_to(resolved_project)
        except ValueError:
            return
        raise RuntimeError(
            "Default Windows model output root resolves inside PROJECT_ROOT; "
            f"restore the external junction before exporting: {output_directory}."
        )
    if active_platform != "posix":
        raise RuntimeError(
            f"Unsupported platform for external model-data output: {active_platform}."
        )
    try:
        resolved_model_root.relative_to(resolved_project)
    except ValueError:
        # WSL can resolve the Windows junction directly to /mnt/d without a
        # separate Linux bind mount.
        return

    try:
        mountinfo = mountinfo_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise RuntimeError(
            f"Could not verify Linux model-data mountpoint via {mountinfo_path}: {exc}"
        ) from exc
    mount_points = {
        Path(_decode_linux_mountinfo_path(fields[4])).resolve(strict=False)
        for line in mountinfo.splitlines()
        if len(fields := line.split()) >= 5
    }
    if resolved_model_root not in mount_points:
        raise RuntimeError(
            "The complete model output root is not an exact Linux mountpoint: "
            f"{output_directory} resolves to {resolved_output}."
        )


@contextmanager
def _exclusive_model_export_lock(output_directory: Path) -> Iterator[Path]:
    """Hold one crash-safe OS file lock for the complete batch publication."""

    lock_path = Path(output_directory) / MODEL_DATA_EXPORT_LOCK_NAME
    if lock_path.is_symlink() or (lock_path.exists() and not lock_path.is_file()):
        raise RuntimeError(f"Invalid model-data export lock path: {lock_path}.")
    lock_file: BinaryIO = lock_path.open("a+b")
    acquired = False
    try:
        lock_file.seek(0, 2)
        if lock_file.tell() == 0:
            lock_file.write(b"\0")
            lock_file.flush()
        lock_file.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(
                "Another model-data Parquet export already holds the batch lock: "
                f"{lock_path}."
            ) from exc
        acquired = True
        yield lock_path
    finally:
        if acquired:
            lock_file.seek(0)
            with suppress(OSError):
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        lock_file.close()


def _fsync_regular_file(path: Path) -> None:
    """Flush one closed staged artifact through the OS before publication."""

    path = Path(path)
    if not path.is_file() or path.is_symlink():
        raise RuntimeError(f"Cannot fsync invalid staged model-data file: {path}.")
    with path.open("r+b") as file_handle:
        file_handle.flush()
        os.fsync(file_handle.fileno())


def _fsync_directory(directory: Path) -> None:
    """Persist directory-entry replacements where POSIX supports directory fsync."""

    if os.name != "posix":
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    directory_fd = os.open(directory, flags)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def _publish_staged_batch(
    staged_paths: Mapping[Path, Path],
    *,
    sync_parent_directory: bool = False,
) -> None:
    """Publish validated data files and the manifest last, with rollback."""

    if not staged_paths:
        raise ValueError("At least one staged model-data file is required.")
    invalid_staged_paths = [
        path for path in staged_paths.values() if not path.is_file() or path.is_symlink()
    ]
    if invalid_staged_paths:
        raise RuntimeError(
            "Cannot publish model-data batch because staged files are invalid: "
            + ", ".join(str(path) for path in invalid_staged_paths)
        )
    invalid_final_paths = [
        path
        for path in staged_paths
        if path.is_symlink() or (path.exists() and not path.is_file())
    ]
    if invalid_final_paths:
        raise RuntimeError(
            "Cannot publish model-data batch over non-regular paths: "
            + ", ".join(str(path) for path in invalid_final_paths)
        )

    touched_paths: list[Path] = []
    prior_file_presence: dict[Path, bool] = {}
    backup_paths: dict[Path, Path] = {}
    parent_directory: Path | None = None
    if sync_parent_directory:
        parent_directories = {path.parent.resolve() for path in staged_paths}
        if len(parent_directories) != 1:
            raise RuntimeError(
                "Durable model-data publication requires one final directory."
            )
        parent_directory = next(iter(parent_directories))
    try:
        for final_path, staged_path in staged_paths.items():
            had_prior_file = final_path.exists()
            prior_file_presence[final_path] = had_prior_file
            touched_paths.append(final_path)
            if had_prior_file:
                backup_path = staged_path.with_name(f"{staged_path.name}.previous")
                backup_paths[final_path] = backup_path
                final_path.replace(backup_path)
            staged_path.replace(final_path)
        if parent_directory is not None:
            _fsync_directory(parent_directory)
    except BaseException as exc:
        rollback_errors: list[str] = []
        for final_path in reversed(touched_paths):
            staged_path = staged_paths[final_path]
            backup_path = backup_paths.get(final_path)
            try:
                if backup_path is not None and backup_path.exists():
                    backup_path.replace(final_path)
                elif not prior_file_presence[final_path] and final_path.exists():
                    final_path.replace(staged_path)
                elif prior_file_presence[final_path] and not final_path.exists():
                    rollback_errors.append(
                        f"{final_path}: prior output and backup are both missing"
                    )
            except BaseException as rollback_exc:
                rollback_errors.append(
                    f"{final_path}: {type(rollback_exc).__name__}: {rollback_exc}"
                )
        if parent_directory is not None:
            try:
                _fsync_directory(parent_directory)
            except BaseException as rollback_exc:
                rollback_errors.append(
                    "directory fsync after rollback: "
                    f"{type(rollback_exc).__name__}: {rollback_exc}"
                )
        if rollback_errors:
            raise RuntimeError(
                "Could not publish the validated model-data batch; rollback was "
                f"incomplete after {type(exc).__name__}: {exc}; "
                + "; ".join(rollback_errors)
            ) from exc
        raise


def export_default_feature_sets_to_parquet(
    *,
    section: str = DEFAULT_POSTGRES_SECTION,
    chunk_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
) -> dict[str, int]:
    """Export one fail-closed manifest-last batch under an exclusive lock."""

    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be greater than 0.")
    output_directories = {job.output_path.parent for job in DEFAULT_PARQUET_EXPORT_JOBS}
    if output_directories != {MODEL_DATA_MANIFEST_PATH.parent}:
        raise RuntimeError(
            "Physical Parquet jobs and manifest must share one output directory."
        )
    output_directory = MODEL_DATA_MANIFEST_PATH.parent
    if _normalized_absolute_path(output_directory) == _normalized_absolute_path(
        CANONICAL_MODEL_DATA_OUTPUT_DIR
    ):
        _validate_default_output_is_external(output_directory)
    else:
        output_directory.mkdir(parents=True, exist_ok=True)
    with _exclusive_model_export_lock(output_directory):
        return _export_default_feature_sets_locked(
            section=section,
            chunk_rows=chunk_rows,
            output_directory=output_directory,
        )


def _export_default_feature_sets_locked(
    *,
    section: str,
    chunk_rows: int,
    output_directory: Path,
) -> dict[str, int]:
    """Stage, validate, and publish four files with the manifest committed last."""

    batch_id = uuid4().hex

    with TemporaryDirectory(
        prefix=".model-parquet-export-",
        dir=output_directory,
    ) as staging_directory_name:
        staging_directory = Path(staging_directory_name)
        exports_by_name: dict[str, ParquetExportMetadata] = {}
        staged_paths_by_name = {
            job.name: staging_directory / job.output_path.name
            for job in DEFAULT_PARQUET_EXPORT_JOBS
        }
        engine = get_postgres_engine(section=section)
        try:
            with engine.begin() as connection:
                connection.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                )
                connection.execute(
                    text(f"SET LOCAL TIME ZONE '{DATABASE_EXPORT_TIMEZONE}'")
                )
                for pair in DEFAULT_PARQUET_EXPORT_PAIRS:
                    LOGGER.info(
                        "Staging %s pair from shared-snapshot %s scan",
                        pair.name,
                        pair.scan_job.source_relation,
                    )
                    pair_exports = _export_feature_pair_to_parquet(
                        pair,
                        output_paths={
                            pair.projected_job.name: staged_paths_by_name[
                                pair.projected_job.name
                            ],
                            pair.scan_job.name: staged_paths_by_name[
                                pair.scan_job.name
                            ],
                        },
                        batch_id=batch_id,
                        section=section,
                        chunk_rows=chunk_rows,
                        connection=connection,
                    )
                    for exported in pair_exports:
                        exports_by_name[exported.path.stem] = exported
        finally:
            engine.dispose()

        expected_names = {job.name for job in DEFAULT_PARQUET_EXPORT_JOBS}
        if set(exports_by_name) != expected_names:
            raise RuntimeError(
                "Two source scans did not produce all four physical Parquets."
            )
        exports = [exports_by_name[job.name] for job in DEFAULT_PARQUET_EXPORT_JOBS]
        staged_paths: dict[Path, Path] = {
            job.output_path: staged_paths_by_name[job.name]
            for job in DEFAULT_PARQUET_EXPORT_JOBS
        }

        manifest = build_model_data_manifest(
            exports,
            batch_id=batch_id,
            row_group_rows=chunk_rows,
        )
        staged_manifest_path = staging_directory / MODEL_DATA_MANIFEST_PATH.name
        _write_manifest(staged_manifest_path, manifest)
        validate_model_data_batch(staged_manifest_path)
        staged_paths[MODEL_DATA_MANIFEST_PATH] = staged_manifest_path
        if next(reversed(staged_paths)) != MODEL_DATA_MANIFEST_PATH:
            raise RuntimeError("The model-data manifest must be published last.")
        for staged_path in staged_paths.values():
            _fsync_regular_file(staged_path)
        _publish_staged_batch(
            staged_paths,
            sync_parent_directory=True,
        )
        return {export.path.stem: export.row_count for export in exports}


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse the fixed four-file model-data export CLI."""

    parser = argparse.ArgumentParser(
        description=(
            "Export four physical Zstd-compressed model Parquets, then commit their "
            "validated manifest last with rollback on publication failure."
        )
    )
    parser.add_argument(
        "--section",
        default=DEFAULT_POSTGRES_SECTION,
        help=f"PostgreSQL config section (default: {DEFAULT_POSTGRES_SECTION}).",
    )
    parser.add_argument(
        "--chunk-rows",
        type=int,
        default=DEFAULT_PARQUET_CHUNK_ROWS,
        help=(
            "Rows fetched and written per Parquet row group "
            f"(default: {DEFAULT_PARQUET_CHUNK_ROWS})."
        ),
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Run the fixed four-file model-data export."""

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parse_args(argv)
    try:
        row_counts = export_default_feature_sets_to_parquet(
            section=args.section,
            chunk_rows=args.chunk_rows,
        )
    except (RuntimeError, ValueError) as exc:
        raise SystemExit(f"error: {exc}") from exc
    for name, row_count in row_counts.items():
        print(f"{name}: {row_count:,} rows")
    print(f"Published manifest: {MODEL_DATA_MANIFEST_PATH.resolve()}")


if __name__ == "__main__":
    main()
