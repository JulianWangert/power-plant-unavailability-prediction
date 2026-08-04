"""Analyze planned and unplanned outage-event distributions."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from sqlalchemy import text

matplotlib.use("Agg")
import matplotlib.pyplot as plt


from exploratory_data_analysis.common import (
    DEFAULT_MAX_ANALYSIS_YEAR,
    LOCAL_TIMEZONE,
    OUTAGE_TYPES,
    get_target_engine,
)
from exploratory_data_analysis.output_contract import eda_output_layout


TARGET_VIEW = "entsoe.unavailability_timeseries_cleaned"
OUTPUT_LAYOUT = eda_output_layout("outages", "event_distribution")
OUTPUT_DIR = OUTPUT_LAYOUT.figures
TABLES_DIR = OUTPUT_LAYOUT.tables
INTERMEDIATES_DIR = OUTPUT_LAYOUT.intermediates
INTERVAL_HOURS = 0.25
MIN_EXPECTED_EVENT_STARTS = 5.0
TYPE_COLORS = {
    "Planned maintenance": "#f4b400",
    "Unplanned outage": "#db4437",
}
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
WEEKDAY_LABELS = {
    0: "Mon",
    1: "Tue",
    2: "Wed",
    3: "Thu",
    4: "Fri",
    5: "Sat",
    6: "Sun",
}


def load_outage_events(
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
) -> pd.DataFrame:
    """Load event-level outage summaries directly from the database."""
    query = text(
        f"""
        WITH normalized AS (
            SELECT m_rid,
                   business_type,
                   resource_eic,
                   resource_name,
                   period_start,
                   LEAST(
                       period_end,
                       make_timestamptz(
                           CAST(:max_analysis_year AS integer) + 1,
                           1, 1, 0, 0, 0, '{LOCAL_TIMEZONE}'
                       )
                   ) AS scoped_period_end,
                   nominal_power_mw::double precision AS nominal_power_mw,
                   available_mw::double precision AS available_mw,
                   CASE
                       WHEN nominal_power_mw > 0
                            AND available_mw >= 0
                            AND available_mw <= nominal_power_mw
                           THEN nominal_power_mw - available_mw
                       ELSE NULL
                   END AS unavailable_mw,
                   CASE
                       WHEN nominal_power_mw > 0
                            AND available_mw >= 0
                            AND available_mw <= nominal_power_mw
                           THEN (nominal_power_mw - available_mw)
                                / nominal_power_mw * 100.0
                       ELSE NULL
                   END AS unavailable_mw_percent
            FROM entsoe.unavailability_latest
            WHERE business_type IN ('Planned maintenance', 'Unplanned outage')
              AND period_start < make_timestamptz(
                  CAST(:max_analysis_year AS integer) + 1, 1, 1, 0, 0, 0, '{LOCAL_TIMEZONE}'
              )
              AND period_end > period_start
              AND m_rid IS NOT NULL
              AND resource_eic IS NOT NULL
        ),
        weighted AS (
            SELECT normalized.*,
                   EXTRACT(EPOCH FROM (scoped_period_end - period_start)) / 3600.0 AS period_hours
            FROM normalized
        )
        SELECT m_rid,
               business_type,
               resource_eic,
               MIN(resource_name) AS resource_name,
               MIN(period_start) AS start_timestamp,
               MAX(scoped_period_end - INTERVAL '15 minutes') AS end_timestamp,
               SUM(period_hours) / {INTERVAL_HOURS} AS interval_count,
               SUM(nominal_power_mw * period_hours) / NULLIF(SUM(period_hours) FILTER (WHERE nominal_power_mw IS NOT NULL), 0)
                   AS nominal_power_mw,
               SUM(available_mw * period_hours) / NULLIF(SUM(period_hours) FILTER (WHERE available_mw IS NOT NULL), 0)
                   AS mean_available_mw,
               MIN(available_mw) AS min_available_mw,
               SUM(unavailable_mw * period_hours) / NULLIF(SUM(period_hours) FILTER (WHERE unavailable_mw IS NOT NULL), 0)
                   AS mean_unavailable_mw,
               MAX(unavailable_mw) AS max_unavailable_mw,
               SUM(unavailable_mw_percent * period_hours)
                   / NULLIF(SUM(period_hours) FILTER (WHERE unavailable_mw_percent IS NOT NULL), 0)
                   AS mean_unavailable_mw_percent,
               MAX(unavailable_mw_percent) AS max_unavailable_mw_percent,
               SUM(unavailable_mw * period_hours) AS unavailable_mwh
        FROM weighted
        GROUP BY m_rid, business_type, resource_eic
        """
    )
    engine = get_target_engine()
    try:
        with engine.connect() as conn:
            raw_events = pd.read_sql_query(
                query,
                conn,
                params={"max_analysis_year": max_analysis_year},
            )
    finally:
        engine.dispose()
    return prepare_loaded_event_frame(raw_events)


def load_capacity_quality_summary(
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
) -> pd.DataFrame:
    """Load interval-level capacity coverage metrics without exporting all intervals."""
    query = text(
        f"""
        WITH normalized AS (
            SELECT business_type,
                   nominal_power_mw::double precision AS nominal_power_mw,
                   available_mw::double precision AS available_mw,
                   CASE
                       WHEN nominal_power_mw > 0
                            AND available_mw >= 0
                            AND available_mw <= nominal_power_mw
                           THEN nominal_power_mw - available_mw
                       ELSE NULL
                   END AS unavailable_mw
            FROM {TARGET_VIEW}
            WHERE business_type IN ('Planned maintenance', 'Unplanned outage')
              AND EXTRACT(YEAR FROM "timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}') <= :max_analysis_year
        )
        SELECT business_type,
               COUNT(*) AS interval_count,
               COUNT(nominal_power_mw) AS intervals_with_nominal_power,
               COUNT(available_mw) AS intervals_with_available_power,
               COUNT(unavailable_mw) AS intervals_with_unavailable_power,
               AVG(nominal_power_mw) AS mean_nominal_power_mw,
               AVG(unavailable_mw) AS mean_unavailable_mw
        FROM normalized
        GROUP BY business_type
        """
    )
    engine = get_target_engine()
    try:
        with engine.connect() as conn:
            return pd.read_sql_query(
                query,
                conn,
                params={"max_analysis_year": max_analysis_year},
            )
    finally:
        engine.dispose()


def _normalize_timestamp(series: pd.Series) -> pd.Series:
    timestamps = pd.to_datetime(series, errors="coerce", utc=True)
    return timestamps.dt.tz_convert(LOCAL_TIMEZONE).dt.tz_localize(None)


def _empty_interval_frame() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "m_rid",
            "timestamp",
            "created_at",
            "doc_type",
            "business_type",
            "resource_name",
            "resource_eic",
            "nominal_power_mw",
            "available_mw",
            "unavailable_mw",
            "unavailable_mw_percent",
        ]
    )


def _empty_event_frame() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "m_rid",
            "business_type",
            "resource_eic",
            "resource_name",
            "start_timestamp",
            "end_timestamp",
            "end_timestamp_exclusive",
            "interval_count",
            "duration_hours",
            "nominal_power_mw",
            "mean_available_mw",
            "min_available_mw",
            "mean_unavailable_mw",
            "max_unavailable_mw",
            "mean_unavailable_mw_percent",
            "max_unavailable_mw_percent",
            "unavailable_mwh",
        ]
    )


def prepare_loaded_event_frame(raw_events: pd.DataFrame) -> pd.DataFrame:
    """Normalize event-level rows loaded directly from SQL."""
    if raw_events.empty:
        return _empty_event_frame()

    required_columns = {
        "m_rid",
        "business_type",
        "resource_eic",
        "start_timestamp",
        "end_timestamp",
        "interval_count",
    }
    missing_columns = required_columns.difference(raw_events.columns)
    if missing_columns:
        raise KeyError(f"Missing required event columns: {sorted(missing_columns)}")

    frame = raw_events.copy()
    frame["start_timestamp"] = _normalize_timestamp(frame["start_timestamp"])
    frame["end_timestamp"] = _normalize_timestamp(frame["end_timestamp"])
    frame["end_timestamp_exclusive"] = frame["end_timestamp"] + pd.Timedelta(minutes=15)
    frame["business_type"] = frame["business_type"].astype("string").str.strip()
    frame["resource_eic"] = frame["resource_eic"].astype("string").str.strip()
    frame["m_rid"] = frame["m_rid"].astype("string").str.strip()
    frame["resource_name"] = (
        frame["resource_name"].astype("string").str.strip()
        if "resource_name" in frame.columns
        else pd.NA
    )

    numeric_columns = [
        "interval_count",
        "nominal_power_mw",
        "mean_available_mw",
        "min_available_mw",
        "mean_unavailable_mw",
        "max_unavailable_mw",
        "mean_unavailable_mw_percent",
        "max_unavailable_mw_percent",
        "unavailable_mwh",
    ]
    for column in numeric_columns:
        if column not in frame.columns:
            frame[column] = np.nan
        frame[column] = pd.to_numeric(frame[column], errors="coerce")

    frame = frame.dropna(
        subset=["start_timestamp", "end_timestamp", "m_rid", "resource_eic"]
    )
    frame = frame[frame["business_type"].isin(OUTAGE_TYPES)]
    frame = frame[frame["resource_eic"] != ""]
    frame["duration_hours"] = frame["interval_count"] * INTERVAL_HOURS
    frame["start_year"] = frame["start_timestamp"].dt.year
    frame["start_month"] = frame["start_timestamp"].dt.month
    frame["start_day"] = frame["start_timestamp"].dt.day
    frame["start_weekday"] = frame["start_timestamp"].dt.dayofweek
    frame["start_hour"] = frame["start_timestamp"].dt.hour
    return frame.sort_values(
        ["business_type", "resource_eic", "start_timestamp"], kind="mergesort"
    ).reset_index(drop=True)


def _slug(value: str) -> str:
    return value.lower().replace(" ", "_").replace("/", "_")


def _aggregate_temporal_events(
    event_frame: pd.DataFrame,
    *,
    outage_type: str,
    column: str,
    order: list[int],
    labels: dict[int, str] | None = None,
) -> pd.DataFrame:
    type_frame = event_frame[event_frame["business_type"] == outage_type].copy()
    if type_frame.empty:
        base = pd.DataFrame({column: order})
        base["event_count"] = 0
        base["total_duration_hours"] = 0.0
        base["total_unavailable_mwh"] = 0.0
        base["median_duration_hours"] = 0.0
    else:
        aggregated = (
            type_frame.groupby(column, as_index=False)
            .agg(
                event_count=("m_rid", "nunique"),
                total_duration_hours=("duration_hours", "sum"),
                total_unavailable_mwh=("unavailable_mwh", "sum"),
                median_duration_hours=("duration_hours", "median"),
            )
            .copy()
        )
        base = pd.DataFrame({column: order}).merge(aggregated, on=column, how="left")
        for metric in [
            "event_count",
            "total_duration_hours",
            "total_unavailable_mwh",
            "median_duration_hours",
        ]:
            base[metric] = base[metric].fillna(0)

    if labels is not None:
        base["label"] = base[column].map(labels).fillna(base[column].astype("string"))
    else:
        base["label"] = base[column].astype("string")
    return base.reset_index(drop=True)


def _plot_bar_metric(
    df: pd.DataFrame,
    *,
    metric: str,
    title: str,
    xlabel: str,
    ylabel: str,
    output_path: Path,
    color: str,
    rotation: int = 0,
) -> None:
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.bar(df["label"], df[metric], color=color)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True, axis="y", alpha=0.22)
    if rotation:
        ax.tick_params(axis="x", rotation=rotation)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def _plot_duration_ecdf(
    event_frame: pd.DataFrame, outage_type: str, output_path: Path
) -> None:
    durations = pd.to_numeric(
        event_frame.loc[event_frame["business_type"] == outage_type, "duration_hours"],
        errors="coerce",
    ).dropna()
    durations = durations[durations > 0]
    fig, ax = plt.subplots(figsize=(11, 6))
    if durations.empty:
        ax.text(
            0.5,
            0.5,
            "No data available",
            ha="center",
            va="center",
            transform=ax.transAxes,
        )
    else:
        sorted_durations = np.sort(durations.to_numpy(dtype=float))
        cumulative_percent = (
            np.arange(1, len(sorted_durations) + 1, dtype=float)
            / len(sorted_durations)
            * 100.0
        )
        ax.step(
            sorted_durations,
            cumulative_percent,
            where="post",
            color=TYPE_COLORS[outage_type],
            linewidth=2.0,
            label="Empirical CDF",
        )
        median = float(durations.median())
        p90 = float(np.percentile(durations, 90))
        ax.axvline(
            median,
            color="black",
            linestyle="-",
            linewidth=1.2,
            label=f"Median {median:.1f} h",
        )
        ax.axvline(
            p90, color="black", linestyle="--", linewidth=1.0, label=f"P90 {p90:.1f} h"
        )
        minimum = float(sorted_durations[0])
        maximum = float(sorted_durations[-1])
        lower_limit = max(np.finfo(float).tiny, minimum * 0.8)
        upper_limit = max(maximum * 1.2, lower_limit * 1.2)
        ax.set_xscale("log")
        ax.set_xlim(lower_limit, upper_limit)
        ax.set_ylim(0.0, 101.0)
        ax.text(
            0.01,
            0.96,
            f"n = {len(durations):,}\nMaximum = {maximum:.1f} h",
            ha="left",
            va="top",
            transform=ax.transAxes,
            fontsize=9,
            bbox={"facecolor": "white", "alpha": 0.84, "edgecolor": "none"},
        )
        ax.legend(frameon=False)
    ax.set_title(f"Event duration ECDF - {outage_type}")
    ax.set_xlabel("Event duration [hours, logarithmic scale]")
    ax.set_ylabel("Events completed by duration [%]")
    ax.grid(True, which="both", alpha=0.22)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def _build_month_hour_start_interaction(
    event_frame: pd.DataFrame,
    outage_type: str,
) -> pd.DataFrame:
    """Build event-start residuals after removing month and hour marginals."""
    output_columns = [
        "start_month",
        "start_hour",
        "observed_event_starts",
        "expected_event_starts",
        "pearson_residual",
        "has_sufficient_expected_count",
    ]
    required_columns = {"business_type", "m_rid", "start_month", "start_hour"}
    if event_frame.empty or not required_columns.issubset(event_frame.columns):
        return pd.DataFrame(columns=output_columns)

    type_frame = event_frame.loc[
        event_frame["business_type"] == outage_type,
        ["m_rid", "start_month", "start_hour"],
    ].copy()
    type_frame["start_month"] = pd.to_numeric(
        type_frame["start_month"], errors="coerce"
    )
    type_frame["start_hour"] = pd.to_numeric(
        type_frame["start_hour"], errors="coerce"
    )
    type_frame = type_frame.dropna(subset=["m_rid", "start_month", "start_hour"])
    type_frame = type_frame[
        type_frame["start_month"].between(1, 12)
        & type_frame["start_hour"].between(0, 23)
    ].drop_duplicates(subset="m_rid", keep="first")
    if type_frame.empty:
        return pd.DataFrame(columns=output_columns)

    type_frame["start_month"] = type_frame["start_month"].astype(int)
    type_frame["start_hour"] = type_frame["start_hour"].astype(int)
    observed = pd.crosstab(
        type_frame["start_month"], type_frame["start_hour"], dropna=False
    ).reindex(index=range(1, 13), columns=range(24), fill_value=0)
    observed_values = observed.to_numpy(dtype=float)
    total = float(observed_values.sum())
    if total <= 0:
        return pd.DataFrame(columns=output_columns)

    expected_values = np.outer(
        observed_values.sum(axis=1), observed_values.sum(axis=0)
    ) / total
    residual_values = np.full_like(expected_values, np.nan, dtype=float)
    supported = expected_values >= MIN_EXPECTED_EVENT_STARTS
    residual_values[supported] = (
        observed_values[supported] - expected_values[supported]
    ) / np.sqrt(expected_values[supported])

    month_values, hour_values = np.meshgrid(
        np.arange(1, 13), np.arange(24), indexing="ij"
    )
    return pd.DataFrame(
        {
            "start_month": month_values.ravel(),
            "start_hour": hour_values.ravel(),
            "observed_event_starts": observed_values.ravel().astype(int),
            "expected_event_starts": expected_values.ravel(),
            "pearson_residual": residual_values.ravel(),
            "has_sufficient_expected_count": supported.ravel(),
        }
    )


def _plot_month_hour_start_interaction(
    interaction_frame: pd.DataFrame,
    outage_type: str,
    output_path: Path,
) -> None:
    """Plot the event-start interaction beyond month and hour marginals."""
    if interaction_frame.empty:
        return

    pivot = interaction_frame.pivot(
        index="start_month", columns="start_hour", values="pearson_residual"
    ).reindex(index=range(1, 13), columns=range(24))
    values = pivot.to_numpy(dtype=float)
    finite_values = values[np.isfinite(values)]
    color_limit = (
        max(1.0, float(np.percentile(np.abs(finite_values), 98)))
        if finite_values.size
        else 1.0
    )
    maximum_absolute_residual = (
        float(np.max(np.abs(finite_values))) if finite_values.size else 0.0
    )
    color_map = plt.get_cmap("RdBu_r").copy()
    color_map.set_bad("#d9d9d9")

    fig, ax = plt.subplots(figsize=(13, 6))
    image = ax.imshow(
        np.ma.masked_invalid(values),
        aspect="auto",
        cmap=color_map,
        vmin=-color_limit,
        vmax=color_limit,
    )
    ax.set_yticks(np.arange(12))
    ax.set_yticklabels([MONTH_LABELS[month] for month in range(1, 13)])
    hour_ticks = np.arange(0, 24, 2)
    ax.set_xticks(hour_ticks)
    ax.set_xticklabels([f"{hour:02d}:00" for hour in hour_ticks])
    ax.set_xlabel("Event start hour")
    ax.set_ylabel("Start month")
    ax.set_title(
        f"Event-start month × hour interaction - {outage_type}\n"
        "Month and hour marginals removed"
    )
    colorbar = fig.colorbar(image, ax=ax)
    colorbar.set_label("Pearson residual: (observed − expected) / √expected")
    scale_note = ""
    if maximum_absolute_residual > color_limit:
        scale_note = (
            f"\nSymmetric colors saturate beyond ±{color_limit:.1f} "
            "(98th percentile of absolute residuals)."
        )
    fig.text(
        0.5,
        0.01,
        "Red: more starts than expected under independence; blue: fewer. "
        f"Grey: expected count < {MIN_EXPECTED_EVENT_STARTS:g}."
        f"{scale_note}",
        ha="center",
        fontsize=9,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(rect=(0.0, 0.08, 1.0, 1.0))
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def _percentile_90(values: pd.Series) -> float:
    numeric = pd.to_numeric(values, errors="coerce").dropna()
    return float(np.percentile(numeric, 90)) if not numeric.empty else float("nan")


def _summarize_event_durations(event_frame: pd.DataFrame) -> pd.DataFrame:
    if event_frame.empty:
        return pd.DataFrame(
            columns=[
                "business_type",
                "event_count",
                "resource_count",
                "total_duration_hours",
                "total_unavailable_mwh",
                "mean_duration_hours",
                "median_duration_hours",
                "p90_duration_hours",
                "max_duration_hours",
                "mean_unavailable_mw",
                "max_unavailable_mw",
            ]
        )

    summary = (
        event_frame.groupby("business_type", as_index=False)
        .agg(
            event_count=("m_rid", "nunique"),
            resource_count=("resource_eic", "nunique"),
            total_duration_hours=("duration_hours", "sum"),
            total_unavailable_mwh=("unavailable_mwh", "sum"),
            mean_duration_hours=("duration_hours", "mean"),
            median_duration_hours=("duration_hours", "median"),
            p90_duration_hours=("duration_hours", _percentile_90),
            max_duration_hours=("duration_hours", "max"),
            mean_unavailable_mw=("mean_unavailable_mw", "mean"),
            max_unavailable_mw=("max_unavailable_mw", "max"),
        )
        .sort_values("business_type", kind="mergesort")
        .reset_index(drop=True)
    )
    return summary


def _resource_summary(frame: pd.DataFrame, event_frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        if not event_frame.empty:
            summary = (
                event_frame.groupby(["business_type", "resource_eic"], as_index=False)
                .agg(
                    resource_name=("resource_name", "first"),
                    interval_count=("interval_count", "sum"),
                    event_count=("m_rid", "nunique"),
                    total_duration_hours=("duration_hours", "sum"),
                    total_unavailable_mwh=("unavailable_mwh", "sum"),
                    mean_duration_hours=("duration_hours", "mean"),
                    median_duration_hours=("duration_hours", "median"),
                )
                .sort_values(
                    ["business_type", "total_duration_hours", "resource_eic"],
                    ascending=[True, False, True],
                    kind="mergesort",
                )
            )
            return summary.reset_index(drop=True)

        return pd.DataFrame(
            columns=[
                "business_type",
                "resource_eic",
                "resource_name",
                "interval_count",
                "event_count",
                "total_duration_hours",
                "total_unavailable_mwh",
                "mean_duration_hours",
                "median_duration_hours",
            ]
        )

    interval_counts = (
        frame.groupby(["business_type", "resource_eic"], as_index=False)
        .agg(
            resource_name=("resource_name", "first"),
            interval_count=("timestamp", "size"),
        )
        .copy()
    )
    event_counts = event_frame.groupby(
        ["business_type", "resource_eic"], as_index=False
    ).agg(
        event_count=("m_rid", "nunique"),
        total_duration_hours=("duration_hours", "sum"),
        total_unavailable_mwh=("unavailable_mwh", "sum"),
        mean_duration_hours=("duration_hours", "mean"),
        median_duration_hours=("duration_hours", "median"),
    )
    summary = interval_counts.merge(
        event_counts, on=["business_type", "resource_eic"], how="left"
    )
    summary = summary.sort_values(
        ["business_type", "total_duration_hours", "resource_eic"],
        ascending=[True, False, True],
        kind="mergesort",
    )
    return summary.reset_index(drop=True)


def _plot_top_resources_stacked(
    resource_summary: pd.DataFrame,
    *,
    metric: str,
    ylabel: str,
    output_path: Path,
    title: str,
) -> None:
    if resource_summary.empty or metric not in resource_summary.columns:
        return

    combined_pivot = (
        resource_summary.pivot_table(
            index="resource_eic",
            columns="business_type",
            values=metric,
            fill_value=0.0,
            aggfunc="sum",
        )
        .reindex(columns=OUTAGE_TYPES, fill_value=0.0)
        .reset_index()
    )
    if combined_pivot.empty:
        return

    top_resources = (
        combined_pivot.assign(total=combined_pivot[OUTAGE_TYPES].sum(axis=1))
        .sort_values(
            ["total", "resource_eic"], ascending=[False, True], kind="mergesort"
        )
        .head(20)
        .copy()
    )
    if top_resources["total"].sum() <= 0:
        return

    fig, ax = plt.subplots(figsize=(14, 7))
    x_positions = np.arange(len(top_resources))
    bottom = np.zeros(len(top_resources), dtype=float)
    for outage_type in OUTAGE_TYPES:
        values = top_resources[outage_type].to_numpy(dtype=float)
        ax.bar(
            x_positions,
            values,
            bottom=bottom,
            label=outage_type,
            color=TYPE_COLORS[outage_type],
        )
        bottom = bottom + values

    ax.set_xticks(x_positions)
    ax.set_xticklabels(top_resources["resource_eic"], rotation=90)
    ax.set_title(title)
    ax.set_xlabel("resource_eic")
    ax.set_ylabel(ylabel)
    ax.grid(True, axis="y", alpha=0.22)
    ax.legend(frameon=False)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(output_path, dpi=200)
    plt.close(fig)


def _save_dimension_analysis(event_frame: pd.DataFrame, *, outage_type: str) -> None:
    type_frame = event_frame[event_frame["business_type"] == outage_type].copy()
    if type_frame.empty:
        print(f"No data for {outage_type}.")
        return

    type_slug = _slug(outage_type)
    type_dir = OUTPUT_DIR / "by_status" / type_slug
    type_tables_dir = TABLES_DIR / "by_status" / type_slug
    type_dir.mkdir(parents=True, exist_ok=True)
    type_tables_dir.mkdir(parents=True, exist_ok=True)
    color = TYPE_COLORS[outage_type]

    years = sorted(type_frame["start_year"].dropna().astype(int).unique().tolist())
    for column, order, labels, xlabel, rotation in [
        ("start_year", years, None, "Year", 0),
        ("start_month", list(range(1, 13)), MONTH_LABELS, "Month", 0),
        ("start_weekday", list(range(0, 7)), WEEKDAY_LABELS, "Weekday", 0),
        ("start_hour", list(range(24)), None, "Start hour", 0),
    ]:
        if not order:
            continue

        aggregated = _aggregate_temporal_events(
            event_frame,
            outage_type=outage_type,
            column=column,
            order=order,
            labels=labels,
        )
        if column == "start_year":
            aggregated["label"] = aggregated[column].astype(int).astype(str)
        if column == "start_hour":
            aggregated["label"] = (
                aggregated[column].astype(int).map(lambda value: f"{value:02d}:00")
            )

        suffix = column.replace("start_", "")
        aggregated.to_csv(
            type_tables_dir / f"{type_slug}_events_by_{suffix}.csv", index=False
        )
        _plot_bar_metric(
            aggregated,
            metric="event_count",
            title=f"Outage events by {suffix} - {outage_type}",
            xlabel=xlabel,
            ylabel="Outage events",
            output_path=type_dir / f"{type_slug}_event_count_by_{suffix}.png",
            color=color,
            rotation=rotation,
        )
        _plot_bar_metric(
            aggregated,
            metric="total_duration_hours",
            title=f"Outage duration by {suffix} - {outage_type}",
            xlabel=xlabel,
            ylabel="Total duration [hours]",
            output_path=type_dir / f"{type_slug}_duration_hours_by_{suffix}.png",
            color=color,
            rotation=rotation,
        )

    _plot_duration_ecdf(
        event_frame, outage_type, type_dir / f"{type_slug}_duration_ecdf.png"
    )
    month_hour_interaction = _build_month_hour_start_interaction(
        event_frame, outage_type
    )
    month_hour_interaction.to_csv(
        type_tables_dir / f"{type_slug}_event_start_month_hour_interaction.csv",
        index=False,
    )
    _plot_month_hour_start_interaction(
        month_hour_interaction,
        outage_type,
        type_dir / f"{type_slug}_event_start_month_hour_interaction.png",
    )


def _save_resource_analysis(frame: pd.DataFrame, event_frame: pd.DataFrame) -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    resource_summary = _resource_summary(frame, event_frame)
    resource_summary.to_csv(TABLES_DIR / "resource_eic_summary.csv", index=False)

    if resource_summary.empty:
        print("No resource_eic data available for grouping.")
        return

    _plot_top_resources_stacked(
        resource_summary,
        metric="total_duration_hours",
        ylabel="Total outage duration [hours]",
        output_path=OUTPUT_DIR / "resource_eic_top20_duration_hours_stacked.png",
        title="Top resource_eic by outage duration and type",
    )
    _plot_top_resources_stacked(
        resource_summary,
        metric="total_unavailable_mwh",
        ylabel="Unavailable capacity-time [MWh]",
        output_path=OUTPUT_DIR / "resource_eic_top20_unavailable_mwh_stacked.png",
        title="Top resource_eic by unavailable capacity-time and type",
    )


def analyze_outages(
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
) -> dict[str, pd.DataFrame]:
    """Run the outage distribution analysis and persist CSV/PNG outputs."""
    frame = _empty_interval_frame()
    event_frame = load_outage_events(max_analysis_year)

    if event_frame.empty:
        OUTPUT_LAYOUT.cleanup_from_manifest()
        OUTPUT_LAYOUT.prepare()
        OUTPUT_LAYOUT.finalize(
            generator="exploratory_data_analysis.outages.event_distribution",
            metadata={
                "max_analysis_year": max_analysis_year,
                "population_start": "all_available_history",
                "row_count": 0,
            },
        )
        print("No outage data found.")
        return {"frame": frame, "event_frame": event_frame}

    duration_summary = _summarize_event_durations(event_frame)
    capacity_quality_summary = load_capacity_quality_summary(max_analysis_year)

    OUTPUT_LAYOUT.cleanup_from_manifest()
    OUTPUT_LAYOUT.prepare()
    event_frame.to_csv(INTERMEDIATES_DIR / "outage_events.csv", index=False)
    duration_summary.to_csv(TABLES_DIR / "duration_summary.csv", index=False)
    capacity_quality_summary.to_csv(
        TABLES_DIR / "capacity_data_quality_summary.csv", index=False
    )

    for outage_type in OUTAGE_TYPES:
        _save_dimension_analysis(event_frame, outage_type=outage_type)

    _save_resource_analysis(frame, event_frame)

    OUTPUT_LAYOUT.finalize(
        generator="exploratory_data_analysis.outages.event_distribution",
        metadata={
            "max_analysis_year": max_analysis_year,
            "population_start": "all_available_history",
            "row_count": int(len(event_frame)),
        },
    )
    print(f"Analysis finished. Results saved under: {OUTPUT_LAYOUT.root}")
    return {
        "frame": frame,
        "event_frame": event_frame,
        "duration_summary": duration_summary,
        "capacity_quality_summary": capacity_quality_summary,
    }


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Analyze planned and unplanned outage distributions."
    )
    parser.add_argument(
        "--max-analysis-year", type=int, default=DEFAULT_MAX_ANALYSIS_YEAR
    )
    return parser.parse_args()


def main() -> None:
    """Run the module command-line workflow."""
    args = parse_args()
    if args.max_analysis_year < 1:
        raise ValueError("--max-analysis-year must be a positive integer")
    analyze_outages(max_analysis_year=args.max_analysis_year)


if __name__ == "__main__":
    main()
