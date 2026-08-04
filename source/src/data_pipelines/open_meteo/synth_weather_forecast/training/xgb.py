"""Train the XGBoost synthetic-weather models from Parquet.

Architecture:
- one XGBoost regressor per continuous error target
- one XGBoost classifier per categorical forecast target
- GPU/CUDA support
- inference-available numeric Parquet features, excluding keys, forecasts, and targets
- time features are expected to be present in the Parquet input
- chronological 70/15/15 split over complete Europe/Berlin local-date groups
- daily weather-code classification at one row per resource and local date
- SHAP + Feature Importance
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gc
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
import json
import os
import platform
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
)
from sklearn.preprocessing import LabelEncoder

from data_pipelines.open_meteo.synth_weather_forecast.weather_schema import (
    CATEGORICAL_TARGET_COLUMNS,
    CATEGORICAL_WEATHER_COLUMNS,
    DAILY_MODEL_TARGET_COLUMNS,
    ERROR_TARGET_COLUMNS,
    INTEGER_WEATHER_COLUMNS,
    MODEL_TARGET_COLUMNS,
    MODELLED_WEATHER_COLUMNS,
    OPEN_METEO_KEY_COLUMNS,
    OPEN_METEO_WEATHER_COLUMNS,
    VALID_ERROR_TARGET_COLUMNS,
)

PROJECT_ROOT = Path(__file__).resolve().parents[5]

PARQUET_DIR = (
    PROJECT_ROOT
    / "outputs"
    / "data_pipelines"
    / "open_meteo"
    / "synth_weather_forecast"
    / "training"
)

ARTIFACT_DIR = PROJECT_ROOT / "outputs" / "model" / "open_meteo_synth_weather_forecast"

DEFAULT_INPUT_PARQUET = PARQUET_DIR / "forecast_error_features.parquet"


MODEL_PATH = ARTIFACT_DIR / "xgb_weather_error_models.joblib"

MODEL_COMPONENT_DIR = ARTIFACT_DIR / "xgb_weather_error_model_components"

FEATURE_IMPORTANCE_PATH = ARTIFACT_DIR / "feature_importance.png"

SHAP_SUMMARY_PATH = ARTIFACT_DIR / "shap_summary.png"
SHAP_SUMMARY_MAX_DISPLAY = 20
SHAP_SAMPLE_RANDOM_STATE = 42
SHAP_CATEGORICAL_FEATURE_COLUMNS = (
    *(f"real_{column}" for column in CATEGORICAL_WEATHER_COLUMNS),
    "resource_eic_encoded",
)

TEST_METRICS_CSV_PATH = ARTIFACT_DIR / "test_metrics.csv"
TEST_METRICS_JSON_PATH = ARTIFACT_DIR / "test_metrics.json"

METRICS_SCHEMA_VERSION = 3
TRAINING_METRIC_COLUMNS = (
    "target",
    "task_type",
    "evaluation_grain",
    "test_rows",
    "mae",
    "rmse",
    "accuracy",
    "balanced_accuracy",
    "macro_f1",
    "class_count",
    "best_iteration",
    "training_device",
    "evaluation_device",
)

DEFAULT_DEVICE = "cuda"
DEFAULT_N_ESTIMATORS = 1000
DEFAULT_MAX_DEPTH = 4
DEFAULT_LEARNING_RATE = 0.02
DEFAULT_EARLY_STOPPING_ROUNDS = 100
DEFAULT_MAX_BIN = 64
DEFAULT_MAX_DELTA_STEP = 1.0
DEFAULT_SHAP_SAMPLE_SIZE = 0
DEFAULT_ROW_GROUP_BATCH_SIZE = 16
TRAIN_FRACTION = 0.70
VALIDATION_FRACTION = 0.15
LOCAL_TIMEZONE = "Europe/Berlin"
RESOURCE_HOUR_GRAIN = "resource_hour"
RESOURCE_LOCAL_DATE_GRAIN = "resource_local_date"
MIN_TRAIN_ROWS_PER_TARGET = 2
MIN_VALIDATION_ROWS_PER_TARGET = 1
MIN_TEST_ROWS_PER_TARGET = 1
RUNTIME_PACKAGES = (
    "joblib",
    "numpy",
    "pandas",
    "pyarrow",
    "scikit-learn",
    "xgboost",
)


PARQUET_TIME_FEATURE_COLUMNS = (
    "hour",
    "day_of_year",
    "month",
    "hour_sin",
    "hour_cos",
    "doy_sin",
    "doy_cos",
    "month_sin",
    "month_cos",
)
ROLLING_FEATURE_SUFFIXES = (
    "lag_1h",
    "lag_3h",
    "lag_6h",
    "lag_24h",
    "delta_1h",
    "delta_24h",
    "avg_24h",
    "avg_7d",
    "avg_14d",
    "min_24h",
    "max_24h",
    "range_24h",
    "std_24h",
)
ROLLING_WEATHER_COLUMNS = tuple(
    column
    for column in OPEN_METEO_WEATHER_COLUMNS
    if column not in INTEGER_WEATHER_COLUMNS
)
REAL_WEATHER_INPUT_COLUMNS = tuple(
    f"real_{column}" for column in OPEN_METEO_WEATHER_COLUMNS
)
FORECAST_WEATHER_INPUT_COLUMNS = tuple(
    f"forecast_{column}" for column in OPEN_METEO_WEATHER_COLUMNS
)
ROLLING_MODEL_FEATURE_COLUMNS = tuple(
    f"real_{column}_{suffix}"
    for column in ROLLING_WEATHER_COLUMNS
    for suffix in ROLLING_FEATURE_SUFFIXES
)
TRAINING_TARGET_COLUMNS = MODEL_TARGET_COLUMNS
TARGET_GRAIN_BY_COLUMN: dict[str, str] = {
    target: (
        RESOURCE_LOCAL_DATE_GRAIN
        if target in DAILY_MODEL_TARGET_COLUMNS
        else RESOURCE_HOUR_GRAIN
    )
    for target in TRAINING_TARGET_COLUMNS
}
RAW_MODEL_FEATURE_COLUMNS = (
    *REAL_WEATHER_INPUT_COLUMNS,
    *PARQUET_TIME_FEATURE_COLUMNS,
    *ROLLING_MODEL_FEATURE_COLUMNS,
)
MODEL_FEATURE_COLUMNS = (
    *RAW_MODEL_FEATURE_COLUMNS,
    "resource_eic_encoded",
    "resource_eic_freq",
)
TRAINING_INPUT_COLUMNS = (
    "timestamp",
    "date",
    "resource_eic",
    *REAL_WEATHER_INPUT_COLUMNS,
    *FORECAST_WEATHER_INPUT_COLUMNS,
    *VALID_ERROR_TARGET_COLUMNS,
    *PARQUET_TIME_FEATURE_COLUMNS,
    *ROLLING_MODEL_FEATURE_COLUMNS,
)


def _resolve_path(path_value: str) -> Path:
    candidate = Path(path_value)

    if candidate.is_absolute():
        return candidate

    return PROJECT_ROOT / candidate


def _partial_model_path(model_path: Path) -> Path:
    return model_path.parent / f"{model_path.stem}.partial{model_path.suffix}"


def configure_device_environment(device: str) -> None:
    """Configure accelerator visibility before importing XGBoost."""
    if device != "cpu":
        return

    for variable in (
        "CUDA_VISIBLE_DEVICES",
        "HIP_VISIBLE_DEVICES",
        "ROCR_VISIBLE_DEVICES",
        "GPU_DEVICE_ORDINAL",
    ):
        os.environ[variable] = ""

    print("CPU mode: GPU devices hidden before importing XGBoost.")


def _file_state(path: Path) -> tuple[int, int]:
    stat = path.stat()
    return int(stat.st_size), int(stat.st_mtime_ns)


def _stable_file_signature(
    path: Path,
    *,
    expected_state: tuple[int, int] | None = None,
) -> dict[str, int | str]:
    """Return a full SHA-256 signature and reject concurrent file changes."""

    resolved = path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Training artifact does not exist: {resolved}")

    state_before = _file_state(resolved)
    if expected_state is not None and state_before != expected_state:
        raise RuntimeError(f"Training artifact changed before hashing: {resolved}")

    digest = sha256()
    with resolved.open("rb") as file:
        for chunk in iter(lambda: file.read(8 * 1024 * 1024), b""):
            digest.update(chunk)

    state_after = _file_state(resolved)
    if state_after != state_before:
        raise RuntimeError(f"Training artifact changed while hashing: {resolved}")

    size_bytes, mtime_ns = state_after
    return {
        "path": str(resolved),
        "size_bytes": size_bytes,
        "mtime_ns": mtime_ns,
        "sha256": digest.hexdigest(),
    }


def _assert_signature_state(signature: dict[str, int | str]) -> None:
    path = Path(str(signature["path"]))
    expected_state = (int(signature["size_bytes"]), int(signature["mtime_ns"]))
    if _file_state(path) != expected_state:
        raise RuntimeError(f"Training artifact changed during model fitting: {path}")


def _runtime_versions() -> dict[str, str]:
    versions = {
        "python": platform.python_version(),
        "platform": platform.platform(),
    }
    for package in RUNTIME_PACKAGES:
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = "not-installed"
    return versions


def clear_stale_test_metrics(output_dir: Path) -> None:
    """Remove metrics that no longer describe a newly starting training run."""

    output_dir.mkdir(parents=True, exist_ok=True)
    for name in (TEST_METRICS_CSV_PATH.name, TEST_METRICS_JSON_PATH.name):
        output_path = output_dir / name
        output_path.unlink(missing_ok=True)
        output_path.with_suffix(f"{output_path.suffix}.tmp").unlink(missing_ok=True)


def _write_test_metrics_outputs(
    metrics_frame: pd.DataFrame,
    payload: dict[str, object],
    output_dir: Path,
) -> tuple[Path, Path]:
    """Atomically publish CSV first and JSON last as the completion marker."""

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / TEST_METRICS_CSV_PATH.name
    json_path = output_dir / TEST_METRICS_JSON_PATH.name
    csv_temporary_path = csv_path.with_suffix(f"{csv_path.suffix}.tmp")
    json_temporary_path = json_path.with_suffix(f"{json_path.suffix}.tmp")
    clear_stale_test_metrics(output_dir)

    try:
        metrics_frame.to_csv(
            csv_temporary_path,
            index=False,
            float_format="%.17g",
        )
        with json_temporary_path.open("w", encoding="utf-8") as file:
            json.dump(
                payload,
                file,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )
            file.write("\n")
        csv_temporary_path.replace(csv_path)
        json_temporary_path.replace(json_path)
    except Exception:
        csv_temporary_path.unlink(missing_ok=True)
        json_temporary_path.unlink(missing_ok=True)
        csv_path.unlink(missing_ok=True)
        json_path.unlink(missing_ok=True)
        raise

    return csv_path, json_path


def persist_training_test_metrics(
    metrics_frame: pd.DataFrame,
    *,
    input_signature: dict[str, int | str],
    model_path: Path,
    model_paths: dict[str, str],
    output_dir: Path,
    split_contract: dict[str, Any],
    test_partition: dict[str, int | str],
    feature_cols: list[str],
    device: str,
    training_parameters: dict[str, object],
) -> dict[str, object]:
    """Persist metrics computed directly on this run's untouched test block."""

    expected_columns = list(TRAINING_METRIC_COLUMNS)
    if metrics_frame.columns.tolist() != expected_columns:
        raise ValueError(
            "Unexpected training metrics schema: "
            f"expected={expected_columns}, found={metrics_frame.columns.tolist()}."
        )
    expected_targets = list(model_paths)
    if expected_targets != list(TRAINING_TARGET_COLUMNS):
        raise ValueError(
            "Saved components do not match the full weather target contract."
        )
    if metrics_frame["target"].tolist() != expected_targets:
        raise ValueError("Training metrics do not match the saved component order.")
    if metrics_frame["target"].duplicated().any():
        raise ValueError("Training metrics contain duplicate targets.")
    if (metrics_frame["test_rows"] <= 0).any():
        raise ValueError("Training metrics contain an empty test partition.")
    expected_task_types = {
        **{target: "regression" for target in ERROR_TARGET_COLUMNS},
        **{target: "classification" for target in CATEGORICAL_TARGET_COLUMNS},
    }
    actual_task_types = dict(
        zip(metrics_frame["target"], metrics_frame["task_type"], strict=True)
    )
    if actual_task_types != {
        target: expected_task_types[target] for target in expected_targets
    }:
        raise ValueError("Training metrics contain an invalid target task type.")
    actual_grains = dict(
        zip(metrics_frame["target"], metrics_frame["evaluation_grain"], strict=True)
    )
    if actual_grains != {
        target: TARGET_GRAIN_BY_COLUMN[target] for target in expected_targets
    }:
        raise ValueError("Training metrics contain an invalid target evaluation grain.")

    regression_rows = metrics_frame["task_type"].eq("regression")
    classification_rows = metrics_frame["task_type"].eq("classification")
    if not np.isfinite(
        metrics_frame.loc[regression_rows, ["mae", "rmse"]].to_numpy(dtype=float)
    ).all():
        raise ValueError("Regression metrics contain non-finite values.")
    if not metrics_frame.loc[
        regression_rows,
        ["accuracy", "balanced_accuracy", "macro_f1", "class_count"],
    ].isna().all().all():
        raise ValueError("Regression metrics contain classification values.")
    if not np.isfinite(
        metrics_frame.loc[
            classification_rows,
            ["accuracy", "balanced_accuracy", "macro_f1", "class_count"],
        ].to_numpy(dtype=float)
    ).all():
        raise ValueError("Classification metrics contain non-finite values.")
    if not metrics_frame.loc[classification_rows, ["mae", "rmse"]].isna().all().all():
        raise ValueError("Classification metrics contain regression values.")
    if (metrics_frame.loc[classification_rows, "class_count"] < 2).any():
        raise ValueError("Classification metrics contain fewer than two classes.")
    configured_devices = set(metrics_frame["training_device"]) | set(
        metrics_frame["evaluation_device"]
    )
    if configured_devices != {device}:
        raise ValueError(
            "Training metrics device metadata does not match the configured device."
        )

    _assert_signature_state(input_signature)
    model_signature = _stable_file_signature(model_path)
    component_records = []
    metric_records = []
    for row in metrics_frame.to_dict(orient="records"):
        target = str(row["target"])
        best_iteration = int(row["best_iteration"])
        optional_metrics = {
            name: None if pd.isna(row[name]) else float(row[name])
            for name in (
                "mae",
                "rmse",
                "accuracy",
                "balanced_accuracy",
                "macro_f1",
            )
        }
        metric_records.append(
            {
                "target": target,
                "task_type": str(row["task_type"]),
                "evaluation_grain": str(row["evaluation_grain"]),
                "test_rows": int(row["test_rows"]),
                **optional_metrics,
                "class_count": (
                    None if pd.isna(row["class_count"]) else int(row["class_count"])
                ),
                "best_iteration": best_iteration,
                "training_device": str(row["training_device"]),
                "evaluation_device": str(row["evaluation_device"]),
            }
        )
        component_records.append(
            {
                "target": target,
                "signature": _stable_file_signature(
                    model_path.parent / model_paths[target]
                ),
                "best_iteration": best_iteration,
            }
        )

    payload: dict[str, object] = {
        "schema_version": METRICS_SCHEMA_VERSION,
        "status": "complete",
        "evaluation_kind": "training_run_untouched_test",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "retrained": True,
        "metric_definitions": {
            "mae": (
                "regression mean absolute error on finite labels in the untouched "
                "test block"
            ),
            "rmse": "regression root mean squared error on the same test rows",
            "accuracy": (
                "classification accuracy on finite labels in the untouched test block"
            ),
            "balanced_accuracy": (
                "classification mean recall across observed test classes"
            ),
            "macro_f1": (
                "classification unweighted mean F1 across observed test classes"
            ),
        },
        "input_parquet": input_signature,
        "model_bundle": model_signature,
        "split_contract": split_contract,
        "split_contract_source": "current_training_run",
        "test_partition": test_partition,
        "target_count": len(metric_records),
        "feature_count": len(feature_cols),
        "runtime": _runtime_versions(),
        "training_parameters": training_parameters,
        "components": component_records,
        "metrics": metric_records,
    }

    csv_path, json_path = _write_test_metrics_outputs(
        metrics_frame,
        payload,
        output_dir,
    )
    print(f"Metrics CSV saved: {csv_path}")
    print(f"Metrics JSON saved: {json_path}")
    return payload


def release_process_memory() -> None:
    """Return freed heap pages to the OS when running on glibc."""
    gc.collect()

    if sys.platform != "linux":
        return

    try:
        import ctypes

        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (AttributeError, OSError):
        return


def optimize_frame_dtypes(frame: pd.DataFrame) -> pd.DataFrame:
    """Downcast numeric columns after reading a Parquet row-group batch."""
    for column in frame.columns:
        if pd.api.types.is_float_dtype(frame[column]):
            frame[column] = frame[column].astype(np.float32)
        elif pd.api.types.is_integer_dtype(frame[column]):
            frame[column] = pd.to_numeric(
                frame[column],
                downcast="integer",
            )

    return frame


def load_feature_frame(
    input_path: Path,
    row_group_batch_size: int,
) -> pd.DataFrame:
    """Load feature frame."""
    if not input_path.exists():
        raise FileNotFoundError(f"Parquet file not found: {input_path.resolve()}")

    if row_group_batch_size <= 0:
        raise ValueError("--row-group-batch-size must be greater than 0.")

    import pyarrow.parquet as pq

    parquet_file = pq.ParquetFile(input_path)
    chunks = []

    for start_index in range(
        0,
        parquet_file.metadata.num_row_groups,
        row_group_batch_size,
    ):
        stop_index = min(
            start_index + row_group_batch_size,
            parquet_file.metadata.num_row_groups,
        )
        row_groups = list(range(start_index, stop_index))
        table = parquet_file.read_row_groups(row_groups)
        chunk = table.to_pandas()
        chunk = optimize_frame_dtypes(chunk)
        chunks.append(chunk)
        print(
            "Loaded row groups "
            f"{start_index + 1}-{stop_index}/"
            f"{parquet_file.metadata.num_row_groups}"
        )
        del table
        release_process_memory()

    if not chunks:
        return parquet_file.read().to_pandas()
    result = pd.concat(chunks, ignore_index=True)
    del chunks
    release_process_memory()

    return result


def validate_input_frame(dataframe: pd.DataFrame) -> None:
    """Require the exact documented forecast-error feature-view schema."""
    if dataframe.empty:
        raise ValueError(
            "Training feature Parquet is empty; XGBoost training cannot continue."
        )
    actual_columns = tuple(str(column) for column in dataframe.columns)
    duplicate_columns = sorted(
        {column for column in actual_columns if actual_columns.count(column) > 1}
    )
    if duplicate_columns:
        raise ValueError(
            f"Training input contains duplicate columns: {duplicate_columns}."
        )

    expected_columns = set(TRAINING_INPUT_COLUMNS)
    missing_columns = [
        column for column in TRAINING_INPUT_COLUMNS if column not in actual_columns
    ]
    unexpected_columns = [
        column for column in actual_columns if column not in expected_columns
    ]
    if missing_columns or unexpected_columns:
        raise ValueError(
            "Training input schema does not match "
            "open_meteo.forecast_error_features: "
            f"missing={missing_columns}, unexpected={unexpected_columns}."
        )


def build_feature_sets(
    frame: pd.DataFrame,
) -> tuple[
    pd.DataFrame,
    pd.DataFrame,
    list[str],
    list[str],
    LabelEncoder,
    dict[str, int],
]:
    """Fit train-only resource encodings and build training feature/target matrices."""
    validate_input_frame(frame)
    target_cols = list(TRAINING_TARGET_COLUMNS)

    label_encoder = LabelEncoder()

    combined_eic = frame["resource_eic"].astype(str)

    label_encoder.fit(combined_eic)

    freq_map = combined_eic.value_counts().to_dict()

    encoded_feature_cols = list(MODEL_FEATURE_COLUMNS)
    x_frame, y_frame = transform_feature_sets(
        frame,
        encoded_feature_cols,
        target_cols,
        label_encoder,
        freq_map,
    )

    return (
        x_frame,
        y_frame,
        target_cols,
        encoded_feature_cols,
        label_encoder,
        freq_map,
    )


def transform_feature_sets(
    frame: pd.DataFrame,
    feature_cols: list[str],
    target_cols: list[str],
    label_encoder: LabelEncoder,
    resource_eic_freq_map: dict[str, int],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply the train-fitted feature contract to any chronological partition."""

    base_feature_cols = [
        column
        for column in feature_cols
        if column not in {"resource_eic_encoded", "resource_eic_freq"}
    ]
    x_frame = frame[base_feature_cols].copy()
    resource_values = frame["resource_eic"].astype(str)
    class_map = {
        str(class_name): index
        for index, class_name in enumerate(label_encoder.classes_)
    }
    x_frame["resource_eic_encoded"] = resource_values.map(
        lambda value: class_map.get(value, -1)
    )
    x_frame["resource_eic_freq"] = resource_values.map(
        lambda value: resource_eic_freq_map.get(value, 0)
    )
    x_frame = x_frame[feature_cols].replace([np.inf, -np.inf], np.nan)
    x_frame = x_frame.astype(np.float32)

    y_frame = frame[target_cols].copy()
    y_frame = y_frame.replace([np.inf, -np.inf], np.nan).astype(np.float32)
    return x_frame, y_frame


def build_resource_day_keys(
    frame: pd.DataFrame,
    *,
    context: str,
) -> pd.DataFrame:
    """Build validated resource/local-date keys from timestamped weather rows."""

    missing_columns = sorted(set(OPEN_METEO_KEY_COLUMNS).difference(frame.columns))
    if missing_columns:
        raise ValueError(
            f"{context} lacks resource-day key columns: {missing_columns}."
        )
    if not frame.index.is_unique:
        raise ValueError(f"{context} requires a unique row index.")
    if frame["resource_eic"].isna().any():
        raise ValueError(f"{context} contains null resource_eic values.")

    timestamps = pd.to_datetime(frame["timestamp"], utc=True, errors="raise")
    dates = pd.to_datetime(frame["date"], errors="raise").dt.date
    local_dates = timestamps.dt.tz_convert(LOCAL_TIMEZONE).dt.date
    date_mismatch = dates.ne(local_dates)
    if date_mismatch.any():
        examples = frame.loc[
            date_mismatch,
            ["resource_eic", "date", "timestamp"],
        ].head(5)
        raise ValueError(
            f"{context} contains date values that do not match timestamp in "
            f"{LOCAL_TIMEZONE}: {examples.to_dict(orient='records')}."
        )

    return pd.DataFrame(
        {
            "resource_eic": frame["resource_eic"].astype(str),
            "local_date": local_dates,
            "timestamp_utc": timestamps,
        },
        index=frame.index,
    )


def collapse_resource_day_target_partition(
    x_partition: pd.DataFrame,
    y_partition: pd.DataFrame,
    partition_frame: pd.DataFrame,
    target: str,
    *,
    partition_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Collapse a repeated daily target to one deterministic resource-day row."""

    if target not in y_partition.columns:
        raise KeyError(f"Target column is missing from {partition_name}: {target}.")
    if not (
        x_partition.index.equals(y_partition.index)
        and x_partition.index.equals(partition_frame.index)
    ):
        raise ValueError(
            f"Daily target inputs have misaligned row indices in {partition_name}."
        )

    keys = build_resource_day_keys(
        partition_frame,
        context=f"{partition_name} partition",
    )
    target_values = y_partition[target]
    grouped_target = pd.DataFrame(
        {
            "resource_eic": keys["resource_eic"],
            "local_date": keys["local_date"],
            "target": target_values,
        },
        index=keys.index,
    )
    distinct_counts = grouped_target.groupby(
        ["resource_eic", "local_date"],
        sort=False,
        dropna=False,
    )["target"].nunique(dropna=False)
    conflicting_groups = distinct_counts.loc[distinct_counts > 1]
    if not conflicting_groups.empty:
        examples = [
            {"resource_eic": resource_eic, "date": local_date.isoformat()}
            for resource_eic, local_date in conflicting_groups.index[:5]
        ]
        raise ValueError(
            f"Target {target} contains conflicting values within "
            f"resource-day groups in {partition_name}: {examples}."
        )

    representative_indices = (
        keys.sort_values(
            ["local_date", "resource_eic", "timestamp_utc"],
            kind="mergesort",
        )
        .drop_duplicates(["resource_eic", "local_date"], keep="first")
        .index
    )
    daily_x = x_partition.loc[representative_indices].reset_index(drop=True)
    daily_y = y_partition.loc[representative_indices, [target]].reset_index(drop=True)
    return daily_x, daily_y


def build_time_split(
    frame: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Split complete local dates into chronological train/validation/test sets."""

    keys = build_resource_day_keys(frame, context="training input")
    unique_local_dates = pd.Index(keys["local_date"].drop_duplicates()).sort_values()
    if len(unique_local_dates) < 3:
        raise ValueError(
            "At least three Europe/Berlin local dates are required for "
            "train/validation/test splitting."
        )

    train_stop = max(1, int(len(unique_local_dates) * TRAIN_FRACTION))
    validation_stop = max(
        train_stop + 1,
        int(len(unique_local_dates) * (TRAIN_FRACTION + VALIDATION_FRACTION)),
    )
    if validation_stop >= len(unique_local_dates):
        train_stop = len(unique_local_dates) - 2
        validation_stop = len(unique_local_dates) - 1

    validation_local_date = unique_local_dates[train_stop]
    test_local_date = unique_local_dates[validation_stop]
    local_dates = keys["local_date"]
    train_frame = frame.loc[local_dates < validation_local_date].copy()
    validation_frame = frame.loc[
        (local_dates >= validation_local_date) & (local_dates < test_local_date)
    ].copy()
    test_frame = frame.loc[local_dates >= test_local_date].copy()
    if train_frame.empty or validation_frame.empty or test_frame.empty:
        raise ValueError(
            "Chronological train/validation/test split produced an empty partition."
        )

    validation_cutoff = pd.Timestamp(
        validation_local_date,
        tz=LOCAL_TIMEZONE,
    ).tz_convert("UTC")
    test_cutoff = pd.Timestamp(test_local_date, tz=LOCAL_TIMEZONE).tz_convert("UTC")
    split_contract: dict[str, Any] = {
        "strategy": "europe_berlin_local_date_70_15_15",
        "timezone": LOCAL_TIMEZONE,
        "validation_cutoff": validation_cutoff.isoformat(),
        "test_cutoff": test_cutoff.isoformat(),
        "validation_local_date": validation_local_date.isoformat(),
        "test_local_date": test_local_date.isoformat(),
        "train_unique_local_dates": train_stop,
        "validation_unique_local_dates": validation_stop - train_stop,
        "test_unique_local_dates": len(unique_local_dates) - validation_stop,
        "train_rows": len(train_frame),
        "validation_rows": len(validation_frame),
        "test_rows": len(test_frame),
    }
    return train_frame, validation_frame, test_frame, split_contract


def build_model_bundle(
    *,
    model_paths: dict[str, str],
    feature_cols: list[str],
    target_cols: list[str],
    label_encoder: LabelEncoder,
    resource_eic_freq_map: dict[str, int],
    categorical_label_encoders: dict[str, LabelEncoder],
    split_contract: dict[str, Any],
    is_partial: bool,
) -> dict[str, Any]:
    """Build model bundle."""
    return {
        "model_paths": model_paths,
        "feature_columns": feature_cols,
        "target_columns": target_cols,
        "trained_target_columns": list(model_paths),
        "label_encoder": label_encoder,
        "resource_eic_freq_map": resource_eic_freq_map,
        "categorical_label_encoders": categorical_label_encoders,
        "split_contract": split_contract,
        "parquet_time_feature_columns": list(PARQUET_TIME_FEATURE_COLUMNS),
        "modelled_weather_columns": list(MODELLED_WEATHER_COLUMNS),
        "categorical_target_columns": list(CATEGORICAL_TARGET_COLUMNS),
        "daily_target_columns": list(DAILY_MODEL_TARGET_COLUMNS),
        "target_grains": TARGET_GRAIN_BY_COLUMN.copy(),
        "daily_target_timezone": LOCAL_TIMEZONE,
        "daily_representative_row": "earliest_utc_timestamp_within_resource_local_date",
        "partial": is_partial,
    }


def _remove_superseded_training_artifacts(
    *,
    component_dir: Path,
    model_paths: dict[str, str],
    partial_model_path: Path,
) -> None:
    referenced_components = {
        (component_dir.parent / relative_path).resolve()
        for relative_path in model_paths.values()
    }
    for component_path in component_dir.glob("*.joblib"):
        if component_path.resolve() not in referenced_components:
            component_path.unlink()
    partial_model_path.unlink(missing_ok=True)


def filter_finite_target_partition(
    x_partition: pd.DataFrame,
    y_partition: pd.DataFrame,
    target: str,
    *,
    partition_name: str,
    minimum_rows: int,
) -> tuple[pd.DataFrame, pd.Series]:
    """Remove invalid labels for one target and reject unusable split partitions."""

    labels = y_partition[target]
    finite_mask = np.isfinite(labels.to_numpy(dtype=np.float64, copy=False))
    filtered_x = x_partition.loc[finite_mask]
    filtered_y = labels.loc[finite_mask]
    if len(filtered_y) < minimum_rows:
        raise ValueError(
            f"Target {target} has insufficient finite labels in {partition_name}: "
            f"required={minimum_rows}, found={len(filtered_y)}."
        )
    return filtered_x, filtered_y


def filter_categorical_target_partition(
    x_partition: pd.DataFrame,
    y_partition: pd.DataFrame,
    target: str,
    *,
    partition_name: str,
    minimum_rows: int,
    known_classes: np.ndarray | None = None,
) -> tuple[pd.DataFrame, pd.Series]:
    """Return finite integer labels and enforce train-known validation classes."""

    filtered_x, filtered_y = filter_finite_target_partition(
        x_partition,
        y_partition,
        target,
        partition_name=partition_name,
        minimum_rows=minimum_rows,
    )
    numeric_labels = filtered_y.to_numpy(dtype=np.float64, copy=False)
    rounded_labels = np.rint(numeric_labels)
    if not np.array_equal(numeric_labels, rounded_labels):
        raise ValueError(
            f"Categorical target {target} contains non-integer labels in "
            f"{partition_name}."
        )

    categorical_labels = pd.Series(
        rounded_labels.astype(np.int32),
        index=filtered_y.index,
        name=target,
    )
    if known_classes is not None:
        known_mask = categorical_labels.isin(known_classes)
        if not known_mask.all():
            unknown_classes = sorted(
                int(value) for value in categorical_labels.loc[~known_mask].unique()
            )
            raise ValueError(
                f"Categorical target {target} contains classes absent from train "
                f"in {partition_name}: {unknown_classes}."
            )

    return filtered_x, categorical_labels


def train_model(
    x_train: pd.DataFrame,
    y_train: pd.DataFrame,
    x_validation: pd.DataFrame,
    y_validation: pd.DataFrame,
    x_test: pd.DataFrame,
    y_test: pd.DataFrame,
    target_cols: list[str],
    feature_cols: list[str],
    label_encoder: LabelEncoder,
    resource_eic_freq_map: dict[str, int],
    split_contract: dict[str, Any],
    *,
    train_partition_frame: pd.DataFrame | None = None,
    validation_partition_frame: pd.DataFrame | None = None,
    test_partition_frame: pd.DataFrame | None = None,
    device: str,
    n_estimators: int,
    max_depth: int,
    learning_rate: float,
    early_stopping_rounds: int,
    max_bin: int,
    max_delta_step: float,
    component_dir: Path,
    partial_model_path: Path,
) -> tuple[
    dict[str, str],
    dict[str, LabelEncoder],
    pd.DataFrame,
    list[pd.DataFrame],
]:
    """Train one regressor or classifier for every configured weather target."""
    import joblib
    from xgboost import XGBClassifier, XGBRegressor

    component_dir.mkdir(parents=True, exist_ok=True)
    model_paths: dict[str, str] = {}
    categorical_label_encoders: dict[str, LabelEncoder] = {}
    metrics: list[dict[str, object]] = []
    importance_frames: list[pd.DataFrame] = []

    for target in target_cols:
        print(f"\nTraining target: {target}")

        target_source_x_train = x_train
        target_source_y_train = y_train
        target_source_x_validation = x_validation
        target_source_y_validation = y_validation
        target_source_x_test = x_test
        target_source_y_test = y_test
        if TARGET_GRAIN_BY_COLUMN[target] == RESOURCE_LOCAL_DATE_GRAIN:
            partition_frames = (
                train_partition_frame,
                validation_partition_frame,
                test_partition_frame,
            )
            if any(frame is None for frame in partition_frames):
                raise ValueError(
                    f"Daily target {target} requires raw partition keys for "
                    "resource-day aggregation."
                )
            target_source_x_train, target_source_y_train = (
                collapse_resource_day_target_partition(
                    x_train,
                    y_train,
                    train_partition_frame,
                    target,
                    partition_name="train",
                )
            )
            target_source_x_validation, target_source_y_validation = (
                collapse_resource_day_target_partition(
                    x_validation,
                    y_validation,
                    validation_partition_frame,
                    target,
                    partition_name="validation",
                )
            )
            target_source_x_test, target_source_y_test = (
                collapse_resource_day_target_partition(
                    x_test,
                    y_test,
                    test_partition_frame,
                    target,
                    partition_name="test",
                )
            )

        if target in CATEGORICAL_TARGET_COLUMNS:
            target_x_train, target_y_train = filter_categorical_target_partition(
                target_source_x_train,
                target_source_y_train,
                target,
                partition_name="train",
                minimum_rows=MIN_TRAIN_ROWS_PER_TARGET,
            )
            target_label_encoder = LabelEncoder()
            encoded_y_train = target_label_encoder.fit_transform(target_y_train)
            class_count = len(target_label_encoder.classes_)
            if class_count < 2:
                raise ValueError(
                    f"Categorical target {target} requires at least two train classes; "
                    f"found={class_count}."
                )

            target_x_validation, target_y_validation = (
                filter_categorical_target_partition(
                    target_source_x_validation,
                    target_source_y_validation,
                    target,
                    partition_name="validation",
                    minimum_rows=MIN_VALIDATION_ROWS_PER_TARGET,
                    known_classes=target_label_encoder.classes_,
                )
            )
            encoded_y_validation = target_label_encoder.transform(
                target_y_validation
            )
            target_x_test, target_y_test = filter_categorical_target_partition(
                target_source_x_test,
                target_source_y_test,
                target,
                partition_name="test",
                minimum_rows=MIN_TEST_ROWS_PER_TARGET,
            )
            classifier_parameters: dict[str, object] = {
                "n_estimators": n_estimators,
                "max_depth": max_depth,
                "learning_rate": learning_rate,
                "subsample": 0.8,
                "colsample_bytree": 0.8,
                "tree_method": "hist",
                "device": device,
                "max_bin": max_bin,
                "max_delta_step": max_delta_step,
                "random_state": 42,
                "early_stopping_rounds": early_stopping_rounds,
            }
            if class_count == 2:
                classifier_parameters.update(
                    objective="binary:logistic",
                    eval_metric="logloss",
                )
            else:
                classifier_parameters.update(
                    objective="multi:softprob",
                    eval_metric="mlogloss",
                    num_class=class_count,
                )
            model = XGBClassifier(**classifier_parameters)
            model.fit(
                target_x_train,
                encoded_y_train,
                eval_set=[(target_x_validation, encoded_y_validation)],
                verbose=200,
            )
            encoded_predictions = np.asarray(model.predict(target_x_test))
            if not np.isfinite(encoded_predictions).all():
                raise ValueError(
                    f"Non-finite test predictions produced for {target}."
                )
            rounded_predictions = np.rint(encoded_predictions)
            if not np.array_equal(encoded_predictions, rounded_predictions):
                raise ValueError(
                    f"Non-integer class predictions produced for {target}."
                )
            encoded_predictions = rounded_predictions.astype(np.int64)
            if (
                encoded_predictions.min(initial=0) < 0
                or encoded_predictions.max(initial=0) >= class_count
            ):
                raise ValueError(
                    f"Out-of-range class predictions produced for {target}."
                )
            predictions = target_label_encoder.inverse_transform(
                encoded_predictions
            )
            categorical_label_encoders[target] = target_label_encoder
            metric_row: dict[str, object] = {
                "target": target,
                "task_type": "classification",
                "evaluation_grain": TARGET_GRAIN_BY_COLUMN[target],
                "test_rows": int(len(target_y_test)),
                "mae": None,
                "rmse": None,
                "accuracy": float(accuracy_score(target_y_test, predictions)),
                "balanced_accuracy": float(
                    balanced_accuracy_score(target_y_test, predictions)
                ),
                "macro_f1": float(
                    f1_score(
                        target_y_test,
                        predictions,
                        average="macro",
                        zero_division=0,
                    )
                ),
                "class_count": class_count,
            }
        else:
            target_x_train, target_y_train = filter_finite_target_partition(
                target_source_x_train,
                target_source_y_train,
                target,
                partition_name="train",
                minimum_rows=MIN_TRAIN_ROWS_PER_TARGET,
            )
            target_x_validation, target_y_validation = (
                filter_finite_target_partition(
                    target_source_x_validation,
                    target_source_y_validation,
                    target,
                    partition_name="validation",
                    minimum_rows=MIN_VALIDATION_ROWS_PER_TARGET,
                )
            )
            target_x_test, target_y_test = filter_finite_target_partition(
                target_source_x_test,
                target_source_y_test,
                target,
                partition_name="test",
                minimum_rows=MIN_TEST_ROWS_PER_TARGET,
            )
            model = XGBRegressor(
                n_estimators=n_estimators,
                max_depth=max_depth,
                learning_rate=learning_rate,
                subsample=0.8,
                colsample_bytree=0.8,
                objective="reg:squarederror",
                tree_method="hist",
                device=device,
                max_bin=max_bin,
                max_delta_step=max_delta_step,
                random_state=42,
                early_stopping_rounds=early_stopping_rounds,
            )
            model.fit(
                target_x_train,
                target_y_train,
                eval_set=[(target_x_validation, target_y_validation)],
                verbose=200,
            )
            predictions = np.asarray(model.predict(target_x_test))
            if not np.isfinite(predictions).all():
                raise ValueError(
                    f"Non-finite test predictions produced for {target}."
                )
            metric_row = {
                "target": target,
                "task_type": "regression",
                "evaluation_grain": TARGET_GRAIN_BY_COLUMN[target],
                "test_rows": int(len(target_y_test)),
                "mae": float(mean_absolute_error(target_y_test, predictions)),
                "rmse": float(
                    np.sqrt(mean_squared_error(target_y_test, predictions))
                ),
                "accuracy": None,
                "balanced_accuracy": None,
                "macro_f1": None,
                "class_count": None,
            }

        if predictions.ndim != 1 or len(predictions) != len(target_y_test):
            raise ValueError(
                f"Prediction shape mismatch for {target}: "
                f"expected={len(target_y_test)}, found={predictions.shape}."
            )
        try:
            best_iteration_value = getattr(model, "best_iteration")
        except (AttributeError, TypeError, ValueError):
            best_iteration_value = None
        best_iteration = (
            int(best_iteration_value) if best_iteration_value is not None else -1
        )
        metrics.append(
            {
                **metric_row,
                "best_iteration": best_iteration,
                "training_device": device,
                "evaluation_device": device,
            }
        )
        importance_frames.append(
            pd.DataFrame(
                {
                    "feature": feature_cols,
                    "importance": model.feature_importances_,
                    "target": target,
                }
            )
        )

        component_path = component_dir / f"{target}.joblib"
        joblib.dump(model, component_path)
        model_paths[target] = component_path.relative_to(
            component_dir.parent
        ).as_posix()
        partial_bundle = build_model_bundle(
            model_paths=model_paths.copy(),
            feature_cols=feature_cols,
            target_cols=target_cols,
            label_encoder=label_encoder,
            resource_eic_freq_map=resource_eic_freq_map,
            categorical_label_encoders=categorical_label_encoders.copy(),
            split_contract=split_contract,
            is_partial=True,
        )
        joblib.dump(partial_bundle, partial_model_path)

        del predictions
        del model
        release_process_memory()

    return (
        model_paths,
        categorical_label_encoders,
        pd.DataFrame(metrics),
        importance_frames,
    )


def save_feature_importance(
    importance_frames: list[pd.DataFrame],
    output_path: Path,
) -> pd.Series:
    """Save feature importance."""
    import matplotlib.pyplot as plt

    if not importance_frames:
        return pd.Series(dtype=np.float32)

    importance_frame = pd.concat(
        importance_frames,
        ignore_index=True,
    )

    importance_summary = (
        importance_frame.groupby("feature")["importance"]
        .mean()
        .sort_values(ascending=False)
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    importance_summary.head(30).plot(
        kind="barh",
        figsize=(12, 10),
    )

    plt.tight_layout()
    plt.savefig(output_path)
    plt.close()

    return importance_summary


def save_shap_summary(
    model_paths: dict[str, str],
    x_test: pd.DataFrame,
    target_cols: list[str],
    sample_size: int,
    artifact_dir: Path,
    output_path: Path,
) -> None:
    """Save shap summary."""
    if x_test.empty:
        return

    first_target = target_cols[0]

    sample_size = min(
        sample_size,
        len(x_test),
    )

    if sample_size <= 0:
        return

    import joblib
    import matplotlib.pyplot as plt
    import shap

    model = joblib.load(artifact_dir / model_paths[first_target])

    x_shap = x_test.sample(
        sample_size,
        random_state=SHAP_SAMPLE_RANDOM_STATE,
    )

    explainer = shap.TreeExplainer(model)

    shap_values = explainer.shap_values(x_shap)

    summary_features = _shap_summary_feature_frame(x_shap)
    shap.summary_plot(
        shap_values,
        summary_features,
        max_display=SHAP_SUMMARY_MAX_DISPLAY,
        show=False,
        plot_type="dot",
        color_bar_label="Numerical feature value",
        rng=np.random.default_rng(SHAP_SAMPLE_RANDOM_STATE),
    )

    shap_array = np.asarray(shap_values)
    if shap_array.ndim == 2 and shap_array.shape == x_shap.shape:
        display_count = min(SHAP_SUMMARY_MAX_DISPLAY, x_shap.shape[1])
        top_indexes = np.argsort(np.mean(np.abs(shap_array), axis=0))[-display_count:]
        categorical_names = set(SHAP_CATEGORICAL_FEATURE_COLUMNS)
        if any(x_shap.columns[index] in categorical_names for index in top_indexes):
            axis = plt.gcf().axes[0]
            axis.scatter(
                [],
                [],
                color="#777777",
                s=18,
                label="Categorical feature (unordered)",
            )
            axis.legend(
                loc="upper left",
                bbox_to_anchor=(0.0, -0.12),
                frameon=False,
                fontsize=8,
            )

    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path)
    plt.close()


def _shap_summary_feature_frame(features: pd.DataFrame) -> pd.DataFrame:
    """Mark unordered XGBoost inputs for neutral-grey SHAP rendering."""

    display = features.copy()
    for feature_name in SHAP_CATEGORICAL_FEATURE_COLUMNS:
        if feature_name in display.columns:
            display[feature_name] = pd.Categorical(display[feature_name])
    return display


def main() -> None:
    """Run the module command-line workflow."""
    parser = argparse.ArgumentParser(
        description="Train XGB continuous-error and categorical weather models."
    )

    parser.add_argument(
        "--input",
        default=str(DEFAULT_INPUT_PARQUET.relative_to(PROJECT_ROOT)),
        help="Input Parquet path relative to project root",
    )

    parser.add_argument(
        "--device",
        choices=("cpu", "cuda"),
        default=DEFAULT_DEVICE,
        help=("XGBoost device. Use cuda only if enough GPU memory is available."),
    )

    parser.add_argument(
        "--n-estimators",
        type=int,
        default=DEFAULT_N_ESTIMATORS,
        help="Maximum boosting rounds per target.",
    )

    parser.add_argument(
        "--max-depth",
        type=int,
        default=DEFAULT_MAX_DEPTH,
        help="Maximum XGBoost tree depth.",
    )

    parser.add_argument(
        "--learning-rate",
        type=float,
        default=DEFAULT_LEARNING_RATE,
        help="XGBoost learning rate.",
    )

    parser.add_argument(
        "--early-stopping-rounds",
        type=int,
        default=DEFAULT_EARLY_STOPPING_ROUNDS,
        help="Stop training a target after this many rounds without improvement.",
    )

    parser.add_argument(
        "--max-bin",
        type=int,
        default=DEFAULT_MAX_BIN,
        help="Histogram bins. Lower values reduce memory usage.",
    )

    parser.add_argument(
        "--max-delta-step",
        type=float,
        default=DEFAULT_MAX_DELTA_STEP,
        help=("Limit each boosting step. Keeps GPU training numerically stable."),
    )

    parser.add_argument(
        "--shap-sample-size",
        type=int,
        default=DEFAULT_SHAP_SAMPLE_SIZE,
        help="Rows sampled for SHAP summary. Use 0 to skip SHAP.",
    )

    parser.add_argument(
        "--row-group-batch-size",
        type=int,
        default=DEFAULT_ROW_GROUP_BATCH_SIZE,
        help=(
            "Parquet row groups loaded per batch. Lower values reduce load-time "
            "memory peaks."
        ),
    )

    args = parser.parse_args()

    configure_device_environment(args.device)

    input_path = _resolve_path(args.input)
    artifact_dir = ARTIFACT_DIR
    model_path = MODEL_PATH
    component_dir = MODEL_COMPONENT_DIR
    partial_model_path = _partial_model_path(MODEL_PATH)
    feature_importance_path = FEATURE_IMPORTANCE_PATH
    shap_summary_path = SHAP_SUMMARY_PATH

    print(f"Hashing training input: {input_path}")
    input_signature = _stable_file_signature(input_path)

    dataframe = load_feature_frame(
        input_path,
        args.row_group_batch_size,
    )

    validate_input_frame(dataframe)

    print(f"Loaded rows: {len(dataframe):,}")
    print(f"Loaded columns: {len(dataframe.columns):,}")

    train_frame, validation_frame, test_frame, split_contract = build_time_split(
        dataframe
    )
    test_partition = {
        "rows": int(len(test_frame)),
        "unique_timestamps": int(test_frame["timestamp"].nunique()),
        "unique_resource_local_dates": int(
            test_frame[["resource_eic", "date"]].drop_duplicates().shape[0]
        ),
        "minimum_timestamp": pd.Timestamp(test_frame["timestamp"].min()).isoformat(),
        "maximum_timestamp": pd.Timestamp(test_frame["timestamp"].max()).isoformat(),
    }
    train_partition_keys = train_frame[list(OPEN_METEO_KEY_COLUMNS)].copy()
    validation_partition_keys = validation_frame[list(OPEN_METEO_KEY_COLUMNS)].copy()
    test_partition_keys = test_frame[list(OPEN_METEO_KEY_COLUMNS)].copy()

    (
        x_train,
        y_train,
        target_cols,
        feature_cols,
        label_encoder,
        resource_eic_freq_map,
    ) = build_feature_sets(train_frame)
    x_validation, y_validation = transform_feature_sets(
        validation_frame,
        feature_cols,
        target_cols,
        label_encoder,
        resource_eic_freq_map,
    )
    x_test, y_test = transform_feature_sets(
        test_frame,
        feature_cols,
        target_cols,
        label_encoder,
        resource_eic_freq_map,
    )

    del dataframe
    del train_frame
    del validation_frame
    del test_frame
    release_process_memory()

    print(f"X_train: {x_train.shape}")
    print(f"X_validation: {x_validation.shape}")
    print(f"X_test:  {x_test.shape}")
    print(f"Train rows: {len(x_train):,}")
    print(f"Validation rows: {len(x_validation):,}")
    print(f"Test rows:  {len(x_test):,}")

    clear_stale_test_metrics(artifact_dir)
    print("\nTraining models...")

    (
        model_paths,
        categorical_label_encoders,
        metrics_frame,
        importance_frames,
    ) = train_model(
        x_train,
        y_train,
        x_validation,
        y_validation,
        x_test,
        y_test,
        target_cols,
        feature_cols,
        label_encoder,
        resource_eic_freq_map,
        split_contract,
        train_partition_frame=train_partition_keys,
        validation_partition_frame=validation_partition_keys,
        test_partition_frame=test_partition_keys,
        device=args.device,
        n_estimators=args.n_estimators,
        max_depth=args.max_depth,
        learning_rate=args.learning_rate,
        early_stopping_rounds=args.early_stopping_rounds,
        max_bin=args.max_bin,
        max_delta_step=args.max_delta_step,
        component_dir=component_dir,
        partial_model_path=partial_model_path,
    )

    artifact_dir.mkdir(parents=True, exist_ok=True)

    model_bundle = build_model_bundle(
        model_paths=model_paths,
        feature_cols=feature_cols,
        target_cols=target_cols,
        label_encoder=label_encoder,
        resource_eic_freq_map=resource_eic_freq_map,
        categorical_label_encoders=categorical_label_encoders,
        split_contract=split_contract,
        is_partial=False,
    )

    import joblib

    joblib.dump(model_bundle, model_path)
    _remove_superseded_training_artifacts(
        component_dir=component_dir,
        model_paths=model_paths,
        partial_model_path=partial_model_path,
    )

    print(f"\nModels saved: {model_path}")

    print("\n=== METRICS ===")
    print(metrics_frame)

    persist_training_test_metrics(
        metrics_frame,
        input_signature=input_signature,
        model_path=model_path,
        model_paths=model_paths,
        output_dir=artifact_dir,
        split_contract=split_contract,
        test_partition=test_partition,
        feature_cols=feature_cols,
        device=args.device,
        training_parameters={
            "n_estimators": args.n_estimators,
            "max_depth": args.max_depth,
            "learning_rate": args.learning_rate,
            "early_stopping_rounds": args.early_stopping_rounds,
            "max_bin": args.max_bin,
            "max_delta_step": args.max_delta_step,
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "objectives": {
                "regression": "reg:squarederror",
                "binary_classification": "binary:logistic",
                "multiclass_classification": "multi:softprob",
            },
            "tree_method": "hist",
            "device": args.device,
            "random_state": 42,
        },
    )

    print("\nGenerating feature importance...")

    importance_summary = save_feature_importance(
        importance_frames,
        feature_importance_path,
    )

    print("\n=== TOP FEATURES ===")
    print(importance_summary.head(30))

    print("\nGenerating SHAP...")

    save_shap_summary(
        model_paths,
        x_test,
        target_cols,
        args.shap_sample_size,
        artifact_dir,
        shap_summary_path,
    )

    del x_train
    del y_train
    del x_validation
    del y_validation
    del x_test
    del y_test
    del metrics_frame
    del importance_frames
    del train_partition_keys
    del validation_partition_keys
    del test_partition_keys
    release_process_memory()

    print("\nTraining complete. Models saved to: {0}".format(model_path))
    print(
        "To generate synthetic forecasts run: "
        "src/data_pipelines/open_meteo/synth_weather_forecast/inference/"
        "predict_synth_forecasts_to_parquet.py"
    )


if __name__ == "__main__":
    main()
