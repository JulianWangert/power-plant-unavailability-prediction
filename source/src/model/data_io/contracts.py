"""Stable model-data paths, targets, and information-set helpers."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from model.data_io.feature_sets import (
    FORECAST_WEATHER_LEAD_FEATURE_COLUMNS,
    FORECAST_WEATHER_LEAD_HOURS,
    INFORMATION_SET_CHOICES,
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
    LIGHTGBM_MODEL_TYPE_CHOICES,
    LOGISTIC_MODEL_TYPE_CHOICES as LOGISTIC_MODEL_TYPE_CHOICES,
    MAX_MODEL_FEATURE_LOOKAHEAD_HOURS,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_CHOICES as MODEL_TYPE_CHOICES,
    MODEL_TYPE_NO_PEGEL_BASELINE,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    MODEL_TYPE_SMARD,
    OBSERVED_MULTISCALE_LEAD_HOURS,
)


DEFAULT_INFORMATION_SET = INFORMATION_SET_KNOWN_AT_T
TARGET_COLUMN_PREFIXES = (
    "new_unplanned_outage_start_next_",
    "unplanned_outage_active_next_",
)
OBSERVED_FUTURE_FEATURE_MARKERS = (
    "_lead_",
    "_avg_next_",
    "_min_next_",
    "_max_next_",
    "_stddev_next_",
    "_sum_next_",
    "_delta_next_",
)
PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_DATA_OUTPUT_DIR = PROJECT_ROOT / "outputs" / "model" / "data_io"
KNOWN_AT_T_PARQUET_PATH = MODEL_DATA_OUTPUT_DIR / "known_at_t.parquet"
KNOWN_FUTURES_PARQUET_PATH = MODEL_DATA_OUTPUT_DIR / "known_futures.parquet"
KNOWN_AT_T_SMARD_PARQUET_PATH = MODEL_DATA_OUTPUT_DIR / "known_at_t_smard.parquet"
KNOWN_FUTURES_SMARD_PARQUET_PATH = (
    MODEL_DATA_OUTPUT_DIR / "known_futures_smard.parquet"
)
MODEL_DATA_MANIFEST_PATH = MODEL_DATA_OUTPUT_DIR / "manifest.json"
DEFAULT_ANALYTICS_PARQUET_PATH = KNOWN_AT_T_PARQUET_PATH
DEFAULT_PARQUET_PATH = DEFAULT_ANALYTICS_PARQUET_PATH
MODEL_PROFILE_PARQUET_PATHS = {
    (INFORMATION_SET_KNOWN_AT_T, MODEL_TYPE_BASELINE): KNOWN_AT_T_PARQUET_PATH,
    (INFORMATION_SET_KNOWN_FUTURES, MODEL_TYPE_BASELINE): KNOWN_FUTURES_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_AT_T,
        MODEL_TYPE_CALENDAR_HISTORY,
    ): KNOWN_AT_T_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_FUTURES,
        MODEL_TYPE_CALENDAR_HISTORY,
    ): KNOWN_FUTURES_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_AT_T,
        MODEL_TYPE_NO_PEGEL_BASELINE,
    ): KNOWN_AT_T_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_FUTURES,
        MODEL_TYPE_NO_PEGEL_BASELINE,
    ): KNOWN_FUTURES_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_AT_T,
        MODEL_TYPE_PAIRED_BASELINE,
    ): KNOWN_AT_T_SMARD_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_FUTURES,
        MODEL_TYPE_PAIRED_BASELINE,
    ): KNOWN_FUTURES_SMARD_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_AT_T,
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    ): KNOWN_AT_T_SMARD_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_FUTURES,
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    ): KNOWN_FUTURES_SMARD_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_AT_T,
        MODEL_TYPE_SMARD,
    ): KNOWN_AT_T_SMARD_PARQUET_PATH,
    (
        INFORMATION_SET_KNOWN_FUTURES,
        MODEL_TYPE_SMARD,
    ): KNOWN_FUTURES_SMARD_PARQUET_PATH,
}
INFORMATION_SET_PARQUET_PATHS = {
    information_set: MODEL_PROFILE_PARQUET_PATHS[
        (information_set, MODEL_TYPE_BASELINE)
    ]
    for information_set in INFORMATION_SET_CHOICES
}
DEFAULT_PARQUET_CHUNK_ROWS = 25_000
ANALYTICS_TARGET_WINDOWS_HOURS: tuple[tuple[int, int], ...] = (
    (0, 1),
    (1, 2),
    (2, 4),
    (4, 8),
    (8, 16),
    (16, 32),
    (32, 64),
    (64, 96),
    (96, 168),
)
# Fixed across model and target choices while covering feature and target lookahead.
MODEL_SAFE_PURGE_HOURS = max(
    MAX_MODEL_FEATURE_LOOKAHEAD_HOURS,
    max(upper_hour for _, upper_hour in ANALYTICS_TARGET_WINDOWS_HOURS),
)
ANALYTICS_START_TARGET_COLUMNS: tuple[str, ...] = tuple(
    f"new_unplanned_outage_start_next_{lower_hour}_{upper_hour}h"
    for lower_hour, upper_hour in ANALYTICS_TARGET_WINDOWS_HOURS
)
ANALYTICS_ACTIVE_TARGET_COLUMNS: tuple[str, ...] = tuple(
    f"unplanned_outage_active_next_{lower_hour}_{upper_hour}h"
    for lower_hour, upper_hour in ANALYTICS_TARGET_WINDOWS_HOURS
)
ANALYTICS_TARGET_COLUMNS = ANALYTICS_START_TARGET_COLUMNS
START_TARGET_COLUMNS = ANALYTICS_START_TARGET_COLUMNS
ACTIVE_TARGET_COLUMNS = ANALYTICS_ACTIVE_TARGET_COLUMNS
DEFAULT_ANALYTICS_TARGET_COLUMN = ANALYTICS_START_TARGET_COLUMNS[0]
DEFAULT_TARGET_COLUMN = DEFAULT_ANALYTICS_TARGET_COLUMN
DEFAULT_TEST_FRACTION = 0.2
SPLIT_METADATA_CACHE_VERSION = 6
RESOURCE_GROUP_ID_COLUMN = "resource_group_id"

TARGET_COLUMNS: tuple[str, ...] = (
    *ANALYTICS_START_TARGET_COLUMNS,
    *ANALYTICS_ACTIVE_TARGET_COLUMNS,
)

NON_FEATURE_COLUMNS: tuple[str, ...] = (
    "timestamp",
    RESOURCE_GROUP_ID_COLUMN,
    "doc_type",
    "business_type",
    "available_mw",
    "available_mw_percent",
    "available_mw_lag_1h",
    "available_mw_lag_24h",
    "available_mw_lag_7d",
    "available_mw_avg_prev_24h",
    "available_mw_min_prev_24h",
    "available_mw_max_prev_24h",
    "available_mw_stddev_prev_24h",
    "available_mw_avg_prev_7d",
    "available_mw_stddev_prev_7d",
    "available_mw_percent_lag_1h",
    "available_mw_percent_lag_24h",
    "available_mw_percent_lag_7d",
    "available_mw_percent_avg_prev_24h",
    "available_mw_percent_min_prev_24h",
    "available_mw_percent_max_prev_24h",
    "available_mw_percent_stddev_prev_24h",
    "available_mw_percent_avg_prev_7d",
    "available_mw_percent_stddev_prev_7d",
    "is_observed_study_hour",
    "outage_event_active",
    "outage_business_type",
    "outage_nominal_power_mw",
    "outage_available_power_mw",
    "outage_capacity_consistent",
    "outage_unavailable_power_mw",
    "outage_available_power_percent",
    "outage_history_observed_hours_prev_30d",
    "outage_history_observed_hours_prev_90d",
    "outage_history_observed_hours_prev_365d",
    "outage_history_365d_complete",
    "daily_sunrise",
    "daily_sunset",
    "smard_generation_row_count",
    "smard_block_count",
    "smard_generation_quarter_count",
    "smard_observed_hours_prev_24h",
    "smard_observed_hours_prev_168h",
    "outage_type_current",
    "outage_m_rid",
    "outage_created_at",
    "outage_resource_name",
    "resource_name",
    "geo_resource_name",
    "map_code",
    "map_type_code",
    "eic",
    "resource_location",
    "gen_unit_eic",
    "gen_unit_name",
    "letzte_aenderung",
    "name_bnetza",
    "company",
    "street",
    "postcode",
    "city",
    "status",
    "eic_code_plant",
    "nearest_station_uuid",
    "nearest_station_shortname",
    "nearest_station_longname",
    "nearest_station_km",
    "nearest_station_agency",
    "nearest_station_longitude",
    "nearest_station_latitude",
    "nearest_station_water_shortname",
    "nearest_station_water_longname",
    "nearest_station_valid_from",
    "nearest_station_valid_to",
    "pegel_status",
    "pegel_online_station_name",
    "pegel_online_gewaesser",
    "pegel_online_wasserstand_m",
    "pegel_online_wassertemperatur_c",
    "pegel_online_lufttemperatur_c",
    "holiday_name",
)
CATEGORICAL_FEATURE_COLUMNS: tuple[str, ...] = (
    "resource_eic",
    "nearest_station_number",
    "state",
    "psr_type",
    "monthly_quantile_class",
    "overall_quantile_class",
    "hourly_weather_code",
    "daily_weather_code",
    "forecast_daily_weather_code",
    *(
        f"forecast_hourly_weather_code_lead_{lead_hours}h"
        for lead_hours in FORECAST_WEATHER_LEAD_HOURS
    ),
    *(
        f"hourly_weather_code_lead_{lead_hours}h"
        for lead_hours in OBSERVED_MULTISCALE_LEAD_HOURS
    ),
)
DEFAULT_MAX_CATEGORICAL_LEVELS = 128
RESOURCE_IDENTITY_FEATURE_COLUMNS: tuple[str, ...] = ("resource_eic",)

OUTAGE_TYPE_TO_CODE: dict[str, int] = {
    "false": 0,
    "0": 0,
    "no outage": 0,
    "no unplanned outage": 0,
    "planned maintenance": 0,
    "planned outage": 0,
    "true": 1,
    "1": 1,
    "unplanned outage": 1,
}
CODE_TO_OUTAGE_TYPE: dict[int, str] = {
    0: "no unplanned outage",
    1: "Unplanned outage",
}
TARGET_CLASS_COUNTS: dict[str, int] = {
    target_column: 2
    for target_column in (
        *ANALYTICS_START_TARGET_COLUMNS,
        *ANALYTICS_ACTIVE_TARGET_COLUMNS,
    )
}
INVALID_TIMESTAMP_LOG_LIMIT = 50
def is_start_target_column(target_column: str) -> bool:
    """Return whether a target models a new outage start."""

    return target_column in ANALYTICS_START_TARGET_COLUMNS


def validate_information_set(information_set: str) -> str:
    """Return a supported information-set name or raise an actionable error."""

    if information_set not in INFORMATION_SET_CHOICES:
        valid_values = ", ".join(INFORMATION_SET_CHOICES)
        raise ValueError(f"information_set must be one of: {valid_values}.")
    return information_set


def is_observed_future_feature(column: str) -> bool:
    """Return whether a predictor contains information observed after timestamp t."""

    is_target = column.startswith(TARGET_COLUMN_PREFIXES)
    is_forecast_lead = column in FORECAST_WEATHER_LEAD_FEATURE_COLUMNS
    return (
        not is_target
        and not is_forecast_lead
        and any(marker in column for marker in OBSERVED_FUTURE_FEATURE_MARKERS)
    )


def excluded_future_feature_columns(
    columns: Iterable[str],
    *,
    information_set: str,
) -> tuple[str, ...]:
    """Return observed-future predictors forbidden by the selected information set."""

    if validate_information_set(information_set) == INFORMATION_SET_KNOWN_FUTURES:
        return ()
    return tuple(
        str(column) for column in columns if is_observed_future_feature(str(column))
    )


def parquet_path_for_information_set(information_set: str) -> Path:
    """Return the database-export Parquet path for one information set."""

    return INFORMATION_SET_PARQUET_PATHS[validate_information_set(information_set)]


def parquet_path_for_model_profile(information_set: str, model_type: str) -> Path:
    """Return the physical Parquet path for one model profile.

    Paired-baseline and SMARD profiles intentionally resolve to the same physical
    SMARD-cohort file. The model profile controls the feature projection at read time.
    """

    validate_information_set(information_set)
    if model_type not in LIGHTGBM_MODEL_TYPE_CHOICES:
        valid_values = ", ".join(LIGHTGBM_MODEL_TYPE_CHOICES)
        raise ValueError(f"model_type must be one of: {valid_values}.")
    return MODEL_PROFILE_PARQUET_PATHS[(information_set, model_type)]
