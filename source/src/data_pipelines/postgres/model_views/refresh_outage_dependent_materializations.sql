-- entsoe.unavailability_timeseries
-- Run through data_pipelines.postgres.tools.run_sql_script so every named block
-- receives its own autocommitted transaction.
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW entsoe.unavailability_timeseries;

-- entsoe.unavailability_timeseries_cleaned
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW entsoe.unavailability_timeseries_cleaned;

-- geo.power_plant_gauge_station_matches
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW geo.power_plant_gauge_station_matches;

-- geo.evaluable_power_plant_gauge_station_matches
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW geo.evaluable_power_plant_gauge_station_matches;

-- analytics.smard_generation_by_resource_hour
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW analytics.smard_generation_by_resource_hour;

-- analytics.timeseries
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW analytics.timeseries;

-- analytics.timeseries_features
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW analytics.timeseries_features;
