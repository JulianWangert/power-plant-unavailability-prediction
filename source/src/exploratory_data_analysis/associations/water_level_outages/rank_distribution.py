"""Compare outage-status distributions across relative river-level ranks."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection

matplotlib.use("Agg")
import matplotlib.pyplot as plt


from exploratory_data_analysis.common import (
    DEFAULT_MIN_ANALYSIS_YEAR,
    DEFAULT_MAX_ANALYSIS_YEAR,
    LOCAL_TIMEZONE,
    NO_OUTAGE,
    STATUS_COLORS,
    get_target_engine,
    outage_status_value_sql,
)
from exploratory_data_analysis.output_contract import (
    EdaOutputLayout,
    eda_output_layout,
)
from exploratory_data_analysis.paths import EDA_OUTPUTS_ROOT


OUTPUT_DOMAIN = "associations"
OUTPUT_WORKFLOW = "water_level_rank_distribution"
_DEFAULT_LAYOUT = eda_output_layout(
    OUTPUT_DOMAIN,
    OUTPUT_WORKFLOW,
    base_dir=EDA_OUTPUTS_ROOT,
)
OUTPUT_DIR = _DEFAULT_LAYOUT.figures
SOURCE_VIEW = "analytics.timeseries_features"
BASELINE_CATEGORY = NO_OUTAGE
OUTAGE_CATEGORIES = {
    "planned": "Planned maintenance",
    "unplanned": "Unplanned outage",
}
CATEGORY_ORDER = [
    BASELINE_CATEGORY,
    OUTAGE_CATEGORIES["planned"],
    OUTAGE_CATEGORIES["unplanned"],
]
CATEGORY_COLORS = {
    BASELINE_CATEGORY: STATUS_COLORS[BASELINE_CATEGORY],
    OUTAGE_CATEGORIES["planned"]: STATUS_COLORS[OUTAGE_CATEGORIES["planned"]],
    OUTAGE_CATEGORIES["unplanned"]: STATUS_COLORS[OUTAGE_CATEGORIES["unplanned"]],
}
CDF_OUTPUT_NAME = "cumulative_density_outage_water_level.png"
MANAGED_FIGURE_NAMES = {
    CDF_OUTPUT_NAME,
    "cumulative_density_outage_water_level.pdf",
}
RIVER_RANK_PERCENT_COLUMN = "river_rank_percent"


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


def _load_outage_points(connection: Connection, max_analysis_year: int) -> pd.DataFrame:
    """Load binned relative river-level ranks on an existing snapshot connection."""
    status_sql = outage_status_value_sql("t.outage_business_type")
    query = text(
        f"""
        WITH base AS (
            SELECT {status_sql} AS business_type_normalized,
                   LEAST(100.0, GREATEST(0.0, t.pegel_relativer_rang::double precision * 100.0)) AS rank_percent
            FROM {SOURCE_VIEW} t
            WHERE t.pegel_relativer_rang IS NOT NULL
              AND t.is_observed_study_hour IS TRUE
              AND EXTRACT(YEAR FROM t."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        )
        SELECT business_type_normalized,
               ROUND(rank_percent::numeric, 1)::double precision AS river_rank_percent,
               COUNT(*) AS interval_count
        FROM base
        GROUP BY business_type_normalized, ROUND(rank_percent::numeric, 1)
        """
    )
    counts = pd.read_sql_query(
        query, connection, params={"max_analysis_year": max_analysis_year}
    )

    if counts.empty:
        return pd.DataFrame(
            columns=["business_type_normalized", "river_rank_percent", "interval_count"]
        )

    counts["river_rank_percent"] = pd.to_numeric(
        counts["river_rank_percent"],
        errors="coerce",
    )
    counts["interval_count"] = (
        pd.to_numeric(counts["interval_count"], errors="coerce").fillna(0).astype(int)
    )
    return counts.dropna(subset=["river_rank_percent"]).reset_index(drop=True)


def _load_distribution_stats(
    connection: Connection, max_analysis_year: int
) -> pd.DataFrame:
    """Load exact descriptive rank statistics on an existing snapshot connection."""
    status_sql = outage_status_value_sql("t.outage_business_type")
    query = text(
        f"""
        WITH base AS (
            SELECT {status_sql} AS business_type_normalized,
                   LEAST(100.0, GREATEST(0.0, t.pegel_relativer_rang::double precision * 100.0)) AS rank_percent
            FROM {SOURCE_VIEW} t
            WHERE t.pegel_relativer_rang IS NOT NULL
              AND t.is_observed_study_hour IS TRUE
              AND EXTRACT(YEAR FROM t."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        )
        SELECT business_type_normalized,
               COUNT(*) AS count,
               AVG(rank_percent) AS mean_percent,
               STDDEV_SAMP(rank_percent) AS std_percent,
               MIN(rank_percent) AS min_percent,
               percentile_cont(0.10) WITHIN GROUP (ORDER BY rank_percent) AS p10_percent,
               percentile_cont(0.25) WITHIN GROUP (ORDER BY rank_percent) AS p25_percent,
               percentile_cont(0.50) WITHIN GROUP (ORDER BY rank_percent) AS median_percent,
               percentile_cont(0.75) WITHIN GROUP (ORDER BY rank_percent) AS p75_percent,
               percentile_cont(0.90) WITHIN GROUP (ORDER BY rank_percent) AS p90_percent,
               MAX(rank_percent) AS max_percent
        FROM base
        GROUP BY business_type_normalized
        """
    )
    stats = pd.read_sql_query(
        query, connection, params={"max_analysis_year": max_analysis_year}
    )

    if stats.empty:
        return stats

    baseline = stats[stats["business_type_normalized"] == BASELINE_CATEGORY]
    if not baseline.empty:
        stats["median_difference_to_no_outage_percent"] = stats[
            "median_percent"
        ] - float(baseline["median_percent"].iloc[0])
        stats["mean_difference_to_no_outage_percent"] = stats["mean_percent"] - float(
            baseline["mean_percent"].iloc[0]
        )

    order_map = {category: index for index, category in enumerate(CATEGORY_ORDER)}
    stats["_order"] = (
        stats["business_type_normalized"].map(order_map).fillna(len(order_map))
    )
    return (
        stats.sort_values("_order", kind="mergesort")
        .drop(columns="_order")
        .reset_index(drop=True)
    )


def load_distribution_inputs(
    max_analysis_year: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load binned counts and exact statistics from one repeatable-read snapshot."""
    engine = get_target_engine()
    try:
        with engine.connect() as connection:
            with connection.begin():
                connection.exec_driver_sql(
                    "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
                )
                counts = _load_outage_points(connection, max_analysis_year)
                stats = _load_distribution_stats(connection, max_analysis_year)
        return counts, stats
    finally:
        engine.dispose()


def _category_counts(counts: pd.DataFrame, category: str) -> pd.DataFrame:
    if RIVER_RANK_PERCENT_COLUMN not in counts:
        raise KeyError(f"Counts frame must include '{RIVER_RANK_PERCENT_COLUMN}'.")

    category_counts = counts[counts["business_type_normalized"] == category].copy()
    return category_counts.sort_values(RIVER_RANK_PERCENT_COLUMN, kind="mergesort")


def _stats_row(stats: pd.DataFrame, category: str) -> pd.Series | None:
    subset = stats[stats["business_type_normalized"] == category]
    if subset.empty:
        return None
    return subset.iloc[0]


def _format_count(value: int) -> str:
    return f"{value:,}"


def _build_ecdf_series(
    category_counts: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray, int]:
    total = int(category_counts["interval_count"].sum())
    if category_counts.empty or total <= 0:
        return np.array([], dtype=float), np.array([], dtype=float), 0

    x_values = category_counts[RIVER_RANK_PERCENT_COLUMN].to_numpy(dtype=float)
    y_values = category_counts["interval_count"].cumsum().to_numpy(dtype=float) / total
    return x_values, y_values, total


def _evaluate_step_ecdf(
    x_values: np.ndarray, y_values: np.ndarray, grid: np.ndarray
) -> np.ndarray:
    if x_values.size == 0 or y_values.size == 0:
        return np.zeros_like(grid, dtype=float)

    indices = np.searchsorted(x_values, grid, side="right") - 1
    evaluated = np.zeros_like(grid, dtype=float)
    valid_indices = indices >= 0
    evaluated[valid_indices] = y_values[indices[valid_indices]]
    return evaluated


def _format_median_shift(stats: pd.DataFrame | None) -> str | None:
    if stats is None or stats.empty:
        return None

    lines = []
    for category in CATEGORY_ORDER:
        row = _stats_row(stats, category)
        if row is None:
            continue

        if category == BASELINE_CATEGORY:
            lines.append(f"{category}: median {row['median_percent']:.1f}%")
        else:
            if "median_difference_to_no_outage_percent" not in row.index:
                continue
            lines.append(
                f"{category}: median {row['median_percent']:.1f}% "
                f"({row['median_difference_to_no_outage_percent']:+.1f} pp)"
            )
    return "\n".join(lines) if lines else None


def _render_cumulative_density(
    counts: pd.DataFrame,
    output_name: str,
    stats: pd.DataFrame | None = None,
    output_dir: Path | None = None,
) -> None:
    target_dir = OUTPUT_DIR if output_dir is None else output_dir
    fig, (cdf_ax, diff_ax) = plt.subplots(
        2,
        1,
        figsize=(8.2, 6.0),
        sharex=True,
        gridspec_kw={"height_ratios": [3.2, 1.35], "hspace": 0.08},
    )
    ecdf_by_category: dict[str, tuple[np.ndarray, np.ndarray, int]] = {}

    for category in CATEGORY_ORDER:
        category_counts = _category_counts(counts, category)
        x_values, y_values, total = _build_ecdf_series(category_counts)
        if x_values.size < 2:
            continue

        ecdf_by_category[category] = (x_values, y_values, total)
        cdf_ax.step(
            x_values,
            y_values,
            where="post",
            linewidth=1.9,
            color=CATEGORY_COLORS[category],
            label=f"{category} (n={_format_count(total)})",
        )

    if not ecdf_by_category:
        plt.close(fig)
        print("Not enough data points for the cumulative density plot.")
        return

    cdf_ax.plot(
        [0.0, 100.0],
        [0.0, 1.0],
        color="0.45",
        linestyle=":",
        linewidth=0.9,
        label="Uniform reference",
    )

    median_text = _format_median_shift(stats)
    if median_text:
        cdf_ax.text(
            0.03,
            0.97,
            median_text,
            ha="left",
            va="top",
            transform=cdf_ax.transAxes,
            fontsize=8.2,
            bbox={
                "facecolor": "white",
                "alpha": 0.88,
                "edgecolor": "0.8",
                "linewidth": 0.6,
            },
        )

    baseline_series = ecdf_by_category.get(BASELINE_CATEGORY)
    grid = np.linspace(0.0, 100.0, 1001)
    max_abs_difference = 0.0
    if baseline_series is not None:
        baseline_cdf = _evaluate_step_ecdf(baseline_series[0], baseline_series[1], grid)
        for category in CATEGORY_ORDER:
            if category == BASELINE_CATEGORY or category not in ecdf_by_category:
                continue

            category_series = ecdf_by_category[category]
            category_cdf = _evaluate_step_ecdf(
                category_series[0], category_series[1], grid
            )
            difference_percentage_points = (category_cdf - baseline_cdf) * 100.0
            max_abs_difference = max(
                max_abs_difference, float(np.abs(difference_percentage_points).max())
            )
            diff_ax.step(
                grid,
                difference_percentage_points,
                where="post",
                color=CATEGORY_COLORS[category],
                linewidth=1.5,
                label=category,
            )

    difference_limit = max(2.5, np.ceil(max_abs_difference * 2.0) / 2.0)
    diff_ax.axhline(0.0, color="0.35", linewidth=0.9)
    diff_ax.set_ylim(-difference_limit, difference_limit)
    diff_ax.set_ylabel("CDF difference\n[pp]", fontsize=9.5)
    diff_ax.grid(True, axis="y", alpha=0.22)

    cdf_ax.set_ylabel("Empirical cumulative probability", fontsize=10.5)
    cdf_ax.set_title("Relative river-level rank by outage status", fontsize=13, pad=10)
    cdf_ax.set_xlim(0.0, 100.0)
    cdf_ax.set_ylim(0.0, 1.0)
    cdf_ax.set_yticks(np.linspace(0.0, 1.0, 5))
    cdf_ax.grid(True, axis="y", alpha=0.22)
    cdf_ax.legend(frameon=False, loc="lower right", fontsize=8.4)

    diff_ax.set_xlabel("Relative river-level rank [%]", fontsize=10.5)

    for axis in (cdf_ax, diff_ax):
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)
        axis.tick_params(labelsize=9)

    target_dir.mkdir(parents=True, exist_ok=True)
    save_path = target_dir / output_name
    fig.savefig(save_path, dpi=300, bbox_inches="tight")
    fig.savefig(save_path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)
    print(f"Cumulative density saved to: {save_path}")


def run_cumulative_density_analysis(
    counts: pd.DataFrame,
    stats: pd.DataFrame | None = None,
    output_dir: Path | None = None,
) -> None:
    """Plot empirical cumulative rank distributions for all outage statuses."""
    if counts.empty:
        print("No data available for the cumulative density.")
        return

    _render_cumulative_density(counts, CDF_OUTPUT_NAME, stats, output_dir)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Plot river-rank distributions by outage status."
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
    return parser.parse_args()


def main() -> None:
    """Run the module command-line workflow."""
    args = parse_args()
    if args.max_analysis_year < DEFAULT_MIN_ANALYSIS_YEAR:
        raise ValueError(
            f"--max-analysis-year must be at least {DEFAULT_MIN_ANALYSIS_YEAR}."
        )
    layout = get_output_layout(getattr(args, "output_dir", None))

    print("Starting aggregated data preparation...")
    counts, stats = load_distribution_inputs(args.max_analysis_year)

    if counts.empty:
        print("Aborting: no data found.")
        layout.cleanup_from_manifest()
        layout.prepare()
        for file_name in MANAGED_FIGURE_NAMES:
            (layout.figures / file_name).unlink(missing_ok=True)
        layout.finalize(
            generator=__name__,
            metadata={
                "source_view": SOURCE_VIEW,
                "min_analysis_year": DEFAULT_MIN_ANALYSIS_YEAR,
                "max_analysis_year": args.max_analysis_year,
                "status": "no_data",
            },
        )
        return

    layout.cleanup_from_manifest()
    layout.prepare()
    for file_name in MANAGED_FIGURE_NAMES:
        (layout.figures / file_name).unlink(missing_ok=True)
    counts.to_csv(layout.tables / "river_level_rank_binned_counts.csv", index=False)
    stats.to_csv(layout.tables / "river_level_rank_distribution_stats.csv", index=False)
    print(f"Loaded aggregated rank bins: {len(counts)}.")

    run_cumulative_density_analysis(counts, stats, layout.figures)
    layout.finalize(
        generator=__name__,
        metadata={
            "source_view": SOURCE_VIEW,
            "study_population_filter": "is_observed_study_hour IS TRUE",
            "min_analysis_year": DEFAULT_MIN_ANALYSIS_YEAR,
            "max_analysis_year": args.max_analysis_year,
            "rank_bin_rows": len(counts),
            "distribution_stat_rows": len(stats),
            "status": "complete",
        },
    )


if __name__ == "__main__":
    main()
