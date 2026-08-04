"""Tests for the manifest-bound thesis calibration figure workflow."""

from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, PercentFormatter
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score, precision_recall_curve

from model.analyze_ml_models import generate_thesis_calibration_figures as figures


def _prediction_frame(*, logistic: bool = False) -> pd.DataFrame:
    target = np.array([0, 0, 1, 0, 1, 0, 0, 1], dtype=np.int8)
    raw = np.array(
        [0.04, 0.12, 0.82, 0.18, 0.76, 0.31, 0.08, 0.69],
        dtype=float,
    )
    calibrated = np.array(
        [0.02, 0.09, 0.73, 0.14, 0.68, 0.22, 0.05, 0.61],
        dtype=float,
    )
    if logistic:
        raw = np.clip(raw * 1.15, 0.0, 1.0)
        calibrated = np.clip(calibrated * 0.94, 0.0, 1.0)
    frame = pd.DataFrame(
        {
            "resource_eic": ["r1", "r1", "r2", "r2", "r3", "r3", "r4", "r4"],
            "timestamp": pd.date_range(
                "2025-01-01",
                periods=8,
                freq="h",
                tz="UTC",
            ),
            "resource_group_id": [
                "r1",
                "r1",
                "r2",
                "r2",
                "r3",
                "r3",
                "r4",
                "r4",
            ],
            "target": target,
            "raw_probability": raw,
            "calibrated_probability": calibrated,
            "selected_prediction": (calibrated >= 0.4).astype(np.int8),
        }
    )
    frame.attrs["decision_threshold"] = 0.4
    frame.attrs["input_signature"] = "a" * 64
    return frame


def _validated_run(
    family: figures.FamilySpec,
    *,
    split_strategy: str,
    horizon: figures.HorizonSpec,
) -> figures.ValidatedRun:
    predictions = _prediction_frame(
        logistic=family.key == figures.MODEL_FAMILY_LOGISTIC_REGRESSION
    )
    return figures.ValidatedRun(
        family=family,
        predictions=predictions,
        provenance={
            "model_family": family.key,
            "model_label": family.display_name,
            "model_profile": figures.MODEL_PROFILE_BASELINE,
            "split_strategy": split_strategy,
            "horizon": horizon.label,
            "target_column": horizon.target_column,
            "run_variant": figures.DEFAULT_RUN_VARIANT,
            "artifact_status": "complete",
            "pair_status": "pending",
            "error": "",
            "run_generation_id": "1" * 32,
            "test_predictions_sha256": "b" * 64,
            "decision_threshold": 0.4,
            "test_row_count": len(predictions),
            "positive_count": int(predictions["target"].sum()),
            "prevalence": float(predictions["target"].mean()),
        },
    )


def _plotting_panels() -> tuple[figures.PanelData, ...]:
    panels: list[figures.PanelData] = []
    horizon_scales = (0.01, 0.10, 0.50)
    for split_index, split_strategy in enumerate(figures.SPLIT_ORDER):
        for horizon_index, horizon in enumerate(figures.HORIZONS):
            display_scale = horizon_scales[horizon_index] * (
                0.8 if split_index == 0 else 1.0
            )
            curves: list[figures.RunCurves] = []
            for family in figures.FAMILIES:
                curve = figures._run_curves(
                    _validated_run(
                        family,
                        split_strategy=split_strategy,
                        horizon=horizon,
                    ),
                    calibration_bins=3,
                )
                curves.append(
                    replace(
                        curve,
                        raw_mean_probability=np.array(
                            [0.15 * display_scale, 0.85 * display_scale, 1.0]
                        ),
                        raw_observed_fraction=np.array(
                            [0.10 * display_scale, 0.90 * display_scale, 1.0]
                        ),
                        calibrated_mean_probability=np.array(
                            [0.12, 0.40, 0.75]
                        )
                        * display_scale,
                        calibrated_observed_fraction=np.array(
                            [0.09, 0.44, 0.80]
                        )
                        * display_scale,
                        raw_pr_recall=np.array([1.0, 0.5, 0.1, 0.0]),
                        raw_pr_precision=np.array(
                            [
                                0.10 * display_scale,
                                0.40 * display_scale,
                                0.80 * display_scale,
                                1.0,
                            ]
                        ),
                        selected_point=replace(
                            curve.selected_point,
                            precision=0.60 * display_scale,
                            recall=0.35,
                        ),
                    )
                )
            panels.append(
                figures.PanelData(
                    split_strategy=split_strategy,
                    horizon=horizon,
                    status="complete",
                    error="",
                    curves=tuple(curves),
                    test_row_count=10_000,
                    positive_count=100,
                    prevalence=0.08 * display_scale,
                    test_population_sha256="c" * 64,
                )
            )
    return tuple(panels)


def test_pair_identity_is_exact_and_order_sensitive() -> None:
    left = _prediction_frame()
    right = _prediction_frame(logistic=True)

    digest = figures._assert_identical_test_population(left, right)

    assert digest == figures._test_population_sha256(left)
    changed = right.copy()
    changed.loc[3, "target"] = 1
    with pytest.raises(figures.CalibrationFigureError, match="not identical"):
        figures._assert_identical_test_population(left, changed)


def test_validated_run_resolves_relative_runs_root_before_layout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_roots: list[Path] = []

    class MissingLayout:
        manifest_path = tmp_path / "missing" / "run_manifest.json"

    def fake_layout(runs_root: Path, **_kwargs: object) -> MissingLayout:
        captured_roots.append(Path(runs_root))
        return MissingLayout()

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        figures,
        "model_run_layout_from_runs_root",
        fake_layout,
    )

    with pytest.raises(FileNotFoundError, match="run manifest"):
        figures._load_validated_run(
            Path("relative-runs"),
            family=figures.FAMILIES[0],
            split_strategy=figures.SPLIT_ORDER[0],
            horizon=figures.HORIZONS[0],
        )

    assert captured_roots == [(tmp_path / "relative-runs").resolve()]


def test_binary_operating_point_marks_no_positive_predictions() -> None:
    point = figures._binary_operating_point(
        np.array([0, 1, 0, 1], dtype=np.int8),
        np.array([0.1, 0.2, 0.3, 0.4], dtype=float),
        threshold=0.5,
    )

    assert point.threshold == 0.5
    assert point.predicted_positive_count == 0
    assert point.true_positive_count == 0
    assert point.precision == 0.0
    assert point.recall == 0.0


def test_binary_scores_use_positive_class_brier_and_natural_log_loss() -> None:
    target = np.array([0, 1], dtype=np.int8)
    raw_brier, raw_log_loss = figures._binary_probability_scores(
        target,
        np.array([0.4, 0.6], dtype=float),
    )
    isotonic_brier, isotonic_log_loss = figures._binary_probability_scores(
        target,
        np.array([0.1, 0.9], dtype=float),
    )

    assert raw_brier == pytest.approx(0.16)
    assert isotonic_brier == pytest.approx(0.01)
    assert isotonic_log_loss < raw_log_loss
    assert figures._score_outcome(raw_brier, isotonic_brier) == "improved"
    assert figures._score_outcome(raw_log_loss, isotonic_log_loss) == "improved"


def test_run_curves_uses_raw_scores_for_pr_and_calibrated_selected_point() -> None:
    run = _validated_run(
        figures.FAMILIES[0],
        split_strategy=figures.SPLIT_ORDER[0],
        horizon=figures.HORIZONS[0],
    )
    raw = run.predictions["raw_probability"].to_numpy()
    calibrated = run.predictions["calibrated_probability"].to_numpy()
    target = run.predictions["target"].to_numpy()

    curve = figures._run_curves(run, calibration_bins=3)

    expected_precision, expected_recall, _ = precision_recall_curve(target, raw)
    assert curve.raw_pr_precision == pytest.approx(expected_precision)
    assert curve.raw_pr_recall == pytest.approx(expected_recall)
    assert curve.raw_average_precision == pytest.approx(
        average_precision_score(target, raw)
    )
    expected_point = figures._binary_operating_point(
        target,
        calibrated,
        threshold=0.4,
    )
    assert curve.selected_point == expected_point


def test_reliability_uses_shared_complete_domain_symlog_axes() -> None:
    figure = figures._reliability_figure(_plotting_panels())
    try:
        axes = np.asarray(figure.axes, dtype=object).reshape(2, 3)
        column_linthresholds: list[float] = []
        for column in range(3):
            upper_axis = axes[0, column]
            lower_axis = axes[1, column]
            assert upper_axis.get_xlim() == pytest.approx(lower_axis.get_xlim())
            assert upper_axis.get_ylim() == pytest.approx(lower_axis.get_ylim())
            assert upper_axis.get_xlim() == pytest.approx(upper_axis.get_ylim())
            assert upper_axis.get_xlim() == pytest.approx((0.0, 1.0))
            assert upper_axis.get_xscale() == "symlog"
            assert upper_axis.get_yscale() == "symlog"
            assert isinstance(
                upper_axis.xaxis.get_major_formatter(),
                FuncFormatter,
            )
            assert isinstance(
                upper_axis.yaxis.get_major_formatter(),
                FuncFormatter,
            )
            upper_linthresh = upper_axis.xaxis.get_transform().linthresh
            lower_linthresh = lower_axis.xaxis.get_transform().linthresh
            assert upper_linthresh == pytest.approx(lower_linthresh)
            assert upper_axis.yaxis.get_transform().linthresh == pytest.approx(
                upper_linthresh
            )
            diagonal = upper_axis.lines[0]
            assert diagonal.get_xdata() == pytest.approx([0.0, 1.0])
            assert diagonal.get_ydata() == pytest.approx([0.0, 1.0])
            assert upper_axis.lines[1].get_clip_on() is False
            assert set(upper_axis.get_xticks()).issuperset({0.0, 1.0})
            formatter = lower_axis.xaxis.get_major_formatter()
            assert formatter(0.0) == "0%"
            assert formatter(upper_linthresh) in {"0.001%", "0.01%", "0.1%"}
            assert formatter(1.0) == "100%"
            column_linthresholds.append(upper_linthresh)
        assert column_linthresholds == sorted(column_linthresholds)
        assert len(set(column_linthresholds)) == 3
        figure_text = " ".join(text.get_text() for text in figure.texts)
        assert "show every bin over 0-100%" in figure_text
        assert "Linear-core thresholds are prevalence-derived" in figure_text
    finally:
        plt.close(figure)


def test_standalone_reliability_panel_labels_predicted_and_observed_axes() -> None:
    panels = _plotting_panels()
    panel = panels[0]
    scale = figures._reliability_axis_scales(panels)[panel.horizon.target_column]

    figure = figures._reliability_panel_figure(panel, scale=scale)
    try:
        axis = figure.axes[0]
        assert axis.get_xlabel() == figures.RELIABILITY_X_LABEL
        assert axis.get_ylabel() == figures.RELIABILITY_Y_LABEL
        assert axis.get_title() == panel.horizon.label
    finally:
        plt.close(figure)


def test_reliability_rejects_out_of_domain_points() -> None:
    panels = list(_plotting_panels())
    invalid_curve = replace(
        panels[0].curves[0],
        raw_mean_probability=np.array([0.1, 1.01]),
    )
    panels[0] = replace(
        panels[0],
        curves=(invalid_curve, panels[0].curves[1]),
    )

    with pytest.raises(
        figures.CalibrationFigureError,
        match=r"complete \[0, 1\] probability domain",
    ):
        figures._reliability_figure(panels)


def test_percentage_tick_precision_preserves_nice_fractional_steps() -> None:
    assert figures._percent_decimals((0.0, 0.2)) == 0
    assert figures._percent_decimals((0.0, 0.025)) == 1
    assert figures._percent_decimals((0.0, 0.0025)) == 2


def test_precision_recall_separates_raw_curves_from_calibrated_point() -> None:
    panels = _plotting_panels()
    figure = figures._precision_recall_figure(panels)
    try:
        axes = np.asarray(figure.axes, dtype=object).reshape(2, 3)
        lookup = figures._panel_map(panels)
        column_uppers: list[float] = []
        for column, horizon in enumerate(figures.HORIZONS):
            upper_axis = axes[0, column]
            lower_axis = axes[1, column]
            assert upper_axis.get_xlim() == pytest.approx((0.0, 1.0))
            assert upper_axis.get_ylim() == pytest.approx(lower_axis.get_ylim())
            assert isinstance(upper_axis.yaxis.get_major_formatter(), PercentFormatter)
            column_uppers.append(upper_axis.get_ylim()[1])

            panel = lookup[(figures.SPLIT_ORDER[0], horizon.target_column)]
            for line, curve in zip(upper_axis.lines[1:], panel.curves, strict=True):
                assert line.get_xdata() == pytest.approx(curve.raw_pr_recall)
                assert line.get_ydata() == pytest.approx(curve.raw_pr_precision)
            assert len(upper_axis.collections) == len(figures.FAMILIES)
            panel_text = " ".join(text.get_text() for text in upper_axis.texts)
            assert "raw AP LightGBM" in panel_text

        assert column_uppers == sorted(column_uppers)
        assert len(set(column_uppers)) == 3
        assert all(upper < 1.0 for upper in column_uppers)
        legend_text = " ".join(
            text.get_text()
            for legend in figure.legends
            for text in legend.get_texts()
        )
        assert "raw-score PR" in legend_text
        assert "Calibrated held-out selected-threshold test point" in legend_text
        assert "0.5" not in legend_text
    finally:
        plt.close(figure)


def test_collection_fails_closed_for_missing_pair_member(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_loader(
        _runs_root: Path,
        *,
        family: figures.FamilySpec,
        split_strategy: str,
        horizon: figures.HorizonSpec,
        input_parquet: Path | None = None,
    ) -> figures.ValidatedRun:
        assert input_parquet is None
        if (
            family.key == figures.MODEL_FAMILY_LOGISTIC_REGRESSION
            and split_strategy == "time"
            and horizon == figures.HORIZONS[0]
        ):
            raise FileNotFoundError("missing logistic generation")
        return _validated_run(
            family,
            split_strategy=split_strategy,
            horizon=horizon,
        )

    monkeypatch.setattr(figures, "_load_validated_run", fake_loader)

    with pytest.raises(figures.CalibrationFigureError, match="missing logistic"):
        figures.collect_figure_data(
            tmp_path,
            allow_incomplete=False,
            calibration_bins=3,
        )


def test_allow_incomplete_marks_gap_without_using_unpaired_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_loader(
        _runs_root: Path,
        *,
        family: figures.FamilySpec,
        split_strategy: str,
        horizon: figures.HorizonSpec,
        input_parquet: Path | None = None,
    ) -> figures.ValidatedRun:
        assert input_parquet is None
        if (
            family.key == figures.MODEL_FAMILY_LOGISTIC_REGRESSION
            and split_strategy == "time"
            and horizon == figures.HORIZONS[0]
        ):
            raise FileNotFoundError("missing logistic generation")
        return _validated_run(
            family,
            split_strategy=split_strategy,
            horizon=horizon,
        )

    monkeypatch.setattr(figures, "_load_validated_run", fake_loader)

    panels, provenance = figures.collect_figure_data(
        tmp_path,
        allow_incomplete=True,
        calibration_bins=3,
    )

    gap = next(
        panel
        for panel in panels
        if panel.split_strategy == "time" and panel.horizon == figures.HORIZONS[0]
    )
    assert gap.status == "gap"
    assert gap.curves == ()
    gap_rows = [
        row
        for row in provenance
        if row["split_strategy"] == "time"
        and row["target_column"] == figures.HORIZONS[0].target_column
    ]
    assert len(gap_rows) == 2
    assert {row["pair_status"] for row in gap_rows} == {"gap"}
    assert {row["artifact_status"] for row in gap_rows} == {"complete", "gap"}


def test_generation_writes_hash_bound_pdf_png_and_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_loader(
        _runs_root: Path,
        *,
        family: figures.FamilySpec,
        split_strategy: str,
        horizon: figures.HorizonSpec,
        input_parquet: Path | None = None,
    ) -> figures.ValidatedRun:
        assert input_parquet == figures.parquet_path_for_model_profile(
            figures.INFORMATION_SET,
            figures.MODEL_PROFILE_BASELINE,
        )
        return _validated_run(
            family,
            split_strategy=split_strategy,
            horizon=horizon,
        )

    monkeypatch.setattr(figures, "_load_validated_run", fake_loader)
    output_dir = tmp_path / "summaries" / "thesis_calibration_figures"

    outputs = figures.generate_thesis_calibration_figures(
        runs_root=tmp_path / "runs",
        output_dir=output_dir,
        calibration_bins=3,
    )

    for path in (
        outputs.reliability_pdf,
        outputs.reliability_png,
        *outputs.reliability_panel_pngs,
        outputs.precision_recall_pdf,
        outputs.precision_recall_png,
        outputs.provenance_csv,
        outputs.provenance_json,
    ):
        assert path.is_file()
        assert path.stat().st_size > 0
    provenance = json.loads(outputs.provenance_json.read_text(encoding="utf-8"))
    assert provenance["contract_version"] == 5
    assert provenance["read_only_run_contract"] is True
    assert provenance["complete_panel_count"] == 6
    assert provenance["gap_panel_count"] == 0
    assert len(provenance["input_runs"]) == 12
    for outcome_counts in provenance["raw_to_isotonic_test_score_outcomes"].values():
        assert sum(outcome_counts.values()) == 12
        assert outcome_counts["unavailable"] == 0
    assert provenance["calibration_score_convention"]["brier"].startswith(
        "positive-class binary"
    )
    reliability_semantics = provenance["figure_semantics"]["reliability"]
    assert "complete [0, 1] symmetric-log" in reliability_semantics["axis_policy"]
    assert reliability_semantics["all_points_visible"] is True
    assert reliability_semantics["axis_labels"] == {
        "x": figures.RELIABILITY_X_LABEL,
        "y": figures.RELIABILITY_Y_LABEL,
    }
    assert reliability_semantics["standalone_panel_outputs"] == [
        path.name for path in outputs.reliability_panel_pngs
    ]
    assert len(outputs.reliability_panel_pngs) == 6
    assert outputs.reliability_panel_pngs[0].name.endswith(
        "0_1_chronological.png"
    )
    assert outputs.reliability_panel_pngs[-1].name.endswith(
        "96_168_resource_disjoint.png"
    )
    assert "symmetric-log probability transform" in reliability_semantics[
        "recommended_caption"
    ]
    assert len(reliability_semantics["column_scales"]) == 3
    for scale in reliability_semantics["column_scales"].values():
        assert scale["scale"] == "symlog"
        assert scale["domain"] == [0.0, 1.0]
        assert scale["ticks"][0] == 0.0
        assert scale["ticks"][-1] == 1.0
    pr_semantics = provenance["figure_semantics"]["precision_recall"]
    assert pr_semantics["curve_score"] == "raw_probability"
    assert pr_semantics["curve_metric"] == "raw average precision"
    assert pr_semantics["operating_point_score"] == "calibrated_probability"
    assert pr_semantics["fixed_0_5_diagnostic_plotted"] is False
    assert outputs.precision_recall_pdf.name == "precision_recall_raw_ranking.pdf"
    provenance_frame = pd.read_csv(outputs.provenance_csv)
    assert set(provenance_frame["pr_curve_score"]) == {"raw_probability"}
    assert set(provenance_frame["operating_point_score"]) == {
        "calibrated_probability"
    }
    assert "raw_average_precision" in provenance_frame
    assert "calibrated_average_precision" not in provenance_frame
    assert "half_test_precision" not in provenance_frame
    expected_pdf_hash = hashlib.sha256(
        outputs.reliability_pdf.read_bytes()
    ).hexdigest()
    assert provenance["outputs"][outputs.reliability_pdf.name] == expected_pdf_hash
