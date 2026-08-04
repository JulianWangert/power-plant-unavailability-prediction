from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from matplotlib.figure import Figure
import pandas as pd
import pytest

from exploratory_data_analysis.associations.water_level_outages import (
    quantile_rates as quantile_correlation,
)
from exploratory_data_analysis.associations.water_level_outages import (
    rank_distribution as river_rank_distribution,
)
from exploratory_data_analysis.overview import (
    descriptive_statistics as statistical_evaluation,
)
from exploratory_data_analysis.overview import multivariate_patterns as advanced_plots
from exploratory_data_analysis.timeseries.water_level import data as get_data


def _assert_canonical_status_query(query: object) -> None:
    rendered = str(query)
    assert "outage_business_type" in rendered
    assert "is_observed_study_hour IS TRUE" in rendered
    assert "outage_hourly" not in rendered
    assert "unavailability_timeseries_cleaned" not in rendered


def test_overview_status_queries_use_canonical_analytics_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    statistical_queries: list[str] = []
    advanced_queries: list[str] = []

    def fake_statistical_read(
        query: str,
        params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        statistical_queries.append(query)
        return pd.DataFrame()

    def fake_advanced_read(
        query: str,
        *,
        params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        advanced_queries.append(query)
        return pd.DataFrame()

    monkeypatch.setattr(statistical_evaluation, "read_query", fake_statistical_read)
    monkeypatch.setattr(advanced_plots, "read_query", fake_advanced_read)

    statistical_evaluation.load_feature_contrast_stats(2025)
    advanced_plots.load_month_hour_status_counts(2025)
    advanced_plots.load_river_rank_decile_counts(2025)
    advanced_plots.load_stress_heatmap_rates(2025)
    advanced_plots.load_resource_outage_rates(2025)

    assert len(statistical_queries) == 1
    assert len(advanced_queries) == 4
    for query in statistical_queries:
        _assert_canonical_status_query(query)
        assert ".is_observed_study_hour IS TRUE" in query
        assert (
            "f.forecast_daily_precipitation_sum AS daily_precipitation_sum"
            in query
        )
    for query in advanced_queries:
        _assert_canonical_status_query(query)


class _ConnectionContext:
    def __enter__(self) -> object:
        return object()

    def __exit__(self, *_args: object) -> None:
        return None


class _Engine:
    def connect(self) -> _ConnectionContext:
        return _ConnectionContext()


def test_quantile_and_river_queries_use_canonical_feature_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    quantile_queries: list[object] = []
    river_queries: list[object] = []

    def fake_quantile_read(
        query: object,
        _connection: object,
        params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        quantile_queries.append(query)
        return pd.DataFrame()

    def fake_river_read(
        query: object,
        _connection: object,
        params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        river_queries.append(query)
        return pd.DataFrame()

    monkeypatch.setattr(quantile_correlation.pd, "read_sql_query", fake_quantile_read)
    quantile_correlation.load_quantile_status_counts(
        _Engine(),
        quantile_column="monthly_quantile_class",
        quantile_level="monthly_q",
        monthly=False,
    )

    monkeypatch.setattr(river_rank_distribution.pd, "read_sql_query", fake_river_read)
    river_rank_distribution._load_outage_points(object(), 2025)
    river_rank_distribution._load_distribution_stats(object(), 2025)

    assert len(quantile_queries) == 1
    assert len(river_queries) == 2
    for query in [*quantile_queries, *river_queries]:
        _assert_canonical_status_query(query)

    assert quantile_correlation.SUMMARY_FILENAME == "quantile_association_summary.json"


def test_quantile_main_removes_managed_figures_when_no_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow_root = tmp_path / "associations" / "water_level_quantile_rates"
    output_dir = workflow_root / "figures"
    output_dir.mkdir(parents=True)
    for file_name in quantile_correlation.MANAGED_FIGURE_NAMES:
        (output_dir / file_name).write_text("stale", encoding="utf-8")

    monkeypatch.setattr(quantile_correlation, "EDA_OUTPUTS_ROOT", tmp_path)
    monkeypatch.setattr(
        quantile_correlation,
        "parse_args",
        lambda: SimpleNamespace(max_analysis_year=2025),
    )
    monkeypatch.setattr(quantile_correlation, "get_target_engine", object)
    monkeypatch.setattr(
        quantile_correlation,
        "load_quantile_status_counts",
        lambda *_args, **_kwargs: pd.DataFrame(),
    )

    quantile_correlation.main()

    assert all(
        not (output_dir / file_name).exists()
        for file_name in quantile_correlation.MANAGED_FIGURE_NAMES
    )
    manifest = json.loads((workflow_root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == "associations"
    assert manifest["workflow"] == "water_level_quantile_rates"
    assert manifest["metadata"]["status"] == "no_data"


def test_water_timeseries_query_uses_canonical_feature_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[object] = []

    def fake_read(
        query: object,
        _connection: object,
        params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        captured.append(query)
        return pd.DataFrame()

    monkeypatch.setattr(get_data.pd, "read_sql_query", fake_read)

    get_data.load_timeseries_for_resource(object(), "EIC-1", 2025)

    assert len(captured) == 1
    _assert_canonical_status_query(captured[0])


def test_water_timeseries_cli_rejects_pre_study_year(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        get_data,
        "parse_args",
        lambda: SimpleNamespace(max_analysis_year=2015),
    )

    with pytest.raises(ValueError, match="at least 2016"):
        get_data.main()


def test_statistical_summary_discloses_broader_event_population(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(statistical_evaluation, "REPORTS_DIR", tmp_path)
    event_summary = pd.DataFrame(
        {
            "outage_status": ["Planned maintenance"],
            "event_count": [10],
            "resource_count": [3],
            "total_duration_hours": [25.0],
            "median_duration_hours": [2.0],
        }
    )

    statistical_evaluation.write_markdown_summary(
        max_analysis_year=2025,
        scope_summary=pd.DataFrame(),
        event_summary=event_summary,
    )

    summary = (tmp_path / "descriptive_statistics_summary.md").read_text(
        encoding="utf-8"
    )
    assert "is_observed_study_hour = true" in summary
    assert "2015 history warm-up is excluded" in summary
    assert "broader latest-revision ENTSO-E source population" in summary
    assert "event start (`MIN(period_start)`)" in summary
    assert "2016--2025" in summary
    assert "before restriction to the 70-resource hourly panel" in summary
    assert "3 source resources" in summary


def test_study_period_event_plot_uses_the_compact_two_panel_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(statistical_evaluation, "OUTPUT_DIR", tmp_path)
    captured: dict[str, Figure] = {}

    def capture_close(figure: Figure) -> None:
        captured["figure"] = figure

    monkeypatch.setattr(statistical_evaluation.plt, "close", capture_close)
    event_summary = pd.DataFrame(
        {
            "outage_status": ["Planned maintenance", "Unplanned outage"],
            "event_count": [120, 45],
            "median_duration_hours": [3.5, 8.25],
        }
    )

    statistical_evaluation.plot_event_summary(event_summary)

    assert (
        tmp_path / "study_period_event_frequency_and_median_duration.png"
    ).is_file()
    figure = captured["figure"]
    assert [axis.get_title() for axis in figure.axes] == [
        "Event count",
        "Median event duration [hours]",
    ]
    assert figure.axes[1].get_position().x0 > figure.axes[0].get_position().x0
    figure.clear()


def test_statistical_event_population_uses_event_start_study_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_read(
        query: str,
        params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        captured["query"] = query
        captured["params"] = params
        return pd.DataFrame()

    monkeypatch.setattr(statistical_evaluation, "read_query", fake_read)

    statistical_evaluation.load_event_summary(2025)

    query = str(captured["query"])
    assert "HAVING MIN(period_start) >= make_timestamptz(" in query
    assert "CAST(:study_start_year AS integer)" in query
    assert "AND MIN(period_start) < make_timestamptz(" in query
    assert captured["params"] == {
        "study_start_year": statistical_evaluation.OBSERVED_STUDY_START_YEAR,
        "max_analysis_year": 2025,
    }


def test_statistical_run_rejects_years_before_observed_study() -> None:
    with pytest.raises(ValueError, match="must be at least 2016"):
        statistical_evaluation.run_descriptive_statistics(max_analysis_year=2015)
