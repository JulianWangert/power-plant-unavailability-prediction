from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from exploratory_data_analysis.outages import event_distribution
from exploratory_data_analysis.output_contract import EdaOutputLayout
from exploratory_data_analysis.overview import descriptive_statistics
from exploratory_data_analysis.overview import multivariate_patterns


def _install_layout(
    monkeypatch: pytest.MonkeyPatch,
    module: object,
    root: Path,
    *,
    domain: str,
    workflow: str,
) -> EdaOutputLayout:
    layout = EdaOutputLayout.for_root(root, domain=domain, workflow=workflow)
    monkeypatch.setattr(module, "OUTPUT_LAYOUT", layout)
    monkeypatch.setattr(module, "OUTPUT_DIR", layout.figures)
    if hasattr(module, "TABLES_DIR"):
        monkeypatch.setattr(module, "TABLES_DIR", layout.tables)
    if hasattr(module, "REPORTS_DIR"):
        monkeypatch.setattr(module, "REPORTS_DIR", layout.reports)
    if hasattr(module, "INTERMEDIATES_DIR"):
        monkeypatch.setattr(module, "INTERMEDIATES_DIR", layout.intermediates)
    return layout


def test_descriptive_statistics_owns_compact_nonduplicated_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    layout = _install_layout(
        monkeypatch,
        descriptive_statistics,
        tmp_path / "descriptive",
        domain="overview",
        workflow="descriptive_statistics",
    )
    empty = pd.DataFrame()
    monkeypatch.setattr(descriptive_statistics, "load_project_scope", lambda: empty)
    monkeypatch.setattr(
        descriptive_statistics,
        "build_project_scope_tables",
        lambda _frame: {
            "scope_summary": empty,
            "psr_type_summary": empty,
            "state_summary": empty,
            "scope_rows": empty,
        },
    )
    for loader_name in (
        "load_event_summary",
        "load_feature_contrast_stats",
    ):
        monkeypatch.setattr(
            descriptive_statistics,
            loader_name,
            lambda *_args, **_kwargs: empty,
    )
    for builder_name in (
        "prepare_feature_contrast",
    ):
        monkeypatch.setattr(
            descriptive_statistics,
            builder_name,
            lambda *_args, **_kwargs: empty,
        )
    for plot_name in (
        "plot_scope_distance_distribution",
        "plot_event_summary",
        "plot_feature_contrast",
    ):
        monkeypatch.setattr(
            descriptive_statistics,
            plot_name,
            lambda *_args, **_kwargs: None,
        )

    descriptive_statistics.run_descriptive_statistics(max_analysis_year=2025)

    assert not (layout.tables / "water_level_rank_summary_by_status.csv").exists()
    assert not (layout.tables / "quantile_status_counts.csv").exists()
    assert not (layout.tables / "quantile_outage_rates.csv").exists()
    assert (layout.reports / "descriptive_statistics_summary.md").is_file()
    assert not (layout.root / "artefacts").exists()
    manifest = json.loads(layout.manifest_path.read_text(encoding="utf-8"))
    assert manifest["workflow"] == "descriptive_statistics"


def test_multivariate_patterns_use_tables_reports_and_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    layout = _install_layout(
        monkeypatch,
        multivariate_patterns,
        tmp_path / "multivariate",
        domain="overview",
        workflow="multivariate_patterns",
    )
    empty = pd.DataFrame()
    for loader_name in (
        "load_dataset_funnel",
        "load_month_hour_status_counts",
        "load_river_rank_decile_counts",
        "load_event_study",
        "load_stress_heatmap_rates",
        "load_start_stress_heatmap_rates",
        "load_interpolation_quality_by_station",
        "load_interpolation_quality_by_year",
        "load_resource_outage_rates",
    ):
        monkeypatch.setattr(
            multivariate_patterns,
            loader_name,
            lambda *_args, **_kwargs: empty,
        )
    for builder_name in (
        "build_month_hour_rates",
        "build_river_rank_decile_rates",
        "build_interpolation_station_summary",
        "build_resource_outage_rates",
    ):
        monkeypatch.setattr(
            multivariate_patterns,
            builder_name,
            lambda *_args, **_kwargs: empty,
        )
    for plot_name in (
        "plot_dataset_funnel",
        "plot_month_hour_heatmaps",
        "plot_river_rank_decile_rates",
        "plot_event_study",
        "plot_stress_heatmaps",
        "plot_interpolation_station_summary",
        "plot_interpolation_quality_by_year",
        "plot_normalized_top_resources",
    ):
        monkeypatch.setattr(
            multivariate_patterns,
            plot_name,
            lambda *_args, **_kwargs: None,
        )

    multivariate_patterns.run_multivariate_patterns(max_analysis_year=2025)

    assert (layout.tables / "dataset_funnel_resources.csv").is_file()
    assert (layout.reports / "multivariate_patterns_summary.md").is_file()
    assert not (layout.root / "artefacts").exists()
    manifest = json.loads(layout.manifest_path.read_text(encoding="utf-8"))
    assert manifest["workflow"] == "multivariate_patterns"


def test_multivariate_loader_failure_preserves_previous_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    layout = _install_layout(
        monkeypatch,
        multivariate_patterns,
        tmp_path / "multivariate",
        domain="overview",
        workflow="multivariate_patterns",
    )
    layout.prepare()
    previous = layout.tables / "previous.csv"
    previous.write_text("value\n1\n", encoding="utf-8")
    layout.finalize(generator="tests:previous")
    previous_manifest = layout.manifest_path.read_bytes()

    def fail_load() -> pd.DataFrame:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(multivariate_patterns, "load_dataset_funnel", fail_load)

    with pytest.raises(RuntimeError, match="database unavailable"):
        multivariate_patterns.run_multivariate_patterns(max_analysis_year=2025)

    assert previous.read_text(encoding="utf-8") == "value\n1\n"
    assert layout.manifest_path.read_bytes() == previous_manifest


def test_outage_event_details_are_intermediates(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    layout = _install_layout(
        monkeypatch,
        event_distribution,
        tmp_path / "events",
        domain="outages",
        workflow="event_distribution",
    )
    event_frame = pd.DataFrame(
        {"business_type": ["Planned maintenance"], "event_id": [1]}
    )
    monkeypatch.setattr(
        event_distribution,
        "load_outage_events",
        lambda _max_analysis_year: event_frame,
    )
    monkeypatch.setattr(
        event_distribution,
        "_summarize_event_durations",
        lambda _frame: pd.DataFrame({"event_count": [1]}),
    )
    monkeypatch.setattr(
        event_distribution,
        "load_capacity_quality_summary",
        lambda _max_analysis_year: pd.DataFrame({"row_count": [1]}),
    )
    monkeypatch.setattr(
        event_distribution,
        "_save_dimension_analysis",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        event_distribution,
        "_save_resource_analysis",
        lambda *_args, **_kwargs: None,
    )

    event_distribution.analyze_outages(max_analysis_year=2025)

    assert (layout.intermediates / "outage_events.csv").is_file()
    assert (layout.tables / "duration_summary.csv").is_file()
    assert not (layout.root / "artefacts").exists()
    manifest = json.loads(layout.manifest_path.read_text(encoding="utf-8"))
    outage_events = next(
        artifact
        for artifact in manifest["artifacts"]
        if artifact["path"] == "intermediates/outage_events.csv"
    )
    assert outage_events["role"] == "intermediate"


def test_outage_loader_failure_preserves_previous_manifest_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    layout = _install_layout(
        monkeypatch,
        event_distribution,
        tmp_path / "events",
        domain="outages",
        workflow="event_distribution",
    )
    layout.prepare()
    previous = layout.tables / "previous.csv"
    previous.write_text("value\n1\n", encoding="utf-8")
    layout.finalize(generator="tests:previous")
    previous_manifest = layout.manifest_path.read_bytes()

    event_frame = pd.DataFrame(
        {"business_type": ["Planned maintenance"], "event_id": [1]}
    )
    monkeypatch.setattr(
        event_distribution,
        "load_outage_events",
        lambda _max_analysis_year: event_frame,
    )
    monkeypatch.setattr(
        event_distribution,
        "_summarize_event_durations",
        lambda _frame: pd.DataFrame({"event_count": [1]}),
    )

    def fail_capacity_load(_max_analysis_year: int) -> pd.DataFrame:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(
        event_distribution,
        "load_capacity_quality_summary",
        fail_capacity_load,
    )

    with pytest.raises(RuntimeError, match="database unavailable"):
        event_distribution.analyze_outages(max_analysis_year=2025)

    assert previous.read_text(encoding="utf-8") == "value\n1\n"
    assert layout.manifest_path.read_bytes() == previous_manifest
