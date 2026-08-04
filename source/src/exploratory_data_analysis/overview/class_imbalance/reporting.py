"""Class-imbalance CSV, chart, and Markdown reporting helpers."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from exploratory_data_analysis.common import DEFAULT_MIN_ANALYSIS_YEAR, NO_OUTAGE
from exploratory_data_analysis.overview.class_imbalance.contracts import (
    CLASS_COLORS,
    DOC_TYPE_ORDER,
    ONGOING_PLANNED_LABEL,
    ONGOING_UNPLANNED_LABEL,
    PLANNED_CLASS_LABEL,
    PLOT_CLASS_ORDER,
    PSR_RESOURCE_COUNT_COLUMN,
    START_EVENT_PLOT_CLASS_ORDER,
)


START_EVENT_DISPLAY_LABELS = {
    NO_OUTAGE: "No outage",
    ONGOING_PLANNED_LABEL: "Ongoing planned outage",
    ONGOING_UNPLANNED_LABEL: "Ongoing unplanned outage",
    PLANNED_CLASS_LABEL: "New planned outage start",
    "Unplanned outage": "New unplanned outage start",
}
ZOOM_START_DISPLAY_LABELS = {
    PLANNED_CLASS_LABEL: "New planned start",
    "Unplanned outage": "New unplanned start",
}


def save_csv(frame: pd.DataFrame, output_path: Path) -> None:
    """Save csv."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output_path, index=False)


def _format_number(value: object, digits: int = 1) -> str:
    if pd.isna(value):
        return "n/a"
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isinf(numeric):
        return "inf"
    if abs(numeric - round(numeric)) < 1e-9:
        return f"{int(round(numeric)):,}"
    return f"{numeric:,.{digits}f}"


def _format_compact_count(value: object) -> str:
    if pd.isna(value):
        return "n/a"
    numeric = float(value)
    if math.isinf(numeric):
        return "inf"
    for threshold, suffix in ((1_000_000, "m"), (1_000, "k")):
        if abs(numeric) >= threshold:
            compact = f"{numeric / threshold:.2f}".rstrip("0").rstrip(".")
            return f"{compact}{suffix}"
    return _format_number(numeric, 0)


def _format_unit_count(value: object) -> str:
    if pd.isna(value):
        return "n/a units"
    numeric = float(value)
    unit_label = "unit" if abs(numeric - 1) < 1e-9 else "units"
    return f"{_format_number(numeric, 0)} {unit_label}"


def frame_to_markdown(frame: pd.DataFrame, *, max_rows: int = 20) -> str:
    """Render a DataFrame as a compact Markdown table."""
    if frame.empty:
        return "_No rows._"
    display = frame.head(max_rows).copy()
    for column in display.columns:
        if pd.api.types.is_numeric_dtype(display[column]):
            display[column] = display[column].map(
                lambda value: _format_number(value, 2)
            )
        else:
            display[column] = display[column].astype(str)
    columns = [str(column) for column in display.columns]
    rows = display.to_numpy(dtype=object).tolist()
    widths = [
        max(len(columns[index]), *(len(str(row[index])) for row in rows))
        for index in range(len(columns))
    ]
    header = (
        "| "
        + " | ".join(
            columns[index].ljust(widths[index]) for index in range(len(columns))
        )
        + " |"
    )
    separator = (
        "| " + " | ".join("-" * widths[index] for index in range(len(columns))) + " |"
    )
    body = [
        "| "
        + " | ".join(
            str(row[index]).ljust(widths[index]) for index in range(len(columns))
        )
        + " |"
        for row in rows
    ]
    if len(frame) > max_rows:
        body.append(
            f"| ... {len(frame) - max_rows} more rows |" + " |" * (len(columns) - 1)
        )
    return "\n".join([header, separator, *body])


def _ordered_columns(columns: pd.Index, preferred_order: list[str]) -> list[str]:
    known = [label for label in preferred_order if label in columns]
    rest = sorted(str(label) for label in columns if label not in known)
    return [*known, *rest]


def _ordered_plot_columns(columns: pd.Index) -> list[str]:
    return _ordered_columns(columns, PLOT_CLASS_ORDER)


def _ordered_doc_type_columns(columns: pd.Index) -> list[str]:
    return _ordered_columns(columns, DOC_TYPE_ORDER)


def plot_psr_stage_share(
    by_psr_distribution: pd.DataFrame,
    *,
    stage_key: str,
    output_path: Path,
    title: str,
    top_n: int = 14,
) -> None:
    """Create and save psr stage share."""
    stage_frame = by_psr_distribution[
        by_psr_distribution["stage_key"] == stage_key
    ].copy()
    if stage_frame.empty:
        return
    totals = (
        stage_frame.groupby("psr_type", as_index=False)
        .agg(
            observation_count=("observation_count", "sum"),
            psr_resource_count=(PSR_RESOURCE_COUNT_COLUMN, "max"),
        )
        .sort_values(
            ["observation_count", "psr_type"], ascending=[False, True], kind="mergesort"
        )
        .head(top_n)
    )
    if totals.empty:
        return
    selected_psr = totals["psr_type"].tolist()
    plot_frame = stage_frame[stage_frame["psr_type"].isin(selected_psr)].copy()
    pivot = plot_frame.pivot_table(
        index="psr_type",
        columns="class_label",
        values="row_share_percent",
        aggfunc="sum",
        fill_value=0.0,
    ).reindex(index=list(reversed(selected_psr)))
    columns = _ordered_plot_columns(pivot.columns)
    pivot = pivot.reindex(columns=columns, fill_value=0.0)

    fig, ax = plt.subplots(figsize=(12, max(5.5, 0.48 * len(pivot) + 1.7)))
    y_positions = np.arange(len(pivot))
    left = np.zeros(len(pivot), dtype=float)
    for class_label in columns:
        values = pivot[class_label].to_numpy(dtype=float)
        ax.barh(
            y_positions,
            values,
            left=left,
            color=CLASS_COLORS.get(class_label, "#999999"),
            label=class_label,
            edgecolor="white",
            linewidth=0.5,
        )
        left += values
    total_by_psr = totals.set_index("psr_type")["observation_count"].to_dict()
    resources_by_psr = totals.set_index("psr_type")["psr_resource_count"].to_dict()
    ax.set_yticks(y_positions)
    ax.set_yticklabels(
        [
            (
                f"{psr_type}\n"
                f"(obs={_format_number(total_by_psr.get(psr_type, np.nan), 0)}, "
                f"EICs={_format_number(resources_by_psr.get(psr_type, np.nan), 0)})"
            )
            for psr_type in pivot.index.astype(str)
        ]
    )
    ax.set_xlabel("Share of observations within PSR type [%]")
    ax.set_xlim(0, 100)
    ax.set_title(title)
    ax.grid(True, axis="x", alpha=0.22)
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.26), ncol=2)
    fig.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def plot_new_outage_start_psr_share(
    by_psr_distribution: pd.DataFrame,
    *,
    stage_key: str,
    output_path: Path,
    title: str,
    top_n: int = 14,
) -> None:
    """Create and save a portrait PSR share plot with a zoomed start panel."""
    stage_frame = by_psr_distribution[
        by_psr_distribution["stage_key"] == stage_key
    ].copy()
    if stage_frame.empty:
        return
    totals = (
        stage_frame.groupby("psr_type", as_index=False)
        .agg(
            observation_count=("observation_count", "sum"),
            psr_resource_count=(PSR_RESOURCE_COUNT_COLUMN, "max"),
        )
        .sort_values(
            ["observation_count", "psr_type"], ascending=[False, True], kind="mergesort"
        )
        .head(top_n)
    )
    if totals.empty:
        return
    selected_psr = totals["psr_type"].tolist()
    plot_frame = stage_frame[stage_frame["psr_type"].isin(selected_psr)].copy()
    pivot = plot_frame.pivot_table(
        index="psr_type",
        columns="class_label",
        values="row_share_percent",
        aggfunc="sum",
        fill_value=0.0,
    ).reindex(index=list(reversed(selected_psr)))
    columns = _ordered_columns(pivot.columns, START_EVENT_PLOT_CLASS_ORDER)
    pivot = pivot.reindex(columns=columns, fill_value=0.0)
    start_columns = [
        label
        for label in (PLANNED_CLASS_LABEL, "Unplanned outage")
        if label in pivot.columns
    ]
    if not start_columns:
        plot_psr_stage_share(
            by_psr_distribution,
            stage_key=stage_key,
            output_path=output_path,
            title=title,
            top_n=top_n,
        )
        return

    fig_height = max(8.6, 0.7 * len(pivot) + 3.5)
    fig, (ax_full, ax_zoom) = plt.subplots(
        nrows=2,
        figsize=(7.6, fig_height),
    )
    y_positions = np.arange(len(pivot))
    left = np.zeros(len(pivot), dtype=float)
    for class_label in columns:
        values = pivot[class_label].to_numpy(dtype=float)
        ax_full.barh(
            y_positions,
            values,
            left=left,
            color=CLASS_COLORS.get(class_label, "#999999"),
            label=class_label,
            edgecolor="white",
            linewidth=0.5,
        )
        left += values

    total_by_psr = totals.set_index("psr_type")["observation_count"].to_dict()
    resources_by_psr = totals.set_index("psr_type")["psr_resource_count"].to_dict()
    ax_full.set_yticks(y_positions)
    ax_full.set_yticklabels(
        [
            (
                f"{psr_type}\n"
                f"n = {_format_compact_count(total_by_psr.get(psr_type, np.nan))} "
                "resource-hours, "
                f"{_format_unit_count(resources_by_psr.get(psr_type, np.nan))}"
            )
            for psr_type in pivot.index.astype(str)
        ]
    )
    ax_full.set_xlabel("Share of resource-hours within PSR type [%]")
    ax_full.set_xlim(0, 100)
    ax_full.set_title("Hourly state distribution")
    ax_full.grid(True, axis="x", alpha=0.22)

    start_values = pivot[start_columns].to_numpy(dtype=float)
    max_start_value = float(np.nanmax(start_values)) if start_values.size else 0.0
    zoom_xmax = max(0.5, max_start_value * 1.35)
    label_offset = zoom_xmax * 0.025
    bar_height = 0.36 if len(start_columns) > 1 else 0.5
    offsets = np.linspace(-bar_height / 2, bar_height / 2, len(start_columns))
    for class_label, offset in zip(start_columns, offsets, strict=False):
        values = pivot[class_label].to_numpy(dtype=float)
        ax_zoom.barh(
            y_positions + offset,
            values,
            height=bar_height,
            color=CLASS_COLORS.get(class_label, "#999999"),
            label=ZOOM_START_DISPLAY_LABELS.get(class_label, class_label),
            edgecolor="white",
            linewidth=0.5,
        )
        for y_position, value in zip(y_positions + offset, values, strict=False):
            if value <= 0:
                continue
            text_x = min(value + label_offset, zoom_xmax * 0.98)
            horizontal_alignment = "right" if text_x < value + label_offset else "left"
            ax_zoom.text(
                text_x,
                y_position,
                f"{value:.2f}%",
                va="center",
                ha=horizontal_alignment,
                fontsize=8,
            )

    ax_zoom.set_xlim(0, zoom_xmax)
    ax_zoom.set_xlabel("Share of resource-hours with a new outage start [%]")
    ax_zoom.set_title("New outage start rates")
    ax_zoom.set_yticks(y_positions)
    ax_zoom.set_yticklabels(pivot.index.astype(str))
    ax_zoom.grid(True, axis="x", alpha=0.22)

    full_handles, full_labels = ax_full.get_legend_handles_labels()
    full_labels = [
        START_EVENT_DISPLAY_LABELS.get(label, label) for label in full_labels
    ]
    ax_full.legend(
        full_handles,
        full_labels,
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.18),
        ncol=2,
        fontsize=8,
    )
    ax_zoom.legend(
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.19),
        ncol=2,
        fontsize=8,
    )
    fig.suptitle(title, y=0.985)
    fig.subplots_adjust(left=0.36, right=0.98, top=0.92, bottom=0.12, hspace=0.82)
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def write_markdown_report(
    output_path: Path,
    *,
    max_analysis_year: int,
    overall_summary: pd.DataFrame,
    doc_type_distribution: pd.DataFrame,
    skipped: list[str],
) -> None:
    """Write markdown report."""
    core_columns = [
        "stage_label",
        "observation_unit",
        "total_observation_count",
        "majority_class",
        "majority_share_percent",
        "minority_class",
        "minority_share_percent",
        "imbalance_ratio_majority_to_minority",
        "no_outage_share_percent",
        "unplanned_or_positive_share_percent",
        "planned_share_percent",
    ]
    core_summary = overall_summary[
        overall_summary["stage_group"].isin(["raw", "timeseries"])
    ][core_columns]

    doc_type_summary = pd.DataFrame()
    if not doc_type_distribution.empty:
        doc_type_summary = (
            doc_type_distribution.groupby(
                ["stage_order", "stage_label", "doc_type"], as_index=False, dropna=False
            )["observation_count"]
            .sum()
            .sort_values(["stage_order", "doc_type"], kind="mergesort")
        )
        totals = doc_type_summary.groupby(["stage_order", "stage_label"], dropna=False)[
            "observation_count"
        ].transform("sum")
        doc_type_summary["share_percent"] = np.where(
            totals > 0,
            doc_type_summary["observation_count"] / totals * 100.0,
            np.nan,
        )
        doc_type_summary = (
            doc_type_summary.pivot_table(
                index=["stage_order", "stage_label"],
                columns="doc_type",
                values="share_percent",
                aggfunc="sum",
                fill_value=0.0,
            )
            .sort_index()
            .reset_index()
        )
        doc_type_columns = [
            "stage_label",
            *_ordered_doc_type_columns(
                pd.Index(
                    [
                        column
                        for column in doc_type_summary.columns
                        if column not in {"stage_order", "stage_label"}
                    ]
                )
            ),
        ]
        doc_type_columns = [
            column for column in doc_type_columns if column in doc_type_summary.columns
        ]
        doc_type_summary = doc_type_summary[doc_type_columns]

    lines = [
        "# Class Imbalance Pipeline EDA",
        "",
        (
            f"- Study period: local calendar years "
            f"{DEFAULT_MIN_ANALYSIS_YEAR}--{max_analysis_year}; the 2015 "
            "history warm-up is excluded from study denominators."
        ),
        "- Raw outage stages contain outage records only. Hourly current-status stages include `No outage` because `analytics.timeseries` has complete resource-hour rows.",
        "- The hourly new-start PSR plot labels resource-hour counts and distinct units.",
        "",
        "## Core Stage Summary",
        "",
        frame_to_markdown(core_summary, max_rows=30),
        "",
        "## Document Type Distribution",
        "",
        "The document type is analyzed for data characterization only; it is not used as prediction target or model feature in this pipeline.",
        "",
        frame_to_markdown(doc_type_summary, max_rows=20),
        "",
        "## Output Files",
        "",
        "- `figures/hourly_current_status_by_psr_type_percent.png`: thesis-ready PSR-type percentage visualization for hourly current status.",
        "- `figures/hourly_new_outage_starts_by_psr_type_percent.png`: thesis-ready PSR-type percentage visualization of the hourly state distribution and the incidence of newly started planned and unplanned outages, with separate panel legends.",
        "- `tables/class_imbalance_by_stage.csv`: overall class distribution by processing stage.",
        "- `tables/class_imbalance_by_stage_psr_type.csv`: class distribution by processing stage and PSR type.",
        "- `tables/class_imbalance_stage_summary.csv`: majority/minority and positive-class imbalance metrics by stage.",
        "- `tables/class_imbalance_stage_summary_by_psr_type.csv`: same imbalance metrics by stage and PSR type.",
        "- `tables/doc_type_distribution_by_stage.csv`: document type distribution by processing stage and outage class.",
        "- `tables/doc_type_distribution_by_stage_psr_type.csv`: document type distribution by processing stage, PSR type and outage class.",
        "",
    ]
    if skipped:
        lines.extend(["## Skipped Inputs", "", *[f"- {item}" for item in skipped], ""])
    output_path.write_text("\n".join(lines), encoding="utf-8")
