"""Run synthetic Open-Meteo forecast inference from Parquet and write Parquet output."""

from __future__ import annotations

import argparse
import gc
from pathlib import Path
from typing import Protocol, runtime_checkable

import joblib
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from sklearn.preprocessing import LabelEncoder


from data_pipelines.open_meteo.synth_weather_forecast.weather_schema import (
    CATEGORICAL_TARGET_COLUMNS,
    CATEGORICAL_WEATHER_COLUMNS,
    DAILY_MODEL_TARGET_COLUMNS,
    DATABASE_DERIVED_WEATHER_COLUMNS,
    INTEGER_WEATHER_COLUMNS,
    MODEL_TARGET_COLUMNS,
    OPEN_METEO_KEY_COLUMNS,
    OPEN_METEO_TABLE_COLUMNS,
    OPEN_METEO_WEATHER_COLUMNS,
)


PROJECT_ROOT = Path(__file__).resolve().parents[5]
MODEL_PATH = (
    PROJECT_ROOT
    / "outputs"
    / "model"
    / "open_meteo_synth_weather_forecast"
    / "xgb_weather_error_models.joblib"
)
DEFAULT_PARQUET_DIR = (
    PROJECT_ROOT
    / "outputs"
    / "data_pipelines"
    / "open_meteo"
    / "synth_weather_forecast"
    / "inference"
)
DEFAULT_INPUT_PARQUET = DEFAULT_PARQUET_DIR / "historical_rows_without_forecast.parquet"
DEFAULT_OUTPUT_PARQUET = (
    DEFAULT_PARQUET_DIR / "synthetic_historical_weather_forecast.parquet"
)
DEFAULT_ROW_GROUP_BATCH_SIZE = 1
DERIVED_FEATURE_COLUMNS = {
    "resource_eic_encoded",
    "resource_eic_freq",
}
SOURCE_REQUIRED_COLUMNS = {
    *OPEN_METEO_KEY_COLUMNS,
    *(f"real_{column}" for column in OPEN_METEO_WEATHER_COLUMNS),
}
SYNTHETIC_NULL_WEATHER_COLUMNS = {
    *DATABASE_DERIVED_WEATHER_COLUMNS,
}
LOCAL_TIMEZONE = "Europe/Berlin"
RESOURCE_HOUR_GRAIN = "resource_hour"
RESOURCE_LOCAL_DATE_GRAIN = "resource_local_date"
TARGET_GRAIN_BY_COLUMN: dict[str, str] = {
    target: (
        RESOURCE_LOCAL_DATE_GRAIN
        if target in DAILY_MODEL_TARGET_COLUMNS
        else RESOURCE_HOUR_GRAIN
    )
    for target in MODEL_TARGET_COLUMNS
}
DAILY_REPRESENTATIVE_ROW = "earliest_utc_timestamp_within_resource_local_date"
DAILY_REAL_VALUE_COLUMNS = (
    "real_daily_sunshine_duration",
    "real_daily_shortwave_radiation_sum",
)


@runtime_checkable
class PredictiveModel(Protocol):
    """Minimal fitted-model contract required by inference."""

    def predict(self, features: pd.DataFrame) -> object:
        """Return predictions for the supplied feature rows."""


ArtifactMetadata = dict[str, object]
ModelMap = dict[str, PredictiveModel]


def _resolve_path(path_value: str) -> Path:
    candidate = Path(path_value)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def resolve_artifact_component(artifact_dir: Path, relative_path: str) -> Path:
    """Resolve a model component while rejecting paths outside its directory."""

    candidate = (artifact_dir / relative_path).resolve()
    root = artifact_dir.resolve()
    if candidate == root or root not in candidate.parents:
        raise ValueError(
            f"Model component path escapes the artifact directory: {relative_path!r}"
        )
    if not candidate.is_file():
        raise FileNotFoundError(f"Model component is missing: {candidate}")
    return candidate


def validate_columns(
    dataframe: pd.DataFrame, required_columns: set[str], context: str
) -> None:
    """Validate that a DataFrame contains all required columns."""
    missing_columns = sorted(required_columns.difference(dataframe.columns))
    if missing_columns:
        raise ValueError(f"Missing columns in {context}: {', '.join(missing_columns)}")


def build_resource_day_keys(frame: pd.DataFrame, *, context: str) -> pd.DataFrame:
    """Build resource/local-date keys and validate their timestamp semantics."""

    validate_columns(frame, set(OPEN_METEO_KEY_COLUMNS), context)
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


def prepare_source_frame(frame: pd.DataFrame, context: str) -> pd.DataFrame:
    """Normalize source rows exported from PostgreSQL."""
    validate_columns(frame, SOURCE_REQUIRED_COLUMNS, context)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="raise")
    frame["date"] = pd.to_datetime(frame["date"], errors="raise").dt.date
    build_resource_day_keys(frame, context=context)
    return frame


def unpack_model_artifact(
    artifact: object,
    artifact_dir: Path,
) -> tuple[ModelMap, ArtifactMetadata]:
    """Unpack the model bundle written by the XGBoost training script."""
    if (
        not isinstance(artifact, dict)
        or "model_paths" not in artifact
        or "models" in artifact
    ):
        raise ValueError(
            "Only the current component-based Open-Meteo model bundle is supported. "
            "Retrain with training/xgb.py."
        )
    models: ModelMap = {}
    metadata = {
        "feature_columns": artifact.get("feature_columns"),
        "target_columns": artifact.get("target_columns"),
        "label_encoder": artifact.get("label_encoder"),
        "resource_eic_freq_map": artifact.get("resource_eic_freq_map"),
        "categorical_label_encoders": artifact.get(
            "categorical_label_encoders"
        ),
        "categorical_target_columns": artifact.get("categorical_target_columns"),
        "daily_target_columns": artifact.get("daily_target_columns"),
        "target_grains": artifact.get("target_grains"),
        "daily_target_timezone": artifact.get("daily_target_timezone"),
        "daily_representative_row": artifact.get("daily_representative_row"),
        "model_paths": artifact.get("model_paths") or {},
        "split_contract": artifact.get("split_contract"),
        "artifact_dir": artifact_dir,
        "partial": artifact.get("partial", False),
    }

    model_paths = metadata.get("model_paths") or {}
    if not isinstance(model_paths, dict) or not all(
        isinstance(target, str) and isinstance(path, str)
        for target, path in model_paths.items()
    ):
        raise ValueError(
            "Model artifact contains an invalid component-path mapping. "
            "Retrain with training/xgb.py."
        )
    model_targets = set(models).union(model_paths)
    invalid_targets = sorted(model_targets.difference(MODEL_TARGET_COLUMNS))
    if invalid_targets:
        raise ValueError(
            "Model artifact targets do not match the current Open-Meteo schema. "
            "Retrain with training/xgb.py. Invalid targets: "
            + ", ".join(invalid_targets)
        )

    missing_targets = sorted(set(MODEL_TARGET_COLUMNS).difference(model_targets))
    if missing_targets:
        partial_note = (
            " The artifact is a partial training checkpoint."
            if metadata.get("partial")
            else ""
        )
        raise ValueError(
            "Model artifact is missing required current weather targets. "
            "Retrain with training/xgb.py."
            + partial_note
            + " Missing targets: "
            + ", ".join(missing_targets)
        )
    if metadata.get("partial"):
        raise ValueError(
            "Model artifact is a partial training checkpoint. Complete training with training/xgb.py."
        )

    target_columns = metadata.get("target_columns")
    if target_columns != list(MODEL_TARGET_COLUMNS):
        raise ValueError(
            "Model artifact target-column contract is stale. "
            "Retrain with training/xgb.py."
        )
    if metadata.get("categorical_target_columns") != list(
        CATEGORICAL_TARGET_COLUMNS
    ):
        raise ValueError(
            "Model artifact categorical-target contract is stale. "
            "Retrain with training/xgb.py."
        )
    if (
        metadata.get("daily_target_columns") != list(DAILY_MODEL_TARGET_COLUMNS)
        or metadata.get("target_grains") != TARGET_GRAIN_BY_COLUMN
        or metadata.get("daily_target_timezone") != LOCAL_TIMEZONE
        or metadata.get("daily_representative_row") != DAILY_REPRESENTATIVE_ROW
    ):
        raise ValueError(
            "Model artifact lacks the current resource-day target-grain contract. "
            "Retrain with training/xgb.py."
        )
    categorical_label_encoders = metadata.get("categorical_label_encoders")
    if not isinstance(categorical_label_encoders, dict) or set(
        categorical_label_encoders
    ) != set(CATEGORICAL_TARGET_COLUMNS):
        raise ValueError(
            "Model artifact lacks categorical target encoders. "
            "Retrain with training/xgb.py."
        )
    for target, target_encoder in categorical_label_encoders.items():
        if not isinstance(target_encoder, LabelEncoder) or len(
            target_encoder.classes_
        ) < 2:
            raise ValueError(
                f"Model artifact has an invalid categorical encoder for {target}. "
                "Retrain with training/xgb.py."
            )

    feature_columns = metadata.get("feature_columns")
    if not isinstance(feature_columns, list) or not feature_columns:
        raise ValueError(
            "Model artifact has no current feature contract. Retrain with training/xgb.py."
        )
    leaked_forecast_features = sorted(
        str(column) for column in feature_columns if str(column).startswith("forecast_")
    )
    if leaked_forecast_features:
        raise ValueError(
            "Model artifact was trained with forecast features unavailable at inference. "
            "Retrain with training/xgb.py. Invalid features: "
            + ", ".join(leaked_forecast_features)
        )
    split_contract = metadata.get("split_contract")
    required_split_keys = {
        "validation_cutoff",
        "test_cutoff",
        "validation_local_date",
        "test_local_date",
        "train_unique_local_dates",
        "validation_unique_local_dates",
        "test_unique_local_dates",
    }
    if (
        not isinstance(split_contract, dict)
        or split_contract.get("strategy")
        != "europe_berlin_local_date_70_15_15"
        or split_contract.get("timezone") != LOCAL_TIMEZONE
        or not required_split_keys.issubset(split_contract)
    ):
        raise ValueError(
            "Model artifact has no current chronological train/validation/test contract. "
            "Retrain with training/xgb.py."
        )
    validation_cutoff = pd.Timestamp(split_contract["validation_cutoff"])
    test_cutoff = pd.Timestamp(split_contract["test_cutoff"])
    partition_counts = [
        int(split_contract[key])
        for key in (
            "train_unique_local_dates",
            "validation_unique_local_dates",
            "test_unique_local_dates",
        )
    ]
    if validation_cutoff >= test_cutoff or any(
        count <= 0 for count in partition_counts
    ):
        raise ValueError(
            "Model artifact contains an invalid chronological split contract. "
            "Retrain with training/xgb.py."
        )
    if not isinstance(metadata.get("label_encoder"), LabelEncoder) or not isinstance(
        metadata.get("resource_eic_freq_map"), dict
    ):
        raise ValueError(
            "Model artifact lacks train-fitted resource encodings. Retrain with training/xgb.py."
        )

    for relative_path in model_paths.values():
        resolve_artifact_component(artifact_dir, relative_path)

    return models, metadata


def load_model_artifact(model_path: Path) -> tuple[ModelMap, ArtifactMetadata]:
    """Load and validate one complete XGBoost artifact directory."""

    if not model_path.is_file():
        raise FileNotFoundError(f"Model bundle is missing: {model_path.resolve()}")
    return unpack_model_artifact(joblib.load(model_path), model_path.parent)


def get_required_parquet_columns(metadata: ArtifactMetadata) -> set[str]:
    """Return the exact Parquet columns needed for prediction."""
    feature_columns = metadata.get("feature_columns")
    if not isinstance(feature_columns, list) or not feature_columns:
        raise ValueError("Validated model feature contract is missing.")

    return SOURCE_REQUIRED_COLUMNS.union(
        column for column in feature_columns if column not in DERIVED_FEATURE_COLUMNS
    )


def validate_model_source_columns(
    metadata: ArtifactMetadata,
    source_columns: set[str],
    context: str,
) -> None:
    """Validate that the source Parquet can satisfy the trained model features."""
    validate_columns(
        pd.DataFrame(columns=list(source_columns)), SOURCE_REQUIRED_COLUMNS, context
    )

    feature_columns = metadata.get("feature_columns")
    if not isinstance(feature_columns, list) or not feature_columns:
        raise ValueError("Validated model feature contract is missing.")

    missing_columns = sorted(
        set(feature_columns)
        .difference(source_columns)
        .difference(DERIVED_FEATURE_COLUMNS)
    )
    if not missing_columns:
        return

    raise ValueError(
        "Source Parquet does not contain required model feature columns: "
        + ", ".join(missing_columns)
    )


def iter_source_frames(
    input_path: Path,
    metadata: ArtifactMetadata,
    row_group_batch_size: int,
) -> tuple[pq.ParquetFile, set[str], set[str]]:
    """Open the source Parquet and validate schema for streaming inference."""
    if not input_path.exists():
        raise FileNotFoundError(f"Parquet file not found: {input_path.resolve()}")

    if row_group_batch_size <= 0:
        raise ValueError("--row-group-batch-size must be greater than 0.")

    parquet_file = pq.ParquetFile(input_path)
    source_columns = set(parquet_file.schema_arrow.names)
    validate_model_source_columns(metadata, source_columns, str(input_path))
    required_columns = get_required_parquet_columns(metadata)

    return parquet_file, source_columns, required_columns


def build_feature_frame(
    raw_frame: pd.DataFrame, metadata: ArtifactMetadata
) -> pd.DataFrame:
    """Build the feature matrix used for synthetic forecast prediction."""
    feature_cols = metadata.get("feature_columns")
    if not isinstance(feature_cols, list) or not feature_cols:
        raise ValueError("Validated model feature contract is missing.")

    base_feature_cols = [
        column for column in feature_cols if column not in DERIVED_FEATURE_COLUMNS
    ]
    missing_columns = sorted(set(base_feature_cols).difference(raw_frame.columns))
    if missing_columns:
        raise ValueError(
            "Source Parquet does not contain required model feature columns: "
            + ", ".join(missing_columns)
        )

    feature_frame = raw_frame[base_feature_cols].copy()

    resource_values = raw_frame["resource_eic"].astype(str)
    label_encoder = metadata.get("label_encoder")
    frequency_map = metadata.get("resource_eic_freq_map")
    if not isinstance(label_encoder, LabelEncoder) or not isinstance(
        frequency_map, dict
    ):
        raise ValueError("Validated train-fitted resource encodings are missing.")

    if "resource_eic_encoded" in feature_cols:
        class_map = {
            str(class_name): index
            for index, class_name in enumerate(label_encoder.classes_)
        }
        feature_frame["resource_eic_encoded"] = resource_values.map(
            lambda value: class_map.get(value, -1)
        ).astype(int)

    if "resource_eic_freq" in feature_cols:
        feature_frame["resource_eic_freq"] = resource_values.map(
            lambda value: frequency_map.get(value, 0)
        )

    feature_frame = feature_frame[list(feature_cols)]
    feature_frame = feature_frame.replace([np.inf, -np.inf], np.nan)
    return feature_frame.astype(np.float32)


def select_resource_day_feature_rows(
    raw_frame: pd.DataFrame,
    feature_frame: pd.DataFrame,
    *,
    context: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Select one deterministic feature row for every resource/local-date key."""

    if not raw_frame.index.equals(feature_frame.index):
        raise ValueError(f"Resource-day feature indices are misaligned in {context}.")
    keys = build_resource_day_keys(raw_frame, context=context)
    representative_indices = (
        keys.sort_values(
            ["local_date", "resource_eic", "timestamp_utc"],
            kind="mergesort",
        )
        .drop_duplicates(["resource_eic", "local_date"], keep="first")
        .index
    )
    daily_keys = keys.loc[
        representative_indices,
        ["resource_eic", "local_date", "timestamp_utc"],
    ].reset_index(drop=True)
    daily_features = feature_frame.loc[representative_indices].reset_index(drop=True)
    return daily_keys, daily_features


def collect_resource_day_feature_rows(
    parquet_file: pq.ParquetFile,
    columns: list[str] | None,
    metadata: ArtifactMetadata,
    row_group_batch_size: int,
    *,
    context: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Collect one global resource-day feature row across Parquet row groups."""

    feature_columns = metadata.get("feature_columns")
    if not isinstance(feature_columns, list) or not feature_columns:
        raise ValueError("Validated model feature contract is missing.")

    candidates: list[pd.DataFrame] = []
    daily_source_value_candidates: list[pd.DataFrame] = []
    for start_index in range(
        0,
        parquet_file.metadata.num_row_groups,
        row_group_batch_size,
    ):
        stop_index = min(
            start_index + row_group_batch_size,
            parquet_file.metadata.num_row_groups,
        )
        table = parquet_file.read_row_groups(
            list(range(start_index, stop_index)),
            columns=columns,
        )
        raw_frame = prepare_source_frame(table.to_pandas(), context)
        if raw_frame.empty:
            continue
        daily_source_value_candidates.append(
            raw_frame[
                [*OPEN_METEO_KEY_COLUMNS, *DAILY_REAL_VALUE_COLUMNS]
            ].drop_duplicates(
                ["resource_eic", "date", *DAILY_REAL_VALUE_COLUMNS],
                keep="first",
            )
        )
        feature_frame = build_feature_frame(raw_frame, metadata)
        daily_keys, daily_features = select_resource_day_feature_rows(
            raw_frame,
            feature_frame,
            context=context,
        )
        candidates.append(
            pd.concat([daily_keys, daily_features], axis="columns")
        )
        del table
        del raw_frame
        del feature_frame
        del daily_keys
        del daily_features
        gc.collect()

    if daily_source_value_candidates:
        daily_source_values = pd.concat(
            daily_source_value_candidates,
            ignore_index=True,
        )
        validate_resource_day_constant_columns(
            daily_source_values,
            daily_source_values,
            DAILY_REAL_VALUE_COLUMNS,
            context="synthetic forecast source across Parquet row groups",
        )
        del daily_source_values
        del daily_source_value_candidates

    if not candidates:
        return (
            pd.DataFrame(
                columns=["resource_eic", "local_date", "timestamp_utc"]
            ),
            pd.DataFrame(columns=feature_columns, dtype=np.float32),
        )

    candidate_frame = pd.concat(candidates, ignore_index=True)
    representative_rows = (
        candidate_frame.sort_values(
            ["local_date", "resource_eic", "timestamp_utc"],
            kind="mergesort",
        )
        .drop_duplicates(["resource_eic", "local_date"], keep="first")
        .reset_index(drop=True)
    )
    daily_keys = representative_rows[
        ["resource_eic", "local_date", "timestamp_utc"]
    ].copy()
    daily_features = representative_rows[feature_columns].astype(np.float32)
    return daily_keys, daily_features


def decode_categorical_predictions(
    predictions: np.ndarray,
    target_encoder: LabelEncoder,
    target: str,
) -> np.ndarray:
    """Decode and validate the contiguous class indices emitted by XGBoost."""

    encoded_predictions = np.asarray(predictions)
    if encoded_predictions.ndim != 1 or not np.isfinite(encoded_predictions).all():
        raise ValueError(f"Invalid categorical predictions produced for {target}.")
    rounded_predictions = np.rint(encoded_predictions)
    if not np.array_equal(encoded_predictions, rounded_predictions):
        raise ValueError(f"Non-integer class predictions produced for {target}.")
    encoded_predictions = rounded_predictions.astype(np.int64)
    class_count = len(target_encoder.classes_)
    if (
        encoded_predictions.min(initial=0) < 0
        or encoded_predictions.max(initial=0) >= class_count
    ):
        raise ValueError(f"Out-of-range class predictions produced for {target}.")
    return target_encoder.inverse_transform(encoded_predictions)


def resolve_target_model(
    models: ModelMap,
    metadata: ArtifactMetadata,
    target: str,
) -> tuple[PredictiveModel, bool]:
    """Resolve a supplied or component-backed model for one target."""

    model = models.get(target)
    if model is not None:
        return model, False

    model_paths = metadata.get("model_paths") or {}
    artifact_dir = metadata.get("artifact_dir")
    if (
        not isinstance(model_paths, dict)
        or not isinstance(artifact_dir, Path)
        or target not in model_paths
        or not isinstance(model_paths[target], str)
    ):
        raise KeyError(f"Missing model for target: {target}")
    model = joblib.load(resolve_artifact_component(artifact_dir, model_paths[target]))
    if not isinstance(model, PredictiveModel):
        raise TypeError(f"Model component for {target} has no predict() method.")
    return model, True


def predict_resource_day_targets(
    models: ModelMap,
    daily_keys: pd.DataFrame,
    daily_feature_frame: pd.DataFrame,
    metadata: ArtifactMetadata,
) -> pd.DataFrame:
    """Predict every daily target once for each resource/local-date key."""

    if len(daily_keys) != len(daily_feature_frame):
        raise ValueError("Resource-day prediction keys and features have different lengths.")
    key_index = pd.MultiIndex.from_frame(
        daily_keys[["resource_eic", "local_date"]],
        names=["resource_eic", "local_date"],
    )
    if key_index.has_duplicates:
        raise ValueError("Resource-day prediction keys contain duplicates.")

    lookup = pd.DataFrame(index=key_index)
    categorical_label_encoders = metadata.get("categorical_label_encoders")
    if not isinstance(categorical_label_encoders, dict):
        raise ValueError("Validated categorical target encoders are missing.")

    for target in DAILY_MODEL_TARGET_COLUMNS:
        model, loaded_component = resolve_target_model(models, metadata, target)
        predictions = np.asarray(model.predict(daily_feature_frame))
        if predictions.ndim != 1 or len(predictions) != len(daily_feature_frame):
            raise ValueError(
                f"Prediction shape mismatch for daily target {target}: "
                f"expected={len(daily_feature_frame)}, found={predictions.shape}."
            )
        if not np.isfinite(predictions).all():
            raise ValueError(f"Non-finite predictions produced for daily target {target}.")
        if target in CATEGORICAL_TARGET_COLUMNS:
            target_encoder = categorical_label_encoders.get(target)
            if not isinstance(target_encoder, LabelEncoder):
                raise ValueError(
                    f"Validated categorical target encoder is missing for {target}."
                )
            predictions = decode_categorical_predictions(
                predictions,
                target_encoder,
                target,
            )
        lookup[target] = predictions
        if loaded_component:
            del model

    return lookup


def broadcast_resource_day_predictions(
    raw_frame: pd.DataFrame,
    lookup: pd.DataFrame,
    *,
    context: str,
) -> pd.DataFrame:
    """Broadcast one validated resource-day prediction to each matching hour."""

    keys = build_resource_day_keys(raw_frame, context=context)
    requested_index = pd.MultiIndex.from_frame(
        keys[["resource_eic", "local_date"]],
        names=["resource_eic", "local_date"],
    )
    broadcast = lookup.reindex(requested_index)
    if broadcast.isna().any().any():
        missing_keys = requested_index[broadcast.isna().any(axis="columns")]
        examples = [
            {"resource_eic": resource_eic, "date": local_date.isoformat()}
            for resource_eic, local_date in missing_keys[:5]
        ]
        raise ValueError(
            f"Missing resource-day predictions in {context}: {examples}."
        )
    broadcast.index = raw_frame.index
    return broadcast


def predict_targets(
    models: ModelMap,
    feature_frame: pd.DataFrame,
    metadata: ArtifactMetadata,
    *,
    raw_frame: pd.DataFrame | None = None,
    resource_day_lookup: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Predict hourly targets and broadcast one prediction per resource-day target."""
    prediction_frame = pd.DataFrame(index=feature_frame.index)
    target_columns = metadata.get("target_columns")
    if target_columns != list(MODEL_TARGET_COLUMNS):
        raise ValueError("Validated model target contract is missing or stale.")
    if metadata.get("target_grains") != TARGET_GRAIN_BY_COLUMN:
        raise ValueError("Validated model target-grain contract is missing or stale.")
    categorical_label_encoders = metadata.get("categorical_label_encoders")
    if not isinstance(categorical_label_encoders, dict):
        raise ValueError("Validated categorical target encoders are missing.")

    if raw_frame is None:
        raise ValueError("Raw source keys are required for resource-day prediction.")
    if resource_day_lookup is None:
        daily_keys, daily_features = select_resource_day_feature_rows(
            raw_frame,
            feature_frame,
            context="in-memory inference batch",
        )
        resource_day_lookup = predict_resource_day_targets(
            models,
            daily_keys,
            daily_features,
            metadata,
        )
    daily_broadcast = broadcast_resource_day_predictions(
        raw_frame,
        resource_day_lookup,
        context="synthetic forecast inference",
    )

    for target in target_columns:
        if TARGET_GRAIN_BY_COLUMN[target] == RESOURCE_LOCAL_DATE_GRAIN:
            prediction_frame[target] = daily_broadcast[target]
            continue

        model, loaded_component = resolve_target_model(models, metadata, target)
        predictions = np.asarray(model.predict(feature_frame))
        if predictions.ndim != 1 or len(predictions) != len(feature_frame):
            raise ValueError(
                f"Prediction shape mismatch for {target}: "
                f"expected={len(feature_frame)}, found={predictions.shape}."
            )
        if not np.isfinite(predictions).all():
            raise ValueError(f"Non-finite predictions produced for {target}.")
        if target in CATEGORICAL_TARGET_COLUMNS:
            target_encoder = categorical_label_encoders.get(target)
            if not isinstance(target_encoder, LabelEncoder):
                raise ValueError(
                    f"Validated categorical target encoder is missing for {target}."
                )
            predictions = decode_categorical_predictions(
                predictions,
                target_encoder,
                target,
            )
        prediction_frame[target] = predictions
        if loaded_component:
            del model

    return prediction_frame


def validate_resource_day_constant_columns(
    raw_frame: pd.DataFrame,
    value_frame: pd.DataFrame,
    columns: tuple[str, ...],
    *,
    context: str,
) -> None:
    """Require each daily value to be constant within its resource-day group."""

    missing_columns = sorted(set(columns).difference(value_frame.columns))
    if missing_columns:
        raise ValueError(f"Missing daily columns in {context}: {missing_columns}.")
    if not raw_frame.index.equals(value_frame.index):
        raise ValueError(f"Resource-day value indices are misaligned in {context}.")

    keys = build_resource_day_keys(raw_frame, context=context)
    values_with_keys = pd.concat(
        [keys[["resource_eic", "local_date"]], value_frame[list(columns)]],
        axis="columns",
    )
    for column in columns:
        distinct_counts = values_with_keys.groupby(
            ["resource_eic", "local_date"],
            sort=False,
            dropna=False,
        )[column].nunique(dropna=False)
        conflicting_groups = distinct_counts.loc[distinct_counts > 1]
        if conflicting_groups.empty:
            continue
        examples = [
            {"resource_eic": resource_eic, "date": local_date.isoformat()}
            for resource_eic, local_date in conflicting_groups.index[:5]
        ]
        raise ValueError(
            f"Daily column {column} contains conflicting resource-day values in "
            f"{context}: {examples}."
        )


def build_output_frame(
    raw_frame: pd.DataFrame, prediction_frame: pd.DataFrame
) -> pd.DataFrame:
    """Build rows matching open_meteo.historical_weather_forecast."""
    output_frame = pd.DataFrame(index=raw_frame.index)
    output_frame["resource_eic"] = raw_frame["resource_eic"].astype(str)
    output_frame["date"] = pd.to_datetime(raw_frame["date"], errors="raise").dt.date
    output_frame["timestamp"] = raw_frame["timestamp"]

    for column in OPEN_METEO_WEATHER_COLUMNS:
        real_column = f"real_{column}"
        error_column = f"{column}_error"
        categorical_target = f"forecast_{column}"
        if column in CATEGORICAL_WEATHER_COLUMNS:
            if categorical_target not in prediction_frame.columns:
                if raw_frame.empty:
                    output_frame[column] = pd.Series(
                        pd.NA,
                        index=raw_frame.index,
                        dtype="Int64",
                    )
                    continue
                raise ValueError(
                    f"Missing categorical prediction for {categorical_target}."
                )
            categorical_values = pd.to_numeric(
                prediction_frame[categorical_target],
                errors="raise",
            )
            if categorical_values.isna().any() or not np.isfinite(
                categorical_values.to_numpy(dtype=np.float64)
            ).all():
                raise ValueError(
                    f"Non-finite categorical prediction for {categorical_target}."
                )
            rounded_values = categorical_values.round()
            if not categorical_values.equals(rounded_values):
                raise ValueError(
                    f"Non-integer categorical prediction for {categorical_target}."
                )
            output_frame[column] = rounded_values.astype("Int64")
            continue
        if column in SYNTHETIC_NULL_WEATHER_COLUMNS:
            if column in INTEGER_WEATHER_COLUMNS:
                output_frame[column] = pd.Series(
                    pd.NA,
                    index=raw_frame.index,
                    dtype="Int64",
                )
            else:
                output_frame[column] = pd.Series(
                    np.nan,
                    index=raw_frame.index,
                    dtype=np.float64,
                )
            continue
        values = raw_frame[real_column]

        if error_column in prediction_frame.columns:
            values = values - prediction_frame[error_column]

        if column in INTEGER_WEATHER_COLUMNS:
            values = values.round().astype("Int64")

        output_frame[column] = values

    output_frame = output_frame[list(OPEN_METEO_TABLE_COLUMNS)]
    validate_resource_day_constant_columns(
        raw_frame,
        output_frame,
        (
            "daily_weather_code",
            "daily_sunshine_duration",
            "daily_shortwave_radiation_sum",
        ),
        context="synthetic forecast output",
    )
    if output_frame["daily_weather_code"].isna().any():
        raise ValueError("Synthetic forecast output contains null daily weather codes.")
    return output_frame


def write_predictions_to_parquet(
    *,
    input_path: Path,
    output_path: Path,
    models: ModelMap,
    metadata: ArtifactMetadata,
    row_group_batch_size: int,
) -> int:
    """Run prediction in Parquet row-group batches and write one output file."""
    parquet_file, _source_columns, required_columns = iter_source_frames(
        input_path,
        metadata,
        row_group_batch_size,
    )
    source_row_count = parquet_file.metadata.num_rows
    columns = None
    if required_columns is not None:
        columns = [
            column
            for column in parquet_file.schema_arrow.names
            if column in required_columns
        ]

    resource_day_lookup: pd.DataFrame | None = None
    if source_row_count > 0:
        daily_keys, daily_features = collect_resource_day_feature_rows(
            parquet_file,
            columns,
            metadata,
            row_group_batch_size,
            context=str(input_path),
        )
        resource_day_lookup = predict_resource_day_targets(
            models,
            daily_keys,
            daily_features,
            metadata,
        )
        print(f"Predicted resource-day targets: {len(resource_day_lookup):,}")
        del daily_keys
        del daily_features
        gc.collect()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_output_path = output_path.with_suffix(f"{output_path.suffix}.tmp")

    writer: pq.ParquetWriter | None = None
    row_count = 0

    try:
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
            table = parquet_file.read_row_groups(row_groups, columns=columns)
            raw_frame = prepare_source_frame(table.to_pandas(), str(input_path))
            if raw_frame.empty:
                continue

            feature_frame = build_feature_frame(raw_frame, metadata)
            prediction_frame = predict_targets(
                models,
                feature_frame,
                metadata,
                raw_frame=raw_frame,
                resource_day_lookup=resource_day_lookup,
            )
            output_frame = build_output_frame(raw_frame, prediction_frame)

            output_table = pa.Table.from_pandas(
                output_frame.reset_index(drop=True),
                preserve_index=False,
            )
            if writer is None:
                writer = pq.ParquetWriter(
                    temporary_output_path,
                    output_table.schema,
                    compression="snappy",
                )

            writer.write_table(output_table)
            row_count += len(output_frame)
            print(
                "Predicted row groups "
                f"{start_index + 1}-{stop_index}/"
                f"{parquet_file.metadata.num_row_groups}; "
                f"rows written: {row_count:,}"
            )

            del table
            del raw_frame
            del feature_frame
            del prediction_frame
            del output_frame
            del output_table
            gc.collect()

        if writer is None:
            empty_source_table = parquet_file.read(columns=columns).slice(0, 0)
            empty_source_frame = prepare_source_frame(
                empty_source_table.to_pandas(),
                str(input_path),
            )
            empty_output_frame = build_output_frame(
                empty_source_frame,
                pd.DataFrame(index=empty_source_frame.index),
            )
            empty_output_table = pa.Table.from_pandas(
                empty_output_frame.reset_index(drop=True),
                preserve_index=False,
            )
            writer = pq.ParquetWriter(
                temporary_output_path,
                empty_output_table.schema,
                compression="snappy",
            )
            writer.write_table(empty_output_table)

    finally:
        if writer is not None:
            writer.close()

    if row_count != source_row_count:
        raise ValueError(
            "Synthetic forecast output row count does not match its inference source: "
            f"expected={source_row_count}, written={row_count}."
        )

    temporary_output_path.replace(output_path)
    return row_count


def main() -> None:
    """Run the module command-line workflow."""
    parser = argparse.ArgumentParser(
        description=(
            "Load trained Open-Meteo weather models and write synthetic forecasts "
            "to Parquet."
        )
    )
    parser.add_argument(
        "--input",
        default=str(DEFAULT_INPUT_PARQUET.relative_to(PROJECT_ROOT)),
        help=(
            "Input source Parquet path relative to the project root "
            f"(default: {DEFAULT_INPUT_PARQUET.relative_to(PROJECT_ROOT)})."
        ),
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_PARQUET.relative_to(PROJECT_ROOT)),
        help=(
            "Output synthetic forecast Parquet path relative to the project root "
            f"(default: {DEFAULT_OUTPUT_PARQUET.relative_to(PROJECT_ROOT)})."
        ),
    )
    parser.add_argument(
        "--row-group-batch-size",
        type=int,
        default=DEFAULT_ROW_GROUP_BATCH_SIZE,
        help=(
            "Parquet row groups processed per batch. Lower values reduce memory usage "
            f"(default: {DEFAULT_ROW_GROUP_BATCH_SIZE})."
        ),
    )

    args = parser.parse_args()
    input_path = _resolve_path(args.input)
    output_path = _resolve_path(args.output)
    model_path = MODEL_PATH

    models, metadata = load_model_artifact(model_path)
    row_count = write_predictions_to_parquet(
        input_path=input_path,
        output_path=output_path,
        models=models,
        metadata=metadata,
        row_group_batch_size=args.row_group_batch_size,
    )

    print(f"Loaded model: {model_path.resolve()}")
    print(f"Source Parquet: {input_path.resolve()}")
    print(f"Output Parquet: {output_path.resolve()}")
    print(f"Rows prepared: {row_count:,}")


if __name__ == "__main__":
    main()
