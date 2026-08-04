-- pegel_online.water_level_history_15min
-- Run through data_pipelines.postgres.tools.run_sql_script so every named block
-- receives its own autocommitted transaction.
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW pegel_online.water_level_history_15min;

-- pegel_online.water_level_history_interpolated_15_min
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW pegel_online.water_level_history_interpolated_15_min;

-- pegel_online.water_level_reference_stats_monthly
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW pegel_online.water_level_reference_stats_monthly;

-- pegel_online.water_level_reference_stats_overall
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW pegel_online.water_level_reference_stats_overall;

-- pegel_online.stations_with_sufficient_water_level_history_15min
SET statement_timeout = '10h';
SET TIME ZONE 'Europe/Berlin';
REFRESH MATERIALIZED VIEW pegel_online.stations_with_sufficient_water_level_history_15min;
