from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from exploratory_data_analysis.overview import multivariate_patterns as advanced_plots


def _raw_dataset_funnel_frame(
    *, smard_resource_count: int = 38, baseline_only_resource_count: int = 32
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "step_order": range(1, 9),
            "step": [
                "Initial ENTSO-E outage resource EICs",
                "Resource EICs with a relevant fossil or waste PSR type",
                "Resource EICs with at least one relevant unplanned outage",
                "Resource EICs with consolidated coordinates",
                "Resource EICs with a nearest gauge less than 30 km away",
                "Resource EICs retained for the baseline model",
                "Resource EICs with complete SMARD coverage",
                "Baseline-only resource EICs",
            ],
            "stage_type": ["funnel"] * 6 + ["branch"] * 2,
            "parent_step_order": [None, 1, 2, 3, 4, 5, 6, 6],
            "cohort": [None] * 6 + ["smard", "non_smard"],
            "resource_count": [
                156,
                101,
                96,
                96,
                70,
                70,
                smard_resource_count,
                baseline_only_resource_count,
            ],
        }
    )


def test_prepare_dataset_funnel_calculates_final_partition_shares() -> None:
    result = advanced_plots._prepare_dataset_funnel_frame(
        _raw_dataset_funnel_frame()
    ).set_index("cohort")

    assert result.loc["smard", "previous_resource_count"] == 70
    assert result.loc["smard", "retention_vs_previous_percent"] == pytest.approx(
        38 / 70 * 100
    )
    assert result.loc["non_smard", "retention_vs_previous_percent"] == pytest.approx(
        32 / 70 * 100
    )
    assert result.loc["smard", "retention_vs_first_percent"] == pytest.approx(
        38 / 156 * 100
    )


def test_prepare_dataset_funnel_rejects_incomplete_final_partition() -> None:
    frame = _raw_dataset_funnel_frame(smard_resource_count=39)

    with pytest.raises(ValueError, match="partition their parent cohort exactly"):
        advanced_plots._prepare_dataset_funnel_frame(frame)


def test_load_dataset_funnel_queries_smard_and_baseline_cohorts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, str] = {}

    def fake_read_query(query: str) -> pd.DataFrame:
        captured["query"] = query
        return _raw_dataset_funnel_frame()

    monkeypatch.setattr(advanced_plots, "read_query", fake_read_query)

    result = advanced_plots.load_dataset_funnel()

    assert "FROM ml.known_futures" in captured["query"]
    assert "FROM ml.known_futures_smard" in captured["query"]
    assert "EXCEPT" in captured["query"]
    assert "resource_group_id" not in captured["query"]
    assert result["resource_count"].tolist()[-2:] == [38, 32]


def test_plot_dataset_funnel_uses_resource_eic_annotations(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_close = advanced_plots.plt.close
    monkeypatch.setattr(advanced_plots, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(advanced_plots.plt, "close", lambda _figure: None)

    advanced_plots.plot_dataset_funnel(_raw_dataset_funnel_frame())

    figure = advanced_plots.plt.gcf()
    axes = figure.axes[0]
    annotations = [text.get_text() for text in axes.texts]
    assert axes.get_title() == (
        "Sequential selection of resource EICs for the "
        "SMARD-complete modelling cohort"
    )
    assert "Resource EICs (change)\nRetention: previous | initial" in annotations
    assert "101 (−55)\n64.7% | 64.7%" in annotations
    assert "96 (±0)\n100.0% | 61.5%" in annotations
    assert "38 (−32)\n54.3% | 24.4%" in annotations
    coordinate_vertices = axes.patches[3].get_xy()
    nearest_gauge_vertices = axes.patches[4].get_xy()
    assert abs(coordinate_vertices[0, 0]) == pytest.approx(
        abs(coordinate_vertices[2, 0])
    )
    assert abs(nearest_gauge_vertices[0, 0]) > abs(
        nearest_gauge_vertices[2, 0]
    )
    assert not any("no exclusions" in text.lower() for text in annotations)
    assert not any("plant group" in text.lower() for text in annotations)
    assert (tmp_path / "dataset_funnel_resources.png").is_file()
    original_close(figure)


def test_event_study_maps_event_starts_to_model_hour_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, str] = {}

    def fake_read_query(
        query: str,
        *,
        params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        captured["query"] = query
        captured["params"] = params
        return pd.DataFrame()

    monkeypatch.setattr(advanced_plots, "read_query", fake_read_query)

    advanced_plots.load_event_study(2025)

    assert (
        "date_trunc('hour', MIN(u.period_start), 'UTC') + INTERVAL '1 hour'"
        in captured["query"]
    )
    assert "percentile_cont(ARRAY[0.25, 0.50, 0.75])" in captured["query"]
    assert "river_rank_percentiles[1] AS p25_river_rank_percent" in captured["query"]
    assert "river_rank_percentiles[2] AS median_river_rank_percent" in captured["query"]
    assert "river_rank_percentiles[3] AS p75_river_rank_percent" in captured["query"]
    assert "candidate_event_count" in captured["query"]
    assert "eligible_event_count" in captured["query"]
    assert "excluded_event_count" in captured["query"]
    assert "eligible_event_share" in captured["query"]
    assert '"timestamp" AS hour_ts' in captured["query"]
    assert "date_trunc('hour', \"timestamp\")" not in captured["query"]
    assert "ROW_NUMBER() OVER" in captured["query"]
    assert "concat_ws" not in captured["query"]
    assert "HAVING COUNT(*) = 337" in captured["query"]
    assert "COUNT(DISTINCT relative_hour)" not in captured["query"]
    assert "is_observed_study_hour IS TRUE" in captured["query"]
    assert "HAVING MIN(u.period_start) >= make_timestamptz(" in captured["query"]
    assert captured["params"] == {"min_analysis_year": 2016, "max_analysis_year": 2025}


@pytest.mark.parametrize(
    "loader",
    [
        advanced_plots.load_month_hour_status_counts,
        advanced_plots.load_river_rank_decile_counts,
        advanced_plots.load_stress_heatmap_rates,
        advanced_plots.load_start_stress_heatmap_rates,
        advanced_plots.load_resource_outage_rates,
    ],
)
def test_analytics_study_queries_require_observed_study_hours(
    monkeypatch: pytest.MonkeyPatch,
    loader: Callable[[int], pd.DataFrame],
) -> None:
    captured: dict[str, object] = {}

    def fake_read_query(
        query: str,
        *,
        params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        captured["query"] = query
        captured["params"] = params
        return pd.DataFrame()

    monkeypatch.setattr(advanced_plots, "read_query", fake_read_query)

    loader(2025)

    assert "is_observed_study_hour IS TRUE" in captured["query"]
    assert captured["params"] == {"max_analysis_year": 2025}


def test_summary_discloses_observed_study_population(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(advanced_plots, "REPORTS_DIR", tmp_path)

    advanced_plots.write_summary([])

    summary = (tmp_path / "multivariate_patterns_summary.md").read_text(
        encoding="utf-8"
    )
    assert "rows explicitly marked as observed study hours" in summary
    assert "raw outage-event starts are restricted to 2016" in summary


def test_main_rejects_analysis_end_before_study_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        advanced_plots,
        "parse_args",
        lambda: SimpleNamespace(max_analysis_year=2015),
    )

    with pytest.raises(ValueError, match="must be at least 2016"):
        advanced_plots.main()
