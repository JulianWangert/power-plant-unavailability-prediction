from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from model.artifact_contract import contract_digest
from model.data_io.streaming.contracts import (
    CASE_CONTROL_SAMPLING_STRATEGY,
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    StreamingHeldoutPredictions,
    StreamingSplit,
    StreamingSplitPlan,
    build_optuna_selection_contract,
    build_optuna_tuning_sampling_contract,
    optuna_search_early_stopping_metric,
)
from model.run_generation_contract import (
    RunGenerationContext,
    validate_run_generation,
)
from model.training import lightgbm, lightgbm_cli, lightgbm_support
from model.validate_model_artifact import _additional_run_artifacts


class RecordingTrial:
    def __init__(self, values: dict[str, object]) -> None:
        self.values = values
        self.calls: dict[str, dict[str, object]] = {}

    def suggest_int(
        self,
        name: str,
        low: int,
        high: int,
        **kwargs: object,
    ) -> int:
        self.calls[name] = {"kind": "int", "low": low, "high": high, **kwargs}
        return int(self.values.get(name, low))

    def suggest_float(
        self,
        name: str,
        low: float,
        high: float,
        **kwargs: object,
    ) -> float:
        self.calls[name] = {
            "kind": "float",
            "low": low,
            "high": high,
            **kwargs,
        }
        return float(self.values.get(name, low))

    def suggest_categorical(
        self,
        name: str,
        choices: list[object],
    ) -> object:
        self.calls[name] = {"kind": "categorical", "choices": choices}
        return self.values.get(name, choices[0])


def _candidate_values(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "max_depth": 6,
        "max_leaf_nodes_log_position": 0.5,
        "max_iter": 500,
        "learning_rate": 0.03,
        "min_child_samples": 50,
        "min_split_gain_enabled": False,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "reg_alpha_enabled": False,
        "reg_lambda_enabled": False,
        "class_balance_strength": 0.5,
    }
    values.update(overrides)
    return values


def _two_stage_selection_contract(
    *,
    training_rows: int | None = 160_000,
    search_validation_rows: int | None = 100_000,
    confirmation_validation_rows: int | None = None,
    n_trials: int = 100,
) -> dict[str, object]:
    return build_optuna_selection_contract(
        split_strategy=SPLIT_STRATEGY_TIME,
        training_sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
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
        search_space_version=lightgbm_support.OPTUNA_SEARCH_SPACE_VERSION,
    )


def test_optuna_search_early_stopping_metric_is_fixed_to_average_precision() -> None:
    assert optuna_search_early_stopping_metric(class_count=2) == "average_precision"

    with pytest.raises(ValueError, match="requires binary classification"):
        optuna_search_early_stopping_metric(class_count=3)


def test_fixed_ap_selection_contract_has_stable_current_digest() -> None:
    contract = _two_stage_selection_contract()

    assert contract["version"] == 2
    assert contract["objective_metric"] == "average_precision"
    assert contract["search_early_stopping_metric"] == "average_precision"
    assert contract["confirmation_threshold_policy"] == "reuse_search_threshold_v1"
    assert contract_digest(contract) == "37324f42227d25c62a932259e9f1ca0605441018"


def test_search_space_uses_deliberate_scales_and_non_redundant_weights() -> None:
    trial = RecordingTrial(_candidate_values())

    params = lightgbm_support._suggest_lightgbm_params(trial, class_count=2)

    assert trial.calls["max_iter"]["log"] is True
    assert trial.calls["max_iter"]["low"] == 200
    assert trial.calls["max_iter"]["high"] == 2_000
    assert "step" not in trial.calls["max_iter"]
    assert trial.calls["learning_rate"]["log"] is True
    assert trial.calls["min_child_samples"]["log"] is True
    assert trial.calls["max_depth"] == {
        "kind": "int",
        "low": 3,
        "high": 12,
    }
    assert trial.calls["subsample"]["step"] == pytest.approx(0.05)
    assert trial.calls["colsample_bytree"]["step"] == pytest.approx(0.05)
    assert trial.calls["class_balance_strength"]["step"] == pytest.approx(0.05)
    assert "positive_weight_multiplier" not in trial.calls
    assert "positive_weight_multiplier" not in params
    assert params["min_split_gain"] == 0.0
    assert params["reg_alpha"] == 0.0
    assert params["reg_lambda"] == 0.0


@pytest.mark.parametrize("max_depth", [3, 4, 8, 12])
def test_leaf_search_is_log_scaled_and_respects_depth_bound(max_depth: int) -> None:
    trial = RecordingTrial(
        _candidate_values(
            max_depth=max_depth,
            max_leaf_nodes_log_position=1.0,
        )
    )

    params = lightgbm_support._suggest_lightgbm_params(trial, class_count=2)

    assert params["max_leaf_nodes"] <= min(256, 2**max_depth)
    assert trial.calls["max_leaf_nodes_log_position"] == {
        "kind": "float",
        "low": 0.0,
        "high": 1.0,
    }


def test_zero_hurdles_log_scale_only_positive_values() -> None:
    trial = RecordingTrial(
        _candidate_values(
            min_split_gain_enabled=True,
            min_split_gain_positive=0.02,
            reg_alpha_enabled=True,
            reg_alpha_positive=0.001,
            reg_lambda_enabled=True,
            reg_lambda_positive=3.0,
        )
    )

    params = lightgbm_support._suggest_lightgbm_params(trial, class_count=2)

    assert params["min_split_gain"] == pytest.approx(0.02)
    assert params["reg_alpha"] == pytest.approx(0.001)
    assert params["reg_lambda"] == pytest.approx(3.0)
    for name in (
        "min_split_gain_positive",
        "reg_alpha_positive",
        "reg_lambda_positive",
    ):
        assert trial.calls[name]["log"] is True


def test_reference_search_candidate_reconstructs_documented_configuration() -> None:
    raw_params = lightgbm_support._reference_optuna_search_params(class_count=2)
    trial = RecordingTrial(raw_params)

    effective_params = lightgbm_support._suggest_lightgbm_params(
        trial,
        class_count=2,
    )

    assert effective_params == {
        "max_iter": 300,
        "learning_rate": 0.05,
        "max_leaf_nodes": 31,
        "max_depth": 6,
        "min_child_samples": 20,
        "min_split_gain": 0.0,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "reg_alpha": 0.0,
        "reg_lambda": 1.0,
        "class_balance_strength": 1.0,
    }


@pytest.mark.parametrize(
    ("subsample", "expected_frequency"),
    [(0.85, 1), (1.0, 0)],
)
def test_classifier_wrapper_activates_row_subsampling(
    monkeypatch: pytest.MonkeyPatch,
    subsample: float,
    expected_frequency: int,
) -> None:
    captured: dict[str, object] = {}

    class FakeClassifier:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(
        lightgbm_support,
        "_import_lightgbm_classifier",
        lambda: FakeClassifier,
    )

    _, model_name = lightgbm_support._build_tree_model(
        class_count=2,
        max_iter=300,
        learning_rate=0.05,
        max_leaf_nodes=31,
        max_depth=6,
        min_child_samples=20,
        min_split_gain=0.0,
        subsample=subsample,
        colsample_bytree=0.85,
        reg_alpha=0.0,
        reg_lambda=1.0,
        max_bin=63,
        device_type="cpu",
        random_state=42,
    )

    assert model_name == "LightGBM"
    assert captured["subsample"] == subsample
    assert captured["subsample_freq"] == expected_frequency


def test_classifier_wrapper_propagates_missing_lightgbm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing_lightgbm = ModuleNotFoundError(
        "No module named 'lightgbm'",
        name="lightgbm",
    )

    def raise_missing_lightgbm() -> type:
        raise missing_lightgbm

    monkeypatch.setattr(
        lightgbm_support,
        "_import_lightgbm_classifier",
        raise_missing_lightgbm,
    )

    with pytest.raises(ModuleNotFoundError) as exc_info:
        lightgbm_support._build_tree_model(
            class_count=2,
            max_iter=300,
            learning_rate=0.05,
            max_leaf_nodes=31,
            max_depth=6,
            min_child_samples=20,
            min_split_gain=0.0,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_alpha=0.0,
            reg_lambda=1.0,
            max_bin=63,
            device_type="cpu",
            random_state=42,
        )

    assert exc_info.value is missing_lightgbm


def test_early_stopping_callback_is_rebuilt_for_cpu_retry(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    callback_count = 0

    class FakeLightGBMModule:
        @staticmethod
        def early_stopping(*args: object, **kwargs: object) -> object:
            nonlocal callback_count
            callback_count += 1
            return object()

    class RetryModel:
        def __init__(self) -> None:
            self.fit_kwargs: list[dict[str, object]] = []
            self.params: dict[str, object] = {}

        def fit(self, *args: object, **kwargs: object) -> None:
            self.fit_kwargs.append(kwargs)
            if len(self.fit_kwargs) == 1:
                raise RuntimeError("CUDA device failure")

        def set_params(self, **kwargs: object) -> None:
            self.params.update(kwargs)

    monkeypatch.setattr(
        lightgbm_support,
        "_import_lightgbm_module",
        lambda: FakeLightGBMModule,
    )
    model = RetryModel()
    features = np.array([[0.0], [1.0]])
    target = np.array([0, 1])

    effective_device = lightgbm_support._fit_tree_model_with_cpu_fallback(
        model,
        "LightGBM",
        features,
        target,
        sample_weight=np.ones(2),
        requested_device_type="cuda",
        target_column="target",
        validation_data=(features, target),
        early_stopping_rounds=10,
        class_count=2,
        early_stopping_metric="average_precision",
    )

    assert effective_device == "cpu"
    assert model.params == {"device_type": "cpu"}
    assert callback_count == 2
    assert model.fit_kwargs[0]["eval_metric"] == "average_precision"
    assert model.fit_kwargs[1]["eval_metric"] == "average_precision"
    assert model.fit_kwargs[0]["callbacks"] != model.fit_kwargs[1]["callbacks"]
    assert "cause=RuntimeError: CUDA device failure" in capsys.readouterr().out


def test_sklearn_gpu_empty_split_falls_back_to_cpu(
    capsys: pytest.CaptureFixture[str],
) -> None:
    class RetryModel:
        def __init__(self) -> None:
            self.fit_count = 0
            self.params: dict[str, object] = {}

        def fit(self, *args: object, **kwargs: object) -> None:
            self.fit_count += 1
            if self.fit_count == 1:
                raise RuntimeError("Check failed: (best_split_info.left_count) > (0)")

        def set_params(self, **kwargs: object) -> None:
            self.params.update(kwargs)

    model = RetryModel()
    features = np.array([[0.0], [1.0]])
    target = np.array([0, 1])

    effective_device = lightgbm_support._fit_tree_model_with_cpu_fallback(
        model,
        "LightGBM",
        features,
        target,
        sample_weight=None,
        requested_device_type="gpu",
        target_column="target",
    )

    assert effective_device == "cpu"
    assert model.fit_count == 2
    assert model.params == {"device_type": "cpu"}
    output = capsys.readouterr().out
    assert "best_split_info.left_count" in output
    assert "retrying with device_type=cpu" in output


def test_native_gpu_empty_split_retries_with_double_precision() -> None:
    calls: list[dict[str, object]] = []
    expected_model = object()

    class FakeLightGBMModule:
        @staticmethod
        def train(
            params: dict[str, object],
            train_set: object,
            *,
            num_boost_round: int,
        ) -> object:
            calls.append(dict(params))
            assert train_set == "dataset"
            assert num_boost_round == 300
            if len(calls) == 1:
                raise RuntimeError("Check failed: (best_split_info.left_count) > (0)")
            return expected_model

    model, effective_device = lightgbm_support._train_native_lightgbm_with_cpu_fallback(
        FakeLightGBMModule,
        {"device_type": "gpu", "max_bin": 63},
        "dataset",
        num_boost_round=300,
        requested_device_type="gpu",
        target_column="target",
    )

    assert model is expected_model
    assert effective_device == "gpu"
    assert calls == [
        {"device_type": "gpu", "max_bin": 63},
        {"device_type": "gpu", "max_bin": 63, "gpu_use_dp": True},
    ]


def test_native_gpu_double_precision_failure_falls_back_to_cpu() -> None:
    calls: list[dict[str, object]] = []
    expected_model = object()

    class FakeLightGBMModule:
        @staticmethod
        def train(
            params: dict[str, object],
            train_set: object,
            *,
            num_boost_round: int,
        ) -> object:
            calls.append(dict(params))
            if len(calls) == 1:
                raise RuntimeError("Check failed: (best_split_info.right_count) > (0)")
            if len(calls) == 2:
                raise RuntimeError("OpenCL double-precision failure")
            return expected_model

    model, effective_device = lightgbm_support._train_native_lightgbm_with_cpu_fallback(
        FakeLightGBMModule,
        {"device_type": "gpu", "max_bin": 63},
        "dataset",
        num_boost_round=300,
        requested_device_type="gpu",
        target_column="target",
    )

    assert model is expected_model
    assert effective_device == "cpu"
    assert calls == [
        {"device_type": "gpu", "max_bin": 63},
        {"device_type": "gpu", "max_bin": 63, "gpu_use_dp": True},
        {"device_type": "cpu", "max_bin": 63},
    ]


def test_case_control_tuning_sampling_matches_final_training_ratio() -> None:
    frame = pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-01-01", periods=105, freq="h"),
            "feature": np.arange(105),
            "target": [True] * 5 + [False] * 100,
        }
    )

    first = lightgbm_support._apply_tuning_training_sampling(
        frame,
        target_column="target",
        class_count=2,
        sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
    )
    second = lightgbm_support._apply_tuning_training_sampling(
        frame,
        target_column="target",
        class_count=2,
        sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
    )

    assert len(first) == 50
    assert first["target"].sum() == 5
    pd.testing.assert_frame_equal(first, second)


def test_pre_sampled_optuna_training_frame_is_not_sampled_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_lightweight_optuna_features(monkeypatch)
    monkeypatch.setattr(
        lightgbm_support,
        "_apply_tuning_training_sampling",
        lambda *_args, **_kwargs: pytest.fail(
            "a pre-sampled Optuna frame must not be sampled again"
        ),
    )

    _, study = lightgbm_support.optimize_lightgbm_hyperparameters(
        pd.DataFrame({"target": [0, 0, 0]}),
        target_column="target",
        class_count=2,
        n_trials=1,
        validation_frame=pd.DataFrame({"target": [0, 1]}),
        device_type="cpu",
        training_sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        training_frame_is_pre_sampled=True,
    )

    assert study.user_attrs["training_frame_is_pre_sampled"] is True
    assert study.user_attrs["tuning_source_rows"] == 3
    assert study.user_attrs["tuning_training_rows"] == 3


def _patch_lightweight_optuna_features(monkeypatch: pytest.MonkeyPatch) -> None:
    preprocessor = object()

    def fake_build_features(
        frame: pd.DataFrame,
        *,
        target_column: str,
        **_kwargs: object,
    ) -> tuple[np.ndarray, np.ndarray, object]:
        features = np.arange(len(frame), dtype=float).reshape(-1, 1)
        target = frame[target_column].to_numpy(dtype=int)
        return features, target, preprocessor

    monkeypatch.setattr(
        lightgbm_support,
        "_build_lightgbm_features_and_target",
        fake_build_features,
    )


def test_average_precision_optuna_maximizes_unweighted_validation_score_with_train_weights(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_lightweight_optuna_features(monkeypatch)
    captured_weights: list[np.ndarray] = []
    validation_probabilities = np.array(
        [
            [0.9, 0.1],
            [0.2, 0.8],
            [0.8, 0.2],
            [0.1, 0.9],
        ]
    )

    class FakeModel:
        best_iteration_ = 7

    monkeypatch.setattr(
        lightgbm_support,
        "_build_tree_model",
        lambda **_kwargs: (FakeModel(), "LightGBM"),
    )

    def fake_fit(*_args: object, sample_weight: np.ndarray, **_kwargs: object) -> str:
        captured_weights.append(sample_weight.copy())
        return "cpu"

    monkeypatch.setattr(
        lightgbm_support,
        "_fit_tree_model_with_cpu_fallback",
        fake_fit,
    )
    monkeypatch.setattr(
        lightgbm_support,
        "_predict_normalized_probabilities",
        lambda *_args, **_kwargs: validation_probabilities,
    )
    train_frame = pd.DataFrame({"target": [0, 0, 0, 1]})
    validation_frame = pd.DataFrame({"target": [0, 1, 0, 1]})

    best_params, study = lightgbm_support.optimize_lightgbm_hyperparameters(
        train_frame,
        target_column="target",
        class_count=2,
        n_trials=1,
        validation_frame=validation_frame,
        device_type="cpu",
    )

    assert study.direction.name == "MAXIMIZE"
    assert study.best_value == pytest.approx(1.0)
    assert study.best_trial.user_attrs["average_precision"] == pytest.approx(1.0)
    assert study.user_attrs["objective_metric"] == "average_precision"
    assert study.user_attrs["early_stopping_metric"] == "average_precision"
    assert "decision_threshold" not in study.best_trial.user_attrs
    assert best_params["max_iter"] == 7
    assert len(captured_weights) == 1
    assert captured_weights[0][-1] > captured_weights[0][0]


def _completed_trial(
    number: int,
    value: float,
    *,
    max_iter: int,
    decision_threshold: float | None = None,
) -> SimpleNamespace:
    params = lightgbm_support._reference_lightgbm_effective_params(
        class_balance_strength=1.0,
        positive_weight_multiplier=1.0,
    )
    params["max_iter"] = max_iter
    user_attrs: dict[str, object] = {"effective_params": params}
    if decision_threshold is not None:
        user_attrs["decision_threshold"] = decision_threshold
    return SimpleNamespace(
        number=number,
        value=value,
        state=SimpleNamespace(name="COMPLETE"),
        user_attrs=user_attrs,
        params={"max_iter": max_iter},
        distributions={},
    )


def test_confirmation_can_overturn_search_winner_without_early_stopping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_lightweight_optuna_features(monkeypatch)
    trials = [
        _completed_trial(1, 0.30, max_iter=7),
        _completed_trial(2, 0.20, max_iter=9),
    ]
    study = SimpleNamespace(trials=trials)
    built_iterations: list[int] = []
    fit_kwargs: list[dict[str, object]] = []

    class FakeModel:
        def __init__(self, max_iter: int) -> None:
            self.max_iter = max_iter

    def fake_build(**kwargs: object) -> tuple[FakeModel, str]:
        max_iter = int(kwargs["max_iter"])
        built_iterations.append(max_iter)
        return FakeModel(max_iter), "LightGBM"

    def fake_fit(*_args: object, **kwargs: object) -> str:
        fit_kwargs.append(dict(kwargs))
        return "cpu"

    def fake_predict(model: FakeModel, *_args: object, **_kwargs: object) -> np.ndarray:
        if model.max_iter == 7:
            return np.array([[0.1, 0.9], [0.9, 0.1], [0.1, 0.9], [0.9, 0.1]])
        return np.array([[0.9, 0.1], [0.1, 0.9], [0.8, 0.2], [0.2, 0.8]])

    monkeypatch.setattr(lightgbm_support, "_build_tree_model", fake_build)
    monkeypatch.setattr(
        lightgbm_support,
        "_fit_tree_model_with_cpu_fallback",
        fake_fit,
    )
    monkeypatch.setattr(
        lightgbm_support,
        "_predict_normalized_probabilities",
        fake_predict,
    )

    confirmed_params, metadata = lightgbm_support.confirm_lightgbm_hyperparameters(
        pd.DataFrame({"target": [0, 0, 1, 1]}),
        pd.DataFrame({"target": [0, 1, 0, 1]}),
        study=study,
        search_best_params=dict(trials[0].user_attrs["effective_params"]),
        target_column="target",
        class_count=2,
        top_k=5,
        device_type="cpu",
        training_frame_is_pre_sampled=True,
    )

    assert built_iterations == [7, 9]
    assert all("validation_data" not in kwargs for kwargs in fit_kwargs)
    assert all("early_stopping_rounds" not in kwargs for kwargs in fit_kwargs)
    assert metadata["available_complete_trials"] == 2
    assert metadata["confirmed_trial_count"] == 2
    assert metadata["winner_trial_number"] == 2
    assert metadata["candidates"][0]["search_rank"] == 1
    assert metadata["candidates"][0]["selected"] is False
    assert confirmed_params["max_iter"] == 9


def test_completed_trial_ranking_maximizes_ap_with_trial_number_ties() -> None:
    trials = [
        _completed_trial(3, 0.2, max_iter=3),
        _completed_trial(2, 0.2, max_iter=2),
        _completed_trial(1, 0.1, max_iter=1),
    ]
    study = SimpleNamespace(trials=trials)

    ranked = lightgbm_support._rank_completed_optuna_trials(study)

    assert [trial.number for trial in ranked] == [2, 3, 1]


def test_ap_candidate_metrics_never_select_a_decision_threshold() -> None:
    metrics = lightgbm_support._optuna_candidate_metrics(
        np.array([0, 1, 0, 1]),
        np.array([[0.9, 0.1], [0.4, 0.6], [0.7, 0.3], [0.2, 0.8]]),
        class_count=2,
    )

    assert metrics["average_precision"] == pytest.approx(1.0)
    assert not any(key.startswith("threshold_") for key in metrics)
    assert "decision_threshold" not in metrics


def test_optuna_artifacts_distinguish_search_and_confirmation_winners(
    tmp_path: Path,
) -> None:
    search_winner = _completed_trial(1, 0.90, max_iter=7)
    confirmed_winner = _completed_trial(2, 0.80, max_iter=9)
    study = SimpleNamespace(
        best_trial=search_winner,
        user_attrs={"objective_metric": "average_precision"},
        trials_dataframe=lambda: pd.DataFrame(
            {"number": [1, 2], "value": [0.90, 0.80]}
        ),
    )
    final_params = dict(confirmed_winner.user_attrs["effective_params"])
    selection_contract = _two_stage_selection_contract()
    confirmation_metadata = {
        "status": "completed",
        "winner_trial_number": 2,
        "winner_confirmation_value": 0.80,
        "candidates": [
            {
                "trial_number": 1,
                "search_rank": 1,
                "search_value": 0.90,
                "confirmation_rank": 2,
                "confirmation_value": 0.30,
                "status": "completed",
                "selected": False,
                "effective_params": search_winner.user_attrs["effective_params"],
                "metrics": {"average_precision": 0.30},
            },
            {
                "trial_number": 2,
                "search_rank": 2,
                "search_value": 0.80,
                "confirmation_rank": 1,
                "confirmation_value": 0.80,
                "status": "completed",
                "selected": True,
                "effective_params": final_params,
                "metrics": {"average_precision": 0.80},
            },
        ],
    }

    lightgbm._save_optuna_study(
        study,
        tmp_path,
        final_params,
        min_precision=0.05,
        min_true_positives=5,
        min_predicted_positives=50,
        decision_threshold=None,
        tuning_sampling_contract=selection_contract["tuning_sampling_contract"],
        selection_contract=selection_contract,
        confirmation_metadata=confirmation_metadata,
    )

    payload = json.loads(
        (tmp_path / "optuna_best_params.json").read_text(encoding="utf-8")
    )
    confirmation = pd.read_csv(tmp_path / "optuna_confirmation.csv")
    assert payload["search_best_trial_number"] == 1
    assert payload["confirmation_winner_trial_number"] == 2
    assert payload["best_trial_number"] == 2
    assert payload["objective_metric"] == "average_precision"
    assert payload["search_best_value_average_precision"] == pytest.approx(0.90)
    assert payload["confirmation_best_value_average_precision"] == pytest.approx(0.80)
    assert payload["best_params"]["max_iter"] == 9
    assert confirmation.loc[confirmation["selected"], "trial_number"].tolist() == [2]


def test_single_class_optuna_sample_prunes_once_and_uses_reference_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _patch_lightweight_optuna_features(monkeypatch)
    monkeypatch.setattr(
        lightgbm_support,
        "_build_tree_model",
        lambda **_kwargs: pytest.fail("a class-incomplete sample must not be fitted"),
    )

    fallback_params, study = lightgbm_support.optimize_lightgbm_hyperparameters(
        pd.DataFrame({"target": [0, 0, 0]}),
        target_column="target",
        class_count=2,
        n_trials=10,
        validation_frame=pd.DataFrame({"target": [0, 1]}),
        device_type="cpu",
        class_balance_strength=0.75,
        positive_weight_multiplier=1.5,
    )

    assert len(study.trials) == 1
    assert study.trials[0].state.name == "PRUNED"
    assert study.user_attrs["optimization_status"] == ("fallback_no_complete_trials")
    assert fallback_params["class_balance_strength"] == pytest.approx(0.75)
    assert fallback_params["positive_weight_multiplier"] == pytest.approx(1.5)
    assert lightgbm._study_best_trial_or_none(study) is None

    tuning_sampling_contract = build_optuna_tuning_sampling_contract(
        split_strategy=SPLIT_STRATEGY_TIME,
        training_sampling_strategy=CASE_CONTROL_SAMPLING_STRATEGY,
        frame_sampling_strategy="reservoir",
        class_count=2,
    )
    lightgbm._save_optuna_study(
        study,
        tmp_path,
        fallback_params,
        min_precision=0.05,
        min_true_positives=5,
        min_predicted_positives=50,
        decision_threshold=None,
        tuning_sampling_contract=tuning_sampling_contract,
        selection_contract=_two_stage_selection_contract(n_trials=10),
        confirmation_metadata={
            "status": "skipped_no_complete_search_trials",
            "winner_trial_number": None,
            "winner_confirmation_value": None,
            "candidates": [],
        },
    )
    saved = json.loads(
        (tmp_path / "optuna_best_params.json").read_text(encoding="utf-8")
    )
    assert saved["best_value_average_precision"] is None
    assert saved["best_trial_number"] is None
    assert saved["best_params"] == fallback_params
    assert saved["tuning_sampling_contract"] == tuning_sampling_contract
    assert saved["confirmation"]["status"] == ("skipped_no_complete_search_trials")
    assert (tmp_path / "optuna_confirmation.csv").is_file()


def test_cli_exposes_optuna_runtime_controls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_train(**kwargs: object) -> None:
        captured.update(kwargs)

    monkeypatch.setattr(lightgbm_cli, "train_and_analyze_model", fake_train)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "lightgbm_cli",
            "--target",
            "target",
            "--optuna-trials",
            "17",
            "--optuna-timeout",
            "90",
            "--optuna-early-stopping-rounds",
            "25",
            "--threshold-tuning-rows",
            "0",
            "--optuna-sampling-strategy",
            "head",
            "--matrix-preflight-complete",
        ],
    )

    lightgbm_cli.main()

    assert captured["optuna_trials"] == 17
    assert captured["optuna_timeout"] == 90
    assert "optuna_objective_metric" not in captured
    assert captured["optuna_early_stopping_rounds"] == 25
    assert captured["threshold_tuning_rows"] == 0
    assert captured["optuna_sampling_strategy"] == "head"


def test_cli_rejects_removed_optuna_objective_metric(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "lightgbm_cli",
            "--target",
            "target",
            "--optuna-objective-metric",
            "log_loss",
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        lightgbm_cli.main()

    assert exc_info.value.code == 2


@pytest.mark.parametrize(
    (
        "run_label",
        "downsampled",
        "optuna_trials",
        "disable_calibration",
        "expected_label",
        "expected_disable_calibration",
    ),
    (
        (None, False, 0, False, None, False),
        (None, True, 0, False, lightgbm.DOWNSAMPLED_RUN_LABEL, False),
        (
            lightgbm.DOWNSAMPLED_RUN_LABEL,
            True,
            10,
            False,
            lightgbm.DOWNSAMPLED_RUN_LABEL,
            False,
        ),
        (lightgbm.OPTUNA_RUN_LABEL, False, 10, False, "optuna", False),
        (
            None,
            False,
            0,
            True,
            lightgbm.NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL,
            True,
        ),
    ),
)
def test_run_configuration_resolves_semantic_variant_identity(
    run_label: str | None,
    downsampled: bool,
    optuna_trials: int,
    disable_calibration: bool,
    expected_label: str | None,
    expected_disable_calibration: bool,
) -> None:
    assert lightgbm.resolve_lightgbm_run_configuration(
        run_label=run_label,
        downsampled=downsampled,
        optuna_trials=optuna_trials,
        disable_probability_calibration=disable_calibration,
        split_strategy=SPLIT_STRATEGY_TIME,
    ) == (expected_label, expected_disable_calibration)


@pytest.mark.parametrize(
    ("configuration", "error_pattern"),
    (
        (
            {"run_label": lightgbm.DOWNSAMPLED_RUN_LABEL},
            "requires downsampled=True",
        ),
        (
            {"run_label": lightgbm.OPTUNA_RUN_LABEL},
            "requires optuna_trials > 0",
        ),
        (
            {"downsampled": True, "optuna_trials": 10, "disable": True},
            "cannot be combined",
        ),
        (
            {
                "run_label": (lightgbm.NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL),
                "optuna_trials": 10,
            },
            "cannot be combined",
        ),
    ),
)
def test_run_configuration_rejects_mislabelled_training_modes(
    configuration: dict[str, object],
    error_pattern: str,
) -> None:
    with pytest.raises(ValueError, match=error_pattern):
        lightgbm.resolve_lightgbm_run_configuration(
            run_label=configuration.get("run_label"),
            downsampled=bool(configuration.get("downsampled", False)),
            optuna_trials=int(configuration.get("optuna_trials", 0)),
            disable_probability_calibration=bool(configuration.get("disable", False)),
            split_strategy=SPLIT_STRATEGY_TIME,
        )


@pytest.mark.parametrize(
    "uncalibrated_args",
    (
        ("--disable-probability-calibration",),
        (
            "--run-label",
            lightgbm_cli.NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL,
        ),
    ),
)
def test_cli_rejects_uncalibrated_resource_split(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    uncalibrated_args: tuple[str, ...],
) -> None:
    monkeypatch.setattr(
        lightgbm_cli,
        "train_and_analyze_model",
        lambda **_kwargs: pytest.fail("Invalid CLI arguments must not start training."),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "lightgbm_cli",
            "--target",
            "target",
            "--split-strategy",
            SPLIT_STRATEGY_RESOURCE_EIC,
            *uncalibrated_args,
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        lightgbm_cli.main()

    assert exc_info.value.code == 2
    assert "supported only with --split-strategy time" in capsys.readouterr().err


def _binary_optuna_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "timestamp": pd.date_range("2025-01-01", periods=2, freq="h", tz="UTC"),
            "resource_eic": ["r0", "r1"],
            "target": [False, True],
        }
    )


def test_single_class_frame_counts_are_recorded_without_aborting() -> None:
    frame = pd.DataFrame({"target": [False, False, False]})

    counts = lightgbm._optuna_frame_class_counts(
        frame,
        target_column="target",
        class_count=2,
    )

    assert counts == {"class_0": 3, "class_1": 0}


def test_time_optuna_frames_use_exact_internal_validation_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validation_start = pd.Timestamp("2025-03-01T00:00:00Z")
    calibration_start = pd.Timestamp("2025-04-01T00:00:00Z")
    threshold_start = pd.Timestamp("2025-05-01T00:00:00Z")
    test_start = pd.Timestamp("2025-06-01T00:00:00Z")
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_TIME,
        test_split=StreamingSplit(
            split_strategy=SPLIT_STRATEGY_TIME,
            split_timestamp=test_start,
            purge_hours=168,
        ),
        validation_start_timestamp=validation_start,
        calibration_start_timestamp=calibration_start,
        threshold_start_timestamp=threshold_start,
        test_start_timestamp=test_start,
        purge_hours=168,
    )
    train_calls: list[dict[str, object]] = []
    validation_calls: list[dict[str, object]] = []

    def fake_train_loader(**kwargs: object) -> pd.DataFrame:
        train_calls.append(dict(kwargs))
        return _binary_optuna_frame()

    def fake_validation_loader(**kwargs: object) -> pd.DataFrame:
        validation_calls.append(dict(kwargs))
        return _binary_optuna_frame()

    monkeypatch.setattr(
        lightgbm,
        "data_io_load_optuna_case_control_time_window_frame",
        fake_train_loader,
    )
    monkeypatch.setattr(
        lightgbm,
        "data_io_load_streaming_time_window_frame",
        fake_validation_loader,
    )

    selection_contract = _two_stage_selection_contract()
    _, _, _, metadata = lightgbm._load_optuna_frames(
        input_parquet=Path("unused.parquet"),
        target_column="target",
        split_plan=split_plan,
        chunk_rows=1_000,
        train_partition_limit=None,
        training_rows=160_000,
        search_validation_rows=100_000,
        confirmation_validation_rows=None,
        sampling_strategy="reservoir",
        min_positive_rows=0,
        class_count=2,
        selection_contract=selection_contract,
    )

    confirmation_start = pd.Timestamp("2025-03-08T18:00:00Z")
    assert len(train_calls) == 1
    assert train_calls[0]["end_timestamp"] == validation_start
    assert train_calls[0]["max_rows"] == 160_000
    assert len(validation_calls) == 2
    assert validation_calls[0]["start_timestamp"] == validation_start
    assert validation_calls[0]["end_timestamp"] == confirmation_start
    assert validation_calls[0]["max_rows"] == 100_000
    assert validation_calls[0]["sampling_strategy"] == "reservoir"
    assert validation_calls[0]["min_positive_rows"] == 0
    assert validation_calls[1]["start_timestamp"] == confirmation_start
    assert validation_calls[1]["end_timestamp"] == calibration_start
    assert validation_calls[1]["max_rows"] is None
    assert validation_calls[1]["min_positive_rows"] == 0
    assert metadata["strategy"] == SPLIT_STRATEGY_TIME
    assert metadata["selection_contract"] == selection_contract
    assert (
        metadata["sampling_contract"] == selection_contract["tuning_sampling_contract"]
    )
    assert metadata["sampling_contract"]["training_frame_pre_sampled"] is True
    assert (
        metadata["sampling_contract"]["validation_class_policy"]
        == "natural_target_agnostic_v1"
    )
    assert metadata["sample_class_counts"] == {
        "train": {"class_0": 1, "class_1": 1},
        "search_validation": {"class_0": 1, "class_1": 1},
        "confirmation_validation": {"class_0": 1, "class_1": 1},
    }
    assert metadata["train_end_timestamp_effective"] == ("2025-02-22 00:00:00+00:00")
    assert metadata["search_validation_end_timestamp_effective"] == (
        "2025-03-01 18:00:00+00:00"
    )
    assert metadata["confirmation_validation_end_timestamp_effective"] == (
        "2025-03-25 00:00:00+00:00"
    )


def test_two_stage_optuna_rejects_resource_split(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    train_resources = frozenset(f"r{index}" for index in range(10))
    calibration_resources = frozenset({"calibration"})
    threshold_resources = frozenset({"threshold"})
    test_resources = frozenset({"test"})
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        test_split=StreamingSplit(
            split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
            test_resources=test_resources,
        ),
        train_resources=train_resources,
        calibration_resources=calibration_resources,
        threshold_resources=threshold_resources,
    )
    with pytest.raises(ValueError, match="split_strategy='time'"):
        lightgbm._load_optuna_frames(
            input_parquet=Path("unused.parquet"),
            target_column="target",
            split_plan=split_plan,
            chunk_rows=1_000,
            train_partition_limit=None,
            training_rows=160_000,
            search_validation_rows=100_000,
            confirmation_validation_rows=None,
            sampling_strategy="reservoir",
            min_positive_rows=0,
            class_count=2,
            selection_contract={},
        )


def test_uncalibrated_threshold_is_selected_on_dedicated_threshold_block(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    test_start = pd.Timestamp("2025-06-01T00:00:00Z")
    split = StreamingSplit(
        split_strategy=SPLIT_STRATEGY_TIME,
        split_timestamp=test_start,
        purge_hours=168,
    )
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_TIME,
        test_split=split,
        validation_start_timestamp=pd.Timestamp("2025-03-01T00:00:00Z"),
        calibration_start_timestamp=pd.Timestamp("2025-04-01T00:00:00Z"),
        threshold_start_timestamp=pd.Timestamp("2025-05-01T00:00:00Z"),
        test_start_timestamp=test_start,
        purge_hours=168,
    )
    heldout = StreamingHeldoutPredictions(
        calibration_target=np.array([0, 1]),
        calibration_probabilities=np.array([[0.8, 0.2], [0.2, 0.8]]),
        threshold_target=np.array([0, 0, 1, 1]),
        threshold_probabilities=np.array(
            [[0.9, 0.1], [0.7, 0.3], [0.3, 0.7], [0.1, 0.9]]
        ),
        test_target=np.array([0, 1]),
        test_probabilities=np.array([[0.8, 0.2], [0.2, 0.8]]),
        test_feature_sample=np.zeros((2, 1), dtype=np.float32),
        test_feature_sample_target=np.array([0, 1], dtype=np.int32),
    )
    monkeypatch.setattr(
        lightgbm,
        "data_io_collect_streaming_heldout_predictions",
        lambda **_kwargs: heldout,
    )
    monkeypatch.setattr(
        lightgbm,
        "write_test_predictions",
        lambda *_args, **_kwargs: tmp_path / "test_predictions.parquet",
    )
    analytics_kwargs: dict[str, object] = {}

    def fake_analytics(**kwargs: object) -> dict[str, float]:
        analytics_kwargs.update(kwargs)
        return {"n_samples": 2.0, "n_classes": 2.0}

    monkeypatch.setattr(lightgbm, "run_model_analytics", fake_analytics)
    feature_sample_path = tmp_path / "train_feature_sample.npy"
    np.save(feature_sample_path, np.zeros((2, 1), dtype=np.float32))
    fit = lightgbm.LightGBMFitArtifacts(
        model=object(),
        preprocessor=object(),
        feature_names=["feature"],
        train_dataset_path=tmp_path / "unused.bin",
        train_feature_sample_path=feature_sample_path,
        row_count=10,
        effective_device_type="cpu",
    )

    result = lightgbm._evaluate_streaming_lightgbm(
        fit=fit,
        input_parquet=tmp_path / "unused.parquet",
        target_column="target",
        split_plan=split_plan,
        split=split,
        split_strategy=SPLIT_STRATEGY_TIME,
        chunk_rows=1_000,
        class_count=2,
        output_dir=tmp_path,
        information_set="known_at_t",
        model_type="baseline",
        model_run_name="lightgbm",
        use_probability_calibration=False,
        use_threshold_partition=True,
        calibration_split_timestamp=split_plan.calibration_start_timestamp,
        threshold_split_timestamp=split_plan.threshold_start_timestamp,
        selected_decision_threshold=None,
        optuna_min_precision=0.0,
        optuna_min_true_positives=0,
        optuna_min_predicted_positives=0,
        shap_samples=2,
        shap_background_samples=2,
        kernel_shap_nsamples=10,
        run_label=None,
        optuna_trials=1,
    )

    selected_threshold = analytics_kwargs["positive_class_threshold"]
    assert selected_threshold is not None
    assert result.selected_decision_threshold == selected_threshold
    saved_threshold = json.loads(
        (tmp_path / "threshold_selection.json").read_text(encoding="utf-8")
    )
    assert saved_threshold["objective_metric"] == "matthews_corrcoef"
    assert saved_threshold["decision_threshold"] == selected_threshold


def test_lightgbm_evaluation_always_persists_identified_test_predictions(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    test_start = pd.Timestamp("2025-06-01T00:00:00Z")
    split = StreamingSplit(
        split_strategy=SPLIT_STRATEGY_TIME,
        split_timestamp=test_start,
        purge_hours=168,
    )
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_TIME,
        test_split=split,
        calibration_start_timestamp=pd.Timestamp("2025-04-01T00:00:00Z"),
        threshold_start_timestamp=pd.Timestamp("2025-05-01T00:00:00Z"),
        test_start_timestamp=test_start,
        purge_hours=168,
    )
    heldout = StreamingHeldoutPredictions(
        calibration_target=np.array([0, 1]),
        calibration_probabilities=np.array([[0.8, 0.2], [0.2, 0.8]]),
        threshold_target=np.array([0, 1]),
        threshold_probabilities=np.array([[0.8, 0.2], [0.2, 0.8]]),
        test_target=np.array([0, 1]),
        test_probabilities=np.array([[0.8, 0.2], [0.2, 0.8]]),
        test_feature_sample=np.zeros((2, 1), dtype=np.float32),
        test_feature_sample_target=np.array([0, 1], dtype=np.int32),
        test_resource_eic=np.array(["r1", "r2"], dtype=object),
        test_resource_group_id=np.array(["g1", "g2"], dtype=object),
        test_timestamp=np.array(
            ["2025-06-01T00:00:00", "2025-06-01T01:00:00"],
            dtype="datetime64[ns]",
        ),
    )
    monkeypatch.setattr(
        lightgbm,
        "data_io_collect_streaming_heldout_predictions",
        lambda **_kwargs: heldout,
    )
    monkeypatch.setattr(
        lightgbm.binary_decision,
        "_threshold_selection_metrics",
        lambda *_args, **_kwargs: pytest.fail(
            "Disabled threshold partition must not optimize a threshold."
        ),
    )
    persisted: dict[str, object] = {}
    monkeypatch.setattr(
        lightgbm,
        "write_test_predictions",
        lambda *_args, **kwargs: persisted.update(kwargs),
    )
    analytics: dict[str, object] = {}
    monkeypatch.setattr(
        lightgbm,
        "run_model_analytics",
        lambda **kwargs: (
            analytics.update(kwargs) or {"n_samples": 2.0, "n_classes": 2.0}
        ),
    )
    feature_sample_path = tmp_path / "train_feature_sample.npy"
    np.save(feature_sample_path, np.zeros((2, 1), dtype=np.float32))
    fit = lightgbm.LightGBMFitArtifacts(
        model=object(),
        preprocessor=object(),
        feature_names=["feature"],
        train_dataset_path=tmp_path / "unused.bin",
        train_feature_sample_path=feature_sample_path,
        row_count=10,
        effective_device_type="cpu",
    )

    result = lightgbm._evaluate_streaming_lightgbm(
        fit=fit,
        input_parquet=tmp_path / "unused.parquet",
        target_column="target",
        split_plan=split_plan,
        split=split,
        split_strategy=SPLIT_STRATEGY_TIME,
        chunk_rows=1_000,
        class_count=2,
        output_dir=tmp_path,
        information_set="known_at_t",
        model_type="baseline",
        model_run_name="lightgbm",
        use_probability_calibration=False,
        use_threshold_partition=False,
        calibration_split_timestamp=split_plan.calibration_start_timestamp,
        threshold_split_timestamp=split_plan.threshold_start_timestamp,
        selected_decision_threshold=0.5,
        optuna_min_precision=0.0,
        optuna_min_true_positives=0,
        optuna_min_predicted_positives=0,
        shap_samples=2,
        shap_background_samples=2,
        kernel_shap_nsamples=10,
        run_label=None,
        optuna_trials=0,
    )

    np.testing.assert_array_equal(persisted["resource_eic"], ["r1", "r2"])
    np.testing.assert_array_equal(persisted["resource_group_id"], ["g1", "g2"])
    np.testing.assert_allclose(
        persisted["raw_probabilities"], heldout.test_probabilities
    )
    np.testing.assert_allclose(
        analytics["raw_probabilities"], heldout.test_probabilities
    )
    np.testing.assert_array_equal(
        analytics["test_feature_sample_target"],
        heldout.test_feature_sample_target,
    )
    assert result.selected_decision_threshold == 0.5
    saved_threshold = json.loads(
        (tmp_path / "threshold_selection.json").read_text(encoding="utf-8")
    )
    assert saved_threshold["objective_metric"] == "explicit_threshold"
    assert saved_threshold["decision_threshold"] == 0.5


@dataclass(frozen=True)
class _LightGBMBundleHarness:
    run_label: str | None
    optuna_trials: int
    run_root: Path
    output_dir: Path
    model_path: Path
    input_parquet: Path
    fit: lightgbm.LightGBMFitArtifacts
    evaluation: lightgbm.LightGBMEvaluationResult
    events: list[str]
    published_bundle: dict[str, object]


def _prepare_lightgbm_bundle_harness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    calibrated: bool,
    optuna: bool = False,
) -> _LightGBMBundleHarness:
    if optuna and not calibrated:
        raise ValueError("Optuna bundle harness requires probability calibration.")
    run_label = (
        lightgbm.DOWNSAMPLED_RUN_LABEL
        if optuna
        else (
            None if calibrated else lightgbm.NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL
        )
    )
    optuna_trials = 1 if optuna else 0
    run_root = tmp_path / lightgbm.run_variant_slug(
        run_label,
        optuna=optuna,
    )
    output_dir = run_root / "analysis"
    model_path = run_root / "model" / "lightgbm_model.joblib"
    output_dir.mkdir(parents=True)
    for filename in (
        "test_predictions.parquet",
        "metrics.json",
        "metrics.csv",
        "classification_report.json",
        "threshold_selection.json",
    ):
        (output_dir / filename).write_bytes(f"artifact:{filename}".encode())
    if calibrated:
        (output_dir / "probability_calibration.json").write_bytes(
            b"artifact:probability_calibration.json"
        )
        fixed_evaluation_dir = run_root / "evaluations" / "threshold_0_5"
        fixed_evaluation_dir.mkdir(parents=True)
        for filename in (
            "metrics.json",
            "metrics.csv",
            "classification_report.json",
            "probability_calibration.json",
            "threshold_control.json",
        ):
            (fixed_evaluation_dir / filename).write_bytes(f"fixed:{filename}".encode())
    if optuna:
        for filename in (
            "optuna_best_params.json",
            "optuna_trials.csv",
            "optuna_confirmation.csv",
        ):
            (output_dir / filename).write_bytes(f"optuna:{filename}".encode())
    input_parquet = tmp_path / "standalone.parquet"
    input_parquet.write_bytes(b"parquet fixture")
    events: list[str] = []
    published_bundle: dict[str, object] = {}

    monkeypatch.setattr(
        lightgbm, "target_model_path", lambda *_args, **_kwargs: model_path
    )
    monkeypatch.setattr(
        lightgbm,
        "build_training_data_contract",
        lambda **_kwargs: {"version": 1, "input_signature": "a" * 64},
    )

    def fake_publish_bundle(**kwargs: object) -> Path:
        model_path.parent.mkdir(parents=True)
        model_path.write_bytes(b"committed model bundle")
        booster_path = model_path.parent / "lightgbm_model.generation.txt"
        booster_path.write_bytes(b"committed native booster")
        bundle = kwargs["bundle"]
        assert isinstance(bundle, dict)
        published_bundle.update(bundle)
        published_bundle["booster_model_file"] = str(booster_path)
        events.append("bundle")
        return booster_path

    real_publish_run_generation = lightgbm.publish_run_generation

    def tracking_publish_run_generation(*args: object, **kwargs: object) -> Path:
        assert model_path.is_file()
        events.append("manifest")
        return real_publish_run_generation(*args, **kwargs)

    monkeypatch.setattr(lightgbm, "publish_lightgbm_bundle", fake_publish_bundle)
    monkeypatch.setattr(
        lightgbm,
        "publish_run_generation",
        tracking_publish_run_generation,
    )
    monkeypatch.setattr(lightgbm, "new_run_id", lambda: "1" * 32)
    fit = lightgbm.LightGBMFitArtifacts(
        model=object(),
        preprocessor=object(),
        feature_names=["feature"],
        train_dataset_path=tmp_path / "unused.bin",
        train_feature_sample_path=tmp_path / "unused.npy",
        row_count=1,
        effective_device_type="cpu",
    )
    evaluation = lightgbm.LightGBMEvaluationResult(
        metrics={"n_samples": 1.0},
        probability_calibrator=object() if calibrated else None,
        selected_decision_threshold=0.5,
        fixed_threshold_evaluation_written=calibrated,
    )

    return _LightGBMBundleHarness(
        run_label=run_label,
        optuna_trials=optuna_trials,
        run_root=run_root,
        output_dir=output_dir,
        model_path=model_path,
        input_parquet=input_parquet,
        fit=fit,
        evaluation=evaluation,
        events=events,
        published_bundle=published_bundle,
    )


def _save_test_lightgbm_artifacts(
    harness: _LightGBMBundleHarness,
    *,
    evaluation: lightgbm.LightGBMEvaluationResult | None = None,
) -> None:
    lightgbm._save_lightgbm_artifacts(
        fit=harness.fit,
        evaluation=harness.evaluation if evaluation is None else evaluation,
        input_parquet=harness.input_parquet,
        input_batch=None,
        target_column="new_unplanned_outage_start_next_0_1h",
        split_plan=StreamingSplitPlan(
            split_strategy=SPLIT_STRATEGY_TIME,
            test_split=StreamingSplit(split_strategy=SPLIT_STRATEGY_TIME),
        ),
        split_strategy=SPLIT_STRATEGY_TIME,
        run_label=harness.run_label,
        optuna_trials=harness.optuna_trials,
        information_set="known_at_t",
        model_type="baseline",
        output_dir=harness.output_dir,
        information_set_metadata={"model_type": "baseline"},
        train_limit=None,
        training_sampling_strategy=(
            CASE_CONTROL_SAMPLING_STRATEGY if harness.optuna_trials > 0 else None
        ),
        hyperparameters={},
    )


@pytest.mark.parametrize(
    ("calibrated", "optuna"),
    (
        (True, False),
        (False, False),
        (True, True),
    ),
)
def test_lightgbm_bundle_commit_precedes_exact_run_manifest(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    calibrated: bool,
    optuna: bool,
) -> None:
    harness = _prepare_lightgbm_bundle_harness(
        tmp_path,
        monkeypatch,
        calibrated=calibrated,
        optuna=optuna,
    )

    _save_test_lightgbm_artifacts(harness)

    manifest = json.loads(
        (harness.run_root / "run_manifest.json").read_text(encoding="utf-8")
    )
    assert harness.events == ["bundle", "manifest"]
    expected_roles = {
        "model_bundle",
        "native_booster",
        "test_predictions",
        "metrics_json",
        "metrics_csv",
        "classification_report_json",
        "threshold_selection_json",
    }
    if calibrated:
        expected_roles.update(
            {
                "probability_calibration_json",
                "fixed_threshold_metrics_json",
                "fixed_threshold_metrics_csv",
                "fixed_threshold_classification_report_json",
                "fixed_threshold_probability_calibration_json",
                "fixed_threshold_control_json",
            }
        )
    if optuna:
        expected_roles.update(
            {
                "optuna_best_params_json",
                "optuna_trials_csv",
                "optuna_confirmation_csv",
            }
        )
    assert set(manifest["artifacts"]) == expected_roles
    validate_run_generation(
        harness.run_root,
        expected_context=RunGenerationContext(
            family="analytics_lightgbm",
            profile="baseline",
            target="new_unplanned_outage_start_next_0_1h",
            split="time",
            information_set="known_at_t",
            run_variant=harness.run_root.name,
            input_batch=None,
        ),
        model_bundle=harness.model_path,
        test_predictions=harness.output_dir / "test_predictions.parquet",
        metrics_json=harness.output_dir / "metrics.json",
        metrics_csv=harness.output_dir / "metrics.csv",
        additional_artifacts=_additional_run_artifacts(
            model_family="analytics_lightgbm",
            bundle=harness.published_bundle,
            analysis_dir=harness.output_dir,
            run_variant=harness.run_root.name,
            model_path=harness.model_path,
        ),
    )
    assert manifest["context"]["profile"] == "baseline"
    assert manifest["context"]["run_variant"] == harness.run_root.name


def test_calibrated_lightgbm_bundle_requires_probability_calibrator(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    harness = _prepare_lightgbm_bundle_harness(
        tmp_path,
        monkeypatch,
        calibrated=True,
    )
    invalid_evaluation = lightgbm.LightGBMEvaluationResult(
        metrics={"n_samples": 1.0},
        probability_calibrator=None,
        selected_decision_threshold=0.5,
        fixed_threshold_evaluation_written=False,
    )

    with pytest.raises(RuntimeError, match="requires a probability calibrator"):
        _save_test_lightgbm_artifacts(harness, evaluation=invalid_evaluation)
