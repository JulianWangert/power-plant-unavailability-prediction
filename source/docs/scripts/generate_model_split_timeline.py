"""Generate the purged chronological model-split timeline used by the thesis."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from model.data_io.contracts import MODEL_SAFE_PURGE_HOURS
from model.data_io.streaming.contracts import (
    MODEL_CALIBRATION_FRACTION,
    MODEL_TEST_FRACTION,
    MODEL_THRESHOLD_FRACTION,
    MODEL_TRAIN_FRACTION,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "docs" / "modelling"
DEFAULT_PREFIX = "model_split_timeline"
DEFAULT_TRAIN_FRACTION = MODEL_TRAIN_FRACTION
DEFAULT_CALIBRATION_FRACTION = MODEL_CALIBRATION_FRACTION
DEFAULT_THRESHOLD_FRACTION = MODEL_THRESHOLD_FRACTION
DEFAULT_PURGE_HOURS = MODEL_SAFE_PURGE_HOURS
DEFAULT_TIMELINE_START = datetime.fromisoformat("2015-12-31T23:00:00+00:00")
DEFAULT_TIMELINE_END = datetime.fromisoformat("2025-12-24T22:00:00+00:00")
TIMELINE_LABEL_TIMEZONE = ZoneInfo("Europe/Berlin")
PURGE_DISPLAY_FRACTION = 0.014
PURGE_FILL_COLOR = "#ef4444"
PURGE_EDGE_COLOR = "#991b1b"
SVG_HASH_SALT = "model-split-timeline"
FIGURE_TITLE = "Generic chronological model split"
FIGURE_DESCRIPTION = (
    "Nominal 60/10/10/20 fitting, probability-calibration, "
    "threshold-selection, and test partitions separated by fixed purge gaps."
)


def _configure_matplotlib() -> object:
    import matplotlib

    matplotlib.use("Agg")
    matplotlib.rcParams["font.family"] = "DejaVu Sans"
    matplotlib.rcParams["svg.hashsalt"] = SVG_HASH_SALT
    matplotlib.rcParams["svg.fonttype"] = "none"
    import matplotlib.pyplot as plt

    return plt


def _percent_label(value: float) -> str:
    return f"{value * 100.0:.0f}%"


def _parse_timestamp(value: str) -> datetime:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid ISO timestamp: {value}") from exc


def _timeline_year_label(
    *,
    start_timestamp: datetime,
    end_timestamp: datetime,
    fraction: float,
) -> str:
    timestamp = start_timestamp + (end_timestamp - start_timestamp) * fraction
    if timestamp.tzinfo is not None:
        timestamp = timestamp.astimezone(TIMELINE_LABEL_TIMEZONE)
    return str(timestamp.year)


def _add_segment(
    axis: object,
    *,
    start: float,
    end: float,
    y_position: float,
    height: float,
    color: str,
    label: str | None,
    text_color: str = "#111827",
    font_size: float = 9.0,
) -> None:
    axis.broken_barh(
        [(start, end - start)],
        (y_position - height / 2.0, height),
        facecolors=color,
        edgecolors="#1f2937",
        linewidth=0.9,
    )
    if label:
        axis.text(
            (start + end) / 2.0,
            y_position,
            label,
            ha="center",
            va="center",
            fontsize=font_size,
            color=text_color,
            weight="bold",
            zorder=4,
        )


def _add_phase_callout(
    axis: object,
    *,
    anchor_x: float,
    text_x: float,
    text_y: float,
    label: str,
) -> None:
    axis.annotate(
        label,
        xy=(anchor_x, 1.03),
        xytext=(text_x, text_y),
        ha="center",
        va="top",
        fontsize=8.7,
        color="#111827",
        weight="bold",
        arrowprops={
            "arrowstyle": "-",
            "color": "#6b7280",
            "linewidth": 0.8,
            "shrinkA": 3.0,
            "shrinkB": 2.0,
        },
        zorder=5,
    )


def _add_purge_interval(
    axis: object,
    *,
    boundary: float,
    display_width: float,
    y_position: float,
    height: float,
    purge_hours: int,
) -> None:
    purge_start = boundary - display_width
    axis.broken_barh(
        [(purge_start, display_width)],
        (y_position - height / 2.0, height),
        facecolors=PURGE_FILL_COLOR,
        edgecolors=PURGE_EDGE_COLOR,
        linewidth=0.8,
        hatch="////",
        zorder=3,
    )
    axis.annotate(
        f"{purge_hours} h\npurge gap",
        xy=(purge_start + display_width / 2.0, y_position + height / 2.0),
        xytext=(purge_start + display_width / 2.0, 1.72),
        ha="center",
        va="bottom",
        fontsize=7.8,
        color=PURGE_EDGE_COLOR,
        arrowprops={
            "arrowstyle": "-",
            "color": PURGE_EDGE_COLOR,
            "linewidth": 0.7,
            "shrinkA": 2.0,
            "shrinkB": 2.0,
        },
        zorder=5,
    )


def build_figure(
    *,
    train_fraction: float,
    calibration_fraction: float,
    threshold_fraction: float,
    test_fraction: float,
    purge_hours: int,
    timeline_start: datetime = DEFAULT_TIMELINE_START,
    timeline_end: datetime = DEFAULT_TIMELINE_END,
) -> object:
    """Build the chronological split timeline figure."""

    if not 0.0 < train_fraction < 1.0:
        raise ValueError("train_fraction must be between 0 and 1.")
    if not 0.0 < calibration_fraction < 1.0:
        raise ValueError("calibration_fraction must be between 0 and 1.")
    if not 0.0 < threshold_fraction < 1.0:
        raise ValueError("threshold_fraction must be between 0 and 1.")
    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be between 0 and 1.")
    if purge_hours < 0:
        raise ValueError("purge_hours must be non-negative.")
    if (timeline_start.tzinfo is None) != (timeline_end.tzinfo is None):
        raise ValueError(
            "timeline_start and timeline_end must both be timezone-aware or both be timezone-naive."
        )
    if timeline_start >= timeline_end:
        raise ValueError("timeline_start must be earlier than timeline_end.")

    total = train_fraction + calibration_fraction + threshold_fraction + test_fraction
    if abs(total - 1.0) > 1e-9:
        raise ValueError(
            "train_fraction, calibration_fraction, threshold_fraction, and test_fraction must sum to 1."
        )
    train_end = train_fraction
    calibration_end = train_fraction + calibration_fraction
    threshold_end = calibration_end + threshold_fraction
    purge_display_width = (
        0.0
        if purge_hours == 0
        else min(
            PURGE_DISPLAY_FRACTION,
            0.2 * min(train_fraction, calibration_fraction, threshold_fraction),
        )
    )
    plt = _configure_matplotlib()

    figure, axis = plt.subplots(figsize=(8.0, 2.8), constrained_layout=True)
    colors = {
        "train": "#c9dfec",
        "calibration": "#f3dca6",
        "threshold": "#c7dfd6",
        "test": "#edc5ba",
    }
    figure.patch.set_facecolor("white")
    axis.set_facecolor("white")

    _add_segment(
        axis,
        start=0.0,
        end=train_end - purge_display_width,
        y_position=1.25,
        height=0.44,
        color=colors["train"],
        label=f"Model training and tuning\n{_percent_label(train_fraction)}",
        font_size=10.0,
    )
    _add_segment(
        axis,
        start=train_end,
        end=calibration_end - purge_display_width,
        y_position=1.25,
        height=0.44,
        color=colors["calibration"],
        label=None,
    )
    _add_segment(
        axis,
        start=calibration_end,
        end=threshold_end - purge_display_width,
        y_position=1.25,
        height=0.44,
        color=colors["threshold"],
        label=None,
    )
    _add_segment(
        axis,
        start=threshold_end,
        end=1.0,
        y_position=1.25,
        height=0.44,
        color=colors["test"],
        label=f"Final test\n{_percent_label(test_fraction)}",
        font_size=10.0,
    )

    _add_phase_callout(
        axis,
        anchor_x=(train_end + calibration_end - purge_display_width) / 2.0,
        text_x=0.625,
        text_y=0.83,
        label=f"Probability calibration\n{_percent_label(calibration_fraction)}",
    )
    _add_phase_callout(
        axis,
        anchor_x=(calibration_end + threshold_end - purge_display_width) / 2.0,
        text_x=0.79,
        text_y=0.56,
        label=f"Decision threshold selection\n{_percent_label(threshold_fraction)}",
    )

    if purge_hours > 0:
        for boundary in (train_end, calibration_end, threshold_end):
            _add_purge_interval(
                axis,
                boundary=boundary,
                display_width=purge_display_width,
                y_position=1.25,
                height=0.44,
                purge_hours=purge_hours,
            )
    axis.set_xlim(0.0, 1.0)
    axis.set_ylim(-0.02, 1.95)
    axis.set_yticks([])
    axis.set_xticks([])
    axis.annotate(
        "",
        xy=(1.0, 0.17),
        xytext=(0.0, 0.17),
        arrowprops={"arrowstyle": "->", "color": "#374151", "linewidth": 1.0},
    )
    for fraction in (0.0, train_end, calibration_end, threshold_end, 1.0):
        axis.vlines(
            fraction,
            ymin=0.145,
            ymax=0.195,
            color="#374151",
            linewidth=0.8,
            clip_on=False,
        )
        horizontal_alignment = (
            "left" if fraction == 0.0 else "right" if fraction == 1.0 else "center"
        )
        axis.text(
            fraction,
            0.105,
            _timeline_year_label(
                start_timestamp=timeline_start,
                end_timestamp=timeline_end,
                fraction=fraction,
            ),
            ha=horizontal_alignment,
            va="top",
            fontsize=8.5,
            color="#374151",
            clip_on=False,
        )
    axis.text(
        0.5,
        -0.08,
        (
            "Schematic timeline. Years use Europe/Berlin and the final "
            "full-baseline range; purge windows are not to scale."
        ),
        transform=axis.transAxes,
        ha="center",
        va="top",
        fontsize=8.6,
        color="#4b5563",
        clip_on=False,
    )
    for spine in ("left", "right", "top", "bottom"):
        axis.spines[spine].set_visible(False)
    return figure


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a Train/Calibration/Threshold/Test timeline for the thesis documentation."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory for figure files. Defaults to {DEFAULT_OUTPUT_DIR}.",
    )
    parser.add_argument(
        "--prefix", default=DEFAULT_PREFIX, help="Output file name prefix."
    )
    parser.add_argument("--dpi", type=int, default=300, help="PNG export resolution.")
    parser.add_argument("--train-fraction", type=float, default=DEFAULT_TRAIN_FRACTION)
    parser.add_argument(
        "--calibration-fraction", type=float, default=DEFAULT_CALIBRATION_FRACTION
    )
    parser.add_argument(
        "--threshold-fraction", type=float, default=DEFAULT_THRESHOLD_FRACTION
    )
    parser.add_argument("--test-fraction", type=float, default=MODEL_TEST_FRACTION)
    parser.add_argument(
        "--purge-hours",
        type=int,
        default=DEFAULT_PURGE_HOURS,
        help=f"Hours excluded before each downstream block. Defaults to {DEFAULT_PURGE_HOURS}.",
    )
    parser.add_argument(
        "--timeline-start",
        type=_parse_timestamp,
        default=DEFAULT_TIMELINE_START,
        help=f"Start timestamp used for year labels. Defaults to {DEFAULT_TIMELINE_START.isoformat()}.",
    )
    parser.add_argument(
        "--timeline-end",
        type=_parse_timestamp,
        default=DEFAULT_TIMELINE_END,
        help=f"End timestamp used for year labels. Defaults to {DEFAULT_TIMELINE_END.isoformat()}.",
    )
    parser.add_argument(
        "--formats",
        nargs="+",
        default=("svg",),
        choices=("png", "pdf", "svg"),
        help="Output formats to write.",
    )
    return parser.parse_args()


def _normalize_svg_line_endings(output_path: Path) -> None:
    content = output_path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    output_path.write_bytes(content)


def _add_svg_accessibility(
    output_path: Path,
    *,
    title: str,
    description: str,
) -> None:
    content = output_path.read_text(encoding="utf-8")
    root_marker = "<svg "
    if root_marker not in content:
        raise RuntimeError(f"Generated SVG has no root element: {output_path}")
    content = content.replace(
        root_marker,
        '<svg role="img" aria-labelledby="title desc" ',
        1,
    )

    title_element = f" <title>{escape(title)}</title>"
    if title_element not in content:
        raise RuntimeError(f"Generated SVG has no expected title: {output_path}")
    content = content.replace(
        title_element,
        (
            f' <title id="title">{escape(title)}</title>\n'
            f' <desc id="desc">{escape(description)}</desc>'
        ),
        1,
    )
    output_path.write_text(content, encoding="utf-8", newline="\n")


def _save_figure(
    figure: object,
    output_path: Path,
    *,
    output_format: str,
    dpi: int,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    save_kwargs: dict[str, object] = {"bbox_inches": "tight"}
    if output_format == "svg":
        save_kwargs["metadata"] = {
            "Date": None,
            "Creator": "docs.scripts.generate_model_split_timeline",
            "Title": FIGURE_TITLE,
            "Description": FIGURE_DESCRIPTION,
        }
    elif output_format == "pdf":
        save_kwargs["metadata"] = {
            "CreationDate": None,
            "ModDate": None,
            "Creator": "docs.scripts.generate_model_split_timeline",
            "Title": FIGURE_TITLE,
            "Subject": FIGURE_DESCRIPTION,
        }
    else:
        save_kwargs["dpi"] = dpi
        save_kwargs["metadata"] = {
            "Software": "docs.scripts.generate_model_split_timeline"
        }
    figure.savefig(output_path, format=output_format, **save_kwargs)
    if output_format == "svg":
        _add_svg_accessibility(
            output_path,
            title=FIGURE_TITLE,
            description=FIGURE_DESCRIPTION,
        )
        _normalize_svg_line_endings(output_path)


def main() -> None:
    args = parse_args()
    figure = build_figure(
        train_fraction=args.train_fraction,
        calibration_fraction=args.calibration_fraction,
        threshold_fraction=args.threshold_fraction,
        test_fraction=args.test_fraction,
        purge_hours=args.purge_hours,
        timeline_start=args.timeline_start,
        timeline_end=args.timeline_end,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for output_format in args.formats:
        output_path = args.output_dir / f"{args.prefix}.{output_format}"
        _save_figure(
            figure,
            output_path,
            output_format=output_format,
            dpi=args.dpi,
        )
        print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
