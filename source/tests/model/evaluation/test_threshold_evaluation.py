from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from model.evaluation import write_fixed_threshold_evaluation
from model.output_paths import (
    fixed_threshold_evaluation_dir,
    model_run_layout_from_runs_root,
)


TARGET_COLUMN = "new_unplanned_outage_start_next_0_1h"
TARGET = np.array([0, 1, 0, 1], dtype=np.int32)
PROBABILITIES = np.array(
    [
        [0.70, 0.30],
        [0.20, 0.80],
        [0.40, 0.60],
        [0.30, 0.70],
    ],
    dtype=float,
)
RAW_PROBABILITIES = np.array(
    [
        [0.90, 0.10],
        [0.65, 0.35],
        [0.40, 0.60],
        [0.20, 0.80],
    ],
    dtype=float,
)


def _source_analysis_dir(tmp_path: Path, run_variant: str = "default") -> Path:
    path = model_run_layout_from_runs_root(
        tmp_path / "runs",
        model_family="lightgbm",
        model_profile="baseline",
        split_strategy="time",
        target_column=TARGET_COLUMN,
        run_variant=run_variant,
    ).analysis_dir
    path.mkdir(parents=True, exist_ok=True)
    return path


def _write_calibration_metadata(
    analysis_dir: Path,
    *,
    applied: bool,
    decision_threshold: float = 0.73,
) -> None:
    with (analysis_dir / "probability_calibration.json").open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(
            {
                "applied": applied,
                "method": "isotonic" if applied else None,
                "decision_threshold": decision_threshold,
            },
            file,
        )


def test_fixed_threshold_evaluation_writes_metrics_without_predictions(
    tmp_path: Path,
) -> None:
    source_analysis_dir = _source_analysis_dir(tmp_path)
    output_analysis_dir = fixed_threshold_evaluation_dir(source_analysis_dir)
    output_analysis_dir.mkdir(parents=True)

    result = write_fixed_threshold_evaluation(
        source_analysis_dir,
        target_column=TARGET_COLUMN,
        target=TARGET,
        probabilities=PROBABILITIES,
        raw_probabilities=PROBABILITIES,
        model_name="LightGBM outage-type model (time)",
        source_model_variant=None,
        positive_class_threshold=0.5,
        require_calibrated_probabilities=False,
    )

    metrics = pd.read_csv(output_analysis_dir / "metrics.csv").iloc[0]
    assert result.output_run_variant == "threshold_0_5"
    assert metrics["positive_class_threshold"] == 0.5
    assert metrics["support_class_1"] == 2.0
    assert (output_analysis_dir / "classification_report.csv").exists()
    assert (output_analysis_dir / "threshold_control.json").exists()
    assert not (output_analysis_dir / "predictions.csv").exists()


def test_fixed_threshold_evaluation_preserves_calibration_provenance(
    tmp_path: Path,
) -> None:
    source_analysis_dir = _source_analysis_dir(tmp_path, "downsampled")
    _write_calibration_metadata(source_analysis_dir, applied=True)

    result = write_fixed_threshold_evaluation(
        source_analysis_dir,
        target_column=TARGET_COLUMN,
        target=TARGET,
        probabilities=PROBABILITIES,
        raw_probabilities=PROBABILITIES,
        model_name="Logistic regression outage-type baseline",
        source_model_variant="Downsampled",
    )

    assert result.output_run_variant == "downsampled_threshold_0_5"
    assert result.probability_calibration_applied is True
    assert result.source_selected_decision_threshold == 0.73
    output_analysis_dir = fixed_threshold_evaluation_dir(source_analysis_dir)
    with (output_analysis_dir / "probability_calibration.json").open(
        encoding="utf-8"
    ) as file:
        calibration_metadata = json.load(file)
    assert calibration_metadata["applied"] is True
    assert calibration_metadata["source_decision_threshold"] == 0.73
    assert calibration_metadata["decision_threshold"] == 0.5
    assert not (output_analysis_dir / "predictions.csv").exists()


def test_fixed_threshold_evaluation_keeps_raw_ranking_metrics(
    tmp_path: Path,
) -> None:
    source_analysis_dir = _source_analysis_dir(tmp_path)

    write_fixed_threshold_evaluation(
        source_analysis_dir,
        target_column=TARGET_COLUMN,
        target=TARGET,
        probabilities=PROBABILITIES,
        raw_probabilities=RAW_PROBABILITIES,
        model_name="LightGBM outage-type model (time)",
        source_model_variant=None,
        require_calibrated_probabilities=False,
    )

    output_analysis_dir = fixed_threshold_evaluation_dir(source_analysis_dir)
    metrics = pd.read_csv(output_analysis_dir / "metrics.csv").iloc[0]
    assert metrics["raw_roc_auc"] == pytest.approx(
        roc_auc_score(TARGET, RAW_PROBABILITIES[:, 1])
    )
    assert metrics["roc_auc"] == pytest.approx(metrics["raw_roc_auc"])
    assert metrics["calibrated_roc_auc"] == pytest.approx(
        roc_auc_score(TARGET, PROBABILITIES[:, 1])
    )


def test_fixed_threshold_evaluation_rejects_uncalibrated_probabilities(
    tmp_path: Path,
) -> None:
    source_analysis_dir = _source_analysis_dir(tmp_path)
    _write_calibration_metadata(source_analysis_dir, applied=False)

    with pytest.raises(RuntimeError, match="Probability calibration was not applied"):
        write_fixed_threshold_evaluation(
            source_analysis_dir,
            target_column=TARGET_COLUMN,
            target=TARGET,
            probabilities=PROBABILITIES,
            raw_probabilities=PROBABILITIES,
            model_name="LightGBM outage-type model (time)",
            source_model_variant=None,
        )


@pytest.mark.parametrize(
    ("overrides", "error_pattern"),
    (
        ({"positive_class_threshold": 0.7}, "must be 0.5"),
        ({"output_run_variant": "custom_control"}, "must match"),
    ),
)
def test_fixed_threshold_path_rejects_mislabelled_control_overrides(
    tmp_path: Path,
    overrides: dict[str, object],
    error_pattern: str,
) -> None:
    source_analysis_dir = _source_analysis_dir(tmp_path)

    with pytest.raises(ValueError, match=error_pattern):
        write_fixed_threshold_evaluation(
            source_analysis_dir,
            target_column=TARGET_COLUMN,
            target=TARGET,
            probabilities=PROBABILITIES,
            raw_probabilities=RAW_PROBABILITIES,
            model_name="LightGBM outage-type model (time)",
            source_model_variant=None,
            require_calibrated_probabilities=False,
            **overrides,
        )
