from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from model.output_paths import model_run_layout_from_runs_root

from model.analyze_ml_models.plot_outage_start_feature_importance import (
    IMPORTANCE_COLUMN,
    OUTAGE_HISTORY_FEATURES,
    RESOURCE_EIC_FEATURE,
    START_TARGET_WINDOWS,
    load_feature_importance_grid,
    outage_history_plot_data,
    resource_eic_plot_data,
    save_plots,
)


def _write_shap_file(path: Path, *, index: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"feature": RESOURCE_EIC_FEATURE, IMPORTANCE_COLUMN: 10.0 + index},
        {"feature": "feature_a", IMPORTANCE_COLUMN: 2.0 + index},
        {"feature": "feature_b", IMPORTANCE_COLUMN: 4.0 + index},
    ]
    rows.extend(
        {"feature": feature, IMPORTANCE_COLUMN: 1.0 + index + feature_index}
        for feature_index, feature in enumerate(OUTAGE_HISTORY_FEATURES)
    )
    pd.DataFrame(rows).to_csv(path, index=False)


def _write_complete_grid(runs_root: Path) -> None:
    for index, target_window in enumerate(START_TARGET_WINDOWS):
        _write_shap_file(
            model_run_layout_from_runs_root(
                runs_root,
                model_family="lightgbm",
                model_profile="baseline",
                split_strategy="time",
                target_column=target_window.target_column,
            ).analysis_dir
            / "shap"
            / "shap_feature_importance.csv",
            index=index,
        )


def test_load_feature_importance_grid_adds_target_means(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    _write_complete_grid(runs_root)

    feature_data = load_feature_importance_grid(runs_root)
    resource_data = resource_eic_plot_data(feature_data)
    first_row = resource_data.iloc[0]

    assert resource_data.shape[0] == len(START_TARGET_WINDOWS)
    assert first_row["feature"] == RESOURCE_EIC_FEATURE
    assert first_row[IMPORTANCE_COLUMN] == pytest.approx(10.0)
    assert first_row["target_mean_abs_shap"] == pytest.approx(
        (
            10.0
            + 2.0
            + 4.0
            + sum(
                1.0 + feature_index
                for feature_index, _ in enumerate(OUTAGE_HISTORY_FEATURES)
            )
        )
        / (3 + len(OUTAGE_HISTORY_FEATURES))
    )


def test_outage_history_plot_data_keeps_configured_feature_order(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    _write_complete_grid(runs_root)

    feature_data = load_feature_importance_grid(runs_root)
    plot_data = outage_history_plot_data(feature_data)

    first_window = str(START_TARGET_WINDOWS[0].window_key)
    first_window_features = plot_data.loc[
        plot_data["target_window"].astype(str) == first_window, "feature"
    ]
    assert first_window_features.astype(str).tolist() == list(OUTAGE_HISTORY_FEATURES)


def test_save_plots_writes_expected_artifacts(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    output_dir = tmp_path / "figures"
    _write_complete_grid(runs_root)

    feature_data = load_feature_importance_grid(runs_root)
    resource_outputs, outage_outputs = save_plots(feature_data, output_dir)

    for path in (*resource_outputs, *outage_outputs):
        assert path.is_file()


def test_complete_grid_requirement_reports_missing_targets(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    target_window = START_TARGET_WINDOWS[0]
    _write_shap_file(
        model_run_layout_from_runs_root(
            runs_root,
            model_family="lightgbm",
            model_profile="baseline",
            split_strategy="time",
            target_column=target_window.target_column,
        ).analysis_dir
        / "shap"
        / "shap_feature_importance.csv",
        index=0,
    )

    with pytest.raises(
        FileNotFoundError, match="Missing SHAP feature-importance files"
    ):
        load_feature_importance_grid(runs_root)
