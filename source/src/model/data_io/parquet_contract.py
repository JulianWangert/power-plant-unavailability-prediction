"""Versioned manifest and footer validation for model-data Parquet exports."""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path
from typing import Mapping

import pyarrow as pa
import pyarrow.parquet as pq

from model.data_io.contracts import (
    CATEGORICAL_FEATURE_COLUMNS,
    KNOWN_AT_T_PARQUET_PATH,
    KNOWN_AT_T_SMARD_PARQUET_PATH,
    KNOWN_FUTURES_PARQUET_PATH,
    KNOWN_FUTURES_SMARD_PARQUET_PATH,
    MODEL_DATA_MANIFEST_PATH,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_NO_PEGEL_BASELINE,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    MODEL_TYPE_SMARD,
    RESOURCE_GROUP_ID_COLUMN,
    TARGET_COLUMNS,
    parquet_path_for_model_profile,
    validate_information_set,
)
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
    LIGHTGBM_MODEL_TYPE_CHOICES,
    MODEL_TYPE_CHOICES,
    get_model_feature_set,
)


MODEL_DATA_MANIFEST_VERSION = 1
MODEL_DATA_FORMAT = "parquet"
MODEL_DATA_COMPRESSION = "zstd"
MODEL_DATA_PAGE_CHECKSUM = "crc32"
MODEL_DATA_SORT_ORDER = ("timestamp", "resource_eic")
MODEL_DATA_TIMESTAMP_TYPE = pa.timestamp("us", tz="UTC")

MANIFEST_ROOT_KEYS = frozenset(
    {
        "manifest_version",
        "batch_id",
        "created_at_utc",
        "format",
        "compression",
        "page_checksum",
        "row_group_rows",
        "sort_order",
        "files",
        "profile_files",
    }
)
MANIFEST_FILE_KEYS = frozenset(
    {
        "path",
        "source_relation",
        "scan_relation",
        "information_set",
        "physical_model_type",
        "supported_model_types",
        "row_count",
        "column_count",
        "row_group_count",
        "schema_fingerprint",
        "size_bytes",
        "first_key",
        "last_key",
    }
)
MANIFEST_KEY_KEYS = frozenset({"timestamp", "resource_eic"})
FOOTER_CONTRACT_KEYS = frozenset(
    {
        "manifest_version",
        "batch_id",
        "source_relation",
        "scan_relation",
        "information_set",
        "physical_model_type",
        "supported_model_types",
        "sort_order",
        "page_checksum",
        "row_count",
        "schema_fingerprint",
        "first_key",
        "last_key",
    }
)

EXPECTED_PHYSICAL_FILES: Mapping[str, Mapping[str, object]] = {
    KNOWN_AT_T_PARQUET_PATH.name: {
        "source_relation": "ml.known_at_t",
        "scan_relation": "ml.known_futures",
        "information_set": INFORMATION_SET_KNOWN_AT_T,
        "physical_model_type": MODEL_TYPE_BASELINE,
        "supported_model_types": (MODEL_TYPE_BASELINE,),
    },
    KNOWN_AT_T_SMARD_PARQUET_PATH.name: {
        "source_relation": "ml.known_at_t_smard",
        "scan_relation": "ml.known_futures_smard",
        "information_set": INFORMATION_SET_KNOWN_AT_T,
        "physical_model_type": MODEL_TYPE_SMARD,
        "supported_model_types": (MODEL_TYPE_PAIRED_BASELINE, MODEL_TYPE_SMARD),
    },
    KNOWN_FUTURES_PARQUET_PATH.name: {
        "source_relation": "ml.known_futures",
        "scan_relation": "ml.known_futures",
        "information_set": INFORMATION_SET_KNOWN_FUTURES,
        "physical_model_type": MODEL_TYPE_BASELINE,
        "supported_model_types": (MODEL_TYPE_BASELINE,),
    },
    KNOWN_FUTURES_SMARD_PARQUET_PATH.name: {
        "source_relation": "ml.known_futures_smard",
        "scan_relation": "ml.known_futures_smard",
        "information_set": INFORMATION_SET_KNOWN_FUTURES,
        "physical_model_type": MODEL_TYPE_SMARD,
        "supported_model_types": (MODEL_TYPE_PAIRED_BASELINE, MODEL_TYPE_SMARD),
    },
}


def arrow_schema_fingerprint(schema: pa.Schema) -> str:
    """Return a stable SHA-256 fingerprint of Arrow field contracts."""

    fields = [
        {
            "name": field.name,
            "type": str(field.type),
            "nullable": field.nullable,
        }
        for field in schema
    ]
    payload = json.dumps(
        fields,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _require_exact_keys(
    value: Mapping[str, object],
    expected_keys: frozenset[str],
    *,
    context: str,
) -> None:
    actual_keys = set(value)
    missing = sorted(expected_keys.difference(actual_keys))
    unexpected = sorted(actual_keys.difference(expected_keys))
    if missing or unexpected:
        details: list[str] = []
        if missing:
            details.append("missing=" + ", ".join(missing))
        if unexpected:
            details.append("unexpected=" + ", ".join(unexpected))
        raise RuntimeError(f"{context} has invalid keys: {'; '.join(details)}.")


def _require_non_blank_string(value: object, *, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RuntimeError(f"{context} must be a non-blank string.")
    return value


def _require_non_negative_integer(value: object, *, context: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RuntimeError(f"{context} must be a non-negative integer.")
    return value


def _validate_key(value: object, *, context: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise RuntimeError(f"{context} must be an object.")
    _require_exact_keys(value, MANIFEST_KEY_KEYS, context=context)
    timestamp = _require_non_blank_string(
        value.get("timestamp"),
        context=f"{context}.timestamp",
    )
    resource_eic = _require_non_blank_string(
        value.get("resource_eic"),
        context=f"{context}.resource_eic",
    )
    try:
        parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RuntimeError(f"{context}.timestamp is not ISO-8601: {timestamp}.") from exc
    if parsed_timestamp.tzinfo is None or parsed_timestamp.utcoffset() is None:
        raise RuntimeError(f"{context}.timestamp must include a UTC offset.")
    if parsed_timestamp.utcoffset().total_seconds() != 0:
        raise RuntimeError(f"{context}.timestamp must be normalized to UTC.")
    return {"timestamp": timestamp, "resource_eic": resource_eic}


def _expected_profile_files() -> dict[str, dict[str, str]]:
    return {
        information_set: {
            model_type: parquet_path_for_model_profile(
                information_set,
                model_type,
            ).name
            for model_type in MODEL_TYPE_CHOICES
        }
        for information_set in (
            INFORMATION_SET_KNOWN_AT_T,
            INFORMATION_SET_KNOWN_FUTURES,
        )
    }


def load_model_data_manifest(
    manifest_path: Path = MODEL_DATA_MANIFEST_PATH,
) -> dict[str, object]:
    """Load and structurally validate a current model-data manifest."""

    path = Path(manifest_path)
    try:
        raw_manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read model-data manifest {path}: {exc}") from exc
    if not isinstance(raw_manifest, dict):
        raise RuntimeError(f"Model-data manifest must be a JSON object: {path}.")
    _require_exact_keys(raw_manifest, MANIFEST_ROOT_KEYS, context="Model-data manifest")

    if raw_manifest.get("manifest_version") != MODEL_DATA_MANIFEST_VERSION:
        raise RuntimeError(
            "Unsupported model-data manifest version: "
            f"{raw_manifest.get('manifest_version')!r}."
        )
    _require_non_blank_string(raw_manifest.get("batch_id"), context="batch_id")
    created_at_utc = _require_non_blank_string(
        raw_manifest.get("created_at_utc"),
        context="created_at_utc",
    )
    try:
        created_at = datetime.fromisoformat(created_at_utc.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RuntimeError("created_at_utc must be an ISO-8601 timestamp.") from exc
    if created_at.tzinfo is None or created_at.utcoffset() is None:
        raise RuntimeError("created_at_utc must be timezone-aware.")
    if created_at.utcoffset().total_seconds() != 0:
        raise RuntimeError("created_at_utc must be normalized to UTC.")
    if raw_manifest.get("format") != MODEL_DATA_FORMAT:
        raise RuntimeError("Model-data manifest format must be 'parquet'.")
    if raw_manifest.get("compression") != MODEL_DATA_COMPRESSION:
        raise RuntimeError("Model-data manifest compression must be 'zstd'.")
    if raw_manifest.get("page_checksum") != MODEL_DATA_PAGE_CHECKSUM:
        raise RuntimeError("Model-data manifest page_checksum must be 'crc32'.")
    row_group_rows = raw_manifest.get("row_group_rows")
    if (
        isinstance(row_group_rows, bool)
        or not isinstance(row_group_rows, int)
        or row_group_rows <= 0
    ):
        raise RuntimeError("row_group_rows must be a positive integer.")
    if raw_manifest.get("sort_order") != list(MODEL_DATA_SORT_ORDER):
        raise RuntimeError(
            "Model-data manifest sort_order must be timestamp, resource_eic."
        )

    files = raw_manifest.get("files")
    if not isinstance(files, dict):
        raise RuntimeError("Model-data manifest files must be an object.")
    expected_file_names = set(EXPECTED_PHYSICAL_FILES)
    if set(files) != expected_file_names:
        missing = sorted(expected_file_names.difference(files))
        unexpected = sorted(set(files).difference(expected_file_names))
        raise RuntimeError(
            "Model-data manifest must list exactly four physical Parquet files; "
            f"missing={missing}, unexpected={unexpected}."
        )

    batch_id = str(raw_manifest["batch_id"])
    for file_name, expected in EXPECTED_PHYSICAL_FILES.items():
        file_entry = files[file_name]
        if not isinstance(file_entry, dict):
            raise RuntimeError(f"Manifest entry for {file_name} must be an object.")
        _require_exact_keys(
            file_entry,
            MANIFEST_FILE_KEYS,
            context=f"Manifest entry for {file_name}",
        )
        if file_entry.get("path") != file_name:
            raise RuntimeError(f"Manifest path mismatch for {file_name}.")
        for key in (
            "source_relation",
            "scan_relation",
            "information_set",
            "physical_model_type",
        ):
            if file_entry.get(key) != expected[key]:
                raise RuntimeError(f"Manifest {key} mismatch for {file_name}.")
        if file_entry.get("supported_model_types") != list(
            expected["supported_model_types"]
        ):
            raise RuntimeError(
                f"Manifest supported_model_types mismatch for {file_name}."
            )
        row_count = _require_non_negative_integer(
            file_entry.get("row_count"),
            context=f"{file_name}.row_count",
        )
        if row_count == 0:
            raise RuntimeError(f"Manifest row_count must be positive for {file_name}.")
        for key in ("column_count", "row_group_count", "size_bytes"):
            value = _require_non_negative_integer(
                file_entry.get(key),
                context=f"{file_name}.{key}",
            )
            if value == 0:
                raise RuntimeError(f"Manifest {key} must be positive for {file_name}.")
        fingerprint = _require_non_blank_string(
            file_entry.get("schema_fingerprint"),
            context=f"{file_name}.schema_fingerprint",
        )
        if len(fingerprint) != 64 or any(
            character not in "0123456789abcdef" for character in fingerprint
        ):
            raise RuntimeError(
                f"Manifest schema_fingerprint is not SHA-256 for {file_name}."
            )
        first_key = _validate_key(
            file_entry.get("first_key"),
            context=f"{file_name}.first_key",
        )
        last_key = _validate_key(
            file_entry.get("last_key"),
            context=f"{file_name}.last_key",
        )
        if (first_key["timestamp"], first_key["resource_eic"]) > (
            last_key["timestamp"],
            last_key["resource_eic"],
        ):
            raise RuntimeError(f"Manifest key bounds are reversed for {file_name}.")
        if not batch_id:
            raise RuntimeError("Model-data manifest batch_id must not be blank.")

    profile_files = raw_manifest.get("profile_files")
    if profile_files != _expected_profile_files():
        raise RuntimeError(
            "Model-data manifest profile_files does not match the fixed profile map."
        )
    return raw_manifest


def _decode_footer_metadata(parquet_file: pq.ParquetFile) -> dict[str, str]:
    raw_metadata = parquet_file.metadata.metadata or {}
    decoded: dict[str, str] = {}
    for key, value in raw_metadata.items():
        try:
            decoded[key.decode("utf-8")] = value.decode("utf-8")
        except UnicodeError as exc:
            raise RuntimeError("Parquet footer metadata is not valid UTF-8.") from exc
    return decoded


def _expected_profile_columns(
    file_entry: Mapping[str, object],
) -> tuple[frozenset[str], frozenset[str]]:
    information_set = str(file_entry["information_set"])
    physical_model_type = str(file_entry["physical_model_type"])
    feature_set = get_model_feature_set(information_set, physical_model_type)
    expected_columns = {
        *feature_set.feature_columns,
        *TARGET_COLUMNS,
        "timestamp",
        "resource_eic",
        "unplanned_outage",
    }
    required_non_null_columns = {
        *feature_set.required_non_null_columns,
        *TARGET_COLUMNS,
        "timestamp",
        "resource_eic",
        "unplanned_outage",
    }
    if physical_model_type == MODEL_TYPE_SMARD:
        expected_columns.add(RESOURCE_GROUP_ID_COLUMN)
        required_non_null_columns.add(RESOURCE_GROUP_ID_COLUMN)
    return frozenset(expected_columns), frozenset(required_non_null_columns)


def _validate_profile_arrow_schema(
    schema: pa.Schema,
    *,
    file_entry: Mapping[str, object],
    path: Path,
) -> None:
    expected_columns, required_non_null_columns = _expected_profile_columns(file_entry)
    actual_columns = schema.names
    if len(actual_columns) != len(set(actual_columns)):
        raise RuntimeError(f"Parquet schema contains duplicate column names: {path}.")
    missing = sorted(expected_columns.difference(actual_columns))
    unexpected = sorted(set(actual_columns).difference(expected_columns))
    if missing or unexpected:
        raise RuntimeError(
            f"Parquet profile schema does not match its fixed feature contract: {path}; "
            f"missing={missing[:10]}, unexpected={unexpected[:10]}."
        )

    categorical_columns = set(CATEGORICAL_FEATURE_COLUMNS).intersection(
        expected_columns
    )
    categorical_columns.add("resource_eic")
    if str(file_entry["physical_model_type"]) == MODEL_TYPE_SMARD:
        categorical_columns.add(RESOURCE_GROUP_ID_COLUMN)
    for field in schema:
        expected_nullable = field.name not in required_non_null_columns
        if field.nullable != expected_nullable:
            raise RuntimeError(
                f"Parquet field nullability violates the fixed profile contract: "
                f"{path}, {field.name}."
            )
        if field.name == "timestamp":
            if field.type != MODEL_DATA_TIMESTAMP_TYPE:
                raise RuntimeError(
                    "Parquet timestamp key must use Arrow timestamp[us, tz=UTC]: "
                    f"{path}, {field.name}={field.type}."
                )
            continue
        if field.name in categorical_columns:
            if field.type != pa.string():
                raise RuntimeError(
                    f"Parquet categorical field must use Arrow string: "
                    f"{path}, {field.name}."
                )
            continue
        if field.name in TARGET_COLUMNS or field.name == "unplanned_outage":
            if field.type != pa.bool_():
                raise RuntimeError(
                    f"Parquet label/state field must use Arrow boolean: "
                    f"{path}, {field.name}."
                )
            continue
        is_supported_feature = (
            pa.types.is_boolean(field.type)
            or pa.types.is_integer(field.type)
            or pa.types.is_floating(field.type)
        )
        if not is_supported_feature:
            raise RuntimeError(
                "Parquet non-categorical feature must use Arrow bool/int/float: "
                f"{path}, {field.name}={field.type}."
            )


def _validate_physical_file(
    path: Path,
    *,
    manifest: Mapping[str, object],
    file_entry: Mapping[str, object],
) -> None:
    if not path.is_file() or path.is_symlink():
        raise RuntimeError(f"Model-data Parquet file is missing or invalid: {path}.")
    if path.stat().st_size != file_entry["size_bytes"]:
        raise RuntimeError(f"Parquet file size does not match manifest: {path}.")
    try:
        parquet_file = pq.ParquetFile(path)
        try:
            metadata = parquet_file.metadata
            schema = parquet_file.schema_arrow
            footer = _decode_footer_metadata(parquet_file)
        finally:
            parquet_file.close()
    except (OSError, pa.ArrowException) as exc:
        raise RuntimeError(f"Could not inspect model-data Parquet {path}: {exc}") from exc

    if metadata.num_rows != file_entry["row_count"]:
        raise RuntimeError(f"Parquet row count does not match manifest: {path}.")
    if metadata.num_columns != file_entry["column_count"]:
        raise RuntimeError(f"Parquet column count does not match manifest: {path}.")
    if metadata.num_row_groups != file_entry["row_group_count"]:
        raise RuntimeError(f"Parquet row-group count does not match manifest: {path}.")
    row_group_rows = int(manifest["row_group_rows"])
    for row_group_index in range(metadata.num_row_groups):
        row_group = metadata.row_group(row_group_index)
        if row_group.num_rows <= 0 or row_group.num_rows > row_group_rows:
            raise RuntimeError(
                f"Parquet row-group size violates the manifest contract: {path}."
            )
        for column_index in range(row_group.num_columns):
            compression = row_group.column(column_index).compression.lower()
            if compression != MODEL_DATA_COMPRESSION:
                raise RuntimeError(
                    f"Parquet compression must be zstd for every column: {path}."
                )

    if schema.get_field_index("timestamp") < 0:
        raise RuntimeError(f"Parquet timestamp key is missing: {path}.")
    if schema.field("timestamp").type != MODEL_DATA_TIMESTAMP_TYPE:
        raise RuntimeError(f"Parquet timestamp key must use UTC microseconds: {path}.")
    if schema.get_field_index("resource_eic") < 0:
        raise RuntimeError(f"Parquet resource_eic key is missing: {path}.")
    if schema.field("resource_eic").type != pa.string():
        raise RuntimeError(f"Parquet resource_eic key must be an Arrow string: {path}.")
    _validate_profile_arrow_schema(
        schema,
        file_entry=file_entry,
        path=path,
    )
    fingerprint = arrow_schema_fingerprint(schema)
    if fingerprint != file_entry["schema_fingerprint"]:
        raise RuntimeError(f"Parquet schema fingerprint mismatch: {path}.")

    missing_footer_keys = sorted(FOOTER_CONTRACT_KEYS.difference(footer))
    if missing_footer_keys:
        raise RuntimeError(
            f"Parquet footer contract is incomplete for {path}: {missing_footer_keys}."
        )
    expected_footer = {
        "manifest_version": str(MODEL_DATA_MANIFEST_VERSION),
        "batch_id": str(manifest["batch_id"]),
        "source_relation": str(file_entry["source_relation"]),
        "scan_relation": str(file_entry["scan_relation"]),
        "information_set": str(file_entry["information_set"]),
        "physical_model_type": str(file_entry["physical_model_type"]),
        "supported_model_types": json.dumps(
            file_entry["supported_model_types"], separators=(",", ":")
        ),
        "sort_order": json.dumps(
            list(MODEL_DATA_SORT_ORDER), separators=(",", ":")
        ),
        "page_checksum": MODEL_DATA_PAGE_CHECKSUM,
        "row_count": str(file_entry["row_count"]),
        "schema_fingerprint": str(file_entry["schema_fingerprint"]),
        "first_key": json.dumps(
            file_entry["first_key"], separators=(",", ":"), sort_keys=True
        ),
        "last_key": json.dumps(
            file_entry["last_key"], separators=(",", ":"), sort_keys=True
        ),
    }
    for key, expected_value in expected_footer.items():
        if footer.get(key) != expected_value:
            raise RuntimeError(f"Parquet footer {key} mismatch for {path}.")


def validate_model_data_batch(
    manifest_path: Path = MODEL_DATA_MANIFEST_PATH,
) -> dict[str, object]:
    """Validate the manifest and every physical file in one staged/final batch."""

    manifest_path = Path(manifest_path)
    manifest = load_model_data_manifest(manifest_path)
    files = manifest["files"]
    if not isinstance(files, dict):
        raise RuntimeError("Model-data manifest has no valid files mapping.")
    for projected_name, scanned_name in (
        (KNOWN_AT_T_PARQUET_PATH.name, KNOWN_FUTURES_PARQUET_PATH.name),
        (
            KNOWN_AT_T_SMARD_PARQUET_PATH.name,
            KNOWN_FUTURES_SMARD_PARQUET_PATH.name,
        ),
    ):
        projected_entry = files[projected_name]
        scanned_entry = files[scanned_name]
        if not isinstance(projected_entry, dict) or not isinstance(
            scanned_entry, dict
        ):
            raise RuntimeError(
                "Paired model-data manifest entries must be mappings: "
                f"{projected_name}, {scanned_name}."
            )
        for key in (
            "row_count",
            "row_group_count",
            "first_key",
            "last_key",
            "scan_relation",
        ):
            if projected_entry[key] != scanned_entry[key]:
                raise RuntimeError(
                    "Paired model-data manifest entries differ in their physical "
                    f"row/key contract: {projected_name}, {scanned_name}, {key}."
                )
    for file_name, file_entry in files.items():
        if not isinstance(file_entry, dict):
            raise RuntimeError(
                f"Model-data manifest entry must be a mapping: {file_name}."
            )
        _validate_physical_file(
            manifest_path.parent / file_name,
            manifest=manifest,
            file_entry=file_entry,
        )
    return manifest


def validate_parquet_file_against_manifest(
    input_path: Path,
    manifest_path: Path | None = None,
) -> dict[str, object]:
    """Validate one physical Parquet file against its adjacent batch manifest."""

    input_path = Path(input_path)
    manifest_path = (
        input_path.parent / MODEL_DATA_MANIFEST_PATH.name
        if manifest_path is None
        else Path(manifest_path)
    )
    if input_path.parent.resolve() != manifest_path.parent.resolve():
        raise RuntimeError(
            "Model-data Parquet and manifest must share one directory: "
            f"{input_path}, {manifest_path}."
        )
    manifest = load_model_data_manifest(manifest_path)
    files = manifest["files"]
    if not isinstance(files, dict):
        raise RuntimeError("Model-data manifest has no valid files mapping.")
    if input_path.name not in files:
        raise RuntimeError(
            f"Model-data manifest does not declare physical file {input_path.name}."
        )
    file_entry = files[input_path.name]
    if not isinstance(file_entry, dict):
        raise RuntimeError(
            f"Model-data manifest entry must be a mapping: {input_path.name}."
        )
    _validate_physical_file(
        input_path,
        manifest=manifest,
        file_entry=file_entry,
    )
    return dict(file_entry)


def validate_parquet_file_for_profile(
    input_path: Path,
    *,
    information_set: str,
    model_type: str,
    manifest_path: Path | None = None,
) -> dict[str, object]:
    """Validate one profile path against its batch manifest and Parquet footer."""

    information_set = validate_information_set(information_set)
    if model_type not in LIGHTGBM_MODEL_TYPE_CHOICES:
        valid_values = ", ".join(LIGHTGBM_MODEL_TYPE_CHOICES)
        raise ValueError(f"model_type must be one of: {valid_values}.")
    manifest_model_type = {
        MODEL_TYPE_CALENDAR_HISTORY: MODEL_TYPE_BASELINE,
        MODEL_TYPE_NO_PEGEL_BASELINE: MODEL_TYPE_BASELINE,
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY: MODEL_TYPE_PAIRED_BASELINE,
    }.get(model_type, model_type)
    input_path = Path(input_path)
    manifest_path = (
        input_path.parent / MODEL_DATA_MANIFEST_PATH.name
        if manifest_path is None
        else Path(manifest_path)
    )
    manifest = load_model_data_manifest(manifest_path)
    profile_files = manifest["profile_files"]
    if not isinstance(profile_files, dict):
        raise RuntimeError("Model-data manifest has no valid profile mapping.")
    profile_map = profile_files[information_set]
    if not isinstance(profile_map, dict):
        raise RuntimeError(
            f"Model-data profile mapping is invalid for {information_set}."
        )
    expected_file_name = profile_map[manifest_model_type]
    if input_path.name != expected_file_name or input_path.parent.resolve() != (
        manifest_path.parent.resolve()
    ):
        raise RuntimeError(
            "Model profile path does not match its manifest mapping: "
            f"expected {manifest_path.parent / expected_file_name}, found {input_path}."
        )
    file_entry = validate_parquet_file_against_manifest(
        input_path,
        manifest_path,
    )
    if manifest_model_type not in file_entry["supported_model_types"]:
        raise RuntimeError(
            f"Parquet file {expected_file_name} does not support model type {model_type}."
        )
    return dict(file_entry)
