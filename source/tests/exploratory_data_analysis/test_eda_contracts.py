from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from exploratory_data_analysis.associations.water_level_outages.quantile_rates import (
    _json_records,
)
from exploratory_data_analysis.associations.water_level_outages.rank_distribution import (
    RIVER_RANK_PERCENT_COLUMN,
    _build_ecdf_series,
    _evaluate_step_ecdf,
)
from exploratory_data_analysis.overview import multivariate_patterns as advanced_plots
from exploratory_data_analysis.overview.class_imbalance import queries
from exploratory_data_analysis.timeseries.water_level.data import (
    normalize_timeseries_columns,
)


def test_json_records_replaces_all_non_finite_values() -> None:
    records = _json_records(pd.DataFrame({"value": [1.0, np.nan, np.inf, -np.inf]}))

    assert records == [
        {"value": 1.0},
        {"value": None},
        {"value": None},
        {"value": None},
    ]
    json.dumps(records, allow_nan=False)


def test_ecdf_keeps_probability_constant_across_empty_rank_range() -> None:
    counts = pd.DataFrame(
        {
            RIVER_RANK_PERCENT_COLUMN: [0.0, 100.0],
            "interval_count": [10, 10],
        }
    )
    x_values, y_values, total = _build_ecdf_series(counts)
    evaluated = _evaluate_step_ecdf(
        x_values, y_values, np.array([0.0, 50.0, 100.0])
    )

    assert total == 20
    assert evaluated.tolist() == pytest.approx([0.5, 0.5, 1.0])


def test_river_rank_outage_status_uses_model_hour_end_alignment() -> None:
    query = queries.hourly_outage_status_cte(
        "entsoe.unavailability_timeseries_cleaned"
    )

    assert query.count("date_trunc('hour', u.\"timestamp\", 'UTC')") >= 2
    assert query.count("+ INTERVAL '1 hour'") >= 2


def test_water_timeseries_normalization_uses_explicit_contract() -> None:
    raw = pd.DataFrame(
        {
            "resource_eic": [" EIC-1 "],
            "resource_name": ["Plant"],
            "timestamp": ["2025-01-01T00:00:00Z"],
            "pegel_wert": [123.4],
            "pegel_relativer_rang": [0.25],
            "business_type": ["Planned maintenance"],
        }
    )

    normalized = normalize_timeseries_columns(raw)

    assert normalized.loc[0, "resource_eic"] == "EIC-1"
    assert normalized.loc[0, "water_level"] == pytest.approx(123.4)
    assert normalized.loc[0, "water_level_relative_rank"] == pytest.approx(0.25)
    assert normalized.loc[0, "business_type_normalized"] == "Planned maintenance"


def test_water_timeseries_normalization_rejects_fuzzy_aliases() -> None:
    raw = pd.DataFrame(
        {
            "resource_eic": ["EIC-1"],
            "pegel_timestamp": ["2025-01-01"],
            "pegelstand": [123.4],
            "pegel_relativer_rang": [0.25],
            "business_type": [None],
        }
    )

    with pytest.raises(KeyError, match="timestamp"):
        normalize_timeseries_columns(raw)


def test_interpolation_quality_loaders_use_canonical_15_minute_view(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_queries: list[str] = []

    def fake_read_query(
        query: str,
        *,
        params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        captured_queries.append(query)
        return pd.DataFrame()

    monkeypatch.setattr(advanced_plots, "read_query", fake_read_query)

    advanced_plots.load_interpolation_quality_by_station(2025)
    advanced_plots.load_interpolation_quality_by_year(2025)

    assert len(captured_queries) == 2
    assert all(
        "JOIN pegel_online.water_level_history_interpolated_15_min p" in query
        for query in captured_queries
    )


def test_hourly_status_counts_use_the_model_population(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, str] = {}

    def fake_read_query(
        _engine: object, query: str, _params: object = None
    ) -> pd.DataFrame:
        captured["query"] = query
        return pd.DataFrame()

    monkeypatch.setattr(queries, "read_query", fake_read_query)
    queries.load_hourly_current_status(object(), "analytics", 2025)

    query = captured["query"]
    assert 'FROM "analytics"."timeseries" t' in query
    assert "t.outage_business_type" in query
    assert "outage_hour_candidates" not in query
    assert "unavailability_timeseries_cleaned" not in query
    assert "total_count -" not in query


def test_new_start_counts_use_event_period_starts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, str] = {}

    def fake_read_query(
        _engine: object, query: str, _params: object = None
    ) -> pd.DataFrame:
        captured["query"] = query
        return pd.DataFrame()

    monkeypatch.setattr(queries, "read_query", fake_read_query)
    queries.load_hourly_new_outage_starts(object(), "analytics", 2025)

    query = captured["query"]
    assert 'FROM "entsoe"."unavailability_latest"' in query
    assert (
        "date_trunc('hour', MIN(period_start), 'UTC') + INTERVAL '1 hour'"
        in query
    )
    assert 'FROM "analytics"."timeseries" t' in query
    assert "t.outage_business_type" in query
    assert "outage_hour_candidates" not in query
    assert "unavailability_timeseries_cleaned" not in query
    assert "lag(oh.business_type)" not in query


def test_hourly_doc_type_counts_keep_source_doc_type_lineage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, str] = {}

    def fake_read_query(
        _engine: object, query: str, _params: object = None
    ) -> pd.DataFrame:
        captured["query"] = query
        return pd.DataFrame()

    monkeypatch.setattr(queries, "read_query", fake_read_query)
    queries.load_hourly_doc_type_counts(object(), "analytics", 2025)

    query = captured["query"]
    assert 'FROM "entsoe"."unavailability_timeseries_cleaned" u' in query
    assert "oh.doc_type" in query
    assert "oh.business_type" in query
