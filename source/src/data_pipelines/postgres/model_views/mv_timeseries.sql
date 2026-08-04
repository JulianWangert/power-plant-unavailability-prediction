-- Model-ready materialized base view.
-- PostgreSQL materialized views must be dropped before recreation.
-- CASCADE is omitted so dependent views fail visibly instead of being dropped.
-- Run mv_smard_generation_by_resource_hour.sql and
-- v_timeseries_history_warmup.sql first.

-- BEGIN POPULATED-ONLY VALIDATION
DO $$
DECLARE
    invalid_archived_daily_group_count bigint;
    invalid_synthetic_daily_group_count bigint;
BEGIN
    SELECT count(*)::bigint
    INTO invalid_archived_daily_group_count
    FROM (
        SELECT archived.resource_eic,
               archived.date
        FROM open_meteo.historical_weather_forecast archived
        GROUP BY archived.resource_eic, archived.date
        HAVING bool_or(
                   archived.date IS DISTINCT FROM
                   (archived."timestamp" AT TIME ZONE 'Europe/Berlin')::date
               )
            OR count(archived.daily_weather_code) <> count(*)
            OR count(DISTINCT ROW(
                archived.daily_weather_code,
                archived.daily_temperature_2m_mean,
                archived.daily_temperature_2m_max,
                archived.daily_temperature_2m_min,
                archived.daily_sunshine_duration,
                archived.daily_sunrise,
                archived.daily_sunset,
                archived.daily_precipitation_sum,
                archived.daily_rain_sum,
                archived.daily_snowfall_sum,
                archived.daily_shortwave_radiation_sum,
                archived.daily_et0_fao_evapotranspiration,
                archived.daily_wind_speed_10m_max
            )) <> 1
    ) invalid_archived_daily_groups;

    SELECT count(*)::bigint
    INTO invalid_synthetic_daily_group_count
    FROM (
        SELECT synth.resource_eic,
               synth.date
        FROM open_meteo.historical_weather_forecast_synth synth
        GROUP BY synth.resource_eic, synth.date
        HAVING bool_or(
                   synth.date IS DISTINCT FROM
                   (synth."timestamp" AT TIME ZONE 'Europe/Berlin')::date
               )
            OR count(synth.daily_weather_code) <> count(*)
            OR count(DISTINCT ROW(
                synth.daily_weather_code,
                synth.daily_sunshine_duration,
                synth.daily_shortwave_radiation_sum
            )) <> 1
    ) invalid_daily_groups;

    IF invalid_archived_daily_group_count > 0
       OR invalid_synthetic_daily_group_count > 0
    THEN
        RAISE EXCEPTION
            'Open-Meteo forecast sources violate the daily resource-date contract: archived=% group(s), synthetic=% group(s). Repair archived rows or re-run daily-grain inference before rebuilding analytics.timeseries.',
            invalid_archived_daily_group_count,
            invalid_synthetic_daily_group_count;
    END IF;
END
$$;
-- END POPULATED-ONLY VALIDATION

DROP MATERIALIZED VIEW IF EXISTS analytics.timeseries;

CREATE MATERIALIZED VIEW analytics.timeseries
TABLESPACE pg_default
AS WITH timeseries_with_meta_data_hourly_source AS MATERIALIZED (
         WITH synthetic_weather_sanitized AS MATERIALIZED (
                 SELECT w_1.resource_eic::text AS resource_eic,
                    w_1.date,
                    w_1."timestamp",
                    w_1.hourly_temperature_2m,
                    CASE WHEN w_1.hourly_et0_fao_evapotranspiration IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_et0_fao_evapotranspiration, 0::double precision) END AS hourly_et0_fao_evapotranspiration,
                    CASE WHEN w_1.hourly_rain IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_rain, 0::double precision) END AS hourly_rain,
                    CASE WHEN w_1.hourly_snowfall IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_snowfall, 0::double precision) END AS hourly_snowfall,
                    CASE WHEN w_1.hourly_snow_depth IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_snow_depth, 0::double precision) END AS hourly_snow_depth,
                    w_1.hourly_dew_point_2m,
                    CASE WHEN w_1.hourly_relative_humidity_2m IS NULL THEN NULL::double precision ELSE LEAST(GREATEST(w_1.hourly_relative_humidity_2m, 0::double precision), 100::double precision) END AS hourly_relative_humidity_2m,
                    w_1.hourly_weather_code,
                    CASE WHEN w_1.hourly_cloud_cover IS NULL THEN NULL::double precision ELSE LEAST(GREATEST(w_1.hourly_cloud_cover, 0::double precision), 100::double precision) END AS hourly_cloud_cover,
                    CASE WHEN w_1.hourly_wind_speed_10m IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_wind_speed_10m, 0::double precision) END AS hourly_wind_speed_10m,
                    w_1.hourly_soil_temperature_0_to_7cm,
                    CASE WHEN w_1.hourly_soil_moisture_0_to_7cm IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_soil_moisture_0_to_7cm, 0::double precision) END AS hourly_soil_moisture_0_to_7cm,
                    CASE WHEN w_1.hourly_soil_moisture_7_to_28cm IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_soil_moisture_7_to_28cm, 0::double precision) END AS hourly_soil_moisture_7_to_28cm,
                    w_1.hourly_soil_temperature_7_to_28cm,
                    CASE WHEN w_1.hourly_soil_moisture_28_to_100cm IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_soil_moisture_28_to_100cm, 0::double precision) END AS hourly_soil_moisture_28_to_100cm,
                    CASE WHEN w_1.hourly_soil_moisture_100_to_255cm IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_soil_moisture_100_to_255cm, 0::double precision) END AS hourly_soil_moisture_100_to_255cm,
                    w_1.hourly_soil_temperature_28_to_100cm,
                    w_1.hourly_soil_temperature_100_to_255cm,
                    w_1.daily_weather_code AS daily_weather_code,
                    w_1.daily_temperature_2m_mean AS daily_temperature_2m_mean,
                    w_1.daily_temperature_2m_max AS daily_temperature_2m_max,
                    w_1.daily_temperature_2m_min AS daily_temperature_2m_min,
                    GREATEST(COALESCE(w_1.daily_sunshine_duration, 0::double precision), 0::double precision) AS daily_sunshine_duration,
                    w_1.daily_sunrise AS daily_sunrise,
                    w_1.daily_sunset AS daily_sunset,
                    GREATEST(COALESCE(w_1.daily_precipitation_sum, 0::double precision), 0::double precision) AS daily_precipitation_sum,
                    GREATEST(COALESCE(w_1.daily_rain_sum, 0::double precision), 0::double precision) AS daily_rain_sum,
                    GREATEST(COALESCE(w_1.daily_snowfall_sum, 0::double precision), 0::double precision) AS daily_snowfall_sum,
                    GREATEST(COALESCE(w_1.daily_shortwave_radiation_sum, 0::double precision), 0::double precision) AS daily_shortwave_radiation_sum,
                    GREATEST(COALESCE(w_1.daily_et0_fao_evapotranspiration, 0::double precision), 0::double precision) AS daily_et0_fao_evapotranspiration,
                    GREATEST(COALESCE(w_1.daily_wind_speed_10m_max, 0::double precision), 0::double precision) AS daily_wind_speed_10m_max
                   FROM open_meteo.historical_weather_forecast_synth w_1
                ), synthetic_weather_prepared AS MATERIALIZED (
                 SELECT synthetic_weather_sanitized.resource_eic,
                    synthetic_weather_sanitized.date,
                    synthetic_weather_sanitized."timestamp",
                    synthetic_weather_sanitized.hourly_temperature_2m,
                    synthetic_weather_sanitized.hourly_et0_fao_evapotranspiration,
                    synthetic_weather_sanitized.hourly_rain,
                    synthetic_weather_sanitized.hourly_snowfall,
                    synthetic_weather_sanitized.hourly_snow_depth,
                    synthetic_weather_sanitized.hourly_dew_point_2m,
                    synthetic_weather_sanitized.hourly_relative_humidity_2m,
                    synthetic_weather_sanitized.hourly_weather_code,
                    synthetic_weather_sanitized.hourly_cloud_cover,
                    synthetic_weather_sanitized.hourly_wind_speed_10m,
                    synthetic_weather_sanitized.hourly_soil_temperature_0_to_7cm,
                    synthetic_weather_sanitized.hourly_soil_moisture_0_to_7cm,
                    synthetic_weather_sanitized.hourly_soil_moisture_7_to_28cm,
                    synthetic_weather_sanitized.hourly_soil_temperature_7_to_28cm,
                    synthetic_weather_sanitized.hourly_soil_moisture_28_to_100cm,
                    synthetic_weather_sanitized.hourly_soil_moisture_100_to_255cm,
                    synthetic_weather_sanitized.hourly_soil_temperature_28_to_100cm,
                    synthetic_weather_sanitized.hourly_soil_temperature_100_to_255cm,
                    synthetic_weather_sanitized.daily_weather_code,
                    avg(synthetic_weather_sanitized.hourly_temperature_2m) OVER synthetic_day AS daily_temperature_2m_mean,
                    max(synthetic_weather_sanitized.hourly_temperature_2m) OVER synthetic_day AS daily_temperature_2m_max,
                    min(synthetic_weather_sanitized.hourly_temperature_2m) OVER synthetic_day AS daily_temperature_2m_min,
                    synthetic_weather_sanitized.daily_sunshine_duration,
                    min(synthetic_weather_sanitized.daily_sunrise) OVER synthetic_day AS daily_sunrise,
                    max(synthetic_weather_sanitized.daily_sunset) OVER synthetic_day AS daily_sunset,
                    sum(COALESCE(synthetic_weather_sanitized.hourly_rain, 0::double precision) + COALESCE(synthetic_weather_sanitized.hourly_snowfall, 0::double precision)) OVER synthetic_day AS daily_precipitation_sum,
                    sum(COALESCE(synthetic_weather_sanitized.hourly_rain, 0::double precision)) OVER synthetic_day AS daily_rain_sum,
                    sum(COALESCE(synthetic_weather_sanitized.hourly_snowfall, 0::double precision)) OVER synthetic_day AS daily_snowfall_sum,
                    synthetic_weather_sanitized.daily_shortwave_radiation_sum,
                    sum(COALESCE(synthetic_weather_sanitized.hourly_et0_fao_evapotranspiration, 0::double precision)) OVER synthetic_day AS daily_et0_fao_evapotranspiration,
                    max(synthetic_weather_sanitized.hourly_wind_speed_10m) OVER synthetic_day AS daily_wind_speed_10m_max
                   FROM synthetic_weather_sanitized
                  WINDOW synthetic_day AS (PARTITION BY synthetic_weather_sanitized.resource_eic, synthetic_weather_sanitized.date)
                ), weather_forecast_union AS MATERIALIZED (
                 SELECT 1 AS source_priority,
                    w_1.resource_eic::text AS resource_eic,
                    w_1.date AS local_date,
                    w_1."timestamp",
                    w_1.hourly_temperature_2m,
                    w_1.hourly_et0_fao_evapotranspiration,
                    w_1.hourly_rain,
                    w_1.hourly_snowfall,
                    w_1.hourly_snow_depth,
                    w_1.hourly_dew_point_2m,
                    w_1.hourly_relative_humidity_2m,
                    w_1.hourly_weather_code,
                    w_1.hourly_cloud_cover,
                    w_1.hourly_wind_speed_10m,
                    w_1.hourly_soil_temperature_0_to_7cm,
                    w_1.hourly_soil_moisture_0_to_7cm,
                    w_1.hourly_soil_moisture_7_to_28cm,
                    w_1.hourly_soil_temperature_7_to_28cm,
                    w_1.hourly_soil_moisture_28_to_100cm,
                    w_1.hourly_soil_moisture_100_to_255cm,
                    w_1.hourly_soil_temperature_28_to_100cm,
                    w_1.hourly_soil_temperature_100_to_255cm,
                    w_1.daily_weather_code,
                    w_1.daily_temperature_2m_mean,
                    w_1.daily_temperature_2m_max,
                    w_1.daily_temperature_2m_min,
                    w_1.daily_sunshine_duration,
                    w_1.daily_sunrise,
                    w_1.daily_sunset,
                    w_1.daily_precipitation_sum,
                    w_1.daily_rain_sum,
                    w_1.daily_snowfall_sum,
                    w_1.daily_shortwave_radiation_sum,
                    w_1.daily_et0_fao_evapotranspiration,
                    w_1.daily_wind_speed_10m_max
                   FROM open_meteo.historical_weather_forecast w_1
                UNION ALL
                 SELECT 2 AS source_priority,
                    w_1.resource_eic,
                    w_1.date AS local_date,
                    w_1."timestamp",
                    w_1.hourly_temperature_2m,
                    w_1.hourly_et0_fao_evapotranspiration,
                    w_1.hourly_rain,
                    w_1.hourly_snowfall,
                    w_1.hourly_snow_depth,
                    w_1.hourly_dew_point_2m,
                    w_1.hourly_relative_humidity_2m,
                    w_1.hourly_weather_code,
                    w_1.hourly_cloud_cover,
                    w_1.hourly_wind_speed_10m,
                    w_1.hourly_soil_temperature_0_to_7cm,
                    w_1.hourly_soil_moisture_0_to_7cm,
                    w_1.hourly_soil_moisture_7_to_28cm,
                    w_1.hourly_soil_temperature_7_to_28cm,
                    w_1.hourly_soil_moisture_28_to_100cm,
                    w_1.hourly_soil_moisture_100_to_255cm,
                    w_1.hourly_soil_temperature_28_to_100cm,
                    w_1.hourly_soil_temperature_100_to_255cm,
                    w_1.daily_weather_code,
                    w_1.daily_temperature_2m_mean,
                    w_1.daily_temperature_2m_max,
                    w_1.daily_temperature_2m_min,
                    w_1.daily_sunshine_duration,
                    w_1.daily_sunrise,
                    w_1.daily_sunset,
                    w_1.daily_precipitation_sum,
                    w_1.daily_rain_sum,
                    w_1.daily_snowfall_sum,
                    w_1.daily_shortwave_radiation_sum,
                    w_1.daily_et0_fao_evapotranspiration,
                    w_1.daily_wind_speed_10m_max
                   FROM synthetic_weather_prepared w_1
                ), weather_forecast_daily AS MATERIALIZED (
                 SELECT DISTINCT ON (
                        weather_forecast_union.resource_eic,
                        weather_forecast_union.local_date
                    )
                    weather_forecast_union.resource_eic,
                    weather_forecast_union.local_date,
                    weather_forecast_union.daily_weather_code,
                    weather_forecast_union.daily_temperature_2m_mean,
                    weather_forecast_union.daily_temperature_2m_max,
                    weather_forecast_union.daily_temperature_2m_min,
                    weather_forecast_union.daily_sunshine_duration,
                    weather_forecast_union.daily_sunrise,
                    weather_forecast_union.daily_sunset,
                    weather_forecast_union.daily_precipitation_sum,
                    weather_forecast_union.daily_rain_sum,
                    weather_forecast_union.daily_snowfall_sum,
                    weather_forecast_union.daily_shortwave_radiation_sum,
                    weather_forecast_union.daily_et0_fao_evapotranspiration,
                    weather_forecast_union.daily_wind_speed_10m_max
                   FROM weather_forecast_union
                  ORDER BY
                    weather_forecast_union.resource_eic,
                    weather_forecast_union.local_date,
                    weather_forecast_union.source_priority,
                    weather_forecast_union."timestamp"
                ), weather_forecast_hourly AS MATERIALIZED (
                 SELECT DISTINCT ON (weather_forecast_union.resource_eic, weather_forecast_union."timestamp") weather_forecast_union.resource_eic,
                    weather_forecast_union."timestamp",
                    weather_forecast_union.hourly_temperature_2m,
                    weather_forecast_union.hourly_et0_fao_evapotranspiration,
                    weather_forecast_union.hourly_rain,
                    weather_forecast_union.hourly_snowfall,
                    weather_forecast_union.hourly_snow_depth,
                    weather_forecast_union.hourly_dew_point_2m,
                    weather_forecast_union.hourly_relative_humidity_2m,
                    weather_forecast_union.hourly_weather_code,
                    weather_forecast_union.hourly_cloud_cover,
                    weather_forecast_union.hourly_wind_speed_10m,
                    weather_forecast_union.hourly_soil_temperature_0_to_7cm,
                    weather_forecast_union.hourly_soil_moisture_0_to_7cm,
                    weather_forecast_union.hourly_soil_moisture_7_to_28cm,
                    weather_forecast_union.hourly_soil_temperature_7_to_28cm,
                    weather_forecast_union.hourly_soil_moisture_28_to_100cm,
                    weather_forecast_union.hourly_soil_moisture_100_to_255cm,
                    weather_forecast_union.hourly_soil_temperature_28_to_100cm,
                    weather_forecast_union.hourly_soil_temperature_100_to_255cm,
                    weather_forecast_daily.daily_weather_code,
                    weather_forecast_daily.daily_temperature_2m_mean,
                    weather_forecast_daily.daily_temperature_2m_max,
                    weather_forecast_daily.daily_temperature_2m_min,
                    weather_forecast_daily.daily_sunshine_duration,
                    weather_forecast_daily.daily_sunrise,
                    weather_forecast_daily.daily_sunset,
                    weather_forecast_daily.daily_precipitation_sum,
                    weather_forecast_daily.daily_rain_sum,
                    weather_forecast_daily.daily_snowfall_sum,
                    weather_forecast_daily.daily_shortwave_radiation_sum,
                    weather_forecast_daily.daily_et0_fao_evapotranspiration,
                    weather_forecast_daily.daily_wind_speed_10m_max
                   FROM weather_forecast_union
                     JOIN weather_forecast_daily
                       ON weather_forecast_daily.resource_eic = weather_forecast_union.resource_eic
                      AND weather_forecast_daily.local_date = weather_forecast_union.local_date
                  ORDER BY weather_forecast_union.resource_eic, weather_forecast_union."timestamp", weather_forecast_union.source_priority
                ), real_weather_hourly AS MATERIALIZED (
                 SELECT DISTINCT ON (w_1.resource_eic::text, w_1."timestamp") w_1.resource_eic::text AS resource_eic,
                    w_1."timestamp",
                    w_1.hourly_temperature_2m,
                    CASE WHEN w_1.hourly_et0_fao_evapotranspiration IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_et0_fao_evapotranspiration, 0::double precision) END AS hourly_et0_fao_evapotranspiration,
                    CASE WHEN w_1.hourly_rain IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_rain, 0::double precision) END AS hourly_rain,
                    CASE WHEN w_1.hourly_snowfall IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_snowfall, 0::double precision) END AS hourly_snowfall,
                    CASE WHEN w_1.hourly_snow_depth IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_snow_depth, 0::double precision) END AS hourly_snow_depth,
                    w_1.hourly_dew_point_2m,
                    CASE WHEN w_1.hourly_relative_humidity_2m IS NULL THEN NULL::double precision ELSE LEAST(GREATEST(w_1.hourly_relative_humidity_2m, 0::double precision), 100::double precision) END AS hourly_relative_humidity_2m,
                    w_1.hourly_weather_code,
                    CASE WHEN w_1.hourly_cloud_cover IS NULL THEN NULL::double precision ELSE LEAST(GREATEST(w_1.hourly_cloud_cover, 0::double precision), 100::double precision) END AS hourly_cloud_cover,
                    CASE WHEN w_1.hourly_wind_speed_10m IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_wind_speed_10m, 0::double precision) END AS hourly_wind_speed_10m,
                    w_1.hourly_soil_temperature_0_to_7cm,
                    CASE WHEN w_1.hourly_soil_moisture_0_to_7cm IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_soil_moisture_0_to_7cm, 0::double precision) END AS hourly_soil_moisture_0_to_7cm,
                    CASE WHEN w_1.hourly_soil_moisture_7_to_28cm IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_soil_moisture_7_to_28cm, 0::double precision) END AS hourly_soil_moisture_7_to_28cm,
                    w_1.hourly_soil_temperature_7_to_28cm,
                    CASE WHEN w_1.hourly_soil_moisture_28_to_100cm IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_soil_moisture_28_to_100cm, 0::double precision) END AS hourly_soil_moisture_28_to_100cm,
                    CASE WHEN w_1.hourly_soil_moisture_100_to_255cm IS NULL THEN NULL::double precision ELSE GREATEST(w_1.hourly_soil_moisture_100_to_255cm, 0::double precision) END AS hourly_soil_moisture_100_to_255cm,
                    w_1.hourly_soil_temperature_28_to_100cm,
                    w_1.hourly_soil_temperature_100_to_255cm,
                    w_1.daily_weather_code AS daily_weather_code,
                    w_1.daily_temperature_2m_mean AS daily_temperature_2m_mean,
                    w_1.daily_temperature_2m_max AS daily_temperature_2m_max,
                    w_1.daily_temperature_2m_min AS daily_temperature_2m_min,
                    CASE WHEN w_1.daily_sunshine_duration IS NULL THEN NULL::double precision ELSE GREATEST(w_1.daily_sunshine_duration, 0::double precision) END AS daily_sunshine_duration,
                    w_1.daily_sunrise AS daily_sunrise,
                    w_1.daily_sunset AS daily_sunset,
                    CASE WHEN w_1.daily_precipitation_sum IS NULL THEN NULL::double precision ELSE GREATEST(w_1.daily_precipitation_sum, 0::double precision) END AS daily_precipitation_sum,
                    CASE WHEN w_1.daily_rain_sum IS NULL THEN NULL::double precision ELSE GREATEST(w_1.daily_rain_sum, 0::double precision) END AS daily_rain_sum,
                    CASE WHEN w_1.daily_snowfall_sum IS NULL THEN NULL::double precision ELSE GREATEST(w_1.daily_snowfall_sum, 0::double precision) END AS daily_snowfall_sum,
                    CASE WHEN w_1.daily_shortwave_radiation_sum IS NULL THEN NULL::double precision ELSE GREATEST(w_1.daily_shortwave_radiation_sum, 0::double precision) END AS daily_shortwave_radiation_sum,
                    CASE WHEN w_1.daily_et0_fao_evapotranspiration IS NULL THEN NULL::double precision ELSE GREATEST(w_1.daily_et0_fao_evapotranspiration, 0::double precision) END AS daily_et0_fao_evapotranspiration,
                    CASE WHEN w_1.daily_wind_speed_10m_max IS NULL THEN NULL::double precision ELSE GREATEST(w_1.daily_wind_speed_10m_max, 0::double precision) END AS daily_wind_speed_10m_max
                   FROM open_meteo.historical_weather w_1
                  WHERE w_1."timestamp" = date_trunc('hour'::text, w_1."timestamp", 'UTC'::text)
                  ORDER BY w_1.resource_eic::text, w_1."timestamp"
                ), panel_hours AS MATERIALIZED (
                 SELECT warmup.resource_eic,
                    warmup."timestamp",
                    true AS is_history_warmup_hour,
                    false AS is_observed_study_hour
                   FROM analytics.timeseries_history_warmup warmup
                UNION ALL
                 SELECT observed.resource_eic,
                    observed."timestamp",
                    false AS is_history_warmup_hour,
                    true AS is_observed_study_hour
                   FROM real_weather_hourly observed
                  WHERE observed."timestamp" >= TIMESTAMPTZ '2016-01-01 00:00:00+01'
                    AND observed."timestamp" < TIMESTAMPTZ '2026-01-01 00:00:00+01'
                ), pegel_station_scope AS MATERIALIZED (
                 SELECT DISTINCT
                    geo.nearest_station_number::text AS pegel_nr
                   FROM geo.evaluable_power_plant_gauge_station_matches geo
                  WHERE geo.nearest_station_number IS NOT NULL
                ), pegel_hourly AS MATERIALIZED (
                 SELECT DISTINCT ON ((p.pegel_nr::text), p."timestamp") p.pegel_nr::text AS nearest_station_number,
                    p."timestamp",
                    CASE
                        WHEN p.status = 'original'::text THEN p.value
                        ELSE NULL::numeric
                    END AS pegel_wert,
                    p.value AS pegel_wert_including_interpolation,
                    p.status AS pegel_wert_status
                   FROM pegel_online.water_level_history_interpolated_15_min p
                     JOIN pegel_station_scope scope
                       ON scope.pegel_nr = p.pegel_nr::text
                  WHERE p."timestamp" = date_trunc('hour'::text, p."timestamp", 'UTC'::text)
                  ORDER BY (p.pegel_nr::text), p."timestamp"
                ), outage_hour_source AS MATERIALIZED (
                 -- Interval-valued sources use the canonical hour-end stamp:
                 -- source slices in [t-1h, t) are represented by model hour t.
                 SELECT u.resource_eic,
                    date_trunc('hour'::text, u."timestamp", 'UTC'::text)
                        + INTERVAL '1 hour' AS "timestamp",
                    u."timestamp" AS source_timestamp,
                    u.created_at,
                    u.business_type,
                    u.nominal_power_mw,
                    u.available_mw
                   FROM entsoe.unavailability_timeseries_cleaned u
                UNION ALL
                 -- Initialize the first panel key from events active at the
                 -- exact boundary instant.  Reading the expanded quarter
                 -- bucket here would also include an event that starts later
                 -- within [00:00,00:15), which is not the boundary state.
                 -- This exact state is left-censored support, never a start.
                 SELECT u.resource_eic,
                    TIMESTAMPTZ '2015-01-01 00:00:00+01' AS "timestamp",
                    u.period_start AS source_timestamp,
                    u.created_at,
                    u.business_type,
                    u.nominal_power_mw,
                    u.available_mw
                   FROM entsoe.unavailability_latest u
                  WHERE u.period_start <= TIMESTAMPTZ '2015-01-01 00:00:00+01'
                    AND u.period_end > TIMESTAMPTZ '2015-01-01 00:00:00+01'
                ), outage_hour_candidates AS MATERIALIZED (
                 SELECT outage_hour_source.resource_eic,
                    outage_hour_source."timestamp",
                    outage_hour_source.source_timestamp,
                    outage_hour_source.created_at,
                    outage_hour_source.business_type,
                    outage_hour_source.nominal_power_mw,
                    outage_hour_source.available_mw,
                    -- Retain one reported event slice per UTC hour; this is not
                    -- an aggregation of concurrent unit-level availability.
                    -- Unplanned events outrank planned/other events, followed
                    -- by lowest available power and latest metadata/source time.
                    row_number() OVER (PARTITION BY outage_hour_source.resource_eic, outage_hour_source."timestamp" ORDER BY (
                        CASE
                            WHEN outage_hour_source.business_type = 'Unplanned outage'::text THEN 0
                            WHEN outage_hour_source.business_type = 'Planned maintenance'::text THEN 1
                            ELSE 2
                        END), outage_hour_source.available_mw, outage_hour_source.created_at DESC NULLS LAST, outage_hour_source.source_timestamp DESC) AS rn
                   FROM outage_hour_source
                ), outage_hourly AS MATERIALIZED (
                 SELECT outage_hour_candidates.resource_eic,
                    outage_hour_candidates."timestamp",
                    outage_hour_candidates.business_type = 'Unplanned outage'::text AS unplanned_outage,
                    outage_hour_candidates.business_type,
                    outage_hour_candidates.nominal_power_mw,
                    outage_hour_candidates.available_mw,
                    COALESCE(
                        outage_hour_candidates.nominal_power_mw > 0::numeric
                            AND outage_hour_candidates.available_mw >= 0::numeric
                            AND outage_hour_candidates.available_mw
                                <= outage_hour_candidates.nominal_power_mw,
                        false
                    ) AS capacity_consistent
                   FROM outage_hour_candidates
                  WHERE outage_hour_candidates.rn = 1
                ), outage_resource_lifecycle AS MATERIALIZED (
                 SELECT outage_hour_candidates.resource_eic,
                    max(outage_hour_candidates.source_timestamp) FILTER (
                        WHERE outage_hour_candidates.business_type = 'Unplanned outage'::text
                    ) AS last_entsoe_unplanned_outage_at
                   FROM outage_hour_candidates
                  GROUP BY outage_hour_candidates.resource_eic
                ), opsd_resource_lifecycle AS MATERIALIZED (
                 -- Capacity and lifecycle deliberately share the same
                 -- canonical OPSD plant/block identity. The block branch is
                 -- already constrained to one global OPSD row by the canonical
                 -- geo-resource preflight.
                 SELECT identity.resource_eic,
                    min(
                        CASE
                            WHEN NULLIF(btrim(opsd.commissioned_original), ''::text)
                                 ~ '^\d{1,2}\.\d{1,2}\.\d{4}$'::text
                            THEN to_date(
                                btrim(opsd.commissioned_original),
                                'DD.MM.YYYY'::text
                            )
                            WHEN opsd.commissioned BETWEEN 1 AND 9999
                            THEN make_date(opsd.commissioned::integer, 1, 1)
                            ELSE NULL::date
                        END
                    ) AS commissioned_on,
                    CASE
                        WHEN bool_and(
                            COALESCE(
                                opsd.shutdown BETWEEN 1 AND 9999,
                                false
                            )
                            AND COALESCE(
                                opsd.status = 'shutdown'::text,
                                false
                            )
                        )
                        THEN max(opsd.shutdown)
                        ELSE NULL::bigint
                    END AS decommissioned_year
                   FROM geo.evaluable_power_plant_gauge_station_matches AS identity
                   JOIN geo.opsd_conventional_power_plants_de AS opsd
                     ON (
                         identity.opsd_match_level = 'plant'::text
                         AND opsd.eic_code_plant = identity.opsd_match_eic
                     )
                     OR (
                         identity.opsd_match_level = 'block'::text
                         AND opsd.eic_code_block = identity.opsd_match_eic
                     )
                  GROUP BY identity.resource_eic
                ), mastr_resource_lifecycle_raw AS MATERIALIZED (
                 SELECT matches.entsoe_mrid AS resource_eic,
                    NULLIF(btrim(units."Inbetriebnahmedatum der Einheit"), ''::text) AS commissioned_text,
                    NULLIF(btrim(units."Datum der endgültigen Stilllegung"), ''::text) AS decommissioned_text
                   FROM geo.mastr_name_matches matches
                     JOIN geo.mastr_units units
                       ON units."MaStR-Nr. der Einheit" = matches.mastr_einheit_id
                  WHERE matches.accepted_by_policy = 1::numeric
                ), mastr_resource_lifecycle AS MATERIALIZED (
                 SELECT mastr_resource_lifecycle_raw.resource_eic,
                    CASE
                        WHEN mastr_resource_lifecycle_raw.commissioned_text
                             ~ '^\d{1,2}\.\d{1,2}\.\d{4}$'::text
                        THEN to_date(
                            mastr_resource_lifecycle_raw.commissioned_text,
                            'DD.MM.YYYY'::text
                        )
                        ELSE NULL::date
                    END AS commissioned_on,
                    CASE
                        WHEN mastr_resource_lifecycle_raw.decommissioned_text
                             ~ '^\d{1,2}\.\d{1,2}\.\d{4}$'::text
                        THEN to_date(
                            mastr_resource_lifecycle_raw.decommissioned_text,
                            'DD.MM.YYYY'::text
                        )
                        ELSE NULL::date
                    END AS decommissioned_on
                   FROM mastr_resource_lifecycle_raw
                ), actual_generation_quarterly AS MATERIALIZED (
                 -- Preserve missing aggregates so source gaps remain distinct
                 -- from measured zero generation. Missing consumption is zero
                 -- only when the corresponding aggregate exists.
                 SELECT ag_raw."timestamp",
                    ag_raw."Biomass_Actual Aggregated" AS biomass,
                    CASE WHEN ag_raw."Fossil Brown coal/Lignite_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Fossil Brown coal/Lignite_Actual Aggregated"
                              - COALESCE(ag_raw."Fossil Brown coal/Lignite_Actual Consumption", 0::double precision)
                    END AS brown_coal,
                    CASE WHEN ag_raw."Fossil Coal-derived gas_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Fossil Coal-derived gas_Actual Aggregated"
                              - COALESCE(ag_raw."Fossil Coal-derived gas_Actual Consumption", 0::double precision)
                    END AS coal_gas,
                    CASE WHEN ag_raw."Fossil Gas_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Fossil Gas_Actual Aggregated"
                              - COALESCE(ag_raw."Fossil Gas_Actual Consumption", 0::double precision)
                    END AS gas,
                    CASE WHEN ag_raw."Fossil Hard coal_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Fossil Hard coal_Actual Aggregated"
                              - COALESCE(ag_raw."Fossil Hard coal_Actual Consumption", 0::double precision)
                    END AS hard_coal,
                    CASE WHEN ag_raw."Fossil Oil_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Fossil Oil_Actual Aggregated"
                              - COALESCE(ag_raw."Fossil Oil_Actual Consumption", 0::double precision)
                    END AS oil,
                    ag_raw."Geothermal_Actual Aggregated" AS geothermal,
                    CASE WHEN ag_raw."Hydro Pumped Storage_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Hydro Pumped Storage_Actual Aggregated"
                              - COALESCE(ag_raw."Hydro Pumped Storage_Actual Consumption", 0::double precision)
                    END AS hydro_pumped_storage,
                    CASE WHEN ag_raw."Hydro Run-of-river and poundage_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Hydro Run-of-river and poundage_Actual Aggregated"
                              - COALESCE(ag_raw."Hydro Run-of-river and poundage_Actual Consumption", 0::double precision)
                    END AS hydro_run_of_river,
                    CASE WHEN ag_raw."Hydro Water Reservoir_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Hydro Water Reservoir_Actual Aggregated"
                              - COALESCE(ag_raw."Hydro Water Reservoir_Actual Consumption", 0::double precision)
                    END AS hydro_reservoir,
                    CASE
                        WHEN ag_raw."Nuclear_Actual Aggregated" IS NOT NULL
                        THEN ag_raw."Nuclear_Actual Aggregated"
                             - COALESCE(ag_raw."Nuclear_Actual Consumption", 0::double precision)
                        -- The raw German nuclear series ends exactly after the
                        -- final plants ceased operation on 2023-04-15.  From
                        -- the next local midnight onward its absence is a
                        -- structural zero, not an unknown measurement.
                        WHEN ag_raw."timestamp" >= TIMESTAMPTZ '2023-04-16 00:00:00+02'
                        THEN 0::double precision
                    END AS nuclear,
                    CASE WHEN ag_raw."Solar_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Solar_Actual Aggregated"
                              - COALESCE(ag_raw."Solar_Actual Consumption", 0::double precision)
                    END AS solar,
                    CASE WHEN ag_raw."Waste_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Waste_Actual Aggregated"
                              - COALESCE(ag_raw."Waste_Actual Consumption", 0::double precision)
                    END AS waste,
                    ag_raw."Wind Offshore_Actual Aggregated" AS wind_offshore,
                    CASE WHEN ag_raw."Wind Onshore_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Wind Onshore_Actual Aggregated"
                              - COALESCE(ag_raw."Wind Onshore_Actual Consumption", 0::double precision)
                    END AS wind_onshore,
                    ag_raw."Other_Actual Aggregated" AS other,
                    CASE WHEN ag_raw."Other renewable_Actual Aggregated" IS NOT NULL
                         THEN ag_raw."Other renewable_Actual Aggregated"
                              - COALESCE(ag_raw."Other renewable_Actual Consumption", 0::double precision)
                    END AS other_renewable
                   FROM entsoe.actual_generation ag_raw
                ), actual_generation_hourly AS MATERIALIZED (
                 SELECT date_trunc('hour'::text, ag_1."timestamp", 'UTC'::text)
                            + INTERVAL '1 hour' AS "timestamp",
                    CASE WHEN count(ag_1.biomass) = 4 THEN avg(ag_1.biomass) END AS actual_generation_biomass,
                    CASE WHEN count(ag_1.brown_coal) = 4 THEN avg(ag_1.brown_coal) END AS actual_generation_brown_coal,
                    CASE WHEN count(ag_1.coal_gas) = 4 THEN avg(ag_1.coal_gas) END AS actual_generation_coal_gas,
                    CASE WHEN count(ag_1.gas) = 4 THEN avg(ag_1.gas) END AS actual_generation_gas,
                    CASE WHEN count(ag_1.hard_coal) = 4 THEN avg(ag_1.hard_coal) END AS actual_generation_hard_coal,
                    CASE WHEN count(ag_1.oil) = 4 THEN avg(ag_1.oil) END AS actual_generation_oil,
                    CASE WHEN count(ag_1.geothermal) = 4 THEN avg(ag_1.geothermal) END AS actual_generation_geothermal,
                    CASE WHEN count(ag_1.hydro_pumped_storage) = 4 THEN avg(ag_1.hydro_pumped_storage) END AS actual_generation_hydro_pumped_storage,
                    CASE WHEN count(ag_1.hydro_run_of_river) = 4 THEN avg(ag_1.hydro_run_of_river) END AS actual_generation_hydro_run_of_river,
                    CASE WHEN count(ag_1.hydro_reservoir) = 4 THEN avg(ag_1.hydro_reservoir) END AS actual_generation_hydro_reservoir,
                    CASE WHEN count(ag_1.nuclear) = 4 THEN avg(ag_1.nuclear) END AS actual_generation_nuclear,
                    CASE WHEN count(ag_1.solar) = 4 THEN avg(ag_1.solar) END AS actual_generation_solar,
                    CASE WHEN count(ag_1.waste) = 4 THEN avg(ag_1.waste) END AS actual_generation_waste,
                    CASE WHEN count(ag_1.wind_offshore) = 4 THEN avg(ag_1.wind_offshore) END AS actual_generation_wind_offshore,
                    CASE WHEN count(ag_1.wind_onshore) = 4 THEN avg(ag_1.wind_onshore) END AS actual_generation_wind_onshore,
                    CASE WHEN count(ag_1.other) = 4 THEN avg(ag_1.other) END AS actual_generation_other,
                    CASE WHEN count(ag_1.other_renewable) = 4 THEN avg(ag_1.other_renewable) END AS actual_generation_other_renewable
                   FROM actual_generation_quarterly ag_1
                  GROUP BY date_trunc('hour'::text, ag_1."timestamp", 'UTC'::text)
                 HAVING count(*) = 4
                    AND count(DISTINCT ag_1."timestamp") = 4
                ), day_ahead_load_processed_hourly AS MATERIALIZED (
                 -- A01 values are known forecasts for the delivery hour [t,t+1h),
                 -- so their canonical timestamp remains the delivery-hour start t.
                 SELECT date_trunc('hour'::text, dal_1."timestamp", 'UTC'::text) AS "timestamp",
                    CASE WHEN count(dal_1.total_forecast_mw) = 4 THEN avg(dal_1.total_forecast_mw) END AS day_ahead_load_total_forecast_mw,
                    CASE WHEN count(dal_1.solar_mw) = 4 THEN avg(dal_1.solar_mw) END AS day_ahead_solar_generation_forecast_mw,
                    CASE WHEN count(dal_1.wind_offshore_mw) = 4 THEN avg(dal_1.wind_offshore_mw) END AS day_ahead_wind_offshore_generation_forecast_mw,
                    CASE WHEN count(dal_1.wind_onshore_mw) = 4 THEN avg(dal_1.wind_onshore_mw) END AS day_ahead_wind_onshore_generation_forecast_mw,
                    CASE WHEN count(dal_1.residual_load_mw) = 4 THEN avg(dal_1.residual_load_mw) END AS day_ahead_residual_load_forecast_mw
                   FROM entsoe.day_ahead_load_processed dal_1
                  GROUP BY date_trunc('hour'::text, dal_1."timestamp", 'UTC'::text)
                 HAVING count(*) = 4
                    AND count(DISTINCT dal_1."timestamp") = 4
                ), week_ahead_load_forecast_daily AS MATERIALIZED (
                 SELECT (wal_1."timestamp" AT TIME ZONE 'Europe/Berlin')::date AS forecast_date,
                    wal_1.min_forecasted_load_mw AS week_ahead_load_forecast_min_mw,
                    wal_1.max_forecasted_load_mw AS week_ahead_load_forecast_max_mw,
                    (wal_1.min_forecasted_load_mw + wal_1.max_forecasted_load_mw) / 2.0
                        AS week_ahead_load_forecast_midpoint_mw
                   FROM entsoe.week_ahead_load_forecast wal_1
                ), day_ahead_prices_hourly AS MATERIALIZED (
                 SELECT date_trunc('hour'::text, dap_1."timestamp", 'UTC'::text) AS "timestamp",
                    avg(dap_1.price_eur_mwh) AS day_ahead_price_eur_mwh
                   FROM entsoe.day_ahead_prices dap_1
                  GROUP BY date_trunc('hour'::text, dap_1."timestamp", 'UTC'::text)
                ), rebap_prices_hourly AS MATERIALIZED (
                 SELECT date_trunc('hour'::text, rebap_1."timestamp", 'UTC'::text)
                            + INTERVAL '1 hour' AS "timestamp",
                    CASE WHEN count(rebap_1.rebap_preis) = 4 THEN avg(rebap_1.rebap_preis) END AS rebap_preis,
                    CASE WHEN count(rebap_1.nrv_saldo_mw) = 4 THEN avg(rebap_1.nrv_saldo_mw) END AS nrv_saldo_mw
                   FROM market.rebap_imbalance_prices rebap_1
                  GROUP BY date_trunc('hour'::text, rebap_1."timestamp", 'UTC'::text)
                 HAVING count(*) = 4
                    AND count(DISTINCT rebap_1."timestamp") = 4
                )
         SELECT geo.resource_eic,
            COALESCE(oh.unplanned_outage, false) AS unplanned_outage,
            geo.lat,
            geo.lon,
            geo.nearest_station_number,
            geo.psr_type,
            panel."timestamp",
            COALESCE(
                mastr_lifecycle.commissioned_on,
                opsd_lifecycle.commissioned_on
            ) AS commissioned_on,
            COALESCE(
                mastr_lifecycle.decommissioned_on,
                make_date(opsd_lifecycle.decommissioned_year::integer, 12, 31)
            ) AS decommissioned_on,
            outage_lifecycle.last_entsoe_unplanned_outage_at,
            ph.pegel_wert,
            ph.pegel_wert_including_interpolation,
            ph.pegel_wert_status,
            smard.smard_generation_mw,
            smard.smard_generation_row_count,
            smard.smard_block_count,
            smard.smard_generation_quarter_count,
            smard.smard_generation_mw IS NOT NULL AS smard_generation_available,
            oh.resource_eic IS NOT NULL AS outage_event_active,
            oh.business_type AS outage_business_type,
            oh.nominal_power_mw AS outage_nominal_power_mw,
            oh.available_mw AS outage_available_power_mw,
            oh.capacity_consistent AS outage_capacity_consistent,
            CASE
                WHEN oh.capacity_consistent
                THEN oh.nominal_power_mw - oh.available_mw
                ELSE NULL::numeric
            END AS outage_unavailable_power_mw,
            CASE
                WHEN oh.capacity_consistent
                THEN oh.available_mw / oh.nominal_power_mw
                    * 100::numeric
                ELSE NULL::numeric
            END AS outage_available_power_percent,
            geo.nominal_power_mw,
            geo.nominal_power_mw_source,
            geo.nominal_power_mw_missing,
            geo.opsd_match_level,
            geo.opsd_match_eic,
            geo.state,
            geo.distance_to_station_km,
            h.holiday_name IS NOT NULL AS is_holiday,
            panel.is_history_warmup_hour,
            panel.is_observed_study_hour,
            w.hourly_temperature_2m,
            w.hourly_et0_fao_evapotranspiration,
            w.hourly_rain,
            w.hourly_snowfall,
            w.hourly_snow_depth,
            w.hourly_dew_point_2m,
            w.hourly_relative_humidity_2m,
            w.hourly_weather_code,
            w.hourly_cloud_cover,
            w.hourly_wind_speed_10m,
            w.hourly_soil_temperature_0_to_7cm,
            w.hourly_soil_moisture_0_to_7cm,
            w.hourly_soil_moisture_7_to_28cm,
            w.hourly_soil_temperature_7_to_28cm,
            w.hourly_soil_moisture_28_to_100cm,
            w.hourly_soil_moisture_100_to_255cm,
            w.hourly_soil_temperature_28_to_100cm,
            w.hourly_soil_temperature_100_to_255cm,
            w.hourly_temperature_2m AS forecast_hourly_temperature_2m,
            w.hourly_et0_fao_evapotranspiration AS forecast_hourly_et0_fao_evapotranspiration,
            w.hourly_rain AS forecast_hourly_rain,
            w.hourly_snowfall AS forecast_hourly_snowfall,
            w.hourly_snow_depth AS forecast_hourly_snow_depth,
            w.hourly_dew_point_2m AS forecast_hourly_dew_point_2m,
            w.hourly_relative_humidity_2m AS forecast_hourly_relative_humidity_2m,
            w.hourly_weather_code AS forecast_hourly_weather_code,
            w.hourly_cloud_cover AS forecast_hourly_cloud_cover,
            w.hourly_wind_speed_10m AS forecast_hourly_wind_speed_10m,
            w.hourly_soil_temperature_0_to_7cm AS forecast_hourly_soil_temperature_0_to_7cm,
            w.hourly_soil_moisture_0_to_7cm AS forecast_hourly_soil_moisture_0_to_7cm,
            w.hourly_soil_moisture_7_to_28cm AS forecast_hourly_soil_moisture_7_to_28cm,
            w.hourly_soil_temperature_7_to_28cm AS forecast_hourly_soil_temperature_7_to_28cm,
            w.hourly_soil_moisture_28_to_100cm AS forecast_hourly_soil_moisture_28_to_100cm,
            w.hourly_soil_moisture_100_to_255cm AS forecast_hourly_soil_moisture_100_to_255cm,
            w.hourly_soil_temperature_28_to_100cm AS forecast_hourly_soil_temperature_28_to_100cm,
            w.hourly_soil_temperature_100_to_255cm AS forecast_hourly_soil_temperature_100_to_255cm,
            w.daily_weather_code AS forecast_daily_weather_code,
            w.daily_temperature_2m_mean AS forecast_daily_temperature_2m_mean,
            w.daily_temperature_2m_max AS forecast_daily_temperature_2m_max,
            w.daily_temperature_2m_min AS forecast_daily_temperature_2m_min,
            w.daily_sunshine_duration AS forecast_daily_sunshine_duration,
            w.daily_sunrise AS forecast_daily_sunrise,
            w.daily_sunset AS forecast_daily_sunset,
            w.daily_precipitation_sum AS forecast_daily_precipitation_sum,
            w.daily_rain_sum AS forecast_daily_rain_sum,
            w.daily_snowfall_sum AS forecast_daily_snowfall_sum,
            w.daily_shortwave_radiation_sum AS forecast_daily_shortwave_radiation_sum,
            w.daily_et0_fao_evapotranspiration AS forecast_daily_et0_fao_evapotranspiration,
            w.daily_wind_speed_10m_max AS forecast_daily_wind_speed_10m_max,
            rw.hourly_temperature_2m AS real_hourly_temperature_2m,
            rw.hourly_et0_fao_evapotranspiration AS real_hourly_et0_fao_evapotranspiration,
            rw.hourly_rain AS real_hourly_rain,
            rw.hourly_snowfall AS real_hourly_snowfall,
            rw.hourly_snow_depth AS real_hourly_snow_depth,
            rw.hourly_dew_point_2m AS real_hourly_dew_point_2m,
            rw.hourly_relative_humidity_2m AS real_hourly_relative_humidity_2m,
            rw.hourly_weather_code AS real_hourly_weather_code,
            rw.hourly_cloud_cover AS real_hourly_cloud_cover,
            rw.hourly_wind_speed_10m AS real_hourly_wind_speed_10m,
            rw.hourly_soil_temperature_0_to_7cm AS real_hourly_soil_temperature_0_to_7cm,
            rw.hourly_soil_moisture_0_to_7cm AS real_hourly_soil_moisture_0_to_7cm,
            rw.hourly_soil_moisture_7_to_28cm AS real_hourly_soil_moisture_7_to_28cm,
            rw.hourly_soil_temperature_7_to_28cm AS real_hourly_soil_temperature_7_to_28cm,
            rw.hourly_soil_moisture_28_to_100cm AS real_hourly_soil_moisture_28_to_100cm,
            rw.hourly_soil_moisture_100_to_255cm AS real_hourly_soil_moisture_100_to_255cm,
            rw.hourly_soil_temperature_28_to_100cm AS real_hourly_soil_temperature_28_to_100cm,
            rw.hourly_soil_temperature_100_to_255cm AS real_hourly_soil_temperature_100_to_255cm,
            rw.daily_weather_code AS real_daily_weather_code,
            rw.daily_temperature_2m_mean AS real_daily_temperature_2m_mean,
            rw.daily_temperature_2m_max AS real_daily_temperature_2m_max,
            rw.daily_temperature_2m_min AS real_daily_temperature_2m_min,
            rw.daily_sunshine_duration AS real_daily_sunshine_duration,
            rw.daily_sunrise AS real_daily_sunrise,
            rw.daily_sunset AS real_daily_sunset,
            rw.daily_precipitation_sum AS real_daily_precipitation_sum,
            rw.daily_rain_sum AS real_daily_rain_sum,
            rw.daily_snowfall_sum AS real_daily_snowfall_sum,
            rw.daily_shortwave_radiation_sum AS real_daily_shortwave_radiation_sum,
            rw.daily_et0_fao_evapotranspiration AS real_daily_et0_fao_evapotranspiration,
            rw.daily_wind_speed_10m_max AS real_daily_wind_speed_10m_max,
            ag.actual_generation_biomass,
            ag.actual_generation_brown_coal,
            ag.actual_generation_coal_gas,
            ag.actual_generation_gas,
            ag.actual_generation_hard_coal,
            ag.actual_generation_oil,
            ag.actual_generation_geothermal,
            ag.actual_generation_hydro_pumped_storage,
            ag.actual_generation_hydro_run_of_river,
            ag.actual_generation_hydro_reservoir,
            ag.actual_generation_nuclear,
            ag.actual_generation_solar,
            ag.actual_generation_waste,
            ag.actual_generation_wind_offshore,
            ag.actual_generation_wind_onshore,
            ag.actual_generation_other,
            ag.actual_generation_other_renewable,
            dal.day_ahead_load_total_forecast_mw,
            dal.day_ahead_solar_generation_forecast_mw,
            dal.day_ahead_wind_offshore_generation_forecast_mw,
            dal.day_ahead_wind_onshore_generation_forecast_mw,
            dal.day_ahead_residual_load_forecast_mw,
            wal.week_ahead_load_forecast_min_mw,
            wal.week_ahead_load_forecast_max_mw,
            wal.week_ahead_load_forecast_midpoint_mw,
            dap.day_ahead_price_eur_mwh,
           rebap.rebap_preis,
           rebap.nrv_saldo_mw
           FROM geo.evaluable_power_plant_gauge_station_matches geo
             LEFT JOIN opsd_resource_lifecycle opsd_lifecycle
               ON opsd_lifecycle.resource_eic = geo.resource_eic
             LEFT JOIN mastr_resource_lifecycle mastr_lifecycle
               ON mastr_lifecycle.resource_eic = geo.resource_eic
             LEFT JOIN outage_resource_lifecycle outage_lifecycle
               ON outage_lifecycle.resource_eic = geo.resource_eic
             JOIN panel_hours panel
               ON panel.resource_eic = geo.resource_eic
             LEFT JOIN real_weather_hourly rw
               ON rw.resource_eic = panel.resource_eic
              AND rw."timestamp" = panel."timestamp"
             LEFT JOIN weather_forecast_hourly w
               ON w.resource_eic = panel.resource_eic
              AND w."timestamp" = panel."timestamp"
             LEFT JOIN pegel_hourly ph ON ph.nearest_station_number = geo.nearest_station_number::text AND ph."timestamp" = panel."timestamp"
             LEFT JOIN outage_hourly oh ON oh.resource_eic = panel.resource_eic AND oh."timestamp" = panel."timestamp"
             LEFT JOIN ref.german_holidays h ON (panel."timestamp" AT TIME ZONE 'Europe/Berlin')::date = h.holiday_date AND geo.state = h.bundesland
             LEFT JOIN actual_generation_hourly ag ON ag."timestamp" = panel."timestamp"
             LEFT JOIN day_ahead_load_processed_hourly dal ON dal."timestamp" = panel."timestamp"
             LEFT JOIN week_ahead_load_forecast_daily wal
               ON wal.forecast_date = (panel."timestamp" AT TIME ZONE 'Europe/Berlin')::date
             LEFT JOIN day_ahead_prices_hourly dap ON dap."timestamp" = panel."timestamp"
             LEFT JOIN rebap_prices_hourly rebap ON rebap."timestamp" = panel."timestamp"
             LEFT JOIN analytics.smard_generation_by_resource_hour smard
               ON smard.resource_eic = geo.resource_eic
               AND smard."timestamp" = panel."timestamp"
        )
 SELECT *
   FROM timeseries_with_meta_data_hourly_source
WITH DATA;

CREATE UNIQUE INDEX IF NOT EXISTS timeseries_resource_timestamp_uidx
    ON analytics.timeseries (resource_eic, "timestamp");

-- BEGIN POPULATED-ONLY VALIDATION
ANALYZE analytics.timeseries;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries
        WHERE resource_eic IS NULL
           OR "timestamp" IS NULL
           OR "timestamp" <> date_trunc('hour', "timestamp")
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries contains a NULL resource_eic or timestamp key.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries
        GROUP BY resource_eic
        HAVING count(*) <> 96432
            OR min("timestamp")
                <> TIMESTAMPTZ '2015-01-01 00:00:00+01'
            OR max("timestamp")
                <> TIMESTAMPTZ '2025-12-31 23:00:00+01'
            OR count(*) <> (
                   extract(epoch FROM max("timestamp") - min("timestamp"))::bigint
                   / 3600 + 1
                )
            OR count(*) FILTER (WHERE is_history_warmup_hour) <> 8760
            OR count(*) FILTER (WHERE is_observed_study_hour) <> 87672
            OR min("timestamp") FILTER (WHERE is_history_warmup_hour)
                <> TIMESTAMPTZ '2015-01-01 00:00:00+01'
            OR max("timestamp") FILTER (WHERE is_history_warmup_hour)
                <> TIMESTAMPTZ '2015-12-31 23:00:00+01'
            OR min("timestamp") FILTER (WHERE is_observed_study_hour)
                <> TIMESTAMPTZ '2016-01-01 00:00:00+01'
            OR max("timestamp") FILTER (WHERE is_observed_study_hour)
                <> TIMESTAMPTZ '2025-12-31 23:00:00+01'
            OR count(*) FILTER (WHERE is_observed_study_hour) <> (
                   extract(
                       epoch FROM
                           max("timestamp") FILTER (WHERE is_observed_study_hour)
                           - min("timestamp") FILTER (WHERE is_observed_study_hour)
                   )::bigint / 3600 + 1
               )
            OR max("timestamp") FILTER (WHERE is_history_warmup_hour)
                   + INTERVAL '1 hour'
               <> min("timestamp") FILTER (WHERE is_observed_study_hour)
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries contains a gap or invalid boundary in the warm-up/study resource grid.';
    END IF;

    IF (SELECT count(*) FROM analytics.timeseries) <> 6750240
       OR (SELECT count(DISTINCT resource_eic) FROM analytics.timeseries) <> 70
    THEN
        RAISE EXCEPTION
            'analytics.timeseries violates the frozen 70-resource, 6,750,240-row panel contract.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries
        GROUP BY
            resource_eic,
            ("timestamp" AT TIME ZONE 'Europe/Berlin')::date
        HAVING (
                   count(forecast_daily_weather_code) > 0
                   AND count(forecast_daily_weather_code) < count(*)
               )
            OR count(DISTINCT ROW(
                forecast_daily_weather_code,
                forecast_daily_temperature_2m_mean,
                forecast_daily_temperature_2m_max,
                forecast_daily_temperature_2m_min,
                forecast_daily_sunshine_duration,
                forecast_daily_sunrise,
                forecast_daily_sunset,
                forecast_daily_precipitation_sum,
                forecast_daily_rain_sum,
                forecast_daily_snowfall_sum,
                forecast_daily_shortwave_radiation_sum,
                forecast_daily_et0_fao_evapotranspiration,
                forecast_daily_wind_speed_10m_max
            )) > 1
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries contains non-constant forecast_daily_* values within a resource/local-date group.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries t
        LEFT JOIN geo.evaluable_power_plant_gauge_station_matches identity
          ON identity.resource_eic = t.resource_eic
        WHERE identity.resource_eic IS NULL
           OR t.nominal_power_mw
                IS DISTINCT FROM identity.nominal_power_mw
           OR t.nominal_power_mw_source
                IS DISTINCT FROM identity.nominal_power_mw_source
           OR t.nominal_power_mw_missing
                IS DISTINCT FROM identity.nominal_power_mw_missing
           OR t.opsd_match_level
                IS DISTINCT FROM identity.opsd_match_level
           OR t.opsd_match_eic
                IS DISTINCT FROM identity.opsd_match_eic
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries differs from canonical geo identity/capacity metadata.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM (VALUES
            (
                '11WD2WILK000286V'::text,
                'block'::text,
                '11WD2WILH0001255'::text,
                DATE '2015-10-30'
            ),
            (
                '11WD7NIED-B-KW-5'::text,
                'plant'::text,
                '11WD7NIED-B-KW-5'::text,
                DATE '1963-01-01'
            )
        ) AS expected(resource_eic, match_level, match_eic, commissioned_on)
        WHERE NOT EXISTS (
            SELECT 1
            FROM analytics.timeseries AS actual
            WHERE actual.resource_eic = expected.resource_eic
              AND actual.opsd_match_level = expected.match_level
              AND actual.opsd_match_eic = expected.match_eic
              AND actual.commissioned_on = expected.commissioned_on
        )
           OR EXISTS (
                SELECT 1
                FROM analytics.timeseries AS actual
                WHERE actual.resource_eic = expected.resource_eic
                  AND (
                      actual.opsd_match_level
                          IS DISTINCT FROM expected.match_level
                      OR actual.opsd_match_eic
                          IS DISTINCT FROM expected.match_eic
                      OR actual.commissioned_on
                          IS DISTINCT FROM expected.commissioned_on
                  )
           )
    ) THEN
        RAISE EXCEPTION
            'Canonical OPSD lifecycle regression for a frozen mixed-precision or block-match resource.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries
        WHERE is_history_warmup_hour IS NULL
           OR is_observed_study_hour IS NULL
           OR is_history_warmup_hour = is_observed_study_hour
           OR (
               is_history_warmup_hour
               AND (
                   "timestamp" < TIMESTAMPTZ '2015-01-01 00:00:00+01'
                   OR "timestamp" >= TIMESTAMPTZ '2016-01-01 00:00:00+01'
               )
           )
           OR (
               is_observed_study_hour
               AND (
                   "timestamp" < TIMESTAMPTZ '2016-01-01 00:00:00+01'
                   OR "timestamp" >= TIMESTAMPTZ '2026-01-01 00:00:00+01'
               )
           )
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries contains an invalid warm-up/study classification.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries
        WHERE pegel_wert_status NOT IN ('original', 'interpoliert')
           OR (
                pegel_wert_status = 'original'
                AND pegel_wert IS DISTINCT FROM pegel_wert_including_interpolation
           )
           OR (
                pegel_wert_status = 'interpoliert'
                AND pegel_wert IS NOT NULL
           )
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries exposes a non-original water level as a model value.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries
        WHERE outage_event_active IS NULL
           OR (
                NOT outage_event_active
                AND (
                    outage_business_type IS NOT NULL
                    OR outage_nominal_power_mw IS NOT NULL
                    OR outage_available_power_mw IS NOT NULL
                    OR outage_capacity_consistent IS NOT NULL
                    OR outage_unavailable_power_mw IS NOT NULL
                    OR outage_available_power_percent IS NOT NULL
                )
           )
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries contains outage-event payload outside an active event.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries
        WHERE outage_event_active
          AND outage_capacity_consistent IS DISTINCT FROM COALESCE(
              outage_nominal_power_mw > 0::numeric
                  AND outage_available_power_mw >= 0::numeric
                  AND outage_available_power_mw <= outage_nominal_power_mw,
              false
          )
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries contains an invalid outage-capacity quality flag.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries
        WHERE (
                outage_capacity_consistent IS TRUE
                AND (
                    outage_unavailable_power_mw IS DISTINCT FROM
                        outage_nominal_power_mw - outage_available_power_mw
                    OR outage_available_power_percent IS DISTINCT FROM
                        outage_available_power_mw / outage_nominal_power_mw
                            * 100::numeric
                )
              )
           OR (
                outage_capacity_consistent IS NOT TRUE
                AND (
                    outage_unavailable_power_mw IS NOT NULL
                    OR outage_available_power_percent IS NOT NULL
                )
              )
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries contains an ungated or incorrect outage-capacity derivative.';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries
        WHERE smard_generation_available
          AND smard_generation_quarter_count <> 4
    ) THEN
        RAISE EXCEPTION
            'Derived SMARD hourly rows violate the complete four-quarter contract.';
    END IF;
END $$;
-- END POPULATED-ONLY VALIDATION

COMMENT ON MATERIALIZED VIEW analytics.timeseries IS
    'Central resource-hour data mart. Timestamp t is the model origin: realized interval sources (outage state, actual generation, SMARD, reBAP/NRV) summarize the complete UTC hour [t-1h,t), point/valid-time sources are evaluated at t, and explicitly named day-ahead fields describe their known delivery hour [t,t+1h).';
COMMENT ON COLUMN analytics.timeseries."timestamp" IS
    'Canonical model-origin timestamp. Realized interval-valued sources are end-stamped at t; day-ahead delivery forecasts and prices retain delivery-start t; source families are never silently sampled from a single quarter-hour.';
COMMENT ON COLUMN analytics.timeseries.smard_generation_mw IS
    'Plant-level generation context joined through analytics.smard_generation_by_resource_hour; the value is not allocated to an individual EIC unit.';
COMMENT ON COLUMN analytics.timeseries.smard_generation_available IS
    'True when the complete preceding UTC source hour has a database-accepted SMARD generation value at this row timestamp.';
COMMENT ON COLUMN analytics.timeseries.nominal_power_mw IS
    'Static plant-level OPSD capacity from the canonical geo resource identity; an ENTSO-E outage document never supplies or replaces this value.';
COMMENT ON COLUMN analytics.timeseries.nominal_power_mw_source IS
    'Auditable provenance of nominal_power_mw; NULL when no canonical OPSD identity exists or the matched identity has no usable positive 2016 baseline capacity.';
COMMENT ON COLUMN analytics.timeseries.nominal_power_mw_missing IS
    'True when no leakage-safe static OPSD nominal capacity exists for the resource.';
COMMENT ON COLUMN analytics.timeseries.opsd_match_level IS
    'Audit-only canonical OPSD identity level copied from geo.evaluable_power_plant_gauge_station_matches; excluded from model views.';
COMMENT ON COLUMN analytics.timeseries.opsd_match_eic IS
    'Audit-only canonical OPSD identity EIC used consistently for capacity and lifecycle; excluded from model views.';
COMMENT ON COLUMN analytics.timeseries.outage_event_active IS
    'True when the hourly outage selector retained an ENTSO-E event slice in the preceding UTC hour [t-1h,t); the first 2015 panel key may carry a left-censored boundary state for transition initialization.';
COMMENT ON COLUMN analytics.timeseries.outage_business_type IS
    'Business type of the selected ENTSO-E event slice; NULL outside an outage event.';
COMMENT ON COLUMN analytics.timeseries.outage_nominal_power_mw IS
    'Nominal power reported for the affected unit in the selected ENTSO-E event slice; NULL outside an outage event.';
COMMENT ON COLUMN analytics.timeseries.outage_available_power_mw IS
    'Available power reported in the selected ENTSO-E event slice; NULL outside an outage event.';
COMMENT ON COLUMN analytics.timeseries.outage_capacity_consistent IS
    'True only when selected-event nominal power is positive and reported available power lies between zero and nominal power; NULL outside an outage event.';
COMMENT ON COLUMN analytics.timeseries.outage_unavailable_power_mw IS
    'Selected-event nominal minus available power when outage_capacity_consistent is true; otherwise NULL.';
COMMENT ON COLUMN analytics.timeseries.outage_available_power_percent IS
    'Selected-event available power as a percentage of selected-event nominal power when outage_capacity_consistent is true; otherwise NULL.';
COMMENT ON COLUMN analytics.timeseries.is_observed_study_hour IS
    'True only on the observed-weather study grid from 2016 onward; final model views reject 2015 warm-up rows explicitly.';
COMMENT ON COLUMN analytics.timeseries.is_history_warmup_hour IS
    'True only on the dense 2015 resource-hour warm-up grid used for causal outage-history and transition features.';
COMMENT ON COLUMN analytics.timeseries.pegel_wert IS
    'Water level retained for model features only when the archive row status is original; future-informed interpolated values are represented as NULL.';
COMMENT ON COLUMN analytics.timeseries.pegel_wert_including_interpolation IS
    'Raw value from the interpolated archive view retained for EDA and audit only; never project this field into model views.';
COMMENT ON COLUMN analytics.timeseries.pegel_wert_status IS
    'Archive-view provenance of the hourly water-level value (original or interpoliert); retained for audit only.';
COMMENT ON COLUMN analytics.timeseries.psr_type IS
    'ENTSO-E production-source type retained as plant-type context for downstream categorical feature construction.';
COMMENT ON COLUMN analytics.timeseries.commissioned_on IS
    'Best available resource commissioning date: exact day from an accepted MaStR match, otherwise the earliest canonical OPSD row date after resolving each row to its exact commissioned_original day or, when only a year is available, 1 January of that year. A year-granular OPSD date is a conservative lower inclusion boundary, not an asserted exact day, and is excluded from ML predictors.';
COMMENT ON COLUMN analytics.timeseries.decommissioned_on IS
    'Best available resource decommissioning date: exact day from an accepted MaStR match, otherwise 31 December of the latest OPSD shutdown year only when every row selected by the canonical identity is marked shutdown and has a valid shutdown year. Model eligibility applies this boundary only when no later cleaned ENTSO-E unplanned-outage timestamp contradicts it; the column is excluded from ML predictors.';
COMMENT ON COLUMN analytics.timeseries.last_entsoe_unplanned_outage_at IS
    'Latest effective timestamp marked as an unplanned outage in entsoe.unavailability_timeseries_cleaned. This audit field may include future effective periods, is used to reject contradictory decommissioning boundaries, and is excluded from ML predictors.';
