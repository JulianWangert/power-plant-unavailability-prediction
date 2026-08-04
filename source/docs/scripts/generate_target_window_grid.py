"""Generate the hybrid target-window grid used by models and thesis."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import math
from pathlib import Path
from shutil import copyfile
from xml.sax.saxutils import escape

from model.data_io.contracts import ANALYTICS_TARGET_WINDOWS_HOURS


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "docs" / "modelling" / "target_window_grid.svg"
DEFAULT_TARGET_WINDOWS = tuple(ANALYTICS_TARGET_WINDOWS_HOURS)

DYADIC_FILL = "#dbeafe"
DYADIC_STROKE = "#2563eb"
EXTENSION_FILL = "#fef3c7"
EXTENSION_STROKE = "#b45309"
SEGMENT_EDGE = "#334155"
TEXT_DARK = "#172033"
TEXT_MUTED = "#52606d"
AXIS_COLOR = "#64748b"
SVG_TITLE = "Chronological non-uniform target-window grid"
SVG_DESCRIPTION = (
    "Nine consecutive future windows shown as equal-width chronological cells. "
    "Cell height encodes window duration on a logarithmic scale; color separates "
    "the dyadic short-horizon core from the extension through seven days."
)


def _configure_matplotlib() -> object:
    import matplotlib

    matplotlib.use("Agg")
    matplotlib.rcParams["svg.hashsalt"] = "target-window-grid"
    matplotlib.rcParams["svg.fonttype"] = "none"
    import matplotlib.pyplot as plt

    return plt


def _validate_windows(
    windows: Sequence[tuple[int, int]],
) -> tuple[tuple[int, int], ...]:
    if not windows:
        raise ValueError("At least one target window is required.")

    validated = tuple(windows)
    expected_lower = 0
    for lower_hour, upper_hour in validated:
        if lower_hour != expected_lower:
            raise ValueError("Target windows must be contiguous and start at hour 0.")
        if upper_hour <= lower_hour:
            raise ValueError("Every target window must have positive width.")
        expected_lower = upper_hour
    return validated


def _dyadic_prefix_length(windows: Sequence[tuple[int, int]]) -> int:
    expected_lower = 0
    expected_upper = 1
    count = 0
    for lower_hour, upper_hour in windows:
        if lower_hour != expected_lower or upper_hour != expected_upper:
            break
        count += 1
        expected_lower = upper_hour
        expected_upper *= 2
    return count


def _window_height(duration_hours: int) -> float:
    return 1.0 + 0.55 * math.log2(duration_hours)


def _draw_window_sequence(
    axis: object,
    windows: Sequence[tuple[int, int]],
    *,
    dyadic_window_count: int,
) -> None:
    from matplotlib.patches import Rectangle

    for index, (lower_hour, upper_hour) in enumerate(windows):
        is_dyadic_window = index < dyadic_window_count
        fill = DYADIC_FILL if is_dyadic_window else EXTENSION_FILL
        stroke = DYADIC_STROKE if is_dyadic_window else EXTENSION_STROKE
        duration = upper_hour - lower_hour
        height = _window_height(duration)
        rectangle = Rectangle(
            (index - 0.38, 0.0),
            0.76,
            height,
            facecolor=fill,
            edgecolor=stroke,
            linewidth=1.0,
            zorder=2,
        )
        rectangle.set_gid(f"target-window-{lower_hour}-{upper_hour}")
        axis.add_patch(rectangle)
        axis.annotate(
            f"{duration} h",
            xy=(index, height / 2.0),
            ha="center",
            va="center",
            fontsize=8.6,
            color=TEXT_DARK,
            fontweight="semibold",
            zorder=4,
        )
        axis.annotate(
            f"{lower_hour}\N{EN DASH}{upper_hour} h",
            xy=(index, -0.22),
            ha="center",
            va="top",
            fontsize=8.1,
            color=TEXT_MUTED,
            zorder=4,
        )


def build_figure(
    windows: Sequence[tuple[int, int]] = DEFAULT_TARGET_WINDOWS,
) -> object:
    """Build the chronological target-window staircase.

    Args:
        windows: Contiguous ``(lower_hour, upper_hour)`` target windows.

    Returns:
        Matplotlib figure with one chronological sequence of target windows.
    """

    validated_windows = _validate_windows(windows)
    dyadic_window_count = _dyadic_prefix_length(validated_windows)
    if dyadic_window_count == 0:
        raise ValueError("The target grid must begin with the 0-1h window.")

    final_hour = validated_windows[-1][1]
    final_height = max(
        _window_height(upper_hour - lower_hour)
        for lower_hour, upper_hour in validated_windows
    )
    group_line_y = final_height + 0.42
    group_text_y = group_line_y + 0.13

    plt = _configure_matplotlib()
    with plt.rc_context(
        {
            "font.family": "DejaVu Sans",
            "axes.labelcolor": TEXT_MUTED,
            "text.color": TEXT_DARK,
        }
    ):
        figure, axis = plt.subplots(figsize=(7.0, 2.65), constrained_layout=True)
        figure.get_layout_engine().set(
            w_pad=0.03,
            h_pad=0.02,
        )
        figure.patch.set_facecolor("white")
        axis.set_facecolor("white")

        _draw_window_sequence(
            axis,
            validated_windows,
            dyadic_window_count=dyadic_window_count,
        )

        axis.plot(
            (-0.38, dyadic_window_count - 0.62),
            (group_line_y, group_line_y),
            color=DYADIC_STROKE,
            linewidth=1.2,
            solid_capstyle="round",
            zorder=3,
        )
        axis.text(
            (dyadic_window_count - 1) / 2.0,
            group_text_y,
            "Short horizon: duration doubles after 2 h",
            ha="center",
            va="bottom",
            fontsize=8.0,
            color=DYADIC_STROKE,
            fontweight="semibold",
        )
        if dyadic_window_count < len(validated_windows):
            axis.plot(
                (dyadic_window_count - 0.38, len(validated_windows) - 0.62),
                (group_line_y, group_line_y),
                color=EXTENSION_STROKE,
                linewidth=1.2,
                solid_capstyle="round",
                zorder=3,
            )
            axis.text(
                (dyadic_window_count + len(validated_windows) - 1) / 2.0,
                group_text_y,
                "Long-horizon extension",
                ha="center",
                va="bottom",
                fontsize=6.8,
                color=EXTENSION_STROKE,
                fontweight="semibold",
            )

        axis.plot(
            (dyadic_window_count - 0.5, dyadic_window_count - 0.5),
            (-0.48, group_text_y + 0.08),
            color=AXIS_COLOR,
            linewidth=0.7,
            linestyle="--",
            zorder=1,
        )
        axis.text(
            dyadic_window_count - 0.52,
            group_line_y - 0.08,
            "Transition at 64 h",
            ha="right",
            va="top",
            fontsize=7.6,
            color=AXIS_COLOR,
        )

        y_axis_x = -0.48
        axis.annotate(
            "",
            xy=(y_axis_x, final_height),
            xytext=(y_axis_x, 0.0),
            arrowprops={
                "arrowstyle": "-|>",
                "color": AXIS_COLOR,
                "linewidth": 0.8,
                "mutation_scale": 8,
            },
        )
        axis.text(
            y_axis_x - 0.26,
            final_height / 2.0,
            "Window duration\n(log\u2082-scaled cell height)",
            ha="center",
            va="center",
            rotation=90,
            fontsize=7.8,
            color=TEXT_MUTED,
        )
        axis.annotate(
            "",
            xy=(len(validated_windows) - 0.4, -0.82),
            xytext=(-0.4, -0.82),
            arrowprops={
                "arrowstyle": "-|>",
                "color": AXIS_COLOR,
                "linewidth": 0.8,
                "mutation_scale": 8,
            },
        )
        axis.text(
            (len(validated_windows) - 1) / 2.0,
            -1.18,
            "Consecutive target windows after reference time t (equal-width cells)",
            ha="center",
            va="top",
            fontsize=8.8,
            color=TEXT_MUTED,
        )
        axis.text(
            len(validated_windows) - 0.38,
            -0.92,
            f"{final_hour} h = 7 days",
            ha="right",
            va="top",
            fontsize=8.1,
            color=EXTENSION_STROKE,
            fontweight="semibold",
        )
        axis.set_xlim(-0.75, len(validated_windows) - 0.25)
        axis.set_ylim(-1.44, group_text_y + 0.33)
        axis.set_xticks([])
        axis.set_yticks([])
        axis.set_axis_off()

    return figure


def _absolute_path(path: Path) -> Path:
    return path if path.is_absolute() else Path.cwd() / path


def _normalize_svg_line_endings(output_path: Path) -> None:
    normalized_newlines = (
        output_path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    )
    content = b"\n".join(
        line.rstrip(b" \t") for line in normalized_newlines.split(b"\n")
    )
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


def _save_figure(figure: object, output_path: Path, *, dpi: int) -> None:
    suffix = output_path.suffix.lower()
    if suffix not in {".svg", ".pdf", ".png"}:
        raise ValueError(f"Unsupported target-grid format: {output_path.suffix}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    save_kwargs: dict[str, object] = {
        "bbox_inches": "tight",
        "pad_inches": 0.12,
    }
    if suffix == ".svg":
        save_kwargs["metadata"] = {
            "Date": None,
            "Creator": "docs.scripts.generate_target_window_grid",
            "Title": SVG_TITLE,
            "Description": SVG_DESCRIPTION,
        }
    elif suffix == ".pdf":
        save_kwargs["metadata"] = {
            "Creator": "docs.scripts.generate_target_window_grid",
            "Title": SVG_TITLE,
            "Subject": SVG_DESCRIPTION,
        }
    else:
        save_kwargs["dpi"] = dpi
        save_kwargs["metadata"] = {
            "Software": "docs.scripts.generate_target_window_grid"
        }
    figure.savefig(output_path, **save_kwargs)
    if suffix == ".svg":
        _add_svg_accessibility(
            output_path,
            title=SVG_TITLE,
            description=SVG_DESCRIPTION,
        )
        _normalize_svg_line_endings(output_path)


def write_target_grid_assets(
    output_path: Path = DEFAULT_OUTPUT_PATH,
    *,
    thesis_images_dir: Path | None = None,
    dpi: int = 300,
) -> list[Path]:
    """Write the documentation SVG and optional synchronized thesis assets.

    Args:
        output_path: Documentation SVG path.
        thesis_images_dir: Optional thesis image directory receiving SVG, PDF,
            and PNG copies.
        dpi: Raster resolution for the optional PNG asset.

    Returns:
        Paths written in deterministic order.
    """

    resolved_output = _absolute_path(output_path)
    if resolved_output.suffix.lower() != ".svg":
        raise ValueError("The documentation target-grid output must be an SVG file.")

    plt = _configure_matplotlib()
    figure = build_figure()
    written: list[Path] = []
    try:
        _save_figure(figure, resolved_output, dpi=dpi)
        written.append(resolved_output)

        if thesis_images_dir is not None:
            thesis_dir = _absolute_path(thesis_images_dir)
            thesis_dir.mkdir(parents=True, exist_ok=True)
            thesis_svg = thesis_dir / resolved_output.name
            thesis_pdf = thesis_svg.with_suffix(".pdf")
            thesis_png = thesis_svg.with_suffix(".png")
            if thesis_svg.resolve() != resolved_output.resolve():
                copyfile(resolved_output, thesis_svg)
                written.append(thesis_svg)
            _save_figure(figure, thesis_pdf, dpi=dpi)
            _save_figure(figure, thesis_png, dpi=dpi)
            written.extend((thesis_pdf, thesis_png))
    finally:
        plt.close(figure)
    return written


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate the non-uniform target-window grid documentation figure."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help=f"Documentation SVG path. Defaults to {DEFAULT_OUTPUT_PATH}.",
    )
    parser.add_argument(
        "--thesis-images-dir",
        type=Path,
        help="Also write matching SVG, vector PDF, and 300 dpi PNG thesis assets.",
    )
    parser.add_argument("--dpi", type=int, default=300, help="PNG export resolution.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    written = write_target_grid_assets(
        args.output,
        thesis_images_dir=args.thesis_images_dir,
        dpi=args.dpi,
    )
    for path in written:
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
