from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path

import pandas as pd
import pytest

from exploratory_data_analysis.output_contract import EdaOutputLayout
from exploratory_data_analysis.overview.class_imbalance import queries, workflow


STUDY_START_SQL = "make_timestamptz(2016, 1, 1, 0, 0, 0, 'Europe/Berlin')"
ANALYSIS_END_SQL = (
    "make_timestamptz(CAST(:max_analysis_year AS integer) + 1, "
    "1, 1, 0, 0, 0, 'Europe/Berlin')"
)


def _capture_queries(
    monkeypatch: pytest.MonkeyPatch,
    loaders: tuple[Callable[[], pd.DataFrame], ...],
) -> list[str]:
    captured: list[str] = []

    def fake_read_query(
        _engine: object,
        query: str,
        _params: dict[str, object] | None = None,
    ) -> pd.DataFrame:
        captured.append(query)
        return pd.DataFrame()

    monkeypatch.setattr(queries, "read_query", fake_read_query)
    for loader in loaders:
        loader()
    return captured


def test_timestamp_filter_uses_half_open_study_period() -> None:
    rendered = queries.year_filter_sql('t."timestamp"')

    assert f't."timestamp" >= {STUDY_START_SQL}' in rendered
    assert f't."timestamp" < {ANALYSIS_END_SQL}' in rendered


def test_hourly_panel_queries_require_observed_study_hours(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    current_query, new_start_query = _capture_queries(
        monkeypatch,
        (
            lambda: queries.load_hourly_current_status(object(), "analytics", 2025),
            lambda: queries.load_hourly_new_outage_starts(
                object(), "analytics", 2025
            ),
        ),
    )

    for query in (current_query, new_start_query):
        assert "t.is_observed_study_hour IS TRUE" in query
        assert f't."timestamp" >= {STUDY_START_SQL}' in query
        assert f't."timestamp" < {ANALYSIS_END_SQL}' in query

    assert f"HAVING MIN(period_start) >= {STUDY_START_SQL}" in new_start_query


def test_raw_event_queries_clip_intervals_to_study_period(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queries_rendered = _capture_queries(
        monkeypatch,
        (
            lambda: queries.load_raw_metadata_period_rows(
                object(), "analytics", 2025
            ),
            lambda: queries.load_raw_latest_events(object(), "analytics", 2025),
            lambda: queries.load_raw_metadata_doc_type_counts(
                object(), "analytics", 2025
            ),
            lambda: queries.load_raw_latest_doc_type_counts(
                object(), "analytics", 2025
            ),
        ),
    )

    for query in queries_rendered:
        assert "period_end" in query
        assert f"> {STUDY_START_SQL}" in query
        assert STUDY_START_SQL in query
        assert ANALYSIS_END_SQL in query
        assert "GREATEST(" in query
        assert "LEAST(" in query


def test_cleaned_interval_queries_use_study_timestamp_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cleaned_query, cleaned_doc_type_query = _capture_queries(
        monkeypatch,
        (
            lambda: queries.load_cleaned_15min_intervals(
                object(), "analytics", 2025
            ),
            lambda: queries.load_cleaned_15min_doc_type_counts(
                object(), "analytics", 2025
            ),
        ),
    )

    for query in (cleaned_query, cleaned_doc_type_query):
        assert f'u."timestamp" >= {STUDY_START_SQL}' in query
        assert f'u."timestamp" < {ANALYSIS_END_SQL}' in query


def test_hourly_doc_type_filter_uses_projected_model_timestamp_boundaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (hourly_doc_type_query,) = _capture_queries(
        monkeypatch,
        (
            lambda: queries.load_hourly_doc_type_counts(
                object(), "analytics", 2025
            ),
        ),
    )

    model_timestamp = (
        "date_trunc('hour', u.\"timestamp\", 'UTC') + INTERVAL '1 hour'"
    )
    assert f"{model_timestamp} >= {STUDY_START_SQL}" in hourly_doc_type_query
    assert f"{model_timestamp} < {ANALYSIS_END_SQL}" in hourly_doc_type_query
    assert f'u."timestamp" >= {STUDY_START_SQL}' not in hourly_doc_type_query
    assert f'u."timestamp" < {ANALYSIS_END_SQL}' not in hourly_doc_type_query


def test_class_imbalance_workflow_uses_canonical_output_layout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_dir = tmp_path / "custom class imbalance"
    layout = EdaOutputLayout.for_root(
        output_dir,
        domain="overview",
        workflow="class_imbalance",
    )
    layout.prepare()
    obsolete = layout.figures / "obsolete.png"
    obsolete.write_bytes(b"old")
    layout.finalize(generator="tests:previous-run")

    empty = pd.DataFrame()
    monkeypatch.setattr(workflow, "get_target_engine", lambda: object())
    monkeypatch.setattr(workflow, "stage_definitions", lambda: (object(),))
    monkeypatch.setattr(
        workflow,
        "load_stage_frames",
        lambda *_args, **_kwargs: (empty, []),
    )
    monkeypatch.setattr(
        workflow,
        "load_doc_type_stage_frames",
        lambda *_args, **_kwargs: (empty, []),
    )
    monkeypatch.setattr(workflow, "aggregate_duplicate_rows", lambda frame: frame)
    monkeypatch.setattr(
        workflow,
        "complete_missing_class_rows",
        lambda *_args, **_kwargs: empty,
    )
    monkeypatch.setattr(
        workflow,
        "add_distribution_metrics",
        lambda *_args, **_kwargs: empty,
    )
    monkeypatch.setattr(
        workflow,
        "build_overall_distribution",
        lambda *_args, **_kwargs: empty,
    )
    monkeypatch.setattr(workflow, "build_summary", lambda *_args, **_kwargs: empty)
    monkeypatch.setattr(
        workflow,
        "aggregate_doc_type_duplicate_rows",
        lambda *_args, **_kwargs: empty,
    )
    monkeypatch.setattr(
        workflow,
        "add_doc_type_distribution_metrics",
        lambda *_args, **_kwargs: empty,
    )
    monkeypatch.setattr(
        workflow,
        "build_overall_doc_type_distribution",
        lambda *_args, **_kwargs: empty,
    )

    def fake_plot(
        _frame: pd.DataFrame,
        *,
        output_path: Path,
        **_kwargs: object,
    ) -> None:
        output_path.write_bytes(b"png")

    def fake_report(output_path: Path, **_kwargs: object) -> None:
        output_path.write_text("# Summary\n", encoding="utf-8")

    monkeypatch.setattr(workflow, "plot_psr_stage_share", fake_plot)
    monkeypatch.setattr(workflow, "plot_new_outage_start_psr_share", fake_plot)
    monkeypatch.setattr(workflow, "write_markdown_report", fake_report)

    workflow.run_class_imbalance_analysis(
        max_analysis_year=2025,
        output_dir=output_dir,
    )

    assert not obsolete.exists()
    assert (layout.figures / "hourly_current_status_by_psr_type_percent.png").is_file()
    assert (layout.tables / "class_imbalance_by_stage.csv").is_file()
    assert (layout.reports / "class_imbalance_summary.md").is_file()
    assert not (layout.root / "artefacts").exists()
    manifest = json.loads(layout.manifest_path.read_text(encoding="utf-8"))
    assert manifest["domain"] == "overview"
    assert manifest["workflow"] == "class_imbalance"
    assert manifest["metadata"]["max_analysis_year"] == 2025


def test_class_imbalance_loading_failure_preserves_previous_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_dir = tmp_path / "class imbalance"
    layout = EdaOutputLayout.for_root(
        output_dir,
        domain="overview",
        workflow="class_imbalance",
    )
    layout.prepare()
    previous_output = layout.figures / "previous.png"
    previous_output.write_bytes(b"previous")
    layout.finalize(generator="tests:previous-run")
    previous_manifest = layout.manifest_path.read_bytes()

    def fail_loading(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(workflow, "get_target_engine", lambda: object())
    monkeypatch.setattr(workflow, "load_stage_frames", fail_loading)

    with pytest.raises(RuntimeError, match="database unavailable"):
        workflow.run_class_imbalance_analysis(output_dir=output_dir)

    assert previous_output.read_bytes() == b"previous"
    assert layout.manifest_path.read_bytes() == previous_manifest
