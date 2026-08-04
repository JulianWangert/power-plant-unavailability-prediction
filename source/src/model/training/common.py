"""Shared information-set metadata and artifact-path helpers for model training."""

from __future__ import annotations

from collections.abc import Mapping
from hashlib import blake2b
import json
import os
from pathlib import Path

from model.data_io.feature_sets import (
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CHOICES,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_SMARD,
    excluded_feature_columns_for_header,
    get_model_feature_set,
)
from model.data_io.contracts import (
    DEFAULT_INFORMATION_SET,
    RESOURCE_GROUP_ID_COLUMN,
    validate_information_set,
)
from model.data_io.parquet_io import parquet_schema_columns
from model.data_io.streaming.contracts import (
    SPLIT_STRATEGY_TIME,
)
from model.output_paths import (
    ModelRunLayout,
    model_cache_dir,
    model_run_layout,
    shared_model_cache_dir,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
MODEL_CACHE_ROOT_ENV = "MODEL_CACHE_ROOT"
MODEL_CACHE_DIR_NAME = "cache"


def resolve_model_run_name(
    model_type: str,
    *,
    baseline_name: str,
    paired_baseline_name: str,
    smard_name: str,
) -> str:
    """Resolve the artifact namespace for one fixed model profile."""

    if model_type not in MODEL_TYPE_CHOICES:
        valid_values = ", ".join(MODEL_TYPE_CHOICES)
        raise ValueError(f"model_type must be one of: {valid_values}.")
    return {
        MODEL_TYPE_BASELINE: baseline_name,
        MODEL_TYPE_PAIRED_BASELINE: paired_baseline_name,
        MODEL_TYPE_SMARD: smard_name,
    }[model_type]


def output_dir_for_information_set(information_set: str) -> Path:
    """Return the isolated artifact root for one information set."""

    return MODEL_OUTPUT_ROOT / validate_information_set(information_set)


def model_cache_root(
    *,
    project_root: Path = PROJECT_ROOT,
    environment: Mapping[str, str] | None = None,
) -> Path:
    """Return the dedicated cache root beside durable model artifacts.

    Args:
        project_root: Project root used to resolve relative configuration and
            the default ``outputs/model`` location.
        environment: Optional environment mapping. Process environment values
            are used when no explicit mapping is supplied.
    """

    selected_environment = os.environ if environment is None else environment
    selected_project_root = Path(project_root)
    configured_root = selected_environment.get(MODEL_CACHE_ROOT_ENV, "").strip()
    if configured_root:
        candidate = Path(configured_root)
        return (
            candidate
            if candidate.is_absolute()
            else selected_project_root / candidate
        )

    model_output_root = (
        MODEL_OUTPUT_ROOT
        if selected_project_root == PROJECT_ROOT
        else selected_project_root / "outputs" / "model"
    )

    integrated_cache_dir = model_output_root / MODEL_CACHE_DIR_NAME
    if integrated_cache_dir.is_dir():
        return integrated_cache_dir.resolve()
    return integrated_cache_dir


def streaming_statistics_cache_dir(
    input_parquet: str | Path,
    *,
    namespace: str,
) -> Path:
    """Return one shared statistics-cache namespace for a physical dataset."""

    source_path = Path(input_parquet)
    if not source_path.is_absolute():
        source_path = PROJECT_ROOT / source_path
    resolved_path = source_path.resolve()
    path_digest = blake2b(
        str(resolved_path).encode("utf-8"), digest_size=10
    ).hexdigest()
    return (
        model_cache_root()
        / "shared_statistics"
        / namespace
        / f"{resolved_path.stem}-{path_digest}"
    )


def information_set_exclusions_from_parquet(
    input_parquet: str | Path,
    *,
    information_set: str,
    model_type: str = MODEL_TYPE_BASELINE,
) -> tuple[str, ...]:
    """Validate a source header against the fixed feature profile."""

    source_columns = parquet_schema_columns(input_parquet)
    if (
        get_model_feature_set(information_set, model_type).requires_smard_rows
        and RESOURCE_GROUP_ID_COLUMN not in source_columns
    ):
        raise RuntimeError(
            f"Parquet input for model_type='{model_type}' is missing required "
            "non-feature "
            f"split metadata column '{RESOURCE_GROUP_ID_COLUMN}'. Re-export the "
            "current SMARD model view."
        )
    return excluded_feature_columns_for_header(
        source_columns,
        information_set=information_set,
        model_type=model_type,
    )


def save_information_set_metadata(
    output_dir: Path,
    *,
    information_set: str,
    model_type: str = MODEL_TYPE_BASELINE,
    excluded_columns: tuple[str, ...],
) -> dict[str, object]:
    """Persist the exact feature definition for one information-set/model run."""

    feature_set = get_model_feature_set(information_set, model_type)
    metadata: dict[str, object] = {
        "information_set": validate_information_set(information_set),
        "model_type": model_type,
        "fixed_feature_count": len(feature_set.feature_columns),
        "fixed_feature_columns": list(feature_set.feature_columns),
        "excluded_source_column_count": len(excluded_columns),
        "excluded_source_columns": list(excluded_columns),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "information_set.json").open("w", encoding="utf-8") as file:
        json.dump(metadata, file, indent=2)
    return metadata


def target_run_layout(
    target_column: str,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    run_label: str | None = None,
    *,
    model_family: str,
    model_profile: str,
    optuna: bool = False,
    information_set: str = DEFAULT_INFORMATION_SET,
) -> ModelRunLayout:
    """Return the complete canonical layout for one target run."""

    return model_run_layout(
        output_dir_for_information_set(information_set),
        model_family=model_family,
        model_profile=model_profile,
        target_column=target_column,
        split_strategy=split_strategy,
        run_label=run_label,
        optuna=optuna,
    )


def target_model_path(
    target_column: str,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    run_label: str | None = None,
    *,
    model_family: str,
    model_profile: str,
    filename: str,
    optuna: bool = False,
    information_set: str = DEFAULT_INFORMATION_SET,
) -> Path:
    """Return the model artifact path for one target run."""

    return target_run_layout(
        target_column,
        split_strategy,
        run_label,
        model_family=model_family,
        model_profile=model_profile,
        optuna=optuna,
        information_set=information_set,
    ).model_path(filename)


def streaming_cache_dir(
    target_column: str,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    *,
    model_family: str,
    model_profile: str,
    run_label: str | None = None,
    optuna: bool = False,
    information_set: str = DEFAULT_INFORMATION_SET,
) -> Path:
    """Return a cache directory with the same identity as its fitted run."""

    return model_cache_dir(
        model_cache_root() / validate_information_set(information_set),
        model_family=model_family,
        model_profile=model_profile,
        target_column=target_column,
        split_strategy=split_strategy,
        run_label=run_label,
        optuna=optuna,
    )


def shared_streaming_cache_dir(
    target_column: str,
    split_strategy: str = SPLIT_STRATEGY_TIME,
    *,
    model_family: str,
    model_profile: str,
    cache_scope: str,
    information_set: str = DEFAULT_INFORMATION_SET,
) -> Path:
    """Return a run-independent cache scope for streamed model data."""

    return shared_model_cache_dir(
        model_cache_root() / validate_information_set(information_set),
        model_family=model_family,
        model_profile=model_profile,
        target_column=target_column,
        split_strategy=split_strategy,
        cache_scope=cache_scope,
    )
