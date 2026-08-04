from pathlib import Path

from docs.scripts.generate_data_flow_diagram import (
    MATPLOTLIB_FONT,
    _box_text_layout,
    _font_points,
)
from docs.scripts.generate_metadata_matching_flow import (
    DEFAULT_METADATA_MATCHING_OUTPUT,
    METADATA_MATCHING_HEIGHT,
    METADATA_MATCHING_WIDTH,
    ROUTING_ANNOTATION_TEXT,
    build_metadata_matching_diagram,
    build_metadata_matching_svg,
    write_metadata_matching_assets,
)


def test_metadata_matching_svg_documents_the_consolidated_contract() -> None:
    diagram = build_metadata_matching_diagram()
    svg = build_metadata_matching_svg()
    boxes = {box.key: box for box in diagram.boxes}
    all_text = "\n".join(
        (box.title + "\n" + box.body).replace("\n", " ") for box in diagram.boxes
    )

    assert diagram.width == METADATA_MATCHING_WIDTH
    assert diagram.height == METADATA_MATCHING_HEIGHT
    assert '<svg xmlns="http://www.w3.org/2000/svg"' in svg
    assert 'role="img" aria-labelledby="title desc"' in svg
    assert DEFAULT_METADATA_MATCHING_OUTPUT.read_text(encoding="utf-8") == svg

    for key in (
        "mastr-inputs",
        "mastr-evidence",
        "mastr-control",
        "mastr-result",
        "location-inputs",
        "location-evidence",
        "location-control",
        "location-result",
        "smard-inputs",
        "smard-evidence",
        "smard-control",
        "smard-result",
        "rebuild-contract",
        "timeseries-contract",
        "model-contract",
    ):
        assert key in boxes
        assert f'id="{key}"' in svg

    for relation in (
        "entsoe.allocated_eic_codes",
        "geo.mastr_units",
        "geo.mastr_name_matches",
        "geo.resource_location_candidates",
        "geo.resource_location_reviews",
        "geo.resource_location_resolutions",
        "geo.resource_locations",
        "geo.power_plant_gauge_station_matches",
        "geo.evaluable_power_plant_gauge_station_matches",
        "smard.power_plant_blocks",
        "smard.power_plant_name_matches",
        "smard.accepted_power_plant_name_matches",
        "analytics.smard_generation_by_resource_hour",
        "analytics.timeseries",
        "analytics.timeseries_features",
    ):
        assert relation in all_text

    for contract_text in (
        "18 July audit: 1,095 proposals · 707 active · 388 unresolved",
        "minimum name score: 80",
        "priority: manual (1) > accepted MaStR (2) > OPSD (3)",
        "an unresolved higher-priority source blocks every fallback",
        "23 July snapshot: 70 resources",
        "a changed proposal makes the old decision stale and fails closed",
        "51 reviews · 41 accepted · 3,260,568 bridge rows",
        "never allocated or reinterpreted as EIC-unit generation",
        "70 resources · 6,750,240 resource-hours",
        "SMARD profiles add exactly 10 predictors",
        "paired baseline and SMARD models use identical eligible rows",
    ):
        assert contract_text in all_text

    assert "71-row SMARD evidence table preserves its reviewed proposal run" in svg
    assert "current 70-resource Geo cohort" in svg
    routing_annotations = {
        label.text: label.color
        for label in diagram.labels
        if label.text
        in {
            "accepted MaStR coordinates enter the candidate relation",
            "the SMARD proposal run starts from the evaluable Geo relation",
        }
    }
    assert len(routing_annotations) == 2
    assert set(routing_annotations.values()) == {ROUTING_ANNOTATION_TEXT}

    for removed_detail in (
        "open_meteo.historical_source_sync_state",
        "Selective Open-Meteo repair",
        "--through-timeseries-definitions",
        "metadata_name_matching_flow.svg",
    ):
        assert removed_detail not in svg


def test_metadata_matching_generator_writes_a_deterministic_svg(
    tmp_path: Path,
) -> None:
    output = tmp_path / "docs" / "matching" / "metadata_matching_flow.svg"

    written = write_metadata_matching_assets(output)

    assert written == [output]
    assert output.read_text(encoding="utf-8") == build_metadata_matching_svg()


def test_metadata_matching_generator_keeps_text_inside_boxes() -> None:
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    diagram = build_metadata_matching_diagram()
    data_units_per_point = diagram.width / (diagram.figure_width_inches * 72)

    for box in diagram.boxes:
        title_lines, body_lines, title_y, body_y = _box_text_layout(box)
        assert title_y - box.title_size >= box.y
        if body_lines:
            final_body_baseline = body_y + (len(body_lines) - 1) * box.body_size * 1.2
            assert final_body_baseline <= box.bottom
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
                rendered_width = text_path.get_extents().width * data_units_per_point
                assert rendered_width <= available_width, (
                    f"{box.key!r} text exceeds its box: {line!r} "
                    f"({rendered_width:.1f} > {available_width})"
                )
