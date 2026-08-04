from __future__ import annotations

import inspect
from pathlib import Path

import pytest


import model.training.lightgbm as analytics_lightgbm
import model.training.logistic_regression as analytics_logistic
import model.training.common as training_common
import model.naive_current_state as naive_current_state
from model.data_io import (
    DEFAULT_INFORMATION_SET,
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
)
from model.training import (
    model_cache_root,
    output_dir_for_information_set,
    shared_streaming_cache_dir,
    streaming_cache_dir,
    streaming_statistics_cache_dir,
)


@pytest.mark.parametrize(
    "training_function",
    [
        analytics_lightgbm.train_and_analyze_model,
        analytics_lightgbm.train_exponential_grid,
        analytics_logistic.train_and_analyze_model,
        analytics_logistic.train_exponential_grid,
        naive_current_state.evaluate_target_grid,
    ],
)
def test_model_entry_points_default_to_known_at_t(training_function: object) -> None:
    parameter = inspect.signature(training_function).parameters["information_set"]

    assert DEFAULT_INFORMATION_SET == INFORMATION_SET_KNOWN_AT_T
    assert parameter.default == INFORMATION_SET_KNOWN_AT_T


def test_information_sets_have_isolated_artifact_roots() -> None:
    known_at_t_root = output_dir_for_information_set(INFORMATION_SET_KNOWN_AT_T)
    known_futures_root = output_dir_for_information_set(INFORMATION_SET_KNOWN_FUTURES)

    assert known_at_t_root.name == INFORMATION_SET_KNOWN_AT_T
    assert known_futures_root.name == INFORMATION_SET_KNOWN_FUTURES
    assert known_at_t_root != known_futures_root


def test_model_cache_root_can_be_moved_outside_artifact_tree(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_root = tmp_path / "external-cache"
    monkeypatch.setenv("MODEL_CACHE_ROOT", str(cache_root))

    assert model_cache_root() == cache_root
    assert streaming_cache_dir(
        "new_unplanned_outage_start_next_0_1h",
        model_family="logistic_regression",
        model_profile="baseline",
    ) == (
        cache_root
        / "known_at_t/logistic_regression/baseline/time/"
        "outage_start_next_0_1h/default"
    )
    assert shared_streaming_cache_dir(
        "new_unplanned_outage_start_next_0_1h",
        model_family="lightgbm",
        model_profile="baseline",
        cache_scope="dataset",
    ) == (
        cache_root
        / "known_at_t/lightgbm/baseline/time/outage_start_next_0_1h/dataset"
    )
    statistics_dir = streaming_statistics_cache_dir(
        "outputs/model/data_io/known_at_t_smard.parquet",
        namespace="logistic_regression",
    )
    assert statistics_dir.parent == (
        cache_root / "shared_statistics/logistic_regression"
    )
    assert statistics_dir.name.startswith("known_at_t_smard-")


def test_model_cache_root_uses_integrated_model_storage_cache(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model_root = tmp_path / "model"
    (model_root / "data_io").mkdir(parents=True)
    integrated_cache = model_root / "cache"
    integrated_cache.mkdir()
    monkeypatch.delenv("MODEL_CACHE_ROOT", raising=False)
    monkeypatch.setattr(training_common, "MODEL_OUTPUT_ROOT", model_root)

    assert model_cache_root() == integrated_cache.resolve()


def test_model_cache_root_defaults_to_dedicated_artifact_sibling(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    model_root = tmp_path / "model"
    model_root.mkdir()
    monkeypatch.delenv("MODEL_CACHE_ROOT", raising=False)
    monkeypatch.setattr(training_common, "MODEL_OUTPUT_ROOT", model_root)

    assert model_cache_root() == model_root / "cache"
