from __future__ import annotations

from pathlib import Path

import pytest


from model.output_paths import (
    DATASET_CACHE_SCOPE,
    DOWNSAMPLED_RUN_LABEL,
    FIXED_THRESHOLD_RUN_VARIANT,
    NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL,
    fixed_threshold_evaluation_dir,
    fixed_threshold_run_variant,
    grid_summary_output_dir,
    model_cache_dir,
    model_run_layout,
    normalize_run_label,
    probability_calibrations_dir,
    run_variant_slug,
    shared_model_cache_dir,
)


def test_downsampled_label_maps_to_readable_run_variant() -> None:
    assert normalize_run_label(DOWNSAMPLED_RUN_LABEL) == DOWNSAMPLED_RUN_LABEL
    assert run_variant_slug(DOWNSAMPLED_RUN_LABEL) == "downsampled"
    assert (
        run_variant_slug(DOWNSAMPLED_RUN_LABEL, optuna=True)
        == "downsampled_optuna"
    )


@pytest.mark.parametrize(
    ("model_family", "model_profile", "split_strategy"),
    [
        ("lightgbm", "baseline", "time"),
        ("logistic_regression", "smard", "resource_eic"),
        ("persistence", "paired_baseline", "time"),
    ],
)
def test_model_families_share_one_explicit_run_layout(
    model_family: str,
    model_profile: str,
    split_strategy: str,
) -> None:
    base_dir = Path("outputs/model/known_at_t")
    layout = model_run_layout(
        base_dir,
        model_family=model_family,
        model_profile=model_profile,
        split_strategy=split_strategy,
        target_column="new_unplanned_outage_start_next_0_1h",
    )

    expected_root = (
        base_dir
        / "runs"
        / model_family
        / model_profile
        / split_strategy
        / "outage_start_next_0_1h"
        / "default"
    )
    assert layout.run_dir == expected_root
    assert layout.model_dir == expected_root / "model"
    assert layout.analysis_dir == expected_root / "analysis"
    assert layout.calibrations_dir == expected_root / "calibrations"
    assert layout.manifest_path == expected_root / "run_manifest.json"


def test_preparing_a_fit_creates_the_invariant_directory_pair(tmp_path: Path) -> None:
    layout = model_run_layout(
        tmp_path,
        model_family="lightgbm",
        model_profile="baseline",
        split_strategy="time",
        target_column="new_unplanned_outage_start_next_0_1h",
    )

    layout.prepare()

    assert layout.model_dir.is_dir()
    assert layout.analysis_dir.is_dir()
    assert not layout.evaluations_dir.exists()
    assert not layout.calibrations_dir.exists()


def test_evaluations_and_summaries_do_not_masquerade_as_fitted_runs() -> None:
    base_dir = Path("outputs/model/known_at_t")
    layout = model_run_layout(
        base_dir,
        model_family="lightgbm",
        model_profile="baseline",
        split_strategy="time",
        target_column="new_unplanned_outage_start_next_0_1h",
    )

    assert fixed_threshold_evaluation_dir(layout.analysis_dir) == (
        layout.run_dir / "evaluations" / "threshold_0_5"
    )
    assert probability_calibrations_dir(layout.analysis_dir) == (
        layout.run_dir / "calibrations"
    )
    assert grid_summary_output_dir(
        base_dir,
        model_family="lightgbm",
        model_profile="baseline",
        split_strategy="time",
    ) == (
        base_dir / "summaries/target_grid/lightgbm/baseline/time/default"
    )


def test_cache_identity_mirrors_the_model_run_identity() -> None:
    base_dir = Path("outputs/model/cache/known_at_t")

    assert model_cache_dir(
        base_dir,
        model_family="lightgbm",
        model_profile="paired_baseline",
        split_strategy="resource_eic",
        target_column="new_unplanned_outage_start_next_0_1h",
        run_label=DOWNSAMPLED_RUN_LABEL,
    ) == (
        base_dir
        / "lightgbm/paired_baseline/resource_eic/"
        "outage_start_next_0_1h/downsampled"
    )


def test_shared_cache_scope_does_not_include_the_run_variant() -> None:
    base_dir = Path("outputs/model/cache/known_at_t")

    assert shared_model_cache_dir(
        base_dir,
        model_family="lightgbm",
        model_profile="baseline",
        split_strategy="time",
        target_column="new_unplanned_outage_start_next_0_1h",
        cache_scope=DATASET_CACHE_SCOPE,
    ) == (
        base_dir / "lightgbm/baseline/time/outage_start_next_0_1h/dataset"
    )

    with pytest.raises(ValueError, match="cache_scope must be one of"):
        shared_model_cache_dir(
            base_dir,
            model_family="lightgbm",
            model_profile="baseline",
            split_strategy="time",
            target_column="target",
            cache_scope="optuna",
        )


def test_no_calibration_threshold_label_is_a_fixed_run_variant() -> None:
    assert normalize_run_label(NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL) == (
        NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL
    )
    assert run_variant_slug(NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL) == (
        NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL
    )


@pytest.mark.parametrize(
    ("source_variant", "expected_variant"),
    [
        ("default", FIXED_THRESHOLD_RUN_VARIANT),
        ("optuna", "optuna_threshold_0_5"),
        ("downsampled", "downsampled_threshold_0_5"),
        ("downsampled_optuna", "downsampled_optuna_threshold_0_5"),
    ],
)
def test_fixed_threshold_logical_variant_keeps_its_source_fit_identity(
    source_variant: str,
    expected_variant: str,
) -> None:
    assert fixed_threshold_run_variant(source_variant) == expected_variant


def test_run_label_rejects_path_like_or_custom_labels() -> None:
    for run_label in ("../other", "custom_run"):
        with pytest.raises(ValueError, match="run_label must be one of"):
            normalize_run_label(run_label)


def test_layout_rejects_unsafe_explicit_segments() -> None:
    layout = model_run_layout(
        Path("outputs/model/known_at_t"),
        model_family="lightgbm",
        model_profile="baseline",
        split_strategy="time",
        target_column="new_unplanned_outage_start_next_0_1h",
    )

    with pytest.raises(ValueError, match="basename"):
        layout.model_path("../model.joblib")
    with pytest.raises(ValueError, match="normalized path slug"):
        layout.evaluation_dir("..")
    with pytest.raises(ValueError, match="canonical analysis directory"):
        probability_calibrations_dir(layout.run_dir / "other")
