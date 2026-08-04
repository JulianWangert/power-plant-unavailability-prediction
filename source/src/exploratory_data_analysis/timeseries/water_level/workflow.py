"""Render resource-level outage and water-level time-series plots."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd


from exploratory_data_analysis.common import DEFAULT_MAX_ANALYSIS_YEAR
from exploratory_data_analysis.output_contract import (
    EdaOutputLayout,
    eda_output_layout,
)
from exploratory_data_analysis.paths import EDA_OUTPUTS_ROOT
from exploratory_data_analysis.timeseries.water_level.data import (
    iter_resource_timeseries_data,
)


OUTPUT_DOMAIN = "timeseries"
OUTPUT_WORKFLOW = "water_level"
_DEFAULT_LAYOUT = eda_output_layout(
    OUTPUT_DOMAIN,
    OUTPUT_WORKFLOW,
    base_dir=EDA_OUTPUTS_ROOT,
)
OUTPUT_DIR = _DEFAULT_LAYOUT.figures / "by_resource"

COLOR_MAP = {
    "Unplanned outage": "red",
    "Planned maintenance": "yellow",
    "No outage": "blue",
}

POINT_SIZE_MAP = {
    "Unplanned outage": 14,
    "Planned maintenance": 6,
    "No outage": 5,
}

DAY_POINT_SIZE_MAP = {
    "Unplanned outage": 24,
    "Planned maintenance": 16,
    "No outage": 12,
}

DAY_PRIORITY = {
    "No outage": 0,
    "Planned maintenance": 1,
    "Unplanned outage": 2,
}


def sanitize_filename(value: str) -> str:
    """Return a filesystem-safe resource directory name."""
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.")
    sanitized = "".join(
        character if character in allowed else "_" for character in value
    ).strip("._")
    return sanitized or "unknown_resource"


def get_output_layout(output_dir: Path | None = None) -> EdaOutputLayout:
    """Return the canonical layout, optionally anchored at a custom root."""
    if output_dir is not None:
        return EdaOutputLayout.for_root(
            output_dir,
            domain=OUTPUT_DOMAIN,
            workflow=OUTPUT_WORKFLOW,
        )
    return eda_output_layout(
        OUTPUT_DOMAIN,
        OUTPUT_WORKFLOW,
        base_dir=EDA_OUTPUTS_ROOT,
    )


def _create_staging_layout(layout: EdaOutputLayout) -> EdaOutputLayout:
    """Create a temporary sibling layout for one complete streaming run."""

    layout.root.parent.mkdir(parents=True, exist_ok=True)
    staging_root = Path(
        tempfile.mkdtemp(
            prefix=f".{layout.root.name}.staging-",
            dir=layout.root.parent,
        )
    )
    return EdaOutputLayout.for_root(
        staging_root,
        domain=layout.domain,
        workflow=layout.workflow,
    )


def _commit_staging_layout(
    staging_layout: EdaOutputLayout,
    destination_layout: EdaOutputLayout,
) -> None:
    """Publish a fully generated staging layout, writing its manifest last."""

    staging_layout.validate_root()
    if not staging_layout.manifest_path.is_file():
        raise ValueError("Staged EDA output has no manifest.")
    destination_layout.validate_root()
    destination_layout.cleanup_from_manifest()
    destination_layout.prepare()

    directory_pairs = (
        (staging_layout.figures, destination_layout.figures),
        (staging_layout.tables, destination_layout.tables),
        (staging_layout.reports, destination_layout.reports),
        (staging_layout.metadata, destination_layout.metadata),
        (staging_layout.intermediates, destination_layout.intermediates),
    )
    for source_directory, destination_directory in directory_pairs:
        for source_path in sorted(source_directory.rglob("*")):
            if not source_path.is_file():
                continue
            destination_path = destination_directory / source_path.relative_to(
                source_directory
            )
            destination_path.parent.mkdir(parents=True, exist_ok=True)
            source_path.replace(destination_path)

    staging_layout.manifest_path.replace(destination_layout.manifest_path)


def build_date_locator(timestamps: pd.Series) -> mdates.DateLocator:
    """Build date locator."""
    if timestamps.empty:
        return mdates.AutoDateLocator(minticks=6, maxticks=12)

    min_ts = timestamps.min()
    max_ts = timestamps.max()
    if pd.isna(min_ts) or pd.isna(max_ts):
        return mdates.AutoDateLocator(minticks=6, maxticks=12)

    span = max_ts - min_ts

    if span <= pd.Timedelta(days=2):
        return mdates.HourLocator(interval=6)
    if span <= pd.Timedelta(days=14):
        return mdates.DayLocator(interval=1)
    if span <= pd.Timedelta(days=90):
        return mdates.DayLocator(interval=7)
    if span <= pd.Timedelta(days=365 * 2):
        return mdates.MonthLocator(interval=1)

    return mdates.MonthLocator(interval=6)


def format_year_axis(ax: plt.Axes) -> None:
    """Format the x-axis so that all time plots show year labels only."""
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))


def format_month_axis(ax: plt.Axes) -> None:
    """Format the x-axis with monthly ticks for yearly detail plots."""
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.tick_params(axis="x", rotation=45)


def add_percent_column(df: pd.DataFrame) -> pd.DataFrame:
    """Add percent column."""
    mean_value = pd.to_numeric(df["water_level"], errors="coerce").mean()
    if pd.isna(mean_value) or mean_value == 0:
        output = df.copy()
        output["water_level_percent"] = pd.NA
        return output

    output = df.copy()
    output["water_level_percent"] = (
        pd.to_numeric(output["water_level"], errors="coerce") / mean_value
    ) * 100.0
    return output


def get_plot_title(resource_eic: str, resource_name: str, prefix: str) -> str:
    """Return plot title."""
    if resource_name:
        return f"{prefix}: {resource_name} ({resource_eic})"
    return f"{prefix}: {resource_eic}"


def plot_per_resource_eic(
    df: pd.DataFrame,
    output_dir: Path,
    resource_eic: str,
    resource_name: str,
    axis_mode: str = "year",
) -> None:
    """Create and save per resource eic."""
    if df.empty:
        return

    frame = df.dropna(subset=["timestamp", "water_level"]).sort_values("timestamp")
    if frame.empty:
        return

    fig, ax = plt.subplots(figsize=(20, 8))

    for category, color in COLOR_MAP.items():
        category_subset = frame[frame["business_type_normalized"] == category]
        if category_subset.empty:
            continue

        ax.scatter(
            category_subset["timestamp"],
            category_subset["water_level"],
            c=color,
            s=POINT_SIZE_MAP.get(category, 5),
            alpha=0.55,
            label=category,
            rasterized=True,
        )

    if axis_mode == "month":
        format_month_axis(ax)
    else:
        locator = build_date_locator(frame["timestamp"])
        ax.xaxis.set_major_locator(locator)
        format_year_axis(ax)
    ax.set_xlabel("Time")
    ax.set_ylabel("Water level")
    ax.set_title(get_plot_title(resource_eic, resource_name, "Time series"))
    ax.grid(True, alpha=0.25)
    ax.legend(loc="best")

    plt.tight_layout()
    fig.savefig(output_dir / "timeseries.png", dpi=150)
    plt.close(fig)


def plot_daily_per_resource_eic(
    df: pd.DataFrame, output_dir: Path, resource_eic: str, resource_name: str
) -> None:
    """Create and save daily per resource eic."""
    if df.empty:
        return

    frame = df.dropna(subset=["timestamp", "water_level"]).copy()
    if frame.empty:
        return

    frame["day"] = pd.to_datetime(frame["timestamp"], errors="coerce").dt.floor("D")
    frame = frame.dropna(subset=["day"])
    if frame.empty:
        return

    day_priority = frame["business_type_normalized"].map(DAY_PRIORITY).fillna(0)
    daily_df = (
        frame.assign(_priority=day_priority)
        .groupby("day", as_index=False)
        .agg(
            water_level=("water_level", "mean"),
            _priority=("_priority", "max"),
        )
        .sort_values("day")
    )
    daily_df["business_type_normalized"] = daily_df["_priority"].map(
        {0: "No outage", 1: "Planned maintenance", 2: "Unplanned outage"}
    )

    fig, ax = plt.subplots(figsize=(20, 8))
    for category, color in COLOR_MAP.items():
        category_subset = daily_df[daily_df["business_type_normalized"] == category]
        if category_subset.empty:
            continue

        ax.scatter(
            category_subset["day"],
            category_subset["water_level"],
            c=color,
            s=DAY_POINT_SIZE_MAP.get(category, 16),
            alpha=0.75,
            label=category,
            rasterized=True,
        )

    locator = build_date_locator(daily_df["day"])
    ax.xaxis.set_major_locator(locator)
    format_year_axis(ax)
    ax.set_xlabel("Time (daily aggregated)")
    ax.set_ylabel("Water level (daily mean)")
    ax.set_title(
        get_plot_title(resource_eic, resource_name, "Daily aggregated time series")
    )
    ax.grid(True, alpha=0.25)
    ax.legend(loc="best")

    plt.tight_layout()
    fig.savefig(output_dir / "timeseries_daily.png", dpi=150)
    plt.close(fig)


def plot_per_resource_eic_percent(
    df: pd.DataFrame,
    output_dir: Path,
    resource_eic: str,
    resource_name: str,
    axis_mode: str = "year",
) -> None:
    """Create and save per resource eic percent."""
    if df.empty:
        return

    frame = add_percent_column(df)
    frame = frame.dropna(subset=["timestamp", "water_level_percent"]).sort_values(
        "timestamp"
    )
    if frame.empty:
        return

    fig, ax = plt.subplots(figsize=(20, 8))

    for category, color in COLOR_MAP.items():
        category_subset = frame[frame["business_type_normalized"] == category]
        if category_subset.empty:
            continue

        ax.scatter(
            category_subset["timestamp"],
            category_subset["water_level_percent"],
            c=color,
            s=POINT_SIZE_MAP.get(category, 5),
            alpha=0.55,
            label=category,
            rasterized=True,
        )

    if axis_mode == "month":
        format_month_axis(ax)
    else:
        locator = build_date_locator(frame["timestamp"])
        ax.xaxis.set_major_locator(locator)
        format_year_axis(ax)
    ax.axhline(100.0, color="black", linestyle="--", linewidth=1.0, alpha=0.7)
    ax.set_xlabel("Time")
    ax.set_ylabel("Water level [%], mean=100")
    ax.set_title(get_plot_title(resource_eic, resource_name, "Time series (percent)"))
    ax.grid(True, alpha=0.25)
    ax.legend(loc="best")

    plt.tight_layout()
    fig.savefig(output_dir / "timeseries_percent.png", dpi=150)
    plt.close(fig)


def plot_daily_per_resource_eic_percent(
    df: pd.DataFrame, output_dir: Path, resource_eic: str, resource_name: str
) -> None:
    """Create and save daily per resource eic percent."""
    if df.empty:
        return

    frame = add_percent_column(df)
    frame = frame.dropna(subset=["timestamp", "water_level_percent"]).copy()
    if frame.empty:
        return

    frame["day"] = pd.to_datetime(frame["timestamp"], errors="coerce").dt.floor("D")
    frame = frame.dropna(subset=["day"])
    if frame.empty:
        return

    day_priority = frame["business_type_normalized"].map(DAY_PRIORITY).fillna(0)
    daily_df = (
        frame.assign(_priority=day_priority)
        .groupby("day", as_index=False)
        .agg(
            water_level_percent=("water_level_percent", "mean"),
            _priority=("_priority", "max"),
        )
        .sort_values("day")
    )

    daily_df["business_type_normalized"] = daily_df["_priority"].map(
        {0: "No outage", 1: "Planned maintenance", 2: "Unplanned outage"}
    )

    fig, ax = plt.subplots(figsize=(20, 8))
    for category, color in COLOR_MAP.items():
        category_subset = daily_df[daily_df["business_type_normalized"] == category]
        if category_subset.empty:
            continue

        ax.scatter(
            category_subset["day"],
            category_subset["water_level_percent"],
            c=color,
            s=DAY_POINT_SIZE_MAP.get(category, 16),
            alpha=0.75,
            label=category,
            rasterized=True,
        )

    locator = build_date_locator(daily_df["day"])
    ax.xaxis.set_major_locator(locator)
    format_year_axis(ax)
    ax.axhline(100.0, color="black", linestyle="--", linewidth=1.0, alpha=0.7)
    ax.set_xlabel("Time (daily aggregated)")
    ax.set_ylabel("Water level [%] (daily mean, mean=100)")
    ax.set_title(
        get_plot_title(
            resource_eic, resource_name, "Daily aggregated time series (percent)"
        )
    )
    ax.grid(True, alpha=0.25)
    ax.legend(loc="best")

    plt.tight_layout()
    fig.savefig(output_dir / "timeseries_daily_percent.png", dpi=150)
    plt.close(fig)


def plot_yearly_per_resource_eic(
    df: pd.DataFrame, output_dir: Path, resource_eic: str, resource_name: str
) -> None:
    """Plot the full time series for one calendar year without aggregation."""
    plot_per_resource_eic(
        df, output_dir, resource_eic, resource_name, axis_mode="month"
    )


def plot_yearly_per_resource_eic_percent(
    df: pd.DataFrame, output_dir: Path, resource_eic: str, resource_name: str
) -> None:
    """Plot the percent time series for one calendar year without aggregation."""
    plot_per_resource_eic_percent(
        df, output_dir, resource_eic, resource_name, axis_mode="month"
    )


def iter_year_frames(df: pd.DataFrame) -> list[tuple[int, pd.DataFrame]]:
    """Split a resource time series into separate frames per calendar year."""
    if df.empty or "timestamp" not in df.columns:
        return []

    frame = df.dropna(subset=["timestamp"]).copy()
    if frame.empty:
        return []

    frame["year"] = pd.to_datetime(frame["timestamp"], errors="coerce").dt.year
    frame = frame.dropna(subset=["year"])
    if frame.empty:
        return []

    year_frames: list[tuple[int, pd.DataFrame]] = []
    for year_value, year_frame in frame.groupby("year", sort=True):
        year_frames.append(
            (int(year_value), year_frame.drop(columns=["year"]).reset_index(drop=True))
        )
    return year_frames


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Generate water-level time-series plots by power plant."
    )
    parser.add_argument(
        "--max-analysis-year", type=int, default=DEFAULT_MAX_ANALYSIS_YEAR
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional workflow root; canonical subdirectories are created below it.",
    )
    parser.add_argument(
        "--include-diagnostics",
        action="store_true",
        help=(
            "Also render hourly and per-year variants below "
            "figures/diagnostics/."
        ),
    )
    return parser.parse_args()


def main() -> None:
    """Run the module command-line workflow."""
    args = parse_args()
    if args.max_analysis_year < 1:
        raise ValueError("--max-analysis-year must be a positive integer")
    layout = get_output_layout(getattr(args, "output_dir", None))
    staging_layout = _create_staging_layout(layout)
    published_resources_root = layout.figures / "by_resource"
    include_diagnostics = bool(getattr(args, "include_diagnostics", False))
    processed_resources = 0
    try:
        staging_layout.prepare()
        resources_root = staging_layout.figures / "by_resource"
        resources_root.mkdir(parents=True, exist_ok=True)
        diagnostics_root = staging_layout.figures / "diagnostics" / "by_resource"

        for resource_eic, resource_name, frame in iter_resource_timeseries_data(
            max_analysis_year=args.max_analysis_year
        ):
            print(f"Processing {resource_eic}...")
            safe_dir_name = sanitize_filename(resource_eic)
            resource_dir = resources_root / safe_dir_name
            resource_dir.mkdir(parents=True, exist_ok=True)
            plot_daily_per_resource_eic(
                frame, resource_dir, resource_eic, resource_name
            )
            plot_daily_per_resource_eic_percent(
                frame, resource_dir, resource_eic, resource_name
            )

            if include_diagnostics:
                diagnostic_resource_dir = diagnostics_root / safe_dir_name
                diagnostic_resource_dir.mkdir(parents=True, exist_ok=True)
                plot_per_resource_eic(
                    frame,
                    diagnostic_resource_dir,
                    resource_eic,
                    resource_name,
                )
                plot_per_resource_eic_percent(
                    frame,
                    diagnostic_resource_dir,
                    resource_eic,
                    resource_name,
                )
                yearly_root_dir = diagnostic_resource_dir / "yearly"
                for year_value, year_frame in iter_year_frames(frame):
                    year_dir = yearly_root_dir / str(year_value)
                    year_dir.mkdir(parents=True, exist_ok=True)
                    plot_yearly_per_resource_eic(
                        year_frame, year_dir, resource_eic, resource_name
                    )
                    plot_yearly_per_resource_eic_percent(
                        year_frame, year_dir, resource_eic, resource_name
                    )
                    print(
                        f"Yearly diagnostics finished for {resource_eic} / "
                        f"{year_value}"
                    )

            processed_resources += 1
            print(f"Done: {resource_eic} -> {published_resources_root / safe_dir_name}")

        status = "complete" if processed_resources else "no_data"
        staging_layout.finalize(
            generator=__name__,
            metadata={
                "max_analysis_year": args.max_analysis_year,
                "resource_count": processed_resources,
                "status": status,
                "include_diagnostics": include_diagnostics,
            },
        )
        _commit_staging_layout(staging_layout, layout)
    finally:
        if staging_layout.root.exists():
            shutil.rmtree(staging_layout.root)

    if processed_resources == 0:
        print("No data found.")
        return

    print(f"Number of power plants: {processed_resources}")
    print(f"Base directory: {published_resources_root}")


if __name__ == "__main__":
    main()
