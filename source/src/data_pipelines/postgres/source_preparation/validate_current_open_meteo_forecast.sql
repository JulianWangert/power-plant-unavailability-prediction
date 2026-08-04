-- Optional validation for the operational current Open-Meteo snapshot.
-- This table is independent of the retrospective model-view rebuild.

BEGIN;

SET LOCAL TIME ZONE 'Europe/Berlin';

DO $validation$
DECLARE
    invalid_count bigint;
    resource_count bigint;
BEGIN
    IF to_regclass('open_meteo.forecast') IS NULL THEN
        RAISE EXCEPTION 'Optional relation open_meteo.forecast does not exist.';
    END IF;

    IF to_regclass('geo.resource_locations') IS NULL THEN
        RAISE EXCEPTION 'Required coordinate relation geo.resource_locations does not exist.';
    END IF;

    SELECT count(*)
    INTO resource_count
    FROM (
        SELECT DISTINCT resource_eic
        FROM geo.resource_locations
        WHERE resource_eic IS NOT NULL
          AND location_is_resolved
          AND lat IS NOT NULL
          AND lon IS NOT NULL
    ) resources;
    IF resource_count = 0 THEN
        RAISE EXCEPTION 'geo.resource_locations has no usable resolved resource coordinates.';
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM open_meteo.forecast
    WHERE resource_eic IS NULL
       OR "timestamp" IS NULL
       OR date IS NULL
       OR forecast_timestamp IS NULL
       OR daily_weather_code IS NULL
       OR date IS DISTINCT FROM ("timestamp" AT TIME ZONE 'Europe/Berlin')::date;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'open_meteo.forecast violates EIC/local-date/run/daily-code semantics for % rows.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM open_meteo.forecast
    WHERE hourly_temperature_2m IS NULL
       OR hourly_temperature_2m::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_et0_fao_evapotranspiration IS NULL
       OR hourly_et0_fao_evapotranspiration::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_rain IS NULL
       OR hourly_rain::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_snowfall IS NULL
       OR hourly_snowfall::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_snow_depth IS NULL
       OR hourly_snow_depth::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_dew_point_2m IS NULL
       OR hourly_dew_point_2m::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_relative_humidity_2m IS NULL
       OR hourly_relative_humidity_2m::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_cloud_cover IS NULL
       OR hourly_cloud_cover::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_wind_speed_10m IS NULL
       OR hourly_wind_speed_10m::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_soil_temperature_0_to_7cm IS NULL
       OR hourly_soil_temperature_0_to_7cm::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_soil_moisture_0_to_7cm IS NULL
       OR hourly_soil_moisture_0_to_7cm::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_soil_moisture_7_to_28cm IS NULL
       OR hourly_soil_moisture_7_to_28cm::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_soil_temperature_7_to_28cm IS NULL
       OR hourly_soil_temperature_7_to_28cm::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_soil_moisture_28_to_100cm IS NULL
       OR hourly_soil_moisture_28_to_100cm::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_soil_moisture_100_to_255cm IS NULL
       OR hourly_soil_moisture_100_to_255cm::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_soil_temperature_28_to_100cm IS NULL
       OR hourly_soil_temperature_28_to_100cm::text IN ('NaN', 'Infinity', '-Infinity')
       OR hourly_soil_temperature_100_to_255cm IS NULL
       OR hourly_soil_temperature_100_to_255cm::text IN ('NaN', 'Infinity', '-Infinity');
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'open_meteo.forecast contains NULL or non-finite values in at least one of the 17 continuous lead variables (% rows).',
            invalid_count;
    END IF;

    WITH resources AS (
        SELECT DISTINCT resource_eic
        FROM geo.resource_locations
        WHERE resource_eic IS NOT NULL
          AND location_is_resolved
          AND lat IS NOT NULL
          AND lon IS NOT NULL
    ),
    forecast_runs AS (
        SELECT
            resources.resource_eic,
            min(weather.forecast_timestamp) AS forecast_timestamp,
            count(DISTINCT weather.forecast_timestamp) AS run_count,
            min(weather."timestamp") AS start_timestamp,
            max(weather."timestamp") AS end_timestamp,
            count(weather."timestamp") AS row_count,
            count(DISTINCT weather."timestamp") AS timestamp_count
        FROM resources
        LEFT JOIN open_meteo.forecast weather USING (resource_eic)
        GROUP BY resources.resource_eic
    ),
    expected AS (
        SELECT runs.resource_eic, grid."timestamp"
        FROM forecast_runs runs
        CROSS JOIN LATERAL generate_series(
            runs.start_timestamp,
            runs.start_timestamp + INTERVAL '168 hours',
            INTERVAL '1 hour'
        ) grid("timestamp")
        WHERE runs.run_count = 1
          AND runs.start_timestamp IS NOT NULL
    ),
    actual AS (
        SELECT resource_eic, "timestamp"
        FROM open_meteo.forecast
    ),
    differences AS (
        (SELECT resource_eic, "timestamp" FROM expected
         EXCEPT SELECT resource_eic, "timestamp" FROM actual)
        UNION ALL
        (SELECT resource_eic, "timestamp" FROM actual
         EXCEPT SELECT resource_eic, "timestamp" FROM expected)
    ),
    invalid_runs AS (
        SELECT resource_eic
        FROM forecast_runs
        WHERE run_count <> 1
           OR forecast_timestamp IS NULL
           OR row_count <> 169
           OR timestamp_count <> 169
           OR end_timestamp IS DISTINCT FROM start_timestamp + INTERVAL '168 hours'
           OR start_timestamp < date_trunc('hour', forecast_timestamp) - INTERVAL '1 hour'
           OR start_timestamp > date_trunc('hour', forecast_timestamp)
    ),
    duplicate_keys AS (
        SELECT resource_eic, "timestamp"
        FROM actual
        GROUP BY resource_eic, "timestamp"
        HAVING count(*) <> 1
    )
    SELECT (SELECT count(*) FROM differences)
         + (SELECT count(*) FROM invalid_runs)
         + (SELECT count(*) FROM duplicate_keys)
    INTO invalid_count;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'open_meteo.forecast violates its single-run 169-hour UTC key contract at % keys/resources.',
            invalid_count;
    END IF;

    RAISE NOTICE 'Current Open-Meteo forecast validation passed.';
END
$validation$;

COMMIT;
