"""Generate the two detailed matching and source-to-model-entry pages.

The appendix diagrams expose the implemented matching decisions instead of
repeating the database inventory. Run from the repository root with:

    python -m docs.scripts.generate_data_pipeline_database_diagram \
        --thesis-images-dir ../Thesis/images
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
from functools import lru_cache
from html import escape
from math import floor
from pathlib import Path
from typing import Literal

from docs.scripts.generate_data_flow_diagram import MATPLOTLIB_FONT


DETAIL_FLOW_WIDTH = 3800
DETAIL_FLOW_HEIGHT = 1850
DETAIL_PAGE_WIDTH = 3400
DETAIL_PAGE_HEIGHT = 1900
DETAIL_FIGURE_WIDTH_INCHES = 11.7
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DETAIL_PAGE_STEMS = (
    "source_to_timeseries_flow_detailed_identity",
    "source_to_timeseries_flow_detailed_integration",
)
DEFAULT_DETAIL_OUTPUTS = tuple(
    PROJECT_ROOT / "docs" / f"{stem}.svg" for stem in DETAIL_PAGE_STEMS
)

TEXT_DARK = "#182430"
TEXT_BODY = "#2d3944"
TEXT_MUTED = "#596774"
EDGE = "#617181"
FAINT_LINE = "#dce3e8"

SOURCE_FILL = "#f3f5f7"
SOURCE_STROKE = "#687887"
AUTO_FILL = "#eaf3fb"
AUTO_STROKE = "#2f6f9f"
MATCH_FILL = "#fff3d9"
MATCH_STROKE = "#b96b00"
REVIEW_FILL = "#f3ecfb"
REVIEW_STROKE = "#7651a6"
CONTRACT_FILL = "#e5f3ef"
CONTRACT_STROKE = "#147d70"
PANEL_FILL = "#e8f1f8"
PANEL_STROKE = "#426987"
EXPORT_FILL = "#e8f5ed"
EXPORT_STROKE = "#2e7d32"
INACTIVE_FILL = "#fbeaec"
INACTIVE_STROKE = "#b94755"

NodeShape = Literal["round", "pill", "diamond", "hexagon"]


@dataclass(frozen=True)
class ProcessNode:
    """A compact process, decision, review, contract, or outcome node."""

    key: str
    x: float
    y: float
    width: float
    height: float
    title: str
    body: str = ""
    shape: NodeShape = "round"
    fill: str = AUTO_FILL
    stroke: str = AUTO_STROKE
    title_size: int = 24
    body_size: int = 19
    stroke_width: float = 3.0
    accessible_name: str | None = None

    @property
    def left(self) -> float:
        return self.x

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def top(self) -> float:
        return self.y

    @property
    def bottom(self) -> float:
        return self.y + self.height

    @property
    def center_x(self) -> float:
        return self.x + self.width / 2

    @property
    def center_y(self) -> float:
        return self.y + self.height / 2


@dataclass(frozen=True)
class FlowEdge:
    """A directed straight, elbowed, or cubic process edge."""

    key: str
    points: tuple[tuple[float, float], ...]
    color: str = EDGE
    width: float = 3.2
    dashed: bool = False
    curved: bool = False
    arrow_end: bool = True

    def __post_init__(self) -> None:
        minimum = 4 if self.curved else 2
        if len(self.points) < minimum:
            raise ValueError(f"{self.key} requires at least {minimum} points")
        if self.curved and len(self.points) != 4:
            raise ValueError(f"{self.key} cubic edges require exactly four points")


@dataclass(frozen=True)
class FlowLabel:
    """Free-standing text used for section and edge labels."""

    text: str
    x: float
    y: float
    size: int = 21
    color: str = TEXT_MUTED
    anchor: Literal["start", "middle", "end"] = "start"
    weight: Literal["400", "700"] = "400"


@dataclass(frozen=True)
class ProcessDiagram:
    """Declarative process-map definition shared by all renderers."""

    title: str
    description: str
    nodes: tuple[ProcessNode, ...]
    edges: tuple[FlowEdge, ...]
    labels: tuple[FlowLabel, ...]
    width: int = DETAIL_FLOW_WIDTH
    height: int = DETAIL_FLOW_HEIGHT
    figure_width_inches: float = DETAIL_FIGURE_WIDTH_INCHES
    title_size: int = 46
    title_y: int = 58


def _anchor(
    node: ProcessNode, side: Literal["left", "right", "top", "bottom"]
) -> tuple[float, float]:
    if side == "left":
        return node.left, node.center_y
    if side == "right":
        return node.right, node.center_y
    if side == "top":
        return node.center_x, node.top
    return node.center_x, node.bottom


def _edge(
    key: str,
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    color: str = EDGE,
    width: float = 3.2,
    dashed: bool = False,
    controls: tuple[tuple[float, float], tuple[float, float]] | None = None,
) -> FlowEdge:
    if controls is None:
        return FlowEdge(key, (start, end), color=color, width=width, dashed=dashed)
    return FlowEdge(
        key,
        (start, controls[0], controls[1], end),
        color=color,
        width=width,
        dashed=dashed,
        curved=True,
    )


def _section_label(
    number: int,
    title: str,
    y: float,
    *,
    width: float = DETAIL_FLOW_WIDTH,
) -> tuple[FlowLabel, FlowEdge]:
    label = FlowLabel(
        f"{number}  {title}",
        55,
        y,
        size=32,
        color=TEXT_DARK,
        weight="700",
    )
    line = FlowEdge(
        f"section-{number}-rule",
        ((55, y + 18), (width - 55, y + 18)),
        color=FAINT_LINE,
        width=2,
        arrow_end=False,
    )
    return label, line


def _build_detailed_data_pipeline_catalog() -> ProcessDiagram:
    """Build the complete node catalog used by the two appendix pages."""

    nodes: list[ProcessNode] = []
    edges: list[FlowEdge] = []
    labels: list[FlowLabel] = []

    def add_node(node: ProcessNode) -> ProcessNode:
        nodes.append(node)
        return node

    section_1, rule_1 = _section_label(1, "Identity and coordinate resolution", 132)
    section_2, rule_2 = _section_label(
        2, "Gauge selection and proposal-bound SMARD review", 785
    )
    section_3, rule_3 = _section_label(3, "Panel construction and model entry", 1470)
    labels.extend((section_1, section_2, section_3))
    edges.extend((rule_1, rule_2, rule_3))

    resource = add_node(
        ProcessNode(
            "entsoe-resource",
            40,
            350,
            260,
            108,
            "ENTSO-E\nresource_eic",
            "outage resource",
            shape="pill",
            fill=SOURCE_FILL,
            stroke=SOURCE_STROKE,
        )
    )

    opsd_exact = add_node(
        ProcessNode(
            "opsd-exact-plant",
            340,
            150,
            250,
            98,
            "Exact plant-EIC\njoin",
            "OPSD plant records",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
        )
    )
    opsd_plant_match = add_node(
        ProcessNode(
            "opsd-plant-match",
            620,
            138,
            220,
            122,
            "Plant match?",
            shape="diamond",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=19,
        )
    )
    opsd_plant = add_node(
        ProcessNode(
            "opsd-plant-identity",
            870,
            150,
            225,
            96,
            "Plant identity",
            "exact resource EIC",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
        )
    )
    opsd_gen_unit = add_node(
        ProcessNode(
            "opsd-single-gen-unit",
            640,
            286,
            235,
            92,
            "One gen-unit\nEIC",
            "latest outage\nmetadata",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            body_size=18,
        )
    )
    opsd_block_match = add_node(
        ProcessNode(
            "opsd-unique-block",
            920,
            274,
            225,
            120,
            "Unique OPSD\nblock?",
            shape="diamond",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=19,
        )
    )
    opsd_block = add_node(
        ProcessNode(
            "opsd-block-fallback",
            1190,
            286,
            230,
            92,
            "Block fallback",
            "restricted\nidentity path",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
            body_size=18,
        )
    )
    no_opsd = add_node(
        ProcessNode(
            "no-opsd-identity",
            1185,
            397,
            240,
            68,
            "No OPSD identity",
            shape="pill",
            fill=INACTIVE_FILL,
            stroke=INACTIVE_STROKE,
            title_size=21,
        )
    )
    opsd_contract = add_node(
        ProcessNode(
            "opsd-contract",
            1490,
            190,
            285,
            115,
            "OPSD identity +\n2016 capacity",
            "plant first; restricted\nblock fallback",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
            body_size=18,
            stroke_width=3.8,
        )
    )

    mastr_normalize = add_node(
        ProcessNode(
            "mastr-normalize",
            340,
            482,
            250,
            102,
            "Normalize long +\ndisplay names",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            title_size=20,
        )
    )
    mastr_search = add_node(
        ProcessNode(
            "mastr-search",
            630,
            482,
            240,
            102,
            "Two WRatio\nsearches",
            "higher score wins",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            body_size=18,
        )
    )
    mastr_expand = add_node(
        ProcessNode(
            "mastr-expand",
            910,
            482,
            250,
            102,
            "Expand winning\nnormalized name",
            "all raw MaStR units",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            title_size=22,
            body_size=18,
        )
    )
    mastr_context = add_node(
        ProcessNode(
            "mastr-context",
            1200,
            482,
            270,
            102,
            "Location / fuel /\ncapacity signals",
            "true / false / unavailable",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            body_size=18,
        )
    )
    mastr_rank = add_node(
        ProcessNode(
            "mastr-rank",
            1490,
            482,
            250,
            102,
            "Rank candidates",
            "corroboration / conflicts\ncapacity ratio / unit ID",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            title_size=23,
            body_size=18,
        )
    )
    mastr_policy = add_node(
        ProcessNode(
            "mastr-policy",
            1770,
            462,
            250,
            142,
            "Release rule?",
            "score >= 80\nno conflict\nunique or one\ncontext-resolved",
            shape="diamond",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            title_size=20,
            body_size=16,
        )
    )
    mastr_active = add_node(
        ProcessNode(
            "mastr-active",
            2045,
            420,
            265,
            98,
            "Active MaStR unit",
            "mastr_einheit_id\npopulated",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
            title_size=22,
            body_size=18,
        )
    )
    mastr_inactive = add_node(
        ProcessNode(
            "mastr-inactive",
            2025,
            558,
            290,
            76,
            "Proposal retained /\ninactive",
            "requires review",
            shape="pill",
            fill=INACTIVE_FILL,
            stroke=INACTIVE_STROKE,
            title_size=21,
            body_size=18,
        )
    )

    manual_coordinate = add_node(
        ProcessNode(
            "manual-coordinate",
            340,
            660,
            250,
            92,
            "Manual\ncoordinate",
            "curated workbook row",
            fill=REVIEW_FILL,
            stroke=REVIEW_STROKE,
            body_size=18,
        )
    )
    manual_provenance = add_node(
        ProcessNode(
            "manual-provenance",
            635,
            660,
            280,
            92,
            "Provenance +\nrange check",
            "evidence URLs retained",
            fill=REVIEW_FILL,
            stroke=REVIEW_STROKE,
            body_size=18,
        )
    )

    location_candidates = add_node(
        ProcessNode(
            "location-candidates",
            2360,
            390,
            300,
            136,
            "geo.resource_\nlocation_candidates",
            "manual / MaStR / OPSD\ncoordinates + provenance",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=22,
            body_size=18,
            stroke_width=3.8,
            accessible_name="geo.resource_location_candidates",
        )
    )
    coordinate_valid = add_node(
        ProcessNode(
            "coordinate-valid",
            2700,
            398,
            200,
            120,
            "Coordinates\nvalid?",
            shape="diamond",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=19,
        )
    )
    distinct_coordinate = add_node(
        ProcessNode(
            "distinct-coordinate",
            2940,
            398,
            210,
            120,
            "One distinct\ncoordinate?",
            shape="diamond",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=19,
        )
    )
    location_review = add_node(
        ProcessNode(
            "location-review",
            3170,
            210,
            300,
            118,
            "Latest accepted\nlocation review",
            "selected pair + evidence",
            shape="hexagon",
            fill=REVIEW_FILL,
            stroke=REVIEW_STROKE,
            title_size=22,
            body_size=18,
        )
    )
    review_current = add_node(
        ProcessNode(
            "review-current",
            3195,
            368,
            250,
            122,
            "Review\nmatches current\ncandidate?",
            shape="diamond",
            fill=REVIEW_FILL,
            stroke=REVIEW_STROKE,
            title_size=17,
        )
    )
    location_resolutions = add_node(
        ProcessNode(
            "location-resolutions",
            3165,
            540,
            305,
            118,
            "geo.resource_\nlocation_resolutions",
            "one fail-closed status\nper source",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
            title_size=22,
            body_size=18,
            accessible_name="geo.resource_location_resolutions",
        )
    )
    location_unresolved = add_node(
        ProcessNode(
            "location-unresolved",
            2820,
            660,
            305,
            70,
            "Unresolved /\nfallback blocked",
            shape="pill",
            fill=INACTIVE_FILL,
            stroke=INACTIVE_STROKE,
            title_size=20,
        )
    )
    resource_locations = add_node(
        ProcessNode(
            "resource-locations",
            3485,
            510,
            275,
            145,
            "geo.resource_\nlocations",
            "OPSD identity + capacity\nmanual > MaStR > OPSD\nambiguity blocks fallback",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
            title_size=26,
            body_size=18,
            stroke_width=4.2,
            accessible_name="geo.resource_locations",
        )
    )

    edges.extend(
        (
            _edge(
                "resource-to-opsd",
                _anchor(resource, "top"),
                _anchor(opsd_exact, "left"),
                color=AUTO_STROKE,
                controls=((resource.center_x, 235), (255, opsd_exact.center_y)),
            ),
            _edge(
                "opsd-exact-to-decision",
                _anchor(opsd_exact, "right"),
                _anchor(opsd_plant_match, "left"),
                color=AUTO_STROKE,
            ),
            _edge(
                "opsd-plant-yes",
                _anchor(opsd_plant_match, "right"),
                _anchor(opsd_plant, "left"),
                color=CONTRACT_STROKE,
            ),
            _edge(
                "opsd-plant-no",
                _anchor(opsd_plant_match, "bottom"),
                _anchor(opsd_gen_unit, "top"),
                color=AUTO_STROKE,
                controls=(
                    (opsd_plant_match.center_x, 275),
                    (opsd_gen_unit.center_x, 270),
                ),
            ),
            _edge(
                "opsd-gen-to-block",
                _anchor(opsd_gen_unit, "right"),
                _anchor(opsd_block_match, "left"),
                color=AUTO_STROKE,
            ),
            _edge(
                "opsd-block-yes",
                _anchor(opsd_block_match, "right"),
                _anchor(opsd_block, "left"),
                color=CONTRACT_STROKE,
            ),
            _edge(
                "opsd-block-no",
                _anchor(opsd_block_match, "bottom"),
                _anchor(no_opsd, "top"),
                color=INACTIVE_STROKE,
                dashed=True,
                controls=((opsd_block_match.center_x, 415), (no_opsd.center_x, 380)),
            ),
            _edge(
                "opsd-plant-contract",
                _anchor(opsd_plant, "right"),
                _anchor(opsd_contract, "top"),
                color=CONTRACT_STROKE,
                controls=((1240, opsd_plant.center_y), (1420, 180)),
            ),
            _edge(
                "opsd-block-contract",
                _anchor(opsd_block, "right"),
                _anchor(opsd_contract, "left"),
                color=CONTRACT_STROKE,
            ),
            _edge(
                "resource-to-mastr",
                _anchor(resource, "right"),
                _anchor(mastr_normalize, "left"),
                color=MATCH_STROKE,
            ),
            _edge(
                "mastr-normalize-search",
                _anchor(mastr_normalize, "right"),
                _anchor(mastr_search, "left"),
                color=MATCH_STROKE,
            ),
            _edge(
                "mastr-search-expand",
                _anchor(mastr_search, "right"),
                _anchor(mastr_expand, "left"),
                color=MATCH_STROKE,
            ),
            _edge(
                "mastr-expand-context",
                _anchor(mastr_expand, "right"),
                _anchor(mastr_context, "left"),
                color=MATCH_STROKE,
            ),
            _edge(
                "mastr-context-rank",
                _anchor(mastr_context, "right"),
                _anchor(mastr_rank, "left"),
                color=MATCH_STROKE,
            ),
            _edge(
                "mastr-rank-policy",
                _anchor(mastr_rank, "right"),
                _anchor(mastr_policy, "left"),
                color=MATCH_STROKE,
            ),
            _edge(
                "mastr-policy-yes",
                _anchor(mastr_policy, "right"),
                _anchor(mastr_active, "left"),
                color=CONTRACT_STROKE,
                controls=((2010, 490), (2015, mastr_active.center_y)),
            ),
            _edge(
                "mastr-policy-no",
                _anchor(mastr_policy, "bottom"),
                _anchor(mastr_inactive, "left"),
                color=INACTIVE_STROKE,
                dashed=True,
                controls=(
                    (mastr_policy.center_x, 630),
                    (1970, mastr_inactive.center_y),
                ),
            ),
            _edge(
                "resource-to-manual",
                _anchor(resource, "bottom"),
                _anchor(manual_coordinate, "left"),
                color=REVIEW_STROKE,
                controls=((resource.center_x, 610), (260, manual_coordinate.center_y)),
            ),
            _edge(
                "manual-provenance",
                _anchor(manual_coordinate, "right"),
                _anchor(manual_provenance, "left"),
                color=REVIEW_STROKE,
            ),
            _edge(
                "opsd-to-location-candidates",
                _anchor(opsd_contract, "right"),
                _anchor(location_candidates, "top"),
                color=AUTO_STROKE,
                controls=((1980, 250), (2250, 340)),
            ),
            _edge(
                "mastr-to-location-candidates",
                _anchor(mastr_active, "right"),
                _anchor(location_candidates, "left"),
                color=CONTRACT_STROKE,
            ),
            _edge(
                "manual-to-location-candidates",
                _anchor(manual_provenance, "right"),
                _anchor(location_candidates, "bottom"),
                color=REVIEW_STROKE,
                controls=((1450, 730), (2150, 650)),
            ),
            _edge(
                "candidates-valid",
                _anchor(location_candidates, "right"),
                _anchor(coordinate_valid, "left"),
                color=AUTO_STROKE,
            ),
            _edge(
                "valid-distinct",
                _anchor(coordinate_valid, "right"),
                _anchor(distinct_coordinate, "left"),
                color=AUTO_STROKE,
            ),
            _edge(
                "invalid-unresolved",
                _anchor(coordinate_valid, "bottom"),
                _anchor(location_unresolved, "top"),
                color=INACTIVE_STROKE,
                dashed=True,
                controls=(
                    (coordinate_valid.center_x, 590),
                    (location_unresolved.center_x, 610),
                ),
            ),
            _edge(
                "multiple-to-review",
                _anchor(distinct_coordinate, "top"),
                _anchor(location_review, "left"),
                color=REVIEW_STROKE,
                controls=(
                    (distinct_coordinate.center_x, 255),
                    (3090, location_review.center_y),
                ),
            ),
            _edge(
                "review-to-current",
                _anchor(location_review, "bottom"),
                _anchor(review_current, "top"),
                color=REVIEW_STROKE,
            ),
            _edge(
                "review-current-resolution",
                _anchor(review_current, "bottom"),
                _anchor(location_resolutions, "top"),
                color=CONTRACT_STROKE,
            ),
            _edge(
                "review-stale-unresolved",
                _anchor(review_current, "left"),
                _anchor(location_unresolved, "right"),
                color=INACTIVE_STROKE,
                dashed=True,
                controls=(
                    (3060, review_current.center_y),
                    (3150, location_unresolved.center_y),
                ),
            ),
            _edge(
                "unique-resolution",
                _anchor(distinct_coordinate, "bottom"),
                _anchor(location_resolutions, "left"),
                color=CONTRACT_STROKE,
                controls=(
                    (distinct_coordinate.center_x, 580),
                    (3070, location_resolutions.center_y),
                ),
            ),
            _edge(
                "resolution-resource",
                _anchor(location_resolutions, "right"),
                _anchor(resource_locations, "left"),
                color=CONTRACT_STROKE,
                width=4.0,
            ),
        )
    )

    labels.extend(
        (
            FlowLabel("yes", 836, 170, color=CONTRACT_STROKE),
            FlowLabel("no", 714, 278, color=AUTO_STROKE),
            FlowLabel("yes", 1154, 300, color=CONTRACT_STROKE),
            FlowLabel("no", 1080, 425, color=INACTIVE_STROKE),
            FlowLabel("yes", 2010, 450, color=CONTRACT_STROKE),
            FlowLabel("no", 1915, 624, color=INACTIVE_STROKE),
            FlowLabel("valid", 2902, 430, color=AUTO_STROKE),
            FlowLabel("invalid", 2745, 600, color=INACTIVE_STROKE),
            FlowLabel("unique", 3030, 572, color=CONTRACT_STROKE),
            FlowLabel("multiple", 2990, 260, color=REVIEW_STROKE),
            FlowLabel("current", 3370, 518, color=CONTRACT_STROKE),
            FlowLabel("stale", 3055, 592, color=INACTIVE_STROKE),
        )
    )

    eligible_stations = add_node(
        ProcessNode(
            "eligible-stations",
            3450,
            830,
            305,
            100,
            "Eligible Pegel\nstations",
            "sufficient 15-min W history",
            fill=SOURCE_FILL,
            stroke=SOURCE_STROKE,
            body_size=18,
        )
    )
    pair_coordinates = add_node(
        ProcessNode(
            "pair-coordinates-stations",
            3085,
            830,
            315,
            108,
            "Pair plant\ncoordinates with\neligible stations",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
        )
    )
    haversine = add_node(
        ProcessNode(
            "haversine",
            2740,
            830,
            290,
            108,
            "Exact Haversine\ndistance",
            "all eligible stations",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=23,
            body_size=18,
        )
    )
    station_sort = add_node(
        ProcessNode(
            "station-sort",
            2385,
            830,
            300,
            108,
            "Stable station\nrank",
            "distance / station no. / UUID",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            body_size=18,
        )
    )
    nearest_station = add_node(
        ProcessNode(
            "nearest-station",
            2075,
            830,
            250,
            104,
            "Nearest station",
            "exact first row",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
            title_size=23,
            body_size=18,
        )
    )
    distance_threshold = add_node(
        ProcessNode(
            "distance-threshold",
            1785,
            820,
            220,
            124,
            "Distance\n< 30 km?",
            shape="diamond",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=24,
        )
    )
    evaluable_cohort = add_node(
        ProcessNode(
            "evaluable-cohort",
            1400,
            805,
            330,
            140,
            "Evaluable plant-gauge\ncohort",
            "geo.evaluable_power_plant_\ngauge_station_matches",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
            title_size=22,
            body_size=18,
            stroke_width=4.0,
            accessible_name="geo.evaluable_power_plant_gauge_station_matches",
        )
    )
    cohort_excluded = add_node(
        ProcessNode(
            "cohort-excluded",
            1770,
            970,
            270,
            70,
            "Excluded from\nstrict cohort",
            shape="pill",
            fill=INACTIVE_FILL,
            stroke=INACTIVE_STROKE,
            title_size=20,
        )
    )

    smard_source = add_node(
        ProcessNode(
            "smard-source",
            1430,
            1035,
            300,
            75,
            "SMARD plant names\n+ blocks",
            shape="pill",
            fill=SOURCE_FILL,
            stroke=SOURCE_STROKE,
            title_size=20,
        )
    )
    smard_normalize = add_node(
        ProcessNode(
            "smard-normalize",
            1070,
            1080,
            300,
            100,
            "Normalize resource\n+ plant names",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
        )
    )
    smard_search = add_node(
        ProcessNode(
            "smard-search",
            735,
            1080,
            275,
            100,
            "Global WRatio\nsearch",
            "best + runner-up",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            title_size=22,
            body_size=18,
        )
    )
    smard_diagnostics = add_node(
        ProcessNode(
            "smard-diagnostics",
            405,
            1075,
            275,
            110,
            "Ambiguity\ndiagnostics",
            "score margin + raw\ncandidate count",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            title_size=22,
            body_size=18,
        )
    )
    smard_review = add_node(
        ProcessNode(
            "smard-review",
            55,
            1060,
            295,
            130,
            "Proposal-bound\nmanual review",
            "exact proposed\nraw name",
            shape="hexagon",
            fill=REVIEW_FILL,
            stroke=REVIEW_STROKE,
            title_size=20,
            body_size=18,
        )
    )
    smard_decision = add_node(
        ProcessNode(
            "smard-decision",
            85,
            1230,
            235,
            122,
            "Accept /\ncorrect /\nreject?",
            shape="diamond",
            fill=REVIEW_FILL,
            stroke=REVIEW_STROKE,
            title_size=18,
        )
    )
    smard_accepted = add_node(
        ProcessNode(
            "smard-accepted",
            380,
            1234,
            330,
            112,
            "smard.accepted_\npower_plant_name_\nmatches",
            "current proposal fingerprint",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
            title_size=20,
            body_size=18,
            accessible_name="smard.accepted_power_plant_name_matches",
        )
    )
    smard_inactive = add_node(
        ProcessNode(
            "smard-inactive",
            50,
            1370,
            285,
            68,
            "Rejected or\nstale review",
            shape="pill",
            fill=INACTIVE_FILL,
            stroke=INACTIVE_STROKE,
            title_size=20,
        )
    )
    smard_aggregate = add_node(
        ProcessNode(
            "smard-aggregate",
            765,
            1234,
            300,
            112,
            "Plant-quarter\naggregate",
            "four complete quarters / hour",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            body_size=18,
        )
    )
    smard_hour = add_node(
        ProcessNode(
            "smard-hour",
            1120,
            1225,
            365,
            130,
            "analytics.smard_\ngeneration_by_\nresource_hour",
            "accepted plant-level context",
            fill=CONTRACT_FILL,
            stroke=CONTRACT_STROKE,
            title_size=20,
            body_size=18,
            stroke_width=4.0,
            accessible_name="analytics.smard_generation_by_resource_hour",
        )
    )

    edges.extend(
        (
            _edge(
                "resource-location-to-pair",
                _anchor(resource_locations, "bottom"),
                _anchor(pair_coordinates, "top"),
                color=CONTRACT_STROKE,
                controls=(
                    (resource_locations.center_x, 760),
                    (pair_coordinates.center_x, 760),
                ),
            ),
            _edge(
                "stations-to-pair",
                _anchor(eligible_stations, "left"),
                _anchor(pair_coordinates, "right"),
                color=SOURCE_STROKE,
            ),
            _edge(
                "pair-haversine",
                _anchor(pair_coordinates, "left"),
                _anchor(haversine, "right"),
                color=AUTO_STROKE,
            ),
            _edge(
                "haversine-sort",
                _anchor(haversine, "left"),
                _anchor(station_sort, "right"),
                color=AUTO_STROKE,
            ),
            _edge(
                "sort-nearest",
                _anchor(station_sort, "left"),
                _anchor(nearest_station, "right"),
                color=AUTO_STROKE,
            ),
            _edge(
                "nearest-threshold",
                _anchor(nearest_station, "left"),
                _anchor(distance_threshold, "right"),
                color=AUTO_STROKE,
            ),
            _edge(
                "threshold-yes",
                _anchor(distance_threshold, "left"),
                _anchor(evaluable_cohort, "right"),
                color=CONTRACT_STROKE,
            ),
            _edge(
                "threshold-no",
                _anchor(distance_threshold, "bottom"),
                _anchor(cohort_excluded, "top"),
                color=INACTIVE_STROKE,
                dashed=True,
            ),
            _edge(
                "cohort-to-smard-normalize",
                _anchor(evaluable_cohort, "bottom"),
                _anchor(smard_normalize, "right"),
                color=MATCH_STROKE,
                controls=(
                    (evaluable_cohort.center_x, 1045),
                    (1420, smard_normalize.center_y),
                ),
            ),
            _edge(
                "smard-source-normalize",
                _anchor(smard_source, "left"),
                _anchor(smard_normalize, "right"),
                color=SOURCE_STROKE,
            ),
            _edge(
                "smard-normalize-search",
                _anchor(smard_normalize, "left"),
                _anchor(smard_search, "right"),
                color=MATCH_STROKE,
            ),
            _edge(
                "smard-search-diagnostics",
                _anchor(smard_search, "left"),
                _anchor(smard_diagnostics, "right"),
                color=MATCH_STROKE,
            ),
            _edge(
                "smard-diagnostics-review",
                _anchor(smard_diagnostics, "left"),
                _anchor(smard_review, "right"),
                color=REVIEW_STROKE,
            ),
            _edge(
                "smard-review-decision",
                _anchor(smard_review, "bottom"),
                _anchor(smard_decision, "top"),
                color=REVIEW_STROKE,
            ),
            _edge(
                "smard-decision-accepted",
                _anchor(smard_decision, "right"),
                _anchor(smard_accepted, "left"),
                color=CONTRACT_STROKE,
            ),
            _edge(
                "smard-decision-inactive",
                _anchor(smard_decision, "bottom"),
                _anchor(smard_inactive, "top"),
                color=INACTIVE_STROKE,
                dashed=True,
                controls=(
                    (smard_decision.center_x, 1370),
                    (smard_inactive.center_x, 1350),
                ),
            ),
            _edge(
                "smard-accepted-aggregate",
                _anchor(smard_accepted, "right"),
                _anchor(smard_aggregate, "left"),
                color=CONTRACT_STROKE,
            ),
            _edge(
                "smard-aggregate-hour",
                _anchor(smard_aggregate, "right"),
                _anchor(smard_hour, "left"),
                color=CONTRACT_STROKE,
            ),
        )
    )
    labels.extend(
        (
            FlowLabel("yes", 1740, 850, color=CONTRACT_STROKE, anchor="end"),
            FlowLabel("no", 1855, 965, color=INACTIVE_STROKE),
            FlowLabel("accept / correct", 330, 1260, color=CONTRACT_STROKE),
            FlowLabel("reject / proposal changed", 72, 1362, color=INACTIVE_STROKE),
        )
    )

    source_outage = add_node(
        ProcessNode(
            "source-outage-state",
            45,
            1530,
            190,
            68,
            "Outage state",
            shape="pill",
            fill=SOURCE_FILL,
            stroke=SOURCE_STROKE,
            title_size=22,
        )
    )
    source_water = add_node(
        ProcessNode(
            "source-water-history",
            250,
            1530,
            190,
            68,
            "Water history",
            shape="pill",
            fill=SOURCE_FILL,
            stroke=SOURCE_STROKE,
            title_size=20,
        )
    )
    source_weather = add_node(
        ProcessNode(
            "source-weather",
            455,
            1530,
            190,
            68,
            "Weather",
            shape="pill",
            fill=SOURCE_FILL,
            stroke=SOURCE_STROKE,
            title_size=22,
        )
    )
    source_system = add_node(
        ProcessNode(
            "source-system",
            660,
            1530,
            245,
            68,
            "System / market /\ncalendar",
            shape="pill",
            fill=SOURCE_FILL,
            stroke=SOURCE_STROKE,
            title_size=18,
        )
    )
    source_audit = add_node(
        ProcessNode(
            "source-audit",
            940,
            1620,
            290,
            108,
            "Read-only\nsource audit",
            "reject stale /\nincomplete inputs",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            body_size=18,
        )
    )
    history_warmup = add_node(
        ProcessNode(
            "history-warmup",
            1270,
            1620,
            255,
            108,
            "History warm-up",
            "timeseries_history_\nwarmup",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=23,
            body_size=18,
        )
    )
    timeseries = add_node(
        ProcessNode(
            "timeseries",
            1565,
            1610,
            300,
            125,
            "analytics.timeseries",
            "central resource-hour panel",
            fill=PANEL_FILL,
            stroke=PANEL_STROKE,
            title_size=23,
            body_size=19,
            stroke_width=4.2,
        )
    )
    timeseries_features = add_node(
        ProcessNode(
            "timeseries-features",
            1905,
            1610,
            320,
            125,
            "analytics.timeseries_\nfeatures",
            "shared feature +\ntarget superset",
            fill=PANEL_FILL,
            stroke=PANEL_STROKE,
            title_size=23,
            body_size=18,
            stroke_width=4.0,
            accessible_name="analytics.timeseries_features",
        )
    )
    known_at_t = add_node(
        ProcessNode(
            "known-at-t",
            2270,
            1530,
            285,
            100,
            "ml.known_at_t",
            "baseline + SMARD view",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=22,
            body_size=18,
        )
    )
    known_futures = add_node(
        ProcessNode(
            "known-futures",
            2270,
            1680,
            285,
            100,
            "ml.known_futures",
            "baseline + SMARD view",
            fill=MATCH_FILL,
            stroke=MATCH_STROKE,
            title_size=22,
            body_size=18,
        )
    )
    export_validation = add_node(
        ProcessNode(
            "export-validation",
            2620,
            1610,
            280,
            125,
            "Validate\nmodel views",
            "schema / rows / targets",
            fill=REVIEW_FILL,
            stroke=REVIEW_STROKE,
            title_size=22,
            body_size=18,
        )
    )
    export_stage = add_node(
        ProcessNode(
            "export-stage",
            2945,
            1620,
            235,
            108,
            "Stage four\nfiles",
            "atomic batch",
            fill=AUTO_FILL,
            stroke=AUTO_STROKE,
            title_size=22,
            body_size=18,
        )
    )
    parquet_export = add_node(
        ProcessNode(
            "parquet-export",
            3225,
            1598,
            355,
            145,
            "Manifest-last\nParquet publish",
            "known_at_t(.smard)\nknown_futures(.smard)",
            fill=EXPORT_FILL,
            stroke=EXPORT_STROKE,
            body_size=20,
            stroke_width=4.2,
        )
    )

    for source in (source_outage, source_water, source_weather, source_system):
        edges.append(
            _edge(
                f"{source.key}-audit",
                _anchor(source, "bottom"),
                _anchor(source_audit, "left"),
                color=SOURCE_STROKE,
                width=2.5,
                controls=((source.center_x, 1660), (850, source_audit.center_y)),
            )
        )
    edges.extend(
        (
            _edge(
                "smard-hour-audit",
                _anchor(smard_hour, "bottom"),
                _anchor(source_audit, "top"),
                color=CONTRACT_STROKE,
                controls=((smard_hour.center_x, 1490), (source_audit.center_x, 1495)),
            ),
            _edge(
                "audit-warmup",
                _anchor(source_audit, "right"),
                _anchor(history_warmup, "left"),
                color=EDGE,
            ),
            _edge(
                "warmup-timeseries",
                _anchor(history_warmup, "right"),
                _anchor(timeseries, "left"),
                color=PANEL_STROKE,
            ),
            _edge(
                "timeseries-features",
                _anchor(timeseries, "right"),
                _anchor(timeseries_features, "left"),
                color=PANEL_STROKE,
                width=4.0,
            ),
            _edge(
                "features-known-at-t",
                _anchor(timeseries_features, "right"),
                _anchor(known_at_t, "left"),
                color=AUTO_STROKE,
                controls=(
                    (2240, timeseries_features.center_y),
                    (2240, known_at_t.center_y),
                ),
            ),
            _edge(
                "features-known-futures",
                _anchor(timeseries_features, "right"),
                _anchor(known_futures, "left"),
                color=MATCH_STROKE,
                controls=(
                    (2240, timeseries_features.center_y),
                    (2240, known_futures.center_y),
                ),
            ),
            _edge(
                "known-at-t-validation",
                _anchor(known_at_t, "right"),
                _anchor(export_validation, "left"),
                color=AUTO_STROKE,
                controls=(
                    (2580, known_at_t.center_y),
                    (2580, export_validation.center_y),
                ),
            ),
            _edge(
                "known-futures-validation",
                _anchor(known_futures, "right"),
                _anchor(export_validation, "left"),
                color=MATCH_STROKE,
                controls=(
                    (2580, known_futures.center_y),
                    (2580, export_validation.center_y),
                ),
            ),
            _edge(
                "validation-stage",
                _anchor(export_validation, "right"),
                _anchor(export_stage, "left"),
                color=EXPORT_STROKE,
            ),
            _edge(
                "stage-export",
                _anchor(export_stage, "right"),
                _anchor(parquet_export, "left"),
                color=EXPORT_STROKE,
                width=4.0,
            ),
        )
    )

    return ProcessDiagram(
        title="Matching and integration steps from source identity to model entry",
        description=(
            "A three-part process map. ENTSO-E resources branch through deterministic "
            "OPSD identity matching, contextual MaStR name matching, manual coordinate "
            "evidence, fail-closed location review, exact Haversine gauge selection and "
            "proposal-bound SMARD review. Accepted contracts then enter the central "
            "resource-hour panel, feature relation, four model views and atomic Parquet export."
        ),
        nodes=tuple(nodes),
        edges=tuple(edges),
        labels=tuple(labels),
    )


def _port(
    node: ProcessNode,
    side: Literal["left", "right", "top", "bottom"],
    fraction: float = 0.5,
) -> tuple[float, float]:
    """Return a connection port at a fractional position on a node side."""

    if not 0 <= fraction <= 1:
        raise ValueError(f"Port fraction must be within [0, 1], got {fraction}")
    if side == "left":
        return node.left, node.top + node.height * fraction
    if side == "right":
        return node.right, node.top + node.height * fraction
    if side == "top":
        return node.left + node.width * fraction, node.top
    return node.left + node.width * fraction, node.bottom


def _orthogonal_edge(
    key: str,
    start: tuple[float, float],
    end: tuple[float, float],
    *,
    via: tuple[tuple[float, float], ...] = (),
    color: str = EDGE,
    width: float = 3.2,
    dashed: bool = False,
    arrow_end: bool = True,
) -> FlowEdge:
    """Build an axis-aligned edge and reject accidental diagonal segments."""

    points: list[tuple[float, float]] = []
    for point in (start, *via, end):
        if not points or point != points[-1]:
            points.append(point)
    if len(points) < 2:
        raise ValueError(f"{key} requires two distinct points")
    for first, second in zip(points, points[1:], strict=False):
        if first[0] != second[0] and first[1] != second[1]:
            raise ValueError(f"{key} contains a diagonal segment: {first} -> {second}")
    return FlowEdge(
        key,
        tuple(points),
        color=color,
        width=width,
        dashed=dashed,
        arrow_end=arrow_end,
    )


def _placed_node(
    catalog: dict[str, ProcessNode],
    key: str,
    x: float,
    y: float,
    width: float,
    height: float,
    *,
    output_key: str | None = None,
    title: str | None = None,
    body: str | None = None,
    title_size: int | None = None,
    body_size: int | None = None,
) -> ProcessNode:
    """Copy a catalog node into a page-specific, readable position."""

    source = catalog[key]
    return replace(
        source,
        key=output_key or source.key,
        x=x,
        y=y,
        width=width,
        height=height,
        title=source.title if title is None else title,
        body=source.body if body is None else body,
        title_size=title_size or max(source.title_size, 25),
        body_size=body_size or max(source.body_size, 20),
    )


def _portal_node(
    key: str,
    x: float,
    y: float,
    width: float,
    height: float,
    title: str,
    body: str = "",
    *,
    fill: str = SOURCE_FILL,
    stroke: str = SOURCE_STROKE,
    shape: NodeShape = "pill",
    title_size: int = 24,
    body_size: int = 20,
) -> ProcessNode:
    """Create a page-local continuation or convergence node."""

    return ProcessNode(
        key,
        x,
        y,
        width,
        height,
        title,
        body,
        shape=shape,
        fill=fill,
        stroke=stroke,
        title_size=title_size,
        body_size=body_size,
    )


def _add_legend(
    nodes: list[ProcessNode],
    edges: list[FlowEdge],
    labels: list[FlowLabel],
    *,
    x: float,
    y: float,
    columns: int,
    column_width: float,
    title: str = "Legend",
) -> None:
    """Add a compact, unboxed key for shapes, colours, and path styles."""

    if columns not in {2, 4}:
        raise ValueError("Legend supports two or four columns")

    shape_items: tuple[tuple[str, str, NodeShape, str, str, float, float], ...] = (
        (
            "step",
            "step / data state",
            "round",
            AUTO_FILL,
            AUTO_STROKE,
            54,
            34,
        ),
        (
            "decision",
            "decision",
            "diamond",
            AUTO_FILL,
            AUTO_STROKE,
            58,
            42,
        ),
        (
            "review",
            "manual review",
            "hexagon",
            REVIEW_FILL,
            REVIEW_STROKE,
            60,
            36,
        ),
        (
            "terminal",
            "input / outcome",
            "pill",
            SOURCE_FILL,
            SOURCE_STROKE,
            60,
            34,
        ),
    )
    colour_items = (
        ("source", "source / input", SOURCE_FILL, SOURCE_STROKE),
        ("automatic", "automated step", AUTO_FILL, AUTO_STROKE),
        ("matching", "matching / scoring", MATCH_FILL, MATCH_STROKE),
        ("review", "manual review", REVIEW_FILL, REVIEW_STROKE),
        ("accepted", "accepted / current", CONTRACT_FILL, CONTRACT_STROKE),
        ("table", "data / model table", PANEL_FILL, PANEL_STROKE),
        ("blocked", "blocked / stale", INACTIVE_FILL, INACTIVE_STROKE),
        ("export", "published output", EXPORT_FILL, EXPORT_STROKE),
    )

    labels.append(FlowLabel(title, x, y + 25, size=23, color=TEXT_DARK, weight="700"))
    labels.append(
        FlowLabel("Shapes", x, y + 60, size=18, color=TEXT_DARK, weight="700")
    )

    shape_top = y + 76
    shape_row_height = 58
    for index, (key, text, shape, fill, stroke, width, height) in enumerate(
        shape_items
    ):
        row, column = divmod(index, columns)
        item_x = x + column * column_width
        item_y = shape_top + row * shape_row_height
        nodes.append(
            ProcessNode(
                f"legend-{key}",
                item_x,
                item_y + (42 - height) / 2,
                width,
                height,
                "",
                shape=shape,
                fill=fill,
                stroke=stroke,
                stroke_width=2.2,
                accessible_name=text,
            )
        )
        labels.append(
            FlowLabel(
                text,
                item_x + 72,
                item_y + 29,
                size=17,
                color=TEXT_BODY,
            )
        )

    shape_rows = (len(shape_items) + columns - 1) // columns
    colour_heading_y = shape_top + shape_rows * shape_row_height + 22
    labels.append(
        FlowLabel(
            "Colours",
            x,
            colour_heading_y,
            size=18,
            color=TEXT_DARK,
            weight="700",
        )
    )
    colour_top = colour_heading_y + 15
    colour_row_height = 45
    for index, (key, text, fill, stroke) in enumerate(colour_items):
        row, column = divmod(index, columns)
        item_x = x + column * column_width
        item_y = colour_top + row * colour_row_height
        nodes.append(
            ProcessNode(
                f"legend-colour-{key}",
                item_x,
                item_y,
                32,
                23,
                "",
                fill=fill,
                stroke=stroke,
                stroke_width=2.2,
                accessible_name=text,
            )
        )
        labels.append(
            FlowLabel(
                text,
                item_x + 45,
                item_y + 19,
                size=17,
                color=TEXT_BODY,
            )
        )

    colour_rows = (len(colour_items) + columns - 1) // columns
    path_heading_y = colour_top + colour_rows * colour_row_height + 20
    labels.append(
        FlowLabel(
            "Paths",
            x,
            path_heading_y,
            size=18,
            color=TEXT_DARK,
            weight="700",
        )
    )
    path_y = path_heading_y + 20
    edges.extend(
        (
            _orthogonal_edge(
                "legend-active-path",
                (x, path_y),
                (x + 64, path_y),
                color=EDGE,
                width=2.8,
            ),
            _orthogonal_edge(
                "legend-blocked-path",
                (x + column_width, path_y),
                (x + column_width + 64, path_y),
                color=INACTIVE_STROKE,
                width=2.8,
                dashed=True,
            ),
        )
    )
    labels.extend(
        (
            FlowLabel(
                "active path",
                x + 82,
                path_y + 6,
                size=17,
                color=TEXT_BODY,
            ),
            FlowLabel(
                "rejected or stale",
                x + column_width + 82,
                path_y + 6,
                size=17,
                color=TEXT_BODY,
            ),
        )
    )


def _identity_coordinate_page(catalog: dict[str, ProcessNode]) -> ProcessDiagram:
    """Build appendix page one: identity matching and coordinate resolution."""

    nodes: list[ProcessNode] = []
    edges: list[FlowEdge] = []
    labels: list[FlowLabel] = []

    for number, title, y in (
        (1, "Match the outage resource to OPSD", 120),
        (2, "Match the resource name to MaStR", 685),
        (3, "Select one coordinate source", 1100),
    ):
        label, rule = _section_label(number, title, y, width=DETAIL_PAGE_WIDTH)
        labels.append(label)
        edges.append(rule)

    resource = _placed_node(
        catalog,
        "entsoe-resource",
        55,
        197.5,
        240,
        100,
        title="ENTSO-E",
        body="outage resource\nresource_eic",
    )
    opsd_exact = _placed_node(
        catalog,
        "opsd-exact-plant",
        355,
        200,
        250,
        95,
        title="Match plant EIC",
        body="exact OPSD match",
    )
    opsd_plant_match = _placed_node(
        catalog, "opsd-plant-match", 645, 185, 260, 125, title_size=23
    )
    opsd_plant = _placed_node(
        catalog,
        "opsd-plant-identity",
        945,
        200,
        240,
        95,
        title="Plant identity",
        body="exact resource EIC",
    )
    opsd_gen_unit = _placed_node(
        catalog,
        "opsd-single-gen-unit",
        660,
        372.5,
        230,
        100,
        title="Select one\nunit EIC",
        body="latest metadata",
    )
    opsd_block_match = _placed_node(
        catalog, "opsd-unique-block", 932.5, 360, 270, 125, title_size=23
    )
    opsd_block = _placed_node(
        catalog,
        "opsd-block-fallback",
        1240,
        375,
        230,
        95,
        title="Block match",
        body="restricted fallback",
    )
    no_opsd = _placed_node(
        catalog,
        "no-opsd-identity",
        932.5,
        515,
        270,
        70,
        title="No OPSD match",
        body="",
        title_size=24,
    )
    opsd_contract = _placed_node(
        catalog,
        "opsd-contract",
        1550,
        360,
        310,
        125,
        title="Resolved OPSD\nidentity",
        body="plant first; block fallback\n2016 capacity",
    )
    nodes.extend(
        (
            resource,
            opsd_exact,
            opsd_plant_match,
            opsd_plant,
            opsd_gen_unit,
            opsd_block_match,
            opsd_block,
            no_opsd,
            opsd_contract,
        )
    )

    edges.extend(
        (
            _orthogonal_edge(
                "resource-to-opsd",
                _anchor(resource, "right"),
                _anchor(opsd_exact, "left"),
                color=AUTO_STROKE,
            ),
            _orthogonal_edge(
                "opsd-exact-to-decision",
                _anchor(opsd_exact, "right"),
                _anchor(opsd_plant_match, "left"),
                color=AUTO_STROKE,
            ),
            _orthogonal_edge(
                "opsd-plant-yes",
                _anchor(opsd_plant_match, "right"),
                _anchor(opsd_plant, "left"),
                color=CONTRACT_STROKE,
            ),
            _orthogonal_edge(
                "opsd-plant-no",
                _anchor(opsd_plant_match, "bottom"),
                _anchor(opsd_gen_unit, "top"),
                color=AUTO_STROKE,
            ),
            _orthogonal_edge(
                "opsd-gen-to-block",
                _anchor(opsd_gen_unit, "right"),
                _anchor(opsd_block_match, "left"),
                color=AUTO_STROKE,
            ),
            _orthogonal_edge(
                "opsd-block-yes",
                _anchor(opsd_block_match, "right"),
                _anchor(opsd_block, "left"),
                color=CONTRACT_STROKE,
            ),
            _orthogonal_edge(
                "opsd-block-no",
                _anchor(opsd_block_match, "bottom"),
                _anchor(no_opsd, "top"),
                color=INACTIVE_STROKE,
                dashed=True,
            ),
            _orthogonal_edge(
                "opsd-plant-contract",
                _anchor(opsd_plant, "right"),
                _anchor(opsd_contract, "left"),
                via=((1495, opsd_plant.center_y), (1495, opsd_contract.center_y)),
                color=CONTRACT_STROKE,
            ),
            _orthogonal_edge(
                "opsd-block-contract",
                _anchor(opsd_block, "right"),
                _anchor(opsd_contract, "left"),
                color=CONTRACT_STROKE,
            ),
        )
    )
    labels.extend(
        (
            FlowLabel("yes", 905, 230, color=CONTRACT_STROKE),
            FlowLabel("no", 785, 345, color=AUTO_STROKE),
            FlowLabel("yes", 1195, 400, color=CONTRACT_STROKE),
            FlowLabel("no", 1075, 510, color=INACTIVE_STROKE),
        )
    )

    mastr_resource = _portal_node(
        "entsoe-resource-mastr",
        45,
        790,
        260,
        95,
        "ENTSO-E\nresource names",
        "long and display",
    )
    mastr_normalize = _placed_node(
        catalog,
        "mastr-normalize",
        345,
        785,
        270,
        105,
        title="Normalize names",
        body="long/display variants",
    )
    mastr_search = _placed_node(
        catalog,
        "mastr-search",
        665,
        785,
        245,
        105,
        title="Two WRatio\nsearches",
        body="keep higher score",
    )
    mastr_expand = _placed_node(
        catalog,
        "mastr-expand",
        960,
        785,
        280,
        105,
        title="Expand matched\nname",
        body="all raw MaStR units",
    )
    mastr_context = _placed_node(
        catalog,
        "mastr-context",
        1290,
        785,
        280,
        105,
        title="Check location,\nfuel and capacity",
        body="match, conflict or none",
    )
    mastr_rank = _placed_node(
        catalog,
        "mastr-rank",
        1620,
        785,
        280,
        105,
        title="Rank candidates",
        body="support and conflicts\ncapacity ratio and unit ID",
        body_size=18,
    )
    mastr_policy = _placed_node(
        catalog,
        "mastr-policy",
        1940,
        727.5,
        310,
        220,
        title="Candidate\naccepted?",
        body="score >= 80\nno conflict\nclear result",
        title_size=23,
        body_size=17,
    )
    mastr_active = _placed_node(
        catalog,
        "mastr-active",
        2290,
        785,
        290,
        105,
        title="Selected MaStR\nunit",
        body="mastr_einheit_id set",
    )
    mastr_inactive = _placed_node(
        catalog,
        "mastr-inactive",
        2290,
        960,
        290,
        100,
        title="Keep inactive\nproposal",
        body="manual review required",
        title_size=24,
    )
    nodes.extend(
        (
            mastr_resource,
            mastr_normalize,
            mastr_search,
            mastr_expand,
            mastr_context,
            mastr_rank,
            mastr_policy,
            mastr_active,
            mastr_inactive,
        )
    )

    mastr_chain = (
        (mastr_resource, mastr_normalize),
        (mastr_normalize, mastr_search),
        (mastr_search, mastr_expand),
        (mastr_expand, mastr_context),
        (mastr_context, mastr_rank),
        (mastr_rank, mastr_policy),
    )
    for index, (source, target) in enumerate(mastr_chain, start=1):
        edges.append(
            _orthogonal_edge(
                f"mastr-chain-{index}",
                _anchor(source, "right"),
                _anchor(target, "left"),
                color=MATCH_STROKE,
            )
        )
    edges.extend(
        (
            _orthogonal_edge(
                "mastr-policy-yes",
                _anchor(mastr_policy, "right"),
                _anchor(mastr_active, "left"),
                color=CONTRACT_STROKE,
            ),
            _orthogonal_edge(
                "mastr-policy-no",
                _anchor(mastr_policy, "bottom"),
                _anchor(mastr_inactive, "left"),
                via=((mastr_policy.center_x, mastr_inactive.center_y),),
                color=INACTIVE_STROKE,
                dashed=True,
            ),
        )
    )
    labels.extend(
        (
            FlowLabel("yes", 2260, 800, color=CONTRACT_STROKE),
            FlowLabel("no", 2120, 980, color=INACTIVE_STROKE),
        )
    )

    opsd_input = _portal_node(
        "opsd-coordinate-input",
        50,
        1220,
        280,
        95,
        "OPSD match",
        "coordinates, capacity",
        fill=CONTRACT_FILL,
        stroke=CONTRACT_STROKE,
        shape="round",
    )
    mastr_input = _portal_node(
        "mastr-coordinate-input",
        40,
        1350,
        300,
        95,
        "Selected MaStR\nunit",
        "coordinates and source",
        fill=CONTRACT_FILL,
        stroke=CONTRACT_STROKE,
        shape="round",
    )
    manual_coordinate = _placed_node(
        catalog,
        "manual-coordinate",
        45,
        1527.5,
        260,
        100,
        title="Manual\ncoordinate",
        body="curated workbook row",
        title_size=25,
    )
    manual_provenance = _placed_node(
        catalog,
        "manual-provenance",
        355,
        1527.5,
        280,
        100,
        title="Check range\nand source",
        body="evidence URLs retained",
    )
    location_candidates = _placed_node(
        catalog,
        "location-candidates",
        760,
        1325,
        330,
        145,
        title="Coordinate\ncandidates",
        body="manual, MaStR or OPSD\nwith source evidence",
    )
    coordinate_valid = _placed_node(
        catalog, "coordinate-valid", 1145, 1335, 250, 125, title_size=23
    )
    distinct_coordinate = _placed_node(
        catalog, "distinct-coordinate", 1435, 1335, 250, 125, title_size=23
    )
    location_review = _placed_node(
        catalog,
        "location-review",
        1755,
        1160,
        330,
        125,
        title="Accepted location\nreview",
        body="chosen coordinate\nand evidence",
    )
    review_current = _placed_node(
        catalog,
        "review-current",
        2110,
        1160,
        310,
        125,
        title="Current\ncandidates still\nmatch?",
        body="",
        title_size=21,
    )
    location_resolutions = _placed_node(
        catalog,
        "location-resolutions",
        2500,
        1330,
        310,
        135,
        title="Resolution status",
        body="one fail-closed status\nper resource",
        title_size=24,
    )
    invalid_coordinates = _placed_node(
        catalog,
        "location-unresolved",
        1120,
        1535,
        300,
        78,
        output_key="invalid-location-candidates",
        title="Invalid coordinates /\nunresolved",
        body="",
        title_size=23,
    )
    stale_review = _placed_node(
        catalog,
        "location-unresolved",
        2500,
        1182.5,
        310,
        80,
        output_key="stale-location-review",
        title="Stale review /\nfallback blocked",
        body="",
        title_size=23,
    )
    resource_locations = _placed_node(
        catalog,
        "resource-locations",
        2870,
        1315,
        430,
        165,
        title="Canonical plant\ncoordinates",
        body="geo.resource_locations\nmanual > MaStR > OPSD\nambiguity blocks fallback",
    )
    nodes.extend(
        (
            opsd_input,
            mastr_input,
            manual_coordinate,
            manual_provenance,
            location_candidates,
            coordinate_valid,
            distinct_coordinate,
            location_review,
            review_current,
            location_resolutions,
            invalid_coordinates,
            stale_review,
            resource_locations,
        )
    )

    edges.extend(
        (
            _orthogonal_edge(
                "manual-coordinate-provenance",
                _anchor(manual_coordinate, "right"),
                _anchor(manual_provenance, "left"),
                color=REVIEW_STROKE,
            ),
            _orthogonal_edge(
                "opsd-input-candidates",
                _anchor(opsd_input, "right"),
                _port(location_candidates, "left", 0.25),
                via=(
                    (690, opsd_input.center_y),
                    (690, _port(location_candidates, "left", 0.25)[1]),
                ),
                color=CONTRACT_STROKE,
            ),
            _orthogonal_edge(
                "mastr-input-candidates",
                _anchor(mastr_input, "right"),
                _port(location_candidates, "left", 0.5),
                via=(
                    (690, mastr_input.center_y),
                    (690, _port(location_candidates, "left", 0.5)[1]),
                ),
                color=CONTRACT_STROKE,
            ),
            _orthogonal_edge(
                "manual-input-candidates",
                _anchor(manual_provenance, "right"),
                _port(location_candidates, "left", 0.75),
                via=(
                    (690, manual_provenance.center_y),
                    (690, _port(location_candidates, "left", 0.75)[1]),
                ),
                color=REVIEW_STROKE,
            ),
            _orthogonal_edge(
                "candidates-valid",
                _anchor(location_candidates, "right"),
                _anchor(coordinate_valid, "left"),
                color=AUTO_STROKE,
            ),
            _orthogonal_edge(
                "valid-distinct",
                _anchor(coordinate_valid, "right"),
                _anchor(distinct_coordinate, "left"),
                color=AUTO_STROKE,
            ),
            _orthogonal_edge(
                "invalid-unresolved",
                _anchor(coordinate_valid, "bottom"),
                _anchor(invalid_coordinates, "top"),
                color=INACTIVE_STROKE,
                dashed=True,
            ),
            _orthogonal_edge(
                "multiple-to-review",
                _anchor(distinct_coordinate, "top"),
                _anchor(location_review, "left"),
                via=((distinct_coordinate.center_x, location_review.center_y),),
                color=REVIEW_STROKE,
            ),
            _orthogonal_edge(
                "review-to-current",
                _anchor(location_review, "right"),
                _anchor(review_current, "left"),
                color=REVIEW_STROKE,
            ),
            _orthogonal_edge(
                "review-current-resolution",
                _anchor(review_current, "bottom"),
                _anchor(location_resolutions, "left"),
                via=((review_current.center_x, location_resolutions.center_y),),
                color=CONTRACT_STROKE,
            ),
            _orthogonal_edge(
                "review-stale-unresolved",
                _anchor(review_current, "right"),
                _anchor(stale_review, "left"),
                color=INACTIVE_STROKE,
                dashed=True,
            ),
            _orthogonal_edge(
                "unique-resolution",
                _anchor(distinct_coordinate, "right"),
                _anchor(location_resolutions, "left"),
                color=CONTRACT_STROKE,
            ),
            _orthogonal_edge(
                "resolution-resource",
                _anchor(location_resolutions, "right"),
                _anchor(resource_locations, "left"),
                color=CONTRACT_STROKE,
                width=4.0,
            ),
        )
    )
    labels.extend(
        (
            FlowLabel("valid", 1395, 1380, color=AUTO_STROKE),
            FlowLabel("invalid", 1285, 1505, color=INACTIVE_STROKE),
            FlowLabel("multiple", 1590, 1290, color=REVIEW_STROKE),
            FlowLabel("unique", 2070, 1380, color=CONTRACT_STROKE),
            FlowLabel("current", 2460, 1375, color=CONTRACT_STROKE, anchor="end"),
            FlowLabel("stale", 2435, 1208, color=INACTIVE_STROKE),
        )
    )

    _add_legend(
        nodes,
        edges,
        labels,
        x=2030,
        y=150,
        columns=4,
        column_width=315,
    )

    return ProcessDiagram(
        title="Identity and coordinate matching",
        description=(
            "Appendix process page one. Straight and orthogonal paths show exact "
            "OPSD identity, contextual MaStR candidate release and fail-closed "
            "coordinate resolution without crossing process nodes."
        ),
        nodes=tuple(nodes),
        edges=tuple(edges),
        labels=tuple(labels),
        width=DETAIL_PAGE_WIDTH,
        height=DETAIL_PAGE_HEIGHT,
        title_size=44,
    )


def _integration_model_page(catalog: dict[str, ProcessNode]) -> ProcessDiagram:
    """Build appendix page two: gauge/SMARD matching and model entry."""

    nodes: list[ProcessNode] = []
    edges: list[FlowEdge] = []
    labels: list[FlowLabel] = []

    for number, title, y in (
        (4, "Choose the nearest eligible gauge", 120),
        (5, "Review the SMARD name match", 650),
        (6, "Build and export the model tables", 1190),
    ):
        label, rule = _section_label(number, title, y, width=DETAIL_PAGE_WIDTH)
        labels.append(label)
        edges.append(rule)

    resource_locations = _placed_node(
        catalog,
        "resource-locations",
        55,
        220,
        360,
        150,
        title="Canonical plant\ncoordinates",
        body="geo.resource_locations\nresolved source priority",
    )
    pair_coordinates = _placed_node(
        catalog,
        "pair-coordinates-stations",
        500,
        235,
        320,
        120,
        title="Pair plant and\neligible gauges",
        body="",
    )
    eligible_stations = _placed_node(
        catalog,
        "eligible-stations",
        510,
        410,
        300,
        105,
        title="Eligible gauges",
        body="complete 15-minute data",
    )
    haversine = _placed_node(
        catalog,
        "haversine",
        900,
        235,
        300,
        120,
        title="Haversine distance",
        body="all eligible gauges",
    )
    station_sort = _placed_node(
        catalog,
        "station-sort",
        1250,
        235,
        320,
        120,
        title="Sort candidates",
        body="distance, station number\nand UUID",
    )
    nearest_station = _placed_node(
        catalog,
        "nearest-station",
        1620,
        240,
        260,
        110,
        title="Nearest gauge",
        body="first ranked row",
    )
    distance_threshold = _placed_node(
        catalog,
        "distance-threshold",
        1940,
        225,
        230,
        140,
        title="Within\n30 km?",
        body="",
        title_size=24,
    )
    evaluable_cohort = _placed_node(
        catalog,
        "evaluable-cohort",
        2250,
        220,
        380,
        150,
        title="Evaluable plant-gauge\ncohort",
        body="geo.evaluable_power_plant_\ngauge_station_matches",
    )
    cohort_excluded = _placed_node(
        catalog,
        "cohort-excluded",
        1930,
        425,
        250,
        80,
        title="Exclude from\nstrict cohort",
        body="",
        title_size=23,
    )
    nodes.extend(
        (
            resource_locations,
            pair_coordinates,
            eligible_stations,
            haversine,
            station_sort,
            nearest_station,
            distance_threshold,
            evaluable_cohort,
            cohort_excluded,
        )
    )

    gauge_chain = (
        (resource_locations, pair_coordinates, CONTRACT_STROKE),
        (pair_coordinates, haversine, AUTO_STROKE),
        (haversine, station_sort, AUTO_STROKE),
        (station_sort, nearest_station, AUTO_STROKE),
        (nearest_station, distance_threshold, AUTO_STROKE),
        (distance_threshold, evaluable_cohort, CONTRACT_STROKE),
    )
    for index, (source, target, color) in enumerate(gauge_chain, start=1):
        edges.append(
            _orthogonal_edge(
                f"gauge-chain-{index}",
                _anchor(source, "right"),
                _anchor(target, "left"),
                color=color,
            )
        )
    edges.extend(
        (
            _orthogonal_edge(
                "stations-to-pair",
                _anchor(eligible_stations, "top"),
                _anchor(pair_coordinates, "bottom"),
                color=SOURCE_STROKE,
            ),
            _orthogonal_edge(
                "threshold-no",
                _anchor(distance_threshold, "bottom"),
                _anchor(cohort_excluded, "top"),
                color=INACTIVE_STROKE,
                dashed=True,
            ),
        )
    )
    labels.extend(
        (
            FlowLabel("yes", 2205, 280, color=CONTRACT_STROKE),
            FlowLabel("no", 2065, 410, color=INACTIVE_STROKE),
        )
    )

    smard_cohort = _portal_node(
        "evaluable-cohort-smard-input",
        55,
        790,
        380,
        110,
        "Plant in evaluable cohort",
        "resource identity fixed",
        fill=CONTRACT_FILL,
        stroke=CONTRACT_STROKE,
        shape="round",
    )
    smard_normalize = _placed_node(
        catalog,
        "smard-normalize",
        490,
        790,
        310,
        110,
        title="Normalize names",
        body="resource and SMARD plant",
    )
    smard_source = _placed_node(
        catalog,
        "smard-source",
        490,
        970,
        310,
        80,
        title="SMARD names\nand blocks",
        body="",
        title_size=24,
    )
    smard_search = _placed_node(
        catalog,
        "smard-search",
        850,
        790,
        280,
        110,
        title="Best name match",
        body="WRatio best + runner-up",
    )
    smard_diagnostics = _placed_node(
        catalog,
        "smard-diagnostics",
        1190,
        785,
        280,
        120,
        title="Check ambiguity",
        body="score margin and\ncandidate count",
    )
    smard_review = _placed_node(
        catalog,
        "smard-review",
        1530,
        780,
        300,
        130,
        title="Manual review",
        body="bound to proposed\nraw name",
    )
    smard_decision = _placed_node(
        catalog, "smard-decision", 1890, 775, 240, 140, title_size=22
    )
    smard_accepted = _placed_node(
        catalog,
        "smard-accepted",
        2190,
        780,
        330,
        130,
        title="Accepted SMARD\nmatch",
        body="current proposal fingerprint",
    )
    smard_inactive = _placed_node(
        catalog, "smard-inactive", 1870, 1000, 280, 75, title_size=23
    )
    smard_aggregate = _placed_node(
        catalog,
        "smard-aggregate",
        2565,
        790,
        330,
        110,
        title="Four quarters\nto one hour",
        body="",
    )
    smard_hour = _placed_node(
        catalog,
        "smard-hour",
        2940,
        765,
        400,
        160,
        title="Hourly SMARD context",
        body="analytics.smard_generation_by_\nresource_hour",
    )
    nodes.extend(
        (
            smard_cohort,
            smard_normalize,
            smard_source,
            smard_search,
            smard_diagnostics,
            smard_review,
            smard_decision,
            smard_accepted,
            smard_inactive,
            smard_aggregate,
            smard_hour,
        )
    )

    smard_chain = (
        (smard_cohort, smard_normalize, MATCH_STROKE),
        (smard_normalize, smard_search, MATCH_STROKE),
        (smard_search, smard_diagnostics, MATCH_STROKE),
        (smard_diagnostics, smard_review, REVIEW_STROKE),
        (smard_review, smard_decision, REVIEW_STROKE),
        (smard_decision, smard_accepted, CONTRACT_STROKE),
        (smard_accepted, smard_aggregate, CONTRACT_STROKE),
        (smard_aggregate, smard_hour, CONTRACT_STROKE),
    )
    for index, (source, target, color) in enumerate(smard_chain, start=1):
        edges.append(
            _orthogonal_edge(
                f"smard-chain-{index}",
                _anchor(source, "right"),
                _anchor(target, "left"),
                color=color,
            )
        )
    edges.extend(
        (
            _orthogonal_edge(
                "smard-source-normalize",
                _anchor(smard_source, "top"),
                _anchor(smard_normalize, "bottom"),
                color=SOURCE_STROKE,
            ),
            _orthogonal_edge(
                "smard-decision-inactive",
                _anchor(smard_decision, "bottom"),
                _anchor(smard_inactive, "top"),
                color=INACTIVE_STROKE,
                dashed=True,
            ),
        )
    )
    labels.append(
        FlowLabel(
            "rejected or changed",
            2190,
            970,
            color=INACTIVE_STROKE,
            anchor="start",
        )
    )

    source_outage = _placed_node(
        catalog,
        "source-outage-state",
        245,
        1270,
        200,
        70,
        title="Outage data",
        body="",
        title_size=23,
    )
    source_water = _placed_node(
        catalog, "source-water-history", 462.5, 1270, 205, 70, title_size=22
    )
    source_weather = _placed_node(
        catalog, "source-weather", 690, 1270, 190, 70, title_size=23
    )
    source_system = _placed_node(
        catalog,
        "source-system",
        910,
        1270,
        250,
        70,
        title="System, market\nand calendar",
        body="",
        title_size=20,
    )
    source_smard = _portal_node(
        "source-smard-context",
        1190,
        1270,
        300,
        70,
        "Accepted SMARD\ncontext",
        fill=CONTRACT_FILL,
        stroke=CONTRACT_STROKE,
        title_size=21,
    )
    source_audit = _placed_node(
        catalog,
        "source-audit",
        220,
        1430,
        1300,
        110,
        title="Validate source inputs",
        body="reject stale or incomplete data",
    )
    history_warmup = _placed_node(
        catalog,
        "history-warmup",
        1600,
        1430,
        270,
        110,
        title="Add history\nwarm-up",
        body="history-only rows",
    )
    timeseries = _placed_node(
        catalog,
        "timeseries",
        1940,
        1415,
        340,
        140,
        title="Resource-hour panel",
        body="analytics.timeseries",
    )
    timeseries_features = _placed_node(
        catalog,
        "timeseries-features",
        1940,
        1630,
        340,
        210,
        title="Features and targets",
        body="analytics.timeseries_features",
    )
    known_at_t = _placed_node(catalog, "known-at-t", 1550, 1630, 300, 90)
    known_futures = _placed_node(catalog, "known-futures", 1550, 1770, 300, 90)
    export_validation = _placed_node(
        catalog,
        "export-validation",
        1180,
        1610,
        300,
        250,
        title="Validate model\nviews",
        body="schema, rows and targets",
    )
    export_stage = _placed_node(catalog, "export-stage", 840, 1685, 260, 100)
    parquet_export = _placed_node(
        catalog,
        "parquet-export",
        380,
        1665,
        380,
        140,
        title="Publish Parquet batch",
        body="four data files, then manifest",
    )
    nodes.extend(
        (
            source_outage,
            source_water,
            source_weather,
            source_system,
            source_smard,
            source_audit,
            history_warmup,
            timeseries,
            timeseries_features,
            known_at_t,
            known_futures,
            export_validation,
            export_stage,
            parquet_export,
        )
    )

    source_inputs = (
        source_outage,
        source_water,
        source_weather,
        source_system,
        source_smard,
    )
    for source in source_inputs:
        fraction = (source.center_x - source_audit.left) / source_audit.width
        edges.append(
            _orthogonal_edge(
                f"{source.key}-audit",
                _anchor(source, "bottom"),
                _port(source_audit, "top", fraction),
                color=SOURCE_STROKE if source is not source_smard else CONTRACT_STROKE,
                width=2.7,
            )
        )
    edges.extend(
        (
            _orthogonal_edge(
                "audit-warmup",
                _anchor(source_audit, "right"),
                _anchor(history_warmup, "left"),
                color=EDGE,
            ),
            _orthogonal_edge(
                "warmup-timeseries",
                _anchor(history_warmup, "right"),
                _anchor(timeseries, "left"),
                color=PANEL_STROKE,
            ),
            _orthogonal_edge(
                "timeseries-features",
                _anchor(timeseries, "bottom"),
                _anchor(timeseries_features, "top"),
                color=PANEL_STROKE,
                width=4.0,
            ),
            _orthogonal_edge(
                "features-known-at-t",
                _port(timeseries_features, "left", 45 / 210),
                _anchor(known_at_t, "right"),
                color=AUTO_STROKE,
            ),
            _orthogonal_edge(
                "features-known-futures",
                _port(timeseries_features, "left", 185 / 210),
                _anchor(known_futures, "right"),
                color=MATCH_STROKE,
            ),
            _orthogonal_edge(
                "known-at-t-validation",
                _anchor(known_at_t, "left"),
                _port(export_validation, "right", 65 / 250),
                color=AUTO_STROKE,
            ),
            _orthogonal_edge(
                "known-futures-validation",
                _anchor(known_futures, "left"),
                _port(export_validation, "right", 205 / 250),
                color=MATCH_STROKE,
            ),
            _orthogonal_edge(
                "validation-stage",
                _anchor(export_validation, "left"),
                _anchor(export_stage, "right"),
                color=EXPORT_STROKE,
            ),
            _orthogonal_edge(
                "stage-export",
                _anchor(export_stage, "left"),
                _anchor(parquet_export, "right"),
                color=EXPORT_STROKE,
                width=4.0,
            ),
        )
    )

    _add_legend(
        nodes,
        edges,
        labels,
        x=2400,
        y=1240,
        columns=2,
        column_width=455,
    )

    return ProcessDiagram(
        title="Gauge and SMARD matching before model export",
        description=(
            "Appendix process page two. Straight and orthogonal paths show exact "
            "gauge selection, proposal-bound SMARD review, source validation, "
            "resource-hour materialization, model-view validation and Parquet publication."
        ),
        nodes=tuple(nodes),
        edges=tuple(edges),
        labels=tuple(labels),
        width=DETAIL_PAGE_WIDTH,
        height=DETAIL_PAGE_HEIGHT,
        title_size=44,
    )


def build_detailed_data_pipeline_diagrams() -> tuple[ProcessDiagram, ProcessDiagram]:
    """Return the two landscape appendix process pages."""

    catalog_diagram = _build_detailed_data_pipeline_catalog()
    catalog = {node.key: node for node in catalog_diagram.nodes}
    return _identity_coordinate_page(catalog), _integration_model_page(catalog)


@lru_cache(maxsize=None)
def _text_width(line: str, size: int, weight: str) -> float:
    """Measure one DejaVu Sans line in SVG user units."""

    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    font = FontProperties(
        family=MATPLOTLIB_FONT,
        weight="bold" if weight == "700" else "normal",
    )
    return TextPath((0, 0), line, prop=font, size=size).get_extents().width


def _node_text_rows(node: ProcessNode) -> tuple[tuple[str, int, str, str], ...]:
    """Return text rows, shrinking them only when safe padding requires it."""

    rows: list[tuple[str, int, str, str]] = [
        (line, node.title_size, "700", TEXT_DARK)
        for line in node.title.splitlines()
        if line
    ]
    if node.body:
        rows.extend(
            (line, node.body_size, "400", TEXT_BODY)
            for line in node.body.splitlines()
            if line
        )
    if not rows:
        return ()

    gap = 8 if node.body and node.title else 0
    vertical_room = node.height - 20 - gap
    raw_line_height = sum(size * 1.16 for _, size, _, _ in rows)
    scale = min(1.0, vertical_room / raw_line_height)
    available_width = _node_text_width(node)
    for line, size, weight, _ in rows:
        measured_width = _text_width(line, size, weight)
        if measured_width:
            scale = min(scale, available_width / measured_width)

    if scale >= 1:
        return tuple(rows)
    return tuple(
        (line, max(15, floor(size * scale)), weight, color)
        for line, size, weight, color in rows
    )


def _node_text_width(node: ProcessNode) -> float:
    """Return the conservative usable text width for a node shape."""

    if node.shape == "diamond":
        return node.width * 0.56
    if node.shape == "hexagon":
        return node.width * 0.68
    return node.width - 50


def _node_text_positions(
    node: ProcessNode,
) -> tuple[tuple[str, float, int, str, str], ...]:
    rows = _node_text_rows(node)
    if not rows:
        return ()
    line_heights = [size * 1.16 for _, size, _, _ in rows]
    title_count = len(node.title.splitlines())
    gap = 8 if node.body and title_count else 0
    total_height = sum(line_heights) + gap
    cursor = node.center_y - total_height / 2
    positioned: list[tuple[str, float, int, str, str]] = []
    for index, ((line, size, weight, color), line_height) in enumerate(
        zip(rows, line_heights, strict=True)
    ):
        if index == title_count and node.body:
            cursor += gap
        baseline = cursor + size * 0.83
        positioned.append((line, baseline, size, weight, color))
        cursor += line_height
    return tuple(positioned)


def _marker_id(color: str) -> str:
    return "arrow-" + color.removeprefix("#").lower()


def _svg_path(edge: FlowEdge) -> str:
    if edge.curved:
        start, control_1, control_2, end = edge.points
        return (
            f"M {start[0]:g} {start[1]:g} "
            f"C {control_1[0]:g} {control_1[1]:g}, "
            f"{control_2[0]:g} {control_2[1]:g}, {end[0]:g} {end[1]:g}"
        )
    start, *remaining = edge.points
    return " ".join(
        [f"M {start[0]:g} {start[1]:g}"] + [f"L {x:g} {y:g}" for x, y in remaining]
    )


def _svg_node_shape(node: ProcessNode) -> str:
    if node.shape == "diamond":
        points = (
            (node.center_x, node.top),
            (node.right, node.center_y),
            (node.center_x, node.bottom),
            (node.left, node.center_y),
        )
        serialized = " ".join(f"{x:g},{y:g}" for x, y in points)
        return f'<polygon points="{serialized}" fill="{node.fill}" stroke="{node.stroke}" stroke-width="{node.stroke_width:g}"/>'
    if node.shape == "hexagon":
        inset = node.width * 0.12
        points = (
            (node.left + inset, node.top),
            (node.right - inset, node.top),
            (node.right, node.center_y),
            (node.right - inset, node.bottom),
            (node.left + inset, node.bottom),
            (node.left, node.center_y),
        )
        serialized = " ".join(f"{x:g},{y:g}" for x, y in points)
        return f'<polygon points="{serialized}" fill="{node.fill}" stroke="{node.stroke}" stroke-width="{node.stroke_width:g}"/>'
    radius = node.height / 2 if node.shape == "pill" else 18
    return (
        f'<rect x="{node.x:g}" y="{node.y:g}" width="{node.width:g}" '
        f'height="{node.height:g}" rx="{radius:g}" fill="{node.fill}" '
        f'stroke="{node.stroke}" stroke-width="{node.stroke_width:g}"/>'
    )


def _svg_node(node: ProcessNode) -> str:
    text_lines = []
    for line, y, size, weight, color in _node_text_positions(node):
        text_lines.append(
            f'<text x="{node.center_x:g}" y="{y:g}" text-anchor="middle" '
            f'font-family="DejaVu Sans, Arial, sans-serif" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}">{escape(line)}</text>'
        )
    accessible_name = node.accessible_name or node.title.replace("\n", " ")
    return (
        f'<g id="{escape(node.key)}" role="group" aria-label="{escape(accessible_name)}">\n'
        f"{_svg_node_shape(node)}\n" + "\n".join(text_lines) + "\n</g>"
    )


def render_process_svg(diagram: ProcessDiagram) -> str:
    """Render an accessible SVG with process shapes and curved paths."""

    marker_colors = sorted({edge.color for edge in diagram.edges if edge.arrow_end})
    marker_defs = "\n".join(
        (
            f'<marker id="{_marker_id(color)}" markerWidth="9" markerHeight="7" '
            'refX="8" refY="3.5" orient="auto" markerUnits="strokeWidth">'
            f'<path d="M 0 0 L 8 3.5 L 0 7 z" fill="{color}"/>'
            "</marker>"
        )
        for color in marker_colors
    )
    edge_svg = []
    for edge in diagram.edges:
        marker = (
            f' marker-end="url(#{_marker_id(edge.color)})"' if edge.arrow_end else ""
        )
        dash = ' stroke-dasharray="12 9"' if edge.dashed else ""
        linecap = "butt" if edge.dashed else "round"
        edge_svg.append(
            f'<path id="{escape(edge.key)}" d="{_svg_path(edge)}" fill="none" '
            f'stroke="{edge.color}" stroke-width="{edge.width:g}" '
            f'stroke-linecap="{linecap}" stroke-linejoin="round"{dash}{marker}/>'
        )
    label_svg = []
    for label in diagram.labels:
        anchor = {"start": "start", "middle": "middle", "end": "end"}[label.anchor]
        label_svg.append(
            f'<text x="{label.x:g}" y="{label.y:g}" text-anchor="{anchor}" '
            f'font-family="DejaVu Sans, Arial, sans-serif" font-size="{label.size}" '
            f'font-weight="{label.weight}" fill="{label.color}">{escape(label.text)}</text>'
        )
    nodes_svg = "\n".join(_svg_node(node) for node in diagram.nodes)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{diagram.width}" height="{diagram.height}" viewBox="0 0 {diagram.width} {diagram.height}" role="img" aria-labelledby="title desc">
<title id="title">{escape(diagram.title)}</title>
<desc id="desc">{escape(diagram.description)}</desc>
<defs>
{marker_defs}
</defs>
<rect x="0" y="0" width="{diagram.width}" height="{diagram.height}" fill="#ffffff"/>
<text x="{diagram.width / 2:g}" y="{diagram.title_y:g}" text-anchor="middle" font-family="DejaVu Sans, Arial, sans-serif" font-size="{diagram.title_size}" font-weight="700" fill="{TEXT_DARK}">{escape(diagram.title)}</text>
{chr(10).join(edge_svg)}
{nodes_svg}
{chr(10).join(label_svg)}
</svg>
'''


def build_detailed_data_pipeline_svgs() -> tuple[str, str]:
    """Return both detailed matching and data-pipeline SVG documents."""

    return tuple(
        render_process_svg(diagram)
        for diagram in build_detailed_data_pipeline_diagrams()
    )


def _font_points(size: int, diagram: ProcessDiagram) -> float:
    return size * diagram.figure_width_inches * 72 / diagram.width


def _matplotlib_path(edge: FlowEdge) -> object:
    from matplotlib.path import Path as MatplotlibPath

    if edge.curved:
        codes = (
            MatplotlibPath.MOVETO,
            MatplotlibPath.CURVE4,
            MatplotlibPath.CURVE4,
            MatplotlibPath.CURVE4,
        )
    else:
        codes = (MatplotlibPath.MOVETO,) + (MatplotlibPath.LINETO,) * (
            len(edge.points) - 1
        )
    return MatplotlibPath(edge.points, codes)


def _draw_matplotlib_edge(ax: object, edge: FlowEdge) -> None:
    from matplotlib.patches import PathPatch, Polygon

    # Match the SVG's 12:9 data-unit dash rhythm at the rendered page scale.
    # The previous 4:3 point-based pattern produced only one or two oversized
    # blocks on short rejection paths, visually detaching the arrowhead.
    linestyle: object = (0, (2, 1.5)) if edge.dashed else "solid"
    ax.add_patch(
        PathPatch(
            _matplotlib_path(edge),
            facecolor="none",
            edgecolor=edge.color,
            linewidth=max(0.8, edge.width * 0.45),
            linestyle=linestyle,
            capstyle="butt" if edge.dashed else "round",
            joinstyle="round",
        )
    )
    if not edge.arrow_end:
        return
    previous = edge.points[-2]
    end = edge.points[-1]
    dx = end[0] - previous[0]
    dy = end[1] - previous[1]
    length = (dx * dx + dy * dy) ** 0.5
    if length == 0:
        return
    unit_x = dx / length
    unit_y = dy / length
    perpendicular_x = -unit_y
    perpendicular_y = unit_x
    head_length = 18 + edge.width
    head_width = 14 + edge.width
    base_x = end[0] - unit_x * head_length
    base_y = end[1] - unit_y * head_length
    ax.add_patch(
        Polygon(
            (
                end,
                (
                    base_x + perpendicular_x * head_width / 2,
                    base_y + perpendicular_y * head_width / 2,
                ),
                (
                    base_x - perpendicular_x * head_width / 2,
                    base_y - perpendicular_y * head_width / 2,
                ),
            ),
            closed=True,
            facecolor=edge.color,
            edgecolor=edge.color,
            linewidth=0,
        )
    )


def _draw_matplotlib_node(
    ax: object, node: ProcessNode, diagram: ProcessDiagram
) -> None:
    from matplotlib.patches import FancyBboxPatch, Polygon

    if node.shape == "diamond":
        patch: object = Polygon(
            (
                (node.center_x, node.top),
                (node.right, node.center_y),
                (node.center_x, node.bottom),
                (node.left, node.center_y),
            ),
            closed=True,
            facecolor=node.fill,
            edgecolor=node.stroke,
            linewidth=max(0.8, node.stroke_width * 0.45),
        )
    elif node.shape == "hexagon":
        inset = node.width * 0.12
        patch = Polygon(
            (
                (node.left + inset, node.top),
                (node.right - inset, node.top),
                (node.right, node.center_y),
                (node.right - inset, node.bottom),
                (node.left + inset, node.bottom),
                (node.left, node.center_y),
            ),
            closed=True,
            facecolor=node.fill,
            edgecolor=node.stroke,
            linewidth=max(0.8, node.stroke_width * 0.45),
        )
    else:
        radius = node.height / 2 if node.shape == "pill" else 18
        patch = FancyBboxPatch(
            (node.x, node.y),
            node.width,
            node.height,
            boxstyle=f"round,pad=0,rounding_size={radius}",
            facecolor=node.fill,
            edgecolor=node.stroke,
            linewidth=max(0.8, node.stroke_width * 0.45),
        )
    ax.add_patch(patch)
    for line, y, size, weight, color in _node_text_positions(node):
        ax.text(
            node.center_x,
            y,
            line,
            color=color,
            fontsize=_font_points(size, diagram),
            fontfamily=MATPLOTLIB_FONT,
            fontweight="bold" if weight == "700" else "normal",
            horizontalalignment="center",
            verticalalignment="baseline",
        )


def render_process_matplotlib(
    diagram: ProcessDiagram,
    output_path: Path,
    *,
    dpi: int = 300,
) -> None:
    """Render the process map as vector PDF or high-resolution PNG."""

    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    suffix = output_path.suffix.lower()
    if suffix not in {".pdf", ".png"}:
        raise ValueError(f"Unsupported diagram output format: {output_path.suffix}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure_height = diagram.figure_width_inches * diagram.height / diagram.width
    figure = plt.figure(
        figsize=(diagram.figure_width_inches, figure_height),
        dpi=dpi,
        facecolor="white",
    )
    ax = figure.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, diagram.width)
    ax.set_ylim(diagram.height, 0)
    ax.axis("off")
    ax.set_facecolor("white")
    ax.text(
        diagram.width / 2,
        diagram.title_y,
        diagram.title,
        color=TEXT_DARK,
        fontsize=_font_points(diagram.title_size, diagram),
        fontfamily=MATPLOTLIB_FONT,
        fontweight="bold",
        horizontalalignment="center",
        verticalalignment="baseline",
    )
    for edge in diagram.edges:
        _draw_matplotlib_edge(ax, edge)
    for node in diagram.nodes:
        _draw_matplotlib_node(ax, node, diagram)
    for label in diagram.labels:
        horizontal_alignment = {
            "start": "left",
            "middle": "center",
            "end": "right",
        }[label.anchor]
        ax.text(
            label.x,
            label.y,
            label.text,
            color=label.color,
            fontsize=_font_points(label.size, diagram),
            fontfamily=MATPLOTLIB_FONT,
            fontweight="bold" if label.weight == "700" else "normal",
            horizontalalignment=horizontal_alignment,
            verticalalignment="baseline",
        )
    metadata = {
        "Title": diagram.title,
        "Subject": diagram.description,
        "Creator": "docs.scripts.generate_data_pipeline_database_diagram",
    }
    figure.savefig(
        output_path,
        format=suffix.removeprefix("."),
        dpi=dpi,
        metadata=metadata,
    )
    plt.close(figure)


def _absolute_path(path: Path) -> Path:
    return path if path.is_absolute() else Path.cwd() / path


def write_detailed_data_pipeline_assets(
    output_dir: Path = PROJECT_ROOT / "docs",
    *,
    thesis_images_dir: Path | None = None,
) -> list[Path]:
    """Write both SVG pages and synchronized thesis PDF/PNG assets."""

    diagrams = build_detailed_data_pipeline_diagrams()
    docs_dir = _absolute_path(output_dir)
    thesis_dir = (
        _absolute_path(thesis_images_dir) if thesis_images_dir is not None else None
    )

    written: list[Path] = []
    for stem, diagram in zip(DETAIL_PAGE_STEMS, diagrams, strict=True):
        targets = [docs_dir / f"{stem}.svg"]
        if thesis_dir is not None:
            targets.extend(
                thesis_dir / f"{stem}{suffix}" for suffix in (".svg", ".pdf", ".png")
            )
        for target in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.suffix.lower() == ".svg":
                target.write_text(
                    render_process_svg(diagram), encoding="utf-8", newline="\n"
                )
            else:
                render_process_matplotlib(diagram, target)
            written.append(target)
    return written


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate the two-page matching and source-to-model-entry process map."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "docs",
        help="Directory for the two generated SVG pages.",
    )
    parser.add_argument(
        "--thesis-images-dir",
        type=Path,
        help="Also write matching SVG, vector PDF, and PNG thesis assets here.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    written = write_detailed_data_pipeline_assets(
        args.output_dir,
        thesis_images_dir=args.thesis_images_dir,
    )
    for path in written:
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
