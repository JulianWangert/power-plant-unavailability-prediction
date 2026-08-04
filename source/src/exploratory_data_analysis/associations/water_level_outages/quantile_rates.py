"""Descriptive quantile-stratified outage-rate association workflow."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

matplotlib.use("Agg")
import matplotlib.pyplot as plt


from exploratory_data_analysis.common import (
    DEFAULT_MIN_ANALYSIS_YEAR,
    DEFAULT_MAX_ANALYSIS_YEAR,
    LOCAL_TIMEZONE,
    OUTAGE_TYPES,
    STATUS_COLORS,
    STATUS_ORDER as OUTAGE_STATUS_ORDER,
    get_target_engine,
    normalize_scalar,
    outage_status_value_sql,
)
from exploratory_data_analysis.output_contract import (
    EdaOutputLayout,
    eda_output_layout,
)
from exploratory_data_analysis.paths import EDA_OUTPUTS_ROOT


QUANTILE_LEVELS = ["monthly_q", "overall_q"]
QUANTILE_LEVEL_LABELS = {
    "monthly_q": "Month-specific river-level quantiles",
    "overall_q": "Study-period river-level quantiles",
}
MONTHLY_HEATMAP_FILENAMES = {
    "monthly_q": "monthly_outage_rates_month_specific_quantiles.png",
    "overall_q": "monthly_outage_rates_study_period_quantiles.png",
}
SOURCE_VIEW = "analytics.timeseries_features"
SUMMARY_FILENAME = "quantile_association_summary.json"
OUTPUT_DOMAIN = "associations"
OUTPUT_WORKFLOW = "water_level_quantile_rates"
MANAGED_FIGURE_NAMES = {
    *(f"overall_outage_rate_{level}.png" for level in QUANTILE_LEVELS),
    *(f"overall_status_composition_{level}.png" for level in QUANTILE_LEVELS),
    *MONTHLY_HEATMAP_FILENAMES.values(),
}


def remove_managed_figures(output_dir: Path) -> None:
    """Remove figures owned by this workflow before regenerating outputs."""
    for file_name in MANAGED_FIGURE_NAMES:
        (output_dir / file_name).unlink(missing_ok=True)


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


def normalize_quantile_label(value: object) -> str:
    """Convert a quantile value to a stable label string."""
    return normalize_scalar(value)


def quantile_order_value(value: object) -> float:
    """Extract a numeric ordering value from a quantile label when possible."""
    label = normalize_quantile_label(value)
    if not label:
        return float("nan")

    numeric = pd.to_numeric(label, errors="coerce")
    if pd.notna(numeric):
        return float(numeric)

    match = re.search(r"(\d+(?:\.\d+)?)", label)
    if match is not None:
        return float(match.group(1))

    return float("nan")


def _sort_output(df: pd.DataFrame, monthly: bool) -> pd.DataFrame:
    if df.empty:
        return df

    sort_columns = ["quantile_level", "business_type", "quantile_order"]
    if monthly:
        sort_columns = ["month", *sort_columns]
    return df.sort_values(sort_columns, kind="mergesort").reset_index(drop=True)


def load_quantile_status_counts(
    engine: Engine,
    *,
    quantile_column: str,
    quantile_level: str,
    monthly: bool,
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
) -> pd.DataFrame:
    """Load pre-aggregated status counts for one quantile definition."""
    month_select = (
        f"to_char(\"timestamp\" AT TIME ZONE '{LOCAL_TIMEZONE}', 'YYYY-MM') AS month,"
        if monthly
        else ""
    )
    month_group = "month," if monthly else ""
    status_sql = outage_status_value_sql("t.outage_business_type")
    query = text(
        f"""
        WITH base AS (
            SELECT {month_select.replace('"timestamp"', 't."timestamp"')}
                   t.{quantile_column} AS quantile_class,
                   {status_sql} AS business_type
            FROM {SOURCE_VIEW} t
            WHERE t."timestamp" IS NOT NULL
              AND t.is_observed_study_hour IS TRUE
              AND t.{quantile_column} IS NOT NULL
              AND EXTRACT(YEAR FROM t."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        )
        SELECT '{quantile_level}' AS quantile_level,
               {month_group}
               quantile_class,
               business_type,
               COUNT(*) AS count
        FROM base
        GROUP BY {month_group} quantile_class, business_type
        """
    )
    with engine.connect() as conn:
        return pd.read_sql_query(
            query, conn, params={"max_analysis_year": max_analysis_year}
        )


def _ordered_quantile_labels_from_counts(counts: pd.DataFrame) -> list[str]:
    if counts.empty:
        return []

    ordered = (
        counts[["quantile_class"]]
        .drop_duplicates(subset=["quantile_class"], keep="first")
        .assign(
            quantile_order=lambda data: data["quantile_class"].apply(
                quantile_order_value
            )
        )
        .assign(_sort_order=lambda data: data["quantile_order"].fillna(float("inf")))
        .sort_values(["_sort_order", "quantile_class"], kind="mergesort")
    )
    return ordered["quantile_class"].astype(str).tolist()


def calculate_status_distribution_from_counts(
    counts: pd.DataFrame, *, monthly: bool
) -> pd.DataFrame:
    """Calculate quantile status composition from pre-aggregated counts."""
    if counts.empty:
        return pd.DataFrame()

    frame = counts.copy()
    frame["count"] = (
        pd.to_numeric(frame["count"], errors="coerce").fillna(0).astype(float)
    )
    group_columns = ["quantile_level", "month"] if monthly else ["quantile_level"]
    rows: list[dict[str, Any]] = []

    for group_key, group_frame in frame.groupby(group_columns, dropna=False, sort=True):
        if not isinstance(group_key, tuple):
            group_key = (group_key,)
        group_values = dict(zip(group_columns, group_key))
        scope_total = float(group_frame["count"].sum())
        status_totals = group_frame.groupby("business_type")["count"].sum().to_dict()
        quantile_totals = group_frame.groupby("quantile_class")["count"].sum().to_dict()
        quantile_labels = _ordered_quantile_labels_from_counts(group_frame)

        for quantile_label in quantile_labels:
            quantile_total = float(quantile_totals.get(quantile_label, 0.0))
            quantile_frame = group_frame[
                group_frame["quantile_class"] == quantile_label
            ]
            count_by_status = (
                quantile_frame.groupby("business_type")["count"].sum().to_dict()
            )
            for status in OUTAGE_STATUS_ORDER:
                count = float(count_by_status.get(status, 0.0))
                status_total = float(status_totals.get(status, 0.0))
                row: dict[str, Any] = {
                    "quantile_level": group_values["quantile_level"],
                    "business_type": status,
                    "quantile_class": quantile_label,
                    "quantile_order": quantile_order_value(quantile_label),
                    "count": int(count),
                    "quantile_total": int(quantile_total),
                    "business_type_total": int(status_total),
                    "scope_total_intervals": int(scope_total),
                    "share_within_quantile_percent": round(
                        count / quantile_total * 100.0, 4
                    )
                    if quantile_total
                    else 0.0,
                    "share_within_business_type_percent": round(
                        count / status_total * 100.0, 4
                    )
                    if status_total
                    else 0.0,
                    "share_of_scope_intervals_percent": round(
                        count / scope_total * 100.0, 4
                    )
                    if scope_total
                    else 0.0,
                }
                if monthly:
                    row["month"] = group_values["month"]
                rows.append(row)

    return _sort_output(pd.DataFrame(rows), monthly=monthly)


def calculate_outage_rates_from_counts(
    counts: pd.DataFrame, *, monthly: bool
) -> pd.DataFrame:
    """Calculate outage rates and lift values from pre-aggregated counts."""
    if counts.empty:
        return pd.DataFrame()

    frame = counts.copy()
    frame["count"] = (
        pd.to_numeric(frame["count"], errors="coerce").fillna(0).astype(float)
    )
    group_columns = ["quantile_level", "month"] if monthly else ["quantile_level"]
    rows: list[dict[str, Any]] = []

    for group_key, group_frame in frame.groupby(group_columns, dropna=False, sort=True):
        if not isinstance(group_key, tuple):
            group_key = (group_key,)
        group_values = dict(zip(group_columns, group_key))
        scope_total = float(group_frame["count"].sum())
        outage_totals = {
            outage_type: float(
                group_frame.loc[
                    group_frame["business_type"] == outage_type, "count"
                ].sum()
            )
            for outage_type in OUTAGE_TYPES
        }
        quantile_totals = group_frame.groupby("quantile_class")["count"].sum().to_dict()
        quantile_labels = _ordered_quantile_labels_from_counts(group_frame)

        for quantile_label in quantile_labels:
            quantile_total = float(quantile_totals.get(quantile_label, 0.0))
            quantile_frame = group_frame[
                group_frame["quantile_class"] == quantile_label
            ]
            count_by_status = (
                quantile_frame.groupby("business_type")["count"].sum().to_dict()
            )
            no_outage_count = float(count_by_status.get("No outage", 0.0))

            for outage_type in OUTAGE_TYPES:
                outage_count = float(count_by_status.get(outage_type, 0.0))
                outage_rate_percent = (
                    outage_count / quantile_total * 100.0 if quantile_total else 0.0
                )
                outage_rate_per_1000 = (
                    outage_count / quantile_total * 1000.0 if quantile_total else 0.0
                )
                overall_rate_percent = (
                    outage_totals[outage_type] / scope_total * 100.0
                    if scope_total
                    else 0.0
                )
                lift = (
                    outage_rate_percent / overall_rate_percent
                    if overall_rate_percent
                    else float("nan")
                )

                row: dict[str, Any] = {
                    "quantile_level": group_values["quantile_level"],
                    "business_type": outage_type,
                    "quantile_class": quantile_label,
                    "quantile_order": quantile_order_value(quantile_label),
                    "quantile_total": int(quantile_total),
                    "no_outage_count": int(no_outage_count),
                    "outage_count": int(outage_count),
                    "scope_total_intervals": int(scope_total),
                    "overall_outage_count": int(outage_totals[outage_type]),
                    "outage_rate_percent": round(outage_rate_percent, 6),
                    "outage_rate_per_1000_intervals": round(outage_rate_per_1000, 6),
                    "overall_outage_rate_percent": round(overall_rate_percent, 6),
                    "lift_vs_overall_rate": round(lift, 6)
                    if pd.notna(lift)
                    else float("nan"),
                }
                if monthly:
                    row["month"] = group_values["month"]
                rows.append(row)

    return _sort_output(pd.DataFrame(rows), monthly=monthly)


def _build_outputs_from_counts(
    overall_counts: pd.DataFrame, monthly_counts: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    """Build all CSV-ready quantile outputs from aggregated count tables."""
    return {
        "status_distribution_overall": calculate_status_distribution_from_counts(
            overall_counts, monthly=False
        ),
        "status_distribution_monthly": calculate_status_distribution_from_counts(
            monthly_counts, monthly=True
        ),
        "outage_rates_overall": calculate_outage_rates_from_counts(
            overall_counts, monthly=False
        ),
        "outage_rates_monthly": calculate_outage_rates_from_counts(
            monthly_counts, monthly=True
        ),
    }


def _safe_name(value: object) -> str:
    return str(value).replace(" ", "_").replace("/", "_").replace("\\", "_")


def plot_overall_outage_rates(rates_df: pd.DataFrame, out_dir: Path) -> None:
    """Plot outage rates per 1000 intervals by river-level quantile class."""
    required = {
        "quantile_level",
        "business_type",
        "quantile_class",
        "outage_rate_per_1000_intervals",
    }
    if rates_df.empty or required.difference(rates_df.columns):
        return

    for quantile_level in rates_df["quantile_level"].dropna().unique():
        subset = rates_df[rates_df["quantile_level"] == quantile_level].copy()
        quantile_order = _ordered_quantile_labels_from_counts(subset)
        pivot = subset.pivot_table(
            index="quantile_class",
            columns="business_type",
            values="outage_rate_per_1000_intervals",
            aggfunc="mean",
            fill_value=0.0,
        ).reindex(index=quantile_order, columns=OUTAGE_TYPES, fill_value=0.0)
        if pivot.empty:
            continue

        fig, ax = plt.subplots(figsize=(10.5, 5.5))
        x_positions = np.arange(len(pivot.index))
        width = 0.36
        for offset, outage_type in zip([-width / 2, width / 2], OUTAGE_TYPES):
            ax.bar(
                x_positions + offset,
                pivot[outage_type].to_numpy(dtype=float),
                width=width,
                color=STATUS_COLORS[outage_type],
                label=outage_type,
            )

        ax.set_xticks(x_positions)
        ax.set_xticklabels(pivot.index.astype(str))
        ax.set_ylabel("Outage intervals per 1000 intervals")
        ax.set_xlabel("River-level quantile class")
        quantile_label = QUANTILE_LEVEL_LABELS.get(
            str(quantile_level), str(quantile_level)
        )
        ax.set_title(f"Outage rate by {quantile_label.lower()}")
        ax.grid(True, axis="y", alpha=0.22)
        ax.legend(frameon=False)
        fig.tight_layout()
        fig.savefig(
            out_dir / f"overall_outage_rate_{_safe_name(quantile_level)}.png", dpi=200
        )
        plt.close(fig)


def _year_tick_positions(month_labels: pd.Index) -> tuple[list[int], list[str]]:
    """Return one readable tick at the first observed month of each year."""
    periods = pd.to_datetime(month_labels.astype(str), format="%Y-%m", errors="coerce")
    positions: list[int] = []
    labels: list[str] = []
    seen_years: set[int] = set()
    for position, period in enumerate(periods):
        if pd.isna(period) or period.year in seen_years:
            continue
        positions.append(position)
        labels.append(str(period.year))
        seen_years.add(period.year)
    if positions:
        return positions, labels
    step = max(1, len(month_labels) // 10)
    positions = list(range(0, len(month_labels), step))
    return positions, [str(month_labels[position]) for position in positions]


def _monthly_rate_pivot(
    frame: pd.DataFrame,
    *,
    outage_type: str,
    quantile_order: list[str],
    month_order: list[str],
) -> pd.DataFrame:
    """Build one status facet on a shared month and quantile grid."""
    subset = frame[frame["business_type"] == outage_type]
    return subset.pivot_table(
        index="month",
        columns="quantile_class",
        values="outage_rate_per_1000_intervals",
        aggfunc="mean",
    ).reindex(index=month_order, columns=quantile_order)


def plot_monthly_rate_heatmaps(monthly_rates_df: pd.DataFrame, out_dir: Path) -> None:
    """Plot one status-faceted monthly heatmap per quantile definition."""
    required = {
        "month",
        "quantile_level",
        "business_type",
        "quantile_class",
        "outage_rate_per_1000_intervals",
    }
    if monthly_rates_df.empty or required.difference(monthly_rates_df.columns):
        return

    monthly = monthly_rates_df.loc[monthly_rates_df["month"].notna()].copy()
    if monthly.empty:
        return
    monthly["month"] = monthly["month"].astype(str)

    for quantile_level in QUANTILE_LEVELS:
        level_frame = monthly[monthly["quantile_level"] == quantile_level].copy()
        if level_frame.empty:
            continue
        quantile_order = _ordered_quantile_labels_from_counts(level_frame)
        month_order = sorted(level_frame["month"].dropna().unique().tolist())
        if not quantile_order or not month_order:
            continue
        pivots = [
            _monthly_rate_pivot(
                level_frame,
                outage_type=outage_type,
                quantile_order=quantile_order,
                month_order=month_order,
            )
            for outage_type in OUTAGE_TYPES
        ]
        finite_values = np.concatenate(
            [
                pivot.to_numpy(dtype=float).ravel()
                for pivot in pivots
                if not pivot.empty
            ]
        )
        finite_values = finite_values[np.isfinite(finite_values)]
        if not finite_values.size:
            continue

        fig_height = max(5.0, min(11.5, 0.085 * len(month_order) + 2.5))
        fig, axes = plt.subplots(
            1,
            len(OUTAGE_TYPES),
            figsize=(14.5, fig_height),
            sharex=True,
            sharey=True,
        )
        axes = np.atleast_1d(axes)
        color_map = plt.get_cmap("viridis").copy()
        color_map.set_bad("#eeeeee")
        image = None
        year_positions, year_labels = _year_tick_positions(pd.Index(month_order))
        for ax, outage_type, pivot in zip(axes, OUTAGE_TYPES, pivots):
            image = ax.imshow(
                pivot.to_numpy(dtype=float),
                aspect="auto",
                cmap=color_map,
                vmin=float(finite_values.min()),
                vmax=float(finite_values.max()),
            )
            ax.set_xticks(np.arange(len(quantile_order)))
            ax.set_xticklabels(quantile_order)
            ax.set_yticks(year_positions)
            ax.set_yticklabels(year_labels)
            ax.set_xlabel("River-level quantile class")
            ax.set_title(outage_type)
        axes[0].set_ylabel("Year (first observed month marked)")
        quantile_label = QUANTILE_LEVEL_LABELS[quantile_level]
        fig.suptitle(
            f"Monthly outage rates by {quantile_label.lower()}\n"
            "Status facets use one shared color scale",
            y=0.995,
        )
        fig.subplots_adjust(
            left=0.08,
            right=0.87,
            bottom=0.10,
            top=0.88,
            wspace=0.08,
        )
        if image is not None:
            colorbar_axis = fig.add_axes((0.90, 0.12, 0.018, 0.72))
            colorbar = fig.colorbar(image, cax=colorbar_axis)
            colorbar.set_label("Outage intervals per 1000 observed intervals")
        fig.savefig(out_dir / MONTHLY_HEATMAP_FILENAMES[quantile_level], dpi=200)
        plt.close(fig)


def plot_quantile_outputs(
    *,
    rates_overall: pd.DataFrame,
    rates_monthly: pd.DataFrame,
    output_dir: Path,
) -> None:
    """Create and save quantile outputs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    remove_managed_figures(output_dir)
    plot_overall_outage_rates(rates_overall, output_dir)
    plot_monthly_rate_heatmaps(rates_monthly, output_dir)


def _json_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Return JSON-safe records with non-finite values represented as null."""
    json_frame = frame.astype(object).where(pd.notna(frame), None)
    for column in frame.select_dtypes(include=[np.number]).columns:
        finite = np.isfinite(pd.to_numeric(frame[column], errors="coerce"))
        json_frame.loc[~finite, column] = None
    return json_frame.to_dict(orient="records")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Analyze outage rates across river-level quantiles."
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

    engine = get_target_engine()

    print("Loading aggregated quantile counts from the database...")
    overall_counts = pd.concat(
        [
            load_quantile_status_counts(
                engine,
                quantile_column="monthly_quantile_class",
                quantile_level="monthly_q",
                monthly=False,
                max_analysis_year=args.max_analysis_year,
            ),
            load_quantile_status_counts(
                engine,
                quantile_column="overall_quantile_class",
                quantile_level="overall_q",
                monthly=False,
                max_analysis_year=args.max_analysis_year,
            ),
        ],
        ignore_index=True,
    )
    monthly_counts = pd.concat(
        [
            load_quantile_status_counts(
                engine,
                quantile_column="monthly_quantile_class",
                quantile_level="monthly_q",
                monthly=True,
                max_analysis_year=args.max_analysis_year,
            ),
            load_quantile_status_counts(
                engine,
                quantile_column="overall_quantile_class",
                quantile_level="overall_q",
                monthly=True,
                max_analysis_year=args.max_analysis_year,
            ),
        ],
        ignore_index=True,
    )
    if overall_counts.empty and monthly_counts.empty:
        print("No quantile data found.")
        layout.cleanup_from_manifest()
        layout.prepare()
        remove_managed_figures(layout.figures)
        layout.finalize(
            generator=__name__,
            metadata={
                "source_view": SOURCE_VIEW,
                "study_population_filter": "is_observed_study_hour IS TRUE",
                "min_analysis_year": DEFAULT_MIN_ANALYSIS_YEAR,
                "max_analysis_year": args.max_analysis_year,
                "status": "no_data",
            },
        )
        return

    print("Computing quantile distributions and outage rates...")
    outputs = _build_outputs_from_counts(overall_counts, monthly_counts)

    status_overall = outputs["status_distribution_overall"]
    status_monthly = outputs["status_distribution_monthly"]
    rates_overall = outputs["outage_rates_overall"]
    rates_monthly = outputs["outage_rates_monthly"]

    summary = {
        "source_view": SOURCE_VIEW,
        "study_population_filter": "is_observed_study_hour IS TRUE",
        "min_analysis_year": DEFAULT_MIN_ANALYSIS_YEAR,
        "max_analysis_year": args.max_analysis_year,
        "row_counts": {
            "quantile_status_counts_overall": len(overall_counts),
            "quantile_status_counts_monthly": len(monthly_counts),
            "quantile_status_distribution_overall": len(status_overall),
            "quantile_status_distribution_monthly": len(status_monthly),
            "quantile_outage_rates_overall": len(rates_overall),
            "quantile_outage_rates_monthly": len(rates_monthly),
        },
    }
    quantile_types = {
        "business_types": OUTAGE_STATUS_ORDER,
        "outage_types": OUTAGE_TYPES,
        "quantile_levels": {
            "monthly_q": _ordered_quantile_labels_from_counts(
                overall_counts[overall_counts["quantile_level"] == "monthly_q"]
            ),
            "overall_q": _ordered_quantile_labels_from_counts(
                overall_counts[overall_counts["quantile_level"] == "overall_q"]
            ),
        },
    }

    layout.cleanup_from_manifest()
    layout.prepare()
    remove_managed_figures(layout.figures)

    print(f"Saving result tables to {layout.tables}...")
    overall_counts.to_csv(
        layout.tables / "quantile_status_counts_overall.csv", index=False
    )
    monthly_counts.to_csv(
        layout.tables / "quantile_status_counts_monthly.csv", index=False
    )
    status_overall.to_csv(
        layout.tables / "quantile_status_distribution_overall.csv", index=False
    )
    status_monthly.to_csv(
        layout.tables / "quantile_status_distribution_monthly.csv", index=False
    )
    rates_overall.to_csv(
        layout.tables / "quantile_outage_rates_overall.csv", index=False
    )
    rates_monthly.to_csv(
        layout.tables / "quantile_outage_rates_monthly.csv", index=False
    )
    (layout.metadata / SUMMARY_FILENAME).write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    (layout.metadata / "quantile_types.json").write_text(
        json.dumps(quantile_types, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(f"Creating quantile plots in {layout.figures}...")
    plot_quantile_outputs(
        rates_overall=rates_overall,
        rates_monthly=rates_monthly,
        output_dir=layout.figures,
    )

    layout.finalize(
        generator=__name__,
        metadata={
            **summary,
            "business_types": OUTAGE_STATUS_ORDER,
            "outage_types": OUTAGE_TYPES,
            "quantile_levels": QUANTILE_LEVELS,
            "status": "complete",
        },
    )

    print("Done. Quantile distribution, outage rates, and plots were computed.")


if __name__ == "__main__":
    main()
