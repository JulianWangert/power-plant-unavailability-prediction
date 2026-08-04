"""Memory-bounded model Parquet loading and chronological split metadata."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
import json
import logging
import os
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from model.artifact_contract import input_file_signature
from model.data_io.contracts import (
    CATEGORICAL_FEATURE_COLUMNS,
    DEFAULT_PARQUET_CHUNK_ROWS,
    DEFAULT_PARQUET_PATH,
    DEFAULT_TARGET_COLUMN,
    DEFAULT_TEST_FRACTION,
    INVALID_TIMESTAMP_LOG_LIMIT,
    MODEL_DATA_MANIFEST_PATH,
    MODEL_DATA_OUTPUT_DIR,
    NON_FEATURE_COLUMNS,
    OUTAGE_TYPE_TO_CODE,
    PROJECT_ROOT,
    RESOURCE_GROUP_ID_COLUMN,
    SPLIT_METADATA_CACHE_VERSION,
    TARGET_COLUMNS,
    is_start_target_column,
)
from model.data_io.parquet_contract import (
    validate_parquet_file_against_manifest,
    validate_parquet_file_for_profile,
)


LOGGER = logging.getLogger(__name__)
_FULL_HASH_MEMORY_CACHE_HITS = os.name == "nt"
_FileState = tuple[int, int, int, int, int]
_SPLIT_METADATA_MEMORY_CACHE: dict[
    tuple[Path, int | None],
    tuple[dict[str, object], _FileState],
] = {}


def resolve_project_path(path_value: str | Path) -> Path:
    """Resolve relative paths against the project root."""

    candidate = Path(path_value)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def _require_parquet_file(input_parquet: str | Path) -> Path:
    input_path = resolve_project_path(input_parquet)
    if not input_path.is_file():
        raise FileNotFoundError(
            f"Parquet model data not found: {input_path.resolve()}."
        )
    manifest_path = input_path.parent / MODEL_DATA_MANIFEST_PATH.name
    if manifest_path.is_file() or input_path.parent.resolve() == (
        MODEL_DATA_OUTPUT_DIR.resolve()
    ):
        validate_parquet_file_against_manifest(input_path, manifest_path)
    return input_path


def _open_parquet_file(input_path: Path) -> pq.ParquetFile:
    try:
        return pq.ParquetFile(input_path, page_checksum_verification=True)
    except (OSError, pa.ArrowException) as exc:
        raise RuntimeError(
            f"Could not open Parquet model data: {input_path.resolve()}."
        ) from exc


def _parquet_schema_columns(input_path: Path) -> list[str]:
    parquet_file = _open_parquet_file(input_path)
    try:
        columns = [str(column) for column in parquet_file.schema_arrow.names]
        duplicates = sorted(
            column for column in set(columns) if columns.count(column) > 1
        )
        if duplicates:
            raise RuntimeError(
                f"Parquet schema contains duplicate top-level columns: {duplicates}."
            )
        if not columns:
            raise RuntimeError(
                f"Parquet model data has no columns: {input_path.resolve()}."
            )
        return columns
    finally:
        parquet_file.close()


def parquet_schema_columns(input_parquet: str | Path) -> list[str]:
    """Return the flat top-level columns declared by a Parquet file."""

    return _parquet_schema_columns(_require_parquet_file(input_parquet))


def validate_parquet_input_for_profile(
    input_parquet: str | Path,
    *,
    information_set: str | None,
    model_type: str | None,
) -> Path:
    """Validate an official profile input, or only the schema of a custom file.

    An adjacent model-data manifest makes a Parquet file part of an official batch,
    even when it is outside the configured output directory. Official inputs fail
    closed unless both profile dimensions are explicit and match the manifest.
    Standalone files without a manifest intentionally retain the custom-fixture and
    ad-hoc-training contract and receive schema validation only.
    """

    input_path = resolve_project_path(input_parquet)
    if not input_path.is_file():
        raise FileNotFoundError(
            f"Parquet model data not found: {input_path.resolve()}."
        )
    manifest_path = input_path.parent / MODEL_DATA_MANIFEST_PATH.name
    is_official_input = manifest_path.is_file() or input_path.parent.resolve() == (
        MODEL_DATA_OUTPUT_DIR.resolve()
    )
    if is_official_input:
        if information_set is None or model_type is None:
            raise ValueError(
                "Official model-data Parquet inputs require both information_set "
                "and model_type for profile validation."
            )
        validate_parquet_file_for_profile(
            input_path,
            information_set=information_set,
            model_type=model_type,
            manifest_path=manifest_path,
        )
    else:
        _parquet_schema_columns(input_path)
    return input_path


def _normalize_row_groups(
    parquet_file: pq.ParquetFile,
    row_groups: Sequence[int] | None,
) -> tuple[int, ...] | None:
    if row_groups is None:
        return None
    normalized = tuple(int(row_group) for row_group in row_groups)
    invalid = [
        row_group
        for row_group in normalized
        if row_group < 0 or row_group >= parquet_file.metadata.num_row_groups
    ]
    if invalid:
        raise ValueError(
            "row_groups contains indexes outside the Parquet file: "
            f"{invalid}."
        )
    if len(normalized) != len(set(normalized)):
        raise ValueError("row_groups must not contain duplicate indexes.")
    return normalized


def _validate_requested_columns(
    parquet_file: pq.ParquetFile,
    columns: Iterable[str],
) -> tuple[str, ...]:
    requested = tuple(str(column) for column in columns)
    if not requested:
        raise ValueError("columns must contain at least one column name.")
    if len(requested) != len(set(requested)):
        raise ValueError("columns must not contain duplicate names.")
    available = set(parquet_file.schema_arrow.names)
    missing = [column for column in requested if column not in available]
    if missing:
        raise RuntimeError(
            f"Requested columns are absent from the Parquet schema: {missing}."
        )
    return requested


def iter_parquet_frame_batches(
    input_parquet: str | Path,
    *,
    columns: Iterable[str],
    batch_rows: int,
    row_groups: Sequence[int] | None = None,
) -> Iterator[pd.DataFrame]:
    """Yield projected Parquet record batches without materializing the file."""

    if batch_rows <= 0:
        raise ValueError("batch_rows must be greater than 0.")
    input_path = _require_parquet_file(input_parquet)
    parquet_file = _open_parquet_file(input_path)
    try:
        requested = _validate_requested_columns(parquet_file, columns)
        normalized_row_groups = _normalize_row_groups(parquet_file, row_groups)
        batches = parquet_file.iter_batches(
            batch_size=batch_rows,
            row_groups=(
                None
                if normalized_row_groups is None
                else list(normalized_row_groups)
            ),
            columns=list(requested),
            use_threads=True,
        )
        for batch in batches:
            yield batch.to_pandas()
    except (OSError, pa.ArrowException) as exc:
        raise RuntimeError(
            f"Could not stream projected Parquet batches from {input_path.resolve()}."
        ) from exc
    finally:
        parquet_file.close()


def _coerce_binary_metadata_target(
    values: pd.Series,
    *,
    target_column: str,
) -> np.ndarray:
    """Return validated binary codes for split-metadata class counts."""

    normalized = values.astype("string").str.strip().str.lower()
    mapped = normalized.map(OUTAGE_TYPE_TO_CODE).astype("Float64")
    numeric = pd.to_numeric(values, errors="coerce")
    numeric_mask = numeric.isin((0, 1))
    mapped.loc[numeric_mask] = numeric.loc[numeric_mask].astype(float)
    invalid_mask = mapped.isna()
    if bool(invalid_mask.any()):
        invalid_values = sorted(
            str(value) for value in values.loc[invalid_mask].drop_duplicates()
        )
        raise RuntimeError(
            f"Target '{target_column}' contains unsupported binary values while "
            f"building split metadata: {invalid_values[:10]}."
        )
    return mapped.astype(np.int8).to_numpy()


def _format_invalid_timestamp_rows(
    frame: pd.DataFrame,
    invalid_mask: pd.Series,
    *,
    original_timestamp: pd.Series,
    target_column: str,
) -> str:
    log_columns = [
        column
        for column in ("resource_eic", "timestamp", target_column)
        if column in frame.columns
    ]
    invalid_rows = frame.loc[invalid_mask, log_columns].copy()
    invalid_rows["timestamp"] = original_timestamp.loc[invalid_mask].astype("string")
    invalid_rows.insert(0, "row_index", invalid_rows.index)

    shown_rows = invalid_rows.head(INVALID_TIMESTAMP_LOG_LIMIT)
    rendered_rows = shown_rows.to_string(index=False)
    omitted_count = len(invalid_rows) - len(shown_rows)
    if omitted_count > 0:
        return f"{rendered_rows}\n... {omitted_count} more invalid timestamp row(s) omitted"
    return rendered_rows


def _normalize_timestamp_column(
    frame: pd.DataFrame, target_column: str, *, context: str
) -> None:
    if "timestamp" not in frame.columns:
        return

    original_timestamp = frame["timestamp"].copy()
    parsed_timestamp = pd.to_datetime(original_timestamp, utc=True, errors="coerce")
    invalid_mask = parsed_timestamp.isna()
    if bool(invalid_mask.any()):
        invalid_count = int(invalid_mask.sum())
        invalid_rows = _format_invalid_timestamp_rows(
            frame,
            invalid_mask,
            original_timestamp=original_timestamp,
            target_column=target_column,
        )
        LOGGER.error(
            "Invalid timestamp value(s) while loading model data (%s): %s row(s)\n%s",
            context,
            invalid_count,
            invalid_rows,
        )
        raise ValueError(
            "Invalid timestamp value(s) in loaded model data "
            f"({context}): {invalid_count} row(s). See error log for affected rows."
        )

    frame["timestamp"] = parsed_timestamp


def optimize_frame_dtypes(frame: pd.DataFrame) -> pd.DataFrame:
    """Downcast numeric columns and stabilize configured categoricals per batch."""

    optimized = frame
    for column in optimized.columns:
        if column in CATEGORICAL_FEATURE_COLUMNS:
            optimized[column] = optimized[column].astype("string").astype("category")
        elif pd.api.types.is_float_dtype(optimized[column]):
            optimized[column] = optimized[column].astype(np.float32)
        elif pd.api.types.is_integer_dtype(optimized[column]):
            optimized[column] = pd.to_numeric(optimized[column], downcast="integer")
    return optimized


def _model_read_columns_from_parquet_schema(
    columns: Iterable[str],
    target_column: str,
    *,
    include_all_targets: bool = True,
    allowed_feature_columns: Iterable[str] | None = None,
) -> list[str]:
    """Return allowlisted features plus technical columns needed by model workflows."""

    column_names = [str(column) for column in columns]
    fixed_feature_columns = (
        None
        if allowed_feature_columns is None
        else tuple(str(column) for column in allowed_feature_columns)
    )
    if fixed_feature_columns is not None:
        seen_columns: set[str] = set()
        duplicate_columns: set[str] = set()
        for column in fixed_feature_columns:
            if column in seen_columns:
                duplicate_columns.add(column)
            seen_columns.add(column)
        if duplicate_columns:
            raise RuntimeError(
                "Fixed model-profile feature columns contain duplicates: "
                f"{sorted(duplicate_columns)}."
            )
        missing_columns = [
            column for column in fixed_feature_columns if column not in column_names
        ]
        if missing_columns:
            raise RuntimeError(
                "Fixed model-profile feature columns are absent from the Parquet "
                f"schema: {missing_columns}."
            )

    required_columns = {"timestamp", "resource_eic", target_column}
    if RESOURCE_GROUP_ID_COLUMN in column_names:
        required_columns.add(RESOURCE_GROUP_ID_COLUMN)
    if is_start_target_column(target_column):
        if "unplanned_outage" not in column_names:
            raise RuntimeError(
                "Start-target modelling requires the anchor-state column "
                "'unplanned_outage' so rows already in an outage can be excluded."
            )
        required_columns.add("unplanned_outage")
    if include_all_targets:
        required_columns.update(
            column for column in column_names if column in TARGET_COLUMNS
        )

    if fixed_feature_columns is not None:
        selected_columns = required_columns | set(fixed_feature_columns)
        return [column for column in column_names if column in selected_columns]

    selected_columns: list[str] = []
    for column in column_names:
        if column in required_columns:
            selected_columns.append(column)
            continue
        if column in TARGET_COLUMNS or column in NON_FEATURE_COLUMNS:
            continue
        selected_columns.append(column)
    return selected_columns


def _split_metadata_cache_path(input_path: Path, limit: int | None) -> Path:
    limit_label = "all" if limit is None else f"limit_{limit}"
    return input_path.with_name(f"{input_path.name}.split_metadata.{limit_label}.json")


def _read_split_metadata_cache(
    input_path: Path, limit: int | None
) -> dict[str, object] | None:
    cache_path = _split_metadata_cache_path(input_path, limit)
    if not cache_path.is_file():
        return None
    try:
        with cache_path.open(encoding="utf-8") as file:
            metadata = json.load(file)
    except (OSError, json.JSONDecodeError):
        return None
    if (
        metadata.get("version") != SPLIT_METADATA_CACHE_VERSION
        or not isinstance(metadata.get("input_signature"), str)
        or metadata.get("limit") != limit
        or not isinstance(metadata.get("targets"), dict)
    ):
        return None
    return metadata


def _file_state(input_path: Path) -> _FileState:
    """Return the cheap process-local file identity used on POSIX cache hits."""

    stat = input_path.stat()
    return (
        int(stat.st_dev),
        int(stat.st_ino),
        int(stat.st_size),
        int(stat.st_mtime_ns),
        int(stat.st_ctime_ns),
    )


def _memory_cached_split_metadata(
    input_path: Path,
    limit: int | None,
) -> dict[str, object] | None:
    cache_key = (input_path.resolve(), limit)
    cached = _SPLIT_METADATA_MEMORY_CACHE.get(cache_key)
    if cached is None:
        return None
    metadata, cached_file_state = cached
    input_signature = metadata.get("input_signature")
    if isinstance(input_signature, str):
        try:
            current_file_state = _file_state(input_path)
            if _FULL_HASH_MEMORY_CACHE_HITS:
                current_signature = input_file_signature(input_path)
                stable_file_state = current_file_state == _file_state(input_path)
                valid = stable_file_state and current_signature == input_signature
            else:
                valid = current_file_state == cached_file_state
        except OSError:
            valid = False
        if valid:
            return metadata
    _SPLIT_METADATA_MEMORY_CACHE.pop(cache_key, None)
    return None


def _cache_split_metadata_in_memory(
    input_path: Path,
    limit: int | None,
    metadata: dict[str, object],
    *,
    initialize_signature: bool = False,
    expected_input_signature: str | None = None,
) -> bool:
    """Cache metadata only after one stable full-content validation."""

    cache_key = (input_path.resolve(), limit)
    _SPLIT_METADATA_MEMORY_CACHE.pop(cache_key, None)
    before = _file_state(input_path)
    actual_signature = input_file_signature(input_path)
    after = _file_state(input_path)
    if before != after:
        raise RuntimeError(
            "Parquet model data changed while split metadata was being "
            f"validated for the process-local cache: {input_path.resolve()}."
        )
    if (
        expected_input_signature is not None
        and expected_input_signature != actual_signature
    ):
        raise RuntimeError(
            "Parquet model data changed while split metadata was being built "
            f"for the process-local cache: {input_path.resolve()}."
        )
    if initialize_signature:
        metadata["input_signature"] = actual_signature
    if metadata.get("input_signature") != actual_signature:
        return False
    _SPLIT_METADATA_MEMORY_CACHE[cache_key] = (
        metadata,
        after,
    )
    return True


def _write_split_metadata_cache(
    input_path: Path, limit: int | None, metadata: Mapping[str, object]
) -> None:
    cache_path = _split_metadata_cache_path(input_path, limit)
    temporary_path = cache_path.with_suffix(f"{cache_path.suffix}.tmp")
    try:
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(dict(metadata), file, separators=(",", ":"))
        temporary_path.replace(cache_path)
    except OSError as exc:
        LOGGER.warning("Could not persist split metadata cache %s: %s", cache_path, exc)
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass


def _build_parquet_split_metadata(
    input_path: Path,
    *,
    limit: int | None,
    batch_rows: int,
) -> dict[str, object]:
    schema_columns = parquet_schema_columns(input_path)
    target_columns = [column for column in TARGET_COLUMNS if column in schema_columns]
    if not target_columns:
        raise RuntimeError(
            "Parquet data contains none of the configured model target columns."
        )
    start_targets = [
        column for column in target_columns if is_start_target_column(column)
    ]
    required_columns = ["timestamp", "resource_eic", *target_columns]
    has_explicit_resource_groups = RESOURCE_GROUP_ID_COLUMN in schema_columns
    if has_explicit_resource_groups:
        required_columns.append(RESOURCE_GROUP_ID_COLUMN)
    if start_targets:
        if "unplanned_outage" not in schema_columns:
            raise RuntimeError(
                "Start-target split metadata requires the anchor-state column "
                "'unplanned_outage'."
            )
        required_columns.append("unplanned_outage")
    missing_columns = [
        column
        for column in ("timestamp", "resource_eic")
        if column not in schema_columns
    ]
    if missing_columns:
        raise RuntimeError(
            "Parquet data is missing required columns: "
            f"{', '.join(missing_columns)}"
        )

    timestamp_values: dict[str, set[int]] = {column: set() for column in target_columns}
    resource_values: dict[str, set[str]] = {column: set() for column in target_columns}
    resource_class_counts: dict[str, dict[str, dict[str, int]]] = {
        column: {} for column in target_columns
    }
    resource_groups_by_resource: dict[str, dict[str, str]] = {
        column: {} for column in target_columns
    }
    loaded_rows = {column: 0 for column in target_columns}
    ordered_by_timestamp = True
    previous_timestamp_ns: int | None = None

    for chunk in iter_parquet_frame_batches(
        input_path,
        columns=required_columns,
        batch_rows=batch_rows,
    ):
        _normalize_timestamp_column(
            chunk, target_columns[0], context="split metadata cache"
        )
        chunk_timestamp_ns = pd.DatetimeIndex(chunk["timestamp"]).as_unit("ns").asi8
        if chunk_timestamp_ns.size:
            if (
                previous_timestamp_ns is not None
                and int(chunk_timestamp_ns[0]) < previous_timestamp_ns
            ):
                ordered_by_timestamp = False
            if bool(np.any(chunk_timestamp_ns[1:] < chunk_timestamp_ns[:-1])):
                ordered_by_timestamp = False
            previous_timestamp_ns = int(chunk_timestamp_ns[-1])

        anchor_state = (
            _coerce_binary_metadata_target(
                chunk["unplanned_outage"],
                target_column="unplanned_outage",
            )
            if start_targets
            else None
        )

        for target_column in target_columns:
            if limit is not None and loaded_rows[target_column] >= limit:
                continue
            eligibility_mask = chunk[target_column].notna().to_numpy(
                dtype=bool, copy=True
            )
            if is_start_target_column(target_column):
                if anchor_state is None:
                    raise RuntimeError(
                        "Outage-start target metadata requires an anchor state."
                    )
                eligibility_mask &= anchor_state == 0
            selected_indexes = np.flatnonzero(eligibility_mask)
            if limit is not None:
                remaining_rows = limit - loaded_rows[target_column]
                selected_indexes = selected_indexes[:remaining_rows]
            if selected_indexes.size == 0:
                continue
            selected_resources = chunk.iloc[selected_indexes]["resource_eic"].astype(
                "string"
            )
            if bool(selected_resources.isna().any()):
                raise RuntimeError(
                    "Resource column 'resource_eic' contains missing values."
                )
            selected_groups = (
                chunk.iloc[selected_indexes][RESOURCE_GROUP_ID_COLUMN].astype("string")
                if has_explicit_resource_groups
                else selected_resources
            )
            if bool(selected_groups.isna().any()):
                raise RuntimeError(
                    f"Resource group column '{RESOURCE_GROUP_ID_COLUMN}' contains "
                    "missing values."
                )
            if bool(selected_groups.str.strip().eq("").any()):
                raise RuntimeError(
                    f"Resource group column '{RESOURCE_GROUP_ID_COLUMN}' contains "
                    "blank values."
                )
            group_pairs = pd.DataFrame(
                {
                    "resource_eic": selected_resources.astype(str).to_numpy(),
                    RESOURCE_GROUP_ID_COLUMN: selected_groups.astype(str).to_numpy(),
                }
            ).drop_duplicates()
            resource_group_map = resource_groups_by_resource[target_column]
            for resource_eic, resource_group_id in group_pairs.itertuples(
                index=False, name=None
            ):
                previous_group = resource_group_map.get(resource_eic)
                if previous_group is not None and previous_group != resource_group_id:
                    raise RuntimeError(
                        f"Resource '{resource_eic}' maps to multiple "
                        f"{RESOURCE_GROUP_ID_COLUMN} values: "
                        f"'{previous_group}' and '{resource_group_id}'."
                    )
                resource_group_map[resource_eic] = resource_group_id
            timestamp_values[target_column].update(
                int(value) for value in np.unique(chunk_timestamp_ns[selected_indexes])
            )
            resource_values[target_column].update(
                str(value) for value in selected_resources.unique()
            )
            target_codes = _coerce_binary_metadata_target(
                chunk.iloc[selected_indexes][target_column],
                target_column=target_column,
            )
            grouped_counts = (
                pd.DataFrame(
                    {
                        "resource_eic": selected_resources.astype(str).to_numpy(),
                        "target_code": target_codes,
                    }
                )
                .groupby("resource_eic", sort=False)["target_code"]
                .agg(["size", "sum"])
            )
            for resource_eic, resource_counts in grouped_counts.iterrows():
                accumulated = resource_class_counts[target_column].setdefault(
                    str(resource_eic),
                    {"rows": 0, "positives": 0},
                )
                accumulated["rows"] += int(resource_counts["size"])
                accumulated["positives"] += int(resource_counts["sum"])
            loaded_rows[target_column] += int(selected_indexes.size)

        if limit is not None and all(count >= limit for count in loaded_rows.values()):
            break

    targets: dict[str, object] = {}
    for target_column in target_columns:
        if not timestamp_values[target_column]:
            continue
        resource_group_map = resource_groups_by_resource[target_column]
        missing_group_resources = sorted(
            resource_values[target_column].difference(resource_group_map)
        )
        if missing_group_resources:
            raise RuntimeError(
                f"Split metadata is missing {RESOURCE_GROUP_ID_COLUMN} values for "
                f"resources: {missing_group_resources[:10]}."
            )
        targets[target_column] = {
            "timestamp_ns": sorted(timestamp_values[target_column]),
            "resources": sorted(resource_values[target_column]),
            "row_count": loaded_rows[target_column],
            "resource_group_source": (
                RESOURCE_GROUP_ID_COLUMN
                if has_explicit_resource_groups
                else "resource_eic"
            ),
            "resource_group_by_resource": {
                resource_eic: resource_group_map[resource_eic]
                for resource_eic in sorted(resource_group_map)
            },
            "resource_class_counts": {
                resource_eic: {
                    "rows": int(counts["rows"]),
                    "positives": int(counts["positives"]),
                    "negatives": int(counts["rows"] - counts["positives"]),
                }
                for resource_eic, counts in sorted(
                    resource_class_counts[target_column].items()
                )
            },
        }
    if not targets:
        raise RuntimeError(
            "No rows with non-null configured model targets were loaded."
        )

    return {
        "version": SPLIT_METADATA_CACHE_VERSION,
        "input_signature": None,
        "limit": limit,
        "ordered_by_timestamp": ordered_by_timestamp,
        "targets": targets,
    }


def load_parquet_split_metadata(
    input_parquet: str | Path,
    *,
    target_column: str,
    limit: int | None,
    batch_rows: int,
) -> dict[str, object]:
    """Return cached timestamp/resource metadata for one model target."""

    input_path = _require_parquet_file(input_parquet)
    if batch_rows <= 0:
        raise ValueError("batch_rows must be greater than 0.")
    if limit is not None and limit <= 0:
        raise ValueError("limit must be a positive integer.")

    metadata = _memory_cached_split_metadata(input_path, limit)
    if metadata is None:
        metadata = _read_split_metadata_cache(input_path, limit)
        if metadata is not None and not _cache_split_metadata_in_memory(
            input_path, limit, metadata
        ):
            metadata = None
        if metadata is None:
            before_hash_file_state = _file_state(input_path)
            build_input_signature = input_file_signature(input_path)
            if before_hash_file_state != _file_state(input_path):
                raise RuntimeError(
                    "Parquet model data changed while the pre-build content "
                    f"signature was being computed: {input_path.resolve()}."
                )
            metadata = _build_parquet_split_metadata(
                input_path, limit=limit, batch_rows=batch_rows
            )
            if not _cache_split_metadata_in_memory(
                input_path,
                limit,
                metadata,
                initialize_signature=True,
                expected_input_signature=build_input_signature,
            ):
                raise RuntimeError(
                    "Could not validate newly built split metadata against its "
                    "Parquet input."
                )
            _write_split_metadata_cache(input_path, limit, metadata)
    targets = metadata["targets"]
    if not isinstance(targets, dict) or target_column not in targets:
        raise RuntimeError(
            f"No rows with non-null target '{target_column}' were indexed."
        )
    target_metadata = targets[target_column]
    if not isinstance(target_metadata, dict):
        raise RuntimeError(f"Cached split metadata for '{target_column}' is invalid.")
    return {
        **target_metadata,
        "ordered_by_timestamp": bool(metadata.get("ordered_by_timestamp", False)),
        "input_signature": metadata.get("input_signature"),
    }


def _cached_parquet_is_timestamp_ordered(
    input_path: Path, limit: int | None
) -> bool:
    metadata = _memory_cached_split_metadata(input_path, limit)
    if metadata is None:
        metadata = _read_split_metadata_cache(input_path, limit)
        if metadata is not None and not _cache_split_metadata_in_memory(
            input_path, limit, metadata
        ):
            metadata = None
    return bool(metadata is not None and metadata.get("ordered_by_timestamp", False))


def _normalize_split_timestamp(split_timestamp: pd.Timestamp) -> pd.Timestamp:
    timestamp = pd.Timestamp(split_timestamp)
    if timestamp.tzinfo is None:
        return timestamp.tz_localize("UTC")
    return timestamp.tz_convert("UTC")


def _prepare_loaded_batch(
    batch: pd.DataFrame,
    target_column: str,
    *,
    limit: int | None,
    loaded_target_rows: int,
) -> tuple[pd.DataFrame, int, bool]:
    _normalize_timestamp_column(batch, target_column, context="loaded Parquet batch")
    if target_column not in batch.columns:
        raise RuntimeError(
            f"Target column is missing from loaded data: {target_column}"
        )

    target_mask = batch[target_column].notna()
    if is_start_target_column(target_column):
        if "unplanned_outage" not in batch.columns:
            raise RuntimeError(
                "Start-target modelling requires the anchor-state column "
                "'unplanned_outage'."
            )
        anchor_state = _coerce_binary_metadata_target(
            batch["unplanned_outage"],
            target_column="unplanned_outage",
        )
        target_mask &= anchor_state == 0
    if not bool(target_mask.all()):
        batch = batch.loc[target_mask].copy()

    stop_after_batch = False
    if limit is not None:
        if limit <= 0:
            raise ValueError("limit must be a positive integer.")
        remaining_rows = limit - loaded_target_rows
        if remaining_rows <= 0:
            return batch.iloc[0:0].copy(), loaded_target_rows, True
        if len(batch) > remaining_rows:
            batch = batch.head(remaining_rows).copy()
            stop_after_batch = True
        loaded_target_rows += len(batch)
        stop_after_batch = stop_after_batch or loaded_target_rows >= limit

    return batch, loaded_target_rows, stop_after_batch


def _filter_split_partition(
    batch: pd.DataFrame,
    *,
    split_timestamp: pd.Timestamp | None,
    split_partition: Literal["train", "test"] | None,
) -> pd.DataFrame:
    if split_partition is None:
        return batch
    if split_timestamp is None:
        raise ValueError("split_timestamp is required when split_partition is set.")
    if split_partition not in {"train", "test"}:
        raise ValueError("split_partition must be 'train' or 'test'.")
    if "timestamp" not in batch.columns:
        raise RuntimeError(
            "timestamp column is required for chronological split loading."
        )

    normalized_timestamp = _normalize_split_timestamp(split_timestamp)
    if split_partition == "train":
        split_mask = batch["timestamp"] < normalized_timestamp
    else:
        split_mask = batch["timestamp"] >= normalized_timestamp
    if bool(split_mask.all()):
        return batch
    return batch.loc[split_mask].copy()


def _coerce_row_group_timestamp_stat(
    value: object,
    *,
    timestamp_type: pa.DataType,
) -> pd.Timestamp | None:
    if isinstance(value, bytes):
        try:
            value = value.decode("utf-8")
        except UnicodeDecodeError:
            return None
    if isinstance(value, (int, np.integer)) and pa.types.is_timestamp(timestamp_type):
        timestamp = pd.to_datetime(
            int(value),
            unit=timestamp_type.unit,
            utc=True,
            errors="coerce",
        )
    else:
        timestamp = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(timestamp):
        return None
    return _normalize_split_timestamp(pd.Timestamp(timestamp))


def _timestamp_row_group_bounds(
    parquet_file: pq.ParquetFile,
) -> tuple[tuple[pd.Timestamp, pd.Timestamp], ...] | None:
    timestamp_index = parquet_file.schema_arrow.get_field_index("timestamp")
    if timestamp_index < 0:
        return None
    timestamp_type = parquet_file.schema_arrow.field(timestamp_index).type
    bounds: list[tuple[pd.Timestamp, pd.Timestamp]] = []
    for row_group_index in range(parquet_file.metadata.num_row_groups):
        column = parquet_file.metadata.row_group(row_group_index).column(
            timestamp_index
        )
        statistics = column.statistics
        if statistics is None or not statistics.has_min_max:
            return None
        minimum = _coerce_row_group_timestamp_stat(
            statistics.min,
            timestamp_type=timestamp_type,
        )
        maximum = _coerce_row_group_timestamp_stat(
            statistics.max,
            timestamp_type=timestamp_type,
        )
        if minimum is None or maximum is None or minimum > maximum:
            return None
        bounds.append((minimum, maximum))
    return tuple(bounds)


def _row_groups_for_split(
    parquet_file: pq.ParquetFile,
    *,
    split_timestamp: pd.Timestamp | None,
    split_partition: Literal["train", "test"] | None,
    ordered_by_timestamp: bool,
    limit: int | None,
) -> tuple[int, ...] | None:
    """Return safely pruned row groups, or ``None`` when all must be scanned."""

    if (
        not ordered_by_timestamp
        or split_timestamp is None
        or split_partition is None
    ):
        return None
    bounds = _timestamp_row_group_bounds(parquet_file)
    if bounds is None:
        return None
    cutoff = _normalize_split_timestamp(split_timestamp)
    if split_partition == "train":
        return tuple(
            row_group_index
            for row_group_index, (minimum, _) in enumerate(bounds)
            if minimum < cutoff
        )
    if split_partition == "test" and limit is None:
        return tuple(
            row_group_index
            for row_group_index, (_, maximum) in enumerate(bounds)
            if maximum >= cutoff
        )
    return None


def iter_outage_parquet_frame_batches(
    *,
    input_parquet: str | Path = DEFAULT_PARQUET_PATH,
    target_column: str = DEFAULT_TARGET_COLUMN,
    limit: int | None = None,
    batch_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
    include_all_targets: bool = True,
    allowed_feature_columns: Iterable[str] | None = None,
    split_timestamp: pd.Timestamp | None = None,
    split_partition: Literal["train", "test"] | None = None,
) -> Iterator[pd.DataFrame]:
    """Yield projected, model-ready Parquet batches without concatenating them."""

    if batch_rows <= 0:
        raise ValueError("batch_rows must be greater than 0.")
    if limit is not None and limit <= 0:
        raise ValueError("limit must be a positive integer.")
    if split_partition is not None:
        if split_timestamp is None:
            raise ValueError(
                "split_timestamp is required when split_partition is set."
            )
        if split_partition not in {"train", "test"}:
            raise ValueError("split_partition must be 'train' or 'test'.")

    input_path = _require_parquet_file(input_parquet)
    schema_columns = parquet_schema_columns(input_path)
    read_columns = _model_read_columns_from_parquet_schema(
        schema_columns,
        target_column,
        include_all_targets=include_all_targets,
        allowed_feature_columns=allowed_feature_columns,
    )
    if target_column not in read_columns:
        raise RuntimeError(
            f"Target column is missing from Parquet data: {target_column}"
        )

    ordered_by_timestamp = _cached_parquet_is_timestamp_ordered(input_path, limit)
    parquet_file = _open_parquet_file(input_path)
    try:
        row_groups = _row_groups_for_split(
            parquet_file,
            split_timestamp=split_timestamp,
            split_partition=split_partition,
            ordered_by_timestamp=ordered_by_timestamp,
            limit=limit,
        )
    finally:
        parquet_file.close()
    loaded_target_rows = 0
    loaded_source_rows = 0
    normalized_train_end = (
        _normalize_split_timestamp(split_timestamp)
        if ordered_by_timestamp
        and split_partition == "train"
        and split_timestamp is not None
        else None
    )

    for raw_batch in iter_parquet_frame_batches(
        input_path,
        columns=read_columns,
        batch_rows=batch_rows,
        row_groups=row_groups,
    ):
        loaded_source_rows += len(raw_batch)
        batch = optimize_frame_dtypes(raw_batch)
        batch, loaded_target_rows, stop_after_batch = _prepare_loaded_batch(
            batch,
            target_column,
            limit=limit,
            loaded_target_rows=loaded_target_rows,
        )
        reached_ordered_train_end = bool(
            normalized_train_end is not None
            and not batch.empty
            and bool((batch["timestamp"] >= normalized_train_end).any())
        )
        batch = _filter_split_partition(
            batch,
            split_timestamp=split_timestamp,
            split_partition=split_partition,
        )
        LOGGER.info("Loaded Parquet rows through %,d", loaded_source_rows)
        if not batch.empty:
            yield batch.reset_index(drop=True)
        if stop_after_batch or reached_ordered_train_end:
            break


def infer_outage_time_split_from_parquet(
    input_parquet: str | Path = DEFAULT_PARQUET_PATH,
    *,
    target_column: str = DEFAULT_TARGET_COLUMN,
    test_fraction: float = DEFAULT_TEST_FRACTION,
    limit: int | None = None,
    batch_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
) -> pd.Timestamp:
    """Return the chronological test-start timestamp from projected Parquet data."""

    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be between 0 and 1.")

    metadata = load_parquet_split_metadata(
        input_parquet,
        target_column=target_column,
        limit=limit,
        batch_rows=batch_rows,
    )
    timestamp_ns = metadata.get("timestamp_ns")
    if not isinstance(timestamp_ns, list) or len(timestamp_ns) < 2:
        raise RuntimeError(
            "At least two distinct timestamps are required for a chronological split."
        )
    cutoff_index = max(
        1, min(len(timestamp_ns) - 1, int(len(timestamp_ns) * (1.0 - test_fraction)))
    )
    return _normalize_split_timestamp(
        pd.Timestamp(int(timestamp_ns[cutoff_index]), unit="ns", tz="UTC")
    )


def infer_outage_time_validation_split_from_parquet(
    input_parquet: str | Path = DEFAULT_PARQUET_PATH,
    *,
    target_column: str = DEFAULT_TARGET_COLUMN,
    test_fraction: float = DEFAULT_TEST_FRACTION,
    validation_fraction: float = DEFAULT_TEST_FRACTION,
    limit: int | None = None,
    batch_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
) -> pd.Timestamp:
    """Return the validation-start timestamp inside the chronological train period."""

    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be between 0 and 1.")
    if not 0.0 < validation_fraction < 1.0:
        raise ValueError("validation_fraction must be between 0 and 1.")

    metadata = load_parquet_split_metadata(
        input_parquet,
        target_column=target_column,
        limit=limit,
        batch_rows=batch_rows,
    )
    timestamp_ns = metadata.get("timestamp_ns")
    if not isinstance(timestamp_ns, list) or len(timestamp_ns) < 2:
        raise RuntimeError(
            "At least two distinct timestamps are required for a chronological split."
        )
    train_cutoff = max(
        1, min(len(timestamp_ns) - 1, int(len(timestamp_ns) * (1.0 - test_fraction)))
    )
    if train_cutoff < 2:
        raise RuntimeError(
            "At least two distinct training timestamps are required for a "
            "chronological validation split."
        )
    validation_cutoff = max(
        1,
        min(train_cutoff - 1, int(train_cutoff * (1.0 - validation_fraction))),
    )
    return _normalize_split_timestamp(
        pd.Timestamp(int(timestamp_ns[validation_cutoff]), unit="ns", tz="UTC")
    )


def infer_outage_time_split_boundaries_from_parquet(
    input_parquet: str | Path = DEFAULT_PARQUET_PATH,
    *,
    target_column: str = DEFAULT_TARGET_COLUMN,
    boundary_fractions: Iterable[float],
    limit: int | None = None,
    batch_rows: int = DEFAULT_PARQUET_CHUNK_ROWS,
) -> dict[float, pd.Timestamp]:
    """Return chronological split-start timestamps for global fractions."""

    fractions = tuple(boundary_fractions)
    if not fractions:
        raise ValueError("boundary_fractions must contain at least one fraction.")
    invalid_fractions = [fraction for fraction in fractions if not 0.0 < fraction < 1.0]
    if invalid_fractions:
        raise ValueError(
            f"Boundary fractions must be between 0 and 1: {invalid_fractions}."
        )

    metadata = load_parquet_split_metadata(
        input_parquet,
        target_column=target_column,
        limit=limit,
        batch_rows=batch_rows,
    )
    timestamp_ns = metadata.get("timestamp_ns")
    if not isinstance(timestamp_ns, list) or len(timestamp_ns) < 2:
        raise RuntimeError(
            "At least two distinct timestamps are required for chronological split "
            "boundaries."
        )

    boundaries: dict[float, pd.Timestamp] = {}
    for fraction in fractions:
        cutoff_index = max(
            1, min(len(timestamp_ns) - 1, int(len(timestamp_ns) * fraction))
        )
        boundaries[fraction] = _normalize_split_timestamp(
            pd.Timestamp(int(timestamp_ns[cutoff_index]), unit="ns", tz="UTC")
        )
    if len(set(boundaries.values())) != len(boundaries):
        raise RuntimeError(
            "Chronological split boundaries are not distinct; increase the input "
            "limit or data range."
        )
    return boundaries
