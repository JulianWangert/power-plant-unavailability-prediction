-- Shared outage feature materialization for the retrospective analytics model view.
-- Source: analytics.timeseries plus river-level reference quantiles.
-- The entry view keeps observed and forward-looking relationship-analysis columns.
-- analytics.timeseries enforces one row per resource and UTC hour. Point offsets
-- therefore use lag/lead so PostgreSQL can share one window order; rolling
-- aggregates retain timestamp-based RANGE frames.

DROP VIEW IF EXISTS ml.known_at_t_smard;
DROP VIEW IF EXISTS ml.known_futures_smard;
DROP VIEW IF EXISTS ml.known_at_t;
DROP VIEW IF EXISTS ml.known_futures;
DROP MATERIALIZED VIEW IF EXISTS analytics.timeseries_features;

CREATE MATERIALIZED VIEW analytics.timeseries_features
TABLESPACE pg_default
AS WITH outage_event_flags AS NOT MATERIALIZED (
    WITH predecessor_states AS NOT MATERIALIZED (
        SELECT
            t.resource_eic,
            t."timestamp",
            t.is_history_warmup_hour,
            t.is_observed_study_hour,
            COALESCE(t.unplanned_outage, false) AS unplanned_outage_active,
            lag(t."timestamp") OVER w AS predecessor_timestamp,
            lag(COALESCE(t.unplanned_outage, false)) OVER w
                AS predecessor_unplanned_outage_active
        FROM analytics.timeseries AS t
        WINDOW w AS (
            PARTITION BY t.resource_eic
            ORDER BY t."timestamp"
        )
    )
    SELECT
        resource_eic,
        "timestamp",
        is_history_warmup_hour OR is_observed_study_hour
            AS is_outage_history_hour,
        unplanned_outage_active,
        unplanned_outage_active
            AND predecessor_timestamp = "timestamp" - INTERVAL '1 hour'
            AND predecessor_unplanned_outage_active IS FALSE
            AS new_unplanned_outage_start,
        NOT unplanned_outage_active
            AND predecessor_timestamp = "timestamp" - INTERVAL '1 hour'
            AND predecessor_unplanned_outage_active IS TRUE
            AS new_unplanned_outage_end
    FROM predecessor_states
), outage_history_windows AS NOT MATERIALIZED (
    SELECT
        outage_event_flags.resource_eic,
        outage_event_flags."timestamp",
        outage_event_flags.new_unplanned_outage_start,
        outage_event_flags.new_unplanned_outage_end,
        max("timestamp") FILTER (
            WHERE new_unplanned_outage_start
              AND is_outage_history_hour
        ) OVER (
            w RANGE BETWEEN UNBOUNDED PRECEDING
            AND INTERVAL '1 hour' PRECEDING
        ) AS last_unplanned_outage_start_timestamp,
        max("timestamp") FILTER (
            WHERE new_unplanned_outage_end
              AND is_outage_history_hour
        ) OVER (
            w RANGE BETWEEN UNBOUNDED PRECEDING
            AND INTERVAL '1 hour' PRECEDING
        ) AS last_unplanned_outage_end_timestamp,
        sum(CASE WHEN new_unplanned_outage_start THEN 1 ELSE 0 END)
            FILTER (WHERE is_outage_history_hour)
            OVER (
                w RANGE BETWEEN INTERVAL '720 hours' PRECEDING
                AND INTERVAL '1 hour' PRECEDING
            ) AS unplanned_outage_starts_prev_30d,
        sum(CASE WHEN new_unplanned_outage_start THEN 1 ELSE 0 END)
            FILTER (WHERE is_outage_history_hour)
            OVER (
                w RANGE BETWEEN INTERVAL '2160 hours' PRECEDING
                AND INTERVAL '1 hour' PRECEDING
            ) AS unplanned_outage_starts_prev_90d,
        sum(CASE WHEN new_unplanned_outage_start THEN 1 ELSE 0 END)
            FILTER (WHERE is_outage_history_hour)
            OVER (
                w RANGE BETWEEN INTERVAL '8760 hours' PRECEDING
                AND INTERVAL '1 hour' PRECEDING
            ) AS unplanned_outage_starts_prev_365d,
        avg(
            CASE
                WHEN unplanned_outage_active THEN 1.0::double precision
                ELSE 0.0::double precision
            END
        ) FILTER (WHERE is_outage_history_hour) OVER (
            w RANGE BETWEEN INTERVAL '720 hours' PRECEDING
            AND INTERVAL '1 hour' PRECEDING
        ) AS unplanned_outage_ratio_prev_30d,
        avg(
            CASE
                WHEN unplanned_outage_active THEN 1.0::double precision
                ELSE 0.0::double precision
            END
        ) FILTER (WHERE is_outage_history_hour) OVER (
            w RANGE BETWEEN INTERVAL '2160 hours' PRECEDING
            AND INTERVAL '1 hour' PRECEDING
        ) AS unplanned_outage_ratio_prev_90d,
        avg(
            CASE
                WHEN unplanned_outage_active THEN 1.0::double precision
                ELSE 0.0::double precision
            END
        ) FILTER (WHERE is_outage_history_hour) OVER (
            w RANGE BETWEEN INTERVAL '8760 hours' PRECEDING
            AND INTERVAL '1 hour' PRECEDING
        ) AS unplanned_outage_ratio_prev_365d,
        count(*) FILTER (WHERE is_outage_history_hour) OVER (
            w RANGE BETWEEN INTERVAL '720 hours' PRECEDING
            AND INTERVAL '1 hour' PRECEDING
        ) AS outage_history_observed_hours_prev_30d,
        count(*) FILTER (WHERE is_outage_history_hour) OVER (
            w RANGE BETWEEN INTERVAL '2160 hours' PRECEDING
            AND INTERVAL '1 hour' PRECEDING
        ) AS outage_history_observed_hours_prev_90d,
        count(*) FILTER (WHERE is_outage_history_hour) OVER (
            w RANGE BETWEEN INTERVAL '8760 hours' PRECEDING
            AND INTERVAL '1 hour' PRECEDING
        ) AS outage_history_observed_hours_prev_365d
    FROM outage_event_flags
    WINDOW w AS (
        PARTITION BY outage_event_flags.resource_eic
        ORDER BY outage_event_flags."timestamp"
    )
), outage_history_features AS NOT MATERIALIZED (
    SELECT
        outage_history_windows.resource_eic,
        outage_history_windows."timestamp",
        outage_history_windows.new_unplanned_outage_start,
        outage_history_windows.new_unplanned_outage_end,
        EXTRACT(EPOCH FROM (
            "timestamp" - last_unplanned_outage_start_timestamp
        ))::double precision / 3600.0::double precision
            AS hours_since_last_unplanned_outage_start,
        EXTRACT(EPOCH FROM (
            "timestamp" - last_unplanned_outage_end_timestamp
        ))::double precision / 3600.0::double precision
            AS hours_since_last_unplanned_outage_end,
        last_unplanned_outage_start_timestamp IS NOT NULL
            AS has_observed_prior_unplanned_outage_start,
        last_unplanned_outage_end_timestamp IS NOT NULL
            AS has_observed_prior_unplanned_outage_end,
        outage_history_windows.unplanned_outage_starts_prev_30d,
        outage_history_windows.unplanned_outage_starts_prev_90d,
        outage_history_windows.unplanned_outage_starts_prev_365d,
        outage_history_windows.unplanned_outage_ratio_prev_30d,
        outage_history_windows.unplanned_outage_ratio_prev_90d,
        outage_history_windows.unplanned_outage_ratio_prev_365d,
        outage_history_windows.outage_history_observed_hours_prev_30d,
        outage_history_windows.outage_history_observed_hours_prev_90d,
        outage_history_windows.outage_history_observed_hours_prev_365d,
        outage_history_windows.outage_history_observed_hours_prev_365d = 8760
            AS outage_history_365d_complete
    FROM outage_history_windows
), historical_features AS NOT MATERIALIZED (
    WITH station_water_hourly AS MATERIALIZED (
        SELECT
            t.nearest_station_number,
            t."timestamp",
            max(t.pegel_wert::double precision) AS pegel_wert
        FROM analytics.timeseries AS t
        WHERE t.nearest_station_number IS NOT NULL
          AND t.pegel_wert IS NOT NULL
        GROUP BY t.nearest_station_number, t."timestamp"
    ), station_water_causal_stats AS MATERIALIZED (
        SELECT
            station_water_hourly.nearest_station_number,
            station_water_hourly."timestamp",
            avg(station_water_hourly.pegel_wert) OVER station_history
                AS causal_mean,
            stddev_samp(station_water_hourly.pegel_wert) OVER station_history
                AS causal_stddev
        FROM station_water_hourly
        WINDOW station_history AS (
            PARTITION BY station_water_hourly.nearest_station_number
            ORDER BY station_water_hourly."timestamp"
            RANGE BETWEEN UNBOUNDED PRECEDING AND INTERVAL '1 hour' PRECEDING
        )
    ), base AS NOT MATERIALIZED (
        SELECT
            t.resource_eic,
            t.unplanned_outage,
            t.is_history_warmup_hour,
            t.is_observed_study_hour,
            t.outage_event_active,
            t.outage_business_type,
            t.outage_nominal_power_mw,
            t.outage_available_power_mw,
            t.outage_capacity_consistent,
            t.outage_unavailable_power_mw,
            t.outage_available_power_percent,
            t.lat,
            t.lon,
            t.nearest_station_number,
            t.psr_type,
            t."timestamp",
            t.pegel_wert,
            (
                t.pegel_wert::double precision - station_water.causal_mean
            ) / NULLIF(station_water.causal_stddev, 0.0::double precision)
                AS pegel_wert_station_causal_zscore,
            t.smard_generation_mw,
            t.smard_generation_row_count,
            t.smard_block_count,
            t.smard_generation_quarter_count,
            t.smard_generation_available,
            t.nominal_power_mw,
            t.nominal_power_mw_missing,
            CASE
                WHEN t.commissioned_on IS NULL
                  OR t."timestamp" < (
                      t.commissioned_on::timestamp without time zone
                      AT TIME ZONE 'Europe/Berlin'
                  )
                THEN NULL::double precision
                ELSE EXTRACT(EPOCH FROM (
                    t."timestamp" - (
                        t.commissioned_on::timestamp without time zone
                        AT TIME ZONE 'Europe/Berlin'
                    )
                ))::double precision / 31557600.0::double precision
            END AS asset_age_years,
            t.commissioned_on IS NULL AS commissioned_on_missing,
            t.state,
            t.distance_to_station_km,
            t.is_holiday,
            t.hourly_temperature_2m,
            t.hourly_et0_fao_evapotranspiration,
            t.hourly_rain,
            t.hourly_snowfall,
            t.hourly_snow_depth,
            t.hourly_dew_point_2m,
            t.hourly_relative_humidity_2m,
            t.hourly_weather_code,
            t.hourly_cloud_cover,
            t.hourly_wind_speed_10m,
            t.hourly_soil_temperature_0_to_7cm,
            t.hourly_soil_moisture_0_to_7cm,
            t.hourly_soil_moisture_7_to_28cm,
            t.hourly_soil_temperature_7_to_28cm,
            t.hourly_soil_moisture_28_to_100cm,
            t.hourly_soil_moisture_100_to_255cm,
            t.hourly_soil_temperature_28_to_100cm,
            t.hourly_soil_temperature_100_to_255cm,
            t.forecast_daily_weather_code AS daily_weather_code,
            t.forecast_daily_temperature_2m_mean AS daily_temperature_2m_mean,
            t.forecast_daily_temperature_2m_max AS daily_temperature_2m_max,
            t.forecast_daily_temperature_2m_min AS daily_temperature_2m_min,
            t.forecast_daily_sunshine_duration AS daily_sunshine_duration,
            t.forecast_daily_sunrise AS daily_sunrise,
            t.forecast_daily_sunset AS daily_sunset,
            t.forecast_daily_precipitation_sum AS daily_precipitation_sum,
            t.forecast_daily_rain_sum AS daily_rain_sum,
            t.forecast_daily_snowfall_sum AS daily_snowfall_sum,
            t.forecast_daily_shortwave_radiation_sum AS daily_shortwave_radiation_sum,
            t.forecast_daily_et0_fao_evapotranspiration AS daily_et0_fao_evapotranspiration,
            t.forecast_daily_wind_speed_10m_max AS daily_wind_speed_10m_max,
            t.actual_generation_biomass,
            t.actual_generation_brown_coal,
            t.actual_generation_coal_gas,
            t.actual_generation_gas,
            t.actual_generation_hard_coal,
            t.actual_generation_oil,
            t.actual_generation_geothermal,
            t.actual_generation_hydro_pumped_storage,
            t.actual_generation_hydro_run_of_river,
            t.actual_generation_hydro_reservoir,
            t.actual_generation_nuclear,
            t.actual_generation_solar,
            t.actual_generation_waste,
            t.actual_generation_wind_offshore,
            t.actual_generation_wind_onshore,
            t.actual_generation_other,
            t.actual_generation_other_renewable,
            t.day_ahead_load_total_forecast_mw,
            t.day_ahead_solar_generation_forecast_mw,
            t.day_ahead_wind_offshore_generation_forecast_mw,
            t.day_ahead_wind_onshore_generation_forecast_mw,
            t.day_ahead_residual_load_forecast_mw,
            t.day_ahead_residual_load_forecast_mw
                / NULLIF(t.day_ahead_load_total_forecast_mw, 0.0::double precision)
                AS day_ahead_residual_load_share,
            t.week_ahead_load_forecast_min_mw,
            t.week_ahead_load_forecast_max_mw,
            t.week_ahead_load_forecast_midpoint_mw,
            t.day_ahead_price_eur_mwh,
            t.rebap_preis,
            t.nrv_saldo_mw
        FROM analytics.timeseries AS t
        LEFT JOIN station_water_causal_stats AS station_water
          ON station_water.nearest_station_number = t.nearest_station_number
         AND station_water."timestamp" = t."timestamp"
    ), features AS NOT MATERIALIZED (
        SELECT
            base.*,
            EXTRACT(hour FROM "timestamp")::integer AS step_of_day,
            EXTRACT(dow FROM "timestamp")::integer AS day_of_week,
            EXTRACT(doy FROM "timestamp")::integer AS day_of_year,
            EXTRACT(week FROM "timestamp")::integer AS week_of_year,
            EXTRACT(month FROM "timestamp")::integer AS month_of_year,
            EXTRACT(quarter FROM "timestamp")::integer AS quarter_of_year,
            CASE
                WHEN EXTRACT(dow FROM "timestamp") = ANY (ARRAY[0::numeric, 6::numeric]) THEN 1
                ELSE 0
            END AS is_weekend,
            CASE
                WHEN EXTRACT(month FROM "timestamp") = ANY (ARRAY[12::numeric, 1::numeric, 2::numeric]) THEN 1
                ELSE 0
            END AS is_winter,
            CASE
                WHEN EXTRACT(month FROM "timestamp") = ANY (ARRAY[6::numeric, 7::numeric, 8::numeric]) THEN 1
                ELSE 0
            END AS is_summer,
            sin(2::double precision * pi() * EXTRACT(hour FROM "timestamp")::double precision / 24.0::double precision) AS hour_sin,
            cos(2::double precision * pi() * EXTRACT(hour FROM "timestamp")::double precision / 24.0::double precision) AS hour_cos,
            sin(2::double precision * pi() * EXTRACT(dow FROM "timestamp")::double precision / 7.0::double precision) AS dow_sin,
            cos(2::double precision * pi() * EXTRACT(dow FROM "timestamp")::double precision / 7.0::double precision) AS dow_cos,
            sin(2::double precision * pi() * EXTRACT(doy FROM "timestamp")::double precision / 365.25::double precision) AS doy_sin,
            cos(2::double precision * pi() * EXTRACT(doy FROM "timestamp")::double precision / 365.25::double precision) AS doy_cos,
            sin(2::double precision * pi() * EXTRACT(month FROM "timestamp")::double precision / 12.0::double precision) AS month_sin,
            cos(2::double precision * pi() * EXTRACT(month FROM "timestamp")::double precision / 12.0::double precision) AS month_cos,
            lag(pegel_wert, 1) OVER w AS pegel_wert_lag_1h,
            lag(pegel_wert, 24) OVER w AS pegel_wert_lag_24h,
            lag(pegel_wert, 168) OVER w AS pegel_wert_lag_7d,
            avg(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_avg_24h,
            min(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_min_24h,
            max(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_max_24h,
            avg(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_avg_7d,
            stddev_samp(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_stddev_24h,
            stddev_samp(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_stddev_7d,
            pegel_wert - lag(pegel_wert, 1) OVER w AS pegel_wert_delta_1h,
            pegel_wert - lag(pegel_wert, 24) OVER w AS pegel_wert_delta_24h,
            pegel_wert - lag(pegel_wert, 72) OVER w AS pegel_wert_delta_72h,

            lag(smard_generation_mw, 1) OVER w AS smard_generation_mw_lag_1h,
            lag(smard_generation_mw, 24) OVER w AS smard_generation_mw_lag_24h,
            lag(smard_generation_mw, 168) OVER w AS smard_generation_mw_lag_7d,
            avg(smard_generation_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS smard_generation_mw_avg_prev_24h,
            avg(smard_generation_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS smard_generation_mw_avg_prev_7d,
            min(smard_generation_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS smard_generation_mw_min_prev_24h,
            max(smard_generation_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS smard_generation_mw_max_prev_24h,
            stddev_samp(smard_generation_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS smard_generation_mw_stddev_prev_24h,
            smard_generation_mw - lag(smard_generation_mw, 1) OVER w AS smard_generation_mw_delta_prev_1h,
            count(*) FILTER (
                WHERE smard_generation_available IS TRUE
                  AND smard_generation_mw IS NOT NULL
            ) OVER (
                w RANGE BETWEEN INTERVAL '24 hours' PRECEDING
                AND INTERVAL '1 hour' PRECEDING
            ) AS smard_observed_hours_prev_24h,
            count(*) FILTER (
                WHERE smard_generation_available IS TRUE
                  AND smard_generation_mw IS NOT NULL
            ) OVER (
                w RANGE BETWEEN INTERVAL '168 hours' PRECEDING
                AND INTERVAL '1 hour' PRECEDING
            ) AS smard_observed_hours_prev_168h,

            lag(hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_lag_1h,
            lag(hourly_temperature_2m, 24) OVER w AS hourly_temperature_2m_lag_24h,
            lag(hourly_temperature_2m, 168) OVER w AS hourly_temperature_2m_lag_7d,
            avg(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_avg_24h,
            min(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_min_24h,
            max(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_max_24h,
            avg(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_avg_7d,
            stddev_samp(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_stddev_24h,
            stddev_samp(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_stddev_7d,
            hourly_temperature_2m - lag(hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_delta_1h,
            hourly_temperature_2m - lag(hourly_temperature_2m, 24) OVER w AS hourly_temperature_2m_delta_24h,

            lag(hourly_dew_point_2m, 1) OVER w AS hourly_dew_point_2m_lag_1h,
            lag(hourly_dew_point_2m, 24) OVER w AS hourly_dew_point_2m_lag_24h,
            lag(hourly_dew_point_2m, 168) OVER w AS hourly_dew_point_2m_lag_7d,
            avg(hourly_dew_point_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_dew_point_2m_avg_24h,
            min(hourly_dew_point_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_dew_point_2m_min_24h,
            max(hourly_dew_point_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_dew_point_2m_max_24h,
            avg(hourly_dew_point_2m) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_dew_point_2m_avg_7d,
            lag(hourly_relative_humidity_2m, 1) OVER w AS hourly_relative_humidity_2m_lag_1h,
            lag(hourly_relative_humidity_2m, 24) OVER w AS hourly_relative_humidity_2m_lag_24h,
            avg(hourly_relative_humidity_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_relative_humidity_2m_avg_24h,
            min(hourly_relative_humidity_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_relative_humidity_2m_min_24h,
            max(hourly_relative_humidity_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_relative_humidity_2m_max_24h,
            avg(hourly_relative_humidity_2m) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_relative_humidity_2m_avg_7d,

            lag(hourly_weather_code, 1) OVER w AS hourly_weather_code_lag_1h,
            lag(hourly_weather_code, 24) OVER w AS hourly_weather_code_lag_24h,
            CASE
                WHEN hourly_weather_code IS NULL OR lag(hourly_weather_code, 1) OVER w IS NULL THEN NULL::integer
                WHEN hourly_weather_code <> lag(hourly_weather_code, 1) OVER w THEN 1
                ELSE 0
            END AS hourly_weather_code_changed_1h,

            lag(hourly_et0_fao_evapotranspiration, 1) OVER w AS hourly_et0_fao_evapotranspiration_lag_1h,
            lag(hourly_et0_fao_evapotranspiration, 24) OVER w AS hourly_et0_fao_evapotranspiration_lag_24h,
            avg(hourly_et0_fao_evapotranspiration) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_et0_fao_evapotranspiration_avg_24h,
            min(hourly_et0_fao_evapotranspiration) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_et0_fao_evapotranspiration_min_24h,
            max(hourly_et0_fao_evapotranspiration) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_et0_fao_evapotranspiration_max_24h,
            avg(hourly_et0_fao_evapotranspiration) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_et0_fao_evapotranspiration_avg_7d,

            lag(hourly_rain, 1) OVER w AS hourly_rain_lag_1h,
            lag(hourly_rain, 24) OVER w AS hourly_rain_lag_24h,
            avg(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_avg_24h,
            min(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_min_24h,
            max(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_max_24h,
            sum(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_sum_24h,
            avg(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_avg_7d,
            sum(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_sum_7d,

            lag(hourly_snowfall, 1) OVER w AS hourly_snowfall_lag_1h,
            lag(hourly_snowfall, 24) OVER w AS hourly_snowfall_lag_24h,
            avg(hourly_snowfall) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snowfall_avg_24h,
            min(hourly_snowfall) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snowfall_min_24h,
            max(hourly_snowfall) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snowfall_max_24h,
            sum(hourly_snowfall) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snowfall_sum_24h,
            avg(hourly_snowfall) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snowfall_avg_7d,
            sum(hourly_snowfall) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snowfall_sum_7d,

            lag(hourly_snow_depth, 1) OVER w AS hourly_snow_depth_lag_1h,
            lag(hourly_snow_depth, 24) OVER w AS hourly_snow_depth_lag_24h,
            avg(hourly_snow_depth) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snow_depth_avg_24h,
            min(hourly_snow_depth) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snow_depth_min_24h,
            max(hourly_snow_depth) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snow_depth_max_24h,
            avg(hourly_snow_depth) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_snow_depth_avg_7d,

            lag(hourly_cloud_cover, 1) OVER w AS hourly_cloud_cover_lag_1h,
            lag(hourly_cloud_cover, 24) OVER w AS hourly_cloud_cover_lag_24h,
            avg(hourly_cloud_cover) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_cloud_cover_avg_24h,
            min(hourly_cloud_cover) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_cloud_cover_min_24h,
            max(hourly_cloud_cover) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_cloud_cover_max_24h,
            avg(hourly_cloud_cover) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_cloud_cover_avg_7d,

            lag(hourly_wind_speed_10m, 1) OVER w AS hourly_wind_speed_10m_lag_1h,
            lag(hourly_wind_speed_10m, 24) OVER w AS hourly_wind_speed_10m_lag_24h,
            avg(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_wind_speed_10m_avg_24h,
            min(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_wind_speed_10m_min_24h,
            max(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_wind_speed_10m_max_24h,
            avg(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_wind_speed_10m_avg_7d,

            lag(hourly_soil_temperature_0_to_7cm, 1) OVER w AS hourly_soil_temperature_0_to_7cm_lag_1h,
            lag(hourly_soil_temperature_0_to_7cm, 24) OVER w AS hourly_soil_temperature_0_to_7cm_lag_24h,
            avg(hourly_soil_temperature_0_to_7cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_0_to_7cm_avg_24h,
            min(hourly_soil_temperature_0_to_7cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_0_to_7cm_min_24h,
            max(hourly_soil_temperature_0_to_7cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_0_to_7cm_max_24h,
            avg(hourly_soil_temperature_0_to_7cm) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_0_to_7cm_avg_7d,

            lag(hourly_soil_temperature_7_to_28cm, 1) OVER w AS hourly_soil_temperature_7_to_28cm_lag_1h,
            lag(hourly_soil_temperature_7_to_28cm, 24) OVER w AS hourly_soil_temperature_7_to_28cm_lag_24h,
            avg(hourly_soil_temperature_7_to_28cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_7_to_28cm_avg_24h,
            min(hourly_soil_temperature_7_to_28cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_7_to_28cm_min_24h,
            max(hourly_soil_temperature_7_to_28cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_7_to_28cm_max_24h,
            avg(hourly_soil_temperature_7_to_28cm) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_7_to_28cm_avg_7d,

            lag(hourly_soil_temperature_28_to_100cm, 1) OVER w AS hourly_soil_temperature_28_to_100cm_lag_1h,
            lag(hourly_soil_temperature_28_to_100cm, 24) OVER w AS hourly_soil_temperature_28_to_100cm_lag_24h,
            avg(hourly_soil_temperature_28_to_100cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_28_to_100cm_avg_24h,
            min(hourly_soil_temperature_28_to_100cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_28_to_100cm_min_24h,
            max(hourly_soil_temperature_28_to_100cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_28_to_100cm_max_24h,
            avg(hourly_soil_temperature_28_to_100cm) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_28_to_100cm_avg_7d,

            lag(hourly_soil_temperature_100_to_255cm, 1) OVER w AS hourly_soil_temperature_100_to_255cm_lag_1h,
            lag(hourly_soil_temperature_100_to_255cm, 24) OVER w AS hourly_soil_temperature_100_to_255cm_lag_24h,
            avg(hourly_soil_temperature_100_to_255cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_100_to_255cm_avg_24h,
            min(hourly_soil_temperature_100_to_255cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_100_to_255cm_min_24h,
            max(hourly_soil_temperature_100_to_255cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_100_to_255cm_max_24h,
            avg(hourly_soil_temperature_100_to_255cm) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_temperature_100_to_255cm_avg_7d,

            lag(hourly_soil_moisture_0_to_7cm, 1) OVER w AS hourly_soil_moisture_0_to_7cm_lag_1h,
            lag(hourly_soil_moisture_0_to_7cm, 24) OVER w AS hourly_soil_moisture_0_to_7cm_lag_24h,
            avg(hourly_soil_moisture_0_to_7cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_0_to_7cm_avg_24h,
            min(hourly_soil_moisture_0_to_7cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_0_to_7cm_min_24h,
            max(hourly_soil_moisture_0_to_7cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_0_to_7cm_max_24h,
            avg(hourly_soil_moisture_0_to_7cm) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_0_to_7cm_avg_7d,

            lag(hourly_soil_moisture_7_to_28cm, 1) OVER w AS hourly_soil_moisture_7_to_28cm_lag_1h,
            lag(hourly_soil_moisture_7_to_28cm, 24) OVER w AS hourly_soil_moisture_7_to_28cm_lag_24h,
            avg(hourly_soil_moisture_7_to_28cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_7_to_28cm_avg_24h,
            min(hourly_soil_moisture_7_to_28cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_7_to_28cm_min_24h,
            max(hourly_soil_moisture_7_to_28cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_7_to_28cm_max_24h,
            avg(hourly_soil_moisture_7_to_28cm) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_7_to_28cm_avg_7d,

            lag(hourly_soil_moisture_28_to_100cm, 1) OVER w AS hourly_soil_moisture_28_to_100cm_lag_1h,
            lag(hourly_soil_moisture_28_to_100cm, 24) OVER w AS hourly_soil_moisture_28_to_100cm_lag_24h,
            avg(hourly_soil_moisture_28_to_100cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_28_to_100cm_avg_24h,
            min(hourly_soil_moisture_28_to_100cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_28_to_100cm_min_24h,
            max(hourly_soil_moisture_28_to_100cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_28_to_100cm_max_24h,
            avg(hourly_soil_moisture_28_to_100cm) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_28_to_100cm_avg_7d,

            lag(hourly_soil_moisture_100_to_255cm, 1) OVER w AS hourly_soil_moisture_100_to_255cm_lag_1h,
            lag(hourly_soil_moisture_100_to_255cm, 24) OVER w AS hourly_soil_moisture_100_to_255cm_lag_24h,
            avg(hourly_soil_moisture_100_to_255cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_100_to_255cm_avg_24h,
            min(hourly_soil_moisture_100_to_255cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_100_to_255cm_min_24h,
            max(hourly_soil_moisture_100_to_255cm) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_100_to_255cm_max_24h,
            avg(hourly_soil_moisture_100_to_255cm) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_soil_moisture_100_to_255cm_avg_7d,

            lag(actual_generation_biomass, 1) OVER w AS actual_generation_biomass_lag_1h,
            lag(actual_generation_biomass, 24) OVER w AS actual_generation_biomass_lag_24h,
            lag(actual_generation_biomass, 168) OVER w AS actual_generation_biomass_lag_7d,
            avg(actual_generation_biomass) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_biomass_avg_24h,
            min(actual_generation_biomass) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_biomass_min_24h,
            max(actual_generation_biomass) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_biomass_max_24h,
            avg(actual_generation_biomass) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_biomass_avg_7d,

            lag(actual_generation_brown_coal, 1) OVER w AS actual_generation_brown_coal_lag_1h,
            lag(actual_generation_brown_coal, 24) OVER w AS actual_generation_brown_coal_lag_24h,
            lag(actual_generation_brown_coal, 168) OVER w AS actual_generation_brown_coal_lag_7d,
            avg(actual_generation_brown_coal) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_brown_coal_avg_24h,
            min(actual_generation_brown_coal) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_brown_coal_min_24h,
            max(actual_generation_brown_coal) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_brown_coal_max_24h,
            avg(actual_generation_brown_coal) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_brown_coal_avg_7d,

            lag(actual_generation_gas, 1) OVER w AS actual_generation_gas_lag_1h,
            lag(actual_generation_gas, 24) OVER w AS actual_generation_gas_lag_24h,
            lag(actual_generation_gas, 168) OVER w AS actual_generation_gas_lag_7d,
            avg(actual_generation_gas) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_gas_avg_24h,
            min(actual_generation_gas) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_gas_min_24h,
            max(actual_generation_gas) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_gas_max_24h,
            avg(actual_generation_gas) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_gas_avg_7d,

            lag(actual_generation_hard_coal, 1) OVER w AS actual_generation_hard_coal_lag_1h,
            lag(actual_generation_hard_coal, 24) OVER w AS actual_generation_hard_coal_lag_24h,
            lag(actual_generation_hard_coal, 168) OVER w AS actual_generation_hard_coal_lag_7d,
            avg(actual_generation_hard_coal) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hard_coal_avg_24h,
            min(actual_generation_hard_coal) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hard_coal_min_24h,
            max(actual_generation_hard_coal) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hard_coal_max_24h,
            avg(actual_generation_hard_coal) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hard_coal_avg_7d,

            lag(actual_generation_hydro_run_of_river, 1) OVER w AS actual_generation_hydro_run_of_river_lag_1h,
            lag(actual_generation_hydro_run_of_river, 24) OVER w AS actual_generation_hydro_run_of_river_lag_24h,
            lag(actual_generation_hydro_run_of_river, 168) OVER w AS actual_generation_hydro_run_of_river_lag_7d,
            avg(actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_run_of_river_avg_24h,
            min(actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_run_of_river_min_24h,
            max(actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_run_of_river_max_24h,
            avg(actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_run_of_river_avg_7d,

            lag(actual_generation_hydro_reservoir, 1) OVER w AS actual_generation_hydro_reservoir_lag_1h,
            lag(actual_generation_hydro_reservoir, 24) OVER w AS actual_generation_hydro_reservoir_lag_24h,
            lag(actual_generation_hydro_reservoir, 168) OVER w AS actual_generation_hydro_reservoir_lag_7d,
            avg(actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_reservoir_avg_24h,
            min(actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_reservoir_min_24h,
            max(actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_reservoir_max_24h,
            avg(actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_reservoir_avg_7d,

            lag(actual_generation_nuclear, 1) OVER w AS actual_generation_nuclear_lag_1h,
            lag(actual_generation_nuclear, 24) OVER w AS actual_generation_nuclear_lag_24h,
            lag(actual_generation_nuclear, 168) OVER w AS actual_generation_nuclear_lag_7d,
            avg(actual_generation_nuclear) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_nuclear_avg_24h,
            min(actual_generation_nuclear) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_nuclear_min_24h,
            max(actual_generation_nuclear) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_nuclear_max_24h,
            avg(actual_generation_nuclear) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_nuclear_avg_7d,

            lag(actual_generation_solar, 1) OVER w AS actual_generation_solar_lag_1h,
            lag(actual_generation_solar, 24) OVER w AS actual_generation_solar_lag_24h,
            lag(actual_generation_solar, 168) OVER w AS actual_generation_solar_lag_7d,
            avg(actual_generation_solar) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_solar_avg_24h,
            min(actual_generation_solar) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_solar_min_24h,
            max(actual_generation_solar) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_solar_max_24h,
            avg(actual_generation_solar) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_solar_avg_7d,

            lag(actual_generation_wind_offshore, 1) OVER w AS actual_generation_wind_offshore_lag_1h,
            lag(actual_generation_wind_offshore, 24) OVER w AS actual_generation_wind_offshore_lag_24h,
            lag(actual_generation_wind_offshore, 168) OVER w AS actual_generation_wind_offshore_lag_7d,
            avg(actual_generation_wind_offshore) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_offshore_avg_24h,
            min(actual_generation_wind_offshore) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_offshore_min_24h,
            max(actual_generation_wind_offshore) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_offshore_max_24h,
            avg(actual_generation_wind_offshore) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_offshore_avg_7d,

            lag(actual_generation_wind_onshore, 1) OVER w AS actual_generation_wind_onshore_lag_1h,
            lag(actual_generation_wind_onshore, 24) OVER w AS actual_generation_wind_onshore_lag_24h,
            lag(actual_generation_wind_onshore, 168) OVER w AS actual_generation_wind_onshore_lag_7d,
            avg(actual_generation_wind_onshore) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_onshore_avg_24h,
            min(actual_generation_wind_onshore) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_onshore_min_24h,
            max(actual_generation_wind_onshore) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_onshore_max_24h,
            avg(actual_generation_wind_onshore) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_onshore_avg_7d,

            lag(day_ahead_load_total_forecast_mw, 1) OVER w AS day_ahead_load_total_forecast_mw_lag_1h,
            lag(day_ahead_load_total_forecast_mw, 24) OVER w AS day_ahead_load_total_forecast_mw_lag_24h,
            lag(day_ahead_load_total_forecast_mw, 168) OVER w AS day_ahead_load_total_forecast_mw_lag_7d,
            avg(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_load_total_forecast_mw_avg_24h,
            min(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_load_total_forecast_mw_min_24h,
            max(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_load_total_forecast_mw_max_24h,
            avg(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_load_total_forecast_mw_avg_7d,
            stddev_samp(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_load_total_forecast_mw_stddev_24h,
            stddev_samp(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_load_total_forecast_mw_stddev_7d,
            day_ahead_load_total_forecast_mw - lag(day_ahead_load_total_forecast_mw, 1) OVER w AS day_ahead_load_total_forecast_mw_delta_1h,
            day_ahead_load_total_forecast_mw - lag(day_ahead_load_total_forecast_mw, 24) OVER w AS day_ahead_load_total_forecast_mw_delta_24h,

            lag(day_ahead_solar_generation_forecast_mw, 1) OVER w AS day_ahead_solar_generation_forecast_mw_lag_1h,
            lag(day_ahead_solar_generation_forecast_mw, 24) OVER w AS day_ahead_solar_generation_forecast_mw_lag_24h,
            lag(day_ahead_solar_generation_forecast_mw, 168) OVER w AS day_ahead_solar_generation_forecast_mw_lag_7d,
            avg(day_ahead_solar_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_solar_generation_forecast_mw_avg_24h,
            min(day_ahead_solar_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_solar_generation_forecast_mw_min_24h,
            max(day_ahead_solar_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_solar_generation_forecast_mw_max_24h,
            avg(day_ahead_solar_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_solar_generation_forecast_mw_avg_7d,
            day_ahead_solar_generation_forecast_mw - lag(day_ahead_solar_generation_forecast_mw, 1) OVER w AS day_ahead_solar_generation_forecast_mw_delta_1h,
            day_ahead_solar_generation_forecast_mw - lag(day_ahead_solar_generation_forecast_mw, 24) OVER w AS day_ahead_solar_generation_forecast_mw_delta_24h,

            lag(day_ahead_wind_offshore_generation_forecast_mw, 1) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_lag_1h,
            lag(day_ahead_wind_offshore_generation_forecast_mw, 24) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_lag_24h,
            lag(day_ahead_wind_offshore_generation_forecast_mw, 168) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_lag_7d,
            avg(day_ahead_wind_offshore_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_wind_offshore_generation_forecast_mw_avg_24h,
            min(day_ahead_wind_offshore_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_wind_offshore_generation_forecast_mw_min_24h,
            max(day_ahead_wind_offshore_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_wind_offshore_generation_forecast_mw_max_24h,
            avg(day_ahead_wind_offshore_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_wind_offshore_generation_forecast_mw_avg_7d,
            day_ahead_wind_offshore_generation_forecast_mw - lag(day_ahead_wind_offshore_generation_forecast_mw, 1) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_delta_1h,
            day_ahead_wind_offshore_generation_forecast_mw - lag(day_ahead_wind_offshore_generation_forecast_mw, 24) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_delta_24h,

            lag(day_ahead_wind_onshore_generation_forecast_mw, 1) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_lag_1h,
            lag(day_ahead_wind_onshore_generation_forecast_mw, 24) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_lag_24h,
            lag(day_ahead_wind_onshore_generation_forecast_mw, 168) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_lag_7d,
            avg(day_ahead_wind_onshore_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_wind_onshore_generation_forecast_mw_avg_24h,
            min(day_ahead_wind_onshore_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_wind_onshore_generation_forecast_mw_min_24h,
            max(day_ahead_wind_onshore_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_wind_onshore_generation_forecast_mw_max_24h,
            avg(day_ahead_wind_onshore_generation_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_wind_onshore_generation_forecast_mw_avg_7d,
            day_ahead_wind_onshore_generation_forecast_mw - lag(day_ahead_wind_onshore_generation_forecast_mw, 1) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_delta_1h,
            day_ahead_wind_onshore_generation_forecast_mw - lag(day_ahead_wind_onshore_generation_forecast_mw, 24) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_delta_24h,

            lag(day_ahead_residual_load_forecast_mw, 1) OVER w AS day_ahead_residual_load_forecast_mw_lag_1h,
            lag(day_ahead_residual_load_forecast_mw, 24) OVER w AS day_ahead_residual_load_forecast_mw_lag_24h,
            lag(day_ahead_residual_load_forecast_mw, 168) OVER w AS day_ahead_residual_load_forecast_mw_lag_7d,
            avg(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_residual_load_forecast_mw_avg_24h,
            min(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_residual_load_forecast_mw_min_24h,
            max(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_residual_load_forecast_mw_max_24h,
            avg(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_residual_load_forecast_mw_avg_7d,
            stddev_samp(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_residual_load_forecast_mw_stddev_24h,
            stddev_samp(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_residual_load_forecast_mw_stddev_7d,
            day_ahead_residual_load_forecast_mw - lag(day_ahead_residual_load_forecast_mw, 1) OVER w AS day_ahead_residual_load_forecast_mw_delta_1h,
            day_ahead_residual_load_forecast_mw - lag(day_ahead_residual_load_forecast_mw, 24) OVER w AS day_ahead_residual_load_forecast_mw_delta_24h,

            lag(week_ahead_load_forecast_midpoint_mw, 1) OVER w AS week_ahead_load_forecast_midpoint_mw_lag_1h,
            lag(week_ahead_load_forecast_midpoint_mw, 24) OVER w AS week_ahead_load_forecast_midpoint_mw_lag_24h,
            lag(week_ahead_load_forecast_midpoint_mw, 168) OVER w AS week_ahead_load_forecast_midpoint_mw_lag_7d,
            avg(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS week_ahead_load_forecast_midpoint_mw_avg_24h,
            min(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS week_ahead_load_forecast_midpoint_mw_min_24h,
            max(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS week_ahead_load_forecast_midpoint_mw_max_24h,
            avg(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS week_ahead_load_forecast_midpoint_mw_avg_7d,
            stddev_samp(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS week_ahead_load_forecast_midpoint_mw_stddev_24h,
            stddev_samp(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS week_ahead_load_forecast_midpoint_mw_stddev_7d,
            week_ahead_load_forecast_midpoint_mw - lag(week_ahead_load_forecast_midpoint_mw, 1) OVER w AS week_ahead_load_forecast_midpoint_mw_delta_1h,
            week_ahead_load_forecast_midpoint_mw - lag(week_ahead_load_forecast_midpoint_mw, 24) OVER w AS week_ahead_load_forecast_midpoint_mw_delta_24h,





            lag(day_ahead_price_eur_mwh, 1) OVER w AS day_ahead_price_eur_mwh_lag_1h,
            lag(day_ahead_price_eur_mwh, 24) OVER w AS day_ahead_price_eur_mwh_lag_24h,
            lag(day_ahead_price_eur_mwh, 168) OVER w AS day_ahead_price_eur_mwh_lag_7d,
            avg(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_avg_24h,
            min(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_min_24h,
            max(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_max_24h,
            avg(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_avg_7d,
            stddev_samp(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_stddev_24h,
            stddev_samp(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_stddev_7d,
            day_ahead_price_eur_mwh - lag(day_ahead_price_eur_mwh, 1) OVER w AS day_ahead_price_eur_mwh_delta_1h,
            day_ahead_price_eur_mwh - lag(day_ahead_price_eur_mwh, 24) OVER w AS day_ahead_price_eur_mwh_delta_24h,

            lag(rebap_preis, 1) OVER w AS rebap_preis_lag_1h,
            lag(rebap_preis, 24) OVER w AS rebap_preis_lag_24h,
            lag(rebap_preis, 168) OVER w AS rebap_preis_lag_7d,
            avg(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS rebap_preis_avg_24h,
            min(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS rebap_preis_min_24h,
            max(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS rebap_preis_max_24h,
            avg(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS rebap_preis_avg_7d,
            stddev_samp(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS rebap_preis_stddev_24h,
            stddev_samp(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS rebap_preis_stddev_7d,
            rebap_preis - lag(rebap_preis, 1) OVER w AS rebap_preis_delta_1h,
            rebap_preis - lag(rebap_preis, 24) OVER w AS rebap_preis_delta_24h,

            lag(nrv_saldo_mw, 1) OVER w AS nrv_saldo_mw_lag_1h,
            lag(nrv_saldo_mw, 24) OVER w AS nrv_saldo_mw_lag_24h,
            lag(nrv_saldo_mw, 168) OVER w AS nrv_saldo_mw_lag_7d,
            avg(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS nrv_saldo_mw_avg_24h,
            min(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS nrv_saldo_mw_min_24h,
            max(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS nrv_saldo_mw_max_24h,
            avg(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS nrv_saldo_mw_avg_7d,
            stddev_samp(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS nrv_saldo_mw_stddev_24h,
            stddev_samp(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS nrv_saldo_mw_stddev_7d,
            nrv_saldo_mw - lag(nrv_saldo_mw, 1) OVER w AS nrv_saldo_mw_delta_1h,
            nrv_saldo_mw - lag(nrv_saldo_mw, 24) OVER w AS nrv_saldo_mw_delta_24h,

            -- Theoretical Open-Meteo valid-time/backcast ladder; issue times are intentionally ignored.
            lead(hourly_temperature_2m, 1) OVER w AS forecast_hourly_temperature_2m_lead_1h,
            lead(hourly_temperature_2m, 2) OVER w AS forecast_hourly_temperature_2m_lead_2h,
            lead(hourly_temperature_2m, 4) OVER w AS forecast_hourly_temperature_2m_lead_4h,
            lead(hourly_temperature_2m, 8) OVER w AS forecast_hourly_temperature_2m_lead_8h,
            lead(hourly_temperature_2m, 16) OVER w AS forecast_hourly_temperature_2m_lead_16h,
            lead(hourly_temperature_2m, 32) OVER w AS forecast_hourly_temperature_2m_lead_32h,
            lead(hourly_temperature_2m, 64) OVER w AS forecast_hourly_temperature_2m_lead_64h,
            lead(hourly_temperature_2m, 96) OVER w AS forecast_hourly_temperature_2m_lead_96h,
            lead(hourly_temperature_2m, 168) OVER w AS forecast_hourly_temperature_2m_lead_168h,

            lead(hourly_et0_fao_evapotranspiration, 1) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_1h,
            lead(hourly_et0_fao_evapotranspiration, 2) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_2h,
            lead(hourly_et0_fao_evapotranspiration, 4) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_4h,
            lead(hourly_et0_fao_evapotranspiration, 8) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_8h,
            lead(hourly_et0_fao_evapotranspiration, 16) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_16h,
            lead(hourly_et0_fao_evapotranspiration, 32) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_32h,
            lead(hourly_et0_fao_evapotranspiration, 64) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_64h,
            lead(hourly_et0_fao_evapotranspiration, 96) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_96h,
            lead(hourly_et0_fao_evapotranspiration, 168) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_168h,

            lead(hourly_rain, 1) OVER w AS forecast_hourly_rain_lead_1h,
            lead(hourly_rain, 2) OVER w AS forecast_hourly_rain_lead_2h,
            lead(hourly_rain, 4) OVER w AS forecast_hourly_rain_lead_4h,
            lead(hourly_rain, 8) OVER w AS forecast_hourly_rain_lead_8h,
            lead(hourly_rain, 16) OVER w AS forecast_hourly_rain_lead_16h,
            lead(hourly_rain, 32) OVER w AS forecast_hourly_rain_lead_32h,
            lead(hourly_rain, 64) OVER w AS forecast_hourly_rain_lead_64h,
            lead(hourly_rain, 96) OVER w AS forecast_hourly_rain_lead_96h,
            lead(hourly_rain, 168) OVER w AS forecast_hourly_rain_lead_168h,

            lead(hourly_snowfall, 1) OVER w AS forecast_hourly_snowfall_lead_1h,
            lead(hourly_snowfall, 2) OVER w AS forecast_hourly_snowfall_lead_2h,
            lead(hourly_snowfall, 4) OVER w AS forecast_hourly_snowfall_lead_4h,
            lead(hourly_snowfall, 8) OVER w AS forecast_hourly_snowfall_lead_8h,
            lead(hourly_snowfall, 16) OVER w AS forecast_hourly_snowfall_lead_16h,
            lead(hourly_snowfall, 32) OVER w AS forecast_hourly_snowfall_lead_32h,
            lead(hourly_snowfall, 64) OVER w AS forecast_hourly_snowfall_lead_64h,
            lead(hourly_snowfall, 96) OVER w AS forecast_hourly_snowfall_lead_96h,
            lead(hourly_snowfall, 168) OVER w AS forecast_hourly_snowfall_lead_168h,

            lead(hourly_snow_depth, 1) OVER w AS forecast_hourly_snow_depth_lead_1h,
            lead(hourly_snow_depth, 2) OVER w AS forecast_hourly_snow_depth_lead_2h,
            lead(hourly_snow_depth, 4) OVER w AS forecast_hourly_snow_depth_lead_4h,
            lead(hourly_snow_depth, 8) OVER w AS forecast_hourly_snow_depth_lead_8h,
            lead(hourly_snow_depth, 16) OVER w AS forecast_hourly_snow_depth_lead_16h,
            lead(hourly_snow_depth, 32) OVER w AS forecast_hourly_snow_depth_lead_32h,
            lead(hourly_snow_depth, 64) OVER w AS forecast_hourly_snow_depth_lead_64h,
            lead(hourly_snow_depth, 96) OVER w AS forecast_hourly_snow_depth_lead_96h,
            lead(hourly_snow_depth, 168) OVER w AS forecast_hourly_snow_depth_lead_168h,

            lead(hourly_dew_point_2m, 1) OVER w AS forecast_hourly_dew_point_2m_lead_1h,
            lead(hourly_dew_point_2m, 2) OVER w AS forecast_hourly_dew_point_2m_lead_2h,
            lead(hourly_dew_point_2m, 4) OVER w AS forecast_hourly_dew_point_2m_lead_4h,
            lead(hourly_dew_point_2m, 8) OVER w AS forecast_hourly_dew_point_2m_lead_8h,
            lead(hourly_dew_point_2m, 16) OVER w AS forecast_hourly_dew_point_2m_lead_16h,
            lead(hourly_dew_point_2m, 32) OVER w AS forecast_hourly_dew_point_2m_lead_32h,
            lead(hourly_dew_point_2m, 64) OVER w AS forecast_hourly_dew_point_2m_lead_64h,
            lead(hourly_dew_point_2m, 96) OVER w AS forecast_hourly_dew_point_2m_lead_96h,
            lead(hourly_dew_point_2m, 168) OVER w AS forecast_hourly_dew_point_2m_lead_168h,

            lead(hourly_relative_humidity_2m, 1) OVER w AS forecast_hourly_relative_humidity_2m_lead_1h,
            lead(hourly_relative_humidity_2m, 2) OVER w AS forecast_hourly_relative_humidity_2m_lead_2h,
            lead(hourly_relative_humidity_2m, 4) OVER w AS forecast_hourly_relative_humidity_2m_lead_4h,
            lead(hourly_relative_humidity_2m, 8) OVER w AS forecast_hourly_relative_humidity_2m_lead_8h,
            lead(hourly_relative_humidity_2m, 16) OVER w AS forecast_hourly_relative_humidity_2m_lead_16h,
            lead(hourly_relative_humidity_2m, 32) OVER w AS forecast_hourly_relative_humidity_2m_lead_32h,
            lead(hourly_relative_humidity_2m, 64) OVER w AS forecast_hourly_relative_humidity_2m_lead_64h,
            lead(hourly_relative_humidity_2m, 96) OVER w AS forecast_hourly_relative_humidity_2m_lead_96h,
            lead(hourly_relative_humidity_2m, 168) OVER w AS forecast_hourly_relative_humidity_2m_lead_168h,

            lead(hourly_weather_code, 1) OVER w AS forecast_hourly_weather_code_lead_1h,
            lead(hourly_weather_code, 2) OVER w AS forecast_hourly_weather_code_lead_2h,
            lead(hourly_weather_code, 4) OVER w AS forecast_hourly_weather_code_lead_4h,
            lead(hourly_weather_code, 8) OVER w AS forecast_hourly_weather_code_lead_8h,
            lead(hourly_weather_code, 16) OVER w AS forecast_hourly_weather_code_lead_16h,
            lead(hourly_weather_code, 32) OVER w AS forecast_hourly_weather_code_lead_32h,
            lead(hourly_weather_code, 64) OVER w AS forecast_hourly_weather_code_lead_64h,
            lead(hourly_weather_code, 96) OVER w AS forecast_hourly_weather_code_lead_96h,
            lead(hourly_weather_code, 168) OVER w AS forecast_hourly_weather_code_lead_168h,

            lead(hourly_cloud_cover, 1) OVER w AS forecast_hourly_cloud_cover_lead_1h,
            lead(hourly_cloud_cover, 2) OVER w AS forecast_hourly_cloud_cover_lead_2h,
            lead(hourly_cloud_cover, 4) OVER w AS forecast_hourly_cloud_cover_lead_4h,
            lead(hourly_cloud_cover, 8) OVER w AS forecast_hourly_cloud_cover_lead_8h,
            lead(hourly_cloud_cover, 16) OVER w AS forecast_hourly_cloud_cover_lead_16h,
            lead(hourly_cloud_cover, 32) OVER w AS forecast_hourly_cloud_cover_lead_32h,
            lead(hourly_cloud_cover, 64) OVER w AS forecast_hourly_cloud_cover_lead_64h,
            lead(hourly_cloud_cover, 96) OVER w AS forecast_hourly_cloud_cover_lead_96h,
            lead(hourly_cloud_cover, 168) OVER w AS forecast_hourly_cloud_cover_lead_168h,

            lead(hourly_wind_speed_10m, 1) OVER w AS forecast_hourly_wind_speed_10m_lead_1h,
            lead(hourly_wind_speed_10m, 2) OVER w AS forecast_hourly_wind_speed_10m_lead_2h,
            lead(hourly_wind_speed_10m, 4) OVER w AS forecast_hourly_wind_speed_10m_lead_4h,
            lead(hourly_wind_speed_10m, 8) OVER w AS forecast_hourly_wind_speed_10m_lead_8h,
            lead(hourly_wind_speed_10m, 16) OVER w AS forecast_hourly_wind_speed_10m_lead_16h,
            lead(hourly_wind_speed_10m, 32) OVER w AS forecast_hourly_wind_speed_10m_lead_32h,
            lead(hourly_wind_speed_10m, 64) OVER w AS forecast_hourly_wind_speed_10m_lead_64h,
            lead(hourly_wind_speed_10m, 96) OVER w AS forecast_hourly_wind_speed_10m_lead_96h,
            lead(hourly_wind_speed_10m, 168) OVER w AS forecast_hourly_wind_speed_10m_lead_168h,

            lead(hourly_soil_temperature_0_to_7cm, 1) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_1h,
            lead(hourly_soil_temperature_0_to_7cm, 2) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_2h,
            lead(hourly_soil_temperature_0_to_7cm, 4) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_4h,
            lead(hourly_soil_temperature_0_to_7cm, 8) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_8h,
            lead(hourly_soil_temperature_0_to_7cm, 16) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_16h,
            lead(hourly_soil_temperature_0_to_7cm, 32) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_32h,
            lead(hourly_soil_temperature_0_to_7cm, 64) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_64h,
            lead(hourly_soil_temperature_0_to_7cm, 96) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_96h,
            lead(hourly_soil_temperature_0_to_7cm, 168) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_168h,

            lead(hourly_soil_moisture_0_to_7cm, 1) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_1h,
            lead(hourly_soil_moisture_0_to_7cm, 2) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_2h,
            lead(hourly_soil_moisture_0_to_7cm, 4) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_4h,
            lead(hourly_soil_moisture_0_to_7cm, 8) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_8h,
            lead(hourly_soil_moisture_0_to_7cm, 16) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_16h,
            lead(hourly_soil_moisture_0_to_7cm, 32) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_32h,
            lead(hourly_soil_moisture_0_to_7cm, 64) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_64h,
            lead(hourly_soil_moisture_0_to_7cm, 96) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_96h,
            lead(hourly_soil_moisture_0_to_7cm, 168) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_168h,

            lead(hourly_soil_moisture_7_to_28cm, 1) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_1h,
            lead(hourly_soil_moisture_7_to_28cm, 2) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_2h,
            lead(hourly_soil_moisture_7_to_28cm, 4) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_4h,
            lead(hourly_soil_moisture_7_to_28cm, 8) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_8h,
            lead(hourly_soil_moisture_7_to_28cm, 16) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_16h,
            lead(hourly_soil_moisture_7_to_28cm, 32) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_32h,
            lead(hourly_soil_moisture_7_to_28cm, 64) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_64h,
            lead(hourly_soil_moisture_7_to_28cm, 96) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_96h,
            lead(hourly_soil_moisture_7_to_28cm, 168) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_168h,

            lead(hourly_soil_temperature_7_to_28cm, 1) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_1h,
            lead(hourly_soil_temperature_7_to_28cm, 2) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_2h,
            lead(hourly_soil_temperature_7_to_28cm, 4) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_4h,
            lead(hourly_soil_temperature_7_to_28cm, 8) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_8h,
            lead(hourly_soil_temperature_7_to_28cm, 16) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_16h,
            lead(hourly_soil_temperature_7_to_28cm, 32) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_32h,
            lead(hourly_soil_temperature_7_to_28cm, 64) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_64h,
            lead(hourly_soil_temperature_7_to_28cm, 96) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_96h,
            lead(hourly_soil_temperature_7_to_28cm, 168) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_168h,

            lead(hourly_soil_moisture_28_to_100cm, 1) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_1h,
            lead(hourly_soil_moisture_28_to_100cm, 2) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_2h,
            lead(hourly_soil_moisture_28_to_100cm, 4) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_4h,
            lead(hourly_soil_moisture_28_to_100cm, 8) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_8h,
            lead(hourly_soil_moisture_28_to_100cm, 16) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_16h,
            lead(hourly_soil_moisture_28_to_100cm, 32) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_32h,
            lead(hourly_soil_moisture_28_to_100cm, 64) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_64h,
            lead(hourly_soil_moisture_28_to_100cm, 96) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_96h,
            lead(hourly_soil_moisture_28_to_100cm, 168) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_168h,

            lead(hourly_soil_moisture_100_to_255cm, 1) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_1h,
            lead(hourly_soil_moisture_100_to_255cm, 2) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_2h,
            lead(hourly_soil_moisture_100_to_255cm, 4) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_4h,
            lead(hourly_soil_moisture_100_to_255cm, 8) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_8h,
            lead(hourly_soil_moisture_100_to_255cm, 16) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_16h,
            lead(hourly_soil_moisture_100_to_255cm, 32) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_32h,
            lead(hourly_soil_moisture_100_to_255cm, 64) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_64h,
            lead(hourly_soil_moisture_100_to_255cm, 96) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_96h,
            lead(hourly_soil_moisture_100_to_255cm, 168) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_168h,

            lead(hourly_soil_temperature_28_to_100cm, 1) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_1h,
            lead(hourly_soil_temperature_28_to_100cm, 2) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_2h,
            lead(hourly_soil_temperature_28_to_100cm, 4) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_4h,
            lead(hourly_soil_temperature_28_to_100cm, 8) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_8h,
            lead(hourly_soil_temperature_28_to_100cm, 16) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_16h,
            lead(hourly_soil_temperature_28_to_100cm, 32) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_32h,
            lead(hourly_soil_temperature_28_to_100cm, 64) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_64h,
            lead(hourly_soil_temperature_28_to_100cm, 96) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_96h,
            lead(hourly_soil_temperature_28_to_100cm, 168) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_168h,

            lead(hourly_soil_temperature_100_to_255cm, 1) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_1h,
            lead(hourly_soil_temperature_100_to_255cm, 2) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_2h,
            lead(hourly_soil_temperature_100_to_255cm, 4) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_4h,
            lead(hourly_soil_temperature_100_to_255cm, 8) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_8h,
            lead(hourly_soil_temperature_100_to_255cm, 16) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_16h,
            lead(hourly_soil_temperature_100_to_255cm, 32) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_32h,
            lead(hourly_soil_temperature_100_to_255cm, 64) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_64h,
            lead(hourly_soil_temperature_100_to_255cm, 96) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_96h,
            lead(hourly_soil_temperature_100_to_255cm, 168) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_168h,

            lag(unplanned_outage, 1) OVER w AS unplanned_outage_lag_1h,
            lag(unplanned_outage, 24) OVER w AS unplanned_outage_lag_24h,
            lag(unplanned_outage, 168) OVER w AS unplanned_outage_lag_7d,
            sum(CASE WHEN unplanned_outage THEN 1 ELSE 0 END)
                OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS unplanned_outage_count_prev_24h,
            sum(CASE WHEN unplanned_outage THEN 1 ELSE 0 END)
                OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS unplanned_outage_count_prev_7d,
            avg(CASE WHEN unplanned_outage THEN 1.0::double precision ELSE 0.0::double precision END)
                OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS unplanned_outage_ratio_prev_24h,
            avg(CASE WHEN unplanned_outage THEN 1.0::double precision ELSE 0.0::double precision END)
                OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS unplanned_outage_ratio_prev_7d
        FROM base
        WINDOW w AS (PARTITION BY base.resource_eic ORDER BY base."timestamp")
    )
    SELECT
        *
    FROM features
), analytics_features AS NOT MATERIALIZED (
    WITH base AS NOT MATERIALIZED (
        SELECT
            t.resource_eic,
            t.unplanned_outage,
            t.lat,
            t.lon,
            t.nearest_station_number,
            t."timestamp",
            t.pegel_wert,
            avg(t.pegel_wert) OVER (
                PARTITION BY t.resource_eic
                ORDER BY t."timestamp"
                RANGE BETWEEN INTERVAL '23 hours' PRECEDING AND CURRENT ROW
            ) AS pegel_wert_24h_avg,
            CASE
                WHEN t.pegel_wert IS NULL THEN NULL::double precision
                ELSE COALESCE(
                    (rank() OVER (PARTITION BY t.resource_eic ORDER BY t.pegel_wert) - 1)::double precision
                        / NULLIF(count(t.pegel_wert) OVER (PARTITION BY t.resource_eic) - 1, 0)::double precision,
                    0::double precision
                )
            END AS pegel_relativer_rang,
            CASE
                WHEN t.pegel_wert IS NULL OR m.quantile_1_percent IS NULL THEN NULL::text
                WHEN t.pegel_wert::double precision <= m.quantile_1_percent THEN 'p01'::text
                WHEN t.pegel_wert::double precision <= m.quantile_10_percent THEN 'p10'::text
                WHEN t.pegel_wert::double precision <= m.quantile_25_percent THEN 'p25'::text
                WHEN t.pegel_wert::double precision <= m.quantile_50_percent THEN 'p50'::text
                WHEN t.pegel_wert::double precision <= m.quantile_75_percent THEN 'p75'::text
                WHEN t.pegel_wert::double precision <= m.quantile_90_percent THEN 'p90'::text
                WHEN t.pegel_wert::double precision <= m.quantile_99_percent THEN 'p99'::text
                ELSE 'p100'::text
            END AS monthly_quantile_class,
            CASE
                WHEN t.pegel_wert IS NULL OR o.quantile_1_percent IS NULL THEN NULL::text
                WHEN t.pegel_wert::double precision <= o.quantile_1_percent THEN 'p01'::text
                WHEN t.pegel_wert::double precision <= o.quantile_10_percent THEN 'p10'::text
                WHEN t.pegel_wert::double precision <= o.quantile_25_percent THEN 'p25'::text
                WHEN t.pegel_wert::double precision <= o.quantile_50_percent THEN 'p50'::text
                WHEN t.pegel_wert::double precision <= o.quantile_75_percent THEN 'p75'::text
                WHEN t.pegel_wert::double precision <= o.quantile_90_percent THEN 'p90'::text
                WHEN t.pegel_wert::double precision <= o.quantile_99_percent THEN 'p99'::text
                ELSE 'p100'::text
            END AS overall_quantile_class,
            t.nominal_power_mw,
            t.nominal_power_mw_missing,
            t.state,
            t.distance_to_station_km,
            t.is_holiday,
            t.is_observed_study_hour,
            t.real_hourly_temperature_2m AS hourly_temperature_2m,
            t.real_hourly_et0_fao_evapotranspiration AS hourly_et0_fao_evapotranspiration,
            t.real_hourly_rain AS hourly_rain,
            t.real_hourly_snowfall AS hourly_snowfall,
            t.real_hourly_snow_depth AS hourly_snow_depth,
            t.real_hourly_dew_point_2m AS hourly_dew_point_2m,
            t.real_hourly_relative_humidity_2m AS hourly_relative_humidity_2m,
            t.real_hourly_weather_code AS hourly_weather_code,
            t.real_hourly_cloud_cover AS hourly_cloud_cover,
            t.real_hourly_wind_speed_10m AS hourly_wind_speed_10m,
            t.real_hourly_soil_temperature_0_to_7cm AS hourly_soil_temperature_0_to_7cm,
            t.real_hourly_soil_moisture_0_to_7cm AS hourly_soil_moisture_0_to_7cm,
            t.real_hourly_soil_moisture_7_to_28cm AS hourly_soil_moisture_7_to_28cm,
            t.real_hourly_soil_temperature_7_to_28cm AS hourly_soil_temperature_7_to_28cm,
            t.real_hourly_soil_moisture_28_to_100cm AS hourly_soil_moisture_28_to_100cm,
            t.real_hourly_soil_moisture_100_to_255cm AS hourly_soil_moisture_100_to_255cm,
            t.real_hourly_soil_temperature_28_to_100cm AS hourly_soil_temperature_28_to_100cm,
            t.real_hourly_soil_temperature_100_to_255cm AS hourly_soil_temperature_100_to_255cm,
            t.real_daily_weather_code AS daily_weather_code,
            t.real_daily_temperature_2m_mean AS daily_temperature_2m_mean,
            t.real_daily_temperature_2m_max AS daily_temperature_2m_max,
            t.real_daily_temperature_2m_min AS daily_temperature_2m_min,
            t.real_daily_sunshine_duration AS daily_sunshine_duration,
            t.real_daily_sunrise AS daily_sunrise,
            t.real_daily_sunset AS daily_sunset,
            t.real_daily_precipitation_sum AS daily_precipitation_sum,
            t.real_daily_rain_sum AS daily_rain_sum,
            t.real_daily_snowfall_sum AS daily_snowfall_sum,
            t.real_daily_shortwave_radiation_sum AS daily_shortwave_radiation_sum,
            t.real_daily_et0_fao_evapotranspiration AS daily_et0_fao_evapotranspiration,
            t.real_daily_wind_speed_10m_max AS daily_wind_speed_10m_max,
            t.actual_generation_biomass,
            t.actual_generation_brown_coal,
            t.actual_generation_coal_gas,
            t.actual_generation_gas,
            t.actual_generation_hard_coal,
            t.actual_generation_oil,
            t.actual_generation_geothermal,
            t.actual_generation_hydro_pumped_storage,
            t.actual_generation_hydro_run_of_river,
            t.actual_generation_hydro_reservoir,
            t.actual_generation_nuclear,
            t.actual_generation_solar,
            t.actual_generation_waste,
            t.actual_generation_wind_offshore,
            t.actual_generation_wind_onshore,
            t.actual_generation_other,
            t.actual_generation_other_renewable,
            t.day_ahead_load_total_forecast_mw,
            t.day_ahead_solar_generation_forecast_mw,
            t.day_ahead_wind_offshore_generation_forecast_mw,
            t.day_ahead_wind_onshore_generation_forecast_mw,
            t.day_ahead_residual_load_forecast_mw,
            t.week_ahead_load_forecast_min_mw,
            t.week_ahead_load_forecast_max_mw,
            t.week_ahead_load_forecast_midpoint_mw,
            t.day_ahead_price_eur_mwh,
            t.rebap_preis,
            t.nrv_saldo_mw
        FROM analytics.timeseries t
        LEFT JOIN pegel_online.water_level_reference_stats_monthly m
          ON t.nearest_station_number::text = m.pegel_nr::text
         AND EXTRACT(month FROM t."timestamp") = m.monat
        LEFT JOIN pegel_online.water_level_reference_stats_overall o
          ON t.nearest_station_number::text = o.pegel_nr::text
        WHERE t.is_observed_study_hour IS TRUE
    ), outage_start_flags AS NOT MATERIALIZED (
        SELECT
            t.resource_eic,
            t."timestamp",
            COALESCE(t.unplanned_outage, false) AS unplanned_outage_active,
            COALESCE(t.unplanned_outage, false)
                AND lag(t."timestamp") OVER w
                    = t."timestamp" - INTERVAL '1 hour'
                AND lag(COALESCE(t.unplanned_outage, false)) OVER w IS FALSE
                AS new_unplanned_outage_start,
            -- On the unique hourly observed grid, row n at t+n proves complete support.
            CASE
                WHEN lead(t."timestamp", 1) OVER w
                        = t."timestamp" + INTERVAL '1 hour'
                THEN 1::bigint
                ELSE 0::bigint
            END AS observed_study_hours_next_1h,
            CASE
                WHEN lead(t."timestamp", 2) OVER w
                        = t."timestamp" + INTERVAL '2 hours'
                THEN 2::bigint
                ELSE 0::bigint
            END AS observed_study_hours_next_2h,
            CASE
                WHEN lead(t."timestamp", 4) OVER w
                        = t."timestamp" + INTERVAL '4 hours'
                THEN 4::bigint
                ELSE 0::bigint
            END AS observed_study_hours_next_4h,
            CASE
                WHEN lead(t."timestamp", 8) OVER w
                        = t."timestamp" + INTERVAL '8 hours'
                THEN 8::bigint
                ELSE 0::bigint
            END AS observed_study_hours_next_8h,
            CASE
                WHEN lead(t."timestamp", 16) OVER w
                        = t."timestamp" + INTERVAL '16 hours'
                THEN 16::bigint
                ELSE 0::bigint
            END AS observed_study_hours_next_16h,
            CASE
                WHEN lead(t."timestamp", 32) OVER w
                        = t."timestamp" + INTERVAL '32 hours'
                THEN 32::bigint
                ELSE 0::bigint
            END AS observed_study_hours_next_32h,
            CASE
                WHEN lead(t."timestamp", 64) OVER w
                        = t."timestamp" + INTERVAL '64 hours'
                THEN 64::bigint
                ELSE 0::bigint
            END AS observed_study_hours_next_64h,
            CASE
                WHEN lead(t."timestamp", 96) OVER w
                        = t."timestamp" + INTERVAL '96 hours'
                THEN 96::bigint
                ELSE 0::bigint
            END AS observed_study_hours_next_96h,
            CASE
                WHEN lead(t."timestamp", 168) OVER w
                        = t."timestamp" + INTERVAL '168 hours'
                THEN 168::bigint
                ELSE 0::bigint
            END AS observed_study_hours_next_168h
        FROM analytics.timeseries AS t
        WHERE t.is_observed_study_hour IS TRUE
        WINDOW w AS (PARTITION BY t.resource_eic ORDER BY t."timestamp")
    ), targets AS NOT MATERIALIZED (
        SELECT
            outage_start_flags.resource_eic,
            outage_start_flags."timestamp",
            CASE
                WHEN observed_study_hours_next_1h = 1
                    THEN COALESCE(bool_or(new_unplanned_outage_start) OVER w_next_0_1h, false)
                ELSE NULL::boolean
            END AS new_unplanned_outage_start_next_0_1h,
            CASE
                WHEN observed_study_hours_next_2h = 2
                    THEN COALESCE(bool_or(new_unplanned_outage_start) OVER w_next_1_2h, false)
                ELSE NULL::boolean
            END AS new_unplanned_outage_start_next_1_2h,
            CASE
                WHEN observed_study_hours_next_4h = 4
                    THEN COALESCE(bool_or(new_unplanned_outage_start) OVER w_next_2_4h, false)
                ELSE NULL::boolean
            END AS new_unplanned_outage_start_next_2_4h,
            CASE
                WHEN observed_study_hours_next_8h = 8
                    THEN COALESCE(bool_or(new_unplanned_outage_start) OVER w_next_4_8h, false)
                ELSE NULL::boolean
            END AS new_unplanned_outage_start_next_4_8h,
            CASE
                WHEN observed_study_hours_next_16h = 16
                    THEN COALESCE(bool_or(new_unplanned_outage_start) OVER w_next_8_16h, false)
                ELSE NULL::boolean
            END AS new_unplanned_outage_start_next_8_16h,
            CASE
                WHEN observed_study_hours_next_32h = 32
                    THEN COALESCE(bool_or(new_unplanned_outage_start) OVER w_next_16_32h, false)
                ELSE NULL::boolean
            END AS new_unplanned_outage_start_next_16_32h,
            CASE
                WHEN observed_study_hours_next_64h = 64
                    THEN COALESCE(bool_or(new_unplanned_outage_start) OVER w_next_32_64h, false)
                ELSE NULL::boolean
            END AS new_unplanned_outage_start_next_32_64h,
            CASE
                WHEN observed_study_hours_next_96h = 96
                    THEN COALESCE(bool_or(new_unplanned_outage_start) OVER w_next_64_96h, false)
                ELSE NULL::boolean
            END AS new_unplanned_outage_start_next_64_96h,
            CASE
                WHEN observed_study_hours_next_168h = 168
                    THEN COALESCE(bool_or(new_unplanned_outage_start) OVER w_next_96_168h, false)
                ELSE NULL::boolean
            END AS new_unplanned_outage_start_next_96_168h,
            CASE
                WHEN observed_study_hours_next_1h = 1
                    THEN COALESCE(bool_or(unplanned_outage_active) OVER w_next_0_1h, false)
                ELSE NULL::boolean
            END AS unplanned_outage_active_next_0_1h,
            CASE
                WHEN observed_study_hours_next_2h = 2
                    THEN COALESCE(bool_or(unplanned_outage_active) OVER w_next_1_2h, false)
                ELSE NULL::boolean
            END AS unplanned_outage_active_next_1_2h,
            CASE
                WHEN observed_study_hours_next_4h = 4
                    THEN COALESCE(bool_or(unplanned_outage_active) OVER w_next_2_4h, false)
                ELSE NULL::boolean
            END AS unplanned_outage_active_next_2_4h,
            CASE
                WHEN observed_study_hours_next_8h = 8
                    THEN COALESCE(bool_or(unplanned_outage_active) OVER w_next_4_8h, false)
                ELSE NULL::boolean
            END AS unplanned_outage_active_next_4_8h,
            CASE
                WHEN observed_study_hours_next_16h = 16
                    THEN COALESCE(bool_or(unplanned_outage_active) OVER w_next_8_16h, false)
                ELSE NULL::boolean
            END AS unplanned_outage_active_next_8_16h,
            CASE
                WHEN observed_study_hours_next_32h = 32
                    THEN COALESCE(bool_or(unplanned_outage_active) OVER w_next_16_32h, false)
                ELSE NULL::boolean
            END AS unplanned_outage_active_next_16_32h,
            CASE
                WHEN observed_study_hours_next_64h = 64
                    THEN COALESCE(bool_or(unplanned_outage_active) OVER w_next_32_64h, false)
                ELSE NULL::boolean
            END AS unplanned_outage_active_next_32_64h,
            CASE
                WHEN observed_study_hours_next_96h = 96
                    THEN COALESCE(bool_or(unplanned_outage_active) OVER w_next_64_96h, false)
                ELSE NULL::boolean
            END AS unplanned_outage_active_next_64_96h,
            CASE
                WHEN observed_study_hours_next_168h = 168
                    THEN COALESCE(bool_or(unplanned_outage_active) OVER w_next_96_168h, false)
                ELSE NULL::boolean
            END AS unplanned_outage_active_next_96_168h
        FROM outage_start_flags
        WINDOW
            w_next_0_1h AS (
                PARTITION BY resource_eic
                ORDER BY "timestamp"
                RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '1 hour' FOLLOWING
            ),
            w_next_1_2h AS (
                PARTITION BY resource_eic
                ORDER BY "timestamp"
                RANGE BETWEEN INTERVAL '2 hours' FOLLOWING AND INTERVAL '2 hours' FOLLOWING
            ),
            w_next_2_4h AS (
                PARTITION BY resource_eic
                ORDER BY "timestamp"
                RANGE BETWEEN INTERVAL '3 hours' FOLLOWING AND INTERVAL '4 hours' FOLLOWING
            ),
            w_next_4_8h AS (
                PARTITION BY resource_eic
                ORDER BY "timestamp"
                RANGE BETWEEN INTERVAL '5 hours' FOLLOWING AND INTERVAL '8 hours' FOLLOWING
            ),
            w_next_8_16h AS (
                PARTITION BY resource_eic
                ORDER BY "timestamp"
                RANGE BETWEEN INTERVAL '9 hours' FOLLOWING AND INTERVAL '16 hours' FOLLOWING
            ),
            w_next_16_32h AS (
                PARTITION BY resource_eic
                ORDER BY "timestamp"
                RANGE BETWEEN INTERVAL '17 hours' FOLLOWING AND INTERVAL '32 hours' FOLLOWING
            ),
            w_next_32_64h AS (
                PARTITION BY resource_eic
                ORDER BY "timestamp"
                RANGE BETWEEN INTERVAL '33 hours' FOLLOWING AND INTERVAL '64 hours' FOLLOWING
            ),
            w_next_64_96h AS (
                PARTITION BY resource_eic
                ORDER BY "timestamp"
                RANGE BETWEEN INTERVAL '65 hours' FOLLOWING AND INTERVAL '96 hours' FOLLOWING
            ),
            w_next_96_168h AS (
                PARTITION BY resource_eic
                ORDER BY "timestamp"
                RANGE BETWEEN INTERVAL '97 hours' FOLLOWING AND INTERVAL '168 hours' FOLLOWING
            )
    ), features AS NOT MATERIALIZED (
        SELECT
            base.*,
            sum(CASE WHEN unplanned_outage THEN 1 ELSE 0 END)
                OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS unplanned_outage_count_prev_24h,
            sum(CASE WHEN unplanned_outage THEN 1 ELSE 0 END)
                OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS unplanned_outage_count_prev_7d,
            avg(CASE WHEN unplanned_outage THEN 1.0::double precision ELSE 0.0::double precision END)
                OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS unplanned_outage_ratio_prev_24h,
            avg(CASE WHEN unplanned_outage THEN 1.0::double precision ELSE 0.0::double precision END)
                OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS unplanned_outage_ratio_prev_7d,

            avg(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_avg_prev_24h,
            min(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_min_prev_24h,
            max(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_max_prev_24h,
            stddev_samp(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_stddev_prev_24h,
            avg(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_avg_prev_7d,
            stddev_samp(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_stddev_prev_7d,
            avg(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS pegel_wert_avg_next_24h,
            min(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS pegel_wert_min_next_24h,
            max(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS pegel_wert_max_next_24h,
            stddev_samp(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS pegel_wert_stddev_next_24h,
            avg(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS pegel_wert_avg_next_7d,
            stddev_samp(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS pegel_wert_stddev_next_7d,
            pegel_wert - lag(pegel_wert, 1) OVER w AS pegel_wert_delta_prev_1h,
            lead(pegel_wert, 1) OVER w - pegel_wert AS pegel_wert_delta_next_1h,

            lag(hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_lag_1h,
            lag(hourly_temperature_2m, 24) OVER w AS hourly_temperature_2m_lag_24h,
            lag(hourly_temperature_2m, 168) OVER w AS hourly_temperature_2m_lag_7d,
            avg(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_avg_prev_24h,
            min(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_min_prev_24h,
            max(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_max_prev_24h,
            stddev_samp(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_stddev_prev_24h,
            avg(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_avg_prev_7d,
            stddev_samp(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_temperature_2m_stddev_prev_7d,
            avg(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_temperature_2m_avg_next_24h,
            min(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_temperature_2m_min_next_24h,
            max(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_temperature_2m_max_next_24h,
            stddev_samp(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_temperature_2m_stddev_next_24h,
            avg(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS hourly_temperature_2m_avg_next_7d,
            stddev_samp(hourly_temperature_2m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS hourly_temperature_2m_stddev_next_7d,
            hourly_temperature_2m - lag(hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_delta_prev_1h,
            lead(hourly_temperature_2m, 1) OVER w - hourly_temperature_2m AS hourly_temperature_2m_delta_next_1h,

            lag(hourly_rain, 1) OVER w AS hourly_rain_lag_1h,
            lag(hourly_rain, 24) OVER w AS hourly_rain_lag_24h,
            lag(hourly_rain, 168) OVER w AS hourly_rain_lag_7d,
            avg(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_avg_prev_24h,
            sum(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_sum_prev_24h,
            max(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_max_prev_24h,
            avg(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_avg_prev_7d,
            sum(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_rain_sum_prev_7d,
            avg(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_rain_avg_next_24h,
            sum(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_rain_sum_next_24h,
            max(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_rain_max_next_24h,
            avg(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS hourly_rain_avg_next_7d,
            sum(hourly_rain) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS hourly_rain_sum_next_7d,

            lag(hourly_wind_speed_10m, 1) OVER w AS hourly_wind_speed_10m_lag_1h,
            lag(hourly_wind_speed_10m, 24) OVER w AS hourly_wind_speed_10m_lag_24h,
            lag(hourly_wind_speed_10m, 168) OVER w AS hourly_wind_speed_10m_lag_7d,
            avg(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_wind_speed_10m_avg_prev_24h,
            max(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_wind_speed_10m_max_prev_24h,
            stddev_samp(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_wind_speed_10m_stddev_prev_24h,
            avg(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_wind_speed_10m_avg_prev_7d,
            stddev_samp(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS hourly_wind_speed_10m_stddev_prev_7d,
            avg(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_wind_speed_10m_avg_next_24h,
            max(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_wind_speed_10m_max_next_24h,
            stddev_samp(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS hourly_wind_speed_10m_stddev_next_24h,
            avg(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS hourly_wind_speed_10m_avg_next_7d,
            stddev_samp(hourly_wind_speed_10m) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS hourly_wind_speed_10m_stddev_next_7d,

            -- Historical features already expose the system-series lags. The
            -- analytics branch needs only leads and surrounding aggregates.
            lead(actual_generation_brown_coal, 1) OVER w AS actual_generation_brown_coal_lead_1h,
            lead(actual_generation_brown_coal, 24) OVER w AS actual_generation_brown_coal_lead_24h,
            lead(actual_generation_brown_coal, 168) OVER w AS actual_generation_brown_coal_lead_7d,
            avg(actual_generation_brown_coal) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_brown_coal_avg_prev_24h,
            avg(actual_generation_brown_coal) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_brown_coal_avg_prev_7d,
            avg(actual_generation_brown_coal) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS actual_generation_brown_coal_avg_next_24h,
            avg(actual_generation_brown_coal) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS actual_generation_brown_coal_avg_next_7d,
            lead(actual_generation_gas, 1) OVER w AS actual_generation_gas_lead_1h,
            lead(actual_generation_gas, 24) OVER w AS actual_generation_gas_lead_24h,
            lead(actual_generation_gas, 168) OVER w AS actual_generation_gas_lead_7d,
            avg(actual_generation_gas) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_gas_avg_prev_24h,
            avg(actual_generation_gas) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_gas_avg_prev_7d,
            avg(actual_generation_gas) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS actual_generation_gas_avg_next_24h,
            avg(actual_generation_gas) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS actual_generation_gas_avg_next_7d,
            lead(actual_generation_hard_coal, 1) OVER w AS actual_generation_hard_coal_lead_1h,
            lead(actual_generation_hard_coal, 24) OVER w AS actual_generation_hard_coal_lead_24h,
            lead(actual_generation_hard_coal, 168) OVER w AS actual_generation_hard_coal_lead_7d,
            avg(actual_generation_hard_coal) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hard_coal_avg_prev_24h,
            avg(actual_generation_hard_coal) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hard_coal_avg_prev_7d,
            avg(actual_generation_hard_coal) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS actual_generation_hard_coal_avg_next_24h,
            avg(actual_generation_hard_coal) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS actual_generation_hard_coal_avg_next_7d,
            lead(actual_generation_hydro_run_of_river, 1) OVER w AS actual_generation_hydro_run_of_river_lead_1h,
            lead(actual_generation_hydro_run_of_river, 24) OVER w AS actual_generation_hydro_run_of_river_lead_24h,
            lead(actual_generation_hydro_run_of_river, 168) OVER w AS actual_generation_hydro_run_of_river_lead_7d,
            avg(actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_run_of_river_avg_prev_24h,
            avg(actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_run_of_river_avg_prev_7d,
            avg(actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS actual_generation_hydro_run_of_river_avg_next_24h,
            avg(actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS actual_generation_hydro_run_of_river_avg_next_7d,
            lead(actual_generation_hydro_reservoir, 1) OVER w AS actual_generation_hydro_reservoir_lead_1h,
            lead(actual_generation_hydro_reservoir, 24) OVER w AS actual_generation_hydro_reservoir_lead_24h,
            lead(actual_generation_hydro_reservoir, 168) OVER w AS actual_generation_hydro_reservoir_lead_7d,
            avg(actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_reservoir_avg_prev_24h,
            avg(actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_hydro_reservoir_avg_prev_7d,
            avg(actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS actual_generation_hydro_reservoir_avg_next_24h,
            avg(actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS actual_generation_hydro_reservoir_avg_next_7d,
            lead(actual_generation_nuclear, 1) OVER w AS actual_generation_nuclear_lead_1h,
            lead(actual_generation_nuclear, 24) OVER w AS actual_generation_nuclear_lead_24h,
            lead(actual_generation_nuclear, 168) OVER w AS actual_generation_nuclear_lead_7d,
            avg(actual_generation_nuclear) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_nuclear_avg_prev_24h,
            avg(actual_generation_nuclear) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_nuclear_avg_prev_7d,
            avg(actual_generation_nuclear) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS actual_generation_nuclear_avg_next_24h,
            avg(actual_generation_nuclear) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS actual_generation_nuclear_avg_next_7d,
            lead(actual_generation_solar, 1) OVER w AS actual_generation_solar_lead_1h,
            lead(actual_generation_solar, 24) OVER w AS actual_generation_solar_lead_24h,
            lead(actual_generation_solar, 168) OVER w AS actual_generation_solar_lead_7d,
            avg(actual_generation_solar) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_solar_avg_prev_24h,
            avg(actual_generation_solar) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_solar_avg_prev_7d,
            avg(actual_generation_solar) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS actual_generation_solar_avg_next_24h,
            avg(actual_generation_solar) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS actual_generation_solar_avg_next_7d,
            lead(actual_generation_wind_offshore, 1) OVER w AS actual_generation_wind_offshore_lead_1h,
            lead(actual_generation_wind_offshore, 24) OVER w AS actual_generation_wind_offshore_lead_24h,
            lead(actual_generation_wind_offshore, 168) OVER w AS actual_generation_wind_offshore_lead_7d,
            avg(actual_generation_wind_offshore) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_offshore_avg_prev_24h,
            avg(actual_generation_wind_offshore) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_offshore_avg_prev_7d,
            avg(actual_generation_wind_offshore) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS actual_generation_wind_offshore_avg_next_24h,
            avg(actual_generation_wind_offshore) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS actual_generation_wind_offshore_avg_next_7d,
            lead(actual_generation_wind_onshore, 1) OVER w AS actual_generation_wind_onshore_lead_1h,
            lead(actual_generation_wind_onshore, 24) OVER w AS actual_generation_wind_onshore_lead_24h,
            lead(actual_generation_wind_onshore, 168) OVER w AS actual_generation_wind_onshore_lead_7d,
            avg(actual_generation_wind_onshore) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_onshore_avg_prev_24h,
            avg(actual_generation_wind_onshore) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS actual_generation_wind_onshore_avg_prev_7d,
            avg(actual_generation_wind_onshore) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS actual_generation_wind_onshore_avg_next_24h,
            avg(actual_generation_wind_onshore) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS actual_generation_wind_onshore_avg_next_7d,
            lead(day_ahead_load_total_forecast_mw, 1) OVER w AS day_ahead_load_total_forecast_mw_lead_1h,
            lead(day_ahead_load_total_forecast_mw, 24) OVER w AS day_ahead_load_total_forecast_mw_lead_24h,
            lead(day_ahead_load_total_forecast_mw, 168) OVER w AS day_ahead_load_total_forecast_mw_lead_7d,
            avg(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_load_total_forecast_mw_avg_prev_24h,
            stddev_samp(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_load_total_forecast_mw_stddev_prev_24h,
            avg(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_load_total_forecast_mw_avg_prev_7d,
            avg(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS day_ahead_load_total_forecast_mw_avg_next_24h,
            stddev_samp(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS day_ahead_load_total_forecast_mw_stddev_next_24h,
            avg(day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS day_ahead_load_total_forecast_mw_avg_next_7d,
            lead(day_ahead_residual_load_forecast_mw, 1) OVER w AS day_ahead_residual_load_forecast_mw_lead_1h,
            lead(day_ahead_residual_load_forecast_mw, 24) OVER w AS day_ahead_residual_load_forecast_mw_lead_24h,
            lead(day_ahead_residual_load_forecast_mw, 168) OVER w AS day_ahead_residual_load_forecast_mw_lead_7d,
            avg(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_residual_load_forecast_mw_avg_prev_24h,
            stddev_samp(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_residual_load_forecast_mw_stddev_prev_24h,
            avg(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_residual_load_forecast_mw_avg_prev_7d,
            avg(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS day_ahead_residual_load_forecast_mw_avg_next_24h,
            stddev_samp(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS day_ahead_residual_load_forecast_mw_stddev_next_24h,
            avg(day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS day_ahead_residual_load_forecast_mw_avg_next_7d,
            lead(week_ahead_load_forecast_midpoint_mw, 1) OVER w AS week_ahead_load_forecast_midpoint_mw_lead_1h,
            lead(week_ahead_load_forecast_midpoint_mw, 24) OVER w AS week_ahead_load_forecast_midpoint_mw_lead_24h,
            lead(week_ahead_load_forecast_midpoint_mw, 168) OVER w AS week_ahead_load_forecast_midpoint_mw_lead_7d,
            avg(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS week_ahead_load_forecast_midpoint_mw_avg_prev_24h,
            stddev_samp(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS week_ahead_load_forecast_midpoint_mw_stddev_prev_24h,
            avg(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS week_ahead_load_forecast_midpoint_mw_avg_prev_7d,
            avg(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS week_ahead_load_forecast_midpoint_mw_avg_next_24h,
            stddev_samp(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS week_ahead_load_forecast_midpoint_mw_stddev_next_24h,
            avg(week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS week_ahead_load_forecast_midpoint_mw_avg_next_7d,
            lead(day_ahead_price_eur_mwh, 1) OVER w AS day_ahead_price_eur_mwh_lead_1h,
            lead(day_ahead_price_eur_mwh, 24) OVER w AS day_ahead_price_eur_mwh_lead_24h,
            lead(day_ahead_price_eur_mwh, 168) OVER w AS day_ahead_price_eur_mwh_lead_7d,
            avg(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_avg_prev_24h,
            min(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_min_prev_24h,
            max(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_max_prev_24h,
            stddev_samp(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_stddev_prev_24h,
            avg(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '168 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS day_ahead_price_eur_mwh_avg_prev_7d,
            avg(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS day_ahead_price_eur_mwh_avg_next_24h,
            min(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS day_ahead_price_eur_mwh_min_next_24h,
            max(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS day_ahead_price_eur_mwh_max_next_24h,
            stddev_samp(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS day_ahead_price_eur_mwh_stddev_next_24h,
            avg(day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '168 hours' FOLLOWING) AS day_ahead_price_eur_mwh_avg_next_7d,
            lead(rebap_preis, 1) OVER w AS rebap_preis_lead_1h,
            lead(rebap_preis, 24) OVER w AS rebap_preis_lead_24h,
            lead(rebap_preis, 168) OVER w AS rebap_preis_lead_7d,
            avg(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS rebap_preis_avg_prev_24h,
            stddev_samp(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS rebap_preis_stddev_prev_24h,
            avg(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS rebap_preis_avg_next_24h,
            stddev_samp(rebap_preis) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS rebap_preis_stddev_next_24h,
            lead(nrv_saldo_mw, 1) OVER w AS nrv_saldo_mw_lead_1h,
            lead(nrv_saldo_mw, 24) OVER w AS nrv_saldo_mw_lead_24h,
            lead(nrv_saldo_mw, 168) OVER w AS nrv_saldo_mw_lead_7d,
            avg(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS nrv_saldo_mw_avg_prev_24h,
            stddev_samp(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING AND INTERVAL '1 hour' PRECEDING) AS nrv_saldo_mw_stddev_prev_24h,
            avg(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS nrv_saldo_mw_avg_next_24h,
            stddev_samp(nrv_saldo_mw) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING AND INTERVAL '24 hours' FOLLOWING) AS nrv_saldo_mw_stddev_next_24h,

            lead(pegel_wert, 1) OVER w AS pegel_wert_lead_1h,
            lead(pegel_wert, 2) OVER w AS pegel_wert_lead_2h,
            lead(pegel_wert, 4) OVER w AS pegel_wert_lead_4h,
            lead(pegel_wert, 8) OVER w AS pegel_wert_lead_8h,
            lead(pegel_wert, 16) OVER w AS pegel_wert_lead_16h,
            lead(pegel_wert, 32) OVER w AS pegel_wert_lead_32h,
            lead(pegel_wert, 64) OVER w AS pegel_wert_lead_64h,
            lead(pegel_wert, 96) OVER w AS pegel_wert_lead_96h,
            lead(pegel_wert, 168) OVER w AS pegel_wert_lead_168h,

            lead(hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_lead_1h,
            lead(hourly_temperature_2m, 2) OVER w AS hourly_temperature_2m_lead_2h,
            lead(hourly_temperature_2m, 4) OVER w AS hourly_temperature_2m_lead_4h,
            lead(hourly_temperature_2m, 8) OVER w AS hourly_temperature_2m_lead_8h,
            lead(hourly_temperature_2m, 16) OVER w AS hourly_temperature_2m_lead_16h,
            lead(hourly_temperature_2m, 32) OVER w AS hourly_temperature_2m_lead_32h,
            lead(hourly_temperature_2m, 64) OVER w AS hourly_temperature_2m_lead_64h,
            lead(hourly_temperature_2m, 96) OVER w AS hourly_temperature_2m_lead_96h,
            lead(hourly_temperature_2m, 168) OVER w AS hourly_temperature_2m_lead_168h,

            lead(hourly_et0_fao_evapotranspiration, 1) OVER w AS hourly_et0_fao_evapotranspiration_lead_1h,
            lead(hourly_et0_fao_evapotranspiration, 2) OVER w AS hourly_et0_fao_evapotranspiration_lead_2h,
            lead(hourly_et0_fao_evapotranspiration, 4) OVER w AS hourly_et0_fao_evapotranspiration_lead_4h,
            lead(hourly_et0_fao_evapotranspiration, 8) OVER w AS hourly_et0_fao_evapotranspiration_lead_8h,
            lead(hourly_et0_fao_evapotranspiration, 16) OVER w AS hourly_et0_fao_evapotranspiration_lead_16h,
            lead(hourly_et0_fao_evapotranspiration, 32) OVER w AS hourly_et0_fao_evapotranspiration_lead_32h,
            lead(hourly_et0_fao_evapotranspiration, 64) OVER w AS hourly_et0_fao_evapotranspiration_lead_64h,
            lead(hourly_et0_fao_evapotranspiration, 96) OVER w AS hourly_et0_fao_evapotranspiration_lead_96h,
            lead(hourly_et0_fao_evapotranspiration, 168) OVER w AS hourly_et0_fao_evapotranspiration_lead_168h,

            lead(hourly_rain, 1) OVER w AS hourly_rain_lead_1h,
            lead(hourly_rain, 2) OVER w AS hourly_rain_lead_2h,
            lead(hourly_rain, 4) OVER w AS hourly_rain_lead_4h,
            lead(hourly_rain, 8) OVER w AS hourly_rain_lead_8h,
            lead(hourly_rain, 16) OVER w AS hourly_rain_lead_16h,
            lead(hourly_rain, 32) OVER w AS hourly_rain_lead_32h,
            lead(hourly_rain, 64) OVER w AS hourly_rain_lead_64h,
            lead(hourly_rain, 96) OVER w AS hourly_rain_lead_96h,
            lead(hourly_rain, 168) OVER w AS hourly_rain_lead_168h,

            lead(hourly_snowfall, 1) OVER w AS hourly_snowfall_lead_1h,
            lead(hourly_snowfall, 2) OVER w AS hourly_snowfall_lead_2h,
            lead(hourly_snowfall, 4) OVER w AS hourly_snowfall_lead_4h,
            lead(hourly_snowfall, 8) OVER w AS hourly_snowfall_lead_8h,
            lead(hourly_snowfall, 16) OVER w AS hourly_snowfall_lead_16h,
            lead(hourly_snowfall, 32) OVER w AS hourly_snowfall_lead_32h,
            lead(hourly_snowfall, 64) OVER w AS hourly_snowfall_lead_64h,
            lead(hourly_snowfall, 96) OVER w AS hourly_snowfall_lead_96h,
            lead(hourly_snowfall, 168) OVER w AS hourly_snowfall_lead_168h,

            lead(hourly_snow_depth, 1) OVER w AS hourly_snow_depth_lead_1h,
            lead(hourly_snow_depth, 2) OVER w AS hourly_snow_depth_lead_2h,
            lead(hourly_snow_depth, 4) OVER w AS hourly_snow_depth_lead_4h,
            lead(hourly_snow_depth, 8) OVER w AS hourly_snow_depth_lead_8h,
            lead(hourly_snow_depth, 16) OVER w AS hourly_snow_depth_lead_16h,
            lead(hourly_snow_depth, 32) OVER w AS hourly_snow_depth_lead_32h,
            lead(hourly_snow_depth, 64) OVER w AS hourly_snow_depth_lead_64h,
            lead(hourly_snow_depth, 96) OVER w AS hourly_snow_depth_lead_96h,
            lead(hourly_snow_depth, 168) OVER w AS hourly_snow_depth_lead_168h,

            lead(hourly_dew_point_2m, 1) OVER w AS hourly_dew_point_2m_lead_1h,
            lead(hourly_dew_point_2m, 2) OVER w AS hourly_dew_point_2m_lead_2h,
            lead(hourly_dew_point_2m, 4) OVER w AS hourly_dew_point_2m_lead_4h,
            lead(hourly_dew_point_2m, 8) OVER w AS hourly_dew_point_2m_lead_8h,
            lead(hourly_dew_point_2m, 16) OVER w AS hourly_dew_point_2m_lead_16h,
            lead(hourly_dew_point_2m, 32) OVER w AS hourly_dew_point_2m_lead_32h,
            lead(hourly_dew_point_2m, 64) OVER w AS hourly_dew_point_2m_lead_64h,
            lead(hourly_dew_point_2m, 96) OVER w AS hourly_dew_point_2m_lead_96h,
            lead(hourly_dew_point_2m, 168) OVER w AS hourly_dew_point_2m_lead_168h,

            lead(hourly_relative_humidity_2m, 1) OVER w AS hourly_relative_humidity_2m_lead_1h,
            lead(hourly_relative_humidity_2m, 2) OVER w AS hourly_relative_humidity_2m_lead_2h,
            lead(hourly_relative_humidity_2m, 4) OVER w AS hourly_relative_humidity_2m_lead_4h,
            lead(hourly_relative_humidity_2m, 8) OVER w AS hourly_relative_humidity_2m_lead_8h,
            lead(hourly_relative_humidity_2m, 16) OVER w AS hourly_relative_humidity_2m_lead_16h,
            lead(hourly_relative_humidity_2m, 32) OVER w AS hourly_relative_humidity_2m_lead_32h,
            lead(hourly_relative_humidity_2m, 64) OVER w AS hourly_relative_humidity_2m_lead_64h,
            lead(hourly_relative_humidity_2m, 96) OVER w AS hourly_relative_humidity_2m_lead_96h,
            lead(hourly_relative_humidity_2m, 168) OVER w AS hourly_relative_humidity_2m_lead_168h,

            lead(hourly_weather_code, 1) OVER w AS hourly_weather_code_lead_1h,
            lead(hourly_weather_code, 2) OVER w AS hourly_weather_code_lead_2h,
            lead(hourly_weather_code, 4) OVER w AS hourly_weather_code_lead_4h,
            lead(hourly_weather_code, 8) OVER w AS hourly_weather_code_lead_8h,
            lead(hourly_weather_code, 16) OVER w AS hourly_weather_code_lead_16h,
            lead(hourly_weather_code, 32) OVER w AS hourly_weather_code_lead_32h,
            lead(hourly_weather_code, 64) OVER w AS hourly_weather_code_lead_64h,
            lead(hourly_weather_code, 96) OVER w AS hourly_weather_code_lead_96h,
            lead(hourly_weather_code, 168) OVER w AS hourly_weather_code_lead_168h,

            lead(hourly_cloud_cover, 1) OVER w AS hourly_cloud_cover_lead_1h,
            lead(hourly_cloud_cover, 2) OVER w AS hourly_cloud_cover_lead_2h,
            lead(hourly_cloud_cover, 4) OVER w AS hourly_cloud_cover_lead_4h,
            lead(hourly_cloud_cover, 8) OVER w AS hourly_cloud_cover_lead_8h,
            lead(hourly_cloud_cover, 16) OVER w AS hourly_cloud_cover_lead_16h,
            lead(hourly_cloud_cover, 32) OVER w AS hourly_cloud_cover_lead_32h,
            lead(hourly_cloud_cover, 64) OVER w AS hourly_cloud_cover_lead_64h,
            lead(hourly_cloud_cover, 96) OVER w AS hourly_cloud_cover_lead_96h,
            lead(hourly_cloud_cover, 168) OVER w AS hourly_cloud_cover_lead_168h,

            lead(hourly_wind_speed_10m, 1) OVER w AS hourly_wind_speed_10m_lead_1h,
            lead(hourly_wind_speed_10m, 2) OVER w AS hourly_wind_speed_10m_lead_2h,
            lead(hourly_wind_speed_10m, 4) OVER w AS hourly_wind_speed_10m_lead_4h,
            lead(hourly_wind_speed_10m, 8) OVER w AS hourly_wind_speed_10m_lead_8h,
            lead(hourly_wind_speed_10m, 16) OVER w AS hourly_wind_speed_10m_lead_16h,
            lead(hourly_wind_speed_10m, 32) OVER w AS hourly_wind_speed_10m_lead_32h,
            lead(hourly_wind_speed_10m, 64) OVER w AS hourly_wind_speed_10m_lead_64h,
            lead(hourly_wind_speed_10m, 96) OVER w AS hourly_wind_speed_10m_lead_96h,
            lead(hourly_wind_speed_10m, 168) OVER w AS hourly_wind_speed_10m_lead_168h,

            lead(hourly_soil_temperature_0_to_7cm, 1) OVER w AS hourly_soil_temperature_0_to_7cm_lead_1h,
            lead(hourly_soil_temperature_0_to_7cm, 2) OVER w AS hourly_soil_temperature_0_to_7cm_lead_2h,
            lead(hourly_soil_temperature_0_to_7cm, 4) OVER w AS hourly_soil_temperature_0_to_7cm_lead_4h,
            lead(hourly_soil_temperature_0_to_7cm, 8) OVER w AS hourly_soil_temperature_0_to_7cm_lead_8h,
            lead(hourly_soil_temperature_0_to_7cm, 16) OVER w AS hourly_soil_temperature_0_to_7cm_lead_16h,
            lead(hourly_soil_temperature_0_to_7cm, 32) OVER w AS hourly_soil_temperature_0_to_7cm_lead_32h,
            lead(hourly_soil_temperature_0_to_7cm, 64) OVER w AS hourly_soil_temperature_0_to_7cm_lead_64h,
            lead(hourly_soil_temperature_0_to_7cm, 96) OVER w AS hourly_soil_temperature_0_to_7cm_lead_96h,
            lead(hourly_soil_temperature_0_to_7cm, 168) OVER w AS hourly_soil_temperature_0_to_7cm_lead_168h,

            lead(hourly_soil_moisture_0_to_7cm, 1) OVER w AS hourly_soil_moisture_0_to_7cm_lead_1h,
            lead(hourly_soil_moisture_0_to_7cm, 2) OVER w AS hourly_soil_moisture_0_to_7cm_lead_2h,
            lead(hourly_soil_moisture_0_to_7cm, 4) OVER w AS hourly_soil_moisture_0_to_7cm_lead_4h,
            lead(hourly_soil_moisture_0_to_7cm, 8) OVER w AS hourly_soil_moisture_0_to_7cm_lead_8h,
            lead(hourly_soil_moisture_0_to_7cm, 16) OVER w AS hourly_soil_moisture_0_to_7cm_lead_16h,
            lead(hourly_soil_moisture_0_to_7cm, 32) OVER w AS hourly_soil_moisture_0_to_7cm_lead_32h,
            lead(hourly_soil_moisture_0_to_7cm, 64) OVER w AS hourly_soil_moisture_0_to_7cm_lead_64h,
            lead(hourly_soil_moisture_0_to_7cm, 96) OVER w AS hourly_soil_moisture_0_to_7cm_lead_96h,
            lead(hourly_soil_moisture_0_to_7cm, 168) OVER w AS hourly_soil_moisture_0_to_7cm_lead_168h,

            lead(hourly_soil_moisture_7_to_28cm, 1) OVER w AS hourly_soil_moisture_7_to_28cm_lead_1h,
            lead(hourly_soil_moisture_7_to_28cm, 2) OVER w AS hourly_soil_moisture_7_to_28cm_lead_2h,
            lead(hourly_soil_moisture_7_to_28cm, 4) OVER w AS hourly_soil_moisture_7_to_28cm_lead_4h,
            lead(hourly_soil_moisture_7_to_28cm, 8) OVER w AS hourly_soil_moisture_7_to_28cm_lead_8h,
            lead(hourly_soil_moisture_7_to_28cm, 16) OVER w AS hourly_soil_moisture_7_to_28cm_lead_16h,
            lead(hourly_soil_moisture_7_to_28cm, 32) OVER w AS hourly_soil_moisture_7_to_28cm_lead_32h,
            lead(hourly_soil_moisture_7_to_28cm, 64) OVER w AS hourly_soil_moisture_7_to_28cm_lead_64h,
            lead(hourly_soil_moisture_7_to_28cm, 96) OVER w AS hourly_soil_moisture_7_to_28cm_lead_96h,
            lead(hourly_soil_moisture_7_to_28cm, 168) OVER w AS hourly_soil_moisture_7_to_28cm_lead_168h,

            lead(hourly_soil_temperature_7_to_28cm, 1) OVER w AS hourly_soil_temperature_7_to_28cm_lead_1h,
            lead(hourly_soil_temperature_7_to_28cm, 2) OVER w AS hourly_soil_temperature_7_to_28cm_lead_2h,
            lead(hourly_soil_temperature_7_to_28cm, 4) OVER w AS hourly_soil_temperature_7_to_28cm_lead_4h,
            lead(hourly_soil_temperature_7_to_28cm, 8) OVER w AS hourly_soil_temperature_7_to_28cm_lead_8h,
            lead(hourly_soil_temperature_7_to_28cm, 16) OVER w AS hourly_soil_temperature_7_to_28cm_lead_16h,
            lead(hourly_soil_temperature_7_to_28cm, 32) OVER w AS hourly_soil_temperature_7_to_28cm_lead_32h,
            lead(hourly_soil_temperature_7_to_28cm, 64) OVER w AS hourly_soil_temperature_7_to_28cm_lead_64h,
            lead(hourly_soil_temperature_7_to_28cm, 96) OVER w AS hourly_soil_temperature_7_to_28cm_lead_96h,
            lead(hourly_soil_temperature_7_to_28cm, 168) OVER w AS hourly_soil_temperature_7_to_28cm_lead_168h,

            lead(hourly_soil_moisture_28_to_100cm, 1) OVER w AS hourly_soil_moisture_28_to_100cm_lead_1h,
            lead(hourly_soil_moisture_28_to_100cm, 2) OVER w AS hourly_soil_moisture_28_to_100cm_lead_2h,
            lead(hourly_soil_moisture_28_to_100cm, 4) OVER w AS hourly_soil_moisture_28_to_100cm_lead_4h,
            lead(hourly_soil_moisture_28_to_100cm, 8) OVER w AS hourly_soil_moisture_28_to_100cm_lead_8h,
            lead(hourly_soil_moisture_28_to_100cm, 16) OVER w AS hourly_soil_moisture_28_to_100cm_lead_16h,
            lead(hourly_soil_moisture_28_to_100cm, 32) OVER w AS hourly_soil_moisture_28_to_100cm_lead_32h,
            lead(hourly_soil_moisture_28_to_100cm, 64) OVER w AS hourly_soil_moisture_28_to_100cm_lead_64h,
            lead(hourly_soil_moisture_28_to_100cm, 96) OVER w AS hourly_soil_moisture_28_to_100cm_lead_96h,
            lead(hourly_soil_moisture_28_to_100cm, 168) OVER w AS hourly_soil_moisture_28_to_100cm_lead_168h,

            lead(hourly_soil_moisture_100_to_255cm, 1) OVER w AS hourly_soil_moisture_100_to_255cm_lead_1h,
            lead(hourly_soil_moisture_100_to_255cm, 2) OVER w AS hourly_soil_moisture_100_to_255cm_lead_2h,
            lead(hourly_soil_moisture_100_to_255cm, 4) OVER w AS hourly_soil_moisture_100_to_255cm_lead_4h,
            lead(hourly_soil_moisture_100_to_255cm, 8) OVER w AS hourly_soil_moisture_100_to_255cm_lead_8h,
            lead(hourly_soil_moisture_100_to_255cm, 16) OVER w AS hourly_soil_moisture_100_to_255cm_lead_16h,
            lead(hourly_soil_moisture_100_to_255cm, 32) OVER w AS hourly_soil_moisture_100_to_255cm_lead_32h,
            lead(hourly_soil_moisture_100_to_255cm, 64) OVER w AS hourly_soil_moisture_100_to_255cm_lead_64h,
            lead(hourly_soil_moisture_100_to_255cm, 96) OVER w AS hourly_soil_moisture_100_to_255cm_lead_96h,
            lead(hourly_soil_moisture_100_to_255cm, 168) OVER w AS hourly_soil_moisture_100_to_255cm_lead_168h,

            lead(hourly_soil_temperature_28_to_100cm, 1) OVER w AS hourly_soil_temperature_28_to_100cm_lead_1h,
            lead(hourly_soil_temperature_28_to_100cm, 2) OVER w AS hourly_soil_temperature_28_to_100cm_lead_2h,
            lead(hourly_soil_temperature_28_to_100cm, 4) OVER w AS hourly_soil_temperature_28_to_100cm_lead_4h,
            lead(hourly_soil_temperature_28_to_100cm, 8) OVER w AS hourly_soil_temperature_28_to_100cm_lead_8h,
            lead(hourly_soil_temperature_28_to_100cm, 16) OVER w AS hourly_soil_temperature_28_to_100cm_lead_16h,
            lead(hourly_soil_temperature_28_to_100cm, 32) OVER w AS hourly_soil_temperature_28_to_100cm_lead_32h,
            lead(hourly_soil_temperature_28_to_100cm, 64) OVER w AS hourly_soil_temperature_28_to_100cm_lead_64h,
            lead(hourly_soil_temperature_28_to_100cm, 96) OVER w AS hourly_soil_temperature_28_to_100cm_lead_96h,
            lead(hourly_soil_temperature_28_to_100cm, 168) OVER w AS hourly_soil_temperature_28_to_100cm_lead_168h,

            lead(hourly_soil_temperature_100_to_255cm, 1) OVER w AS hourly_soil_temperature_100_to_255cm_lead_1h,
            lead(hourly_soil_temperature_100_to_255cm, 2) OVER w AS hourly_soil_temperature_100_to_255cm_lead_2h,
            lead(hourly_soil_temperature_100_to_255cm, 4) OVER w AS hourly_soil_temperature_100_to_255cm_lead_4h,
            lead(hourly_soil_temperature_100_to_255cm, 8) OVER w AS hourly_soil_temperature_100_to_255cm_lead_8h,
            lead(hourly_soil_temperature_100_to_255cm, 16) OVER w AS hourly_soil_temperature_100_to_255cm_lead_16h,
            lead(hourly_soil_temperature_100_to_255cm, 32) OVER w AS hourly_soil_temperature_100_to_255cm_lead_32h,
            lead(hourly_soil_temperature_100_to_255cm, 64) OVER w AS hourly_soil_temperature_100_to_255cm_lead_64h,
            lead(hourly_soil_temperature_100_to_255cm, 96) OVER w AS hourly_soil_temperature_100_to_255cm_lead_96h,
            lead(hourly_soil_temperature_100_to_255cm, 168) OVER w AS hourly_soil_temperature_100_to_255cm_lead_168h,

            targets.new_unplanned_outage_start_next_0_1h,
            targets.new_unplanned_outage_start_next_1_2h,
            targets.new_unplanned_outage_start_next_2_4h,
            targets.new_unplanned_outage_start_next_4_8h,
            targets.new_unplanned_outage_start_next_8_16h,
            targets.new_unplanned_outage_start_next_16_32h,
            targets.new_unplanned_outage_start_next_32_64h,
            targets.new_unplanned_outage_start_next_64_96h,
            targets.new_unplanned_outage_start_next_96_168h,
            targets.unplanned_outage_active_next_0_1h,
            targets.unplanned_outage_active_next_1_2h,
            targets.unplanned_outage_active_next_2_4h,
            targets.unplanned_outage_active_next_4_8h,
            targets.unplanned_outage_active_next_8_16h,
            targets.unplanned_outage_active_next_16_32h,
            targets.unplanned_outage_active_next_32_64h,
            targets.unplanned_outage_active_next_64_96h,
            targets.unplanned_outage_active_next_96_168h
        FROM base
        JOIN targets USING (resource_eic, "timestamp")
        WINDOW w AS (PARTITION BY resource_eic ORDER BY "timestamp")
    )
    SELECT
        *
    FROM features
)
SELECT
    f."resource_eic",
    f."lat",
    f."lon",
    f."state",
    f."nearest_station_number",
    f."distance_to_station_km",
    f."psr_type",
    f."nominal_power_mw",
    f."nominal_power_mw_missing",
    f."asset_age_years",
    f."commissioned_on_missing",
    f."unplanned_outage",
    f."timestamp",
    f."is_history_warmup_hour",
    f."is_observed_study_hour",
    outage_history."new_unplanned_outage_start",
    outage_history."new_unplanned_outage_end",
    f."outage_event_active",
    f."outage_business_type",
    f."outage_nominal_power_mw",
    f."outage_available_power_mw",
    f."outage_capacity_consistent",
    f."outage_unavailable_power_mw",
    f."outage_available_power_percent",
    f."pegel_wert",
    f."pegel_wert_station_causal_zscore",
    f."smard_generation_mw",
    f."smard_generation_row_count",
    f."smard_block_count",
    f."smard_generation_quarter_count",
    f."smard_generation_available",
    f."smard_observed_hours_prev_24h",
    f."smard_observed_hours_prev_168h",
    f."is_holiday",
    f."hourly_temperature_2m",
    f."hourly_et0_fao_evapotranspiration",
    f."hourly_rain",
    f."hourly_snowfall",
    f."hourly_snow_depth",
    f."hourly_dew_point_2m",
    f."hourly_relative_humidity_2m",
    f."hourly_weather_code",
    f."hourly_cloud_cover",
    f."hourly_wind_speed_10m",
    f."hourly_soil_temperature_0_to_7cm",
    f."hourly_soil_moisture_0_to_7cm",
    f."hourly_soil_moisture_7_to_28cm",
    f."hourly_soil_temperature_7_to_28cm",
    f."hourly_soil_moisture_28_to_100cm",
    f."hourly_soil_moisture_100_to_255cm",
    f."hourly_soil_temperature_28_to_100cm",
    f."hourly_soil_temperature_100_to_255cm",
    f."forecast_hourly_temperature_2m_lead_1h",
    f."forecast_hourly_temperature_2m_lead_2h",
    f."forecast_hourly_temperature_2m_lead_4h",
    f."forecast_hourly_temperature_2m_lead_8h",
    f."forecast_hourly_temperature_2m_lead_16h",
    f."forecast_hourly_temperature_2m_lead_32h",
    f."forecast_hourly_temperature_2m_lead_64h",
    f."forecast_hourly_temperature_2m_lead_96h",
    f."forecast_hourly_temperature_2m_lead_168h",
    f."forecast_hourly_et0_fao_evapotranspiration_lead_1h",
    f."forecast_hourly_et0_fao_evapotranspiration_lead_2h",
    f."forecast_hourly_et0_fao_evapotranspiration_lead_4h",
    f."forecast_hourly_et0_fao_evapotranspiration_lead_8h",
    f."forecast_hourly_et0_fao_evapotranspiration_lead_16h",
    f."forecast_hourly_et0_fao_evapotranspiration_lead_32h",
    f."forecast_hourly_et0_fao_evapotranspiration_lead_64h",
    f."forecast_hourly_et0_fao_evapotranspiration_lead_96h",
    f."forecast_hourly_et0_fao_evapotranspiration_lead_168h",
    f."forecast_hourly_rain_lead_1h",
    f."forecast_hourly_rain_lead_2h",
    f."forecast_hourly_rain_lead_4h",
    f."forecast_hourly_rain_lead_8h",
    f."forecast_hourly_rain_lead_16h",
    f."forecast_hourly_rain_lead_32h",
    f."forecast_hourly_rain_lead_64h",
    f."forecast_hourly_rain_lead_96h",
    f."forecast_hourly_rain_lead_168h",
    f."forecast_hourly_snowfall_lead_1h",
    f."forecast_hourly_snowfall_lead_2h",
    f."forecast_hourly_snowfall_lead_4h",
    f."forecast_hourly_snowfall_lead_8h",
    f."forecast_hourly_snowfall_lead_16h",
    f."forecast_hourly_snowfall_lead_32h",
    f."forecast_hourly_snowfall_lead_64h",
    f."forecast_hourly_snowfall_lead_96h",
    f."forecast_hourly_snowfall_lead_168h",
    f."forecast_hourly_snow_depth_lead_1h",
    f."forecast_hourly_snow_depth_lead_2h",
    f."forecast_hourly_snow_depth_lead_4h",
    f."forecast_hourly_snow_depth_lead_8h",
    f."forecast_hourly_snow_depth_lead_16h",
    f."forecast_hourly_snow_depth_lead_32h",
    f."forecast_hourly_snow_depth_lead_64h",
    f."forecast_hourly_snow_depth_lead_96h",
    f."forecast_hourly_snow_depth_lead_168h",
    f."forecast_hourly_dew_point_2m_lead_1h",
    f."forecast_hourly_dew_point_2m_lead_2h",
    f."forecast_hourly_dew_point_2m_lead_4h",
    f."forecast_hourly_dew_point_2m_lead_8h",
    f."forecast_hourly_dew_point_2m_lead_16h",
    f."forecast_hourly_dew_point_2m_lead_32h",
    f."forecast_hourly_dew_point_2m_lead_64h",
    f."forecast_hourly_dew_point_2m_lead_96h",
    f."forecast_hourly_dew_point_2m_lead_168h",
    f."forecast_hourly_relative_humidity_2m_lead_1h",
    f."forecast_hourly_relative_humidity_2m_lead_2h",
    f."forecast_hourly_relative_humidity_2m_lead_4h",
    f."forecast_hourly_relative_humidity_2m_lead_8h",
    f."forecast_hourly_relative_humidity_2m_lead_16h",
    f."forecast_hourly_relative_humidity_2m_lead_32h",
    f."forecast_hourly_relative_humidity_2m_lead_64h",
    f."forecast_hourly_relative_humidity_2m_lead_96h",
    f."forecast_hourly_relative_humidity_2m_lead_168h",
    f."forecast_hourly_weather_code_lead_1h",
    f."forecast_hourly_weather_code_lead_2h",
    f."forecast_hourly_weather_code_lead_4h",
    f."forecast_hourly_weather_code_lead_8h",
    f."forecast_hourly_weather_code_lead_16h",
    f."forecast_hourly_weather_code_lead_32h",
    f."forecast_hourly_weather_code_lead_64h",
    f."forecast_hourly_weather_code_lead_96h",
    f."forecast_hourly_weather_code_lead_168h",
    f."forecast_hourly_cloud_cover_lead_1h",
    f."forecast_hourly_cloud_cover_lead_2h",
    f."forecast_hourly_cloud_cover_lead_4h",
    f."forecast_hourly_cloud_cover_lead_8h",
    f."forecast_hourly_cloud_cover_lead_16h",
    f."forecast_hourly_cloud_cover_lead_32h",
    f."forecast_hourly_cloud_cover_lead_64h",
    f."forecast_hourly_cloud_cover_lead_96h",
    f."forecast_hourly_cloud_cover_lead_168h",
    f."forecast_hourly_wind_speed_10m_lead_1h",
    f."forecast_hourly_wind_speed_10m_lead_2h",
    f."forecast_hourly_wind_speed_10m_lead_4h",
    f."forecast_hourly_wind_speed_10m_lead_8h",
    f."forecast_hourly_wind_speed_10m_lead_16h",
    f."forecast_hourly_wind_speed_10m_lead_32h",
    f."forecast_hourly_wind_speed_10m_lead_64h",
    f."forecast_hourly_wind_speed_10m_lead_96h",
    f."forecast_hourly_wind_speed_10m_lead_168h",
    f."forecast_hourly_soil_temperature_0_to_7cm_lead_1h",
    f."forecast_hourly_soil_temperature_0_to_7cm_lead_2h",
    f."forecast_hourly_soil_temperature_0_to_7cm_lead_4h",
    f."forecast_hourly_soil_temperature_0_to_7cm_lead_8h",
    f."forecast_hourly_soil_temperature_0_to_7cm_lead_16h",
    f."forecast_hourly_soil_temperature_0_to_7cm_lead_32h",
    f."forecast_hourly_soil_temperature_0_to_7cm_lead_64h",
    f."forecast_hourly_soil_temperature_0_to_7cm_lead_96h",
    f."forecast_hourly_soil_temperature_0_to_7cm_lead_168h",
    f."forecast_hourly_soil_moisture_0_to_7cm_lead_1h",
    f."forecast_hourly_soil_moisture_0_to_7cm_lead_2h",
    f."forecast_hourly_soil_moisture_0_to_7cm_lead_4h",
    f."forecast_hourly_soil_moisture_0_to_7cm_lead_8h",
    f."forecast_hourly_soil_moisture_0_to_7cm_lead_16h",
    f."forecast_hourly_soil_moisture_0_to_7cm_lead_32h",
    f."forecast_hourly_soil_moisture_0_to_7cm_lead_64h",
    f."forecast_hourly_soil_moisture_0_to_7cm_lead_96h",
    f."forecast_hourly_soil_moisture_0_to_7cm_lead_168h",
    f."forecast_hourly_soil_moisture_7_to_28cm_lead_1h",
    f."forecast_hourly_soil_moisture_7_to_28cm_lead_2h",
    f."forecast_hourly_soil_moisture_7_to_28cm_lead_4h",
    f."forecast_hourly_soil_moisture_7_to_28cm_lead_8h",
    f."forecast_hourly_soil_moisture_7_to_28cm_lead_16h",
    f."forecast_hourly_soil_moisture_7_to_28cm_lead_32h",
    f."forecast_hourly_soil_moisture_7_to_28cm_lead_64h",
    f."forecast_hourly_soil_moisture_7_to_28cm_lead_96h",
    f."forecast_hourly_soil_moisture_7_to_28cm_lead_168h",
    f."forecast_hourly_soil_temperature_7_to_28cm_lead_1h",
    f."forecast_hourly_soil_temperature_7_to_28cm_lead_2h",
    f."forecast_hourly_soil_temperature_7_to_28cm_lead_4h",
    f."forecast_hourly_soil_temperature_7_to_28cm_lead_8h",
    f."forecast_hourly_soil_temperature_7_to_28cm_lead_16h",
    f."forecast_hourly_soil_temperature_7_to_28cm_lead_32h",
    f."forecast_hourly_soil_temperature_7_to_28cm_lead_64h",
    f."forecast_hourly_soil_temperature_7_to_28cm_lead_96h",
    f."forecast_hourly_soil_temperature_7_to_28cm_lead_168h",
    f."forecast_hourly_soil_moisture_28_to_100cm_lead_1h",
    f."forecast_hourly_soil_moisture_28_to_100cm_lead_2h",
    f."forecast_hourly_soil_moisture_28_to_100cm_lead_4h",
    f."forecast_hourly_soil_moisture_28_to_100cm_lead_8h",
    f."forecast_hourly_soil_moisture_28_to_100cm_lead_16h",
    f."forecast_hourly_soil_moisture_28_to_100cm_lead_32h",
    f."forecast_hourly_soil_moisture_28_to_100cm_lead_64h",
    f."forecast_hourly_soil_moisture_28_to_100cm_lead_96h",
    f."forecast_hourly_soil_moisture_28_to_100cm_lead_168h",
    f."forecast_hourly_soil_moisture_100_to_255cm_lead_1h",
    f."forecast_hourly_soil_moisture_100_to_255cm_lead_2h",
    f."forecast_hourly_soil_moisture_100_to_255cm_lead_4h",
    f."forecast_hourly_soil_moisture_100_to_255cm_lead_8h",
    f."forecast_hourly_soil_moisture_100_to_255cm_lead_16h",
    f."forecast_hourly_soil_moisture_100_to_255cm_lead_32h",
    f."forecast_hourly_soil_moisture_100_to_255cm_lead_64h",
    f."forecast_hourly_soil_moisture_100_to_255cm_lead_96h",
    f."forecast_hourly_soil_moisture_100_to_255cm_lead_168h",
    f."forecast_hourly_soil_temperature_28_to_100cm_lead_1h",
    f."forecast_hourly_soil_temperature_28_to_100cm_lead_2h",
    f."forecast_hourly_soil_temperature_28_to_100cm_lead_4h",
    f."forecast_hourly_soil_temperature_28_to_100cm_lead_8h",
    f."forecast_hourly_soil_temperature_28_to_100cm_lead_16h",
    f."forecast_hourly_soil_temperature_28_to_100cm_lead_32h",
    f."forecast_hourly_soil_temperature_28_to_100cm_lead_64h",
    f."forecast_hourly_soil_temperature_28_to_100cm_lead_96h",
    f."forecast_hourly_soil_temperature_28_to_100cm_lead_168h",
    f."forecast_hourly_soil_temperature_100_to_255cm_lead_1h",
    f."forecast_hourly_soil_temperature_100_to_255cm_lead_2h",
    f."forecast_hourly_soil_temperature_100_to_255cm_lead_4h",
    f."forecast_hourly_soil_temperature_100_to_255cm_lead_8h",
    f."forecast_hourly_soil_temperature_100_to_255cm_lead_16h",
    f."forecast_hourly_soil_temperature_100_to_255cm_lead_32h",
    f."forecast_hourly_soil_temperature_100_to_255cm_lead_64h",
    f."forecast_hourly_soil_temperature_100_to_255cm_lead_96h",
    f."forecast_hourly_soil_temperature_100_to_255cm_lead_168h",
    f."daily_weather_code" AS "forecast_daily_weather_code",
    f."daily_temperature_2m_mean" AS "forecast_daily_temperature_2m_mean",
    f."daily_temperature_2m_max" AS "forecast_daily_temperature_2m_max",
    f."daily_temperature_2m_min" AS "forecast_daily_temperature_2m_min",
    f."daily_sunshine_duration" AS "forecast_daily_sunshine_duration",
    f."daily_sunrise" AS "forecast_daily_sunrise",
    f."daily_sunset" AS "forecast_daily_sunset",
    f."daily_precipitation_sum" AS "forecast_daily_precipitation_sum",
    f."daily_rain_sum" AS "forecast_daily_rain_sum",
    f."daily_snowfall_sum" AS "forecast_daily_snowfall_sum",
    f."daily_shortwave_radiation_sum" AS "forecast_daily_shortwave_radiation_sum",
    f."daily_et0_fao_evapotranspiration" AS "forecast_daily_et0_fao_evapotranspiration",
    f."daily_wind_speed_10m_max" AS "forecast_daily_wind_speed_10m_max",
    f."actual_generation_biomass",
    f."actual_generation_brown_coal",
    f."actual_generation_coal_gas",
    f."actual_generation_gas",
    f."actual_generation_hard_coal",
    f."actual_generation_oil",
    f."actual_generation_geothermal",
    f."actual_generation_hydro_pumped_storage",
    f."actual_generation_hydro_run_of_river",
    f."actual_generation_hydro_reservoir",
    f."actual_generation_nuclear",
    f."actual_generation_solar",
    f."actual_generation_waste",
    f."actual_generation_wind_offshore",
    f."actual_generation_wind_onshore",
    f."actual_generation_other",
    f."actual_generation_other_renewable",
    f."day_ahead_load_total_forecast_mw",
    f."day_ahead_solar_generation_forecast_mw",
    f."day_ahead_wind_offshore_generation_forecast_mw",
    f."day_ahead_wind_onshore_generation_forecast_mw",
    f."day_ahead_residual_load_forecast_mw",
    f."day_ahead_residual_load_share",
    f."week_ahead_load_forecast_min_mw",
    f."week_ahead_load_forecast_max_mw",
    f."week_ahead_load_forecast_midpoint_mw",
    f."day_ahead_price_eur_mwh",
    f."rebap_preis",
    f."nrv_saldo_mw",
    f."step_of_day",
    f."day_of_week",
    f."day_of_year",
    f."week_of_year",
    f."month_of_year",
    f."quarter_of_year",
    f."is_weekend",
    f."is_winter",
    f."is_summer",
    f."hour_sin",
    f."hour_cos",
    f."dow_sin",
    f."dow_cos",
    f."doy_sin",
    f."doy_cos",
    f."month_sin",
    f."month_cos",
    f."pegel_wert_lag_1h",
    f."pegel_wert_lag_24h",
    f."pegel_wert_lag_7d",
    f."pegel_wert_delta_24h",
    f."pegel_wert_delta_72h",
    f."smard_generation_mw_lag_1h",
    f."smard_generation_mw_lag_24h",
    f."smard_generation_mw_lag_7d",
    f."smard_generation_mw_avg_prev_24h",
    f."smard_generation_mw_avg_prev_7d",
    f."smard_generation_mw_min_prev_24h",
    f."smard_generation_mw_max_prev_24h",
    f."smard_generation_mw_stddev_prev_24h",
    f."smard_generation_mw_delta_prev_1h",
    f."hourly_temperature_2m_lag_1h",
    f."hourly_temperature_2m_lag_24h",
    f."hourly_temperature_2m_lag_7d",
    f."hourly_rain_lag_1h",
    f."hourly_rain_lag_24h",
    f."hourly_wind_speed_10m_lag_1h",
    f."hourly_wind_speed_10m_lag_24h",
    f."actual_generation_brown_coal_lag_1h",
    f."actual_generation_brown_coal_lag_24h",
    f."actual_generation_brown_coal_lag_7d",
    f."actual_generation_gas_lag_1h",
    f."actual_generation_gas_lag_24h",
    f."actual_generation_gas_lag_7d",
    f."actual_generation_hard_coal_lag_1h",
    f."actual_generation_hard_coal_lag_24h",
    f."actual_generation_hard_coal_lag_7d",
    f."actual_generation_hydro_run_of_river_lag_1h",
    f."actual_generation_hydro_run_of_river_lag_24h",
    f."actual_generation_hydro_run_of_river_lag_7d",
    f."actual_generation_hydro_reservoir_lag_1h",
    f."actual_generation_hydro_reservoir_lag_24h",
    f."actual_generation_hydro_reservoir_lag_7d",
    f."actual_generation_nuclear_lag_1h",
    f."actual_generation_nuclear_lag_24h",
    f."actual_generation_nuclear_lag_7d",
    f."actual_generation_solar_lag_1h",
    f."actual_generation_solar_lag_24h",
    f."actual_generation_solar_lag_7d",
    f."actual_generation_wind_offshore_lag_1h",
    f."actual_generation_wind_offshore_lag_24h",
    f."actual_generation_wind_offshore_lag_7d",
    f."actual_generation_wind_onshore_lag_1h",
    f."actual_generation_wind_onshore_lag_24h",
    f."actual_generation_wind_onshore_lag_7d",
    f."day_ahead_load_total_forecast_mw_lag_1h",
    f."day_ahead_load_total_forecast_mw_lag_24h",
    f."day_ahead_load_total_forecast_mw_lag_7d",
    f."day_ahead_residual_load_forecast_mw_lag_1h",
    f."day_ahead_residual_load_forecast_mw_lag_24h",
    f."day_ahead_residual_load_forecast_mw_lag_7d",
    f."week_ahead_load_forecast_midpoint_mw_lag_1h",
    f."week_ahead_load_forecast_midpoint_mw_lag_24h",
    f."week_ahead_load_forecast_midpoint_mw_lag_7d",
    f."day_ahead_price_eur_mwh_lag_1h",
    f."day_ahead_price_eur_mwh_lag_24h",
    f."day_ahead_price_eur_mwh_lag_7d",
    f."rebap_preis_lag_1h",
    f."rebap_preis_lag_24h",
    f."rebap_preis_lag_7d",
    f."nrv_saldo_mw_lag_1h",
    f."nrv_saldo_mw_lag_24h",
    f."nrv_saldo_mw_lag_7d",
    f."nrv_saldo_mw_avg_24h",
    f."nrv_saldo_mw_min_24h",
    f."nrv_saldo_mw_max_24h",
    f."nrv_saldo_mw_avg_7d",
    f."nrv_saldo_mw_stddev_24h",
    f."nrv_saldo_mw_stddev_7d",
    f."nrv_saldo_mw_delta_1h",
    f."nrv_saldo_mw_delta_24h",
    f."unplanned_outage_lag_1h",
    f."unplanned_outage_lag_24h",
    f."unplanned_outage_lag_7d",
    f."unplanned_outage_count_prev_24h",
    f."unplanned_outage_count_prev_7d",
    f."unplanned_outage_ratio_prev_24h",
    f."unplanned_outage_ratio_prev_7d",
    outage_history."hours_since_last_unplanned_outage_start",
    outage_history."hours_since_last_unplanned_outage_end",
    outage_history."has_observed_prior_unplanned_outage_start",
    outage_history."has_observed_prior_unplanned_outage_end",
    outage_history."unplanned_outage_starts_prev_30d",
    outage_history."unplanned_outage_starts_prev_90d",
    outage_history."unplanned_outage_starts_prev_365d",
    outage_history."unplanned_outage_ratio_prev_30d",
    outage_history."unplanned_outage_ratio_prev_90d",
    outage_history."unplanned_outage_ratio_prev_365d",
    outage_history."outage_history_observed_hours_prev_30d",
    outage_history."outage_history_observed_hours_prev_90d",
    outage_history."outage_history_observed_hours_prev_365d",
    outage_history."outage_history_365d_complete",
    a."pegel_wert_24h_avg",
    a."pegel_relativer_rang",
    a."monthly_quantile_class",
    a."overall_quantile_class",
    a."hourly_temperature_2m" AS "analytics_hourly_temperature_2m",
    a."hourly_et0_fao_evapotranspiration" AS "analytics_hourly_et0_fao_evapotranspiration",
    a."hourly_rain" AS "analytics_hourly_rain",
    a."hourly_snowfall" AS "analytics_hourly_snowfall",
    a."hourly_snow_depth" AS "analytics_hourly_snow_depth",
    a."hourly_dew_point_2m" AS "analytics_hourly_dew_point_2m",
    a."hourly_relative_humidity_2m" AS "analytics_hourly_relative_humidity_2m",
    a."hourly_weather_code" AS "analytics_hourly_weather_code",
    a."hourly_cloud_cover" AS "analytics_hourly_cloud_cover",
    a."hourly_wind_speed_10m" AS "analytics_hourly_wind_speed_10m",
    a."hourly_soil_temperature_0_to_7cm" AS "analytics_hourly_soil_temperature_0_to_7cm",
    a."hourly_soil_moisture_0_to_7cm" AS "analytics_hourly_soil_moisture_0_to_7cm",
    a."hourly_soil_moisture_7_to_28cm" AS "analytics_hourly_soil_moisture_7_to_28cm",
    a."hourly_soil_temperature_7_to_28cm" AS "analytics_hourly_soil_temperature_7_to_28cm",
    a."hourly_soil_moisture_28_to_100cm" AS "analytics_hourly_soil_moisture_28_to_100cm",
    a."hourly_soil_moisture_100_to_255cm" AS "analytics_hourly_soil_moisture_100_to_255cm",
    a."hourly_soil_temperature_28_to_100cm" AS "analytics_hourly_soil_temperature_28_to_100cm",
    a."hourly_soil_temperature_100_to_255cm" AS "analytics_hourly_soil_temperature_100_to_255cm",
    a."daily_weather_code" AS "analytics_daily_weather_code",
    a."daily_temperature_2m_mean" AS "analytics_daily_temperature_2m_mean",
    a."daily_temperature_2m_max" AS "analytics_daily_temperature_2m_max",
    a."daily_temperature_2m_min" AS "analytics_daily_temperature_2m_min",
    a."daily_sunshine_duration" AS "analytics_daily_sunshine_duration",
    a."daily_precipitation_sum" AS "analytics_daily_precipitation_sum",
    a."daily_rain_sum" AS "analytics_daily_rain_sum",
    a."daily_snowfall_sum" AS "analytics_daily_snowfall_sum",
    a."daily_shortwave_radiation_sum" AS "analytics_daily_shortwave_radiation_sum",
    a."daily_et0_fao_evapotranspiration" AS "analytics_daily_et0_fao_evapotranspiration",
    a."daily_wind_speed_10m_max" AS "analytics_daily_wind_speed_10m_max",
    a."unplanned_outage_count_prev_24h" AS "analytics_unplanned_outage_count_prev_24h",
    a."unplanned_outage_count_prev_7d" AS "analytics_unplanned_outage_count_prev_7d",
    a."unplanned_outage_ratio_prev_24h" AS "analytics_unplanned_outage_ratio_prev_24h",
    a."unplanned_outage_ratio_prev_7d" AS "analytics_unplanned_outage_ratio_prev_7d",
    a."pegel_wert_avg_prev_24h",
    a."pegel_wert_min_prev_24h",
    a."pegel_wert_max_prev_24h",
    a."pegel_wert_stddev_prev_24h",
    a."pegel_wert_avg_prev_7d",
    a."pegel_wert_stddev_prev_7d",
    a."pegel_wert_avg_next_24h",
    a."pegel_wert_min_next_24h",
    a."pegel_wert_max_next_24h",
    a."pegel_wert_stddev_next_24h",
    a."pegel_wert_avg_next_7d",
    a."pegel_wert_stddev_next_7d",
    a."pegel_wert_delta_prev_1h",
    a."pegel_wert_delta_next_1h",
    a."hourly_temperature_2m_lag_1h" AS "analytics_hourly_temperature_2m_lag_1h",
    a."hourly_temperature_2m_lag_24h" AS "analytics_hourly_temperature_2m_lag_24h",
    a."hourly_temperature_2m_lag_7d" AS "analytics_hourly_temperature_2m_lag_7d",
    a."hourly_temperature_2m_avg_prev_24h",
    a."hourly_temperature_2m_min_prev_24h",
    a."hourly_temperature_2m_max_prev_24h",
    a."hourly_temperature_2m_stddev_prev_24h",
    a."hourly_temperature_2m_avg_prev_7d",
    a."hourly_temperature_2m_stddev_prev_7d",
    a."hourly_temperature_2m_avg_next_24h",
    a."hourly_temperature_2m_min_next_24h",
    a."hourly_temperature_2m_max_next_24h",
    a."hourly_temperature_2m_stddev_next_24h",
    a."hourly_temperature_2m_avg_next_7d",
    a."hourly_temperature_2m_stddev_next_7d",
    a."hourly_temperature_2m_delta_prev_1h",
    a."hourly_temperature_2m_delta_next_1h",
    a."hourly_rain_lag_1h" AS "analytics_hourly_rain_lag_1h",
    a."hourly_rain_lag_24h" AS "analytics_hourly_rain_lag_24h",
    a."hourly_rain_lag_7d",
    a."hourly_rain_avg_prev_24h",
    a."hourly_rain_sum_prev_24h",
    a."hourly_rain_max_prev_24h",
    a."hourly_rain_avg_prev_7d",
    a."hourly_rain_sum_prev_7d",
    a."hourly_rain_avg_next_24h",
    a."hourly_rain_sum_next_24h",
    a."hourly_rain_max_next_24h",
    a."hourly_rain_avg_next_7d",
    a."hourly_rain_sum_next_7d",
    a."hourly_wind_speed_10m_lag_1h" AS "analytics_hourly_wind_speed_10m_lag_1h",
    a."hourly_wind_speed_10m_lag_24h" AS "analytics_hourly_wind_speed_10m_lag_24h",
    a."hourly_wind_speed_10m_lag_7d",
    a."hourly_wind_speed_10m_avg_prev_24h",
    a."hourly_wind_speed_10m_max_prev_24h",
    a."hourly_wind_speed_10m_stddev_prev_24h",
    a."hourly_wind_speed_10m_avg_prev_7d",
    a."hourly_wind_speed_10m_stddev_prev_7d",
    a."hourly_wind_speed_10m_avg_next_24h",
    a."hourly_wind_speed_10m_max_next_24h",
    a."hourly_wind_speed_10m_stddev_next_24h",
    a."hourly_wind_speed_10m_avg_next_7d",
    a."hourly_wind_speed_10m_stddev_next_7d",
    a."actual_generation_brown_coal_lead_1h",
    a."actual_generation_brown_coal_lead_24h",
    a."actual_generation_brown_coal_lead_7d",
    a."actual_generation_brown_coal_avg_prev_24h",
    a."actual_generation_brown_coal_avg_prev_7d",
    a."actual_generation_brown_coal_avg_next_24h",
    a."actual_generation_brown_coal_avg_next_7d",
    a."actual_generation_gas_lead_1h",
    a."actual_generation_gas_lead_24h",
    a."actual_generation_gas_lead_7d",
    a."actual_generation_gas_avg_prev_24h",
    a."actual_generation_gas_avg_prev_7d",
    a."actual_generation_gas_avg_next_24h",
    a."actual_generation_gas_avg_next_7d",
    a."actual_generation_hard_coal_lead_1h",
    a."actual_generation_hard_coal_lead_24h",
    a."actual_generation_hard_coal_lead_7d",
    a."actual_generation_hard_coal_avg_prev_24h",
    a."actual_generation_hard_coal_avg_prev_7d",
    a."actual_generation_hard_coal_avg_next_24h",
    a."actual_generation_hard_coal_avg_next_7d",
    a."actual_generation_hydro_run_of_river_lead_1h",
    a."actual_generation_hydro_run_of_river_lead_24h",
    a."actual_generation_hydro_run_of_river_lead_7d",
    a."actual_generation_hydro_run_of_river_avg_prev_24h",
    a."actual_generation_hydro_run_of_river_avg_prev_7d",
    a."actual_generation_hydro_run_of_river_avg_next_24h",
    a."actual_generation_hydro_run_of_river_avg_next_7d",
    a."actual_generation_hydro_reservoir_lead_1h",
    a."actual_generation_hydro_reservoir_lead_24h",
    a."actual_generation_hydro_reservoir_lead_7d",
    a."actual_generation_hydro_reservoir_avg_prev_24h",
    a."actual_generation_hydro_reservoir_avg_prev_7d",
    a."actual_generation_hydro_reservoir_avg_next_24h",
    a."actual_generation_hydro_reservoir_avg_next_7d",
    a."actual_generation_nuclear_lead_1h",
    a."actual_generation_nuclear_lead_24h",
    a."actual_generation_nuclear_lead_7d",
    a."actual_generation_nuclear_avg_prev_24h",
    a."actual_generation_nuclear_avg_prev_7d",
    a."actual_generation_nuclear_avg_next_24h",
    a."actual_generation_nuclear_avg_next_7d",
    a."actual_generation_solar_lead_1h",
    a."actual_generation_solar_lead_24h",
    a."actual_generation_solar_lead_7d",
    a."actual_generation_solar_avg_prev_24h",
    a."actual_generation_solar_avg_prev_7d",
    a."actual_generation_solar_avg_next_24h",
    a."actual_generation_solar_avg_next_7d",
    a."actual_generation_wind_offshore_lead_1h",
    a."actual_generation_wind_offshore_lead_24h",
    a."actual_generation_wind_offshore_lead_7d",
    a."actual_generation_wind_offshore_avg_prev_24h",
    a."actual_generation_wind_offshore_avg_prev_7d",
    a."actual_generation_wind_offshore_avg_next_24h",
    a."actual_generation_wind_offshore_avg_next_7d",
    a."actual_generation_wind_onshore_lead_1h",
    a."actual_generation_wind_onshore_lead_24h",
    a."actual_generation_wind_onshore_lead_7d",
    a."actual_generation_wind_onshore_avg_prev_24h",
    a."actual_generation_wind_onshore_avg_prev_7d",
    a."actual_generation_wind_onshore_avg_next_24h",
    a."actual_generation_wind_onshore_avg_next_7d",
    a."day_ahead_load_total_forecast_mw_lead_1h",
    a."day_ahead_load_total_forecast_mw_lead_24h",
    a."day_ahead_load_total_forecast_mw_lead_7d",
    a."day_ahead_load_total_forecast_mw_avg_prev_24h",
    a."day_ahead_load_total_forecast_mw_stddev_prev_24h",
    a."day_ahead_load_total_forecast_mw_avg_prev_7d",
    a."day_ahead_load_total_forecast_mw_avg_next_24h",
    a."day_ahead_load_total_forecast_mw_stddev_next_24h",
    a."day_ahead_load_total_forecast_mw_avg_next_7d",
    a."day_ahead_residual_load_forecast_mw_lead_1h",
    a."day_ahead_residual_load_forecast_mw_lead_24h",
    a."day_ahead_residual_load_forecast_mw_lead_7d",
    a."day_ahead_residual_load_forecast_mw_avg_prev_24h",
    a."day_ahead_residual_load_forecast_mw_stddev_prev_24h",
    a."day_ahead_residual_load_forecast_mw_avg_prev_7d",
    a."day_ahead_residual_load_forecast_mw_avg_next_24h",
    a."day_ahead_residual_load_forecast_mw_stddev_next_24h",
    a."day_ahead_residual_load_forecast_mw_avg_next_7d",
    a."week_ahead_load_forecast_midpoint_mw_lead_1h",
    a."week_ahead_load_forecast_midpoint_mw_lead_24h",
    a."week_ahead_load_forecast_midpoint_mw_lead_7d",
    a."week_ahead_load_forecast_midpoint_mw_avg_prev_24h",
    a."week_ahead_load_forecast_midpoint_mw_stddev_prev_24h",
    a."week_ahead_load_forecast_midpoint_mw_avg_prev_7d",
    a."week_ahead_load_forecast_midpoint_mw_avg_next_24h",
    a."week_ahead_load_forecast_midpoint_mw_stddev_next_24h",
    a."week_ahead_load_forecast_midpoint_mw_avg_next_7d",
    a."day_ahead_price_eur_mwh_lead_1h",
    a."day_ahead_price_eur_mwh_lead_24h",
    a."day_ahead_price_eur_mwh_lead_7d",
    a."day_ahead_price_eur_mwh_avg_prev_24h",
    a."day_ahead_price_eur_mwh_min_prev_24h",
    a."day_ahead_price_eur_mwh_max_prev_24h",
    a."day_ahead_price_eur_mwh_stddev_prev_24h",
    a."day_ahead_price_eur_mwh_avg_prev_7d",
    a."day_ahead_price_eur_mwh_avg_next_24h",
    a."day_ahead_price_eur_mwh_min_next_24h",
    a."day_ahead_price_eur_mwh_max_next_24h",
    a."day_ahead_price_eur_mwh_stddev_next_24h",
    a."day_ahead_price_eur_mwh_avg_next_7d",
    a."rebap_preis_lead_1h",
    a."rebap_preis_lead_24h",
    a."rebap_preis_lead_7d",
    a."rebap_preis_avg_prev_24h",
    a."rebap_preis_stddev_prev_24h",
    a."rebap_preis_avg_next_24h",
    a."rebap_preis_stddev_next_24h",
    a."nrv_saldo_mw_lead_1h",
    a."nrv_saldo_mw_lead_24h",
    a."nrv_saldo_mw_lead_7d",
    a."nrv_saldo_mw_avg_prev_24h",
    a."nrv_saldo_mw_stddev_prev_24h",
    a."nrv_saldo_mw_avg_next_24h",
    a."nrv_saldo_mw_stddev_next_24h",
    a."pegel_wert_lead_1h",
    a."pegel_wert_lead_2h",
    a."pegel_wert_lead_4h",
    a."pegel_wert_lead_8h",
    a."pegel_wert_lead_16h",
    a."pegel_wert_lead_32h",
    a."pegel_wert_lead_64h",
    a."pegel_wert_lead_96h",
    a."pegel_wert_lead_168h",
    a."hourly_temperature_2m_lead_1h",
    a."hourly_temperature_2m_lead_2h",
    a."hourly_temperature_2m_lead_4h",
    a."hourly_temperature_2m_lead_8h",
    a."hourly_temperature_2m_lead_16h",
    a."hourly_temperature_2m_lead_32h",
    a."hourly_temperature_2m_lead_64h",
    a."hourly_temperature_2m_lead_96h",
    a."hourly_temperature_2m_lead_168h",
    a."hourly_et0_fao_evapotranspiration_lead_1h",
    a."hourly_et0_fao_evapotranspiration_lead_2h",
    a."hourly_et0_fao_evapotranspiration_lead_4h",
    a."hourly_et0_fao_evapotranspiration_lead_8h",
    a."hourly_et0_fao_evapotranspiration_lead_16h",
    a."hourly_et0_fao_evapotranspiration_lead_32h",
    a."hourly_et0_fao_evapotranspiration_lead_64h",
    a."hourly_et0_fao_evapotranspiration_lead_96h",
    a."hourly_et0_fao_evapotranspiration_lead_168h",
    a."hourly_rain_lead_1h",
    a."hourly_rain_lead_2h",
    a."hourly_rain_lead_4h",
    a."hourly_rain_lead_8h",
    a."hourly_rain_lead_16h",
    a."hourly_rain_lead_32h",
    a."hourly_rain_lead_64h",
    a."hourly_rain_lead_96h",
    a."hourly_rain_lead_168h",
    a."hourly_snowfall_lead_1h",
    a."hourly_snowfall_lead_2h",
    a."hourly_snowfall_lead_4h",
    a."hourly_snowfall_lead_8h",
    a."hourly_snowfall_lead_16h",
    a."hourly_snowfall_lead_32h",
    a."hourly_snowfall_lead_64h",
    a."hourly_snowfall_lead_96h",
    a."hourly_snowfall_lead_168h",
    a."hourly_snow_depth_lead_1h",
    a."hourly_snow_depth_lead_2h",
    a."hourly_snow_depth_lead_4h",
    a."hourly_snow_depth_lead_8h",
    a."hourly_snow_depth_lead_16h",
    a."hourly_snow_depth_lead_32h",
    a."hourly_snow_depth_lead_64h",
    a."hourly_snow_depth_lead_96h",
    a."hourly_snow_depth_lead_168h",
    a."hourly_dew_point_2m_lead_1h",
    a."hourly_dew_point_2m_lead_2h",
    a."hourly_dew_point_2m_lead_4h",
    a."hourly_dew_point_2m_lead_8h",
    a."hourly_dew_point_2m_lead_16h",
    a."hourly_dew_point_2m_lead_32h",
    a."hourly_dew_point_2m_lead_64h",
    a."hourly_dew_point_2m_lead_96h",
    a."hourly_dew_point_2m_lead_168h",
    a."hourly_relative_humidity_2m_lead_1h",
    a."hourly_relative_humidity_2m_lead_2h",
    a."hourly_relative_humidity_2m_lead_4h",
    a."hourly_relative_humidity_2m_lead_8h",
    a."hourly_relative_humidity_2m_lead_16h",
    a."hourly_relative_humidity_2m_lead_32h",
    a."hourly_relative_humidity_2m_lead_64h",
    a."hourly_relative_humidity_2m_lead_96h",
    a."hourly_relative_humidity_2m_lead_168h",
    a."hourly_weather_code_lead_1h",
    a."hourly_weather_code_lead_2h",
    a."hourly_weather_code_lead_4h",
    a."hourly_weather_code_lead_8h",
    a."hourly_weather_code_lead_16h",
    a."hourly_weather_code_lead_32h",
    a."hourly_weather_code_lead_64h",
    a."hourly_weather_code_lead_96h",
    a."hourly_weather_code_lead_168h",
    a."hourly_cloud_cover_lead_1h",
    a."hourly_cloud_cover_lead_2h",
    a."hourly_cloud_cover_lead_4h",
    a."hourly_cloud_cover_lead_8h",
    a."hourly_cloud_cover_lead_16h",
    a."hourly_cloud_cover_lead_32h",
    a."hourly_cloud_cover_lead_64h",
    a."hourly_cloud_cover_lead_96h",
    a."hourly_cloud_cover_lead_168h",
    a."hourly_wind_speed_10m_lead_1h",
    a."hourly_wind_speed_10m_lead_2h",
    a."hourly_wind_speed_10m_lead_4h",
    a."hourly_wind_speed_10m_lead_8h",
    a."hourly_wind_speed_10m_lead_16h",
    a."hourly_wind_speed_10m_lead_32h",
    a."hourly_wind_speed_10m_lead_64h",
    a."hourly_wind_speed_10m_lead_96h",
    a."hourly_wind_speed_10m_lead_168h",
    a."hourly_soil_temperature_0_to_7cm_lead_1h",
    a."hourly_soil_temperature_0_to_7cm_lead_2h",
    a."hourly_soil_temperature_0_to_7cm_lead_4h",
    a."hourly_soil_temperature_0_to_7cm_lead_8h",
    a."hourly_soil_temperature_0_to_7cm_lead_16h",
    a."hourly_soil_temperature_0_to_7cm_lead_32h",
    a."hourly_soil_temperature_0_to_7cm_lead_64h",
    a."hourly_soil_temperature_0_to_7cm_lead_96h",
    a."hourly_soil_temperature_0_to_7cm_lead_168h",
    a."hourly_soil_moisture_0_to_7cm_lead_1h",
    a."hourly_soil_moisture_0_to_7cm_lead_2h",
    a."hourly_soil_moisture_0_to_7cm_lead_4h",
    a."hourly_soil_moisture_0_to_7cm_lead_8h",
    a."hourly_soil_moisture_0_to_7cm_lead_16h",
    a."hourly_soil_moisture_0_to_7cm_lead_32h",
    a."hourly_soil_moisture_0_to_7cm_lead_64h",
    a."hourly_soil_moisture_0_to_7cm_lead_96h",
    a."hourly_soil_moisture_0_to_7cm_lead_168h",
    a."hourly_soil_moisture_7_to_28cm_lead_1h",
    a."hourly_soil_moisture_7_to_28cm_lead_2h",
    a."hourly_soil_moisture_7_to_28cm_lead_4h",
    a."hourly_soil_moisture_7_to_28cm_lead_8h",
    a."hourly_soil_moisture_7_to_28cm_lead_16h",
    a."hourly_soil_moisture_7_to_28cm_lead_32h",
    a."hourly_soil_moisture_7_to_28cm_lead_64h",
    a."hourly_soil_moisture_7_to_28cm_lead_96h",
    a."hourly_soil_moisture_7_to_28cm_lead_168h",
    a."hourly_soil_temperature_7_to_28cm_lead_1h",
    a."hourly_soil_temperature_7_to_28cm_lead_2h",
    a."hourly_soil_temperature_7_to_28cm_lead_4h",
    a."hourly_soil_temperature_7_to_28cm_lead_8h",
    a."hourly_soil_temperature_7_to_28cm_lead_16h",
    a."hourly_soil_temperature_7_to_28cm_lead_32h",
    a."hourly_soil_temperature_7_to_28cm_lead_64h",
    a."hourly_soil_temperature_7_to_28cm_lead_96h",
    a."hourly_soil_temperature_7_to_28cm_lead_168h",
    a."hourly_soil_moisture_28_to_100cm_lead_1h",
    a."hourly_soil_moisture_28_to_100cm_lead_2h",
    a."hourly_soil_moisture_28_to_100cm_lead_4h",
    a."hourly_soil_moisture_28_to_100cm_lead_8h",
    a."hourly_soil_moisture_28_to_100cm_lead_16h",
    a."hourly_soil_moisture_28_to_100cm_lead_32h",
    a."hourly_soil_moisture_28_to_100cm_lead_64h",
    a."hourly_soil_moisture_28_to_100cm_lead_96h",
    a."hourly_soil_moisture_28_to_100cm_lead_168h",
    a."hourly_soil_moisture_100_to_255cm_lead_1h",
    a."hourly_soil_moisture_100_to_255cm_lead_2h",
    a."hourly_soil_moisture_100_to_255cm_lead_4h",
    a."hourly_soil_moisture_100_to_255cm_lead_8h",
    a."hourly_soil_moisture_100_to_255cm_lead_16h",
    a."hourly_soil_moisture_100_to_255cm_lead_32h",
    a."hourly_soil_moisture_100_to_255cm_lead_64h",
    a."hourly_soil_moisture_100_to_255cm_lead_96h",
    a."hourly_soil_moisture_100_to_255cm_lead_168h",
    a."hourly_soil_temperature_28_to_100cm_lead_1h",
    a."hourly_soil_temperature_28_to_100cm_lead_2h",
    a."hourly_soil_temperature_28_to_100cm_lead_4h",
    a."hourly_soil_temperature_28_to_100cm_lead_8h",
    a."hourly_soil_temperature_28_to_100cm_lead_16h",
    a."hourly_soil_temperature_28_to_100cm_lead_32h",
    a."hourly_soil_temperature_28_to_100cm_lead_64h",
    a."hourly_soil_temperature_28_to_100cm_lead_96h",
    a."hourly_soil_temperature_28_to_100cm_lead_168h",
    a."hourly_soil_temperature_100_to_255cm_lead_1h",
    a."hourly_soil_temperature_100_to_255cm_lead_2h",
    a."hourly_soil_temperature_100_to_255cm_lead_4h",
    a."hourly_soil_temperature_100_to_255cm_lead_8h",
    a."hourly_soil_temperature_100_to_255cm_lead_16h",
    a."hourly_soil_temperature_100_to_255cm_lead_32h",
    a."hourly_soil_temperature_100_to_255cm_lead_64h",
    a."hourly_soil_temperature_100_to_255cm_lead_96h",
    a."hourly_soil_temperature_100_to_255cm_lead_168h",
    a."new_unplanned_outage_start_next_0_1h",
    a."new_unplanned_outage_start_next_1_2h",
    a."new_unplanned_outage_start_next_2_4h",
    a."new_unplanned_outage_start_next_4_8h",
    a."new_unplanned_outage_start_next_8_16h",
    a."new_unplanned_outage_start_next_16_32h",
    a."new_unplanned_outage_start_next_32_64h",
    a."new_unplanned_outage_start_next_64_96h",
    a."new_unplanned_outage_start_next_96_168h",
    a."unplanned_outage_active_next_0_1h",
    a."unplanned_outage_active_next_1_2h",
    a."unplanned_outage_active_next_2_4h",
    a."unplanned_outage_active_next_4_8h",
    a."unplanned_outage_active_next_8_16h",
    a."unplanned_outage_active_next_16_32h",
    a."unplanned_outage_active_next_32_64h",
    a."unplanned_outage_active_next_64_96h",
    a."unplanned_outage_active_next_96_168h"
FROM historical_features f
LEFT JOIN analytics_features a
  ON a.resource_eic = f.resource_eic
 AND a."timestamp" = f."timestamp"
LEFT JOIN outage_history_features AS outage_history
  ON outage_history.resource_eic = f.resource_eic
 AND outage_history."timestamp" = f."timestamp"
WITH DATA;

CREATE UNIQUE INDEX IF NOT EXISTS timeseries_features_resource_timestamp_uidx
    ON analytics.timeseries_features (resource_eic, "timestamp");

-- BEGIN POPULATED-ONLY VALIDATION
ANALYZE analytics.timeseries_features;

DO $$
DECLARE
    has_null_key boolean;
    has_invalid_history_support boolean;
    has_invalid_smard_support boolean;
    has_invalid_history_flag boolean;
    has_target_outside_observed_grid boolean;
BEGIN
    SELECT
        bool_or(resource_eic IS NULL OR "timestamp" IS NULL),
        bool_or(
            outage_history_observed_hours_prev_30d NOT BETWEEN 0 AND 720
            OR outage_history_observed_hours_prev_90d NOT BETWEEN 0 AND 2160
            OR outage_history_observed_hours_prev_365d NOT BETWEEN 0 AND 8760
        ),
        bool_or(
            smard_observed_hours_prev_24h NOT BETWEEN 0 AND 24
            OR smard_observed_hours_prev_168h NOT BETWEEN 0 AND 168
        ),
        bool_or(
            outage_history_365d_complete IS DISTINCT FROM (
                outage_history_observed_hours_prev_365d = 8760
            )
        ),
        bool_or(
            is_history_warmup_hour IS TRUE
            AND (
                new_unplanned_outage_start_next_0_1h IS NOT NULL
                OR new_unplanned_outage_start_next_1_2h IS NOT NULL
                OR new_unplanned_outage_start_next_2_4h IS NOT NULL
                OR new_unplanned_outage_start_next_4_8h IS NOT NULL
                OR new_unplanned_outage_start_next_8_16h IS NOT NULL
                OR new_unplanned_outage_start_next_16_32h IS NOT NULL
                OR new_unplanned_outage_start_next_32_64h IS NOT NULL
                OR new_unplanned_outage_start_next_64_96h IS NOT NULL
                OR new_unplanned_outage_start_next_96_168h IS NOT NULL
                OR unplanned_outage_active_next_0_1h IS NOT NULL
                OR unplanned_outage_active_next_1_2h IS NOT NULL
                OR unplanned_outage_active_next_2_4h IS NOT NULL
                OR unplanned_outage_active_next_4_8h IS NOT NULL
                OR unplanned_outage_active_next_8_16h IS NOT NULL
                OR unplanned_outage_active_next_16_32h IS NOT NULL
                OR unplanned_outage_active_next_32_64h IS NOT NULL
                OR unplanned_outage_active_next_64_96h IS NOT NULL
                OR unplanned_outage_active_next_96_168h IS NOT NULL
            )
        )
    INTO
        has_null_key,
        has_invalid_history_support,
        has_invalid_smard_support,
        has_invalid_history_flag,
        has_target_outside_observed_grid
    FROM analytics.timeseries_features;

    IF COALESCE(has_null_key, false) THEN
        RAISE EXCEPTION 'analytics.timeseries_features contains NULL key values';
    END IF;
    IF COALESCE(has_invalid_history_support, false) THEN
        RAISE EXCEPTION 'analytics.timeseries_features contains invalid outage-history support counts';
    END IF;
    IF COALESCE(has_invalid_smard_support, false) THEN
        RAISE EXCEPTION 'analytics.timeseries_features contains invalid SMARD support counts';
    END IF;
    IF COALESCE(has_invalid_history_flag, false) THEN
        RAISE EXCEPTION 'analytics.timeseries_features contains an inconsistent 8760-hour completeness flag';
    END IF;
    IF COALESCE(has_target_outside_observed_grid, false) THEN
        RAISE EXCEPTION 'analytics.timeseries_features exposes targets outside observed study hours';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries_features AS features
        JOIN analytics.timeseries AS base
          USING (resource_eic, "timestamp")
        WHERE features.is_history_warmup_hour
                IS DISTINCT FROM base.is_history_warmup_hour
           OR features.is_observed_study_hour
                IS DISTINCT FROM base.is_observed_study_hour
           OR features.is_history_warmup_hour
                = features.is_observed_study_hour
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries_features contains an invalid warm-up/study classification';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries_features AS features
        JOIN analytics.timeseries AS current_hour
          USING (resource_eic, "timestamp")
        LEFT JOIN analytics.timeseries AS predecessor
          ON predecessor.resource_eic = current_hour.resource_eic
         AND predecessor."timestamp"
                = current_hour."timestamp" - INTERVAL '1 hour'
        WHERE features.new_unplanned_outage_start IS DISTINCT FROM (
                  COALESCE(current_hour.unplanned_outage, false)
                  AND predecessor.resource_eic IS NOT NULL
                  AND COALESCE(predecessor.unplanned_outage, false) IS FALSE
              )
           OR features.new_unplanned_outage_end IS DISTINCT FROM (
                  NOT COALESCE(current_hour.unplanned_outage, false)
                  AND predecessor.resource_eic IS NOT NULL
                  AND COALESCE(predecessor.unplanned_outage, false) IS TRUE
              )
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries_features contains an outage transition without an exact t-1 predecessor state';
    END IF;

    IF EXISTS (
        WITH panel_starts AS (
            SELECT
                resource_eic,
                min("timestamp") AS panel_start
            FROM analytics.timeseries
            GROUP BY resource_eic
        )
        SELECT 1
        FROM panel_starts
        JOIN analytics.timeseries AS first_hour
          ON first_hour.resource_eic = panel_starts.resource_eic
         AND first_hour."timestamp" = panel_starts.panel_start
        JOIN analytics.timeseries_features AS following_features
          ON following_features.resource_eic = panel_starts.resource_eic
         AND following_features."timestamp"
                = panel_starts.panel_start + INTERVAL '1 hour'
        WHERE COALESCE(first_hour.unplanned_outage, false)
          AND (
              following_features.has_observed_prior_unplanned_outage_start
              OR following_features.hours_since_last_unplanned_outage_start
                    IS NOT NULL
          )
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries_features treats a left-censored panel-edge outage as an observed start';
    END IF;

    IF EXISTS (
        WITH first_observed_hours AS (
            SELECT
                resource_eic,
                min("timestamp") AS first_observed_timestamp
            FROM analytics.timeseries_features
            WHERE is_observed_study_hour IS TRUE
            GROUP BY resource_eic
        )
        SELECT 1
        FROM analytics.timeseries_features AS features
        JOIN first_observed_hours
          ON first_observed_hours.resource_eic = features.resource_eic
         AND first_observed_hours.first_observed_timestamp
                = features."timestamp"
        WHERE features.outage_history_observed_hours_prev_365d <> 8760
           OR features.outage_history_365d_complete IS NOT TRUE
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries_features lacks the full 2015 outage-history warm-up at the first observed study hour';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.timeseries AS base
        FULL JOIN analytics.timeseries_features AS features
          USING (resource_eic, "timestamp")
        WHERE base.resource_eic IS NULL
           OR features.resource_eic IS NULL
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries_features key set differs from analytics.timeseries';
    END IF;

    IF EXISTS (
        WITH observed_ends AS (
            SELECT resource_eic, max("timestamp") AS observed_end
            FROM analytics.timeseries_features
            WHERE is_observed_study_hour IS TRUE
            GROUP BY resource_eic
        )
        SELECT 1
        FROM analytics.timeseries_features AS features
        JOIN observed_ends USING (resource_eic)
        WHERE features.is_observed_study_hour IS TRUE
          AND features."timestamp" <= observed_end - INTERVAL '168 hours'
          AND (
              features.new_unplanned_outage_start_next_0_1h IS NULL
              OR features.new_unplanned_outage_start_next_1_2h IS NULL
              OR features.new_unplanned_outage_start_next_2_4h IS NULL
              OR features.new_unplanned_outage_start_next_4_8h IS NULL
              OR features.new_unplanned_outage_start_next_8_16h IS NULL
              OR features.new_unplanned_outage_start_next_16_32h IS NULL
              OR features.new_unplanned_outage_start_next_32_64h IS NULL
              OR features.new_unplanned_outage_start_next_64_96h IS NULL
              OR features.new_unplanned_outage_start_next_96_168h IS NULL
              OR features.unplanned_outage_active_next_0_1h IS NULL
              OR features.unplanned_outage_active_next_1_2h IS NULL
              OR features.unplanned_outage_active_next_2_4h IS NULL
              OR features.unplanned_outage_active_next_4_8h IS NULL
              OR features.unplanned_outage_active_next_8_16h IS NULL
              OR features.unplanned_outage_active_next_16_32h IS NULL
              OR features.unplanned_outage_active_next_32_64h IS NULL
              OR features.unplanned_outage_active_next_64_96h IS NULL
              OR features.unplanned_outage_active_next_96_168h IS NULL
          )
    ) THEN
        RAISE EXCEPTION
            'analytics.timeseries_features lacks a complete target window on a supported observed-study row';
    END IF;
END $$;
-- END POPULATED-ONLY VALIDATION

COMMENT ON MATERIALIZED VIEW analytics.timeseries_features IS
    'Compact shared feature materialization restricted to the model-entry, direct EDA, and build-validation column contract. Includes backward-looking historical features, observed analytics features, disjoint analytics targets, observed Pegel/hourly-weather point leads at the target endpoints through 168h, and distinct Open-Meteo forecast/synthesis hourly leads plus local-date daily summaries for which issue times are intentionally ignored. Synthetic historical values are retrospective weather reconstructions based on realized valid-time weather and a modelled error, not deployable real-time covariates.';

COMMENT ON COLUMN analytics.timeseries_features.is_history_warmup_hour IS
    'True only for the dense 2015 outage-history support rows; these rows remain auditable here but are excluded from every final model view.';
COMMENT ON COLUMN analytics.timeseries_features.asset_age_years IS
    'Resource age at the row timestamp in Julian years (365.25d), derived from the best available commissioning date; NULL when the date is unavailable or after the row timestamp.';
COMMENT ON COLUMN analytics.timeseries_features.commissioned_on_missing IS
    'True when the resource has no commissioning date from which asset_age_years can be derived.';
COMMENT ON COLUMN analytics.timeseries_features.pegel_wert_station_causal_zscore IS
    'Station-normalized water-level anomaly using only deduplicated station-hour observations through t-1h in the expanding reference mean and standard deviation.';
COMMENT ON COLUMN analytics.timeseries_features.hours_since_last_unplanned_outage_start IS
    'Elapsed hours since the latest detected unplanned-outage start in canonical outage-history support hours strictly before the row timestamp, including the 2015 warm-up; NULL when no prior observed start exists.';
COMMENT ON COLUMN analytics.timeseries_features.hours_since_last_unplanned_outage_end IS
    'Elapsed hours since the latest detected unplanned-outage end in canonical outage-history support hours strictly before the row timestamp, including the 2015 warm-up; NULL when no prior observed end exists.';
COMMENT ON COLUMN analytics.timeseries_features.has_observed_prior_unplanned_outage_start IS
    'True when an exact false-to-true unplanned-outage transition was detected strictly before the row timestamp in the canonical outage-history panel, including the 2015 warm-up.';
COMMENT ON COLUMN analytics.timeseries_features.has_observed_prior_unplanned_outage_end IS
    'True when an exact true-to-false unplanned-outage transition was detected strictly before the row timestamp in the canonical outage-history panel, including the 2015 warm-up.';
COMMENT ON COLUMN analytics.timeseries_features.outage_history_observed_hours_prev_30d IS
    'Number of dense canonical outage-history support hours in t-720h through t-1h.';
COMMENT ON COLUMN analytics.timeseries_features.outage_history_observed_hours_prev_90d IS
    'Number of dense canonical outage-history support hours in t-2160h through t-1h.';
COMMENT ON COLUMN analytics.timeseries_features.outage_history_observed_hours_prev_365d IS
    'Number of dense canonical outage-history support hours in t-8760h through t-1h.';
COMMENT ON COLUMN analytics.timeseries_features.outage_history_365d_complete IS
    'True exactly when the preceding fixed 8760-hour window contains 8760 canonical outage-history support hours; the 2015 warm-up counts as support but is excluded from all model views.';
COMMENT ON COLUMN analytics.timeseries_features.new_unplanned_outage_start IS
    'Audit-only current-hour false-to-true transition flag; true requires an exact t-1 row whose unplanned-outage state was false, so a left-censored active panel edge is never a start.';
COMMENT ON COLUMN analytics.timeseries_features.new_unplanned_outage_end IS
    'Audit-only current-hour true-to-false transition flag; true requires an exact t-1 row whose unplanned-outage state was true.';
COMMENT ON COLUMN analytics.timeseries_features.smard_observed_hours_prev_168h IS
    'Number of complete SMARD observations in the fixed 168-hour interval t-168h through t-1h; used only for SMARD cohort eligibility.';
COMMENT ON COLUMN analytics.timeseries_features.day_ahead_residual_load_share IS
    'Day-ahead residual-load forecast divided by the day-ahead total-load forecast; NULL when total load is zero or missing.';
