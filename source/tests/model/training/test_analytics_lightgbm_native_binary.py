from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import create_autospec

import numpy as np
import pandas as pd
import pytest

import model.data_io.streaming.cache as streaming_cache_module
import model.training.lightgbm as analytics_lightgbm_module
import model.training.lightgbm_support as lightgbm_support_module
from model.artifact_contract import input_file_signature
from model.data_io import (
    DEFAULT_ANALYTICS_TARGET_COLUMN,
    balanced_sample_weights,
    get_target_class_count,
)
from model.data_io.streaming.cache import (
    ParquetFeatureSequence,
    write_streaming_train_lightgbm_binary,
)
from model.data_io.streaming.contracts import (
    CASE_CONTROL_SAMPLING_STRATEGY,
    OPTUNA_OBJECTIVE_METRIC,
    StreamingSplit,
    StreamingSplitPlan,
    build_optuna_selection_contract,
    build_optuna_tuning_sampling_contract,
)
from model.data_io.streaming.preprocessing import (
    fit_streaming_preprocessor_and_count_rows,
)
from model.evaluation import prediction_to_labels
from model.evaluation.binary_decision import (
    THRESHOLD_SELECTION_OBJECTIVE_METRICS,
    _threshold_objective_value,
)
from model.training.lightgbm import (
    DEFAULT_LIGHTGBM_BIN_CONSTRUCT_SAMPLE_COUNT,
    DEFAULT_LIGHTGBM_DATA_RANDOM_SEED,
    DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
    _binary_threshold_metrics,
    _drop_excluded_information_columns,
    _import_lightgbm_module,
    _resolve_lightgbm_model_run_name,
)


def _streaming_split_plan() -> StreamingSplitPlan:
    test_start = pd.Timestamp("2024-01-01T03:00:00Z")
    return StreamingSplitPlan(
        split_strategy="time",
        test_split=StreamingSplit(
            split_strategy="time",
            split_timestamp=test_start,
        ),
        calibration_start_timestamp=pd.Timestamp("2024-01-01T01:00:00Z"),
        threshold_start_timestamp=pd.Timestamp("2024-01-01T02:00:00Z"),
        test_start_timestamp=test_start,
    )


def test_memory_status_tolerates_platform_without_sysconf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delattr(lightgbm_support_module.os, "sysconf", raising=False)

    rss_gib, available_gib = lightgbm_support_module._memory_status_gib()

    assert rss_gib is None or rss_gib >= 0.0
    assert available_gib is None or available_gib >= 0.0


def _optuna_selection_contract(
    *,
    training_sampling_strategy: str | None = CASE_CONTROL_SAMPLING_STRATEGY,
    training_rows: int | None = 80,
    search_validation_rows: int | None = 20,
    confirmation_validation_rows: int | None = None,
    n_trials: int = 100,
) -> dict[str, object]:
    return build_optuna_selection_contract(
        split_strategy="time",
        training_sampling_strategy=training_sampling_strategy,
        frame_sampling_strategy="reservoir",
        class_count=2,
        n_trials=n_trials,
        timeout_seconds=None,
        early_stopping_rounds=100,
        training_rows=training_rows,
        search_validation_rows=search_validation_rows,
        confirmation_validation_rows=confirmation_validation_rows,
        confirmation_top_k=5,
        min_precision=0.05,
        min_true_positives=5,
        min_predicted_positives=50,
        search_space_version=(
            analytics_lightgbm_module.lightgbm_support.OPTUNA_SEARCH_SPACE_VERSION
        ),
    )


class _OptimizerContractReached(RuntimeError):
    """Stop the training path after autospec validates the optimizer call."""


def _patch_streaming_optuna_prerequisites(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    optimizer: object,
) -> None:
    split_plan = _streaming_split_plan()
    analysis_dir = tmp_path / "analysis"
    run_layout = SimpleNamespace(
        prepare=lambda: analysis_dir.mkdir(parents=True, exist_ok=True),
        analysis_dir=analysis_dir,
    )
    tuning_frame = pd.DataFrame(
        {"feature": [0.0, 1.0], DEFAULT_ANALYTICS_TARGET_COLUMN: [0, 1]}
    )
    replacements = {
        "validate_parquet_input_for_profile": lambda path, **_kwargs: Path(path),
        "input_batch_context": lambda *_args, **_kwargs: None,
        "infer_model_streaming_split_plan": lambda **_kwargs: split_plan,
        "information_set_exclusions_from_parquet": lambda *_args, **_kwargs: (),
        "get_model_feature_set": lambda *_args, **_kwargs: SimpleNamespace(
            feature_columns=("feature",)
        ),
        "shared_streaming_cache_dir": (
            lambda *_args, cache_scope, **_kwargs: tmp_path / "cache" / cache_scope
        ),
        "target_run_layout": lambda *_args, **_kwargs: run_layout,
        "data_io_load_or_create_lightgbm_tuning_frames": (
            lambda *, frame_loader, **_kwargs: frame_loader()
        ),
        "_load_optuna_frames": lambda **kwargs: (
            tuning_frame,
            tuning_frame.copy(),
            tuning_frame.copy(),
            {
                "sampling_contract": kwargs["selection_contract"][
                    "tuning_sampling_contract"
                ],
                "selection_contract": kwargs["selection_contract"],
            },
        ),
        "optimize_lightgbm_hyperparameters": optimizer,
    }
    for name, replacement in replacements.items():
        monkeypatch.setattr(analytics_lightgbm_module, name, replacement)


def test_streaming_optuna_invokes_optimizer_through_its_public_contract(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    optimizer = create_autospec(
        analytics_lightgbm_module.optimize_lightgbm_hyperparameters,
        side_effect=_OptimizerContractReached,
    )
    _patch_streaming_optuna_prerequisites(tmp_path, monkeypatch, optimizer)

    with pytest.raises(_OptimizerContractReached):
        analytics_lightgbm_module.train_and_analyze_model(
            input_parquet=tmp_path / "input.parquet",
            optuna_trials=1,
            device_type="cpu",
        )

    optimizer.assert_called_once()
    optimizer_keywords = optimizer.call_args.kwargs
    assert optimizer_keywords["feature_columns"] == ("feature",)
    assert optimizer_keywords["training_frame_is_pre_sampled"] is False


def test_lightgbm_optuna_defaults_to_average_precision_and_threshold_uses_mcc() -> None:
    assert OPTUNA_OBJECTIVE_METRIC == "average_precision"
    assert DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC == "matthews_corrcoef"
    assert "matthews_corrcoef" in THRESHOLD_SELECTION_OBJECTIVE_METRICS
    assert "average_precision" not in THRESHOLD_SELECTION_OBJECTIVE_METRICS


def test_auxiliary_profiles_have_distinct_lightgbm_metadata_names() -> None:
    assert _resolve_lightgbm_model_run_name("baseline") == "lightgbm"
    assert (
        _resolve_lightgbm_model_run_name("calendar_history")
        == "lightgbm_calendar_history"
    )
    assert (
        _resolve_lightgbm_model_run_name("paired_calendar_history")
        == "lightgbm_paired_calendar_history"
    )
    assert (
        _resolve_lightgbm_model_run_name("no_pegel_baseline")
        == "lightgbm_no_pegel_baseline"
    )


def test_tuning_frames_drop_forbidden_information_columns() -> None:
    other_target = "unplanned_outage_active_next_0_1h"
    frame = pd.DataFrame(
        {
            "known_feature": [1.0],
            "actual_generation_gas_lead_1h": [2.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [True],
            other_target: [False],
        }
    )

    filtered = _drop_excluded_information_columns(
        frame,
        (
            "actual_generation_gas_lead_1h",
            DEFAULT_ANALYTICS_TARGET_COLUMN,
            other_target,
        ),
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
    )

    assert list(filtered.columns) == ["known_feature", DEFAULT_ANALYTICS_TARGET_COLUMN]
    assert "actual_generation_gas_lead_1h" in frame.columns
    assert other_target not in filtered.columns


def test_binary_threshold_metrics_include_matthews_corrcoef() -> None:
    metrics = _binary_threshold_metrics(
        np.array([0, 0, 0, 1, 1, 1]),
        np.array([0.1, 0.4, 0.8, 0.2, 0.7, 0.9]),
        threshold=0.5,
    )

    assert metrics["threshold_true_positive"] == 2.0
    assert metrics["threshold_false_positive"] == 1.0
    assert metrics["threshold_false_negative"] == 1.0
    assert metrics["threshold_true_negative"] == 2.0
    assert np.isclose(metrics["threshold_matthews_corrcoef"], 1.0 / 3.0)
    assert np.isclose(
        _threshold_objective_value(metrics, "matthews_corrcoef"),
        1.0 / 3.0,
    )
    with pytest.raises(ValueError, match="threshold-selection metric"):
        _threshold_objective_value(metrics, "macro_f1")


def _native_dataset_params() -> dict[str, int | bool]:
    return {
        "max_bin": 63,
        "bin_construct_sample_cnt": DEFAULT_LIGHTGBM_BIN_CONSTRUCT_SAMPLE_COUNT,
        "data_random_seed": DEFAULT_LIGHTGBM_DATA_RANDOM_SEED,
        "feature_pre_filter": False,
    }


def test_parquet_feature_sequence_scalar_is_owned_float64_and_slice_is_float32(
    tmp_path: Path,
) -> None:
    parquet_path = tmp_path / "features.parquet"
    pd.DataFrame(
        {
            "a": np.array([1.0, 2.0, 3.0, 4.0], dtype=np.float32),
            "b": np.array([5.0, 6.0, 7.0, 8.0], dtype=np.float32),
        }
    ).to_parquet(parquet_path, index=False, row_group_size=2)
    sequence = ParquetFeatureSequence(
        parquet_path,
        feature_names=["a", "b"],
        batch_size=2,
        row_group_cache_size=1,
        expected_row_count=4,
    )
    try:
        scalar = sequence[1]
        batch = sequence[1:4]
    finally:
        sequence.close()

    assert scalar.dtype == np.float64
    assert scalar.flags["OWNDATA"]
    assert scalar.tolist() == [2.0, 6.0]
    assert batch.dtype == np.float32
    assert batch.tolist() == [[2.0, 6.0], [3.0, 7.0], [4.0, 8.0]]


def test_streaming_writer_outputs_reloadable_native_lightgbm_binary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    split_timestamp = pd.Timestamp("2024-01-01T04:00:00Z")
    pd.DataFrame(
        {
            "resource_eic": ["r1", "r2", "r3", "r4"],
            "timestamp": pd.date_range("2024-01-01", periods=4, freq="h", tz="UTC"),
            "lat": [51.0, 52.0, 53.0, 54.0],
            "state": ["NW", "BY", "NW", "BY"],
            "nearest_station_number": ["100", "200", "100", "200"],
            "unplanned_outage": [False] * 4,
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, False, False, True],
        }
    ).to_parquet(input_parquet, index=False)
    row_count, preprocessor = fit_streaming_preprocessor_and_count_rows(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=StreamingSplit(
            split_strategy="time",
            split_timestamp=split_timestamp,
        ),
        chunk_rows=4,
        train_limit=None,
    )
    class_count = get_target_class_count(DEFAULT_ANALYTICS_TARGET_COLUMN)

    def build_sample_weight(target: np.ndarray) -> np.ndarray:
        return balanced_sample_weights(target, class_count=class_count).astype(
            np.float32, copy=False
        )

    source_batch_rows: list[int] = []
    selection_random_states: list[int] = []
    transformed_batch_rows: list[int] = []
    original_iterator = streaming_cache_module.iter_sampled_streaming_partition_chunks
    original_transform = streaming_cache_module.chunk_to_streaming_matrix

    def tracking_iterator(**kwargs: object) -> object:
        source_batch_rows.append(int(kwargs["chunk_rows"]))
        selection_random_states.append(int(kwargs["random_state"]))
        yield from original_iterator(**kwargs)

    def tracking_transform(
        chunk: pd.DataFrame,
        preprocessor: object,
    ) -> np.ndarray:
        transformed_batch_rows.append(len(chunk))
        return original_transform(chunk, preprocessor)

    signature_paths: list[Path] = []
    original_input_file_signature = streaming_cache_module.input_file_signature

    def tracking_input_file_signature(path: str | Path) -> str:
        signature_paths.append(Path(path).resolve())
        return original_input_file_signature(path)

    monkeypatch.setattr(
        streaming_cache_module,
        "iter_sampled_streaming_partition_chunks",
        tracking_iterator,
    )
    monkeypatch.setattr(
        streaming_cache_module,
        "chunk_to_streaming_matrix",
        tracking_transform,
    )
    monkeypatch.setattr(
        streaming_cache_module,
        "input_file_signature",
        tracking_input_file_signature,
    )
    lightgbm_module = _import_lightgbm_module()
    native_cache = write_streaming_train_lightgbm_binary(
        lightgbm_module=lightgbm_module,
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=StreamingSplit(split_strategy="time", split_timestamp=split_timestamp),
        chunk_rows=4,
        train_limit=None,
        row_count=row_count,
        preprocessor=preprocessor,
        cache_dir=tmp_path / "cache",
        dataset_params=_native_dataset_params(),
        feature_sample_rows=2,
        row_group_rows=2,
        row_group_cache_size=1,
        selection_random_state=17,
    )
    feature_names = preprocessor.get_native_feature_names()
    target = np.load(native_cache.target_path)
    weights = build_sample_weight(target)
    dataset = lightgbm_module.Dataset(
        str(native_cache.dataset_path),
        params=_native_dataset_params(),
        free_raw_data=True,
    )
    dataset.construct()
    assert dataset.get_weight() is None
    dataset.set_label(target)
    dataset.set_weight(weights)

    assert row_count == 4
    assert dataset.num_data() == row_count
    assert dataset.num_feature() == len(feature_names)
    assert np.array_equal(dataset.get_label(), target.astype(np.float32))
    assert np.allclose(dataset.get_weight(), weights)
    assert native_cache.dataset_path.suffix == ".bin"
    assert not list((tmp_path / "cache").glob("*.parquet"))
    assert not list((tmp_path / "cache").glob("*.tmp"))
    sampled_features = np.load(native_cache.feature_sample_path)
    assert sampled_features.shape == (2, len(feature_names))
    assert np.isfinite(sampled_features).all()
    assert source_batch_rows == [4]
    assert selection_random_states == [17]
    assert sum(transformed_batch_rows) == row_count
    assert max(transformed_batch_rows) <= 2
    assert native_cache.contract["row_selection"] == {
        "source_batch_rows": 4,
        "random_state": 17,
        "max_rows": None,
        "min_positive_rows": 0,
        "negatives_per_positive": 9,
        "row_order": "canonical_source_order_v1",
    }
    assert "sample_weight_contract" not in native_cache.contract
    assert signature_paths.count(input_parquet.resolve()) == 1

    relocated_input = tmp_path / "relocated-analytics.parquet"
    relocated_cache_dir = tmp_path / "relocated-cache"
    input_parquet.replace(relocated_input)
    (tmp_path / "cache").replace(relocated_cache_dir)

    def rebuilding_is_forbidden(**_kwargs: object) -> object:
        raise AssertionError("A path-only relocation must reuse the native cache.")
        yield

    monkeypatch.setattr(
        streaming_cache_module,
        "iter_sampled_streaming_partition_chunks",
        rebuilding_is_forbidden,
    )
    relocated_cache = write_streaming_train_lightgbm_binary(
        lightgbm_module=lightgbm_module,
        input_parquet=relocated_input,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=StreamingSplit(split_strategy="time", split_timestamp=split_timestamp),
        chunk_rows=4,
        train_limit=None,
        row_count=row_count,
        preprocessor=preprocessor,
        cache_dir=relocated_cache_dir,
        dataset_params=_native_dataset_params(),
        feature_sample_rows=2,
        row_group_rows=2,
        row_group_cache_size=1,
        selection_random_state=17,
    )

    assert relocated_cache.dataset_path.is_file()
    assert signature_paths.count(relocated_input.resolve()) == 1


def test_lightgbm_native_cache_rejects_truncation_and_failed_repair(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    split_timestamp = pd.Timestamp("2024-01-01T04:00:00Z")
    pd.DataFrame(
        {
            "resource_eic": ["r1", "r2", "r3", "r4"],
            "timestamp": pd.date_range("2024-01-01", periods=4, freq="h", tz="UTC"),
            "lat": [51.0, 52.0, 53.0, 54.0],
            "state": ["NW", "BY", "NW", "BY"],
            "nearest_station_number": ["100", "200", "100", "200"],
            "unplanned_outage": [False] * 4,
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True, False, True],
        }
    ).to_parquet(input_parquet, index=False)
    row_count, preprocessor = fit_streaming_preprocessor_and_count_rows(
        input_parquet=input_parquet,
        target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
        split=StreamingSplit(
            split_strategy="time",
            split_timestamp=split_timestamp,
        ),
        chunk_rows=2,
        train_limit=None,
    )
    split = StreamingSplit(split_strategy="time", split_timestamp=split_timestamp)
    cache_dir = tmp_path / "cache"
    lightgbm_module = _import_lightgbm_module()

    def build_cache() -> streaming_cache_module.LightGBMNativeCache:
        return write_streaming_train_lightgbm_binary(
            lightgbm_module=lightgbm_module,
            input_parquet=input_parquet,
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=split,
            chunk_rows=2,
            train_limit=None,
            row_count=row_count,
            preprocessor=preprocessor,
            cache_dir=cache_dir,
            dataset_params=_native_dataset_params(),
            feature_sample_rows=2,
            row_group_rows=2,
            row_group_cache_size=1,
        )

    native_cache = build_cache()
    metadata_path = native_cache.metadata_path
    native_cache.dataset_path.write_bytes(b"")
    original_iterator = streaming_cache_module.iter_sampled_streaming_partition_chunks

    def interrupted_iterator(**_kwargs: object) -> object:
        raise KeyboardInterrupt("simulated interrupted cache repair")
        yield

    monkeypatch.setattr(
        streaming_cache_module,
        "iter_sampled_streaming_partition_chunks",
        interrupted_iterator,
    )
    with pytest.raises(KeyboardInterrupt, match="simulated interrupted cache repair"):
        build_cache()

    assert not metadata_path.exists()
    assert not list(cache_dir.glob("*.tmp"))
    assert not list(cache_dir.glob("*.parquet"))
    monkeypatch.setattr(
        streaming_cache_module,
        "iter_sampled_streaming_partition_chunks",
        original_iterator,
    )
    rebuilt_cache = build_cache()
    with metadata_path.open(encoding="utf-8") as file:
        metadata = json.load(file)

    rebuilt_dataset = lightgbm_module.Dataset(
        str(rebuilt_cache.dataset_path),
        params=_native_dataset_params(),
        free_raw_data=True,
    ).construct()
    assert rebuilt_dataset.num_data() == row_count
    assert np.load(rebuilt_cache.target_path).shape == (row_count,)
    assert metadata["dataset_signature"] == input_file_signature(
        rebuilt_cache.dataset_path
    )
    assert metadata["target_signature"] == input_file_signature(
        rebuilt_cache.target_path
    )
    assert metadata["feature_sample_signature"] == input_file_signature(
        rebuilt_cache.feature_sample_path
    )
    assert metadata["contract"]["input_signature"] == input_file_signature(
        input_parquet
    )
    assert metadata["contract"]["dataset_params"] == _native_dataset_params()
    assert metadata["contract"]["lightgbm_version"] == lightgbm_module.__version__
    assert metadata["contract"]["row_selection"] == {
        "source_batch_rows": 2,
        "random_state": 42,
        "max_rows": None,
        "min_positive_rows": 0,
        "negatives_per_positive": 9,
        "row_order": "canonical_source_order_v1",
    }

    rebuilt_cache.target_path.write_bytes(b"")
    monkeypatch.setattr(
        streaming_cache_module,
        "iter_sampled_streaming_partition_chunks",
        interrupted_iterator,
    )
    with pytest.raises(KeyboardInterrupt, match="simulated interrupted cache repair"):
        build_cache()

    assert not metadata_path.exists()
    assert not list(cache_dir.glob("*.tmp"))
    assert not list(cache_dir.glob("*.parquet"))


def test_lightgbm_optuna_frame_cache_reuses_an_identical_contract(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    pd.DataFrame({"seed": [1]}).to_parquet(input_parquet, index=False)
    tuning_frame = pd.DataFrame(
        {
            "feature": [1.0, 2.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True],
        }
    )
    validation_frame = pd.DataFrame(
        {
            "feature": [3.0, 4.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [True, False],
        }
    )
    confirmation_frame = pd.DataFrame(
        {
            "feature": [5.0, 6.0],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [False, True],
        }
    )
    sampling_contract = build_optuna_tuning_sampling_contract(
        split_strategy="time",
        training_sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        frame_sampling_strategy="reservoir",
        class_count=2,
    )
    selection_contract = _optuna_selection_contract()
    split_metadata = {
        "strategy": "time",
        "sample_class_counts": {},
        "sampling_contract": sampling_contract,
        "selection_contract": selection_contract,
    }
    loader_calls = 0

    def frame_loader() -> tuple[
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        dict[str, object],
    ]:
        nonlocal loader_calls
        loader_calls += 1
        return tuning_frame, validation_frame, confirmation_frame, split_metadata

    cache_kwargs = {
        "cache_dir": tmp_path / "cache" / "tuning",
        "input_parquet": input_parquet,
        "target_column": DEFAULT_ANALYTICS_TARGET_COLUMN,
        "split_plan": _streaming_split_plan(),
        "chunk_rows": 4,
        "train_partition_limit": None,
        "training_rows": 80,
        "search_validation_rows": 20,
        "confirmation_validation_rows": None,
        "sampling_strategy": "reservoir",
        "min_positive_rows": 1,
        "class_count": 2,
        "feature_columns": ("feature",),
        "optuna_selection_contract": selection_contract,
    }

    first = streaming_cache_module.load_or_create_lightgbm_tuning_frames(
        **cache_kwargs,
        frame_loader=frame_loader,
    )
    second = streaming_cache_module.load_or_create_lightgbm_tuning_frames(
        **cache_kwargs,
        frame_loader=frame_loader,
    )

    assert loader_calls == 1
    pd.testing.assert_frame_equal(first[0], second[0])
    pd.testing.assert_frame_equal(first[1], second[1])
    pd.testing.assert_frame_equal(first[2], second[2])
    assert first[3] == second[3] == split_metadata

    relocated_input = tmp_path / "relocated-analytics.parquet"
    input_parquet.replace(relocated_input)
    streaming_cache_module.load_or_create_lightgbm_tuning_frames(
        **{**cache_kwargs, "input_parquet": relocated_input},
        frame_loader=frame_loader,
    )
    assert loader_calls == 1

    changed_selection_contract = _optuna_selection_contract(training_rows=81)

    def changed_frame_loader() -> tuple[
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        dict[str, object],
    ]:
        nonlocal loader_calls
        loader_calls += 1
        return (
            tuning_frame,
            validation_frame,
            confirmation_frame,
            {
                **split_metadata,
                "selection_contract": changed_selection_contract,
            },
        )

    streaming_cache_module.load_or_create_lightgbm_tuning_frames(
        **{
            **cache_kwargs,
            "input_parquet": relocated_input,
            "training_rows": 81,
            "optuna_selection_contract": changed_selection_contract,
        },
        frame_loader=changed_frame_loader,
    )

    assert loader_calls == 2
    assert len(list((tmp_path / "cache" / "tuning").glob("*/metadata.json"))) == 2

    natural_selection_contract = _optuna_selection_contract(
        training_sampling_strategy=None
    )
    natural_split_metadata = {
        **split_metadata,
        "sampling_contract": build_optuna_tuning_sampling_contract(
            split_strategy="time",
            training_sampling_strategy=None,
            frame_sampling_strategy="reservoir",
            class_count=2,
        ),
        "selection_contract": natural_selection_contract,
    }

    def natural_frame_loader() -> tuple[
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        dict[str, object],
    ]:
        nonlocal loader_calls
        loader_calls += 1
        return (
            tuning_frame,
            validation_frame,
            confirmation_frame,
            natural_split_metadata,
        )

    streaming_cache_module.load_or_create_lightgbm_tuning_frames(
        **{
            **cache_kwargs,
            "input_parquet": relocated_input,
            "optuna_selection_contract": natural_selection_contract,
        },
        frame_loader=natural_frame_loader,
    )

    assert loader_calls == 3
    assert len(list((tmp_path / "cache" / "tuning").glob("*/metadata.json"))) == 3


def test_lightgbm_optuna_frame_cache_rejects_unbound_or_old_metadata(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    pd.DataFrame({"seed": [1]}).to_parquet(input_parquet, index=False)
    tuning_frame = pd.DataFrame(
        {"feature": [1.0], DEFAULT_ANALYTICS_TARGET_COLUMN: [True]}
    )
    validation_frame = pd.DataFrame(
        {"feature": [2.0], DEFAULT_ANALYTICS_TARGET_COLUMN: [False]}
    )
    confirmation_frame = pd.DataFrame(
        {"feature": [3.0], DEFAULT_ANALYTICS_TARGET_COLUMN: [True]}
    )
    sampling_contract = build_optuna_tuning_sampling_contract(
        split_strategy="time",
        training_sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        frame_sampling_strategy="reservoir",
        class_count=2,
    )
    selection_contract = _optuna_selection_contract()
    split_metadata = {
        "strategy": "time",
        "sampling_contract": sampling_contract,
        "selection_contract": selection_contract,
    }
    loader_calls = 0

    def frame_loader() -> tuple[
        pd.DataFrame,
        pd.DataFrame,
        pd.DataFrame,
        dict[str, object],
    ]:
        nonlocal loader_calls
        loader_calls += 1
        return tuning_frame, validation_frame, confirmation_frame, split_metadata

    cache_kwargs = {
        "cache_dir": tmp_path / "cache" / "tuning",
        "input_parquet": input_parquet,
        "target_column": DEFAULT_ANALYTICS_TARGET_COLUMN,
        "split_plan": _streaming_split_plan(),
        "chunk_rows": 4,
        "train_partition_limit": None,
        "training_rows": 80,
        "search_validation_rows": 20,
        "confirmation_validation_rows": None,
        "sampling_strategy": "reservoir",
        "min_positive_rows": 1,
        "class_count": 2,
        "feature_columns": ("feature",),
        "optuna_selection_contract": selection_contract,
    }

    streaming_cache_module.load_or_create_lightgbm_tuning_frames(
        **cache_kwargs,
        frame_loader=frame_loader,
    )
    metadata_path = next((tmp_path / "cache" / "tuning").glob("*/metadata.json"))
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["split_metadata"]["sampling_contract"] = {"version": 1}
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    streaming_cache_module.load_or_create_lightgbm_tuning_frames(
        **cache_kwargs,
        frame_loader=frame_loader,
    )
    assert loader_calls == 2

    metadata_path.write_text("[]", encoding="utf-8")
    streaming_cache_module.load_or_create_lightgbm_tuning_frames(
        **cache_kwargs,
        frame_loader=frame_loader,
    )
    assert loader_calls == 3

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["cache_contract_version"] = 1
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    streaming_cache_module.load_or_create_lightgbm_tuning_frames(
        **cache_kwargs,
        frame_loader=frame_loader,
    )
    assert loader_calls == 4

    with pytest.raises(RuntimeError, match="does not match"):
        streaming_cache_module.load_or_create_lightgbm_tuning_frames(
            **{**cache_kwargs, "cache_dir": tmp_path / "cache" / "invalid"},
            frame_loader=lambda: (
                tuning_frame,
                validation_frame,
                confirmation_frame,
                {"strategy": "time"},
            ),
        )


def test_streaming_prediction_return_keeps_float64_threshold_precision(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    threshold = 0.848573983901421
    timestamp = pd.Timestamp("2024-01-01T00:00:00Z")
    frame = pd.DataFrame(
        {
            "resource_eic": ["r1"],
            "timestamp": [timestamp],
            DEFAULT_ANALYTICS_TARGET_COLUMN: [True],
        }
    )

    class FakePreprocessor:
        def get_native_feature_names(self) -> list[str]:
            return ["feature"]

    def skip_feature_reservoir(
        reservoir: np.ndarray | None,
        fill_count: int,
        seen_count: int,
        features: np.ndarray,
        *,
        max_rows: int,
        rng: np.random.Generator,
    ) -> tuple[np.ndarray | None, int, int]:
        return reservoir, fill_count, seen_count + len(features)

    monkeypatch.setattr(
        analytics_lightgbm_module,
        "data_io_iter_streaming_partition_chunks",
        lambda **_kwargs: iter([frame]),
    )
    monkeypatch.setattr(
        analytics_lightgbm_module,
        "data_io_chunk_to_streaming_matrix",
        lambda chunk, preprocessor: np.zeros((len(chunk), 1), dtype=np.float32),
    )
    monkeypatch.setattr(
        analytics_lightgbm_module,
        "data_io_update_feature_reservoir",
        skip_feature_reservoir,
    )
    monkeypatch.setattr(
        analytics_lightgbm_module,
        "_booster_predict_normalized_probabilities",
        lambda model, test_features, class_count: np.array(
            [[1.0 - threshold, threshold]], dtype=np.float64
        ),
    )
    monkeypatch.setattr(
        analytics_lightgbm_module,
        "apply_probability_calibration",
        lambda probabilities, probability_calibrator, class_count: probabilities,
    )

    target, probabilities, _feature_sample = (
        analytics_lightgbm_module._predict_streaming_test_partition(
            model=object(),
            preprocessor=FakePreprocessor(),
            input_parquet=tmp_path / "unused.parquet",
            target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
            split=StreamingSplit(split_strategy="time", split_timestamp=timestamp),
            chunk_rows=1,
            test_limit=None,
            class_count=get_target_class_count(DEFAULT_ANALYTICS_TARGET_COLUMN),
            max_feature_sample_rows=0,
        )
    )

    assert target.tolist() == [1]
    assert probabilities.dtype == np.float64
    assert prediction_to_labels(
        probabilities,
        class_count=2,
        positive_class_threshold=threshold,
    ).tolist() == [1]
