from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import model.data_io as data_io
import model.data_io.streaming as streaming
import model.evaluation as evaluation
import model.training as training


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)


def test_model_subpackages_expose_curated_public_apis() -> None:
    assert data_io.DEFAULT_INFORMATION_SET == "known_at_t"
    assert callable(data_io.iter_outage_parquet_frame_batches)
    assert callable(data_io.build_features_and_target)

    assert streaming.MODEL_TRAIN_FRACTION == 0.6
    assert callable(streaming.infer_model_streaming_split_plan)
    assert callable(streaming.fit_onehot_streaming_preprocessor)

    assert callable(evaluation.normalize_probabilities)
    assert callable(evaluation.fit_streaming_probability_calibrator)
    assert callable(evaluation.run_model_analytics)

    assert callable(training.output_dir_for_information_set)
    assert hasattr(training.lightgbm_support, "optimize_lightgbm_hyperparameters")
    assert not hasattr(training, "target_output_dir")
    assert "target_output_dir" not in training.__all__
    assert callable(training.train_lightgbm_model)
    assert callable(training.train_logistic_model)


def test_model_profiles_use_distinct_artifact_namespaces() -> None:
    names = {
        model_type: training.resolve_model_run_name(
            model_type,
            baseline_name="model",
            paired_baseline_name="model_paired_baseline",
            smard_name="model_smard",
        )
        for model_type in ("baseline", "paired_baseline", "smard")
    }

    assert names == {
        "baseline": "model",
        "paired_baseline": "model_paired_baseline",
        "smard": "model_smard",
    }
    assert len(set(names.values())) == 3


def test_grouped_model_profiles_reject_parquet_without_group_metadata(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "smard.parquet"
    pd.DataFrame({"resource_eic": ["r1"], "timestamp": ["2025-01-01"]}).to_parquet(
        input_parquet,
        index=False,
    )

    with pytest.raises(RuntimeError, match="resource_group_id"):
        training.information_set_exclusions_from_parquet(
            input_parquet,
            information_set="known_at_t",
            model_type="smard",
        )


def test_model_core_does_not_depend_on_post_training_analysis_package() -> None:
    core_paths = [
        *PROJECT_ROOT.joinpath("src", "model", "data_io").rglob("*.py"),
        *PROJECT_ROOT.joinpath("src", "model", "evaluation").rglob("*.py"),
        *PROJECT_ROOT.joinpath("src", "model", "training").rglob("*.py"),
    ]

    offenders = [
        str(path.relative_to(PROJECT_ROOT))
        for path in core_paths
        if "model.analyze_ml_models" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []
