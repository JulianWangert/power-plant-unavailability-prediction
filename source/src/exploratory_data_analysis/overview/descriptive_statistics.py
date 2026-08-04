"""Generate descriptive statistics for the EDA study population."""

from __future__ import annotations

import argparse

import matplotlib
import numpy as np
import pandas as pd
from sqlalchemy import text

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import SymLogNorm


from exploratory_data_analysis.common import (
    DEFAULT_MIN_ANALYSIS_YEAR,
    DEFAULT_MAX_ANALYSIS_YEAR,
    LOCAL_TIMEZONE,
    OUTAGE_TYPES,
    STATUS_COLORS,
    get_target_engine,
    outage_status_value_sql,
)
from exploratory_data_analysis.output_contract import eda_output_layout


OUTPUT_LAYOUT = eda_output_layout("overview", "descriptive_statistics")
OUTPUT_DIR = OUTPUT_LAYOUT.figures
TABLES_DIR = OUTPUT_LAYOUT.tables
REPORTS_DIR = OUTPUT_LAYOUT.reports
OBSERVED_STUDY_START_YEAR = DEFAULT_MIN_ANALYSIS_YEAR
FEATURE_CONTRAST_LINEAR_THRESHOLD = 0.5
FEATURE_LABELS = {
    "water_level": "River level",
    "reported_outage_available_power_percent": (
        "Selected-event reported available capacity [%]"
    ),
    "hourly_temperature_2m": "Air temperature",
    "hourly_relative_humidity_2m": "Relative humidity",
    "daily_precipitation_sum": "Daily precipitation",
    "hourly_wind_speed_10m": "Wind speed",
    "distance_to_station_km": "Distance to station",
    "unplanned_outage_count_prev_7d": "Unplanned-outage count previous 7d",
}
MANAGED_FIGURE_NAMES = {
    "feature_contrast_vs_no_outage.png",
    "scope_distance_to_station_histogram.png",
    "study_period_event_frequency_and_median_duration.png",
}


def read_query(query: str, params: dict[str, object] | None = None) -> pd.DataFrame:
    """Execute one read-only SQL query against the configured database."""
    engine = get_target_engine()
    try:
        with engine.connect() as conn:
            return pd.read_sql_query(text(query), conn, params=params)
    finally:
        engine.dispose()


def remove_managed_figures() -> None:
    """Remove figures owned by this workflow before regenerating outputs."""
    for file_name in MANAGED_FIGURE_NAMES:
        (OUTPUT_DIR / file_name).unlink(missing_ok=True)


def load_project_scope() -> pd.DataFrame:
    """Load plant, station and metadata rows for the analyzable project scope."""
    return read_query(
        """
        SELECT scope.resource_eic,
               scope.resource_name,
               scope.psr_type,
               scope.state,
               scope.nominal_power_mw,
               scope.nominal_power_mw_source,
               scope.nominal_power_mw_missing,
               scope.nearest_station_number,
               scope.nearest_station_water_longname,
               scope.distance_to_station_km
        FROM geo.evaluable_power_plant_gauge_station_matches AS scope
        WHERE scope.resource_eic IS NOT NULL
        """
    )


def build_project_scope_tables(scope: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Build descriptive plant and station coverage tables."""
    if scope.empty:
        empty = pd.DataFrame()
        return {
            "scope_summary": empty,
            "psr_type_summary": empty,
            "state_summary": empty,
            "scope_rows": empty,
        }

    frame = scope.copy()
    frame["resource_eic"] = frame["resource_eic"].astype("string").str.strip()
    frame = frame[frame["resource_eic"] != ""].drop_duplicates(
        subset=["resource_eic"], keep="first"
    )
    frame["nominal_power_mw"] = pd.to_numeric(
        frame["nominal_power_mw"], errors="coerce"
    )
    frame["distance_to_station_km"] = pd.to_numeric(
        frame["distance_to_station_km"], errors="coerce"
    )

    scope_summary = pd.DataFrame(
        [
            {
                "resource_count": int(frame["resource_eic"].nunique()),
                "station_count": int(frame["nearest_station_number"].nunique()),
                "psr_type_count": int(frame["psr_type"].nunique(dropna=True)),
                "state_count": int(frame["state"].nunique(dropna=True)),
                "total_nominal_power_mw": float(
                    frame["nominal_power_mw"].sum(skipna=True)
                ),
                "median_distance_to_station_km": float(
                    frame["distance_to_station_km"].median(skipna=True)
                ),
                "max_distance_to_station_km": float(
                    frame["distance_to_station_km"].max(skipna=True)
                ),
            }
        ]
    )

    psr_type_summary = (
        frame.groupby("psr_type", dropna=False)
        .agg(
            resource_count=("resource_eic", "nunique"),
            station_count=("nearest_station_number", "nunique"),
            total_nominal_power_mw=("nominal_power_mw", "sum"),
            median_distance_to_station_km=("distance_to_station_km", "median"),
        )
        .reset_index()
        .sort_values(
            ["resource_count", "psr_type"], ascending=[False, True], kind="mergesort"
        )
    )
    state_summary = (
        frame.groupby("state", dropna=False)
        .agg(
            resource_count=("resource_eic", "nunique"),
            station_count=("nearest_station_number", "nunique"),
            total_nominal_power_mw=("nominal_power_mw", "sum"),
        )
        .reset_index()
        .sort_values(
            ["resource_count", "state"], ascending=[False, True], kind="mergesort"
        )
    )
    return {
        "scope_summary": scope_summary,
        "psr_type_summary": psr_type_summary,
        "state_summary": state_summary,
        "scope_rows": frame,
    }


def load_event_summary(max_analysis_year: int) -> pd.DataFrame:
    """Load event summaries whose first period starts in the study years."""
    return read_query(
        f"""
        WITH scoped_periods AS (
            SELECT m_rid,
                   business_type,
                   resource_eic,
                   period_start,
                   LEAST(
                       period_end,
                       make_timestamptz(CAST(:max_analysis_year AS integer) + 1, 1, 1, 0, 0, 0, '{LOCAL_TIMEZONE}')
                   ) AS scoped_period_end,
                   nominal_power_mw,
                   available_mw
            FROM entsoe.unavailability_latest
            WHERE business_type IN ('Planned maintenance', 'Unplanned outage')
              AND period_start < make_timestamptz(
                  CAST(:max_analysis_year AS integer) + 1, 1, 1, 0, 0, 0, '{LOCAL_TIMEZONE}'
              )
              AND period_end > period_start
        ),
        event_rows AS (
            SELECT m_rid,
                   business_type,
                   resource_eic,
                   MIN(period_start) AS start_timestamp,
                   MAX(scoped_period_end) AS end_timestamp,
                   SUM(EXTRACT(EPOCH FROM (scoped_period_end - period_start)) / 3600.0) AS duration_hours,
                   SUM(
                       CASE
                           WHEN nominal_power_mw > 0
                                AND available_mw >= 0
                                AND available_mw <= nominal_power_mw
                               THEN nominal_power_mw - available_mw
                           ELSE NULL
                       END
                       * EXTRACT(EPOCH FROM (scoped_period_end - period_start)) / 3600.0
                   ) AS unavailable_mwh
            FROM scoped_periods
            GROUP BY m_rid, business_type, resource_eic
            HAVING MIN(period_start) >= make_timestamptz(
                       CAST(:study_start_year AS integer), 1, 1, 0, 0, 0, '{LOCAL_TIMEZONE}'
                   )
               AND MIN(period_start) < make_timestamptz(
                       CAST(:max_analysis_year AS integer) + 1, 1, 1, 0, 0, 0, '{LOCAL_TIMEZONE}'
                   )
        )
        SELECT business_type AS outage_status,
               COUNT(*) AS event_count,
               COUNT(DISTINCT resource_eic) AS resource_count,
               SUM(duration_hours) AS total_duration_hours,
               SUM(unavailable_mwh) AS total_unavailable_mwh,
               AVG(duration_hours) AS mean_duration_hours,
               percentile_cont(0.50) WITHIN GROUP (ORDER BY duration_hours) AS median_duration_hours,
               percentile_cont(0.90) WITHIN GROUP (ORDER BY duration_hours) AS p90_duration_hours,
               MAX(duration_hours) AS max_duration_hours
        FROM event_rows
        GROUP BY business_type
        """,
        {
            "study_start_year": OBSERVED_STUDY_START_YEAR,
            "max_analysis_year": max_analysis_year,
        },
    )


def load_feature_contrast_stats(max_analysis_year: int) -> pd.DataFrame:
    """Load feature-level descriptive statistics by outage status."""
    status_sql = outage_status_value_sql("t.outage_business_type")
    feature_selects = "\nUNION ALL\n".join(
        [
            f"SELECT outage_status, '{feature_name}' AS feature_name, {feature_name}::double precision AS feature_value FROM base"
            for feature_name in FEATURE_LABELS
        ]
    )
    return read_query(
        f"""
        WITH base AS (
            SELECT {status_sql} AS outage_status,
                   f.pegel_wert AS water_level,
                   CASE
                       WHEN NOT t.outage_event_active THEN 100.0
                       ELSE t.outage_available_power_percent::double precision
                   END AS reported_outage_available_power_percent,
                   f.hourly_temperature_2m,
                   f.hourly_relative_humidity_2m,
                   f.forecast_daily_precipitation_sum AS daily_precipitation_sum,
                   f.hourly_wind_speed_10m,
                   f.distance_to_station_km,
                   f.unplanned_outage_count_prev_7d
            FROM analytics.timeseries_features f
            JOIN analytics.timeseries t
              ON t.resource_eic = f.resource_eic
             AND t."timestamp" = f."timestamp"
            WHERE f.is_observed_study_hour IS TRUE
              AND t.is_observed_study_hour IS TRUE
              AND EXTRACT(YEAR FROM f."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        ),
        stacked AS (
            {feature_selects}
        )
        SELECT outage_status,
               feature_name,
               COUNT(feature_value) AS non_null_count,
               AVG(feature_value) AS mean_value,
               STDDEV_SAMP(feature_value) AS std_value,
               percentile_cont(0.50) WITHIN GROUP (ORDER BY feature_value) AS median_value
        FROM stacked
        WHERE feature_value IS NOT NULL
        GROUP BY outage_status, feature_name
        """,
        {"max_analysis_year": max_analysis_year},
    )


def prepare_feature_contrast(feature_stats: pd.DataFrame) -> pd.DataFrame:
    """Calculate mean differences and standardized differences against no outage."""
    if feature_stats.empty:
        return feature_stats

    frame = feature_stats.copy()
    for column in ["non_null_count", "mean_value", "std_value", "median_value"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")

    baseline = frame[frame["outage_status"] == "No outage"][
        ["feature_name", "mean_value", "std_value", "median_value"]
    ].rename(
        columns={
            "mean_value": "baseline_mean_value",
            "std_value": "baseline_std_value",
            "median_value": "baseline_median_value",
        }
    )
    merged = frame.merge(baseline, on="feature_name", how="left")
    merged["mean_difference_to_no_outage"] = (
        merged["mean_value"] - merged["baseline_mean_value"]
    )
    merged["median_difference_to_no_outage"] = (
        merged["median_value"] - merged["baseline_median_value"]
    )
    merged["standardized_mean_difference"] = np.where(
        merged["baseline_std_value"] > 0,
        merged["mean_difference_to_no_outage"] / merged["baseline_std_value"],
        np.nan,
    )
    merged["feature_label"] = (
        merged["feature_name"].map(FEATURE_LABELS).fillna(merged["feature_name"])
    )
    return merged.sort_values(
        ["feature_name", "outage_status"], kind="mergesort"
    ).reset_index(drop=True)


def plot_scope_distance_distribution(scope_rows: pd.DataFrame) -> None:
    """Plot plant-to-station distances for the analyzable project scope."""
    if "distance_to_station_km" not in scope_rows.columns:
        return

    distances = pd.to_numeric(
        scope_rows["distance_to_station_km"], errors="coerce"
    ).dropna()
    if not distances.empty:
        fig, ax = plt.subplots(figsize=(9, 5.5))
        ax.hist(
            distances,
            bins=min(25, max(8, int(np.sqrt(len(distances))))),
            color="#72b7b2",
            edgecolor="white",
        )
        ax.set_xlabel("Distance to nearest PegelOnline station [km]")
        ax.set_ylabel("Resources")
        ax.set_title("Distance distribution for analyzable plant-station matches")
        ax.grid(True, axis="y", alpha=0.22)
        fig.tight_layout()
        fig.savefig(OUTPUT_DIR / "scope_distance_to_station_histogram.png", dpi=200)
        plt.close(fig)


def plot_event_summary(event_summary: pd.DataFrame) -> None:
    """Plot event counts and typical durations by outage status."""
    if event_summary.empty:
        return

    frame = event_summary.copy()
    for column in ["event_count", "median_duration_hours"]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame["outage_status"] = pd.Categorical(
        frame["outage_status"], categories=OUTAGE_TYPES, ordered=True
    )
    frame = frame.dropna(
        subset=["outage_status", "event_count", "median_duration_hours"]
    ).sort_values("outage_status")
    if frame.empty:
        return

    y_positions = np.arange(len(frame))
    colors = [STATUS_COLORS[str(status)] for status in frame["outage_status"]]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.4), sharey=True)
    panels = [
        ("event_count", "Event count", lambda value: f"{value:,.0f}"),
        (
            "median_duration_hours",
            "Median event duration [hours]",
            lambda value: f"{value:,.2f} h",
        ),
    ]
    for axis, (column, title, formatter) in zip(axes, panels):
        values = frame[column].to_numpy(dtype=float)
        axis.barh(y_positions, values, color=colors, alpha=0.9)
        axis.set_title(title)
        axis.grid(True, axis="x", alpha=0.22)
        max_value = float(values.max())
        axis.set_xlim(0.0, max_value * 1.22 if max_value > 0 else 1.0)
        for y_position, value in zip(y_positions, values):
            axis.text(
                value + max_value * 0.025,
                y_position,
                formatter(value),
                va="center",
                fontsize=9,
            )

    axes[0].set_yticks(y_positions)
    axes[0].set_yticklabels(frame["outage_status"].astype(str))
    axes[0].invert_yaxis()
    fig.suptitle("Outage-event frequency and typical duration by status")
    fig.tight_layout()
    fig.savefig(
        OUTPUT_DIR / "study_period_event_frequency_and_median_duration.png",
        dpi=200,
    )
    plt.close(fig)


def _feature_contrast_norm(values: np.ndarray) -> SymLogNorm:
    """Return a non-clipping diverging norm that preserves small contrasts."""
    finite_values = values[np.isfinite(values)]
    absolute_maximum = (
        float(np.nanmax(np.abs(finite_values))) if finite_values.size else 1.0
    )
    limit = max(FEATURE_CONTRAST_LINEAR_THRESHOLD, absolute_maximum)
    return SymLogNorm(
        linthresh=FEATURE_CONTRAST_LINEAR_THRESHOLD,
        linscale=1.0,
        vmin=-limit,
        vmax=limit,
        base=10,
    )


def plot_feature_contrast(feature_contrast: pd.DataFrame) -> None:
    """Plot standardized mean differences against the no-outage baseline."""
    if feature_contrast.empty:
        return

    subset = feature_contrast[
        feature_contrast["outage_status"].isin(OUTAGE_TYPES)
    ].copy()
    if subset.empty:
        return

    pivot = (
        subset.pivot_table(
            index="feature_label",
            columns="outage_status",
            values="standardized_mean_difference",
            aggfunc="mean",
        )
        .reindex(columns=OUTAGE_TYPES)
        .sort_index()
    )
    if pivot.empty:
        return

    values = pivot.to_numpy(dtype=float)
    color_norm = _feature_contrast_norm(values)
    fig, ax = plt.subplots(figsize=(8.5, max(4.5, 0.45 * len(pivot.index))))
    image = ax.imshow(values, aspect="auto", cmap="coolwarm", norm=color_norm)
    ax.set_xticks(np.arange(len(pivot.columns)))
    ax.set_xticklabels(pivot.columns.astype(str))
    ax.set_yticks(np.arange(len(pivot.index)))
    ax.set_yticklabels(pivot.index.astype(str))
    ax.set_title(
        "Feature contrast vs. no-outage baseline\n"
        "Symmetric-log colors retain the full observed range"
    )
    for row_index in range(values.shape[0]):
        for col_index in range(values.shape[1]):
            value = values[row_index, col_index]
            if np.isfinite(value):
                red, green, blue, _alpha = image.cmap(image.norm(value))
                luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
                ax.text(
                    col_index,
                    row_index,
                    f"{value:.2f}",
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="white" if luminance < 0.48 else "black",
                )
    colorbar = fig.colorbar(image, ax=ax)
    colorbar.set_label(
        "Standardized mean difference "
        f"(symmetric log; linear within ±{FEATURE_CONTRAST_LINEAR_THRESHOLD:g})"
    )
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "feature_contrast_vs_no_outage.png", dpi=200)
    plt.close(fig)


def _format_value(value: object, digits: int = 1) -> str:
    if pd.isna(value):
        return "n/a"
    if isinstance(value, (int, np.integer)):
        return f"{int(value):,}"
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def write_markdown_summary(
    *,
    max_analysis_year: int,
    scope_summary: pd.DataFrame,
    event_summary: pd.DataFrame,
) -> None:
    """Write a compact Markdown index for the generated EDA outputs."""
    lines = [
        "# Descriptive EDA Summary",
        "",
        "Descriptive analysis generated from documented project views. The results describe distributions and rates; they do not establish causal effects.",
        f"Panel-based results use only `is_observed_study_hour = true`, covering local calendar years {OBSERVED_STUDY_START_YEAR}--{max_analysis_year}; the 2015 history warm-up is excluded.",
        "",
    ]

    if not scope_summary.empty:
        row = scope_summary.iloc[0]
        lines.extend(
            [
                "## Project Scope",
                "",
                f"- Resources: {_format_value(row['resource_count'], 0)}",
                f"- PegelOnline stations: {_format_value(row['station_count'], 0)}",
                f"- Total nominal power: {_format_value(row['total_nominal_power_mw'])} MW",
                f"- Median plant-station distance: {_format_value(row['median_distance_to_station_km'])} km",
                "",
            ]
        )

    if not event_summary.empty:
        lines.extend(
            [
                "## Outage Events",
                "",
                f"This event-level table describes the broader latest-revision ENTSO-E source population whose event start (`MIN(period_start)`) falls in local calendar years {OBSERVED_STUDY_START_YEAR}--{max_analysis_year}, before restriction to the 70-resource hourly panel. It is not the denominator for the panel-based status or quantile rates.",
                "",
            ]
        )
        for row in event_summary.itertuples(index=False):
            lines.append(
                f"- {row.outage_status}: {_format_value(row.event_count, 0)} events, "
                f"{_format_value(row.resource_count, 0)} source resources, "
                f"{_format_value(row.total_duration_hours)} total hours, "
                f"median duration {_format_value(row.median_duration_hours)} h"
            )
        lines.append("")

    lines.extend(
        [
            "## Related Detailed Workflows",
            "",
            "- Water-level quantile rates and their supporting tables are owned by `associations/water_level_quantile_rates/`.",
            "- Water-level rank distributions by outage status are owned by `associations/water_level_rank_distribution/`.",
            "- Detailed outage-event distributions and duration tables are owned by `outages/event_distribution/`.",
            "- Per-resource outage-rate rankings are owned by `overview/multivariate_patterns/`.",
            "",
            "## Output Files",
            "",
            "- PNG figures are stored in `figures/`.",
            "- CSV summaries are stored in `tables/`.",
            "- Use the CSV files for thesis tables; the PNG files are intended as exploratory figures.",
            "",
        ]
    )
    (REPORTS_DIR / "descriptive_statistics_summary.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def run_descriptive_statistics(
    *,
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
) -> dict[str, pd.DataFrame]:
    """Run the statistical EDA and persist CSV, PNG and Markdown outputs."""
    if max_analysis_year < OBSERVED_STUDY_START_YEAR:
        raise ValueError(
            f"max_analysis_year must be at least {OBSERVED_STUDY_START_YEAR}."
        )
    scope = load_project_scope()
    scope_tables = build_project_scope_tables(scope)
    event_summary = load_event_summary(max_analysis_year)
    feature_contrast = prepare_feature_contrast(
        load_feature_contrast_stats(max_analysis_year)
    )

    OUTPUT_LAYOUT.cleanup_from_manifest()
    OUTPUT_LAYOUT.prepare()
    remove_managed_figures()

    scope_tables["scope_summary"].to_csv(
        TABLES_DIR / "scope_summary.csv", index=False
    )
    scope_tables["psr_type_summary"].to_csv(
        TABLES_DIR / "scope_by_psr_type.csv", index=False
    )
    scope_tables["state_summary"].to_csv(
        TABLES_DIR / "scope_by_state.csv", index=False
    )
    scope_tables["scope_rows"].to_csv(
        TABLES_DIR / "scope_resources.csv", index=False
    )
    feature_contrast.to_csv(
        TABLES_DIR / "feature_contrast_by_status.csv", index=False
    )

    plot_scope_distance_distribution(scope_tables["scope_rows"])
    plot_event_summary(event_summary)
    plot_feature_contrast(feature_contrast)
    write_markdown_summary(
        max_analysis_year=max_analysis_year,
        scope_summary=scope_tables["scope_summary"],
        event_summary=event_summary,
    )

    OUTPUT_LAYOUT.finalize(
        generator="exploratory_data_analysis.overview.descriptive_statistics",
        metadata={
            "max_analysis_year": max_analysis_year,
            "study_start_year": OBSERVED_STUDY_START_YEAR,
            "delegated_workflows": [
                "associations/water_level_quantile_rates",
                "associations/water_level_rank_distribution",
                "outages/event_distribution",
                "overview/multivariate_patterns",
            ],
        },
    )
    print(f"Descriptive statistics finished. Results: {OUTPUT_LAYOUT.root}")
    return {
        "scope_summary": scope_tables["scope_summary"],
        "psr_type_summary": scope_tables["psr_type_summary"],
        "state_summary": scope_tables["state_summary"],
        "event_summary": event_summary,
        "feature_contrast": feature_contrast,
    }


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Run descriptive statistical EDA.")
    parser.add_argument(
        "--max-analysis-year", type=int, default=DEFAULT_MAX_ANALYSIS_YEAR
    )
    return parser.parse_args()


def main() -> None:
    """Run the module command-line workflow."""
    args = parse_args()
    run_descriptive_statistics(max_analysis_year=args.max_analysis_year)


if __name__ == "__main__":
    main()
