from __future__ import annotations

from collections import Counter
import os
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from matplotlib.colors import to_rgba
import pytest

from data_pipelines.postgres.tools.export_postgres_objects_catalog import (
    DbObject,
    render_markdown as render_postgres_catalog,
)
from data_pipelines.postgres.tools.export_postgres_er_model import (
    DbRelation as ErRelation,
    ErModel,
    ForeignKey,
    render_svg_er,
)
from docs.scripts.generate_data_flow_diagram import (
    ARROW,
    DATA_CONTRIBUTION_FILL,
    DATA_CONTRIBUTION_STROKE,
    DATA_FLOW_HEIGHT,
    DATA_FLOW_WIDTH,
    DATA_PANEL_FILL,
    DATA_PANEL_STROKE,
    DATA_PREPARATION_FILL,
    DATA_PREPARATION_STROKE,
    DATA_SOURCE_FILL,
    DATA_SOURCE_STROKE,
    MATPLOTLIB_FONT,
    MODEL_FILL,
    MODEL_FLOW_HEIGHT,
    MODEL_FLOW_PORTRAIT_HEIGHT,
    MODEL_FLOW_PORTRAIT_WIDTH,
    MODEL_FLOW_WIDTH,
    MODEL_INPUT_FILL,
    MODEL_INPUT_STROKE,
    MODEL_ROUTING_FILL,
    MODEL_ROUTING_STROKE,
    NO_PEGEL_PROFILE_FILL,
    NO_PEGEL_PROFILE_STROKE,
    ORACLE_INFORMATION_FILL,
    ORACLE_INFORMATION_STROKE,
    PRIMARY_INFORMATION_FILL,
    PRIMARY_INFORMATION_STROKE,
    REFERENCE_PROFILE_FILL,
    REFERENCE_PROFILE_STROKE,
    SMARD_PROFILE_FILL,
    SMARD_PROFILE_STROKE,
    _box_text_layout,
    _font_points,
    build_data_flow_diagram,
    build_data_flow_svg,
    build_model_flow_diagram,
    build_model_flow_portrait_diagram,
    build_model_flow_portrait_svg,
    build_model_flow_svg,
    write_diagram_assets,
)
from docs.scripts.generate_target_window_grid import (
    DEFAULT_TARGET_WINDOWS,
    DYADIC_FILL,
    EXTENSION_FILL,
    EXTENSION_STROKE,
    build_figure as build_target_window_grid,
    write_target_grid_assets,
)
from docs.scripts.generate_model_view_columns import (
    ROLE_FAMILY_SUMMARIES,
    build_latex,
    build_markdown as build_model_view_markdown,
    collect_view_documents,
    extract_view_columns,
    feature_profile_counts,
)
from docs.scripts.generate_model_split_timeline import (
    DEFAULT_CALIBRATION_FRACTION,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_PURGE_HOURS,
    DEFAULT_TIMELINE_END,
    DEFAULT_TIMELINE_START,
    DEFAULT_THRESHOLD_FRACTION,
    DEFAULT_TRAIN_FRACTION,
    PURGE_EDGE_COLOR,
    PURGE_FILL_COLOR,
    SVG_HASH_SALT,
    _save_figure as save_model_split_figure,
    build_figure as build_model_split_timeline,
)
from docs.scripts.generate_project_structure import build_markdown, build_tree, main
from model.data_io.feature_sets import SMARD_FEATURE_COLUMNS
from model.data_io.streaming.contracts import MODEL_TEST_FRACTION

PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)


def test_target_window_grid_visualizes_the_model_contract() -> None:
    figure = build_target_window_grid()
    (axis,) = figure.axes
    expected_durations = [
        upper_hour - lower_hour for lower_hour, upper_hour in DEFAULT_TARGET_WINDOWS
    ]

    assert axis.get_xscale() == "linear"
    assert axis.get_yscale() == "linear"
    assert tuple(figure.get_size_inches()) == pytest.approx((7.0, 2.65))
    assert len(axis.patches) == len(DEFAULT_TARGET_WINDOWS)
    assert [patch.get_gid() for patch in axis.patches] == [
        f"target-window-{lower_hour}-{upper_hour}"
        for lower_hour, upper_hour in DEFAULT_TARGET_WINDOWS
    ]
    heights = [patch.get_height() for patch in axis.patches]
    assert heights[0] == pytest.approx(heights[1])
    assert heights[1:7] == sorted(heights[1:7])
    assert heights[-1] > heights[-2]
    assert expected_durations[6:8] == [32, 32]
    annotation_text = [text.get_text() for text in axis.texts]
    assert annotation_text.count("32 h") == 2
    assert "Short horizon: duration doubles after 2 h" in annotation_text
    assert "Long-horizon extension" in annotation_text
    long_horizon_label = next(
        text for text in axis.texts if text.get_text() == "Long-horizon extension"
    )
    assert long_horizon_label.get_position()[0] == pytest.approx(7.5)
    figure.canvas.draw()
    label_bounds = long_horizon_label.get_window_extent(figure.canvas.get_renderer())
    label_data_bounds = axis.transData.inverted().transform(
        (
            (label_bounds.x0, label_bounds.y0),
            (label_bounds.x1, label_bounds.y1),
        )
    )
    extension_line = next(
        line for line in axis.lines if line.get_color() == EXTENSION_STROKE
    )
    extension_line_x = extension_line.get_xdata()
    assert label_data_bounds[0, 0] >= min(extension_line_x)
    assert label_data_bounds[1, 0] <= max(extension_line_x)
    assert "Transition at 64 h" in annotation_text
    boundary_label = next(
        text for text in axis.texts if text.get_text() == "Transition at 64 h"
    )
    assert boundary_label.get_rotation() == 0.0
    y_axis_label = next(
        text for text in axis.texts if text.get_text().startswith("Window duration")
    )
    assert y_axis_label.get_position()[0] == pytest.approx(-0.74)
    assert "168 h = 7 days" in annotation_text
    endpoint_label = next(
        text for text in axis.texts if text.get_text() == "168 h = 7 days"
    )
    assert endpoint_label.get_position()[1] < -0.82
    assert (
        "Consecutive target windows after reference time t (equal-width cells)"
        in annotation_text
    )
    assert axis.patches[0].get_facecolor() == pytest.approx(to_rgba(DYADIC_FILL))
    assert axis.patches[-1].get_facecolor() == pytest.approx(to_rgba(EXTENSION_FILL))
    figure.clear()


def test_target_window_grid_writes_docs_and_thesis_assets(
    tmp_path: Path,
) -> None:
    docs_svg = tmp_path / "docs" / "modelling" / "target_window_grid.svg"
    thesis_images = tmp_path / "Thesis" / "images"

    written = write_target_grid_assets(
        docs_svg,
        thesis_images_dir=thesis_images,
    )

    thesis_svg = thesis_images / "target_window_grid.svg"
    thesis_pdf = thesis_images / "target_window_grid.pdf"
    thesis_png = thesis_images / "target_window_grid.png"
    assert written == [docs_svg, thesis_svg, thesis_pdf, thesis_png]
    assert docs_svg.read_bytes() == thesis_svg.read_bytes()
    assert (
        docs_svg.read_bytes()
        == (PROJECT_ROOT / "docs" / "modelling" / "target_window_grid.svg").read_bytes()
    )
    assert docs_svg.read_text(encoding="utf-8").startswith("<?xml version=")
    assert b"\r" not in docs_svg.read_bytes()
    assert all(
        line == line.rstrip(b" \t") for line in docs_svg.read_bytes().splitlines()
    )
    pdf_bytes = thesis_pdf.read_bytes()
    assert pdf_bytes.startswith(b"%PDF")
    assert b"/Subtype /Image" not in pdf_bytes
    assert thesis_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_model_split_timeline_shows_nominal_boundaries_and_purges() -> None:
    assert DEFAULT_OUTPUT_DIR == PROJECT_ROOT / "docs" / "modelling"
    assert DEFAULT_TIMELINE_START.isoformat() == "2015-12-31T23:00:00+00:00"
    assert DEFAULT_TIMELINE_END.isoformat() == "2025-12-24T22:00:00+00:00"
    figure = build_model_split_timeline(
        train_fraction=DEFAULT_TRAIN_FRACTION,
        calibration_fraction=DEFAULT_CALIBRATION_FRACTION,
        threshold_fraction=DEFAULT_THRESHOLD_FRACTION,
        test_fraction=MODEL_TEST_FRACTION,
        purge_hours=DEFAULT_PURGE_HOURS,
    )
    axis = figure.axes[0]

    assert not axis.get_xticklabels()
    annotation_text = [text.get_text() for text in axis.texts]
    assert f"Model training and tuning\n{DEFAULT_TRAIN_FRACTION:.0%}" in annotation_text
    assert (
        f"Probability calibration\n{DEFAULT_CALIBRATION_FRACTION:.0%}"
        in annotation_text
    )
    assert (
        f"Decision threshold selection\n{DEFAULT_THRESHOLD_FRACTION:.0%}"
        in annotation_text
    )
    assert f"Final test\n{MODEL_TEST_FRACTION:.0%}" in annotation_text
    assert not any("Untouched final" in text for text in annotation_text)
    assert annotation_text.count(f"{DEFAULT_PURGE_HOURS} h\npurge gap") == 3
    purge_collections = [
        collection
        for collection in axis.collections
        if collection.get_hatch() == "////"
    ]
    assert len(purge_collections) == 3
    for collection in purge_collections:
        assert collection.get_facecolor()[0] == pytest.approx(to_rgba(PURGE_FILL_COLOR))
        assert collection.get_edgecolor()[0] == pytest.approx(to_rgba(PURGE_EDGE_COLOR))
    split_fractions = (
        0.0,
        DEFAULT_TRAIN_FRACTION,
        DEFAULT_TRAIN_FRACTION + DEFAULT_CALIBRATION_FRACTION,
        DEFAULT_TRAIN_FRACTION
        + DEFAULT_CALIBRATION_FRACTION
        + DEFAULT_THRESHOLD_FRACTION,
        1.0,
    )
    expected_years = [
        str(
            (
                DEFAULT_TIMELINE_START
                + (DEFAULT_TIMELINE_END - DEFAULT_TIMELINE_START) * fraction
            )
            .astimezone(ZoneInfo("Europe/Berlin"))
            .year
        )
        for fraction in split_fractions
    ]
    assert all(year in annotation_text for year in expected_years)
    assert "2015" not in annotation_text
    assert "Chronological order of unique timestamps" not in annotation_text
    assert (
        "Schematic timeline. Years use Europe/Berlin and the final "
        "full-baseline range; purge windows are not to scale."
    ) in annotation_text
    figure.clear()


def test_model_split_timeline_rejects_negative_purge() -> None:
    with pytest.raises(ValueError, match="purge_hours must be non-negative"):
        build_model_split_timeline(
            train_fraction=DEFAULT_TRAIN_FRACTION,
            calibration_fraction=DEFAULT_CALIBRATION_FRACTION,
            threshold_fraction=DEFAULT_THRESHOLD_FRACTION,
            test_fraction=MODEL_TEST_FRACTION,
            purge_hours=-1,
        )


def test_model_split_timeline_svg_is_deterministic_and_metadata_stable(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first.svg"
    second = tmp_path / "second.svg"
    for output_path in (first, second):
        figure = build_model_split_timeline(
            train_fraction=DEFAULT_TRAIN_FRACTION,
            calibration_fraction=DEFAULT_CALIBRATION_FRACTION,
            threshold_fraction=DEFAULT_THRESHOLD_FRACTION,
            test_fraction=MODEL_TEST_FRACTION,
            purge_hours=DEFAULT_PURGE_HOURS,
        )
        try:
            save_model_split_figure(
                figure,
                output_path,
                output_format="svg",
                dpi=300,
            )
        finally:
            figure.clear()

    assert SVG_HASH_SALT == "model-split-timeline"
    assert first.read_bytes() == second.read_bytes()
    assert (
        first.read_bytes()
        == (
            PROJECT_ROOT / "docs" / "modelling" / "model_split_timeline.svg"
        ).read_bytes()
    )
    svg = first.read_text(encoding="utf-8")
    assert "<dc:date>" not in svg
    assert "docs.scripts.generate_model_split_timeline" in svg
    assert "Generic chronological model split" in svg
    assert "\r" not in svg


def test_workflow_documents_all_thesis_diagram_exports() -> None:
    workflow = (PROJECT_ROOT / "docs" / "workflow_reference.md").read_text(
        encoding="utf-8"
    )

    for command in (
        "generate_data_flow_diagram --thesis-images-dir ../Thesis/images",
        "generate_metadata_matching_flow --thesis-images-dir ../Thesis/images",
        "generate_target_window_grid --thesis-images-dir ../Thesis/images",
        "generate_optuna_training_flow --thesis-images-dir ../Thesis/images",
        (
            "generate_model_split_timeline --output-dir ../Thesis/images "
            "--formats svg pdf png"
        ),
    ):
        assert command in workflow


def test_postgres_er_snapshot_assets_are_internally_consistent() -> None:
    markdown = (PROJECT_ROOT / "docs" / "database" / "postgres_er_model.md").read_text(
        encoding="utf-8"
    )
    svg = (PROJECT_ROOT / "docs" / "database" / "postgres_er_model.svg").read_text(
        encoding="utf-8"
    )
    header_counts = {
        label: int(value)
        for label, value in re.findall(
            (
                r"- (Relations exported|Foreign keys exported|"
                r"View dependency edges exported): `(\d+)`"
            ),
            markdown,
        )
    }
    relation_rows = re.findall(
        r"^\| `([^.]+)\.([^`]+)` \| `([^`]+)` \|",
        markdown,
        flags=re.MULTILINE,
    )
    markdown_schema_counts = Counter(schema for schema, _, _ in relation_rows)
    svg_schema_counts = {
        schema: int(count)
        for schema, count in re.findall(
            r'<text class="schema-title"[^>]*>([^<]+)</text>\s*'
            r'<text class="schema-count"[^>]*>(\d+) relations</text>',
            svg,
        )
    }

    assert len(relation_rows) == header_counts["Relations exported"]
    assert svg.count('<g class="node ') == header_counts["Relations exported"]
    assert svg.count('class="edge fk"') == header_counts["Foreign keys exported"]
    assert (
        svg.count('class="edge dependency"')
        == header_counts["View dependency edges exported"]
    )
    subtitle = re.search(
        r'<text class="diagram-subtitle"[^>]*>([^<]+)</text>', svg
    )
    assert subtitle is not None
    assert "foreign key" not in subtitle.group(1).lower()
    assert ">Table</text>" in svg
    assert "Table / partitioned / foreign" not in svg
    if header_counts["Foreign keys exported"]:
        assert ">Foreign key</text>" in svg
    else:
        assert ">Foreign key</text>" not in svg
        assert "solid blue arrows are foreign keys" not in svg
    assert dict(markdown_schema_counts) == svg_schema_counts
    assert 'font-family: "DejaVu Sans", sans-serif' in svg
    svg_size = re.search(r'<svg[^>]+width="(\d+)" height="(\d+)"', svg)
    assert svg_size is not None
    width, height = svg_size.groups()
    assert f'<rect width="{width}" height="{height}" fill="#ffffff" />' in svg
    assert "background:" not in svg
    assert "drop-shadow(" not in svg


def test_postgres_er_svg_shows_foreign_key_legend_only_when_needed() -> None:
    relations = [
        ErRelation(oid=1, schema="example", name="parent", relation_kind="r"),
        ErRelation(oid=2, schema="example", name="child", relation_kind="r"),
    ]
    model = ErModel(
        relations=relations,
        foreign_keys=[
            ForeignKey(
                constraint_name="child_parent_fkey",
                source_oid=2,
                target_oid=1,
                source_columns=("parent_id",),
                target_columns=("id",),
                nullable=False,
            )
        ],
        view_dependencies=[],
    )

    svg = render_svg_er(model, column_mode="keys")

    assert ">Foreign key</text>" in svg
    assert "solid blue arrows are foreign keys" in svg
    subtitle = re.search(
        r'<text class="diagram-subtitle"[^>]*>([^<]+)</text>', svg
    )
    assert subtitle is not None
    assert "foreign key" not in subtitle.group(1).lower()


def test_svg_assets_have_a_cross_platform_lf_contract() -> None:
    attributes = (PROJECT_ROOT / ".gitattributes").read_text(encoding="utf-8")

    assert "*.svg text eol=lf whitespace=-trailing-space" in attributes.splitlines()


def test_data_flow_generator_builds_source_to_timeseries_svg() -> None:
    svg = build_data_flow_svg()

    assert svg.startswith('<?xml version="1.0"')
    assert (
        '<title id="title">Construction of the hourly resource panel</title>' in svg
    )
    assert "Source data to analytics.timeseries" not in svg
    assert "Input data" in svg
    assert "Source-specific preparation" in svg
    assert "Contribution to the hourly panel" in svg
    assert "Integrated output" in svg
    assert "ENTSO-E outage reports" in svg
    assert "Resolve revisions and align hours" in svg
    assert "latest retained revision" in svg
    assert "Unplanned-outage state" in svg
    assert "current state and basis for future labels" in svg
    assert "planned records: cleaning and description" in svg
    assert "predictive labels use reported unplanned outages" in svg
    assert "maintenance remains descriptive only" not in svg
    assert "publication delays" not in svg
    assert "release timing" not in svg
    assert "Static resource context" in svg
    assert "Review matches and aggregate" in svg
    assert "Plant-generation context" in svg
    assert "Select original observations" in svg
    assert "no temporal filling in model inputs" in svg
    assert "Water-level features" in svg
    assert "original observations; gaps remain missing" in svg
    assert "gap-filled values" not in svg
    assert "hourly state at the assigned station" not in svg
    assert "Construct the weather history" in svg
    assert "reconstructed gaps" in svg
    assert "issue time" not in svg
    assert "Weather context" in svg
    assert "quarter-hour data require all four values" in svg
    assert "Central hourly resource panel" in svg
    assert "one row per resource × UTC hour" in svg
    assert "shared input to feature construction" in svg
    assert "Hourly panel assembly" not in svg
    assert "Model-ready hourly panel" not in svg
    assert "Quality-audited or reconstructed inputs" not in svg
    assert "PostgreSQL source layer" not in svg
    assert "DSEE database" not in svg
    assert "entsoe-apy" not in svg
    assert "analytics.smard_generation_by_resource_hour" not in svg
    assert "water_level_history_" not in svg
    assert "panel_hours CTE" not in svg
    assert "mv_timeseries.sql" not in svg
    assert "analytics.timeseries" not in svg
    assert "70 resources" not in svg
    assert "96,432 hours" not in svg
    assert "6,750,240 rows" not in svg
    assert "TARGET" not in svg
    assert "STATIC / LIFECYCLE FEATURES" not in svg
    assert "TIME-VARYING FEATURE" not in svg
    assert "PANEL SPINE" not in svg
    assert "Resource-hour index" not in svg
    assert "#c44953" not in svg
    assert "and ranks" not in svg
    assert "current forecast" not in svg
    assert "analytics.timeseries_features" not in svg
    assert "analytics.known_at_t" not in svg
    assert "LightGBM" not in svg
    assert svg.rstrip().endswith("</svg>")
    assert (PROJECT_ROOT / "docs" / "source_to_timeseries_flow.svg").read_text(
        encoding="utf-8"
    ) == svg


def test_data_flow_generator_builds_timeseries_to_model_svg() -> None:
    svg = build_model_flow_svg()

    assert svg.startswith('<?xml version="1.0"')
    assert "Information sets, model profiles and evaluation routes" in svg
    assert "External source groups" not in svg
    assert "analytics.timeseries_features" in svg
    assert "analytics.timeseries_analytics" not in svg
    assert "ml.known_at_t" not in svg
    assert "ml.known_futures" not in svg
    assert "analytics.known_at_t" not in svg
    assert "Primary theoretical time-t set" in svg
    assert "387 baseline candidate predictors" in svg
    assert (
        "source publication delays, revisions and historical forecast issue "
        "times are not replayed"
    ) in svg
    assert "Retrospective look-ahead sensitivity" in svg
    assert "674 baseline candidates (+287 later-realised)" in svg
    assert "leakage-permitting and non-operational" in svg
    assert "_complete" not in svg
    assert "Full baseline" in svg
    assert "Paired baseline" in svg
    assert "10 plant-generation predictors added" in svg
    assert "No-Pegel sensitivity" in svg
    assert "Pegel predictors removed" in svg
    assert "station ID and distance removed" in svg
    assert "fixed full-baseline rows" in svg
    assert "Run contract" not in svg
    assert 'id="run-contract"' not in svg
    assert "CSV export" not in svg
    assert "Current-state persistence rule" in svg
    assert "Non-anticipating active-state reference" in svg
    assert "9 active windows" in svg
    assert "profiles: Full and Paired only" in svg
    assert "Logistic regression" in svg
    assert "Linear onset baseline" in svg
    assert "9 start windows" in svg
    assert "9 start + 9 active windows" in svg
    assert svg.count("profiles: Full, No-Pegel, Paired, SMARD") == 2
    assert "Evaluation matrix" in svg
    assert "model-specific target and" in svg
    assert "profile coverage" in svg
    assert "calendar/history: 72 onset" in svg
    assert "cells" in svg
    assert "chronological ·" in svg
    assert "resource-disjoint" in svg
    assert 'id="profile-routing-to-logistic-model"' in svg
    assert "one-hour baseline" not in svg
    assert "one-hour outage-start baseline" not in svg
    assert "0-1 h start target" not in svg
    assert "LightGBM" in svg
    assert "1 · Information sets" in svg
    assert "2 · Cohorts and feature profiles" in svg
    assert "3 · Target-specific evaluation" in svg
    assert "Primary theoretical set" in svg
    assert "Look-ahead sensitivity" in svg
    assert "Reference profile/cohort" in svg
    assert "No-Pegel ablation" in svg
    assert "SMARD enhancement" in svg
    assert "Calendar/history profiles" in svg
    assert "18 calendar + outage-history predictors" in svg
    assert "full cohort + paired cohort" in svg
    assert "calendar/history: Full + Paired ·" in svg
    assert "start only" in svg
    assert "LightGBM calendar/history benchmark" not in svg
    assert "Compact auxiliary onset baseline" not in svg
    assert "orange = look-ahead path" in svg
    assert "final route colour matches model outline" not in svg
    assert svg.rstrip().endswith("</svg>")
    assert (
        PROJECT_ROOT / "docs" / "modelling" / "timeseries_to_model_flow.svg"
    ).read_text(encoding="utf-8") == svg


def test_data_flow_generator_builds_portrait_timeseries_to_model_svg() -> None:
    portrait_diagram = build_model_flow_portrait_diagram()
    svg = build_model_flow_portrait_svg()

    assert MODEL_FLOW_PORTRAIT_WIDTH < MODEL_FLOW_PORTRAIT_HEIGHT
    assert portrait_diagram.width == MODEL_FLOW_PORTRAIT_WIDTH
    assert portrait_diagram.height == MODEL_FLOW_PORTRAIT_HEIGHT
    assert len({item.y for item in portrait_diagram.legend}) == 1
    assert (
        "Experimental design: information sets, profiles, and evaluation routes"
        in svg
    )
    assert "Shared resource-hour panel" in svg
    assert "known_at_t" in svg
    assert "known_futures" in svg
    assert "Primary time-aligned set" in svg
    assert "No release-vintage replay; not operational as-of" in svg
    assert "Ex-post look-ahead set" in svg
    assert "Leakage-permitting; non-operational" in svg
    assert "387 predictors" in svg
    assert "674 predictors" in svg
    assert "Both information bases × every comparison profile" in svg
    assert "Full-cohort gauge comparison" in svg
    assert "Row cohort: all eligible resource-hours" in svg
    assert "No-gauge ablation" in svg
    assert "Gauge-derived predictors" in svg
    assert "removed" in svg
    assert "No-Pegel sensitivity" not in svg
    assert "Paired generation-data comparison" in svg
    assert "complete baseline and SMARD generation" in svg
    assert "coverage" in svg
    assert "Paired baseline" in svg
    assert "SMARD-enhanced" in svg
    assert "Target variants" in svg
    assert "Onset: 9 label windows" in svg
    assert "Active state: 9 label windows" in svg
    assert "Two held-out evaluation schemes" in svg
    assert "Chronological split" in svg
    assert "Resource-disjoint split" in svg
    assert "Cohort/profile coverage" in svg
    assert "Profile route" in svg
    assert "LightGBM" in svg
    assert "Logistic regression" in svg
    assert "Persistence" in svg
    assert svg.count("✓") == 17
    assert "outside the main matrix" not in svg
    assert "Calendar/history" in svg
    portrait_box_keys = {box.key for box in portrait_diagram.boxes}
    assert {
        "full-cohort-comparison-family",
        "paired-smard-comparison-family",
        "target-variants",
        "holdout-schemes",
        "coverage-matrix-lightgbm-active",
        "coverage-matrix-logistic-regression-active",
        "coverage-matrix-persistence-smard",
        "coverage-matrix-lightgbm-calendar-history-route",
        "coverage-matrix-lightgbm-calendar-history-onset",
        "coverage-matrix-lightgbm-calendar-history-active",
    } <= portrait_box_keys
    assert (
        PROJECT_ROOT
        / "docs"
        / "modelling"
        / "timeseries_to_model_flow_portrait.svg"
    ).read_text(encoding="utf-8") == svg


def test_data_flow_generator_uses_print_layout_and_explicit_evaluation_routes() -> None:
    data_svg = build_data_flow_svg()
    model_diagram = build_model_flow_diagram()
    portrait_diagram = build_model_flow_portrait_diagram()
    model_svg = build_model_flow_svg()

    assert DATA_FLOW_WIDTH / DATA_FLOW_HEIGHT > 2.3
    assert 2.1 < MODEL_FLOW_WIDTH / MODEL_FLOW_HEIGHT <= 2.6
    assert MODEL_FLOW_WIDTH <= 3000
    assert 0.68 < MODEL_FLOW_PORTRAIT_WIDTH / MODEL_FLOW_PORTRAIT_HEIGHT < 0.75
    assert portrait_diagram.figure_width_inches < model_diagram.figure_width_inches
    assert 'id="arrowhead-566573"' in data_svg
    assert 'marker-end="url(#arrowhead-566573)"' in data_svg
    assert model_svg.count("<marker id=") == 3
    assert 'id="arrowhead-566573"' in model_svg
    expected_routes = {
        "feature-view-to-known-at-t": PRIMARY_INFORMATION_STROKE,
        "feature-view-to-known-futures": ORACLE_INFORMATION_STROKE,
        "known-at-t-to-profile-bus": PRIMARY_INFORMATION_STROKE,
        "known-futures-to-profile-bus": ORACLE_INFORMATION_STROKE,
        "profiles-to-evaluation-routing": ARROW,
        "information-sets-to-calendar-history-profile": ARROW,
        "profile-routing-to-lightgbm-model": ARROW,
        "profile-routing-to-logistic-model": ARROW,
        "profile-routing-to-persistence-model": ARROW,
    }
    actual_routes = {
        connector.key: connector.color
        for connector in model_diagram.connectors
        if connector.key is not None
    }
    assert actual_routes == expected_routes
    connectors = {
        connector.key: connector
        for connector in model_diagram.connectors
        if connector.key is not None
    }
    assert not connectors["feature-view-to-known-futures"].dashed
    assert not connectors["known-futures-to-profile-bus"].dashed
    assert not connectors["feature-view-to-known-at-t"].dashed
    assert not connectors["known-at-t-to-profile-bus"].dashed
    assert not connectors["known-at-t-to-profile-bus"].arrow_end
    assert not connectors["known-futures-to-profile-bus"].arrow_end
    profile_boxes = {
        box.key: box
        for box in model_diagram.boxes
        if box.key.endswith("-profile")
    }
    profile_to_bus_connectors = [
        connector
        for connector in model_diagram.connectors
        if any(
            connector.points[0] == (profile.right, profile.center_y)
            for profile in profile_boxes.values()
        )
    ]
    assert len(profile_to_bus_connectors) == len(profile_boxes)
    assert not any(connector.arrow_end for connector in profile_to_bus_connectors)
    assert len(connectors["profile-routing-to-logistic-model"].points) == 2
    for route_key in (
        "profile-routing-to-lightgbm-model",
        "profile-routing-to-logistic-model",
        "profile-routing-to-persistence-model",
    ):
        route = connectors[route_key]
        assert route.arrow_end
        assert route.points[-1][0] - route.points[-2][0] >= 50
    assert {connector.width for connector in model_diagram.connectors} == {4}
    assert set(expected_routes) <= set(re.findall(r'id="([^"]+-to-[^"]+)"', model_svg))
    assert 'id="full-baseline-profile-to-lightgbm-model"' not in model_svg
    assert 'id="no-pegel-baseline-profile-to-persistence-model"' not in model_svg


def test_data_flow_diagrams_split_at_chapter_boundary() -> None:
    data_diagram = build_data_flow_diagram()
    model_diagram = build_model_flow_diagram()
    data_boxes = {box.key: box for box in data_diagram.boxes}
    model_boxes = {box.key: box for box in model_diagram.boxes}

    assert "central-hourly-base" in data_boxes
    assert "hourly-join-materialization" not in data_boxes
    assert "panel-hours" not in data_boxes
    assert "feature-view" not in data_boxes
    assert data_diagram.labels == ()
    assert data_diagram.legend == ()
    assert "model-flow-timeseries" not in model_boxes
    assert "feature-view" in model_boxes
    assert not any(key.endswith("-external") for key in model_boxes)
    assert "Shared resource-hour rows" in model_boxes["feature-view"].body


def test_data_flow_color_codes_reader_stages() -> None:
    diagram = build_data_flow_diagram()
    boxes = {box.key: box for box in diagram.boxes}

    for lane in ("outage", "geo", "smard", "hydrology", "weather", "context"):
        assert boxes[f"{lane}-source"].fill == DATA_SOURCE_FILL
        assert boxes[f"{lane}-source"].stroke == DATA_SOURCE_STROKE
        assert boxes[f"{lane}-preparation"].fill == DATA_PREPARATION_FILL
        assert boxes[f"{lane}-preparation"].stroke == DATA_PREPARATION_STROKE
        assert boxes[f"{lane}-hourly"].fill == DATA_CONTRIBUTION_FILL
        assert boxes[f"{lane}-hourly"].stroke == DATA_CONTRIBUTION_STROKE

    assert boxes["central-hourly-base"].fill == DATA_PANEL_FILL
    assert boxes["central-hourly-base"].stroke == DATA_PANEL_STROKE


def test_model_flow_color_codes_analytical_roles() -> None:
    diagram = build_model_flow_diagram()
    boxes = {box.key: box for box in diagram.boxes}

    assert boxes["feature-view"].fill == MODEL_INPUT_FILL
    assert boxes["feature-view"].stroke == MODEL_INPUT_STROKE
    assert boxes["known-at-t-information-set"].fill == PRIMARY_INFORMATION_FILL
    assert boxes["known-at-t-information-set"].stroke == PRIMARY_INFORMATION_STROKE
    assert boxes["known-futures-information-set"].fill == ORACLE_INFORMATION_FILL
    assert boxes["known-futures-information-set"].stroke == ORACLE_INFORMATION_STROKE
    assert (
        boxes["known-at-t-information-set"].y
        < boxes["feature-view"].y
        < boxes["known-futures-information-set"].y
    )
    for key in ("full-baseline-profile", "paired-baseline-profile"):
        assert boxes[key].fill == REFERENCE_PROFILE_FILL
        assert boxes[key].stroke == REFERENCE_PROFILE_STROKE
    assert boxes["no-pegel-baseline-profile"].fill == NO_PEGEL_PROFILE_FILL
    assert boxes["no-pegel-baseline-profile"].stroke == NO_PEGEL_PROFILE_STROKE
    assert boxes["smard-profile"].fill == SMARD_PROFILE_FILL
    assert boxes["smard-profile"].stroke == SMARD_PROFILE_STROKE
    assert (
        boxes["full-baseline-profile"].y
        < boxes["no-pegel-baseline-profile"].y
        < boxes["paired-baseline-profile"].y
        < boxes["smard-profile"].y
    )
    for key in ("lightgbm-model", "logistic-model", "persistence-model"):
        assert boxes[key].fill == MODEL_FILL
    assert (
        boxes["full-baseline-profile"].right
        < boxes["profile-routing"].x
        < boxes["lightgbm-model"].x
    )
    assert boxes["profile-routing"].fill == MODEL_ROUTING_FILL
    assert boxes["profile-routing"].stroke == MODEL_ROUTING_STROKE
    assert "model-specific target and profile coverage" in boxes["profile-routing"].body
    assert {
        boxes[key].stroke
        for key in ("lightgbm-model", "logistic-model", "persistence-model")
    } == {MODEL_ROUTING_STROKE}


def test_data_flow_generator_keeps_text_inside_boxes() -> None:
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    for diagram in (
        build_data_flow_diagram(),
        build_model_flow_diagram(),
        build_model_flow_portrait_diagram(),
    ):
        data_units_per_point = diagram.width / (diagram.figure_width_inches * 72)

        for box in diagram.boxes:
            title_lines, body_lines, _, _ = _box_text_layout(box)
            horizontal_padding = 20 if box.compact else 26
            available_width = box.width - 2 * horizontal_padding
            line_groups = (
                (title_lines, box.title_size, "bold"),
                (body_lines, box.body_size, "normal"),
            )
            for lines, font_size, weight in line_groups:
                font = FontProperties(family=MATPLOTLIB_FONT, weight=weight)
                for line in lines:
                    if not line:
                        continue
                    text_path = TextPath(
                        (0, 0),
                        line,
                        prop=font,
                        size=_font_points(font_size, diagram),
                    )
                    rendered_width = (
                        text_path.get_extents().width * data_units_per_point
                    )
                    assert rendered_width <= available_width, (
                        f"{box.key!r} text exceeds its box: {line!r} "
                        f"({rendered_width:.1f} > {available_width})"
                    )


def test_data_flow_generator_writes_vector_thesis_assets(tmp_path: Path) -> None:
    data_output = tmp_path / "docs" / "source_to_timeseries_flow.svg"
    model_output = tmp_path / "docs" / "modelling" / "timeseries_to_model_flow.svg"
    portrait_output = (
        tmp_path / "docs" / "modelling" / "timeseries_to_model_flow_portrait.svg"
    )
    thesis_images = tmp_path / "Thesis" / "images"

    written = write_diagram_assets(
        data_output,
        model_output,
        thesis_images_dir=thesis_images,
    )

    thesis_data_svg = thesis_images / "source_to_timeseries_flow.svg"
    thesis_data_pdf = thesis_images / "source_to_timeseries_flow.pdf"
    thesis_data_png = thesis_images / "source_to_timeseries_flow.png"
    thesis_model_svg = thesis_images / "timeseries_to_model_flow.svg"
    thesis_model_pdf = thesis_images / "timeseries_to_model_flow.pdf"
    thesis_model_png = thesis_images / "timeseries_to_model_flow.png"
    thesis_portrait_svg = thesis_images / "timeseries_to_model_flow_portrait.svg"
    thesis_portrait_pdf = thesis_images / "timeseries_to_model_flow_portrait.pdf"
    thesis_portrait_png = thesis_images / "timeseries_to_model_flow_portrait.png"
    assert written == [
        data_output,
        model_output,
        portrait_output,
        thesis_data_svg,
        thesis_data_pdf,
        thesis_data_png,
        thesis_model_svg,
        thesis_model_pdf,
        thesis_model_png,
        thesis_portrait_svg,
        thesis_portrait_pdf,
        thesis_portrait_png,
    ]
    assert thesis_data_svg.read_text(encoding="utf-8") == data_output.read_text(
        encoding="utf-8"
    )
    assert thesis_model_svg.read_text(encoding="utf-8") == model_output.read_text(
        encoding="utf-8"
    )
    assert thesis_portrait_svg.read_text(
        encoding="utf-8"
    ) == portrait_output.read_text(encoding="utf-8")
    for pdf_path in (thesis_data_pdf, thesis_model_pdf, thesis_portrait_pdf):
        pdf_bytes = pdf_path.read_bytes()
        assert pdf_bytes.startswith(b"%PDF")
        assert b"/Subtype /Image" not in pdf_bytes
    for png_path in (thesis_data_png, thesis_model_png, thesis_portrait_png):
        assert png_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_model_view_parser_ignores_sql_comments(tmp_path: Path) -> None:
    sql_file = tmp_path / "view.sql"
    sql_file.write_text(
        """
        -- FROM before the statement must not matter
        CREATE VIEW analytics.example AS SELECT
            resource_eic, -- comma, FROM ignored here
            /* FROM ignored in a block comment */
            hourly_temperature_2m AS "temperature"
        FROM analytics.source;
        """,
        encoding="utf-8",
    )

    assert extract_view_columns(sql_file, "analytics.example") == [
        "resource_eic",
        "temperature",
    ]


def test_model_view_parser_resolves_dynamic_projection_exclusions(
    tmp_path: Path,
) -> None:
    sql_file = tmp_path / "dynamic_view.sql"
    sql_file.write_text(
        r"""
        CREATE VIEW analytics.source AS
        SELECT
            "resource_eic",
            "feature",
            "smard_generation_mw",
            "pegel_relativer_rang"
        FROM analytics.base;

        DO $$
        DECLARE
            baseline_columns text;
        BEGIN
            SELECT string_agg(format('%I', attribute.attname), ', ')
            INTO baseline_columns
            FROM pg_attribute AS attribute
            WHERE attribute.attname NOT LIKE 'smard\_%' ESCAPE '\'
              AND attribute.attname NOT IN ('pegel_relativer_rang');

            EXECUTE format(
                'CREATE VIEW analytics.dynamic AS SELECT %s FROM analytics.source',
                baseline_columns
            );
        END $$;
        """,
        encoding="utf-8",
    )

    assert extract_view_columns(sql_file, "analytics.dynamic") == [
        "resource_eic",
        "feature",
    ]


def test_model_view_parser_expands_qualified_star(tmp_path: Path) -> None:
    sql_file = tmp_path / "qualified_star.sql"
    sql_file.write_text(
        """
        CREATE VIEW ml.baseline AS
        SELECT
            resource_eic,
            feature
        FROM analytics.source;

        CREATE VIEW ml.enhanced AS
        SELECT
            baseline.*,
            bridge.smard_power_plant AS resource_group_id,
            source.smard_generation_mw
        FROM ml.baseline AS baseline
        JOIN analytics.source AS source
          ON source.resource_eic = baseline.resource_eic
        JOIN analytics.bridge AS bridge
          ON bridge.resource_eic = baseline.resource_eic;
        """,
        encoding="utf-8",
    )

    assert extract_view_columns(sql_file, "ml.enhanced") == [
        "resource_eic",
        "feature",
        "resource_group_id",
        "smard_generation_mw",
    ]


def test_model_view_documents_match_current_information_sets() -> None:
    documents = {
        document.spec.view_name: document for document in collect_view_documents()
    }
    columns_by_view = {
        view_name: {column.name for column in document.columns}
        for view_name, document in documents.items()
    }
    known_at_t = columns_by_view["ml.known_at_t"]
    known_at_t_smard = columns_by_view["ml.known_at_t_smard"]
    known_futures = columns_by_view["ml.known_futures"]
    known_futures_smard = columns_by_view["ml.known_futures_smard"]
    smard_view_additions = set(SMARD_FEATURE_COLUMNS) | {"resource_group_id"}
    assert known_at_t_smard - known_at_t == smard_view_additions
    assert known_futures_smard - known_futures == smard_view_additions
    pegel_reference_columns = {
        "pegel_relativer_rang",
        "monthly_quantile_class",
        "overall_quantile_class",
    }

    assert pegel_reference_columns.isdisjoint(known_at_t)
    assert pegel_reference_columns.isdisjoint(known_futures)
    assert {"daily_sunrise", "daily_sunset"}.isdisjoint(known_at_t)
    assert {
        "psr_type",
        "nominal_power_mw",
        "asset_age_years",
        "pegel_wert_station_causal_zscore",
        "pegel_wert_delta_prev_24h",
        "pegel_wert_delta_prev_72h",
        "hours_since_last_unplanned_outage_start",
        "hours_since_last_unplanned_outage_end",
        "day_ahead_residual_load_share",
    } <= known_at_t
    assert {
        "nominal_power_mw_missing",
        "commissioned_on_missing",
    }.isdisjoint(known_at_t)
    assert "daily_weather_code" not in known_at_t
    assert "daily_weather_code" in known_futures
    assert "forecast_daily_weather_code" in known_at_t
    assert "forecast_daily_weather_code" in known_futures
    assert {"forecast_daily_sunrise", "forecast_daily_sunset"}.isdisjoint(
        known_at_t | known_futures
    )
    known_at_t_profile = feature_profile_counts(documents["ml.known_at_t"].columns)
    known_futures_profile = feature_profile_counts(
        documents["ml.known_futures"].columns
    )
    known_at_t_smard_profile = feature_profile_counts(
        documents["ml.known_at_t_smard"].columns
    )
    known_futures_smard_profile = feature_profile_counts(
        documents["ml.known_futures_smard"].columns
    )
    assert known_at_t_profile["candidate_features"] == 387
    assert known_futures_profile["candidate_features"] == 674
    assert known_at_t_smard_profile["candidate_features"] == 397
    assert known_futures_smard_profile["candidate_features"] == 684
    assert known_at_t_smard_profile["smard_features"] == 10
    assert known_futures_smard_profile["smard_features"] == 10
    assert known_at_t_smard_profile["non_feature_metadata"] == 1
    assert known_futures_smard_profile["non_feature_metadata"] == 1
    assert known_at_t_profile["forecast_lead_features"] == 162
    assert known_at_t_profile["observed_full_day_weather_features"] == 0
    assert known_at_t_profile["forward_looking_features"] == 0
    assert known_at_t_profile["later_realised_features"] == 0
    assert (
        known_futures_profile["candidate_features"]
        - known_at_t_profile["candidate_features"]
        == 287
    )
    assert (
        known_futures_smard_profile["candidate_features"]
        - known_at_t_smard_profile["candidate_features"]
        == 287
    )
    assert known_futures_profile["forecast_lead_features"] == 162
    assert known_futures_profile["observed_full_day_weather_features"] == 11
    assert known_futures_profile["forward_looking_features"] == 276
    assert known_futures_profile["later_realised_features"] == 287
    assert known_futures_smard_profile["observed_full_day_weather_features"] == 11
    assert known_futures_smard_profile["forward_looking_features"] == 276
    assert known_futures_smard_profile["later_realised_features"] == 287

    for view_name in ("ml.known_at_t_smard", "ml.known_futures_smard"):
        resource_group = next(
            column
            for column in documents[view_name].columns
            if column.name == "resource_group_id"
        )
        assert resource_group.category == "Split-group metadata"
        assert resource_group.role == "Non-feature split metadata"
        assert {
            column.category
            for column in documents[view_name].columns
            if column.name in SMARD_FEATURE_COLUMNS
        } == {"SMARD plant generation"}

    latex = build_latex(list(documents.values()))
    assert "resource\\_group\\_id is split metadata" in latex
    assert latex.count(r"\section{") == 5
    assert r"\section{Compact four-view catalogue}" in latex
    for section_title in (
        r"ml.known\_at\_t model-view columns",
        r"ml.known\_at\_t\_smard columns",
        r"ml.known\_futures model-view columns",
        r"ml.known\_futures\_smard columns",
    ):
        assert rf"\section{{{section_title}}}" in latex
    assert "release-time-unverified" in latex
    assert "historically available at timestamp t" in latex
    assert "deliberately leakage-permitting" in latex
    assert "non-operational" in latex
    assert "287 later-realised predictors" in latex
    assert "11 observed full-day weather aggregates plus 276 observed lead" in latex

    markdown = build_model_view_markdown(list(documents.values()))
    for view_name in (
        "ml.known_at_t",
        "ml.known_at_t_smard",
        "ml.known_futures",
        "ml.known_futures_smard",
    ):
        assert f"## `{view_name}`" in markdown
    assert "release-time-unverified" in markdown
    assert "historically available at timestamp t" in markdown
    assert "deliberately leakage-permitting, non-operational" in markdown
    assert "287 later-realised predictors" in markdown
    assert "11 observed full-day weather aggregates plus 276 observed lead" in markdown
    assert "time-invariant OPSD metadata contract" in markdown
    assert "leakage-safe OPSD metadata contract" not in markdown

    known_at_t_columns = {
        column.name: column for column in documents["ml.known_at_t"].columns
    }
    known_futures_columns = {
        column.name: column for column in documents["ml.known_futures"].columns
    }
    forecast_lead_description = known_at_t_columns[
        "forecast_hourly_temperature_2m_lead_168h"
    ].description
    observed_lead_description = known_futures_columns[
        "hourly_temperature_2m_lead_168h"
    ].description
    nominal_power_description = known_at_t_columns["nominal_power_mw"].description
    assert "time-invariant OPSD metadata contract" in nominal_power_description
    assert "leakage-safe" not in nominal_power_description
    assert "theoretical retrospective weather-backcast convention" in (
        forecast_lead_description
    )
    assert "issue time is intentionally ignored" in forecast_lead_description
    assert "analytics-only" not in forecast_lead_description
    assert "analytics-only" in observed_lead_description
    forecast_daily = known_at_t_columns["forecast_daily_weather_code"]
    assert forecast_daily.category == "Weather"
    assert "local date" in forecast_daily.description
    assert "issue time is intentionally ignored" in forecast_daily.description
    assert (
        "observed leads are restricted to retrospective analytics"
        in (ROLE_FAMILY_SUMMARIES["Lead variables"])
    )


def test_model_export_docs_describe_fail_closed_batch_contract() -> None:
    required_contract_fragments = (
        "four physical parquet files",
        "paired baseline is a strict",
        "same physical smard parquet",
        "necessarily use identical rows",
        "resource_group_id",
    )

    for relative_path in (
        "docs/workflow_reference.md",
        "docs/database/table_relationship.md",
    ):
        normalized_text = " ".join(
            (PROJECT_ROOT / relative_path).read_text(encoding="utf-8").split()
        ).lower()
        for fragment in required_contract_fragments:
            assert fragment in normalized_text, (
                f"{relative_path} does not document the export contract: {fragment}"
            )


def test_documentation_index_stays_concise_and_routes_operational_detail() -> None:
    index_text = (PROJECT_ROOT / "docs/README.md").read_text(encoding="utf-8")

    assert len(index_text.splitlines()) <= 150
    assert "[Workflow reference](workflow_reference.md)" in index_text
    assert "[Table relationships](database/table_relationship.md)" in index_text
    assert "[Coding guidelines](CODING_GUIDELINES.md)" in index_text
    assert "[Matching guide](matching/name_matching_guide.md)" in index_text
    assert "matching/name_matching_guide_de.md" not in index_text
    assert "[Generic model split](modelling/model_split_timeline.svg)" in index_text
    assert "outer chronological contract" in index_text


def test_relationship_contract_uses_current_database_object_names() -> None:
    relationship_text = (
        PROJECT_ROOT / "docs" / "database" / "table_relationship.md"
    ).read_text(encoding="utf-8")
    legacy_object_names = sorted(
        set(re.findall(r"\b(?:tbl|mv|v)_[A-Za-z0-9_]+\b", relationship_text))
        - {
            "mv_timeseries_features",
            "v_model_information_sets",
            "v_timeseries_history_warmup",
        }
    )

    assert legacy_object_names == []
    assert "### `analytics.timeseries`" in relationship_text
    assert relationship_text.count("### `ml.known_futures`") == 1


def test_project_tree_does_not_expand_symbolic_link(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("not part of the tree", encoding="utf-8")
    root = tmp_path / "root"
    root.mkdir()
    link = root / "linked"
    try:
        os.symlink(outside, link, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Symbolic links are unavailable in this environment: {exc}")

    tree = build_tree(root, max_depth=None)

    assert "linked@ (symbolic link; not expanded)" in tree
    assert "secret.txt" not in tree


def test_project_tree_omits_generated_dependency_directories(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    for name in (
        "tmp",
        ".tmp",
        "env",
        "venv",
        ".idea",
        "node_modules",
        ".pnpm",
        "pip-wheel-metadata",
        "example.egg-info",
    ):
        directory = root / name
        directory.mkdir()
        (directory / "generated.txt").write_text("omit", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "keep.py").write_text("", encoding="utf-8")

    tree = build_tree(root, max_depth=None)

    assert "keep.py" in tree
    assert "generated.txt" not in tree
    assert "node_modules" not in tree
    assert "example.egg-info" not in tree


def test_project_tree_omits_empty_directory_chains(tmp_path: Path) -> None:
    root = tmp_path / "root"
    empty_leaf = root / "empty_parent" / "empty_leaf"
    empty_leaf.mkdir(parents=True)
    excluded_only = root / "excluded_only" / "node_modules"
    excluded_only.mkdir(parents=True)
    (excluded_only / "generated.txt").write_text("omit", encoding="utf-8")
    (root / "data").mkdir()

    tree = build_tree(root, max_depth=None)

    assert "empty_parent" not in tree
    assert "empty_leaf" not in tree
    assert "excluded_only" not in tree
    assert "data/ (raw/source-like inputs omitted)" in tree


def test_project_tree_only_lists_tracked_graphify_documentation(
    tmp_path: Path,
) -> None:
    root = tmp_path / "root"
    graphify = root / "docs" / "graphify"
    memory = graphify / "memory"
    memory.mkdir(parents=True)
    (graphify / "README.md").write_text("public", encoding="utf-8")
    (graphify / "graph.html").write_text("public", encoding="utf-8")
    (graphify / "graph.json").write_text("generated", encoding="utf-8")
    (graphify / ".graphify_python").write_text("local", encoding="utf-8")
    (memory / "query.md").write_text("local", encoding="utf-8")

    tree = build_tree(root, max_depth=None)

    assert "README.md" in tree
    assert "graph.html" not in tree
    assert "graph.json" not in tree
    assert ".graphify_python" not in tree
    assert "memory/" not in tree
    assert "query.md" not in tree


def test_project_tree_includes_english_matching_guide(
    tmp_path: Path,
) -> None:
    matching = tmp_path / "root" / "docs" / "matching"
    matching.mkdir(parents=True)
    (matching / "name_matching_guide.md").write_text("published", encoding="utf-8")

    tree = build_tree(tmp_path / "root", max_depth=None)

    assert "name_matching_guide.md" in tree
    assert "name_matching_guide_de.md" not in tree


def test_project_structure_markdown_omits_generator_command(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()

    markdown = build_markdown(root, max_depth=None)

    assert "Generated with" not in markdown
    assert "python -m docs.scripts.generate_project_structure" not in markdown
    assert markdown.startswith("# Project Structure\n\nFull tree.")
    assert "\n```text\nroot/\n```\n" in markdown


def test_short_project_structure_lists_directories_only(tmp_path: Path) -> None:
    root = tmp_path / "root"
    package = root / "src" / "package"
    package.mkdir(parents=True)
    (root / "README.md").write_text("root", encoding="utf-8")
    (package / "module.py").write_text("", encoding="utf-8")

    markdown = build_markdown(root, max_depth=None, directories_only=True)

    assert markdown.startswith("# Short Project Structure\n\nDirectory tree only.")
    assert "src/" in markdown
    assert "package/" in markdown
    assert "README.md" not in markdown
    assert "module.py" not in markdown
    assert "```" not in markdown


def test_short_project_structure_writes_explicit_thesis_artifact(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = tmp_path / "power-plant-unavailability"
    (root / "src" / "package").mkdir(parents=True)
    output_path = tmp_path / "Thesis" / "short_project_structure.md"
    monkeypatch.setattr(
        "sys.argv",
        [
            "generate_project_structure",
            "--root",
            str(root),
            "--directories-only",
            "--output",
            "../Thesis/short_project_structure.md",
        ],
    )

    main()

    assert output_path.read_text(encoding="utf-8").startswith(
        "# Short Project Structure\n\nDirectory tree only."
    )


def test_project_structure_check_rejects_stale_document(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "root"
    root.mkdir()
    output_path = root / "project_structure.md"
    output_path.touch()
    output_path.write_text(
        build_markdown(root, max_depth=None), encoding="utf-8", newline="\n"
    )
    monkeypatch.setattr(
        "sys.argv",
        [
            "generate_project_structure",
            "--root",
            str(root),
            "--output",
            output_path.name,
            "--check",
        ],
    )

    main()

    assert capsys.readouterr().out == "Current: project_structure.md\n"

    output_path.write_text("stale\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="Out-of-date generated document"):
        main()


def test_published_project_structure_is_current() -> None:
    output_path = PROJECT_ROOT / "docs" / "project_structure.md"

    assert output_path.read_text(encoding="utf-8") == build_markdown(
        PROJECT_ROOT,
        max_depth=None,
    )


def test_catalog_contents_link_to_explicit_object_anchors() -> None:
    db_object = DbObject(
        schema="analytics",
        name="timeseries",
        object_type="MATERIALIZED VIEW",
        definition="SELECT 1;",
    )

    markdown = render_postgres_catalog(
        [db_object],
        section="test database",
        schema_filter=None,
    )

    contents_link = (
        "- [analytics.timeseries (MATERIALIZED VIEW)](#analytics-timeseries)"
    )
    anchored_heading = '<a id="analytics-timeseries"></a>\n\n## analytics.timeseries'
    assert contents_link in markdown
    assert anchored_heading in markdown
    assert markdown.index(contents_link) < markdown.index(anchored_heading)


def test_catalog_anchor_is_stable_for_names_with_spaces() -> None:
    db_object = DbObject(
        schema="Reporting Schema",
        name="Daily View",
        object_type="VIEW",
        definition="SELECT 1;",
    )

    markdown = render_postgres_catalog(
        [db_object],
        section="test database",
        schema_filter="Reporting Schema",
    )

    assert "(#reporting-schema-daily-view)" in markdown
    assert '<a id="reporting-schema-daily-view"></a>' in markdown


def test_generated_postgres_catalog_contents_anchors_resolve() -> None:
    markdown = (
        PROJECT_ROOT / "docs" / "database" / "postgres_objects_catalog.md"
    ).read_text(encoding="utf-8")
    contents = markdown.split("## Contents", maxsplit=1)[1].split(
        "<a id=", maxsplit=1
    )[0]
    contents_anchors = set(re.findall(r"\]\(#([^)]+)\)", contents))
    explicit_anchors = set(re.findall(r'<a id="([^"]+)"></a>', markdown))

    assert len(contents_anchors) == 60
    assert contents_anchors == explicit_anchors
