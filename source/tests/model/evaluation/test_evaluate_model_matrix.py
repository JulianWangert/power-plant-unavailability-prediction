from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score, matthews_corrcoef, roc_auc_score

from model.artifact_contract import (
    MODEL_DATA_CONTRACT_VERSION,
    build_bundle_contract,
    contract_digest,
    input_file_signature,
    publish_lightgbm_bundle,
)
from model.analyze_ml_models import evaluate_model_matrix as comparison
from model.data_io.streaming.contracts import (
    StreamingSplit,
    StreamingSplitPlan,
    serialize_streaming_split_plan,
)
from model.run_generation_contract import (
    RunGenerationContractError,
    publish_run_generation,
    run_manifest_path,
)


RUN_GENERATION_ID_A = "0123456789abcdef0123456789abcdef"
RUN_GENERATION_ID_B = "fedcba9876543210fedcba9876543210"


def _baseline_spec() -> comparison.ModelRunSpec:
    return next(
        spec
        for spec in comparison.expected_model_runs()
        if spec.model_family == comparison.MODEL_FAMILY_LIGHTGBM
        and spec.model_profile == comparison.MODEL_PROFILE_BASELINE
        and spec.split_strategy == "time"
    )


def _paired_baseline_spec() -> comparison.ModelRunSpec:
    return next(
        spec
        for spec in comparison.expected_model_runs()
        if spec.model_family == comparison.MODEL_FAMILY_LIGHTGBM
        and spec.model_profile == comparison.MODEL_PROFILE_PAIRED_BASELINE
        and spec.split_strategy == "time"
    )


def _persistence_spec() -> comparison.ModelRunSpec:
    return next(
        spec
        for spec in comparison.expected_model_runs()
        if spec.model_family == comparison.MODEL_FAMILY_PERSISTENCE
        and spec.model_profile == comparison.MODEL_PROFILE_BASELINE
        and spec.split_strategy == "time"
    )


def _logistic_spec() -> comparison.ModelRunSpec:
    return next(
        spec
        for spec in comparison.expected_model_runs()
        if spec.model_family == comparison.MODEL_FAMILY_LOGISTIC
        and spec.model_profile == comparison.MODEL_PROFILE_BASELINE
        and spec.split_strategy == "time"
    )


def _batch_metadata(
    *,
    input_path: Path | None = None,
    input_sha256: str | None = None,
) -> comparison.ModelDataBatchMetadata:
    profile_inputs: dict[str, comparison.ModelDataProfileInput] = {}
    if input_path is not None:
        size_bytes, edge_blake2b = comparison._retained_relocatable_file_identity(
            input_path
        )
        profile_inputs[comparison.MODEL_PROFILE_BASELINE] = (
            comparison.ModelDataProfileInput(
                path=input_path.resolve(),
                sha256=(
                    input_file_signature(input_path)
                    if input_sha256 is None
                    else input_sha256
                ),
                size_bytes=size_bytes,
                edge_blake2b=edge_blake2b,
            )
        )
    return comparison.ModelDataBatchMetadata(
        batch_id="batch-1",
        manifest_sha256="f" * 64,
        profile_inputs=profile_inputs,
    )


class _FakeNativeBooster:
    def save_model(self, filename: str) -> None:
        Path(filename).write_bytes(b"native booster")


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


def _prediction_frame(
    spec: comparison.ModelRunSpec,
    *,
    information_set: str = "known_at_t",
    signature: str = "a" * 64,
    prediction_contract_version: int = (comparison.TEST_PREDICTIONS_CONTRACT_VERSION),
) -> pd.DataFrame:
    row_count = 16
    resources = [f"resource_{index // 2:02d}" for index in range(row_count)]
    raw = np.linspace(0.05, 0.95, row_count)
    calibrated = np.clip(raw * 0.9 + 0.04, 0.0, 1.0)
    threshold = 0.5
    return pd.DataFrame(
        {
            "resource_eic": resources,
            "resource_group_id": resources,
            "timestamp": pd.date_range(
                "2025-01-01", periods=row_count, freq="h", tz="UTC"
            ),
            "target": np.tile([0, 1], row_count // 2),
            "raw_probability": raw,
            "calibrated_probability": calibrated,
            "selected_prediction": (calibrated >= threshold).astype(np.int8),
            "split": "test",
            "split_strategy": spec.split_strategy,
            "information_set": information_set,
            "model_type": spec.prediction_model_type,
            "profile": f"{information_set}/{spec.prediction_model_type}",
            "model_name": spec.run_name,
            "target_name": spec.target_column,
            "input_signature": signature,
            "decision_threshold": threshold,
            "test_predictions_contract_version": prediction_contract_version,
        }
    )


def _metrics_for_predictions(
    predictions: pd.DataFrame,
    spec: comparison.ModelRunSpec,
) -> dict[str, object]:
    target = predictions["target"].to_numpy(dtype=np.int8)
    raw_probability = predictions["raw_probability"].to_numpy(dtype=float)
    selected_prediction = predictions["selected_prediction"].to_numpy(dtype=np.int8)
    raw_roc_auc = float(roc_auc_score(target, raw_probability))
    raw_average_precision = float(average_precision_score(target, raw_probability))
    return {
        "n_samples": len(target),
        "support_class_0": int(np.count_nonzero(target == 0)),
        "support_class_1": int(np.count_nonzero(target == 1)),
        "matthews_corrcoef": float(matthews_corrcoef(target, selected_prediction)),
        "raw_roc_auc": raw_roc_auc,
        "raw_average_precision": raw_average_precision,
        "roc_auc": raw_roc_auc,
        "average_precision": raw_average_precision,
        "ranking_probability_source": "raw",
        "probability_metric_source": "calibrated",
        "target_name": spec.target_column,
    }


def _write_auditable_persistence_generation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    run_id: str = RUN_GENERATION_ID_A,
    retained_v4: bool = False,
) -> tuple[
    comparison.ModelRunSpec,
    Path,
    comparison.ModelDataBatchMetadata,
    Path,
    dict[str, Path],
]:
    spec = _persistence_spec()
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"value": [1, 2]}).to_parquet(input_parquet, index=False)
    current_input_signature = input_file_signature(input_parquet)
    size_bytes, edge_blake2b = comparison._retained_relocatable_file_identity(
        input_parquet
    )
    retained_input_signature = {
        "path": "D:/retained-export/known_at_t.parquet",
        "size_bytes": size_bytes,
        "mtime_ns": 1_735_689_600_000_000_000,
        "edge_blake2b": edge_blake2b,
    }
    prediction_input_signature = (
        contract_digest(retained_input_signature)
        if retained_v4
        else current_input_signature
    )
    runs_root = tmp_path / "runs"
    analysis_dir = spec.analysis_dir(runs_root)
    analysis_dir.mkdir(parents=True)
    predictions = _prediction_frame(
        spec,
        signature=prediction_input_signature,
        prediction_contract_version=(
            comparison.RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION
            if retained_v4
            else comparison.TEST_PREDICTIONS_CONTRACT_VERSION
        ),
    )
    prediction_path = analysis_dir / "test_predictions.parquet"
    predictions.to_parquet(prediction_path, index=False)
    metrics = _metrics_for_predictions(predictions, spec)
    metrics_path = analysis_dir / "metrics.json"
    metrics_csv_path = analysis_dir / "metrics.csv"
    metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
    pd.DataFrame([metrics]).to_csv(metrics_csv_path, index=False)
    model_path = analysis_dir.parent / "model" / "naive_current_state_model.joblib"
    model_path.parent.mkdir()
    joblib.dump(
        {
            "bundle_contract": build_bundle_contract(
                model_family="analytics_naive_current_state"
            ),
            "data_contract": {
                "version": (
                    comparison.RETAINED_MODEL_DATA_CONTRACT_VERSION
                    if retained_v4
                    else MODEL_DATA_CONTRACT_VERSION
                ),
                "input_signature": (
                    retained_input_signature if retained_v4 else current_input_signature
                ),
                "target_column": spec.target_column,
                "split_plan": _current_time_split_plan_contract(),
                "source_limit": None,
                "train_limit": None,
                "training_sampling_strategy": None,
                "preprocessor_signature": None,
            },
            "information_set": "known_at_t",
            "split_strategy": spec.split_strategy,
            "cohort_profile": spec.model_profile,
        },
        model_path,
    )

    def unexpected_canonical_profile_path(*_args: object) -> Path:
        raise AssertionError("strict audit must use the validated profile snapshot")

    monkeypatch.setattr(
        comparison,
        "parquet_path_for_model_profile",
        unexpected_canonical_profile_path,
    )
    model_data_batch = _batch_metadata(
        input_path=input_parquet,
        input_sha256=current_input_signature,
    )
    marker_path = publish_run_generation(
        analysis_dir.parent,
        run_id=run_id,
        context=comparison._run_generation_context(
            spec,
            information_set="known_at_t",
            model_data_batch=model_data_batch,
        ),
        model_bundle=model_path,
        test_predictions=prediction_path,
        metrics_json=metrics_path,
        metrics_csv=metrics_csv_path,
    )
    return (
        spec,
        runs_root,
        model_data_batch,
        marker_path,
        {
            "model_bundle": model_path,
            "test_predictions": prediction_path,
            "metrics_json": metrics_path,
            "metrics_csv": metrics_csv_path,
        },
    )


def _retained_lightgbm_bundle_fixture(
    tmp_path: Path,
) -> tuple[
    comparison.ModelRunSpec,
    Path,
    dict[str, object],
    comparison.ModelDataProfileInput,
]:
    spec = _baseline_spec()
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"value": [1, 2]}).to_parquet(input_parquet, index=False)
    input_sha256, input_size, input_edge = comparison._stable_model_data_file_identity(
        input_parquet
    )
    model_data_input = comparison.ModelDataProfileInput(
        path=input_parquet.resolve(),
        sha256=input_sha256,
        size_bytes=input_size,
        edge_blake2b=input_edge,
    )
    analysis_dir = spec.analysis_dir(tmp_path / "runs")
    analysis_dir.mkdir(parents=True)
    model_path = analysis_dir.parent / "model" / "lightgbm_model.joblib"
    model_path.parent.mkdir()
    generation = "0123456789abcdef0123456789abcdef"
    booster_path = model_path.with_name(f"{model_path.stem}.{generation}.txt")
    booster_path.write_bytes(b"retained native booster")
    _booster_sha256, booster_size, booster_edge = (
        comparison._stable_model_data_file_identity(booster_path)
    )
    bundle: dict[str, object] = {
        "bundle_contract": build_bundle_contract(model_family="analytics_lightgbm"),
        "data_contract": {
            "version": comparison.RETAINED_MODEL_DATA_CONTRACT_VERSION,
            "input_signature": {
                "path": "D:/retained/known_at_t.parquet",
                "size_bytes": input_size,
                "mtime_ns": 1_735_689_600_000_000_000,
                "edge_blake2b": input_edge,
            },
            "target_column": spec.target_column,
            "split_plan": _current_time_split_plan_contract(),
            "source_limit": None,
            "train_limit": None,
            "training_sampling_strategy": None,
            "preprocessor_signature": None,
        },
        "information_set": "known_at_t",
        "information_set_metadata": {"model_type": spec.model_profile},
        "split_strategy": spec.split_strategy,
        "probability_calibrator": {"method": "isotonic"},
        "booster_model_file": f"D:/retained/{booster_path.name}",
        "native_booster_contract": {
            "version": comparison.RETAINED_LIGHTGBM_BOOSTER_CONTRACT_VERSION,
            "generation": generation,
            "signature": {
                "path": f"D:/retained/{booster_path.name}",
                "size_bytes": booster_size,
                "mtime_ns": 1_735_689_600_000_000_000,
                "edge_blake2b": booster_edge,
            },
        },
    }
    joblib.dump(bundle, model_path)
    prediction_path = analysis_dir / "test_predictions.parquet"
    metrics_path = analysis_dir / "metrics.json"
    metrics_csv_path = analysis_dir / "metrics.csv"
    prediction_path.write_bytes(b"bound predictions")
    metrics_path.write_bytes(b"{}")
    metrics_csv_path.write_bytes(b"metric\n1\n")
    batch = comparison.ModelDataBatchMetadata(
        batch_id="batch-1",
        manifest_sha256="f" * 64,
        profile_inputs={comparison.MODEL_PROFILE_BASELINE: model_data_input},
    )
    publish_run_generation(
        analysis_dir.parent,
        run_id=RUN_GENERATION_ID_A,
        context=comparison._run_generation_context(
            spec,
            information_set="known_at_t",
            model_data_batch=batch,
        ),
        model_bundle=model_path,
        test_predictions=prediction_path,
        metrics_json=metrics_path,
        metrics_csv=metrics_csv_path,
        additional_artifacts={"native_booster": booster_path},
    )
    return spec, model_path, bundle, model_data_input


def test_current_matrix_is_exactly_150_runs() -> None:
    runs = comparison.expected_model_runs()

    assert len(runs) == 150
    assert len({run.run_id for run in runs}) == 150
    assert Counter(run.model_family for run in runs) == {
        comparison.MODEL_FAMILY_LIGHTGBM: 108,
        comparison.MODEL_FAMILY_LOGISTIC: 6,
        comparison.MODEL_FAMILY_PERSISTENCE: 36,
    }
    assert Counter(run.split_strategy for run in runs) == {
        "time": 75,
        "resource_eic": 75,
    }


def test_default_run_allowlist_covers_documented_launcher_sensitivities() -> None:
    core = comparison.expected_model_runs()
    allowed = comparison.allowed_default_model_runs()

    assert len(allowed) == len({run.run_id for run in allowed}) == 252
    assert {run.run_id for run in core}.issubset(run.run_id for run in allowed)
    assert Counter(run.model_family for run in allowed) == {
        comparison.MODEL_FAMILY_LIGHTGBM: 144,
        comparison.MODEL_FAMILY_LOGISTIC: 72,
        comparison.MODEL_FAMILY_PERSISTENCE: 36,
    }
    assert Counter(run.model_profile for run in allowed) == {
        comparison.MODEL_PROFILE_BASELINE: 72,
        comparison.MODEL_PROFILE_PAIRED_BASELINE: 72,
        comparison.MODEL_PROFILE_SMARD: 54,
        comparison.MODEL_TYPE_NO_PEGEL_BASELINE: 54,
    }


def test_current_comparisons_are_exactly_162_without_pseudo_pairs() -> None:
    comparisons = comparison.expected_paired_comparisons()

    assert len(comparisons) == 162
    assert len({item.comparison_id for item in comparisons}) == 162
    assert Counter(item.comparison_kind for item in comparisons) == {
        "smard_vs_paired_baseline": 54,
        "lightgbm_vs_logistic_regression": 54,
        "lightgbm_vs_persistence": 54,
    }
    for item in comparisons:
        assert item.candidate.split_strategy == item.reference.split_strategy
        assert item.candidate.target_column == item.reference.target_column
        assert not (
            item.candidate.model_profile == comparison.MODEL_PROFILE_BASELINE
            and item.reference.model_profile == comparison.MODEL_PROFILE_PAIRED_BASELINE
        )
        if item.comparison_kind == "smard_vs_paired_baseline":
            assert item.candidate.model_profile == comparison.MODEL_PROFILE_SMARD
            assert (
                item.reference.model_profile == comparison.MODEL_PROFILE_PAIRED_BASELINE
            )


def test_prediction_artifact_enforces_current_context_and_decisions(
    tmp_path: Path,
) -> None:
    spec = _baseline_spec()
    path = tmp_path / "test_predictions.parquet"
    frame = _prediction_frame(spec)
    frame.to_parquet(path, index=False)

    loaded = comparison.load_prediction_artifact(
        path, spec=spec, information_set="known_at_t"
    )

    assert len(loaded) == len(frame)
    assert loaded.attrs["input_signature"] == "a" * 64
    assert loaded["resource_group_id"].equals(loaded["resource_eic"])

    frame.loc[0, "selected_prediction"] = 1 - frame.loc[0, "selected_prediction"]
    frame.to_parquet(path, index=False)
    with pytest.raises(ValueError, match="selected_prediction disagrees"):
        comparison.load_prediction_artifact(
            path, spec=spec, information_set="known_at_t"
        )


def test_retained_prediction_v1_requires_exact_manifest_binding(
    tmp_path: Path,
) -> None:
    spec = _baseline_spec()
    path = tmp_path / "test_predictions.parquet"
    frame = _prediction_frame(
        spec,
        signature="b" * 40,
        prediction_contract_version=(
            comparison.RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION
        ),
    )
    frame.to_parquet(path, index=False)

    with pytest.raises(ValueError, match="explicit run-manifest binding"):
        comparison.load_prediction_artifact(
            path,
            spec=spec,
            information_set="known_at_t",
        )

    artifact_sha256 = input_file_signature(path)
    loaded = comparison.load_prediction_artifact(
        path,
        spec=spec,
        information_set="known_at_t",
        retained_v1_manifest_sha256=artifact_sha256,
    )

    assert loaded.attrs["input_signature"] == "b" * 40
    assert loaded.attrs["test_predictions_contract_version"] == 1

    with pytest.raises(ValueError, match="does not match its run manifest"):
        comparison.load_prediction_artifact(
            path,
            spec=spec,
            information_set="known_at_t",
            retained_v1_manifest_sha256="f" * 64,
        )


def test_retained_prediction_v1_rejects_nonexact_digest(
    tmp_path: Path,
) -> None:
    spec = _baseline_spec()
    path = tmp_path / "test_predictions.parquet"
    frame = _prediction_frame(
        spec,
        signature="b" * 64,
        prediction_contract_version=(
            comparison.RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION
        ),
    )
    frame.to_parquet(path, index=False)

    with pytest.raises(ValueError, match="40-character retained-v1"):
        comparison.load_prediction_artifact(
            path,
            spec=spec,
            information_set="known_at_t",
            retained_v1_manifest_sha256=input_file_signature(path),
        )


@pytest.mark.parametrize("invalid_binding", (True, 123, "A" * 64, "a" * 63))
def test_prediction_loader_rejects_malformed_retained_binding(
    invalid_binding: object,
    tmp_path: Path,
) -> None:
    spec = _baseline_spec()
    path = tmp_path / "test_predictions.parquet"
    _prediction_frame(spec).to_parquet(path, index=False)

    with pytest.raises(ValueError, match="one SHA-256 digest"):
        comparison.load_prediction_artifact(
            path,
            spec=spec,
            information_set="known_at_t",
            retained_v1_manifest_sha256=invalid_binding,  # type: ignore[arg-type]
        )


def test_prediction_artifact_rejects_duplicate_keys_and_invalid_signature(
    tmp_path: Path,
) -> None:
    spec = _baseline_spec()
    path = tmp_path / "test_predictions.parquet"
    frame = _prediction_frame(spec)
    frame.loc[1, ["resource_eic", "resource_group_id", "timestamp"]] = frame.loc[
        0, ["resource_eic", "resource_group_id", "timestamp"]
    ]
    frame.to_parquet(path, index=False)

    with pytest.raises(ValueError, match="duplicate"):
        comparison.load_prediction_artifact(
            path, spec=spec, information_set="known_at_t"
        )

    frame = _prediction_frame(spec, signature="not-a-digest")
    frame.to_parquet(path, index=False)
    with pytest.raises(ValueError, match="SHA-256 input_signature"):
        comparison.load_prediction_artifact(
            path, spec=spec, information_set="known_at_t"
        )


def test_prediction_artifact_rejects_resource_assigned_to_multiple_groups(
    tmp_path: Path,
) -> None:
    spec = _paired_baseline_spec()
    path = tmp_path / "test_predictions.parquet"
    frame = _prediction_frame(spec)
    frame.loc[1, "resource_group_id"] = "different_group"
    frame.to_parquet(path, index=False)

    with pytest.raises(ValueError, match="multiple resource_group_id"):
        comparison.load_prediction_artifact(
            path, spec=spec, information_set="known_at_t"
        )


def test_run_audit_rejects_mcc_inconsistent_with_atomic_predictions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = _baseline_spec()
    analysis_dir = spec.analysis_dir(tmp_path)
    analysis_dir.mkdir(parents=True)
    predictions = _prediction_frame(spec)
    predictions.to_parquet(analysis_dir / "test_predictions.parquet", index=False)
    target = predictions["target"].to_numpy(dtype=np.int8)
    raw_probability = predictions["raw_probability"].to_numpy(dtype=float)
    metrics = {
        "n_samples": len(target),
        "support_class_0": int(np.count_nonzero(target == 0)),
        "support_class_1": int(np.count_nonzero(target == 1)),
        "matthews_corrcoef": 0.123456,
        "raw_roc_auc": float(roc_auc_score(target, raw_probability)),
        "raw_average_precision": float(
            average_precision_score(target, raw_probability)
        ),
        "roc_auc": float(roc_auc_score(target, raw_probability)),
        "average_precision": float(average_precision_score(target, raw_probability)),
        "ranking_probability_source": "raw",
        "probability_metric_source": "calibrated",
        "target_name": spec.target_column,
    }
    with (analysis_dir / "metrics.json").open("w", encoding="utf-8") as file:
        json.dump(metrics, file)
    pd.DataFrame([metrics]).to_csv(analysis_dir / "metrics.csv", index=False)
    run_manifest_path(analysis_dir.parent).write_bytes(b"captured marker")
    model_path = analysis_dir.parent / "model" / "model.joblib"
    monkeypatch.setattr(
        comparison,
        "_audit_model_bundle",
        lambda *_args, **_kwargs: comparison.ModelBundleAuditResult(
            model_path=model_path,
            bundle={},
        ),
    )
    relocated_input = tmp_path / "relocated" / "known_at_t.parquet"
    relocated_input.parent.mkdir()
    relocated_input.write_bytes(b"model data")

    with pytest.raises(ValueError, match="matthews_corrcoef"):
        comparison._audit_run(
            spec,
            runs_root=tmp_path,
            information_set="known_at_t",
            model_data_batch=_batch_metadata(
                input_path=relocated_input,
                input_sha256="a" * 64,
            ),
        )


def test_provisional_run_audit_uses_stored_metrics_without_loading_predictions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = _baseline_spec()
    analysis_dir = spec.analysis_dir(tmp_path)
    analysis_dir.mkdir(parents=True)
    metrics = _metrics_for_predictions(_prediction_frame(spec), spec)
    with (analysis_dir / "metrics.json").open("w", encoding="utf-8") as file:
        json.dump(metrics, file)
    pd.DataFrame([metrics]).to_csv(analysis_dir / "metrics.csv", index=False)
    run_manifest_path(analysis_dir.parent).write_bytes(b"captured marker")
    monkeypatch.setattr(
        comparison,
        "load_prediction_artifact",
        lambda *_args, **_kwargs: pytest.fail("predictions must not be loaded"),
    )
    monkeypatch.setattr(
        comparison,
        "_manifest_bound_additional_artifacts",
        lambda *_args, **_kwargs: {},
    )
    monkeypatch.setattr(
        comparison,
        "validate_run_generation",
        lambda *_args, **_kwargs: {"run_id": RUN_GENERATION_ID_A},
    )

    row = comparison._audit_run(
        spec,
        runs_root=tmp_path,
        information_set="known_at_t",
        model_data_batch=_batch_metadata(),
        validate_model_bundle_semantics=False,
        recompute_prediction_metrics=False,
    )

    assert row["n_samples"] == metrics["n_samples"]
    assert row["raw_average_precision"] == metrics["raw_average_precision"]
    assert row["matthews_corrcoef"] == metrics["matthews_corrcoef"]
    assert pd.isna(row["resource_count"])


@pytest.mark.parametrize(
    ("mismatch", "error_pattern"),
    (
        ("key", "identical .* key sets"),
        ("target", "different target values"),
        ("cluster", "different resource_group_id"),
    ),
)
def test_aligned_pair_rejects_every_identity_mismatch(
    mismatch: str,
    error_pattern: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    comparison_spec = comparison.expected_paired_comparisons()[0]
    candidate = pd.DataFrame(
        {
            "resource_eic": ["resource_1", "resource_2"],
            "timestamp": pd.to_datetime(
                ["2025-01-01T00:00:00Z", "2025-01-01T01:00:00Z"], utc=True
            ),
            "target": np.array([0, 1], dtype=np.int8),
            "raw_probability": [0.1, 0.9],
            "resource_group_id": ["plant_1", "plant_2"],
        }
    )
    reference = candidate.copy()
    if mismatch == "key":
        reference.loc[1, "timestamp"] = pd.Timestamp("2025-01-02T01:00:00Z")
    elif mismatch == "target":
        reference.loc[1, "target"] = 0
    else:
        reference.loc[1, "resource_group_id"] = "different_plant"
    artifacts = iter((candidate, reference))
    monkeypatch.setattr(
        comparison,
        "load_prediction_artifact",
        lambda *_args, **_kwargs: next(artifacts),
    )

    with pytest.raises(ValueError, match=error_pattern):
        comparison._aligned_pair(
            comparison_spec,
            runs_root=tmp_path,
            information_set="known_at_t",
        )


def test_matrix_audit_is_fail_closed_for_missing_and_unexpected_runs(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    unexpected = (
        runs_root
        / "rogue"
        / "baseline"
        / "time"
        / "outage_start_next_0_1h"
        / "default"
        / "analysis"
        / "test_predictions.parquet"
    )
    unexpected.parent.mkdir(parents=True)
    unexpected.write_bytes(b"stale")
    legacy_unexpected = (
        runs_root
        / "lightgbm_time"
        / "outage_start_next_0_1h"
        / "default"
        / "analysis"
        / "test_predictions.parquet"
    )
    legacy_unexpected.parent.mkdir(parents=True)
    legacy_unexpected.write_bytes(b"legacy")

    result = comparison.audit_model_matrix(
        runs_root,
        model_data_batch=_batch_metadata(),
    )

    assert len(result.rows) == 150
    assert result.complete_count == 0
    assert (result.rows["status"] == "invalid").all()
    assert result.unexpected_prediction_paths == (
        "lightgbm_time/outage_start_next_0_1h/default/analysis/"
        "test_predictions.parquet",
        "rogue/baseline/time/outage_start_next_0_1h/default/analysis/"
        "test_predictions.parquet",
    )
    with pytest.raises(comparison.ModelMatrixAuditError, match="150/150"):
        comparison.require_complete_matrix(result)


def test_matrix_audit_validates_present_allowlisted_sensitivities(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    allowed = comparison.allowed_default_model_runs()
    supplemental = [
        next(
            spec
            for spec in allowed
            if spec.model_family == comparison.MODEL_FAMILY_LOGISTIC
            and spec.target_column == comparison.START_TARGET_COLUMNS[1]
        ),
        next(
            spec
            for spec in allowed
            if spec.model_profile == comparison.MODEL_TYPE_NO_PEGEL_BASELINE
        ),
    ]
    runs_root = tmp_path / "runs"
    for spec in supplemental:
        prediction_path = spec.analysis_dir(runs_root) / "test_predictions.parquet"
        prediction_path.parent.mkdir(parents=True, exist_ok=True)
        prediction_path.write_bytes(b"present")

    def fake_audit_run(
        spec: comparison.ModelRunSpec,
        **_kwargs: object,
    ) -> dict[str, object]:
        return {
            "run_id": spec.run_id,
            "model_profile": spec.model_profile,
            "status": "complete",
            "input_signature_digest": spec.model_profile[0] * 64,
        }

    monkeypatch.setattr(comparison, "_audit_run", fake_audit_run)

    result = comparison.audit_model_matrix(
        runs_root,
        model_data_batch=_batch_metadata(),
    )

    assert len(result.rows) == result.complete_count == 152
    assert result.required_complete_count == 150
    assert result.supplemental_count == 2
    assert result.unexpected_prediction_paths == ()
    assert result.is_complete


def test_matrix_audit_allows_documented_auxiliary_benchmark_outputs(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    auxiliary = comparison.documented_auxiliary_default_runs("known_at_t")[0]
    auxiliary_prediction = (
        auxiliary.analysis_dir(runs_root) / "test_predictions.parquet"
    )
    auxiliary_prediction.parent.mkdir(parents=True)
    auxiliary_prediction.write_bytes(b"separately audited")

    result = comparison.audit_model_matrix(
        runs_root,
        model_data_batch=_batch_metadata(),
    )

    assert len(result.rows) == 150
    assert auxiliary.run_id not in set(result.rows["run_id"])
    assert result.unexpected_prediction_paths == ()


def test_documented_auxiliary_runs_cover_calendar_history_matrix() -> None:
    known_at_t = comparison.documented_auxiliary_default_runs("known_at_t")
    known_futures = comparison.documented_auxiliary_default_runs("known_futures")

    assert (
        len(known_at_t)
        == comparison.DOCUMENTED_AUXILIARY_DEFAULT_RUN_COUNTS["known_at_t"]
        == 36
    )
    assert Counter(spec.model_profile for spec in known_at_t) == {
        comparison.MODEL_TYPE_CALENDAR_HISTORY: 18,
        comparison.MODEL_TYPE_PAIRED_CALENDAR_HISTORY: 18,
    }
    assert (
        len(known_futures)
        == comparison.DOCUMENTED_AUXILIARY_DEFAULT_RUN_COUNTS["known_futures"]
        == 36
    )
    assert Counter(spec.model_profile for spec in known_futures) == {
        comparison.MODEL_TYPE_CALENDAR_HISTORY: 18,
        comparison.MODEL_TYPE_PAIRED_CALENDAR_HISTORY: 18,
    }
    assert {
        (spec.model_profile, spec.split_strategy, spec.target_column)
        for spec in known_futures
    } == {
        (model_profile, split_strategy, target_column)
        for model_profile in (
            comparison.MODEL_TYPE_CALENDAR_HISTORY,
            comparison.MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
        )
        for split_strategy in comparison.SPLIT_STRATEGY_CHOICES
        for target_column in comparison.START_TARGET_COLUMNS
    }


def test_archived_no_identity_paths_are_exact_and_known_at_t_only(
    tmp_path: Path,
) -> None:
    target_slugs = (
        "outage_start_next_0_1h",
        "outage_start_next_1_2h",
        "outage_start_next_2_4h",
        "outage_start_next_4_8h",
        "outage_start_next_8_16h",
        "outage_start_next_16_32h",
        "outage_start_next_32_64h",
        "outage_start_next_64_96h",
        "outage_start_next_96_168h",
    )
    paths = comparison.archived_no_identity_prediction_paths(
        "known_at_t",
        tmp_path,
    )

    assert len(paths) == comparison.ARCHIVED_NO_IDENTITY_PREDICTION_COUNT == 18
    assert {path.relative_to(tmp_path.resolve()).as_posix() for path in paths} == {
        "lightgbm/no_identity_baseline/"
        f"{split_strategy}/{target_slug}/default/analysis/test_predictions.parquet"
        for split_strategy in ("time", "resource_eic")
        for target_slug in target_slugs
    }
    assert (
        comparison.archived_no_identity_prediction_paths(
            "known_futures",
            tmp_path,
        )
        == frozenset()
    )


def test_matrix_inventory_ignores_only_archived_known_at_t_no_identity_path(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    archived_path = next(
        iter(
            comparison.archived_no_identity_prediction_paths(
                "known_at_t",
                runs_root,
            )
        )
    )
    archived_path.parent.mkdir(parents=True)
    archived_path.write_bytes(b"archived predecessor output")

    known_at_t = comparison.audit_model_matrix(
        runs_root,
        model_data_batch=_batch_metadata(),
        information_set="known_at_t",
    )
    known_futures = comparison.audit_model_matrix(
        runs_root,
        model_data_batch=_batch_metadata(),
        information_set="known_futures",
    )

    assert known_at_t.unexpected_prediction_paths == ()
    assert not known_at_t.rows["run_id"].str.contains("no_identity_baseline").any()
    assert known_futures.unexpected_prediction_paths == (
        archived_path.relative_to(runs_root).as_posix(),
    )


def test_matrix_inventory_rejects_file_symlink_alias_of_archived_path(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    archived_path = next(
        iter(
            comparison.archived_no_identity_prediction_paths(
                "known_at_t",
                runs_root,
            )
        )
    )
    archived_path.parent.mkdir(parents=True)
    archived_path.write_bytes(b"archived predecessor output")
    alias_path = (
        runs_root
        / "lightgbm"
        / "rogue_no_identity_alias"
        / "time"
        / "outage_start_next_0_1h"
        / "default"
        / "analysis"
        / "test_predictions.parquet"
    )
    alias_path.parent.mkdir(parents=True)
    try:
        alias_path.symlink_to(archived_path)
    except OSError as exc:
        pytest.skip(f"File symbolic links are unavailable: {exc}")

    result = comparison.audit_model_matrix(
        runs_root,
        model_data_batch=_batch_metadata(),
        information_set="known_at_t",
    )

    assert result.unexpected_prediction_paths == (
        alias_path.relative_to(runs_root).as_posix(),
    )


def test_matrix_inventory_rejects_active_no_identity_default_path(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    prediction_path = (
        runs_root
        / "lightgbm"
        / "no_identity_baseline"
        / "time"
        / "outage_active_next_0_1h"
        / "default"
        / "analysis"
        / "test_predictions.parquet"
    )
    prediction_path.parent.mkdir(parents=True)
    prediction_path.write_bytes(b"not archived")

    result = comparison.audit_model_matrix(
        runs_root,
        model_data_batch=_batch_metadata(),
        information_set="known_at_t",
    )

    assert result.unexpected_prediction_paths == (
        prediction_path.relative_to(runs_root).as_posix(),
    )


def test_matrix_audit_allows_known_futures_paired_calendar_history_output(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    auxiliary = next(
        spec
        for spec in comparison.documented_auxiliary_default_runs("known_futures")
        if spec.model_profile == comparison.MODEL_TYPE_PAIRED_CALENDAR_HISTORY
    )
    auxiliary_prediction = (
        auxiliary.analysis_dir(runs_root) / "test_predictions.parquet"
    )
    auxiliary_prediction.parent.mkdir(parents=True)
    auxiliary_prediction.write_bytes(b"separately audited")

    result = comparison.audit_model_matrix(
        runs_root,
        model_data_batch=_batch_metadata(),
        information_set="known_futures",
    )

    assert auxiliary.run_id not in set(result.rows["run_id"])
    assert result.unexpected_prediction_paths == ()


def test_matrix_audit_rejects_mixed_export_snapshots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_audit_run(
        spec: comparison.ModelRunSpec, **_kwargs: object
    ) -> dict[str, object]:
        signature = spec.model_profile[0] * 64
        if (
            spec.model_profile == comparison.MODEL_PROFILE_SMARD
            and spec.target_column == comparison.START_TARGET_COLUMNS[-1]
        ):
            signature = "f" * 64
        return {
            "run_id": spec.run_id,
            "model_family": spec.model_family,
            "model_profile": spec.model_profile,
            "status": "complete",
            "input_signature_digest": signature,
        }

    monkeypatch.setattr(comparison, "_audit_run", fake_audit_run)

    result = comparison.audit_model_matrix(
        tmp_path / "runs",
        model_data_batch=_batch_metadata(),
    )

    assert result.complete_count == 150
    assert result.inconsistent_signature_profiles == (comparison.MODEL_PROFILE_SMARD,)
    assert not result.is_complete


def test_validated_model_data_batch_is_recorded_in_audit_and_reports(
    tmp_path: Path,
) -> None:
    metadata = comparison.ModelDataBatchMetadata(
        batch_id="batch-1",
        manifest_sha256="f" * 64,
    )
    row = {
        "run_id": "run-1",
        "run_generation_id": RUN_GENERATION_ID_A,
        "model_family": comparison.MODEL_FAMILY_LIGHTGBM,
        "model_profile": comparison.MODEL_PROFILE_BASELINE,
        "split_strategy": "time",
        "target_group": "start",
        "target_window": "0_1h",
        "target_column": comparison.START_TARGET_COLUMNS[0],
        "status": "complete",
        "n_samples": 16,
        "negative_samples": 8,
        "positive_samples": 8,
        "resource_count": 8,
        "cluster_count": 8,
        "input_signature_digest": "a" * 64,
        "raw_roc_auc": 0.75,
        "raw_average_precision": 0.5,
        "positive_share": 0.5,
        "matthews_corrcoef": 0.25,
        "primary_ranking_probability_source": "raw_probability",
        "prediction_path": "predictions.parquet",
        "metrics_path": "metrics.json",
        "metrics_csv_path": "metrics.csv",
        "model_path": "model.joblib",
    }
    result = comparison._attach_model_data_batch_to_matrix_audit(
        comparison.MatrixAuditResult(
            rows=pd.DataFrame([row]),
            unexpected_prediction_paths=(),
        ),
        metadata,
    )

    metrics = comparison._matrix_metrics(result.rows)
    summary = comparison._matrix_summary(metrics)
    paired = comparison._attach_model_data_batch_to_paired_evaluation(
        comparison.PairedEvaluationResult(
            audit_rows=pd.DataFrame([{"status": "complete"}]),
            interval_rows=pd.DataFrame([{"metric": "raw_roc_auc"}]),
        ),
        metadata,
    )
    metrics_path = tmp_path / "model_matrix_metrics.csv"
    summary_path = tmp_path / "model_matrix_summary.csv"
    paired_audit_path = tmp_path / "paired_comparison_audit.csv"
    intervals_path = tmp_path / "paired_metric_intervals.csv"
    for frame, path in (
        (metrics, metrics_path),
        (summary, summary_path),
        (paired.audit_rows, paired_audit_path),
        (paired.interval_rows, intervals_path),
    ):
        comparison._atomic_write_csv(frame, path)
    audit_csv = tmp_path / "model_matrix_audit.csv"
    audit_json = tmp_path / "model_matrix_audit.json"
    comparison._atomic_write_csv(result.rows, audit_csv)
    comparison._write_matrix_audit_status(
        result,
        json_path=audit_json,
        information_set="known_at_t",
        validation_mode="strict",
        csv_paths=(
            audit_csv,
            metrics_path,
            summary_path,
            paired_audit_path,
            intervals_path,
        ),
    )
    audit_payload = json.loads(audit_json.read_text(encoding="utf-8"))
    audit_rows = pd.read_csv(audit_csv)

    assert metadata.as_dict() == {
        "batch_id": "batch-1",
        "manifest_sha256": "f" * 64,
    }
    assert audit_payload["contract_version"] == (
        comparison.MODEL_COMPARISON_CONTRACT_VERSION
    )
    assert audit_payload["information_set"] == "known_at_t"
    assert audit_payload["audit_csv_sha256"] == input_file_signature(audit_csv)
    assert audit_payload["csv_sha256"] == {
        path.name: input_file_signature(path)
        for path in (
            audit_csv,
            metrics_path,
            summary_path,
            paired_audit_path,
            intervals_path,
        )
    }
    assert audit_payload["model_data_batch_id"] == "batch-1"
    assert audit_payload["model_data_manifest_sha256"] == "f" * 64
    assert audit_rows["run_generation_id"].tolist() == [RUN_GENERATION_ID_A]
    assert metrics["run_generation_id"].tolist() == [RUN_GENERATION_ID_A]
    assert json.loads(summary.loc[0, "run_generation_id"]) == [RUN_GENERATION_ID_A]
    for frame in (
        audit_rows,
        metrics,
        summary,
        paired.audit_rows,
        paired.interval_rows,
    ):
        assert frame["model_data_batch_id"].unique().tolist() == ["batch-1"]
        assert frame["model_data_manifest_sha256"].unique().tolist() == ["f" * 64]


def test_official_model_data_profiles_expose_validated_manifest_sha256(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data_dir = tmp_path / "data_io"
    data_dir.mkdir()
    manifest_bytes = b'{"batch_id":"batch-1"}'
    (data_dir / "manifest.json").write_bytes(manifest_bytes)
    batch_validations: list[Path] = []
    profile_validations: list[str] = []
    identity_calls: list[Path] = []

    def fake_profile_path(_information_set: str, model_profile: str) -> Path:
        filename = (
            "baseline.parquet"
            if model_profile == comparison.MODEL_PROFILE_BASELINE
            else "smard.parquet"
        )
        return data_dir / filename

    def fake_batch_validation(manifest_path: Path) -> dict[str, object]:
        batch_validations.append(manifest_path)
        return {"batch_id": "batch-1"}

    def fake_profile_validation(
        input_path: Path,
        *,
        information_set: str,
        model_type: str,
    ) -> Path:
        assert information_set == "known_at_t"
        profile_validations.append(model_type)
        return input_path

    def fake_file_identity(input_path: Path) -> tuple[str, int, str]:
        resolved = input_path.resolve()
        identity_calls.append(resolved)
        if resolved.name == "baseline.parquet":
            return "a" * 64, 100, "c" * 40
        return "b" * 64, 200, "d" * 40

    monkeypatch.setattr(
        comparison,
        "parquet_path_for_model_profile",
        fake_profile_path,
    )
    monkeypatch.setattr(
        comparison,
        "validate_model_data_batch",
        fake_batch_validation,
    )
    monkeypatch.setattr(
        comparison,
        "validate_parquet_input_for_profile",
        fake_profile_validation,
    )
    monkeypatch.setattr(
        comparison,
        "_stable_model_data_file_identity",
        fake_file_identity,
    )

    metadata = comparison._validate_official_model_data_profiles("known_at_t")

    assert metadata.as_dict() == {
        "batch_id": "batch-1",
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
    }
    assert batch_validations == [(data_dir / "manifest.json").resolve()]
    assert profile_validations == list(comparison.MODEL_PROFILES)
    assert identity_calls == [
        (data_dir / "baseline.parquet").resolve(),
        (data_dir / "smard.parquet").resolve(),
    ]
    assert metadata.input_for_profile(
        comparison.MODEL_TYPE_CALENDAR_HISTORY
    ) == metadata.input_for_profile(comparison.MODEL_PROFILE_BASELINE)
    assert metadata.input_for_profile(
        comparison.MODEL_TYPE_PAIRED_CALENDAR_HISTORY
    ) == metadata.input_for_profile(comparison.MODEL_PROFILE_PAIRED_BASELINE)
    assert metadata.input_for_profile(
        comparison.MODEL_PROFILE_PAIRED_BASELINE
    ) == metadata.input_for_profile(comparison.MODEL_PROFILE_SMARD)
    assert metadata.manifest_snapshots == (
        comparison.ModelDataManifestSnapshot(
            path=(data_dir / "manifest.json").resolve(),
            sha256=hashlib.sha256(manifest_bytes).hexdigest(),
        ),
    )


def test_official_model_data_profiles_reject_manifest_mutation_during_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data_dir = tmp_path / "data_io"
    data_dir.mkdir()
    manifest_path = data_dir / "manifest.json"
    manifest_path.write_bytes(b'{"batch_id":"batch-1"}')

    monkeypatch.setattr(
        comparison,
        "parquet_path_for_model_profile",
        lambda _information_set, model_profile: (
            data_dir
            / (
                "baseline.parquet"
                if model_profile == comparison.MODEL_PROFILE_BASELINE
                else "smard.parquet"
            )
        ),
    )
    monkeypatch.setattr(
        comparison,
        "validate_model_data_batch",
        lambda _path: {"batch_id": "batch-1"},
    )

    def mutate_manifest(
        input_path: Path,
        *,
        information_set: str,
        model_type: str,
    ) -> Path:
        assert information_set == "known_at_t"
        assert model_type == comparison.MODEL_PROFILE_BASELINE
        manifest_path.write_bytes(b'{"batch_id":"batch-2"}')
        return input_path

    monkeypatch.setattr(
        comparison,
        "validate_parquet_input_for_profile",
        mutate_manifest,
    )

    with pytest.raises(comparison.ModelMatrixAuditError, match="manifest changed"):
        comparison._validate_official_model_data_profiles("known_at_t")


def test_model_data_stability_check_rehashes_each_physical_input_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest_path = (tmp_path / "manifest.json").resolve()
    baseline_path = (tmp_path / "known_at_t.parquet").resolve()
    smard_path = (tmp_path / "known_at_t_smard.parquet").resolve()
    signatures = {
        manifest_path: "f" * 64,
        baseline_path: "a" * 64,
        smard_path: "b" * 64,
    }
    metadata = comparison.ModelDataBatchMetadata(
        batch_id="batch-1",
        manifest_sha256="f" * 64,
        manifest_snapshots=(
            comparison.ModelDataManifestSnapshot(
                path=manifest_path,
                sha256=signatures[manifest_path],
            ),
        ),
        profile_inputs={
            comparison.MODEL_PROFILE_BASELINE: comparison.ModelDataProfileInput(
                path=baseline_path,
                sha256=signatures[baseline_path],
            ),
            comparison.MODEL_PROFILE_PAIRED_BASELINE: (
                comparison.ModelDataProfileInput(
                    path=smard_path,
                    sha256=signatures[smard_path],
                )
            ),
            comparison.MODEL_PROFILE_SMARD: comparison.ModelDataProfileInput(
                path=smard_path,
                sha256=signatures[smard_path],
            ),
        },
    )
    signature_calls: list[Path] = []

    def fake_input_signature(path: Path) -> str:
        resolved = path.resolve()
        signature_calls.append(resolved)
        return signatures[resolved]

    monkeypatch.setattr(comparison, "input_file_signature", fake_input_signature)

    comparison._assert_model_data_batch_unchanged(metadata)

    assert signature_calls == [manifest_path, baseline_path, smard_path]

    with pytest.raises(comparison.ModelMatrixAuditError, match="provenance"):
        comparison._assert_model_data_batch_unchanged(
            replace(metadata, manifest_sha256="d" * 64)
        )

    signatures[manifest_path] = "e" * 64
    with pytest.raises(comparison.ModelMatrixAuditError, match="manifest changed"):
        comparison._assert_model_data_batch_unchanged(metadata)
    signatures[manifest_path] = "f" * 64

    signatures[smard_path] = "c" * 64
    with pytest.raises(comparison.ModelMatrixAuditError, match="changed"):
        comparison._assert_model_data_batch_unchanged(metadata)


def test_smoke_limited_bundle_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _baseline_spec()
    analysis_dir = tmp_path / "default" / "analysis"
    model_dir = analysis_dir.parent / "model"
    model_dir.mkdir(parents=True)
    model_path = model_dir / "lightgbm_model.joblib"
    joblib.dump(
        {
            "data_contract": {
                "source_limit": 500_000,
                "train_limit": None,
                "training_sampling_strategy": None,
                "split_plan": {
                    "split_strategy": spec.split_strategy,
                    "source_row_limit": 500_000,
                },
                "input_signature": "a" * 64,
            }
        },
        model_path,
    )
    monkeypatch.setattr(comparison, "validate_model_bundle", lambda *_a, **_k: None)

    with pytest.raises(ValueError, match="not a full primary run"):
        comparison._audit_model_bundle(
            spec,
            analysis_dir=analysis_dir,
            information_set="known_at_t",
            prediction_input_signature="a" * 64,
            prediction_threshold=0.5,
            model_data_input=comparison.ModelDataProfileInput(
                path=tmp_path / "relocated" / "known_at_t.parquet",
                sha256="a" * 64,
            ),
        )


def test_published_lightgbm_bundle_passes_audit_and_reports_runtime_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = _baseline_spec()
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame({"value": [1, 2]}).to_parquet(input_parquet, index=False)
    input_signature = input_file_signature(input_parquet)
    analysis_dir = tmp_path / "default" / "analysis"
    analysis_dir.mkdir(parents=True)
    model_path = analysis_dir.parent / "model" / "lightgbm_model.joblib"
    bundle = {
        "bundle_contract": build_bundle_contract(model_family="analytics_lightgbm"),
        "data_contract": {
            "version": MODEL_DATA_CONTRACT_VERSION,
            "input_signature": input_signature,
            "target_column": spec.target_column,
            "split_plan": _current_time_split_plan_contract(),
            "source_limit": None,
            "train_limit": None,
            "training_sampling_strategy": None,
            "preprocessor_signature": None,
        },
        "information_set": "known_at_t",
        "information_set_metadata": {"model_type": spec.model_profile},
        "split_strategy": spec.split_strategy,
        "probability_calibrator": {"method": "isotonic"},
    }
    bundle_contract = bundle["bundle_contract"]
    assert isinstance(bundle_contract, dict)
    serialized_runtime_versions = bundle_contract["runtime_versions"]
    booster_path = publish_lightgbm_bundle(
        booster=_FakeNativeBooster(),
        bundle=bundle,
        model_path=model_path,
    )
    for filename, payload in (
        (
            "probability_calibration.json",
            {"applied": True, "decision_threshold": 0.5},
        ),
        ("threshold_selection.json", {"decision_threshold": 0.5}),
    ):
        (analysis_dir / filename).write_text(
            json.dumps(payload),
            encoding="utf-8",
        )

    def unexpected_canonical_profile_path(*_args: object) -> Path:
        raise AssertionError("bundle audit must not resolve the canonical data path")

    monkeypatch.setattr(
        comparison,
        "parquet_path_for_model_profile",
        unexpected_canonical_profile_path,
    )
    monkeypatch.setattr(
        comparison,
        "runtime_versions",
        lambda: {"python": "different-audit-runtime"},
    )

    audit = comparison._audit_model_bundle(
        spec,
        analysis_dir=analysis_dir,
        information_set="known_at_t",
        prediction_input_signature=input_signature,
        prediction_threshold=0.5,
        model_data_input=comparison.ModelDataProfileInput(
            path=input_parquet.resolve(),
            sha256=input_signature,
        ),
    )

    assert audit.model_path == model_path
    assert audit.bundle["booster_model_file"] == str(booster_path.resolve())
    assert audit.runtime_compatible is False
    assert audit.serialized_runtime_versions == serialized_runtime_versions
    assert booster_path.is_file()
    assert not model_path.with_suffix(".txt").exists()

    with pytest.raises(ValueError, match="validated model-data input"):
        comparison._audit_model_bundle(
            spec,
            analysis_dir=analysis_dir,
            information_set="known_at_t",
            prediction_input_signature=input_signature,
            prediction_threshold=0.5,
            model_data_input=comparison.ModelDataProfileInput(
                path=input_parquet.resolve(),
                sha256="f" * 64,
            ),
        )


def test_historical_bundle_validator_accepts_current_and_retained_logistic_versions(
    tmp_path: Path,
) -> None:
    spec = _logistic_spec()
    bundle_contract = build_bundle_contract(
        model_family="analytics_logistic_regression"
    )
    assert bundle_contract["model_version"] == 11
    bundle = {
        "bundle_contract": bundle_contract,
        "data_contract": {
            "version": MODEL_DATA_CONTRACT_VERSION,
            "target_column": spec.target_column,
            "preprocessor_signature": {"type": "legacy", "digest": "legacy"},
        },
        "information_set": "known_at_t",
        "split_strategy": spec.split_strategy,
    }
    model_path = tmp_path / "logistic_regression_model.joblib"

    comparison._validate_historical_model_bundle_contract(
        bundle,
        spec=spec,
        expected_model_family="analytics_logistic_regression",
        information_set="known_at_t",
        model_path=model_path,
    )

    bundle["data_contract"]["version"] = comparison.RETAINED_MODEL_DATA_CONTRACT_VERSION
    comparison._validate_historical_model_bundle_contract(
        bundle,
        spec=spec,
        expected_model_family="analytics_logistic_regression",
        information_set="known_at_t",
        model_path=model_path,
    )
    bundle["data_contract"]["version"] = MODEL_DATA_CONTRACT_VERSION

    bundle_contract["model_version"] = 10
    comparison._validate_historical_model_bundle_contract(
        bundle,
        spec=spec,
        expected_model_family="analytics_logistic_regression",
        information_set="known_at_t",
        model_path=model_path,
    )

    bundle_contract["model_version"] = 9
    with pytest.raises(ValueError, match="unsupported model version"):
        comparison._validate_historical_model_bundle_contract(
            bundle,
            spec=spec,
            expected_model_family="analytics_logistic_regression",
            information_set="known_at_t",
            model_path=model_path,
        )


def test_retained_v4_signature_requires_original_digest_and_current_edge_identity(
    tmp_path: Path,
) -> None:
    model_path = tmp_path / "naive_current_state_model.joblib"
    input_signature = {
        "path": "D:/old-export/known_at_t.parquet",
        "size_bytes": 12_345,
        "mtime_ns": 1_735_689_600_000_000_000,
        "edge_blake2b": "c" * 40,
    }
    prediction_input_signature = contract_digest(input_signature)
    model_data_input = comparison.ModelDataProfileInput(
        path=(tmp_path / "relocated" / "known_at_t.parquet").resolve(),
        sha256="a" * 64,
        size_bytes=12_345,
        edge_blake2b="c" * 40,
    )

    comparison._validate_retained_v4_input_signature(
        input_signature,
        prediction_input_signature=prediction_input_signature,
        model_data_input=model_data_input,
        model_path=model_path,
    )

    with pytest.raises(ValueError, match="exact retained v4"):
        comparison._validate_retained_v4_input_signature(
            {**input_signature, "sha256": "a" * 64},
            prediction_input_signature=prediction_input_signature,
            model_data_input=model_data_input,
            model_path=model_path,
        )

    changed_mapping = {
        **input_signature,
        "mtime_ns": input_signature["mtime_ns"] + 1,
    }
    with pytest.raises(ValueError, match="original v4 input signatures"):
        comparison._validate_retained_v4_input_signature(
            changed_mapping,
            prediction_input_signature=prediction_input_signature,
            model_data_input=model_data_input,
            model_path=model_path,
        )

    with pytest.raises(ValueError, match="current model-data edge identity"):
        comparison._validate_retained_v4_input_signature(
            input_signature,
            prediction_input_signature=prediction_input_signature,
            model_data_input=replace(model_data_input, edge_blake2b="d" * 40),
            model_path=model_path,
        )


def test_retained_v4_lightgbm_booster_is_exactly_bound_and_normalized_in_memory(
    tmp_path: Path,
) -> None:
    spec, model_path, bundle, model_data_input = _retained_lightgbm_bundle_fixture(
        tmp_path
    )
    serialized_bytes = model_path.read_bytes()

    normalized = comparison._normalize_retained_v4_bundle_for_validation(
        bundle,
        model_path=model_path,
        expected_model_family="analytics_lightgbm",
        model_data_input=model_data_input,
    )
    comparison.validate_model_bundle(
        normalized,
        artifact_path=model_path,
        expected_model_family="analytics_lightgbm",
        expected_target_column=spec.target_column,
        expected_split_strategy=spec.split_strategy,
        expected_information_set="known_at_t",
        expected_model_profile=spec.model_profile,
        require_full_run=True,
        expected_training_sampling_strategy=None,
        validate_input_signature=False,
    )

    normalized_data_contract = normalized["data_contract"]
    normalized_booster_contract = normalized["native_booster_contract"]
    assert isinstance(normalized_data_contract, dict)
    assert isinstance(normalized_booster_contract, dict)
    assert normalized_data_contract["version"] == MODEL_DATA_CONTRACT_VERSION
    assert normalized_data_contract["input_signature"] == model_data_input.sha256
    assert normalized_booster_contract["version"] == (
        comparison.LIGHTGBM_BOOSTER_CONTRACT_VERSION
    )
    assert re.fullmatch(
        r"[0-9a-f]{64}",
        str(normalized_booster_contract["signature"]),
    )
    assert model_path.read_bytes() == serialized_bytes


@pytest.mark.parametrize(
    "mutation",
    (
        "extra_data_key",
        "extra_booster_key",
        "uppercase_generation",
        "wrong_basename",
        "wrong_edge",
    ),
)
def test_retained_v4_lightgbm_rejects_malformed_booster_or_data_contract(
    mutation: str,
    tmp_path: Path,
) -> None:
    _spec, model_path, original_bundle, model_data_input = (
        _retained_lightgbm_bundle_fixture(tmp_path)
    )
    bundle = deepcopy(original_bundle)
    data_contract = bundle["data_contract"]
    booster_contract = bundle["native_booster_contract"]
    assert isinstance(data_contract, dict)
    assert isinstance(booster_contract, dict)
    if mutation == "extra_data_key":
        data_contract["unexpected"] = None
    elif mutation == "extra_booster_key":
        booster_contract["unexpected"] = None
    elif mutation == "uppercase_generation":
        booster_contract["generation"] = str(booster_contract["generation"]).upper()
    elif mutation == "wrong_basename":
        bundle["booster_model_file"] = "D:/retained/wrong.txt"
    else:
        signature = booster_contract["signature"]
        assert isinstance(signature, dict)
        signature["edge_blake2b"] = "e" * 40

    with pytest.raises(ValueError, match="retained|booster|generation"):
        comparison._normalize_retained_v4_bundle_for_validation(
            bundle,
            model_path=model_path,
            expected_model_family="analytics_lightgbm",
            model_data_input=model_data_input,
        )


def test_model_bundle_signature_validation_uses_validated_profile_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = _paired_baseline_spec()
    analysis_dir = tmp_path / "default" / "analysis"
    model_dir = analysis_dir.parent / "model"
    model_dir.mkdir(parents=True)
    model_path = model_dir / "lightgbm_model.joblib"
    model_path.write_bytes(b"placeholder")
    bundle = {"data_contract": {"input_signature": "a" * 64}}
    captured: dict[str, object] = {}

    class SignatureValidationReached(RuntimeError):
        pass

    def capture_validation(*_args: object, **kwargs: object) -> None:
        captured.update(kwargs)
        raise SignatureValidationReached

    monkeypatch.setattr(comparison.joblib, "load", lambda _path: bundle)
    monkeypatch.setattr(comparison, "validate_model_bundle", capture_validation)

    def unexpected_canonical_profile_path(*_args: object) -> Path:
        raise AssertionError("validated relocated input must bypass canonical lookup")

    monkeypatch.setattr(
        comparison,
        "parquet_path_for_model_profile",
        unexpected_canonical_profile_path,
    )
    relocated_input = tmp_path / "relocated" / "known_at_t_smard.parquet"

    with pytest.raises(SignatureValidationReached):
        comparison._audit_model_bundle(
            spec,
            analysis_dir=analysis_dir,
            information_set="known_at_t",
            prediction_input_signature="a" * 64,
            prediction_threshold=0.5,
            model_data_input=comparison.ModelDataProfileInput(
                path=relocated_input,
                sha256="a" * 64,
            ),
        )

    assert "expected_input_parquet" not in captured
    assert (
        captured["expected_model_profile"] == comparison.MODEL_PROFILE_PAIRED_BASELINE
    )
    assert captured["require_full_run"] is True
    assert captured["validate_input_signature"] is False


@pytest.mark.parametrize(
    ("model_family", "expected_roles"),
    (
        (
            comparison.MODEL_FAMILY_LIGHTGBM,
            {
                "native_booster",
                "classification_report_json",
                "probability_calibration_json",
                "threshold_selection_json",
                "fixed_threshold_metrics_json",
                "fixed_threshold_metrics_csv",
                "fixed_threshold_classification_report_json",
                "fixed_threshold_probability_calibration_json",
                "fixed_threshold_control_json",
            },
        ),
        (
            comparison.MODEL_FAMILY_LOGISTIC,
            {
                "classification_report_json",
                "probability_calibration_json",
                "threshold_selection_json",
                "coefficients_csv",
                "early_stopping_json",
                "early_stopping_csv",
                "fixed_threshold_metrics_json",
                "fixed_threshold_metrics_csv",
                "fixed_threshold_classification_report_json",
                "fixed_threshold_probability_calibration_json",
                "fixed_threshold_control_json",
            },
        ),
        (comparison.MODEL_FAMILY_PERSISTENCE, set()),
    ),
)
def test_run_generation_additional_roles_are_exact_for_each_family(
    model_family: str,
    expected_roles: set[str],
    tmp_path: Path,
) -> None:
    spec = next(
        item
        for item in comparison.expected_model_runs()
        if item.model_family == model_family
    )
    booster_path = tmp_path / "model" / "lightgbm_model.generation.txt"
    bundle = (
        {"booster_model_file": str(booster_path)}
        if model_family == comparison.MODEL_FAMILY_LIGHTGBM
        else {}
    )

    artifacts = comparison._run_generation_additional_artifacts(
        spec,
        analysis_dir=tmp_path / "analysis",
        model_path=tmp_path / "model" / "model.joblib",
        bundle=bundle,
    )

    assert set(artifacts) == expected_roles
    if model_family == comparison.MODEL_FAMILY_LIGHTGBM:
        assert artifacts["native_booster"] == booster_path


def test_run_generation_resolves_relocated_native_booster_next_to_bundle(
    tmp_path: Path,
) -> None:
    spec = next(
        item
        for item in comparison.expected_model_runs()
        if item.model_family == comparison.MODEL_FAMILY_LIGHTGBM
    )
    model_path = tmp_path / "relocated" / "lightgbm_model.joblib"
    generation = "0123456789abcdef"

    artifacts = comparison._run_generation_additional_artifacts(
        spec,
        analysis_dir=tmp_path / "analysis",
        model_path=model_path,
        bundle={
            "booster_model_file": (
                f"/original/linux/root/lightgbm_model.{generation}.txt"
            ),
            "native_booster_contract": {"generation": generation},
        },
    )

    assert artifacts["native_booster"] == model_path.resolve().with_name(
        f"lightgbm_model.{generation}.txt"
    )


@pytest.mark.parametrize(
    ("run_variant", "expected_training_sampling_strategy"),
    (
        (comparison.OPTUNA_RUN_VARIANT, None),
        (
            comparison.DOWNSAMPLED_OPTUNA_RUN_VARIANT,
            comparison.CASE_CONTROL_SAMPLING_STRATEGY,
        ),
    ),
)
def test_optuna_run_generation_requires_selection_artifacts(
    tmp_path: Path,
    run_variant: str,
    expected_training_sampling_strategy: str | None,
) -> None:
    spec = replace(
        _baseline_spec(),
        run_variant=run_variant,
    )
    booster_path = tmp_path / "model" / "lightgbm_model.generation.txt"

    artifacts = comparison._run_generation_additional_artifacts(
        spec,
        analysis_dir=tmp_path / "analysis",
        model_path=tmp_path / "model" / "model.joblib",
        bundle={"booster_model_file": str(booster_path)},
    )

    assert {
        "optuna_best_params_json",
        "optuna_trials_csv",
        "optuna_confirmation_csv",
    }.issubset(artifacts)
    assert (
        comparison._expected_training_sampling_strategy(spec)
        == expected_training_sampling_strategy
    )


def test_run_audit_accepts_real_unchanged_persistence_generation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, runs_root, model_data_batch, marker_path, _artifacts = (
        _write_auditable_persistence_generation(tmp_path, monkeypatch)
    )
    marker_bytes = marker_path.read_bytes()

    row = comparison._audit_run(
        spec,
        runs_root=runs_root,
        information_set="known_at_t",
        model_data_batch=model_data_batch,
    )

    assert row["status"] == "complete"
    assert row["run_generation_id"] == RUN_GENERATION_ID_A
    assert marker_path.read_bytes() == marker_bytes


def test_historical_option_keeps_current_v5_on_full_bundle_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, runs_root, model_data_batch, _marker_path, _artifacts = (
        _write_auditable_persistence_generation(tmp_path, monkeypatch)
    )
    original_validate = comparison.validate_model_bundle
    validated_versions: list[object] = []

    def capture_validation(
        bundle: dict[str, object],
        **kwargs: object,
    ) -> None:
        data_contract = bundle.get("data_contract")
        assert isinstance(data_contract, dict)
        validated_versions.append(data_contract.get("version"))
        original_validate(bundle, **kwargs)

    monkeypatch.setattr(comparison, "validate_model_bundle", capture_validation)

    row = comparison._audit_run(
        spec,
        runs_root=runs_root,
        information_set="known_at_t",
        model_data_batch=model_data_batch,
        allow_historical_runtime_versions=True,
    )

    assert row["status"] == "complete"
    assert validated_versions == [MODEL_DATA_CONTRACT_VERSION]


def test_run_audit_accepts_only_opted_in_manifest_bound_v1_v4_generation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, runs_root, model_data_batch, marker_path, _artifacts = (
        _write_auditable_persistence_generation(
            tmp_path,
            monkeypatch,
            retained_v4=True,
        )
    )
    marker_bytes = marker_path.read_bytes()

    with pytest.raises(ValueError, match="explicit run-manifest binding"):
        comparison._audit_run(
            spec,
            runs_root=runs_root,
            information_set="known_at_t",
            model_data_batch=model_data_batch,
        )

    row = comparison._audit_run(
        spec,
        runs_root=runs_root,
        information_set="known_at_t",
        model_data_batch=model_data_batch,
        allow_historical_runtime_versions=True,
    )

    current_input = model_data_batch.input_for_profile(spec.model_profile)
    assert row["status"] == "complete"
    assert row["input_signature_digest"] == current_input.sha256
    assert len(str(row["input_signature_digest"])) == 64
    assert marker_path.read_bytes() == marker_bytes


@pytest.mark.parametrize(
    ("corruption", "error_type", "error_pattern"),
    (
        (
            "missing",
            comparison.ModelMatrixAuditError,
            "commit marker is missing or invalid",
        ),
        ("manipulated", RunGenerationContractError, r"context\.profile mismatch"),
        ("mixed", RunGenerationContractError, "modified.*mixed"),
    ),
)
def test_run_audit_rejects_missing_manipulated_or_mixed_generation(
    corruption: str,
    error_type: type[Exception],
    error_pattern: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, runs_root, model_data_batch, marker_path, artifacts = (
        _write_auditable_persistence_generation(tmp_path, monkeypatch)
    )
    if corruption == "missing":
        marker_path.unlink()
    elif corruption == "manipulated":
        marker = json.loads(marker_path.read_text(encoding="utf-8"))
        marker["context"]["profile"] = comparison.MODEL_PROFILE_SMARD
        marker_path.write_text(json.dumps(marker), encoding="utf-8")
    else:
        metrics = json.loads(artifacts["metrics_json"].read_text(encoding="utf-8"))
        artifacts["metrics_json"].write_text(
            json.dumps(metrics, indent=2),
            encoding="utf-8",
        )

    with pytest.raises(error_type, match=error_pattern):
        comparison._audit_run(
            spec,
            runs_root=runs_root,
            information_set="known_at_t",
            model_data_batch=model_data_batch,
        )


def test_run_audit_rejects_new_run_id_published_during_audit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec, runs_root, model_data_batch, marker_path, artifacts = (
        _write_auditable_persistence_generation(tmp_path, monkeypatch)
    )
    original_marker_bytes = marker_path.read_bytes()
    original_validate = comparison.validate_run_generation

    def publish_new_generation_then_validate(
        *args: object,
        **kwargs: object,
    ) -> dict[str, object]:
        publish_run_generation(
            marker_path.parent,
            run_id=RUN_GENERATION_ID_B,
            context=comparison._run_generation_context(
                spec,
                information_set="known_at_t",
                model_data_batch=model_data_batch,
            ),
            model_bundle=artifacts["model_bundle"],
            test_predictions=artifacts["test_predictions"],
            metrics_json=artifacts["metrics_json"],
            metrics_csv=artifacts["metrics_csv"],
        )
        return original_validate(*args, **kwargs)

    monkeypatch.setattr(
        comparison,
        "validate_run_generation",
        publish_new_generation_then_validate,
    )

    with pytest.raises(comparison.ModelMatrixAuditError, match="changed during audit"):
        comparison._audit_run(
            spec,
            runs_root=runs_root,
            information_set="known_at_t",
            model_data_batch=model_data_batch,
        )

    assert marker_path.read_bytes() != original_marker_bytes
    assert json.loads(marker_path.read_text(encoding="utf-8"))["run_id"] == (
        RUN_GENERATION_ID_B
    )


def _weighted_metric(
    target: np.ndarray,
    score: np.ndarray,
    weights: np.ndarray,
    metric: str,
) -> float:
    if metric == "raw_roc_auc":
        return float(roc_auc_score(target, score, sample_weight=weights))
    return float(average_precision_score(target, score, sample_weight=weights))


def test_ranking_metric_influence_matches_weighted_contamination_with_ties() -> None:
    target = np.array([0, 1, 0, 1, 0, 1, 0, 1], dtype=np.int8)
    score = np.array([0.1, 0.8, 0.8, 0.4, 0.2, 0.9, 0.4, 0.3])
    result = comparison.ranking_metric_influence(target, score)
    epsilon = 1e-7
    base_weights = np.full(len(target), (1.0 - epsilon) / len(target))

    assert result.raw_roc_auc_influence.sum() == pytest.approx(0.0, abs=1e-12)
    assert result.raw_average_precision_influence.sum() == pytest.approx(0.0, abs=1e-12)
    for metric in comparison.PRIMARY_METRICS:
        base_metric = float(getattr(result, metric))
        influence = getattr(result, f"{metric}_influence")
        for index in range(len(target)):
            weights = base_weights.copy()
            weights[index] += epsilon
            numerical = (
                _weighted_metric(target, score, weights, metric) - base_metric
            ) / epsilon
            assert numerical == pytest.approx(influence[index], abs=2e-5)


def test_binary_mcc_influence_matches_weighted_contamination() -> None:
    target = np.array([0, 0, 0, 1, 1, 1, 1, 0], dtype=np.int8)
    selected_prediction = np.array([0, 0, 1, 1, 1, 0, 1, 0], dtype=np.int8)
    result = comparison.binary_mcc_influence(target, selected_prediction)
    epsilon = 1e-7
    base_weights = np.full(len(target), (1.0 - epsilon) / len(target))

    assert result.matthews_corrcoef == pytest.approx(
        matthews_corrcoef(target, selected_prediction)
    )
    assert result.matthews_corrcoef_influence.sum() == pytest.approx(0.0, abs=1e-12)
    for index in range(len(target)):
        weights = base_weights.copy()
        weights[index] += epsilon
        numerical = (
            matthews_corrcoef(target, selected_prediction, sample_weight=weights)
            - result.matthews_corrcoef
        ) / epsilon
        assert numerical == pytest.approx(
            result.matthews_corrcoef_influence[index], abs=2e-5
        )


def test_binary_mcc_influence_rejects_nonregular_constant_decisions() -> None:
    target = np.array([0, 1, 0, 1], dtype=np.int8)

    with pytest.raises(ValueError, match="confusion-matrix margin is zero"):
        comparison.binary_mcc_influence(target, np.zeros(len(target), dtype=np.int8))


def test_paired_evaluation_completeness_requires_every_metric_cell() -> None:
    comparisons = comparison.expected_paired_comparisons()
    audit_rows = pd.DataFrame(
        [
            {"comparison_id": spec.comparison_id, "status": "complete"}
            for spec in comparisons
        ]
    )
    interval_rows = pd.DataFrame(
        [
            {"comparison_id": spec.comparison_id, "metric": metric}
            for spec in comparisons
            for metric in comparison.PAIRED_INFERENCE_METRICS
        ]
    )

    complete = comparison.PairedEvaluationResult(audit_rows, interval_rows)
    assert complete.is_complete
    assert len(interval_rows) == 486
    assert not comparison.PairedEvaluationResult(
        audit_rows, interval_rows.iloc[:-1]
    ).is_complete


def test_comparison_mcc_uses_persisted_selected_predictions_and_thresholds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = np.tile([0, 1, 0, 1], 8).astype(np.int8)
    candidate_prediction = np.tile([0, 1, 1, 1], 8).astype(np.int8)
    reference_prediction = np.tile([0, 0, 0, 1], 8).astype(np.int8)
    pair = comparison.AlignedPredictionPair(
        target=target,
        candidate_raw_probability=np.tile([0.1, 0.9, 0.2, 0.8], 8),
        reference_raw_probability=np.tile([0.2, 0.8, 0.7, 0.3], 8),
        candidate_selected_prediction=candidate_prediction,
        reference_selected_prediction=reference_prediction,
        candidate_decision_threshold=0.31,
        reference_decision_threshold=0.73,
        cluster_ids=np.repeat([f"plant_{index}" for index in range(8)], 4),
    )
    monkeypatch.setattr(comparison, "_aligned_pair", lambda *_args, **_kwargs: pair)

    _audit, interval_rows = comparison._evaluate_comparison(
        comparison.expected_paired_comparisons()[0],
        runs_root=tmp_path,
        information_set="known_at_t",
        confidence_level=0.95,
        multiplier_draws=999,
        random_seed=7,
    )
    mcc = next(row for row in interval_rows if row["metric"] == "matthews_corrcoef")

    assert mcc["candidate_value"] == pytest.approx(
        matthews_corrcoef(target, candidate_prediction)
    )
    assert mcc["reference_value"] == pytest.approx(
        matthews_corrcoef(target, reference_prediction)
    )
    assert mcc["candidate_decision_threshold"] == pytest.approx(0.31)
    assert mcc["reference_decision_threshold"] == pytest.approx(0.73)
    assert mcc["metric_input"] == "selected_prediction"
    assert mcc["decision_rule_scope"] == "persisted_fixed_per_run_no_reselection"


def test_paired_cluster_interval_is_deterministic_and_cluster_aware() -> None:
    target = np.tile([0, 1, 0, 1], 8).astype(np.int8)
    candidate_score = np.tile([0.1, 0.9, 0.2, 0.8], 8)
    reference_score = np.tile([0.4, 0.6, 0.6, 0.4], 8)
    clusters = np.repeat([f"plant_{index}" for index in range(8)], 4)
    candidate = comparison.ranking_metric_influence(target, candidate_score)
    reference = comparison.ranking_metric_influence(target, reference_score)

    first = comparison.paired_cluster_influence_interval(
        candidate_metric=candidate.raw_roc_auc,
        reference_metric=reference.raw_roc_auc,
        candidate_influence=candidate.raw_roc_auc_influence,
        reference_influence=reference.raw_roc_auc_influence,
        cluster_ids=clusters,
        confidence_level=0.95,
        multiplier_draws=999,
        random_seed=17,
    )
    second = comparison.paired_cluster_influence_interval(
        candidate_metric=candidate.raw_roc_auc,
        reference_metric=reference.raw_roc_auc,
        candidate_influence=candidate.raw_roc_auc_influence,
        reference_influence=reference.raw_roc_auc_influence,
        cluster_ids=clusters,
        confidence_level=0.95,
        multiplier_draws=999,
        random_seed=17,
    )

    assert first == second
    assert first["difference"] > 0
    assert first["cluster_count"] == 8
    assert first["few_clusters"] is True
    assert first["cluster_unit"] == "resource_group_id"


def test_matrix_run_revalidates_profiles_and_rejects_batch_mismatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    baseline_path = tmp_path / "baseline_batch" / "baseline.parquet"
    smard_path = tmp_path / "smard_batch" / "smard.parquet"
    for path, batch_id in (
        (baseline_path, "batch-a"),
        (smard_path, "batch-b"),
    ):
        path.parent.mkdir(parents=True)
        (path.parent / "manifest.json").write_text(
            json.dumps({"batch_id": batch_id}),
            encoding="utf-8",
        )
    validated_profiles: list[tuple[str, str]] = []
    validated_batches: list[Path] = []

    def fake_profile_path(_information_set: str, model_profile: str) -> Path:
        if model_profile == comparison.MODEL_PROFILE_BASELINE:
            return baseline_path
        return smard_path

    def fake_profile_validation(
        input_path: Path,
        *,
        information_set: str,
        model_type: str,
    ) -> Path:
        validated_profiles.append((information_set, model_type))
        return input_path

    def fake_batch_validator(manifest_path: Path) -> dict[str, object]:
        validated_batches.append(manifest_path)
        batch_id = (
            "batch-a" if manifest_path.parent == baseline_path.parent else "batch-b"
        )
        return {"batch_id": batch_id}

    def unexpected_matrix_audit(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("model artifacts must not be audited after batch mismatch")

    monkeypatch.setattr(
        comparison,
        "parquet_path_for_model_profile",
        fake_profile_path,
    )
    monkeypatch.setattr(
        comparison,
        "validate_parquet_input_for_profile",
        fake_profile_validation,
    )
    monkeypatch.setattr(
        comparison,
        "validate_model_data_batch",
        fake_batch_validator,
    )
    monkeypatch.setattr(comparison, "audit_model_matrix", unexpected_matrix_audit)
    output_dir = tmp_path / "analysis"

    with pytest.raises(
        comparison.ModelMatrixAuditError,
        match="share one export batch",
    ):
        comparison.run_model_matrix_evaluation(
            runs_root=tmp_path / "runs",
            output_dir=output_dir,
        )

    assert validated_profiles == [
        ("known_at_t", comparison.MODEL_PROFILE_BASELINE),
        ("known_at_t", comparison.MODEL_PROFILE_PAIRED_BASELINE),
        ("known_at_t", comparison.MODEL_PROFILE_SMARD),
    ]
    assert set(validated_batches) == {
        (baseline_path.parent / "manifest.json").resolve(),
        (smard_path.parent / "manifest.json").resolve(),
    }
    assert not (output_dir / "model_matrix_audit.json").exists()


@pytest.mark.parametrize(
    ("configuration", "error_pattern"),
    (
        ({"confidence_level": 1.0}, "confidence_level"),
        ({"multiplier_draws": 998}, "multiplier_draws"),
    ),
)
def test_paired_evaluation_rejects_invalid_inference_before_loading_artifacts(
    configuration: dict[str, float | int],
    error_pattern: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_loader(*_args: object, **_kwargs: object) -> pd.DataFrame:
        raise AssertionError("prediction loader must not be called")

    monkeypatch.setattr(comparison, "load_prediction_artifact", unexpected_loader)

    with pytest.raises(ValueError, match=error_pattern):
        comparison.evaluate_paired_comparisons(
            tmp_path / "runs",
            **configuration,
        )


@pytest.mark.parametrize(
    ("configuration", "error_pattern"),
    (
        ({"confidence_level": float("nan")}, "confidence_level"),
        ({"multiplier_draws": 999.5}, "multiplier_draws"),
    ),
)
def test_matrix_run_rejects_invalid_inference_before_audit_io(
    configuration: dict[str, float | int],
    error_pattern: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unexpected_audit(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("matrix audit must not be called")

    monkeypatch.setattr(comparison, "audit_model_matrix", unexpected_audit)
    output_dir = tmp_path / "analysis"

    with pytest.raises(ValueError, match=error_pattern):
        comparison.run_model_matrix_evaluation(
            runs_root=tmp_path / "runs",
            output_dir=output_dir,
            **configuration,
        )

    assert not output_dir.exists()


def test_model_comparison_figures_are_written(tmp_path: Path) -> None:
    metric_rows = []
    for split_strategy in comparison.SPLIT_STRATEGY_CHOICES:
        target_columns = (
            *comparison.START_TARGET_COLUMNS[:2],
            *comparison.ACTIVE_TARGET_COLUMNS[:2],
        )
        for index, target_column in enumerate(target_columns):
            group, window = comparison._target_metadata(target_column)
            for profile_index, model_profile in enumerate(
                (
                    comparison.MODEL_PROFILE_BASELINE,
                    comparison.MODEL_PROFILE_PAIRED_BASELINE,
                )
            ):
                metric_rows.append(
                    {
                        "model_family": comparison.MODEL_FAMILY_LIGHTGBM,
                        "model_profile": model_profile,
                        "split_strategy": split_strategy,
                        "target_group": group,
                        "target_window": window,
                        "raw_roc_auc": 0.6 + index / 20,
                        "raw_average_precision": 0.2 + index / 20,
                        "matthews_corrcoef": 0.1 + index / 20,
                        "positive_share": 0.02 + profile_index / 100,
                    }
                )
            if group == "active":
                metric_rows.append(
                    {
                        "model_family": comparison.MODEL_FAMILY_PERSISTENCE,
                        "model_profile": comparison.MODEL_PROFILE_BASELINE,
                        "split_strategy": split_strategy,
                        "target_group": group,
                        "target_window": window,
                        "raw_roc_auc": 0.8,
                        "raw_average_precision": 0.7,
                        "matthews_corrcoef": 0.65,
                        "positive_share": 0.02,
                    }
                )
    metrics = pd.DataFrame(metric_rows)
    intervals = pd.DataFrame(
        [
            {
                "comparison_id": "comparison",
                "comparison_kind": "smard_vs_paired_baseline",
                "candidate_model_family": comparison.MODEL_FAMILY_LIGHTGBM,
                "candidate_model_profile": comparison.MODEL_PROFILE_SMARD,
                "split_strategy": "time",
                "target_column": comparison.START_TARGET_COLUMNS[0],
                "metric": metric,
                "difference": 0.04,
                "ci_lower": 0.01,
                "ci_upper": 0.07,
            }
            for metric in comparison.PAIRED_INFERENCE_METRICS
        ]
    )

    raw_paths = comparison.save_raw_metric_matrix_figures(metrics, tmp_path)
    mcc_paths = comparison.save_mcc_figures(metrics, tmp_path)
    raw_ap_paths = comparison.save_raw_average_precision_figures(metrics, tmp_path)
    provisional_raw_ap_paths = comparison.save_raw_average_precision_figures(
        metrics.loc[metrics["model_family"] != comparison.MODEL_FAMILY_PERSISTENCE],
        tmp_path / "provisional",
        require_persistence=False,
    )
    paired_paths = comparison.save_paired_interval_figures(intervals, tmp_path)

    assert len(raw_paths) == 4
    assert len(mcc_paths) == 4
    assert len(raw_ap_paths) == 4
    assert len(provisional_raw_ap_paths) == 4
    assert len(paired_paths) == 2
    assert {path.name for path in mcc_paths.values()} == {
        "mcc_outage_start.png",
        "mcc_outage_start.pdf",
        "mcc_outage_active.png",
        "mcc_outage_active.pdf",
    }
    assert {path.name for path in raw_ap_paths.values()} == {
        "raw_average_precision_outage_start.png",
        "raw_average_precision_outage_start.pdf",
        "raw_average_precision_outage_active.png",
        "raw_average_precision_outage_active.pdf",
    }
    assert all(
        path.is_file() and path.stat().st_size > 0 for path in raw_paths.values()
    )
    assert all(
        path.is_file() and path.stat().st_size > 0 for path in mcc_paths.values()
    )
    assert all(
        path.is_file() and path.stat().st_size > 0 for path in raw_ap_paths.values()
    )
    assert all(
        path.is_file() and path.stat().st_size > 0
        for path in provisional_raw_ap_paths.values()
    )
    assert all(
        path.is_file() and path.stat().st_size > 0 for path in paired_paths.values()
    )


def test_provisional_mcc_figures_do_not_require_persistence(tmp_path: Path) -> None:
    metric_rows = []
    for split_strategy in comparison.SPLIT_STRATEGY_CHOICES:
        for index, target_column in enumerate(
            (
                *comparison.START_TARGET_COLUMNS[:2],
                *comparison.ACTIVE_TARGET_COLUMNS[:2],
            )
        ):
            group, window = comparison._target_metadata(target_column)
            metric_rows.append(
                {
                    "model_family": comparison.MODEL_FAMILY_LIGHTGBM,
                    "model_profile": comparison.MODEL_PROFILE_BASELINE,
                    "split_strategy": split_strategy,
                    "target_group": group,
                    "target_window": window,
                    "matthews_corrcoef": 0.1 + index / 20,
                }
            )

    paths = comparison.save_mcc_figures(
        pd.DataFrame(metric_rows),
        tmp_path,
        require_persistence=False,
    )

    assert len(paths) == 4
    assert all(path.is_file() and path.stat().st_size > 0 for path in paths.values())


def test_incomplete_matrix_can_write_explicit_provisional_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audit_row = {
        "status": "complete",
        "run_id": "lightgbm/baseline/time/target",
        "run_generation_id": RUN_GENERATION_ID_A,
        "model_data_batch_id": "batch-1",
        "model_data_manifest_sha256": "f" * 64,
        "model_family": comparison.MODEL_FAMILY_LIGHTGBM,
        "model_profile": comparison.MODEL_PROFILE_BASELINE,
        "split_strategy": "time",
        "target_group": "start",
        "target_window": "0_1h",
        "target_column": comparison.START_TARGET_COLUMNS[0],
        "n_samples": 16,
        "negative_samples": 8,
        "positive_samples": 8,
        "resource_count": 8,
        "cluster_count": 8,
        "input_signature_digest": "a" * 64,
        "raw_roc_auc": 0.75,
        "raw_average_precision": 0.5,
        "positive_share": 0.5,
        "matthews_corrcoef": 0.4,
        "primary_ranking_probability_source": "raw",
        "prediction_path": "prediction.parquet",
        "metrics_path": "metrics.json",
        "metrics_csv_path": "metrics.csv",
        "model_path": "model.joblib",
    }
    audit = comparison.MatrixAuditResult(
        rows=pd.DataFrame([audit_row]),
        unexpected_prediction_paths=(),
        model_data_batch_id="batch-1",
        model_data_manifest_sha256="f" * 64,
    )
    audit_options: dict[str, object] = {}

    def fake_audit(*_args: object, **kwargs: object) -> comparison.MatrixAuditResult:
        audit_options.update(kwargs)
        return audit

    monkeypatch.setattr(
        comparison,
        "_validate_official_model_data_profiles",
        lambda _information_set: _batch_metadata(),
    )
    monkeypatch.setattr(comparison, "audit_model_matrix", fake_audit)
    monkeypatch.setattr(
        comparison,
        "evaluate_paired_comparisons",
        lambda *_args, **_kwargs: pytest.fail("paired inference must be skipped"),
    )
    monkeypatch.setattr(
        comparison,
        "save_raw_metric_matrix_figures",
        lambda *_args, **_kwargs: {},
    )
    monkeypatch.setattr(comparison, "save_mcc_figures", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(
        comparison,
        "save_raw_average_precision_figures",
        lambda *_args, **_kwargs: {},
    )

    paths = comparison.run_model_matrix_evaluation(
        runs_root=tmp_path / "runs",
        output_dir=tmp_path / "provisional",
        allow_incomplete=True,
    )

    status = json.loads(paths["provisional_status"].read_text(encoding="utf-8"))
    audit_status = json.loads(paths["audit_json"].read_text(encoding="utf-8"))
    assert status["status"] == "provisional"
    assert status["included_runs"] == 1
    assert status["paired_inference_included"] is False
    assert status["prediction_metrics_recomputed"] is False
    assert status["prediction_rows_loaded"] is False
    assert audit_options["validate_model_bundle_semantics"] is False
    assert audit_options["recompute_prediction_metrics"] is False
    metrics = pd.read_csv(paths["metrics"])
    assert metrics["run_id"].tolist() == [audit_row["run_id"]]
    assert audit_status["csv_sha256"] == {
        paths[key].name: input_file_signature(paths[key])
        for key in ("audit_csv", "metrics", "summary")
    }


def test_failed_matrix_run_removes_stale_success_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_dir = tmp_path / "analysis"
    output_dir.mkdir()
    stale = output_dir / "model_matrix_metrics.csv"
    stale.write_text("stale", encoding="utf-8")
    stale_mcc_figure = output_dir / "mcc_outage_active.png"
    stale_mcc_figure.write_bytes(b"stale")
    stale_raw_ap_figure = output_dir / "raw_average_precision_outage_active.png"
    stale_raw_ap_figure.write_bytes(b"stale")
    stale_combined_figure = output_dir / "mcc_average_precision_outage_active.png"
    stale_combined_figure.write_bytes(b"stale")
    monkeypatch.setattr(
        comparison,
        "_validate_official_model_data_profiles",
        lambda _information_set: comparison.ModelDataBatchMetadata(
            batch_id="batch-1",
            manifest_sha256="f" * 64,
        ),
    )

    with pytest.raises(comparison.ModelMatrixAuditError, match="150/150"):
        comparison.run_model_matrix_evaluation(
            runs_root=tmp_path / "runs",
            output_dir=output_dir,
        )

    assert not stale.exists()
    assert not stale_mcc_figure.exists()
    assert not stale_raw_ap_figure.exists()
    assert not stale_combined_figure.exists()
    audit = json.loads(
        (output_dir / "model_matrix_audit.json").read_text(encoding="utf-8")
    )
    assert audit["status"] == "failed"
    assert audit["expected_runs"] == 150
