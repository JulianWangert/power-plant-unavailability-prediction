"""Generate the two-part data and model flow diagrams.

The SVG generator uses only the Python standard library:

    python -m docs.scripts.generate_data_flow_diagram

The default command writes the data-flow SVG plus landscape and portrait
model-flow SVGs. Optional PDF and PNG outputs use Matplotlib, which is already
a project dependency. To keep the repository and thesis assets synchronized,
run:

    python -m docs.scripts.generate_data_flow_diagram \
        --thesis-images-dir ../Thesis/images
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from html import escape
from pathlib import Path
from textwrap import wrap


DATA_FLOW_WIDTH = 3200
DATA_FLOW_HEIGHT = 1160
MODEL_FLOW_WIDTH = 3000
MODEL_FLOW_HEIGHT = 1380
MODEL_FLOW_PORTRAIT_WIDTH = 1400
MODEL_FLOW_PORTRAIT_HEIGHT = 2050
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_FLOW_OUTPUT = PROJECT_ROOT / "docs" / "source_to_timeseries_flow.svg"
DEFAULT_MODEL_FLOW_OUTPUT = (
    PROJECT_ROOT / "docs" / "modelling" / "timeseries_to_model_flow.svg"
)
DEFAULT_MODEL_FLOW_PORTRAIT_OUTPUT = (
    PROJECT_ROOT / "docs" / "modelling" / "timeseries_to_model_flow_portrait.svg"
)
FLOW_FIGURE_WIDTH_INCHES = 10.8
PORTRAIT_FIGURE_WIDTH_INCHES = 7.1


FONT = "DejaVu Sans, Arial, Helvetica, sans-serif"
MATPLOTLIB_FONT = "DejaVu Sans"
TEXT_DARK = "#18242f"
TEXT_BODY = "#263238"
TEXT_MUTED = "#5a6673"
ARROW = "#566573"
SOURCE_ARROW = "#6b7785"

GREEN_FILL = "#eef8f3"
GREEN_STROKE = "#2e7d32"
AMBER_FILL = "#fff7e6"
AMBER_STROKE = "#c99a32"
BLUE_FILL = "#e6f0ff"
BLUE_STROKE = "#005ab5"
YELLOW_FILL = "#fff8dc"
YELLOW_STROKE = "#d4a72c"
TEAL_FILL = "#e4fbf7"
TEAL_STROKE = "#00897b"
PURPLE_FILL = "#eef2ff"
PURPLE_STROKE = "#4f46e5"
MODEL_INPUT_FILL = "#f4f6f8"
MODEL_INPUT_STROKE = "#64748b"
PRIMARY_INFORMATION_FILL = "#e8f2fb"
PRIMARY_INFORMATION_STROKE = "#146caa"
ORACLE_INFORMATION_FILL = "#fff0e8"
ORACLE_INFORMATION_STROKE = "#c2410c"
REFERENCE_PROFILE_FILL = "#eef2f6"
REFERENCE_PROFILE_STROKE = "#64748b"
NO_PEGEL_PROFILE_FILL = "#fbeef5"
NO_PEGEL_PROFILE_STROKE = "#a23b72"
SMARD_PROFILE_FILL = "#e8f6f2"
SMARD_PROFILE_STROKE = "#0f766e"
MODEL_FILL = "#f8fafc"
MODEL_ROUTING_FILL = "#f1f5f9"
MODEL_ROUTING_STROKE = "#475569"
AUDITED_FILL = "#f5f0ff"
AUDITED_STROKE = "#7e57c2"
DATA_SOURCE_FILL = "#f3f5f7"
DATA_SOURCE_STROKE = "#637282"
DATA_PREPARATION_FILL = "#fff3e0"
DATA_PREPARATION_STROKE = "#b66a00"
DATA_CONTRIBUTION_FILL = "#eaf2fa"
DATA_CONTRIBUTION_STROKE = "#256ba4"
DATA_PANEL_FILL = "#e4f4f1"
DATA_PANEL_STROKE = "#14796d"


@dataclass(frozen=True)
class Box:
    """Diagram node geometry, styling, and accessible text."""

    key: str
    x: int
    y: int
    width: int
    height: int
    title: str
    body: str = ""
    fill: str = "#ffffff"
    stroke: str = "#333333"
    title_size: int = 32
    body_size: int = 25
    wrap_chars: int = 36
    title_align: str = "start"
    body_align: str = "start"
    compact: bool = False
    stroke_width: int = 3
    corner_radius: int = 9
    accessible_name: str | None = None

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    @property
    def center_x(self) -> int:
        return self.x + self.width // 2

    @property
    def center_y(self) -> int:
        return self.y + self.height // 2

    @property
    def aria_label(self) -> str:
        return self.accessible_name or self.title.replace("\n", " ")


@dataclass(frozen=True)
class Connector:
    """Polyline connector between diagram nodes."""

    points: tuple[tuple[int, int], ...]
    color: str = ARROW
    width: int = 3
    dashed: bool = False
    arrow_end: bool = True
    key: str | None = None


@dataclass(frozen=True)
class TextLabel:
    """Standalone diagram label."""

    x: int
    y: int
    text: str
    size: int = 24
    color: str = TEXT_MUTED
    anchor: str = "middle"
    weight: str = "400"


@dataclass(frozen=True)
class LegendItem:
    """Legend swatch and description."""

    x: int
    y: int
    fill: str
    stroke: str
    text: str
    swatch_size: int = 24
    text_size: int = 23


@dataclass(frozen=True)
class LaneSpec:
    """Content for one source-to-processing lane."""

    key: str
    source_title: str
    source_body: str
    preparation_title: str
    preparation_body: str
    hourly_title: str
    hourly_body: str


@dataclass(frozen=True)
class Diagram:
    """Complete declarative diagram definition."""

    title: str
    subtitle: str
    description: str
    boxes: tuple[Box, ...]
    connectors: tuple[Connector, ...]
    labels: tuple[TextLabel, ...]
    legend: tuple[LegendItem, ...]
    width: int = DATA_FLOW_WIDTH
    height: int = DATA_FLOW_HEIGHT
    figure_width_inches: float = FLOW_FIGURE_WIDTH_INCHES
    title_y: int = 58
    subtitle_y: int = 105
    title_size: int = 50
    subtitle_size: int = 27
    subtitle_margin: int = 170


def _text_lines(text: str, width_chars: int) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines():
        if not raw_line:
            lines.append("")
            continue

        subsequent_indent = "  " if raw_line.startswith("- ") else ""
        lines.extend(
            wrap(
                raw_line,
                width=width_chars,
                break_long_words=False,
                break_on_hyphens=False,
                subsequent_indent=subsequent_indent,
            )
        )
    return lines


def _text_block(
    x: int,
    y: float,
    width: int,
    lines: list[str],
    *,
    font_size: int,
    weight: str = "400",
    fill: str = TEXT_DARK,
    line_height: float = 1.2,
    anchor: str = "middle",
) -> str:
    if not lines:
        return ""

    if anchor == "start":
        text_x = x
    elif anchor == "end":
        text_x = x + width
    else:
        text_x = x + width / 2

    dy = font_size * line_height
    rendered = [
        (
            f'<text x="{text_x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
            f'font-family="{FONT}" font-size="{font_size}" '
            f'font-weight="{weight}" fill="{fill}">'
        )
    ]
    for index, line in enumerate(lines):
        if index == 0:
            rendered.append(f'<tspan x="{text_x:.1f}">{escape(line)}</tspan>')
        else:
            rendered.append(
                f'<tspan x="{text_x:.1f}" dy="{dy:.1f}">{escape(line)}</tspan>'
            )
    rendered.append("</text>")
    return "\n".join(rendered)


def _box_text_layout(box: Box) -> tuple[list[str], list[str], float, float]:
    title_lines = box.title.splitlines()
    body_lines = _text_lines(box.body, box.wrap_chars) if box.body else []
    title_line_height = box.title_size * 1.2
    body_line_height = box.body_size * 1.2
    title_height = box.title_size + max(0, len(title_lines) - 1) * title_line_height
    body_height = 0.0
    text_gap = 0.0
    if body_lines:
        body_height = box.body_size + max(0, len(body_lines) - 1) * body_line_height
        text_gap = 10 if box.compact else 14

    total_height = title_height + text_gap + body_height
    text_top = box.y + (box.height - total_height) / 2
    title_y = text_top + box.title_size
    body_y = title_y + max(0, len(title_lines) - 1) * title_line_height
    body_y += text_gap + box.body_size
    return title_lines, body_lines, title_y, body_y


def _box(box: Box) -> str:
    pad_x = 20 if box.compact else 26
    title_anchor = "middle" if box.title_align == "middle" else "start"
    body_anchor = "middle" if box.body_align == "middle" else "start"
    title_lines, body_lines, title_y, body_y = _box_text_layout(box)
    title = _text_block(
        box.x + pad_x,
        title_y,
        box.width - 2 * pad_x,
        title_lines,
        font_size=box.title_size,
        weight="700",
        fill=TEXT_DARK,
        anchor=title_anchor,
    )
    body = _text_block(
        box.x + pad_x,
        body_y,
        box.width - 2 * pad_x,
        body_lines,
        font_size=box.body_size,
        fill=TEXT_BODY,
        anchor=body_anchor,
    )
    key = escape(box.key, quote=True)
    aria_label = escape(box.aria_label, quote=True)
    text_blocks = "\n".join(block for block in (title, body) if block)
    return f"""
<g id="{key}" role="group" aria-label="{aria_label}">
  <rect x="{box.x}" y="{box.y}" width="{box.width}" height="{box.height}" rx="{box.corner_radius}"
        fill="{box.fill}" stroke="{box.stroke}" stroke-width="{box.stroke_width}"/>
{text_blocks}
</g>
""".strip()


def _marker_id(color: str) -> str:
    return f"arrowhead-{color.removeprefix('#').lower()}"


def _connector(connector: Connector) -> str:
    if len(connector.points) < 2:
        raise ValueError("A connector requires at least two points.")

    dash = ' stroke-dasharray="12 9"' if connector.dashed else ""
    identifier = f' id="{escape(connector.key, quote=True)}"' if connector.key else ""
    marker = ""
    if connector.arrow_end:
        marker = f' marker-end="url(#{_marker_id(connector.color)})"'

    if len(connector.points) == 2:
        (x1, y1), (x2, y2) = connector.points
        return (
            f'<line{identifier} x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
            f'stroke="{connector.color}" stroke-width="{connector.width}"{marker}{dash} '
            'stroke-linecap="round"/>'
        )

    encoded = " ".join(f"{x},{y}" for x, y in connector.points)
    return (
        f'<polyline{identifier} points="{encoded}" fill="none" stroke="{connector.color}" '
        f'stroke-width="{connector.width}"{marker}{dash} stroke-linecap="round" '
        'stroke-linejoin="round"/>'
    )


def _label(label: TextLabel) -> str:
    return _text_block(
        label.x,
        label.y,
        1,
        [label.text],
        font_size=label.size,
        weight=label.weight,
        fill=label.color,
        anchor=label.anchor,
    )


def _legend_item(item: LegendItem) -> str:
    swatch_size = item.swatch_size
    return f"""
<rect x="{item.x}" y="{item.y - swatch_size + 5}" width="{swatch_size}" height="{swatch_size}" rx="4"
      fill="{item.fill}" stroke="{item.stroke}" stroke-width="3"/>
{_text_block(item.x + swatch_size + 12, item.y, 1, [item.text], font_size=item.text_size, fill=TEXT_BODY, anchor="start")}
""".strip()


def _header_box(
    key: str, x: int, width: int, title: str, fill: str, stroke: str
) -> Box:
    return Box(
        key,
        x,
        125,
        width,
        64,
        title,
        fill=fill,
        stroke=stroke,
        title_size=31,
        title_align="middle",
        compact=True,
    )


def build_data_flow_diagram() -> Diagram:
    """Build the source-to-timeseries data-flow diagram."""

    source_x = 45
    preparation_x = 710
    hourly_x = 1475
    central_x = 2430
    source_w = 560
    preparation_w = 660
    hourly_w = 780
    central_w = 720

    boxes: list[Box] = [
        _header_box(
            "header-source",
            source_x,
            source_w,
            "Input data",
            DATA_SOURCE_FILL,
            DATA_SOURCE_STROKE,
        ),
        _header_box(
            "header-preparation",
            preparation_x,
            preparation_w,
            "Source-specific preparation",
            DATA_PREPARATION_FILL,
            DATA_PREPARATION_STROKE,
        ),
        _header_box(
            "header-hourly",
            hourly_x,
            hourly_w,
            "Contribution to the hourly panel",
            DATA_CONTRIBUTION_FILL,
            DATA_CONTRIBUTION_STROKE,
        ),
        _header_box(
            "header-central",
            central_x,
            central_w,
            "Integrated output",
            DATA_PANEL_FILL,
            DATA_PANEL_STROKE,
        ),
    ]
    connectors: list[Connector] = []

    lane_specs = (
        LaneSpec(
            "outage",
            "ENTSO-E outage reports",
            "event revisions and quarter-hour states",
            "Resolve revisions and align hours",
            "latest retained revision",
            "Unplanned-outage state",
            (
                "current state and basis for future labels\n"
                "planned records: cleaning and description"
            ),
        ),
        LaneSpec(
            "geo",
            "Plant registries",
            "ENTSO-E, OPSD and MaStR IDs",
            "Link resources and gauge stations",
            "reviewed links define plants and assigned stations",
            "Static resource context",
            "identity, location, capacity and age",
        ),
        LaneSpec(
            "smard",
            "SMARD generation",
            "plant and block quarter-hour series",
            "Review matches and aggregate",
            "accepted plant links; four complete quarters per hour",
            "Plant-generation context",
            "matched hourly generation",
        ),
        LaneSpec(
            "hydrology",
            "Pegelonline water levels",
            "station metadata and historical measurements",
            "Select original observations",
            "no temporal filling in model inputs",
            "Water-level features",
            "original observations; gaps remain missing",
        ),
        LaneSpec(
            "weather",
            "Weather data",
            "historical conditions and forecast archives",
            "Construct the weather history",
            "archived forecasts plus reconstructed gaps",
            "Weather context",
            "conditions and valid-time forecast features",
        ),
        LaneSpec(
            "context",
            "System and calendar data",
            "generation, load, prices, holidays",
            "Align to completed UTC hours",
            "quarter-hour data require all four values",
            "System and calendar context",
            "generation, load, prices and holidays",
        ),
    )
    lane_centers = (260, 415, 570, 725, 880, 1035)
    hourly_boxes: list[Box] = []

    for lane, center_y in zip(lane_specs, lane_centers, strict=True):
        lane_y = center_y - 66
        source = Box(
            f"{lane.key}-source",
            source_x,
            lane_y,
            source_w,
            132,
            lane.source_title,
            lane.source_body,
            fill=DATA_SOURCE_FILL,
            stroke=DATA_SOURCE_STROKE,
            title_size=31,
            body_size=28,
            wrap_chars=38,
        )
        preparation = Box(
            f"{lane.key}-preparation",
            preparation_x,
            lane_y,
            preparation_w,
            132,
            lane.preparation_title,
            lane.preparation_body,
            fill=DATA_PREPARATION_FILL,
            stroke=DATA_PREPARATION_STROKE,
            title_size=31,
            body_size=27,
            wrap_chars=44,
        )
        hourly = Box(
            f"{lane.key}-hourly",
            hourly_x,
            lane_y,
            hourly_w,
            132,
            lane.hourly_title,
            lane.hourly_body,
            fill=DATA_CONTRIBUTION_FILL,
            stroke=DATA_CONTRIBUTION_STROKE,
            title_size=31,
            body_size=28,
            wrap_chars=55,
        )
        boxes.extend((source, preparation, hourly))
        hourly_boxes.append(hourly)
        connectors.extend(
            (
                Connector(
                    (
                        (source.right, source.center_y),
                        (preparation.x, preparation.center_y),
                    ),
                    color=SOURCE_ARROW,
                ),
                Connector(
                    (
                        (preparation.right, preparation.center_y),
                        (hourly.x, hourly.center_y),
                    ),
                ),
            )
        )
    central = Box(
        "central-hourly-base",
        central_x,
        490,
        central_w,
        260,
        "Central hourly resource panel",
        ("one row per resource × UTC hour\nshared input to feature construction"),
        fill=DATA_PANEL_FILL,
        stroke=DATA_PANEL_STROKE,
        title_size=38,
        body_size=30,
        wrap_chars=48,
        title_align="middle",
        body_align="middle",
        stroke_width=4,
    )
    boxes.append(central)
    central_bus_x = central.x - 80
    for hourly in hourly_boxes:
        connectors.append(
            Connector(
                ((hourly.right, hourly.center_y), (central_bus_x, hourly.center_y)),
                arrow_end=False,
            )
        )
    connectors.extend(
        (
            Connector(
                ((central_bus_x, lane_centers[0]), (central_bus_x, lane_centers[-1])),
                arrow_end=False,
            ),
            Connector(
                (
                    (central_bus_x, central.center_y),
                    (central.x, central.center_y),
                ),
                width=4,
            ),
        )
    )

    return Diagram(
        title="Construction of the hourly resource panel",
        subtitle="",
        description=(
            "Six source families are prepared separately and contribute outage, resource, generation, "
            "water-level, weather, system and calendar context to one hourly resource panel. The panel "
            "contains one row per resource and UTC hour. Hydrological model inputs use original "
            "observations only; no temporally filled water-level value enters them, and gaps remain for "
            "model-specific missing-value handling. Forecast gaps are "
            "reconstructed at valid time. Planned-maintenance records support source cleaning and "
            "descriptive analysis only; predictive labels use reported unplanned outages."
        ),
        boxes=tuple(boxes),
        connectors=tuple(connectors),
        labels=(),
        legend=(),
        width=DATA_FLOW_WIDTH,
        height=DATA_FLOW_HEIGHT,
        figure_width_inches=FLOW_FIGURE_WIDTH_INCHES,
        title_size=46,
    )


def build_model_flow_diagram() -> Diagram:
    """Build the methodology overview from final features to model routes."""

    feature_view = Box(
        "feature-view",
        50,
        440,
        430,
        240,
        "analytics.\ntimeseries_features",
        "Shared resource-hour rows\npredictors and targets",
        fill=MODEL_INPUT_FILL,
        stroke=MODEL_INPUT_STROKE,
        title_size=31,
        body_size=28,
        wrap_chars=35,
        title_align="middle",
        body_align="middle",
    )

    known_at_t_information_set = Box(
        "known-at-t-information-set",
        560,
        240,
        610,
        250,
        "known_at_t",
        (
            "Primary theoretical time-t set\n"
            "387 baseline predictors\n"
            "Release vintages are not replayed"
        ),
        fill=PRIMARY_INFORMATION_FILL,
        stroke=PRIMARY_INFORMATION_STROKE,
        title_size=33,
        body_size=27,
        wrap_chars=50,
        title_align="middle",
        body_align="middle",
        compact=True,
    )
    known_futures_information_set = Box(
        "known-futures-information-set",
        560,
        590,
        610,
        250,
        "known_futures",
        (
            "674 candidates (+287 later-realised)\n"
            "Retrospective look-ahead sensitivity\n"
            "Leakage-permitting; non-operational"
        ),
        fill=ORACLE_INFORMATION_FILL,
        stroke=ORACLE_INFORMATION_STROKE,
        title_size=33,
        body_size=27,
        wrap_chars=50,
        title_align="middle",
        body_align="middle",
        compact=True,
    )

    profile_specs = (
        (
            "full-baseline-profile",
            160,
            "Full baseline",
            "baseline predictors\nfull eligible cohort",
            REFERENCE_PROFILE_FILL,
            REFERENCE_PROFILE_STROKE,
        ),
        (
            "no-pegel-baseline-profile",
            360,
            "No-Pegel sensitivity",
            (
                "fixed rows; gauge bundle removed\n"
                "station ID and distance removed"
            ),
            NO_PEGEL_PROFILE_FILL,
            NO_PEGEL_PROFILE_STROKE,
        ),
        (
            "paired-baseline-profile",
            560,
            "Paired baseline",
            "baseline predictors\nsame rows as SMARD profile",
            REFERENCE_PROFILE_FILL,
            REFERENCE_PROFILE_STROKE,
        ),
        (
            "smard-profile",
            760,
            "SMARD-enhanced profile",
            "same paired rows\n10 generation predictors added",
            SMARD_PROFILE_FILL,
            SMARD_PROFILE_STROKE,
        ),
    )
    profile_boxes: list[Box] = []
    for key, y, title, body, fill, stroke in profile_specs:
        profile = Box(
            key,
            1260,
            y,
            520,
            170,
            title,
            body,
            fill=fill,
            stroke=stroke,
            title_size=32,
            body_size=27,
            wrap_chars=38,
            title_align="middle",
            body_align="middle",
            compact=True,
        )
        profile_boxes.append(profile)

    calendar_history_profile = Box(
        "calendar-history-profile",
        1260,
        965,
        520,
        190,
        "Calendar/history profiles",
        "Full and Paired cohorts",
        fill=REFERENCE_PROFILE_FILL,
        stroke=REFERENCE_PROFILE_STROKE,
        title_size=31,
        body_size=25,
        wrap_chars=42,
        title_align="middle",
        body_align="middle",
        compact=True,
        accessible_name=(
            "Full-cohort and paired-cohort calendar and outage-history profiles"
        ),
    )

    profile_routing = Box(
        "profile-routing",
        1830,
        430,
        320,
        260,
        "Evaluation matrix",
        (
            "two held-out splits\n"
            "model-specific target and profile coverage\n"
            "72 onset cells"
        ),
        fill=MODEL_ROUTING_FILL,
        stroke=MODEL_ROUTING_STROKE,
        title_size=28,
        body_size=23,
        wrap_chars=20,
        title_align="middle",
        body_align="middle",
        compact=True,
    )

    model_specs = (
        (
            "lightgbm-model",
            180,
            "LightGBM",
            (
                "Primary nonlinear classifier\n"
                "9 onset + 9 active windows\n"
                "standard profiles; calendar/history onset"
            ),
        ),
        (
            "logistic-model",
            470,
            "Logistic regression",
            (
                "Linear onset baseline\n"
                "9 windows; four standard profiles"
            ),
        ),
        (
            "persistence-model",
            760,
            "Current-state persistence rule",
            (
                "Active-state reference\n"
                "9 windows; Full and Paired profiles"
            ),
        ),
    )
    model_boxes: list[Box] = []
    for key, y, title, body in model_specs:
        model = Box(
            key,
            2220,
            y,
            720,
            210,
            title,
            body,
            fill=MODEL_FILL,
            stroke=MODEL_ROUTING_STROKE,
            title_size=32,
            body_size=27,
            wrap_chars=50,
            title_align="middle",
            body_align="middle",
            compact=True,
        )
        model_boxes.append(model)

    boxes: list[Box] = [
        feature_view,
        known_at_t_information_set,
        known_futures_information_set,
        *profile_boxes,
        calendar_history_profile,
        profile_routing,
        *model_boxes,
    ]
    connectors: list[Connector] = []

    information_bus_x = 520
    connectors.extend(
        (
            Connector(
                (
                    (feature_view.right, feature_view.center_y),
                    (information_bus_x, feature_view.center_y),
                ),
                width=4,
                arrow_end=False,
            ),
            Connector(
                (
                    (information_bus_x, feature_view.center_y),
                    (information_bus_x, known_at_t_information_set.center_y),
                    (
                        known_at_t_information_set.x,
                        known_at_t_information_set.center_y,
                    ),
                ),
                color=PRIMARY_INFORMATION_STROKE,
                width=4,
                key="feature-view-to-known-at-t",
            ),
            Connector(
                (
                    (information_bus_x, feature_view.center_y),
                    (information_bus_x, known_futures_information_set.center_y),
                    (
                        known_futures_information_set.x,
                        known_futures_information_set.center_y,
                    ),
                ),
                color=ORACLE_INFORMATION_STROKE,
                width=4,
                key="feature-view-to-known-futures",
            ),
        )
    )

    profile_bus_x = 1215
    connectors.extend(
        (
            Connector(
                (
                    (profile_bus_x, profile_boxes[0].center_y),
                    (profile_bus_x, calendar_history_profile.center_y),
                ),
                width=4,
                arrow_end=False,
            ),
        )
    )
    information_routes = (
        (
            known_at_t_information_set,
            PRIMARY_INFORMATION_STROKE,
            False,
            "known-at-t-to-profile-bus",
        ),
        (
            known_futures_information_set,
            ORACLE_INFORMATION_STROKE,
            False,
            "known-futures-to-profile-bus",
        ),
    )
    for information_set, color, dashed, key in information_routes:
        connectors.append(
            Connector(
                (
                    (information_set.right, information_set.center_y),
                    (profile_bus_x, information_set.center_y),
                ),
                color=color,
                width=4,
                dashed=dashed,
                arrow_end=False,
                key=key,
            )
        )
    for profile in profile_boxes:
        connectors.append(
            Connector(
                ((profile_bus_x, profile.center_y), (profile.x, profile.center_y)),
                width=4,
            )
        )
    connectors.append(
        Connector(
            (
                (profile_bus_x, calendar_history_profile.center_y),
                (calendar_history_profile.x, calendar_history_profile.center_y),
            ),
            width=4,
            key="information-sets-to-calendar-history-profile",
        )
    )

    model_by_key = {model.key: model for model in model_boxes}
    routing_bus_x = 1800
    connectors.append(
        Connector(
            (
                (routing_bus_x, profile_boxes[0].center_y),
                (routing_bus_x, calendar_history_profile.center_y),
            ),
            width=4,
            arrow_end=False,
        )
    )
    for profile in (*profile_boxes, calendar_history_profile):
        connectors.append(
            Connector(
                (
                    (profile.right, profile.center_y),
                    (routing_bus_x, profile.center_y),
                ),
                width=4,
                arrow_end=False,
            )
        )
    connectors.append(
        Connector(
            (
                (routing_bus_x, profile_routing.center_y),
                (profile_routing.x, profile_routing.center_y),
            ),
            width=4,
            key="profiles-to-evaluation-routing",
        )
    )
    route_specs = (
        ("lightgbm-model", -78, 2170),
        ("logistic-model", 15, 2170),
        ("persistence-model", 78, 2170),
    )
    for model_key, port_offset, channel_x in route_specs:
        model = model_by_key[model_key]
        routing_port_y = profile_routing.center_y + port_offset
        if routing_port_y == model.center_y:
            points = (
                (profile_routing.right, routing_port_y),
                (model.x, model.center_y),
            )
        else:
            points = (
                (profile_routing.right, routing_port_y),
                (channel_x, routing_port_y),
                (channel_x, model.center_y),
                (model.x, model.center_y),
            )
        connectors.append(
            Connector(
                points,
                width=4,
                key=f"profile-routing-to-{model_key}",
            )
        )

    labels = (
        TextLabel(260, 125, "Shared feature view", size=28, weight="700"),
        TextLabel(865, 125, "1 · Information sets", size=28, weight="700"),
        TextLabel(1520, 125, "2 · Cohorts and feature profiles", size=28, weight="700"),
        TextLabel(2580, 125, "3 · Target-specific evaluation", size=28, weight="700"),
        TextLabel(
            45,
            1280,
            "Analytical-role colours",
            size=23,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            2950,
            1280,
            "Blue = primary path · orange = look-ahead path",
            size=21,
            anchor="end",
        ),
    )
    legend = (
        LegendItem(
            45,
            1335,
            PRIMARY_INFORMATION_FILL,
            PRIMARY_INFORMATION_STROKE,
            "Primary theoretical set",
            text_size=23,
        ),
        LegendItem(
            610,
            1335,
            ORACLE_INFORMATION_FILL,
            ORACLE_INFORMATION_STROKE,
            "Look-ahead sensitivity",
            text_size=23,
        ),
        LegendItem(
            1220,
            1335,
            REFERENCE_PROFILE_FILL,
            REFERENCE_PROFILE_STROKE,
            "Reference profile/cohort",
            text_size=23,
        ),
        LegendItem(
            1780,
            1335,
            NO_PEGEL_PROFILE_FILL,
            NO_PEGEL_PROFILE_STROKE,
            "No-Pegel ablation",
            text_size=23,
        ),
        LegendItem(
            2290,
            1335,
            SMARD_PROFILE_FILL,
            SMARD_PROFILE_STROKE,
            "SMARD enhancement",
            text_size=23,
        ),
    )
    return Diagram(
        title="Information sets, model profiles and evaluation routes",
        subtitle="",
        description=(
            "analytics.timeseries_features supplies shared resource-hour predictors and targets. "
            "known_at_t is the Primary theoretical time-t set with 387 baseline candidate "
            "predictors; source publication delays, revisions and historical forecast issue "
            "times are not replayed. known_futures is the Retrospective look-ahead sensitivity "
            "with 674 baseline candidates (+287 later-realised), leakage-permitting and "
            "non-operational. The No-Pegel sensitivity uses fixed full-baseline rows: Pegel "
            "predictors removed, station ID and distance removed. The SMARD enhancement has "
            "10 plant-generation predictors added. Calendar/history profiles contain "
            "18 calendar + outage-history predictors and use the full cohort + paired cohort. "
            "LightGBM uses 9 start + 9 active windows and profiles: Full, No-Pegel, Paired, "
            "SMARD; calendar/history: Full + Paired · start only. Logistic regression is the "
            "Linear onset baseline with 9 start windows and profiles: Full, No-Pegel, Paired, "
            "SMARD. The Current-state persistence rule is a Non-anticipating active-state "
            "reference with 9 active windows and profiles: Full and Paired only. The Evaluation "
            "matrix uses chronological · resource-disjoint holdouts with model-specific target "
            "and profile coverage; calendar/history: 72 onset cells."
        ),
        boxes=tuple(boxes),
        connectors=tuple(connectors),
        labels=labels,
        legend=legend,
        width=MODEL_FLOW_WIDTH,
        height=MODEL_FLOW_HEIGHT,
        figure_width_inches=FLOW_FIGURE_WIDTH_INCHES,
    )


def build_model_flow_portrait_diagram() -> Diagram:
    """Build the compact thesis-page experimental-design overview."""

    feature_view = Box(
        "feature-view",
        250,
        140,
        900,
        105,
        "Shared resource-hour panel",
        "Predictors and target labels",
        fill=MODEL_INPUT_FILL,
        stroke=MODEL_INPUT_STROKE,
        title_size=26,
        body_size=20,
        wrap_chars=60,
        title_align="middle",
        body_align="middle",
        compact=True,
    )
    known_at_t_information_set = Box(
        "known-at-t-information-set",
        50,
        350,
        625,
        170,
        "Primary time-aligned set",
        (
            "known_at_t · time-t feature semantics\n"
            "No release-vintage replay; not operational as-of"
        ),
        fill=PRIMARY_INFORMATION_FILL,
        stroke=PRIMARY_INFORMATION_STROKE,
        title_size=25,
        body_size=19,
        wrap_chars=52,
        title_align="middle",
        body_align="middle",
        compact=True,
    )
    known_futures_information_set = Box(
        "known-futures-information-set",
        725,
        350,
        625,
        170,
        "Ex-post look-ahead set",
        (
            "known_futures · later-realised information\n"
            "Leakage-permitting; non-operational"
        ),
        fill=ORACLE_INFORMATION_FILL,
        stroke=ORACLE_INFORMATION_STROKE,
        title_size=25,
        body_size=19,
        wrap_chars=52,
        title_align="middle",
        body_align="middle",
        compact=True,
    )
    predictor_badges = (
        Box(
            "known-at-t-predictor-count",
            485,
            365,
            165,
            38,
            "387 predictors",
            fill="#ffffff",
            stroke=PRIMARY_INFORMATION_STROKE,
            title_size=14,
            compact=True,
            stroke_width=2,
            accessible_name="387 baseline candidate predictors",
        ),
        Box(
            "known-futures-predictor-count",
            1160,
            365,
            165,
            38,
            "674 predictors",
            fill="#ffffff",
            stroke=ORACLE_INFORMATION_STROKE,
            title_size=14,
            compact=True,
            stroke_width=2,
            accessible_name=(
                "674 baseline candidates including 287 later-realised predictors"
            ),
        ),
    )
    profile_scope = Box(
        "information-basis-profile-scope",
        240,
        565,
        920,
        75,
        "Both information bases × every comparison profile",
        "Profiles are constructed and evaluated separately under each basis",
        fill="#ffffff",
        stroke=MODEL_ROUTING_STROKE,
        title_size=21,
        body_size=17,
        wrap_chars=74,
        title_align="middle",
        body_align="middle",
        compact=True,
    )

    full_cohort_family = Box(
        "full-cohort-comparison-family",
        50,
        740,
        630,
        85,
        "Full-cohort gauge comparison",
        "Row cohort: all eligible resource-hours",
        fill="#f8fafc",
        stroke=MODEL_ROUTING_STROKE,
        title_size=23,
        body_size=18,
        wrap_chars=48,
        title_align="middle",
        body_align="middle",
        compact=True,
    )
    paired_cohort_family = Box(
        "paired-smard-comparison-family",
        720,
        740,
        630,
        85,
        "Paired generation-data comparison",
        "Rows with complete baseline and SMARD generation coverage",
        fill="#f8fafc",
        stroke=MODEL_ROUTING_STROKE,
        title_size=23,
        body_size=18,
        wrap_chars=56,
        title_align="middle",
        body_align="middle",
        compact=True,
    )
    profile_boxes = (
        Box(
            "full-baseline-profile",
            50,
            855,
            295,
            100,
            "Baseline",
            "Baseline predictors",
            fill=REFERENCE_PROFILE_FILL,
            stroke=REFERENCE_PROFILE_STROKE,
            title_size=22,
            body_size=18,
            wrap_chars=24,
            title_align="middle",
            body_align="middle",
            compact=True,
        ),
        Box(
            "no-pegel-baseline-profile",
            385,
            855,
            295,
            100,
            "No-gauge ablation",
            "Gauge-derived predictors removed",
            fill=NO_PEGEL_PROFILE_FILL,
            stroke=NO_PEGEL_PROFILE_STROKE,
            title_size=22,
            body_size=18,
            wrap_chars=28,
            title_align="middle",
            body_align="middle",
            compact=True,
            accessible_name="No-gauge ablation",
        ),
        Box(
            "paired-baseline-profile",
            720,
            855,
            295,
            100,
            "Paired baseline",
            "Baseline predictors",
            fill=REFERENCE_PROFILE_FILL,
            stroke=REFERENCE_PROFILE_STROKE,
            title_size=22,
            body_size=18,
            wrap_chars=24,
            title_align="middle",
            body_align="middle",
            compact=True,
        ),
        Box(
            "smard-profile",
            1055,
            855,
            295,
            100,
            "SMARD-enhanced",
            "+10 plant-generation predictors",
            fill=SMARD_PROFILE_FILL,
            stroke=SMARD_PROFILE_STROKE,
            title_size=22,
            body_size=18,
            wrap_chars=28,
            title_align="middle",
            body_align="middle",
            compact=True,
        ),
    )

    target_variants = Box(
        "target-variants",
        50,
        1080,
        630,
        120,
        "Target variants",
        "Onset: 9 label windows\nActive state: 9 label windows",
        fill="#f8fafc",
        stroke=MODEL_ROUTING_STROKE,
        title_size=23,
        body_size=19,
        wrap_chars=46,
        title_align="middle",
        body_align="middle",
        compact=True,
    )
    holdout_schemes = Box(
        "holdout-schemes",
        720,
        1080,
        630,
        120,
        "Two held-out evaluation schemes",
        "Chronological split\nResource-disjoint split",
        fill="#f8fafc",
        stroke=MODEL_ROUTING_STROKE,
        title_size=23,
        body_size=19,
        wrap_chars=46,
        title_align="middle",
        body_align="middle",
        compact=True,
    )

    table_stroke = "#cbd5e1"

    def matrix_cell(
        key: str,
        x: int,
        y: int,
        width: int,
        height: int,
        text: str,
        *,
        fill: str = "#ffffff",
        text_size: int = 19,
        accessible_name: str | None = None,
    ) -> Box:
        return Box(
            key,
            x,
            y,
            width,
            height,
            text,
            fill=fill,
            stroke=table_stroke,
            title_size=text_size,
            title_align="middle",
            compact=True,
            stroke_width=2,
            corner_radius=0,
            accessible_name=accessible_name,
        )

    matrix_boxes: list[Box] = [
        matrix_cell(
            "coverage-matrix-model-header",
            50,
            1335,
            220,
            115,
            "Model",
            fill=MODEL_ROUTING_FILL,
        ),
        matrix_cell(
            "coverage-matrix-route-header",
            270,
            1335,
            180,
            115,
            "Profile route",
            fill=MODEL_ROUTING_FILL,
            text_size=18,
        ),
        matrix_cell(
            "coverage-matrix-profile-group",
            450,
            1335,
            550,
            55,
            "Cohort/profile coverage",
            fill=MODEL_ROUTING_FILL,
            text_size=18,
        ),
        matrix_cell(
            "coverage-matrix-target-group",
            1000,
            1335,
            350,
            55,
            "Target variants",
            fill=MODEL_ROUTING_FILL,
            text_size=18,
        ),
    ]
    column_specs = (
        ("full", 450, 140, "Full"),
        ("no-gauge", 590, 135, "No-gauge"),
        ("paired", 725, 140, "Paired"),
        ("smard", 865, 135, "SMARD"),
        ("onset", 1000, 175, "Onset"),
        ("active", 1175, 175, "Active"),
    )
    matrix_boxes.extend(
        matrix_cell(
            f"coverage-matrix-{key}-header",
            x,
            1390,
            width,
            60,
            label,
            fill="#f8fafc",
            text_size=17,
        )
        for key, x, width, label in column_specs
    )
    coverage_rows = (
        (
            "lightgbm",
            "LightGBM",
            "Standard\nprofiles",
            ("✓", "✓", "✓", "✓", "✓", "✓"),
        ),
        (
            "lightgbm-calendar-history",
            None,
            "Calendar/history\nprofiles",
            ("✓", "–", "✓", "–", "✓", "–"),
        ),
        (
            "logistic-regression",
            "Logistic regression",
            "Standard\nprofiles",
            ("✓", "✓", "✓", "✓", "✓", "–"),
        ),
        (
            "persistence",
            "Persistence",
            "Reference\nprofiles",
            ("✓", "–", "✓", "–", "–", "✓"),
        ),
    )
    for row_index, (row_key, model_label, route_label, coverage) in enumerate(
        coverage_rows
    ):
        row_y = 1450 + row_index * 80
        if model_label is not None:
            model_cell_height = 160 if row_key == "lightgbm" else 80
            matrix_boxes.append(
                matrix_cell(
                    f"coverage-matrix-{row_key}-label",
                    50,
                    row_y,
                    220,
                    model_cell_height,
                    model_label,
                    fill="#f8fafc",
                    text_size=17,
                )
            )
        matrix_boxes.append(
            matrix_cell(
                f"coverage-matrix-{row_key}-route",
                270,
                row_y,
                180,
                80,
                route_label,
                fill="#f8fafc",
                text_size=15,
            )
        )
        for (column_key, x, width, column_label), symbol in zip(
            column_specs, coverage, strict=True
        ):
            status = "included" if symbol == "✓" else "not included"
            accessible_model_label = model_label or "LightGBM"
            matrix_boxes.append(
                matrix_cell(
                    f"coverage-matrix-{row_key}-{column_key}",
                    x,
                    row_y,
                    width,
                    80,
                    symbol,
                    text_size=24,
                    accessible_name=(
                        f"{accessible_model_label}, {route_label.replace(chr(10), ' ')}, "
                        f"{column_label}: {status}"
                    ),
                )
            )

    connectors: list[Connector] = [
        Connector(
            (
                (feature_view.center_x, feature_view.bottom),
                (feature_view.center_x, 285),
            ),
            width=4,
            arrow_end=False,
        ),
        Connector(
            (
                (feature_view.center_x, 285),
                (known_at_t_information_set.center_x, 285),
                (known_at_t_information_set.center_x, known_at_t_information_set.y),
            ),
            color=PRIMARY_INFORMATION_STROKE,
            width=4,
            key="feature-view-to-known-at-t",
        ),
        Connector(
            (
                (feature_view.center_x, 285),
                (known_futures_information_set.center_x, 285),
                (
                    known_futures_information_set.center_x,
                    known_futures_information_set.y,
                ),
            ),
            color=ORACLE_INFORMATION_STROKE,
            width=4,
            key="feature-view-to-known-futures",
        ),
        Connector(
            (
                (
                    known_at_t_information_set.center_x,
                    known_at_t_information_set.bottom,
                ),
                (known_at_t_information_set.center_x, 540),
                (500, 540),
                (500, profile_scope.y),
            ),
            color=PRIMARY_INFORMATION_STROKE,
            width=4,
            key="known-at-t-to-profile-scope",
        ),
        Connector(
            (
                (
                    known_futures_information_set.center_x,
                    known_futures_information_set.bottom,
                ),
                (known_futures_information_set.center_x, 540),
                (900, 540),
                (900, profile_scope.y),
            ),
            color=ORACLE_INFORMATION_STROKE,
            width=4,
            key="known-futures-to-profile-scope",
        ),
        Connector(
            (
                (profile_scope.center_x, profile_scope.bottom),
                (profile_scope.center_x, 725),
            ),
            width=4,
            arrow_end=False,
        ),
    ]
    for family, key in (
        (full_cohort_family, "scope-to-full-cohort-family"),
        (paired_cohort_family, "scope-to-paired-cohort-family"),
    ):
        connectors.append(
            Connector(
                (
                    (profile_scope.center_x, 725),
                    (family.center_x, 725),
                    (family.center_x, family.y),
                ),
                width=4,
                key=key,
            )
        )
    for family, children in (
        (full_cohort_family, profile_boxes[:2]),
        (paired_cohort_family, profile_boxes[2:]),
    ):
        for child in children:
            connectors.append(
                Connector(
                    (
                        (family.center_x, family.bottom),
                        (family.center_x, 840),
                        (child.center_x, 840),
                        (child.center_x, child.y),
                    ),
                    width=3,
                )
            )

    profile_bus_y = 985
    for profile in profile_boxes:
        connectors.append(
            Connector(
                ((profile.center_x, profile.bottom), (profile.center_x, profile_bus_y)),
                width=3,
                arrow_end=False,
            )
        )
    connectors.extend(
        (
            Connector(
                (
                    (profile_boxes[0].center_x, profile_bus_y),
                    (profile_boxes[-1].center_x, profile_bus_y),
                ),
                width=3,
                arrow_end=False,
            ),
            Connector(
                ((700, profile_bus_y), (700, 1055)),
                width=4,
                arrow_end=False,
            ),
            Connector(
                (
                    (700, 1055),
                    (target_variants.center_x, 1055),
                    (target_variants.center_x, target_variants.y),
                ),
                width=4,
                key="profiles-to-target-variants",
            ),
            Connector(
                (
                    (700, 1055),
                    (holdout_schemes.center_x, 1055),
                    (holdout_schemes.center_x, holdout_schemes.y),
                ),
                width=4,
                key="profiles-to-holdout-schemes",
            ),
            Connector(
                (
                    (target_variants.center_x, target_variants.bottom),
                    (target_variants.center_x, 1250),
                    (700, 1250),
                ),
                width=4,
                arrow_end=False,
            ),
            Connector(
                (
                    (holdout_schemes.center_x, holdout_schemes.bottom),
                    (holdout_schemes.center_x, 1250),
                    (700, 1250),
                ),
                width=4,
                arrow_end=False,
            ),
            Connector(
                ((700, 1250), (700, 1335)),
                width=4,
                key="evaluation-to-coverage-matrix",
            ),
        )
    )

    labels = (
        TextLabel(
            50,
            115,
            "1 · Shared resource-hour panel",
            size=21,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            50,
            320,
            "2 · Information basis",
            size=21,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            50,
            690,
            "3 · Row cohorts and predictor-profile comparisons",
            size=21,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            50,
            1045,
            "4 · Target variants and evaluation schemes",
            size=21,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            50,
            1305,
            "5 · Model × profile and target evaluation matrix",
            size=21,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            30,
            1840,
            "Analytical-role colours",
            size=19,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            1370,
            1840,
            "Blue = primary path · orange = ex-post path",
            size=15,
            anchor="end",
        ),
    )
    legend = (
        LegendItem(
            30,
            1895,
            PRIMARY_INFORMATION_FILL,
            PRIMARY_INFORMATION_STROKE,
            "Primary set",
            text_size=18,
        ),
        LegendItem(
            265,
            1895,
            ORACLE_INFORMATION_FILL,
            ORACLE_INFORMATION_STROKE,
            "Ex-post set",
            text_size=18,
        ),
        LegendItem(
            500,
            1895,
            REFERENCE_PROFILE_FILL,
            REFERENCE_PROFILE_STROKE,
            "Baseline profile",
            text_size=18,
        ),
        LegendItem(
            760,
            1895,
            NO_PEGEL_PROFILE_FILL,
            NO_PEGEL_PROFILE_STROKE,
            "No-gauge ablation",
            text_size=18,
        ),
        LegendItem(
            1060,
            1895,
            SMARD_PROFILE_FILL,
            SMARD_PROFILE_STROKE,
            "SMARD enhancement",
            text_size=18,
        ),
    )
    return Diagram(
        title="Experimental design: information sets, profiles, and evaluation routes",
        subtitle="",
        description=(
            "A shared resource-hour panel feeds a primary time-aligned information set and an "
            "ex-post look-ahead set. The primary set follows time-t feature semantics, but release "
            "vintages and publication delays are not reconstructed, so it is not an operational "
            "historical as-of simulation. Every comparison profile is constructed separately under "
            "both information bases. The full-cohort comparison holds eligible rows fixed while "
            "removing gauge-derived predictors; the paired generation-data comparison holds the "
            "intersection cohort fixed while adding 10 SMARD plant-generation predictors. The "
            "same LightGBM model family also evaluates a 72-cell calendar/history profile route "
            "using 18 plant-type, calendar, current-outage-state and causal outage-history predictors "
            "on both the full and paired cohorts under both information bases. Nine "
            "onset-label and nine active-state label windows are evaluated with separate chronological "
            "and resource-disjoint holdouts. The evaluation matrix includes every supported model, "
            "profile, and target combination."
        ),
        boxes=(
            feature_view,
            known_at_t_information_set,
            known_futures_information_set,
            *predictor_badges,
            profile_scope,
            full_cohort_family,
            paired_cohort_family,
            *profile_boxes,
            target_variants,
            holdout_schemes,
            *matrix_boxes,
        ),
        connectors=tuple(connectors),
        labels=labels,
        legend=legend,
        width=MODEL_FLOW_PORTRAIT_WIDTH,
        height=MODEL_FLOW_PORTRAIT_HEIGHT,
        figure_width_inches=PORTRAIT_FIGURE_WIDTH_INCHES,
        title_size=32,
    )


def render_svg(diagram: Diagram) -> str:
    """Render a diagram definition as accessible SVG text."""

    marker_colors = sorted(
        {connector.color for connector in diagram.connectors if connector.arrow_end}
    )
    marker_defs = "\n".join(
        (
            f'  <marker id="{_marker_id(color)}" markerWidth="8" markerHeight="6" '
            'refX="7" refY="3" orient="auto" markerUnits="strokeWidth">\n'
            f'    <path d="M 0 0 L 7 3 L 0 6 z" fill="{color}"/>\n'
            "  </marker>"
        )
        for color in marker_colors
    )
    connectors_svg = "\n".join(
        _connector(connector) for connector in diagram.connectors
    )
    boxes_svg = "\n".join(_box(box) for box in diagram.boxes)
    labels_svg = "\n".join(_label(label) for label in diagram.labels)
    legend_svg = "\n".join(_legend_item(item) for item in diagram.legend)
    subtitle_svg = ""
    if diagram.subtitle:
        subtitle_svg = _text_block(
            diagram.subtitle_margin,
            diagram.subtitle_y,
            diagram.width - 2 * diagram.subtitle_margin,
            [diagram.subtitle],
            font_size=diagram.subtitle_size,
            fill=TEXT_MUTED,
        )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{diagram.width}" height="{diagram.height}" viewBox="0 0 {diagram.width} {diagram.height}" role="img" aria-labelledby="title desc">
<title id="title">{escape(diagram.title)}</title>
<desc id="desc">{escape(diagram.description)}</desc>
<defs>
{marker_defs}
</defs>
<rect x="0" y="0" width="{diagram.width}" height="{diagram.height}" fill="#ffffff"/>
{_text_block(0, diagram.title_y, diagram.width, [diagram.title], font_size=diagram.title_size, weight="700")}
{subtitle_svg}
{connectors_svg}
{boxes_svg}
{labels_svg}
{legend_svg}
</svg>
"""


def build_data_flow_svg() -> str:
    """Return the source-to-timeseries SVG document."""

    return render_svg(build_data_flow_diagram())


def build_model_flow_svg() -> str:
    """Return the model-preparation and evaluation SVG document."""

    return render_svg(build_model_flow_diagram())


def build_model_flow_portrait_svg() -> str:
    """Return the portrait model-preparation and evaluation SVG document."""

    return render_svg(build_model_flow_portrait_diagram())


def _font_points(size: int, diagram: Diagram) -> float:
    return size * diagram.figure_width_inches * 72 / diagram.width


def _draw_matplotlib_box(ax: object, box: Box, diagram: Diagram) -> None:
    from matplotlib.patches import FancyBboxPatch

    rectangle = FancyBboxPatch(
        (box.x, box.y),
        box.width,
        box.height,
        boxstyle=f"round,pad=0,rounding_size={box.corner_radius}",
        facecolor=box.fill,
        edgecolor=box.stroke,
        linewidth=max(0.8, box.stroke_width * 0.45),
    )
    ax.add_patch(rectangle)
    title_lines, body_lines, title_y, body_y = _box_text_layout(box)
    pad_x = 20 if box.compact else 26

    def draw_lines(
        lines: list[str],
        y: float,
        size: int,
        align: str,
        color: str,
        weight: str,
    ) -> None:
        if align == "middle":
            text_x = box.center_x
            horizontal_alignment = "center"
        else:
            text_x = box.x + pad_x
            horizontal_alignment = "left"
        for index, line in enumerate(lines):
            ax.text(
                text_x,
                y + index * size * 1.2,
                line,
                color=color,
                fontsize=_font_points(size, diagram),
                fontfamily=MATPLOTLIB_FONT,
                fontweight=weight,
                horizontalalignment=horizontal_alignment,
                verticalalignment="baseline",
            )

    draw_lines(title_lines, title_y, box.title_size, box.title_align, TEXT_DARK, "bold")
    draw_lines(body_lines, body_y, box.body_size, box.body_align, TEXT_BODY, "normal")


def _draw_matplotlib_connector(ax: object, connector: Connector) -> None:
    from matplotlib.patches import Polygon

    x_values = [point[0] for point in connector.points]
    y_values = [point[1] for point in connector.points]
    linestyle: object = (0, (4, 3)) if connector.dashed else "solid"
    ax.plot(
        x_values,
        y_values,
        color=connector.color,
        linewidth=max(0.8, connector.width * 0.45),
        linestyle=linestyle,
        solid_capstyle="round",
        solid_joinstyle="round",
    )
    if not connector.arrow_end:
        return

    (x1, y1), (x2, y2) = connector.points[-2:]
    dx = x2 - x1
    dy = y2 - y1
    length = (dx * dx + dy * dy) ** 0.5
    if length == 0:
        return
    unit_x = dx / length
    unit_y = dy / length
    perpendicular_x = -unit_y
    perpendicular_y = unit_x
    head_length = 18 + connector.width
    head_width = 14 + connector.width
    base_x = x2 - unit_x * head_length
    base_y = y2 - unit_y * head_length
    arrowhead = Polygon(
        (
            (x2, y2),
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
        facecolor=connector.color,
        edgecolor=connector.color,
        linewidth=0,
    )
    ax.add_patch(arrowhead)


def render_matplotlib(diagram: Diagram, output_path: Path, *, dpi: int = 300) -> None:
    """Render a diagram as vector PDF or high-resolution PNG.

    Args:
        diagram: Declarative diagram definition.
        output_path: Target path ending in ``.pdf`` or ``.png``.
        dpi: Raster resolution for PNG output.
    """

    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.patches import FancyBboxPatch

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
    if diagram.subtitle:
        ax.text(
            diagram.width / 2,
            diagram.subtitle_y,
            diagram.subtitle,
            color=TEXT_MUTED,
            fontsize=_font_points(diagram.subtitle_size, diagram),
            fontfamily=MATPLOTLIB_FONT,
            horizontalalignment="center",
            verticalalignment="baseline",
        )
    for connector in diagram.connectors:
        _draw_matplotlib_connector(ax, connector)
    for box in diagram.boxes:
        _draw_matplotlib_box(ax, box, diagram)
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
    for item in diagram.legend:
        swatch_size = item.swatch_size
        swatch = FancyBboxPatch(
            (item.x, item.y - swatch_size + 5),
            swatch_size,
            swatch_size,
            boxstyle="round,pad=0,rounding_size=4",
            facecolor=item.fill,
            edgecolor=item.stroke,
            linewidth=1,
        )
        ax.add_patch(swatch)
        ax.text(
            item.x + swatch_size + 12,
            item.y,
            item.text,
            color=TEXT_BODY,
            fontsize=_font_points(item.text_size, diagram),
            fontfamily=MATPLOTLIB_FONT,
            horizontalalignment="left",
            verticalalignment="baseline",
        )

    metadata = {
        "Title": diagram.title,
        "Subject": diagram.description,
        "Creator": "docs.scripts.generate_data_flow_diagram",
    }
    figure.savefig(
        output_path, format=suffix.removeprefix("."), dpi=dpi, metadata=metadata
    )
    plt.close(figure)


def _absolute_path(path: Path) -> Path:
    return path if path.is_absolute() else Path.cwd() / path


def write_diagram_assets(
    data_output_path: Path,
    model_output_path: Path,
    *,
    model_portrait_output_path: Path | None = None,
    data_pdf_output: Path | None = None,
    data_png_output: Path | None = None,
    model_pdf_output: Path | None = None,
    model_png_output: Path | None = None,
    model_portrait_pdf_output: Path | None = None,
    model_portrait_png_output: Path | None = None,
    thesis_images_dir: Path | None = None,
) -> list[Path]:
    """Write the data SVG and both model-layout SVGs plus optional assets.

    Args:
        data_output_path: Source-to-timeseries SVG output path.
        model_output_path: Landscape timeseries-to-model SVG output path.
        model_portrait_output_path: Portrait timeseries-to-model SVG output
            path. Defaults beside ``model_output_path`` with a ``_portrait``
            suffix.
        data_pdf_output: Optional standalone data-flow PDF output path.
        data_png_output: Optional standalone data-flow PNG output path.
        model_pdf_output: Optional standalone landscape model-flow PDF path.
        model_png_output: Optional standalone landscape model-flow PNG path.
        model_portrait_pdf_output: Optional standalone portrait model-flow PDF
            output path.
        model_portrait_png_output: Optional standalone portrait model-flow PNG
            output path.
        thesis_images_dir: Optional thesis image directory receiving matching
            SVG/PDF/PNG files for all three diagram layouts.

    Returns:
        Paths written by the generator, in deterministic order.
    """

    data_diagram = build_data_flow_diagram()
    model_diagram = build_model_flow_diagram()
    model_portrait_diagram = build_model_flow_portrait_diagram()
    if model_portrait_output_path is None:
        model_portrait_output_path = model_output_path.with_name(
            f"{model_output_path.stem}_portrait{model_output_path.suffix}"
        )
    targets: list[tuple[Path, Diagram]] = [
        (_absolute_path(data_output_path), data_diagram),
        (_absolute_path(model_output_path), model_diagram),
        (_absolute_path(model_portrait_output_path), model_portrait_diagram),
    ]

    if data_pdf_output is not None:
        targets.append((_absolute_path(data_pdf_output), data_diagram))
    if data_png_output is not None:
        targets.append((_absolute_path(data_png_output), data_diagram))
    if model_pdf_output is not None:
        targets.append((_absolute_path(model_pdf_output), model_diagram))
    if model_png_output is not None:
        targets.append((_absolute_path(model_png_output), model_diagram))
    if model_portrait_pdf_output is not None:
        targets.append(
            (_absolute_path(model_portrait_pdf_output), model_portrait_diagram)
        )
    if model_portrait_png_output is not None:
        targets.append(
            (_absolute_path(model_portrait_png_output), model_portrait_diagram)
        )

    if thesis_images_dir is not None:
        thesis_dir = _absolute_path(thesis_images_dir)
        thesis_diagrams = (
            (thesis_dir / DEFAULT_DATA_FLOW_OUTPUT.stem, data_diagram),
            (thesis_dir / DEFAULT_MODEL_FLOW_OUTPUT.stem, model_diagram),
            (
                thesis_dir / DEFAULT_MODEL_FLOW_PORTRAIT_OUTPUT.stem,
                model_portrait_diagram,
            ),
        )
        for stem, diagram in thesis_diagrams:
            for suffix in (".svg", ".pdf", ".png"):
                targets.append((stem.with_suffix(suffix), diagram))

    written: list[Path] = []
    seen: set[Path] = set()
    for target, diagram in targets:
        resolved = target.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.suffix.lower() == ".svg":
            target.write_text(render_svg(diagram), encoding="utf-8", newline="\n")
        else:
            render_matplotlib(diagram, target)
        written.append(target)
    return written


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate source-to-timeseries and timeseries-to-model flow assets."
    )
    parser.add_argument(
        "--data-output",
        type=Path,
        default=DEFAULT_DATA_FLOW_OUTPUT,
        help=(
            "Source-to-timeseries SVG path. Defaults to "
            f"{DEFAULT_DATA_FLOW_OUTPUT.relative_to(PROJECT_ROOT)}."
        ),
    )
    parser.add_argument(
        "--model-output",
        type=Path,
        default=DEFAULT_MODEL_FLOW_OUTPUT,
        help=(
            "Timeseries-to-model SVG path. Defaults to "
            f"{DEFAULT_MODEL_FLOW_OUTPUT.relative_to(PROJECT_ROOT)}."
        ),
    )
    parser.add_argument(
        "--model-portrait-output",
        type=Path,
        default=DEFAULT_MODEL_FLOW_PORTRAIT_OUTPUT,
        help=(
            "Portrait timeseries-to-model SVG path. Defaults to "
            f"{DEFAULT_MODEL_FLOW_PORTRAIT_OUTPUT.relative_to(PROJECT_ROOT)}."
        ),
    )
    parser.add_argument(
        "--data-pdf-output", type=Path, help="Optional data-flow vector PDF path."
    )
    parser.add_argument(
        "--data-png-output", type=Path, help="Optional data-flow 300 dpi PNG path."
    )
    parser.add_argument(
        "--model-pdf-output", type=Path, help="Optional model-flow vector PDF path."
    )
    parser.add_argument(
        "--model-png-output", type=Path, help="Optional model-flow 300 dpi PNG path."
    )
    parser.add_argument(
        "--model-portrait-pdf-output",
        type=Path,
        help="Optional portrait model-flow vector PDF path.",
    )
    parser.add_argument(
        "--model-portrait-png-output",
        type=Path,
        help="Optional portrait model-flow 300 dpi PNG path.",
    )
    parser.add_argument(
        "--thesis-images-dir",
        type=Path,
        help="Also write matching SVG, vector PDF, and PNG thesis assets here.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    written = write_diagram_assets(
        args.data_output,
        args.model_output,
        model_portrait_output_path=args.model_portrait_output,
        data_pdf_output=args.data_pdf_output,
        data_png_output=args.data_png_output,
        model_pdf_output=args.model_pdf_output,
        model_png_output=args.model_png_output,
        model_portrait_pdf_output=args.model_portrait_pdf_output,
        model_portrait_png_output=args.model_portrait_png_output,
        thesis_images_dir=args.thesis_images_dir,
    )
    for path in written:
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
