"""Schema constants for synthetic Open-Meteo historical forecasts."""

from __future__ import annotations

OPEN_METEO_KEY_COLUMNS: tuple[str, ...] = (
    "resource_eic",
    "date",
    "timestamp",
)

OPEN_METEO_WEATHER_COLUMNS: tuple[str, ...] = (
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
    "daily_weather_code",
    "daily_temperature_2m_mean",
    "daily_temperature_2m_max",
    "daily_temperature_2m_min",
    "daily_sunshine_duration",
    "daily_sunrise",
    "daily_sunset",
    "daily_precipitation_sum",
    "daily_rain_sum",
    "daily_snowfall_sum",
    "daily_shortwave_radiation_sum",
    "daily_et0_fao_evapotranspiration",
    "daily_wind_speed_10m_max",
)

OPEN_METEO_TABLE_COLUMNS: tuple[str, ...] = (
    *OPEN_METEO_KEY_COLUMNS,
    *OPEN_METEO_WEATHER_COLUMNS,
)

OPEN_METEO_TABLE_COLUMN_TYPES: dict[str, str] = {
    "resource_eic": "VARCHAR(50)",
    "date": "DATE",
    "timestamp": "TIMESTAMPTZ",
    "hourly_weather_code": "INT",
    "daily_weather_code": "INT",
    "daily_sunrise": "BIGINT",
    "daily_sunset": "BIGINT",
}

for _weather_column in OPEN_METEO_WEATHER_COLUMNS:
    OPEN_METEO_TABLE_COLUMN_TYPES.setdefault(_weather_column, "DOUBLE PRECISION")

INTEGER_WEATHER_COLUMNS: tuple[str, ...] = (
    "hourly_weather_code",
    "daily_weather_code",
    "daily_sunrise",
    "daily_sunset",
)

CATEGORICAL_WEATHER_COLUMNS: tuple[str, ...] = (
    "hourly_weather_code",
    "daily_weather_code",
)

DATABASE_DERIVED_WEATHER_COLUMNS: tuple[str, ...] = (
    "daily_temperature_2m_mean",
    "daily_temperature_2m_max",
    "daily_temperature_2m_min",
    "daily_precipitation_sum",
    "daily_rain_sum",
    "daily_snowfall_sum",
    "daily_et0_fao_evapotranspiration",
    "daily_wind_speed_10m_max",
)

NON_REGRESSION_WEATHER_COLUMNS: tuple[str, ...] = (
    *INTEGER_WEATHER_COLUMNS,
    *DATABASE_DERIVED_WEATHER_COLUMNS,
)

MODELLED_WEATHER_COLUMNS: tuple[str, ...] = tuple(
    column
    for column in OPEN_METEO_WEATHER_COLUMNS
    if column not in NON_REGRESSION_WEATHER_COLUMNS
)

ERROR_TARGET_COLUMNS: tuple[str, ...] = tuple(
    f"{column}_error"
    for column in MODELLED_WEATHER_COLUMNS
)

CATEGORICAL_TARGET_COLUMNS: tuple[str, ...] = tuple(
    f"forecast_{column}"
    for column in CATEGORICAL_WEATHER_COLUMNS
)

MODEL_TARGET_COLUMNS: tuple[str, ...] = (
    *ERROR_TARGET_COLUMNS,
    *CATEGORICAL_TARGET_COLUMNS,
)

DAILY_MODEL_TARGET_COLUMNS: tuple[str, ...] = (
    "daily_sunshine_duration_error",
    "daily_shortwave_radiation_sum_error",
    "forecast_daily_weather_code",
)

VALID_ERROR_TARGET_COLUMNS: tuple[str, ...] = tuple(
    f"{column}_error"
    for column in OPEN_METEO_WEATHER_COLUMNS
)
