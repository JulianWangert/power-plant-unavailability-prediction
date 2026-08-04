"""Target coercion and reusable in-memory feature preprocessing."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from model.data_io.categorical_features import (
    categorical_output_name,
    normalize_category_values,
)
from model.data_io.contracts import (
    CATEGORICAL_FEATURE_COLUMNS,
    CODE_TO_OUTAGE_TYPE,
    DEFAULT_MAX_CATEGORICAL_LEVELS,
    DEFAULT_TARGET_COLUMN,
    DEFAULT_TEST_FRACTION,
    MODEL_SAFE_PURGE_HOURS,
    NON_FEATURE_COLUMNS,
    OUTAGE_TYPE_TO_CODE,
    RESOURCE_IDENTITY_FEATURE_COLUMNS,
    TARGET_CLASS_COUNTS,
    TARGET_COLUMNS,
)


def _excluded_feature_columns() -> set[str]:
    return set(TARGET_COLUMNS) | set(NON_FEATURE_COLUMNS)


def resource_identity_feature_columns() -> tuple[str, ...]:
    """Return direct plant identity columns for no-ID ablation runs."""

    return RESOURCE_IDENTITY_FEATURE_COLUMNS


def _learn_categorical_levels(
    values: pd.Series,
    *,
    max_levels: int = DEFAULT_MAX_CATEGORICAL_LEVELS,
) -> list[str]:
    normalized = normalize_category_values(values).dropna()
    if normalized.empty:
        return []

    counts = normalized.value_counts(dropna=True)
    if len(counts) <= max_levels:
        return sorted(str(value) for value in counts.index)

    ordered_levels = sorted(
        (str(value) for value in counts.index),
        key=lambda value: (-int(counts.loc[value]), value),
    )
    return ordered_levels[:max_levels]


def infer_numeric_feature_columns(
    frame: pd.DataFrame,
    target_column: str = DEFAULT_TARGET_COLUMN,
    *,
    excluded_feature_columns: Iterable[str] = (),
) -> list[str]:
    """Infer numeric and boolean model feature columns from a loaded frame."""

    excluded = (
        _excluded_feature_columns() | {target_column} | set(excluded_feature_columns)
    )
    feature_columns: list[str] = []
    for column in frame.columns:
        if column in excluded:
            continue
        if column in CATEGORICAL_FEATURE_COLUMNS:
            continue
        if pd.api.types.is_bool_dtype(frame[column]) or pd.api.types.is_numeric_dtype(
            frame[column]
        ):
            feature_columns.append(column)
    return feature_columns


def infer_categorical_feature_columns(
    frame: pd.DataFrame,
    target_column: str = DEFAULT_TARGET_COLUMN,
    *,
    excluded_feature_columns: Iterable[str] = (),
) -> list[str]:
    """Infer configured categorical feature columns present in a loaded frame."""

    excluded = (
        _excluded_feature_columns() | {target_column} | set(excluded_feature_columns)
    )
    feature_columns: list[str] = []
    for column in CATEGORICAL_FEATURE_COLUMNS:
        if column in excluded or column not in frame.columns:
            continue
        feature_columns.append(column)
    return feature_columns


def infer_feature_columns(
    frame: pd.DataFrame,
    target_column: str = DEFAULT_TARGET_COLUMN,
    *,
    excluded_feature_columns: Iterable[str] = (),
) -> list[str]:
    """Infer usable raw model feature columns from a loaded frame."""

    feature_columns = [
        *infer_numeric_feature_columns(
            frame,
            target_column,
            excluded_feature_columns=excluded_feature_columns,
        ),
        *infer_categorical_feature_columns(
            frame,
            target_column,
            excluded_feature_columns=excluded_feature_columns,
        ),
    ]
    if not feature_columns:
        raise RuntimeError(
            "No numeric, boolean or configured categorical feature columns were available for modelling."
        )
    return feature_columns


def partition_expected_feature_columns(
    feature_columns: Iterable[str],
) -> tuple[list[str], list[str]]:
    """Split a fixed raw-feature profile into stable numeric and categorical order."""

    normalized = [str(column) for column in feature_columns]
    duplicates = sorted(
        {column for column in normalized if normalized.count(column) > 1}
    )
    if duplicates:
        raise RuntimeError(
            f"Fixed feature profiles must contain unique columns: {duplicates}."
        )
    configured_categoricals = set(CATEGORICAL_FEATURE_COLUMNS)
    numeric_columns = [
        column for column in normalized if column not in configured_categoricals
    ]
    categorical_columns = [
        column for column in normalized if column in configured_categoricals
    ]
    return numeric_columns, categorical_columns


def coerce_numeric_feature_values(
    values: pd.Series,
    *,
    column: str,
) -> pd.Series:
    """Coerce one numeric feature while rejecting non-null invalid tokens."""

    numeric_values = pd.to_numeric(values, errors="coerce")
    numeric_array = numeric_values.to_numpy(
        dtype=float,
        na_value=np.nan,
        copy=True,
    )
    non_null_mask = values.notna().to_numpy(dtype=bool, copy=False)
    invalid_mask = non_null_mask & ~np.isfinite(numeric_array)
    if bool(invalid_mask.any()):
        invalid_values = sorted(
            {
                str(value)
                for value in values.loc[invalid_mask].to_numpy(dtype=object)[:20]
            }
        )
        raise RuntimeError(
            f"Numeric feature '{column}' contains non-numeric or non-finite "
            f"non-null values: {invalid_values}. Rebuild and re-export the model Parquet."
        )
    return pd.Series(numeric_array, index=values.index, name=values.name, dtype=float)


def validate_fitted_feature_profile(
    *,
    numeric_feature_columns: Iterable[str],
    categorical_feature_columns: Iterable[str],
    expected_feature_columns: Iterable[str],
) -> None:
    """Require the fitted raw-feature contract to equal the fixed model profile."""

    expected_numeric, expected_categorical = partition_expected_feature_columns(
        expected_feature_columns
    )
    actual_numeric = list(numeric_feature_columns)
    actual_categorical = list(categorical_feature_columns)
    if (
        actual_numeric == expected_numeric
        and actual_categorical == expected_categorical
    ):
        return
    missing = sorted(
        set(expected_numeric + expected_categorical)
        - set(actual_numeric + actual_categorical)
    )
    unexpected = sorted(
        set(actual_numeric + actual_categorical)
        - set(expected_numeric + expected_categorical)
    )
    raise RuntimeError(
        "Fitted raw-feature columns do not match the fixed model profile: "
        f"missing={missing}, unexpected={unexpected}, "
        f"expected_numeric={expected_numeric}, actual_numeric={actual_numeric}, "
        "expected_categorical="
        f"{expected_categorical}, actual_categorical={actual_categorical}."
    )


def coerce_target(
    frame: pd.DataFrame,
    target_column: str = DEFAULT_TARGET_COLUMN,
    *,
    binary: bool = False,
) -> np.ndarray:
    """Return the target vector as integer labels."""

    if target_column not in frame.columns:
        raise RuntimeError(
            f"Target column is missing from loaded data: {target_column}"
        )

    target = frame[target_column]
    if bool(target.isna().any()):
        raise ValueError(f"Target column '{target_column}' contains null values.")
    if pd.api.types.is_bool_dtype(target):
        labels = target.astype(int).to_numpy()
    elif pd.api.types.is_numeric_dtype(target):
        numeric_target = pd.to_numeric(target, errors="coerce")
        invalid_mask = (
            ~np.isfinite(numeric_target.astype(float))
        ) | ~numeric_target.isin((0, 1))
        if bool(invalid_mask.any()):
            invalid_values = sorted(
                {str(value) for value in target.loc[invalid_mask].head(20)}
            )
            raise ValueError(
                f"Target column '{target_column}' contains unsupported numeric values: {invalid_values}. "
                "Expected only 0/1 or booleans from the database contract."
            )
        labels = numeric_target.astype(int).to_numpy()
    else:
        normalized_target = target.astype("string").str.strip().str.lower()
        mapped_target = normalized_target.map(OUTAGE_TYPE_TO_CODE)
        invalid_mask = mapped_target.isna()
        if bool(invalid_mask.any()):
            invalid_values = sorted(
                {str(value) for value in target.loc[invalid_mask].head(20)}
            )
            raise ValueError(
                f"Target column '{target_column}' contains unsupported labels: {invalid_values}. "
                "Fix the database target contract instead of coercing unknown values."
            )
        labels = mapped_target.astype(int).to_numpy()

    if binary:
        return (labels > 0).astype(int)
    return labels


def get_target_class_count(
    target_column: str = DEFAULT_TARGET_COLUMN, *, binary: bool = False
) -> int:
    """Return the expected class count for known target columns."""

    if binary:
        return 2
    if target_column not in TARGET_CLASS_COUNTS:
        valid_columns = ", ".join(TARGET_CLASS_COUNTS)
        raise ValueError(
            f"Unsupported target column '{target_column}'. Expected one of: {valid_columns}."
        )
    return TARGET_CLASS_COUNTS[target_column]


def decode_target_labels(labels: np.ndarray | Iterable[int]) -> np.ndarray:
    """Map integer model labels back to the database target strings."""

    normalized_labels = [int(label) for label in labels]
    invalid_labels = sorted(set(normalized_labels).difference(CODE_TO_OUTAGE_TYPE))
    if invalid_labels:
        raise ValueError(f"Unsupported target class codes: {invalid_labels}.")
    return np.array(
        [CODE_TO_OUTAGE_TYPE[label] for label in normalized_labels], dtype=object
    )


LOGISTIC_NUMERIC_MISSING_INDICATOR_SOURCE_COLUMNS: tuple[str, ...] = (
    "nominal_power_mw",
    "asset_age_years",
    "actual_generation_coal_gas",
    "nrv_saldo_mw",
)

IMPUTATION_STRATEGY_MEDIAN = "median"
IMPUTATION_STRATEGY_MEAN = "mean"
IMPUTATION_STRATEGY_CHOICES = (
    IMPUTATION_STRATEGY_MEDIAN,
    IMPUTATION_STRATEGY_MEAN,
)


@dataclass
class FeaturePreprocessor:
    """Impute numeric features and one-hot encode configured categoricals."""

    feature_columns: list[str] = field(default_factory=list)
    numeric_feature_columns: list[str] = field(default_factory=list)
    categorical_feature_columns: list[str] = field(default_factory=list)
    categorical_levels: dict[str, list[str]] = field(default_factory=dict)
    output_feature_names: list[str] = field(default_factory=list)
    numeric_fill_values: dict[str, float] = field(default_factory=dict)
    means: dict[str, float] = field(default_factory=dict)
    scales: dict[str, float] = field(default_factory=dict)
    scale_features: bool = True
    target_column: str = DEFAULT_TARGET_COLUMN
    max_categorical_levels: int = DEFAULT_MAX_CATEGORICAL_LEVELS
    excluded_feature_columns: list[str] = field(default_factory=list)

    def fit(
        self, frame: pd.DataFrame, feature_columns: Iterable[str] | None = None
    ) -> "FeaturePreprocessor":
        """Fit the feature preprocessor on a training frame."""
        expected_feature_columns = (
            list(feature_columns) if feature_columns is not None else None
        )
        self.feature_columns = list(
            expected_feature_columns
            if expected_feature_columns is not None
            else infer_feature_columns(
                frame,
                self.target_column,
                excluded_feature_columns=self.excluded_feature_columns,
            )
        )
        missing_columns = [
            column for column in self.feature_columns if column not in frame.columns
        ]
        if missing_columns:
            raise RuntimeError(
                "The fitted feature profile contains columns absent from the training "
                f"frame: {missing_columns}."
            )
        self.numeric_feature_columns = []
        self.categorical_feature_columns = []
        self.categorical_levels.clear()
        self.output_feature_names.clear()
        self.numeric_fill_values.clear()
        self.means.clear()
        self.scales.clear()

        configured_categoricals = set(CATEGORICAL_FEATURE_COLUMNS)
        if expected_feature_columns is not None:
            numeric_columns, categorical_columns = partition_expected_feature_columns(
                expected_feature_columns
            )
        else:
            numeric_columns = [
                column
                for column in self.feature_columns
                if column not in configured_categoricals
            ]
            categorical_columns = [
                column
                for column in self.feature_columns
                if column in configured_categoricals
            ]

        for column in numeric_columns:
            self.numeric_feature_columns.append(column)
            values = coerce_numeric_feature_values(frame[column], column=column)
            median = float(values.median()) if values.notna().any() else 0.0
            filled = values.fillna(median)
            mean = float(filled.mean())
            scale = float(filled.std(ddof=0))
            if not np.isfinite(scale) or scale == 0.0:
                scale = 1.0
            self.numeric_fill_values[column] = (
                median if np.isfinite(median) else 0.0
            )
            self.means[column] = mean if np.isfinite(mean) else 0.0
            self.scales[column] = scale

        for column in categorical_columns:
            levels = _learn_categorical_levels(
                frame[column], max_levels=self.max_categorical_levels
            )
            if not levels and expected_feature_columns is None:
                continue
            self.categorical_feature_columns.append(column)
            self.categorical_levels[column] = levels

        used_names = set(self.numeric_feature_columns)
        self.output_feature_names = list(self.numeric_feature_columns)
        for column in self.categorical_feature_columns:
            for category in self.categorical_levels[column]:
                self.output_feature_names.append(
                    categorical_output_name(column, category, used_names)
                )

        self.feature_columns = [
            *self.numeric_feature_columns,
            *self.categorical_feature_columns,
        ]
        if expected_feature_columns is not None:
            validate_fitted_feature_profile(
                numeric_feature_columns=self.numeric_feature_columns,
                categorical_feature_columns=self.categorical_feature_columns,
                expected_feature_columns=expected_feature_columns,
            )
        return self

    def transform(self, frame: pd.DataFrame) -> np.ndarray:
        """Transform a frame with the fitted preprocessor."""
        if not self.get_feature_names():
            raise RuntimeError("FeaturePreprocessor must be fitted before transform().")

        numeric_feature_columns = self.numeric_feature_columns
        categorical_feature_columns = self.categorical_feature_columns
        categorical_levels = self.categorical_levels
        features = np.empty(
            (len(frame), len(self.get_feature_names())), dtype=np.float32
        )
        output_index = 0

        for column in numeric_feature_columns:
            if column in frame.columns:
                values = coerce_numeric_feature_values(frame[column], column=column)
            else:
                values = pd.Series(np.nan, index=frame.index, dtype=float)
            values = values.fillna(
                self.numeric_fill_values.get(column, 0.0)
            ).to_numpy(dtype=float)
            if self.scale_features:
                values = (values - self.means.get(column, 0.0)) / self.scales.get(
                    column, 1.0
                )
            features[:, output_index] = values.astype(np.float32, copy=False)
            output_index += 1

        for column in categorical_feature_columns:
            if column in frame.columns:
                values = normalize_category_values(frame[column])
            else:
                values = pd.Series(pd.NA, index=frame.index, dtype="string")
            for category in categorical_levels[column]:
                features[:, output_index] = (values == category).to_numpy(
                    dtype=np.float32, na_value=False
                )
                output_index += 1

        return features

    def transform_native_frame(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Transform a frame while preserving categorical columns for native tree learners."""
        if not self.feature_columns:
            raise RuntimeError(
                "FeaturePreprocessor must be fitted before transform_native_frame()."
            )

        numeric_feature_columns = self.numeric_feature_columns
        categorical_feature_columns = self.categorical_feature_columns
        categorical_levels = self.categorical_levels
        native_frame = pd.DataFrame(index=frame.index)

        for column in numeric_feature_columns:
            if column in frame.columns:
                values = coerce_numeric_feature_values(frame[column], column=column)
            else:
                values = pd.Series(np.nan, index=frame.index, dtype=float)
            if self.scale_features:
                values = values.fillna(self.numeric_fill_values.get(column, 0.0))
                values = (values - self.means.get(column, 0.0)) / self.scales.get(
                    column, 1.0
                )
            native_frame[column] = pd.Series(
                values.to_numpy(dtype=np.float32),
                index=frame.index,
                name=column,
            )

        categorical_series: dict[str, pd.Series] = {}
        for column in categorical_feature_columns:
            if column in frame.columns:
                values = normalize_category_values(frame[column])
            else:
                values = pd.Series(pd.NA, index=frame.index, dtype="string")
            categorical_series[column] = pd.Series(
                pd.Categorical(values, categories=categorical_levels[column]),
                index=frame.index,
                name=column,
            )

        if categorical_series:
            native_frame = pd.concat(
                [native_frame, pd.DataFrame(categorical_series, index=frame.index)],
                axis=1,
            )

        return native_frame.loc[
            :, [*numeric_feature_columns, *categorical_feature_columns]
        ].reset_index(drop=True)

    def get_native_feature_names(self) -> list[str]:
        """Return feature names for native categorical model input."""
        return list(self.feature_columns)

    def get_feature_names(self) -> list[str]:
        """Return output feature names from the fitted preprocessor."""
        return list(self.output_feature_names)


def select_fitted_feature_preprocessor(
    preprocessor: FeaturePreprocessor,
    feature_columns: Iterable[str],
) -> FeaturePreprocessor:
    """Derive a fitted feature subset without refitting shared statistics."""

    selected_columns = list(feature_columns)
    validate_fitted_feature_profile(
        numeric_feature_columns=[
            column
            for column in preprocessor.numeric_feature_columns
            if column in selected_columns
        ],
        categorical_feature_columns=[
            column
            for column in preprocessor.categorical_feature_columns
            if column in selected_columns
        ],
        expected_feature_columns=selected_columns,
    )
    selected_set = set(selected_columns)
    numeric_columns = [
        column
        for column in preprocessor.numeric_feature_columns
        if column in selected_set
    ]
    categorical_columns = [
        column
        for column in preprocessor.categorical_feature_columns
        if column in selected_set
    ]
    categorical_levels = {
        column: list(preprocessor.categorical_levels[column])
        for column in categorical_columns
    }
    output_feature_names = list(numeric_columns)
    used_names = set(output_feature_names)
    for column in categorical_columns:
        for category in categorical_levels[column]:
            output_feature_names.append(
                categorical_output_name(column, category, used_names)
            )
    return FeaturePreprocessor(
        feature_columns=[*numeric_columns, *categorical_columns],
        numeric_feature_columns=numeric_columns,
        categorical_feature_columns=categorical_columns,
        categorical_levels=categorical_levels,
        output_feature_names=output_feature_names,
        numeric_fill_values={
            column: preprocessor.numeric_fill_values[column]
            for column in numeric_columns
        },
        means={column: preprocessor.means[column] for column in numeric_columns},
        scales={column: preprocessor.scales[column] for column in numeric_columns},
        scale_features=preprocessor.scale_features,
        target_column=preprocessor.target_column,
        max_categorical_levels=preprocessor.max_categorical_levels,
        excluded_feature_columns=list(preprocessor.excluded_feature_columns),
    )


@dataclass
class LogisticFeaturePreprocessor:
    """Add explicit unscaled missingness features to a fitted one-hot contract."""

    base_preprocessor: FeaturePreprocessor
    numeric_missing_indicator_source_columns: tuple[str, ...]
    categorical_missing_indicator_columns: tuple[str, ...]

    @classmethod
    def from_fitted(
        cls,
        base_preprocessor: FeaturePreprocessor,
        *,
        numeric_missing_indicator_source_columns: Iterable[str] = (
            LOGISTIC_NUMERIC_MISSING_INDICATOR_SOURCE_COLUMNS
        ),
        categorical_missing_indicator_columns: Iterable[str] = (),
    ) -> "LogisticFeaturePreprocessor":
        """Build and validate the logistic-only adapter around a fitted preprocessor."""

        adapter = cls(
            base_preprocessor=base_preprocessor,
            numeric_missing_indicator_source_columns=tuple(
                numeric_missing_indicator_source_columns
            ),
            categorical_missing_indicator_columns=tuple(
                categorical_missing_indicator_columns
            ),
        )
        adapter.get_feature_names()
        return adapter

    @property
    def feature_columns(self) -> list[str]:
        """Return the fitted raw feature columns from the shared preprocessor."""

        return list(self.base_preprocessor.feature_columns)

    def transform(self, frame: pd.DataFrame) -> np.ndarray:
        """Transform one raw frame and append unscaled binary missing indicators."""

        self.get_feature_names()
        required_columns = (
            *self.numeric_missing_indicator_source_columns,
            *self.categorical_missing_indicator_columns,
        )
        missing_columns = [
            column for column in required_columns if column not in frame.columns
        ]
        if missing_columns:
            raise RuntimeError(
                "Logistic missingness preprocessing requires raw columns that are "
                f"absent from the input frame: {missing_columns}."
            )

        sanitized_frame = frame.copy(deep=False)
        indicator_columns: list[np.ndarray] = []
        for column in self.numeric_missing_indicator_source_columns:
            numeric_values = coerce_numeric_feature_values(frame[column], column=column)
            values = numeric_values.to_numpy(dtype=float, copy=True)
            missing_mask = ~np.isfinite(values)
            values[missing_mask] = np.nan
            sanitized_frame[column] = values
            indicator_columns.append(missing_mask.astype(np.float32, copy=False))

        for column in self.categorical_missing_indicator_columns:
            values = normalize_category_values(frame[column])
            indicator_columns.append(
                values.isna().to_numpy(dtype=np.float32, copy=False)
            )

        base_features = self.base_preprocessor.transform(sanitized_frame)
        if not indicator_columns:
            return base_features
        indicators = np.column_stack(indicator_columns).astype(np.float32, copy=False)
        return np.concatenate((base_features, indicators), axis=1)

    def get_feature_names(self) -> list[str]:
        """Return shared one-hot names followed by explicit missingness names."""

        base_feature_names = self.base_preprocessor.get_feature_names()
        if not base_feature_names:
            raise RuntimeError(
                "The shared feature preprocessor must be fitted before the logistic adapter."
            )
        if len(set(base_feature_names)) != len(base_feature_names):
            raise RuntimeError(
                "The shared feature preprocessor contains duplicate output names."
            )
        if len(set(self.numeric_missing_indicator_source_columns)) != len(
            self.numeric_missing_indicator_source_columns
        ):
            raise RuntimeError(
                "Logistic numeric missing-indicator sources must be unique."
            )
        if len(set(self.categorical_missing_indicator_columns)) != len(
            self.categorical_missing_indicator_columns
        ):
            raise RuntimeError(
                "Logistic categorical missing-indicator columns must be unique."
            )

        raw_feature_columns = set(self.base_preprocessor.feature_columns)
        numeric_feature_columns = set(self.base_preprocessor.numeric_feature_columns)
        missing_sources = [
            column
            for column in self.numeric_missing_indicator_source_columns
            if column not in raw_feature_columns
        ]
        if missing_sources:
            raise RuntimeError(
                "Logistic numeric missing-indicator sources are absent from the "
                f"raw feature contract: {missing_sources}."
            )
        non_numeric_sources = [
            column
            for column in self.numeric_missing_indicator_source_columns
            if column not in numeric_feature_columns
        ]
        if non_numeric_sources:
            raise RuntimeError(
                "Logistic missing-indicator sources must be numeric raw features: "
                f"{non_numeric_sources}."
            )
        unsupported_categorical_columns = [
            column
            for column in self.categorical_missing_indicator_columns
            if column not in CATEGORICAL_FEATURE_COLUMNS
        ]
        if unsupported_categorical_columns:
            raise RuntimeError(
                "Logistic categorical missing indicators are only supported for "
                "configured categorical raw features: "
                f"{unsupported_categorical_columns}."
            )

        numeric_output_names = [
            f"{column}_missing"
            for column in self.numeric_missing_indicator_source_columns
        ]
        numeric_output_collisions = sorted(
            set(base_feature_names).intersection(numeric_output_names)
        )
        if numeric_output_collisions:
            raise RuntimeError(
                "Logistic numeric missing-indicator output names collide with the "
                f"fitted feature contract: {numeric_output_collisions}."
            )
        used_names = set(base_feature_names) | set(numeric_output_names)
        categorical_output_names = [
            categorical_output_name(column, "missing", used_names)
            for column in self.categorical_missing_indicator_columns
        ]
        generated_output_names = [*numeric_output_names, *categorical_output_names]
        return [*base_feature_names, *generated_output_names]


def build_features_and_target(
    frame: pd.DataFrame,
    *,
    preprocessor: FeaturePreprocessor | None = None,
    fit_preprocessor: bool = False,
    for_prediction: bool = False,
    target_column: str = DEFAULT_TARGET_COLUMN,
    binary_target: bool = False,
    scale_features: bool = True,
    excluded_feature_columns: Iterable[str] = (),
    feature_columns: Iterable[str] | None = None,
) -> tuple[np.ndarray, np.ndarray, FeaturePreprocessor]:
    """Build a feature matrix, target vector, and fitted/reused preprocessor."""

    if target_column not in frame.columns:
        raise RuntimeError(
            f"Loaded frame does not contain target column '{target_column}'."
        )

    target_mask = frame[target_column].notna()
    modelling_frame = (
        frame if bool(target_mask.all()) else frame.loc[target_mask].copy()
    )
    if modelling_frame.empty:
        raise RuntimeError(
            f"No non-null target rows are available for '{target_column}'."
        )

    if preprocessor is None:
        preprocessor = FeaturePreprocessor(
            scale_features=scale_features,
            target_column=target_column,
            excluded_feature_columns=list(excluded_feature_columns),
        )
        fit_preprocessor = True

    if fit_preprocessor:
        preprocessor.target_column = target_column
        preprocessor.scale_features = scale_features
        preprocessor.excluded_feature_columns = list(excluded_feature_columns)
        preprocessor.fit(modelling_frame, feature_columns=feature_columns)
    elif not for_prediction and not preprocessor.feature_columns:
        raise RuntimeError(
            "A fitted preprocessor is required when fit_preprocessor=False."
        )

    features = preprocessor.transform(modelling_frame)
    target = coerce_target(
        modelling_frame, target_column=target_column, binary=binary_target
    )
    return features, target, preprocessor


def build_native_features_and_target(
    frame: pd.DataFrame,
    *,
    preprocessor: FeaturePreprocessor | None = None,
    fit_preprocessor: bool = False,
    for_prediction: bool = False,
    target_column: str = DEFAULT_TARGET_COLUMN,
    binary_target: bool = False,
    scale_features: bool = False,
    excluded_feature_columns: Iterable[str] = (),
    feature_columns: Iterable[str] | None = None,
) -> tuple[pd.DataFrame, np.ndarray, FeaturePreprocessor]:
    """Build native categorical feature data, target vector, and fitted/reused preprocessor."""

    if target_column not in frame.columns:
        raise RuntimeError(
            f"Loaded frame does not contain target column '{target_column}'."
        )

    target_mask = frame[target_column].notna()
    modelling_frame = (
        frame if bool(target_mask.all()) else frame.loc[target_mask].copy()
    )
    if modelling_frame.empty:
        raise RuntimeError(
            f"No non-null target rows are available for '{target_column}'."
        )

    if preprocessor is None:
        preprocessor = FeaturePreprocessor(
            scale_features=scale_features,
            target_column=target_column,
            excluded_feature_columns=list(excluded_feature_columns),
        )
        fit_preprocessor = True

    if fit_preprocessor:
        preprocessor.target_column = target_column
        preprocessor.scale_features = scale_features
        preprocessor.excluded_feature_columns = list(excluded_feature_columns)
        preprocessor.fit(modelling_frame, feature_columns=feature_columns)
    elif not for_prediction and not preprocessor.feature_columns:
        raise RuntimeError(
            "A fitted preprocessor is required when fit_preprocessor=False."
        )

    features = preprocessor.transform_native_frame(modelling_frame)
    target = coerce_target(
        modelling_frame, target_column=target_column, binary=binary_target
    )
    return features, target, preprocessor


def split_train_test_by_time(
    frame: pd.DataFrame,
    *,
    test_fraction: float = DEFAULT_TEST_FRACTION,
    timestamp_column: str = "timestamp",
    target_column: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split chronologically with the shared feature-and-label-safe purge."""

    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be between 0 and 1.")

    if timestamp_column not in frame.columns:
        if target_column is not None:
            raise RuntimeError(
                "A timestamp column is required for a purged chronological split."
            )
        split_index = max(1, int(len(frame) * (1.0 - test_fraction)))
        return frame.iloc[:split_index].copy(), frame.iloc[split_index:].copy()

    ordered = frame.sort_values(
        [timestamp_column, "resource_eic"], kind="mergesort"
    ).reset_index(drop=True)
    unique_timestamps = pd.Series(
        ordered[timestamp_column].dropna().unique()
    ).sort_values(kind="mergesort")
    if len(unique_timestamps) < 2:
        if target_column is not None:
            raise RuntimeError(
                "At least two timestamps are required for a purged chronological split."
            )
        split_index = max(1, int(len(ordered) * (1.0 - test_fraction)))
        return ordered.iloc[:split_index].copy(), ordered.iloc[split_index:].copy()

    cutoff_index = max(
        1,
        min(
            len(unique_timestamps) - 1,
            int(len(unique_timestamps) * (1.0 - test_fraction)),
        ),
    )
    test_start = unique_timestamps.iloc[cutoff_index]
    purge_hours = 0 if target_column is None else MODEL_SAFE_PURGE_HOURS
    train_end = pd.Timestamp(test_start) - pd.Timedelta(hours=purge_hours)
    train_frame = ordered[ordered[timestamp_column] < train_end].copy()
    test_frame = ordered[ordered[timestamp_column] >= test_start].copy()

    if train_frame.empty or test_frame.empty:
        if target_column is not None:
            raise RuntimeError(
                f"Purged chronological split for '{target_column}' produced an empty partition; "
                "increase the input time range."
            )
        split_index = max(1, int(len(ordered) * (1.0 - test_fraction)))
        train_frame = ordered.iloc[:split_index].copy()
        test_frame = ordered.iloc[split_index:].copy()
    return train_frame, test_frame


def balanced_sample_weights(
    target: np.ndarray, class_count: int | None = None
) -> np.ndarray:
    """Return inverse-frequency sample weights."""

    labels = np.asarray(target, dtype=int)
    if labels.size == 0:
        return np.array([], dtype=float)

    if class_count is None:
        class_count = int(labels.max()) + 1
    counts = np.bincount(labels, minlength=class_count).astype(float)
    weights_by_class = np.ones(class_count, dtype=float)
    nonzero = counts > 0
    weights_by_class[nonzero] = labels.size / (float(np.sum(nonzero)) * counts[nonzero])
    return weights_by_class[np.clip(labels, 0, class_count - 1)]
