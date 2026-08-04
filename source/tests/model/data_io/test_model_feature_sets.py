from __future__ import annotations

from pathlib import Path
import re


from model.data_io.feature_sets import (
    CALENDAR_HISTORY_FEATURE_COLUMNS,
    FORECAST_DAILY_WEATHER_FEATURE_COLUMNS,
    FORECAST_WEATHER_HOURLY_COLUMNS,
    FORECAST_WEATHER_LEAD_FEATURE_COLUMNS,
    FORECAST_WEATHER_LEAD_HOURS,
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
    KNOWN_AT_T_BASELINE_FEATURE_COLUMNS,
    KNOWN_AT_T_NO_PEGEL_BASELINE_FEATURE_COLUMNS,
    KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS,
    KNOWN_FUTURES_NO_PEGEL_BASELINE_FEATURE_COLUMNS,
    LIGHTGBM_MODEL_TYPE_CHOICES,
    LOGISTIC_MODEL_TYPE_CHOICES,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_CHOICES,
    MODEL_TYPE_NO_PEGEL_BASELINE,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    MODEL_TYPE_SMARD,
    NO_PEGEL_BASELINE_EXCLUDED_FEATURE_COLUMNS,
    OBSERVED_FULL_DAY_WEATHER_FEATURE_COLUMNS,
    OBSERVED_MULTISCALE_LEAD_BASE_COLUMNS,
    OBSERVED_MULTISCALE_LEAD_FEATURE_COLUMNS,
    OBSERVED_MULTISCALE_LEAD_HOURS,
    OBSERVED_WEATHER_HOURLY_COLUMNS,
    SMARD_FEATURE_COLUMNS,
    excluded_feature_columns_for_header,
    get_model_feature_set,
)
from model.data_io import (
    CATEGORICAL_FEATURE_COLUMNS,
    NON_FEATURE_COLUMNS,
    TARGET_COLUMNS,
)


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
DATA_SCRIPTS_DIR = (
    PROJECT_ROOT / "src" / "data_pipelines" / "postgres" / "model_views"
)
SELECT_COLUMN_RE = re.compile(
    r'^\s*"(?P<source>[^"]+)"(?:\s+AS\s+"(?P<alias>[^"]+)")?,?\s*$',
    re.IGNORECASE,
)
SMARD_VIEW_COLUMN_RE = re.compile(r'^\s*source\."(?P<column>smard_[^"]+)",?\s*$')
FORBIDDEN_HYBRID_AVAILABILITY_COLUMNS = frozenset(
    {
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
        "ramping_speed_1h",
        "ramping_speed_percent_1h",
        "available_mw_delta_1h",
        "available_mw_delta_24h",
        "available_mw_percent_delta_1h",
        "available_mw_percent_delta_24h",
        "available_mw_delta_prev_1h",
        "available_mw_percent_delta_prev_1h",
    }
)
FULL_SAMPLE_PEGEL_REFERENCE_COLUMNS = frozenset(
    {
        "pegel_relativer_rang",
        "monthly_quantile_class",
        "overall_quantile_class",
    }
)


def _columns_between(sql: str, start: str, end: str) -> tuple[str, ...]:
    body = sql.split(start, 1)[1].split(end, 1)[0]
    columns: list[str] = []
    for line in body.splitlines():
        match = SELECT_COLUMN_RE.match(line)
        if match:
            columns.append(match.group("alias") or match.group("source"))
    return tuple(columns)


def _sql_feature_columns(information_set: str) -> tuple[str, ...]:
    sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    if information_set == INFORMATION_SET_KNOWN_AT_T:
        columns = _columns_between(
            sql,
            "CREATE VIEW ml.known_at_t AS\nSELECT",
            "\nFROM ml.known_futures",
        )
    else:
        columns = _columns_between(
            sql,
            "CREATE VIEW ml.known_futures AS\nSELECT",
            "\nFROM analytics.timeseries_features AS features",
        )
    excluded = set(NON_FEATURE_COLUMNS) | set(TARGET_COLUMNS)
    if information_set == INFORMATION_SET_KNOWN_FUTURES:
        excluded.update(FULL_SAMPLE_PEGEL_REFERENCE_COLUMNS)
    return tuple(column for column in columns if column not in excluded)


def _smard_view_columns(view_name: str, baseline_view_name: str) -> tuple[str, ...]:
    sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    body = sql.split(f"CREATE VIEW ml.{view_name} AS\nSELECT", 1)[1].split(
        f"\nFROM ml.{baseline_view_name} AS baseline", 1
    )[0]
    return tuple(
        match.group("column")
        for line in body.splitlines()
        if (match := SMARD_VIEW_COLUMN_RE.match(line))
    )


def test_fixed_feature_sets_match_the_sql_view_contracts() -> None:
    known_at_t_sql = _sql_feature_columns(INFORMATION_SET_KNOWN_AT_T)
    known_futures_sql = _sql_feature_columns(INFORMATION_SET_KNOWN_FUTURES)

    assert KNOWN_AT_T_BASELINE_FEATURE_COLUMNS == tuple(
        column for column in known_at_t_sql if not column.startswith("smard_")
    )
    assert set(KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS) == {
        column for column in known_futures_sql if not column.startswith("smard_")
    }
    assert not {column for column in known_at_t_sql if column.startswith("smard_")}
    assert _smard_view_columns("known_at_t_smard", "known_at_t") == (
        SMARD_FEATURE_COLUMNS
    )
    assert _smard_view_columns("known_futures_smard", "known_futures") == (
        SMARD_FEATURE_COLUMNS
    )


def test_smard_profiles_have_more_features_than_baseline_profiles() -> None:
    assert len(KNOWN_AT_T_BASELINE_FEATURE_COLUMNS) == 387
    assert len(KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS) == 674
    assert len(SMARD_FEATURE_COLUMNS) == 10
    assert "smard_generation_available" not in SMARD_FEATURE_COLUMNS
    assert {
        "smard_generation_row_count",
        "smard_block_count",
        "smard_generation_quarter_count",
        "smard_observed_hours_prev_24h",
        "smard_observed_hours_prev_168h",
    }.isdisjoint(SMARD_FEATURE_COLUMNS)

    for information_set in (
        INFORMATION_SET_KNOWN_AT_T,
        INFORMATION_SET_KNOWN_FUTURES,
    ):
        baseline = get_model_feature_set(information_set, MODEL_TYPE_BASELINE)
        paired_baseline = get_model_feature_set(
            information_set,
            MODEL_TYPE_PAIRED_BASELINE,
        )
        smard = get_model_feature_set(information_set, MODEL_TYPE_SMARD)
        assert not {
            column for column in baseline.feature_columns if column.startswith("smard_")
        }
        assert smard.feature_columns == (
            *baseline.feature_columns,
            *SMARD_FEATURE_COLUMNS,
        )
        assert paired_baseline.feature_columns == baseline.feature_columns
        assert paired_baseline.required_non_null_columns == SMARD_FEATURE_COLUMNS
        assert paired_baseline.requires_smard_rows
        assert smard.requires_smard_rows
        assert not baseline.requires_smard_rows


def test_calendar_history_profile_is_compact_causal_and_lightgbm_only() -> None:
    assert CALENDAR_HISTORY_FEATURE_COLUMNS == (
        "psr_type",
        "unplanned_outage",
        "is_holiday",
        "is_weekend",
        "hour_sin",
        "hour_cos",
        "dow_sin",
        "dow_cos",
        "doy_sin",
        "doy_cos",
        "hours_since_last_unplanned_outage_start",
        "hours_since_last_unplanned_outage_end",
        "has_observed_prior_unplanned_outage_start",
        "has_observed_prior_unplanned_outage_end",
        "unplanned_outage_starts_prev_30d",
        "unplanned_outage_starts_prev_365d",
        "unplanned_outage_ratio_prev_30d",
        "unplanned_outage_ratio_prev_365d",
    )
    assert set(CALENDAR_HISTORY_FEATURE_COLUMNS) <= set(
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    )
    assert set(CALENDAR_HISTORY_FEATURE_COLUMNS) <= set(
        KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
    )
    assert MODEL_TYPE_CALENDAR_HISTORY in LIGHTGBM_MODEL_TYPE_CHOICES
    assert MODEL_TYPE_CALENDAR_HISTORY not in MODEL_TYPE_CHOICES
    assert MODEL_TYPE_CALENDAR_HISTORY not in LOGISTIC_MODEL_TYPE_CHOICES
    assert MODEL_TYPE_PAIRED_CALENDAR_HISTORY in LIGHTGBM_MODEL_TYPE_CHOICES
    assert MODEL_TYPE_PAIRED_CALENDAR_HISTORY not in MODEL_TYPE_CHOICES
    assert MODEL_TYPE_PAIRED_CALENDAR_HISTORY not in LOGISTIC_MODEL_TYPE_CHOICES
    assert {
        "resource_eic",
        "lat",
        "lon",
        "state",
        "nominal_power_mw",
        "asset_age_years",
        "pegel_wert",
        "hourly_temperature_2m",
        "actual_generation_gas",
        "smard_generation_mw",
    }.isdisjoint(CALENDAR_HISTORY_FEATURE_COLUMNS)
    assert not any(
        column.startswith("smard_") for column in CALENDAR_HISTORY_FEATURE_COLUMNS
    )

    for information_set in (
        INFORMATION_SET_KNOWN_AT_T,
        INFORMATION_SET_KNOWN_FUTURES,
    ):
        profile = get_model_feature_set(
            information_set,
            MODEL_TYPE_CALENDAR_HISTORY,
        )
        assert profile.feature_columns == CALENDAR_HISTORY_FEATURE_COLUMNS
        assert not profile.requires_smard_rows
        paired_profile = get_model_feature_set(
            information_set,
            MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
        )
        assert paired_profile.feature_columns == CALENDAR_HISTORY_FEATURE_COLUMNS
        assert paired_profile.requires_smard_rows
        assert paired_profile.required_non_null_columns == SMARD_FEATURE_COLUMNS


def test_no_pegel_profile_is_additive_and_removes_only_water_predictors() -> None:
    assert MODEL_TYPE_CHOICES == ("baseline", "paired_baseline", "smard")
    assert LIGHTGBM_MODEL_TYPE_CHOICES == (
        *MODEL_TYPE_CHOICES,
        MODEL_TYPE_CALENDAR_HISTORY,
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
        MODEL_TYPE_NO_PEGEL_BASELINE,
    )
    assert LOGISTIC_MODEL_TYPE_CHOICES == (
        *MODEL_TYPE_CHOICES,
        MODEL_TYPE_NO_PEGEL_BASELINE,
    )
    assert len(NO_PEGEL_BASELINE_EXCLUDED_FEATURE_COLUMNS) == 33
    assert len(KNOWN_AT_T_NO_PEGEL_BASELINE_FEATURE_COLUMNS) == 370
    assert len(KNOWN_FUTURES_NO_PEGEL_BASELINE_FEATURE_COLUMNS) == 641

    excluded = set(NO_PEGEL_BASELINE_EXCLUDED_FEATURE_COLUMNS)
    known_at_t_removed = set(KNOWN_AT_T_BASELINE_FEATURE_COLUMNS) - set(
        KNOWN_AT_T_NO_PEGEL_BASELINE_FEATURE_COLUMNS
    )
    known_futures_removed = set(KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS) - set(
        KNOWN_FUTURES_NO_PEGEL_BASELINE_FEATURE_COLUMNS
    )

    assert known_at_t_removed == excluded.intersection(
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    )
    assert known_futures_removed == excluded
    assert excluded.isdisjoint(KNOWN_FUTURES_NO_PEGEL_BASELINE_FEATURE_COLUMNS)
    assert {
        "lat",
        "lon",
        "state",
        "hourly_temperature_2m",
        "actual_generation_hydro_reservoir",
    }.issubset(KNOWN_AT_T_NO_PEGEL_BASELINE_FEATURE_COLUMNS)

    for information_set in (
        INFORMATION_SET_KNOWN_AT_T,
        INFORMATION_SET_KNOWN_FUTURES,
    ):
        profile = get_model_feature_set(
            information_set,
            MODEL_TYPE_NO_PEGEL_BASELINE,
        )
        assert not profile.requires_smard_rows

def test_theoretical_time_t_profile_has_the_forecast_weather_contract() -> None:
    assert FORECAST_WEATHER_LEAD_HOURS == (1, 2, 4, 8, 16, 32, 64, 96, 168)
    assert len(FORECAST_WEATHER_HOURLY_COLUMNS) == 18
    assert "hourly_weather_code" in FORECAST_WEATHER_HOURLY_COLUMNS
    assert len(FORECAST_WEATHER_LEAD_FEATURE_COLUMNS) == 162
    assert set(FORECAST_WEATHER_LEAD_FEATURE_COLUMNS) <= set(
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    )
    assert set(FORECAST_WEATHER_LEAD_FEATURE_COLUMNS) <= set(
        KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
    )
    assert not any(
        column.endswith("_lead_128h")
        for column in FORECAST_WEATHER_LEAD_FEATURE_COLUMNS
    )
    expected_forecast_weather_code_leads = {
        f"forecast_hourly_weather_code_lead_{lead_hours}h"
        for lead_hours in FORECAST_WEATHER_LEAD_HOURS
    }
    assert expected_forecast_weather_code_leads <= set(CATEGORICAL_FEATURE_COLUMNS)
    assert len(FORECAST_DAILY_WEATHER_FEATURE_COLUMNS) == 11
    assert set(FORECAST_DAILY_WEATHER_FEATURE_COLUMNS) <= set(
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    )
    assert set(FORECAST_DAILY_WEATHER_FEATURE_COLUMNS) <= set(
        KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
    )
    assert "forecast_daily_weather_code" in CATEGORICAL_FEATURE_COLUMNS
    assert {"forecast_daily_sunrise", "forecast_daily_sunset"}.isdisjoint(
        FORECAST_DAILY_WEATHER_FEATURE_COLUMNS
    )
    assert (
        tuple(
            column
            for column in KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
            if "_lead_" in column
        )
        == FORECAST_WEATHER_LEAD_FEATURE_COLUMNS
    )


def test_known_futures_observed_multiscale_leads_match_target_endpoints() -> None:
    assert OBSERVED_MULTISCALE_LEAD_HOURS == (
        1,
        2,
        4,
        8,
        16,
        32,
        64,
        96,
        168,
    )
    assert len(OBSERVED_WEATHER_HOURLY_COLUMNS) == 18
    assert len(OBSERVED_MULTISCALE_LEAD_BASE_COLUMNS) == 19
    assert len(OBSERVED_MULTISCALE_LEAD_FEATURE_COLUMNS) == 171
    assert set(OBSERVED_MULTISCALE_LEAD_FEATURE_COLUMNS) <= set(
        KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
    )
    assert set(OBSERVED_MULTISCALE_LEAD_FEATURE_COLUMNS).isdisjoint(
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    )
    assert not any(
        column.endswith("_lead_128h")
        for column in OBSERVED_MULTISCALE_LEAD_FEATURE_COLUMNS
    )
    expected_weather_code_leads = {
        f"hourly_weather_code_lead_{lead_hours}h"
        for lead_hours in OBSERVED_MULTISCALE_LEAD_HOURS
    }
    assert expected_weather_code_leads <= set(CATEGORICAL_FEATURE_COLUMNS)
    assert "hourly_weather_code_lead_128h" not in CATEGORICAL_FEATURE_COLUMNS

    for variable in (
        "pegel_wert",
        "hourly_temperature_2m",
        "hourly_rain",
        "hourly_wind_speed_10m",
    ):
        assert f"{variable}_lead_24h" not in KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
        assert f"{variable}_lead_7d" not in KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
        assert f"{variable}_lead_168h" in KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS

    assert {
        "actual_generation_gas_lead_24h",
        "actual_generation_gas_lead_7d",
        "rebap_preis_lead_24h",
        "rebap_preis_lead_7d",
    } <= set(KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS)
    assert len(KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS) == len(
        set(KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS)
    )


def test_time_t_contract_excludes_timestamp_proxies_and_full_sample_pegel() -> None:
    assert OBSERVED_FULL_DAY_WEATHER_FEATURE_COLUMNS
    assert set(OBSERVED_FULL_DAY_WEATHER_FEATURE_COLUMNS).isdisjoint(
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    )
    assert set(OBSERVED_FULL_DAY_WEATHER_FEATURE_COLUMNS) <= set(
        KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
    )
    assert set(FORECAST_DAILY_WEATHER_FEATURE_COLUMNS) <= set(
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    )
    assert set(FORECAST_DAILY_WEATHER_FEATURE_COLUMNS) <= set(
        KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
    )
    assert {"daily_sunrise", "daily_sunset"}.isdisjoint(
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    )
    assert {"daily_sunrise", "daily_sunset"}.isdisjoint(
        KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
    )

    for feature_columns in (
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS,
        KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS,
    ):
        assert FULL_SAMPLE_PEGEL_REFERENCE_COLUMNS.isdisjoint(feature_columns)


def test_new_static_and_causal_history_features_are_fixed_in_both_contracts() -> None:
    required = {
        "psr_type",
        "nominal_power_mw",
        "asset_age_years",
        "unplanned_outage",
        "hours_since_last_unplanned_outage_start",
        "hours_since_last_unplanned_outage_end",
        "has_observed_prior_unplanned_outage_start",
        "has_observed_prior_unplanned_outage_end",
        "unplanned_outage_starts_prev_30d",
        "unplanned_outage_starts_prev_90d",
        "unplanned_outage_starts_prev_365d",
        "unplanned_outage_ratio_prev_30d",
        "unplanned_outage_ratio_prev_90d",
        "unplanned_outage_ratio_prev_365d",
        "pegel_wert_station_causal_zscore",
        "pegel_wert_delta_prev_24h",
        "pegel_wert_delta_prev_72h",
        "day_ahead_residual_load_share",
    }

    assert required <= set(KNOWN_AT_T_BASELINE_FEATURE_COLUMNS)
    assert required <= set(KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS)
    assert {
        "nominal_power_mw_missing",
        "commissioned_on_missing",
    }.isdisjoint(KNOWN_AT_T_BASELINE_FEATURE_COLUMNS)
    assert {
        "nominal_power_mw_missing",
        "commissioned_on_missing",
    }.isdisjoint(KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS)


def test_model_contracts_exclude_hybrid_availability_derivatives() -> None:
    assert FORBIDDEN_HYBRID_AVAILABILITY_COLUMNS.isdisjoint(
        KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    )
    assert FORBIDDEN_HYBRID_AVAILABILITY_COLUMNS.isdisjoint(
        KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
    )

    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    analytics_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    for column in FORBIDDEN_HYBRID_AVAILABILITY_COLUMNS:
        assert column not in feature_sql
        assert column not in analytics_sql


def test_header_contract_excludes_every_non_profile_column() -> None:
    profile = get_model_feature_set(INFORMATION_SET_KNOWN_AT_T, MODEL_TYPE_BASELINE)
    header = (
        *profile.feature_columns,
        "timestamp",
        TARGET_COLUMNS[0],
        "smard_generation_mw",
        "unexpected_numeric_feature",
    )

    excluded = excluded_feature_columns_for_header(
        header,
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_BASELINE,
    )

    assert set(profile.feature_columns).isdisjoint(excluded)
    assert "smard_generation_mw" in excluded
    assert "unexpected_numeric_feature" in excluded


def test_audit_and_support_columns_are_never_in_fixed_feature_sets() -> None:
    audit_only = {
        "resource_group_id",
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
        "smard_observed_hours_prev_24h",
        "smard_observed_hours_prev_168h",
    }

    assert audit_only <= set(NON_FEATURE_COLUMNS)
    assert audit_only.isdisjoint(KNOWN_AT_T_BASELINE_FEATURE_COLUMNS)
    assert audit_only.isdisjoint(KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS)
    assert audit_only.isdisjoint(SMARD_FEATURE_COLUMNS)
