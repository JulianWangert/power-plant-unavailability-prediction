from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

import model.naive_current_state as baseline_module
from model.data_io import (
    ANALYTICS_ACTIVE_TARGET_COLUMNS,
    ANALYTICS_START_TARGET_COLUMNS,
)
from model.data_io.streaming.contracts import StreamingSplit, StreamingSplitPlan
from model.evaluation import compute_classification_metrics
from model.naive_current_state import (
    COHORT_PROFILE_PAIRED_BASELINE,
    CURRENT_STATE_COLUMN,
    _baseline_read_columns_from_header,
    _current_state_probabilities,
    evaluate_target_grid,
)
from model.output_paths import grid_summary_output_dir, model_run_layout


def test_current_state_probabilities_are_deterministic_one_hot() -> None:
    probabilities = _current_state_probabilities(np.array([0, 1, 3]), class_count=2)

    np.testing.assert_array_equal(
        probabilities,
        np.array(
            [
                [1.0, 0.0],
                [0.0, 1.0],
                [0.0, 1.0],
            ]
        ),
    )


@dataclass(frozen=True)
class _GridTestHarness:
    input_parquet: Path
    output_base_dir: Path
    start_target: str
    active_target: str
    captured_predictions: dict[str, list[int]]


def _prepare_grid_test_harness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> _GridTestHarness:
    start_target = ANALYTICS_START_TARGET_COLUMNS[0]
    active_target = ANALYTICS_ACTIVE_TARGET_COLUMNS[0]
    input_parquet = tmp_path / "known_at_t.parquet"
    pd.DataFrame(
        {
            "timestamp": pd.date_range("2024-01-01", periods=11, freq="h", tz="UTC"),
            "resource_eic": [f"resource_{index % 2}" for index in range(11)],
            "resource_group_id": [f"plant_{index % 2}" for index in range(11)],
            CURRENT_STATE_COLUMN: [
                False,
                True,
                False,
                True,
                False,
                True,
                False,
                True,
                True,
                False,
                True,
            ],
            start_target: [
                False,
                False,
                True,
                False,
                True,
                False,
                False,
                True,
                True,
                False,
                True,
            ],
            active_target: [
                False,
                True,
                False,
                False,
                True,
                False,
                True,
                False,
                False,
                True,
                False,
            ],
        }
    ).to_parquet(input_parquet, index=False)

    captured_predictions: dict[str, list[int]] = {}

    def fake_run_model_analytics(**kwargs: object) -> dict[str, float]:
        output_dir = Path(str(kwargs["output_dir"]))
        output_dir.mkdir(parents=True, exist_ok=True)
        target_name = str(kwargs["target_name"])
        probabilities = np.asarray(kwargs["probabilities"])
        target = np.asarray(kwargs["target"])
        captured_predictions[target_name] = np.argmax(
            probabilities, axis=1
        ).tolist()
        metrics = compute_classification_metrics(
            target,
            probabilities,
        )
        metrics["model_name"] = str(kwargs["model_name"])
        metrics["target_name"] = target_name
        pd.DataFrame([metrics]).to_csv(output_dir / "metrics.csv", index=False)
        (output_dir / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
        return metrics

    monkeypatch.setattr(
        baseline_module, "run_model_analytics", fake_run_model_analytics
    )
    test_start = pd.Timestamp("2024-01-01T08:00:00Z")
    monkeypatch.setattr(
        baseline_module,
        "infer_model_streaming_split_plan",
        lambda **_kwargs: StreamingSplitPlan(
            split_strategy="time",
            test_split=StreamingSplit(
                split_strategy="time",
                split_timestamp=test_start,
            ),
            calibration_start_timestamp=pd.Timestamp("2024-01-01T05:00:00Z"),
            threshold_start_timestamp=pd.Timestamp("2024-01-01T07:00:00Z"),
            test_start_timestamp=test_start,
        ),
    )

    return _GridTestHarness(
        input_parquet=input_parquet,
        output_base_dir=tmp_path / "analytics_model",
        start_target=start_target,
        active_target=active_target,
        captured_predictions=captured_predictions,
    )


def test_evaluate_target_grid_writes_baseline_target_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    harness = _prepare_grid_test_harness(tmp_path, monkeypatch)

    results = evaluate_target_grid(
        input_parquet=harness.input_parquet,
        target_columns=(harness.start_target, harness.active_target),
        chunk_rows=2,
        output_base_dir=harness.output_base_dir,
    )

    assert set(results) == {harness.start_target, harness.active_target}
    for target_column in (harness.start_target, harness.active_target):
        run_layout = model_run_layout(
            harness.output_base_dir,
            model_family="persistence",
            model_profile="baseline",
            split_strategy="time",
            target_column=target_column,
        )
        analysis_dir = run_layout.analysis_dir
        expected_predictions = (
            [0] if target_column == harness.start_target else [1, 0, 1]
        )
        assert harness.captured_predictions[target_column] == expected_predictions
        assert not (analysis_dir / "predictions.csv").exists()
        assert (analysis_dir / "test_predictions.parquet").is_file()
        assert (analysis_dir / "metrics.csv").is_file()
        run_manifest = json.loads(
            (analysis_dir.parent / "run_manifest.json").read_text(encoding="utf-8")
        )
        assert set(run_manifest["artifacts"]) == {
            "model_bundle",
            "test_predictions",
            "metrics_json",
            "metrics_csv",
        }
        assert run_manifest["context"]["family"] == "analytics_naive_current_state"
        assert run_manifest["context"]["profile"] == "baseline"
        assert run_manifest["context"]["target"] == target_column
        assert run_manifest["context"]["run_variant"] == "default"
        model_path = run_layout.model_path("naive_current_state_model.joblib")
        assert model_path.is_file()
        model_bundle = joblib.load(model_path)
        assert model_bundle["split_strategy"] == "time"

    grid_dir = grid_summary_output_dir(
        harness.output_base_dir,
        model_family="persistence",
        model_profile="baseline",
        split_strategy="time",
    )
    grid_metrics = pd.read_csv(grid_dir / "grid_metrics.csv")
    assert grid_metrics["target_column"].astype(str).tolist() == [
        harness.start_target,
        harness.active_target,
    ]
    assert (grid_dir / "grid_metadata.json").is_file()


def test_evaluate_target_grid_writes_paired_profile_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    harness = _prepare_grid_test_harness(tmp_path, monkeypatch)
    paired_results = evaluate_target_grid(
        input_parquet=harness.input_parquet,
        target_columns=(harness.active_target,),
        chunk_rows=2,
        output_base_dir=harness.output_base_dir,
        cohort_profile=COHORT_PROFILE_PAIRED_BASELINE,
    )
    assert set(paired_results) == {harness.active_target}
    paired_analysis_dir = model_run_layout(
        harness.output_base_dir,
        model_family="persistence",
        model_profile="paired_baseline",
        split_strategy="time",
        target_column=harness.active_target,
    ).analysis_dir
    assert (paired_analysis_dir / "test_predictions.parquet").is_file()
    paired_manifest = json.loads(
        (paired_analysis_dir.parent / "run_manifest.json").read_text(encoding="utf-8")
    )
    assert paired_manifest["context"]["profile"] == "paired_baseline"
    assert paired_manifest["context"]["run_variant"] == "default"
    paired_predictions = pd.read_parquet(
        paired_analysis_dir / "test_predictions.parquet"
    )
    assert set(paired_predictions["resource_group_id"]) == {"plant_0", "plant_1"}
    baseline_analysis_dir = model_run_layout(
        harness.output_base_dir,
        model_family="persistence",
        model_profile="baseline",
        split_strategy="time",
        target_column=harness.active_target,
    ).analysis_dir
    assert paired_analysis_dir != baseline_analysis_dir
    paired_grid_metadata_path = (
        grid_summary_output_dir(
            harness.output_base_dir,
            model_family="persistence",
            model_profile="paired_baseline",
            split_strategy="time",
        )
        / "grid_metadata.json"
    )
    paired_grid_metadata = json.loads(
        paired_grid_metadata_path.read_text(encoding="utf-8")
    )
    assert paired_grid_metadata["model_profile"] == "paired_baseline"
    assert (
        paired_grid_metadata["model_name"]
        == "naive_current_state_paired_baseline"
    )


def test_paired_current_state_header_requires_resource_group_id() -> None:
    target_column = ANALYTICS_ACTIVE_TARGET_COLUMNS[0]

    with pytest.raises(RuntimeError, match="resource_group_id"):
        _baseline_read_columns_from_header(
            ["timestamp", "resource_eic", CURRENT_STATE_COLUMN, target_column],
            target_columns=(target_column,),
            current_state_column=CURRENT_STATE_COLUMN,
            require_resource_group_id=True,
        )
