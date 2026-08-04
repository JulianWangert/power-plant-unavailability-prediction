from __future__ import annotations

from collections.abc import Iterator, Mapping
from copy import deepcopy
from dataclasses import asdict
from hashlib import blake2b, sha256
import json
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest


from model import artifact_contract as artifact_contract_module
from model import validate_model_artifact as validate_model_artifact_module
from model.artifact_contract import (
    CURRENT_MODEL_VERSIONS,
    LIGHTGBM_BOOSTER_CONTRACT_VERSION,
    MODEL_BUNDLE_CONTRACT_VERSION,
    MODEL_DATA_CONTRACT_VERSION,
    StaleModelArtifactError,
    atomic_joblib_dump,
    build_bundle_contract,
    contract_digest,
    input_file_signature,
    load_current_model_bundle,
    preprocessor_signature,
    publish_lightgbm_bundle,
    validate_model_bundle,
)
from model.data_io import (
    ANALYTICS_TARGET_WINDOWS_HOURS,
    DEFAULT_ANALYTICS_TARGET_COLUMN,
    MODEL_SAFE_PURGE_HOURS,
    RESOURCE_GROUP_ID_COLUMN,
    FeaturePreprocessor,
    IMPUTATION_STRATEGY_MEAN,
    LogisticFeaturePreprocessor,
    coerce_target,
    infer_categorical_feature_columns,
    infer_numeric_feature_columns,
    split_train_test_by_time,
)
from model.data_io.streaming.cache import (
    build_training_cache_contract,
    write_streaming_time_window_arrays,
    write_streaming_train_arrays,
)
from model.data_io.streaming.contracts import (
    CASE_CONTROL_SAMPLING_STRATEGY,
    DEFAULT_SMOKE_TEST_ROW_LIMIT,
    RESOURCE_PARTITION_CACHE_VERSION,
    SPLIT_STRATEGY_RESOURCE_EIC,
    StreamingHeldoutPredictions,
    StreamingSplit,
    StreamingSplitPlan,
    deserialize_streaming_split_plan,
    serialize_streaming_split_plan,
)
from model.data_io.streaming.preprocessing import (
    chunk_to_streaming_matrix,
    fit_native_streaming_preprocessor,
    fit_onehot_streaming_preprocessor,
)
from model.data_io.streaming.runtime import (
    collect_streaming_heldout_predictions,
    fit_split_from_plan,
    infer_model_streaming_split_plan,
    iter_sampled_streaming_partition_chunks,
    iter_streaming_partition_chunks,
    iter_streaming_time_window_chunks,
    partition_resources_with_class_coverage,
)
from model.data_io.streaming import preprocessing as streaming_preprocessing
from model.data_io.streaming import runtime as streaming_runtime
from model.training.logistic_regression import _fit_streaming_logistic_preprocessor
from model.run_generation_contract import (
    InputBatchContext,
    RunGenerationContext,
    RunGenerationContractError,
    new_run_id,
    publish_run_generation,
)
from model.validate_model_artifact import main as validate_model_artifact_main


def _write_analytics_parquet(path: Path, *, row_count: int = 100) -> pd.DatetimeIndex:
    timestamps = pd.date_range("2025-01-01", periods=row_count, freq="h", tz="UTC")
    target = np.zeros(row_count, dtype=bool)
    target[::10] = True
    pd.DataFrame(
        {
            "timestamp": timestamps,
            "resource_eic": [f"resource_{index % 3}" for index in range(row_count)],
            "nearest_station_number": [100 + index % 2 for index in range(row_count)],
            "feature": np.arange(row_count, dtype=float) + 10.0,
            "unplanned_outage": np.zeros(row_count, dtype=bool),
            DEFAULT_ANALYTICS_TARGET_COLUMN: target,
        }
    ).to_parquet(path, index=False)
    return timestamps


def test_smoke_budget_spans_complete_purged_partitions() -> None:
    assert DEFAULT_SMOKE_TEST_ROW_LIMIT == 500_000


def test_limited_split_preflight_rejects_short_time_span(tmp_path: Path) -> None:
    input_parquet = tmp_path / "short_smoke.parquet"
    _write_analytics_parquet(input_parquet, row_count=1_000)

    with pytest.raises(
        RuntimeError, match="Calibration is empty after the leakage purge"
    ):
        infer_model_streaming_split_plan(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            limit=1_000,
            chunk_rows=200,
        )


def test_limited_split_preflight_requires_both_classes_in_every_block(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "single_class_blocks.parquet"
    _write_analytics_parquet(input_parquet, row_count=2_400)
    frame = pd.read_parquet(input_parquet)
    frame[DEFAULT_ANALYTICS_TARGET_COLUMN] = False
    frame.loc[[0, 1_600], DEFAULT_ANALYTICS_TARGET_COLUMN] = True
    frame.to_parquet(input_parquet, index=False)

    with pytest.raises(RuntimeError, match="requires both classes"):
        infer_model_streaming_split_plan(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            limit=2_000,
            chunk_rows=250,
        )


def test_numeric_configured_categories_never_become_continuous_features() -> None:
    frame = pd.DataFrame(
        {
            "nearest_station_number": [100, 200],
            "feature": [1.0, 2.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True],
        }
    )

    assert infer_numeric_feature_columns(frame, DEFAULT_ANALYTICS_TARGET_COLUMN) == [
        "feature"
    ]
    assert infer_categorical_feature_columns(
        frame, DEFAULT_ANALYTICS_TARGET_COLUMN
    ) == ["nearest_station_number"]


def test_unknown_target_values_are_contract_errors() -> None:
    frame = pd.DataFrame({DEFAULT_ANALYTICS_TARGET_COLUMN: ["false", "database typo"]})

    with pytest.raises(ValueError, match="unsupported labels"):
        coerce_target(frame, target_column=DEFAULT_ANALYTICS_TARGET_COLUMN)


def test_streaming_preprocessor_estimates_a_nonzero_median(tmp_path: Path) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=6)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[5])

    fitted = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=2,
        train_limit=None,
        scale_features=True,
    )

    assert fitted.preprocessor.numeric_fill_values["feature"] == 12.0


def test_streaming_mean_imputation_skips_p2_and_marks_missing_features(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "analytics_mean.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=6)
    frame = pd.read_parquet(input_parquet)
    frame.loc[:4, "feature"] = [1.0, 2.0, np.nan, 100.0, np.nan]
    frame.to_parquet(input_parquet, index=False)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[5])

    def fail_on_p2(*args: object, **kwargs: object) -> None:
        raise AssertionError("mean imputation must not update the P² estimator")

    monkeypatch.setattr(
        streaming_preprocessing._P2MedianEstimator,
        "update_many",
        fail_on_p2,
    )
    fitted = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=2,
        train_limit=None,
        scale_features=True,
        imputation_strategy=IMPUTATION_STRATEGY_MEAN,
    )

    assert fitted.preprocessor.numeric_fill_values["feature"] == pytest.approx(
        103.0 / 3.0
    )
    assert "feature" in fitted.numeric_missing_feature_columns
    assert fitted.imputation_strategy == IMPUTATION_STRATEGY_MEAN


def test_fixed_profile_statistics_cache_is_shared_across_profile_exclusions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "shared_profile_dataset.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=20)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[19])
    cache_dir = tmp_path / "shared-statistics"
    expected_columns = ("resource_eic", "nearest_station_number", "feature")

    first = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=5,
        train_limit=None,
        expected_feature_columns=expected_columns,
        excluded_feature_columns=("profile_only_exclusion",),
        cache_dir=cache_dir,
        imputation_strategy=IMPUTATION_STRATEGY_MEAN,
    )

    def fail_on_refit(*args: object, **kwargs: object) -> None:
        raise AssertionError("the shared fixed-profile statistics must be reused")

    monkeypatch.setattr(
        streaming_preprocessing,
        "_fit_streaming_preprocessor",
        fail_on_refit,
    )
    second = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=5,
        train_limit=None,
        expected_feature_columns=expected_columns,
        excluded_feature_columns=("different_profile_exclusion",),
        cache_dir=cache_dir,
        imputation_strategy=IMPUTATION_STRATEGY_MEAN,
    )

    assert second.row_count == first.row_count
    assert (
        second.preprocessor.numeric_fill_values
        == first.preprocessor.numeric_fill_values
    )


def test_native_streaming_preprocessor_skips_unused_numeric_statistics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=6)
    frame = pd.read_parquet(input_parquet)
    frame.loc[0, "feature"] = np.nan
    frame.to_parquet(input_parquet, index=False)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[5])

    def fail_on_numeric_statistics(*args: object, **kwargs: object) -> None:
        raise AssertionError("native LightGBM must not fit numeric statistics")

    monkeypatch.setattr(
        streaming_preprocessing._P2MedianEstimator,
        "update_many",
        fail_on_numeric_statistics,
    )
    fitted = fit_native_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=2,
        train_limit=None,
        expected_feature_columns=(
            "resource_eic",
            "nearest_station_number",
            "feature",
        ),
    )

    assert fitted.preprocessor.scale_features is False
    assert fitted.preprocessor.numeric_fill_values["feature"] == 0.0
    assert fitted.preprocessor.means["feature"] == 0.0
    assert fitted.preprocessor.scales["feature"] == 1.0
    transformed = chunk_to_streaming_matrix(frame.iloc[:1], fitted.preprocessor)
    feature_index = fitted.preprocessor.feature_columns.index("feature")
    assert np.isnan(transformed[0, feature_index])


@pytest.mark.parametrize("invalid_row", [0, 3])
@pytest.mark.parametrize("invalid_value", ["not-a-number", "inf", "-inf"])
def test_fixed_streaming_profile_rejects_invalid_numeric_tokens_in_any_chunk(
    tmp_path: Path,
    invalid_row: int,
    invalid_value: str,
) -> None:
    input_parquet = tmp_path / f"invalid_numeric_{invalid_row}.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=6)
    frame = pd.read_parquet(input_parquet)
    frame["feature"] = frame["feature"].astype("string")
    frame.loc[invalid_row, "feature"] = invalid_value
    frame.to_parquet(input_parquet, index=False)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[5])

    with pytest.raises(
        RuntimeError,
        match="Numeric feature 'feature' contains non-numeric or non-finite non-null values",
    ):
        fit_onehot_streaming_preprocessor(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=split,
            chunk_rows=2,
            train_limit=None,
            scale_features=True,
            expected_feature_columns=(
                "resource_eic",
                "nearest_station_number",
                "feature",
            ),
        )


def test_fixed_streaming_profile_preserves_all_missing_categorical_feature(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "all_missing_category.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=6)
    frame = pd.read_parquet(input_parquet)
    frame["daily_weather_code"] = pd.Series([pd.NA] * len(frame), dtype="Int64")
    frame.to_parquet(input_parquet, index=False)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[5])

    fitted = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=2,
        train_limit=None,
        scale_features=True,
        expected_feature_columns=(
            "resource_eic",
            "feature",
            "daily_weather_code",
        ),
    )

    assert fitted.preprocessor.numeric_feature_columns == ["feature"]
    assert fitted.preprocessor.categorical_feature_columns == [
        "resource_eic",
        "daily_weather_code",
    ]
    assert fitted.preprocessor.feature_columns == [
        "feature",
        "resource_eic",
        "daily_weather_code",
    ]
    assert fitted.preprocessor.categorical_levels["daily_weather_code"] == []
    native_matrix = chunk_to_streaming_matrix(frame.iloc[:1], fitted.preprocessor)
    assert native_matrix.shape == (1, 3)
    assert np.isnan(native_matrix[0, 2])


def test_streaming_transform_rejects_invalid_numeric_token_after_fit(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "valid_training.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=6)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[5])
    fitted = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=2,
        train_limit=None,
        scale_features=True,
        expected_feature_columns=("resource_eic", "feature"),
    )
    heldout_chunk = pd.DataFrame(
        {
            "resource_eic": ["resource_1"],
            "feature": ["bad-heldout-token"],
        }
    )

    with pytest.raises(
        RuntimeError,
        match="Numeric feature 'feature' contains non-numeric or non-finite non-null values",
    ):
        chunk_to_streaming_matrix(heldout_chunk, fitted.preprocessor)


def test_streaming_preprocessor_cache_reuses_fitted_state_without_source_scan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=12)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[10])
    cache_dir = tmp_path / "preprocessor_cache"
    first = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=3,
        train_limit=None,
        scale_features=True,
        cache_dir=cache_dir,
    )
    monkeypatch.setattr(
        streaming_preprocessing,
        "_fit_streaming_preprocessor",
        lambda **kwargs: pytest.fail("preprocessor source scan was repeated"),
    )

    second = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=3,
        train_limit=None,
        scale_features=True,
        cache_dir=cache_dir,
    )

    assert second.row_count == first.row_count
    assert (
        second.preprocessor.get_feature_names()
        == first.preprocessor.get_feature_names()
    )
    assert np.array_equal(second.class_counts, first.class_counts)
    cache_payload = json.loads(
        next(cache_dir.glob("preprocessor.*.json")).read_text(encoding="utf-8")
    )
    assert cache_payload["cache_contract_version"] == 7
    assert "numeric_fill_values" in cache_payload["preprocessor"]
    assert "medians" not in cache_payload["preprocessor"]


def test_streaming_preprocessor_cache_key_includes_fixed_feature_profile(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=12)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[10])
    cache_dir = tmp_path / "preprocessor_cache"

    numeric_only = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=3,
        train_limit=None,
        scale_features=True,
        expected_feature_columns=("feature",),
        cache_dir=cache_dir,
    )
    with_resource = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=3,
        train_limit=None,
        scale_features=True,
        expected_feature_columns=("feature", "resource_eic"),
        cache_dir=cache_dir,
    )

    assert numeric_only.preprocessor.feature_columns == ["feature"]
    assert with_resource.preprocessor.feature_columns == ["feature", "resource_eic"]
    assert len(list(cache_dir.glob("preprocessor.*.json"))) == 2


def test_streaming_preprocessor_cache_key_includes_sampling_chunk_and_seed(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=30)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[25])
    cache_dir = tmp_path / "preprocessor_cache"

    for chunk_rows, selection_random_state in ((3, 42), (4, 42), (4, 99)):
        fit_onehot_streaming_preprocessor(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=split,
            chunk_rows=chunk_rows,
            train_limit=None,
            sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
            class_count=2,
            cache_dir=cache_dir,
            selection_random_state=selection_random_state,
        )

    assert len(list(cache_dir.glob("preprocessor.*.json"))) == 3


def test_logistic_adapter_round_trip_preserves_header_based_missing_contract(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "logistic_missingness.parquet"
    timestamps = pd.date_range("2025-01-01", periods=6, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "timestamp": timestamps,
            "resource_eic": ["r1", "r2", "r1", "r2", "r1", "r2"],
            "unplanned_outage": [False] * 6,
            "daily_weather_code": pd.Series([pd.NA] * 6, dtype="Int64"),
            "nominal_power_mw": [100.0, np.nan, 300.0, 100.0, 200.0, 300.0],
            "asset_age_years": [10.0, 20.0, np.nan, 40.0, 50.0, 60.0],
            "actual_generation_coal_gas": [1.0, 2.0, 3.0, np.nan, 5.0, 6.0],
            "nrv_saldo_mw": [10.0, 20.0, 30.0, 40.0, np.nan, 60.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True, False, True, False, True],
        }
    )
    frame.to_parquet(input_parquet, index=False)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[5])
    cache_dir = tmp_path / "preprocessor_cache"

    first = _fit_streaming_logistic_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=2,
        train_limit=None,
        training_sampling_strategy=None,
        class_count=2,
        cache_dir=cache_dir,
    )[1]
    second = _fit_streaming_logistic_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=2,
        train_limit=None,
        training_sampling_strategy=None,
        class_count=2,
        cache_dir=cache_dir,
    )[1]

    assert isinstance(first, LogisticFeaturePreprocessor)
    assert first.get_feature_names() == second.get_feature_names()
    assert first.categorical_missing_indicator_columns == (
        "resource_eic",
        "daily_weather_code",
    )
    assert first.numeric_missing_indicator_source_columns == (
        "nominal_power_mw",
        "asset_age_years",
        "actual_generation_coal_gas",
        "nrv_saldo_mw",
    )
    assert first.base_preprocessor.numeric_fill_values[
        "nominal_power_mw"
    ] == pytest.approx(175.0)
    assert "resource_eic__missing" in first.get_feature_names()
    assert "daily_weather_code__missing" in first.get_feature_names()
    assert preprocessor_signature(first) == preprocessor_signature(second)
    assert preprocessor_signature(first) != preprocessor_signature(
        first.base_preprocessor
    )

    base_cache_contract = build_training_cache_contract(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        train_limit=None,
        preprocessor=first.base_preprocessor,
        sampling_strategy=None,
        class_count=2,
        feature_names=first.base_preprocessor.get_feature_names(),
        chunk_rows=2,
    )
    logistic_cache_contract = build_training_cache_contract(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        train_limit=None,
        preprocessor=first,
        sampling_strategy=None,
        class_count=2,
        feature_names=first.get_feature_names(),
        chunk_rows=2,
    )
    assert contract_digest(base_cache_contract) != contract_digest(
        logistic_cache_contract
    )

    artifact_path = tmp_path / "logistic_preprocessor.joblib"
    joblib.dump(first, artifact_path)
    loaded = joblib.load(artifact_path)
    assert preprocessor_signature(loaded) == preprocessor_signature(first)
    np.testing.assert_allclose(loaded.transform(frame), first.transform(frame))


def test_time_window_array_cache_is_reused_for_epoch_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=12)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[6])
    fitted = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=3,
        train_limit=None,
        scale_features=True,
    )
    cache_dir = tmp_path / "window_cache"
    first = write_streaming_time_window_arrays(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        start_timestamp=timestamps[6],
        end_timestamp=timestamps[10],
        chunk_rows=3,
        preprocessor=fitted.preprocessor,
        cache_dir=cache_dir,
        purge_hours=0,
        source_row_limit=None,
        feature_representation="onehot",
    )
    monkeypatch.setattr(
        streaming_runtime,
        "iter_streaming_time_window_chunks",
        lambda **kwargs: pytest.fail("validation source window was streamed again"),
    )

    second = write_streaming_time_window_arrays(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        start_timestamp=timestamps[6],
        end_timestamp=timestamps[10],
        chunk_rows=3,
        preprocessor=fitted.preprocessor,
        cache_dir=cache_dir,
        purge_hours=0,
        source_row_limit=None,
        feature_representation="onehot",
    )

    assert second == first
    assert first.row_count == 4
    assert first.feature_path.stat().st_size == (
        first.row_count * first.feature_count * np.dtype(np.float32).itemsize
    )


def test_onehot_train_arrays_are_reused_without_restreaming_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=12)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[10])
    fitted = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=3,
        train_limit=None,
        scale_features=True,
    )
    cache_dir = tmp_path / "train_array_cache"
    first = write_streaming_train_arrays(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=3,
        train_limit=None,
        row_count=fitted.row_count,
        preprocessor=fitted.preprocessor,
        cache_dir=cache_dir,
        class_count=2,
        feature_representation="onehot",
    )
    monkeypatch.setattr(
        streaming_runtime,
        "iter_sampled_streaming_partition_chunks",
        lambda **kwargs: pytest.fail("train source was streamed again"),
    )

    second = write_streaming_train_arrays(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=3,
        train_limit=None,
        row_count=fitted.row_count,
        preprocessor=fitted.preprocessor,
        cache_dir=cache_dir,
        class_count=2,
        feature_representation="onehot",
    )

    assert second == first
    assert first[0].stat().st_size == (
        fitted.row_count
        * len(fitted.preprocessor.get_feature_names())
        * np.dtype(np.float32).itemsize
    )


def test_heldout_predictions_share_one_source_pass_across_three_windows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=20)
    source_frame = pd.read_parquet(input_parquet)
    source_frame[RESOURCE_GROUP_ID_COLUMN] = source_frame["resource_eic"].map(
        {
            "resource_0": "plant_a",
            "resource_1": "plant_a",
            "resource_2": "plant_b",
        }
    )
    source_frame.to_parquet(input_parquet, index=False)
    fitted = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=StreamingSplit(split_strategy="time", split_timestamp=timestamps[6]),
        chunk_rows=4,
        train_limit=None,
        scale_features=True,
    )
    original_iterator = streaming_runtime.iter_outage_parquet_frame_batches
    source_passes = 0

    def counted_iterator(**kwargs: object) -> Iterator[pd.DataFrame]:
        nonlocal source_passes
        source_passes += 1
        yield from original_iterator(**kwargs)

    monkeypatch.setattr(
        streaming_runtime, "iter_outage_parquet_frame_batches", counted_iterator
    )

    heldout = collect_streaming_heldout_predictions(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split_plan=StreamingSplitPlan(
            split_strategy="time",
            test_split=StreamingSplit(
                split_strategy="time",
                split_timestamp=timestamps[14],
                purge_hours=1,
            ),
            calibration_start_timestamp=timestamps[6],
            threshold_start_timestamp=timestamps[10],
            test_start_timestamp=timestamps[14],
            purge_hours=1,
        ),
        chunk_rows=4,
        class_count=2,
        transform_chunk=fitted.preprocessor.transform,
        predict_features=lambda features: np.full((len(features), 2), 0.5, dtype=float),
        max_feature_sample_rows=2,
    )

    assert source_passes == 1
    assert len(heldout.calibration_target) == 3
    assert len(heldout.threshold_target) == 3
    assert len(heldout.test_target) == 6
    assert heldout.test_feature_sample.shape == (
        1,
        len(fitted.preprocessor.get_feature_names()),
    )
    np.testing.assert_array_equal(heldout.test_feature_sample_target, [0])
    np.testing.assert_array_equal(
        heldout.test_resource_group_id,
        source_frame.loc[14:, RESOURCE_GROUP_ID_COLUMN].to_numpy(dtype=object),
    )


def test_heldout_feature_sample_is_deterministic_and_class_stratified(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "rare_positive.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=30)
    frame = pd.read_parquet(input_parquet)
    frame[DEFAULT_ANALYTICS_TARGET_COLUMN] = False
    frame.loc[20, DEFAULT_ANALYTICS_TARGET_COLUMN] = True
    frame.to_parquet(input_parquet, index=False)
    split_plan = StreamingSplitPlan(
        split_strategy="time",
        test_split=StreamingSplit(
            split_strategy="time",
            split_timestamp=timestamps[15],
        ),
        calibration_start_timestamp=timestamps[5],
        threshold_start_timestamp=timestamps[10],
        test_start_timestamp=timestamps[15],
    )

    def collect(chunk_rows: int) -> StreamingHeldoutPredictions:
        return collect_streaming_heldout_predictions(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split_plan=split_plan,
            chunk_rows=chunk_rows,
            class_count=2,
            transform_chunk=lambda chunk: chunk[["feature"]].to_numpy(dtype=np.float32),
            predict_features=lambda features: np.full(
                (len(features), 2), 0.5, dtype=float
            ),
            max_feature_sample_rows=6,
        )

    first = collect(3)
    second = collect(7)

    np.testing.assert_array_equal(first.test_feature_sample_target, [0, 0, 0, 1])
    np.testing.assert_array_equal(
        first.test_feature_sample_target, second.test_feature_sample_target
    )
    np.testing.assert_array_equal(first.test_feature_sample, second.test_feature_sample)


def test_streaming_preprocessor_statistics_include_median_imputed_rows(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics_with_missing_values.parquet"
    timestamps = pd.date_range("2025-01-01", periods=6, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "timestamp": timestamps,
            "feature": [1.0, np.nan, 2.0, np.nan, 9.0, 100.0],
            "entirely_missing": [np.nan] * 6,
            "unplanned_outage": [False] * 6,
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True, False, True, False, True],
        }
    )
    frame.to_parquet(input_parquet, index=False)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[5])

    streaming = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=2,
        train_limit=None,
        scale_features=True,
    ).preprocessor
    batch = FeaturePreprocessor(
        scale_features=True,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
    ).fit(
        frame.iloc[:5],
        feature_columns=["feature", "entirely_missing", "unplanned_outage"],
    )

    for column in ("feature", "entirely_missing"):
        assert streaming.numeric_fill_values[column] == pytest.approx(
            batch.numeric_fill_values[column]
        )
        assert streaming.means[column] == pytest.approx(batch.means[column])
        assert streaming.scales[column] == pytest.approx(batch.scales[column])

    np.testing.assert_allclose(
        streaming.transform(frame.iloc[:5]),
        batch.transform(frame.iloc[:5]),
    )


def test_split_plan_purges_every_chronological_boundary_and_honors_source_limit(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=2_400)
    frame = pd.read_parquet(input_parquet)
    frame[DEFAULT_ANALYTICS_TARGET_COLUMN] = np.arange(len(frame)) % 2 == 0
    frame.to_parquet(input_parquet, index=False)
    split_plan = infer_model_streaming_split_plan(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        limit=2_200,
        chunk_rows=113,
    )

    assert MODEL_SAFE_PURGE_HOURS == 168
    assert MODEL_SAFE_PURGE_HOURS >= max(
        upper_hour for _, upper_hour in ANALYTICS_TARGET_WINDOWS_HOURS
    )
    assert split_plan.purge_hours == MODEL_SAFE_PURGE_HOURS
    assert split_plan.source_row_limit == 2_200
    assert split_plan.validation_start_timestamp == timestamps[1_056]
    assert split_plan.calibration_start_timestamp == timestamps[1_320]
    train_split = StreamingSplit(
        split_strategy="time",
        split_timestamp=split_plan.calibration_start_timestamp,
        purge_hours=split_plan.purge_hours,
        source_row_limit=split_plan.source_row_limit,
    )
    train_frame = pd.concat(
        iter_streaming_partition_chunks(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=train_split,
            split_partition="train",
            chunk_rows=127,
        ),
        ignore_index=True,
    )
    calibration_frame = pd.concat(
        iter_streaming_time_window_chunks(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            start_timestamp=split_plan.calibration_start_timestamp,
            end_timestamp=split_plan.threshold_start_timestamp,
            chunk_rows=127,
            purge_hours=split_plan.purge_hours,
            source_row_limit=split_plan.source_row_limit,
        ),
        ignore_index=True,
    )
    test_frame = pd.concat(
        iter_streaming_partition_chunks(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=split_plan.test_split,
            split_partition="test",
            chunk_rows=127,
        ),
        ignore_index=True,
    )

    assert train_frame[
        "timestamp"
    ].max() < split_plan.calibration_start_timestamp - pd.Timedelta(
        hours=MODEL_SAFE_PURGE_HOURS
    )
    assert calibration_frame[
        "timestamp"
    ].max() < split_plan.threshold_start_timestamp - pd.Timedelta(
        hours=MODEL_SAFE_PURGE_HOURS
    )
    assert test_frame["timestamp"].min() == split_plan.test_start_timestamp
    assert test_frame["timestamp"].max() == timestamps[2_199]


def test_batch_time_split_uses_the_same_model_safe_purge() -> None:
    timestamps = pd.date_range("2025-01-01", periods=500, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {
            "timestamp": timestamps,
            "resource_eic": "resource_1",
            DEFAULT_ANALYTICS_TARGET_COLUMN: False,
        }
    )

    train_frame, test_frame = split_train_test_by_time(
        frame,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
    )

    purge_delta = pd.Timedelta(hours=MODEL_SAFE_PURGE_HOURS)
    assert train_frame["timestamp"].max() < (
        test_frame["timestamp"].min() - purge_delta
    )
    assert test_frame["timestamp"].min() == timestamps[400]


@pytest.mark.parametrize(
    ("resource_count", "expected_counts"),
    [
        (4, {"train": 1, "calibration": 1, "threshold": 1, "test": 1}),
        (10, {"train": 6, "calibration": 1, "threshold": 1, "test": 2}),
        (11, {"train": 7, "calibration": 1, "threshold": 1, "test": 2}),
        (34, {"train": 21, "calibration": 3, "threshold": 3, "test": 7}),
        (35, {"train": 19, "calibration": 4, "threshold": 4, "test": 8}),
        (36, {"train": 20, "calibration": 4, "threshold": 4, "test": 8}),
        (37, {"train": 21, "calibration": 4, "threshold": 4, "test": 8}),
        (38, {"train": 22, "calibration": 4, "threshold": 4, "test": 8}),
        (72, {"train": 44, "calibration": 7, "threshold": 7, "test": 14}),
    ],
)
def test_resource_partition_counts_apply_test_floor_at_one_cluster_shortfall(
    resource_count: int,
    expected_counts: dict[str, int],
) -> None:
    assert streaming_runtime._resource_partition_counts(resource_count) == (
        expected_counts
    )


def test_resource_split_plan_is_cached_and_uses_four_disjoint_partitions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "resources.parquet"
    resources = [f"resource_{index:02d}" for index in range(20)]
    pd.DataFrame(
        {
            "timestamp": pd.date_range(
                "2025-01-01",
                periods=40,
                freq="h",
                tz="UTC",
            ),
            "resource_eic": np.repeat(resources, 2),
            "feature": np.arange(40, dtype=float),
            "unplanned_outage": [False] * 40,
            DEFAULT_ANALYTICS_TARGET_COLUMN: np.tile([False, True], 20),
        }
    ).to_parquet(input_parquet, index=False)

    first = infer_model_streaming_split_plan(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        chunk_rows=7,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        validate_class_coverage=False,
    )
    resource_cache_path = next(
        tmp_path.glob("resources.parquet.resource_partitions.*.json")
    )
    stale_cache = json.loads(resource_cache_path.read_text(encoding="utf-8"))
    stale_cache["contract"]["version"] = RESOURCE_PARTITION_CACHE_VERSION - 1
    resource_cache_path.write_text(json.dumps(stale_cache), encoding="utf-8")
    second = infer_model_streaming_split_plan(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        chunk_rows=7,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        validate_class_coverage=False,
    )

    assert first == second
    rebuilt_cache = json.loads(resource_cache_path.read_text(encoding="utf-8"))
    assert rebuilt_cache["contract"]["version"] == RESOURCE_PARTITION_CACHE_VERSION
    monkeypatch.setattr(
        streaming_runtime.np.random,
        "default_rng",
        lambda *_args, **_kwargs: pytest.fail("cached resource split was reshuffled"),
    )
    third = infer_model_streaming_split_plan(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        chunk_rows=7,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        validate_class_coverage=False,
    )

    assert third == first
    assert (
        deserialize_streaming_split_plan(serialize_streaming_split_plan(first)) == first
    )
    assert len(first.train_resources) == 12
    assert len(first.calibration_resources) == 2
    assert len(first.threshold_resources) == 2
    assert len(first.test_split.test_resources) == 4
    assigned = (
        first.train_resources
        | first.calibration_resources
        | first.threshold_resources
        | first.test_split.test_resources
    )
    assert assigned == frozenset(resources)
    resource_cache_paths = list(
        tmp_path.glob("resources.parquet.resource_partitions.*.json")
    )
    assert len(resource_cache_paths) == 1
    resource_cache = json.loads(resource_cache_paths[0].read_text(encoding="utf-8"))
    assert resource_cache["contract"]["version"] == RESOURCE_PARTITION_CACHE_VERSION
    assert resource_cache["contract"]["partition_count_policy"] == (
        "rounded_nominal_with_eight_cluster_floor_at_one_cluster_shortfall"
    )
    assert resource_cache["contract"]["required_test_cluster_count"] == 8
    assert resource_cache["contract"]["partition_counts"] == {
        "train": 12,
        "calibration": 2,
        "threshold": 2,
        "test": 4,
    }
    assert set(resource_cache["target_class_counts"]) == {
        "train",
        "calibration",
        "threshold",
        "test",
    }
    assert all(
        counts["positives"] > 0 and counts["negatives"] > 0
        for counts in resource_cache["target_class_counts"].values()
    )

    fit_split = fit_split_from_plan(first)
    fit_frame = pd.concat(
        iter_streaming_partition_chunks(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=fit_split,
            split_partition="train",
            chunk_rows=7,
        ),
        ignore_index=True,
    )
    assert set(fit_frame["resource_eic"]) == set(first.train_resources)


def test_paired_and_smard_resource_splits_keep_shared_plants_together(
    tmp_path: Path,
) -> None:
    resources = [f"resource_{index:02d}" for index in range(20)]
    resource_groups = {
        resource: f"plant_{index // 2:02d}" for index, resource in enumerate(resources)
    }
    common_data = {
        "timestamp": pd.date_range(
            "2025-01-01",
            periods=40,
            freq="h",
            tz="UTC",
        ),
        "resource_eic": np.repeat(resources, 2),
        RESOURCE_GROUP_ID_COLUMN: np.repeat(
            [resource_groups[resource] for resource in resources], 2
        ),
        "feature": np.arange(40, dtype=float),
        "unplanned_outage": [False] * 40,
        DEFAULT_ANALYTICS_TARGET_COLUMN: np.tile([False, True], 20),
    }
    paired_parquet = tmp_path / "paired.parquet"
    smard_parquet = tmp_path / "smard.parquet"
    pd.DataFrame(common_data).to_parquet(paired_parquet, index=False)
    pd.DataFrame(
        {**common_data, "smard_generation_mw": np.arange(40, dtype=float)}
    ).to_parquet(smard_parquet, index=False)

    paired_plan = infer_model_streaming_split_plan(
        input_parquet=paired_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        chunk_rows=7,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        validate_class_coverage=False,
    )
    smard_plan = infer_model_streaming_split_plan(
        input_parquet=smard_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        chunk_rows=7,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        validate_class_coverage=False,
    )

    assert paired_plan == smard_plan
    resource_partitions = {
        **{resource: "train" for resource in paired_plan.train_resources},
        **{resource: "calibration" for resource in paired_plan.calibration_resources},
        **{resource: "threshold" for resource in paired_plan.threshold_resources},
        **{resource: "test" for resource in paired_plan.test_split.test_resources},
    }
    for resource_group in set(resource_groups.values()):
        group_resources = {
            resource
            for resource, group in resource_groups.items()
            if group == resource_group
        }
        assert len({resource_partitions[resource] for resource in group_resources}) == 1

    cache_path = next(tmp_path.glob("paired.parquet.resource_partitions.*.json"))
    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    assert cache["contract"]["partition_policy"] == (
        "target_blind_seeded_resource_group_shuffle_attempt_0"
    )
    assert set().union(*map(set, cache["resource_group_partitions"].values())) == set(
        resource_groups.values()
    )


def test_resource_partitioning_rejects_insufficient_positive_resources() -> None:
    resources = frozenset({"r0", "r1", "r2", "r3"})
    resource_class_counts = {
        "r0": {"rows": 2, "positives": 1, "negatives": 1},
        "r1": {"rows": 2, "positives": 1, "negatives": 1},
        "r2": {"rows": 2, "positives": 1, "negatives": 1},
        "r3": {"rows": 2, "positives": 0, "negatives": 2},
    }

    with pytest.raises(RuntimeError, match="positive-bearing resources=3"):
        partition_resources_with_class_coverage(
            resources,
            partition_counts={
                "train": 1,
                "calibration": 1,
                "threshold": 1,
                "test": 1,
            },
            resource_class_counts=resource_class_counts,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        )


def test_resource_partitioning_rejects_seeded_attempt_zero_without_coverage() -> None:
    resources = frozenset(f"r{index}" for index in range(8))
    positive_resources = {"r0", "r1", "r2", "r5"}
    resource_class_counts = {
        resource: {
            "rows": 2,
            "positives": int(resource in positive_resources),
            "negatives": 2 - int(resource in positive_resources),
        }
        for resource in resources
    }

    with pytest.raises(RuntimeError, match="invalid partitions"):
        partition_resources_with_class_coverage(
            resources,
            partition_counts={
                "train": 2,
                "calibration": 2,
                "threshold": 2,
                "test": 2,
            },
            resource_class_counts=resource_class_counts,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        )


def test_resource_heldout_predictions_use_one_source_pass(tmp_path: Path) -> None:
    input_parquet = tmp_path / "resources.parquet"
    resources = [f"resource_{index:02d}" for index in range(20)]
    pd.DataFrame(
        {
            "timestamp": pd.date_range(
                "2025-01-01",
                periods=40,
                freq="h",
                tz="UTC",
            ),
            "resource_eic": np.repeat(resources, 2),
            "feature": np.arange(40, dtype=float),
            "unplanned_outage": [False] * 40,
            DEFAULT_ANALYTICS_TARGET_COLUMN: np.tile([False, True], 20),
        }
    ).to_parquet(input_parquet, index=False)
    split_plan = infer_model_streaming_split_plan(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        chunk_rows=7,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        validate_class_coverage=False,
    )
    original_iterator = streaming_runtime.iter_outage_parquet_frame_batches
    source_passes = 0

    def counted_iterator(**kwargs: object) -> Iterator[pd.DataFrame]:
        nonlocal source_passes
        source_passes += 1
        yield from original_iterator(**kwargs)

    streaming_runtime.iter_outage_parquet_frame_batches = counted_iterator
    try:
        heldout = collect_streaming_heldout_predictions(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split_plan=split_plan,
            chunk_rows=7,
            class_count=2,
            transform_chunk=lambda frame: frame[["feature"]].to_numpy(dtype=np.float32),
            predict_features=lambda features: np.full(
                (len(features), 2),
                0.5,
                dtype=float,
            ),
            max_feature_sample_rows=3,
        )
    finally:
        streaming_runtime.iter_outage_parquet_frame_batches = original_iterator

    assert source_passes == 1
    assert len(heldout.calibration_target) == 4
    assert len(heldout.threshold_target) == 4
    assert len(heldout.test_target) == 8
    assert heldout.test_feature_sample.shape == (3, 1)
    assert np.bincount(heldout.test_feature_sample_target, minlength=2).tolist() == [
        1,
        2,
    ]
    assert heldout.test_timestamp.dtype == np.dtype("datetime64[ns]")
    assert heldout.test_resource_eic.shape == heldout.test_target.shape
    assert heldout.test_resource_group_id.shape == heldout.test_target.shape
    np.testing.assert_array_equal(
        heldout.test_resource_group_id,
        heldout.test_resource_eic,
    )


def test_case_control_sampling_changes_train_only(tmp_path: Path) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=100)
    source_frame = pd.read_parquet(input_parquet)
    source_frame[DEFAULT_ANALYTICS_TARGET_COLUMN] = False
    source_frame.loc[[0, 20, 40, 60], DEFAULT_ANALYTICS_TARGET_COLUMN] = True
    source_frame.to_parquet(input_parquet, index=False)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[80])

    sampled_train = pd.concat(
        iter_sampled_streaming_partition_chunks(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=split,
            split_partition="train",
            chunk_rows=17,
            sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
            class_count=2,
        ),
        ignore_index=True,
    )
    natural_test = pd.concat(
        iter_streaming_partition_chunks(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=split,
            split_partition="test",
            chunk_rows=17,
        ),
        ignore_index=True,
    )

    assert len(sampled_train) == 40
    assert len(natural_test) == 20
    assert natural_test["timestamp"].tolist() == timestamps[80:].tolist()


def test_training_cache_contract_changes_with_split_limit_and_preprocessor(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=10)
    preprocessor = FeaturePreprocessor(
        feature_columns=["feature"],
        numeric_feature_columns=["feature"],
        output_feature_names=["feature"],
        numeric_fill_values={"feature": 12.0},
        means={"feature": 12.0},
        scales={"feature": 1.0},
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
    )
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[8])
    base_contract = build_training_cache_contract(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        train_limit=None,
        preprocessor=preprocessor,
        sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        class_count=2,
        feature_names=["feature"],
        chunk_rows=2,
    )
    limited_contract = build_training_cache_contract(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        train_limit=5,
        preprocessor=preprocessor,
        sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        class_count=2,
        feature_names=["feature"],
        chunk_rows=2,
    )
    different_chunk_contract = build_training_cache_contract(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        train_limit=None,
        preprocessor=preprocessor,
        sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        class_count=2,
        feature_names=["feature"],
        chunk_rows=3,
    )
    different_seed_contract = build_training_cache_contract(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        train_limit=None,
        preprocessor=preprocessor,
        sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        class_count=2,
        feature_names=["feature"],
        chunk_rows=2,
        selection_random_state=99,
    )

    assert contract_digest(base_contract) != contract_digest(limited_contract)
    assert contract_digest(base_contract) != contract_digest(different_chunk_contract)
    assert contract_digest(base_contract) != contract_digest(different_seed_contract)


def _current_time_split_plan_contract() -> dict[str, object]:
    timestamps = pd.date_range("2025-01-01", periods=5, freq="h", tz="UTC")
    return serialize_streaming_split_plan(
        StreamingSplitPlan(
            split_strategy="time",
            test_split=StreamingSplit(
                split_strategy="time",
                split_timestamp=timestamps[4],
                purge_hours=168,
            ),
            validation_start_timestamp=timestamps[0],
            calibration_start_timestamp=timestamps[1],
            threshold_start_timestamp=timestamps[2],
            test_start_timestamp=timestamps[4],
            purge_hours=168,
        )
    )


class _FakeNativeBooster:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def save_model(self, filename: str) -> None:
        Path(filename).write_bytes(self.payload)


def _current_lightgbm_bundle(input_parquet: Path) -> dict[str, object]:
    return {
        "bundle_contract": build_bundle_contract(model_family="analytics_lightgbm"),
        "data_contract": {
            "version": MODEL_DATA_CONTRACT_VERSION,
            "input_signature": input_file_signature(input_parquet),
            "target_column": DEFAULT_ANALYTICS_TARGET_COLUMN,
            "split_plan": _current_time_split_plan_contract(),
            "preprocessor_signature": None,
        },
        "information_set": "known_at_t",
        "split_strategy": "time",
    }


def _current_logistic_bundle(
    input_parquet: Path,
    *,
    model_profile: str = "baseline",
) -> dict[str, object]:
    return {
        "bundle_contract": build_bundle_contract(
            model_family="analytics_logistic_regression"
        ),
        "data_contract": {
            "version": MODEL_DATA_CONTRACT_VERSION,
            "input_signature": input_file_signature(input_parquet),
            "target_column": DEFAULT_ANALYTICS_TARGET_COLUMN,
            "split_plan": _current_time_split_plan_contract(),
            "source_limit": None,
            "train_limit": None,
            "training_sampling_strategy": None,
            "preprocessor_signature": None,
        },
        "information_set": "known_at_t",
        "information_set_metadata": {"model_type": model_profile},
        "split_strategy": "time",
    }


def _retained_v4_file_signature(
    path: Path,
    *,
    stored_path: str | None = None,
) -> dict[str, int | str]:
    sample_bytes = 64 * 1024
    stat = path.stat()
    digest = blake2b(digest_size=20)
    with path.open("rb") as file:
        digest.update(file.read(sample_bytes))
        if stat.st_size > sample_bytes:
            file.seek(max(0, stat.st_size - sample_bytes))
            digest.update(file.read(sample_bytes))
    return {
        "path": stored_path or str(path.resolve()),
        "size_bytes": int(stat.st_size),
        "mtime_ns": int(stat.st_mtime_ns),
        "edge_blake2b": digest.hexdigest(),
    }


def _publish_retained_bundle_fixture(
    tmp_path: Path,
    *,
    model_family: str,
) -> dict[str, Path | dict[str, object]]:
    filenames = {
        "analytics_lightgbm": "lightgbm_model.joblib",
        "analytics_logistic_regression": "logistic_regression_model.joblib",
        "analytics_naive_current_state": "naive_current_state_model.joblib",
    }
    input_parquet = tmp_path / "known_at_t.parquet"
    input_parquet.write_bytes(
        b"input-prefix".ljust(64 * 1024, b"p")
        + b"input-middle"
        + b"input-suffix".rjust(64 * 1024, b"s")
    )
    run_root = tmp_path / "run" / "default"
    model_dir = run_root / "model"
    analysis_dir = run_root / "analysis"
    model_dir.mkdir(parents=True)
    analysis_dir.mkdir()
    model_path = model_dir / filenames[model_family]
    bundle_contract = build_bundle_contract(model_family=model_family)
    if model_family == "analytics_logistic_regression":
        bundle_contract["model_version"] = 10
    bundle: dict[str, object] = {
        "bundle_contract": bundle_contract,
        "data_contract": {
            "version": 4,
            "input_signature": _retained_v4_file_signature(
                input_parquet,
                stored_path="/historical/model-data/known_at_t.parquet",
            ),
            "target_column": DEFAULT_ANALYTICS_TARGET_COLUMN,
            "split_plan": _current_time_split_plan_contract(),
            "source_limit": None,
            "train_limit": None,
            "training_sampling_strategy": None,
            "preprocessor_signature": None,
        },
        "information_set": "known_at_t",
        "split_strategy": "time",
    }
    if model_family in {
        "analytics_lightgbm",
        "analytics_logistic_regression",
    }:
        bundle["information_set_metadata"] = {"model_type": "baseline"}
    else:
        bundle["cohort_profile"] = "baseline"

    additional_artifacts: dict[str, Path] = {}
    booster_path: Path | None = None
    if model_family == "analytics_lightgbm":
        generation = "a" * 32
        booster_path = model_path.with_name(
            f"{model_path.stem}.{generation}.txt"
        )
        booster_path.write_bytes(b"retained native booster")
        bundle["booster_model_file"] = (
            f"/historical/model/{booster_path.name}"
        )
        bundle["native_booster_contract"] = {
            "version": 1,
            "generation": generation,
            "signature": _retained_v4_file_signature(
                booster_path,
                stored_path=f"/historical/model/{booster_path.name}",
            ),
        }
        additional_artifacts["native_booster"] = booster_path

    joblib.dump(bundle, model_path)
    test_predictions = analysis_dir / "test_predictions.parquet"
    metrics_json = analysis_dir / "metrics.json"
    metrics_csv = analysis_dir / "metrics.csv"
    test_predictions.write_bytes(b"predictions")
    metrics_json.write_text("{}", encoding="utf-8")
    metrics_csv.write_text("metric,value\nrows,1\n", encoding="utf-8")
    fixture: dict[str, Path | dict[str, object]] = {
        "run_root": run_root,
        "model_path": model_path,
        "input_parquet": input_parquet,
        "test_predictions": test_predictions,
        "metrics_json": metrics_json,
        "metrics_csv": metrics_csv,
        "bundle": bundle,
    }
    if booster_path is not None:
        fixture["booster_path"] = booster_path
    _republish_retained_bundle_fixture(fixture)
    return fixture


def _republish_retained_bundle_fixture(
    fixture: Mapping[str, Path | dict[str, object]],
) -> None:
    model_path = fixture["model_path"]
    run_root = fixture["run_root"]
    bundle = fixture["bundle"]
    assert isinstance(model_path, Path)
    assert isinstance(run_root, Path)
    assert isinstance(bundle, dict)
    bundle_contract = bundle["bundle_contract"]
    assert isinstance(bundle_contract, dict)
    additional_artifacts = (
        {"native_booster": fixture["booster_path"]}
        if "booster_path" in fixture
        else None
    )
    publish_run_generation(
        run_root,
        run_id=new_run_id(),
        context=RunGenerationContext(
            family=str(bundle_contract["model_family"]),
            profile="baseline",
            target=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split="time",
            information_set="known_at_t",
            run_variant="default",
            input_batch=None,
        ),
        model_bundle=model_path,
        test_predictions=fixture["test_predictions"],
        metrics_json=fixture["metrics_json"],
        metrics_csv=fixture["metrics_csv"],
        additional_artifacts=additional_artifacts,
    )


@pytest.mark.parametrize(
    "model_family",
    (
        "analytics_lightgbm",
        "analytics_logistic_regression",
        "analytics_naive_current_state",
    ),
)
def test_manifest_bound_data_v4_bundle_loads_normalized_without_rewrite(
    tmp_path: Path,
    model_family: str,
) -> None:
    fixture = _publish_retained_bundle_fixture(
        tmp_path,
        model_family=model_family,
    )
    model_path = fixture["model_path"]
    input_parquet = fixture["input_parquet"]
    assert isinstance(model_path, Path)
    assert isinstance(input_parquet, Path)
    serialized_bytes = model_path.read_bytes()

    loaded = load_current_model_bundle(
        model_path,
        expected_model_family=model_family,
        expected_input_parquet=input_parquet,
        expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        expected_split_strategy="time",
        expected_information_set="known_at_t",
        expected_model_profile="baseline",
        require_full_run=True,
    )

    assert model_path.read_bytes() == serialized_bytes
    assert loaded["data_contract"]["version"] == MODEL_DATA_CONTRACT_VERSION
    assert loaded["data_contract"]["input_signature"] == input_file_signature(
        input_parquet
    )
    if model_family == "analytics_lightgbm":
        assert (
            loaded["native_booster_contract"]["version"]
            == LIGHTGBM_BOOSTER_CONTRACT_VERSION
        )
        booster_path = fixture["booster_path"]
        assert isinstance(booster_path, Path)
        assert loaded["booster_model_file"] == str(booster_path.resolve())
        assert loaded["native_booster_contract"][
            "signature"
        ] == input_file_signature(booster_path)


def test_retained_bundle_requires_its_run_manifest_binding(tmp_path: Path) -> None:
    fixture = _publish_retained_bundle_fixture(
        tmp_path,
        model_family="analytics_logistic_regression",
    )
    model_path = fixture["model_path"]
    input_parquet = fixture["input_parquet"]
    run_root = fixture["run_root"]
    assert isinstance(model_path, Path)
    assert isinstance(input_parquet, Path)
    assert isinstance(run_root, Path)
    (run_root / "run_manifest.json").unlink()

    with pytest.raises(StaleModelArtifactError, match="run manifest"):
        load_current_model_bundle(
            model_path,
            expected_model_family="analytics_logistic_regression",
            expected_input_parquet=input_parquet,
            expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            expected_split_strategy="time",
            expected_information_set="known_at_t",
            expected_model_profile="baseline",
        )


@pytest.mark.parametrize("schema_change", ("missing", "extra", "bad_edge"))
def test_retained_bundle_rejects_nonexact_data_v4_signature(
    tmp_path: Path,
    schema_change: str,
) -> None:
    fixture = _publish_retained_bundle_fixture(
        tmp_path,
        model_family="analytics_logistic_regression",
    )
    model_path = fixture["model_path"]
    input_parquet = fixture["input_parquet"]
    bundle = fixture["bundle"]
    assert isinstance(model_path, Path)
    assert isinstance(input_parquet, Path)
    assert isinstance(bundle, dict)
    data_contract = bundle["data_contract"]
    assert isinstance(data_contract, dict)
    signature = data_contract["input_signature"]
    assert isinstance(signature, dict)
    if schema_change == "missing":
        del signature["mtime_ns"]
    elif schema_change == "extra":
        signature["sample_bytes"] = 64 * 1024
    else:
        signature["edge_blake2b"] = "0" * 40
    joblib.dump(bundle, model_path)
    _republish_retained_bundle_fixture(fixture)

    with pytest.raises(StaleModelArtifactError, match="retained"):
        load_current_model_bundle(
            model_path,
            expected_model_family="analytics_logistic_regression",
            expected_input_parquet=input_parquet,
            expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            expected_split_strategy="time",
            expected_information_set="known_at_t",
            expected_model_profile="baseline",
        )


@pytest.mark.parametrize(
    "contract_change",
    ("extra", "wrong_version", "wrong_generation", "wrong_path", "wrong_edge"),
)
def test_retained_lightgbm_bundle_rejects_nonexact_booster_v1_contract(
    tmp_path: Path,
    contract_change: str,
) -> None:
    fixture = _publish_retained_bundle_fixture(
        tmp_path,
        model_family="analytics_lightgbm",
    )
    model_path = fixture["model_path"]
    input_parquet = fixture["input_parquet"]
    bundle = fixture["bundle"]
    assert isinstance(model_path, Path)
    assert isinstance(input_parquet, Path)
    assert isinstance(bundle, dict)
    booster_contract = bundle["native_booster_contract"]
    assert isinstance(booster_contract, dict)
    if contract_change == "extra":
        booster_contract["hash_algorithm"] = "blake2b"
    elif contract_change == "wrong_version":
        booster_contract["version"] = LIGHTGBM_BOOSTER_CONTRACT_VERSION
    elif contract_change == "wrong_generation":
        booster_contract["generation"] = "not-a-generation"
    elif contract_change == "wrong_path":
        bundle["booster_model_file"] = "/historical/model/other.txt"
    else:
        signature = booster_contract["signature"]
        assert isinstance(signature, dict)
        signature["edge_blake2b"] = "0" * 40
    joblib.dump(bundle, model_path)
    _republish_retained_bundle_fixture(fixture)

    with pytest.raises(StaleModelArtifactError, match="retained"):
        load_current_model_bundle(
            model_path,
            expected_model_family="analytics_lightgbm",
            expected_input_parquet=input_parquet,
            expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            expected_split_strategy="time",
            expected_information_set="known_at_t",
            expected_model_profile="baseline",
        )


def test_retained_reader_does_not_change_current_writer_versions() -> None:
    assert MODEL_BUNDLE_CONTRACT_VERSION == 1
    assert MODEL_DATA_CONTRACT_VERSION == 5
    assert LIGHTGBM_BOOSTER_CONTRACT_VERSION == 2
    assert CURRENT_MODEL_VERSIONS == {
        "analytics_lightgbm": 6,
        "analytics_logistic_regression": 11,
        "analytics_naive_current_state": 4,
    }


def _legacy_preprocessor_signature(preprocessor: object) -> dict[str, object]:
    state = asdict(preprocessor)
    if isinstance(preprocessor, LogisticFeaturePreprocessor):
        feature_state = state["base_preprocessor"]
    else:
        feature_state = state
    assert isinstance(feature_state, dict)
    feature_state["medians"] = feature_state.pop("numeric_fill_values")
    return {
        "type": f"{type(preprocessor).__module__}.{type(preprocessor).__qualname__}",
        "digest": contract_digest(state),
    }


def _use_legacy_numeric_fill_values_field(
    preprocessor: FeaturePreprocessor,
) -> None:
    state = vars(preprocessor)
    state["medians"] = state.pop("numeric_fill_values")


def test_input_file_signature_hashes_complete_content_only(tmp_path: Path) -> None:
    prefix = b"a" * (64 * 1024)
    middle = b"b" * (64 * 1024)
    suffix = b"c" * (64 * 1024)
    content = prefix + middle + suffix
    input_path = tmp_path / "input.parquet"
    input_path.write_bytes(content)

    signature = input_file_signature(input_path)

    assert signature == sha256(content).hexdigest()
    assert len(signature) == 64

    relocated_path = tmp_path / "relocated.parquet"
    relocated_path.write_bytes(content)
    relocated_stat = relocated_path.stat()
    os.utime(
        relocated_path,
        ns=(
            relocated_stat.st_atime_ns,
            relocated_stat.st_mtime_ns + 2_000_000_000,
        ),
    )
    assert input_file_signature(relocated_path) == signature

    changed_content = prefix + (b"d" * len(middle)) + suffix
    input_path.write_bytes(changed_content)
    assert len(changed_content) == len(content)
    assert input_file_signature(input_path) != signature


def test_atomic_joblib_dump_preserves_previous_artifact_on_write_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact_path = tmp_path / "model.joblib"
    atomic_joblib_dump({"generation": "old"}, artifact_path)
    previous_bytes = artifact_path.read_bytes()

    def fail_dump(value: object, filename: str | Path, *, compress: int) -> None:
        del value, compress
        Path(filename).write_bytes(b"partial")
        raise OSError("simulated serialization failure")

    monkeypatch.setattr(artifact_contract_module.joblib, "dump", fail_dump)

    with pytest.raises(OSError, match="simulated serialization failure"):
        atomic_joblib_dump({"generation": "new"}, artifact_path)

    assert artifact_path.read_bytes() == previous_bytes
    assert not list(tmp_path.glob(f".{artifact_path.name}.*.tmp"))


def test_lightgbm_bundle_atomically_commits_immutable_booster_generations(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"timestamp": [pd.Timestamp("2025-01-01T00:00:00Z")]}).to_parquet(
        input_parquet,
        index=False,
    )
    artifact_path = tmp_path / "lightgbm_model.joblib"
    bundle = _current_lightgbm_bundle(input_parquet)

    first_booster_path = publish_lightgbm_bundle(
        booster=_FakeNativeBooster(b"first booster"),
        bundle=bundle,
        model_path=artifact_path,
    )
    first_loaded_bundle = joblib.load(artifact_path)
    second_booster_path = publish_lightgbm_bundle(
        booster=_FakeNativeBooster(b"second booster"),
        bundle=bundle,
        model_path=artifact_path,
    )

    assert first_booster_path != second_booster_path
    assert first_booster_path.read_bytes() == b"first booster"
    assert second_booster_path.read_bytes() == b"second booster"
    assert first_loaded_bundle["booster_model_file"] == str(
        first_booster_path.resolve()
    )
    loaded = load_current_model_bundle(
        artifact_path,
        expected_model_family="analytics_lightgbm",
        expected_input_parquet=input_parquet,
        expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        expected_split_strategy="time",
        expected_information_set="known_at_t",
    )
    assert loaded["booster_model_file"] == str(second_booster_path.resolve())
    assert loaded["native_booster_contract"]["signature"] == input_file_signature(
        second_booster_path
    )

    second_booster_path.write_bytes(b"tampered booster")
    with pytest.raises(StaleModelArtifactError, match="committed signature"):
        load_current_model_bundle(
            artifact_path,
            expected_model_family="analytics_lightgbm",
            expected_input_parquet=input_parquet,
            expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            expected_split_strategy="time",
            expected_information_set="known_at_t",
        )


def test_current_lightgbm_loader_accepts_relocated_complete_model_directory(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"timestamp": [pd.Timestamp("2025-01-01T00:00:00Z")]}).to_parquet(
        input_parquet,
        index=False,
    )
    original_model_dir = tmp_path / "original-model"
    original_model_dir.mkdir()
    original_artifact_path = original_model_dir / "lightgbm_model.joblib"
    original_booster_path = publish_lightgbm_bundle(
        booster=_FakeNativeBooster(b"portable booster"),
        bundle=_current_lightgbm_bundle(input_parquet),
        model_path=original_artifact_path,
    )
    stored_bundle = joblib.load(original_artifact_path)
    assert stored_bundle["booster_model_file"] == str(original_booster_path.resolve())
    linux_booster_path = f"/mnt/archive/{original_booster_path.name}"
    stored_bundle["booster_model_file"] = linux_booster_path
    joblib.dump(stored_bundle, original_artifact_path)

    relocated_model_dir = original_model_dir.replace(tmp_path / "relocated-model")
    relocated_artifact_path = relocated_model_dir / original_artifact_path.name
    loaded = load_current_model_bundle(
        relocated_artifact_path,
        expected_model_family="analytics_lightgbm",
        expected_input_parquet=input_parquet,
        expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        expected_split_strategy="time",
        expected_information_set="known_at_t",
    )

    generation = loaded["native_booster_contract"]["generation"]
    relocated_booster_path = relocated_artifact_path.with_name(
        f"{relocated_artifact_path.stem}.{generation}.txt"
    )
    assert relocated_booster_path.read_bytes() == b"portable booster"

    relocated_booster_path.write_bytes(b"tampered portable booster")
    with pytest.raises(StaleModelArtifactError, match="committed signature"):
        load_current_model_bundle(
            relocated_artifact_path,
            expected_model_family="analytics_lightgbm",
            expected_input_parquet=input_parquet,
            expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            expected_split_strategy="time",
            expected_information_set="known_at_t",
        )


def test_model_artifact_validator_uses_relocated_lightgbm_generation(
    tmp_path: Path,
) -> None:
    model_path = tmp_path / "relocated" / "model" / "lightgbm_model.joblib"
    generation = "fedcba9876543210"

    artifacts = validate_model_artifact_module._additional_run_artifacts(
        model_family="analytics_lightgbm",
        bundle={
            "booster_model_file": (
                f"/original/linux/root/lightgbm_model.{generation}.txt"
            ),
            "native_booster_contract": {"generation": generation},
            "class_count": 2,
            "probability_calibrator": {"method": "isotonic"},
        },
        model_path=model_path,
        analysis_dir=tmp_path / "relocated" / "analysis",
        run_variant="default",
    )

    assert artifacts["native_booster"] == model_path.resolve().with_name(
        f"lightgbm_model.{generation}.txt"
    )


def test_lightgbm_failed_bundle_commit_keeps_previous_joblib_visible(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"timestamp": [pd.Timestamp("2025-01-01T00:00:00Z")]}).to_parquet(
        input_parquet,
        index=False,
    )
    artifact_path = tmp_path / "lightgbm_model.joblib"
    atomic_joblib_dump({"generation": "old"}, artifact_path)
    previous_bytes = artifact_path.read_bytes()

    def fail_dump(value: object, filename: str | Path, *, compress: int) -> None:
        del value, compress
        Path(filename).write_bytes(b"partial bundle")
        raise OSError("simulated bundle commit failure")

    monkeypatch.setattr(artifact_contract_module.joblib, "dump", fail_dump)

    with pytest.raises(OSError, match="simulated bundle commit failure"):
        publish_lightgbm_bundle(
            booster=_FakeNativeBooster(b"new booster"),
            bundle=_current_lightgbm_bundle(input_parquet),
            model_path=artifact_path,
        )

    assert artifact_path.read_bytes() == previous_bytes
    assert not list(tmp_path.glob("lightgbm_model.*.txt"))
    assert not list(tmp_path.glob(".*.tmp"))


@pytest.mark.parametrize(
    ("model_family", "model_version"), CURRENT_MODEL_VERSIONS.items()
)
def test_bundle_contract_builds_only_current_model_versions(
    model_family: str,
    model_version: int,
) -> None:
    assert (
        build_bundle_contract(model_family=model_family)["model_version"]
        == model_version
    )

    with pytest.raises(ValueError, match="Unsupported model family"):
        build_bundle_contract(model_family="unsupported")


def test_current_logistic_bundle_contract_requires_mean_imputation() -> None:
    contract = build_bundle_contract(model_family="analytics_logistic_regression")

    assert contract["model_version"] == 11
    assert contract["preprocessing_contract"] == {
        "numeric_imputation": "mean",
        "numeric_missing_indicators": "training_missing_columns",
        "statistics_scope": "leakage_free_training_split",
    }


def test_current_preprocessor_serializes_only_numeric_fill_values(
    tmp_path: Path,
) -> None:
    preprocessor = FeaturePreprocessor().fit(
        pd.DataFrame({"feature": [1.0, np.nan, 3.0]}),
        feature_columns=["feature"],
    )
    artifact_path = tmp_path / "preprocessor.joblib"

    joblib.dump(preprocessor, artifact_path)
    loaded = joblib.load(artifact_path)

    assert vars(loaded)["numeric_fill_values"] == {"feature": 2.0}
    assert "medians" not in vars(loaded)


def test_logistic_v10_bundle_loads_without_rewrite_and_uses_current_field(
    tmp_path: Path,
) -> None:
    frame = pd.DataFrame(
        {
            "feature": [1.0, np.nan, 3.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True, False],
        }
    )
    input_parquet = tmp_path / "known_at_t.parquet"
    frame.to_parquet(input_parquet, index=False)
    base_preprocessor = FeaturePreprocessor(
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
    ).fit(frame, feature_columns=["feature"])
    preprocessor = LogisticFeaturePreprocessor.from_fitted(
        base_preprocessor,
        numeric_missing_indicator_source_columns=(),
    )
    expected_features = preprocessor.transform(frame)
    legacy_signature = _legacy_preprocessor_signature(preprocessor)
    legacy_preprocessor = deepcopy(preprocessor)
    _use_legacy_numeric_fill_values_field(legacy_preprocessor.base_preprocessor)
    bundle = _current_logistic_bundle(input_parquet)
    bundle_contract = bundle["bundle_contract"]
    data_contract = bundle["data_contract"]
    assert isinstance(bundle_contract, dict)
    assert isinstance(data_contract, dict)
    bundle_contract["model_version"] = 10
    data_contract["preprocessor_signature"] = legacy_signature
    bundle["preprocessor"] = legacy_preprocessor
    artifact_path = tmp_path / "logistic_regression_model.joblib"
    joblib.dump(bundle, artifact_path)
    artifact_bytes = artifact_path.read_bytes()

    loaded = load_current_model_bundle(
        artifact_path,
        expected_model_family="analytics_logistic_regression",
        expected_input_parquet=input_parquet,
        expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        expected_split_strategy="time",
        expected_information_set="known_at_t",
        expected_model_profile="baseline",
    )

    assert artifact_path.read_bytes() == artifact_bytes
    assert loaded["bundle_contract"]["model_version"] == 10
    loaded_preprocessor = loaded["preprocessor"]
    assert isinstance(loaded_preprocessor, LogisticFeaturePreprocessor)
    assert "medians" not in vars(loaded_preprocessor.base_preprocessor)
    assert "numeric_fill_values" in vars(loaded_preprocessor.base_preprocessor)
    np.testing.assert_allclose(
        loaded_preprocessor.transform(frame),
        expected_features,
    )

    tampered_bundle = joblib.load(artifact_path)
    tampered_preprocessor = tampered_bundle["preprocessor"]
    assert isinstance(tampered_preprocessor, LogisticFeaturePreprocessor)
    tampered_state = vars(tampered_preprocessor.base_preprocessor)
    tampered_state["medians"]["feature"] = 999.0
    tampered_path = tmp_path / "tampered_logistic_regression_model.joblib"
    joblib.dump(tampered_bundle, tampered_path)
    with pytest.raises(StaleModelArtifactError, match="does not match"):
        load_current_model_bundle(
            tampered_path,
            expected_model_family="analytics_logistic_regression",
            expected_input_parquet=input_parquet,
            expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            expected_split_strategy="time",
            expected_information_set="known_at_t",
            expected_model_profile="baseline",
        )


def test_lightgbm_v5_bundle_loads_without_rewrite_and_uses_current_field(
    tmp_path: Path,
) -> None:
    frame = pd.DataFrame(
        {
            "feature": [1.0, np.nan, 3.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True, False],
        }
    )
    input_parquet = tmp_path / "known_at_t.parquet"
    frame.to_parquet(input_parquet, index=False)
    preprocessor = FeaturePreprocessor(
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
    ).fit(frame, feature_columns=["feature"])
    expected_features = preprocessor.transform(frame)
    legacy_signature = _legacy_preprocessor_signature(preprocessor)
    legacy_preprocessor = deepcopy(preprocessor)
    _use_legacy_numeric_fill_values_field(legacy_preprocessor)
    bundle = _current_lightgbm_bundle(input_parquet)
    bundle_contract = bundle["bundle_contract"]
    data_contract = bundle["data_contract"]
    assert isinstance(bundle_contract, dict)
    assert isinstance(data_contract, dict)
    bundle_contract["model_version"] = 5
    data_contract["preprocessor_signature"] = legacy_signature
    bundle["preprocessor"] = legacy_preprocessor
    artifact_path = tmp_path / "lightgbm_model.joblib"
    publish_lightgbm_bundle(
        booster=_FakeNativeBooster(b"legacy-compatible booster"),
        bundle=bundle,
        model_path=artifact_path,
    )
    artifact_bytes = artifact_path.read_bytes()

    loaded = load_current_model_bundle(
        artifact_path,
        expected_model_family="analytics_lightgbm",
        expected_input_parquet=input_parquet,
        expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        expected_split_strategy="time",
        expected_information_set="known_at_t",
    )

    assert artifact_path.read_bytes() == artifact_bytes
    assert loaded["bundle_contract"]["model_version"] == 5
    loaded_preprocessor = loaded["preprocessor"]
    assert isinstance(loaded_preprocessor, FeaturePreprocessor)
    assert "medians" not in vars(loaded_preprocessor)
    assert "numeric_fill_values" in vars(loaded_preprocessor)
    np.testing.assert_allclose(
        loaded_preprocessor.transform(frame),
        expected_features,
    )


def test_current_bundle_rejects_legacy_preprocessor_field(tmp_path: Path) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    frame = pd.DataFrame(
        {
            "feature": [1.0, 2.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True],
        }
    )
    frame.to_parquet(input_parquet, index=False)
    preprocessor = FeaturePreprocessor(
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
    ).fit(frame, feature_columns=["feature"])
    bundle = _current_logistic_bundle(input_parquet)
    data_contract = bundle["data_contract"]
    assert isinstance(data_contract, dict)
    data_contract["preprocessor_signature"] = preprocessor_signature(preprocessor)
    _use_legacy_numeric_fill_values_field(preprocessor)
    bundle["preprocessor"] = preprocessor

    with pytest.raises(StaleModelArtifactError, match="legacy numeric fill-value"):
        validate_model_bundle(bundle, validate_input_signature=False)


@pytest.mark.parametrize(
    ("model_family", "unsupported_version"),
    (
        ("analytics_lightgbm", 4),
        ("analytics_logistic_regression", 9),
    ),
)
def test_bundle_validation_rejects_unlisted_model_versions(
    tmp_path: Path,
    model_family: str,
    unsupported_version: int,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    bundle = _current_logistic_bundle(input_parquet)
    bundle_contract = bundle["bundle_contract"]
    assert isinstance(bundle_contract, dict)
    bundle_contract["model_family"] = model_family
    bundle_contract["model_version"] = unsupported_version

    with pytest.raises(StaleModelArtifactError, match="readable versions"):
        validate_model_bundle(bundle, validate_input_signature=False)


def test_current_model_loader_validates_complete_run_identity(tmp_path: Path) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame(
        {
            "timestamp": [pd.Timestamp("2025-01-01T00:00:00Z")],
            "target": [0],
        }
    ).to_parquet(input_parquet, index=False)
    artifact_path = tmp_path / "model.joblib"
    model_family = "analytics_logistic_regression"
    bundle = {
        "bundle_contract": build_bundle_contract(model_family=model_family),
        "data_contract": {
            "version": MODEL_DATA_CONTRACT_VERSION,
            "input_signature": input_file_signature(input_parquet),
            "target_column": DEFAULT_ANALYTICS_TARGET_COLUMN,
            "split_plan": _current_time_split_plan_contract(),
            "preprocessor_signature": None,
        },
        "information_set": "known_at_t",
        "split_strategy": "time",
    }
    joblib.dump(bundle, artifact_path)

    loaded = load_current_model_bundle(
        artifact_path,
        expected_model_family=model_family,
        expected_input_parquet=input_parquet,
        expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        expected_split_strategy="time",
        expected_information_set="known_at_t",
    )
    assert loaded["bundle_contract"] == bundle["bundle_contract"]

    with pytest.raises(StaleModelArtifactError, match="targets"):
        load_current_model_bundle(
            artifact_path,
            expected_model_family=model_family,
            expected_input_parquet=input_parquet,
            expected_target_column="different_target",
            expected_split_strategy="time",
            expected_information_set="known_at_t",
        )


def test_current_model_loader_treats_runtime_versions_as_provenance(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    artifact_path = tmp_path / "model.joblib"
    bundle = _current_logistic_bundle(input_parquet)
    bundle_contract = bundle["bundle_contract"]
    assert isinstance(bundle_contract, dict)
    bundle_contract["runtime_versions"] = {
        "python": "historical",
        "scikit-learn": "historical",
    }
    joblib.dump(bundle, artifact_path)

    loaded = load_current_model_bundle(
        artifact_path,
        expected_model_family="analytics_logistic_regression",
        expected_input_parquet=input_parquet,
        expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        expected_split_strategy="time",
        expected_information_set="known_at_t",
        expected_model_profile="baseline",
    )

    assert loaded["bundle_contract"]["runtime_versions"] == {
        "python": "historical",
        "scikit-learn": "historical",
    }


def test_current_model_loader_accepts_relocated_identical_input(tmp_path: Path) -> None:
    original_dir = tmp_path / "original"
    original_dir.mkdir()
    input_parquet = original_dir / "known_at_t.parquet"
    pd.DataFrame(
        {
            "timestamp": [pd.Timestamp("2025-01-01T00:00:00Z")],
            "target": [0],
        }
    ).to_parquet(input_parquet, index=False)
    artifact_path = tmp_path / "model.joblib"
    model_family = "analytics_logistic_regression"
    bundle = {
        "bundle_contract": build_bundle_contract(model_family=model_family),
        "data_contract": {
            "version": MODEL_DATA_CONTRACT_VERSION,
            "input_signature": input_file_signature(input_parquet),
            "target_column": DEFAULT_ANALYTICS_TARGET_COLUMN,
            "split_plan": _current_time_split_plan_contract(),
            "preprocessor_signature": None,
        },
        "information_set": "known_at_t",
        "split_strategy": "time",
    }
    joblib.dump(bundle, artifact_path)

    relocated_dir = tmp_path / "relocated"
    relocated_dir.mkdir()
    original_signature = bundle["data_contract"]["input_signature"]
    relocated_parquet = input_parquet.replace(relocated_dir / input_parquet.name)
    relocated_stat = relocated_parquet.stat()
    os.utime(
        relocated_parquet,
        ns=(
            relocated_stat.st_atime_ns,
            relocated_stat.st_mtime_ns + 2_000_000_000,
        ),
    )
    assert input_file_signature(relocated_parquet) == original_signature

    loaded = load_current_model_bundle(
        artifact_path,
        expected_model_family=model_family,
        expected_input_parquet=relocated_parquet,
        expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        expected_split_strategy="time",
        expected_information_set="known_at_t",
    )
    assert loaded["data_contract"] == bundle["data_contract"]

    relocated_parquet.write_bytes(relocated_parquet.read_bytes() + b"changed")
    with pytest.raises(StaleModelArtifactError, match="selected current input"):
        load_current_model_bundle(
            artifact_path,
            expected_model_family=model_family,
            expected_input_parquet=relocated_parquet,
            expected_target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            expected_split_strategy="time",
            expected_information_set="known_at_t",
        )


@pytest.mark.parametrize(
    ("field", "limited_value"),
    (
        ("source_limit", DEFAULT_SMOKE_TEST_ROW_LIMIT),
        ("train_limit", 10_000),
        ("training_sampling_strategy", CASE_CONTROL_SAMPLING_STRATEGY),
        ("source_row_limit", DEFAULT_SMOKE_TEST_ROW_LIMIT),
    ),
)
def test_full_run_bundle_validation_rejects_every_limit_and_sampling_mode(
    tmp_path: Path,
    field: str,
    limited_value: int | str,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    bundle = _current_logistic_bundle(input_parquet)
    data_contract = bundle["data_contract"]
    assert isinstance(data_contract, dict)
    if field == "source_row_limit":
        split_plan = data_contract["split_plan"]
        assert isinstance(split_plan, dict)
        split_plan[field] = limited_value
        test_split = split_plan["test_split"]
        assert isinstance(test_split, dict)
        test_split[field] = limited_value
    else:
        data_contract[field] = limited_value

    with pytest.raises(StaleModelArtifactError, match="not a full primary run"):
        validate_model_bundle(
            bundle,
            expected_model_profile="baseline",
            require_full_run=True,
            validate_input_signature=False,
        )


@pytest.mark.parametrize(
    "missing_field",
    ("source_limit", "train_limit", "training_sampling_strategy"),
)
def test_full_run_bundle_validation_requires_explicit_null_fields(
    tmp_path: Path,
    missing_field: str,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    bundle = _current_logistic_bundle(input_parquet)
    data_contract = bundle["data_contract"]
    assert isinstance(data_contract, dict)
    del data_contract[missing_field]

    with pytest.raises(StaleModelArtifactError, match="must be present and null"):
        validate_model_bundle(
            bundle,
            expected_model_profile="baseline",
            require_full_run=True,
            validate_input_signature=False,
        )


def test_full_run_bundle_validation_accepts_the_expected_sampling_strategy(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    bundle = _current_logistic_bundle(input_parquet)
    data_contract = bundle["data_contract"]
    assert isinstance(data_contract, dict)
    data_contract["training_sampling_strategy"] = CASE_CONTROL_SAMPLING_STRATEGY

    validate_model_bundle(
        bundle,
        expected_model_profile="baseline",
        require_full_run=True,
        expected_training_sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        validate_input_signature=False,
    )
    with pytest.raises(StaleModelArtifactError, match="sampling_strategy"):
        validate_model_bundle(
            bundle,
            expected_model_profile="baseline",
            require_full_run=True,
            validate_input_signature=False,
        )


def test_sampling_expectation_requires_full_run_validation(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    bundle = _current_logistic_bundle(input_parquet)

    with pytest.raises(ValueError, match="requires require_full_run"):
        validate_model_bundle(
            bundle,
            expected_training_sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
            validate_input_signature=False,
        )


def test_model_profile_validation_distinguishes_shared_parquet_profiles(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "known_at_t_smard.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    bundle = _current_logistic_bundle(input_parquet, model_profile="smard")

    validate_model_bundle(
        bundle,
        expected_model_profile="smard",
        require_full_run=True,
        validate_input_signature=False,
    )
    with pytest.raises(StaleModelArtifactError, match="expected 'paired_baseline'"):
        validate_model_bundle(
            bundle,
            expected_model_profile="paired_baseline",
            require_full_run=True,
            validate_input_signature=False,
        )


def test_persistence_profile_validation_uses_cohort_profile(tmp_path: Path) -> None:
    input_parquet = tmp_path / "known_at_t_smard.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    bundle = _current_logistic_bundle(input_parquet, model_profile="paired_baseline")
    bundle["bundle_contract"] = build_bundle_contract(
        model_family="analytics_naive_current_state"
    )
    bundle["cohort_profile"] = "paired_baseline"
    del bundle["information_set_metadata"]

    validate_model_bundle(
        bundle,
        expected_model_profile="paired_baseline",
        require_full_run=True,
        validate_input_signature=False,
    )
    with pytest.raises(StaleModelArtifactError, match="expected 'baseline'"):
        validate_model_bundle(
            bundle,
            expected_model_profile="baseline",
            require_full_run=True,
            validate_input_signature=False,
        )


def test_model_artifact_cli_enforces_profile_and_full_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "known_at_t_smard.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    artifact_path = tmp_path / "logistic_regression_model.joblib"
    bundle = _current_logistic_bundle(input_parquet, model_profile="smard")
    joblib.dump(bundle, artifact_path)
    batch_context = InputBatchContext(
        batch_id="official-batch",
        manifest_sha256="a" * 64,
    )
    monkeypatch.setattr(
        validate_model_artifact_module,
        "input_batch_context",
        lambda *_args, **_kwargs: batch_context,
    )
    base_arguments = [
        "--artifact-path",
        str(artifact_path),
        "--model-family",
        "analytics_logistic_regression",
        "--input-parquet",
        str(input_parquet),
        "--target-column",
        DEFAULT_ANALYTICS_TARGET_COLUMN,
        "--split-strategy",
        "time",
        "--information-set",
        "known_at_t",
        "--model-profile",
        "smard",
        "--run-variant",
        "default",
        "--require-full-run",
    ]

    validate_model_artifact_main(base_arguments)

    wrong_profile_arguments = list(base_arguments)
    profile_index = wrong_profile_arguments.index("smard")
    wrong_profile_arguments[profile_index] = "paired_baseline"
    with pytest.raises(StaleModelArtifactError, match="expected 'paired_baseline'"):
        validate_model_artifact_main(wrong_profile_arguments)

    limited_bundle = deepcopy(bundle)
    limited_data_contract = limited_bundle["data_contract"]
    assert isinstance(limited_data_contract, dict)
    limited_data_contract["source_limit"] = DEFAULT_SMOKE_TEST_ROW_LIMIT
    joblib.dump(limited_bundle, artifact_path)
    with pytest.raises(StaleModelArtifactError, match="not a full primary run"):
        validate_model_artifact_main(base_arguments)


def test_model_artifact_cli_full_run_requires_official_batch_context(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "standalone.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    artifact_path = tmp_path / "logistic_regression_model.joblib"
    joblib.dump(
        _current_logistic_bundle(input_parquet, model_profile="smard"),
        artifact_path,
    )

    with pytest.raises(ValueError, match="official model-data manifest"):
        validate_model_artifact_main(
            [
                "--artifact-path",
                str(artifact_path),
                "--model-family",
                "analytics_logistic_regression",
                "--input-parquet",
                str(input_parquet),
                "--target-column",
                DEFAULT_ANALYTICS_TARGET_COLUMN,
                "--split-strategy",
                "time",
                "--information-set",
                "known_at_t",
                "--model-profile",
                "smard",
                "--require-full-run",
            ]
        )


def test_model_artifact_cli_accepts_expected_full_run_sampling(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    artifact_path = tmp_path / "logistic_regression_model.joblib"
    bundle = _current_logistic_bundle(input_parquet, model_profile="baseline")
    data_contract = bundle["data_contract"]
    assert isinstance(data_contract, dict)
    data_contract["training_sampling_strategy"] = CASE_CONTROL_SAMPLING_STRATEGY
    joblib.dump(bundle, artifact_path)
    monkeypatch.setattr(
        validate_model_artifact_module,
        "input_batch_context",
        lambda *_args, **_kwargs: InputBatchContext(
            batch_id="official-batch",
            manifest_sha256="a" * 64,
        ),
    )
    arguments = [
        "--artifact-path",
        str(artifact_path),
        "--model-family",
        "analytics_logistic_regression",
        "--input-parquet",
        str(input_parquet),
        "--target-column",
        DEFAULT_ANALYTICS_TARGET_COLUMN,
        "--split-strategy",
        "time",
        "--information-set",
        "known_at_t",
        "--model-profile",
        "baseline",
        "--require-full-run",
        "--expected-training-sampling-strategy",
        CASE_CONTROL_SAMPLING_STRATEGY,
    ]

    validate_model_artifact_main(arguments)
    with pytest.raises(StaleModelArtifactError, match="sampling_strategy"):
        validate_model_artifact_main(arguments[:-2])


def test_model_artifact_cli_rejects_tampered_run_generation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "known_at_t_smard.parquet"
    pd.DataFrame({"target": [0]}).to_parquet(input_parquet, index=False)
    run_root = tmp_path / "default"
    model_path = run_root / "model" / "logistic_regression_model.joblib"
    analysis_dir = run_root / "analysis"
    fixed_evaluation_dir = run_root / "evaluations" / "threshold_0_5"
    model_path.parent.mkdir(parents=True)
    analysis_dir.mkdir(parents=True)
    fixed_evaluation_dir.mkdir(parents=True)
    joblib.dump(
        _current_logistic_bundle(input_parquet, model_profile="smard"),
        model_path,
    )
    artifact_paths = {
        "test_predictions": analysis_dir / "test_predictions.parquet",
        "metrics_json": analysis_dir / "metrics.json",
        "metrics_csv": analysis_dir / "metrics.csv",
        "classification_report_json": analysis_dir / "classification_report.json",
        "probability_calibration_json": analysis_dir / "probability_calibration.json",
        "threshold_selection_json": analysis_dir / "threshold_selection.json",
        "coefficients_csv": analysis_dir / "coefficients.csv",
        "early_stopping_json": analysis_dir / "early_stopping.json",
        "early_stopping_csv": analysis_dir / "early_stopping.csv",
        "fixed_threshold_metrics_json": fixed_evaluation_dir / "metrics.json",
        "fixed_threshold_metrics_csv": fixed_evaluation_dir / "metrics.csv",
        "fixed_threshold_classification_report_json": (
            fixed_evaluation_dir / "classification_report.json"
        ),
        "fixed_threshold_probability_calibration_json": (
            fixed_evaluation_dir / "probability_calibration.json"
        ),
        "fixed_threshold_control_json": (
            fixed_evaluation_dir / "threshold_control.json"
        ),
    }
    for role, path in artifact_paths.items():
        path.write_bytes(f"artifact:{role}".encode())
    batch_context = InputBatchContext(
        batch_id="official-batch",
        manifest_sha256="b" * 64,
    )
    context = RunGenerationContext(
        family="analytics_logistic_regression",
        profile="smard",
        target=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split="time",
        information_set="known_at_t",
        run_variant="default",
        input_batch=batch_context,
    )
    publish_run_generation(
        run_root,
        run_id="3" * 32,
        context=context,
        model_bundle=model_path,
        test_predictions=artifact_paths["test_predictions"],
        metrics_json=artifact_paths["metrics_json"],
        metrics_csv=artifact_paths["metrics_csv"],
        additional_artifacts={
            role: path
            for role, path in artifact_paths.items()
            if role not in {"test_predictions", "metrics_json", "metrics_csv"}
        },
    )
    monkeypatch.setattr(
        validate_model_artifact_module,
        "input_batch_context",
        lambda *_args, **_kwargs: batch_context,
    )
    arguments = [
        "--artifact-path",
        str(model_path),
        "--model-family",
        "analytics_logistic_regression",
        "--input-parquet",
        str(input_parquet),
        "--target-column",
        DEFAULT_ANALYTICS_TARGET_COLUMN,
        "--split-strategy",
        "time",
        "--information-set",
        "known_at_t",
        "--model-profile",
        "smard",
        "--run-variant",
        "default",
        "--require-full-run",
        "--require-run-generation",
    ]

    validate_model_artifact_main(arguments)
    artifact_paths["metrics_json"].write_bytes(b"tampered metrics")
    with pytest.raises(RunGenerationContractError, match="modified|mixed"):
        validate_model_artifact_main(arguments)


def test_training_array_cache_key_includes_sampling_chunk_and_seed(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    timestamps = _write_analytics_parquet(input_parquet, row_count=6)
    split = StreamingSplit(split_strategy="time", split_timestamp=timestamps[5])
    fitted = fit_onehot_streaming_preprocessor(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=split,
        chunk_rows=2,
        train_limit=None,
        scale_features=True,
        sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        class_count=2,
    )
    cache_dir = tmp_path / "cache"

    feature_paths = {
        write_streaming_train_arrays(
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=split,
            chunk_rows=chunk_rows,
            train_limit=None,
            row_count=fitted.row_count,
            preprocessor=fitted.preprocessor,
            cache_dir=cache_dir,
            sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
            class_count=2,
            feature_representation="onehot",
            selection_random_state=selection_random_state,
        )[0]
        for chunk_rows, selection_random_state in ((2, 42), (3, 42), (2, 99))
    }

    assert len(feature_paths) == 3
    assert len(list(cache_dir.glob("train_arrays.*.metadata.json"))) == 3
