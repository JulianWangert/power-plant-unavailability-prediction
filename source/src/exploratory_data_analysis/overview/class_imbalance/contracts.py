"""Class-imbalance labels, stage metadata, and output contracts."""

from __future__ import annotations

from dataclasses import dataclass

from exploratory_data_analysis.common import NO_OUTAGE, OUTAGE_TYPES, STATUS_COLORS
from exploratory_data_analysis.output_contract import eda_output_layout


OUTPUT_LAYOUT = eda_output_layout("overview", "class_imbalance")
OUTPUT_DIR = OUTPUT_LAYOUT.root
DEFAULT_SCHEMA = "analytics"
TARGET_NEGATIVE_LABEL = "No new unplanned start"
TARGET_POSITIVE_LABEL = "New unplanned start"
UNKNOWN_PSR_TYPE = "Unknown"
UNKNOWN_DOC_TYPE = "Unknown doc_type"
INTERVAL_HOURS_15MIN = 0.25
ANALYTICS_START_TARGET_WINDOWS: tuple[tuple[int, int], ...] = (
    (0, 1),
    (1, 2),
    (2, 4),
    (4, 8),
    (8, 16),
    (16, 32),
    (32, 64),
    (64, 96),
    (96, 168),
)
POSITIVE_CLASS_LABELS = {"Unplanned outage", TARGET_POSITIVE_LABEL}
PLANNED_CLASS_LABEL = "Planned maintenance"
ONGOING_PLANNED_LABEL = "Ongoing planned maintenance"
ONGOING_UNPLANNED_LABEL = "Ongoing unplanned outage"
CURRENT_STATUS_CLASS_LABELS = (NO_OUTAGE, *OUTAGE_TYPES)
START_EVENT_CLASS_LABELS = (
    NO_OUTAGE,
    ONGOING_PLANNED_LABEL,
    ONGOING_UNPLANNED_LABEL,
    PLANNED_CLASS_LABEL,
    "Unplanned outage",
)
PLOT_CLASS_ORDER = [
    NO_OUTAGE,
    ONGOING_PLANNED_LABEL,
    ONGOING_UNPLANNED_LABEL,
    PLANNED_CLASS_LABEL,
    "Unplanned outage",
    TARGET_NEGATIVE_LABEL,
    TARGET_POSITIVE_LABEL,
]
START_EVENT_PLOT_CLASS_ORDER = [
    NO_OUTAGE,
    ONGOING_PLANNED_LABEL,
    ONGOING_UNPLANNED_LABEL,
    PLANNED_CLASS_LABEL,
    "Unplanned outage",
]
DOC_TYPE_ORDER = [
    "Production unavailability",
    "Generation unavailability",
    UNKNOWN_DOC_TYPE,
]
CLASS_COLORS = {
    **STATUS_COLORS,
    ONGOING_PLANNED_LABEL: "#d8b365",
    ONGOING_UNPLANNED_LABEL: "#c98a83",
    TARGET_NEGATIVE_LABEL: "#9ecae1",
    TARGET_POSITIVE_LABEL: STATUS_COLORS["Unplanned outage"],
}
STAGE_META_COLUMNS = [
    "stage_order",
    "stage_key",
    "stage_label",
    "source_table",
    "aggregation_level",
    "observation_unit",
    "target_definition",
    "stage_group",
]
COUNT_COLUMNS = [
    "observation_count",
    "event_count",
    "resource_count",
    "duration_hours",
    "revision_count",
]
PSR_RESOURCE_COUNT_COLUMN = "psr_resource_count"


@dataclass(frozen=True)
class StageDefinition:
    stage_order: int
    stage_key: str
    stage_label: str
    source_table: str
    aggregation_level: str
    observation_unit: str
    target_definition: str
    expected_classes: tuple[str, ...]
    stage_group: str = "core"
    include_in_core_plot: bool = False
    window_label: str | None = None
