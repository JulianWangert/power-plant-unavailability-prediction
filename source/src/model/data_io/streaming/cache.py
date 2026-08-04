"""Disk-backed caches for streamed model training and evaluation."""

from __future__ import annotations

import gc
import json
import logging
from bisect import bisect_right
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from numbers import Integral
from pathlib import Path
from typing import Literal
from uuid import uuid4

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from model.artifact_contract import (
    TRAINING_CACHE_CONTRACT_VERSION,
    contract_digest,
    input_file_signature,
    preprocessor_signature,
)
from model.data_io.parquet_io import resolve_project_path
from model.data_io.preprocessing import FeaturePreprocessor, coerce_target
from model.data_io.streaming.contracts import (
    CASE_CONTROL_NEGATIVES_PER_POSITIVE,
    CASE_CONTROL_SELECTION_RANDOM_STATE,
    StreamingArrayCache,
    StreamingSplit,
    StreamingSplitPlan,
    normalize_time_window_timestamp,
    serialize_streaming_split,
    serialize_streaming_split_plan,
)
from model.data_io.streaming.preprocessing import chunk_to_streaming_matrix
from model.data_io.streaming.runtime import (
    iter_sampled_streaming_partition_chunks,
    iter_streaming_time_window_chunks,
    update_feature_reservoir,
)

LOGGER = logging.getLogger(__name__)


def sample_memmap_rows(
    feature_path: Path,
    *,
    row_count: int,
    feature_count: int,
    max_rows: int,
    random_state: int = 42,
) -> np.ndarray:
    """Sample rows from a disk-backed Float32 feature matrix."""

    if max_rows <= 0:
        return np.empty((0, feature_count), dtype=np.float32)

    sample_count = min(row_count, max_rows)
    rng = np.random.default_rng(random_state)
    indexes = np.sort(rng.choice(row_count, size=sample_count, replace=False))
    feature_array = np.memmap(
        feature_path, dtype=np.float32, mode="r", shape=(row_count, feature_count)
    )
    sample = np.asarray(feature_array[indexes], dtype=np.float32)
    del feature_array
    return sample


def _streaming_train_array_cache_is_valid(
    *,
    feature_path: Path,
    target_path: Path,
    metadata_path: Path,
    row_count: int,
    expected_contract: Mapping[str, object],
) -> bool:
    feature_names = expected_contract.get("feature_names")
    if not isinstance(feature_names, list):
        return False
    feature_count = len(feature_names)
    expected_feature_bytes = row_count * feature_count * np.dtype(np.float32).itemsize
    if (
        not feature_path.exists()
        or not target_path.exists()
        or not metadata_path.exists()
    ):
        return False
    try:
        with metadata_path.open(encoding="utf-8") as file:
            metadata = json.load(file)
        target_array = np.load(target_path, mmap_mode="r")
        target_is_valid = target_array.shape == (
            row_count,
        ) and target_array.dtype == np.dtype(np.int32)
        del target_array
    except (OSError, ValueError, json.JSONDecodeError):
        return False

    return (
        target_is_valid
        and feature_path.stat().st_size == expected_feature_bytes
        and metadata.get("cache_contract_version") == TRAINING_CACHE_CONTRACT_VERSION
        and metadata.get("format") == "streaming_float32_arrays"
        and metadata.get("row_count") == row_count
        and metadata.get("contract") == dict(expected_contract)
    )


def build_training_cache_contract(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    train_limit: int | None,
    preprocessor: FeaturePreprocessor,
    sampling_strategy: str | None,
    class_count: int | None,
    feature_names: list[str],
    chunk_rows: int,
    selection_random_state: int = CASE_CONTROL_SELECTION_RANDOM_STATE,
) -> dict[str, object]:
    """Build the complete semantic identity of a streamed training cache."""

    return {
        "input_signature": input_file_signature(resolve_project_path(input_parquet)),
        "target_column": target_column,
        "split": serialize_streaming_split(split),
        "train_limit": train_limit,
        "sampling_strategy": sampling_strategy,
        "class_count": class_count,
        "row_selection": {
            "source_batch_rows": int(chunk_rows),
            "random_state": int(selection_random_state),
            "max_rows": None,
            "min_positive_rows": 0,
            "negatives_per_positive": CASE_CONTROL_NEGATIVES_PER_POSITIVE,
            "row_order": "canonical_source_order_v1",
        },
        "preprocessor_signature": preprocessor_signature(preprocessor),
        "feature_names": feature_names,
    }


def write_streaming_train_arrays(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None,
    row_count: int,
    preprocessor: FeaturePreprocessor,
    cache_dir: Path,
    sampling_strategy: str | None = None,
    class_count: int | None = None,
    feature_representation: Literal["native", "onehot"] = "native",
    selection_random_state: int = CASE_CONTROL_SELECTION_RANDOM_STATE,
) -> tuple[Path, Path]:
    """Write streamed train features and targets to disk-backed array files."""

    if feature_representation not in {"native", "onehot"}:
        raise ValueError("feature_representation must be 'native' or 'onehot'.")
    cache_dir.mkdir(parents=True, exist_ok=True)
    feature_names = (
        preprocessor.get_native_feature_names()
        if feature_representation == "native"
        else preprocessor.get_feature_names()
    )
    cache_contract = build_training_cache_contract(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        train_limit=train_limit,
        preprocessor=preprocessor,
        sampling_strategy=sampling_strategy,
        class_count=class_count,
        feature_names=feature_names,
        chunk_rows=chunk_rows,
        selection_random_state=selection_random_state,
    )
    cache_contract["feature_representation"] = feature_representation
    cache_key = contract_digest(cache_contract)[:16]
    feature_path = cache_dir / f"train_features.{cache_key}.float32.memmap"
    target_path = cache_dir / f"train_target.{cache_key}.int32.npy"
    metadata_path = cache_dir / f"train_arrays.{cache_key}.metadata.json"
    feature_count = len(feature_names)
    if _streaming_train_array_cache_is_valid(
        feature_path=feature_path,
        target_path=target_path,
        metadata_path=metadata_path,
        row_count=row_count,
        expected_contract=cache_contract,
    ):
        LOGGER.info("Reusing streaming train arrays from %s", cache_dir)
        return feature_path, target_path

    for path in (feature_path, target_path, metadata_path):
        if path.exists():
            path.unlink()

    feature_array = np.memmap(
        feature_path, dtype=np.float32, mode="w+", shape=(row_count, feature_count)
    )
    target_array = np.lib.format.open_memmap(
        target_path, dtype=np.int32, mode="w+", shape=(row_count,)
    )

    offset = 0
    for chunk in iter_sampled_streaming_partition_chunks(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition="train",
        chunk_rows=chunk_rows,
        partition_limit=train_limit,
        allowed_feature_columns=preprocessor.feature_columns,
        sampling_strategy=sampling_strategy,
        class_count=class_count,
        random_state=selection_random_state,
        sample_label="train cache",
    ):
        stop = offset + len(chunk)
        if stop > row_count:
            raise RuntimeError(
                "Streamed more train rows than counted in the first pass."
            )
        features = (
            chunk_to_streaming_matrix(chunk, preprocessor)
            if feature_representation == "native"
            else preprocessor.transform(chunk)
        )
        feature_array[offset:stop] = np.nan_to_num(
            np.asarray(features, dtype=np.float32),
            nan=0.0,
            posinf=0.0,
            neginf=0.0,
            copy=False,
        )
        target_array[offset:stop] = coerce_target(
            chunk, target_column=target_column
        ).astype(np.int32, copy=False)
        offset = stop
        del chunk, features
        gc.collect()

    if offset != row_count:
        raise RuntimeError(f"Streamed {offset} train rows, expected {row_count}.")
    feature_array.flush()
    target_array.flush()
    del feature_array, target_array
    with metadata_path.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "format": "streaming_float32_arrays",
                "cache_contract_version": TRAINING_CACHE_CONTRACT_VERSION,
                "row_count": row_count,
                "contract": cache_contract,
            },
            file,
            indent=2,
        )
    gc.collect()
    return feature_path, target_path


def _time_window_array_cache_is_valid(
    *,
    feature_path: Path,
    target_path: Path,
    metadata_path: Path,
    expected_contract: Mapping[str, object],
    feature_count: int,
) -> StreamingArrayCache | None:
    if (
        not feature_path.is_file()
        or not target_path.is_file()
        or not metadata_path.is_file()
    ):
        return None
    try:
        with metadata_path.open(encoding="utf-8") as file:
            metadata = json.load(file)
        row_count = int(metadata.get("row_count", 0))
    except (OSError, TypeError, ValueError, json.JSONDecodeError):
        return None
    if (
        row_count <= 0
        or metadata.get("cache_contract_version") != TRAINING_CACHE_CONTRACT_VERSION
        or metadata.get("format") != "streaming_time_window_arrays"
        or metadata.get("contract") != dict(expected_contract)
        or feature_path.stat().st_size
        != row_count * feature_count * np.dtype(np.float32).itemsize
        or target_path.stat().st_size != row_count * np.dtype(np.int32).itemsize
    ):
        return None
    return StreamingArrayCache(
        feature_path=feature_path,
        target_path=target_path,
        row_count=row_count,
        feature_count=feature_count,
    )


def write_streaming_time_window_arrays(
    *,
    input_parquet: str | Path,
    target_column: str,
    start_timestamp: pd.Timestamp,
    end_timestamp: pd.Timestamp,
    chunk_rows: int,
    preprocessor: FeaturePreprocessor,
    cache_dir: Path,
    purge_hours: int,
    source_row_limit: int | None,
    feature_representation: Literal["native", "onehot"] = "onehot",
) -> StreamingArrayCache:
    """Materialize one chronological window once for repeated disk-backed evaluation."""

    if feature_representation not in {"native", "onehot"}:
        raise ValueError("feature_representation must be 'native' or 'onehot'.")
    cache_dir.mkdir(parents=True, exist_ok=True)
    feature_names = (
        preprocessor.get_native_feature_names()
        if feature_representation == "native"
        else preprocessor.get_feature_names()
    )
    feature_count = len(feature_names)
    cache_contract = {
        "input_signature": input_file_signature(resolve_project_path(input_parquet)),
        "target_column": target_column,
        "start_timestamp": str(normalize_time_window_timestamp(start_timestamp)),
        "end_timestamp": str(normalize_time_window_timestamp(end_timestamp)),
        "purge_hours": int(purge_hours),
        "source_row_limit": source_row_limit,
        "preprocessor_signature": preprocessor_signature(preprocessor),
        "feature_names": feature_names,
        "feature_representation": feature_representation,
    }
    cache_key = contract_digest(cache_contract)[:16]
    feature_path = cache_dir / f"window_features.{cache_key}.float32.memmap"
    target_path = cache_dir / f"window_target.{cache_key}.int32.memmap"
    metadata_path = cache_dir / f"window_arrays.{cache_key}.metadata.json"
    cached = _time_window_array_cache_is_valid(
        feature_path=feature_path,
        target_path=target_path,
        metadata_path=metadata_path,
        expected_contract=cache_contract,
        feature_count=feature_count,
    )
    if cached is not None:
        LOGGER.info("Reusing streaming time-window arrays from %s", cache_dir)
        return cached

    for path in (feature_path, target_path, metadata_path):
        path.unlink(missing_ok=True)
    row_count = 0
    with feature_path.open("wb") as feature_file, target_path.open("wb") as target_file:
        for chunk in iter_streaming_time_window_chunks(
            input_parquet=input_parquet,
            target_column=target_column,
            start_timestamp=start_timestamp,
            end_timestamp=end_timestamp,
            chunk_rows=chunk_rows,
            allowed_feature_columns=preprocessor.feature_columns,
            purge_hours=purge_hours,
            source_row_limit=source_row_limit,
        ):
            features = (
                chunk_to_streaming_matrix(chunk, preprocessor)
                if feature_representation == "native"
                else preprocessor.transform(chunk)
            )
            features = np.nan_to_num(
                np.asarray(features, dtype=np.float32),
                nan=0.0,
                posinf=0.0,
                neginf=0.0,
                copy=False,
            )
            target = coerce_target(chunk, target_column=target_column).astype(
                np.int32, copy=False
            )
            features.tofile(feature_file)
            target.tofile(target_file)
            row_count += len(chunk)
            del chunk, features, target
    if row_count == 0:
        feature_path.unlink(missing_ok=True)
        target_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"No rows for '{target_column}' were found between {start_timestamp} and {end_timestamp}."
        )
    with metadata_path.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "format": "streaming_time_window_arrays",
                "cache_contract_version": TRAINING_CACHE_CONTRACT_VERSION,
                "row_count": row_count,
                "contract": cache_contract,
            },
            file,
            indent=2,
        )
    return StreamingArrayCache(
        feature_path=feature_path,
        target_path=target_path,
        row_count=row_count,
        feature_count=feature_count,
    )


DEFAULT_LIGHTGBM_PARQUET_ROW_GROUP_ROWS = 8_192
DEFAULT_LIGHTGBM_PARQUET_ROW_GROUP_CACHE_SIZE = 2
DEFAULT_LIGHTGBM_FEATURE_SAMPLE_RANDOM_STATE = 42
DEFAULT_LIGHTGBM_SELECTION_RANDOM_STATE = CASE_CONTROL_SELECTION_RANDOM_STATE
LIGHTGBM_PARQUET_COMPRESSION = "zstd"
LIGHTGBM_PARQUET_COMPRESSION_LEVEL = 1
LIGHTGBM_NATIVE_CACHE_CONTRACT_VERSION = 3
LIGHTGBM_TUNING_CACHE_CONTRACT_VERSION = 4


@dataclass(frozen=True)
class LightGBMNativeCache:
    """Committed files needed to train from a native LightGBM Dataset."""

    dataset_path: Path
    target_path: Path
    feature_sample_path: Path
    metadata_path: Path
    contract: Mapping[str, object]


def build_lightgbm_tuning_cache_contract(
    *,
    input_parquet: str | Path,
    target_column: str,
    split_plan: StreamingSplitPlan,
    chunk_rows: int,
    train_partition_limit: int | None,
    training_rows: int | None,
    search_validation_rows: int | None,
    confirmation_validation_rows: int | None,
    sampling_strategy: str,
    min_positive_rows: int,
    class_count: int,
    feature_columns: tuple[str, ...] | None,
    optuna_selection_contract: Mapping[str, object],
) -> dict[str, object]:
    """Build the semantic identity of reusable Optuna tuning frames."""

    row_caps = {
        "training_rows": training_rows,
        "search_validation_rows": search_validation_rows,
        "confirmation_validation_rows": confirmation_validation_rows,
    }
    for name, value in row_caps.items():
        if value is not None and value <= 0:
            raise ValueError(f"{name} must be positive when bounded.")
        if optuna_selection_contract.get(name) != value:
            raise ValueError(f"{name} does not match the Optuna selection contract.")

    return {
        "cache_representation": "lightgbm_optuna_frames_v4",
        "input_signature": input_file_signature(resolve_project_path(input_parquet)),
        "target_column": target_column,
        "split_plan": serialize_streaming_split_plan(split_plan),
        "chunk_rows": chunk_rows,
        "train_partition_limit": train_partition_limit,
        **row_caps,
        "sampling_strategy": sampling_strategy,
        "sampling_random_state": 42,
        "min_positive_rows": min_positive_rows,
        "class_count": class_count,
        "feature_columns": list(feature_columns) if feature_columns else None,
        "optuna_selection_contract": dict(optuna_selection_contract),
    }


def _lightgbm_tuning_cache_is_valid(
    *,
    train_path: Path,
    search_validation_path: Path,
    confirmation_validation_path: Path,
    metadata_path: Path,
    expected_contract: Mapping[str, object],
) -> dict[str, object] | None:
    required_paths = (
        train_path,
        search_validation_path,
        confirmation_validation_path,
        metadata_path,
    )
    if not all(path.is_file() for path in required_paths):
        return None
    try:
        with metadata_path.open(encoding="utf-8") as file:
            metadata = json.load(file)
        if not isinstance(metadata, dict):
            return None
        signatures_match = (
            metadata.get("train_signature") == input_file_signature(train_path)
            and metadata.get("search_validation_signature")
            == input_file_signature(search_validation_path)
            and metadata.get("confirmation_validation_signature")
            == input_file_signature(confirmation_validation_path)
        )
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    expected_selection_contract = expected_contract.get("optuna_selection_contract")
    if (
        metadata.get("cache_contract_version") != LIGHTGBM_TUNING_CACHE_CONTRACT_VERSION
        or metadata.get("format") != "lightgbm_optuna_frames"
        or metadata.get("contract") != dict(expected_contract)
        or metadata.get("optuna_selection_contract") != expected_selection_contract
        or not signatures_match
        or not _lightgbm_tuning_split_metadata_matches_contract(
            metadata.get("split_metadata"),
            expected_contract=expected_contract,
        )
    ):
        return None
    return metadata


def _lightgbm_tuning_split_metadata_matches_contract(
    split_metadata: object,
    *,
    expected_contract: Mapping[str, object],
) -> bool:
    if not isinstance(split_metadata, dict):
        return False
    expected_selection_contract = expected_contract.get("optuna_selection_contract")
    if not isinstance(expected_selection_contract, dict):
        return False
    recorded_selection_contracts = [
        split_metadata[key]
        for key in ("selection_contract", "optuna_selection_contract")
        if key in split_metadata
    ]
    if not recorded_selection_contracts or any(
        contract != expected_selection_contract
        for contract in recorded_selection_contracts
    ):
        return False
    expected_sampling_contract = expected_selection_contract.get(
        "tuning_sampling_contract"
    )
    return split_metadata.get("sampling_contract") == expected_sampling_contract


def _lightgbm_frame_class_counts(
    frame: pd.DataFrame,
    *,
    target_column: str,
) -> dict[str, int]:
    """Return JSON-stable target counts used to validate cached frames."""

    if target_column not in frame.columns:
        raise RuntimeError(
            f"LightGBM Optuna frame is missing target column '{target_column}'."
        )
    counts = frame[target_column].value_counts(dropna=False)
    return {
        str(value): int(count)
        for value, count in sorted(counts.items(), key=lambda item: str(item[0]))
    }


def _lightgbm_tuning_frame_matches_metadata(
    frame: pd.DataFrame,
    *,
    metadata: Mapping[str, object],
    frame_name: str,
    target_column: str,
) -> bool:
    try:
        class_counts = _lightgbm_frame_class_counts(
            frame,
            target_column=target_column,
        )
    except RuntimeError:
        return False
    return (
        len(frame) == metadata.get(f"{frame_name}_rows")
        and list(frame.columns) == metadata.get(f"{frame_name}_columns")
        and class_counts == metadata.get(f"{frame_name}_class_counts")
    )


def load_or_create_lightgbm_tuning_frames(
    *,
    cache_dir: Path,
    input_parquet: str | Path,
    target_column: str,
    split_plan: StreamingSplitPlan,
    chunk_rows: int,
    train_partition_limit: int | None,
    training_rows: int | None,
    search_validation_rows: int | None,
    confirmation_validation_rows: int | None,
    sampling_strategy: str,
    min_positive_rows: int,
    class_count: int,
    feature_columns: tuple[str, ...] | None,
    optuna_selection_contract: Mapping[str, object],
    frame_loader: Callable[
        [],
        tuple[
            pd.DataFrame,
            pd.DataFrame,
            pd.DataFrame,
            dict[str, object],
        ],
    ],
) -> tuple[
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    dict[str, object],
]:
    """Load reusable Optuna frames or materialize them through ``frame_loader``."""

    cache_contract = build_lightgbm_tuning_cache_contract(
        input_parquet=input_parquet,
        target_column=target_column,
        split_plan=split_plan,
        chunk_rows=chunk_rows,
        train_partition_limit=train_partition_limit,
        training_rows=training_rows,
        search_validation_rows=search_validation_rows,
        confirmation_validation_rows=confirmation_validation_rows,
        sampling_strategy=sampling_strategy,
        min_positive_rows=min_positive_rows,
        class_count=class_count,
        feature_columns=feature_columns,
        optuna_selection_contract=optuna_selection_contract,
    )
    cache_key = contract_digest(cache_contract)[:16]
    entry_dir = cache_dir / cache_key
    train_path = entry_dir / "train.parquet"
    search_validation_path = entry_dir / "search_validation.parquet"
    confirmation_validation_path = entry_dir / "confirmation_validation.parquet"
    metadata_path = entry_dir / "metadata.json"
    metadata = _lightgbm_tuning_cache_is_valid(
        train_path=train_path,
        search_validation_path=search_validation_path,
        confirmation_validation_path=confirmation_validation_path,
        metadata_path=metadata_path,
        expected_contract=cache_contract,
    )
    if metadata is not None:
        try:
            train_frame = pd.read_parquet(train_path)
            search_validation_frame = pd.read_parquet(search_validation_path)
            confirmation_validation_frame = pd.read_parquet(
                confirmation_validation_path
            )
        except (OSError, ValueError):
            metadata = None
        else:
            if (
                _lightgbm_tuning_frame_matches_metadata(
                    train_frame,
                    metadata=metadata,
                    frame_name="train",
                    target_column=target_column,
                )
                and _lightgbm_tuning_frame_matches_metadata(
                    search_validation_frame,
                    metadata=metadata,
                    frame_name="search_validation",
                    target_column=target_column,
                )
                and _lightgbm_tuning_frame_matches_metadata(
                    confirmation_validation_frame,
                    metadata=metadata,
                    frame_name="confirmation_validation",
                    target_column=target_column,
                )
            ):
                LOGGER.info("Reusing LightGBM Optuna frames from %s", entry_dir)
                return (
                    train_frame,
                    search_validation_frame,
                    confirmation_validation_frame,
                    dict(metadata["split_metadata"]),
                )

    entry_dir.mkdir(parents=True, exist_ok=True)
    metadata_path.unlink(missing_ok=True)
    (
        train_frame,
        search_validation_frame,
        confirmation_validation_frame,
        split_metadata,
    ) = frame_loader()
    if (
        train_frame.empty
        or search_validation_frame.empty
        or confirmation_validation_frame.empty
    ):
        raise RuntimeError("LightGBM Optuna cache requires non-empty frames.")
    if not _lightgbm_tuning_split_metadata_matches_contract(
        split_metadata,
        expected_contract=cache_contract,
    ):
        raise RuntimeError(
            "LightGBM Optuna split metadata does not match the tuning cache "
            "selection contract."
        )

    train_class_counts = _lightgbm_frame_class_counts(
        train_frame,
        target_column=target_column,
    )
    search_validation_class_counts = _lightgbm_frame_class_counts(
        search_validation_frame,
        target_column=target_column,
    )
    confirmation_validation_class_counts = _lightgbm_frame_class_counts(
        confirmation_validation_frame,
        target_column=target_column,
    )

    token = uuid4().hex
    temporary_train_path = entry_dir / f".train.{token}.parquet.tmp"
    temporary_search_validation_path = (
        entry_dir / f".search_validation.{token}.parquet.tmp"
    )
    temporary_confirmation_validation_path = (
        entry_dir / f".confirmation_validation.{token}.parquet.tmp"
    )
    temporary_metadata_path = entry_dir / f".metadata.{token}.json.tmp"
    temporary_paths = (
        temporary_train_path,
        temporary_search_validation_path,
        temporary_confirmation_validation_path,
        temporary_metadata_path,
    )
    try:
        train_frame.to_parquet(temporary_train_path, index=False)
        search_validation_frame.to_parquet(
            temporary_search_validation_path,
            index=False,
        )
        confirmation_validation_frame.to_parquet(
            temporary_confirmation_validation_path,
            index=False,
        )
        temporary_train_path.replace(train_path)
        temporary_search_validation_path.replace(search_validation_path)
        temporary_confirmation_validation_path.replace(confirmation_validation_path)
        with temporary_metadata_path.open("w", encoding="utf-8") as file:
            json.dump(
                {
                    "format": "lightgbm_optuna_frames",
                    "cache_contract_version": LIGHTGBM_TUNING_CACHE_CONTRACT_VERSION,
                    "contract": cache_contract,
                    "optuna_selection_contract": dict(optuna_selection_contract),
                    "train_rows": len(train_frame),
                    "search_validation_rows": len(search_validation_frame),
                    "confirmation_validation_rows": len(confirmation_validation_frame),
                    "train_columns": list(train_frame.columns),
                    "search_validation_columns": list(search_validation_frame.columns),
                    "confirmation_validation_columns": list(
                        confirmation_validation_frame.columns
                    ),
                    "train_class_counts": train_class_counts,
                    "search_validation_class_counts": (search_validation_class_counts),
                    "confirmation_validation_class_counts": (
                        confirmation_validation_class_counts
                    ),
                    "train_signature": input_file_signature(train_path),
                    "search_validation_signature": input_file_signature(
                        search_validation_path
                    ),
                    "confirmation_validation_signature": (
                        input_file_signature(confirmation_validation_path)
                    ),
                    "split_metadata": split_metadata,
                },
                file,
                indent=2,
            )
        temporary_metadata_path.replace(metadata_path)
    finally:
        for path in temporary_paths:
            path.unlink(missing_ok=True)
    return (
        train_frame,
        search_validation_frame,
        confirmation_validation_frame,
        split_metadata,
    )


class ParquetFeatureSequence:
    """Memory-bounded random and batched access to Float32 Parquet row groups."""

    def __init__(
        self,
        parquet_path: Path,
        *,
        feature_names: list[str],
        batch_size: int,
        row_group_cache_size: int,
        expected_row_count: int | None = None,
    ) -> None:
        if not feature_names:
            raise ValueError(
                "LightGBM Parquet input must contain at least one feature."
            )
        if len(feature_names) != len(set(feature_names)):
            raise ValueError("LightGBM Parquet feature names must be unique.")
        if batch_size <= 0:
            raise ValueError("batch_size must be greater than 0.")
        if row_group_cache_size <= 0:
            raise ValueError("row_group_cache_size must be greater than 0.")

        self.parquet_path = Path(parquet_path)
        self.feature_names = list(feature_names)
        self.batch_size = int(batch_size)
        self._row_group_cache_size = int(row_group_cache_size)
        self._parquet_file = pq.ParquetFile(self.parquet_path)
        schema = self._parquet_file.schema_arrow
        if schema.names != self.feature_names:
            self.close()
            raise RuntimeError(
                "Temporary LightGBM Parquet schema does not match the fixed feature "
                "order."
            )
        invalid_types = [
            field.name for field in schema if not pa.types.is_float32(field.type)
        ]
        if invalid_types:
            self.close()
            raise RuntimeError(
                "Temporary LightGBM Parquet contains non-Float32 features: "
                + ", ".join(invalid_types[:10])
            )

        row_group_counts = [
            self._parquet_file.metadata.row_group(index).num_rows
            for index in range(self._parquet_file.metadata.num_row_groups)
        ]
        self._row_group_ends = np.cumsum(row_group_counts, dtype=np.int64)
        self._row_count = int(self._parquet_file.metadata.num_rows)
        if expected_row_count is not None and self._row_count != expected_row_count:
            self.close()
            raise RuntimeError(
                "Temporary LightGBM Parquet row count does not match the streamed "
                f"selection: parquet={self._row_count}, expected={expected_row_count}."
            )
        self._cache: OrderedDict[int, np.ndarray] = OrderedDict()

    @property
    def row_group_count(self) -> int:
        return len(self._row_group_ends)

    def __len__(self) -> int:
        return self._row_count

    def _normalize_row_index(self, index: int) -> int:
        normalized = int(index)
        if normalized < 0:
            normalized += self._row_count
        if normalized < 0 or normalized >= self._row_count:
            raise IndexError(f"LightGBM Parquet row index out of range: {index}.")
        return normalized

    def _row_group_index(self, row_index: int) -> int:
        return bisect_right(self._row_group_ends, row_index)

    def read_row_group(self, row_group_index: int) -> np.ndarray:
        if row_group_index < 0 or row_group_index >= self.row_group_count:
            raise IndexError(
                f"LightGBM Parquet row-group index out of range: {row_group_index}."
            )
        cached = self._cache.get(row_group_index)
        if cached is not None:
            self._cache.move_to_end(row_group_index)
            return cached

        table = self._parquet_file.read_row_group(
            row_group_index,
            columns=self.feature_names,
            use_threads=False,
        )
        columns = [
            np.asarray(table.column(index).to_numpy(), dtype=np.float32)
            for index in range(table.num_columns)
        ]
        matrix = np.ascontiguousarray(np.column_stack(columns), dtype=np.float32)
        if matrix.shape != (table.num_rows, len(self.feature_names)):
            raise RuntimeError(
                "Temporary LightGBM Parquet row group has an invalid matrix shape."
            )
        self._cache[row_group_index] = matrix
        self._cache.move_to_end(row_group_index)
        while len(self._cache) > self._row_group_cache_size:
            self._cache.popitem(last=False)
        return matrix

    def _slice(self, index: slice) -> np.ndarray:
        start, stop, step = index.indices(self._row_count)
        if step != 1:
            return self[list(range(start, stop, step))]
        if stop <= start:
            return np.empty((0, len(self.feature_names)), dtype=np.float32)

        pieces: list[np.ndarray] = []
        row_group_index = self._row_group_index(start)
        while start < stop:
            row_group_start = (
                0
                if row_group_index == 0
                else int(self._row_group_ends[row_group_index - 1])
            )
            row_group_stop = int(self._row_group_ends[row_group_index])
            matrix = self.read_row_group(row_group_index)
            local_start = start - row_group_start
            local_stop = min(stop, row_group_stop) - row_group_start
            pieces.append(matrix[local_start:local_stop])
            start = min(stop, row_group_stop)
            row_group_index += 1
        if len(pieces) == 1:
            return pieces[0]
        return np.ascontiguousarray(np.concatenate(pieces, axis=0), dtype=np.float32)

    def __getitem__(self, index: int | slice | list[int]) -> np.ndarray:
        if isinstance(index, Integral):
            row_index = self._normalize_row_index(int(index))
            row_group_index = self._row_group_index(row_index)
            row_group_start = (
                0
                if row_group_index == 0
                else int(self._row_group_ends[row_group_index - 1])
            )
            return np.array(
                self.read_row_group(row_group_index)[row_index - row_group_start],
                dtype=np.float64,
                copy=True,
            )
        if isinstance(index, slice):
            return self._slice(index)
        if isinstance(index, list):
            if not index:
                return np.empty((0, len(self.feature_names)), dtype=np.float32)
            return np.stack([self[row_index] for row_index in index]).astype(
                np.float32, copy=False
            )
        raise TypeError(
            "LightGBM Parquet sequence index must be an integer, slice, or list; "
            f"got {type(index).__name__}."
        )

    def close(self) -> None:
        self._cache.clear()
        parquet_file = getattr(self, "_parquet_file", None)
        if parquet_file is not None:
            parquet_file.close()
            self._parquet_file = None


def make_lightgbm_parquet_sequence(
    lightgbm_module: object,
    parquet_path: Path,
    *,
    feature_names: list[str],
    batch_size: int,
    row_group_cache_size: int,
    expected_row_count: int,
) -> object:
    """Return a LightGBM Sequence backed by bounded Parquet row-group reads."""

    sequence_base = getattr(lightgbm_module, "Sequence", None)
    if not isinstance(sequence_base, type):
        raise ImportError("The installed lightgbm package does not expose Sequence.")

    class _LightGBMParquetSequence(sequence_base):
        def __init__(self) -> None:
            self._reader = ParquetFeatureSequence(
                parquet_path,
                feature_names=feature_names,
                batch_size=batch_size,
                row_group_cache_size=row_group_cache_size,
                expected_row_count=expected_row_count,
            )
            self.batch_size = self._reader.batch_size

        def __len__(self) -> int:
            return len(self._reader)

        def __getitem__(self, index: int | slice | list[int]) -> np.ndarray:
            return self._reader[index]

        def close(self) -> None:
            self._reader.close()

    return _LightGBMParquetSequence()


def _write_parquet_feature_rows(
    writer: pq.ParquetWriter,
    features: np.ndarray,
    *,
    feature_names: list[str],
) -> None:
    arrays = [
        pa.array(features[:, index], type=pa.float32(), from_pandas=True)
        for index in range(features.shape[1])
    ]
    writer.write_table(pa.Table.from_arrays(arrays, names=feature_names))


def _lightgbm_native_cache_is_valid(
    *,
    dataset_path: Path,
    target_path: Path,
    feature_sample_path: Path,
    metadata_path: Path,
    row_count: int,
    feature_count: int,
    feature_sample_rows: int,
    expected_contract: Mapping[str, object],
) -> bool:
    if not all(
        path.is_file()
        for path in (dataset_path, target_path, feature_sample_path, metadata_path)
    ):
        return False
    try:
        with metadata_path.open(encoding="utf-8") as file:
            metadata = json.load(file)
        target_array = np.load(target_path, mmap_mode="r")
        feature_sample = np.load(feature_sample_path, mmap_mode="r")
        target_is_valid = target_array.shape == (
            row_count,
        ) and target_array.dtype == np.dtype(np.int32)
        feature_sample_is_valid = feature_sample.shape == (
            min(row_count, feature_sample_rows),
            feature_count,
        ) and feature_sample.dtype == np.dtype(np.float32)
        del target_array, feature_sample
        dataset_signature = input_file_signature(dataset_path)
        target_signature = input_file_signature(target_path)
        feature_sample_signature = input_file_signature(feature_sample_path)
    except (EOFError, OSError, ValueError, json.JSONDecodeError):
        return False
    return (
        target_is_valid
        and feature_sample_is_valid
        and dataset_path.stat().st_size > 0
        and metadata.get("cache_contract_version")
        == LIGHTGBM_NATIVE_CACHE_CONTRACT_VERSION
        and metadata.get("format") == "lightgbm_native_binary"
        and metadata.get("row_count") == row_count
        and metadata.get("contract") == dict(expected_contract)
        and metadata.get("dataset_signature") == dataset_signature
        and metadata.get("target_signature") == target_signature
        and metadata.get("feature_sample_signature") == feature_sample_signature
    )


def write_streaming_train_lightgbm_binary(
    *,
    lightgbm_module: object,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None,
    row_count: int,
    preprocessor: FeaturePreprocessor,
    cache_dir: Path,
    dataset_params: Mapping[str, object],
    feature_sample_rows: int,
    sampling_strategy: str | None = None,
    class_count: int | None = None,
    row_group_rows: int = DEFAULT_LIGHTGBM_PARQUET_ROW_GROUP_ROWS,
    row_group_cache_size: int = DEFAULT_LIGHTGBM_PARQUET_ROW_GROUP_CACHE_SIZE,
    feature_sample_random_state: int = DEFAULT_LIGHTGBM_FEATURE_SAMPLE_RANDOM_STATE,
    selection_random_state: int = DEFAULT_LIGHTGBM_SELECTION_RANDOM_STATE,
) -> LightGBMNativeCache:
    """Build an atomic native Dataset through a temporary Parquet Sequence."""

    if row_count <= 0:
        raise ValueError("row_count must be greater than 0.")
    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be greater than 0.")
    if row_group_rows <= 0:
        raise ValueError("row_group_rows must be greater than 0.")
    if row_group_cache_size <= 0:
        raise ValueError("row_group_cache_size must be greater than 0.")
    if feature_sample_rows < 0:
        raise ValueError("feature_sample_rows must be non-negative.")

    cache_dir.mkdir(parents=True, exist_ok=True)
    feature_names = preprocessor.get_native_feature_names()
    if not feature_names:
        raise RuntimeError("LightGBM training requires at least one feature.")
    categorical_feature_indexes = list(
        range(
            len(preprocessor.numeric_feature_columns),
            len(preprocessor.numeric_feature_columns)
            + len(preprocessor.categorical_feature_columns),
        )
    )
    cache_contract = build_training_cache_contract(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        train_limit=train_limit,
        preprocessor=preprocessor,
        sampling_strategy=sampling_strategy,
        class_count=class_count,
        feature_names=feature_names,
        chunk_rows=chunk_rows,
        selection_random_state=selection_random_state,
    )
    cache_contract.update(
        {
            "cache_representation": "lightgbm_native_binary_v3",
            "categorical_feature_indexes": categorical_feature_indexes,
            "lightgbm_version": str(getattr(lightgbm_module, "__version__", "unknown")),
            "dataset_params": dict(dataset_params),
            "temporary_parquet": {
                "compression": LIGHTGBM_PARQUET_COMPRESSION,
                "compression_level": LIGHTGBM_PARQUET_COMPRESSION_LEVEL,
                "row_group_rows": row_group_rows,
                "row_group_cache_size": row_group_cache_size,
            },
            "feature_sample": {
                "max_rows": feature_sample_rows,
                "random_state": feature_sample_random_state,
            },
        }
    )
    cache_key = contract_digest(cache_contract)[:16]
    dataset_path = cache_dir / f"train.{cache_key}.lightgbm.bin"
    target_path = cache_dir / f"train_target.{cache_key}.int32.npy"
    feature_sample_path = cache_dir / f"train_feature_sample.{cache_key}.float32.npy"
    metadata_path = cache_dir / f"train.{cache_key}.lightgbm.metadata.json"
    cache = LightGBMNativeCache(
        dataset_path=dataset_path,
        target_path=target_path,
        feature_sample_path=feature_sample_path,
        metadata_path=metadata_path,
        contract=cache_contract,
    )
    if _lightgbm_native_cache_is_valid(
        dataset_path=dataset_path,
        target_path=target_path,
        feature_sample_path=feature_sample_path,
        metadata_path=metadata_path,
        row_count=row_count,
        feature_count=len(feature_names),
        feature_sample_rows=feature_sample_rows,
        expected_contract=cache_contract,
    ):
        LOGGER.info("Reusing native LightGBM Dataset from %s", cache_dir)
        return cache

    temporary_parquet_path = cache_dir / f".train.{cache_key}.features.parquet.tmp"
    temporary_dataset_path = dataset_path.with_suffix(f"{dataset_path.suffix}.tmp")
    temporary_target_path = target_path.with_suffix(f"{target_path.suffix}.tmp")
    temporary_feature_sample_path = feature_sample_path.with_suffix(
        f"{feature_sample_path.suffix}.tmp"
    )
    temporary_metadata_path = metadata_path.with_suffix(f"{metadata_path.suffix}.tmp")
    temporary_paths = (
        temporary_parquet_path,
        temporary_dataset_path,
        temporary_target_path,
        temporary_feature_sample_path,
        temporary_metadata_path,
    )
    for path in temporary_paths:
        path.unlink(missing_ok=True)
    metadata_path.unlink(missing_ok=True)

    target_array: np.memmap | None = None
    parquet_writer: pq.ParquetWriter | None = None
    parquet_sequence: object | None = None
    try:
        schema = pa.schema(
            [pa.field(feature_name, pa.float32()) for feature_name in feature_names]
        )
        parquet_writer = pq.ParquetWriter(
            temporary_parquet_path,
            schema,
            compression=LIGHTGBM_PARQUET_COMPRESSION,
            compression_level=LIGHTGBM_PARQUET_COMPRESSION_LEVEL,
            use_dictionary=False,
            write_statistics=True,
        )
        target_array = np.lib.format.open_memmap(
            temporary_target_path,
            dtype=np.int32,
            mode="w+",
            shape=(row_count,),
        )
        feature_buffer = np.empty(
            (row_group_rows, len(feature_names)), dtype=np.float32
        )
        buffered_rows = 0
        offset = 0
        feature_sample: np.ndarray | None = None
        feature_sample_fill = 0
        feature_sample_seen = 0
        feature_sample_rng = np.random.default_rng(feature_sample_random_state)
        for chunk in iter_sampled_streaming_partition_chunks(
            input_parquet=input_parquet,
            target_column=target_column,
            split=split,
            split_partition="train",
            chunk_rows=chunk_rows,
            partition_limit=train_limit,
            include_all_targets=False,
            allowed_feature_columns=preprocessor.feature_columns,
            sampling_strategy=sampling_strategy,
            class_count=class_count,
            random_state=selection_random_state,
            sample_label="LightGBM native Dataset cache",
        ):
            # Case-control reservoir sampling consumes one RNG stream for both
            # classes. Keep the source batch size identical to the preprocessing
            # pass so its selected row set is identical, then bound only the
            # transformed matrices written to temporary Parquet.
            for chunk_offset in range(0, len(chunk), row_group_rows):
                bounded_chunk = chunk.iloc[chunk_offset : chunk_offset + row_group_rows]
                stop = offset + len(bounded_chunk)
                if stop > row_count:
                    raise RuntimeError(
                        "Streamed more train rows than counted in the preprocessing "
                        "pass."
                    )
                features = np.asarray(
                    chunk_to_streaming_matrix(bounded_chunk, preprocessor),
                    dtype=np.float32,
                )
                if features.shape != (len(bounded_chunk), len(feature_names)):
                    raise RuntimeError(
                        "Streamed LightGBM feature shape does not match the fitted "
                        "preprocessor contract."
                    )
                target = coerce_target(
                    bounded_chunk, target_column=target_column
                ).astype(np.int32, copy=False)
                target_array[offset:stop] = target
                feature_sample, feature_sample_fill, feature_sample_seen = (
                    update_feature_reservoir(
                        feature_sample,
                        feature_sample_fill,
                        feature_sample_seen,
                        features,
                        max_rows=feature_sample_rows,
                        rng=feature_sample_rng,
                    )
                )

                source_offset = 0
                while source_offset < len(features):
                    copied_rows = min(
                        row_group_rows - buffered_rows,
                        len(features) - source_offset,
                    )
                    feature_buffer[buffered_rows : buffered_rows + copied_rows] = (
                        features[source_offset : source_offset + copied_rows]
                    )
                    buffered_rows += copied_rows
                    source_offset += copied_rows
                    if buffered_rows == row_group_rows:
                        _write_parquet_feature_rows(
                            parquet_writer,
                            feature_buffer,
                            feature_names=feature_names,
                        )
                        buffered_rows = 0
                offset = stop
                del bounded_chunk, features, target
            del chunk
            gc.collect()

        if offset != row_count:
            raise RuntimeError(f"Streamed {offset} train rows, expected {row_count}.")
        if buffered_rows:
            _write_parquet_feature_rows(
                parquet_writer,
                feature_buffer[:buffered_rows],
                feature_names=feature_names,
            )
        parquet_writer.close()
        parquet_writer = None
        target_array.flush()
        del target_array
        target_array = None
        del feature_buffer

        if feature_sample is None:
            persisted_feature_sample = np.empty(
                (0, len(feature_names)), dtype=np.float32
            )
        else:
            persisted_feature_sample = np.asarray(
                feature_sample[:feature_sample_fill], dtype=np.float32
            )
        expected_feature_sample_rows = min(row_count, feature_sample_rows)
        if persisted_feature_sample.shape != (
            expected_feature_sample_rows,
            len(feature_names),
        ):
            raise RuntimeError(
                "LightGBM feature reservoir does not match its cache contract: "
                f"sample={persisted_feature_sample.shape}, "
                f"expected=({expected_feature_sample_rows}, {len(feature_names)})."
            )
        with temporary_feature_sample_path.open("wb") as file:
            np.save(file, persisted_feature_sample, allow_pickle=False)

        target = np.load(temporary_target_path, mmap_mode="r")
        parquet_sequence = make_lightgbm_parquet_sequence(
            lightgbm_module,
            temporary_parquet_path,
            feature_names=feature_names,
            batch_size=row_group_rows,
            row_group_cache_size=row_group_cache_size,
            expected_row_count=row_count,
        )
        dataset = lightgbm_module.Dataset(
            parquet_sequence,
            label=target,
            feature_name=feature_names,
            categorical_feature=categorical_feature_indexes,
            params=dict(dataset_params),
            free_raw_data=True,
        )
        dataset.construct()
        if dataset.num_data() != row_count:
            raise RuntimeError(
                "Native LightGBM Dataset row count does not match the cache contract: "
                f"dataset={dataset.num_data()}, expected={row_count}."
            )
        if dataset.num_feature() != len(feature_names):
            raise RuntimeError(
                "Native LightGBM Dataset feature count does not match the cache "
                f"contract: dataset={dataset.num_feature()}, "
                f"expected={len(feature_names)}."
            )
        parquet_sequence.close()
        parquet_sequence = None
        dataset.save_binary(temporary_dataset_path)
        del dataset, target, persisted_feature_sample, feature_sample
        gc.collect()
        if (
            not temporary_dataset_path.is_file()
            or temporary_dataset_path.stat().st_size <= 0
        ):
            raise RuntimeError("LightGBM did not create a non-empty native Dataset.")

        temporary_dataset_path.replace(dataset_path)
        temporary_target_path.replace(target_path)
        temporary_feature_sample_path.replace(feature_sample_path)
        with temporary_metadata_path.open("w", encoding="utf-8") as file:
            json.dump(
                {
                    "format": "lightgbm_native_binary",
                    "cache_contract_version": LIGHTGBM_NATIVE_CACHE_CONTRACT_VERSION,
                    "row_count": row_count,
                    "contract": cache_contract,
                    "dataset_signature": input_file_signature(dataset_path),
                    "target_signature": input_file_signature(target_path),
                    "feature_sample_signature": input_file_signature(
                        feature_sample_path
                    ),
                },
                file,
                indent=2,
            )
        temporary_metadata_path.replace(metadata_path)
    except BaseException:
        if parquet_sequence is not None:
            parquet_sequence.close()
        if parquet_writer is not None:
            parquet_writer.close()
        if target_array is not None:
            del target_array
        gc.collect()
        for path in temporary_paths:
            path.unlink(missing_ok=True)
        raise
    finally:
        temporary_parquet_path.unlink(missing_ok=True)
    gc.collect()
    return cache
