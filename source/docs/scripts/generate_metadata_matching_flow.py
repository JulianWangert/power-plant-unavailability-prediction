"""Generate the consolidated power-plant matching contract diagram.

The default command writes the repository SVG:

    python -m docs.scripts.generate_metadata_matching_flow

Optional PDF and PNG outputs use the shared Matplotlib renderer from the
source-to-timeseries diagram generator.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from docs.scripts.generate_data_flow_diagram import (
    BLUE_FILL,
    BLUE_STROKE,
    FLOW_FIGURE_WIDTH_INCHES,
    GREEN_FILL,
    GREEN_STROKE,
    PURPLE_FILL,
    PURPLE_STROKE,
    TEAL_FILL,
    TEAL_STROKE,
    YELLOW_FILL,
    YELLOW_STROKE,
    Box,
    Connector,
    Diagram,
    LegendItem,
    TextLabel,
    render_matplotlib,
    render_svg,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
METADATA_MATCHING_FIGURE_DIR = PROJECT_ROOT / "docs" / "matching"
DEFAULT_METADATA_MATCHING_OUTPUT = (
    METADATA_MATCHING_FIGURE_DIR / "metadata_matching_flow.svg"
)
METADATA_MATCHING_WIDTH = 3600
METADATA_MATCHING_HEIGHT = 1950
REVIEW_FILL = "#fbeaec"
REVIEW_STROKE = "#c84c57"
HEADER_FILL = "#f4f4f5"
HEADER_STROKE = "#71717a"
ARROW = "#5b6875"
ROUTING_ANNOTATION_TEXT = "#00695c"


def _node(
    key: str,
    x: int,
    y: int,
    width: int,
    height: int,
    title: str,
    body: str = "",
    *,
    fill: str,
    stroke: str,
    title_size: int = 25,
    body_size: int = 19,
    wrap_chars: int = 47,
    stroke_width: int = 3,
    accessible_name: str | None = None,
) -> Box:
    """Return a centered compact diagram node."""

    return Box(
        key=key,
        x=x,
        y=y,
        width=width,
        height=height,
        title=title,
        body=body,
        fill=fill,
        stroke=stroke,
        title_size=title_size,
        body_size=body_size,
        wrap_chars=wrap_chars,
        title_align="middle",
        body_align="middle",
        compact=True,
        stroke_width=stroke_width,
        accessible_name=accessible_name,
    )


def build_metadata_matching_diagram() -> Diagram:
    """Build one submission-ready matching and metadata flow diagram."""

    headers = (
        _node(
            "inputs-header",
            60,
            165,
            760,
            65,
            "Input data",
            fill=HEADER_FILL,
            stroke=HEADER_STROKE,
            title_size=26,
        ),
        _node(
            "evidence-header",
            900,
            165,
            790,
            65,
            "Automated evidence",
            fill=HEADER_FILL,
            stroke=HEADER_STROKE,
            title_size=26,
        ),
        _node(
            "control-header",
            1770,
            165,
            750,
            65,
            "Release control",
            fill=HEADER_FILL,
            stroke=HEADER_STROKE,
            title_size=26,
        ),
        _node(
            "contract-header",
            2600,
            165,
            940,
            65,
            "Persisted / downstream contract",
            fill=HEADER_FILL,
            stroke=HEADER_STROKE,
            title_size=26,
        ),
    )

    mastr_inputs = _node(
        "mastr-inputs",
        60,
        300,
        760,
        235,
        "ENTSO-E names + MaStR units",
        (
            "entsoe.allocated_eic_codes: all 1,095 allocated EIC names\n"
            "latest available outage location, PSR type and nominal MW\n"
            "geo.mastr_units: names, location, fuel and net/gross capacity"
        ),
        fill=GREEN_FILL,
        stroke=GREEN_STROKE,
        wrap_chars=52,
    )
    mastr_evidence = _node(
        "mastr-evidence",
        900,
        300,
        790,
        235,
        "MaStR proposal and candidate rank",
        (
            "normalize long and display names; two global WRatio searches\n"
            "winning normalized name expands to all raw units with that name\n"
            "rank by confirmations, conflicts, capacity ratio, then unit ID"
        ),
        fill=YELLOW_FILL,
        stroke=YELLOW_STROKE,
        wrap_chars=55,
    )
    mastr_control = _node(
        "mastr-control",
        1770,
        300,
        750,
        235,
        "Deterministic MaStR activation",
        (
            "minimum name score: 80\n"
            "one raw unit: activate unless fuel/capacity conflicts\n"
            "duplicate name: activate only one uniquely corroborated, conflict-free top row"
        ),
        fill=YELLOW_FILL,
        stroke=YELLOW_STROKE,
        wrap_chars=49,
    )
    mastr_result = _node(
        "mastr-result",
        2600,
        300,
        940,
        235,
        "geo.mastr_name_matches",
        (
            "proposal and diagnostics are always retained\n"
            "active mastr_einheit_id is populated only when the rule passes\n"
            "18 July audit: 1,095 proposals · 707 active · 388 unresolved"
        ),
        fill=TEAL_FILL,
        stroke=TEAL_STROKE,
        wrap_chars=61,
        stroke_width=4,
    )

    location_inputs = _node(
        "location-inputs",
        60,
        655,
        760,
        245,
        "Coordinate and resource inputs",
        (
            "96 scoped ENTSO-E outage resources\n"
            "manual workbook coordinates · accepted MaStR coordinates\n"
            "all distinct OPSD coordinates for an exact plant-EIC\n"
            "OPSD plant/block identity and positive 2016 capacity"
        ),
        fill=GREEN_FILL,
        stroke=GREEN_STROKE,
        wrap_chars=51,
    )
    location_evidence = _node(
        "location-evidence",
        900,
        655,
        790,
        245,
        "geo.resource_location_candidates",
        (
            "one row per current source candidate with provenance and validity\n"
            "priority: manual (1) > accepted MaStR (2) > OPSD (3)\n"
            "multiple OPSD coordinates remain explicit candidates"
        ),
        fill=BLUE_FILL,
        stroke=BLUE_STROKE,
        wrap_chars=54,
    )
    location_control = _node(
        "location-control",
        1770,
        655,
        750,
        245,
        "Location review and resolution",
        (
            "geo.resource_location_reviews: latest accepted exact candidate\n"
            "geo.resource_location_resolutions: one valid coordinate resolves automatically\n"
            "an unresolved higher-priority source blocks every fallback"
        ),
        fill=REVIEW_FILL,
        stroke=REVIEW_STROKE,
        wrap_chars=49,
    )
    location_result = _node(
        "location-result",
        2600,
        655,
        940,
        245,
        "Canonical resource and study cohort",
        (
            "geo.resource_locations: exactly one row for each of 96 resources\n"
            "geo.power_plant_gauge_station_matches: exact Haversine rank, then station number + UUID\n"
            "geo.evaluable_power_plant_gauge_station_matches: distance < 30 km\n"
            "23 July snapshot: 70 resources"
        ),
        fill=TEAL_FILL,
        stroke=TEAL_STROKE,
        wrap_chars=61,
        stroke_width=4,
    )

    smard_inputs = _node(
        "smard-inputs",
        60,
        1030,
        760,
        245,
        "Current Geo names + SMARD plants",
        (
            "named resources from the current evaluable Geo relation\n"
            "distinct Kraftwerk values from smard.power_plant_blocks\n"
            "SMARD remains plant-level generation context"
        ),
        fill=GREEN_FILL,
        stroke=GREEN_STROKE,
        wrap_chars=51,
    )
    smard_evidence = _node(
        "smard-evidence",
        900,
        1030,
        790,
        245,
        "smard.power_plant_name_matches",
        (
            "normalize names; retain best and runner-up distinct normalized names\n"
            "store score, margin and raw-candidate count\n"
            "score ≥ 90, one candidate and margin ≥ 5 is diagnostic only"
        ),
        fill=BLUE_FILL,
        stroke=BLUE_STROKE,
        wrap_chars=54,
    )
    smard_control = _node(
        "smard-control",
        1770,
        1030,
        750,
        245,
        "Mandatory proposal-bound review",
        (
            "persist accept, reject or corrected source plant\n"
            "reviewed proposal is the proposal fingerprint\n"
            "a changed proposal makes the old decision stale and fails closed"
        ),
        fill=REVIEW_FILL,
        stroke=REVIEW_STROKE,
        wrap_chars=49,
    )
    smard_result = _node(
        "smard-result",
        2600,
        1030,
        940,
        245,
        "Accepted SMARD plant-hour context",
        (
            "smard.accepted_power_plant_name_matches: current explicit acceptances\n"
            "analytics.smard_generation_by_resource_hour: four complete quarters\n"
            "23 July snapshot: 51 reviews · 41 accepted · 3,260,568 bridge rows\n"
            "never allocated or reinterpreted as EIC-unit generation"
        ),
        fill=TEAL_FILL,
        stroke=TEAL_STROKE,
        wrap_chars=62,
        stroke_width=4,
    )

    rebuild_contract = _node(
        "rebuild-contract",
        60,
        1420,
        760,
        225,
        "Change-control boundary",
        (
            "documentation-only edits do not alter model data\n"
            "changed active mappings, coordinates, cohort rows, lifecycle, capacity, SMARD series or groups require a coordinated rebuild and affected-model retraining"
        ),
        fill=YELLOW_FILL,
        stroke=YELLOW_STROKE,
        wrap_chars=51,
    )
    timeseries_contract = _node(
        "timeseries-contract",
        900,
        1420,
        1120,
        225,
        "analytics.timeseries",
        (
            "grain: (resource_eic, timestamp)\n"
            "canonical location, station and OPSD capacity; MaStR lifecycle first, otherwise canonical OPSD lifecycle\n"
            "23 July snapshot: 70 resources · 6,750,240 resource-hours"
        ),
        fill=PURPLE_FILL,
        stroke=PURPLE_STROKE,
        wrap_chars=71,
        stroke_width=4,
    )
    model_contract = _node(
        "model-contract",
        2100,
        1420,
        1440,
        225,
        "Features and model entry views",
        (
            "analytics.timeseries_features derives SMARD lags, rolling statistics and differences\n"
            "SMARD profiles add exactly 10 predictors and use the accepted plant as non-feature resource_group_id\n"
            "paired baseline and SMARD models use identical eligible rows"
        ),
        fill=PURPLE_FILL,
        stroke=PURPLE_STROKE,
        wrap_chars=89,
        stroke_width=4,
    )

    boxes = (
        *headers,
        mastr_inputs,
        mastr_evidence,
        mastr_control,
        mastr_result,
        location_inputs,
        location_evidence,
        location_control,
        location_result,
        smard_inputs,
        smard_evidence,
        smard_control,
        smard_result,
        rebuild_contract,
        timeseries_contract,
        model_contract,
    )

    connectors = (
        Connector(((820, 418), (900, 418)), color=ARROW),
        Connector(((1690, 418), (1770, 418)), color=ARROW),
        Connector(((2520, 418), (2600, 418)), color=ARROW),
        Connector(((820, 778), (900, 778)), color=ARROW),
        Connector(((1690, 778), (1770, 778)), color=ARROW),
        Connector(((2520, 778), (2600, 778)), color=ARROW),
        Connector(((820, 1153), (900, 1153)), color=ARROW),
        Connector(((1690, 1153), (1770, 1153)), color=ARROW),
        Connector(((2520, 1153), (2600, 1153)), color=ARROW),
        Connector(
            ((3070, 535), (3070, 590), (1295, 590), (1295, 655)),
            color=TEAL_STROKE,
            width=3,
            dashed=True,
        ),
        Connector(
            ((3070, 900), (3070, 965), (440, 965), (440, 1030)),
            color=TEAL_STROKE,
            width=3,
            dashed=True,
        ),
        Connector(
            (
                (3070, 900),
                (3560, 900),
                (3560, 1360),
                (1460, 1360),
                (1460, 1420),
            ),
            color=TEAL_STROKE,
            width=4,
        ),
        Connector(
            ((3070, 1275), (3070, 1335), (1620, 1335), (1620, 1420)),
            color=TEAL_STROKE,
            width=4,
        ),
        Connector(((2020, 1533), (2100, 1533)), color=PURPLE_STROKE, width=4),
    )

    labels = (
        TextLabel(
            60,
            275,
            "A · ENTSO-E → MaStR unit identity",
            size=24,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            60,
            625,
            "B · Coordinate resolution and exact-distance cohort",
            size=24,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            60,
            1000,
            "C · Resource → reviewed SMARD plant series",
            size=24,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            60,
            1390,
            "D · Downstream data and model boundary",
            size=24,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            2220,
            575,
            "accepted MaStR coordinates enter the candidate relation",
            size=16,
            color=ROUTING_ANNOTATION_TEXT,
            weight="700",
        ),
        TextLabel(
            1745,
            950,
            "the SMARD proposal run starts from the evaluable Geo relation",
            size=16,
            color=ROUTING_ANNOTATION_TEXT,
            weight="700",
        ),
        TextLabel(
            1800,
            1688,
            (
                "Snapshot note: the 71-row SMARD evidence table preserves its reviewed proposal run; "
                "the bridge intersects accepted reviews with the current 70-resource Geo cohort."
            ),
            size=17,
            weight="700",
        ),
    )

    legend = (
        LegendItem(80, 1830, GREEN_FILL, GREEN_STROKE, "Source / input relation"),
        LegendItem(790, 1830, YELLOW_FILL, YELLOW_STROKE, "Automated decision logic"),
        LegendItem(1540, 1830, BLUE_FILL, BLUE_STROKE, "Persisted evidence"),
        LegendItem(2170, 1830, REVIEW_FILL, REVIEW_STROKE, "Manual review control"),
        LegendItem(2870, 1830, TEAL_FILL, TEAL_STROKE, "Released contract"),
    )

    return Diagram(
        title="Power-plant identity and metadata matching",
        subtitle=(
            "Exact identifiers where available; auditable proposals and fail-closed review otherwise"
        ),
        description=(
            "Consolidated diagram of the ENTSO-E-to-MaStR identity heuristic, "
            "the canonical coordinate and station contract, the mandatory proposal-bound "
            "SMARD review, and the downstream time-series and model boundary."
        ),
        boxes=boxes,
        connectors=connectors,
        labels=labels,
        legend=legend,
        width=METADATA_MATCHING_WIDTH,
        height=METADATA_MATCHING_HEIGHT,
        figure_width_inches=FLOW_FIGURE_WIDTH_INCHES,
    )


def build_metadata_matching_svg() -> str:
    """Return the accessible consolidated matching SVG document."""

    return render_svg(build_metadata_matching_diagram())


def _absolute_path(path: Path) -> Path:
    return path if path.is_absolute() else Path.cwd() / path


def write_metadata_matching_assets(
    output_path: Path,
    *,
    pdf_output: Path | None = None,
    png_output: Path | None = None,
    thesis_images_dir: Path | None = None,
) -> list[Path]:
    """Write the SVG and optional synchronized PDF/PNG assets.

    Args:
        output_path: Consolidated matching SVG output path.
        pdf_output: Optional standalone vector PDF output path.
        png_output: Optional standalone 300 dpi PNG output path.
        thesis_images_dir: Optional thesis image directory receiving matching
            SVG/PDF/PNG files.

    Returns:
        Paths written by the generator, in deterministic order.
    """

    diagram = build_metadata_matching_diagram()
    targets = [(_absolute_path(output_path), diagram)]
    if pdf_output is not None:
        targets.append((_absolute_path(pdf_output), diagram))
    if png_output is not None:
        targets.append((_absolute_path(png_output), diagram))
    if thesis_images_dir is not None:
        thesis_stem = _absolute_path(thesis_images_dir) / output_path.stem
        for suffix in (".svg", ".pdf", ".png"):
            targets.append((thesis_stem.with_suffix(suffix), diagram))

    written: list[Path] = []
    seen: set[Path] = set()
    for target, target_diagram in targets:
        resolved = target.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.suffix.lower() == ".svg":
            target.write_text(
                render_svg(target_diagram),
                encoding="utf-8",
                newline="\n",
            )
        else:
            render_matplotlib(target_diagram, target)
        written.append(target)
    return written


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Generate the consolidated power-plant matching diagram."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_METADATA_MATCHING_OUTPUT,
        help=(
            "Matching SVG path. Defaults to "
            f"{DEFAULT_METADATA_MATCHING_OUTPUT.relative_to(PROJECT_ROOT)}."
        ),
    )
    parser.add_argument(
        "--pdf-output",
        type=Path,
        help="Optional matching-diagram vector PDF path.",
    )
    parser.add_argument(
        "--png-output",
        type=Path,
        help="Optional matching-diagram 300 dpi PNG path.",
    )
    parser.add_argument(
        "--thesis-images-dir",
        type=Path,
        help="Also write matching SVG, vector PDF, and PNG thesis assets here.",
    )
    return parser.parse_args()


def main() -> None:
    """Generate the requested matching diagram assets."""

    args = parse_args()
    written = write_metadata_matching_assets(
        args.output,
        pdf_output=args.pdf_output,
        png_output=args.png_output,
        thesis_images_dir=args.thesis_images_dir,
    )
    for path in written:
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
