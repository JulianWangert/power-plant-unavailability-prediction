from __future__ import annotations

from contextlib import nullcontext
import json
from pathlib import Path

import pandas as pd
import pytest

from exploratory_data_analysis.data_quality.input_missingness.analysis import (
    population_counts_match,
    project_model_feature_missingness,
    reshape_column_counts,
    reshape_family_counts,
)
from exploratory_data_analysis.data_quality.input_missingness.contracts import (
    INPUT_FAMILIES,
    InputFamily,
    ModelInputProfile,
    NATIVE_SOURCE_PROFILES,
)
from exploratory_data_analysis.data_quality.input_missingness.queries import (
    central_input_columns,
    render_central_resource_query,
    render_central_yearly_query,
    render_model_completeness_query,
    render_native_source_query,
)
from exploratory_data_analysis.data_quality.input_missingness import reporting, workflow
from exploratory_data_analysis.output_contract import EdaOutputLayout


def test_central_input_columns_are_explicit_and_unique() -> None:
    columns = central_input_columns()

    assert len(columns) == sum(len(family.columns) for family in INPUT_FAMILIES)
    assert "pegel_wert" in columns
    assert "week_ahead_load_forecast_midpoint_mw" in columns
    assert "smard_generation_mw" in columns


def test_central_panel_queries_exclude_history_warmup() -> None:
    for query in (render_central_yearly_query(), render_central_resource_query()):
        assert "source.is_observed_study_hour IS TRUE" in query


def test_input_missingness_rejects_pre_study_cutoff() -> None:
    with pytest.raises(ValueError, match="at least 2016"):
        workflow.run_input_missingness_analysis(max_analysis_year=2015)


def test_native_source_query_uses_declared_scope_and_timezone() -> None:
    profile = next(
        item for item in NATIVE_SOURCE_PROFILES if item.name == "water_level"
    )

    query = render_native_source_query(profile)

    assert (
        'FROM "pegel_online"."water_level_history_interpolated_15_min" AS source'
        in query
    )
    assert "AT TIME ZONE 'Europe/Berlin'" in query
    assert "date_trunc('hour', source.\"timestamp\", 'UTC')" in query
    assert "nearest_station_number::text" in query


def test_actual_generation_native_profile_keeps_raw_quarter_gaps_visible() -> None:
    profile = next(
        item for item in NATIVE_SOURCE_PROFILES if item.name == "actual_generation"
    )

    query = render_native_source_query(profile)

    assert profile.qualified_relation == "entsoe.actual_generation"
    assert "Fossil Coal-derived gas_Actual Aggregated" in profile.columns
    assert "Nuclear_Actual Aggregated" in profile.columns
    assert 'FROM "entsoe"."actual_generation" AS source' in query
    assert "date_trunc('hour'" not in query
    assert "net_generation" not in query


def test_static_native_source_query_keeps_its_declared_scope() -> None:
    profile = next(
        item
        for item in NATIVE_SOURCE_PROFILES
        if item.name == "opsd_resource_lifecycle"
    )

    query = render_native_source_query(profile)

    assert 'FROM "geo"."opsd_conventional_power_plants_de" AS scoped' in query
    assert "WHERE (scoped.eic_code_plant::text IN" in query
    assert "geo.evaluable_power_plant_gauge_station_matches" in query


def test_reshape_column_counts_preserves_zero_row_population() -> None:
    raw = pd.DataFrame(
        [
            {
                "scope": "overall",
                "analysis_year": pd.NA,
                "row_count": 0,
                "nonnull_000": 0,
                "nonnull_001": 0,
            },
            {
                "scope": "year",
                "analysis_year": 2025,
                "row_count": 10,
                "nonnull_000": 8,
                "nonnull_001": 10,
            },
        ]
    )

    result = reshape_column_counts(
        raw,
        columns=("value_a", "value_b"),
        dataset="example",
        relation="example.input",
    )

    overall = result[(result["scope"] == "overall") & (result["column"] == "value_a")]
    yearly_a = result[(result["scope"] == "year") & (result["column"] == "value_a")]
    yearly_b = result[(result["scope"] == "year") & (result["column"] == "value_b")]
    assert pd.isna(overall.iloc[0]["missing_percent"])
    assert int(yearly_a.iloc[0]["missing_count"]) == 2
    assert float(yearly_a.iloc[0]["missing_percent"]) == pytest.approx(20.0)
    assert int(yearly_b.iloc[0]["missing_count"]) == 0


def test_reshape_family_counts_separates_partial_and_fully_missing_rows() -> None:
    family = InputFamily(
        name="example",
        label="Example",
        source_relation="source.example",
        columns=("a", "b"),
        analysis_role="test",
        interpretation="test",
    )
    raw = pd.DataFrame(
        [
            {
                "scope": "overall",
                "analysis_year": pd.NA,
                "row_count": 10,
                "family_complete_000": 6,
                "family_fully_missing_000": 1,
            }
        ]
    )

    result = reshape_family_counts(
        raw,
        families=(family,),
        dataset="example",
        relation="analytics.example",
    )

    row = result.iloc[0]
    assert int(row["partial_missing_row_count"]) == 3
    assert int(row["fully_missing_row_count"]) == 1
    assert int(row["rows_with_any_missing"]) == 4
    assert float(row["rows_with_any_missing_percent"]) == pytest.approx(40.0)


def test_model_completeness_query_uses_exact_feature_contract() -> None:
    profile = ModelInputProfile(
        dataset="example_baseline",
        information_set="example",
        model_type="baseline",
        schema="ml",
        relation="example_complete",
        feature_columns=("feature_a", "feature_b"),
    )

    query = render_model_completeness_query(profile)

    assert 'FROM "ml"."example_complete" AS source' in query
    assert 'ROW(scoped."feature_a", scoped."feature_b") IS NOT NULL' in query
    assert "rows_with_any_missing_feature" in query


def test_project_model_feature_missingness_requires_matching_feature_profile() -> None:
    canonical_profile = ModelInputProfile(
        dataset="known_futures_baseline",
        information_set="known_futures",
        model_type="baseline",
        schema="ml",
        relation="known_futures",
        feature_columns=("shared", "future_only"),
    )
    target_profile = ModelInputProfile(
        dataset="known_at_t_baseline",
        information_set="known_at_t",
        model_type="baseline",
        schema="ml",
        relation="known_at_t",
        feature_columns=("shared",),
    )
    canonical = pd.DataFrame(
        [
            {
                "dataset": canonical_profile.dataset,
                "relation": canonical_profile.qualified_relation,
                "scope": "overall",
                "analysis_year": pd.NA,
                "column": "shared",
                "row_count": 10,
                "non_null_count": 8,
                "missing_count": 2,
                "missing_percent": 20.0,
                "information_set": "known_futures",
                "model_type": "baseline",
            },
            {
                "dataset": canonical_profile.dataset,
                "relation": canonical_profile.qualified_relation,
                "scope": "overall",
                "analysis_year": pd.NA,
                "column": "future_only",
                "row_count": 10,
                "non_null_count": 5,
                "missing_count": 5,
                "missing_percent": 50.0,
                "information_set": "known_futures",
                "model_type": "baseline",
            },
        ]
    )

    projected = project_model_feature_missingness(
        canonical,
        canonical_profile=canonical_profile,
        target_profile=target_profile,
    )

    assert projected["column"].tolist() == ["shared"]
    assert projected["dataset"].tolist() == ["known_at_t_baseline"]
    assert projected["missing_count"].tolist() == [2]
    assert projected["audit_source_relation"].tolist() == ["ml.known_futures"]


def test_population_counts_match_ignores_dataset_label() -> None:
    completeness = pd.DataFrame(
        [
            {
                "dataset": "left",
                "scope": "year",
                "analysis_year": 2025,
                "row_count": 10,
            },
            {
                "dataset": "right",
                "scope": "year",
                "analysis_year": 2025,
                "row_count": 10,
            },
        ]
    )

    assert population_counts_match(
        completeness,
        left_dataset="left",
        right_dataset="right",
    )


def test_model_feature_panels_show_shared_gaps_once() -> None:
    rows = [
        {
            "scope": "overall",
            "dataset": "known_at_t_baseline",
            "information_set": "known_at_t",
            "model_type": "baseline",
            "column": "shared_same",
            "missing_count": 10,
            "missing_percent": 10.0,
        },
        {
            "scope": "overall",
            "dataset": "known_at_t_baseline",
            "information_set": "known_at_t",
            "model_type": "baseline",
            "column": "shared_different",
            "missing_count": 5,
            "missing_percent": 5.0,
        },
        {
            "scope": "overall",
            "dataset": "known_at_t_baseline",
            "information_set": "known_at_t",
            "model_type": "baseline",
            "column": "at_t_only",
            "missing_count": 3,
            "missing_percent": 3.0,
        },
        {
            "scope": "overall",
            "dataset": "known_futures_baseline",
            "information_set": "known_futures",
            "model_type": "baseline",
            "column": "shared_same",
            "missing_count": 10,
            "missing_percent": 10.0,
        },
        {
            "scope": "overall",
            "dataset": "known_futures_baseline",
            "information_set": "known_futures",
            "model_type": "baseline",
            "column": "shared_different",
            "missing_count": 8,
            "missing_percent": 8.0,
        },
        {
            "scope": "overall",
            "dataset": "known_futures_baseline",
            "information_set": "known_futures",
            "model_type": "baseline",
            "column": "future_only",
            "missing_count": 12,
            "missing_percent": 12.0,
        },
    ]

    panels = reporting._prepare_model_feature_panels(pd.DataFrame(rows))

    assert len(panels) == 2
    shared_title, shared = panels[0]
    specific_title, specific = panels[1]
    assert "shared by both information sets" in shared_title
    assert shared["display_label"].tolist() == ["shared_same"]
    assert "additional or differing features" in specific_title
    assert set(specific["column"]) == {
        "at_t_only",
        "future_only",
        "shared_different",
    }
    assert specific.loc[
        specific["column"] == "shared_different", "display_label"
    ].str.startswith(("Known at prediction time", "Known futures")).all()


def test_native_source_plot_summary_aggregates_columns_by_family() -> None:
    native_missingness = pd.DataFrame(
        [
            {
                "scope": "overall",
                "column_role": "input value",
                "family_label": "Family A",
                "column": "complete_field_with_a_long_name",
                "row_count": 10,
                "missing_count": 0,
            },
            {
                "scope": "overall",
                "column_role": "input value",
                "family_label": "Family A",
                "column": "incomplete_field_with_a_long_name",
                "row_count": 10,
                "missing_count": 1,
            },
            {
                "scope": "overall",
                "column_role": "input value",
                "family_label": "Family B",
                "column": "another_incomplete_field",
                "row_count": 20,
                "missing_count": 5,
            },
        ]
    )

    summary = reporting._aggregate_native_source_nulls(native_missingness)

    family_a = summary.loc[summary["family_label"] == "Family A"].iloc[0]
    assert int(family_a["audited_fields"]) == 2
    assert int(family_a["incomplete_fields"]) == 1
    assert float(family_a["incomplete_field_percent"]) == pytest.approx(50.0)
    assert float(family_a["explicit_null_cell_percent"]) == pytest.approx(5.0)


def test_write_tables_preserves_full_native_column_names(tmp_path: Path) -> None:
    layout = EdaOutputLayout.for_root(
        tmp_path,
        domain="data_quality",
        workflow="input_missingness",
    )
    full_column_name = "Fossil Brown coal/Lignite_Actual Consumption"

    reporting.write_tables(
        {"native_sources": pd.DataFrame({"column": [full_column_name]})},
        layout=layout,
    )

    written = pd.read_csv(layout.tables / "native_source_column_missingness.csv")
    assert written["column"].tolist() == [full_column_name]


def test_workflow_cleans_managed_outputs_and_finalizes_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_dir = tmp_path / "custom input missingness"
    layout = EdaOutputLayout.for_root(
        output_dir,
        domain="data_quality",
        workflow="input_missingness",
    )
    layout.prepare()
    managed_old = layout.figures / "obsolete.png"
    managed_old.write_bytes(b"old")
    layout.finalize(generator="tests:previous-run")
    unmanaged = layout.figures / "keep.png"
    unmanaged.write_bytes(b"keep")

    empty = pd.DataFrame()

    class FakeEngine:
        def connect(self) -> nullcontext[object]:
            return nullcontext(object())

        def dispose(self) -> None:
            return None

    monkeypatch.setattr(workflow, "get_target_engine", FakeEngine)
    monkeypatch.setattr(
        workflow,
        "_configure_read_only_transaction",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        workflow,
        "_load_central_tables",
        lambda *_args, **_kwargs: (empty, empty, empty),
    )
    monkeypatch.setattr(
        workflow,
        "_load_model_completeness",
        lambda *_args, **_kwargs: empty,
    )
    monkeypatch.setattr(
        workflow,
        "_load_model_feature_missingness",
        lambda *_args, **_kwargs: empty,
    )
    monkeypatch.setattr(
        workflow,
        "_load_native_source_missingness",
        lambda *_args, **_kwargs: empty,
    )

    def fake_write_reports(
        _tables: dict[str, pd.DataFrame],
        *,
        max_analysis_year: int,
        layout: EdaOutputLayout,
    ) -> list[Path]:
        assert max_analysis_year == 2025
        output_path = layout.tables / "fresh.csv"
        output_path.write_text("value\n1\n", encoding="utf-8")
        return [output_path]

    monkeypatch.setattr(workflow, "write_reports", fake_write_reports)

    workflow.run_input_missingness_analysis(
        max_analysis_year=2025,
        output_dir=output_dir,
    )

    assert not managed_old.exists()
    assert unmanaged.read_bytes() == b"keep"
    manifest = json.loads(layout.manifest_path.read_text(encoding="utf-8"))
    assert manifest["domain"] == "data_quality"
    assert manifest["workflow"] == "input_missingness"
    assert manifest["metadata"]["max_analysis_year"] == 2025
    assert [artifact["path"] for artifact in manifest["artifacts"]] == [
        "figures/keep.png",
        "tables/fresh.csv",
    ]


def test_workflow_loading_failure_preserves_previous_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_dir = tmp_path / "input missingness"
    layout = EdaOutputLayout.for_root(
        output_dir,
        domain="data_quality",
        workflow="input_missingness",
    )
    layout.prepare()
    previous_output = layout.tables / "previous.csv"
    previous_output.write_text("value\n1\n", encoding="utf-8")
    layout.finalize(generator="tests:previous-run")
    previous_manifest = layout.manifest_path.read_bytes()

    class FakeEngine:
        def connect(self) -> nullcontext[object]:
            return nullcontext(object())

        def dispose(self) -> None:
            return None

    def fail_loading(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(workflow, "get_target_engine", FakeEngine)
    monkeypatch.setattr(
        workflow,
        "_configure_read_only_transaction",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(workflow, "_load_central_tables", fail_loading)

    with pytest.raises(RuntimeError, match="database unavailable"):
        workflow.run_input_missingness_analysis(output_dir=output_dir)

    assert previous_output.read_text(encoding="utf-8") == "value\n1\n"
    assert layout.manifest_path.read_bytes() == previous_manifest


def test_reporting_writes_all_thesis_oriented_artifacts(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "input_missingness"
    layout = EdaOutputLayout.for_root(
        output_dir,
        domain="data_quality",
        workflow="input_missingness",
    )

    central_families = pd.DataFrame(
        [
            {
                "scope": "year",
                "analysis_year": 2025,
                "family_label": "Example input",
                "row_count": 10,
                "rows_with_any_missing_percent": 10.0,
                "rows_with_any_missing": 1,
                "fully_missing_percent": 5.0,
            },
            {
                "scope": "overall",
                "analysis_year": pd.NA,
                "family_label": "Example input",
                "row_count": 10,
                "rows_with_any_missing_percent": 10.0,
                "rows_with_any_missing": 1,
                "fully_missing_percent": 5.0,
            },
        ]
    )
    model_completeness = pd.DataFrame(
        [
            {
                "scope": "overall",
                "dataset": "known_at_t_baseline",
                "relation": "ml.known_at_t",
                "row_count": 10,
                "feature_count": 2,
                "rows_with_any_missing_feature_percent": 10.0,
            }
        ]
    )
    model_features = pd.DataFrame(
        [
            {
                "scope": "overall",
                "dataset": "known_at_t_baseline",
                "column": "feature_a",
                "missing_count": 1,
                "missing_percent": 10.0,
            }
        ]
    )
    native_sources = pd.DataFrame(
        [
            {
                "scope": "overall",
                "family_label": "Native input",
                "source_relation": "source.input",
                "column": "value",
                "column_role": "input value",
                "row_count": 10,
                "missing_count": 1,
                "missing_percent": 10.0,
            }
        ]
    )
    tables = {
        "central_columns": pd.DataFrame(),
        "central_families": central_families,
        "central_resources": pd.DataFrame(),
        "native_sources": native_sources,
        "model_completeness": model_completeness,
        "model_features": model_features,
    }

    outputs = reporting.write_reports(
        tables,
        max_analysis_year=2025,
        layout=layout,
    )

    assert (layout.tables / "central_input_family_missingness_by_year.csv").exists()
    assert (layout.reports / "input_missingness_summary.md").exists()
    assert (layout.figures / "central_input_family_missingness_by_year.png").exists()
    assert (layout.figures / "model_table_rows_with_missing_features.png").exists()
    assert (layout.figures / "top_missing_model_features.png").exists()
    assert (layout.figures / "native_source_explicit_nulls.png").exists()
    assert not (output_dir / "artefacts").exists()
    assert len(outputs) == 5

    summary = (layout.reports / "input_missingness_summary.md").read_text(
        encoding="utf-8"
    )
    assert "1 / 2 fixed feature columns contain nulls" in summary
    assert "`feature_a` (10.000%)" in summary
    assert "training-set means for numeric imputation" in summary
    assert "training-set medians" not in summary
    assert "model hour-end timestamps" in summary
    assert "legacy parser" in summary
    assert "current importer" not in summary
    assert "Audited population: 10 resource-hour rows, calendar years 2025–2025" in summary
