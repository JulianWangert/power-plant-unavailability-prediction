"""Fixed feature and cohort definitions for the supported model profiles."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


INFORMATION_SET_KNOWN_AT_T = "known_at_t"
INFORMATION_SET_KNOWN_FUTURES = "known_futures"
INFORMATION_SET_CHOICES = (
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
)
MODEL_TYPE_BASELINE = "baseline"
MODEL_TYPE_CALENDAR_HISTORY = "calendar_history"
MODEL_TYPE_NO_PEGEL_BASELINE = "no_pegel_baseline"
MODEL_TYPE_PAIRED_BASELINE = "paired_baseline"
MODEL_TYPE_PAIRED_CALENDAR_HISTORY = "paired_calendar_history"
MODEL_TYPE_SMARD = "smard"
MODEL_TYPE_CHOICES = (
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_SMARD,
)
LIGHTGBM_MODEL_TYPE_CHOICES = (
    *MODEL_TYPE_CHOICES,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    MODEL_TYPE_NO_PEGEL_BASELINE,
)
LOGISTIC_MODEL_TYPE_CHOICES = (
    *MODEL_TYPE_CHOICES,
    MODEL_TYPE_NO_PEGEL_BASELINE,
)
MAX_MODEL_FEATURE_LOOKAHEAD_HOURS = 168

OBSERVED_FULL_DAY_WEATHER_FEATURE_COLUMNS: tuple[str, ...] = (
    "daily_weather_code",
    "daily_temperature_2m_mean",
    "daily_temperature_2m_max",
    "daily_temperature_2m_min",
    "daily_sunshine_duration",
    "daily_precipitation_sum",
    "daily_rain_sum",
    "daily_snowfall_sum",
    "daily_shortwave_radiation_sum",
    "daily_et0_fao_evapotranspiration",
    "daily_wind_speed_10m_max",
)
FORECAST_WEATHER_LEAD_HOURS: tuple[int, ...] = (1, 2, 4, 8, 16, 32, 64, 96, 168)
FORECAST_WEATHER_HOURLY_COLUMNS: tuple[str, ...] = (
    "hourly_temperature_2m",
    "hourly_et0_fao_evapotranspiration",
    "hourly_rain",
    "hourly_snowfall",
    "hourly_snow_depth",
    "hourly_dew_point_2m",
    "hourly_relative_humidity_2m",
    "hourly_weather_code",
    "hourly_cloud_cover",
    "hourly_wind_speed_10m",
    "hourly_soil_temperature_0_to_7cm",
    "hourly_soil_moisture_0_to_7cm",
    "hourly_soil_moisture_7_to_28cm",
    "hourly_soil_temperature_7_to_28cm",
    "hourly_soil_moisture_28_to_100cm",
    "hourly_soil_moisture_100_to_255cm",
    "hourly_soil_temperature_28_to_100cm",
    "hourly_soil_temperature_100_to_255cm",
)
FORECAST_WEATHER_LEAD_FEATURE_COLUMNS: tuple[str, ...] = tuple(
    f"forecast_{column}_lead_{lead_hours}h"
    for column in FORECAST_WEATHER_HOURLY_COLUMNS
    for lead_hours in FORECAST_WEATHER_LEAD_HOURS
)
FORECAST_DAILY_WEATHER_FEATURE_COLUMNS: tuple[str, ...] = (
    "forecast_daily_weather_code",
    "forecast_daily_temperature_2m_mean",
    "forecast_daily_temperature_2m_max",
    "forecast_daily_temperature_2m_min",
    "forecast_daily_sunshine_duration",
    "forecast_daily_precipitation_sum",
    "forecast_daily_rain_sum",
    "forecast_daily_snowfall_sum",
    "forecast_daily_shortwave_radiation_sum",
    "forecast_daily_et0_fao_evapotranspiration",
    "forecast_daily_wind_speed_10m_max",
)
OBSERVED_MULTISCALE_LEAD_HOURS: tuple[int, ...] = FORECAST_WEATHER_LEAD_HOURS
OBSERVED_WEATHER_HOURLY_COLUMNS: tuple[str, ...] = (
    "hourly_temperature_2m",
    "hourly_et0_fao_evapotranspiration",
    "hourly_rain",
    "hourly_snowfall",
    "hourly_snow_depth",
    "hourly_dew_point_2m",
    "hourly_relative_humidity_2m",
    "hourly_weather_code",
    "hourly_cloud_cover",
    "hourly_wind_speed_10m",
    "hourly_soil_temperature_0_to_7cm",
    "hourly_soil_moisture_0_to_7cm",
    "hourly_soil_moisture_7_to_28cm",
    "hourly_soil_temperature_7_to_28cm",
    "hourly_soil_moisture_28_to_100cm",
    "hourly_soil_moisture_100_to_255cm",
    "hourly_soil_temperature_28_to_100cm",
    "hourly_soil_temperature_100_to_255cm",
)
OBSERVED_MULTISCALE_LEAD_BASE_COLUMNS: tuple[str, ...] = (
    "pegel_wert",
    *OBSERVED_WEATHER_HOURLY_COLUMNS,
)
OBSERVED_MULTISCALE_LEAD_FEATURE_COLUMNS: tuple[str, ...] = tuple(
    f"{column}_lead_{lead_hours}h"
    for column in OBSERVED_MULTISCALE_LEAD_BASE_COLUMNS
    for lead_hours in OBSERVED_MULTISCALE_LEAD_HOURS
)
NO_PEGEL_BASELINE_EXCLUDED_FEATURE_COLUMNS: tuple[str, ...] = (
    "nearest_station_number",
    "distance_to_station_km",
    "pegel_wert",
    "pegel_wert_24h_avg",
    "pegel_wert_station_causal_zscore",
    "pegel_wert_lag_1h",
    "pegel_wert_lag_24h",
    "pegel_wert_lag_7d",
    "pegel_wert_avg_prev_24h",
    "pegel_wert_min_prev_24h",
    "pegel_wert_max_prev_24h",
    "pegel_wert_stddev_prev_24h",
    "pegel_wert_avg_prev_7d",
    "pegel_wert_stddev_prev_7d",
    "pegel_wert_delta_prev_1h",
    "pegel_wert_delta_prev_24h",
    "pegel_wert_delta_prev_72h",
    "pegel_wert_avg_next_24h",
    "pegel_wert_min_next_24h",
    "pegel_wert_max_next_24h",
    "pegel_wert_stddev_next_24h",
    "pegel_wert_avg_next_7d",
    "pegel_wert_stddev_next_7d",
    "pegel_wert_delta_next_1h",
    *(f"pegel_wert_lead_{lead_hours}h" for lead_hours in OBSERVED_MULTISCALE_LEAD_HOURS),
)

SMARD_FEATURE_COLUMNS: tuple[str, ...] = (
    "smard_generation_mw",
    "smard_generation_mw_lag_1h",
    "smard_generation_mw_lag_24h",
    "smard_generation_mw_lag_7d",
    "smard_generation_mw_avg_prev_24h",
    "smard_generation_mw_avg_prev_7d",
    "smard_generation_mw_min_prev_24h",
    "smard_generation_mw_max_prev_24h",
    "smard_generation_mw_stddev_prev_24h",
    "smard_generation_mw_delta_prev_1h",
)
SMARD_REQUIRED_NON_NULL_COLUMNS: tuple[str, ...] = SMARD_FEATURE_COLUMNS

CALENDAR_HISTORY_FEATURE_COLUMNS: tuple[str, ...] = (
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

KNOWN_AT_T_BASELINE_FEATURE_COLUMNS: tuple[str, ...] = (
    "resource_eic",
    "lat",
    "lon",
    "state",
    "nearest_station_number",
    "distance_to_station_km",
    "psr_type",
    "nominal_power_mw",
    "asset_age_years",
    "unplanned_outage",
    "pegel_wert",
    "pegel_wert_24h_avg",
    "pegel_wert_station_causal_zscore",
    "is_holiday",
    "hourly_temperature_2m",
    "hourly_et0_fao_evapotranspiration",
    "hourly_rain",
    "hourly_snowfall",
    "hourly_snow_depth",
    "hourly_dew_point_2m",
    "hourly_relative_humidity_2m",
    "hourly_weather_code",
    "hourly_cloud_cover",
    "hourly_wind_speed_10m",
    "hourly_soil_temperature_0_to_7cm",
    "hourly_soil_moisture_0_to_7cm",
    "hourly_soil_moisture_7_to_28cm",
    "hourly_soil_temperature_7_to_28cm",
    "hourly_soil_moisture_28_to_100cm",
    "hourly_soil_moisture_100_to_255cm",
    "hourly_soil_temperature_28_to_100cm",
    "hourly_soil_temperature_100_to_255cm",
    *FORECAST_WEATHER_LEAD_FEATURE_COLUMNS,
    *FORECAST_DAILY_WEATHER_FEATURE_COLUMNS,
    "actual_generation_biomass",
    "actual_generation_brown_coal",
    "actual_generation_coal_gas",
    "actual_generation_gas",
    "actual_generation_hard_coal",
    "actual_generation_oil",
    "actual_generation_geothermal",
    "actual_generation_hydro_pumped_storage",
    "actual_generation_hydro_run_of_river",
    "actual_generation_hydro_reservoir",
    "actual_generation_nuclear",
    "actual_generation_solar",
    "actual_generation_waste",
    "actual_generation_wind_offshore",
    "actual_generation_wind_onshore",
    "actual_generation_other",
    "actual_generation_other_renewable",
    "day_ahead_load_total_forecast_mw",
    "day_ahead_solar_generation_forecast_mw",
    "day_ahead_wind_offshore_generation_forecast_mw",
    "day_ahead_wind_onshore_generation_forecast_mw",
    "day_ahead_residual_load_forecast_mw",
    "day_ahead_residual_load_share",
    "week_ahead_load_forecast_min_mw",
    "week_ahead_load_forecast_max_mw",
    "week_ahead_load_forecast_midpoint_mw",
    "day_ahead_price_eur_mwh",
    "rebap_preis",
    "nrv_saldo_mw",
    "step_of_day",
    "day_of_week",
    "day_of_year",
    "week_of_year",
    "month_of_year",
    "quarter_of_year",
    "is_weekend",
    "is_winter",
    "is_summer",
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
    "doy_sin",
    "doy_cos",
    "month_sin",
    "month_cos",
    "unplanned_outage_lag_1h",
    "unplanned_outage_lag_24h",
    "unplanned_outage_lag_7d",
    "unplanned_outage_count_prev_24h",
    "unplanned_outage_count_prev_7d",
    "unplanned_outage_ratio_prev_24h",
    "unplanned_outage_ratio_prev_7d",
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
    "pegel_wert_lag_1h",
    "pegel_wert_lag_24h",
    "pegel_wert_lag_7d",
    "pegel_wert_avg_prev_24h",
    "pegel_wert_min_prev_24h",
    "pegel_wert_max_prev_24h",
    "pegel_wert_stddev_prev_24h",
    "pegel_wert_avg_prev_7d",
    "pegel_wert_stddev_prev_7d",
    "pegel_wert_delta_prev_1h",
    "pegel_wert_delta_prev_24h",
    "pegel_wert_delta_prev_72h",
    "hourly_temperature_2m_lag_1h",
    "hourly_temperature_2m_lag_24h",
    "hourly_temperature_2m_lag_7d",
    "hourly_temperature_2m_avg_prev_24h",
    "hourly_temperature_2m_min_prev_24h",
    "hourly_temperature_2m_max_prev_24h",
    "hourly_temperature_2m_stddev_prev_24h",
    "hourly_temperature_2m_avg_prev_7d",
    "hourly_temperature_2m_stddev_prev_7d",
    "hourly_temperature_2m_delta_prev_1h",
    "hourly_rain_lag_1h",
    "hourly_rain_lag_24h",
    "hourly_rain_lag_7d",
    "hourly_rain_avg_prev_24h",
    "hourly_rain_sum_prev_24h",
    "hourly_rain_max_prev_24h",
    "hourly_rain_avg_prev_7d",
    "hourly_rain_sum_prev_7d",
    "hourly_wind_speed_10m_lag_1h",
    "hourly_wind_speed_10m_lag_24h",
    "hourly_wind_speed_10m_lag_7d",
    "hourly_wind_speed_10m_avg_prev_24h",
    "hourly_wind_speed_10m_max_prev_24h",
    "hourly_wind_speed_10m_stddev_prev_24h",
    "hourly_wind_speed_10m_avg_prev_7d",
    "hourly_wind_speed_10m_stddev_prev_7d",
    "actual_generation_brown_coal_lag_1h",
    "actual_generation_brown_coal_lag_24h",
    "actual_generation_brown_coal_lag_7d",
    "actual_generation_brown_coal_avg_prev_24h",
    "actual_generation_brown_coal_avg_prev_7d",
    "actual_generation_gas_lag_1h",
    "actual_generation_gas_lag_24h",
    "actual_generation_gas_lag_7d",
    "actual_generation_gas_avg_prev_24h",
    "actual_generation_gas_avg_prev_7d",
    "actual_generation_hard_coal_lag_1h",
    "actual_generation_hard_coal_lag_24h",
    "actual_generation_hard_coal_lag_7d",
    "actual_generation_hard_coal_avg_prev_24h",
    "actual_generation_hard_coal_avg_prev_7d",
    "actual_generation_hydro_run_of_river_lag_1h",
    "actual_generation_hydro_run_of_river_lag_24h",
    "actual_generation_hydro_run_of_river_lag_7d",
    "actual_generation_hydro_run_of_river_avg_prev_24h",
    "actual_generation_hydro_run_of_river_avg_prev_7d",
    "actual_generation_hydro_reservoir_lag_1h",
    "actual_generation_hydro_reservoir_lag_24h",
    "actual_generation_hydro_reservoir_lag_7d",
    "actual_generation_hydro_reservoir_avg_prev_24h",
    "actual_generation_hydro_reservoir_avg_prev_7d",
    "actual_generation_nuclear_lag_1h",
    "actual_generation_nuclear_lag_24h",
    "actual_generation_nuclear_lag_7d",
    "actual_generation_nuclear_avg_prev_24h",
    "actual_generation_nuclear_avg_prev_7d",
    "actual_generation_solar_lag_1h",
    "actual_generation_solar_lag_24h",
    "actual_generation_solar_lag_7d",
    "actual_generation_solar_avg_prev_24h",
    "actual_generation_solar_avg_prev_7d",
    "actual_generation_wind_offshore_lag_1h",
    "actual_generation_wind_offshore_lag_24h",
    "actual_generation_wind_offshore_lag_7d",
    "actual_generation_wind_offshore_avg_prev_24h",
    "actual_generation_wind_offshore_avg_prev_7d",
    "actual_generation_wind_onshore_lag_1h",
    "actual_generation_wind_onshore_lag_24h",
    "actual_generation_wind_onshore_lag_7d",
    "actual_generation_wind_onshore_avg_prev_24h",
    "actual_generation_wind_onshore_avg_prev_7d",
    "day_ahead_load_total_forecast_mw_lag_1h",
    "day_ahead_load_total_forecast_mw_lag_24h",
    "day_ahead_load_total_forecast_mw_lag_7d",
    "day_ahead_load_total_forecast_mw_avg_prev_24h",
    "day_ahead_load_total_forecast_mw_stddev_prev_24h",
    "day_ahead_load_total_forecast_mw_avg_prev_7d",
    "day_ahead_residual_load_forecast_mw_lag_1h",
    "day_ahead_residual_load_forecast_mw_lag_24h",
    "day_ahead_residual_load_forecast_mw_lag_7d",
    "day_ahead_residual_load_forecast_mw_avg_prev_24h",
    "day_ahead_residual_load_forecast_mw_stddev_prev_24h",
    "day_ahead_residual_load_forecast_mw_avg_prev_7d",
    "week_ahead_load_forecast_midpoint_mw_lag_1h",
    "week_ahead_load_forecast_midpoint_mw_lag_24h",
    "week_ahead_load_forecast_midpoint_mw_lag_7d",
    "week_ahead_load_forecast_midpoint_mw_avg_prev_24h",
    "week_ahead_load_forecast_midpoint_mw_stddev_prev_24h",
    "week_ahead_load_forecast_midpoint_mw_avg_prev_7d",
    "day_ahead_price_eur_mwh_lag_1h",
    "day_ahead_price_eur_mwh_lag_24h",
    "day_ahead_price_eur_mwh_lag_7d",
    "day_ahead_price_eur_mwh_avg_prev_24h",
    "day_ahead_price_eur_mwh_min_prev_24h",
    "day_ahead_price_eur_mwh_max_prev_24h",
    "day_ahead_price_eur_mwh_stddev_prev_24h",
    "day_ahead_price_eur_mwh_avg_prev_7d",
    "rebap_preis_lag_1h",
    "rebap_preis_lag_24h",
    "rebap_preis_lag_7d",
    "rebap_preis_avg_prev_24h",
    "rebap_preis_stddev_prev_24h",
    "nrv_saldo_mw_lag_1h",
    "nrv_saldo_mw_lag_24h",
    "nrv_saldo_mw_lag_7d",
    "nrv_saldo_mw_avg_prev_24h",
    "nrv_saldo_mw_stddev_prev_24h",
)
KNOWN_FUTURES_ONLY_FEATURE_COLUMNS: tuple[str, ...] = (
    *OBSERVED_FULL_DAY_WEATHER_FEATURE_COLUMNS,
    "pegel_wert_avg_next_24h",
    "pegel_wert_min_next_24h",
    "pegel_wert_max_next_24h",
    "pegel_wert_stddev_next_24h",
    "pegel_wert_avg_next_7d",
    "pegel_wert_stddev_next_7d",
    "pegel_wert_delta_next_1h",
    "hourly_temperature_2m_avg_next_24h",
    "hourly_temperature_2m_min_next_24h",
    "hourly_temperature_2m_max_next_24h",
    "hourly_temperature_2m_stddev_next_24h",
    "hourly_temperature_2m_avg_next_7d",
    "hourly_temperature_2m_stddev_next_7d",
    "hourly_temperature_2m_delta_next_1h",
    "hourly_rain_avg_next_24h",
    "hourly_rain_sum_next_24h",
    "hourly_rain_max_next_24h",
    "hourly_rain_avg_next_7d",
    "hourly_rain_sum_next_7d",
    "hourly_wind_speed_10m_avg_next_24h",
    "hourly_wind_speed_10m_max_next_24h",
    "hourly_wind_speed_10m_stddev_next_24h",
    "hourly_wind_speed_10m_avg_next_7d",
    "hourly_wind_speed_10m_stddev_next_7d",
    "actual_generation_brown_coal_lead_1h",
    "actual_generation_brown_coal_lead_24h",
    "actual_generation_brown_coal_lead_7d",
    "actual_generation_brown_coal_avg_next_24h",
    "actual_generation_brown_coal_avg_next_7d",
    "actual_generation_gas_lead_1h",
    "actual_generation_gas_lead_24h",
    "actual_generation_gas_lead_7d",
    "actual_generation_gas_avg_next_24h",
    "actual_generation_gas_avg_next_7d",
    "actual_generation_hard_coal_lead_1h",
    "actual_generation_hard_coal_lead_24h",
    "actual_generation_hard_coal_lead_7d",
    "actual_generation_hard_coal_avg_next_24h",
    "actual_generation_hard_coal_avg_next_7d",
    "actual_generation_hydro_run_of_river_lead_1h",
    "actual_generation_hydro_run_of_river_lead_24h",
    "actual_generation_hydro_run_of_river_lead_7d",
    "actual_generation_hydro_run_of_river_avg_next_24h",
    "actual_generation_hydro_run_of_river_avg_next_7d",
    "actual_generation_hydro_reservoir_lead_1h",
    "actual_generation_hydro_reservoir_lead_24h",
    "actual_generation_hydro_reservoir_lead_7d",
    "actual_generation_hydro_reservoir_avg_next_24h",
    "actual_generation_hydro_reservoir_avg_next_7d",
    "actual_generation_nuclear_lead_1h",
    "actual_generation_nuclear_lead_24h",
    "actual_generation_nuclear_lead_7d",
    "actual_generation_nuclear_avg_next_24h",
    "actual_generation_nuclear_avg_next_7d",
    "actual_generation_solar_lead_1h",
    "actual_generation_solar_lead_24h",
    "actual_generation_solar_lead_7d",
    "actual_generation_solar_avg_next_24h",
    "actual_generation_solar_avg_next_7d",
    "actual_generation_wind_offshore_lead_1h",
    "actual_generation_wind_offshore_lead_24h",
    "actual_generation_wind_offshore_lead_7d",
    "actual_generation_wind_offshore_avg_next_24h",
    "actual_generation_wind_offshore_avg_next_7d",
    "actual_generation_wind_onshore_lead_1h",
    "actual_generation_wind_onshore_lead_24h",
    "actual_generation_wind_onshore_lead_7d",
    "actual_generation_wind_onshore_avg_next_24h",
    "actual_generation_wind_onshore_avg_next_7d",
    "day_ahead_load_total_forecast_mw_lead_1h",
    "day_ahead_load_total_forecast_mw_lead_24h",
    "day_ahead_load_total_forecast_mw_lead_7d",
    "day_ahead_load_total_forecast_mw_avg_next_24h",
    "day_ahead_load_total_forecast_mw_stddev_next_24h",
    "day_ahead_load_total_forecast_mw_avg_next_7d",
    "day_ahead_residual_load_forecast_mw_lead_1h",
    "day_ahead_residual_load_forecast_mw_lead_24h",
    "day_ahead_residual_load_forecast_mw_lead_7d",
    "day_ahead_residual_load_forecast_mw_avg_next_24h",
    "day_ahead_residual_load_forecast_mw_stddev_next_24h",
    "day_ahead_residual_load_forecast_mw_avg_next_7d",
    "week_ahead_load_forecast_midpoint_mw_lead_1h",
    "week_ahead_load_forecast_midpoint_mw_lead_24h",
    "week_ahead_load_forecast_midpoint_mw_lead_7d",
    "week_ahead_load_forecast_midpoint_mw_avg_next_24h",
    "week_ahead_load_forecast_midpoint_mw_stddev_next_24h",
    "week_ahead_load_forecast_midpoint_mw_avg_next_7d",
    "day_ahead_price_eur_mwh_lead_1h",
    "day_ahead_price_eur_mwh_lead_24h",
    "day_ahead_price_eur_mwh_lead_7d",
    "day_ahead_price_eur_mwh_avg_next_24h",
    "day_ahead_price_eur_mwh_min_next_24h",
    "day_ahead_price_eur_mwh_max_next_24h",
    "day_ahead_price_eur_mwh_stddev_next_24h",
    "day_ahead_price_eur_mwh_avg_next_7d",
    "rebap_preis_lead_1h",
    "rebap_preis_lead_24h",
    "rebap_preis_lead_7d",
    "rebap_preis_avg_next_24h",
    "rebap_preis_stddev_next_24h",
    "nrv_saldo_mw_lead_1h",
    "nrv_saldo_mw_lead_24h",
    "nrv_saldo_mw_lead_7d",
    "nrv_saldo_mw_avg_next_24h",
    "nrv_saldo_mw_stddev_next_24h",
    *OBSERVED_MULTISCALE_LEAD_FEATURE_COLUMNS,
)
KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS: tuple[str, ...] = (
    *KNOWN_AT_T_BASELINE_FEATURE_COLUMNS,
    *KNOWN_FUTURES_ONLY_FEATURE_COLUMNS,
)
_NO_PEGEL_BASELINE_EXCLUDED_FEATURES = frozenset(
    NO_PEGEL_BASELINE_EXCLUDED_FEATURE_COLUMNS
)
KNOWN_AT_T_NO_PEGEL_BASELINE_FEATURE_COLUMNS: tuple[str, ...] = tuple(
    column
    for column in KNOWN_AT_T_BASELINE_FEATURE_COLUMNS
    if column not in _NO_PEGEL_BASELINE_EXCLUDED_FEATURES
)
KNOWN_FUTURES_NO_PEGEL_BASELINE_FEATURE_COLUMNS: tuple[str, ...] = tuple(
    column
    for column in KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS
    if column not in _NO_PEGEL_BASELINE_EXCLUDED_FEATURES
)


@dataclass(frozen=True)
class ModelFeatureSet:
    """Exact feature and row-completeness definition for one model profile."""

    information_set: str
    model_type: str
    feature_columns: tuple[str, ...]
    required_non_null_columns: tuple[str, ...] = ()

    @property
    def requires_smard_rows(self) -> bool:
        """Return whether the profile is restricted to complete SMARD bridge rows."""

        return self.model_type in (
            MODEL_TYPE_PAIRED_BASELINE,
            MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
            MODEL_TYPE_SMARD,
        )


MODEL_FEATURE_SETS: dict[tuple[str, str], ModelFeatureSet] = {
    (INFORMATION_SET_KNOWN_AT_T, MODEL_TYPE_BASELINE): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_BASELINE,
        feature_columns=KNOWN_AT_T_BASELINE_FEATURE_COLUMNS,
    ),
    (INFORMATION_SET_KNOWN_AT_T, MODEL_TYPE_CALENDAR_HISTORY): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_CALENDAR_HISTORY,
        feature_columns=CALENDAR_HISTORY_FEATURE_COLUMNS,
    ),
    (INFORMATION_SET_KNOWN_AT_T, MODEL_TYPE_NO_PEGEL_BASELINE): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_NO_PEGEL_BASELINE,
        feature_columns=KNOWN_AT_T_NO_PEGEL_BASELINE_FEATURE_COLUMNS,
    ),
    (INFORMATION_SET_KNOWN_AT_T, MODEL_TYPE_PAIRED_BASELINE): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_PAIRED_BASELINE,
        feature_columns=KNOWN_AT_T_BASELINE_FEATURE_COLUMNS,
        required_non_null_columns=SMARD_REQUIRED_NON_NULL_COLUMNS,
    ),
    (
        INFORMATION_SET_KNOWN_AT_T,
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    ): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
        feature_columns=CALENDAR_HISTORY_FEATURE_COLUMNS,
        required_non_null_columns=SMARD_REQUIRED_NON_NULL_COLUMNS,
    ),
    (INFORMATION_SET_KNOWN_AT_T, MODEL_TYPE_SMARD): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_AT_T,
        model_type=MODEL_TYPE_SMARD,
        feature_columns=(*KNOWN_AT_T_BASELINE_FEATURE_COLUMNS, *SMARD_FEATURE_COLUMNS),
        required_non_null_columns=SMARD_REQUIRED_NON_NULL_COLUMNS,
    ),
    (INFORMATION_SET_KNOWN_FUTURES, MODEL_TYPE_BASELINE): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_FUTURES,
        model_type=MODEL_TYPE_BASELINE,
        feature_columns=KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS,
    ),
    (INFORMATION_SET_KNOWN_FUTURES, MODEL_TYPE_CALENDAR_HISTORY): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_FUTURES,
        model_type=MODEL_TYPE_CALENDAR_HISTORY,
        feature_columns=CALENDAR_HISTORY_FEATURE_COLUMNS,
    ),
    (INFORMATION_SET_KNOWN_FUTURES, MODEL_TYPE_NO_PEGEL_BASELINE): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_FUTURES,
        model_type=MODEL_TYPE_NO_PEGEL_BASELINE,
        feature_columns=KNOWN_FUTURES_NO_PEGEL_BASELINE_FEATURE_COLUMNS,
    ),
    (INFORMATION_SET_KNOWN_FUTURES, MODEL_TYPE_PAIRED_BASELINE): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_FUTURES,
        model_type=MODEL_TYPE_PAIRED_BASELINE,
        feature_columns=KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS,
        required_non_null_columns=SMARD_REQUIRED_NON_NULL_COLUMNS,
    ),
    (
        INFORMATION_SET_KNOWN_FUTURES,
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    ): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_FUTURES,
        model_type=MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
        feature_columns=CALENDAR_HISTORY_FEATURE_COLUMNS,
        required_non_null_columns=SMARD_REQUIRED_NON_NULL_COLUMNS,
    ),
    (INFORMATION_SET_KNOWN_FUTURES, MODEL_TYPE_SMARD): ModelFeatureSet(
        information_set=INFORMATION_SET_KNOWN_FUTURES,
        model_type=MODEL_TYPE_SMARD,
        feature_columns=(
            *KNOWN_FUTURES_BASELINE_FEATURE_COLUMNS,
            *SMARD_FEATURE_COLUMNS,
        ),
        required_non_null_columns=SMARD_REQUIRED_NON_NULL_COLUMNS,
    ),
}


def get_model_feature_set(information_set: str, model_type: str) -> ModelFeatureSet:
    """Return the fixed feature definition for an information set and model type."""

    try:
        return MODEL_FEATURE_SETS[(information_set, model_type)]
    except KeyError as exc:
        valid = ", ".join(
            f"{known_information_set}/{known_model_type}"
            for known_information_set, known_model_type in MODEL_FEATURE_SETS
        )
        raise ValueError(
            f"Unsupported model feature profile '{information_set}/{model_type}'; "
            f"expected one of: {valid}."
        ) from exc


def excluded_feature_columns_for_header(
    columns: Iterable[str],
    *,
    information_set: str,
    model_type: str,
) -> tuple[str, ...]:
    """Validate a source schema and exclude columns outside the fixed feature set."""

    header = tuple(str(column) for column in columns)
    profile = get_model_feature_set(information_set, model_type)
    missing = tuple(
        column for column in profile.feature_columns if column not in header
    )
    if missing:
        preview = ", ".join(missing[:10])
        suffix = "" if len(missing) <= 10 else f" (+{len(missing) - 10} more)"
        raise RuntimeError(
            f"Model Parquet is missing {len(missing)} fixed {information_set}/{model_type} "
            f"feature columns: {preview}{suffix}. Rebuild and export the model views."
        )
    allowed = set(profile.feature_columns)
    return tuple(column for column in header if column not in allowed)
