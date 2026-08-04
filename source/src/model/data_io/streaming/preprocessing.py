"""Streaming feature-preprocessor fitting and chunk transformation."""

from __future__ import annotations

import gc
import json
import logging
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd

from model.artifact_contract import (
    TRAINING_CACHE_CONTRACT_VERSION,
    contract_digest,
    input_file_signature,
)
from model.data_io.categorical_features import (
    categorical_output_name,
    normalize_category_values,
)
from model.data_io.contracts import DEFAULT_MAX_CATEGORICAL_LEVELS
from model.data_io.parquet_io import resolve_project_path
from model.data_io.preprocessing import (
    IMPUTATION_STRATEGY_CHOICES,
    IMPUTATION_STRATEGY_MEAN,
    IMPUTATION_STRATEGY_MEDIAN,
    FeaturePreprocessor,
    coerce_numeric_feature_values,
    coerce_target,
    infer_categorical_feature_columns,
    infer_numeric_feature_columns,
    partition_expected_feature_columns,
    validate_fitted_feature_profile,
)
from model.data_io.streaming.contracts import (
    CASE_CONTROL_NEGATIVES_PER_POSITIVE,
    CASE_CONTROL_SELECTION_RANDOM_STATE,
    StreamingPreprocessorFit,
    StreamingSplit,
    serialize_streaming_split,
)
from model.data_io.streaming.runtime import iter_sampled_streaming_partition_chunks

LOGGER = logging.getLogger(__name__)


def fit_native_streaming_preprocessor(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None = None,
    sampling_strategy: str | None = None,
    class_count: int | None = None,
    excluded_feature_columns: Iterable[str] = (),
    expected_feature_columns: Iterable[str] | None = None,
    cache_dir: Path | None = None,
    selection_random_state: int = CASE_CONTROL_SELECTION_RANDOM_STATE,
) -> StreamingPreprocessorFit:
    """Fit a compact native-categorical preprocessor from streamed train chunks."""

    return _fit_or_load_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        sampling_strategy=sampling_strategy,
        class_count=class_count,
        excluded_feature_columns=excluded_feature_columns,
        expected_feature_columns=expected_feature_columns,
        scale_features=False,
        native_categoricals=True,
        cache_dir=cache_dir,
        selection_random_state=selection_random_state,
    )


def fit_onehot_streaming_preprocessor(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None = None,
    scale_features: bool = True,
    sampling_strategy: str | None = None,
    class_count: int | None = None,
    excluded_feature_columns: Iterable[str] = (),
    expected_feature_columns: Iterable[str] | None = None,
    cache_dir: Path | None = None,
    selection_random_state: int = CASE_CONTROL_SELECTION_RANDOM_STATE,
    imputation_strategy: str = IMPUTATION_STRATEGY_MEDIAN,
) -> StreamingPreprocessorFit:
    """Fit a streamed one-hot preprocessor with the selected imputation strategy."""

    return _fit_or_load_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        sampling_strategy=sampling_strategy,
        class_count=class_count,
        excluded_feature_columns=excluded_feature_columns,
        expected_feature_columns=expected_feature_columns,
        scale_features=scale_features,
        native_categoricals=False,
        cache_dir=cache_dir,
        selection_random_state=selection_random_state,
        imputation_strategy=imputation_strategy,
    )


def fit_streaming_preprocessor_and_count_rows(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None = None,
    sampling_strategy: str | None = None,
    class_count: int | None = None,
    excluded_feature_columns: Iterable[str] = (),
    expected_feature_columns: Iterable[str] | None = None,
    cache_dir: Path | None = None,
    selection_random_state: int = CASE_CONTROL_SELECTION_RANDOM_STATE,
) -> tuple[int, FeaturePreprocessor]:
    """Fit a native streaming preprocessor and return the train row count."""

    preprocessor_fit = fit_native_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        sampling_strategy=sampling_strategy,
        class_count=class_count,
        excluded_feature_columns=excluded_feature_columns,
        expected_feature_columns=expected_feature_columns,
        cache_dir=cache_dir,
        selection_random_state=selection_random_state,
    )
    return preprocessor_fit.row_count, preprocessor_fit.preprocessor


class _P2MedianEstimator:
    """Constant-memory P² approximation of a streamed numeric median."""

    def __init__(self) -> None:
        self._initial: list[float] = []
        self._heights = np.zeros(5, dtype=float)
        self._positions = np.arange(1, 6, dtype=float)
        self._desired = np.arange(1, 6, dtype=float)
        self._increments = np.array([0.0, 0.25, 0.5, 0.75, 1.0], dtype=float)

    def update_many(self, values: np.ndarray) -> None:
        for value in np.asarray(values, dtype=float):
            if np.isfinite(value):
                self.update(float(value))

    def update(self, value: float) -> None:
        if len(self._initial) < 5:
            self._initial.append(value)
            if len(self._initial) == 5:
                self._heights[:] = np.sort(np.asarray(self._initial, dtype=float))
            return

        if value < self._heights[0]:
            self._heights[0] = value
            cell = 0
        elif value >= self._heights[4]:
            self._heights[4] = value
            cell = 3
        else:
            cell = int(np.searchsorted(self._heights, value, side="right") - 1)
            cell = min(max(cell, 0), 3)

        self._positions[cell + 1 :] += 1.0
        self._desired += self._increments
        for marker in range(1, 4):
            delta = self._desired[marker] - self._positions[marker]
            direction = 1.0 if delta >= 1.0 else -1.0 if delta <= -1.0 else 0.0
            if direction == 0.0:
                continue
            if (
                direction > 0
                and self._positions[marker + 1] - self._positions[marker] <= 1
            ):
                continue
            if (
                direction < 0
                and self._positions[marker - 1] - self._positions[marker] >= -1
            ):
                continue

            left_position = self._positions[marker - 1]
            position = self._positions[marker]
            right_position = self._positions[marker + 1]
            left_height = self._heights[marker - 1]
            height = self._heights[marker]
            right_height = self._heights[marker + 1]
            parabolic = height + direction / (right_position - left_position) * (
                (position - left_position + direction)
                * (right_height - height)
                / (right_position - position)
                + (right_position - position - direction)
                * (height - left_height)
                / (position - left_position)
            )
            adjacent_marker = marker + int(direction)
            if left_height < parabolic < right_height:
                self._heights[marker] = parabolic
            else:
                self._heights[marker] = height + direction * (
                    self._heights[adjacent_marker] - height
                ) / (self._positions[adjacent_marker] - position)
            self._positions[marker] += direction

    def value(self) -> float:
        if not self._initial:
            return 0.0
        if len(self._initial) < 5:
            return float(np.median(np.asarray(self._initial, dtype=float)))
        return float(self._heights[2])


def _fit_or_load_streaming_preprocessor(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None,
    sampling_strategy: str | None,
    class_count: int | None,
    excluded_feature_columns: Iterable[str],
    expected_feature_columns: Iterable[str] | None,
    scale_features: bool,
    native_categoricals: bool,
    cache_dir: Path | None,
    selection_random_state: int,
    imputation_strategy: str = IMPUTATION_STRATEGY_MEDIAN,
) -> StreamingPreprocessorFit:
    if imputation_strategy not in IMPUTATION_STRATEGY_CHOICES:
        valid_values = ", ".join(IMPUTATION_STRATEGY_CHOICES)
        raise ValueError(f"imputation_strategy must be one of: {valid_values}.")
    excluded_columns = list(excluded_feature_columns)
    fixed_feature_columns = (
        list(expected_feature_columns) if expected_feature_columns is not None else None
    )
    statistics_excluded_columns = (
        []
        if (
            fixed_feature_columns is not None
            and not native_categoricals
            and imputation_strategy == IMPUTATION_STRATEGY_MEAN
        )
        else excluded_columns
    )
    cache_contract = {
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
        "excluded_feature_columns": statistics_excluded_columns,
        "expected_feature_columns": fixed_feature_columns,
        "scale_features": bool(scale_features),
        "native_categoricals": bool(native_categoricals),
    }
    if not native_categoricals:
        cache_contract["imputation_strategy"] = imputation_strategy
    cache_path: Path | None = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_key = contract_digest(cache_contract)[:16]
        cache_path = cache_dir / f"preprocessor.{cache_key}.json"
        if cache_path.is_file():
            try:
                with cache_path.open(encoding="utf-8") as file:
                    payload = json.load(file)
                preprocessor_state = payload.get("preprocessor")
                class_counts = payload.get("class_counts")
                row_count = int(payload.get("row_count", 0))
                if (
                    payload.get("cache_contract_version")
                    == TRAINING_CACHE_CONTRACT_VERSION
                    and payload.get("format") == "streaming_preprocessor"
                    and payload.get("contract") == cache_contract
                    and isinstance(preprocessor_state, dict)
                    and isinstance(class_counts, list)
                    and row_count > 0
                ):
                    preprocessor = FeaturePreprocessor(**preprocessor_state)
                    if fixed_feature_columns is not None:
                        validate_fitted_feature_profile(
                            numeric_feature_columns=preprocessor.numeric_feature_columns,
                            categorical_feature_columns=(
                                preprocessor.categorical_feature_columns
                            ),
                            expected_feature_columns=fixed_feature_columns,
                        )
                    LOGGER.info("Reusing streaming preprocessor from %s", cache_path)
                    return StreamingPreprocessorFit(
                        row_count=row_count,
                        preprocessor=preprocessor,
                        class_counts=np.asarray(class_counts, dtype=np.int64),
                        numeric_missing_feature_columns=tuple(
                            str(column)
                            for column in payload.get(
                                "numeric_missing_feature_columns", ()
                            )
                        ),
                        imputation_strategy=str(
                            payload.get(
                                "imputation_strategy",
                                IMPUTATION_STRATEGY_MEDIAN,
                            )
                        ),
                    )
            except (
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
                json.JSONDecodeError,
            ) as exc:
                LOGGER.warning(
                    "Ignoring invalid streaming preprocessor cache %s: %s",
                    cache_path,
                    exc,
                )

    result = _fit_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        chunk_rows=chunk_rows,
        train_limit=train_limit,
        sampling_strategy=sampling_strategy,
        class_count=class_count,
        excluded_feature_columns=statistics_excluded_columns,
        expected_feature_columns=fixed_feature_columns,
        scale_features=scale_features,
        native_categoricals=native_categoricals,
        selection_random_state=selection_random_state,
        imputation_strategy=imputation_strategy,
    )
    if cache_path is not None:
        temporary_path = cache_path.with_suffix(f"{cache_path.suffix}.tmp")
        payload = {
            "format": "streaming_preprocessor",
            "cache_contract_version": TRAINING_CACHE_CONTRACT_VERSION,
            "contract": cache_contract,
            "row_count": result.row_count,
            "class_counts": result.class_counts.astype(int).tolist(),
            "numeric_missing_feature_columns": list(
                result.numeric_missing_feature_columns
            ),
            "imputation_strategy": result.imputation_strategy,
            "preprocessor": {
                "feature_columns": result.preprocessor.feature_columns,
                "numeric_feature_columns": result.preprocessor.numeric_feature_columns,
                "categorical_feature_columns": result.preprocessor.categorical_feature_columns,
                "categorical_levels": result.preprocessor.categorical_levels,
                "output_feature_names": result.preprocessor.output_feature_names,
                "numeric_fill_values": result.preprocessor.numeric_fill_values,
                "means": result.preprocessor.means,
                "scales": result.preprocessor.scales,
                "scale_features": result.preprocessor.scale_features,
                "target_column": result.preprocessor.target_column,
                "max_categorical_levels": result.preprocessor.max_categorical_levels,
                "excluded_feature_columns": result.preprocessor.excluded_feature_columns,
            },
        }
        try:
            with temporary_path.open("w", encoding="utf-8") as file:
                json.dump(payload, file, indent=2)
            temporary_path.replace(cache_path)
        except OSError as exc:
            LOGGER.warning(
                "Could not persist streaming preprocessor cache %s: %s",
                cache_path,
                exc,
            )
        finally:
            temporary_path.unlink(missing_ok=True)
    return result


def _fit_streaming_preprocessor(
    *,
    input_parquet: str | Path,
    target_column: str,
    split: StreamingSplit,
    chunk_rows: int,
    train_limit: int | None,
    sampling_strategy: str | None,
    class_count: int | None,
    excluded_feature_columns: Iterable[str],
    expected_feature_columns: Iterable[str] | None,
    scale_features: bool,
    native_categoricals: bool,
    selection_random_state: int,
    imputation_strategy: str = IMPUTATION_STRATEGY_MEDIAN,
) -> StreamingPreprocessorFit:
    fixed_feature_columns = (
        list(expected_feature_columns) if expected_feature_columns is not None else None
    )
    expected_numeric_columns: list[str] | None = None
    expected_categorical_columns: list[str] | None = None
    if fixed_feature_columns is not None:
        expected_numeric_columns, expected_categorical_columns = (
            partition_expected_feature_columns(fixed_feature_columns)
        )
    row_count = 0
    numeric_feature_columns: list[str] | None = None
    categorical_feature_columns: list[str] | None = None
    category_counts: dict[str, Counter[str]] = {}
    numeric_counts: dict[str, int] = {}
    numeric_sums: dict[str, float] = {}
    numeric_sum_squares: dict[str, float] = {}
    numeric_medians: dict[str, _P2MedianEstimator] = {}
    class_counts = np.zeros(2, dtype=np.int64)
    # Native LightGBM preserves numeric NaNs and does not scale numeric features.
    # Dataset construction validates those values in the following source pass.
    fit_numeric_statistics = scale_features or not native_categoricals

    for chunk in iter_sampled_streaming_partition_chunks(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split,
        split_partition="train",
        chunk_rows=chunk_rows,
        partition_limit=train_limit,
        include_all_targets=False,
        allowed_feature_columns=fixed_feature_columns,
        sampling_strategy=sampling_strategy,
        class_count=class_count,
        random_state=selection_random_state,
        sample_label="train",
    ):
        if numeric_feature_columns is None or categorical_feature_columns is None:
            if (
                expected_numeric_columns is not None
                and expected_categorical_columns is not None
            ):
                missing_columns = [
                    column
                    for column in fixed_feature_columns or ()
                    if column not in chunk.columns
                ]
                if missing_columns:
                    raise RuntimeError(
                        "Fixed model-profile columns are absent from the streamed "
                        f"training frame: {missing_columns}."
                    )
                numeric_feature_columns = list(expected_numeric_columns)
                categorical_feature_columns = list(expected_categorical_columns)
            else:
                numeric_feature_columns = infer_numeric_feature_columns(
                    chunk,
                    target_column,
                    excluded_feature_columns=excluded_feature_columns,
                )
                categorical_feature_columns = infer_categorical_feature_columns(
                    chunk,
                    target_column,
                    excluded_feature_columns=excluded_feature_columns,
                )
            category_counts = {
                column: Counter() for column in categorical_feature_columns
            }
            if fit_numeric_statistics:
                numeric_counts = {column: 0 for column in numeric_feature_columns}
                numeric_sums = {column: 0.0 for column in numeric_feature_columns}
                numeric_sum_squares = {
                    column: 0.0 for column in numeric_feature_columns
                }
                if imputation_strategy == IMPUTATION_STRATEGY_MEDIAN:
                    numeric_medians = {
                        column: _P2MedianEstimator()
                        for column in numeric_feature_columns
                    }

        row_count += len(chunk)
        target = coerce_target(chunk, target_column=target_column).astype(
            int, copy=False
        )
        chunk_class_counts = np.bincount(
            np.clip(target, 0, None), minlength=max(2, int(target.max()) + 1)
        )
        if len(chunk_class_counts) > len(class_counts):
            class_counts = np.pad(
                class_counts, (0, len(chunk_class_counts) - len(class_counts))
            )
        class_counts[: len(chunk_class_counts)] += chunk_class_counts

        if fit_numeric_statistics:
            for column in numeric_feature_columns:
                if column not in chunk.columns:
                    if fixed_feature_columns is not None:
                        raise RuntimeError(
                            f"Fixed numeric feature '{column}' is absent from a "
                            "streamed training chunk."
                        )
                    continue
                values = coerce_numeric_feature_values(
                    chunk[column], column=column
                ).to_numpy(
                    dtype=float,
                    copy=False,
                )
                finite_values = values[np.isfinite(values)]
                if finite_values.size == 0:
                    continue
                numeric_counts[column] += int(finite_values.size)
                numeric_sums[column] += float(finite_values.sum())
                numeric_sum_squares[column] += float(np.square(finite_values).sum())
                if imputation_strategy == IMPUTATION_STRATEGY_MEDIAN:
                    numeric_medians[column].update_many(finite_values)

        for column in categorical_feature_columns:
            if column not in chunk.columns:
                continue
            values = normalize_category_values(chunk[column]).dropna()
            if not values.empty:
                category_counts[column].update(
                    str(value) for value in values.to_numpy(dtype=object)
                )

        del chunk
        gc.collect()

    if (
        row_count == 0
        or numeric_feature_columns is None
        or categorical_feature_columns is None
    ):
        raise RuntimeError(
            f"No train rows with non-null target '{target_column}' were streamed."
        )

    categorical_levels = _categorical_levels_from_counts(category_counts)
    active_categorical_columns = (
        list(categorical_feature_columns)
        if fixed_feature_columns is not None
        else [
            column
            for column in categorical_feature_columns
            if categorical_levels.get(column)
        ]
    )
    for column in active_categorical_columns:
        categorical_levels.setdefault(column, [])
    feature_columns = [*numeric_feature_columns, *active_categorical_columns]
    if not feature_columns:
        raise RuntimeError(
            "No numeric or configured categorical feature columns were available for streaming."
        )

    numeric_fill_values: dict[str, float] = {}
    means: dict[str, float] = {}
    scales: dict[str, float] = {}
    numeric_missing_feature_columns: list[str] = []
    for column in numeric_feature_columns:
        if not fit_numeric_statistics:
            numeric_fill_values[column] = 0.0
            means[column] = 0.0
            scales[column] = 1.0
            continue
        count = numeric_counts.get(column, 0)
        if count < row_count:
            numeric_missing_feature_columns.append(column)
        if count <= 0:
            numeric_fill_values[column] = 0.0
            means[column] = 0.0
            scales[column] = 1.0
            continue

        if imputation_strategy == IMPUTATION_STRATEGY_MEAN:
            fill_value = numeric_sums[column] / float(count)
        else:
            fill_value = numeric_medians[column].value()
        fill_value = fill_value if np.isfinite(fill_value) else 0.0
        missing_count = row_count - count
        imputed_sum = numeric_sums[column] + float(missing_count) * fill_value
        imputed_sum_squares = (
            numeric_sum_squares[column] + float(missing_count) * fill_value**2
        )
        mean = imputed_sum / float(row_count)
        variance = max(0.0, imputed_sum_squares / float(row_count) - mean**2)
        scale = float(np.sqrt(variance))
        numeric_fill_values[column] = fill_value
        means[column] = float(mean) if np.isfinite(mean) else 0.0
        scales[column] = scale if np.isfinite(scale) and scale > 0.0 else 1.0

    output_feature_names: list[str] = []
    if not native_categoricals:
        output_feature_names = list(numeric_feature_columns)
        used_names = set(output_feature_names)
        for column in active_categorical_columns:
            for category in categorical_levels[column]:
                output_feature_names.append(
                    categorical_output_name(column, category, used_names)
                )

    preprocessor = FeaturePreprocessor(
        feature_columns=feature_columns,
        numeric_feature_columns=list(numeric_feature_columns),
        categorical_feature_columns=active_categorical_columns,
        categorical_levels=categorical_levels,
        output_feature_names=output_feature_names,
        numeric_fill_values=numeric_fill_values,
        means=means,
        scales=scales,
        scale_features=scale_features,
        target_column=target_column,
        max_categorical_levels=DEFAULT_MAX_CATEGORICAL_LEVELS,
        excluded_feature_columns=list(excluded_feature_columns),
    )
    if fixed_feature_columns is not None:
        validate_fitted_feature_profile(
            numeric_feature_columns=preprocessor.numeric_feature_columns,
            categorical_feature_columns=preprocessor.categorical_feature_columns,
            expected_feature_columns=fixed_feature_columns,
        )
    return StreamingPreprocessorFit(
        row_count=row_count,
        preprocessor=preprocessor,
        class_counts=class_counts,
        numeric_missing_feature_columns=tuple(numeric_missing_feature_columns),
        imputation_strategy=imputation_strategy,
    )


def chunk_to_streaming_matrix(
    chunk: pd.DataFrame, preprocessor: FeaturePreprocessor
) -> np.ndarray:
    """Transform one streamed feature chunk to the native compact feature matrix."""

    feature_names = preprocessor.get_native_feature_names()
    features = np.empty((len(chunk), len(feature_names)), dtype=np.float32)
    output_index = 0

    for column in preprocessor.numeric_feature_columns:
        if column in chunk.columns:
            values = coerce_numeric_feature_values(
                chunk[column], column=column
            ).to_numpy(
                dtype=np.float32,
                copy=True,
            )
        else:
            values = np.full(len(chunk), np.nan, dtype=np.float32)
        if preprocessor.scale_features:
            mask = ~np.isfinite(values)
            if mask.any():
                values[mask] = np.float32(
                    preprocessor.numeric_fill_values.get(column, 0.0)
                )
            values = (
                values - np.float32(preprocessor.means.get(column, 0.0))
            ) / np.float32(preprocessor.scales.get(column, 1.0))
        features[:, output_index] = values
        output_index += 1

    for column in preprocessor.categorical_feature_columns:
        if column in chunk.columns:
            normalized = normalize_category_values(chunk[column])
            level_to_code = {
                category: category_index
                for category_index, category in enumerate(
                    preprocessor.categorical_levels[column]
                )
            }
            codes = normalized.map(level_to_code).to_numpy(
                dtype=np.float32, na_value=np.nan
            )
        else:
            codes = np.full(len(chunk), np.nan, dtype=np.float32)
        features[:, output_index] = codes
        output_index += 1

    return features


def _categorical_levels_from_counts(
    category_counts: dict[str, Counter[str]],
) -> dict[str, list[str]]:
    categorical_levels: dict[str, list[str]] = {}
    for column, counts in category_counts.items():
        if not counts:
            continue
        if len(counts) <= DEFAULT_MAX_CATEGORICAL_LEVELS:
            categorical_levels[column] = sorted(counts)
        else:
            categorical_levels[column] = sorted(
                counts,
                key=lambda value: (-int(counts[value]), value),
            )[:DEFAULT_MAX_CATEGORICAL_LEVELS]
    return categorical_levels
