"""Generate compact multivariate EDA patterns and diagnostics."""

from __future__ import annotations

import argparse

import matplotlib
import numpy as np
import pandas as pd
from sqlalchemy import text

matplotlib.use("Agg")
import matplotlib.pyplot as plt


from exploratory_data_analysis.common import (
    DEFAULT_MIN_ANALYSIS_YEAR,
    DEFAULT_MAX_ANALYSIS_YEAR,
    LOCAL_TIMEZONE,
    OUTAGE_TYPES,
    STATUS_COLORS,
    get_target_engine,
    model_hour_end_sql,
    outage_status_value_sql,
)
from exploratory_data_analysis.output_contract import eda_output_layout


OUTPUT_LAYOUT = eda_output_layout("overview", "multivariate_patterns")
OUTPUT_DIR = OUTPUT_LAYOUT.figures
TABLES_DIR = OUTPUT_LAYOUT.tables
REPORTS_DIR = OUTPUT_LAYOUT.reports
MONTH_LABELS = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Aug",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dec",
}
EVENT_STUDY_WINDOW_HOURS = 168
MIN_STRESS_CELL_COUNT = 250
MIN_START_STRESS_CELL_COUNT = 1000
MIN_STRESS_SAMPLE_SHARE_PERCENT = 0.01
HOURS_PER_TIMESERIES_INTERVAL = 1.0
DATASET_FUNNEL_STAGE = "funnel"
DATASET_FUNNEL_BRANCH = "branch"
MANAGED_FIGURE_NAMES = {
    "dataset_funnel_resources.png",
    "seasonality_month_hour_rates_by_status.png",
    "outage_rate_by_river_rank_decile.png",
    "event_study_river_rank_around_outage_start.png",
    "stress_heatmaps_unplanned_status_and_starts.png",
    "data_quality_interpolation_share_by_station_top10.png",
    "data_quality_interpolation_share_by_year.png",
    "top_resources_normalized_outage_rate.png",
}


def read_query(
    query: str,
    *,
    params: dict[str, object] | None = None,
) -> pd.DataFrame:
    """Execute one read-only query, surfacing database errors to the caller."""
    engine = get_target_engine()
    try:
        with engine.connect() as conn:
            return pd.read_sql_query(text(query), conn, params=params)
    finally:
        engine.dispose()


def ensure_output_dir() -> None:
    """Prepare the canonical workflow output directories."""
    OUTPUT_LAYOUT.cleanup_from_manifest()
    OUTPUT_LAYOUT.prepare()


def remove_managed_figures() -> None:
    """Remove only figures owned by this workflow before regenerating outputs."""
    for file_name in MANAGED_FIGURE_NAMES:
        (OUTPUT_DIR / file_name).unlink(missing_ok=True)


def short_resource_label(
    resource_name: object, resource_eic: object, max_name_length: int = 28
) -> str:
    """Return a short resource label."""
    name = "" if pd.isna(resource_name) else str(resource_name).strip()
    eic = "" if pd.isna(resource_eic) else str(resource_eic).strip()
    if not name or name == eic:
        return eic
    if len(name) > max_name_length:
        name = f"{name[: max_name_length - 1]}."
    return f"{name}\n{eic}"


def load_dataset_funnel() -> pd.DataFrame:
    """Load the resource funnel and final SMARD-cohort partition."""
    frame = read_query(
        """
        WITH candidate_resources AS MATERIALIZED (
            SELECT DISTINCT resource_eic
            FROM geo.evaluable_power_plant_gauge_station_matches
        ),
        baseline_resources AS MATERIALIZED (
            SELECT candidate.resource_eic
            FROM candidate_resources candidate
            WHERE EXISTS (
                SELECT 1
                FROM ml.known_futures baseline
                WHERE baseline.resource_eic = candidate.resource_eic
            )
        ),
        smard_resources AS MATERIALIZED (
            SELECT baseline.resource_eic
            FROM baseline_resources baseline
            WHERE EXISTS (
                SELECT 1
                FROM ml.known_futures_smard cohort
                WHERE cohort.resource_eic = baseline.resource_eic
            )
        ),
        baseline_only_resources AS MATERIALIZED (
            SELECT resource_eic
            FROM baseline_resources
            EXCEPT
            SELECT resource_eic
            FROM smard_resources
        )
        SELECT 1 AS step_order,
               'Initial ENTSO-E outage resource EICs' AS step,
               'funnel' AS stage_type,
               NULL::integer AS parent_step_order,
               NULL::text AS cohort,
               COUNT(DISTINCT resource_eic) AS resource_count
        FROM entsoe.outage_power_plants
        UNION ALL
        SELECT 2,
               'Resource EICs with a relevant fossil or waste PSR type',
               'funnel',
               1,
               NULL,
               COUNT(DISTINCT resource_eic)
        FROM entsoe.psr_type_outage_power_plants
        UNION ALL
        SELECT 3,
               'Resource EICs with at least one relevant unplanned outage',
               'funnel',
               2,
               NULL,
               COUNT(DISTINCT resource_eic)
        FROM entsoe.unplanned_outage_power_plants
        UNION ALL
        SELECT 4,
               'Resource EICs with consolidated coordinates',
               'funnel',
               3,
               NULL,
               COUNT(DISTINCT resource_eic)
        FROM geo.resource_locations
        WHERE location_is_resolved
        UNION ALL
        SELECT 5,
               'Resource EICs with a nearest gauge less than 30 km away',
               'funnel',
               4,
               NULL,
               COUNT(DISTINCT resource_eic)
        FROM geo.evaluable_power_plant_gauge_station_matches
        UNION ALL
        SELECT 6,
               'Resource EICs retained for the baseline model',
               'funnel',
               5,
               NULL,
               COUNT(*)
        FROM baseline_resources
        UNION ALL
        SELECT 7,
               'Resource EICs with complete SMARD coverage',
               'branch',
               6,
               'smard',
               COUNT(DISTINCT resource_eic)
        FROM smard_resources
        UNION ALL
        SELECT 8,
               'Baseline-only resource EICs outside the SMARD-complete cohort',
               'branch',
               6,
               'non_smard',
               COUNT(*)
        FROM baseline_only_resources
        ORDER BY step_order
        """,
    )
    return _prepare_dataset_funnel_frame(frame)


def _prepare_dataset_funnel_frame(frame: pd.DataFrame) -> pd.DataFrame:
    required_columns = {
        "step_order",
        "step",
        "stage_type",
        "parent_step_order",
        "cohort",
        "resource_count",
    }
    missing_columns = sorted(required_columns - set(frame.columns))
    if missing_columns:
        raise KeyError(f"Dataset funnel is missing columns: {missing_columns}.")
    if frame.empty:
        raise ValueError("Dataset funnel query returned no rows.")

    frame = frame.copy()
    frame["step_order"] = pd.to_numeric(frame["step_order"], errors="coerce")
    frame["resource_count"] = pd.to_numeric(frame["resource_count"], errors="coerce")
    frame["parent_step_order"] = pd.to_numeric(
        frame["parent_step_order"], errors="coerce"
    )
    if frame[["step_order", "resource_count"]].isna().any().any():
        raise ValueError("Dataset funnel contains missing or non-numeric counts.")
    if (frame["resource_count"] < 0).any():
        raise ValueError("Dataset funnel resource counts must be non-negative.")
    if frame["step_order"].duplicated().any():
        raise ValueError("Dataset funnel step_order values must be unique.")

    stage_types = set(frame["stage_type"].dropna().astype(str))
    expected_stage_types = {DATASET_FUNNEL_STAGE, DATASET_FUNNEL_BRANCH}
    if stage_types != expected_stage_types:
        raise ValueError(
            "Dataset funnel must contain funnel and branch rows; "
            f"found {sorted(stage_types)}."
        )

    frame = frame.sort_values("step_order", kind="stable").reset_index(drop=True)
    counts_by_step = frame.set_index("step_order")["resource_count"].to_dict()
    frame["previous_resource_count"] = frame["parent_step_order"].map(counts_by_step)
    first_count = frame.loc[
        frame["stage_type"].eq(DATASET_FUNNEL_STAGE), "resource_count"
    ].iloc[0]
    frame["retention_vs_previous_percent"] = (
        frame["resource_count"] / frame["previous_resource_count"] * 100.0
    )
    frame["retention_vs_first_percent"] = (
        frame["resource_count"] / first_count * 100.0 if first_count else np.nan
    )

    branch_frame = frame.loc[frame["stage_type"].eq(DATASET_FUNNEL_BRANCH)]
    if branch_frame["parent_step_order"].isna().any():
        raise ValueError("Every dataset-funnel branch requires a parent step.")
    for parent_step_order, branches in branch_frame.groupby("parent_step_order"):
        parent_count = counts_by_step.get(parent_step_order)
        if parent_count is None:
            raise ValueError(
                f"Dataset-funnel branch references unknown step {parent_step_order}."
            )
        if not np.isclose(branches["resource_count"].sum(), parent_count):
            raise ValueError(
                "SMARD and baseline-only branches must partition their parent "
                f"cohort exactly; parent={parent_count}, "
                f"branches={branches['resource_count'].sum()}."
            )

    frame["step_order"] = frame["step_order"].astype("int64")
    frame["resource_count"] = frame["resource_count"].astype("int64")
    frame["parent_step_order"] = frame["parent_step_order"].astype("Int64")
    return frame


def _format_resource_count_change(change: int | None) -> str:
    if change is None:
        return "—"
    if change < 0:
        return f"−{abs(change):,}"
    if change > 0:
        return f"+{change:,}"
    return "±0"


def plot_dataset_funnel(frame: pd.DataFrame) -> None:
    """Create and save the resource funnel with its final cohort split."""
    plot_frame = _prepare_dataset_funnel_frame(frame)
    funnel_frame = plot_frame.loc[
        plot_frame["stage_type"].eq(DATASET_FUNNEL_STAGE)
    ].copy()
    branch_frame = plot_frame.loc[
        plot_frame["stage_type"].eq(DATASET_FUNNEL_BRANCH)
    ].copy()
    fig_height = max(8.2, 0.82 * len(funnel_frame) + 3.1)
    fig, ax = plt.subplots(figsize=(13.2, fig_height))
    values = funnel_frame["resource_count"].to_numpy(dtype=float)
    max_value = float(np.nanmax(values))
    widths = values / max_value
    colors = plt.cm.Blues(np.linspace(0.72, 0.31, len(funnel_frame) + 1))

    for index, row in enumerate(funnel_frame.itertuples(index=False)):
        bottom_width = widths[index]
        top_width = widths[index - 1] if index else bottom_width
        y_top = index
        y_bottom = index + 1
        vertices = [
            (-top_width / 2, y_top),
            (top_width / 2, y_top),
            (bottom_width / 2, y_bottom),
            (-bottom_width / 2, y_bottom),
        ]
        ax.fill(
            [x for x, _ in vertices],
            [y for _, y in vertices],
            color=colors[index],
            edgecolor="white",
            linewidth=1.3,
        )

        value = int(row.resource_count)
        previous_count = row.previous_resource_count
        if pd.isna(previous_count):
            change_label = _format_resource_count_change(None)
            previous_retention_label = "—"
        else:
            change = value - int(previous_count)
            change_label = _format_resource_count_change(change)
            previous_retention_label = (
                f"{row.retention_vs_previous_percent:.1f}%"
            )
        initial_retention_label = f"{row.retention_vs_first_percent:.1f}%"
        value_label = (
            f"{value:,} ({change_label})\n"
            f"{previous_retention_label} | {initial_retention_label}"
        )
        y_center = (y_top + y_bottom) / 2
        ax.text(
            -0.62,
            y_center,
            str(row.step),
            ha="right",
            va="center",
            fontsize=11.0,
        )
        ax.text(
            0.62,
            y_center,
            value_label,
            ha="left",
            va="center",
            fontsize=10.5,
            fontweight="semibold",
            linespacing=1.25,
        )

    smard_frame = branch_frame.loc[branch_frame["cohort"].eq("smard")]
    if len(smard_frame) != 1:
        raise ValueError("Dataset funnel requires exactly one SMARD branch row.")
    smard_row = next(smard_frame.itertuples(index=False))
    smard_width = float(smard_row.resource_count) / max_value
    baseline_width = widths[-1]
    smard_top = len(funnel_frame)
    smard_bottom = smard_top + 1.0
    smard_center_y = (smard_top + smard_bottom) / 2
    ax.fill(
        [
            -baseline_width / 2,
            baseline_width / 2,
            smard_width / 2,
            -smard_width / 2,
        ],
        [smard_top, smard_top, smard_bottom, smard_bottom],
        color=colors[-1],
        edgecolor="white",
        linewidth=1.3,
    )
    ax.text(
        -0.62,
        smard_center_y,
        str(smard_row.step),
        ha="right",
        va="center",
        fontsize=11.0,
    )
    smard_value = int(smard_row.resource_count)
    smard_change = smard_value - int(smard_row.previous_resource_count)
    smard_change_label = _format_resource_count_change(smard_change)
    smard_detail = f"{smard_value:,} ({smard_change_label})"
    smard_shares = (
        f"{smard_row.retention_vs_previous_percent:.1f}% | "
        f"{smard_row.retention_vs_first_percent:.1f}%"
    )
    ax.text(
        0.62,
        smard_center_y,
        f"{smard_detail}\n{smard_shares}",
        ha="left",
        va="center",
        fontsize=10.5,
        fontweight="semibold",
        linespacing=1.25,
    )

    ax.text(
        0.62,
        -0.24,
        "Resource EICs (change)\nRetention: previous | initial",
        ha="left",
        va="center",
        fontsize=10.5,
        fontweight="semibold",
        linespacing=1.25,
    )

    ax.set_xlim(-1.18, 1.18)
    ax.set_ylim(smard_bottom + 0.18, -0.42)
    ax.axis("off")
    ax.set_title(
        "Sequential selection of resource EICs for the "
        "SMARD-complete modelling cohort",
        pad=15,
        fontsize=13.5,
    )
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "dataset_funnel_resources.png", dpi=200)
    plt.close(fig)


def load_month_hour_status_counts(max_analysis_year: int) -> pd.DataFrame:
    """Load month hour status counts."""
    status_sql = outage_status_value_sql("t.outage_business_type")
    return read_query(
        f"""
        SELECT EXTRACT(month FROM t."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}')::integer AS month,
               EXTRACT(hour FROM t."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}')::integer AS hour,
               {status_sql} AS outage_status,
               COUNT(*) AS interval_count
        FROM analytics.timeseries t
        WHERE t."timestamp" IS NOT NULL
          AND t.is_observed_study_hour IS TRUE
          AND EXTRACT(YEAR FROM t."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        GROUP BY month, hour, outage_status
        """,
        params={"max_analysis_year": max_analysis_year},
    )


def build_month_hour_rates(counts: pd.DataFrame) -> pd.DataFrame:
    """Build month hour rates."""
    if counts.empty:
        return pd.DataFrame()

    frame = counts.copy()
    frame["interval_count"] = pd.to_numeric(
        frame["interval_count"], errors="coerce"
    ).fillna(0)
    totals = (
        frame.groupby(["month", "hour"], as_index=False)["interval_count"]
        .sum()
        .rename(columns={"interval_count": "total_intervals"})
    )
    merged = frame.merge(totals, on=["month", "hour"], how="left")
    merged["rate_per_1000_intervals"] = (
        merged["interval_count"] / merged["total_intervals"].replace(0, np.nan) * 1000.0
    )
    return merged.reset_index(drop=True)


def plot_month_hour_heatmaps(rates: pd.DataFrame) -> None:
    """Create one status-faceted month-hour seasonality heatmap."""
    if rates.empty:
        return

    exposure = (
        rates.assign(_observed=1.0)
        .pivot_table(index="month", columns="hour", values="_observed", aggfunc="max")
        .reindex(index=list(range(1, 13)), columns=list(range(24)))
    )
    pivots: dict[str, pd.DataFrame] = {}
    for outage_type in OUTAGE_TYPES:
        subset = rates[rates["outage_status"] == outage_type].copy()
        pivot = subset.pivot_table(
            index="month",
            columns="hour",
            values="rate_per_1000_intervals",
            aggfunc="mean",
        ).reindex(index=list(range(1, 13)), columns=list(range(24)))
        pivots[outage_type] = pivot.where(exposure.isna(), pivot.fillna(0.0))

    finite_values = np.concatenate(
        [pivot.to_numpy(dtype=float).ravel() for pivot in pivots.values()]
    )
    finite_values = finite_values[np.isfinite(finite_values)]
    if not finite_values.size:
        return

    fig, axes = plt.subplots(
        1,
        len(OUTAGE_TYPES),
        figsize=(15.0, 5.8),
        sharex=True,
        sharey=True,
    )
    axes = np.atleast_1d(axes)
    color_map = plt.get_cmap("magma").copy()
    color_map.set_bad("#eeeeee")
    image = None
    for ax, outage_type in zip(axes, OUTAGE_TYPES):
        image = ax.imshow(
            pivots[outage_type].to_numpy(dtype=float),
            aspect="auto",
            cmap=color_map,
            vmin=0.0,
            vmax=float(finite_values.max()),
        )
        ax.set_yticks(np.arange(12))
        ax.set_yticklabels([MONTH_LABELS[month] for month in range(1, 13)])
        ax.set_xticks(np.arange(0, 24, 2))
        ax.set_xticklabels([str(hour) for hour in range(0, 24, 2)])
        ax.set_xlabel("Hour of day")
        ax.set_title(outage_type)
    axes[0].set_ylabel("Month")
    fig.suptitle(
        "Seasonality of active outage intervals by status\n"
        "Both facets use the same color scale",
        y=0.99,
    )
    fig.subplots_adjust(
        left=0.07,
        right=0.87,
        bottom=0.12,
        top=0.82,
        wspace=0.08,
    )
    if image is not None:
        colorbar_axis = fig.add_axes((0.90, 0.14, 0.018, 0.66))
        colorbar = fig.colorbar(image, cax=colorbar_axis)
        colorbar.set_label("Outage intervals per 1000 intervals")
    fig.savefig(OUTPUT_DIR / "seasonality_month_hour_rates_by_status.png", dpi=200)
    plt.close(fig)


def load_river_rank_decile_counts(max_analysis_year: int) -> pd.DataFrame:
    """Load river rank decile counts."""
    status_sql = outage_status_value_sql("t.outage_business_type")
    return read_query(
        f"""
        WITH base AS (
            SELECT {status_sql} AS outage_status,
                   LEAST(99.999, GREATEST(0.0, t.pegel_relativer_rang::double precision * 100.0)) AS rank_percent
            FROM analytics.timeseries_features t
            WHERE t.pegel_relativer_rang IS NOT NULL
              AND t.is_observed_study_hour IS TRUE
              AND EXTRACT(YEAR FROM t."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        )
        SELECT (floor(rank_percent / 10.0) * 10)::integer AS rank_bin_start,
               outage_status,
               COUNT(*) AS interval_count
        FROM base
        GROUP BY rank_bin_start, outage_status
        """,
        params={"max_analysis_year": max_analysis_year},
    )


def build_river_rank_decile_rates(counts: pd.DataFrame) -> pd.DataFrame:
    """Build river rank decile rates."""
    if counts.empty:
        return pd.DataFrame()

    frame = counts.copy()
    frame["interval_count"] = pd.to_numeric(
        frame["interval_count"], errors="coerce"
    ).fillna(0)
    totals = (
        frame.groupby("rank_bin_start", as_index=False)["interval_count"]
        .sum()
        .rename(columns={"interval_count": "total_intervals"})
    )
    merged = frame.merge(totals, on="rank_bin_start", how="left")
    merged["rate_per_1000_intervals"] = (
        merged["interval_count"] / merged["total_intervals"].replace(0, np.nan) * 1000.0
    )
    merged["rank_bin_label"] = merged["rank_bin_start"].map(
        lambda value: f"{int(value)}-{int(value) + 10}"
    )
    return merged.sort_values(
        ["rank_bin_start", "outage_status"], kind="mergesort"
    ).reset_index(drop=True)


def plot_river_rank_decile_rates(rates: pd.DataFrame) -> None:
    """Create and save river rank decile rates."""
    if rates.empty:
        return

    pivot = (
        rates[rates["outage_status"].isin(OUTAGE_TYPES)]
        .pivot_table(
            index="rank_bin_start",
            columns="outage_status",
            values="rate_per_1000_intervals",
            aggfunc="mean",
        )
        .reindex(index=list(range(0, 100, 10)), columns=OUTAGE_TYPES)
    )
    observed_bins = set(
        pd.to_numeric(rates["rank_bin_start"], errors="coerce").dropna().astype(int)
    )
    for rank_bin in pivot.index:
        if rank_bin in observed_bins:
            pivot.loc[rank_bin] = pivot.loc[rank_bin].fillna(0.0)
    if pivot.empty:
        return

    fig, ax = plt.subplots(figsize=(10, 5.6))
    x_positions = np.arange(len(pivot.index))
    for outage_type in OUTAGE_TYPES:
        ax.plot(
            x_positions,
            pivot[outage_type],
            color=STATUS_COLORS[outage_type],
            marker="o",
            linewidth=2.0,
            label=outage_type,
        )
    ax.set_xticks(x_positions)
    ax.set_xticklabels([f"{start}-{start + 10}" for start in pivot.index])
    ax.set_xlabel("Relative river-level rank bin [%]")
    ax.set_ylabel("Outage intervals per 1000 intervals")
    ax.set_title("Outage rate by relative river-level rank decile")
    ax.grid(True, alpha=0.22)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "outage_rate_by_river_rank_decile.png", dpi=200)
    plt.close(fig)


def load_event_study(max_analysis_year: int) -> pd.DataFrame:
    """Load event study."""
    event_start_hour = model_hour_end_sql("MIN(u.period_start)")
    return read_query(
        f"""
        WITH hourly_ranks AS MATERIALIZED (
            SELECT resource_eic,
                   "timestamp" AS hour_ts,
                   LEAST(100.0, GREATEST(0.0, pegel_relativer_rang::double precision * 100.0))
                       AS river_rank_percent
            FROM analytics.timeseries_features
            WHERE pegel_relativer_rang IS NOT NULL
              AND is_observed_study_hour IS TRUE
              AND EXTRACT(YEAR FROM "timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        ),
        scope_resources AS (
            SELECT DISTINCT resource_eic
            FROM hourly_ranks
        ),
        event_starts_grouped AS (
            SELECT u.m_rid,
                   u.business_type,
                   u.resource_eic,
                   {event_start_hour} AS event_start_hour
            FROM entsoe.unavailability_latest u
            JOIN scope_resources scope
              ON scope.resource_eic = u.resource_eic
            WHERE u.business_type IN ('Planned maintenance', 'Unplanned outage')
              AND u.m_rid IS NOT NULL
              AND u.resource_eic IS NOT NULL
              AND u.period_start < make_timestamptz(
                  CAST(:max_analysis_year AS integer) + 1, 1, 1, 0, 0, 0, '{LOCAL_TIMEZONE}'
              )
              AND u.period_end > u.period_start
            GROUP BY u.m_rid, u.business_type, u.resource_eic
            HAVING MIN(u.period_start) >= make_timestamptz(
                CAST(:min_analysis_year AS integer), 1, 1, 0, 0, 0, '{LOCAL_TIMEZONE}'
            )
        ),
        event_starts AS MATERIALIZED (
            SELECT ROW_NUMBER() OVER (
                       ORDER BY m_rid, resource_eic, business_type
                   ) AS event_id,
                   business_type,
                   resource_eic,
                   event_start_hour
            FROM event_starts_grouped
        ),
        candidate_events_by_status AS (
            SELECT business_type AS outage_status,
                   COUNT(*) AS candidate_event_count
            FROM event_starts
            GROUP BY business_type
        ),
        event_grid AS (
            SELECT e.event_id,
                   e.business_type AS outage_status,
                   e.resource_eic,
                   rel.relative_hour,
                   e.event_start_hour + rel.relative_hour * INTERVAL '1 hour' AS hour_ts
            FROM event_starts e
            CROSS JOIN generate_series(
                -{EVENT_STUDY_WINDOW_HOURS},
                {EVENT_STUDY_WINDOW_HOURS}
            ) AS rel(relative_hour)
        ),
        matched AS MATERIALIZED (
            SELECT g.event_id,
                   g.outage_status,
                   g.relative_hour,
                   h.river_rank_percent
            FROM event_grid g
            JOIN hourly_ranks h
              ON h.resource_eic = g.resource_eic
             AND h.hour_ts = g.hour_ts
        ),
        eligible_events AS (
            SELECT event_id
            FROM matched
            GROUP BY event_id
            -- Both upstream relations are unique at event/relative-hour level.
            HAVING COUNT(*) = {2 * EVENT_STUDY_WINDOW_HOURS + 1}
        ),
        aggregated AS (
            SELECT outage_status,
                   relative_hour,
                   COUNT(*) AS interval_count,
                   AVG(river_rank_percent) AS mean_river_rank_percent,
                   percentile_cont(ARRAY[0.25, 0.50, 0.75])
                       WITHIN GROUP (ORDER BY river_rank_percent) AS river_rank_percentiles
            FROM matched
            JOIN eligible_events USING (event_id)
            GROUP BY outage_status, relative_hour
        )
        SELECT aggregated.outage_status,
               aggregated.relative_hour,
               aggregated.interval_count,
               candidates.candidate_event_count,
               aggregated.interval_count AS eligible_event_count,
               candidates.candidate_event_count - aggregated.interval_count
                   AS excluded_event_count,
               aggregated.interval_count::double precision
                   / NULLIF(candidates.candidate_event_count, 0)
                   AS eligible_event_share,
               aggregated.mean_river_rank_percent,
               aggregated.river_rank_percentiles[1] AS p25_river_rank_percent,
               aggregated.river_rank_percentiles[2] AS median_river_rank_percent,
               aggregated.river_rank_percentiles[3] AS p75_river_rank_percent
        FROM aggregated
        JOIN candidate_events_by_status AS candidates USING (outage_status)
        ORDER BY aggregated.outage_status, aggregated.relative_hour
        """,
        params={
            "min_analysis_year": DEFAULT_MIN_ANALYSIS_YEAR,
            "max_analysis_year": max_analysis_year,
        },
    )


def plot_event_study(frame: pd.DataFrame) -> None:
    """Create and save event study."""
    if frame.empty:
        return

    fig, ax = plt.subplots(figsize=(11, 6))
    plotted_any = False
    for outage_type in OUTAGE_TYPES:
        subset = frame[frame["outage_status"] == outage_type].sort_values(
            "relative_hour"
        )
        if subset.empty:
            continue
        x_values = pd.to_numeric(subset["relative_hour"], errors="coerce").to_numpy(
            dtype=float
        )
        median = pd.to_numeric(
            subset["median_river_rank_percent"], errors="coerce"
        ).to_numpy(dtype=float)
        p25 = pd.to_numeric(subset["p25_river_rank_percent"], errors="coerce").to_numpy(
            dtype=float
        )
        p75 = pd.to_numeric(subset["p75_river_rank_percent"], errors="coerce").to_numpy(
            dtype=float
        )
        ax.plot(
            x_values,
            median,
            color=STATUS_COLORS[outage_type],
            linewidth=2.1,
            label=outage_type,
        )
        ax.fill_between(
            x_values, p25, p75, color=STATUS_COLORS[outage_type], alpha=0.15
        )
        plotted_any = True

    if not plotted_any:
        plt.close(fig)
        return

    ax.axvline(0, color="black", linestyle="--", linewidth=1.0, alpha=0.75)
    ax.axhline(50, color="black", linestyle=":", linewidth=0.9, alpha=0.5)
    ax.set_xlabel("Hours relative to outage start")
    ax.set_ylabel("Relative river-level rank [%]")
    ax.set_title("Event study: river-level rank around outage starts")
    ax.set_xlim(-EVENT_STUDY_WINDOW_HOURS, EVENT_STUDY_WINDOW_HOURS)
    ax.set_ylim(0, 100)
    ax.grid(True, alpha=0.22)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "event_study_river_rank_around_outage_start.png", dpi=200)
    plt.close(fig)


def load_stress_heatmap_rates(max_analysis_year: int) -> pd.DataFrame:
    """Load stress heatmap rates."""
    return read_query(
        f"""
        WITH ranked AS (
            SELECT t.resource_eic,
                   t."timestamp",
                   t.hourly_temperature_2m::double precision AS temperature_c,
                   CASE WHEN t.outage_business_type = 'Unplanned outage' THEN 1 ELSE 0 END AS has_unplanned_outage,
                   t.pegel_relativer_rang::double precision * 100.0 AS river_rank_percent
            FROM analytics.timeseries_features t
            WHERE t.pegel_relativer_rang IS NOT NULL
              AND t.hourly_temperature_2m IS NOT NULL
              AND t.is_observed_study_hour IS TRUE
              AND EXTRACT(YEAR FROM t."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        ),
        binned AS (
            SELECT (floor(LEAST(99.999, GREATEST(0.0, river_rank_percent)) / 10.0) * 10)::integer AS river_rank_bin_start,
                   (floor(LEAST(44.999, GREATEST(-20.0, temperature_c)) / 5.0) * 5)::integer AS temperature_bin_start,
                   COUNT(*) AS total_intervals,
                   SUM(has_unplanned_outage) AS unplanned_outage_count
            FROM ranked
            WHERE temperature_c BETWEEN -20.0 AND 45.0
            GROUP BY river_rank_bin_start, temperature_bin_start
        )
        SELECT river_rank_bin_start,
               temperature_bin_start,
               total_intervals,
               unplanned_outage_count,
               unplanned_outage_count::double precision / NULLIF(total_intervals, 0) * 1000.0
                   AS unplanned_outage_rate_per_1000
        FROM binned
        ORDER BY temperature_bin_start, river_rank_bin_start
        """,
        params={"max_analysis_year": max_analysis_year},
    )


def load_start_stress_heatmap_rates(max_analysis_year: int) -> pd.DataFrame:
    """Load hydro-temperature stress heatmap rates for new unplanned-outage starts."""
    return read_query(
        f"""
        WITH ranked AS (
            SELECT resource_eic,
                   "timestamp",
                   analytics_hourly_temperature_2m::double precision AS temperature_c,
                   CASE WHEN new_unplanned_outage_start_next_0_1h THEN 1 ELSE 0 END AS has_new_unplanned_outage_start,
                   pegel_relativer_rang::double precision * 100.0 AS river_rank_percent
            FROM analytics.timeseries_features
            WHERE pegel_relativer_rang IS NOT NULL
              AND analytics_hourly_temperature_2m IS NOT NULL
              AND is_observed_study_hour IS TRUE
              AND new_unplanned_outage_start_next_96_168h IS NOT NULL
              AND unplanned_outage_active_next_96_168h IS NOT NULL
              AND EXTRACT(YEAR FROM "timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        ),
        binned AS (
            SELECT (floor(LEAST(99.999, GREATEST(0.0, river_rank_percent)) / 10.0) * 10)::integer AS river_rank_bin_start,
                   (floor(LEAST(44.999, GREATEST(-20.0, temperature_c)) / 5.0) * 5)::integer AS temperature_bin_start,
                   COUNT(*) AS total_intervals,
                   SUM(has_new_unplanned_outage_start) AS new_unplanned_outage_start_count
            FROM ranked
            WHERE temperature_c BETWEEN -20.0 AND 45.0
            GROUP BY river_rank_bin_start, temperature_bin_start
        )
        SELECT river_rank_bin_start,
               temperature_bin_start,
               total_intervals,
               new_unplanned_outage_start_count,
               new_unplanned_outage_start_count::double precision / NULLIF(total_intervals, 0) * 1000.0
                   AS new_unplanned_outage_start_rate_per_1000
        FROM binned
        ORDER BY temperature_bin_start, river_rank_bin_start
        """,
        params={"max_analysis_year": max_analysis_year},
    )


def _prepare_stress_heatmap(
    frame: pd.DataFrame,
    *,
    value_column: str,
    min_cell_count: int,
    min_sample_share_percent: float,
) -> pd.DataFrame:
    """Mask low-support cells and return a consistent stress-heatmap grid."""
    required = {
        "river_rank_bin_start",
        "temperature_bin_start",
        "total_intervals",
        value_column,
    }
    if frame.empty or required.difference(frame.columns):
        return pd.DataFrame()
    working = frame.copy()
    working["total_intervals"] = pd.to_numeric(
        working["total_intervals"], errors="coerce"
    )
    working["display_rate"] = pd.to_numeric(working[value_column], errors="coerce")
    total_observed_intervals = working["total_intervals"].sum()
    working["sample_share_percent"] = np.where(
        total_observed_intervals > 0,
        working["total_intervals"] / total_observed_intervals * 100.0,
        np.nan,
    )
    low_support = (working["total_intervals"] < min_cell_count) | (
        working["sample_share_percent"] < min_sample_share_percent
    )
    working.loc[low_support, "display_rate"] = np.nan
    return (
        working.pivot_table(
            index="temperature_bin_start",
            columns="river_rank_bin_start",
            values="display_rate",
            aggfunc="mean",
        )
        .reindex(index=list(range(-20, 45, 5)), columns=list(range(0, 100, 10)))
        .sort_index(ascending=True)
    )


def _draw_stress_heatmap(
    fig: plt.Figure,
    ax: plt.Axes,
    pivot: pd.DataFrame,
    *,
    title: str,
    colorbar_label: str,
    min_cell_count: int,
    min_sample_share_percent: float,
) -> None:
    """Draw one stress outcome with an explicit outcome-specific scale."""
    color_map = plt.get_cmap("viridis").copy()
    color_map.set_bad(color="#f2f2f2")
    image = ax.imshow(
        pivot.to_numpy(dtype=float), aspect="auto", origin="lower", cmap=color_map
    )
    ax.set_xticks(np.arange(len(pivot.columns)))
    ax.set_xticklabels(
        [f"{int(start)}–{int(start) + 10}" for start in pivot.columns]
    )
    ax.set_yticks(np.arange(len(pivot.index)))
    ax.set_yticklabels([f"{int(start)}–{int(start) + 5}" for start in pivot.index])
    ax.set_xlabel("Relative river-level rank bin [%]")
    ax.set_ylabel("Temperature bin [C]")
    ax.set_title(
        f"{title}\n"
        f"Gray: support < {min_cell_count:,} or "
        f"< {min_sample_share_percent:g}%"
    )
    colorbar = fig.colorbar(image, ax=ax, pad=0.02, fraction=0.046)
    colorbar.set_label(colorbar_label)


def plot_stress_heatmaps(
    active_rates: pd.DataFrame,
    start_rates: pd.DataFrame,
) -> None:
    """Compare active-status and new-start stress patterns in one figure."""
    specifications = [
        {
            "frame": active_rates,
            "value_column": "unplanned_outage_rate_per_1000",
            "title": "Active unplanned-outage hours",
            "colorbar_label": "Active hours per 1000 observed plant-hours",
            "min_cell_count": MIN_STRESS_CELL_COUNT,
        },
        {
            "frame": start_rates,
            "value_column": "new_unplanned_outage_start_rate_per_1000",
            "title": "New unplanned-outage starts within next hour",
            "colorbar_label": "New starts per 1000 eligible plant-hours",
            "min_cell_count": MIN_START_STRESS_CELL_COUNT,
        },
    ]
    prepared: list[tuple[dict[str, object], pd.DataFrame]] = []
    for specification in specifications:
        pivot = _prepare_stress_heatmap(
            specification["frame"],
            value_column=str(specification["value_column"]),
            min_cell_count=int(specification["min_cell_count"]),
            min_sample_share_percent=MIN_STRESS_SAMPLE_SHARE_PERCENT,
        )
        if not pivot.empty and np.isfinite(pivot.to_numpy(dtype=float)).any():
            prepared.append((specification, pivot))
    if not prepared:
        return

    fig, axes = plt.subplots(
        1,
        len(prepared),
        figsize=(7.7 * len(prepared), 6.5),
        sharex=True,
        sharey=True,
    )
    axes = np.atleast_1d(axes)
    for ax, (specification, pivot) in zip(axes, prepared):
        _draw_stress_heatmap(
            fig,
            ax,
            pivot,
            title=str(specification["title"]),
            colorbar_label=str(specification["colorbar_label"]),
            min_cell_count=int(specification["min_cell_count"]),
            min_sample_share_percent=MIN_STRESS_SAMPLE_SHARE_PERCENT,
        )
    fig.suptitle(
        "Hydro-temperature stress patterns for unplanned outages\n"
        "Panels use separate scales because status hours and event starts are "
        "different outcomes",
        y=0.995,
    )
    fig.subplots_adjust(left=0.07, right=0.94, bottom=0.12, top=0.80, wspace=0.24)
    fig.savefig(OUTPUT_DIR / "stress_heatmaps_unplanned_status_and_starts.png", dpi=200)
    plt.close(fig)


def load_interpolation_quality_by_station(max_analysis_year: int) -> pd.DataFrame:
    """Load interpolation quality by station."""
    return read_query(
        f"""
        WITH assigned_stations AS (
            SELECT DISTINCT nearest_station_number::text AS pegel_nr,
                   nearest_station_longname,
                   nearest_station_water_longname
            FROM geo.evaluable_power_plant_gauge_station_matches
            WHERE nearest_station_number IS NOT NULL
        )
        SELECT a.pegel_nr,
               MAX(a.nearest_station_longname) AS station_name,
               MAX(a.nearest_station_water_longname) AS water_name,
               p.status,
               COUNT(*) AS interval_count
        FROM assigned_stations a
        JOIN pegel_online.water_level_history_interpolated_15_min p
          ON p.pegel_nr::text = a.pegel_nr
        WHERE EXTRACT(YEAR FROM p."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        GROUP BY a.pegel_nr, p.status
        """,
        params={"max_analysis_year": max_analysis_year},
    )


def load_interpolation_quality_by_year(max_analysis_year: int) -> pd.DataFrame:
    """Load interpolation quality by year."""
    return read_query(
        f"""
        WITH assigned_stations AS (
            SELECT DISTINCT nearest_station_number::text AS pegel_nr
            FROM geo.evaluable_power_plant_gauge_station_matches
            WHERE nearest_station_number IS NOT NULL
        )
        SELECT EXTRACT(year FROM p."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}')::integer AS year,
               p.status,
               COUNT(*) AS interval_count
        FROM assigned_stations a
        JOIN pegel_online.water_level_history_interpolated_15_min p
          ON p.pegel_nr::text = a.pegel_nr
        WHERE EXTRACT(YEAR FROM p."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        GROUP BY year, p.status
        ORDER BY year, p.status
        """,
        params={"max_analysis_year": max_analysis_year},
    )


def build_interpolation_station_summary(counts: pd.DataFrame) -> pd.DataFrame:
    """Build interpolation station summary."""
    if counts.empty:
        return pd.DataFrame()

    pivot = (
        counts.pivot_table(
            index=["pegel_nr", "station_name", "water_name"],
            columns="status",
            values="interval_count",
            aggfunc="sum",
            fill_value=0,
        )
        .reset_index()
        .rename_axis(columns=None)
    )
    for column in ["original", "interpoliert"]:
        if column not in pivot.columns:
            pivot[column] = 0
    pivot["total_intervals"] = pivot["original"] + pivot["interpoliert"]
    pivot["interpolated_share_percent"] = (
        pivot["interpoliert"] / pivot["total_intervals"].replace(0, np.nan) * 100.0
    )
    return pivot.sort_values(
        ["interpolated_share_percent", "total_intervals"],
        ascending=[False, False],
        kind="mergesort",
    )


def plot_interpolation_station_summary(summary: pd.DataFrame) -> None:
    """Create and save interpolation station summary."""
    if summary.empty:
        return

    top = (
        summary.dropna(subset=["interpolated_share_percent"])
        .head(10)
        .sort_values("interpolated_share_percent", ascending=True)
    )
    if top.empty:
        return
    labels = top.apply(
        lambda row: short_resource_label(
            row["station_name"], row["pegel_nr"], max_name_length=24
        ),
        axis=1,
    )
    values = top["interpolated_share_percent"].to_numpy(dtype=float)
    max_value = float(values.max())
    fig, ax = plt.subplots(figsize=(10, max(5.2, 0.48 * len(top))))
    ax.barh(labels, values, color="#72b7b2")
    ax.set_xlabel("Interpolated intervals [%]")
    ax.set_ylabel("PegelOnline station")
    ax.set_title("Ten stations with the highest interpolation share")
    ax.set_xlim(0, max(0.01, max_value * 1.25))
    ax.grid(True, axis="x", alpha=0.22)
    label_offset = max(max_value * 0.025, 0.0002)
    for y_position, value in enumerate(values):
        ax.text(
            value + label_offset,
            y_position,
            f"{value:.3f}%",
            va="center",
            fontsize=8.5,
        )
    fig.tight_layout()
    fig.savefig(
        OUTPUT_DIR / "data_quality_interpolation_share_by_station_top10.png", dpi=200
    )
    plt.close(fig)


def plot_interpolation_quality_by_year(counts: pd.DataFrame) -> None:
    """Create and save interpolation quality by year."""
    if counts.empty:
        return

    pivot = (
        counts.pivot_table(
            index="year",
            columns="status",
            values="interval_count",
            aggfunc="sum",
            fill_value=0,
        )
        .sort_index()
        .rename_axis(columns=None)
    )
    for column in ["original", "interpoliert"]:
        if column not in pivot.columns:
            pivot[column] = 0
    totals = pivot[["original", "interpoliert"]].sum(axis=1).replace(0, np.nan)
    interpolated_share = (pivot["interpoliert"] / totals * 100.0).fillna(0.0)

    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    values = interpolated_share.to_numpy(dtype=float)
    max_value = float(values.max()) if values.size else 0.0
    bars = ax.bar(
        interpolated_share.index.astype(str), values, color="#f58518", width=0.72
    )
    ax.set_ylim(0, max(0.01, max_value * 1.25))
    ax.set_ylabel("Interpolated station intervals [%]")
    ax.set_xlabel("Year")
    ax.set_title("PegelOnline intervals requiring interpolation by year")
    ax.grid(True, axis="y", alpha=0.22)
    label_offset = max(max_value * 0.025, 0.0002)
    for bar, value in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            value + label_offset,
            f"{value:.3f}%",
            ha="center",
            va="bottom",
            fontsize=8.5,
        )
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "data_quality_interpolation_share_by_year.png", dpi=200)
    plt.close(fig)


def load_resource_outage_rates(max_analysis_year: int) -> pd.DataFrame:
    """Load resource outage rates."""
    return read_query(
        f"""
        SELECT ts.resource_eic,
               MAX(geo.resource_name) AS resource_name,
               MAX(geo.psr_type) AS psr_type,
               COUNT(*) AS total_intervals,
               SUM(CASE WHEN ts.outage_business_type = 'Planned maintenance' THEN 1 ELSE 0 END) AS planned_intervals,
               SUM(CASE WHEN ts.outage_business_type = 'Unplanned outage' THEN 1 ELSE 0 END) AS unplanned_intervals
        FROM analytics.timeseries ts
        LEFT JOIN geo.evaluable_power_plant_gauge_station_matches geo
          ON geo.resource_eic = ts.resource_eic
        WHERE ts.resource_eic IS NOT NULL
          AND ts.is_observed_study_hour IS TRUE
          AND EXTRACT(YEAR FROM ts."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        GROUP BY ts.resource_eic
        """,
        params={"max_analysis_year": max_analysis_year},
    )


def build_resource_outage_rates(frame: pd.DataFrame) -> pd.DataFrame:
    """Build resource outage rates."""
    if frame.empty:
        return pd.DataFrame()

    result = frame.copy()
    for column in ["total_intervals", "planned_intervals", "unplanned_intervals"]:
        result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0)
    result["observed_hours"] = result["total_intervals"] * HOURS_PER_TIMESERIES_INTERVAL
    result["planned_hours"] = (
        result["planned_intervals"] * HOURS_PER_TIMESERIES_INTERVAL
    )
    result["unplanned_hours"] = (
        result["unplanned_intervals"] * HOURS_PER_TIMESERIES_INTERVAL
    )
    safe_hours = result["observed_hours"].replace(0, np.nan)
    result["planned_hours_per_1000_observed_hours"] = (
        result["planned_hours"] / safe_hours * 1000.0
    )
    result["unplanned_hours_per_1000_observed_hours"] = (
        result["unplanned_hours"] / safe_hours * 1000.0
    )
    result["any_outage_hours_per_1000_observed_hours"] = (
        (result["planned_hours"] + result["unplanned_hours"]) / safe_hours * 1000.0
    )
    return result.sort_values(
        [
            "any_outage_hours_per_1000_observed_hours",
            "unplanned_hours_per_1000_observed_hours",
            "resource_eic",
        ],
        ascending=[False, False, True],
        kind="mergesort",
    )


def plot_normalized_top_resources(rates: pd.DataFrame) -> None:
    """Create and save normalized top resources."""
    if rates.empty:
        return

    eligible = rates[rates["observed_hours"] >= 1000].copy()
    if eligible.empty:
        eligible = rates.copy()
    top = eligible.head(20).sort_values(
        "any_outage_hours_per_1000_observed_hours", ascending=True
    )
    if top.empty:
        return

    labels = top.apply(
        lambda row: short_resource_label(row["resource_name"], row["resource_eic"]),
        axis=1,
    )
    fig, ax = plt.subplots(figsize=(11, max(6, 0.36 * len(top))))
    planned = top["planned_hours_per_1000_observed_hours"].to_numpy(dtype=float)
    unplanned = top["unplanned_hours_per_1000_observed_hours"].to_numpy(dtype=float)
    y_positions = np.arange(len(top))
    ax.barh(
        y_positions,
        planned,
        color=STATUS_COLORS["Planned maintenance"],
        label="Planned maintenance",
    )
    ax.barh(
        y_positions,
        unplanned,
        left=planned,
        color=STATUS_COLORS["Unplanned outage"],
        label="Unplanned outage",
    )
    ax.set_yticks(y_positions)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Outage hours per 1000 observed hours")
    ax.set_title("Top resources by normalized outage rate")
    ax.grid(True, axis="x", alpha=0.22)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "top_resources_normalized_outage_rate.png", dpi=200)
    plt.close(fig)


def write_summary(generated_files: list[str]) -> None:
    """Write summary."""
    lines = [
        "# Multivariate EDA Patterns",
        "",
        "This directory contains additional exploratory analyses that complement the existing EDA scripts.",
        "The figures are descriptive and should be interpreted as associations, not causal evidence.",
        (
            "Study-population analyses use rows explicitly marked as observed study hours; "
            f"raw outage-event starts are restricted to {DEFAULT_MIN_ANALYSIS_YEAR} through "
            "the configured maximum analysis year."
        ),
        (
            "The raw event unit is one latest-revision "
            "(m_rid, business_type, resource_eic) group anchored at MIN(period_start), "
            "mapped to the end of its containing UTC hour."
        ),
        (
            "The event study retains only events with a river-rank observation at every "
            f"relative hour from -{EVENT_STUDY_WINDOW_HOURS} through "
            f"+{EVENT_STUDY_WINDOW_HOURS}; its CSV reports candidate, eligible and excluded "
            "event counts by outage type."
        ),
        "",
        "## Generated Figures",
        "",
    ]
    for file_name in sorted(generated_files):
        lines.append(f"- `figures/{file_name}`")
    lines.append("")
    lines.extend(
        [
            "## Supporting Tables",
            "",
            "The CSV tables behind the figures are stored in `tables/`.",
            "",
        ]
    )
    (REPORTS_DIR / "multivariate_patterns_summary.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def run_multivariate_patterns(
    *,
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
) -> dict[str, pd.DataFrame]:
    """Run the compact multivariate EDA workflow."""
    dataset_funnel = load_dataset_funnel()
    month_hour_counts = load_month_hour_status_counts(max_analysis_year)
    month_hour_rates = build_month_hour_rates(month_hour_counts)
    rank_counts = load_river_rank_decile_counts(max_analysis_year)
    rank_rates = build_river_rank_decile_rates(rank_counts)
    event_study = load_event_study(max_analysis_year)
    stress_rates = load_stress_heatmap_rates(max_analysis_year)
    start_stress_rates = load_start_stress_heatmap_rates(max_analysis_year)
    station_quality_counts = load_interpolation_quality_by_station(max_analysis_year)
    station_quality = build_interpolation_station_summary(station_quality_counts)
    yearly_quality = load_interpolation_quality_by_year(max_analysis_year)
    resource_rates_raw = load_resource_outage_rates(max_analysis_year)
    resource_rates = build_resource_outage_rates(resource_rates_raw)

    ensure_output_dir()
    remove_managed_figures()

    dataset_funnel.to_csv(TABLES_DIR / "dataset_funnel_resources.csv", index=False)
    month_hour_rates.to_csv(
        TABLES_DIR / "seasonality_month_hour_status_rates.csv", index=False
    )
    rank_rates.to_csv(
        TABLES_DIR / "outage_rate_by_river_rank_decile.csv", index=False
    )
    event_study.to_csv(
        TABLES_DIR / "event_study_river_rank_around_outage_start.csv", index=False
    )
    stress_rates.to_csv(
        TABLES_DIR / "stress_heatmap_unplanned_rate_river_rank_temperature.csv",
        index=False,
    )
    start_stress_rates.to_csv(
        TABLES_DIR
        / "stress_heatmap_new_unplanned_start_rate_river_rank_temperature.csv",
        index=False,
    )
    station_quality_counts.to_csv(
        TABLES_DIR / "data_quality_interpolation_counts_by_station_status.csv",
        index=False,
    )
    station_quality.to_csv(
        TABLES_DIR / "data_quality_interpolation_share_by_station.csv", index=False
    )
    yearly_quality.to_csv(
        TABLES_DIR / "data_quality_interpolation_counts_by_year_status.csv",
        index=False,
    )
    resource_rates.to_csv(
        TABLES_DIR / "top_resources_normalized_outage_rates.csv", index=False
    )

    plot_dataset_funnel(dataset_funnel)
    plot_month_hour_heatmaps(month_hour_rates)
    plot_river_rank_decile_rates(rank_rates)
    plot_event_study(event_study)
    plot_stress_heatmaps(stress_rates, start_stress_rates)
    plot_interpolation_station_summary(station_quality)
    plot_interpolation_quality_by_year(yearly_quality)
    plot_normalized_top_resources(resource_rates)

    outputs = {
        "dataset_funnel": dataset_funnel,
        "month_hour_rates": month_hour_rates,
        "river_rank_decile_rates": rank_rates,
        "event_study": event_study,
        "stress_rates": stress_rates,
        "start_stress_rates": start_stress_rates,
        "station_quality": station_quality,
        "yearly_quality": yearly_quality,
        "resource_rates": resource_rates,
    }

    generated_files = [
        file_name
        for file_name in MANAGED_FIGURE_NAMES
        if (OUTPUT_DIR / file_name).exists()
    ]
    write_summary(generated_files)
    OUTPUT_LAYOUT.finalize(
        generator="exploratory_data_analysis.overview.multivariate_patterns",
        metadata={
            "max_analysis_year": max_analysis_year,
            "study_start_year": DEFAULT_MIN_ANALYSIS_YEAR,
        },
    )
    print(f"Multivariate EDA outputs written to: {OUTPUT_LAYOUT.root}")
    return outputs


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Generate the compact multivariate EDA collection."
    )
    parser.add_argument(
        "--max-analysis-year", type=int, default=DEFAULT_MAX_ANALYSIS_YEAR
    )
    return parser.parse_args()


def main() -> None:
    """Run the module command-line workflow."""
    args = parse_args()
    if args.max_analysis_year < DEFAULT_MIN_ANALYSIS_YEAR:
        raise ValueError(
            "--max-analysis-year must be at least "
            f"{DEFAULT_MIN_ANALYSIS_YEAR}."
        )
    run_multivariate_patterns(max_analysis_year=args.max_analysis_year)


if __name__ == "__main__":
    main()
