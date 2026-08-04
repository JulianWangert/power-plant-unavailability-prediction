from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from model.analyze_ml_models.plot_test_positive_counts import (
    TARGET_SPECS,
    load_test_positive_counts,
    save_positive_count_outputs,
)
from model.data_io.streaming.contracts import SPLIT_STRATEGY_CHOICES
from model.evaluation.reporting import TEST_PREDICTIONS_CONTRACT_VERSION
from model.output_paths import model_run_layout_from_runs_root
from model.run_generation_contract import (
    InputBatchContext,
    RunGenerationContext,
    RunGenerationContractError,
    new_run_id,
    publish_run_generation,
)


def _write_metrics(
    runs_root: Path,
    *,
    target_column: str,
    split_strategy: str,
    positive_count: int,
    run_variant: str = "downsampled",
    model_variant: str = "Downsampled",
    negative_count: int = 10,
    publish_generation: bool = True,
    prediction_contract_version: int = TEST_PREDICTIONS_CONTRACT_VERSION,
    prediction_positive_count: int | None = None,
    prediction_input_signature: str | None = None,
) -> Path:
    path = (
        model_run_layout_from_runs_root(
            runs_root,
            model_family="lightgbm",
            model_profile="baseline",
            target_column=target_column,
            split_strategy=split_strategy,
            run_variant=run_variant,
        ).analysis_dir
        / "metrics.json"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "target_name": target_column,
                "model_variant": model_variant,
                "n_samples": negative_count + positive_count,
                "support_class_0": negative_count,
                "support_class_1": positive_count,
            }
        ),
        encoding="utf-8",
    )
    if not publish_generation:
        return path

    analysis_dir = path.parent
    run_root = analysis_dir.parent
    model_path = run_root / "model" / "lightgbm_model.joblib"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_bytes(b"current model bundle")
    metrics = json.loads(path.read_text(encoding="utf-8"))
    pd.DataFrame([metrics]).to_csv(analysis_dir / "metrics.csv", index=False)

    prediction_positive_count = (
        positive_count
        if prediction_positive_count is None
        else prediction_positive_count
    )
    if prediction_input_signature is None:
        prediction_input_signature = (
            "b" * 40
            if prediction_contract_version == 1
            else "b" * 64
        )
    targets = [0] * negative_count + [1] * prediction_positive_count
    resources = [f"resource-{index}" for index in range(len(targets))]
    predictions = pd.DataFrame(
        {
            "resource_eic": resources,
            "resource_group_id": resources,
            "timestamp": pd.date_range(
                "2025-01-01T00:00:00Z",
                periods=len(targets),
                freq="h",
            ),
            "target": targets,
            "raw_probability": [0.1] * negative_count
            + [0.9] * prediction_positive_count,
            "calibrated_probability": [0.1] * negative_count
            + [0.9] * prediction_positive_count,
            "selected_prediction": targets,
            "split": "test",
            "split_strategy": split_strategy,
            "information_set": "known_at_t",
            "model_type": "baseline",
            "profile": "known_at_t/baseline",
            "model_name": "lightgbm",
            "target_name": target_column,
            "input_signature": prediction_input_signature,
            "decision_threshold": 0.5,
            "test_predictions_contract_version": prediction_contract_version,
        }
    )
    predictions_path = analysis_dir / "test_predictions.parquet"
    predictions.to_parquet(predictions_path, index=False)
    publish_run_generation(
        run_root,
        run_id=new_run_id(),
        context=RunGenerationContext(
            family="analytics_lightgbm",
            profile="baseline",
            target=target_column,
            split=split_strategy,
            information_set="known_at_t",
            run_variant=run_variant,
            input_batch=InputBatchContext(
                batch_id="batch-1",
                manifest_sha256="a" * 64,
            ),
        ),
        model_bundle=model_path,
        test_predictions=predictions_path,
        metrics_json=path,
        metrics_csv=analysis_dir / "metrics.csv",
    )
    return path


def _write_complete_grid(runs_root: Path) -> None:
    for target_index, target_spec in enumerate(TARGET_SPECS):
        for split_index, split_strategy in enumerate(SPLIT_STRATEGY_CHOICES):
            _write_metrics(
                runs_root,
                target_column=target_spec.target_column,
                split_strategy=split_strategy,
                positive_count=100 + target_index * 10 + split_index,
            )


def test_load_test_positive_counts_reads_each_grid_cell_once(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    _write_complete_grid(runs_root)

    grid = load_test_positive_counts(runs_root)

    assert grid.is_complete
    assert grid.expected_cell_count == 36
    assert len(grid.rows) == 36
    assert not grid.rows.duplicated(
        ["target_group", "target_column", "split_strategy"]
    ).any()
    first_rows = grid.rows.iloc[:2]
    assert first_rows["target_group"].tolist() == ["start", "start"]
    assert first_rows["split_strategy"].tolist() == ["time", "resource_eic"]
    assert first_rows["positive_test_count"].tolist() == [100, 101]
    assert set(grid.rows["test_distribution"]) == {"natural_unsampled"}
    assert grid.rows["metrics_sha256"].str.fullmatch(r"[0-9a-f]{64}").all()


def test_load_test_positive_counts_resolves_relative_runs_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs_root = tmp_path / "runs"
    target_spec = TARGET_SPECS[0]
    _write_metrics(
        runs_root,
        target_column=target_spec.target_column,
        split_strategy="time",
        positive_count=3,
    )
    monkeypatch.chdir(tmp_path)

    grid = load_test_positive_counts(
        Path("runs"),
        require_complete=False,
        split_strategies=("time",),
    )

    assert len(grid.rows) == 1
    assert grid.rows.iloc[0]["positive_test_count"] == 3


def test_incomplete_grid_is_separate_from_strict_final_output(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    first_target = TARGET_SPECS[0]
    _write_metrics(
        runs_root,
        target_column=first_target.target_column,
        split_strategy="time",
        positive_count=25,
    )

    with pytest.raises(FileNotFoundError, match="complete positive-count grid"):
        load_test_positive_counts(runs_root)

    grid = load_test_positive_counts(runs_root, require_complete=False)

    assert not grid.is_complete
    assert len(grid.rows) == 1
    assert len(grid.missing_cells) == 35


def test_invalid_class_support_is_rejected(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    first_target = TARGET_SPECS[0]
    path = _write_metrics(
        runs_root,
        target_column=first_target.target_column,
        split_strategy="time",
        positive_count=25,
    )
    metrics = json.loads(path.read_text(encoding="utf-8"))
    metrics["n_samples"] += 1
    path.write_text(json.dumps(metrics), encoding="utf-8")

    with pytest.raises(ValueError, match="supports do not sum"):
        load_test_positive_counts(runs_root, require_complete=False)


def test_manifest_unbound_metrics_are_rejected(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    first_target = TARGET_SPECS[0]
    _write_metrics(
        runs_root,
        target_column=first_target.target_column,
        split_strategy="time",
        positive_count=25,
        publish_generation=False,
    )

    with pytest.raises(FileNotFoundError, match="commit marker"):
        load_test_positive_counts(runs_root, require_complete=False)


def test_metrics_modified_after_generation_commit_are_rejected(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    first_target = TARGET_SPECS[0]
    path = _write_metrics(
        runs_root,
        target_column=first_target.target_column,
        split_strategy="time",
        positive_count=25,
    )
    metrics = json.loads(path.read_text(encoding="utf-8"))
    metrics["model_variant"] = "Downsampled, modified"
    path.write_text(json.dumps(metrics), encoding="utf-8")

    with pytest.raises(RunGenerationContractError, match="modified, or mixed"):
        load_test_positive_counts(runs_root, require_complete=False)


def test_stale_prediction_contract_is_rejected(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    first_target = TARGET_SPECS[0]
    _write_metrics(
        runs_root,
        target_column=first_target.target_column,
        split_strategy="time",
        positive_count=25,
        prediction_contract_version=0,
    )

    with pytest.raises(ValueError, match="test_predictions_contract_version"):
        load_test_positive_counts(runs_root, require_complete=False)


def test_manifest_bound_retained_prediction_v1_is_accepted(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    first_target = TARGET_SPECS[0]
    _write_metrics(
        runs_root,
        target_column=first_target.target_column,
        split_strategy="time",
        positive_count=25,
        prediction_contract_version=1,
    )

    grid = load_test_positive_counts(
        runs_root,
        require_complete=False,
        split_strategies=("time",),
    )

    assert grid.rows.iloc[0]["positive_test_count"] == 25


def test_retained_prediction_v1_rejects_nonexact_signature(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    first_target = TARGET_SPECS[0]
    _write_metrics(
        runs_root,
        target_column=first_target.target_column,
        split_strategy="time",
        positive_count=25,
        prediction_contract_version=1,
        prediction_input_signature="b" * 64,
    )

    with pytest.raises(ValueError, match="40-character retained-v1"):
        load_test_positive_counts(runs_root, require_complete=False)


def test_metrics_support_must_match_bound_predictions(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    first_target = TARGET_SPECS[0]
    _write_metrics(
        runs_root,
        target_column=first_target.target_column,
        split_strategy="time",
        positive_count=25,
        prediction_positive_count=24,
    )

    with pytest.raises(ValueError, match="manifest-bound test prediction"):
        load_test_positive_counts(runs_root, require_complete=False)


def test_downsampled_optuna_identity_is_validated(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    first_target = TARGET_SPECS[0]
    _write_metrics(
        runs_root,
        target_column=first_target.target_column,
        split_strategy="time",
        positive_count=25,
        run_variant="downsampled_optuna",
        model_variant="Downsampled, Optuna",
    )

    grid = load_test_positive_counts(
        runs_root,
        run_variant="downsampled_optuna",
        require_complete=False,
    )

    assert grid.rows.iloc[0]["run_variant"] == "downsampled_optuna"


def test_save_positive_count_outputs_writes_auditable_figure_pair(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    output_dir = tmp_path / "summary"
    _write_complete_grid(runs_root)
    grid = load_test_positive_counts(runs_root)

    outputs = save_positive_count_outputs(
        grid,
        output_dir,
        information_set="known_at_t",
        model_profile="baseline",
        run_variant="downsampled",
    )

    assert all(path.is_file() and path.stat().st_size > 0 for path in outputs.values())
    metadata = json.loads(outputs["metadata"].read_text(encoding="utf-8"))
    assert metadata["status"] == "complete"
    assert metadata["expected_cells"] == 36
    assert metadata["available_cells"] == 36
    assert metadata["missing_cells"] == []
    assert metadata["downsampling_scope"] == "training_only"
    assert metadata["test_distribution"] == "natural_unsampled"
