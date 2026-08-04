"""Analyse missing NRV-balance values from source CSV to model views.

The workflow aligns quarter-hour source intervals to the model's hour-end
contract, distinguishes incomplete source hours from downstream differences,
and audits the counterfactual effect of the legacy DST timestamp parser.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import matplotlib
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from exploratory_data_analysis.common import LOCAL_TIMEZONE, get_target_engine
from exploratory_data_analysis.output_contract import EdaOutputLayout, eda_output_layout
from exploratory_data_analysis.paths import PROJECT_ROOT

SOURCE_DIRECTORY: Final = PROJECT_ROOT / "data" / "netztransparenz"
SOURCE_FILE_PATTERN: Final = "reBAP Punktewolke*.csv"
OUTPUT_LAYOUT: Final = eda_output_layout("data_quality", "nrv_missingness")
OUTPUT_DIR: Final = OUTPUT_LAYOUT.root
EXPECTED_SOURCE_COLUMNS: Final = {
    "Datum",
    "Zeitzone",
    "von",
    "bis",
    "reBAP (EUR/MWh)",
    "NRV-Saldo (in MW)",
}
TIMEZONE_OFFSETS: Final = {"CET": "+0100", "CEST": "+0200"}
IDENTIFIER_PATTERN: Final = re.compile(r"^[a-z_][a-z0-9_]*$")
QUARTERS_PER_HOUR: Final = 4
SOURCE_HOURLY_COUNT_COLUMNS: Final = (
    "source_quarter_count",
    "source_distinct_timestamp_count",
    "source_nrv_observation_count",
    "source_nrv_missing_quarter_count",
    "source_n_a_quarter_count",
    "legacy_parser_affected_quarter_count",
    "legacy_parser_quarter_count",
    "legacy_parser_distinct_timestamp_count",
    "legacy_parser_nrv_observation_count",
)


@dataclass(frozen=True)
class RelationProfile:
    """Database relation included in the NRV missingness audit."""

    name: str
    relation: str
    nrv_columns: tuple[str, ...]


ANALYTICS_NRV_COLUMNS: Final = (
    "nrv_saldo_mw",
    "nrv_saldo_mw_lag_1h",
    "nrv_saldo_mw_lag_24h",
    "nrv_saldo_mw_lag_7d",
    "nrv_saldo_mw_avg_24h",
    "nrv_saldo_mw_min_24h",
    "nrv_saldo_mw_max_24h",
    "nrv_saldo_mw_avg_7d",
    "nrv_saldo_mw_stddev_24h",
    "nrv_saldo_mw_stddev_7d",
    "nrv_saldo_mw_delta_1h",
    "nrv_saldo_mw_delta_24h",
    "nrv_saldo_mw_lead_1h",
    "nrv_saldo_mw_lead_24h",
    "nrv_saldo_mw_lead_7d",
    "nrv_saldo_mw_avg_prev_24h",
    "nrv_saldo_mw_stddev_prev_24h",
    "nrv_saldo_mw_avg_next_24h",
    "nrv_saldo_mw_stddev_next_24h",
)
KNOWN_AT_T_NRV_COLUMNS: Final = (
    "nrv_saldo_mw",
    "nrv_saldo_mw_lag_1h",
    "nrv_saldo_mw_lag_24h",
    "nrv_saldo_mw_lag_7d",
    "nrv_saldo_mw_avg_prev_24h",
    "nrv_saldo_mw_stddev_prev_24h",
)
KNOWN_FUTURES_NRV_COLUMNS: Final = (
    "nrv_saldo_mw",
    "nrv_saldo_mw_lag_1h",
    "nrv_saldo_mw_lag_24h",
    "nrv_saldo_mw_lag_7d",
    "nrv_saldo_mw_lead_1h",
    "nrv_saldo_mw_lead_24h",
    "nrv_saldo_mw_lead_7d",
    "nrv_saldo_mw_avg_prev_24h",
    "nrv_saldo_mw_stddev_prev_24h",
    "nrv_saldo_mw_avg_next_24h",
    "nrv_saldo_mw_stddev_next_24h",
)
RELATION_PROFILES: Final = (
    RelationProfile(
        "analytics_features",
        "analytics.timeseries_features",
        ANALYTICS_NRV_COLUMNS,
    ),
    RelationProfile("known_at_t", "ml.known_at_t", KNOWN_AT_T_NRV_COLUMNS),
    RelationProfile(
        "known_futures",
        "ml.known_futures",
        KNOWN_FUTURES_NRV_COLUMNS,
    ),
)
MODEL_PROFILE_NAME: Final = "known_at_t"


def find_latest_source_file(source_directory: Path = SOURCE_DIRECTORY) -> Path:
    """Return the most recently modified reBAP point-cloud source file."""

    files = sorted(
        source_directory.glob(SOURCE_FILE_PATTERN),
        key=lambda path: path.stat().st_mtime,
    )
    if not files:
        raise FileNotFoundError(
            f"No source file matching {SOURCE_FILE_PATTERN!r} in {source_directory}"
        )
    return files[-1]


def parse_decimal_series(series: pd.Series) -> pd.Series:
    """Parse source decimals while preserving invalid tokens as missing values."""

    values = series.astype("string").str.strip()
    values = values.str.replace("\u00a0", "", regex=False)
    comma_decimal = values.str.contains(",", na=False)
    values.loc[comma_decimal] = (
        values.loc[comma_decimal]
        .str.replace(".", "", regex=False)
        .str.replace(",", ".", regex=False)
    )
    return pd.to_numeric(values, errors="coerce")


def build_point_cloud_timestamps(
    frame: pd.DataFrame,
    *,
    repair_dst_markers: bool,
) -> pd.Series:
    """Parse source timestamps, optionally normalising ``02A``/``02B`` markers."""

    required = {"Datum", "Zeitzone", "von"}
    missing_columns = required.difference(frame.columns)
    if missing_columns:
        raise KeyError(f"Missing timestamp columns: {sorted(missing_columns)}")

    timezone_labels = frame["Zeitzone"].astype("string").str.strip().str.upper()
    unknown_timezones = sorted(
        set(timezone_labels.dropna()) - set(TIMEZONE_OFFSETS)
    )
    if unknown_timezones:
        raise ValueError(f"Unexpected timezone labels: {unknown_timezones}")

    wall_times = frame["von"].astype("string").str.strip().str.upper()
    if repair_dst_markers:
        dst_markers = wall_times.str.extract(
            r"^\d{2}([AB]):\d{2}$",
            expand=False,
        )
        invalid_dst_marker = (
            dst_markers.eq("A") & timezone_labels.ne("CEST")
        ) | (dst_markers.eq("B") & timezone_labels.ne("CET"))
        if bool(invalid_dst_marker.fillna(False).any()):
            examples = (
                frame.loc[
                    invalid_dst_marker.fillna(False),
                    ["Datum", "Zeitzone", "von"],
                ]
                .head(5)
                .to_dict(orient="records")
            )
            raise ValueError(
                "DST fallback markers contradict their CET/CEST labels: "
                f"{examples}"
            )
        wall_times = wall_times.str.replace(
            r"^(\d{2})[AB]:(\d{2})$",
            r"\1:\2",
            regex=True,
        )

    timestamp_text = (
        frame["Datum"].astype("string").str.strip()
        + " "
        + wall_times
        + " "
        + timezone_labels.map(TIMEZONE_OFFSETS).astype("string")
    )
    return pd.to_datetime(
        timestamp_text,
        format="%d.%m.%Y %H:%M %z",
        errors="coerce",
        utc=True,
    )


def load_source_quarters(source_file: Path) -> pd.DataFrame:
    """Load and normalise quarter-hour NRV rows from one point-cloud export."""

    raw = pd.read_csv(
        source_file,
        sep=";",
        encoding="utf-8-sig",
        dtype="string",
        usecols=lambda column: column in EXPECTED_SOURCE_COLUMNS,
    )
    missing_columns = EXPECTED_SOURCE_COLUMNS.difference(raw.columns)
    if missing_columns:
        raise ValueError(
            f"Missing source columns in {source_file.name}: "
            f"{', '.join(sorted(missing_columns))}"
        )

    timestamp_utc = build_point_cloud_timestamps(raw, repair_dst_markers=True)
    if timestamp_utc.isna().any():
        invalid_count = int(timestamp_utc.isna().sum())
        raise ValueError(
            f"{invalid_count:,} timestamps remain invalid after DST-marker repair."
        )

    nrv_raw = raw["NRV-Saldo (in MW)"].astype("string").str.strip()
    return pd.DataFrame(
        {
            "timestamp_utc": timestamp_utc,
            "legacy_parser_timestamp_utc": build_point_cloud_timestamps(
                raw, repair_dst_markers=False
            ),
            "date_raw": raw["Datum"].astype("string").str.strip(),
            "timezone_raw": raw["Zeitzone"].astype("string").str.strip(),
            "from_raw": raw["von"].astype("string").str.strip(),
            "to_raw": raw["bis"].astype("string").str.strip(),
            "rebap_preis": parse_decimal_series(raw["reBAP (EUR/MWh)"]),
            "nrv_saldo_mw": parse_decimal_series(raw["NRV-Saldo (in MW)"]),
            "nrv_raw": nrv_raw,
            "source_n_a": nrv_raw.str.upper().eq("N.A."),
        }
    ).sort_values("timestamp_utc", kind="mergesort", ignore_index=True)


def build_source_hourly(source_quarters: pd.DataFrame) -> pd.DataFrame:
    """Aggregate source and legacy-parser coverage at model hour-end stamps."""

    required = {
        "timestamp_utc",
        "legacy_parser_timestamp_utc",
        "nrv_saldo_mw",
        "source_n_a",
    }
    missing_columns = required.difference(source_quarters.columns)
    if missing_columns:
        raise KeyError(f"Missing source-quarter columns: {sorted(missing_columns)}")

    frame = source_quarters.copy()
    frame["timestamp_hour_utc"] = (
        frame["timestamp_utc"].dt.floor("h") + pd.Timedelta(hours=1)
    )
    frame["nrv_missing"] = frame["nrv_saldo_mw"].isna()
    frame["legacy_parser_affected"] = frame[
        "legacy_parser_timestamp_utc"
    ].isna()
    robust = (
        frame.groupby("timestamp_hour_utc", sort=True, as_index=False)
        .agg(
            source_quarter_count=("timestamp_utc", "size"),
            source_distinct_timestamp_count=("timestamp_utc", "nunique"),
            source_nrv_observation_count=("nrv_saldo_mw", "count"),
            source_nrv_missing_quarter_count=("nrv_missing", "sum"),
            source_n_a_quarter_count=("source_n_a", "sum"),
            legacy_parser_affected_quarter_count=(
                "legacy_parser_affected",
                "sum",
            ),
            source_nrv_mean_mw=("nrv_saldo_mw", "mean"),
        )
        .reset_index(drop=True)
    )

    legacy_rows = frame.loc[
        frame["legacy_parser_timestamp_utc"].notna()
    ].copy()
    legacy_rows["timestamp_hour_utc"] = (
        legacy_rows["legacy_parser_timestamp_utc"].dt.floor("h")
        + pd.Timedelta(hours=1)
    )
    legacy = (
        legacy_rows.groupby("timestamp_hour_utc", sort=True, as_index=False)
        .agg(
            legacy_parser_quarter_count=("legacy_parser_timestamp_utc", "size"),
            legacy_parser_distinct_timestamp_count=(
                "legacy_parser_timestamp_utc",
                "nunique",
            ),
            legacy_parser_nrv_observation_count=("nrv_saldo_mw", "count"),
            legacy_parser_nrv_mean_mw=("nrv_saldo_mw", "mean"),
        )
        .reset_index(drop=True)
    )

    hourly = robust.merge(legacy, on="timestamp_hour_utc", how="left")
    hourly[list(SOURCE_HOURLY_COUNT_COLUMNS)] = (
        hourly[list(SOURCE_HOURLY_COUNT_COLUMNS)].fillna(0).astype("int64")
    )
    return hourly


def summarize_intervals(
    frame: pd.DataFrame,
    *,
    timestamp_column: str,
    missing_mask: pd.Series,
    interval: pd.Timedelta,
    cause_column: str | None = None,
) -> pd.DataFrame:
    """Collapse adjacent missing timestamps into contiguous intervals."""

    selected_columns = [timestamp_column]
    if cause_column is not None:
        selected_columns.append(cause_column)
    selected = frame.loc[missing_mask, selected_columns].copy()
    if selected.empty:
        columns = [
            "missing_cause",
            "start_timestamp_utc",
            "end_timestamp_utc",
            "start_timestamp_local",
            "end_timestamp_local",
            "observation_count",
            "duration_hours",
        ]
        return pd.DataFrame(columns=columns)

    selected = selected.sort_values(timestamp_column, kind="mergesort")
    if cause_column is None:
        selected["missing_cause"] = "source_n_a"
    else:
        selected["missing_cause"] = selected[cause_column].astype("string")

    new_interval = selected[timestamp_column].diff().ne(interval)
    new_interval |= selected["missing_cause"].ne(
        selected["missing_cause"].shift()
    )
    selected["interval_id"] = new_interval.astype("int64").cumsum()
    intervals = (
        selected.groupby(["interval_id", "missing_cause"], as_index=False)
        .agg(
            start_timestamp_utc=(timestamp_column, "min"),
            end_timestamp_utc=(timestamp_column, "max"),
            observation_count=(timestamp_column, "size"),
        )
        .drop(columns="interval_id")
    )
    intervals["duration_hours"] = (
        intervals["observation_count"] * interval / pd.Timedelta(hours=1)
    ).astype("float64")
    intervals["start_timestamp_local"] = intervals["start_timestamp_utc"].map(
        _format_local_timestamp
    )
    intervals["end_timestamp_local"] = intervals["end_timestamp_utc"].map(
        _format_local_timestamp
    )
    return intervals[
        [
            "missing_cause",
            "start_timestamp_utc",
            "end_timestamp_utc",
            "start_timestamp_local",
            "end_timestamp_local",
            "observation_count",
            "duration_hours",
        ]
    ]


def annotate_source_intervals_with_model_hours(
    source_intervals: pd.DataFrame,
    source_hourly: pd.DataFrame,
    *,
    model_start_timestamp_utc: pd.Timestamp,
    model_end_timestamp_utc: pd.Timestamp,
) -> pd.DataFrame:
    """Project quarter-start intervals onto the model hour-end time axis."""

    required = {"start_timestamp_utc", "end_timestamp_utc"}
    missing_columns = required.difference(source_intervals.columns)
    if missing_columns:
        raise KeyError(
            f"Missing source-interval columns: {sorted(missing_columns)}"
        )
    source_present, source_complete, _ = _source_coverage_masks(source_hourly)
    source_incomplete_hours = source_hourly.loc[
        source_present & ~source_complete,
        "timestamp_hour_utc",
    ]
    frame = source_intervals.copy()
    frame["first_model_timestamp_utc"] = (
        frame["start_timestamp_utc"].dt.floor("h") + pd.Timedelta(hours=1)
    )
    frame["last_model_timestamp_utc"] = (
        frame["end_timestamp_utc"].dt.floor("h") + pd.Timedelta(hours=1)
    )
    frame["source_incomplete_hour_count"] = [
        int(
            source_incomplete_hours.between(
                row.first_model_timestamp_utc,
                row.last_model_timestamp_utc,
                inclusive="both",
            ).sum()
        )
        for row in frame.itertuples(index=False)
    ]
    frame["overlaps_model_profile"] = frame["last_model_timestamp_utc"].ge(
        model_start_timestamp_utc
    ) & frame["first_model_timestamp_utc"].le(model_end_timestamp_utc)
    return frame


def _source_coverage_masks(
    frame: pd.DataFrame,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Return source-present, source-complete, and legacy-complete masks."""

    missing_columns = set(SOURCE_HOURLY_COUNT_COLUMNS).difference(frame.columns)
    if missing_columns:
        raise KeyError(f"Missing source-hour columns: {sorted(missing_columns)}")

    source_present = frame["source_quarter_count"].gt(0)
    source_complete = (
        frame["source_quarter_count"].eq(QUARTERS_PER_HOUR)
        & frame["source_distinct_timestamp_count"].eq(QUARTERS_PER_HOUR)
        & frame["source_nrv_observation_count"].eq(QUARTERS_PER_HOUR)
    )
    legacy_complete = (
        frame["legacy_parser_quarter_count"].eq(QUARTERS_PER_HOUR)
        & frame["legacy_parser_distinct_timestamp_count"].eq(QUARTERS_PER_HOUR)
        & frame["legacy_parser_nrv_observation_count"].eq(QUARTERS_PER_HOUR)
    )
    return source_present, source_complete, legacy_complete


def _merge_source_hour_contract(
    frame: pd.DataFrame,
    source_hourly: pd.DataFrame,
) -> pd.DataFrame:
    """Merge model-hour rows with explicit source-completeness diagnostics."""

    audit = frame.merge(source_hourly, on="timestamp_hour_utc", how="left")
    audit[list(SOURCE_HOURLY_COUNT_COLUMNS)] = (
        audit[list(SOURCE_HOURLY_COUNT_COLUMNS)].fillna(0).astype("int64")
    )
    source_present, source_complete, legacy_complete = _source_coverage_masks(audit)
    audit["source_hour_present"] = source_present
    audit["source_hour_complete"] = source_complete
    audit["legacy_parser_hour_complete"] = legacy_complete
    audit["legacy_parser_affected_hour"] = audit[
        "legacy_parser_affected_quarter_count"
    ].gt(0)
    audit["legacy_parser_counterfactual_drop_hour"] = (
        source_complete & ~legacy_complete
    )
    return audit


def _classify_model_source_status(
    audit: pd.DataFrame,
    model_missing: pd.Series,
) -> np.ndarray:
    """Classify current model/source consistency without causal legacy claims."""

    source_present = audit["source_hour_present"]
    source_complete = audit["source_hour_complete"]
    return np.select(
        [
            model_missing & source_present & ~source_complete,
            model_missing & ~source_present,
            model_missing & source_complete,
            ~model_missing & source_complete,
            ~model_missing & source_present & ~source_complete,
            ~model_missing & ~source_present,
        ],
        [
            "source_incomplete",
            "source_hour_absent",
            "database_or_join_difference",
            "available",
            "unexpected_available_from_incomplete_source",
            "unexpected_available_without_source_hour",
        ],
        default="unclassified_contract_state",
    )


def classify_model_missing_hours(
    model_frame: pd.DataFrame,
    source_hourly: pd.DataFrame,
) -> pd.DataFrame:
    """Classify representative-resource NRV values against the source contract."""

    required_model = {"timestamp", "nrv_saldo_mw"}
    missing_model = required_model.difference(model_frame.columns)
    if missing_model:
        raise KeyError(f"Missing model columns: {sorted(missing_model)}")

    model = model_frame[["timestamp", "nrv_saldo_mw"]].copy()
    timestamps = pd.to_datetime(model.pop("timestamp"), errors="raise", utc=True)
    if not timestamps.eq(timestamps.dt.floor("h")).all():
        raise ValueError("Model timestamps must be aligned to exact UTC hours.")
    model["timestamp_hour_utc"] = timestamps
    model = model.rename(columns={"nrv_saldo_mw": "model_nrv_saldo_mw"})
    audit = _merge_source_hour_contract(model, source_hourly)
    audit["model_nrv_missing"] = audit["model_nrv_saldo_mw"].isna()
    audit["missing_cause"] = _classify_model_source_status(
        audit,
        audit["model_nrv_missing"],
    )
    audit["timestamp_local"] = audit["timestamp_hour_utc"].map(
        _format_local_timestamp
    )
    return audit.sort_values("timestamp_hour_utc", ignore_index=True)


def classify_model_missing_cells_by_timestamp(
    model_counts: pd.DataFrame,
    source_hourly: pd.DataFrame,
) -> pd.DataFrame:
    """Classify all model missing cells from timestamp-level aggregate counts."""

    required_columns = (
        "timestamp",
        "model_cell_count",
        "base_missing_cell_count",
    )
    missing_columns = set(required_columns).difference(model_counts.columns)
    if missing_columns:
        raise KeyError(f"Missing model-count columns: {sorted(missing_columns)}")

    frame = model_counts[list(required_columns)].copy()
    timestamps = pd.to_datetime(frame.pop("timestamp"), errors="raise", utc=True)
    if not timestamps.eq(timestamps.dt.floor("h")).all():
        raise ValueError("Model timestamps must be aligned to exact UTC hours.")
    frame["timestamp_hour_utc"] = timestamps
    for column in ("model_cell_count", "base_missing_cell_count"):
        frame[column] = pd.to_numeric(frame[column], errors="raise").astype("int64")
    if (frame["base_missing_cell_count"] > frame["model_cell_count"]).any():
        raise ValueError("Missing model-cell counts exceed total model-cell counts.")

    audit = _merge_source_hour_contract(frame, source_hourly)
    model_missing = audit["base_missing_cell_count"].gt(0)
    audit["missing_cause"] = _classify_model_source_status(audit, model_missing)
    audit["timestamp_local"] = audit["timestamp_hour_utc"].map(
        _format_local_timestamp
    )
    return audit.sort_values("timestamp_hour_utc", ignore_index=True)


def add_resource_interval_exposures(
    resource_missingness: pd.DataFrame,
    source_hourly: pd.DataFrame,
) -> pd.DataFrame:
    """Add non-causal source and legacy exposures within resource intervals."""

    required = {
        "resource_eic",
        "row_count",
        "base_missing_hour_count",
        "start_timestamp_utc",
        "end_timestamp_utc",
        "continuous_hourly_grid",
    }
    missing_columns = required.difference(resource_missingness.columns)
    if missing_columns:
        raise KeyError(
            f"Missing resource-missingness columns: {sorted(missing_columns)}"
        )

    source_present, source_complete, legacy_complete = _source_coverage_masks(
        source_hourly
    )
    source_incomplete_timestamps = source_hourly.loc[
        source_present & ~source_complete,
        "timestamp_hour_utc",
    ]
    legacy_counterfactual_timestamps = source_hourly.loc[
        source_complete & ~legacy_complete,
        "timestamp_hour_utc",
    ]

    frame = resource_missingness.copy()
    source_exposures: list[int | None] = []
    legacy_exposures: list[int | None] = []
    for row in frame.itertuples(index=False):
        if not row.continuous_hourly_grid:
            source_exposures.append(None)
            legacy_exposures.append(None)
            continue
        source_exposures.append(
            int(
                source_incomplete_timestamps.between(
                    row.start_timestamp_utc,
                    row.end_timestamp_utc,
                    inclusive="both",
                ).sum()
            )
        )
        legacy_exposures.append(
            int(
                legacy_counterfactual_timestamps.between(
                    row.start_timestamp_utc,
                    row.end_timestamp_utc,
                    inclusive="both",
                ).sum()
            )
        )

    frame["source_incomplete_exposure_hour_count"] = pd.array(
        source_exposures,
        dtype="Int64",
    )
    frame["legacy_parser_counterfactual_exposure_hour_count"] = pd.array(
        legacy_exposures,
        dtype="Int64",
    )
    return frame


def summarize_monthly_model_missingness(model_audit: pd.DataFrame) -> pd.DataFrame:
    """Summarise base NRV missingness by local calendar month."""

    frame = model_audit.copy()
    local_timestamp = frame["timestamp_hour_utc"].dt.tz_convert(LOCAL_TIMEZONE)
    frame["year"] = local_timestamp.dt.year
    frame["month"] = local_timestamp.dt.month
    frame["source_incomplete_hour"] = frame["missing_cause"].eq(
        "source_incomplete"
    )
    frame["source_hour_absent"] = frame["missing_cause"].eq(
        "source_hour_absent"
    )
    frame["database_or_join_difference"] = frame["missing_cause"].eq(
        "database_or_join_difference"
    )
    monthly = (
        frame.groupby(["year", "month"], sort=True, as_index=False)
        .agg(
            model_hour_count=("timestamp_hour_utc", "size"),
            base_missing_hour_count=("model_nrv_missing", "sum"),
            source_incomplete_hour_count=("source_incomplete_hour", "sum"),
            source_hour_absent_count=("source_hour_absent", "sum"),
            database_or_join_difference_count=(
                "database_or_join_difference",
                "sum",
            ),
        )
        .reset_index(drop=True)
    )
    monthly["base_missing_share_pct"] = (
        monthly["base_missing_hour_count"] / monthly["model_hour_count"] * 100.0
    )
    return monthly


def summarize_feature_missingness(
    profile: RelationProfile,
    resource_eic: str,
    frame: pd.DataFrame,
) -> pd.DataFrame:
    """Return missing counts for every NRV column in one relation profile."""

    missing_columns = [
        column for column in profile.nrv_columns if column not in frame.columns
    ]
    if missing_columns:
        raise KeyError(
            f"Required NRV columns missing from {profile.relation}: {missing_columns}"
        )

    row_count = len(frame)
    start_timestamp = pd.to_datetime(frame["timestamp"], utc=True).min()
    end_timestamp = pd.to_datetime(frame["timestamp"], utc=True).max()
    rows: list[dict[str, object]] = []
    for feature_name in profile.nrv_columns:
        missing_count = int(frame[feature_name].isna().sum())
        rows.append(
            {
                "profile": profile.name,
                "relation": profile.relation,
                "resource_eic": resource_eic,
                "start_timestamp_utc": start_timestamp,
                "end_timestamp_utc": end_timestamp,
                "feature_name": feature_name,
                "row_count": row_count,
                "missing_count": missing_count,
                "missing_share_pct": missing_count / row_count * 100.0,
            }
        )
    return pd.DataFrame(rows)


def load_database_profiles(
    profiles: tuple[RelationProfile, ...] = RELATION_PROFILES,
) -> tuple[
    dict[str, pd.DataFrame],
    dict[str, str],
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
]:
    """Load NRV profiles and aggregate coverage in a read-only transaction."""

    engine = get_target_engine()
    frames: dict[str, pd.DataFrame] = {}
    resources: dict[str, str] = {}
    metadata_rows: list[dict[str, object]] = []
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.exec_driver_sql("SET lock_timeout TO '5s'")
            print(
                f"Summarising resources in "
                f"{next(profile.relation for profile in profiles if profile.name == MODEL_PROFILE_NAME)} ...",
                flush=True,
            )
            model_profile = next(
                profile for profile in profiles if profile.name == MODEL_PROFILE_NAME
            )
            resource_missingness = _load_model_resource_missingness(
                connection,
                model_profile,
            )
            print(
                f"Summarising NRV missing cells by timestamp in "
                f"{model_profile.relation} ...",
                flush=True,
            )
            model_timestamp_missingness = _load_model_timestamp_missingness(
                connection,
                model_profile,
            )
            representative_resource = str(
                resource_missingness.sort_values(
                    ["row_count", "start_timestamp_utc", "resource_eic"],
                    ascending=[False, True, True],
                    kind="mergesort",
                ).iloc[0]["resource_eic"]
            )
            for profile in profiles:
                print(f"Loading NRV columns from {profile.relation} ...", flush=True)
                resource_eic, frame = _load_relation_profile(
                    connection,
                    profile,
                    resource_eic=representative_resource,
                )
                frames[profile.name] = frame
                resources[profile.name] = resource_eic
                metadata_rows.append(
                    {
                        "profile": profile.name,
                        "relation": profile.relation,
                        "resource_eic": resource_eic,
                        "representative_row_count": len(frame),
                        "start_timestamp_utc": pd.to_datetime(
                            frame["timestamp"], utc=True
                        ).min(),
                        "end_timestamp_utc": pd.to_datetime(
                            frame["timestamp"], utc=True
                        ).max(),
                        "nrv_feature_count": len(profile.nrv_columns),
                    }
                )
            coverage = _summarize_resource_coverage(resource_missingness)
    except (DBAPIError, pd.errors.DatabaseError) as exc:
        if _is_lock_timeout_error(exc):
            raise RuntimeError(
                "The NRV database relations are locked by another refresh. "
                "Run the analysis again after that refresh finishes."
            ) from exc
        raise
    finally:
        engine.dispose()

    metadata = pd.DataFrame(metadata_rows)
    for column, value in coverage.items():
        metadata.loc[metadata["profile"].eq(MODEL_PROFILE_NAME), column] = value
    return (
        frames,
        resources,
        metadata,
        resource_missingness,
        model_timestamp_missingness,
    )


def plot_monthly_missingness(monthly: pd.DataFrame, figures_dir: Path) -> None:
    """Write a year-month heatmap of base NRV missing shares."""

    pivot = monthly.pivot(
        index="year", columns="month", values="base_missing_share_pct"
    )
    years = list(range(int(monthly["year"].min()), int(monthly["year"].max()) + 1))
    pivot = pivot.reindex(index=years, columns=range(1, 13))
    values = pivot.to_numpy(dtype="float64")
    upper_bound = max(float(np.nanmax(values)), 1.0)

    fig, ax = plt.subplots(figsize=(12.0, 5.6))
    image = ax.imshow(
        values,
        aspect="auto",
        cmap="YlOrRd",
        vmin=0.0,
        vmax=upper_bound,
    )
    ax.set_xticks(range(12), labels=[
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ])
    ax.set_yticks(range(len(years)), labels=years)
    ax.set_xlabel("Local calendar month")
    ax.set_ylabel("Year")
    ax.set_title(
        "Missing NRV balance for the longest-coverage known-at-t resource"
    )

    for row_index in range(values.shape[0]):
        for column_index in range(values.shape[1]):
            value = values[row_index, column_index]
            if np.isfinite(value) and value > 0.0:
                color = "white" if value > upper_bound * 0.55 else "black"
                ax.text(
                    column_index,
                    row_index,
                    f"{value:.1f}",
                    ha="center",
                    va="center",
                    fontsize=7.5,
                    color=color,
                )

    colorbar = fig.colorbar(image, ax=ax, pad=0.02)
    colorbar.set_label("Missing hourly values (%)")
    fig.tight_layout()
    for suffix in ("png", "pdf"):
        fig.savefig(figures_dir / f"nrv_missing_share_by_month.{suffix}", dpi=220)
    plt.close(fig)


def summarize_all_resource_missing_causes(
    all_resource_audit: pd.DataFrame,
) -> pd.DataFrame:
    """Summarise exact all-resource missing-cell causes by timestamp."""

    required = {
        "model_cell_count",
        "base_missing_cell_count",
        "missing_cause",
    }
    missing_columns = required.difference(all_resource_audit.columns)
    if missing_columns:
        raise KeyError(
            f"Missing all-resource audit columns: {sorted(missing_columns)}"
        )
    missing = all_resource_audit.loc[
        all_resource_audit["base_missing_cell_count"].gt(0)
    ].copy()
    summary = (
        missing.groupby("missing_cause", as_index=False)
        .agg(missing_cell_count=("base_missing_cell_count", "sum"))
        .sort_values("missing_cause", kind="mergesort")
        .reset_index(drop=True)
    )
    total_model_cells = int(all_resource_audit["model_cell_count"].sum())
    total_missing_cells = int(all_resource_audit["base_missing_cell_count"].sum())
    if int(summary["missing_cell_count"].sum()) != total_missing_cells:
        raise ValueError("All-resource missing-cause counts do not reconcile.")
    if total_model_cells <= 0:
        raise ValueError("All-resource audit contains no model cells.")
    if total_missing_cells <= 0:
        raise ValueError("All-resource audit contains no missing model cells.")
    summary["share_of_model_cells_pct"] = (
        summary["missing_cell_count"] / total_model_cells * 100.0
    )
    summary["share_of_missing_cells_pct"] = (
        summary["missing_cell_count"] / total_missing_cells * 100.0
    )
    return summary


def _analysis_output_paths(layout: EdaOutputLayout) -> dict[str, Path]:
    """Return canonical destinations for the NRV analysis outputs."""

    return {
        "summary": layout.tables / "nrv_missingness_summary.csv",
        "source_intervals": layout.tables / "nrv_source_missing_intervals.csv",
        "dst_anomalies": layout.tables / "nrv_dst_parse_anomalies.csv",
        "feature_missingness": layout.tables / "nrv_feature_missingness.csv",
        "profile_metadata": layout.tables / "nrv_profile_metadata.csv",
        "resource_missingness": layout.tables / "nrv_resource_missingness.csv",
        "model_missing_hours": layout.intermediates / "nrv_model_missing_hours.csv",
        "model_missingness_by_timestamp": (
            layout.intermediates / "nrv_model_missingness_by_timestamp.csv"
        ),
        "model_intervals": layout.tables / "nrv_model_missing_intervals.csv",
        "cause_summary": layout.tables / "nrv_model_missing_causes.csv",
        "all_resource_cause_summary": (
            layout.tables / "nrv_model_missing_causes_all_resources.csv"
        ),
        "monthly": layout.tables / "nrv_missingness_by_month.csv",
        "markdown": layout.reports / "nrv_missingness_summary.md",
        "monthly_png": layout.figures / "nrv_missing_share_by_month.png",
        "monthly_pdf": layout.figures / "nrv_missing_share_by_month.pdf",
    }


def run_analysis(
    *,
    source_file: Path | None = None,
    output_dir: Path = OUTPUT_DIR,
) -> dict[str, Path]:
    """Run the complete source-to-model NRV missingness audit."""

    layout = (
        OUTPUT_LAYOUT
        if Path(output_dir) == OUTPUT_DIR
        else EdaOutputLayout.for_root(
            output_dir,
            domain="data_quality",
            workflow="nrv_missingness",
        )
    )
    resolved_source = source_file or find_latest_source_file()
    print(f"Loading source quarters from {resolved_source.name} ...", flush=True)
    source_quarters = load_source_quarters(resolved_source)
    source_hourly = build_source_hourly(source_quarters)
    print(f"Loaded {len(source_quarters):,} source quarters.", flush=True)
    (
        database_frames,
        resources,
        profile_metadata,
        resource_missingness,
        model_timestamp_missingness,
    ) = load_database_profiles()
    resource_missingness = add_resource_interval_exposures(
        resource_missingness,
        source_hourly,
    )

    feature_frames = []
    for profile in RELATION_PROFILES:
        feature_frames.append(
            summarize_feature_missingness(
                profile,
                resources[profile.name],
                database_frames[profile.name],
            )
        )
    feature_missingness = pd.concat(feature_frames, ignore_index=True)

    model_frame = database_frames[MODEL_PROFILE_NAME]
    model_audit = classify_model_missing_hours(model_frame, source_hourly)
    model_audit.insert(
        0,
        "resource_eic",
        resources[MODEL_PROFILE_NAME],
    )
    all_resource_audit = classify_model_missing_cells_by_timestamp(
        model_timestamp_missingness,
        source_hourly,
    )
    all_resource_cause_summary = summarize_all_resource_missing_causes(
        all_resource_audit
    )
    monthly = summarize_monthly_model_missingness(model_audit)
    source_intervals = summarize_intervals(
        source_quarters,
        timestamp_column="timestamp_utc",
        missing_mask=source_quarters["nrv_saldo_mw"].isna(),
        interval=pd.Timedelta(minutes=15),
    )
    source_intervals = annotate_source_intervals_with_model_hours(
        source_intervals,
        source_hourly,
        model_start_timestamp_utc=model_audit["timestamp_hour_utc"].min(),
        model_end_timestamp_utc=model_audit["timestamp_hour_utc"].max(),
    )
    model_intervals = summarize_intervals(
        model_audit,
        timestamp_column="timestamp_hour_utc",
        missing_mask=model_audit["model_nrv_missing"],
        interval=pd.Timedelta(hours=1),
        cause_column="missing_cause",
    )

    missing_hours = model_audit.loc[model_audit["model_nrv_missing"]].copy()
    cause_summary = (
        missing_hours.groupby("missing_cause", as_index=False)
        .size()
        .rename(columns={"size": "missing_hour_count"})
    )
    cause_summary["share_of_model_rows_pct"] = (
        cause_summary["missing_hour_count"] / len(model_audit) * 100.0
    )
    cause_summary["share_of_missing_hours_pct"] = (
        cause_summary["missing_hour_count"] / len(missing_hours) * 100.0
    )
    cause_summary.insert(0, "profile", MODEL_PROFILE_NAME)
    cause_summary.insert(
        1,
        "resource_eic",
        resources[MODEL_PROFILE_NAME],
    )

    dst_anomalies = source_quarters.loc[
        source_quarters["legacy_parser_timestamp_utc"].isna()
    ].copy()
    dst_anomalies["timestamp_local"] = dst_anomalies["timestamp_utc"].map(
        _format_local_timestamp
    )
    dst_anomalies["nrv_missing"] = dst_anomalies["nrv_saldo_mw"].isna()

    summary = _build_summary(
        resolved_source,
        source_quarters,
        model_audit,
        all_resource_audit,
        profile_metadata,
        resource_missingness,
        resources[MODEL_PROFILE_NAME],
    )

    layout.cleanup_from_manifest()
    layout.prepare()
    output_paths = _analysis_output_paths(layout)
    summary.to_csv(output_paths["summary"], index=False)
    source_intervals.to_csv(output_paths["source_intervals"], index=False)
    dst_anomalies.to_csv(output_paths["dst_anomalies"], index=False)
    feature_missingness.to_csv(output_paths["feature_missingness"], index=False)
    profile_metadata.to_csv(output_paths["profile_metadata"], index=False)
    resource_missingness.to_csv(
        output_paths["resource_missingness"], index=False
    )
    missing_hours.to_csv(output_paths["model_missing_hours"], index=False)
    all_resource_audit.to_csv(
        output_paths["model_missingness_by_timestamp"],
        index=False,
    )
    model_intervals.to_csv(output_paths["model_intervals"], index=False)
    cause_summary.to_csv(output_paths["cause_summary"], index=False)
    all_resource_cause_summary.to_csv(
        output_paths["all_resource_cause_summary"],
        index=False,
    )
    monthly.to_csv(output_paths["monthly"], index=False)
    output_paths["markdown"].write_text(
        _render_markdown_summary(
            summary.iloc[0],
            cause_summary,
            all_resource_cause_summary,
        ),
        encoding="utf-8",
    )
    plot_monthly_missingness(monthly, layout.figures)
    output_paths["manifest"] = layout.finalize(
        generator="exploratory_data_analysis.data_quality.nrv_missingness:run_analysis",
        metadata={
            "source_file": resolved_source.name,
            "model_profile": MODEL_PROFILE_NAME,
            "relation_profile_count": len(RELATION_PROFILES),
        },
    )
    return output_paths


def _load_relation_profile(
    connection: Connection,
    profile: RelationProfile,
    *,
    resource_eic: str,
) -> tuple[str, pd.DataFrame]:
    relation_sql = _quote_relation(profile.relation)
    schema_name, relation_name = profile.relation.split(".", maxsplit=1)
    column_rows = connection.execute(
        text(
            """
            SELECT attribute.attname AS column_name
            FROM pg_catalog.pg_attribute AS attribute
            JOIN pg_catalog.pg_class AS relation
              ON relation.oid = attribute.attrelid
            JOIN pg_catalog.pg_namespace AS namespace
              ON namespace.oid = relation.relnamespace
            WHERE namespace.nspname = :schema_name
              AND relation.relname = :relation_name
              AND attribute.attnum > 0
              AND NOT attribute.attisdropped
            ORDER BY attribute.attnum
            """
        ),
        {"schema_name": schema_name, "relation_name": relation_name},
    ).scalars()
    _validate_relation_profile_columns(profile, column_rows)

    selected_columns = ", ".join(
        ["resource_eic", '"timestamp"']
        + [_quote_identifier(column) for column in profile.nrv_columns]
    )
    query = text(
        f"SELECT {selected_columns} FROM {relation_sql} "
        "WHERE resource_eic = :resource_eic ORDER BY \"timestamp\""
    )
    frame = pd.read_sql_query(
        query,
        connection,
        params={"resource_eic": resource_eic},
    )
    if frame.empty:
        raise RuntimeError(f"No model rows found in {profile.relation}")
    return resource_eic, frame


def _validate_relation_profile_columns(
    profile: RelationProfile,
    available_columns: Iterable[str],
) -> None:
    """Require the relation keys and its fixed NRV audit columns."""

    available = {str(column) for column in available_columns}
    required_columns = ("resource_eic", "timestamp", *profile.nrv_columns)
    missing_columns = [
        column for column in required_columns if column not in available
    ]
    if missing_columns:
        raise RuntimeError(
            f"{profile.relation} is missing required NRV audit columns: "
            f"{missing_columns}. Rebuild the documented database relation."
        )


def _load_model_resource_missingness(
    connection: Connection,
    profile: RelationProfile,
) -> pd.DataFrame:
    """Load base-NRV missingness and time coverage for every model resource."""

    relation_sql = _quote_relation(profile.relation)
    query = text(
        f"""
        SELECT resource_eic,
               COUNT(*)::bigint AS row_count,
               COUNT(*) FILTER (WHERE nrv_saldo_mw IS NULL)::bigint
                   AS base_missing_hour_count,
               MIN("timestamp") AS start_timestamp_utc,
               MAX("timestamp") AS end_timestamp_utc
        FROM {relation_sql}
        GROUP BY resource_eic
        ORDER BY resource_eic
        """
    )
    frame = pd.read_sql_query(query, connection)
    if frame.empty:
        raise RuntimeError(f"No model resources found in {profile.relation}")
    frame["row_count"] = frame["row_count"].astype("int64")
    frame["base_missing_hour_count"] = frame[
        "base_missing_hour_count"
    ].astype("int64")
    frame["start_timestamp_utc"] = pd.to_datetime(
        frame["start_timestamp_utc"], utc=True
    )
    frame["end_timestamp_utc"] = pd.to_datetime(
        frame["end_timestamp_utc"], utc=True
    )
    frame["base_missing_share_pct"] = (
        frame["base_missing_hour_count"] / frame["row_count"] * 100.0
    )
    expected_rows = (
        (frame["end_timestamp_utc"] - frame["start_timestamp_utc"])
        / pd.Timedelta(hours=1)
        + 1
    ).astype("int64")
    frame["continuous_hourly_grid"] = frame["row_count"].eq(expected_rows)
    return frame


def _load_model_timestamp_missingness(
    connection: Connection,
    profile: RelationProfile,
) -> pd.DataFrame:
    """Load exact base-NRV cell counts at each model timestamp."""

    relation_sql = _quote_relation(profile.relation)
    query = text(
        f"""
        SELECT "timestamp",
               COUNT(*)::bigint AS model_cell_count,
               COUNT(*) FILTER (WHERE nrv_saldo_mw IS NULL)::bigint
                   AS base_missing_cell_count
        FROM {relation_sql}
        GROUP BY "timestamp"
        ORDER BY "timestamp"
        """
    )
    frame = pd.read_sql_query(query, connection)
    if frame.empty:
        raise RuntimeError(f"No model timestamps found in {profile.relation}")
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    for column in ("model_cell_count", "base_missing_cell_count"):
        frame[column] = frame[column].astype("int64")
    return frame


def _summarize_resource_coverage(
    resource_missingness: pd.DataFrame,
) -> dict[str, object]:
    """Return compact range metadata for the model-resource audit."""

    return {
        "resource_count": len(resource_missingness),
        "min_rows_per_resource": int(resource_missingness["row_count"].min()),
        "max_rows_per_resource": int(resource_missingness["row_count"].max()),
        "earliest_start_timestamp_utc": resource_missingness[
            "start_timestamp_utc"
        ].min(),
        "latest_start_timestamp_utc": resource_missingness[
            "start_timestamp_utc"
        ].max(),
        "earliest_end_timestamp_utc": resource_missingness[
            "end_timestamp_utc"
        ].min(),
        "latest_end_timestamp_utc": resource_missingness[
            "end_timestamp_utc"
        ].max(),
    }


def _build_summary(
    source_file: Path,
    source_quarters: pd.DataFrame,
    model_audit: pd.DataFrame,
    all_resource_audit: pd.DataFrame,
    profile_metadata: pd.DataFrame,
    resource_missingness: pd.DataFrame,
    resource_eic: str,
) -> pd.DataFrame:
    model_missing = model_audit["model_nrv_missing"]
    legacy_affected_missing = (
        model_missing & model_audit["legacy_parser_affected_hour"]
    )
    legacy_counterfactual_missing = (
        model_missing & model_audit["legacy_parser_counterfactual_drop_hour"]
    )
    coverage = profile_metadata.loc[
        profile_metadata["profile"].eq(MODEL_PROFILE_NAME)
    ].iloc[0]
    row_count = len(model_audit)
    missing_count = int(model_missing.sum())
    resource_total_model_cells = int(resource_missingness["row_count"].sum())
    resource_total_missing_cells = int(
        resource_missingness["base_missing_hour_count"].sum()
    )
    total_model_cells = int(all_resource_audit["model_cell_count"].sum())
    total_missing_cells = int(
        all_resource_audit["base_missing_cell_count"].sum()
    )
    if total_model_cells != resource_total_model_cells:
        raise ValueError("Timestamp and resource model-cell totals do not reconcile.")
    if total_missing_cells != resource_total_missing_cells:
        raise ValueError(
            "Timestamp and resource missing-cell totals do not reconcile."
        )

    def missing_cells_for(cause: str) -> int:
        return int(
            all_resource_audit.loc[
                all_resource_audit["missing_cause"].eq(cause),
                "base_missing_cell_count",
            ].sum()
        )

    legacy_counterfactual_missing_cells = int(
        all_resource_audit.loc[
            all_resource_audit["legacy_parser_counterfactual_drop_hour"],
            "base_missing_cell_count",
        ].sum()
    )
    row = {
        "source_file": str(source_file.relative_to(PROJECT_ROOT)),
        "source_quarter_count": len(source_quarters),
        "source_n_a_quarter_count": int(source_quarters["source_n_a"].sum()),
        "source_missing_nrv_quarter_count": int(
            source_quarters["nrv_saldo_mw"].isna().sum()
        ),
        "source_other_non_numeric_quarter_count": int(
            (
                source_quarters["nrv_saldo_mw"].isna()
                & ~source_quarters["source_n_a"]
            ).sum()
        ),
        "production_importer_invalid_timestamp_quarter_count": int(
            source_quarters["timestamp_utc"].isna().sum()
        ),
        "legacy_parser_invalid_timestamp_quarter_count": int(
            source_quarters["legacy_parser_timestamp_utc"].isna().sum()
        ),
        "model_profile": MODEL_PROFILE_NAME,
        "model_resource_eic": resource_eic,
        "model_hour_count_per_resource": row_count,
        "model_start_timestamp_utc": model_audit["timestamp_hour_utc"].min(),
        "model_end_timestamp_utc": model_audit["timestamp_hour_utc"].max(),
        "model_base_missing_hour_count_per_resource": missing_count,
        "model_base_missing_share_pct": missing_count / row_count * 100.0,
        "source_incomplete_hour_count_per_resource": int(
            model_audit["missing_cause"].eq("source_incomplete").sum()
        ),
        "source_hour_absent_count_per_resource": int(
            model_audit["missing_cause"].eq("source_hour_absent").sum()
        ),
        "database_or_join_difference_count_per_resource": int(
            model_audit["missing_cause"].eq(
                "database_or_join_difference"
            ).sum()
        ),
        "legacy_parser_affected_missing_hour_count_per_resource": int(
            legacy_affected_missing.sum()
        ),
        "legacy_parser_counterfactual_missing_hour_count_per_resource": int(
            legacy_counterfactual_missing.sum()
        ),
        "legacy_parser_overlap_source_incomplete_hour_count_per_resource": int(
            (
                legacy_affected_missing
                & model_audit["missing_cause"].eq("source_incomplete")
            ).sum()
        ),
        "model_resource_count": int(coverage["resource_count"]),
        "model_min_rows_per_resource": int(coverage["min_rows_per_resource"]),
        "model_max_rows_per_resource": int(coverage["max_rows_per_resource"]),
        "model_min_base_missing_hours_per_resource": int(
            resource_missingness["base_missing_hour_count"].min()
        ),
        "model_max_base_missing_hours_per_resource": int(
            resource_missingness["base_missing_hour_count"].max()
        ),
        "model_min_base_missing_share_pct_per_resource": float(
            resource_missingness["base_missing_share_pct"].min()
        ),
        "model_max_base_missing_share_pct_per_resource": float(
            resource_missingness["base_missing_share_pct"].max()
        ),
        "model_total_hour_cells": total_model_cells,
        "model_total_base_missing_cells": total_missing_cells,
        "model_total_base_missing_share_pct": (
            total_missing_cells / total_model_cells * 100.0
        ),
        "model_total_source_incomplete_missing_cells": missing_cells_for(
            "source_incomplete"
        ),
        "model_total_source_hour_absent_missing_cells": missing_cells_for(
            "source_hour_absent"
        ),
        "model_total_database_or_join_difference_missing_cells": (
            missing_cells_for("database_or_join_difference")
        ),
        "model_total_unclassified_contract_missing_cells": missing_cells_for(
            "unclassified_contract_state"
        ),
        "model_total_legacy_parser_counterfactual_missing_cells": (
            legacy_counterfactual_missing_cells
        ),
        "model_continuous_resource_count": int(
            resource_missingness["continuous_hourly_grid"].sum()
        ),
        "model_uniform_time_grid": bool(
            coverage["min_rows_per_resource"] == coverage["max_rows_per_resource"]
            and coverage["earliest_start_timestamp_utc"]
            == coverage["latest_start_timestamp_utc"]
            and coverage["earliest_end_timestamp_utc"]
            == coverage["latest_end_timestamp_utc"]
        ),
    }
    return pd.DataFrame([row])


def _render_markdown_summary(
    summary: pd.Series,
    cause_summary: pd.DataFrame,
    all_resource_cause_summary: pd.DataFrame,
) -> str:
    representative_causes = "\n".join(
        f"| {row.missing_cause} | {int(row.missing_hour_count):,} | "
        f"{row.share_of_model_rows_pct:.3f}% |"
        for row in cause_summary.itertuples(index=False)
    )
    all_resource_causes = "\n".join(
        f"| {row.missing_cause} | {int(row.missing_cell_count):,} | "
        f"{row.share_of_model_cells_pct:.3f}% |"
        for row in all_resource_cause_summary.itertuples(index=False)
    )
    return f"""# NRV missingness summary

- Source: `{summary['source_file']}`
- Model profile: `{summary['model_profile']}`
- Representative resource: `{summary['model_resource_eic']}`
- Representative-resource hours: {int(summary['model_hour_count_per_resource']):,}
- Representative-resource missing base NRV hours: {int(summary['model_base_missing_hour_count_per_resource']):,} ({summary['model_base_missing_share_pct']:.3f}%)
- Model resources: {int(summary['model_resource_count']):,}; uniform time grid: {bool(summary['model_uniform_time_grid'])}
- All-resource model cells: {int(summary['model_total_hour_cells']):,}; missing base NRV cells: {int(summary['model_total_base_missing_cells']):,} ({summary['model_total_base_missing_share_pct']:.3f}%)
- Per-resource base missing range: {int(summary['model_min_base_missing_hours_per_resource']):,}--{int(summary['model_max_base_missing_hours_per_resource']):,} hours ({summary['model_min_base_missing_share_pct_per_resource']:.3f}%--{summary['model_max_base_missing_share_pct_per_resource']:.3f}%)

## Representative-resource causes

| Cause | Missing hours | Share of model rows |
|---|---:|---:|
{representative_causes}

## Exact all-resource causes

| Cause | Missing cells | Share of model cells |
|---|---:|---:|
{all_resource_causes}

The source file contains {int(summary['source_n_a_quarter_count']):,} quarter-hours explicitly encoded as `N.A.`. The non-normalising legacy parser would reject {int(summary['legacy_parser_invalid_timestamp_quarter_count']):,} quarter-hour timestamps carrying autumn DST markers. This is a counterfactual diagnostic: the production importer validates the marker/time-zone pairs and normalises them before parsing, leaving {int(summary['production_importer_invalid_timestamp_quarter_count']):,} invalid production timestamps in this audit. No current model missing is assigned to the legacy parser.

For the longest-coverage representative resource, {int(summary['legacy_parser_counterfactual_missing_hour_count_per_resource']):,} missing hours coincide with otherwise complete source hours that the legacy parser would reject; {int(summary['legacy_parser_overlap_source_incomplete_hour_count_per_resource']):,} marker-affected missing hours instead belong to incomplete source hours. The all-resource table is calculated from timestamp-aligned model-cell counts and reconciles exactly to the reported {int(summary['model_total_base_missing_cells']):,} missing cells; it is not inferred from resource interval exposure counts.
"""


def _quote_relation(relation: str) -> str:
    parts = relation.split(".")
    if len(parts) != 2:
        raise ValueError(f"Expected schema-qualified relation: {relation}")
    return ".".join(_quote_identifier(part) for part in parts)


def _quote_identifier(identifier: str) -> str:
    if not IDENTIFIER_PATTERN.fullmatch(identifier):
        raise ValueError(f"Unsafe SQL identifier: {identifier}")
    return f'"{identifier}"'


def _format_local_timestamp(timestamp: pd.Timestamp) -> str:
    return timestamp.tz_convert(LOCAL_TIMEZONE).isoformat()


def _is_lock_timeout_error(error: BaseException) -> bool:
    current: BaseException | None = error
    while current is not None:
        original = getattr(current, "orig", None)
        sqlstate = getattr(original, "pgcode", None) or getattr(
            current, "pgcode", None
        )
        if sqlstate == "55P03":
            return True
        message = str(current).lower()
        if "lock timeout" in message or "zeitüberschreitung einer sperre" in message:
            return True
        current = current.__cause__
    return False


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-file",
        type=Path,
        default=None,
        help="Optional reBAP point-cloud CSV; defaults to the latest local file.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="Directory for plots, tables, and the Markdown summary.",
    )
    return parser


def main() -> None:
    """Run the command-line NRV missingness workflow."""

    args = _build_parser().parse_args()
    try:
        output_paths = run_analysis(
            source_file=args.source_file,
            output_dir=args.output_dir,
        )
    except RuntimeError as exc:
        print(f"NRV missingness analysis failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    print(f"NRV missingness analysis written to {args.output_dir.resolve()}")
    for name, path in output_paths.items():
        print(f"- {name}: {path.resolve()}")


if __name__ == "__main__":
    main()
