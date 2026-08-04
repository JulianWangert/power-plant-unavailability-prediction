# PostgreSQL Object Catalog

- Generated at (UTC): `2026-07-23T17:57:20+00:00`
- Source section in `.env`: `local PostgreSQL powerplant_unavailability`
- Schema filter: `all non-system schemas`
- Objects found: `60`

## Contents
- [analytics.smard_generation_by_resource_hour (MATERIALIZED VIEW)](#analytics-smard_generation_by_resource_hour)
- [analytics.timeseries (MATERIALIZED VIEW)](#analytics-timeseries)
- [analytics.timeseries_features (MATERIALIZED VIEW)](#analytics-timeseries_features)
- [analytics.timeseries_history_warmup (VIEW)](#analytics-timeseries_history_warmup)
- [entsoe.day_ahead_load_processed (MATERIALIZED VIEW)](#entsoe-day_ahead_load_processed)
- [entsoe.day_ahead_prices_15min (MATERIALIZED VIEW)](#entsoe-day_ahead_prices_15min)
- [entsoe.unavailability_timeseries (MATERIALIZED VIEW)](#entsoe-unavailability_timeseries)
- [entsoe.unavailability_timeseries_cleaned (MATERIALIZED VIEW)](#entsoe-unavailability_timeseries_cleaned)
- [entsoe.actual_generation (TABLE)](#entsoe-actual_generation)
- [entsoe.allocated_eic_codes (TABLE)](#entsoe-allocated_eic_codes)
- [entsoe.day_ahead_load_forecast_dedicated_renewables (TABLE)](#entsoe-day_ahead_load_forecast_dedicated_renewables)
- [entsoe.day_ahead_prices (TABLE)](#entsoe-day_ahead_prices)
- [entsoe.unavailability_metadata (TABLE)](#entsoe-unavailability_metadata)
- [entsoe.unavailability_periods (TABLE)](#entsoe-unavailability_periods)
- [entsoe.week_ahead_load_forecast (TABLE)](#entsoe-week_ahead_load_forecast)
- [entsoe.outage_power_plants (VIEW)](#entsoe-outage_power_plants)
- [entsoe.psr_type_outage_power_plants (VIEW)](#entsoe-psr_type_outage_power_plants)
- [entsoe.unavailability (VIEW)](#entsoe-unavailability)
- [entsoe.unavailability_latest (VIEW)](#entsoe-unavailability_latest)
- [entsoe.unplanned_outage_power_plants (VIEW)](#entsoe-unplanned_outage_power_plants)
- [geo.evaluable_power_plant_gauge_station_matches (MATERIALIZED VIEW)](#geo-evaluable_power_plant_gauge_station_matches)
- [geo.power_plant_gauge_station_matches (MATERIALIZED VIEW)](#geo-power_plant_gauge_station_matches)
- [geo.manual_power_plant_location_matches (TABLE)](#geo-manual_power_plant_location_matches)
- [geo.mastr_name_matches (TABLE)](#geo-mastr_name_matches)
- [geo.mastr_units (TABLE)](#geo-mastr_units)
- [geo.opsd_conventional_power_plants_de (TABLE)](#geo-opsd_conventional_power_plants_de)
- [geo.resource_location_reviews (TABLE)](#geo-resource_location_reviews)
- [geo.resource_location_candidates (VIEW)](#geo-resource_location_candidates)
- [geo.resource_location_resolutions (VIEW)](#geo-resource_location_resolutions)
- [geo.resource_locations (VIEW)](#geo-resource_locations)
- [market.rebap_imbalance_prices (TABLE)](#market-rebap_imbalance_prices)
- [ml.known_at_t (VIEW)](#ml-known_at_t)
- [ml.known_at_t_smard (VIEW)](#ml-known_at_t_smard)
- [ml.known_futures (VIEW)](#ml-known_futures)
- [ml.known_futures_smard (VIEW)](#ml-known_futures_smard)
- [open_meteo.forecast_error (MATERIALIZED VIEW)](#open_meteo-forecast_error)
- [open_meteo.forecast_error_features (MATERIALIZED VIEW)](#open_meteo-forecast_error_features)
- [open_meteo.historical_rows_without_forecast (MATERIALIZED VIEW)](#open_meteo-historical_rows_without_forecast)
- [open_meteo.forecast (TABLE)](#open_meteo-forecast)
- [open_meteo.historical_source_sync_state (TABLE)](#open_meteo-historical_source_sync_state)
- [open_meteo.historical_weather (TABLE)](#open_meteo-historical_weather)
- [open_meteo.historical_weather_forecast (TABLE)](#open_meteo-historical_weather_forecast)
- [open_meteo.historical_weather_forecast_synth (TABLE)](#open_meteo-historical_weather_forecast_synth)
- [pegel_online.stations_with_sufficient_water_level_history_15min (MATERIALIZED VIEW)](#pegel_online-stations_with_sufficient_water_level_history_15min)
- [pegel_online.water_level_history_15min (MATERIALIZED VIEW)](#pegel_online-water_level_history_15min)
- [pegel_online.water_level_history_interpolated_15_min (MATERIALIZED VIEW)](#pegel_online-water_level_history_interpolated_15_min)
- [pegel_online.water_level_reference_stats_monthly (MATERIALIZED VIEW)](#pegel_online-water_level_reference_stats_monthly)
- [pegel_online.water_level_reference_stats_overall (MATERIALIZED VIEW)](#pegel_online-water_level_reference_stats_overall)
- [pegel_online.air_temperature_measurements (TABLE)](#pegel_online-air_temperature_measurements)
- [pegel_online.stations (TABLE)](#pegel_online-stations)
- [pegel_online.water_level_history (TABLE)](#pegel_online-water_level_history)
- [pegel_online.water_level_measurements (TABLE)](#pegel_online-water_level_measurements)
- [pegel_online.water_temperature_measurements (TABLE)](#pegel_online-water_temperature_measurements)
- [pegel_online.station_measurements (VIEW)](#pegel_online-station_measurements)
- [ref.german_holidays (TABLE)](#ref-german_holidays)
- [smard.power_plant_blocks (MATERIALIZED VIEW)](#smard-power_plant_blocks)
- [smard.power_plant_generation (TABLE)](#smard-power_plant_generation)
- [smard.power_plant_name_match_reviews (TABLE)](#smard-power_plant_name_match_reviews)
- [smard.power_plant_name_matches (TABLE)](#smard-power_plant_name_matches)
- [smard.accepted_power_plant_name_matches (VIEW)](#smard-accepted_power_plant_name_matches)

<a id="analytics-smard_generation_by_resource_hour"></a>

## analytics.smard_generation_by_resource_hour

- Type: `MATERIALIZED VIEW`
- Columns: `9`
- Rows: `3260568`
- Comment: Resource-hour bridge from the preserved SMARD match relation to complete plant-generation UTC hours; plant totals are shared context and are not allocated to EIC units.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `smard_power_plant` | `text` |  |
| 3 | `timestamp` | `timestamp with time zone` |  |
| 4 | `smard_generation_mw` | `double precision` | Mean of four complete quarter-hour plant totals after summing all non-null SMARD block values per plant and quarter-hour. |
| 5 | `smard_generation_row_count` | `bigint` |  |
| 6 | `smard_block_count` | `bigint` |  |
| 7 | `smard_generation_quarter_count` | `bigint` |  |
| 8 | `smard_match_score` | `double precision` |  |
| 9 | `smard_matched_resource_count` | `bigint` | Number of currently accepted geo resources sharing this plant-level SMARD generation series. |

### Definition

```sql
WITH current_geo_resources AS MATERIALIZED (
         SELECT DISTINCT evaluable_power_plant_gauge_station_matches.resource_eic
           FROM geo.evaluable_power_plant_gauge_station_matches
        ), accepted_matches AS MATERIALIZED (
         SELECT matches.geo_resource_eic AS resource_eic,
            matches.smard_kraftwerk_raw AS smard_power_plant,
            matches.match_score AS smard_match_score,
            count(*) OVER (PARTITION BY matches.smard_kraftwerk_raw) AS smard_matched_resource_count
           FROM smard.accepted_power_plant_name_matches matches
             JOIN current_geo_resources geo ON geo.resource_eic = matches.geo_resource_eic
        ), generation_quarter_hour_by_plant AS MATERIALIZED (
         SELECT generation."Kraftwerk" AS smard_power_plant,
            generation."Timestamp" AS source_timestamp,
            sum(generation."Leistung_MW") AS smard_generation_mw,
            count(*) AS smard_generation_row_count,
            count(DISTINCT generation."Block") AS smard_block_count
           FROM smard.power_plant_generation generation
          WHERE generation."Leistung_MW" IS NOT NULL
          GROUP BY generation."Kraftwerk", generation."Timestamp"
        ), matched_quarter_hours AS MATERIALIZED (
         SELECT matches.resource_eic,
            matches.smard_power_plant,
            matches.smard_match_score,
            matches.smard_matched_resource_count,
            generation.source_timestamp,
            generation.smard_generation_mw,
            generation.smard_generation_row_count,
            generation.smard_block_count
           FROM accepted_matches matches
             JOIN generation_quarter_hour_by_plant generation ON generation.smard_power_plant = matches.smard_power_plant
        )
 SELECT resource_eic,
    smard_power_plant,
    date_trunc('hour'::text, source_timestamp, 'UTC'::text) + '01:00:00'::interval AS "timestamp",
    avg(smard_generation_mw) AS smard_generation_mw,
    sum(smard_generation_row_count)::bigint AS smard_generation_row_count,
    max(smard_block_count) AS smard_block_count,
    count(DISTINCT source_timestamp) AS smard_generation_quarter_count,
    smard_match_score,
    smard_matched_resource_count
   FROM matched_quarter_hours
  GROUP BY resource_eic, smard_power_plant, smard_match_score, smard_matched_resource_count, (date_trunc('hour'::text, source_timestamp, 'UTC'::text))
 HAVING count(DISTINCT source_timestamp) = 4;
```

<a id="analytics-timeseries"></a>

## analytics.timeseries

- Type: `MATERIALIZED VIEW`
- Columns: `143`
- Rows: `6750240`
- Comment: Central resource-hour data mart. Timestamp t is the model origin: realized interval sources (outage state, actual generation, SMARD, reBAP/NRV) summarize the complete UTC hour [t-1h,t), point/valid-time sources are evaluated at t, and explicitly named day-ahead fields describe their known delivery hour [t,t+1h).

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `unplanned_outage` | `boolean` |  |
| 3 | `lat` | `numeric` |  |
| 4 | `lon` | `numeric` |  |
| 5 | `nearest_station_number` | `character varying(50)` |  |
| 6 | `psr_type` | `text` | ENTSO-E production-source type retained as plant-type context for downstream categorical feature construction. |
| 7 | `timestamp` | `timestamp with time zone` | Canonical model-origin timestamp. Realized interval-valued sources are end-stamped at t; day-ahead delivery forecasts and prices retain delivery-start t; source families are never silently sampled from a single quarter-hour. |
| 8 | `commissioned_on` | `date` | Best available resource commissioning date: exact day from an accepted MaStR match, otherwise the earliest canonical OPSD row date after resolving each row to its exact commissioned_original day or, when only a year is available, 1 January of that year. A year-granular OPSD date is a conservative lower inclusion boundary, not an asserted exact day, and is excluded from ML predictors. |
| 9 | `decommissioned_on` | `date` | Best available resource decommissioning date: exact day from an accepted MaStR match, otherwise 31 December of the latest OPSD shutdown year only when every row selected by the canonical identity is marked shutdown and has a valid shutdown year. Model eligibility applies this boundary only when no later cleaned ENTSO-E unplanned-outage timestamp contradicts it; the column is excluded from ML predictors. |
| 10 | `last_entsoe_unplanned_outage_at` | `timestamp with time zone` | Latest effective timestamp marked as an unplanned outage in entsoe.unavailability_timeseries_cleaned. This audit field may include future effective periods, is used to reject contradictory decommissioning boundaries, and is excluded from ML predictors. |
| 11 | `pegel_wert` | `numeric` | Water level retained for model features only when the archive row status is original; future-informed interpolated values are represented as NULL. |
| 12 | `pegel_wert_including_interpolation` | `numeric` | Raw value from the interpolated archive view retained for EDA and audit only; never project this field into model views. |
| 13 | `pegel_wert_status` | `text` | Archive-view provenance of the hourly water-level value (original or interpoliert); retained for audit only. |
| 14 | `smard_generation_mw` | `double precision` | Plant-level generation context joined through analytics.smard_generation_by_resource_hour; the value is not allocated to an individual EIC unit. |
| 15 | `smard_generation_row_count` | `bigint` |  |
| 16 | `smard_block_count` | `bigint` |  |
| 17 | `smard_generation_quarter_count` | `bigint` |  |
| 18 | `smard_generation_available` | `boolean` | True when the complete preceding UTC source hour has a database-accepted SMARD generation value at this row timestamp. |
| 19 | `outage_event_active` | `boolean` | True when the hourly outage selector retained an ENTSO-E event slice in the preceding UTC hour [t-1h,t); the first 2015 panel key may carry a left-censored boundary state for transition initialization. |
| 20 | `outage_business_type` | `text` | Business type of the selected ENTSO-E event slice; NULL outside an outage event. |
| 21 | `outage_nominal_power_mw` | `numeric` | Nominal power reported for the affected unit in the selected ENTSO-E event slice; NULL outside an outage event. |
| 22 | `outage_available_power_mw` | `numeric` | Available power reported in the selected ENTSO-E event slice; NULL outside an outage event. |
| 23 | `outage_capacity_consistent` | `boolean` | True only when selected-event nominal power is positive and reported available power lies between zero and nominal power; NULL outside an outage event. |
| 24 | `outage_unavailable_power_mw` | `numeric` | Selected-event nominal minus available power when outage_capacity_consistent is true; otherwise NULL. |
| 25 | `outage_available_power_percent` | `numeric` | Selected-event available power as a percentage of selected-event nominal power when outage_capacity_consistent is true; otherwise NULL. |
| 26 | `nominal_power_mw` | `numeric` | Static plant-level OPSD capacity from the canonical geo resource identity; an ENTSO-E outage document never supplies or replaces this value. |
| 27 | `nominal_power_mw_source` | `text` | Auditable provenance of nominal_power_mw; NULL when no canonical OPSD identity exists or the matched identity has no usable positive 2016 baseline capacity. |
| 28 | `nominal_power_mw_missing` | `boolean` | True when no leakage-safe static OPSD nominal capacity exists for the resource. |
| 29 | `opsd_match_level` | `text` | Audit-only canonical OPSD identity level copied from geo.evaluable_power_plant_gauge_station_matches; excluded from model views. |
| 30 | `opsd_match_eic` | `text` | Audit-only canonical OPSD identity EIC used consistently for capacity and lifecycle; excluded from model views. |
| 31 | `state` | `text` |  |
| 32 | `distance_to_station_km` | `double precision` |  |
| 33 | `is_holiday` | `boolean` |  |
| 34 | `is_history_warmup_hour` | `boolean` | True only on the dense 2015 resource-hour warm-up grid used for causal outage-history and transition features. |
| 35 | `is_observed_study_hour` | `boolean` | True only on the observed-weather study grid from 2016 onward; final model views reject 2015 warm-up rows explicitly. |
| 36 | `hourly_temperature_2m` | `double precision` |  |
| 37 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 38 | `hourly_rain` | `double precision` |  |
| 39 | `hourly_snowfall` | `double precision` |  |
| 40 | `hourly_snow_depth` | `double precision` |  |
| 41 | `hourly_dew_point_2m` | `double precision` |  |
| 42 | `hourly_relative_humidity_2m` | `double precision` |  |
| 43 | `hourly_weather_code` | `integer` |  |
| 44 | `hourly_cloud_cover` | `double precision` |  |
| 45 | `hourly_wind_speed_10m` | `double precision` |  |
| 46 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 47 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 48 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 49 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 50 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 51 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 52 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 53 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 54 | `forecast_hourly_temperature_2m` | `double precision` |  |
| 55 | `forecast_hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 56 | `forecast_hourly_rain` | `double precision` |  |
| 57 | `forecast_hourly_snowfall` | `double precision` |  |
| 58 | `forecast_hourly_snow_depth` | `double precision` |  |
| 59 | `forecast_hourly_dew_point_2m` | `double precision` |  |
| 60 | `forecast_hourly_relative_humidity_2m` | `double precision` |  |
| 61 | `forecast_hourly_weather_code` | `integer` |  |
| 62 | `forecast_hourly_cloud_cover` | `double precision` |  |
| 63 | `forecast_hourly_wind_speed_10m` | `double precision` |  |
| 64 | `forecast_hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 65 | `forecast_hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 66 | `forecast_hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 67 | `forecast_hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 68 | `forecast_hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 69 | `forecast_hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 70 | `forecast_hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 71 | `forecast_hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 72 | `forecast_daily_weather_code` | `integer` |  |
| 73 | `forecast_daily_temperature_2m_mean` | `double precision` |  |
| 74 | `forecast_daily_temperature_2m_max` | `double precision` |  |
| 75 | `forecast_daily_temperature_2m_min` | `double precision` |  |
| 76 | `forecast_daily_sunshine_duration` | `double precision` |  |
| 77 | `forecast_daily_sunrise` | `bigint` |  |
| 78 | `forecast_daily_sunset` | `bigint` |  |
| 79 | `forecast_daily_precipitation_sum` | `double precision` |  |
| 80 | `forecast_daily_rain_sum` | `double precision` |  |
| 81 | `forecast_daily_snowfall_sum` | `double precision` |  |
| 82 | `forecast_daily_shortwave_radiation_sum` | `double precision` |  |
| 83 | `forecast_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 84 | `forecast_daily_wind_speed_10m_max` | `double precision` |  |
| 85 | `real_hourly_temperature_2m` | `double precision` |  |
| 86 | `real_hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 87 | `real_hourly_rain` | `double precision` |  |
| 88 | `real_hourly_snowfall` | `double precision` |  |
| 89 | `real_hourly_snow_depth` | `double precision` |  |
| 90 | `real_hourly_dew_point_2m` | `double precision` |  |
| 91 | `real_hourly_relative_humidity_2m` | `double precision` |  |
| 92 | `real_hourly_weather_code` | `integer` |  |
| 93 | `real_hourly_cloud_cover` | `double precision` |  |
| 94 | `real_hourly_wind_speed_10m` | `double precision` |  |
| 95 | `real_hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 96 | `real_hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 97 | `real_hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 98 | `real_hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 99 | `real_hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 100 | `real_hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 101 | `real_hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 102 | `real_hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 103 | `real_daily_weather_code` | `integer` |  |
| 104 | `real_daily_temperature_2m_mean` | `double precision` |  |
| 105 | `real_daily_temperature_2m_max` | `double precision` |  |
| 106 | `real_daily_temperature_2m_min` | `double precision` |  |
| 107 | `real_daily_sunshine_duration` | `double precision` |  |
| 108 | `real_daily_sunrise` | `bigint` |  |
| 109 | `real_daily_sunset` | `bigint` |  |
| 110 | `real_daily_precipitation_sum` | `double precision` |  |
| 111 | `real_daily_rain_sum` | `double precision` |  |
| 112 | `real_daily_snowfall_sum` | `double precision` |  |
| 113 | `real_daily_shortwave_radiation_sum` | `double precision` |  |
| 114 | `real_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 115 | `real_daily_wind_speed_10m_max` | `double precision` |  |
| 116 | `actual_generation_biomass` | `double precision` |  |
| 117 | `actual_generation_brown_coal` | `double precision` |  |
| 118 | `actual_generation_coal_gas` | `double precision` |  |
| 119 | `actual_generation_gas` | `double precision` |  |
| 120 | `actual_generation_hard_coal` | `double precision` |  |
| 121 | `actual_generation_oil` | `double precision` |  |
| 122 | `actual_generation_geothermal` | `double precision` |  |
| 123 | `actual_generation_hydro_pumped_storage` | `double precision` |  |
| 124 | `actual_generation_hydro_run_of_river` | `double precision` |  |
| 125 | `actual_generation_hydro_reservoir` | `double precision` |  |
| 126 | `actual_generation_nuclear` | `double precision` |  |
| 127 | `actual_generation_solar` | `double precision` |  |
| 128 | `actual_generation_waste` | `double precision` |  |
| 129 | `actual_generation_wind_offshore` | `double precision` |  |
| 130 | `actual_generation_wind_onshore` | `double precision` |  |
| 131 | `actual_generation_other` | `double precision` |  |
| 132 | `actual_generation_other_renewable` | `double precision` |  |
| 133 | `day_ahead_load_total_forecast_mw` | `double precision` |  |
| 134 | `day_ahead_solar_generation_forecast_mw` | `double precision` |  |
| 135 | `day_ahead_wind_offshore_generation_forecast_mw` | `double precision` |  |
| 136 | `day_ahead_wind_onshore_generation_forecast_mw` | `double precision` |  |
| 137 | `day_ahead_residual_load_forecast_mw` | `double precision` |  |
| 138 | `week_ahead_load_forecast_min_mw` | `double precision` |  |
| 139 | `week_ahead_load_forecast_max_mw` | `double precision` |  |
| 140 | `week_ahead_load_forecast_midpoint_mw` | `double precision` |  |
| 141 | `day_ahead_price_eur_mwh` | `double precision` |  |
| 142 | `rebap_preis` | `double precision` |  |
| 143 | `nrv_saldo_mw` | `double precision` |  |

### Definition

```sql
WITH timeseries_with_meta_data_hourly_source AS MATERIALIZED (
         WITH synthetic_weather_sanitized AS MATERIALIZED (
                 SELECT w_1.resource_eic::text AS resource_eic,
                    w_1.date,
                    w_1."timestamp",
                    w_1.hourly_temperature_2m,
                        CASE
                            WHEN w_1.hourly_et0_fao_evapotranspiration IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_et0_fao_evapotranspiration, 0::double precision)
                        END AS hourly_et0_fao_evapotranspiration,
                        CASE
                            WHEN w_1.hourly_rain IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_rain, 0::double precision)
                        END AS hourly_rain,
                        CASE
                            WHEN w_1.hourly_snowfall IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_snowfall, 0::double precision)
                        END AS hourly_snowfall,
                        CASE
                            WHEN w_1.hourly_snow_depth IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_snow_depth, 0::double precision)
                        END AS hourly_snow_depth,
                    w_1.hourly_dew_point_2m,
                        CASE
                            WHEN w_1.hourly_relative_humidity_2m IS NULL THEN NULL::double precision
                            ELSE LEAST(GREATEST(w_1.hourly_relative_humidity_2m, 0::double precision), 100::double precision)
                        END AS hourly_relative_humidity_2m,
                    w_1.hourly_weather_code,
                        CASE
                            WHEN w_1.hourly_cloud_cover IS NULL THEN NULL::double precision
                            ELSE LEAST(GREATEST(w_1.hourly_cloud_cover, 0::double precision), 100::double precision)
                        END AS hourly_cloud_cover,
                        CASE
                            WHEN w_1.hourly_wind_speed_10m IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_wind_speed_10m, 0::double precision)
                        END AS hourly_wind_speed_10m,
                    w_1.hourly_soil_temperature_0_to_7cm,
                        CASE
                            WHEN w_1.hourly_soil_moisture_0_to_7cm IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_soil_moisture_0_to_7cm, 0::double precision)
                        END AS hourly_soil_moisture_0_to_7cm,
                        CASE
                            WHEN w_1.hourly_soil_moisture_7_to_28cm IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_soil_moisture_7_to_28cm, 0::double precision)
                        END AS hourly_soil_moisture_7_to_28cm,
                    w_1.hourly_soil_temperature_7_to_28cm,
                        CASE
                            WHEN w_1.hourly_soil_moisture_28_to_100cm IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_soil_moisture_28_to_100cm, 0::double precision)
                        END AS hourly_soil_moisture_28_to_100cm,
                        CASE
                            WHEN w_1.hourly_soil_moisture_100_to_255cm IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_soil_moisture_100_to_255cm, 0::double precision)
                        END AS hourly_soil_moisture_100_to_255cm,
                    w_1.hourly_soil_temperature_28_to_100cm,
                    w_1.hourly_soil_temperature_100_to_255cm,
                    w_1.daily_weather_code,
                    w_1.daily_temperature_2m_mean,
                    w_1.daily_temperature_2m_max,
                    w_1.daily_temperature_2m_min,
                    GREATEST(COALESCE(w_1.daily_sunshine_duration, 0::double precision), 0::double precision) AS daily_sunshine_duration,
                    w_1.daily_sunrise,
                    w_1.daily_sunset,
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
                 SELECT DISTINCT ON (weather_forecast_union.resource_eic, weather_forecast_union.local_date) weather_forecast_union.resource_eic,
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
                  ORDER BY weather_forecast_union.resource_eic, weather_forecast_union.local_date, weather_forecast_union.source_priority, weather_forecast_union."timestamp"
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
                     JOIN weather_forecast_daily ON weather_forecast_daily.resource_eic = weather_forecast_union.resource_eic AND weather_forecast_daily.local_date = weather_forecast_union.local_date
                  ORDER BY weather_forecast_union.resource_eic, weather_forecast_union."timestamp", weather_forecast_union.source_priority
                ), real_weather_hourly AS MATERIALIZED (
                 SELECT DISTINCT ON ((w_1.resource_eic::text), w_1."timestamp") w_1.resource_eic::text AS resource_eic,
                    w_1."timestamp",
                    w_1.hourly_temperature_2m,
                        CASE
                            WHEN w_1.hourly_et0_fao_evapotranspiration IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_et0_fao_evapotranspiration, 0::double precision)
                        END AS hourly_et0_fao_evapotranspiration,
                        CASE
                            WHEN w_1.hourly_rain IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_rain, 0::double precision)
                        END AS hourly_rain,
                        CASE
                            WHEN w_1.hourly_snowfall IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_snowfall, 0::double precision)
                        END AS hourly_snowfall,
                        CASE
                            WHEN w_1.hourly_snow_depth IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_snow_depth, 0::double precision)
                        END AS hourly_snow_depth,
                    w_1.hourly_dew_point_2m,
                        CASE
                            WHEN w_1.hourly_relative_humidity_2m IS NULL THEN NULL::double precision
                            ELSE LEAST(GREATEST(w_1.hourly_relative_humidity_2m, 0::double precision), 100::double precision)
                        END AS hourly_relative_humidity_2m,
                    w_1.hourly_weather_code,
                        CASE
                            WHEN w_1.hourly_cloud_cover IS NULL THEN NULL::double precision
                            ELSE LEAST(GREATEST(w_1.hourly_cloud_cover, 0::double precision), 100::double precision)
                        END AS hourly_cloud_cover,
                        CASE
                            WHEN w_1.hourly_wind_speed_10m IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_wind_speed_10m, 0::double precision)
                        END AS hourly_wind_speed_10m,
                    w_1.hourly_soil_temperature_0_to_7cm,
                        CASE
                            WHEN w_1.hourly_soil_moisture_0_to_7cm IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_soil_moisture_0_to_7cm, 0::double precision)
                        END AS hourly_soil_moisture_0_to_7cm,
                        CASE
                            WHEN w_1.hourly_soil_moisture_7_to_28cm IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_soil_moisture_7_to_28cm, 0::double precision)
                        END AS hourly_soil_moisture_7_to_28cm,
                    w_1.hourly_soil_temperature_7_to_28cm,
                        CASE
                            WHEN w_1.hourly_soil_moisture_28_to_100cm IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_soil_moisture_28_to_100cm, 0::double precision)
                        END AS hourly_soil_moisture_28_to_100cm,
                        CASE
                            WHEN w_1.hourly_soil_moisture_100_to_255cm IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.hourly_soil_moisture_100_to_255cm, 0::double precision)
                        END AS hourly_soil_moisture_100_to_255cm,
                    w_1.hourly_soil_temperature_28_to_100cm,
                    w_1.hourly_soil_temperature_100_to_255cm,
                    w_1.daily_weather_code,
                    w_1.daily_temperature_2m_mean,
                    w_1.daily_temperature_2m_max,
                    w_1.daily_temperature_2m_min,
                        CASE
                            WHEN w_1.daily_sunshine_duration IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.daily_sunshine_duration, 0::double precision)
                        END AS daily_sunshine_duration,
                    w_1.daily_sunrise,
                    w_1.daily_sunset,
                        CASE
                            WHEN w_1.daily_precipitation_sum IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.daily_precipitation_sum, 0::double precision)
                        END AS daily_precipitation_sum,
                        CASE
                            WHEN w_1.daily_rain_sum IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.daily_rain_sum, 0::double precision)
                        END AS daily_rain_sum,
                        CASE
                            WHEN w_1.daily_snowfall_sum IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.daily_snowfall_sum, 0::double precision)
                        END AS daily_snowfall_sum,
                        CASE
                            WHEN w_1.daily_shortwave_radiation_sum IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.daily_shortwave_radiation_sum, 0::double precision)
                        END AS daily_shortwave_radiation_sum,
                        CASE
                            WHEN w_1.daily_et0_fao_evapotranspiration IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.daily_et0_fao_evapotranspiration, 0::double precision)
                        END AS daily_et0_fao_evapotranspiration,
                        CASE
                            WHEN w_1.daily_wind_speed_10m_max IS NULL THEN NULL::double precision
                            ELSE GREATEST(w_1.daily_wind_speed_10m_max, 0::double precision)
                        END AS daily_wind_speed_10m_max
                   FROM open_meteo.historical_weather w_1
                  WHERE w_1."timestamp" = date_trunc('hour'::text, w_1."timestamp", 'UTC'::text)
                  ORDER BY (w_1.resource_eic::text), w_1."timestamp"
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
                  WHERE observed."timestamp" >= '2016-01-01 00:00:00+01'::timestamp with time zone AND observed."timestamp" < '2026-01-01 00:00:00+01'::timestamp with time zone
                ), pegel_station_scope AS MATERIALIZED (
                 SELECT DISTINCT geo_1.nearest_station_number::text AS pegel_nr
                   FROM geo.evaluable_power_plant_gauge_station_matches geo_1
                  WHERE geo_1.nearest_station_number IS NOT NULL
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
                     JOIN pegel_station_scope scope ON scope.pegel_nr = p.pegel_nr::text
                  WHERE p."timestamp" = date_trunc('hour'::text, p."timestamp", 'UTC'::text)
                  ORDER BY (p.pegel_nr::text), p."timestamp"
                ), outage_hour_source AS MATERIALIZED (
                 SELECT u.resource_eic,
                    date_trunc('hour'::text, u."timestamp", 'UTC'::text) + '01:00:00'::interval AS "timestamp",
                    u."timestamp" AS source_timestamp,
                    u.created_at,
                    u.business_type,
                    u.nominal_power_mw,
                    u.available_mw
                   FROM entsoe.unavailability_timeseries_cleaned u
                UNION ALL
                 SELECT u.resource_eic,
                    '2015-01-01 00:00:00+01'::timestamp with time zone AS "timestamp",
                    u.period_start AS source_timestamp,
                    u.created_at,
                    u.business_type,
                    u.nominal_power_mw,
                    u.available_mw
                   FROM entsoe.unavailability_latest u
                  WHERE u.period_start <= '2015-01-01 00:00:00+01'::timestamp with time zone AND u.period_end > '2015-01-01 00:00:00+01'::timestamp with time zone
                ), outage_hour_candidates AS MATERIALIZED (
                 SELECT outage_hour_source.resource_eic,
                    outage_hour_source."timestamp",
                    outage_hour_source.source_timestamp,
                    outage_hour_source.created_at,
                    outage_hour_source.business_type,
                    outage_hour_source.nominal_power_mw,
                    outage_hour_source.available_mw,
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
                    COALESCE(outage_hour_candidates.nominal_power_mw > 0::numeric AND outage_hour_candidates.available_mw >= 0::numeric AND outage_hour_candidates.available_mw <= outage_hour_candidates.nominal_power_mw, false) AS capacity_consistent
                   FROM outage_hour_candidates
                  WHERE outage_hour_candidates.rn = 1
                ), outage_resource_lifecycle AS MATERIALIZED (
                 SELECT outage_hour_candidates.resource_eic,
                    max(outage_hour_candidates.source_timestamp) FILTER (WHERE outage_hour_candidates.business_type = 'Unplanned outage'::text) AS last_entsoe_unplanned_outage_at
                   FROM outage_hour_candidates
                  GROUP BY outage_hour_candidates.resource_eic
                ), opsd_resource_lifecycle AS MATERIALIZED (
                 SELECT identity.resource_eic,
                    min(
                        CASE
                            WHEN NULLIF(btrim(opsd.commissioned_original), ''::text) ~ '^\d{1,2}\.\d{1,2}\.\d{4}$'::text THEN to_date(btrim(opsd.commissioned_original), 'DD.MM.YYYY'::text)
                            WHEN opsd.commissioned >= 1 AND opsd.commissioned <= 9999 THEN make_date(opsd.commissioned::integer, 1, 1)
                            ELSE NULL::date
                        END) AS commissioned_on,
                        CASE
                            WHEN bool_and(COALESCE(opsd.shutdown >= 1 AND opsd.shutdown <= 9999, false) AND COALESCE(opsd.status = 'shutdown'::text, false)) THEN max(opsd.shutdown)
                            ELSE NULL::bigint
                        END AS decommissioned_year
                   FROM geo.evaluable_power_plant_gauge_station_matches identity
                     JOIN geo.opsd_conventional_power_plants_de opsd ON identity.opsd_match_level = 'plant'::text AND opsd.eic_code_plant = identity.opsd_match_eic OR identity.opsd_match_level = 'block'::text AND opsd.eic_code_block = identity.opsd_match_eic
                  GROUP BY identity.resource_eic
                ), mastr_resource_lifecycle_raw AS MATERIALIZED (
                 SELECT matches.entsoe_mrid AS resource_eic,
                    NULLIF(btrim(units."Inbetriebnahmedatum der Einheit"), ''::text) AS commissioned_text,
                    NULLIF(btrim(units."Datum der endgültigen Stilllegung"), ''::text) AS decommissioned_text
                   FROM geo.mastr_name_matches matches
                     JOIN geo.mastr_units units ON units."MaStR-Nr. der Einheit" = matches.mastr_einheit_id
                  WHERE matches.accepted_by_policy = 1::numeric
                ), mastr_resource_lifecycle AS MATERIALIZED (
                 SELECT mastr_resource_lifecycle_raw.resource_eic,
                        CASE
                            WHEN mastr_resource_lifecycle_raw.commissioned_text ~ '^\d{1,2}\.\d{1,2}\.\d{4}$'::text THEN to_date(mastr_resource_lifecycle_raw.commissioned_text, 'DD.MM.YYYY'::text)
                            ELSE NULL::date
                        END AS commissioned_on,
                        CASE
                            WHEN mastr_resource_lifecycle_raw.decommissioned_text ~ '^\d{1,2}\.\d{1,2}\.\d{4}$'::text THEN to_date(mastr_resource_lifecycle_raw.decommissioned_text, 'DD.MM.YYYY'::text)
                            ELSE NULL::date
                        END AS decommissioned_on
                   FROM mastr_resource_lifecycle_raw
                ), actual_generation_quarterly AS MATERIALIZED (
                 SELECT ag_raw."timestamp",
                    ag_raw."Biomass_Actual Aggregated" AS biomass,
                        CASE
                            WHEN ag_raw."Fossil Brown coal/Lignite_Actual Aggregated" IS NOT NULL THEN ag_raw."Fossil Brown coal/Lignite_Actual Aggregated" - COALESCE(ag_raw."Fossil Brown coal/Lignite_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS brown_coal,
                        CASE
                            WHEN ag_raw."Fossil Coal-derived gas_Actual Aggregated" IS NOT NULL THEN ag_raw."Fossil Coal-derived gas_Actual Aggregated" - COALESCE(ag_raw."Fossil Coal-derived gas_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS coal_gas,
                        CASE
                            WHEN ag_raw."Fossil Gas_Actual Aggregated" IS NOT NULL THEN ag_raw."Fossil Gas_Actual Aggregated" - COALESCE(ag_raw."Fossil Gas_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS gas,
                        CASE
                            WHEN ag_raw."Fossil Hard coal_Actual Aggregated" IS NOT NULL THEN ag_raw."Fossil Hard coal_Actual Aggregated" - COALESCE(ag_raw."Fossil Hard coal_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS hard_coal,
                        CASE
                            WHEN ag_raw."Fossil Oil_Actual Aggregated" IS NOT NULL THEN ag_raw."Fossil Oil_Actual Aggregated" - COALESCE(ag_raw."Fossil Oil_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS oil,
                    ag_raw."Geothermal_Actual Aggregated" AS geothermal,
                        CASE
                            WHEN ag_raw."Hydro Pumped Storage_Actual Aggregated" IS NOT NULL THEN ag_raw."Hydro Pumped Storage_Actual Aggregated" - COALESCE(ag_raw."Hydro Pumped Storage_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS hydro_pumped_storage,
                        CASE
                            WHEN ag_raw."Hydro Run-of-river and poundage_Actual Aggregated" IS NOT NULL THEN ag_raw."Hydro Run-of-river and poundage_Actual Aggregated" - COALESCE(ag_raw."Hydro Run-of-river and poundage_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS hydro_run_of_river,
                        CASE
                            WHEN ag_raw."Hydro Water Reservoir_Actual Aggregated" IS NOT NULL THEN ag_raw."Hydro Water Reservoir_Actual Aggregated" - COALESCE(ag_raw."Hydro Water Reservoir_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS hydro_reservoir,
                        CASE
                            WHEN ag_raw."Nuclear_Actual Aggregated" IS NOT NULL THEN ag_raw."Nuclear_Actual Aggregated" - COALESCE(ag_raw."Nuclear_Actual Consumption", 0::double precision)
                            WHEN ag_raw."timestamp" >= '2023-04-16 00:00:00+02'::timestamp with time zone THEN 0::double precision
                            ELSE NULL::double precision
                        END AS nuclear,
                        CASE
                            WHEN ag_raw."Solar_Actual Aggregated" IS NOT NULL THEN ag_raw."Solar_Actual Aggregated" - COALESCE(ag_raw."Solar_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS solar,
                        CASE
                            WHEN ag_raw."Waste_Actual Aggregated" IS NOT NULL THEN ag_raw."Waste_Actual Aggregated" - COALESCE(ag_raw."Waste_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS waste,
                    ag_raw."Wind Offshore_Actual Aggregated" AS wind_offshore,
                        CASE
                            WHEN ag_raw."Wind Onshore_Actual Aggregated" IS NOT NULL THEN ag_raw."Wind Onshore_Actual Aggregated" - COALESCE(ag_raw."Wind Onshore_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS wind_onshore,
                    ag_raw."Other_Actual Aggregated" AS other,
                        CASE
                            WHEN ag_raw."Other renewable_Actual Aggregated" IS NOT NULL THEN ag_raw."Other renewable_Actual Aggregated" - COALESCE(ag_raw."Other renewable_Actual Consumption", 0::double precision)
                            ELSE NULL::double precision
                        END AS other_renewable
                   FROM entsoe.actual_generation ag_raw
                ), actual_generation_hourly AS MATERIALIZED (
                 SELECT date_trunc('hour'::text, ag_1."timestamp", 'UTC'::text) + '01:00:00'::interval AS "timestamp",
                        CASE
                            WHEN count(ag_1.biomass) = 4 THEN avg(ag_1.biomass)
                            ELSE NULL::double precision
                        END AS actual_generation_biomass,
                        CASE
                            WHEN count(ag_1.brown_coal) = 4 THEN avg(ag_1.brown_coal)
                            ELSE NULL::double precision
                        END AS actual_generation_brown_coal,
                        CASE
                            WHEN count(ag_1.coal_gas) = 4 THEN avg(ag_1.coal_gas)
                            ELSE NULL::double precision
                        END AS actual_generation_coal_gas,
                        CASE
                            WHEN count(ag_1.gas) = 4 THEN avg(ag_1.gas)
                            ELSE NULL::double precision
                        END AS actual_generation_gas,
                        CASE
                            WHEN count(ag_1.hard_coal) = 4 THEN avg(ag_1.hard_coal)
                            ELSE NULL::double precision
                        END AS actual_generation_hard_coal,
                        CASE
                            WHEN count(ag_1.oil) = 4 THEN avg(ag_1.oil)
                            ELSE NULL::double precision
                        END AS actual_generation_oil,
                        CASE
                            WHEN count(ag_1.geothermal) = 4 THEN avg(ag_1.geothermal)
                            ELSE NULL::double precision
                        END AS actual_generation_geothermal,
                        CASE
                            WHEN count(ag_1.hydro_pumped_storage) = 4 THEN avg(ag_1.hydro_pumped_storage)
                            ELSE NULL::double precision
                        END AS actual_generation_hydro_pumped_storage,
                        CASE
                            WHEN count(ag_1.hydro_run_of_river) = 4 THEN avg(ag_1.hydro_run_of_river)
                            ELSE NULL::double precision
                        END AS actual_generation_hydro_run_of_river,
                        CASE
                            WHEN count(ag_1.hydro_reservoir) = 4 THEN avg(ag_1.hydro_reservoir)
                            ELSE NULL::double precision
                        END AS actual_generation_hydro_reservoir,
                        CASE
                            WHEN count(ag_1.nuclear) = 4 THEN avg(ag_1.nuclear)
                            ELSE NULL::double precision
                        END AS actual_generation_nuclear,
                        CASE
                            WHEN count(ag_1.solar) = 4 THEN avg(ag_1.solar)
                            ELSE NULL::double precision
                        END AS actual_generation_solar,
                        CASE
                            WHEN count(ag_1.waste) = 4 THEN avg(ag_1.waste)
                            ELSE NULL::double precision
                        END AS actual_generation_waste,
                        CASE
                            WHEN count(ag_1.wind_offshore) = 4 THEN avg(ag_1.wind_offshore)
                            ELSE NULL::double precision
                        END AS actual_generation_wind_offshore,
                        CASE
                            WHEN count(ag_1.wind_onshore) = 4 THEN avg(ag_1.wind_onshore)
                            ELSE NULL::double precision
                        END AS actual_generation_wind_onshore,
                        CASE
                            WHEN count(ag_1.other) = 4 THEN avg(ag_1.other)
                            ELSE NULL::double precision
                        END AS actual_generation_other,
                        CASE
                            WHEN count(ag_1.other_renewable) = 4 THEN avg(ag_1.other_renewable)
                            ELSE NULL::double precision
                        END AS actual_generation_other_renewable
                   FROM actual_generation_quarterly ag_1
                  GROUP BY (date_trunc('hour'::text, ag_1."timestamp", 'UTC'::text))
                 HAVING count(*) = 4 AND count(DISTINCT ag_1."timestamp") = 4
                ), day_ahead_load_processed_hourly AS MATERIALIZED (
                 SELECT date_trunc('hour'::text, dal_1."timestamp", 'UTC'::text) AS "timestamp",
                        CASE
                            WHEN count(dal_1.total_forecast_mw) = 4 THEN avg(dal_1.total_forecast_mw)
                            ELSE NULL::double precision
                        END AS day_ahead_load_total_forecast_mw,
                        CASE
                            WHEN count(dal_1.solar_mw) = 4 THEN avg(dal_1.solar_mw)
                            ELSE NULL::double precision
                        END AS day_ahead_solar_generation_forecast_mw,
                        CASE
                            WHEN count(dal_1.wind_offshore_mw) = 4 THEN avg(dal_1.wind_offshore_mw)
                            ELSE NULL::double precision
                        END AS day_ahead_wind_offshore_generation_forecast_mw,
                        CASE
                            WHEN count(dal_1.wind_onshore_mw) = 4 THEN avg(dal_1.wind_onshore_mw)
                            ELSE NULL::double precision
                        END AS day_ahead_wind_onshore_generation_forecast_mw,
                        CASE
                            WHEN count(dal_1.residual_load_mw) = 4 THEN avg(dal_1.residual_load_mw)
                            ELSE NULL::double precision
                        END AS day_ahead_residual_load_forecast_mw
                   FROM entsoe.day_ahead_load_processed dal_1
                  GROUP BY (date_trunc('hour'::text, dal_1."timestamp", 'UTC'::text))
                 HAVING count(*) = 4 AND count(DISTINCT dal_1."timestamp") = 4
                ), week_ahead_load_forecast_daily AS MATERIALIZED (
                 SELECT (wal_1."timestamp" AT TIME ZONE 'Europe/Berlin'::text)::date AS forecast_date,
                    wal_1.min_forecasted_load_mw AS week_ahead_load_forecast_min_mw,
                    wal_1.max_forecasted_load_mw AS week_ahead_load_forecast_max_mw,
                    (wal_1.min_forecasted_load_mw + wal_1.max_forecasted_load_mw) / 2.0::double precision AS week_ahead_load_forecast_midpoint_mw
                   FROM entsoe.week_ahead_load_forecast wal_1
                ), day_ahead_prices_hourly AS MATERIALIZED (
                 SELECT date_trunc('hour'::text, dap_1."timestamp", 'UTC'::text) AS "timestamp",
                    avg(dap_1.price_eur_mwh) AS day_ahead_price_eur_mwh
                   FROM entsoe.day_ahead_prices dap_1
                  GROUP BY (date_trunc('hour'::text, dap_1."timestamp", 'UTC'::text))
                ), rebap_prices_hourly AS MATERIALIZED (
                 SELECT date_trunc('hour'::text, rebap_1."timestamp", 'UTC'::text) + '01:00:00'::interval AS "timestamp",
                        CASE
                            WHEN count(rebap_1.rebap_preis) = 4 THEN avg(rebap_1.rebap_preis)
                            ELSE NULL::double precision
                        END AS rebap_preis,
                        CASE
                            WHEN count(rebap_1.nrv_saldo_mw) = 4 THEN avg(rebap_1.nrv_saldo_mw)
                            ELSE NULL::double precision
                        END AS nrv_saldo_mw
                   FROM market.rebap_imbalance_prices rebap_1
                  GROUP BY (date_trunc('hour'::text, rebap_1."timestamp", 'UTC'::text))
                 HAVING count(*) = 4 AND count(DISTINCT rebap_1."timestamp") = 4
                )
         SELECT geo.resource_eic,
            COALESCE(oh.unplanned_outage, false) AS unplanned_outage,
            geo.lat,
            geo.lon,
            geo.nearest_station_number,
            geo.psr_type,
            panel."timestamp",
            COALESCE(mastr_lifecycle.commissioned_on, opsd_lifecycle.commissioned_on) AS commissioned_on,
            COALESCE(mastr_lifecycle.decommissioned_on, make_date(opsd_lifecycle.decommissioned_year::integer, 12, 31)) AS decommissioned_on,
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
                    WHEN oh.capacity_consistent THEN oh.nominal_power_mw - oh.available_mw
                    ELSE NULL::numeric
                END AS outage_unavailable_power_mw,
                CASE
                    WHEN oh.capacity_consistent THEN oh.available_mw / oh.nominal_power_mw * 100::numeric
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
             LEFT JOIN opsd_resource_lifecycle opsd_lifecycle ON opsd_lifecycle.resource_eic = geo.resource_eic
             LEFT JOIN mastr_resource_lifecycle mastr_lifecycle ON mastr_lifecycle.resource_eic = geo.resource_eic
             LEFT JOIN outage_resource_lifecycle outage_lifecycle ON outage_lifecycle.resource_eic = geo.resource_eic
             JOIN panel_hours panel ON panel.resource_eic = geo.resource_eic
             LEFT JOIN real_weather_hourly rw ON rw.resource_eic = panel.resource_eic AND rw."timestamp" = panel."timestamp"
             LEFT JOIN weather_forecast_hourly w ON w.resource_eic = panel.resource_eic AND w."timestamp" = panel."timestamp"
             LEFT JOIN pegel_hourly ph ON ph.nearest_station_number = geo.nearest_station_number::text AND ph."timestamp" = panel."timestamp"
             LEFT JOIN outage_hourly oh ON oh.resource_eic = panel.resource_eic AND oh."timestamp" = panel."timestamp"
             LEFT JOIN ref.german_holidays h ON (panel."timestamp" AT TIME ZONE 'Europe/Berlin'::text)::date = h.holiday_date AND geo.state = h.bundesland
             LEFT JOIN actual_generation_hourly ag ON ag."timestamp" = panel."timestamp"
             LEFT JOIN day_ahead_load_processed_hourly dal ON dal."timestamp" = panel."timestamp"
             LEFT JOIN week_ahead_load_forecast_daily wal ON wal.forecast_date = (panel."timestamp" AT TIME ZONE 'Europe/Berlin'::text)::date
             LEFT JOIN day_ahead_prices_hourly dap ON dap."timestamp" = panel."timestamp"
             LEFT JOIN rebap_prices_hourly rebap ON rebap."timestamp" = panel."timestamp"
             LEFT JOIN analytics.smard_generation_by_resource_hour smard ON smard.resource_eic = geo.resource_eic AND smard."timestamp" = panel."timestamp"
        )
 SELECT resource_eic,
    unplanned_outage,
    lat,
    lon,
    nearest_station_number,
    psr_type,
    "timestamp",
    commissioned_on,
    decommissioned_on,
    last_entsoe_unplanned_outage_at,
    pegel_wert,
    pegel_wert_including_interpolation,
    pegel_wert_status,
    smard_generation_mw,
    smard_generation_row_count,
    smard_block_count,
    smard_generation_quarter_count,
    smard_generation_available,
    outage_event_active,
    outage_business_type,
    outage_nominal_power_mw,
    outage_available_power_mw,
    outage_capacity_consistent,
    outage_unavailable_power_mw,
    outage_available_power_percent,
    nominal_power_mw,
    nominal_power_mw_source,
    nominal_power_mw_missing,
    opsd_match_level,
    opsd_match_eic,
    state,
    distance_to_station_km,
    is_holiday,
    is_history_warmup_hour,
    is_observed_study_hour,
    hourly_temperature_2m,
    hourly_et0_fao_evapotranspiration,
    hourly_rain,
    hourly_snowfall,
    hourly_snow_depth,
    hourly_dew_point_2m,
    hourly_relative_humidity_2m,
    hourly_weather_code,
    hourly_cloud_cover,
    hourly_wind_speed_10m,
    hourly_soil_temperature_0_to_7cm,
    hourly_soil_moisture_0_to_7cm,
    hourly_soil_moisture_7_to_28cm,
    hourly_soil_temperature_7_to_28cm,
    hourly_soil_moisture_28_to_100cm,
    hourly_soil_moisture_100_to_255cm,
    hourly_soil_temperature_28_to_100cm,
    hourly_soil_temperature_100_to_255cm,
    forecast_hourly_temperature_2m,
    forecast_hourly_et0_fao_evapotranspiration,
    forecast_hourly_rain,
    forecast_hourly_snowfall,
    forecast_hourly_snow_depth,
    forecast_hourly_dew_point_2m,
    forecast_hourly_relative_humidity_2m,
    forecast_hourly_weather_code,
    forecast_hourly_cloud_cover,
    forecast_hourly_wind_speed_10m,
    forecast_hourly_soil_temperature_0_to_7cm,
    forecast_hourly_soil_moisture_0_to_7cm,
    forecast_hourly_soil_moisture_7_to_28cm,
    forecast_hourly_soil_temperature_7_to_28cm,
    forecast_hourly_soil_moisture_28_to_100cm,
    forecast_hourly_soil_moisture_100_to_255cm,
    forecast_hourly_soil_temperature_28_to_100cm,
    forecast_hourly_soil_temperature_100_to_255cm,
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
    forecast_daily_wind_speed_10m_max,
    real_hourly_temperature_2m,
    real_hourly_et0_fao_evapotranspiration,
    real_hourly_rain,
    real_hourly_snowfall,
    real_hourly_snow_depth,
    real_hourly_dew_point_2m,
    real_hourly_relative_humidity_2m,
    real_hourly_weather_code,
    real_hourly_cloud_cover,
    real_hourly_wind_speed_10m,
    real_hourly_soil_temperature_0_to_7cm,
    real_hourly_soil_moisture_0_to_7cm,
    real_hourly_soil_moisture_7_to_28cm,
    real_hourly_soil_temperature_7_to_28cm,
    real_hourly_soil_moisture_28_to_100cm,
    real_hourly_soil_moisture_100_to_255cm,
    real_hourly_soil_temperature_28_to_100cm,
    real_hourly_soil_temperature_100_to_255cm,
    real_daily_weather_code,
    real_daily_temperature_2m_mean,
    real_daily_temperature_2m_max,
    real_daily_temperature_2m_min,
    real_daily_sunshine_duration,
    real_daily_sunrise,
    real_daily_sunset,
    real_daily_precipitation_sum,
    real_daily_rain_sum,
    real_daily_snowfall_sum,
    real_daily_shortwave_radiation_sum,
    real_daily_et0_fao_evapotranspiration,
    real_daily_wind_speed_10m_max,
    actual_generation_biomass,
    actual_generation_brown_coal,
    actual_generation_coal_gas,
    actual_generation_gas,
    actual_generation_hard_coal,
    actual_generation_oil,
    actual_generation_geothermal,
    actual_generation_hydro_pumped_storage,
    actual_generation_hydro_run_of_river,
    actual_generation_hydro_reservoir,
    actual_generation_nuclear,
    actual_generation_solar,
    actual_generation_waste,
    actual_generation_wind_offshore,
    actual_generation_wind_onshore,
    actual_generation_other,
    actual_generation_other_renewable,
    day_ahead_load_total_forecast_mw,
    day_ahead_solar_generation_forecast_mw,
    day_ahead_wind_offshore_generation_forecast_mw,
    day_ahead_wind_onshore_generation_forecast_mw,
    day_ahead_residual_load_forecast_mw,
    week_ahead_load_forecast_min_mw,
    week_ahead_load_forecast_max_mw,
    week_ahead_load_forecast_midpoint_mw,
    day_ahead_price_eur_mwh,
    rebap_preis,
    nrv_saldo_mw
   FROM timeseries_with_meta_data_hourly_source;
```

<a id="analytics-timeseries_features"></a>

## analytics.timeseries_features

- Type: `MATERIALIZED VIEW`
- Columns: `768`
- Rows: `6750240`
- Comment: Compact shared feature materialization restricted to the model-entry, direct EDA, and build-validation column contract. Includes backward-looking historical features, observed analytics features, disjoint analytics targets, observed Pegel/hourly-weather point leads at the target endpoints through 168h, and distinct Open-Meteo forecast/synthesis hourly leads plus local-date daily summaries for which issue times are intentionally ignored. Synthetic historical values are retrospective weather reconstructions based on realized valid-time weather and a modelled error, not deployable real-time covariates.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `lat` | `numeric` |  |
| 3 | `lon` | `numeric` |  |
| 4 | `state` | `text` |  |
| 5 | `nearest_station_number` | `character varying(50)` |  |
| 6 | `distance_to_station_km` | `double precision` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `nominal_power_mw` | `numeric` |  |
| 9 | `nominal_power_mw_missing` | `boolean` |  |
| 10 | `asset_age_years` | `double precision` | Resource age at the row timestamp in Julian years (365.25d), derived from the best available commissioning date; NULL when the date is unavailable or after the row timestamp. |
| 11 | `commissioned_on_missing` | `boolean` | True when the resource has no commissioning date from which asset_age_years can be derived. |
| 12 | `unplanned_outage` | `boolean` |  |
| 13 | `timestamp` | `timestamp with time zone` |  |
| 14 | `is_history_warmup_hour` | `boolean` | True only for the dense 2015 outage-history support rows; these rows remain auditable here but are excluded from every final model view. |
| 15 | `is_observed_study_hour` | `boolean` |  |
| 16 | `new_unplanned_outage_start` | `boolean` | Audit-only current-hour false-to-true transition flag; true requires an exact t-1 row whose unplanned-outage state was false, so a left-censored active panel edge is never a start. |
| 17 | `new_unplanned_outage_end` | `boolean` | Audit-only current-hour true-to-false transition flag; true requires an exact t-1 row whose unplanned-outage state was true. |
| 18 | `outage_event_active` | `boolean` |  |
| 19 | `outage_business_type` | `text` |  |
| 20 | `outage_nominal_power_mw` | `numeric` |  |
| 21 | `outage_available_power_mw` | `numeric` |  |
| 22 | `outage_capacity_consistent` | `boolean` |  |
| 23 | `outage_unavailable_power_mw` | `numeric` |  |
| 24 | `outage_available_power_percent` | `numeric` |  |
| 25 | `pegel_wert` | `numeric` |  |
| 26 | `pegel_wert_station_causal_zscore` | `double precision` | Station-normalized water-level anomaly using only deduplicated station-hour observations through t-1h in the expanding reference mean and standard deviation. |
| 27 | `smard_generation_mw` | `double precision` |  |
| 28 | `smard_generation_row_count` | `bigint` |  |
| 29 | `smard_block_count` | `bigint` |  |
| 30 | `smard_generation_quarter_count` | `bigint` |  |
| 31 | `smard_generation_available` | `boolean` |  |
| 32 | `smard_observed_hours_prev_24h` | `bigint` |  |
| 33 | `smard_observed_hours_prev_168h` | `bigint` | Number of complete SMARD observations in the fixed 168-hour interval t-168h through t-1h; used only for SMARD cohort eligibility. |
| 34 | `is_holiday` | `boolean` |  |
| 35 | `hourly_temperature_2m` | `double precision` |  |
| 36 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 37 | `hourly_rain` | `double precision` |  |
| 38 | `hourly_snowfall` | `double precision` |  |
| 39 | `hourly_snow_depth` | `double precision` |  |
| 40 | `hourly_dew_point_2m` | `double precision` |  |
| 41 | `hourly_relative_humidity_2m` | `double precision` |  |
| 42 | `hourly_weather_code` | `integer` |  |
| 43 | `hourly_cloud_cover` | `double precision` |  |
| 44 | `hourly_wind_speed_10m` | `double precision` |  |
| 45 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 46 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 47 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 48 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 49 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 50 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 51 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 52 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 53 | `forecast_hourly_temperature_2m_lead_1h` | `double precision` |  |
| 54 | `forecast_hourly_temperature_2m_lead_2h` | `double precision` |  |
| 55 | `forecast_hourly_temperature_2m_lead_4h` | `double precision` |  |
| 56 | `forecast_hourly_temperature_2m_lead_8h` | `double precision` |  |
| 57 | `forecast_hourly_temperature_2m_lead_16h` | `double precision` |  |
| 58 | `forecast_hourly_temperature_2m_lead_32h` | `double precision` |  |
| 59 | `forecast_hourly_temperature_2m_lead_64h` | `double precision` |  |
| 60 | `forecast_hourly_temperature_2m_lead_96h` | `double precision` |  |
| 61 | `forecast_hourly_temperature_2m_lead_168h` | `double precision` |  |
| 62 | `forecast_hourly_et0_fao_evapotranspiration_lead_1h` | `double precision` |  |
| 63 | `forecast_hourly_et0_fao_evapotranspiration_lead_2h` | `double precision` |  |
| 64 | `forecast_hourly_et0_fao_evapotranspiration_lead_4h` | `double precision` |  |
| 65 | `forecast_hourly_et0_fao_evapotranspiration_lead_8h` | `double precision` |  |
| 66 | `forecast_hourly_et0_fao_evapotranspiration_lead_16h` | `double precision` |  |
| 67 | `forecast_hourly_et0_fao_evapotranspiration_lead_32h` | `double precision` |  |
| 68 | `forecast_hourly_et0_fao_evapotranspiration_lead_64h` | `double precision` |  |
| 69 | `forecast_hourly_et0_fao_evapotranspiration_lead_96h` | `double precision` |  |
| 70 | `forecast_hourly_et0_fao_evapotranspiration_lead_168h` | `double precision` |  |
| 71 | `forecast_hourly_rain_lead_1h` | `double precision` |  |
| 72 | `forecast_hourly_rain_lead_2h` | `double precision` |  |
| 73 | `forecast_hourly_rain_lead_4h` | `double precision` |  |
| 74 | `forecast_hourly_rain_lead_8h` | `double precision` |  |
| 75 | `forecast_hourly_rain_lead_16h` | `double precision` |  |
| 76 | `forecast_hourly_rain_lead_32h` | `double precision` |  |
| 77 | `forecast_hourly_rain_lead_64h` | `double precision` |  |
| 78 | `forecast_hourly_rain_lead_96h` | `double precision` |  |
| 79 | `forecast_hourly_rain_lead_168h` | `double precision` |  |
| 80 | `forecast_hourly_snowfall_lead_1h` | `double precision` |  |
| 81 | `forecast_hourly_snowfall_lead_2h` | `double precision` |  |
| 82 | `forecast_hourly_snowfall_lead_4h` | `double precision` |  |
| 83 | `forecast_hourly_snowfall_lead_8h` | `double precision` |  |
| 84 | `forecast_hourly_snowfall_lead_16h` | `double precision` |  |
| 85 | `forecast_hourly_snowfall_lead_32h` | `double precision` |  |
| 86 | `forecast_hourly_snowfall_lead_64h` | `double precision` |  |
| 87 | `forecast_hourly_snowfall_lead_96h` | `double precision` |  |
| 88 | `forecast_hourly_snowfall_lead_168h` | `double precision` |  |
| 89 | `forecast_hourly_snow_depth_lead_1h` | `double precision` |  |
| 90 | `forecast_hourly_snow_depth_lead_2h` | `double precision` |  |
| 91 | `forecast_hourly_snow_depth_lead_4h` | `double precision` |  |
| 92 | `forecast_hourly_snow_depth_lead_8h` | `double precision` |  |
| 93 | `forecast_hourly_snow_depth_lead_16h` | `double precision` |  |
| 94 | `forecast_hourly_snow_depth_lead_32h` | `double precision` |  |
| 95 | `forecast_hourly_snow_depth_lead_64h` | `double precision` |  |
| 96 | `forecast_hourly_snow_depth_lead_96h` | `double precision` |  |
| 97 | `forecast_hourly_snow_depth_lead_168h` | `double precision` |  |
| 98 | `forecast_hourly_dew_point_2m_lead_1h` | `double precision` |  |
| 99 | `forecast_hourly_dew_point_2m_lead_2h` | `double precision` |  |
| 100 | `forecast_hourly_dew_point_2m_lead_4h` | `double precision` |  |
| 101 | `forecast_hourly_dew_point_2m_lead_8h` | `double precision` |  |
| 102 | `forecast_hourly_dew_point_2m_lead_16h` | `double precision` |  |
| 103 | `forecast_hourly_dew_point_2m_lead_32h` | `double precision` |  |
| 104 | `forecast_hourly_dew_point_2m_lead_64h` | `double precision` |  |
| 105 | `forecast_hourly_dew_point_2m_lead_96h` | `double precision` |  |
| 106 | `forecast_hourly_dew_point_2m_lead_168h` | `double precision` |  |
| 107 | `forecast_hourly_relative_humidity_2m_lead_1h` | `double precision` |  |
| 108 | `forecast_hourly_relative_humidity_2m_lead_2h` | `double precision` |  |
| 109 | `forecast_hourly_relative_humidity_2m_lead_4h` | `double precision` |  |
| 110 | `forecast_hourly_relative_humidity_2m_lead_8h` | `double precision` |  |
| 111 | `forecast_hourly_relative_humidity_2m_lead_16h` | `double precision` |  |
| 112 | `forecast_hourly_relative_humidity_2m_lead_32h` | `double precision` |  |
| 113 | `forecast_hourly_relative_humidity_2m_lead_64h` | `double precision` |  |
| 114 | `forecast_hourly_relative_humidity_2m_lead_96h` | `double precision` |  |
| 115 | `forecast_hourly_relative_humidity_2m_lead_168h` | `double precision` |  |
| 116 | `forecast_hourly_weather_code_lead_1h` | `integer` |  |
| 117 | `forecast_hourly_weather_code_lead_2h` | `integer` |  |
| 118 | `forecast_hourly_weather_code_lead_4h` | `integer` |  |
| 119 | `forecast_hourly_weather_code_lead_8h` | `integer` |  |
| 120 | `forecast_hourly_weather_code_lead_16h` | `integer` |  |
| 121 | `forecast_hourly_weather_code_lead_32h` | `integer` |  |
| 122 | `forecast_hourly_weather_code_lead_64h` | `integer` |  |
| 123 | `forecast_hourly_weather_code_lead_96h` | `integer` |  |
| 124 | `forecast_hourly_weather_code_lead_168h` | `integer` |  |
| 125 | `forecast_hourly_cloud_cover_lead_1h` | `double precision` |  |
| 126 | `forecast_hourly_cloud_cover_lead_2h` | `double precision` |  |
| 127 | `forecast_hourly_cloud_cover_lead_4h` | `double precision` |  |
| 128 | `forecast_hourly_cloud_cover_lead_8h` | `double precision` |  |
| 129 | `forecast_hourly_cloud_cover_lead_16h` | `double precision` |  |
| 130 | `forecast_hourly_cloud_cover_lead_32h` | `double precision` |  |
| 131 | `forecast_hourly_cloud_cover_lead_64h` | `double precision` |  |
| 132 | `forecast_hourly_cloud_cover_lead_96h` | `double precision` |  |
| 133 | `forecast_hourly_cloud_cover_lead_168h` | `double precision` |  |
| 134 | `forecast_hourly_wind_speed_10m_lead_1h` | `double precision` |  |
| 135 | `forecast_hourly_wind_speed_10m_lead_2h` | `double precision` |  |
| 136 | `forecast_hourly_wind_speed_10m_lead_4h` | `double precision` |  |
| 137 | `forecast_hourly_wind_speed_10m_lead_8h` | `double precision` |  |
| 138 | `forecast_hourly_wind_speed_10m_lead_16h` | `double precision` |  |
| 139 | `forecast_hourly_wind_speed_10m_lead_32h` | `double precision` |  |
| 140 | `forecast_hourly_wind_speed_10m_lead_64h` | `double precision` |  |
| 141 | `forecast_hourly_wind_speed_10m_lead_96h` | `double precision` |  |
| 142 | `forecast_hourly_wind_speed_10m_lead_168h` | `double precision` |  |
| 143 | `forecast_hourly_soil_temperature_0_to_7cm_lead_1h` | `double precision` |  |
| 144 | `forecast_hourly_soil_temperature_0_to_7cm_lead_2h` | `double precision` |  |
| 145 | `forecast_hourly_soil_temperature_0_to_7cm_lead_4h` | `double precision` |  |
| 146 | `forecast_hourly_soil_temperature_0_to_7cm_lead_8h` | `double precision` |  |
| 147 | `forecast_hourly_soil_temperature_0_to_7cm_lead_16h` | `double precision` |  |
| 148 | `forecast_hourly_soil_temperature_0_to_7cm_lead_32h` | `double precision` |  |
| 149 | `forecast_hourly_soil_temperature_0_to_7cm_lead_64h` | `double precision` |  |
| 150 | `forecast_hourly_soil_temperature_0_to_7cm_lead_96h` | `double precision` |  |
| 151 | `forecast_hourly_soil_temperature_0_to_7cm_lead_168h` | `double precision` |  |
| 152 | `forecast_hourly_soil_moisture_0_to_7cm_lead_1h` | `double precision` |  |
| 153 | `forecast_hourly_soil_moisture_0_to_7cm_lead_2h` | `double precision` |  |
| 154 | `forecast_hourly_soil_moisture_0_to_7cm_lead_4h` | `double precision` |  |
| 155 | `forecast_hourly_soil_moisture_0_to_7cm_lead_8h` | `double precision` |  |
| 156 | `forecast_hourly_soil_moisture_0_to_7cm_lead_16h` | `double precision` |  |
| 157 | `forecast_hourly_soil_moisture_0_to_7cm_lead_32h` | `double precision` |  |
| 158 | `forecast_hourly_soil_moisture_0_to_7cm_lead_64h` | `double precision` |  |
| 159 | `forecast_hourly_soil_moisture_0_to_7cm_lead_96h` | `double precision` |  |
| 160 | `forecast_hourly_soil_moisture_0_to_7cm_lead_168h` | `double precision` |  |
| 161 | `forecast_hourly_soil_moisture_7_to_28cm_lead_1h` | `double precision` |  |
| 162 | `forecast_hourly_soil_moisture_7_to_28cm_lead_2h` | `double precision` |  |
| 163 | `forecast_hourly_soil_moisture_7_to_28cm_lead_4h` | `double precision` |  |
| 164 | `forecast_hourly_soil_moisture_7_to_28cm_lead_8h` | `double precision` |  |
| 165 | `forecast_hourly_soil_moisture_7_to_28cm_lead_16h` | `double precision` |  |
| 166 | `forecast_hourly_soil_moisture_7_to_28cm_lead_32h` | `double precision` |  |
| 167 | `forecast_hourly_soil_moisture_7_to_28cm_lead_64h` | `double precision` |  |
| 168 | `forecast_hourly_soil_moisture_7_to_28cm_lead_96h` | `double precision` |  |
| 169 | `forecast_hourly_soil_moisture_7_to_28cm_lead_168h` | `double precision` |  |
| 170 | `forecast_hourly_soil_temperature_7_to_28cm_lead_1h` | `double precision` |  |
| 171 | `forecast_hourly_soil_temperature_7_to_28cm_lead_2h` | `double precision` |  |
| 172 | `forecast_hourly_soil_temperature_7_to_28cm_lead_4h` | `double precision` |  |
| 173 | `forecast_hourly_soil_temperature_7_to_28cm_lead_8h` | `double precision` |  |
| 174 | `forecast_hourly_soil_temperature_7_to_28cm_lead_16h` | `double precision` |  |
| 175 | `forecast_hourly_soil_temperature_7_to_28cm_lead_32h` | `double precision` |  |
| 176 | `forecast_hourly_soil_temperature_7_to_28cm_lead_64h` | `double precision` |  |
| 177 | `forecast_hourly_soil_temperature_7_to_28cm_lead_96h` | `double precision` |  |
| 178 | `forecast_hourly_soil_temperature_7_to_28cm_lead_168h` | `double precision` |  |
| 179 | `forecast_hourly_soil_moisture_28_to_100cm_lead_1h` | `double precision` |  |
| 180 | `forecast_hourly_soil_moisture_28_to_100cm_lead_2h` | `double precision` |  |
| 181 | `forecast_hourly_soil_moisture_28_to_100cm_lead_4h` | `double precision` |  |
| 182 | `forecast_hourly_soil_moisture_28_to_100cm_lead_8h` | `double precision` |  |
| 183 | `forecast_hourly_soil_moisture_28_to_100cm_lead_16h` | `double precision` |  |
| 184 | `forecast_hourly_soil_moisture_28_to_100cm_lead_32h` | `double precision` |  |
| 185 | `forecast_hourly_soil_moisture_28_to_100cm_lead_64h` | `double precision` |  |
| 186 | `forecast_hourly_soil_moisture_28_to_100cm_lead_96h` | `double precision` |  |
| 187 | `forecast_hourly_soil_moisture_28_to_100cm_lead_168h` | `double precision` |  |
| 188 | `forecast_hourly_soil_moisture_100_to_255cm_lead_1h` | `double precision` |  |
| 189 | `forecast_hourly_soil_moisture_100_to_255cm_lead_2h` | `double precision` |  |
| 190 | `forecast_hourly_soil_moisture_100_to_255cm_lead_4h` | `double precision` |  |
| 191 | `forecast_hourly_soil_moisture_100_to_255cm_lead_8h` | `double precision` |  |
| 192 | `forecast_hourly_soil_moisture_100_to_255cm_lead_16h` | `double precision` |  |
| 193 | `forecast_hourly_soil_moisture_100_to_255cm_lead_32h` | `double precision` |  |
| 194 | `forecast_hourly_soil_moisture_100_to_255cm_lead_64h` | `double precision` |  |
| 195 | `forecast_hourly_soil_moisture_100_to_255cm_lead_96h` | `double precision` |  |
| 196 | `forecast_hourly_soil_moisture_100_to_255cm_lead_168h` | `double precision` |  |
| 197 | `forecast_hourly_soil_temperature_28_to_100cm_lead_1h` | `double precision` |  |
| 198 | `forecast_hourly_soil_temperature_28_to_100cm_lead_2h` | `double precision` |  |
| 199 | `forecast_hourly_soil_temperature_28_to_100cm_lead_4h` | `double precision` |  |
| 200 | `forecast_hourly_soil_temperature_28_to_100cm_lead_8h` | `double precision` |  |
| 201 | `forecast_hourly_soil_temperature_28_to_100cm_lead_16h` | `double precision` |  |
| 202 | `forecast_hourly_soil_temperature_28_to_100cm_lead_32h` | `double precision` |  |
| 203 | `forecast_hourly_soil_temperature_28_to_100cm_lead_64h` | `double precision` |  |
| 204 | `forecast_hourly_soil_temperature_28_to_100cm_lead_96h` | `double precision` |  |
| 205 | `forecast_hourly_soil_temperature_28_to_100cm_lead_168h` | `double precision` |  |
| 206 | `forecast_hourly_soil_temperature_100_to_255cm_lead_1h` | `double precision` |  |
| 207 | `forecast_hourly_soil_temperature_100_to_255cm_lead_2h` | `double precision` |  |
| 208 | `forecast_hourly_soil_temperature_100_to_255cm_lead_4h` | `double precision` |  |
| 209 | `forecast_hourly_soil_temperature_100_to_255cm_lead_8h` | `double precision` |  |
| 210 | `forecast_hourly_soil_temperature_100_to_255cm_lead_16h` | `double precision` |  |
| 211 | `forecast_hourly_soil_temperature_100_to_255cm_lead_32h` | `double precision` |  |
| 212 | `forecast_hourly_soil_temperature_100_to_255cm_lead_64h` | `double precision` |  |
| 213 | `forecast_hourly_soil_temperature_100_to_255cm_lead_96h` | `double precision` |  |
| 214 | `forecast_hourly_soil_temperature_100_to_255cm_lead_168h` | `double precision` |  |
| 215 | `forecast_daily_weather_code` | `integer` |  |
| 216 | `forecast_daily_temperature_2m_mean` | `double precision` |  |
| 217 | `forecast_daily_temperature_2m_max` | `double precision` |  |
| 218 | `forecast_daily_temperature_2m_min` | `double precision` |  |
| 219 | `forecast_daily_sunshine_duration` | `double precision` |  |
| 220 | `forecast_daily_sunrise` | `bigint` |  |
| 221 | `forecast_daily_sunset` | `bigint` |  |
| 222 | `forecast_daily_precipitation_sum` | `double precision` |  |
| 223 | `forecast_daily_rain_sum` | `double precision` |  |
| 224 | `forecast_daily_snowfall_sum` | `double precision` |  |
| 225 | `forecast_daily_shortwave_radiation_sum` | `double precision` |  |
| 226 | `forecast_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 227 | `forecast_daily_wind_speed_10m_max` | `double precision` |  |
| 228 | `actual_generation_biomass` | `double precision` |  |
| 229 | `actual_generation_brown_coal` | `double precision` |  |
| 230 | `actual_generation_coal_gas` | `double precision` |  |
| 231 | `actual_generation_gas` | `double precision` |  |
| 232 | `actual_generation_hard_coal` | `double precision` |  |
| 233 | `actual_generation_oil` | `double precision` |  |
| 234 | `actual_generation_geothermal` | `double precision` |  |
| 235 | `actual_generation_hydro_pumped_storage` | `double precision` |  |
| 236 | `actual_generation_hydro_run_of_river` | `double precision` |  |
| 237 | `actual_generation_hydro_reservoir` | `double precision` |  |
| 238 | `actual_generation_nuclear` | `double precision` |  |
| 239 | `actual_generation_solar` | `double precision` |  |
| 240 | `actual_generation_waste` | `double precision` |  |
| 241 | `actual_generation_wind_offshore` | `double precision` |  |
| 242 | `actual_generation_wind_onshore` | `double precision` |  |
| 243 | `actual_generation_other` | `double precision` |  |
| 244 | `actual_generation_other_renewable` | `double precision` |  |
| 245 | `day_ahead_load_total_forecast_mw` | `double precision` |  |
| 246 | `day_ahead_solar_generation_forecast_mw` | `double precision` |  |
| 247 | `day_ahead_wind_offshore_generation_forecast_mw` | `double precision` |  |
| 248 | `day_ahead_wind_onshore_generation_forecast_mw` | `double precision` |  |
| 249 | `day_ahead_residual_load_forecast_mw` | `double precision` |  |
| 250 | `day_ahead_residual_load_share` | `double precision` | Day-ahead residual-load forecast divided by the day-ahead total-load forecast; NULL when total load is zero or missing. |
| 251 | `week_ahead_load_forecast_min_mw` | `double precision` |  |
| 252 | `week_ahead_load_forecast_max_mw` | `double precision` |  |
| 253 | `week_ahead_load_forecast_midpoint_mw` | `double precision` |  |
| 254 | `day_ahead_price_eur_mwh` | `double precision` |  |
| 255 | `rebap_preis` | `double precision` |  |
| 256 | `nrv_saldo_mw` | `double precision` |  |
| 257 | `step_of_day` | `integer` |  |
| 258 | `day_of_week` | `integer` |  |
| 259 | `day_of_year` | `integer` |  |
| 260 | `week_of_year` | `integer` |  |
| 261 | `month_of_year` | `integer` |  |
| 262 | `quarter_of_year` | `integer` |  |
| 263 | `is_weekend` | `integer` |  |
| 264 | `is_winter` | `integer` |  |
| 265 | `is_summer` | `integer` |  |
| 266 | `hour_sin` | `double precision` |  |
| 267 | `hour_cos` | `double precision` |  |
| 268 | `dow_sin` | `double precision` |  |
| 269 | `dow_cos` | `double precision` |  |
| 270 | `doy_sin` | `double precision` |  |
| 271 | `doy_cos` | `double precision` |  |
| 272 | `month_sin` | `double precision` |  |
| 273 | `month_cos` | `double precision` |  |
| 274 | `pegel_wert_lag_1h` | `numeric` |  |
| 275 | `pegel_wert_lag_24h` | `numeric` |  |
| 276 | `pegel_wert_lag_7d` | `numeric` |  |
| 277 | `pegel_wert_delta_24h` | `numeric` |  |
| 278 | `pegel_wert_delta_72h` | `numeric` |  |
| 279 | `smard_generation_mw_lag_1h` | `double precision` |  |
| 280 | `smard_generation_mw_lag_24h` | `double precision` |  |
| 281 | `smard_generation_mw_lag_7d` | `double precision` |  |
| 282 | `smard_generation_mw_avg_prev_24h` | `double precision` |  |
| 283 | `smard_generation_mw_avg_prev_7d` | `double precision` |  |
| 284 | `smard_generation_mw_min_prev_24h` | `double precision` |  |
| 285 | `smard_generation_mw_max_prev_24h` | `double precision` |  |
| 286 | `smard_generation_mw_stddev_prev_24h` | `double precision` |  |
| 287 | `smard_generation_mw_delta_prev_1h` | `double precision` |  |
| 288 | `hourly_temperature_2m_lag_1h` | `double precision` |  |
| 289 | `hourly_temperature_2m_lag_24h` | `double precision` |  |
| 290 | `hourly_temperature_2m_lag_7d` | `double precision` |  |
| 291 | `hourly_rain_lag_1h` | `double precision` |  |
| 292 | `hourly_rain_lag_24h` | `double precision` |  |
| 293 | `hourly_wind_speed_10m_lag_1h` | `double precision` |  |
| 294 | `hourly_wind_speed_10m_lag_24h` | `double precision` |  |
| 295 | `actual_generation_brown_coal_lag_1h` | `double precision` |  |
| 296 | `actual_generation_brown_coal_lag_24h` | `double precision` |  |
| 297 | `actual_generation_brown_coal_lag_7d` | `double precision` |  |
| 298 | `actual_generation_gas_lag_1h` | `double precision` |  |
| 299 | `actual_generation_gas_lag_24h` | `double precision` |  |
| 300 | `actual_generation_gas_lag_7d` | `double precision` |  |
| 301 | `actual_generation_hard_coal_lag_1h` | `double precision` |  |
| 302 | `actual_generation_hard_coal_lag_24h` | `double precision` |  |
| 303 | `actual_generation_hard_coal_lag_7d` | `double precision` |  |
| 304 | `actual_generation_hydro_run_of_river_lag_1h` | `double precision` |  |
| 305 | `actual_generation_hydro_run_of_river_lag_24h` | `double precision` |  |
| 306 | `actual_generation_hydro_run_of_river_lag_7d` | `double precision` |  |
| 307 | `actual_generation_hydro_reservoir_lag_1h` | `double precision` |  |
| 308 | `actual_generation_hydro_reservoir_lag_24h` | `double precision` |  |
| 309 | `actual_generation_hydro_reservoir_lag_7d` | `double precision` |  |
| 310 | `actual_generation_nuclear_lag_1h` | `double precision` |  |
| 311 | `actual_generation_nuclear_lag_24h` | `double precision` |  |
| 312 | `actual_generation_nuclear_lag_7d` | `double precision` |  |
| 313 | `actual_generation_solar_lag_1h` | `double precision` |  |
| 314 | `actual_generation_solar_lag_24h` | `double precision` |  |
| 315 | `actual_generation_solar_lag_7d` | `double precision` |  |
| 316 | `actual_generation_wind_offshore_lag_1h` | `double precision` |  |
| 317 | `actual_generation_wind_offshore_lag_24h` | `double precision` |  |
| 318 | `actual_generation_wind_offshore_lag_7d` | `double precision` |  |
| 319 | `actual_generation_wind_onshore_lag_1h` | `double precision` |  |
| 320 | `actual_generation_wind_onshore_lag_24h` | `double precision` |  |
| 321 | `actual_generation_wind_onshore_lag_7d` | `double precision` |  |
| 322 | `day_ahead_load_total_forecast_mw_lag_1h` | `double precision` |  |
| 323 | `day_ahead_load_total_forecast_mw_lag_24h` | `double precision` |  |
| 324 | `day_ahead_load_total_forecast_mw_lag_7d` | `double precision` |  |
| 325 | `day_ahead_residual_load_forecast_mw_lag_1h` | `double precision` |  |
| 326 | `day_ahead_residual_load_forecast_mw_lag_24h` | `double precision` |  |
| 327 | `day_ahead_residual_load_forecast_mw_lag_7d` | `double precision` |  |
| 328 | `week_ahead_load_forecast_midpoint_mw_lag_1h` | `double precision` |  |
| 329 | `week_ahead_load_forecast_midpoint_mw_lag_24h` | `double precision` |  |
| 330 | `week_ahead_load_forecast_midpoint_mw_lag_7d` | `double precision` |  |
| 331 | `day_ahead_price_eur_mwh_lag_1h` | `double precision` |  |
| 332 | `day_ahead_price_eur_mwh_lag_24h` | `double precision` |  |
| 333 | `day_ahead_price_eur_mwh_lag_7d` | `double precision` |  |
| 334 | `rebap_preis_lag_1h` | `double precision` |  |
| 335 | `rebap_preis_lag_24h` | `double precision` |  |
| 336 | `rebap_preis_lag_7d` | `double precision` |  |
| 337 | `nrv_saldo_mw_lag_1h` | `double precision` |  |
| 338 | `nrv_saldo_mw_lag_24h` | `double precision` |  |
| 339 | `nrv_saldo_mw_lag_7d` | `double precision` |  |
| 340 | `nrv_saldo_mw_avg_24h` | `double precision` |  |
| 341 | `nrv_saldo_mw_min_24h` | `double precision` |  |
| 342 | `nrv_saldo_mw_max_24h` | `double precision` |  |
| 343 | `nrv_saldo_mw_avg_7d` | `double precision` |  |
| 344 | `nrv_saldo_mw_stddev_24h` | `double precision` |  |
| 345 | `nrv_saldo_mw_stddev_7d` | `double precision` |  |
| 346 | `nrv_saldo_mw_delta_1h` | `double precision` |  |
| 347 | `nrv_saldo_mw_delta_24h` | `double precision` |  |
| 348 | `unplanned_outage_lag_1h` | `boolean` |  |
| 349 | `unplanned_outage_lag_24h` | `boolean` |  |
| 350 | `unplanned_outage_lag_7d` | `boolean` |  |
| 351 | `unplanned_outage_count_prev_24h` | `bigint` |  |
| 352 | `unplanned_outage_count_prev_7d` | `bigint` |  |
| 353 | `unplanned_outage_ratio_prev_24h` | `double precision` |  |
| 354 | `unplanned_outage_ratio_prev_7d` | `double precision` |  |
| 355 | `hours_since_last_unplanned_outage_start` | `double precision` | Elapsed hours since the latest detected unplanned-outage start in canonical outage-history support hours strictly before the row timestamp, including the 2015 warm-up; NULL when no prior observed start exists. |
| 356 | `hours_since_last_unplanned_outage_end` | `double precision` | Elapsed hours since the latest detected unplanned-outage end in canonical outage-history support hours strictly before the row timestamp, including the 2015 warm-up; NULL when no prior observed end exists. |
| 357 | `has_observed_prior_unplanned_outage_start` | `boolean` | True when an exact false-to-true unplanned-outage transition was detected strictly before the row timestamp in the canonical outage-history panel, including the 2015 warm-up. |
| 358 | `has_observed_prior_unplanned_outage_end` | `boolean` | True when an exact true-to-false unplanned-outage transition was detected strictly before the row timestamp in the canonical outage-history panel, including the 2015 warm-up. |
| 359 | `unplanned_outage_starts_prev_30d` | `bigint` |  |
| 360 | `unplanned_outage_starts_prev_90d` | `bigint` |  |
| 361 | `unplanned_outage_starts_prev_365d` | `bigint` |  |
| 362 | `unplanned_outage_ratio_prev_30d` | `double precision` |  |
| 363 | `unplanned_outage_ratio_prev_90d` | `double precision` |  |
| 364 | `unplanned_outage_ratio_prev_365d` | `double precision` |  |
| 365 | `outage_history_observed_hours_prev_30d` | `bigint` | Number of dense canonical outage-history support hours in t-720h through t-1h; the compatibility name predates the dedicated 2015 warm-up. |
| 366 | `outage_history_observed_hours_prev_90d` | `bigint` | Number of dense canonical outage-history support hours in t-2160h through t-1h; the compatibility name predates the dedicated 2015 warm-up. |
| 367 | `outage_history_observed_hours_prev_365d` | `bigint` | Number of dense canonical outage-history support hours in t-8760h through t-1h; the compatibility name predates the dedicated 2015 warm-up. |
| 368 | `outage_history_365d_complete` | `boolean` | True exactly when the preceding fixed 8760-hour window contains 8760 canonical outage-history support hours; the 2015 warm-up counts as support but is excluded from all model views. |
| 369 | `pegel_wert_24h_avg` | `numeric` |  |
| 370 | `pegel_relativer_rang` | `double precision` |  |
| 371 | `monthly_quantile_class` | `text` |  |
| 372 | `overall_quantile_class` | `text` |  |
| 373 | `analytics_hourly_temperature_2m` | `double precision` |  |
| 374 | `analytics_hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 375 | `analytics_hourly_rain` | `double precision` |  |
| 376 | `analytics_hourly_snowfall` | `double precision` |  |
| 377 | `analytics_hourly_snow_depth` | `double precision` |  |
| 378 | `analytics_hourly_dew_point_2m` | `double precision` |  |
| 379 | `analytics_hourly_relative_humidity_2m` | `double precision` |  |
| 380 | `analytics_hourly_weather_code` | `integer` |  |
| 381 | `analytics_hourly_cloud_cover` | `double precision` |  |
| 382 | `analytics_hourly_wind_speed_10m` | `double precision` |  |
| 383 | `analytics_hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 384 | `analytics_hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 385 | `analytics_hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 386 | `analytics_hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 387 | `analytics_hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 388 | `analytics_hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 389 | `analytics_hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 390 | `analytics_hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 391 | `analytics_daily_weather_code` | `integer` |  |
| 392 | `analytics_daily_temperature_2m_mean` | `double precision` |  |
| 393 | `analytics_daily_temperature_2m_max` | `double precision` |  |
| 394 | `analytics_daily_temperature_2m_min` | `double precision` |  |
| 395 | `analytics_daily_sunshine_duration` | `double precision` |  |
| 396 | `analytics_daily_precipitation_sum` | `double precision` |  |
| 397 | `analytics_daily_rain_sum` | `double precision` |  |
| 398 | `analytics_daily_snowfall_sum` | `double precision` |  |
| 399 | `analytics_daily_shortwave_radiation_sum` | `double precision` |  |
| 400 | `analytics_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 401 | `analytics_daily_wind_speed_10m_max` | `double precision` |  |
| 402 | `analytics_unplanned_outage_count_prev_24h` | `bigint` |  |
| 403 | `analytics_unplanned_outage_count_prev_7d` | `bigint` |  |
| 404 | `analytics_unplanned_outage_ratio_prev_24h` | `double precision` |  |
| 405 | `analytics_unplanned_outage_ratio_prev_7d` | `double precision` |  |
| 406 | `pegel_wert_avg_prev_24h` | `numeric` |  |
| 407 | `pegel_wert_min_prev_24h` | `numeric` |  |
| 408 | `pegel_wert_max_prev_24h` | `numeric` |  |
| 409 | `pegel_wert_stddev_prev_24h` | `numeric` |  |
| 410 | `pegel_wert_avg_prev_7d` | `numeric` |  |
| 411 | `pegel_wert_stddev_prev_7d` | `numeric` |  |
| 412 | `pegel_wert_avg_next_24h` | `numeric` |  |
| 413 | `pegel_wert_min_next_24h` | `numeric` |  |
| 414 | `pegel_wert_max_next_24h` | `numeric` |  |
| 415 | `pegel_wert_stddev_next_24h` | `numeric` |  |
| 416 | `pegel_wert_avg_next_7d` | `numeric` |  |
| 417 | `pegel_wert_stddev_next_7d` | `numeric` |  |
| 418 | `pegel_wert_delta_prev_1h` | `numeric` |  |
| 419 | `pegel_wert_delta_next_1h` | `numeric` |  |
| 420 | `analytics_hourly_temperature_2m_lag_1h` | `double precision` |  |
| 421 | `analytics_hourly_temperature_2m_lag_24h` | `double precision` |  |
| 422 | `analytics_hourly_temperature_2m_lag_7d` | `double precision` |  |
| 423 | `hourly_temperature_2m_avg_prev_24h` | `double precision` |  |
| 424 | `hourly_temperature_2m_min_prev_24h` | `double precision` |  |
| 425 | `hourly_temperature_2m_max_prev_24h` | `double precision` |  |
| 426 | `hourly_temperature_2m_stddev_prev_24h` | `double precision` |  |
| 427 | `hourly_temperature_2m_avg_prev_7d` | `double precision` |  |
| 428 | `hourly_temperature_2m_stddev_prev_7d` | `double precision` |  |
| 429 | `hourly_temperature_2m_avg_next_24h` | `double precision` |  |
| 430 | `hourly_temperature_2m_min_next_24h` | `double precision` |  |
| 431 | `hourly_temperature_2m_max_next_24h` | `double precision` |  |
| 432 | `hourly_temperature_2m_stddev_next_24h` | `double precision` |  |
| 433 | `hourly_temperature_2m_avg_next_7d` | `double precision` |  |
| 434 | `hourly_temperature_2m_stddev_next_7d` | `double precision` |  |
| 435 | `hourly_temperature_2m_delta_prev_1h` | `double precision` |  |
| 436 | `hourly_temperature_2m_delta_next_1h` | `double precision` |  |
| 437 | `analytics_hourly_rain_lag_1h` | `double precision` |  |
| 438 | `analytics_hourly_rain_lag_24h` | `double precision` |  |
| 439 | `hourly_rain_lag_7d` | `double precision` |  |
| 440 | `hourly_rain_avg_prev_24h` | `double precision` |  |
| 441 | `hourly_rain_sum_prev_24h` | `double precision` |  |
| 442 | `hourly_rain_max_prev_24h` | `double precision` |  |
| 443 | `hourly_rain_avg_prev_7d` | `double precision` |  |
| 444 | `hourly_rain_sum_prev_7d` | `double precision` |  |
| 445 | `hourly_rain_avg_next_24h` | `double precision` |  |
| 446 | `hourly_rain_sum_next_24h` | `double precision` |  |
| 447 | `hourly_rain_max_next_24h` | `double precision` |  |
| 448 | `hourly_rain_avg_next_7d` | `double precision` |  |
| 449 | `hourly_rain_sum_next_7d` | `double precision` |  |
| 450 | `analytics_hourly_wind_speed_10m_lag_1h` | `double precision` |  |
| 451 | `analytics_hourly_wind_speed_10m_lag_24h` | `double precision` |  |
| 452 | `hourly_wind_speed_10m_lag_7d` | `double precision` |  |
| 453 | `hourly_wind_speed_10m_avg_prev_24h` | `double precision` |  |
| 454 | `hourly_wind_speed_10m_max_prev_24h` | `double precision` |  |
| 455 | `hourly_wind_speed_10m_stddev_prev_24h` | `double precision` |  |
| 456 | `hourly_wind_speed_10m_avg_prev_7d` | `double precision` |  |
| 457 | `hourly_wind_speed_10m_stddev_prev_7d` | `double precision` |  |
| 458 | `hourly_wind_speed_10m_avg_next_24h` | `double precision` |  |
| 459 | `hourly_wind_speed_10m_max_next_24h` | `double precision` |  |
| 460 | `hourly_wind_speed_10m_stddev_next_24h` | `double precision` |  |
| 461 | `hourly_wind_speed_10m_avg_next_7d` | `double precision` |  |
| 462 | `hourly_wind_speed_10m_stddev_next_7d` | `double precision` |  |
| 463 | `actual_generation_brown_coal_lead_1h` | `double precision` |  |
| 464 | `actual_generation_brown_coal_lead_24h` | `double precision` |  |
| 465 | `actual_generation_brown_coal_lead_7d` | `double precision` |  |
| 466 | `actual_generation_brown_coal_avg_prev_24h` | `double precision` |  |
| 467 | `actual_generation_brown_coal_avg_prev_7d` | `double precision` |  |
| 468 | `actual_generation_brown_coal_avg_next_24h` | `double precision` |  |
| 469 | `actual_generation_brown_coal_avg_next_7d` | `double precision` |  |
| 470 | `actual_generation_gas_lead_1h` | `double precision` |  |
| 471 | `actual_generation_gas_lead_24h` | `double precision` |  |
| 472 | `actual_generation_gas_lead_7d` | `double precision` |  |
| 473 | `actual_generation_gas_avg_prev_24h` | `double precision` |  |
| 474 | `actual_generation_gas_avg_prev_7d` | `double precision` |  |
| 475 | `actual_generation_gas_avg_next_24h` | `double precision` |  |
| 476 | `actual_generation_gas_avg_next_7d` | `double precision` |  |
| 477 | `actual_generation_hard_coal_lead_1h` | `double precision` |  |
| 478 | `actual_generation_hard_coal_lead_24h` | `double precision` |  |
| 479 | `actual_generation_hard_coal_lead_7d` | `double precision` |  |
| 480 | `actual_generation_hard_coal_avg_prev_24h` | `double precision` |  |
| 481 | `actual_generation_hard_coal_avg_prev_7d` | `double precision` |  |
| 482 | `actual_generation_hard_coal_avg_next_24h` | `double precision` |  |
| 483 | `actual_generation_hard_coal_avg_next_7d` | `double precision` |  |
| 484 | `actual_generation_hydro_run_of_river_lead_1h` | `double precision` |  |
| 485 | `actual_generation_hydro_run_of_river_lead_24h` | `double precision` |  |
| 486 | `actual_generation_hydro_run_of_river_lead_7d` | `double precision` |  |
| 487 | `actual_generation_hydro_run_of_river_avg_prev_24h` | `double precision` |  |
| 488 | `actual_generation_hydro_run_of_river_avg_prev_7d` | `double precision` |  |
| 489 | `actual_generation_hydro_run_of_river_avg_next_24h` | `double precision` |  |
| 490 | `actual_generation_hydro_run_of_river_avg_next_7d` | `double precision` |  |
| 491 | `actual_generation_hydro_reservoir_lead_1h` | `double precision` |  |
| 492 | `actual_generation_hydro_reservoir_lead_24h` | `double precision` |  |
| 493 | `actual_generation_hydro_reservoir_lead_7d` | `double precision` |  |
| 494 | `actual_generation_hydro_reservoir_avg_prev_24h` | `double precision` |  |
| 495 | `actual_generation_hydro_reservoir_avg_prev_7d` | `double precision` |  |
| 496 | `actual_generation_hydro_reservoir_avg_next_24h` | `double precision` |  |
| 497 | `actual_generation_hydro_reservoir_avg_next_7d` | `double precision` |  |
| 498 | `actual_generation_nuclear_lead_1h` | `double precision` |  |
| 499 | `actual_generation_nuclear_lead_24h` | `double precision` |  |
| 500 | `actual_generation_nuclear_lead_7d` | `double precision` |  |
| 501 | `actual_generation_nuclear_avg_prev_24h` | `double precision` |  |
| 502 | `actual_generation_nuclear_avg_prev_7d` | `double precision` |  |
| 503 | `actual_generation_nuclear_avg_next_24h` | `double precision` |  |
| 504 | `actual_generation_nuclear_avg_next_7d` | `double precision` |  |
| 505 | `actual_generation_solar_lead_1h` | `double precision` |  |
| 506 | `actual_generation_solar_lead_24h` | `double precision` |  |
| 507 | `actual_generation_solar_lead_7d` | `double precision` |  |
| 508 | `actual_generation_solar_avg_prev_24h` | `double precision` |  |
| 509 | `actual_generation_solar_avg_prev_7d` | `double precision` |  |
| 510 | `actual_generation_solar_avg_next_24h` | `double precision` |  |
| 511 | `actual_generation_solar_avg_next_7d` | `double precision` |  |
| 512 | `actual_generation_wind_offshore_lead_1h` | `double precision` |  |
| 513 | `actual_generation_wind_offshore_lead_24h` | `double precision` |  |
| 514 | `actual_generation_wind_offshore_lead_7d` | `double precision` |  |
| 515 | `actual_generation_wind_offshore_avg_prev_24h` | `double precision` |  |
| 516 | `actual_generation_wind_offshore_avg_prev_7d` | `double precision` |  |
| 517 | `actual_generation_wind_offshore_avg_next_24h` | `double precision` |  |
| 518 | `actual_generation_wind_offshore_avg_next_7d` | `double precision` |  |
| 519 | `actual_generation_wind_onshore_lead_1h` | `double precision` |  |
| 520 | `actual_generation_wind_onshore_lead_24h` | `double precision` |  |
| 521 | `actual_generation_wind_onshore_lead_7d` | `double precision` |  |
| 522 | `actual_generation_wind_onshore_avg_prev_24h` | `double precision` |  |
| 523 | `actual_generation_wind_onshore_avg_prev_7d` | `double precision` |  |
| 524 | `actual_generation_wind_onshore_avg_next_24h` | `double precision` |  |
| 525 | `actual_generation_wind_onshore_avg_next_7d` | `double precision` |  |
| 526 | `day_ahead_load_total_forecast_mw_lead_1h` | `double precision` |  |
| 527 | `day_ahead_load_total_forecast_mw_lead_24h` | `double precision` |  |
| 528 | `day_ahead_load_total_forecast_mw_lead_7d` | `double precision` |  |
| 529 | `day_ahead_load_total_forecast_mw_avg_prev_24h` | `double precision` |  |
| 530 | `day_ahead_load_total_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 531 | `day_ahead_load_total_forecast_mw_avg_prev_7d` | `double precision` |  |
| 532 | `day_ahead_load_total_forecast_mw_avg_next_24h` | `double precision` |  |
| 533 | `day_ahead_load_total_forecast_mw_stddev_next_24h` | `double precision` |  |
| 534 | `day_ahead_load_total_forecast_mw_avg_next_7d` | `double precision` |  |
| 535 | `day_ahead_residual_load_forecast_mw_lead_1h` | `double precision` |  |
| 536 | `day_ahead_residual_load_forecast_mw_lead_24h` | `double precision` |  |
| 537 | `day_ahead_residual_load_forecast_mw_lead_7d` | `double precision` |  |
| 538 | `day_ahead_residual_load_forecast_mw_avg_prev_24h` | `double precision` |  |
| 539 | `day_ahead_residual_load_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 540 | `day_ahead_residual_load_forecast_mw_avg_prev_7d` | `double precision` |  |
| 541 | `day_ahead_residual_load_forecast_mw_avg_next_24h` | `double precision` |  |
| 542 | `day_ahead_residual_load_forecast_mw_stddev_next_24h` | `double precision` |  |
| 543 | `day_ahead_residual_load_forecast_mw_avg_next_7d` | `double precision` |  |
| 544 | `week_ahead_load_forecast_midpoint_mw_lead_1h` | `double precision` |  |
| 545 | `week_ahead_load_forecast_midpoint_mw_lead_24h` | `double precision` |  |
| 546 | `week_ahead_load_forecast_midpoint_mw_lead_7d` | `double precision` |  |
| 547 | `week_ahead_load_forecast_midpoint_mw_avg_prev_24h` | `double precision` |  |
| 548 | `week_ahead_load_forecast_midpoint_mw_stddev_prev_24h` | `double precision` |  |
| 549 | `week_ahead_load_forecast_midpoint_mw_avg_prev_7d` | `double precision` |  |
| 550 | `week_ahead_load_forecast_midpoint_mw_avg_next_24h` | `double precision` |  |
| 551 | `week_ahead_load_forecast_midpoint_mw_stddev_next_24h` | `double precision` |  |
| 552 | `week_ahead_load_forecast_midpoint_mw_avg_next_7d` | `double precision` |  |
| 553 | `day_ahead_price_eur_mwh_lead_1h` | `double precision` |  |
| 554 | `day_ahead_price_eur_mwh_lead_24h` | `double precision` |  |
| 555 | `day_ahead_price_eur_mwh_lead_7d` | `double precision` |  |
| 556 | `day_ahead_price_eur_mwh_avg_prev_24h` | `double precision` |  |
| 557 | `day_ahead_price_eur_mwh_min_prev_24h` | `double precision` |  |
| 558 | `day_ahead_price_eur_mwh_max_prev_24h` | `double precision` |  |
| 559 | `day_ahead_price_eur_mwh_stddev_prev_24h` | `double precision` |  |
| 560 | `day_ahead_price_eur_mwh_avg_prev_7d` | `double precision` |  |
| 561 | `day_ahead_price_eur_mwh_avg_next_24h` | `double precision` |  |
| 562 | `day_ahead_price_eur_mwh_min_next_24h` | `double precision` |  |
| 563 | `day_ahead_price_eur_mwh_max_next_24h` | `double precision` |  |
| 564 | `day_ahead_price_eur_mwh_stddev_next_24h` | `double precision` |  |
| 565 | `day_ahead_price_eur_mwh_avg_next_7d` | `double precision` |  |
| 566 | `rebap_preis_lead_1h` | `double precision` |  |
| 567 | `rebap_preis_lead_24h` | `double precision` |  |
| 568 | `rebap_preis_lead_7d` | `double precision` |  |
| 569 | `rebap_preis_avg_prev_24h` | `double precision` |  |
| 570 | `rebap_preis_stddev_prev_24h` | `double precision` |  |
| 571 | `rebap_preis_avg_next_24h` | `double precision` |  |
| 572 | `rebap_preis_stddev_next_24h` | `double precision` |  |
| 573 | `nrv_saldo_mw_lead_1h` | `double precision` |  |
| 574 | `nrv_saldo_mw_lead_24h` | `double precision` |  |
| 575 | `nrv_saldo_mw_lead_7d` | `double precision` |  |
| 576 | `nrv_saldo_mw_avg_prev_24h` | `double precision` |  |
| 577 | `nrv_saldo_mw_stddev_prev_24h` | `double precision` |  |
| 578 | `nrv_saldo_mw_avg_next_24h` | `double precision` |  |
| 579 | `nrv_saldo_mw_stddev_next_24h` | `double precision` |  |
| 580 | `pegel_wert_lead_1h` | `numeric` |  |
| 581 | `pegel_wert_lead_2h` | `numeric` |  |
| 582 | `pegel_wert_lead_4h` | `numeric` |  |
| 583 | `pegel_wert_lead_8h` | `numeric` |  |
| 584 | `pegel_wert_lead_16h` | `numeric` |  |
| 585 | `pegel_wert_lead_32h` | `numeric` |  |
| 586 | `pegel_wert_lead_64h` | `numeric` |  |
| 587 | `pegel_wert_lead_96h` | `numeric` |  |
| 588 | `pegel_wert_lead_168h` | `numeric` |  |
| 589 | `hourly_temperature_2m_lead_1h` | `double precision` |  |
| 590 | `hourly_temperature_2m_lead_2h` | `double precision` |  |
| 591 | `hourly_temperature_2m_lead_4h` | `double precision` |  |
| 592 | `hourly_temperature_2m_lead_8h` | `double precision` |  |
| 593 | `hourly_temperature_2m_lead_16h` | `double precision` |  |
| 594 | `hourly_temperature_2m_lead_32h` | `double precision` |  |
| 595 | `hourly_temperature_2m_lead_64h` | `double precision` |  |
| 596 | `hourly_temperature_2m_lead_96h` | `double precision` |  |
| 597 | `hourly_temperature_2m_lead_168h` | `double precision` |  |
| 598 | `hourly_et0_fao_evapotranspiration_lead_1h` | `double precision` |  |
| 599 | `hourly_et0_fao_evapotranspiration_lead_2h` | `double precision` |  |
| 600 | `hourly_et0_fao_evapotranspiration_lead_4h` | `double precision` |  |
| 601 | `hourly_et0_fao_evapotranspiration_lead_8h` | `double precision` |  |
| 602 | `hourly_et0_fao_evapotranspiration_lead_16h` | `double precision` |  |
| 603 | `hourly_et0_fao_evapotranspiration_lead_32h` | `double precision` |  |
| 604 | `hourly_et0_fao_evapotranspiration_lead_64h` | `double precision` |  |
| 605 | `hourly_et0_fao_evapotranspiration_lead_96h` | `double precision` |  |
| 606 | `hourly_et0_fao_evapotranspiration_lead_168h` | `double precision` |  |
| 607 | `hourly_rain_lead_1h` | `double precision` |  |
| 608 | `hourly_rain_lead_2h` | `double precision` |  |
| 609 | `hourly_rain_lead_4h` | `double precision` |  |
| 610 | `hourly_rain_lead_8h` | `double precision` |  |
| 611 | `hourly_rain_lead_16h` | `double precision` |  |
| 612 | `hourly_rain_lead_32h` | `double precision` |  |
| 613 | `hourly_rain_lead_64h` | `double precision` |  |
| 614 | `hourly_rain_lead_96h` | `double precision` |  |
| 615 | `hourly_rain_lead_168h` | `double precision` |  |
| 616 | `hourly_snowfall_lead_1h` | `double precision` |  |
| 617 | `hourly_snowfall_lead_2h` | `double precision` |  |
| 618 | `hourly_snowfall_lead_4h` | `double precision` |  |
| 619 | `hourly_snowfall_lead_8h` | `double precision` |  |
| 620 | `hourly_snowfall_lead_16h` | `double precision` |  |
| 621 | `hourly_snowfall_lead_32h` | `double precision` |  |
| 622 | `hourly_snowfall_lead_64h` | `double precision` |  |
| 623 | `hourly_snowfall_lead_96h` | `double precision` |  |
| 624 | `hourly_snowfall_lead_168h` | `double precision` |  |
| 625 | `hourly_snow_depth_lead_1h` | `double precision` |  |
| 626 | `hourly_snow_depth_lead_2h` | `double precision` |  |
| 627 | `hourly_snow_depth_lead_4h` | `double precision` |  |
| 628 | `hourly_snow_depth_lead_8h` | `double precision` |  |
| 629 | `hourly_snow_depth_lead_16h` | `double precision` |  |
| 630 | `hourly_snow_depth_lead_32h` | `double precision` |  |
| 631 | `hourly_snow_depth_lead_64h` | `double precision` |  |
| 632 | `hourly_snow_depth_lead_96h` | `double precision` |  |
| 633 | `hourly_snow_depth_lead_168h` | `double precision` |  |
| 634 | `hourly_dew_point_2m_lead_1h` | `double precision` |  |
| 635 | `hourly_dew_point_2m_lead_2h` | `double precision` |  |
| 636 | `hourly_dew_point_2m_lead_4h` | `double precision` |  |
| 637 | `hourly_dew_point_2m_lead_8h` | `double precision` |  |
| 638 | `hourly_dew_point_2m_lead_16h` | `double precision` |  |
| 639 | `hourly_dew_point_2m_lead_32h` | `double precision` |  |
| 640 | `hourly_dew_point_2m_lead_64h` | `double precision` |  |
| 641 | `hourly_dew_point_2m_lead_96h` | `double precision` |  |
| 642 | `hourly_dew_point_2m_lead_168h` | `double precision` |  |
| 643 | `hourly_relative_humidity_2m_lead_1h` | `double precision` |  |
| 644 | `hourly_relative_humidity_2m_lead_2h` | `double precision` |  |
| 645 | `hourly_relative_humidity_2m_lead_4h` | `double precision` |  |
| 646 | `hourly_relative_humidity_2m_lead_8h` | `double precision` |  |
| 647 | `hourly_relative_humidity_2m_lead_16h` | `double precision` |  |
| 648 | `hourly_relative_humidity_2m_lead_32h` | `double precision` |  |
| 649 | `hourly_relative_humidity_2m_lead_64h` | `double precision` |  |
| 650 | `hourly_relative_humidity_2m_lead_96h` | `double precision` |  |
| 651 | `hourly_relative_humidity_2m_lead_168h` | `double precision` |  |
| 652 | `hourly_weather_code_lead_1h` | `integer` |  |
| 653 | `hourly_weather_code_lead_2h` | `integer` |  |
| 654 | `hourly_weather_code_lead_4h` | `integer` |  |
| 655 | `hourly_weather_code_lead_8h` | `integer` |  |
| 656 | `hourly_weather_code_lead_16h` | `integer` |  |
| 657 | `hourly_weather_code_lead_32h` | `integer` |  |
| 658 | `hourly_weather_code_lead_64h` | `integer` |  |
| 659 | `hourly_weather_code_lead_96h` | `integer` |  |
| 660 | `hourly_weather_code_lead_168h` | `integer` |  |
| 661 | `hourly_cloud_cover_lead_1h` | `double precision` |  |
| 662 | `hourly_cloud_cover_lead_2h` | `double precision` |  |
| 663 | `hourly_cloud_cover_lead_4h` | `double precision` |  |
| 664 | `hourly_cloud_cover_lead_8h` | `double precision` |  |
| 665 | `hourly_cloud_cover_lead_16h` | `double precision` |  |
| 666 | `hourly_cloud_cover_lead_32h` | `double precision` |  |
| 667 | `hourly_cloud_cover_lead_64h` | `double precision` |  |
| 668 | `hourly_cloud_cover_lead_96h` | `double precision` |  |
| 669 | `hourly_cloud_cover_lead_168h` | `double precision` |  |
| 670 | `hourly_wind_speed_10m_lead_1h` | `double precision` |  |
| 671 | `hourly_wind_speed_10m_lead_2h` | `double precision` |  |
| 672 | `hourly_wind_speed_10m_lead_4h` | `double precision` |  |
| 673 | `hourly_wind_speed_10m_lead_8h` | `double precision` |  |
| 674 | `hourly_wind_speed_10m_lead_16h` | `double precision` |  |
| 675 | `hourly_wind_speed_10m_lead_32h` | `double precision` |  |
| 676 | `hourly_wind_speed_10m_lead_64h` | `double precision` |  |
| 677 | `hourly_wind_speed_10m_lead_96h` | `double precision` |  |
| 678 | `hourly_wind_speed_10m_lead_168h` | `double precision` |  |
| 679 | `hourly_soil_temperature_0_to_7cm_lead_1h` | `double precision` |  |
| 680 | `hourly_soil_temperature_0_to_7cm_lead_2h` | `double precision` |  |
| 681 | `hourly_soil_temperature_0_to_7cm_lead_4h` | `double precision` |  |
| 682 | `hourly_soil_temperature_0_to_7cm_lead_8h` | `double precision` |  |
| 683 | `hourly_soil_temperature_0_to_7cm_lead_16h` | `double precision` |  |
| 684 | `hourly_soil_temperature_0_to_7cm_lead_32h` | `double precision` |  |
| 685 | `hourly_soil_temperature_0_to_7cm_lead_64h` | `double precision` |  |
| 686 | `hourly_soil_temperature_0_to_7cm_lead_96h` | `double precision` |  |
| 687 | `hourly_soil_temperature_0_to_7cm_lead_168h` | `double precision` |  |
| 688 | `hourly_soil_moisture_0_to_7cm_lead_1h` | `double precision` |  |
| 689 | `hourly_soil_moisture_0_to_7cm_lead_2h` | `double precision` |  |
| 690 | `hourly_soil_moisture_0_to_7cm_lead_4h` | `double precision` |  |
| 691 | `hourly_soil_moisture_0_to_7cm_lead_8h` | `double precision` |  |
| 692 | `hourly_soil_moisture_0_to_7cm_lead_16h` | `double precision` |  |
| 693 | `hourly_soil_moisture_0_to_7cm_lead_32h` | `double precision` |  |
| 694 | `hourly_soil_moisture_0_to_7cm_lead_64h` | `double precision` |  |
| 695 | `hourly_soil_moisture_0_to_7cm_lead_96h` | `double precision` |  |
| 696 | `hourly_soil_moisture_0_to_7cm_lead_168h` | `double precision` |  |
| 697 | `hourly_soil_moisture_7_to_28cm_lead_1h` | `double precision` |  |
| 698 | `hourly_soil_moisture_7_to_28cm_lead_2h` | `double precision` |  |
| 699 | `hourly_soil_moisture_7_to_28cm_lead_4h` | `double precision` |  |
| 700 | `hourly_soil_moisture_7_to_28cm_lead_8h` | `double precision` |  |
| 701 | `hourly_soil_moisture_7_to_28cm_lead_16h` | `double precision` |  |
| 702 | `hourly_soil_moisture_7_to_28cm_lead_32h` | `double precision` |  |
| 703 | `hourly_soil_moisture_7_to_28cm_lead_64h` | `double precision` |  |
| 704 | `hourly_soil_moisture_7_to_28cm_lead_96h` | `double precision` |  |
| 705 | `hourly_soil_moisture_7_to_28cm_lead_168h` | `double precision` |  |
| 706 | `hourly_soil_temperature_7_to_28cm_lead_1h` | `double precision` |  |
| 707 | `hourly_soil_temperature_7_to_28cm_lead_2h` | `double precision` |  |
| 708 | `hourly_soil_temperature_7_to_28cm_lead_4h` | `double precision` |  |
| 709 | `hourly_soil_temperature_7_to_28cm_lead_8h` | `double precision` |  |
| 710 | `hourly_soil_temperature_7_to_28cm_lead_16h` | `double precision` |  |
| 711 | `hourly_soil_temperature_7_to_28cm_lead_32h` | `double precision` |  |
| 712 | `hourly_soil_temperature_7_to_28cm_lead_64h` | `double precision` |  |
| 713 | `hourly_soil_temperature_7_to_28cm_lead_96h` | `double precision` |  |
| 714 | `hourly_soil_temperature_7_to_28cm_lead_168h` | `double precision` |  |
| 715 | `hourly_soil_moisture_28_to_100cm_lead_1h` | `double precision` |  |
| 716 | `hourly_soil_moisture_28_to_100cm_lead_2h` | `double precision` |  |
| 717 | `hourly_soil_moisture_28_to_100cm_lead_4h` | `double precision` |  |
| 718 | `hourly_soil_moisture_28_to_100cm_lead_8h` | `double precision` |  |
| 719 | `hourly_soil_moisture_28_to_100cm_lead_16h` | `double precision` |  |
| 720 | `hourly_soil_moisture_28_to_100cm_lead_32h` | `double precision` |  |
| 721 | `hourly_soil_moisture_28_to_100cm_lead_64h` | `double precision` |  |
| 722 | `hourly_soil_moisture_28_to_100cm_lead_96h` | `double precision` |  |
| 723 | `hourly_soil_moisture_28_to_100cm_lead_168h` | `double precision` |  |
| 724 | `hourly_soil_moisture_100_to_255cm_lead_1h` | `double precision` |  |
| 725 | `hourly_soil_moisture_100_to_255cm_lead_2h` | `double precision` |  |
| 726 | `hourly_soil_moisture_100_to_255cm_lead_4h` | `double precision` |  |
| 727 | `hourly_soil_moisture_100_to_255cm_lead_8h` | `double precision` |  |
| 728 | `hourly_soil_moisture_100_to_255cm_lead_16h` | `double precision` |  |
| 729 | `hourly_soil_moisture_100_to_255cm_lead_32h` | `double precision` |  |
| 730 | `hourly_soil_moisture_100_to_255cm_lead_64h` | `double precision` |  |
| 731 | `hourly_soil_moisture_100_to_255cm_lead_96h` | `double precision` |  |
| 732 | `hourly_soil_moisture_100_to_255cm_lead_168h` | `double precision` |  |
| 733 | `hourly_soil_temperature_28_to_100cm_lead_1h` | `double precision` |  |
| 734 | `hourly_soil_temperature_28_to_100cm_lead_2h` | `double precision` |  |
| 735 | `hourly_soil_temperature_28_to_100cm_lead_4h` | `double precision` |  |
| 736 | `hourly_soil_temperature_28_to_100cm_lead_8h` | `double precision` |  |
| 737 | `hourly_soil_temperature_28_to_100cm_lead_16h` | `double precision` |  |
| 738 | `hourly_soil_temperature_28_to_100cm_lead_32h` | `double precision` |  |
| 739 | `hourly_soil_temperature_28_to_100cm_lead_64h` | `double precision` |  |
| 740 | `hourly_soil_temperature_28_to_100cm_lead_96h` | `double precision` |  |
| 741 | `hourly_soil_temperature_28_to_100cm_lead_168h` | `double precision` |  |
| 742 | `hourly_soil_temperature_100_to_255cm_lead_1h` | `double precision` |  |
| 743 | `hourly_soil_temperature_100_to_255cm_lead_2h` | `double precision` |  |
| 744 | `hourly_soil_temperature_100_to_255cm_lead_4h` | `double precision` |  |
| 745 | `hourly_soil_temperature_100_to_255cm_lead_8h` | `double precision` |  |
| 746 | `hourly_soil_temperature_100_to_255cm_lead_16h` | `double precision` |  |
| 747 | `hourly_soil_temperature_100_to_255cm_lead_32h` | `double precision` |  |
| 748 | `hourly_soil_temperature_100_to_255cm_lead_64h` | `double precision` |  |
| 749 | `hourly_soil_temperature_100_to_255cm_lead_96h` | `double precision` |  |
| 750 | `hourly_soil_temperature_100_to_255cm_lead_168h` | `double precision` |  |
| 751 | `new_unplanned_outage_start_next_0_1h` | `boolean` |  |
| 752 | `new_unplanned_outage_start_next_1_2h` | `boolean` |  |
| 753 | `new_unplanned_outage_start_next_2_4h` | `boolean` |  |
| 754 | `new_unplanned_outage_start_next_4_8h` | `boolean` |  |
| 755 | `new_unplanned_outage_start_next_8_16h` | `boolean` |  |
| 756 | `new_unplanned_outage_start_next_16_32h` | `boolean` |  |
| 757 | `new_unplanned_outage_start_next_32_64h` | `boolean` |  |
| 758 | `new_unplanned_outage_start_next_64_96h` | `boolean` |  |
| 759 | `new_unplanned_outage_start_next_96_168h` | `boolean` |  |
| 760 | `unplanned_outage_active_next_0_1h` | `boolean` |  |
| 761 | `unplanned_outage_active_next_1_2h` | `boolean` |  |
| 762 | `unplanned_outage_active_next_2_4h` | `boolean` |  |
| 763 | `unplanned_outage_active_next_4_8h` | `boolean` |  |
| 764 | `unplanned_outage_active_next_8_16h` | `boolean` |  |
| 765 | `unplanned_outage_active_next_16_32h` | `boolean` |  |
| 766 | `unplanned_outage_active_next_32_64h` | `boolean` |  |
| 767 | `unplanned_outage_active_next_64_96h` | `boolean` |  |
| 768 | `unplanned_outage_active_next_96_168h` | `boolean` |  |

### Definition

```sql
WITH outage_event_flags AS NOT MATERIALIZED (
         WITH predecessor_states AS NOT MATERIALIZED (
                 SELECT t.resource_eic,
                    t."timestamp",
                    t.is_history_warmup_hour,
                    t.is_observed_study_hour,
                    COALESCE(t.unplanned_outage, false) AS unplanned_outage_active,
                    lag(t."timestamp") OVER w AS predecessor_timestamp,
                    lag(COALESCE(t.unplanned_outage, false)) OVER w AS predecessor_unplanned_outage_active
                   FROM analytics.timeseries t
                  WINDOW w AS (PARTITION BY t.resource_eic ORDER BY t."timestamp")
                )
         SELECT predecessor_states.resource_eic,
            predecessor_states."timestamp",
            predecessor_states.is_history_warmup_hour OR predecessor_states.is_observed_study_hour AS is_outage_history_hour,
            predecessor_states.unplanned_outage_active,
            predecessor_states.unplanned_outage_active AND predecessor_states.predecessor_timestamp = (predecessor_states."timestamp" - '01:00:00'::interval) AND predecessor_states.predecessor_unplanned_outage_active IS FALSE AS new_unplanned_outage_start,
            NOT predecessor_states.unplanned_outage_active AND predecessor_states.predecessor_timestamp = (predecessor_states."timestamp" - '01:00:00'::interval) AND predecessor_states.predecessor_unplanned_outage_active IS TRUE AS new_unplanned_outage_end
           FROM predecessor_states
        ), outage_history_windows AS NOT MATERIALIZED (
         SELECT outage_event_flags.resource_eic,
            outage_event_flags."timestamp",
            outage_event_flags.new_unplanned_outage_start,
            outage_event_flags.new_unplanned_outage_end,
            max(outage_event_flags."timestamp") FILTER (WHERE outage_event_flags.new_unplanned_outage_start AND outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN UNBOUNDED PRECEDING AND '01:00:00'::interval PRECEDING) AS last_unplanned_outage_start_timestamp,
            max(outage_event_flags."timestamp") FILTER (WHERE outage_event_flags.new_unplanned_outage_end AND outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN UNBOUNDED PRECEDING AND '01:00:00'::interval PRECEDING) AS last_unplanned_outage_end_timestamp,
            sum(
                CASE
                    WHEN outage_event_flags.new_unplanned_outage_start THEN 1
                    ELSE 0
                END) FILTER (WHERE outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN '720:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_starts_prev_30d,
            sum(
                CASE
                    WHEN outage_event_flags.new_unplanned_outage_start THEN 1
                    ELSE 0
                END) FILTER (WHERE outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN '2160:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_starts_prev_90d,
            sum(
                CASE
                    WHEN outage_event_flags.new_unplanned_outage_start THEN 1
                    ELSE 0
                END) FILTER (WHERE outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN '8760:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_starts_prev_365d,
            avg(
                CASE
                    WHEN outage_event_flags.unplanned_outage_active THEN 1.0::double precision
                    ELSE 0.0::double precision
                END) FILTER (WHERE outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN '720:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_ratio_prev_30d,
            avg(
                CASE
                    WHEN outage_event_flags.unplanned_outage_active THEN 1.0::double precision
                    ELSE 0.0::double precision
                END) FILTER (WHERE outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN '2160:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_ratio_prev_90d,
            avg(
                CASE
                    WHEN outage_event_flags.unplanned_outage_active THEN 1.0::double precision
                    ELSE 0.0::double precision
                END) FILTER (WHERE outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN '8760:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_ratio_prev_365d,
            count(*) FILTER (WHERE outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN '720:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS outage_history_observed_hours_prev_30d,
            count(*) FILTER (WHERE outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN '2160:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS outage_history_observed_hours_prev_90d,
            count(*) FILTER (WHERE outage_event_flags.is_outage_history_hour) OVER (w RANGE BETWEEN '8760:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS outage_history_observed_hours_prev_365d
           FROM outage_event_flags
          WINDOW w AS (PARTITION BY outage_event_flags.resource_eic ORDER BY outage_event_flags."timestamp")
        ), outage_history_features AS NOT MATERIALIZED (
         SELECT outage_history_windows.resource_eic,
            outage_history_windows."timestamp",
            outage_history_windows.new_unplanned_outage_start,
            outage_history_windows.new_unplanned_outage_end,
            EXTRACT(epoch FROM outage_history_windows."timestamp" - outage_history_windows.last_unplanned_outage_start_timestamp)::double precision / 3600.0::double precision AS hours_since_last_unplanned_outage_start,
            EXTRACT(epoch FROM outage_history_windows."timestamp" - outage_history_windows.last_unplanned_outage_end_timestamp)::double precision / 3600.0::double precision AS hours_since_last_unplanned_outage_end,
            outage_history_windows.last_unplanned_outage_start_timestamp IS NOT NULL AS has_observed_prior_unplanned_outage_start,
            outage_history_windows.last_unplanned_outage_end_timestamp IS NOT NULL AS has_observed_prior_unplanned_outage_end,
            outage_history_windows.unplanned_outage_starts_prev_30d,
            outage_history_windows.unplanned_outage_starts_prev_90d,
            outage_history_windows.unplanned_outage_starts_prev_365d,
            outage_history_windows.unplanned_outage_ratio_prev_30d,
            outage_history_windows.unplanned_outage_ratio_prev_90d,
            outage_history_windows.unplanned_outage_ratio_prev_365d,
            outage_history_windows.outage_history_observed_hours_prev_30d,
            outage_history_windows.outage_history_observed_hours_prev_90d,
            outage_history_windows.outage_history_observed_hours_prev_365d,
            outage_history_windows.outage_history_observed_hours_prev_365d = 8760 AS outage_history_365d_complete
           FROM outage_history_windows
        ), historical_features AS NOT MATERIALIZED (
         WITH station_water_hourly AS MATERIALIZED (
                 SELECT t.nearest_station_number,
                    t."timestamp",
                    max(t.pegel_wert::double precision) AS pegel_wert
                   FROM analytics.timeseries t
                  WHERE t.nearest_station_number IS NOT NULL AND t.pegel_wert IS NOT NULL
                  GROUP BY t.nearest_station_number, t."timestamp"
                ), station_water_causal_stats AS MATERIALIZED (
                 SELECT station_water_hourly.nearest_station_number,
                    station_water_hourly."timestamp",
                    avg(station_water_hourly.pegel_wert) OVER station_history AS causal_mean,
                    stddev_samp(station_water_hourly.pegel_wert) OVER station_history AS causal_stddev
                   FROM station_water_hourly
                  WINDOW station_history AS (PARTITION BY station_water_hourly.nearest_station_number ORDER BY station_water_hourly."timestamp" RANGE BETWEEN UNBOUNDED PRECEDING AND '01:00:00'::interval PRECEDING)
                ), base AS NOT MATERIALIZED (
                 SELECT t.resource_eic,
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
                    (t.pegel_wert::double precision - station_water.causal_mean) / NULLIF(station_water.causal_stddev, 0.0::double precision) AS pegel_wert_station_causal_zscore,
                    t.smard_generation_mw,
                    t.smard_generation_row_count,
                    t.smard_block_count,
                    t.smard_generation_quarter_count,
                    t.smard_generation_available,
                    t.nominal_power_mw,
                    t.nominal_power_mw_missing,
                        CASE
                            WHEN t.commissioned_on IS NULL OR t."timestamp" < (t.commissioned_on::timestamp without time zone AT TIME ZONE 'Europe/Berlin'::text) THEN NULL::double precision
                            ELSE EXTRACT(epoch FROM t."timestamp" - (t.commissioned_on::timestamp without time zone AT TIME ZONE 'Europe/Berlin'::text))::double precision / 31557600.0::double precision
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
                    t.day_ahead_residual_load_forecast_mw / NULLIF(t.day_ahead_load_total_forecast_mw, 0.0::double precision) AS day_ahead_residual_load_share,
                    t.week_ahead_load_forecast_min_mw,
                    t.week_ahead_load_forecast_max_mw,
                    t.week_ahead_load_forecast_midpoint_mw,
                    t.day_ahead_price_eur_mwh,
                    t.rebap_preis,
                    t.nrv_saldo_mw
                   FROM analytics.timeseries t
                     LEFT JOIN station_water_causal_stats station_water ON station_water.nearest_station_number::text = t.nearest_station_number::text AND station_water."timestamp" = t."timestamp"
                ), features AS NOT MATERIALIZED (
                 SELECT base.resource_eic,
                    base.unplanned_outage,
                    base.is_history_warmup_hour,
                    base.is_observed_study_hour,
                    base.outage_event_active,
                    base.outage_business_type,
                    base.outage_nominal_power_mw,
                    base.outage_available_power_mw,
                    base.outage_capacity_consistent,
                    base.outage_unavailable_power_mw,
                    base.outage_available_power_percent,
                    base.lat,
                    base.lon,
                    base.nearest_station_number,
                    base.psr_type,
                    base."timestamp",
                    base.pegel_wert,
                    base.pegel_wert_station_causal_zscore,
                    base.smard_generation_mw,
                    base.smard_generation_row_count,
                    base.smard_block_count,
                    base.smard_generation_quarter_count,
                    base.smard_generation_available,
                    base.nominal_power_mw,
                    base.nominal_power_mw_missing,
                    base.asset_age_years,
                    base.commissioned_on_missing,
                    base.state,
                    base.distance_to_station_km,
                    base.is_holiday,
                    base.hourly_temperature_2m,
                    base.hourly_et0_fao_evapotranspiration,
                    base.hourly_rain,
                    base.hourly_snowfall,
                    base.hourly_snow_depth,
                    base.hourly_dew_point_2m,
                    base.hourly_relative_humidity_2m,
                    base.hourly_weather_code,
                    base.hourly_cloud_cover,
                    base.hourly_wind_speed_10m,
                    base.hourly_soil_temperature_0_to_7cm,
                    base.hourly_soil_moisture_0_to_7cm,
                    base.hourly_soil_moisture_7_to_28cm,
                    base.hourly_soil_temperature_7_to_28cm,
                    base.hourly_soil_moisture_28_to_100cm,
                    base.hourly_soil_moisture_100_to_255cm,
                    base.hourly_soil_temperature_28_to_100cm,
                    base.hourly_soil_temperature_100_to_255cm,
                    base.daily_weather_code,
                    base.daily_temperature_2m_mean,
                    base.daily_temperature_2m_max,
                    base.daily_temperature_2m_min,
                    base.daily_sunshine_duration,
                    base.daily_sunrise,
                    base.daily_sunset,
                    base.daily_precipitation_sum,
                    base.daily_rain_sum,
                    base.daily_snowfall_sum,
                    base.daily_shortwave_radiation_sum,
                    base.daily_et0_fao_evapotranspiration,
                    base.daily_wind_speed_10m_max,
                    base.actual_generation_biomass,
                    base.actual_generation_brown_coal,
                    base.actual_generation_coal_gas,
                    base.actual_generation_gas,
                    base.actual_generation_hard_coal,
                    base.actual_generation_oil,
                    base.actual_generation_geothermal,
                    base.actual_generation_hydro_pumped_storage,
                    base.actual_generation_hydro_run_of_river,
                    base.actual_generation_hydro_reservoir,
                    base.actual_generation_nuclear,
                    base.actual_generation_solar,
                    base.actual_generation_waste,
                    base.actual_generation_wind_offshore,
                    base.actual_generation_wind_onshore,
                    base.actual_generation_other,
                    base.actual_generation_other_renewable,
                    base.day_ahead_load_total_forecast_mw,
                    base.day_ahead_solar_generation_forecast_mw,
                    base.day_ahead_wind_offshore_generation_forecast_mw,
                    base.day_ahead_wind_onshore_generation_forecast_mw,
                    base.day_ahead_residual_load_forecast_mw,
                    base.day_ahead_residual_load_share,
                    base.week_ahead_load_forecast_min_mw,
                    base.week_ahead_load_forecast_max_mw,
                    base.week_ahead_load_forecast_midpoint_mw,
                    base.day_ahead_price_eur_mwh,
                    base.rebap_preis,
                    base.nrv_saldo_mw,
                    EXTRACT(hour FROM base."timestamp")::integer AS step_of_day,
                    EXTRACT(dow FROM base."timestamp")::integer AS day_of_week,
                    EXTRACT(doy FROM base."timestamp")::integer AS day_of_year,
                    EXTRACT(week FROM base."timestamp")::integer AS week_of_year,
                    EXTRACT(month FROM base."timestamp")::integer AS month_of_year,
                    EXTRACT(quarter FROM base."timestamp")::integer AS quarter_of_year,
                        CASE
                            WHEN EXTRACT(dow FROM base."timestamp") = ANY (ARRAY[0::numeric, 6::numeric]) THEN 1
                            ELSE 0
                        END AS is_weekend,
                        CASE
                            WHEN EXTRACT(month FROM base."timestamp") = ANY (ARRAY[12::numeric, 1::numeric, 2::numeric]) THEN 1
                            ELSE 0
                        END AS is_winter,
                        CASE
                            WHEN EXTRACT(month FROM base."timestamp") = ANY (ARRAY[6::numeric, 7::numeric, 8::numeric]) THEN 1
                            ELSE 0
                        END AS is_summer,
                    sin(2::double precision * pi() * EXTRACT(hour FROM base."timestamp")::double precision / 24.0::double precision) AS hour_sin,
                    cos(2::double precision * pi() * EXTRACT(hour FROM base."timestamp")::double precision / 24.0::double precision) AS hour_cos,
                    sin(2::double precision * pi() * EXTRACT(dow FROM base."timestamp")::double precision / 7.0::double precision) AS dow_sin,
                    cos(2::double precision * pi() * EXTRACT(dow FROM base."timestamp")::double precision / 7.0::double precision) AS dow_cos,
                    sin(2::double precision * pi() * EXTRACT(doy FROM base."timestamp")::double precision / 365.25::double precision) AS doy_sin,
                    cos(2::double precision * pi() * EXTRACT(doy FROM base."timestamp")::double precision / 365.25::double precision) AS doy_cos,
                    sin(2::double precision * pi() * EXTRACT(month FROM base."timestamp")::double precision / 12.0::double precision) AS month_sin,
                    cos(2::double precision * pi() * EXTRACT(month FROM base."timestamp")::double precision / 12.0::double precision) AS month_cos,
                    lag(base.pegel_wert, 1) OVER w AS pegel_wert_lag_1h,
                    lag(base.pegel_wert, 24) OVER w AS pegel_wert_lag_24h,
                    lag(base.pegel_wert, 168) OVER w AS pegel_wert_lag_7d,
                    avg(base.pegel_wert) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_avg_24h,
                    min(base.pegel_wert) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_min_24h,
                    max(base.pegel_wert) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_max_24h,
                    avg(base.pegel_wert) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_avg_7d,
                    stddev_samp(base.pegel_wert) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_stddev_24h,
                    stddev_samp(base.pegel_wert) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_stddev_7d,
                    base.pegel_wert - lag(base.pegel_wert, 1) OVER w AS pegel_wert_delta_1h,
                    base.pegel_wert - lag(base.pegel_wert, 24) OVER w AS pegel_wert_delta_24h,
                    base.pegel_wert - lag(base.pegel_wert, 72) OVER w AS pegel_wert_delta_72h,
                    lag(base.smard_generation_mw, 1) OVER w AS smard_generation_mw_lag_1h,
                    lag(base.smard_generation_mw, 24) OVER w AS smard_generation_mw_lag_24h,
                    lag(base.smard_generation_mw, 168) OVER w AS smard_generation_mw_lag_7d,
                    avg(base.smard_generation_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS smard_generation_mw_avg_prev_24h,
                    avg(base.smard_generation_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS smard_generation_mw_avg_prev_7d,
                    min(base.smard_generation_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS smard_generation_mw_min_prev_24h,
                    max(base.smard_generation_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS smard_generation_mw_max_prev_24h,
                    stddev_samp(base.smard_generation_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS smard_generation_mw_stddev_prev_24h,
                    base.smard_generation_mw - lag(base.smard_generation_mw, 1) OVER w AS smard_generation_mw_delta_prev_1h,
                    count(*) FILTER (WHERE base.smard_generation_available IS TRUE AND base.smard_generation_mw IS NOT NULL) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS smard_observed_hours_prev_24h,
                    count(*) FILTER (WHERE base.smard_generation_available IS TRUE AND base.smard_generation_mw IS NOT NULL) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS smard_observed_hours_prev_168h,
                    lag(base.hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_lag_1h,
                    lag(base.hourly_temperature_2m, 24) OVER w AS hourly_temperature_2m_lag_24h,
                    lag(base.hourly_temperature_2m, 168) OVER w AS hourly_temperature_2m_lag_7d,
                    avg(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_avg_24h,
                    min(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_min_24h,
                    max(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_max_24h,
                    avg(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_avg_7d,
                    stddev_samp(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_stddev_24h,
                    stddev_samp(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_stddev_7d,
                    base.hourly_temperature_2m - lag(base.hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_delta_1h,
                    base.hourly_temperature_2m - lag(base.hourly_temperature_2m, 24) OVER w AS hourly_temperature_2m_delta_24h,
                    lag(base.hourly_dew_point_2m, 1) OVER w AS hourly_dew_point_2m_lag_1h,
                    lag(base.hourly_dew_point_2m, 24) OVER w AS hourly_dew_point_2m_lag_24h,
                    lag(base.hourly_dew_point_2m, 168) OVER w AS hourly_dew_point_2m_lag_7d,
                    avg(base.hourly_dew_point_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_dew_point_2m_avg_24h,
                    min(base.hourly_dew_point_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_dew_point_2m_min_24h,
                    max(base.hourly_dew_point_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_dew_point_2m_max_24h,
                    avg(base.hourly_dew_point_2m) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_dew_point_2m_avg_7d,
                    lag(base.hourly_relative_humidity_2m, 1) OVER w AS hourly_relative_humidity_2m_lag_1h,
                    lag(base.hourly_relative_humidity_2m, 24) OVER w AS hourly_relative_humidity_2m_lag_24h,
                    avg(base.hourly_relative_humidity_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_relative_humidity_2m_avg_24h,
                    min(base.hourly_relative_humidity_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_relative_humidity_2m_min_24h,
                    max(base.hourly_relative_humidity_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_relative_humidity_2m_max_24h,
                    avg(base.hourly_relative_humidity_2m) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_relative_humidity_2m_avg_7d,
                    lag(base.hourly_weather_code, 1) OVER w AS hourly_weather_code_lag_1h,
                    lag(base.hourly_weather_code, 24) OVER w AS hourly_weather_code_lag_24h,
                        CASE
                            WHEN base.hourly_weather_code IS NULL OR lag(base.hourly_weather_code, 1) OVER w IS NULL THEN NULL::integer
                            WHEN base.hourly_weather_code <> lag(base.hourly_weather_code, 1) OVER w THEN 1
                            ELSE 0
                        END AS hourly_weather_code_changed_1h,
                    lag(base.hourly_et0_fao_evapotranspiration, 1) OVER w AS hourly_et0_fao_evapotranspiration_lag_1h,
                    lag(base.hourly_et0_fao_evapotranspiration, 24) OVER w AS hourly_et0_fao_evapotranspiration_lag_24h,
                    avg(base.hourly_et0_fao_evapotranspiration) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_et0_fao_evapotranspiration_avg_24h,
                    min(base.hourly_et0_fao_evapotranspiration) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_et0_fao_evapotranspiration_min_24h,
                    max(base.hourly_et0_fao_evapotranspiration) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_et0_fao_evapotranspiration_max_24h,
                    avg(base.hourly_et0_fao_evapotranspiration) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_et0_fao_evapotranspiration_avg_7d,
                    lag(base.hourly_rain, 1) OVER w AS hourly_rain_lag_1h,
                    lag(base.hourly_rain, 24) OVER w AS hourly_rain_lag_24h,
                    avg(base.hourly_rain) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_avg_24h,
                    min(base.hourly_rain) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_min_24h,
                    max(base.hourly_rain) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_max_24h,
                    sum(base.hourly_rain) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_sum_24h,
                    avg(base.hourly_rain) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_avg_7d,
                    sum(base.hourly_rain) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_sum_7d,
                    lag(base.hourly_snowfall, 1) OVER w AS hourly_snowfall_lag_1h,
                    lag(base.hourly_snowfall, 24) OVER w AS hourly_snowfall_lag_24h,
                    avg(base.hourly_snowfall) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snowfall_avg_24h,
                    min(base.hourly_snowfall) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snowfall_min_24h,
                    max(base.hourly_snowfall) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snowfall_max_24h,
                    sum(base.hourly_snowfall) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snowfall_sum_24h,
                    avg(base.hourly_snowfall) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snowfall_avg_7d,
                    sum(base.hourly_snowfall) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snowfall_sum_7d,
                    lag(base.hourly_snow_depth, 1) OVER w AS hourly_snow_depth_lag_1h,
                    lag(base.hourly_snow_depth, 24) OVER w AS hourly_snow_depth_lag_24h,
                    avg(base.hourly_snow_depth) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snow_depth_avg_24h,
                    min(base.hourly_snow_depth) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snow_depth_min_24h,
                    max(base.hourly_snow_depth) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snow_depth_max_24h,
                    avg(base.hourly_snow_depth) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_snow_depth_avg_7d,
                    lag(base.hourly_cloud_cover, 1) OVER w AS hourly_cloud_cover_lag_1h,
                    lag(base.hourly_cloud_cover, 24) OVER w AS hourly_cloud_cover_lag_24h,
                    avg(base.hourly_cloud_cover) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_cloud_cover_avg_24h,
                    min(base.hourly_cloud_cover) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_cloud_cover_min_24h,
                    max(base.hourly_cloud_cover) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_cloud_cover_max_24h,
                    avg(base.hourly_cloud_cover) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_cloud_cover_avg_7d,
                    lag(base.hourly_wind_speed_10m, 1) OVER w AS hourly_wind_speed_10m_lag_1h,
                    lag(base.hourly_wind_speed_10m, 24) OVER w AS hourly_wind_speed_10m_lag_24h,
                    avg(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_wind_speed_10m_avg_24h,
                    min(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_wind_speed_10m_min_24h,
                    max(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_wind_speed_10m_max_24h,
                    avg(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_wind_speed_10m_avg_7d,
                    lag(base.hourly_soil_temperature_0_to_7cm, 1) OVER w AS hourly_soil_temperature_0_to_7cm_lag_1h,
                    lag(base.hourly_soil_temperature_0_to_7cm, 24) OVER w AS hourly_soil_temperature_0_to_7cm_lag_24h,
                    avg(base.hourly_soil_temperature_0_to_7cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_0_to_7cm_avg_24h,
                    min(base.hourly_soil_temperature_0_to_7cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_0_to_7cm_min_24h,
                    max(base.hourly_soil_temperature_0_to_7cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_0_to_7cm_max_24h,
                    avg(base.hourly_soil_temperature_0_to_7cm) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_0_to_7cm_avg_7d,
                    lag(base.hourly_soil_temperature_7_to_28cm, 1) OVER w AS hourly_soil_temperature_7_to_28cm_lag_1h,
                    lag(base.hourly_soil_temperature_7_to_28cm, 24) OVER w AS hourly_soil_temperature_7_to_28cm_lag_24h,
                    avg(base.hourly_soil_temperature_7_to_28cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_7_to_28cm_avg_24h,
                    min(base.hourly_soil_temperature_7_to_28cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_7_to_28cm_min_24h,
                    max(base.hourly_soil_temperature_7_to_28cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_7_to_28cm_max_24h,
                    avg(base.hourly_soil_temperature_7_to_28cm) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_7_to_28cm_avg_7d,
                    lag(base.hourly_soil_temperature_28_to_100cm, 1) OVER w AS hourly_soil_temperature_28_to_100cm_lag_1h,
                    lag(base.hourly_soil_temperature_28_to_100cm, 24) OVER w AS hourly_soil_temperature_28_to_100cm_lag_24h,
                    avg(base.hourly_soil_temperature_28_to_100cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_28_to_100cm_avg_24h,
                    min(base.hourly_soil_temperature_28_to_100cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_28_to_100cm_min_24h,
                    max(base.hourly_soil_temperature_28_to_100cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_28_to_100cm_max_24h,
                    avg(base.hourly_soil_temperature_28_to_100cm) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_28_to_100cm_avg_7d,
                    lag(base.hourly_soil_temperature_100_to_255cm, 1) OVER w AS hourly_soil_temperature_100_to_255cm_lag_1h,
                    lag(base.hourly_soil_temperature_100_to_255cm, 24) OVER w AS hourly_soil_temperature_100_to_255cm_lag_24h,
                    avg(base.hourly_soil_temperature_100_to_255cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_100_to_255cm_avg_24h,
                    min(base.hourly_soil_temperature_100_to_255cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_100_to_255cm_min_24h,
                    max(base.hourly_soil_temperature_100_to_255cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_100_to_255cm_max_24h,
                    avg(base.hourly_soil_temperature_100_to_255cm) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_temperature_100_to_255cm_avg_7d,
                    lag(base.hourly_soil_moisture_0_to_7cm, 1) OVER w AS hourly_soil_moisture_0_to_7cm_lag_1h,
                    lag(base.hourly_soil_moisture_0_to_7cm, 24) OVER w AS hourly_soil_moisture_0_to_7cm_lag_24h,
                    avg(base.hourly_soil_moisture_0_to_7cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_0_to_7cm_avg_24h,
                    min(base.hourly_soil_moisture_0_to_7cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_0_to_7cm_min_24h,
                    max(base.hourly_soil_moisture_0_to_7cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_0_to_7cm_max_24h,
                    avg(base.hourly_soil_moisture_0_to_7cm) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_0_to_7cm_avg_7d,
                    lag(base.hourly_soil_moisture_7_to_28cm, 1) OVER w AS hourly_soil_moisture_7_to_28cm_lag_1h,
                    lag(base.hourly_soil_moisture_7_to_28cm, 24) OVER w AS hourly_soil_moisture_7_to_28cm_lag_24h,
                    avg(base.hourly_soil_moisture_7_to_28cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_7_to_28cm_avg_24h,
                    min(base.hourly_soil_moisture_7_to_28cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_7_to_28cm_min_24h,
                    max(base.hourly_soil_moisture_7_to_28cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_7_to_28cm_max_24h,
                    avg(base.hourly_soil_moisture_7_to_28cm) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_7_to_28cm_avg_7d,
                    lag(base.hourly_soil_moisture_28_to_100cm, 1) OVER w AS hourly_soil_moisture_28_to_100cm_lag_1h,
                    lag(base.hourly_soil_moisture_28_to_100cm, 24) OVER w AS hourly_soil_moisture_28_to_100cm_lag_24h,
                    avg(base.hourly_soil_moisture_28_to_100cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_28_to_100cm_avg_24h,
                    min(base.hourly_soil_moisture_28_to_100cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_28_to_100cm_min_24h,
                    max(base.hourly_soil_moisture_28_to_100cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_28_to_100cm_max_24h,
                    avg(base.hourly_soil_moisture_28_to_100cm) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_28_to_100cm_avg_7d,
                    lag(base.hourly_soil_moisture_100_to_255cm, 1) OVER w AS hourly_soil_moisture_100_to_255cm_lag_1h,
                    lag(base.hourly_soil_moisture_100_to_255cm, 24) OVER w AS hourly_soil_moisture_100_to_255cm_lag_24h,
                    avg(base.hourly_soil_moisture_100_to_255cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_100_to_255cm_avg_24h,
                    min(base.hourly_soil_moisture_100_to_255cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_100_to_255cm_min_24h,
                    max(base.hourly_soil_moisture_100_to_255cm) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_100_to_255cm_max_24h,
                    avg(base.hourly_soil_moisture_100_to_255cm) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_soil_moisture_100_to_255cm_avg_7d,
                    lag(base.actual_generation_biomass, 1) OVER w AS actual_generation_biomass_lag_1h,
                    lag(base.actual_generation_biomass, 24) OVER w AS actual_generation_biomass_lag_24h,
                    lag(base.actual_generation_biomass, 168) OVER w AS actual_generation_biomass_lag_7d,
                    avg(base.actual_generation_biomass) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_biomass_avg_24h,
                    min(base.actual_generation_biomass) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_biomass_min_24h,
                    max(base.actual_generation_biomass) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_biomass_max_24h,
                    avg(base.actual_generation_biomass) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_biomass_avg_7d,
                    lag(base.actual_generation_brown_coal, 1) OVER w AS actual_generation_brown_coal_lag_1h,
                    lag(base.actual_generation_brown_coal, 24) OVER w AS actual_generation_brown_coal_lag_24h,
                    lag(base.actual_generation_brown_coal, 168) OVER w AS actual_generation_brown_coal_lag_7d,
                    avg(base.actual_generation_brown_coal) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_brown_coal_avg_24h,
                    min(base.actual_generation_brown_coal) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_brown_coal_min_24h,
                    max(base.actual_generation_brown_coal) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_brown_coal_max_24h,
                    avg(base.actual_generation_brown_coal) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_brown_coal_avg_7d,
                    lag(base.actual_generation_gas, 1) OVER w AS actual_generation_gas_lag_1h,
                    lag(base.actual_generation_gas, 24) OVER w AS actual_generation_gas_lag_24h,
                    lag(base.actual_generation_gas, 168) OVER w AS actual_generation_gas_lag_7d,
                    avg(base.actual_generation_gas) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_gas_avg_24h,
                    min(base.actual_generation_gas) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_gas_min_24h,
                    max(base.actual_generation_gas) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_gas_max_24h,
                    avg(base.actual_generation_gas) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_gas_avg_7d,
                    lag(base.actual_generation_hard_coal, 1) OVER w AS actual_generation_hard_coal_lag_1h,
                    lag(base.actual_generation_hard_coal, 24) OVER w AS actual_generation_hard_coal_lag_24h,
                    lag(base.actual_generation_hard_coal, 168) OVER w AS actual_generation_hard_coal_lag_7d,
                    avg(base.actual_generation_hard_coal) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hard_coal_avg_24h,
                    min(base.actual_generation_hard_coal) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hard_coal_min_24h,
                    max(base.actual_generation_hard_coal) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hard_coal_max_24h,
                    avg(base.actual_generation_hard_coal) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hard_coal_avg_7d,
                    lag(base.actual_generation_hydro_run_of_river, 1) OVER w AS actual_generation_hydro_run_of_river_lag_1h,
                    lag(base.actual_generation_hydro_run_of_river, 24) OVER w AS actual_generation_hydro_run_of_river_lag_24h,
                    lag(base.actual_generation_hydro_run_of_river, 168) OVER w AS actual_generation_hydro_run_of_river_lag_7d,
                    avg(base.actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_run_of_river_avg_24h,
                    min(base.actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_run_of_river_min_24h,
                    max(base.actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_run_of_river_max_24h,
                    avg(base.actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_run_of_river_avg_7d,
                    lag(base.actual_generation_hydro_reservoir, 1) OVER w AS actual_generation_hydro_reservoir_lag_1h,
                    lag(base.actual_generation_hydro_reservoir, 24) OVER w AS actual_generation_hydro_reservoir_lag_24h,
                    lag(base.actual_generation_hydro_reservoir, 168) OVER w AS actual_generation_hydro_reservoir_lag_7d,
                    avg(base.actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_reservoir_avg_24h,
                    min(base.actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_reservoir_min_24h,
                    max(base.actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_reservoir_max_24h,
                    avg(base.actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_reservoir_avg_7d,
                    lag(base.actual_generation_nuclear, 1) OVER w AS actual_generation_nuclear_lag_1h,
                    lag(base.actual_generation_nuclear, 24) OVER w AS actual_generation_nuclear_lag_24h,
                    lag(base.actual_generation_nuclear, 168) OVER w AS actual_generation_nuclear_lag_7d,
                    avg(base.actual_generation_nuclear) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_nuclear_avg_24h,
                    min(base.actual_generation_nuclear) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_nuclear_min_24h,
                    max(base.actual_generation_nuclear) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_nuclear_max_24h,
                    avg(base.actual_generation_nuclear) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_nuclear_avg_7d,
                    lag(base.actual_generation_solar, 1) OVER w AS actual_generation_solar_lag_1h,
                    lag(base.actual_generation_solar, 24) OVER w AS actual_generation_solar_lag_24h,
                    lag(base.actual_generation_solar, 168) OVER w AS actual_generation_solar_lag_7d,
                    avg(base.actual_generation_solar) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_solar_avg_24h,
                    min(base.actual_generation_solar) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_solar_min_24h,
                    max(base.actual_generation_solar) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_solar_max_24h,
                    avg(base.actual_generation_solar) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_solar_avg_7d,
                    lag(base.actual_generation_wind_offshore, 1) OVER w AS actual_generation_wind_offshore_lag_1h,
                    lag(base.actual_generation_wind_offshore, 24) OVER w AS actual_generation_wind_offshore_lag_24h,
                    lag(base.actual_generation_wind_offshore, 168) OVER w AS actual_generation_wind_offshore_lag_7d,
                    avg(base.actual_generation_wind_offshore) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_offshore_avg_24h,
                    min(base.actual_generation_wind_offshore) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_offshore_min_24h,
                    max(base.actual_generation_wind_offshore) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_offshore_max_24h,
                    avg(base.actual_generation_wind_offshore) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_offshore_avg_7d,
                    lag(base.actual_generation_wind_onshore, 1) OVER w AS actual_generation_wind_onshore_lag_1h,
                    lag(base.actual_generation_wind_onshore, 24) OVER w AS actual_generation_wind_onshore_lag_24h,
                    lag(base.actual_generation_wind_onshore, 168) OVER w AS actual_generation_wind_onshore_lag_7d,
                    avg(base.actual_generation_wind_onshore) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_onshore_avg_24h,
                    min(base.actual_generation_wind_onshore) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_onshore_min_24h,
                    max(base.actual_generation_wind_onshore) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_onshore_max_24h,
                    avg(base.actual_generation_wind_onshore) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_onshore_avg_7d,
                    lag(base.day_ahead_load_total_forecast_mw, 1) OVER w AS day_ahead_load_total_forecast_mw_lag_1h,
                    lag(base.day_ahead_load_total_forecast_mw, 24) OVER w AS day_ahead_load_total_forecast_mw_lag_24h,
                    lag(base.day_ahead_load_total_forecast_mw, 168) OVER w AS day_ahead_load_total_forecast_mw_lag_7d,
                    avg(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_load_total_forecast_mw_avg_24h,
                    min(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_load_total_forecast_mw_min_24h,
                    max(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_load_total_forecast_mw_max_24h,
                    avg(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_load_total_forecast_mw_avg_7d,
                    stddev_samp(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_load_total_forecast_mw_stddev_24h,
                    stddev_samp(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_load_total_forecast_mw_stddev_7d,
                    base.day_ahead_load_total_forecast_mw - lag(base.day_ahead_load_total_forecast_mw, 1) OVER w AS day_ahead_load_total_forecast_mw_delta_1h,
                    base.day_ahead_load_total_forecast_mw - lag(base.day_ahead_load_total_forecast_mw, 24) OVER w AS day_ahead_load_total_forecast_mw_delta_24h,
                    lag(base.day_ahead_solar_generation_forecast_mw, 1) OVER w AS day_ahead_solar_generation_forecast_mw_lag_1h,
                    lag(base.day_ahead_solar_generation_forecast_mw, 24) OVER w AS day_ahead_solar_generation_forecast_mw_lag_24h,
                    lag(base.day_ahead_solar_generation_forecast_mw, 168) OVER w AS day_ahead_solar_generation_forecast_mw_lag_7d,
                    avg(base.day_ahead_solar_generation_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_solar_generation_forecast_mw_avg_24h,
                    min(base.day_ahead_solar_generation_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_solar_generation_forecast_mw_min_24h,
                    max(base.day_ahead_solar_generation_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_solar_generation_forecast_mw_max_24h,
                    avg(base.day_ahead_solar_generation_forecast_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_solar_generation_forecast_mw_avg_7d,
                    base.day_ahead_solar_generation_forecast_mw - lag(base.day_ahead_solar_generation_forecast_mw, 1) OVER w AS day_ahead_solar_generation_forecast_mw_delta_1h,
                    base.day_ahead_solar_generation_forecast_mw - lag(base.day_ahead_solar_generation_forecast_mw, 24) OVER w AS day_ahead_solar_generation_forecast_mw_delta_24h,
                    lag(base.day_ahead_wind_offshore_generation_forecast_mw, 1) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_lag_1h,
                    lag(base.day_ahead_wind_offshore_generation_forecast_mw, 24) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_lag_24h,
                    lag(base.day_ahead_wind_offshore_generation_forecast_mw, 168) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_lag_7d,
                    avg(base.day_ahead_wind_offshore_generation_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_wind_offshore_generation_forecast_mw_avg_24h,
                    min(base.day_ahead_wind_offshore_generation_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_wind_offshore_generation_forecast_mw_min_24h,
                    max(base.day_ahead_wind_offshore_generation_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_wind_offshore_generation_forecast_mw_max_24h,
                    avg(base.day_ahead_wind_offshore_generation_forecast_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_wind_offshore_generation_forecast_mw_avg_7d,
                    base.day_ahead_wind_offshore_generation_forecast_mw - lag(base.day_ahead_wind_offshore_generation_forecast_mw, 1) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_delta_1h,
                    base.day_ahead_wind_offshore_generation_forecast_mw - lag(base.day_ahead_wind_offshore_generation_forecast_mw, 24) OVER w AS day_ahead_wind_offshore_generation_forecast_mw_delta_24h,
                    lag(base.day_ahead_wind_onshore_generation_forecast_mw, 1) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_lag_1h,
                    lag(base.day_ahead_wind_onshore_generation_forecast_mw, 24) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_lag_24h,
                    lag(base.day_ahead_wind_onshore_generation_forecast_mw, 168) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_lag_7d,
                    avg(base.day_ahead_wind_onshore_generation_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_wind_onshore_generation_forecast_mw_avg_24h,
                    min(base.day_ahead_wind_onshore_generation_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_wind_onshore_generation_forecast_mw_min_24h,
                    max(base.day_ahead_wind_onshore_generation_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_wind_onshore_generation_forecast_mw_max_24h,
                    avg(base.day_ahead_wind_onshore_generation_forecast_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_wind_onshore_generation_forecast_mw_avg_7d,
                    base.day_ahead_wind_onshore_generation_forecast_mw - lag(base.day_ahead_wind_onshore_generation_forecast_mw, 1) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_delta_1h,
                    base.day_ahead_wind_onshore_generation_forecast_mw - lag(base.day_ahead_wind_onshore_generation_forecast_mw, 24) OVER w AS day_ahead_wind_onshore_generation_forecast_mw_delta_24h,
                    lag(base.day_ahead_residual_load_forecast_mw, 1) OVER w AS day_ahead_residual_load_forecast_mw_lag_1h,
                    lag(base.day_ahead_residual_load_forecast_mw, 24) OVER w AS day_ahead_residual_load_forecast_mw_lag_24h,
                    lag(base.day_ahead_residual_load_forecast_mw, 168) OVER w AS day_ahead_residual_load_forecast_mw_lag_7d,
                    avg(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_residual_load_forecast_mw_avg_24h,
                    min(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_residual_load_forecast_mw_min_24h,
                    max(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_residual_load_forecast_mw_max_24h,
                    avg(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_residual_load_forecast_mw_avg_7d,
                    stddev_samp(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_residual_load_forecast_mw_stddev_24h,
                    stddev_samp(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_residual_load_forecast_mw_stddev_7d,
                    base.day_ahead_residual_load_forecast_mw - lag(base.day_ahead_residual_load_forecast_mw, 1) OVER w AS day_ahead_residual_load_forecast_mw_delta_1h,
                    base.day_ahead_residual_load_forecast_mw - lag(base.day_ahead_residual_load_forecast_mw, 24) OVER w AS day_ahead_residual_load_forecast_mw_delta_24h,
                    lag(base.week_ahead_load_forecast_midpoint_mw, 1) OVER w AS week_ahead_load_forecast_midpoint_mw_lag_1h,
                    lag(base.week_ahead_load_forecast_midpoint_mw, 24) OVER w AS week_ahead_load_forecast_midpoint_mw_lag_24h,
                    lag(base.week_ahead_load_forecast_midpoint_mw, 168) OVER w AS week_ahead_load_forecast_midpoint_mw_lag_7d,
                    avg(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS week_ahead_load_forecast_midpoint_mw_avg_24h,
                    min(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS week_ahead_load_forecast_midpoint_mw_min_24h,
                    max(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS week_ahead_load_forecast_midpoint_mw_max_24h,
                    avg(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS week_ahead_load_forecast_midpoint_mw_avg_7d,
                    stddev_samp(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS week_ahead_load_forecast_midpoint_mw_stddev_24h,
                    stddev_samp(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS week_ahead_load_forecast_midpoint_mw_stddev_7d,
                    base.week_ahead_load_forecast_midpoint_mw - lag(base.week_ahead_load_forecast_midpoint_mw, 1) OVER w AS week_ahead_load_forecast_midpoint_mw_delta_1h,
                    base.week_ahead_load_forecast_midpoint_mw - lag(base.week_ahead_load_forecast_midpoint_mw, 24) OVER w AS week_ahead_load_forecast_midpoint_mw_delta_24h,
                    lag(base.day_ahead_price_eur_mwh, 1) OVER w AS day_ahead_price_eur_mwh_lag_1h,
                    lag(base.day_ahead_price_eur_mwh, 24) OVER w AS day_ahead_price_eur_mwh_lag_24h,
                    lag(base.day_ahead_price_eur_mwh, 168) OVER w AS day_ahead_price_eur_mwh_lag_7d,
                    avg(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_avg_24h,
                    min(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_min_24h,
                    max(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_max_24h,
                    avg(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_avg_7d,
                    stddev_samp(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_stddev_24h,
                    stddev_samp(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_stddev_7d,
                    base.day_ahead_price_eur_mwh - lag(base.day_ahead_price_eur_mwh, 1) OVER w AS day_ahead_price_eur_mwh_delta_1h,
                    base.day_ahead_price_eur_mwh - lag(base.day_ahead_price_eur_mwh, 24) OVER w AS day_ahead_price_eur_mwh_delta_24h,
                    lag(base.rebap_preis, 1) OVER w AS rebap_preis_lag_1h,
                    lag(base.rebap_preis, 24) OVER w AS rebap_preis_lag_24h,
                    lag(base.rebap_preis, 168) OVER w AS rebap_preis_lag_7d,
                    avg(base.rebap_preis) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS rebap_preis_avg_24h,
                    min(base.rebap_preis) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS rebap_preis_min_24h,
                    max(base.rebap_preis) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS rebap_preis_max_24h,
                    avg(base.rebap_preis) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS rebap_preis_avg_7d,
                    stddev_samp(base.rebap_preis) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS rebap_preis_stddev_24h,
                    stddev_samp(base.rebap_preis) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS rebap_preis_stddev_7d,
                    base.rebap_preis - lag(base.rebap_preis, 1) OVER w AS rebap_preis_delta_1h,
                    base.rebap_preis - lag(base.rebap_preis, 24) OVER w AS rebap_preis_delta_24h,
                    lag(base.nrv_saldo_mw, 1) OVER w AS nrv_saldo_mw_lag_1h,
                    lag(base.nrv_saldo_mw, 24) OVER w AS nrv_saldo_mw_lag_24h,
                    lag(base.nrv_saldo_mw, 168) OVER w AS nrv_saldo_mw_lag_7d,
                    avg(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS nrv_saldo_mw_avg_24h,
                    min(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS nrv_saldo_mw_min_24h,
                    max(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS nrv_saldo_mw_max_24h,
                    avg(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS nrv_saldo_mw_avg_7d,
                    stddev_samp(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS nrv_saldo_mw_stddev_24h,
                    stddev_samp(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS nrv_saldo_mw_stddev_7d,
                    base.nrv_saldo_mw - lag(base.nrv_saldo_mw, 1) OVER w AS nrv_saldo_mw_delta_1h,
                    base.nrv_saldo_mw - lag(base.nrv_saldo_mw, 24) OVER w AS nrv_saldo_mw_delta_24h,
                    lead(base.hourly_temperature_2m, 1) OVER w AS forecast_hourly_temperature_2m_lead_1h,
                    lead(base.hourly_temperature_2m, 2) OVER w AS forecast_hourly_temperature_2m_lead_2h,
                    lead(base.hourly_temperature_2m, 4) OVER w AS forecast_hourly_temperature_2m_lead_4h,
                    lead(base.hourly_temperature_2m, 8) OVER w AS forecast_hourly_temperature_2m_lead_8h,
                    lead(base.hourly_temperature_2m, 16) OVER w AS forecast_hourly_temperature_2m_lead_16h,
                    lead(base.hourly_temperature_2m, 32) OVER w AS forecast_hourly_temperature_2m_lead_32h,
                    lead(base.hourly_temperature_2m, 64) OVER w AS forecast_hourly_temperature_2m_lead_64h,
                    lead(base.hourly_temperature_2m, 96) OVER w AS forecast_hourly_temperature_2m_lead_96h,
                    lead(base.hourly_temperature_2m, 168) OVER w AS forecast_hourly_temperature_2m_lead_168h,
                    lead(base.hourly_et0_fao_evapotranspiration, 1) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_1h,
                    lead(base.hourly_et0_fao_evapotranspiration, 2) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_2h,
                    lead(base.hourly_et0_fao_evapotranspiration, 4) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_4h,
                    lead(base.hourly_et0_fao_evapotranspiration, 8) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_8h,
                    lead(base.hourly_et0_fao_evapotranspiration, 16) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_16h,
                    lead(base.hourly_et0_fao_evapotranspiration, 32) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_32h,
                    lead(base.hourly_et0_fao_evapotranspiration, 64) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_64h,
                    lead(base.hourly_et0_fao_evapotranspiration, 96) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_96h,
                    lead(base.hourly_et0_fao_evapotranspiration, 168) OVER w AS forecast_hourly_et0_fao_evapotranspiration_lead_168h,
                    lead(base.hourly_rain, 1) OVER w AS forecast_hourly_rain_lead_1h,
                    lead(base.hourly_rain, 2) OVER w AS forecast_hourly_rain_lead_2h,
                    lead(base.hourly_rain, 4) OVER w AS forecast_hourly_rain_lead_4h,
                    lead(base.hourly_rain, 8) OVER w AS forecast_hourly_rain_lead_8h,
                    lead(base.hourly_rain, 16) OVER w AS forecast_hourly_rain_lead_16h,
                    lead(base.hourly_rain, 32) OVER w AS forecast_hourly_rain_lead_32h,
                    lead(base.hourly_rain, 64) OVER w AS forecast_hourly_rain_lead_64h,
                    lead(base.hourly_rain, 96) OVER w AS forecast_hourly_rain_lead_96h,
                    lead(base.hourly_rain, 168) OVER w AS forecast_hourly_rain_lead_168h,
                    lead(base.hourly_snowfall, 1) OVER w AS forecast_hourly_snowfall_lead_1h,
                    lead(base.hourly_snowfall, 2) OVER w AS forecast_hourly_snowfall_lead_2h,
                    lead(base.hourly_snowfall, 4) OVER w AS forecast_hourly_snowfall_lead_4h,
                    lead(base.hourly_snowfall, 8) OVER w AS forecast_hourly_snowfall_lead_8h,
                    lead(base.hourly_snowfall, 16) OVER w AS forecast_hourly_snowfall_lead_16h,
                    lead(base.hourly_snowfall, 32) OVER w AS forecast_hourly_snowfall_lead_32h,
                    lead(base.hourly_snowfall, 64) OVER w AS forecast_hourly_snowfall_lead_64h,
                    lead(base.hourly_snowfall, 96) OVER w AS forecast_hourly_snowfall_lead_96h,
                    lead(base.hourly_snowfall, 168) OVER w AS forecast_hourly_snowfall_lead_168h,
                    lead(base.hourly_snow_depth, 1) OVER w AS forecast_hourly_snow_depth_lead_1h,
                    lead(base.hourly_snow_depth, 2) OVER w AS forecast_hourly_snow_depth_lead_2h,
                    lead(base.hourly_snow_depth, 4) OVER w AS forecast_hourly_snow_depth_lead_4h,
                    lead(base.hourly_snow_depth, 8) OVER w AS forecast_hourly_snow_depth_lead_8h,
                    lead(base.hourly_snow_depth, 16) OVER w AS forecast_hourly_snow_depth_lead_16h,
                    lead(base.hourly_snow_depth, 32) OVER w AS forecast_hourly_snow_depth_lead_32h,
                    lead(base.hourly_snow_depth, 64) OVER w AS forecast_hourly_snow_depth_lead_64h,
                    lead(base.hourly_snow_depth, 96) OVER w AS forecast_hourly_snow_depth_lead_96h,
                    lead(base.hourly_snow_depth, 168) OVER w AS forecast_hourly_snow_depth_lead_168h,
                    lead(base.hourly_dew_point_2m, 1) OVER w AS forecast_hourly_dew_point_2m_lead_1h,
                    lead(base.hourly_dew_point_2m, 2) OVER w AS forecast_hourly_dew_point_2m_lead_2h,
                    lead(base.hourly_dew_point_2m, 4) OVER w AS forecast_hourly_dew_point_2m_lead_4h,
                    lead(base.hourly_dew_point_2m, 8) OVER w AS forecast_hourly_dew_point_2m_lead_8h,
                    lead(base.hourly_dew_point_2m, 16) OVER w AS forecast_hourly_dew_point_2m_lead_16h,
                    lead(base.hourly_dew_point_2m, 32) OVER w AS forecast_hourly_dew_point_2m_lead_32h,
                    lead(base.hourly_dew_point_2m, 64) OVER w AS forecast_hourly_dew_point_2m_lead_64h,
                    lead(base.hourly_dew_point_2m, 96) OVER w AS forecast_hourly_dew_point_2m_lead_96h,
                    lead(base.hourly_dew_point_2m, 168) OVER w AS forecast_hourly_dew_point_2m_lead_168h,
                    lead(base.hourly_relative_humidity_2m, 1) OVER w AS forecast_hourly_relative_humidity_2m_lead_1h,
                    lead(base.hourly_relative_humidity_2m, 2) OVER w AS forecast_hourly_relative_humidity_2m_lead_2h,
                    lead(base.hourly_relative_humidity_2m, 4) OVER w AS forecast_hourly_relative_humidity_2m_lead_4h,
                    lead(base.hourly_relative_humidity_2m, 8) OVER w AS forecast_hourly_relative_humidity_2m_lead_8h,
                    lead(base.hourly_relative_humidity_2m, 16) OVER w AS forecast_hourly_relative_humidity_2m_lead_16h,
                    lead(base.hourly_relative_humidity_2m, 32) OVER w AS forecast_hourly_relative_humidity_2m_lead_32h,
                    lead(base.hourly_relative_humidity_2m, 64) OVER w AS forecast_hourly_relative_humidity_2m_lead_64h,
                    lead(base.hourly_relative_humidity_2m, 96) OVER w AS forecast_hourly_relative_humidity_2m_lead_96h,
                    lead(base.hourly_relative_humidity_2m, 168) OVER w AS forecast_hourly_relative_humidity_2m_lead_168h,
                    lead(base.hourly_weather_code, 1) OVER w AS forecast_hourly_weather_code_lead_1h,
                    lead(base.hourly_weather_code, 2) OVER w AS forecast_hourly_weather_code_lead_2h,
                    lead(base.hourly_weather_code, 4) OVER w AS forecast_hourly_weather_code_lead_4h,
                    lead(base.hourly_weather_code, 8) OVER w AS forecast_hourly_weather_code_lead_8h,
                    lead(base.hourly_weather_code, 16) OVER w AS forecast_hourly_weather_code_lead_16h,
                    lead(base.hourly_weather_code, 32) OVER w AS forecast_hourly_weather_code_lead_32h,
                    lead(base.hourly_weather_code, 64) OVER w AS forecast_hourly_weather_code_lead_64h,
                    lead(base.hourly_weather_code, 96) OVER w AS forecast_hourly_weather_code_lead_96h,
                    lead(base.hourly_weather_code, 168) OVER w AS forecast_hourly_weather_code_lead_168h,
                    lead(base.hourly_cloud_cover, 1) OVER w AS forecast_hourly_cloud_cover_lead_1h,
                    lead(base.hourly_cloud_cover, 2) OVER w AS forecast_hourly_cloud_cover_lead_2h,
                    lead(base.hourly_cloud_cover, 4) OVER w AS forecast_hourly_cloud_cover_lead_4h,
                    lead(base.hourly_cloud_cover, 8) OVER w AS forecast_hourly_cloud_cover_lead_8h,
                    lead(base.hourly_cloud_cover, 16) OVER w AS forecast_hourly_cloud_cover_lead_16h,
                    lead(base.hourly_cloud_cover, 32) OVER w AS forecast_hourly_cloud_cover_lead_32h,
                    lead(base.hourly_cloud_cover, 64) OVER w AS forecast_hourly_cloud_cover_lead_64h,
                    lead(base.hourly_cloud_cover, 96) OVER w AS forecast_hourly_cloud_cover_lead_96h,
                    lead(base.hourly_cloud_cover, 168) OVER w AS forecast_hourly_cloud_cover_lead_168h,
                    lead(base.hourly_wind_speed_10m, 1) OVER w AS forecast_hourly_wind_speed_10m_lead_1h,
                    lead(base.hourly_wind_speed_10m, 2) OVER w AS forecast_hourly_wind_speed_10m_lead_2h,
                    lead(base.hourly_wind_speed_10m, 4) OVER w AS forecast_hourly_wind_speed_10m_lead_4h,
                    lead(base.hourly_wind_speed_10m, 8) OVER w AS forecast_hourly_wind_speed_10m_lead_8h,
                    lead(base.hourly_wind_speed_10m, 16) OVER w AS forecast_hourly_wind_speed_10m_lead_16h,
                    lead(base.hourly_wind_speed_10m, 32) OVER w AS forecast_hourly_wind_speed_10m_lead_32h,
                    lead(base.hourly_wind_speed_10m, 64) OVER w AS forecast_hourly_wind_speed_10m_lead_64h,
                    lead(base.hourly_wind_speed_10m, 96) OVER w AS forecast_hourly_wind_speed_10m_lead_96h,
                    lead(base.hourly_wind_speed_10m, 168) OVER w AS forecast_hourly_wind_speed_10m_lead_168h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 1) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_1h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 2) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_2h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 4) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_4h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 8) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_8h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 16) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_16h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 32) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_32h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 64) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_64h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 96) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_96h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 168) OVER w AS forecast_hourly_soil_temperature_0_to_7cm_lead_168h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 1) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_1h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 2) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_2h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 4) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_4h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 8) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_8h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 16) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_16h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 32) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_32h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 64) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_64h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 96) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_96h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 168) OVER w AS forecast_hourly_soil_moisture_0_to_7cm_lead_168h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 1) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_1h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 2) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_2h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 4) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_4h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 8) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_8h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 16) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_16h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 32) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_32h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 64) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_64h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 96) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_96h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 168) OVER w AS forecast_hourly_soil_moisture_7_to_28cm_lead_168h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 1) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_1h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 2) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_2h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 4) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_4h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 8) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_8h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 16) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_16h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 32) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_32h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 64) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_64h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 96) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_96h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 168) OVER w AS forecast_hourly_soil_temperature_7_to_28cm_lead_168h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 1) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_1h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 2) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_2h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 4) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_4h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 8) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_8h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 16) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_16h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 32) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_32h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 64) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_64h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 96) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_96h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 168) OVER w AS forecast_hourly_soil_moisture_28_to_100cm_lead_168h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 1) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_1h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 2) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_2h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 4) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_4h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 8) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_8h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 16) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_16h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 32) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_32h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 64) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_64h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 96) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_96h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 168) OVER w AS forecast_hourly_soil_moisture_100_to_255cm_lead_168h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 1) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_1h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 2) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_2h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 4) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_4h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 8) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_8h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 16) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_16h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 32) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_32h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 64) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_64h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 96) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_96h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 168) OVER w AS forecast_hourly_soil_temperature_28_to_100cm_lead_168h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 1) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_1h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 2) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_2h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 4) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_4h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 8) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_8h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 16) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_16h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 32) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_32h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 64) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_64h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 96) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_96h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 168) OVER w AS forecast_hourly_soil_temperature_100_to_255cm_lead_168h,
                    lag(base.unplanned_outage, 1) OVER w AS unplanned_outage_lag_1h,
                    lag(base.unplanned_outage, 24) OVER w AS unplanned_outage_lag_24h,
                    lag(base.unplanned_outage, 168) OVER w AS unplanned_outage_lag_7d,
                    sum(
                        CASE
                            WHEN base.unplanned_outage THEN 1
                            ELSE 0
                        END) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_count_prev_24h,
                    sum(
                        CASE
                            WHEN base.unplanned_outage THEN 1
                            ELSE 0
                        END) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_count_prev_7d,
                    avg(
                        CASE
                            WHEN base.unplanned_outage THEN 1.0::double precision
                            ELSE 0.0::double precision
                        END) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_ratio_prev_24h,
                    avg(
                        CASE
                            WHEN base.unplanned_outage THEN 1.0::double precision
                            ELSE 0.0::double precision
                        END) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_ratio_prev_7d
                   FROM base
                  WINDOW w AS (PARTITION BY base.resource_eic ORDER BY base."timestamp")
                )
         SELECT features.resource_eic,
            features.unplanned_outage,
            features.is_history_warmup_hour,
            features.is_observed_study_hour,
            features.outage_event_active,
            features.outage_business_type,
            features.outage_nominal_power_mw,
            features.outage_available_power_mw,
            features.outage_capacity_consistent,
            features.outage_unavailable_power_mw,
            features.outage_available_power_percent,
            features.lat,
            features.lon,
            features.nearest_station_number,
            features.psr_type,
            features."timestamp",
            features.pegel_wert,
            features.pegel_wert_station_causal_zscore,
            features.smard_generation_mw,
            features.smard_generation_row_count,
            features.smard_block_count,
            features.smard_generation_quarter_count,
            features.smard_generation_available,
            features.nominal_power_mw,
            features.nominal_power_mw_missing,
            features.asset_age_years,
            features.commissioned_on_missing,
            features.state,
            features.distance_to_station_km,
            features.is_holiday,
            features.hourly_temperature_2m,
            features.hourly_et0_fao_evapotranspiration,
            features.hourly_rain,
            features.hourly_snowfall,
            features.hourly_snow_depth,
            features.hourly_dew_point_2m,
            features.hourly_relative_humidity_2m,
            features.hourly_weather_code,
            features.hourly_cloud_cover,
            features.hourly_wind_speed_10m,
            features.hourly_soil_temperature_0_to_7cm,
            features.hourly_soil_moisture_0_to_7cm,
            features.hourly_soil_moisture_7_to_28cm,
            features.hourly_soil_temperature_7_to_28cm,
            features.hourly_soil_moisture_28_to_100cm,
            features.hourly_soil_moisture_100_to_255cm,
            features.hourly_soil_temperature_28_to_100cm,
            features.hourly_soil_temperature_100_to_255cm,
            features.daily_weather_code,
            features.daily_temperature_2m_mean,
            features.daily_temperature_2m_max,
            features.daily_temperature_2m_min,
            features.daily_sunshine_duration,
            features.daily_sunrise,
            features.daily_sunset,
            features.daily_precipitation_sum,
            features.daily_rain_sum,
            features.daily_snowfall_sum,
            features.daily_shortwave_radiation_sum,
            features.daily_et0_fao_evapotranspiration,
            features.daily_wind_speed_10m_max,
            features.actual_generation_biomass,
            features.actual_generation_brown_coal,
            features.actual_generation_coal_gas,
            features.actual_generation_gas,
            features.actual_generation_hard_coal,
            features.actual_generation_oil,
            features.actual_generation_geothermal,
            features.actual_generation_hydro_pumped_storage,
            features.actual_generation_hydro_run_of_river,
            features.actual_generation_hydro_reservoir,
            features.actual_generation_nuclear,
            features.actual_generation_solar,
            features.actual_generation_waste,
            features.actual_generation_wind_offshore,
            features.actual_generation_wind_onshore,
            features.actual_generation_other,
            features.actual_generation_other_renewable,
            features.day_ahead_load_total_forecast_mw,
            features.day_ahead_solar_generation_forecast_mw,
            features.day_ahead_wind_offshore_generation_forecast_mw,
            features.day_ahead_wind_onshore_generation_forecast_mw,
            features.day_ahead_residual_load_forecast_mw,
            features.day_ahead_residual_load_share,
            features.week_ahead_load_forecast_min_mw,
            features.week_ahead_load_forecast_max_mw,
            features.week_ahead_load_forecast_midpoint_mw,
            features.day_ahead_price_eur_mwh,
            features.rebap_preis,
            features.nrv_saldo_mw,
            features.step_of_day,
            features.day_of_week,
            features.day_of_year,
            features.week_of_year,
            features.month_of_year,
            features.quarter_of_year,
            features.is_weekend,
            features.is_winter,
            features.is_summer,
            features.hour_sin,
            features.hour_cos,
            features.dow_sin,
            features.dow_cos,
            features.doy_sin,
            features.doy_cos,
            features.month_sin,
            features.month_cos,
            features.pegel_wert_lag_1h,
            features.pegel_wert_lag_24h,
            features.pegel_wert_lag_7d,
            features.pegel_wert_avg_24h,
            features.pegel_wert_min_24h,
            features.pegel_wert_max_24h,
            features.pegel_wert_avg_7d,
            features.pegel_wert_stddev_24h,
            features.pegel_wert_stddev_7d,
            features.pegel_wert_delta_1h,
            features.pegel_wert_delta_24h,
            features.pegel_wert_delta_72h,
            features.smard_generation_mw_lag_1h,
            features.smard_generation_mw_lag_24h,
            features.smard_generation_mw_lag_7d,
            features.smard_generation_mw_avg_prev_24h,
            features.smard_generation_mw_avg_prev_7d,
            features.smard_generation_mw_min_prev_24h,
            features.smard_generation_mw_max_prev_24h,
            features.smard_generation_mw_stddev_prev_24h,
            features.smard_generation_mw_delta_prev_1h,
            features.smard_observed_hours_prev_24h,
            features.smard_observed_hours_prev_168h,
            features.hourly_temperature_2m_lag_1h,
            features.hourly_temperature_2m_lag_24h,
            features.hourly_temperature_2m_lag_7d,
            features.hourly_temperature_2m_avg_24h,
            features.hourly_temperature_2m_min_24h,
            features.hourly_temperature_2m_max_24h,
            features.hourly_temperature_2m_avg_7d,
            features.hourly_temperature_2m_stddev_24h,
            features.hourly_temperature_2m_stddev_7d,
            features.hourly_temperature_2m_delta_1h,
            features.hourly_temperature_2m_delta_24h,
            features.hourly_dew_point_2m_lag_1h,
            features.hourly_dew_point_2m_lag_24h,
            features.hourly_dew_point_2m_lag_7d,
            features.hourly_dew_point_2m_avg_24h,
            features.hourly_dew_point_2m_min_24h,
            features.hourly_dew_point_2m_max_24h,
            features.hourly_dew_point_2m_avg_7d,
            features.hourly_relative_humidity_2m_lag_1h,
            features.hourly_relative_humidity_2m_lag_24h,
            features.hourly_relative_humidity_2m_avg_24h,
            features.hourly_relative_humidity_2m_min_24h,
            features.hourly_relative_humidity_2m_max_24h,
            features.hourly_relative_humidity_2m_avg_7d,
            features.hourly_weather_code_lag_1h,
            features.hourly_weather_code_lag_24h,
            features.hourly_weather_code_changed_1h,
            features.hourly_et0_fao_evapotranspiration_lag_1h,
            features.hourly_et0_fao_evapotranspiration_lag_24h,
            features.hourly_et0_fao_evapotranspiration_avg_24h,
            features.hourly_et0_fao_evapotranspiration_min_24h,
            features.hourly_et0_fao_evapotranspiration_max_24h,
            features.hourly_et0_fao_evapotranspiration_avg_7d,
            features.hourly_rain_lag_1h,
            features.hourly_rain_lag_24h,
            features.hourly_rain_avg_24h,
            features.hourly_rain_min_24h,
            features.hourly_rain_max_24h,
            features.hourly_rain_sum_24h,
            features.hourly_rain_avg_7d,
            features.hourly_rain_sum_7d,
            features.hourly_snowfall_lag_1h,
            features.hourly_snowfall_lag_24h,
            features.hourly_snowfall_avg_24h,
            features.hourly_snowfall_min_24h,
            features.hourly_snowfall_max_24h,
            features.hourly_snowfall_sum_24h,
            features.hourly_snowfall_avg_7d,
            features.hourly_snowfall_sum_7d,
            features.hourly_snow_depth_lag_1h,
            features.hourly_snow_depth_lag_24h,
            features.hourly_snow_depth_avg_24h,
            features.hourly_snow_depth_min_24h,
            features.hourly_snow_depth_max_24h,
            features.hourly_snow_depth_avg_7d,
            features.hourly_cloud_cover_lag_1h,
            features.hourly_cloud_cover_lag_24h,
            features.hourly_cloud_cover_avg_24h,
            features.hourly_cloud_cover_min_24h,
            features.hourly_cloud_cover_max_24h,
            features.hourly_cloud_cover_avg_7d,
            features.hourly_wind_speed_10m_lag_1h,
            features.hourly_wind_speed_10m_lag_24h,
            features.hourly_wind_speed_10m_avg_24h,
            features.hourly_wind_speed_10m_min_24h,
            features.hourly_wind_speed_10m_max_24h,
            features.hourly_wind_speed_10m_avg_7d,
            features.hourly_soil_temperature_0_to_7cm_lag_1h,
            features.hourly_soil_temperature_0_to_7cm_lag_24h,
            features.hourly_soil_temperature_0_to_7cm_avg_24h,
            features.hourly_soil_temperature_0_to_7cm_min_24h,
            features.hourly_soil_temperature_0_to_7cm_max_24h,
            features.hourly_soil_temperature_0_to_7cm_avg_7d,
            features.hourly_soil_temperature_7_to_28cm_lag_1h,
            features.hourly_soil_temperature_7_to_28cm_lag_24h,
            features.hourly_soil_temperature_7_to_28cm_avg_24h,
            features.hourly_soil_temperature_7_to_28cm_min_24h,
            features.hourly_soil_temperature_7_to_28cm_max_24h,
            features.hourly_soil_temperature_7_to_28cm_avg_7d,
            features.hourly_soil_temperature_28_to_100cm_lag_1h,
            features.hourly_soil_temperature_28_to_100cm_lag_24h,
            features.hourly_soil_temperature_28_to_100cm_avg_24h,
            features.hourly_soil_temperature_28_to_100cm_min_24h,
            features.hourly_soil_temperature_28_to_100cm_max_24h,
            features.hourly_soil_temperature_28_to_100cm_avg_7d,
            features.hourly_soil_temperature_100_to_255cm_lag_1h,
            features.hourly_soil_temperature_100_to_255cm_lag_24h,
            features.hourly_soil_temperature_100_to_255cm_avg_24h,
            features.hourly_soil_temperature_100_to_255cm_min_24h,
            features.hourly_soil_temperature_100_to_255cm_max_24h,
            features.hourly_soil_temperature_100_to_255cm_avg_7d,
            features.hourly_soil_moisture_0_to_7cm_lag_1h,
            features.hourly_soil_moisture_0_to_7cm_lag_24h,
            features.hourly_soil_moisture_0_to_7cm_avg_24h,
            features.hourly_soil_moisture_0_to_7cm_min_24h,
            features.hourly_soil_moisture_0_to_7cm_max_24h,
            features.hourly_soil_moisture_0_to_7cm_avg_7d,
            features.hourly_soil_moisture_7_to_28cm_lag_1h,
            features.hourly_soil_moisture_7_to_28cm_lag_24h,
            features.hourly_soil_moisture_7_to_28cm_avg_24h,
            features.hourly_soil_moisture_7_to_28cm_min_24h,
            features.hourly_soil_moisture_7_to_28cm_max_24h,
            features.hourly_soil_moisture_7_to_28cm_avg_7d,
            features.hourly_soil_moisture_28_to_100cm_lag_1h,
            features.hourly_soil_moisture_28_to_100cm_lag_24h,
            features.hourly_soil_moisture_28_to_100cm_avg_24h,
            features.hourly_soil_moisture_28_to_100cm_min_24h,
            features.hourly_soil_moisture_28_to_100cm_max_24h,
            features.hourly_soil_moisture_28_to_100cm_avg_7d,
            features.hourly_soil_moisture_100_to_255cm_lag_1h,
            features.hourly_soil_moisture_100_to_255cm_lag_24h,
            features.hourly_soil_moisture_100_to_255cm_avg_24h,
            features.hourly_soil_moisture_100_to_255cm_min_24h,
            features.hourly_soil_moisture_100_to_255cm_max_24h,
            features.hourly_soil_moisture_100_to_255cm_avg_7d,
            features.actual_generation_biomass_lag_1h,
            features.actual_generation_biomass_lag_24h,
            features.actual_generation_biomass_lag_7d,
            features.actual_generation_biomass_avg_24h,
            features.actual_generation_biomass_min_24h,
            features.actual_generation_biomass_max_24h,
            features.actual_generation_biomass_avg_7d,
            features.actual_generation_brown_coal_lag_1h,
            features.actual_generation_brown_coal_lag_24h,
            features.actual_generation_brown_coal_lag_7d,
            features.actual_generation_brown_coal_avg_24h,
            features.actual_generation_brown_coal_min_24h,
            features.actual_generation_brown_coal_max_24h,
            features.actual_generation_brown_coal_avg_7d,
            features.actual_generation_gas_lag_1h,
            features.actual_generation_gas_lag_24h,
            features.actual_generation_gas_lag_7d,
            features.actual_generation_gas_avg_24h,
            features.actual_generation_gas_min_24h,
            features.actual_generation_gas_max_24h,
            features.actual_generation_gas_avg_7d,
            features.actual_generation_hard_coal_lag_1h,
            features.actual_generation_hard_coal_lag_24h,
            features.actual_generation_hard_coal_lag_7d,
            features.actual_generation_hard_coal_avg_24h,
            features.actual_generation_hard_coal_min_24h,
            features.actual_generation_hard_coal_max_24h,
            features.actual_generation_hard_coal_avg_7d,
            features.actual_generation_hydro_run_of_river_lag_1h,
            features.actual_generation_hydro_run_of_river_lag_24h,
            features.actual_generation_hydro_run_of_river_lag_7d,
            features.actual_generation_hydro_run_of_river_avg_24h,
            features.actual_generation_hydro_run_of_river_min_24h,
            features.actual_generation_hydro_run_of_river_max_24h,
            features.actual_generation_hydro_run_of_river_avg_7d,
            features.actual_generation_hydro_reservoir_lag_1h,
            features.actual_generation_hydro_reservoir_lag_24h,
            features.actual_generation_hydro_reservoir_lag_7d,
            features.actual_generation_hydro_reservoir_avg_24h,
            features.actual_generation_hydro_reservoir_min_24h,
            features.actual_generation_hydro_reservoir_max_24h,
            features.actual_generation_hydro_reservoir_avg_7d,
            features.actual_generation_nuclear_lag_1h,
            features.actual_generation_nuclear_lag_24h,
            features.actual_generation_nuclear_lag_7d,
            features.actual_generation_nuclear_avg_24h,
            features.actual_generation_nuclear_min_24h,
            features.actual_generation_nuclear_max_24h,
            features.actual_generation_nuclear_avg_7d,
            features.actual_generation_solar_lag_1h,
            features.actual_generation_solar_lag_24h,
            features.actual_generation_solar_lag_7d,
            features.actual_generation_solar_avg_24h,
            features.actual_generation_solar_min_24h,
            features.actual_generation_solar_max_24h,
            features.actual_generation_solar_avg_7d,
            features.actual_generation_wind_offshore_lag_1h,
            features.actual_generation_wind_offshore_lag_24h,
            features.actual_generation_wind_offshore_lag_7d,
            features.actual_generation_wind_offshore_avg_24h,
            features.actual_generation_wind_offshore_min_24h,
            features.actual_generation_wind_offshore_max_24h,
            features.actual_generation_wind_offshore_avg_7d,
            features.actual_generation_wind_onshore_lag_1h,
            features.actual_generation_wind_onshore_lag_24h,
            features.actual_generation_wind_onshore_lag_7d,
            features.actual_generation_wind_onshore_avg_24h,
            features.actual_generation_wind_onshore_min_24h,
            features.actual_generation_wind_onshore_max_24h,
            features.actual_generation_wind_onshore_avg_7d,
            features.day_ahead_load_total_forecast_mw_lag_1h,
            features.day_ahead_load_total_forecast_mw_lag_24h,
            features.day_ahead_load_total_forecast_mw_lag_7d,
            features.day_ahead_load_total_forecast_mw_avg_24h,
            features.day_ahead_load_total_forecast_mw_min_24h,
            features.day_ahead_load_total_forecast_mw_max_24h,
            features.day_ahead_load_total_forecast_mw_avg_7d,
            features.day_ahead_load_total_forecast_mw_stddev_24h,
            features.day_ahead_load_total_forecast_mw_stddev_7d,
            features.day_ahead_load_total_forecast_mw_delta_1h,
            features.day_ahead_load_total_forecast_mw_delta_24h,
            features.day_ahead_solar_generation_forecast_mw_lag_1h,
            features.day_ahead_solar_generation_forecast_mw_lag_24h,
            features.day_ahead_solar_generation_forecast_mw_lag_7d,
            features.day_ahead_solar_generation_forecast_mw_avg_24h,
            features.day_ahead_solar_generation_forecast_mw_min_24h,
            features.day_ahead_solar_generation_forecast_mw_max_24h,
            features.day_ahead_solar_generation_forecast_mw_avg_7d,
            features.day_ahead_solar_generation_forecast_mw_delta_1h,
            features.day_ahead_solar_generation_forecast_mw_delta_24h,
            features.day_ahead_wind_offshore_generation_forecast_mw_lag_1h,
            features.day_ahead_wind_offshore_generation_forecast_mw_lag_24h,
            features.day_ahead_wind_offshore_generation_forecast_mw_lag_7d,
            features.day_ahead_wind_offshore_generation_forecast_mw_avg_24h,
            features.day_ahead_wind_offshore_generation_forecast_mw_min_24h,
            features.day_ahead_wind_offshore_generation_forecast_mw_max_24h,
            features.day_ahead_wind_offshore_generation_forecast_mw_avg_7d,
            features.day_ahead_wind_offshore_generation_forecast_mw_delta_1h,
            features.day_ahead_wind_offshore_generation_forecast_mw_delta_24h,
            features.day_ahead_wind_onshore_generation_forecast_mw_lag_1h,
            features.day_ahead_wind_onshore_generation_forecast_mw_lag_24h,
            features.day_ahead_wind_onshore_generation_forecast_mw_lag_7d,
            features.day_ahead_wind_onshore_generation_forecast_mw_avg_24h,
            features.day_ahead_wind_onshore_generation_forecast_mw_min_24h,
            features.day_ahead_wind_onshore_generation_forecast_mw_max_24h,
            features.day_ahead_wind_onshore_generation_forecast_mw_avg_7d,
            features.day_ahead_wind_onshore_generation_forecast_mw_delta_1h,
            features.day_ahead_wind_onshore_generation_forecast_mw_delta_24h,
            features.day_ahead_residual_load_forecast_mw_lag_1h,
            features.day_ahead_residual_load_forecast_mw_lag_24h,
            features.day_ahead_residual_load_forecast_mw_lag_7d,
            features.day_ahead_residual_load_forecast_mw_avg_24h,
            features.day_ahead_residual_load_forecast_mw_min_24h,
            features.day_ahead_residual_load_forecast_mw_max_24h,
            features.day_ahead_residual_load_forecast_mw_avg_7d,
            features.day_ahead_residual_load_forecast_mw_stddev_24h,
            features.day_ahead_residual_load_forecast_mw_stddev_7d,
            features.day_ahead_residual_load_forecast_mw_delta_1h,
            features.day_ahead_residual_load_forecast_mw_delta_24h,
            features.week_ahead_load_forecast_midpoint_mw_lag_1h,
            features.week_ahead_load_forecast_midpoint_mw_lag_24h,
            features.week_ahead_load_forecast_midpoint_mw_lag_7d,
            features.week_ahead_load_forecast_midpoint_mw_avg_24h,
            features.week_ahead_load_forecast_midpoint_mw_min_24h,
            features.week_ahead_load_forecast_midpoint_mw_max_24h,
            features.week_ahead_load_forecast_midpoint_mw_avg_7d,
            features.week_ahead_load_forecast_midpoint_mw_stddev_24h,
            features.week_ahead_load_forecast_midpoint_mw_stddev_7d,
            features.week_ahead_load_forecast_midpoint_mw_delta_1h,
            features.week_ahead_load_forecast_midpoint_mw_delta_24h,
            features.day_ahead_price_eur_mwh_lag_1h,
            features.day_ahead_price_eur_mwh_lag_24h,
            features.day_ahead_price_eur_mwh_lag_7d,
            features.day_ahead_price_eur_mwh_avg_24h,
            features.day_ahead_price_eur_mwh_min_24h,
            features.day_ahead_price_eur_mwh_max_24h,
            features.day_ahead_price_eur_mwh_avg_7d,
            features.day_ahead_price_eur_mwh_stddev_24h,
            features.day_ahead_price_eur_mwh_stddev_7d,
            features.day_ahead_price_eur_mwh_delta_1h,
            features.day_ahead_price_eur_mwh_delta_24h,
            features.rebap_preis_lag_1h,
            features.rebap_preis_lag_24h,
            features.rebap_preis_lag_7d,
            features.rebap_preis_avg_24h,
            features.rebap_preis_min_24h,
            features.rebap_preis_max_24h,
            features.rebap_preis_avg_7d,
            features.rebap_preis_stddev_24h,
            features.rebap_preis_stddev_7d,
            features.rebap_preis_delta_1h,
            features.rebap_preis_delta_24h,
            features.nrv_saldo_mw_lag_1h,
            features.nrv_saldo_mw_lag_24h,
            features.nrv_saldo_mw_lag_7d,
            features.nrv_saldo_mw_avg_24h,
            features.nrv_saldo_mw_min_24h,
            features.nrv_saldo_mw_max_24h,
            features.nrv_saldo_mw_avg_7d,
            features.nrv_saldo_mw_stddev_24h,
            features.nrv_saldo_mw_stddev_7d,
            features.nrv_saldo_mw_delta_1h,
            features.nrv_saldo_mw_delta_24h,
            features.forecast_hourly_temperature_2m_lead_1h,
            features.forecast_hourly_temperature_2m_lead_2h,
            features.forecast_hourly_temperature_2m_lead_4h,
            features.forecast_hourly_temperature_2m_lead_8h,
            features.forecast_hourly_temperature_2m_lead_16h,
            features.forecast_hourly_temperature_2m_lead_32h,
            features.forecast_hourly_temperature_2m_lead_64h,
            features.forecast_hourly_temperature_2m_lead_96h,
            features.forecast_hourly_temperature_2m_lead_168h,
            features.forecast_hourly_et0_fao_evapotranspiration_lead_1h,
            features.forecast_hourly_et0_fao_evapotranspiration_lead_2h,
            features.forecast_hourly_et0_fao_evapotranspiration_lead_4h,
            features.forecast_hourly_et0_fao_evapotranspiration_lead_8h,
            features.forecast_hourly_et0_fao_evapotranspiration_lead_16h,
            features.forecast_hourly_et0_fao_evapotranspiration_lead_32h,
            features.forecast_hourly_et0_fao_evapotranspiration_lead_64h,
            features.forecast_hourly_et0_fao_evapotranspiration_lead_96h,
            features.forecast_hourly_et0_fao_evapotranspiration_lead_168h,
            features.forecast_hourly_rain_lead_1h,
            features.forecast_hourly_rain_lead_2h,
            features.forecast_hourly_rain_lead_4h,
            features.forecast_hourly_rain_lead_8h,
            features.forecast_hourly_rain_lead_16h,
            features.forecast_hourly_rain_lead_32h,
            features.forecast_hourly_rain_lead_64h,
            features.forecast_hourly_rain_lead_96h,
            features.forecast_hourly_rain_lead_168h,
            features.forecast_hourly_snowfall_lead_1h,
            features.forecast_hourly_snowfall_lead_2h,
            features.forecast_hourly_snowfall_lead_4h,
            features.forecast_hourly_snowfall_lead_8h,
            features.forecast_hourly_snowfall_lead_16h,
            features.forecast_hourly_snowfall_lead_32h,
            features.forecast_hourly_snowfall_lead_64h,
            features.forecast_hourly_snowfall_lead_96h,
            features.forecast_hourly_snowfall_lead_168h,
            features.forecast_hourly_snow_depth_lead_1h,
            features.forecast_hourly_snow_depth_lead_2h,
            features.forecast_hourly_snow_depth_lead_4h,
            features.forecast_hourly_snow_depth_lead_8h,
            features.forecast_hourly_snow_depth_lead_16h,
            features.forecast_hourly_snow_depth_lead_32h,
            features.forecast_hourly_snow_depth_lead_64h,
            features.forecast_hourly_snow_depth_lead_96h,
            features.forecast_hourly_snow_depth_lead_168h,
            features.forecast_hourly_dew_point_2m_lead_1h,
            features.forecast_hourly_dew_point_2m_lead_2h,
            features.forecast_hourly_dew_point_2m_lead_4h,
            features.forecast_hourly_dew_point_2m_lead_8h,
            features.forecast_hourly_dew_point_2m_lead_16h,
            features.forecast_hourly_dew_point_2m_lead_32h,
            features.forecast_hourly_dew_point_2m_lead_64h,
            features.forecast_hourly_dew_point_2m_lead_96h,
            features.forecast_hourly_dew_point_2m_lead_168h,
            features.forecast_hourly_relative_humidity_2m_lead_1h,
            features.forecast_hourly_relative_humidity_2m_lead_2h,
            features.forecast_hourly_relative_humidity_2m_lead_4h,
            features.forecast_hourly_relative_humidity_2m_lead_8h,
            features.forecast_hourly_relative_humidity_2m_lead_16h,
            features.forecast_hourly_relative_humidity_2m_lead_32h,
            features.forecast_hourly_relative_humidity_2m_lead_64h,
            features.forecast_hourly_relative_humidity_2m_lead_96h,
            features.forecast_hourly_relative_humidity_2m_lead_168h,
            features.forecast_hourly_weather_code_lead_1h,
            features.forecast_hourly_weather_code_lead_2h,
            features.forecast_hourly_weather_code_lead_4h,
            features.forecast_hourly_weather_code_lead_8h,
            features.forecast_hourly_weather_code_lead_16h,
            features.forecast_hourly_weather_code_lead_32h,
            features.forecast_hourly_weather_code_lead_64h,
            features.forecast_hourly_weather_code_lead_96h,
            features.forecast_hourly_weather_code_lead_168h,
            features.forecast_hourly_cloud_cover_lead_1h,
            features.forecast_hourly_cloud_cover_lead_2h,
            features.forecast_hourly_cloud_cover_lead_4h,
            features.forecast_hourly_cloud_cover_lead_8h,
            features.forecast_hourly_cloud_cover_lead_16h,
            features.forecast_hourly_cloud_cover_lead_32h,
            features.forecast_hourly_cloud_cover_lead_64h,
            features.forecast_hourly_cloud_cover_lead_96h,
            features.forecast_hourly_cloud_cover_lead_168h,
            features.forecast_hourly_wind_speed_10m_lead_1h,
            features.forecast_hourly_wind_speed_10m_lead_2h,
            features.forecast_hourly_wind_speed_10m_lead_4h,
            features.forecast_hourly_wind_speed_10m_lead_8h,
            features.forecast_hourly_wind_speed_10m_lead_16h,
            features.forecast_hourly_wind_speed_10m_lead_32h,
            features.forecast_hourly_wind_speed_10m_lead_64h,
            features.forecast_hourly_wind_speed_10m_lead_96h,
            features.forecast_hourly_wind_speed_10m_lead_168h,
            features.forecast_hourly_soil_temperature_0_to_7cm_lead_1h,
            features.forecast_hourly_soil_temperature_0_to_7cm_lead_2h,
            features.forecast_hourly_soil_temperature_0_to_7cm_lead_4h,
            features.forecast_hourly_soil_temperature_0_to_7cm_lead_8h,
            features.forecast_hourly_soil_temperature_0_to_7cm_lead_16h,
            features.forecast_hourly_soil_temperature_0_to_7cm_lead_32h,
            features.forecast_hourly_soil_temperature_0_to_7cm_lead_64h,
            features.forecast_hourly_soil_temperature_0_to_7cm_lead_96h,
            features.forecast_hourly_soil_temperature_0_to_7cm_lead_168h,
            features.forecast_hourly_soil_moisture_0_to_7cm_lead_1h,
            features.forecast_hourly_soil_moisture_0_to_7cm_lead_2h,
            features.forecast_hourly_soil_moisture_0_to_7cm_lead_4h,
            features.forecast_hourly_soil_moisture_0_to_7cm_lead_8h,
            features.forecast_hourly_soil_moisture_0_to_7cm_lead_16h,
            features.forecast_hourly_soil_moisture_0_to_7cm_lead_32h,
            features.forecast_hourly_soil_moisture_0_to_7cm_lead_64h,
            features.forecast_hourly_soil_moisture_0_to_7cm_lead_96h,
            features.forecast_hourly_soil_moisture_0_to_7cm_lead_168h,
            features.forecast_hourly_soil_moisture_7_to_28cm_lead_1h,
            features.forecast_hourly_soil_moisture_7_to_28cm_lead_2h,
            features.forecast_hourly_soil_moisture_7_to_28cm_lead_4h,
            features.forecast_hourly_soil_moisture_7_to_28cm_lead_8h,
            features.forecast_hourly_soil_moisture_7_to_28cm_lead_16h,
            features.forecast_hourly_soil_moisture_7_to_28cm_lead_32h,
            features.forecast_hourly_soil_moisture_7_to_28cm_lead_64h,
            features.forecast_hourly_soil_moisture_7_to_28cm_lead_96h,
            features.forecast_hourly_soil_moisture_7_to_28cm_lead_168h,
            features.forecast_hourly_soil_temperature_7_to_28cm_lead_1h,
            features.forecast_hourly_soil_temperature_7_to_28cm_lead_2h,
            features.forecast_hourly_soil_temperature_7_to_28cm_lead_4h,
            features.forecast_hourly_soil_temperature_7_to_28cm_lead_8h,
            features.forecast_hourly_soil_temperature_7_to_28cm_lead_16h,
            features.forecast_hourly_soil_temperature_7_to_28cm_lead_32h,
            features.forecast_hourly_soil_temperature_7_to_28cm_lead_64h,
            features.forecast_hourly_soil_temperature_7_to_28cm_lead_96h,
            features.forecast_hourly_soil_temperature_7_to_28cm_lead_168h,
            features.forecast_hourly_soil_moisture_28_to_100cm_lead_1h,
            features.forecast_hourly_soil_moisture_28_to_100cm_lead_2h,
            features.forecast_hourly_soil_moisture_28_to_100cm_lead_4h,
            features.forecast_hourly_soil_moisture_28_to_100cm_lead_8h,
            features.forecast_hourly_soil_moisture_28_to_100cm_lead_16h,
            features.forecast_hourly_soil_moisture_28_to_100cm_lead_32h,
            features.forecast_hourly_soil_moisture_28_to_100cm_lead_64h,
            features.forecast_hourly_soil_moisture_28_to_100cm_lead_96h,
            features.forecast_hourly_soil_moisture_28_to_100cm_lead_168h,
            features.forecast_hourly_soil_moisture_100_to_255cm_lead_1h,
            features.forecast_hourly_soil_moisture_100_to_255cm_lead_2h,
            features.forecast_hourly_soil_moisture_100_to_255cm_lead_4h,
            features.forecast_hourly_soil_moisture_100_to_255cm_lead_8h,
            features.forecast_hourly_soil_moisture_100_to_255cm_lead_16h,
            features.forecast_hourly_soil_moisture_100_to_255cm_lead_32h,
            features.forecast_hourly_soil_moisture_100_to_255cm_lead_64h,
            features.forecast_hourly_soil_moisture_100_to_255cm_lead_96h,
            features.forecast_hourly_soil_moisture_100_to_255cm_lead_168h,
            features.forecast_hourly_soil_temperature_28_to_100cm_lead_1h,
            features.forecast_hourly_soil_temperature_28_to_100cm_lead_2h,
            features.forecast_hourly_soil_temperature_28_to_100cm_lead_4h,
            features.forecast_hourly_soil_temperature_28_to_100cm_lead_8h,
            features.forecast_hourly_soil_temperature_28_to_100cm_lead_16h,
            features.forecast_hourly_soil_temperature_28_to_100cm_lead_32h,
            features.forecast_hourly_soil_temperature_28_to_100cm_lead_64h,
            features.forecast_hourly_soil_temperature_28_to_100cm_lead_96h,
            features.forecast_hourly_soil_temperature_28_to_100cm_lead_168h,
            features.forecast_hourly_soil_temperature_100_to_255cm_lead_1h,
            features.forecast_hourly_soil_temperature_100_to_255cm_lead_2h,
            features.forecast_hourly_soil_temperature_100_to_255cm_lead_4h,
            features.forecast_hourly_soil_temperature_100_to_255cm_lead_8h,
            features.forecast_hourly_soil_temperature_100_to_255cm_lead_16h,
            features.forecast_hourly_soil_temperature_100_to_255cm_lead_32h,
            features.forecast_hourly_soil_temperature_100_to_255cm_lead_64h,
            features.forecast_hourly_soil_temperature_100_to_255cm_lead_96h,
            features.forecast_hourly_soil_temperature_100_to_255cm_lead_168h,
            features.unplanned_outage_lag_1h,
            features.unplanned_outage_lag_24h,
            features.unplanned_outage_lag_7d,
            features.unplanned_outage_count_prev_24h,
            features.unplanned_outage_count_prev_7d,
            features.unplanned_outage_ratio_prev_24h,
            features.unplanned_outage_ratio_prev_7d
           FROM features
        ), analytics_features AS NOT MATERIALIZED (
         WITH base AS NOT MATERIALIZED (
                 SELECT t.resource_eic,
                    t.unplanned_outage,
                    t.lat,
                    t.lon,
                    t.nearest_station_number,
                    t."timestamp",
                    t.pegel_wert,
                    avg(t.pegel_wert) OVER (PARTITION BY t.resource_eic ORDER BY t."timestamp" RANGE BETWEEN '23:00:00'::interval PRECEDING AND CURRENT ROW) AS pegel_wert_24h_avg,
                        CASE
                            WHEN t.pegel_wert IS NULL THEN NULL::double precision
                            ELSE COALESCE((rank() OVER (PARTITION BY t.resource_eic ORDER BY t.pegel_wert) - 1)::double precision / NULLIF(count(t.pegel_wert) OVER (PARTITION BY t.resource_eic) - 1, 0)::double precision, 0::double precision)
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
                     LEFT JOIN pegel_online.water_level_reference_stats_monthly m ON t.nearest_station_number::text = m.pegel_nr::text AND EXTRACT(month FROM t."timestamp") = m.monat
                     LEFT JOIN pegel_online.water_level_reference_stats_overall o ON t.nearest_station_number::text = o.pegel_nr::text
                  WHERE t.is_observed_study_hour IS TRUE
                ), outage_start_flags AS NOT MATERIALIZED (
                 SELECT t.resource_eic,
                    t."timestamp",
                    COALESCE(t.unplanned_outage, false) AS unplanned_outage_active,
                    COALESCE(t.unplanned_outage, false) AND lag(t."timestamp") OVER w = (t."timestamp" - '01:00:00'::interval) AND lag(COALESCE(t.unplanned_outage, false)) OVER w IS FALSE AS new_unplanned_outage_start,
                        CASE
                            WHEN lead(t."timestamp", 1) OVER w = (t."timestamp" + '01:00:00'::interval) THEN 1::bigint
                            ELSE 0::bigint
                        END AS observed_study_hours_next_1h,
                        CASE
                            WHEN lead(t."timestamp", 2) OVER w = (t."timestamp" + '02:00:00'::interval) THEN 2::bigint
                            ELSE 0::bigint
                        END AS observed_study_hours_next_2h,
                        CASE
                            WHEN lead(t."timestamp", 4) OVER w = (t."timestamp" + '04:00:00'::interval) THEN 4::bigint
                            ELSE 0::bigint
                        END AS observed_study_hours_next_4h,
                        CASE
                            WHEN lead(t."timestamp", 8) OVER w = (t."timestamp" + '08:00:00'::interval) THEN 8::bigint
                            ELSE 0::bigint
                        END AS observed_study_hours_next_8h,
                        CASE
                            WHEN lead(t."timestamp", 16) OVER w = (t."timestamp" + '16:00:00'::interval) THEN 16::bigint
                            ELSE 0::bigint
                        END AS observed_study_hours_next_16h,
                        CASE
                            WHEN lead(t."timestamp", 32) OVER w = (t."timestamp" + '32:00:00'::interval) THEN 32::bigint
                            ELSE 0::bigint
                        END AS observed_study_hours_next_32h,
                        CASE
                            WHEN lead(t."timestamp", 64) OVER w = (t."timestamp" + '64:00:00'::interval) THEN 64::bigint
                            ELSE 0::bigint
                        END AS observed_study_hours_next_64h,
                        CASE
                            WHEN lead(t."timestamp", 96) OVER w = (t."timestamp" + '96:00:00'::interval) THEN 96::bigint
                            ELSE 0::bigint
                        END AS observed_study_hours_next_96h,
                        CASE
                            WHEN lead(t."timestamp", 168) OVER w = (t."timestamp" + '168:00:00'::interval) THEN 168::bigint
                            ELSE 0::bigint
                        END AS observed_study_hours_next_168h
                   FROM analytics.timeseries t
                  WHERE t.is_observed_study_hour IS TRUE
                  WINDOW w AS (PARTITION BY t.resource_eic ORDER BY t."timestamp")
                ), targets AS NOT MATERIALIZED (
                 SELECT outage_start_flags.resource_eic,
                    outage_start_flags."timestamp",
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_1h = 1 THEN COALESCE(bool_or(outage_start_flags.new_unplanned_outage_start) OVER w_next_0_1h, false)
                            ELSE NULL::boolean
                        END AS new_unplanned_outage_start_next_0_1h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_2h = 2 THEN COALESCE(bool_or(outage_start_flags.new_unplanned_outage_start) OVER w_next_1_2h, false)
                            ELSE NULL::boolean
                        END AS new_unplanned_outage_start_next_1_2h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_4h = 4 THEN COALESCE(bool_or(outage_start_flags.new_unplanned_outage_start) OVER w_next_2_4h, false)
                            ELSE NULL::boolean
                        END AS new_unplanned_outage_start_next_2_4h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_8h = 8 THEN COALESCE(bool_or(outage_start_flags.new_unplanned_outage_start) OVER w_next_4_8h, false)
                            ELSE NULL::boolean
                        END AS new_unplanned_outage_start_next_4_8h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_16h = 16 THEN COALESCE(bool_or(outage_start_flags.new_unplanned_outage_start) OVER w_next_8_16h, false)
                            ELSE NULL::boolean
                        END AS new_unplanned_outage_start_next_8_16h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_32h = 32 THEN COALESCE(bool_or(outage_start_flags.new_unplanned_outage_start) OVER w_next_16_32h, false)
                            ELSE NULL::boolean
                        END AS new_unplanned_outage_start_next_16_32h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_64h = 64 THEN COALESCE(bool_or(outage_start_flags.new_unplanned_outage_start) OVER w_next_32_64h, false)
                            ELSE NULL::boolean
                        END AS new_unplanned_outage_start_next_32_64h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_96h = 96 THEN COALESCE(bool_or(outage_start_flags.new_unplanned_outage_start) OVER w_next_64_96h, false)
                            ELSE NULL::boolean
                        END AS new_unplanned_outage_start_next_64_96h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_168h = 168 THEN COALESCE(bool_or(outage_start_flags.new_unplanned_outage_start) OVER w_next_96_168h, false)
                            ELSE NULL::boolean
                        END AS new_unplanned_outage_start_next_96_168h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_1h = 1 THEN COALESCE(bool_or(outage_start_flags.unplanned_outage_active) OVER w_next_0_1h, false)
                            ELSE NULL::boolean
                        END AS unplanned_outage_active_next_0_1h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_2h = 2 THEN COALESCE(bool_or(outage_start_flags.unplanned_outage_active) OVER w_next_1_2h, false)
                            ELSE NULL::boolean
                        END AS unplanned_outage_active_next_1_2h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_4h = 4 THEN COALESCE(bool_or(outage_start_flags.unplanned_outage_active) OVER w_next_2_4h, false)
                            ELSE NULL::boolean
                        END AS unplanned_outage_active_next_2_4h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_8h = 8 THEN COALESCE(bool_or(outage_start_flags.unplanned_outage_active) OVER w_next_4_8h, false)
                            ELSE NULL::boolean
                        END AS unplanned_outage_active_next_4_8h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_16h = 16 THEN COALESCE(bool_or(outage_start_flags.unplanned_outage_active) OVER w_next_8_16h, false)
                            ELSE NULL::boolean
                        END AS unplanned_outage_active_next_8_16h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_32h = 32 THEN COALESCE(bool_or(outage_start_flags.unplanned_outage_active) OVER w_next_16_32h, false)
                            ELSE NULL::boolean
                        END AS unplanned_outage_active_next_16_32h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_64h = 64 THEN COALESCE(bool_or(outage_start_flags.unplanned_outage_active) OVER w_next_32_64h, false)
                            ELSE NULL::boolean
                        END AS unplanned_outage_active_next_32_64h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_96h = 96 THEN COALESCE(bool_or(outage_start_flags.unplanned_outage_active) OVER w_next_64_96h, false)
                            ELSE NULL::boolean
                        END AS unplanned_outage_active_next_64_96h,
                        CASE
                            WHEN outage_start_flags.observed_study_hours_next_168h = 168 THEN COALESCE(bool_or(outage_start_flags.unplanned_outage_active) OVER w_next_96_168h, false)
                            ELSE NULL::boolean
                        END AS unplanned_outage_active_next_96_168h
                   FROM outage_start_flags
                  WINDOW w_next_0_1h AS (PARTITION BY outage_start_flags.resource_eic ORDER BY outage_start_flags."timestamp" RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '01:00:00'::interval FOLLOWING), w_next_1_2h AS (PARTITION BY outage_start_flags.resource_eic ORDER BY outage_start_flags."timestamp" RANGE BETWEEN '02:00:00'::interval FOLLOWING AND '02:00:00'::interval FOLLOWING), w_next_2_4h AS (PARTITION BY outage_start_flags.resource_eic ORDER BY outage_start_flags."timestamp" RANGE BETWEEN '03:00:00'::interval FOLLOWING AND '04:00:00'::interval FOLLOWING), w_next_4_8h AS (PARTITION BY outage_start_flags.resource_eic ORDER BY outage_start_flags."timestamp" RANGE BETWEEN '05:00:00'::interval FOLLOWING AND '08:00:00'::interval FOLLOWING), w_next_8_16h AS (PARTITION BY outage_start_flags.resource_eic ORDER BY outage_start_flags."timestamp" RANGE BETWEEN '09:00:00'::interval FOLLOWING AND '16:00:00'::interval FOLLOWING), w_next_16_32h AS (PARTITION BY outage_start_flags.resource_eic ORDER BY outage_start_flags."timestamp" RANGE BETWEEN '17:00:00'::interval FOLLOWING AND '32:00:00'::interval FOLLOWING), w_next_32_64h AS (PARTITION BY outage_start_flags.resource_eic ORDER BY outage_start_flags."timestamp" RANGE BETWEEN '33:00:00'::interval FOLLOWING AND '64:00:00'::interval FOLLOWING), w_next_64_96h AS (PARTITION BY outage_start_flags.resource_eic ORDER BY outage_start_flags."timestamp" RANGE BETWEEN '65:00:00'::interval FOLLOWING AND '96:00:00'::interval FOLLOWING), w_next_96_168h AS (PARTITION BY outage_start_flags.resource_eic ORDER BY outage_start_flags."timestamp" RANGE BETWEEN '97:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING)
                ), features AS NOT MATERIALIZED (
                 SELECT base.resource_eic,
                    base.unplanned_outage,
                    base.lat,
                    base.lon,
                    base.nearest_station_number,
                    base."timestamp",
                    base.pegel_wert,
                    base.pegel_wert_24h_avg,
                    base.pegel_relativer_rang,
                    base.monthly_quantile_class,
                    base.overall_quantile_class,
                    base.nominal_power_mw,
                    base.nominal_power_mw_missing,
                    base.state,
                    base.distance_to_station_km,
                    base.is_holiday,
                    base.is_observed_study_hour,
                    base.hourly_temperature_2m,
                    base.hourly_et0_fao_evapotranspiration,
                    base.hourly_rain,
                    base.hourly_snowfall,
                    base.hourly_snow_depth,
                    base.hourly_dew_point_2m,
                    base.hourly_relative_humidity_2m,
                    base.hourly_weather_code,
                    base.hourly_cloud_cover,
                    base.hourly_wind_speed_10m,
                    base.hourly_soil_temperature_0_to_7cm,
                    base.hourly_soil_moisture_0_to_7cm,
                    base.hourly_soil_moisture_7_to_28cm,
                    base.hourly_soil_temperature_7_to_28cm,
                    base.hourly_soil_moisture_28_to_100cm,
                    base.hourly_soil_moisture_100_to_255cm,
                    base.hourly_soil_temperature_28_to_100cm,
                    base.hourly_soil_temperature_100_to_255cm,
                    base.daily_weather_code,
                    base.daily_temperature_2m_mean,
                    base.daily_temperature_2m_max,
                    base.daily_temperature_2m_min,
                    base.daily_sunshine_duration,
                    base.daily_sunrise,
                    base.daily_sunset,
                    base.daily_precipitation_sum,
                    base.daily_rain_sum,
                    base.daily_snowfall_sum,
                    base.daily_shortwave_radiation_sum,
                    base.daily_et0_fao_evapotranspiration,
                    base.daily_wind_speed_10m_max,
                    base.actual_generation_biomass,
                    base.actual_generation_brown_coal,
                    base.actual_generation_coal_gas,
                    base.actual_generation_gas,
                    base.actual_generation_hard_coal,
                    base.actual_generation_oil,
                    base.actual_generation_geothermal,
                    base.actual_generation_hydro_pumped_storage,
                    base.actual_generation_hydro_run_of_river,
                    base.actual_generation_hydro_reservoir,
                    base.actual_generation_nuclear,
                    base.actual_generation_solar,
                    base.actual_generation_waste,
                    base.actual_generation_wind_offshore,
                    base.actual_generation_wind_onshore,
                    base.actual_generation_other,
                    base.actual_generation_other_renewable,
                    base.day_ahead_load_total_forecast_mw,
                    base.day_ahead_solar_generation_forecast_mw,
                    base.day_ahead_wind_offshore_generation_forecast_mw,
                    base.day_ahead_wind_onshore_generation_forecast_mw,
                    base.day_ahead_residual_load_forecast_mw,
                    base.week_ahead_load_forecast_min_mw,
                    base.week_ahead_load_forecast_max_mw,
                    base.week_ahead_load_forecast_midpoint_mw,
                    base.day_ahead_price_eur_mwh,
                    base.rebap_preis,
                    base.nrv_saldo_mw,
                    sum(
                        CASE
                            WHEN base.unplanned_outage THEN 1
                            ELSE 0
                        END) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_count_prev_24h,
                    sum(
                        CASE
                            WHEN base.unplanned_outage THEN 1
                            ELSE 0
                        END) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_count_prev_7d,
                    avg(
                        CASE
                            WHEN base.unplanned_outage THEN 1.0::double precision
                            ELSE 0.0::double precision
                        END) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_ratio_prev_24h,
                    avg(
                        CASE
                            WHEN base.unplanned_outage THEN 1.0::double precision
                            ELSE 0.0::double precision
                        END) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS unplanned_outage_ratio_prev_7d,
                    avg(base.pegel_wert) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_avg_prev_24h,
                    min(base.pegel_wert) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_min_prev_24h,
                    max(base.pegel_wert) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_max_prev_24h,
                    stddev_samp(base.pegel_wert) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_stddev_prev_24h,
                    avg(base.pegel_wert) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_avg_prev_7d,
                    stddev_samp(base.pegel_wert) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS pegel_wert_stddev_prev_7d,
                    avg(base.pegel_wert) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS pegel_wert_avg_next_24h,
                    min(base.pegel_wert) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS pegel_wert_min_next_24h,
                    max(base.pegel_wert) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS pegel_wert_max_next_24h,
                    stddev_samp(base.pegel_wert) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS pegel_wert_stddev_next_24h,
                    avg(base.pegel_wert) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS pegel_wert_avg_next_7d,
                    stddev_samp(base.pegel_wert) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS pegel_wert_stddev_next_7d,
                    base.pegel_wert - lag(base.pegel_wert, 1) OVER w AS pegel_wert_delta_prev_1h,
                    lead(base.pegel_wert, 1) OVER w - base.pegel_wert AS pegel_wert_delta_next_1h,
                    lag(base.hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_lag_1h,
                    lag(base.hourly_temperature_2m, 24) OVER w AS hourly_temperature_2m_lag_24h,
                    lag(base.hourly_temperature_2m, 168) OVER w AS hourly_temperature_2m_lag_7d,
                    avg(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_avg_prev_24h,
                    min(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_min_prev_24h,
                    max(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_max_prev_24h,
                    stddev_samp(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_stddev_prev_24h,
                    avg(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_avg_prev_7d,
                    stddev_samp(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_temperature_2m_stddev_prev_7d,
                    avg(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_temperature_2m_avg_next_24h,
                    min(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_temperature_2m_min_next_24h,
                    max(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_temperature_2m_max_next_24h,
                    stddev_samp(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_temperature_2m_stddev_next_24h,
                    avg(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS hourly_temperature_2m_avg_next_7d,
                    stddev_samp(base.hourly_temperature_2m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS hourly_temperature_2m_stddev_next_7d,
                    base.hourly_temperature_2m - lag(base.hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_delta_prev_1h,
                    lead(base.hourly_temperature_2m, 1) OVER w - base.hourly_temperature_2m AS hourly_temperature_2m_delta_next_1h,
                    lag(base.hourly_rain, 1) OVER w AS hourly_rain_lag_1h,
                    lag(base.hourly_rain, 24) OVER w AS hourly_rain_lag_24h,
                    lag(base.hourly_rain, 168) OVER w AS hourly_rain_lag_7d,
                    avg(base.hourly_rain) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_avg_prev_24h,
                    sum(base.hourly_rain) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_sum_prev_24h,
                    max(base.hourly_rain) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_max_prev_24h,
                    avg(base.hourly_rain) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_avg_prev_7d,
                    sum(base.hourly_rain) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_rain_sum_prev_7d,
                    avg(base.hourly_rain) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_rain_avg_next_24h,
                    sum(base.hourly_rain) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_rain_sum_next_24h,
                    max(base.hourly_rain) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_rain_max_next_24h,
                    avg(base.hourly_rain) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS hourly_rain_avg_next_7d,
                    sum(base.hourly_rain) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS hourly_rain_sum_next_7d,
                    lag(base.hourly_wind_speed_10m, 1) OVER w AS hourly_wind_speed_10m_lag_1h,
                    lag(base.hourly_wind_speed_10m, 24) OVER w AS hourly_wind_speed_10m_lag_24h,
                    lag(base.hourly_wind_speed_10m, 168) OVER w AS hourly_wind_speed_10m_lag_7d,
                    avg(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_wind_speed_10m_avg_prev_24h,
                    max(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_wind_speed_10m_max_prev_24h,
                    stddev_samp(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_wind_speed_10m_stddev_prev_24h,
                    avg(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_wind_speed_10m_avg_prev_7d,
                    stddev_samp(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS hourly_wind_speed_10m_stddev_prev_7d,
                    avg(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_wind_speed_10m_avg_next_24h,
                    max(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_wind_speed_10m_max_next_24h,
                    stddev_samp(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS hourly_wind_speed_10m_stddev_next_24h,
                    avg(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS hourly_wind_speed_10m_avg_next_7d,
                    stddev_samp(base.hourly_wind_speed_10m) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS hourly_wind_speed_10m_stddev_next_7d,
                    lead(base.actual_generation_brown_coal, 1) OVER w AS actual_generation_brown_coal_lead_1h,
                    lead(base.actual_generation_brown_coal, 24) OVER w AS actual_generation_brown_coal_lead_24h,
                    lead(base.actual_generation_brown_coal, 168) OVER w AS actual_generation_brown_coal_lead_7d,
                    avg(base.actual_generation_brown_coal) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_brown_coal_avg_prev_24h,
                    avg(base.actual_generation_brown_coal) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_brown_coal_avg_prev_7d,
                    avg(base.actual_generation_brown_coal) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS actual_generation_brown_coal_avg_next_24h,
                    avg(base.actual_generation_brown_coal) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS actual_generation_brown_coal_avg_next_7d,
                    lead(base.actual_generation_gas, 1) OVER w AS actual_generation_gas_lead_1h,
                    lead(base.actual_generation_gas, 24) OVER w AS actual_generation_gas_lead_24h,
                    lead(base.actual_generation_gas, 168) OVER w AS actual_generation_gas_lead_7d,
                    avg(base.actual_generation_gas) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_gas_avg_prev_24h,
                    avg(base.actual_generation_gas) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_gas_avg_prev_7d,
                    avg(base.actual_generation_gas) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS actual_generation_gas_avg_next_24h,
                    avg(base.actual_generation_gas) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS actual_generation_gas_avg_next_7d,
                    lead(base.actual_generation_hard_coal, 1) OVER w AS actual_generation_hard_coal_lead_1h,
                    lead(base.actual_generation_hard_coal, 24) OVER w AS actual_generation_hard_coal_lead_24h,
                    lead(base.actual_generation_hard_coal, 168) OVER w AS actual_generation_hard_coal_lead_7d,
                    avg(base.actual_generation_hard_coal) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hard_coal_avg_prev_24h,
                    avg(base.actual_generation_hard_coal) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hard_coal_avg_prev_7d,
                    avg(base.actual_generation_hard_coal) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS actual_generation_hard_coal_avg_next_24h,
                    avg(base.actual_generation_hard_coal) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS actual_generation_hard_coal_avg_next_7d,
                    lead(base.actual_generation_hydro_run_of_river, 1) OVER w AS actual_generation_hydro_run_of_river_lead_1h,
                    lead(base.actual_generation_hydro_run_of_river, 24) OVER w AS actual_generation_hydro_run_of_river_lead_24h,
                    lead(base.actual_generation_hydro_run_of_river, 168) OVER w AS actual_generation_hydro_run_of_river_lead_7d,
                    avg(base.actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_run_of_river_avg_prev_24h,
                    avg(base.actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_run_of_river_avg_prev_7d,
                    avg(base.actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS actual_generation_hydro_run_of_river_avg_next_24h,
                    avg(base.actual_generation_hydro_run_of_river) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS actual_generation_hydro_run_of_river_avg_next_7d,
                    lead(base.actual_generation_hydro_reservoir, 1) OVER w AS actual_generation_hydro_reservoir_lead_1h,
                    lead(base.actual_generation_hydro_reservoir, 24) OVER w AS actual_generation_hydro_reservoir_lead_24h,
                    lead(base.actual_generation_hydro_reservoir, 168) OVER w AS actual_generation_hydro_reservoir_lead_7d,
                    avg(base.actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_reservoir_avg_prev_24h,
                    avg(base.actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_hydro_reservoir_avg_prev_7d,
                    avg(base.actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS actual_generation_hydro_reservoir_avg_next_24h,
                    avg(base.actual_generation_hydro_reservoir) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS actual_generation_hydro_reservoir_avg_next_7d,
                    lead(base.actual_generation_nuclear, 1) OVER w AS actual_generation_nuclear_lead_1h,
                    lead(base.actual_generation_nuclear, 24) OVER w AS actual_generation_nuclear_lead_24h,
                    lead(base.actual_generation_nuclear, 168) OVER w AS actual_generation_nuclear_lead_7d,
                    avg(base.actual_generation_nuclear) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_nuclear_avg_prev_24h,
                    avg(base.actual_generation_nuclear) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_nuclear_avg_prev_7d,
                    avg(base.actual_generation_nuclear) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS actual_generation_nuclear_avg_next_24h,
                    avg(base.actual_generation_nuclear) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS actual_generation_nuclear_avg_next_7d,
                    lead(base.actual_generation_solar, 1) OVER w AS actual_generation_solar_lead_1h,
                    lead(base.actual_generation_solar, 24) OVER w AS actual_generation_solar_lead_24h,
                    lead(base.actual_generation_solar, 168) OVER w AS actual_generation_solar_lead_7d,
                    avg(base.actual_generation_solar) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_solar_avg_prev_24h,
                    avg(base.actual_generation_solar) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_solar_avg_prev_7d,
                    avg(base.actual_generation_solar) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS actual_generation_solar_avg_next_24h,
                    avg(base.actual_generation_solar) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS actual_generation_solar_avg_next_7d,
                    lead(base.actual_generation_wind_offshore, 1) OVER w AS actual_generation_wind_offshore_lead_1h,
                    lead(base.actual_generation_wind_offshore, 24) OVER w AS actual_generation_wind_offshore_lead_24h,
                    lead(base.actual_generation_wind_offshore, 168) OVER w AS actual_generation_wind_offshore_lead_7d,
                    avg(base.actual_generation_wind_offshore) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_offshore_avg_prev_24h,
                    avg(base.actual_generation_wind_offshore) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_offshore_avg_prev_7d,
                    avg(base.actual_generation_wind_offshore) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS actual_generation_wind_offshore_avg_next_24h,
                    avg(base.actual_generation_wind_offshore) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS actual_generation_wind_offshore_avg_next_7d,
                    lead(base.actual_generation_wind_onshore, 1) OVER w AS actual_generation_wind_onshore_lead_1h,
                    lead(base.actual_generation_wind_onshore, 24) OVER w AS actual_generation_wind_onshore_lead_24h,
                    lead(base.actual_generation_wind_onshore, 168) OVER w AS actual_generation_wind_onshore_lead_7d,
                    avg(base.actual_generation_wind_onshore) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_onshore_avg_prev_24h,
                    avg(base.actual_generation_wind_onshore) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS actual_generation_wind_onshore_avg_prev_7d,
                    avg(base.actual_generation_wind_onshore) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS actual_generation_wind_onshore_avg_next_24h,
                    avg(base.actual_generation_wind_onshore) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS actual_generation_wind_onshore_avg_next_7d,
                    lead(base.day_ahead_load_total_forecast_mw, 1) OVER w AS day_ahead_load_total_forecast_mw_lead_1h,
                    lead(base.day_ahead_load_total_forecast_mw, 24) OVER w AS day_ahead_load_total_forecast_mw_lead_24h,
                    lead(base.day_ahead_load_total_forecast_mw, 168) OVER w AS day_ahead_load_total_forecast_mw_lead_7d,
                    avg(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_load_total_forecast_mw_avg_prev_24h,
                    stddev_samp(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_load_total_forecast_mw_stddev_prev_24h,
                    avg(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_load_total_forecast_mw_avg_prev_7d,
                    avg(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS day_ahead_load_total_forecast_mw_avg_next_24h,
                    stddev_samp(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS day_ahead_load_total_forecast_mw_stddev_next_24h,
                    avg(base.day_ahead_load_total_forecast_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS day_ahead_load_total_forecast_mw_avg_next_7d,
                    lead(base.day_ahead_residual_load_forecast_mw, 1) OVER w AS day_ahead_residual_load_forecast_mw_lead_1h,
                    lead(base.day_ahead_residual_load_forecast_mw, 24) OVER w AS day_ahead_residual_load_forecast_mw_lead_24h,
                    lead(base.day_ahead_residual_load_forecast_mw, 168) OVER w AS day_ahead_residual_load_forecast_mw_lead_7d,
                    avg(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_residual_load_forecast_mw_avg_prev_24h,
                    stddev_samp(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_residual_load_forecast_mw_stddev_prev_24h,
                    avg(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_residual_load_forecast_mw_avg_prev_7d,
                    avg(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS day_ahead_residual_load_forecast_mw_avg_next_24h,
                    stddev_samp(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS day_ahead_residual_load_forecast_mw_stddev_next_24h,
                    avg(base.day_ahead_residual_load_forecast_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS day_ahead_residual_load_forecast_mw_avg_next_7d,
                    lead(base.week_ahead_load_forecast_midpoint_mw, 1) OVER w AS week_ahead_load_forecast_midpoint_mw_lead_1h,
                    lead(base.week_ahead_load_forecast_midpoint_mw, 24) OVER w AS week_ahead_load_forecast_midpoint_mw_lead_24h,
                    lead(base.week_ahead_load_forecast_midpoint_mw, 168) OVER w AS week_ahead_load_forecast_midpoint_mw_lead_7d,
                    avg(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS week_ahead_load_forecast_midpoint_mw_avg_prev_24h,
                    stddev_samp(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS week_ahead_load_forecast_midpoint_mw_stddev_prev_24h,
                    avg(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS week_ahead_load_forecast_midpoint_mw_avg_prev_7d,
                    avg(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS week_ahead_load_forecast_midpoint_mw_avg_next_24h,
                    stddev_samp(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS week_ahead_load_forecast_midpoint_mw_stddev_next_24h,
                    avg(base.week_ahead_load_forecast_midpoint_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS week_ahead_load_forecast_midpoint_mw_avg_next_7d,
                    lead(base.day_ahead_price_eur_mwh, 1) OVER w AS day_ahead_price_eur_mwh_lead_1h,
                    lead(base.day_ahead_price_eur_mwh, 24) OVER w AS day_ahead_price_eur_mwh_lead_24h,
                    lead(base.day_ahead_price_eur_mwh, 168) OVER w AS day_ahead_price_eur_mwh_lead_7d,
                    avg(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_avg_prev_24h,
                    min(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_min_prev_24h,
                    max(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_max_prev_24h,
                    stddev_samp(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_stddev_prev_24h,
                    avg(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '168:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS day_ahead_price_eur_mwh_avg_prev_7d,
                    avg(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS day_ahead_price_eur_mwh_avg_next_24h,
                    min(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS day_ahead_price_eur_mwh_min_next_24h,
                    max(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS day_ahead_price_eur_mwh_max_next_24h,
                    stddev_samp(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS day_ahead_price_eur_mwh_stddev_next_24h,
                    avg(base.day_ahead_price_eur_mwh) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '168:00:00'::interval FOLLOWING) AS day_ahead_price_eur_mwh_avg_next_7d,
                    lead(base.rebap_preis, 1) OVER w AS rebap_preis_lead_1h,
                    lead(base.rebap_preis, 24) OVER w AS rebap_preis_lead_24h,
                    lead(base.rebap_preis, 168) OVER w AS rebap_preis_lead_7d,
                    avg(base.rebap_preis) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS rebap_preis_avg_prev_24h,
                    stddev_samp(base.rebap_preis) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS rebap_preis_stddev_prev_24h,
                    avg(base.rebap_preis) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS rebap_preis_avg_next_24h,
                    stddev_samp(base.rebap_preis) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS rebap_preis_stddev_next_24h,
                    lead(base.nrv_saldo_mw, 1) OVER w AS nrv_saldo_mw_lead_1h,
                    lead(base.nrv_saldo_mw, 24) OVER w AS nrv_saldo_mw_lead_24h,
                    lead(base.nrv_saldo_mw, 168) OVER w AS nrv_saldo_mw_lead_7d,
                    avg(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS nrv_saldo_mw_avg_prev_24h,
                    stddev_samp(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '24:00:00'::interval PRECEDING AND '01:00:00'::interval PRECEDING) AS nrv_saldo_mw_stddev_prev_24h,
                    avg(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS nrv_saldo_mw_avg_next_24h,
                    stddev_samp(base.nrv_saldo_mw) OVER (w RANGE BETWEEN '01:00:00'::interval FOLLOWING AND '24:00:00'::interval FOLLOWING) AS nrv_saldo_mw_stddev_next_24h,
                    lead(base.pegel_wert, 1) OVER w AS pegel_wert_lead_1h,
                    lead(base.pegel_wert, 2) OVER w AS pegel_wert_lead_2h,
                    lead(base.pegel_wert, 4) OVER w AS pegel_wert_lead_4h,
                    lead(base.pegel_wert, 8) OVER w AS pegel_wert_lead_8h,
                    lead(base.pegel_wert, 16) OVER w AS pegel_wert_lead_16h,
                    lead(base.pegel_wert, 32) OVER w AS pegel_wert_lead_32h,
                    lead(base.pegel_wert, 64) OVER w AS pegel_wert_lead_64h,
                    lead(base.pegel_wert, 96) OVER w AS pegel_wert_lead_96h,
                    lead(base.pegel_wert, 168) OVER w AS pegel_wert_lead_168h,
                    lead(base.hourly_temperature_2m, 1) OVER w AS hourly_temperature_2m_lead_1h,
                    lead(base.hourly_temperature_2m, 2) OVER w AS hourly_temperature_2m_lead_2h,
                    lead(base.hourly_temperature_2m, 4) OVER w AS hourly_temperature_2m_lead_4h,
                    lead(base.hourly_temperature_2m, 8) OVER w AS hourly_temperature_2m_lead_8h,
                    lead(base.hourly_temperature_2m, 16) OVER w AS hourly_temperature_2m_lead_16h,
                    lead(base.hourly_temperature_2m, 32) OVER w AS hourly_temperature_2m_lead_32h,
                    lead(base.hourly_temperature_2m, 64) OVER w AS hourly_temperature_2m_lead_64h,
                    lead(base.hourly_temperature_2m, 96) OVER w AS hourly_temperature_2m_lead_96h,
                    lead(base.hourly_temperature_2m, 168) OVER w AS hourly_temperature_2m_lead_168h,
                    lead(base.hourly_et0_fao_evapotranspiration, 1) OVER w AS hourly_et0_fao_evapotranspiration_lead_1h,
                    lead(base.hourly_et0_fao_evapotranspiration, 2) OVER w AS hourly_et0_fao_evapotranspiration_lead_2h,
                    lead(base.hourly_et0_fao_evapotranspiration, 4) OVER w AS hourly_et0_fao_evapotranspiration_lead_4h,
                    lead(base.hourly_et0_fao_evapotranspiration, 8) OVER w AS hourly_et0_fao_evapotranspiration_lead_8h,
                    lead(base.hourly_et0_fao_evapotranspiration, 16) OVER w AS hourly_et0_fao_evapotranspiration_lead_16h,
                    lead(base.hourly_et0_fao_evapotranspiration, 32) OVER w AS hourly_et0_fao_evapotranspiration_lead_32h,
                    lead(base.hourly_et0_fao_evapotranspiration, 64) OVER w AS hourly_et0_fao_evapotranspiration_lead_64h,
                    lead(base.hourly_et0_fao_evapotranspiration, 96) OVER w AS hourly_et0_fao_evapotranspiration_lead_96h,
                    lead(base.hourly_et0_fao_evapotranspiration, 168) OVER w AS hourly_et0_fao_evapotranspiration_lead_168h,
                    lead(base.hourly_rain, 1) OVER w AS hourly_rain_lead_1h,
                    lead(base.hourly_rain, 2) OVER w AS hourly_rain_lead_2h,
                    lead(base.hourly_rain, 4) OVER w AS hourly_rain_lead_4h,
                    lead(base.hourly_rain, 8) OVER w AS hourly_rain_lead_8h,
                    lead(base.hourly_rain, 16) OVER w AS hourly_rain_lead_16h,
                    lead(base.hourly_rain, 32) OVER w AS hourly_rain_lead_32h,
                    lead(base.hourly_rain, 64) OVER w AS hourly_rain_lead_64h,
                    lead(base.hourly_rain, 96) OVER w AS hourly_rain_lead_96h,
                    lead(base.hourly_rain, 168) OVER w AS hourly_rain_lead_168h,
                    lead(base.hourly_snowfall, 1) OVER w AS hourly_snowfall_lead_1h,
                    lead(base.hourly_snowfall, 2) OVER w AS hourly_snowfall_lead_2h,
                    lead(base.hourly_snowfall, 4) OVER w AS hourly_snowfall_lead_4h,
                    lead(base.hourly_snowfall, 8) OVER w AS hourly_snowfall_lead_8h,
                    lead(base.hourly_snowfall, 16) OVER w AS hourly_snowfall_lead_16h,
                    lead(base.hourly_snowfall, 32) OVER w AS hourly_snowfall_lead_32h,
                    lead(base.hourly_snowfall, 64) OVER w AS hourly_snowfall_lead_64h,
                    lead(base.hourly_snowfall, 96) OVER w AS hourly_snowfall_lead_96h,
                    lead(base.hourly_snowfall, 168) OVER w AS hourly_snowfall_lead_168h,
                    lead(base.hourly_snow_depth, 1) OVER w AS hourly_snow_depth_lead_1h,
                    lead(base.hourly_snow_depth, 2) OVER w AS hourly_snow_depth_lead_2h,
                    lead(base.hourly_snow_depth, 4) OVER w AS hourly_snow_depth_lead_4h,
                    lead(base.hourly_snow_depth, 8) OVER w AS hourly_snow_depth_lead_8h,
                    lead(base.hourly_snow_depth, 16) OVER w AS hourly_snow_depth_lead_16h,
                    lead(base.hourly_snow_depth, 32) OVER w AS hourly_snow_depth_lead_32h,
                    lead(base.hourly_snow_depth, 64) OVER w AS hourly_snow_depth_lead_64h,
                    lead(base.hourly_snow_depth, 96) OVER w AS hourly_snow_depth_lead_96h,
                    lead(base.hourly_snow_depth, 168) OVER w AS hourly_snow_depth_lead_168h,
                    lead(base.hourly_dew_point_2m, 1) OVER w AS hourly_dew_point_2m_lead_1h,
                    lead(base.hourly_dew_point_2m, 2) OVER w AS hourly_dew_point_2m_lead_2h,
                    lead(base.hourly_dew_point_2m, 4) OVER w AS hourly_dew_point_2m_lead_4h,
                    lead(base.hourly_dew_point_2m, 8) OVER w AS hourly_dew_point_2m_lead_8h,
                    lead(base.hourly_dew_point_2m, 16) OVER w AS hourly_dew_point_2m_lead_16h,
                    lead(base.hourly_dew_point_2m, 32) OVER w AS hourly_dew_point_2m_lead_32h,
                    lead(base.hourly_dew_point_2m, 64) OVER w AS hourly_dew_point_2m_lead_64h,
                    lead(base.hourly_dew_point_2m, 96) OVER w AS hourly_dew_point_2m_lead_96h,
                    lead(base.hourly_dew_point_2m, 168) OVER w AS hourly_dew_point_2m_lead_168h,
                    lead(base.hourly_relative_humidity_2m, 1) OVER w AS hourly_relative_humidity_2m_lead_1h,
                    lead(base.hourly_relative_humidity_2m, 2) OVER w AS hourly_relative_humidity_2m_lead_2h,
                    lead(base.hourly_relative_humidity_2m, 4) OVER w AS hourly_relative_humidity_2m_lead_4h,
                    lead(base.hourly_relative_humidity_2m, 8) OVER w AS hourly_relative_humidity_2m_lead_8h,
                    lead(base.hourly_relative_humidity_2m, 16) OVER w AS hourly_relative_humidity_2m_lead_16h,
                    lead(base.hourly_relative_humidity_2m, 32) OVER w AS hourly_relative_humidity_2m_lead_32h,
                    lead(base.hourly_relative_humidity_2m, 64) OVER w AS hourly_relative_humidity_2m_lead_64h,
                    lead(base.hourly_relative_humidity_2m, 96) OVER w AS hourly_relative_humidity_2m_lead_96h,
                    lead(base.hourly_relative_humidity_2m, 168) OVER w AS hourly_relative_humidity_2m_lead_168h,
                    lead(base.hourly_weather_code, 1) OVER w AS hourly_weather_code_lead_1h,
                    lead(base.hourly_weather_code, 2) OVER w AS hourly_weather_code_lead_2h,
                    lead(base.hourly_weather_code, 4) OVER w AS hourly_weather_code_lead_4h,
                    lead(base.hourly_weather_code, 8) OVER w AS hourly_weather_code_lead_8h,
                    lead(base.hourly_weather_code, 16) OVER w AS hourly_weather_code_lead_16h,
                    lead(base.hourly_weather_code, 32) OVER w AS hourly_weather_code_lead_32h,
                    lead(base.hourly_weather_code, 64) OVER w AS hourly_weather_code_lead_64h,
                    lead(base.hourly_weather_code, 96) OVER w AS hourly_weather_code_lead_96h,
                    lead(base.hourly_weather_code, 168) OVER w AS hourly_weather_code_lead_168h,
                    lead(base.hourly_cloud_cover, 1) OVER w AS hourly_cloud_cover_lead_1h,
                    lead(base.hourly_cloud_cover, 2) OVER w AS hourly_cloud_cover_lead_2h,
                    lead(base.hourly_cloud_cover, 4) OVER w AS hourly_cloud_cover_lead_4h,
                    lead(base.hourly_cloud_cover, 8) OVER w AS hourly_cloud_cover_lead_8h,
                    lead(base.hourly_cloud_cover, 16) OVER w AS hourly_cloud_cover_lead_16h,
                    lead(base.hourly_cloud_cover, 32) OVER w AS hourly_cloud_cover_lead_32h,
                    lead(base.hourly_cloud_cover, 64) OVER w AS hourly_cloud_cover_lead_64h,
                    lead(base.hourly_cloud_cover, 96) OVER w AS hourly_cloud_cover_lead_96h,
                    lead(base.hourly_cloud_cover, 168) OVER w AS hourly_cloud_cover_lead_168h,
                    lead(base.hourly_wind_speed_10m, 1) OVER w AS hourly_wind_speed_10m_lead_1h,
                    lead(base.hourly_wind_speed_10m, 2) OVER w AS hourly_wind_speed_10m_lead_2h,
                    lead(base.hourly_wind_speed_10m, 4) OVER w AS hourly_wind_speed_10m_lead_4h,
                    lead(base.hourly_wind_speed_10m, 8) OVER w AS hourly_wind_speed_10m_lead_8h,
                    lead(base.hourly_wind_speed_10m, 16) OVER w AS hourly_wind_speed_10m_lead_16h,
                    lead(base.hourly_wind_speed_10m, 32) OVER w AS hourly_wind_speed_10m_lead_32h,
                    lead(base.hourly_wind_speed_10m, 64) OVER w AS hourly_wind_speed_10m_lead_64h,
                    lead(base.hourly_wind_speed_10m, 96) OVER w AS hourly_wind_speed_10m_lead_96h,
                    lead(base.hourly_wind_speed_10m, 168) OVER w AS hourly_wind_speed_10m_lead_168h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 1) OVER w AS hourly_soil_temperature_0_to_7cm_lead_1h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 2) OVER w AS hourly_soil_temperature_0_to_7cm_lead_2h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 4) OVER w AS hourly_soil_temperature_0_to_7cm_lead_4h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 8) OVER w AS hourly_soil_temperature_0_to_7cm_lead_8h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 16) OVER w AS hourly_soil_temperature_0_to_7cm_lead_16h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 32) OVER w AS hourly_soil_temperature_0_to_7cm_lead_32h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 64) OVER w AS hourly_soil_temperature_0_to_7cm_lead_64h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 96) OVER w AS hourly_soil_temperature_0_to_7cm_lead_96h,
                    lead(base.hourly_soil_temperature_0_to_7cm, 168) OVER w AS hourly_soil_temperature_0_to_7cm_lead_168h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 1) OVER w AS hourly_soil_moisture_0_to_7cm_lead_1h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 2) OVER w AS hourly_soil_moisture_0_to_7cm_lead_2h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 4) OVER w AS hourly_soil_moisture_0_to_7cm_lead_4h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 8) OVER w AS hourly_soil_moisture_0_to_7cm_lead_8h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 16) OVER w AS hourly_soil_moisture_0_to_7cm_lead_16h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 32) OVER w AS hourly_soil_moisture_0_to_7cm_lead_32h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 64) OVER w AS hourly_soil_moisture_0_to_7cm_lead_64h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 96) OVER w AS hourly_soil_moisture_0_to_7cm_lead_96h,
                    lead(base.hourly_soil_moisture_0_to_7cm, 168) OVER w AS hourly_soil_moisture_0_to_7cm_lead_168h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 1) OVER w AS hourly_soil_moisture_7_to_28cm_lead_1h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 2) OVER w AS hourly_soil_moisture_7_to_28cm_lead_2h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 4) OVER w AS hourly_soil_moisture_7_to_28cm_lead_4h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 8) OVER w AS hourly_soil_moisture_7_to_28cm_lead_8h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 16) OVER w AS hourly_soil_moisture_7_to_28cm_lead_16h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 32) OVER w AS hourly_soil_moisture_7_to_28cm_lead_32h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 64) OVER w AS hourly_soil_moisture_7_to_28cm_lead_64h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 96) OVER w AS hourly_soil_moisture_7_to_28cm_lead_96h,
                    lead(base.hourly_soil_moisture_7_to_28cm, 168) OVER w AS hourly_soil_moisture_7_to_28cm_lead_168h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 1) OVER w AS hourly_soil_temperature_7_to_28cm_lead_1h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 2) OVER w AS hourly_soil_temperature_7_to_28cm_lead_2h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 4) OVER w AS hourly_soil_temperature_7_to_28cm_lead_4h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 8) OVER w AS hourly_soil_temperature_7_to_28cm_lead_8h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 16) OVER w AS hourly_soil_temperature_7_to_28cm_lead_16h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 32) OVER w AS hourly_soil_temperature_7_to_28cm_lead_32h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 64) OVER w AS hourly_soil_temperature_7_to_28cm_lead_64h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 96) OVER w AS hourly_soil_temperature_7_to_28cm_lead_96h,
                    lead(base.hourly_soil_temperature_7_to_28cm, 168) OVER w AS hourly_soil_temperature_7_to_28cm_lead_168h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 1) OVER w AS hourly_soil_moisture_28_to_100cm_lead_1h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 2) OVER w AS hourly_soil_moisture_28_to_100cm_lead_2h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 4) OVER w AS hourly_soil_moisture_28_to_100cm_lead_4h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 8) OVER w AS hourly_soil_moisture_28_to_100cm_lead_8h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 16) OVER w AS hourly_soil_moisture_28_to_100cm_lead_16h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 32) OVER w AS hourly_soil_moisture_28_to_100cm_lead_32h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 64) OVER w AS hourly_soil_moisture_28_to_100cm_lead_64h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 96) OVER w AS hourly_soil_moisture_28_to_100cm_lead_96h,
                    lead(base.hourly_soil_moisture_28_to_100cm, 168) OVER w AS hourly_soil_moisture_28_to_100cm_lead_168h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 1) OVER w AS hourly_soil_moisture_100_to_255cm_lead_1h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 2) OVER w AS hourly_soil_moisture_100_to_255cm_lead_2h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 4) OVER w AS hourly_soil_moisture_100_to_255cm_lead_4h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 8) OVER w AS hourly_soil_moisture_100_to_255cm_lead_8h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 16) OVER w AS hourly_soil_moisture_100_to_255cm_lead_16h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 32) OVER w AS hourly_soil_moisture_100_to_255cm_lead_32h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 64) OVER w AS hourly_soil_moisture_100_to_255cm_lead_64h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 96) OVER w AS hourly_soil_moisture_100_to_255cm_lead_96h,
                    lead(base.hourly_soil_moisture_100_to_255cm, 168) OVER w AS hourly_soil_moisture_100_to_255cm_lead_168h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 1) OVER w AS hourly_soil_temperature_28_to_100cm_lead_1h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 2) OVER w AS hourly_soil_temperature_28_to_100cm_lead_2h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 4) OVER w AS hourly_soil_temperature_28_to_100cm_lead_4h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 8) OVER w AS hourly_soil_temperature_28_to_100cm_lead_8h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 16) OVER w AS hourly_soil_temperature_28_to_100cm_lead_16h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 32) OVER w AS hourly_soil_temperature_28_to_100cm_lead_32h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 64) OVER w AS hourly_soil_temperature_28_to_100cm_lead_64h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 96) OVER w AS hourly_soil_temperature_28_to_100cm_lead_96h,
                    lead(base.hourly_soil_temperature_28_to_100cm, 168) OVER w AS hourly_soil_temperature_28_to_100cm_lead_168h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 1) OVER w AS hourly_soil_temperature_100_to_255cm_lead_1h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 2) OVER w AS hourly_soil_temperature_100_to_255cm_lead_2h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 4) OVER w AS hourly_soil_temperature_100_to_255cm_lead_4h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 8) OVER w AS hourly_soil_temperature_100_to_255cm_lead_8h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 16) OVER w AS hourly_soil_temperature_100_to_255cm_lead_16h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 32) OVER w AS hourly_soil_temperature_100_to_255cm_lead_32h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 64) OVER w AS hourly_soil_temperature_100_to_255cm_lead_64h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 96) OVER w AS hourly_soil_temperature_100_to_255cm_lead_96h,
                    lead(base.hourly_soil_temperature_100_to_255cm, 168) OVER w AS hourly_soil_temperature_100_to_255cm_lead_168h,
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
                  WINDOW w AS (PARTITION BY base.resource_eic ORDER BY base."timestamp")
                )
         SELECT features.resource_eic,
            features.unplanned_outage,
            features.lat,
            features.lon,
            features.nearest_station_number,
            features."timestamp",
            features.pegel_wert,
            features.pegel_wert_24h_avg,
            features.pegel_relativer_rang,
            features.monthly_quantile_class,
            features.overall_quantile_class,
            features.nominal_power_mw,
            features.nominal_power_mw_missing,
            features.state,
            features.distance_to_station_km,
            features.is_holiday,
            features.is_observed_study_hour,
            features.hourly_temperature_2m,
            features.hourly_et0_fao_evapotranspiration,
            features.hourly_rain,
            features.hourly_snowfall,
            features.hourly_snow_depth,
            features.hourly_dew_point_2m,
            features.hourly_relative_humidity_2m,
            features.hourly_weather_code,
            features.hourly_cloud_cover,
            features.hourly_wind_speed_10m,
            features.hourly_soil_temperature_0_to_7cm,
            features.hourly_soil_moisture_0_to_7cm,
            features.hourly_soil_moisture_7_to_28cm,
            features.hourly_soil_temperature_7_to_28cm,
            features.hourly_soil_moisture_28_to_100cm,
            features.hourly_soil_moisture_100_to_255cm,
            features.hourly_soil_temperature_28_to_100cm,
            features.hourly_soil_temperature_100_to_255cm,
            features.daily_weather_code,
            features.daily_temperature_2m_mean,
            features.daily_temperature_2m_max,
            features.daily_temperature_2m_min,
            features.daily_sunshine_duration,
            features.daily_sunrise,
            features.daily_sunset,
            features.daily_precipitation_sum,
            features.daily_rain_sum,
            features.daily_snowfall_sum,
            features.daily_shortwave_radiation_sum,
            features.daily_et0_fao_evapotranspiration,
            features.daily_wind_speed_10m_max,
            features.actual_generation_biomass,
            features.actual_generation_brown_coal,
            features.actual_generation_coal_gas,
            features.actual_generation_gas,
            features.actual_generation_hard_coal,
            features.actual_generation_oil,
            features.actual_generation_geothermal,
            features.actual_generation_hydro_pumped_storage,
            features.actual_generation_hydro_run_of_river,
            features.actual_generation_hydro_reservoir,
            features.actual_generation_nuclear,
            features.actual_generation_solar,
            features.actual_generation_waste,
            features.actual_generation_wind_offshore,
            features.actual_generation_wind_onshore,
            features.actual_generation_other,
            features.actual_generation_other_renewable,
            features.day_ahead_load_total_forecast_mw,
            features.day_ahead_solar_generation_forecast_mw,
            features.day_ahead_wind_offshore_generation_forecast_mw,
            features.day_ahead_wind_onshore_generation_forecast_mw,
            features.day_ahead_residual_load_forecast_mw,
            features.week_ahead_load_forecast_min_mw,
            features.week_ahead_load_forecast_max_mw,
            features.week_ahead_load_forecast_midpoint_mw,
            features.day_ahead_price_eur_mwh,
            features.rebap_preis,
            features.nrv_saldo_mw,
            features.unplanned_outage_count_prev_24h,
            features.unplanned_outage_count_prev_7d,
            features.unplanned_outage_ratio_prev_24h,
            features.unplanned_outage_ratio_prev_7d,
            features.pegel_wert_avg_prev_24h,
            features.pegel_wert_min_prev_24h,
            features.pegel_wert_max_prev_24h,
            features.pegel_wert_stddev_prev_24h,
            features.pegel_wert_avg_prev_7d,
            features.pegel_wert_stddev_prev_7d,
            features.pegel_wert_avg_next_24h,
            features.pegel_wert_min_next_24h,
            features.pegel_wert_max_next_24h,
            features.pegel_wert_stddev_next_24h,
            features.pegel_wert_avg_next_7d,
            features.pegel_wert_stddev_next_7d,
            features.pegel_wert_delta_prev_1h,
            features.pegel_wert_delta_next_1h,
            features.hourly_temperature_2m_lag_1h,
            features.hourly_temperature_2m_lag_24h,
            features.hourly_temperature_2m_lag_7d,
            features.hourly_temperature_2m_avg_prev_24h,
            features.hourly_temperature_2m_min_prev_24h,
            features.hourly_temperature_2m_max_prev_24h,
            features.hourly_temperature_2m_stddev_prev_24h,
            features.hourly_temperature_2m_avg_prev_7d,
            features.hourly_temperature_2m_stddev_prev_7d,
            features.hourly_temperature_2m_avg_next_24h,
            features.hourly_temperature_2m_min_next_24h,
            features.hourly_temperature_2m_max_next_24h,
            features.hourly_temperature_2m_stddev_next_24h,
            features.hourly_temperature_2m_avg_next_7d,
            features.hourly_temperature_2m_stddev_next_7d,
            features.hourly_temperature_2m_delta_prev_1h,
            features.hourly_temperature_2m_delta_next_1h,
            features.hourly_rain_lag_1h,
            features.hourly_rain_lag_24h,
            features.hourly_rain_lag_7d,
            features.hourly_rain_avg_prev_24h,
            features.hourly_rain_sum_prev_24h,
            features.hourly_rain_max_prev_24h,
            features.hourly_rain_avg_prev_7d,
            features.hourly_rain_sum_prev_7d,
            features.hourly_rain_avg_next_24h,
            features.hourly_rain_sum_next_24h,
            features.hourly_rain_max_next_24h,
            features.hourly_rain_avg_next_7d,
            features.hourly_rain_sum_next_7d,
            features.hourly_wind_speed_10m_lag_1h,
            features.hourly_wind_speed_10m_lag_24h,
            features.hourly_wind_speed_10m_lag_7d,
            features.hourly_wind_speed_10m_avg_prev_24h,
            features.hourly_wind_speed_10m_max_prev_24h,
            features.hourly_wind_speed_10m_stddev_prev_24h,
            features.hourly_wind_speed_10m_avg_prev_7d,
            features.hourly_wind_speed_10m_stddev_prev_7d,
            features.hourly_wind_speed_10m_avg_next_24h,
            features.hourly_wind_speed_10m_max_next_24h,
            features.hourly_wind_speed_10m_stddev_next_24h,
            features.hourly_wind_speed_10m_avg_next_7d,
            features.hourly_wind_speed_10m_stddev_next_7d,
            features.actual_generation_brown_coal_lead_1h,
            features.actual_generation_brown_coal_lead_24h,
            features.actual_generation_brown_coal_lead_7d,
            features.actual_generation_brown_coal_avg_prev_24h,
            features.actual_generation_brown_coal_avg_prev_7d,
            features.actual_generation_brown_coal_avg_next_24h,
            features.actual_generation_brown_coal_avg_next_7d,
            features.actual_generation_gas_lead_1h,
            features.actual_generation_gas_lead_24h,
            features.actual_generation_gas_lead_7d,
            features.actual_generation_gas_avg_prev_24h,
            features.actual_generation_gas_avg_prev_7d,
            features.actual_generation_gas_avg_next_24h,
            features.actual_generation_gas_avg_next_7d,
            features.actual_generation_hard_coal_lead_1h,
            features.actual_generation_hard_coal_lead_24h,
            features.actual_generation_hard_coal_lead_7d,
            features.actual_generation_hard_coal_avg_prev_24h,
            features.actual_generation_hard_coal_avg_prev_7d,
            features.actual_generation_hard_coal_avg_next_24h,
            features.actual_generation_hard_coal_avg_next_7d,
            features.actual_generation_hydro_run_of_river_lead_1h,
            features.actual_generation_hydro_run_of_river_lead_24h,
            features.actual_generation_hydro_run_of_river_lead_7d,
            features.actual_generation_hydro_run_of_river_avg_prev_24h,
            features.actual_generation_hydro_run_of_river_avg_prev_7d,
            features.actual_generation_hydro_run_of_river_avg_next_24h,
            features.actual_generation_hydro_run_of_river_avg_next_7d,
            features.actual_generation_hydro_reservoir_lead_1h,
            features.actual_generation_hydro_reservoir_lead_24h,
            features.actual_generation_hydro_reservoir_lead_7d,
            features.actual_generation_hydro_reservoir_avg_prev_24h,
            features.actual_generation_hydro_reservoir_avg_prev_7d,
            features.actual_generation_hydro_reservoir_avg_next_24h,
            features.actual_generation_hydro_reservoir_avg_next_7d,
            features.actual_generation_nuclear_lead_1h,
            features.actual_generation_nuclear_lead_24h,
            features.actual_generation_nuclear_lead_7d,
            features.actual_generation_nuclear_avg_prev_24h,
            features.actual_generation_nuclear_avg_prev_7d,
            features.actual_generation_nuclear_avg_next_24h,
            features.actual_generation_nuclear_avg_next_7d,
            features.actual_generation_solar_lead_1h,
            features.actual_generation_solar_lead_24h,
            features.actual_generation_solar_lead_7d,
            features.actual_generation_solar_avg_prev_24h,
            features.actual_generation_solar_avg_prev_7d,
            features.actual_generation_solar_avg_next_24h,
            features.actual_generation_solar_avg_next_7d,
            features.actual_generation_wind_offshore_lead_1h,
            features.actual_generation_wind_offshore_lead_24h,
            features.actual_generation_wind_offshore_lead_7d,
            features.actual_generation_wind_offshore_avg_prev_24h,
            features.actual_generation_wind_offshore_avg_prev_7d,
            features.actual_generation_wind_offshore_avg_next_24h,
            features.actual_generation_wind_offshore_avg_next_7d,
            features.actual_generation_wind_onshore_lead_1h,
            features.actual_generation_wind_onshore_lead_24h,
            features.actual_generation_wind_onshore_lead_7d,
            features.actual_generation_wind_onshore_avg_prev_24h,
            features.actual_generation_wind_onshore_avg_prev_7d,
            features.actual_generation_wind_onshore_avg_next_24h,
            features.actual_generation_wind_onshore_avg_next_7d,
            features.day_ahead_load_total_forecast_mw_lead_1h,
            features.day_ahead_load_total_forecast_mw_lead_24h,
            features.day_ahead_load_total_forecast_mw_lead_7d,
            features.day_ahead_load_total_forecast_mw_avg_prev_24h,
            features.day_ahead_load_total_forecast_mw_stddev_prev_24h,
            features.day_ahead_load_total_forecast_mw_avg_prev_7d,
            features.day_ahead_load_total_forecast_mw_avg_next_24h,
            features.day_ahead_load_total_forecast_mw_stddev_next_24h,
            features.day_ahead_load_total_forecast_mw_avg_next_7d,
            features.day_ahead_residual_load_forecast_mw_lead_1h,
            features.day_ahead_residual_load_forecast_mw_lead_24h,
            features.day_ahead_residual_load_forecast_mw_lead_7d,
            features.day_ahead_residual_load_forecast_mw_avg_prev_24h,
            features.day_ahead_residual_load_forecast_mw_stddev_prev_24h,
            features.day_ahead_residual_load_forecast_mw_avg_prev_7d,
            features.day_ahead_residual_load_forecast_mw_avg_next_24h,
            features.day_ahead_residual_load_forecast_mw_stddev_next_24h,
            features.day_ahead_residual_load_forecast_mw_avg_next_7d,
            features.week_ahead_load_forecast_midpoint_mw_lead_1h,
            features.week_ahead_load_forecast_midpoint_mw_lead_24h,
            features.week_ahead_load_forecast_midpoint_mw_lead_7d,
            features.week_ahead_load_forecast_midpoint_mw_avg_prev_24h,
            features.week_ahead_load_forecast_midpoint_mw_stddev_prev_24h,
            features.week_ahead_load_forecast_midpoint_mw_avg_prev_7d,
            features.week_ahead_load_forecast_midpoint_mw_avg_next_24h,
            features.week_ahead_load_forecast_midpoint_mw_stddev_next_24h,
            features.week_ahead_load_forecast_midpoint_mw_avg_next_7d,
            features.day_ahead_price_eur_mwh_lead_1h,
            features.day_ahead_price_eur_mwh_lead_24h,
            features.day_ahead_price_eur_mwh_lead_7d,
            features.day_ahead_price_eur_mwh_avg_prev_24h,
            features.day_ahead_price_eur_mwh_min_prev_24h,
            features.day_ahead_price_eur_mwh_max_prev_24h,
            features.day_ahead_price_eur_mwh_stddev_prev_24h,
            features.day_ahead_price_eur_mwh_avg_prev_7d,
            features.day_ahead_price_eur_mwh_avg_next_24h,
            features.day_ahead_price_eur_mwh_min_next_24h,
            features.day_ahead_price_eur_mwh_max_next_24h,
            features.day_ahead_price_eur_mwh_stddev_next_24h,
            features.day_ahead_price_eur_mwh_avg_next_7d,
            features.rebap_preis_lead_1h,
            features.rebap_preis_lead_24h,
            features.rebap_preis_lead_7d,
            features.rebap_preis_avg_prev_24h,
            features.rebap_preis_stddev_prev_24h,
            features.rebap_preis_avg_next_24h,
            features.rebap_preis_stddev_next_24h,
            features.nrv_saldo_mw_lead_1h,
            features.nrv_saldo_mw_lead_24h,
            features.nrv_saldo_mw_lead_7d,
            features.nrv_saldo_mw_avg_prev_24h,
            features.nrv_saldo_mw_stddev_prev_24h,
            features.nrv_saldo_mw_avg_next_24h,
            features.nrv_saldo_mw_stddev_next_24h,
            features.pegel_wert_lead_1h,
            features.pegel_wert_lead_2h,
            features.pegel_wert_lead_4h,
            features.pegel_wert_lead_8h,
            features.pegel_wert_lead_16h,
            features.pegel_wert_lead_32h,
            features.pegel_wert_lead_64h,
            features.pegel_wert_lead_96h,
            features.pegel_wert_lead_168h,
            features.hourly_temperature_2m_lead_1h,
            features.hourly_temperature_2m_lead_2h,
            features.hourly_temperature_2m_lead_4h,
            features.hourly_temperature_2m_lead_8h,
            features.hourly_temperature_2m_lead_16h,
            features.hourly_temperature_2m_lead_32h,
            features.hourly_temperature_2m_lead_64h,
            features.hourly_temperature_2m_lead_96h,
            features.hourly_temperature_2m_lead_168h,
            features.hourly_et0_fao_evapotranspiration_lead_1h,
            features.hourly_et0_fao_evapotranspiration_lead_2h,
            features.hourly_et0_fao_evapotranspiration_lead_4h,
            features.hourly_et0_fao_evapotranspiration_lead_8h,
            features.hourly_et0_fao_evapotranspiration_lead_16h,
            features.hourly_et0_fao_evapotranspiration_lead_32h,
            features.hourly_et0_fao_evapotranspiration_lead_64h,
            features.hourly_et0_fao_evapotranspiration_lead_96h,
            features.hourly_et0_fao_evapotranspiration_lead_168h,
            features.hourly_rain_lead_1h,
            features.hourly_rain_lead_2h,
            features.hourly_rain_lead_4h,
            features.hourly_rain_lead_8h,
            features.hourly_rain_lead_16h,
            features.hourly_rain_lead_32h,
            features.hourly_rain_lead_64h,
            features.hourly_rain_lead_96h,
            features.hourly_rain_lead_168h,
            features.hourly_snowfall_lead_1h,
            features.hourly_snowfall_lead_2h,
            features.hourly_snowfall_lead_4h,
            features.hourly_snowfall_lead_8h,
            features.hourly_snowfall_lead_16h,
            features.hourly_snowfall_lead_32h,
            features.hourly_snowfall_lead_64h,
            features.hourly_snowfall_lead_96h,
            features.hourly_snowfall_lead_168h,
            features.hourly_snow_depth_lead_1h,
            features.hourly_snow_depth_lead_2h,
            features.hourly_snow_depth_lead_4h,
            features.hourly_snow_depth_lead_8h,
            features.hourly_snow_depth_lead_16h,
            features.hourly_snow_depth_lead_32h,
            features.hourly_snow_depth_lead_64h,
            features.hourly_snow_depth_lead_96h,
            features.hourly_snow_depth_lead_168h,
            features.hourly_dew_point_2m_lead_1h,
            features.hourly_dew_point_2m_lead_2h,
            features.hourly_dew_point_2m_lead_4h,
            features.hourly_dew_point_2m_lead_8h,
            features.hourly_dew_point_2m_lead_16h,
            features.hourly_dew_point_2m_lead_32h,
            features.hourly_dew_point_2m_lead_64h,
            features.hourly_dew_point_2m_lead_96h,
            features.hourly_dew_point_2m_lead_168h,
            features.hourly_relative_humidity_2m_lead_1h,
            features.hourly_relative_humidity_2m_lead_2h,
            features.hourly_relative_humidity_2m_lead_4h,
            features.hourly_relative_humidity_2m_lead_8h,
            features.hourly_relative_humidity_2m_lead_16h,
            features.hourly_relative_humidity_2m_lead_32h,
            features.hourly_relative_humidity_2m_lead_64h,
            features.hourly_relative_humidity_2m_lead_96h,
            features.hourly_relative_humidity_2m_lead_168h,
            features.hourly_weather_code_lead_1h,
            features.hourly_weather_code_lead_2h,
            features.hourly_weather_code_lead_4h,
            features.hourly_weather_code_lead_8h,
            features.hourly_weather_code_lead_16h,
            features.hourly_weather_code_lead_32h,
            features.hourly_weather_code_lead_64h,
            features.hourly_weather_code_lead_96h,
            features.hourly_weather_code_lead_168h,
            features.hourly_cloud_cover_lead_1h,
            features.hourly_cloud_cover_lead_2h,
            features.hourly_cloud_cover_lead_4h,
            features.hourly_cloud_cover_lead_8h,
            features.hourly_cloud_cover_lead_16h,
            features.hourly_cloud_cover_lead_32h,
            features.hourly_cloud_cover_lead_64h,
            features.hourly_cloud_cover_lead_96h,
            features.hourly_cloud_cover_lead_168h,
            features.hourly_wind_speed_10m_lead_1h,
            features.hourly_wind_speed_10m_lead_2h,
            features.hourly_wind_speed_10m_lead_4h,
            features.hourly_wind_speed_10m_lead_8h,
            features.hourly_wind_speed_10m_lead_16h,
            features.hourly_wind_speed_10m_lead_32h,
            features.hourly_wind_speed_10m_lead_64h,
            features.hourly_wind_speed_10m_lead_96h,
            features.hourly_wind_speed_10m_lead_168h,
            features.hourly_soil_temperature_0_to_7cm_lead_1h,
            features.hourly_soil_temperature_0_to_7cm_lead_2h,
            features.hourly_soil_temperature_0_to_7cm_lead_4h,
            features.hourly_soil_temperature_0_to_7cm_lead_8h,
            features.hourly_soil_temperature_0_to_7cm_lead_16h,
            features.hourly_soil_temperature_0_to_7cm_lead_32h,
            features.hourly_soil_temperature_0_to_7cm_lead_64h,
            features.hourly_soil_temperature_0_to_7cm_lead_96h,
            features.hourly_soil_temperature_0_to_7cm_lead_168h,
            features.hourly_soil_moisture_0_to_7cm_lead_1h,
            features.hourly_soil_moisture_0_to_7cm_lead_2h,
            features.hourly_soil_moisture_0_to_7cm_lead_4h,
            features.hourly_soil_moisture_0_to_7cm_lead_8h,
            features.hourly_soil_moisture_0_to_7cm_lead_16h,
            features.hourly_soil_moisture_0_to_7cm_lead_32h,
            features.hourly_soil_moisture_0_to_7cm_lead_64h,
            features.hourly_soil_moisture_0_to_7cm_lead_96h,
            features.hourly_soil_moisture_0_to_7cm_lead_168h,
            features.hourly_soil_moisture_7_to_28cm_lead_1h,
            features.hourly_soil_moisture_7_to_28cm_lead_2h,
            features.hourly_soil_moisture_7_to_28cm_lead_4h,
            features.hourly_soil_moisture_7_to_28cm_lead_8h,
            features.hourly_soil_moisture_7_to_28cm_lead_16h,
            features.hourly_soil_moisture_7_to_28cm_lead_32h,
            features.hourly_soil_moisture_7_to_28cm_lead_64h,
            features.hourly_soil_moisture_7_to_28cm_lead_96h,
            features.hourly_soil_moisture_7_to_28cm_lead_168h,
            features.hourly_soil_temperature_7_to_28cm_lead_1h,
            features.hourly_soil_temperature_7_to_28cm_lead_2h,
            features.hourly_soil_temperature_7_to_28cm_lead_4h,
            features.hourly_soil_temperature_7_to_28cm_lead_8h,
            features.hourly_soil_temperature_7_to_28cm_lead_16h,
            features.hourly_soil_temperature_7_to_28cm_lead_32h,
            features.hourly_soil_temperature_7_to_28cm_lead_64h,
            features.hourly_soil_temperature_7_to_28cm_lead_96h,
            features.hourly_soil_temperature_7_to_28cm_lead_168h,
            features.hourly_soil_moisture_28_to_100cm_lead_1h,
            features.hourly_soil_moisture_28_to_100cm_lead_2h,
            features.hourly_soil_moisture_28_to_100cm_lead_4h,
            features.hourly_soil_moisture_28_to_100cm_lead_8h,
            features.hourly_soil_moisture_28_to_100cm_lead_16h,
            features.hourly_soil_moisture_28_to_100cm_lead_32h,
            features.hourly_soil_moisture_28_to_100cm_lead_64h,
            features.hourly_soil_moisture_28_to_100cm_lead_96h,
            features.hourly_soil_moisture_28_to_100cm_lead_168h,
            features.hourly_soil_moisture_100_to_255cm_lead_1h,
            features.hourly_soil_moisture_100_to_255cm_lead_2h,
            features.hourly_soil_moisture_100_to_255cm_lead_4h,
            features.hourly_soil_moisture_100_to_255cm_lead_8h,
            features.hourly_soil_moisture_100_to_255cm_lead_16h,
            features.hourly_soil_moisture_100_to_255cm_lead_32h,
            features.hourly_soil_moisture_100_to_255cm_lead_64h,
            features.hourly_soil_moisture_100_to_255cm_lead_96h,
            features.hourly_soil_moisture_100_to_255cm_lead_168h,
            features.hourly_soil_temperature_28_to_100cm_lead_1h,
            features.hourly_soil_temperature_28_to_100cm_lead_2h,
            features.hourly_soil_temperature_28_to_100cm_lead_4h,
            features.hourly_soil_temperature_28_to_100cm_lead_8h,
            features.hourly_soil_temperature_28_to_100cm_lead_16h,
            features.hourly_soil_temperature_28_to_100cm_lead_32h,
            features.hourly_soil_temperature_28_to_100cm_lead_64h,
            features.hourly_soil_temperature_28_to_100cm_lead_96h,
            features.hourly_soil_temperature_28_to_100cm_lead_168h,
            features.hourly_soil_temperature_100_to_255cm_lead_1h,
            features.hourly_soil_temperature_100_to_255cm_lead_2h,
            features.hourly_soil_temperature_100_to_255cm_lead_4h,
            features.hourly_soil_temperature_100_to_255cm_lead_8h,
            features.hourly_soil_temperature_100_to_255cm_lead_16h,
            features.hourly_soil_temperature_100_to_255cm_lead_32h,
            features.hourly_soil_temperature_100_to_255cm_lead_64h,
            features.hourly_soil_temperature_100_to_255cm_lead_96h,
            features.hourly_soil_temperature_100_to_255cm_lead_168h,
            features.new_unplanned_outage_start_next_0_1h,
            features.new_unplanned_outage_start_next_1_2h,
            features.new_unplanned_outage_start_next_2_4h,
            features.new_unplanned_outage_start_next_4_8h,
            features.new_unplanned_outage_start_next_8_16h,
            features.new_unplanned_outage_start_next_16_32h,
            features.new_unplanned_outage_start_next_32_64h,
            features.new_unplanned_outage_start_next_64_96h,
            features.new_unplanned_outage_start_next_96_168h,
            features.unplanned_outage_active_next_0_1h,
            features.unplanned_outage_active_next_1_2h,
            features.unplanned_outage_active_next_2_4h,
            features.unplanned_outage_active_next_4_8h,
            features.unplanned_outage_active_next_8_16h,
            features.unplanned_outage_active_next_16_32h,
            features.unplanned_outage_active_next_32_64h,
            features.unplanned_outage_active_next_64_96h,
            features.unplanned_outage_active_next_96_168h
           FROM features
        )
 SELECT f.resource_eic,
    f.lat,
    f.lon,
    f.state,
    f.nearest_station_number,
    f.distance_to_station_km,
    f.psr_type,
    f.nominal_power_mw,
    f.nominal_power_mw_missing,
    f.asset_age_years,
    f.commissioned_on_missing,
    f.unplanned_outage,
    f."timestamp",
    f.is_history_warmup_hour,
    f.is_observed_study_hour,
    outage_history.new_unplanned_outage_start,
    outage_history.new_unplanned_outage_end,
    f.outage_event_active,
    f.outage_business_type,
    f.outage_nominal_power_mw,
    f.outage_available_power_mw,
    f.outage_capacity_consistent,
    f.outage_unavailable_power_mw,
    f.outage_available_power_percent,
    f.pegel_wert,
    f.pegel_wert_station_causal_zscore,
    f.smard_generation_mw,
    f.smard_generation_row_count,
    f.smard_block_count,
    f.smard_generation_quarter_count,
    f.smard_generation_available,
    f.smard_observed_hours_prev_24h,
    f.smard_observed_hours_prev_168h,
    f.is_holiday,
    f.hourly_temperature_2m,
    f.hourly_et0_fao_evapotranspiration,
    f.hourly_rain,
    f.hourly_snowfall,
    f.hourly_snow_depth,
    f.hourly_dew_point_2m,
    f.hourly_relative_humidity_2m,
    f.hourly_weather_code,
    f.hourly_cloud_cover,
    f.hourly_wind_speed_10m,
    f.hourly_soil_temperature_0_to_7cm,
    f.hourly_soil_moisture_0_to_7cm,
    f.hourly_soil_moisture_7_to_28cm,
    f.hourly_soil_temperature_7_to_28cm,
    f.hourly_soil_moisture_28_to_100cm,
    f.hourly_soil_moisture_100_to_255cm,
    f.hourly_soil_temperature_28_to_100cm,
    f.hourly_soil_temperature_100_to_255cm,
    f.forecast_hourly_temperature_2m_lead_1h,
    f.forecast_hourly_temperature_2m_lead_2h,
    f.forecast_hourly_temperature_2m_lead_4h,
    f.forecast_hourly_temperature_2m_lead_8h,
    f.forecast_hourly_temperature_2m_lead_16h,
    f.forecast_hourly_temperature_2m_lead_32h,
    f.forecast_hourly_temperature_2m_lead_64h,
    f.forecast_hourly_temperature_2m_lead_96h,
    f.forecast_hourly_temperature_2m_lead_168h,
    f.forecast_hourly_et0_fao_evapotranspiration_lead_1h,
    f.forecast_hourly_et0_fao_evapotranspiration_lead_2h,
    f.forecast_hourly_et0_fao_evapotranspiration_lead_4h,
    f.forecast_hourly_et0_fao_evapotranspiration_lead_8h,
    f.forecast_hourly_et0_fao_evapotranspiration_lead_16h,
    f.forecast_hourly_et0_fao_evapotranspiration_lead_32h,
    f.forecast_hourly_et0_fao_evapotranspiration_lead_64h,
    f.forecast_hourly_et0_fao_evapotranspiration_lead_96h,
    f.forecast_hourly_et0_fao_evapotranspiration_lead_168h,
    f.forecast_hourly_rain_lead_1h,
    f.forecast_hourly_rain_lead_2h,
    f.forecast_hourly_rain_lead_4h,
    f.forecast_hourly_rain_lead_8h,
    f.forecast_hourly_rain_lead_16h,
    f.forecast_hourly_rain_lead_32h,
    f.forecast_hourly_rain_lead_64h,
    f.forecast_hourly_rain_lead_96h,
    f.forecast_hourly_rain_lead_168h,
    f.forecast_hourly_snowfall_lead_1h,
    f.forecast_hourly_snowfall_lead_2h,
    f.forecast_hourly_snowfall_lead_4h,
    f.forecast_hourly_snowfall_lead_8h,
    f.forecast_hourly_snowfall_lead_16h,
    f.forecast_hourly_snowfall_lead_32h,
    f.forecast_hourly_snowfall_lead_64h,
    f.forecast_hourly_snowfall_lead_96h,
    f.forecast_hourly_snowfall_lead_168h,
    f.forecast_hourly_snow_depth_lead_1h,
    f.forecast_hourly_snow_depth_lead_2h,
    f.forecast_hourly_snow_depth_lead_4h,
    f.forecast_hourly_snow_depth_lead_8h,
    f.forecast_hourly_snow_depth_lead_16h,
    f.forecast_hourly_snow_depth_lead_32h,
    f.forecast_hourly_snow_depth_lead_64h,
    f.forecast_hourly_snow_depth_lead_96h,
    f.forecast_hourly_snow_depth_lead_168h,
    f.forecast_hourly_dew_point_2m_lead_1h,
    f.forecast_hourly_dew_point_2m_lead_2h,
    f.forecast_hourly_dew_point_2m_lead_4h,
    f.forecast_hourly_dew_point_2m_lead_8h,
    f.forecast_hourly_dew_point_2m_lead_16h,
    f.forecast_hourly_dew_point_2m_lead_32h,
    f.forecast_hourly_dew_point_2m_lead_64h,
    f.forecast_hourly_dew_point_2m_lead_96h,
    f.forecast_hourly_dew_point_2m_lead_168h,
    f.forecast_hourly_relative_humidity_2m_lead_1h,
    f.forecast_hourly_relative_humidity_2m_lead_2h,
    f.forecast_hourly_relative_humidity_2m_lead_4h,
    f.forecast_hourly_relative_humidity_2m_lead_8h,
    f.forecast_hourly_relative_humidity_2m_lead_16h,
    f.forecast_hourly_relative_humidity_2m_lead_32h,
    f.forecast_hourly_relative_humidity_2m_lead_64h,
    f.forecast_hourly_relative_humidity_2m_lead_96h,
    f.forecast_hourly_relative_humidity_2m_lead_168h,
    f.forecast_hourly_weather_code_lead_1h,
    f.forecast_hourly_weather_code_lead_2h,
    f.forecast_hourly_weather_code_lead_4h,
    f.forecast_hourly_weather_code_lead_8h,
    f.forecast_hourly_weather_code_lead_16h,
    f.forecast_hourly_weather_code_lead_32h,
    f.forecast_hourly_weather_code_lead_64h,
    f.forecast_hourly_weather_code_lead_96h,
    f.forecast_hourly_weather_code_lead_168h,
    f.forecast_hourly_cloud_cover_lead_1h,
    f.forecast_hourly_cloud_cover_lead_2h,
    f.forecast_hourly_cloud_cover_lead_4h,
    f.forecast_hourly_cloud_cover_lead_8h,
    f.forecast_hourly_cloud_cover_lead_16h,
    f.forecast_hourly_cloud_cover_lead_32h,
    f.forecast_hourly_cloud_cover_lead_64h,
    f.forecast_hourly_cloud_cover_lead_96h,
    f.forecast_hourly_cloud_cover_lead_168h,
    f.forecast_hourly_wind_speed_10m_lead_1h,
    f.forecast_hourly_wind_speed_10m_lead_2h,
    f.forecast_hourly_wind_speed_10m_lead_4h,
    f.forecast_hourly_wind_speed_10m_lead_8h,
    f.forecast_hourly_wind_speed_10m_lead_16h,
    f.forecast_hourly_wind_speed_10m_lead_32h,
    f.forecast_hourly_wind_speed_10m_lead_64h,
    f.forecast_hourly_wind_speed_10m_lead_96h,
    f.forecast_hourly_wind_speed_10m_lead_168h,
    f.forecast_hourly_soil_temperature_0_to_7cm_lead_1h,
    f.forecast_hourly_soil_temperature_0_to_7cm_lead_2h,
    f.forecast_hourly_soil_temperature_0_to_7cm_lead_4h,
    f.forecast_hourly_soil_temperature_0_to_7cm_lead_8h,
    f.forecast_hourly_soil_temperature_0_to_7cm_lead_16h,
    f.forecast_hourly_soil_temperature_0_to_7cm_lead_32h,
    f.forecast_hourly_soil_temperature_0_to_7cm_lead_64h,
    f.forecast_hourly_soil_temperature_0_to_7cm_lead_96h,
    f.forecast_hourly_soil_temperature_0_to_7cm_lead_168h,
    f.forecast_hourly_soil_moisture_0_to_7cm_lead_1h,
    f.forecast_hourly_soil_moisture_0_to_7cm_lead_2h,
    f.forecast_hourly_soil_moisture_0_to_7cm_lead_4h,
    f.forecast_hourly_soil_moisture_0_to_7cm_lead_8h,
    f.forecast_hourly_soil_moisture_0_to_7cm_lead_16h,
    f.forecast_hourly_soil_moisture_0_to_7cm_lead_32h,
    f.forecast_hourly_soil_moisture_0_to_7cm_lead_64h,
    f.forecast_hourly_soil_moisture_0_to_7cm_lead_96h,
    f.forecast_hourly_soil_moisture_0_to_7cm_lead_168h,
    f.forecast_hourly_soil_moisture_7_to_28cm_lead_1h,
    f.forecast_hourly_soil_moisture_7_to_28cm_lead_2h,
    f.forecast_hourly_soil_moisture_7_to_28cm_lead_4h,
    f.forecast_hourly_soil_moisture_7_to_28cm_lead_8h,
    f.forecast_hourly_soil_moisture_7_to_28cm_lead_16h,
    f.forecast_hourly_soil_moisture_7_to_28cm_lead_32h,
    f.forecast_hourly_soil_moisture_7_to_28cm_lead_64h,
    f.forecast_hourly_soil_moisture_7_to_28cm_lead_96h,
    f.forecast_hourly_soil_moisture_7_to_28cm_lead_168h,
    f.forecast_hourly_soil_temperature_7_to_28cm_lead_1h,
    f.forecast_hourly_soil_temperature_7_to_28cm_lead_2h,
    f.forecast_hourly_soil_temperature_7_to_28cm_lead_4h,
    f.forecast_hourly_soil_temperature_7_to_28cm_lead_8h,
    f.forecast_hourly_soil_temperature_7_to_28cm_lead_16h,
    f.forecast_hourly_soil_temperature_7_to_28cm_lead_32h,
    f.forecast_hourly_soil_temperature_7_to_28cm_lead_64h,
    f.forecast_hourly_soil_temperature_7_to_28cm_lead_96h,
    f.forecast_hourly_soil_temperature_7_to_28cm_lead_168h,
    f.forecast_hourly_soil_moisture_28_to_100cm_lead_1h,
    f.forecast_hourly_soil_moisture_28_to_100cm_lead_2h,
    f.forecast_hourly_soil_moisture_28_to_100cm_lead_4h,
    f.forecast_hourly_soil_moisture_28_to_100cm_lead_8h,
    f.forecast_hourly_soil_moisture_28_to_100cm_lead_16h,
    f.forecast_hourly_soil_moisture_28_to_100cm_lead_32h,
    f.forecast_hourly_soil_moisture_28_to_100cm_lead_64h,
    f.forecast_hourly_soil_moisture_28_to_100cm_lead_96h,
    f.forecast_hourly_soil_moisture_28_to_100cm_lead_168h,
    f.forecast_hourly_soil_moisture_100_to_255cm_lead_1h,
    f.forecast_hourly_soil_moisture_100_to_255cm_lead_2h,
    f.forecast_hourly_soil_moisture_100_to_255cm_lead_4h,
    f.forecast_hourly_soil_moisture_100_to_255cm_lead_8h,
    f.forecast_hourly_soil_moisture_100_to_255cm_lead_16h,
    f.forecast_hourly_soil_moisture_100_to_255cm_lead_32h,
    f.forecast_hourly_soil_moisture_100_to_255cm_lead_64h,
    f.forecast_hourly_soil_moisture_100_to_255cm_lead_96h,
    f.forecast_hourly_soil_moisture_100_to_255cm_lead_168h,
    f.forecast_hourly_soil_temperature_28_to_100cm_lead_1h,
    f.forecast_hourly_soil_temperature_28_to_100cm_lead_2h,
    f.forecast_hourly_soil_temperature_28_to_100cm_lead_4h,
    f.forecast_hourly_soil_temperature_28_to_100cm_lead_8h,
    f.forecast_hourly_soil_temperature_28_to_100cm_lead_16h,
    f.forecast_hourly_soil_temperature_28_to_100cm_lead_32h,
    f.forecast_hourly_soil_temperature_28_to_100cm_lead_64h,
    f.forecast_hourly_soil_temperature_28_to_100cm_lead_96h,
    f.forecast_hourly_soil_temperature_28_to_100cm_lead_168h,
    f.forecast_hourly_soil_temperature_100_to_255cm_lead_1h,
    f.forecast_hourly_soil_temperature_100_to_255cm_lead_2h,
    f.forecast_hourly_soil_temperature_100_to_255cm_lead_4h,
    f.forecast_hourly_soil_temperature_100_to_255cm_lead_8h,
    f.forecast_hourly_soil_temperature_100_to_255cm_lead_16h,
    f.forecast_hourly_soil_temperature_100_to_255cm_lead_32h,
    f.forecast_hourly_soil_temperature_100_to_255cm_lead_64h,
    f.forecast_hourly_soil_temperature_100_to_255cm_lead_96h,
    f.forecast_hourly_soil_temperature_100_to_255cm_lead_168h,
    f.daily_weather_code AS forecast_daily_weather_code,
    f.daily_temperature_2m_mean AS forecast_daily_temperature_2m_mean,
    f.daily_temperature_2m_max AS forecast_daily_temperature_2m_max,
    f.daily_temperature_2m_min AS forecast_daily_temperature_2m_min,
    f.daily_sunshine_duration AS forecast_daily_sunshine_duration,
    f.daily_sunrise AS forecast_daily_sunrise,
    f.daily_sunset AS forecast_daily_sunset,
    f.daily_precipitation_sum AS forecast_daily_precipitation_sum,
    f.daily_rain_sum AS forecast_daily_rain_sum,
    f.daily_snowfall_sum AS forecast_daily_snowfall_sum,
    f.daily_shortwave_radiation_sum AS forecast_daily_shortwave_radiation_sum,
    f.daily_et0_fao_evapotranspiration AS forecast_daily_et0_fao_evapotranspiration,
    f.daily_wind_speed_10m_max AS forecast_daily_wind_speed_10m_max,
    f.actual_generation_biomass,
    f.actual_generation_brown_coal,
    f.actual_generation_coal_gas,
    f.actual_generation_gas,
    f.actual_generation_hard_coal,
    f.actual_generation_oil,
    f.actual_generation_geothermal,
    f.actual_generation_hydro_pumped_storage,
    f.actual_generation_hydro_run_of_river,
    f.actual_generation_hydro_reservoir,
    f.actual_generation_nuclear,
    f.actual_generation_solar,
    f.actual_generation_waste,
    f.actual_generation_wind_offshore,
    f.actual_generation_wind_onshore,
    f.actual_generation_other,
    f.actual_generation_other_renewable,
    f.day_ahead_load_total_forecast_mw,
    f.day_ahead_solar_generation_forecast_mw,
    f.day_ahead_wind_offshore_generation_forecast_mw,
    f.day_ahead_wind_onshore_generation_forecast_mw,
    f.day_ahead_residual_load_forecast_mw,
    f.day_ahead_residual_load_share,
    f.week_ahead_load_forecast_min_mw,
    f.week_ahead_load_forecast_max_mw,
    f.week_ahead_load_forecast_midpoint_mw,
    f.day_ahead_price_eur_mwh,
    f.rebap_preis,
    f.nrv_saldo_mw,
    f.step_of_day,
    f.day_of_week,
    f.day_of_year,
    f.week_of_year,
    f.month_of_year,
    f.quarter_of_year,
    f.is_weekend,
    f.is_winter,
    f.is_summer,
    f.hour_sin,
    f.hour_cos,
    f.dow_sin,
    f.dow_cos,
    f.doy_sin,
    f.doy_cos,
    f.month_sin,
    f.month_cos,
    f.pegel_wert_lag_1h,
    f.pegel_wert_lag_24h,
    f.pegel_wert_lag_7d,
    f.pegel_wert_delta_24h,
    f.pegel_wert_delta_72h,
    f.smard_generation_mw_lag_1h,
    f.smard_generation_mw_lag_24h,
    f.smard_generation_mw_lag_7d,
    f.smard_generation_mw_avg_prev_24h,
    f.smard_generation_mw_avg_prev_7d,
    f.smard_generation_mw_min_prev_24h,
    f.smard_generation_mw_max_prev_24h,
    f.smard_generation_mw_stddev_prev_24h,
    f.smard_generation_mw_delta_prev_1h,
    f.hourly_temperature_2m_lag_1h,
    f.hourly_temperature_2m_lag_24h,
    f.hourly_temperature_2m_lag_7d,
    f.hourly_rain_lag_1h,
    f.hourly_rain_lag_24h,
    f.hourly_wind_speed_10m_lag_1h,
    f.hourly_wind_speed_10m_lag_24h,
    f.actual_generation_brown_coal_lag_1h,
    f.actual_generation_brown_coal_lag_24h,
    f.actual_generation_brown_coal_lag_7d,
    f.actual_generation_gas_lag_1h,
    f.actual_generation_gas_lag_24h,
    f.actual_generation_gas_lag_7d,
    f.actual_generation_hard_coal_lag_1h,
    f.actual_generation_hard_coal_lag_24h,
    f.actual_generation_hard_coal_lag_7d,
    f.actual_generation_hydro_run_of_river_lag_1h,
    f.actual_generation_hydro_run_of_river_lag_24h,
    f.actual_generation_hydro_run_of_river_lag_7d,
    f.actual_generation_hydro_reservoir_lag_1h,
    f.actual_generation_hydro_reservoir_lag_24h,
    f.actual_generation_hydro_reservoir_lag_7d,
    f.actual_generation_nuclear_lag_1h,
    f.actual_generation_nuclear_lag_24h,
    f.actual_generation_nuclear_lag_7d,
    f.actual_generation_solar_lag_1h,
    f.actual_generation_solar_lag_24h,
    f.actual_generation_solar_lag_7d,
    f.actual_generation_wind_offshore_lag_1h,
    f.actual_generation_wind_offshore_lag_24h,
    f.actual_generation_wind_offshore_lag_7d,
    f.actual_generation_wind_onshore_lag_1h,
    f.actual_generation_wind_onshore_lag_24h,
    f.actual_generation_wind_onshore_lag_7d,
    f.day_ahead_load_total_forecast_mw_lag_1h,
    f.day_ahead_load_total_forecast_mw_lag_24h,
    f.day_ahead_load_total_forecast_mw_lag_7d,
    f.day_ahead_residual_load_forecast_mw_lag_1h,
    f.day_ahead_residual_load_forecast_mw_lag_24h,
    f.day_ahead_residual_load_forecast_mw_lag_7d,
    f.week_ahead_load_forecast_midpoint_mw_lag_1h,
    f.week_ahead_load_forecast_midpoint_mw_lag_24h,
    f.week_ahead_load_forecast_midpoint_mw_lag_7d,
    f.day_ahead_price_eur_mwh_lag_1h,
    f.day_ahead_price_eur_mwh_lag_24h,
    f.day_ahead_price_eur_mwh_lag_7d,
    f.rebap_preis_lag_1h,
    f.rebap_preis_lag_24h,
    f.rebap_preis_lag_7d,
    f.nrv_saldo_mw_lag_1h,
    f.nrv_saldo_mw_lag_24h,
    f.nrv_saldo_mw_lag_7d,
    f.nrv_saldo_mw_avg_24h,
    f.nrv_saldo_mw_min_24h,
    f.nrv_saldo_mw_max_24h,
    f.nrv_saldo_mw_avg_7d,
    f.nrv_saldo_mw_stddev_24h,
    f.nrv_saldo_mw_stddev_7d,
    f.nrv_saldo_mw_delta_1h,
    f.nrv_saldo_mw_delta_24h,
    f.unplanned_outage_lag_1h,
    f.unplanned_outage_lag_24h,
    f.unplanned_outage_lag_7d,
    f.unplanned_outage_count_prev_24h,
    f.unplanned_outage_count_prev_7d,
    f.unplanned_outage_ratio_prev_24h,
    f.unplanned_outage_ratio_prev_7d,
    outage_history.hours_since_last_unplanned_outage_start,
    outage_history.hours_since_last_unplanned_outage_end,
    outage_history.has_observed_prior_unplanned_outage_start,
    outage_history.has_observed_prior_unplanned_outage_end,
    outage_history.unplanned_outage_starts_prev_30d,
    outage_history.unplanned_outage_starts_prev_90d,
    outage_history.unplanned_outage_starts_prev_365d,
    outage_history.unplanned_outage_ratio_prev_30d,
    outage_history.unplanned_outage_ratio_prev_90d,
    outage_history.unplanned_outage_ratio_prev_365d,
    outage_history.outage_history_observed_hours_prev_30d,
    outage_history.outage_history_observed_hours_prev_90d,
    outage_history.outage_history_observed_hours_prev_365d,
    outage_history.outage_history_365d_complete,
    a.pegel_wert_24h_avg,
    a.pegel_relativer_rang,
    a.monthly_quantile_class,
    a.overall_quantile_class,
    a.hourly_temperature_2m AS analytics_hourly_temperature_2m,
    a.hourly_et0_fao_evapotranspiration AS analytics_hourly_et0_fao_evapotranspiration,
    a.hourly_rain AS analytics_hourly_rain,
    a.hourly_snowfall AS analytics_hourly_snowfall,
    a.hourly_snow_depth AS analytics_hourly_snow_depth,
    a.hourly_dew_point_2m AS analytics_hourly_dew_point_2m,
    a.hourly_relative_humidity_2m AS analytics_hourly_relative_humidity_2m,
    a.hourly_weather_code AS analytics_hourly_weather_code,
    a.hourly_cloud_cover AS analytics_hourly_cloud_cover,
    a.hourly_wind_speed_10m AS analytics_hourly_wind_speed_10m,
    a.hourly_soil_temperature_0_to_7cm AS analytics_hourly_soil_temperature_0_to_7cm,
    a.hourly_soil_moisture_0_to_7cm AS analytics_hourly_soil_moisture_0_to_7cm,
    a.hourly_soil_moisture_7_to_28cm AS analytics_hourly_soil_moisture_7_to_28cm,
    a.hourly_soil_temperature_7_to_28cm AS analytics_hourly_soil_temperature_7_to_28cm,
    a.hourly_soil_moisture_28_to_100cm AS analytics_hourly_soil_moisture_28_to_100cm,
    a.hourly_soil_moisture_100_to_255cm AS analytics_hourly_soil_moisture_100_to_255cm,
    a.hourly_soil_temperature_28_to_100cm AS analytics_hourly_soil_temperature_28_to_100cm,
    a.hourly_soil_temperature_100_to_255cm AS analytics_hourly_soil_temperature_100_to_255cm,
    a.daily_weather_code AS analytics_daily_weather_code,
    a.daily_temperature_2m_mean AS analytics_daily_temperature_2m_mean,
    a.daily_temperature_2m_max AS analytics_daily_temperature_2m_max,
    a.daily_temperature_2m_min AS analytics_daily_temperature_2m_min,
    a.daily_sunshine_duration AS analytics_daily_sunshine_duration,
    a.daily_precipitation_sum AS analytics_daily_precipitation_sum,
    a.daily_rain_sum AS analytics_daily_rain_sum,
    a.daily_snowfall_sum AS analytics_daily_snowfall_sum,
    a.daily_shortwave_radiation_sum AS analytics_daily_shortwave_radiation_sum,
    a.daily_et0_fao_evapotranspiration AS analytics_daily_et0_fao_evapotranspiration,
    a.daily_wind_speed_10m_max AS analytics_daily_wind_speed_10m_max,
    a.unplanned_outage_count_prev_24h AS analytics_unplanned_outage_count_prev_24h,
    a.unplanned_outage_count_prev_7d AS analytics_unplanned_outage_count_prev_7d,
    a.unplanned_outage_ratio_prev_24h AS analytics_unplanned_outage_ratio_prev_24h,
    a.unplanned_outage_ratio_prev_7d AS analytics_unplanned_outage_ratio_prev_7d,
    a.pegel_wert_avg_prev_24h,
    a.pegel_wert_min_prev_24h,
    a.pegel_wert_max_prev_24h,
    a.pegel_wert_stddev_prev_24h,
    a.pegel_wert_avg_prev_7d,
    a.pegel_wert_stddev_prev_7d,
    a.pegel_wert_avg_next_24h,
    a.pegel_wert_min_next_24h,
    a.pegel_wert_max_next_24h,
    a.pegel_wert_stddev_next_24h,
    a.pegel_wert_avg_next_7d,
    a.pegel_wert_stddev_next_7d,
    a.pegel_wert_delta_prev_1h,
    a.pegel_wert_delta_next_1h,
    a.hourly_temperature_2m_lag_1h AS analytics_hourly_temperature_2m_lag_1h,
    a.hourly_temperature_2m_lag_24h AS analytics_hourly_temperature_2m_lag_24h,
    a.hourly_temperature_2m_lag_7d AS analytics_hourly_temperature_2m_lag_7d,
    a.hourly_temperature_2m_avg_prev_24h,
    a.hourly_temperature_2m_min_prev_24h,
    a.hourly_temperature_2m_max_prev_24h,
    a.hourly_temperature_2m_stddev_prev_24h,
    a.hourly_temperature_2m_avg_prev_7d,
    a.hourly_temperature_2m_stddev_prev_7d,
    a.hourly_temperature_2m_avg_next_24h,
    a.hourly_temperature_2m_min_next_24h,
    a.hourly_temperature_2m_max_next_24h,
    a.hourly_temperature_2m_stddev_next_24h,
    a.hourly_temperature_2m_avg_next_7d,
    a.hourly_temperature_2m_stddev_next_7d,
    a.hourly_temperature_2m_delta_prev_1h,
    a.hourly_temperature_2m_delta_next_1h,
    a.hourly_rain_lag_1h AS analytics_hourly_rain_lag_1h,
    a.hourly_rain_lag_24h AS analytics_hourly_rain_lag_24h,
    a.hourly_rain_lag_7d,
    a.hourly_rain_avg_prev_24h,
    a.hourly_rain_sum_prev_24h,
    a.hourly_rain_max_prev_24h,
    a.hourly_rain_avg_prev_7d,
    a.hourly_rain_sum_prev_7d,
    a.hourly_rain_avg_next_24h,
    a.hourly_rain_sum_next_24h,
    a.hourly_rain_max_next_24h,
    a.hourly_rain_avg_next_7d,
    a.hourly_rain_sum_next_7d,
    a.hourly_wind_speed_10m_lag_1h AS analytics_hourly_wind_speed_10m_lag_1h,
    a.hourly_wind_speed_10m_lag_24h AS analytics_hourly_wind_speed_10m_lag_24h,
    a.hourly_wind_speed_10m_lag_7d,
    a.hourly_wind_speed_10m_avg_prev_24h,
    a.hourly_wind_speed_10m_max_prev_24h,
    a.hourly_wind_speed_10m_stddev_prev_24h,
    a.hourly_wind_speed_10m_avg_prev_7d,
    a.hourly_wind_speed_10m_stddev_prev_7d,
    a.hourly_wind_speed_10m_avg_next_24h,
    a.hourly_wind_speed_10m_max_next_24h,
    a.hourly_wind_speed_10m_stddev_next_24h,
    a.hourly_wind_speed_10m_avg_next_7d,
    a.hourly_wind_speed_10m_stddev_next_7d,
    a.actual_generation_brown_coal_lead_1h,
    a.actual_generation_brown_coal_lead_24h,
    a.actual_generation_brown_coal_lead_7d,
    a.actual_generation_brown_coal_avg_prev_24h,
    a.actual_generation_brown_coal_avg_prev_7d,
    a.actual_generation_brown_coal_avg_next_24h,
    a.actual_generation_brown_coal_avg_next_7d,
    a.actual_generation_gas_lead_1h,
    a.actual_generation_gas_lead_24h,
    a.actual_generation_gas_lead_7d,
    a.actual_generation_gas_avg_prev_24h,
    a.actual_generation_gas_avg_prev_7d,
    a.actual_generation_gas_avg_next_24h,
    a.actual_generation_gas_avg_next_7d,
    a.actual_generation_hard_coal_lead_1h,
    a.actual_generation_hard_coal_lead_24h,
    a.actual_generation_hard_coal_lead_7d,
    a.actual_generation_hard_coal_avg_prev_24h,
    a.actual_generation_hard_coal_avg_prev_7d,
    a.actual_generation_hard_coal_avg_next_24h,
    a.actual_generation_hard_coal_avg_next_7d,
    a.actual_generation_hydro_run_of_river_lead_1h,
    a.actual_generation_hydro_run_of_river_lead_24h,
    a.actual_generation_hydro_run_of_river_lead_7d,
    a.actual_generation_hydro_run_of_river_avg_prev_24h,
    a.actual_generation_hydro_run_of_river_avg_prev_7d,
    a.actual_generation_hydro_run_of_river_avg_next_24h,
    a.actual_generation_hydro_run_of_river_avg_next_7d,
    a.actual_generation_hydro_reservoir_lead_1h,
    a.actual_generation_hydro_reservoir_lead_24h,
    a.actual_generation_hydro_reservoir_lead_7d,
    a.actual_generation_hydro_reservoir_avg_prev_24h,
    a.actual_generation_hydro_reservoir_avg_prev_7d,
    a.actual_generation_hydro_reservoir_avg_next_24h,
    a.actual_generation_hydro_reservoir_avg_next_7d,
    a.actual_generation_nuclear_lead_1h,
    a.actual_generation_nuclear_lead_24h,
    a.actual_generation_nuclear_lead_7d,
    a.actual_generation_nuclear_avg_prev_24h,
    a.actual_generation_nuclear_avg_prev_7d,
    a.actual_generation_nuclear_avg_next_24h,
    a.actual_generation_nuclear_avg_next_7d,
    a.actual_generation_solar_lead_1h,
    a.actual_generation_solar_lead_24h,
    a.actual_generation_solar_lead_7d,
    a.actual_generation_solar_avg_prev_24h,
    a.actual_generation_solar_avg_prev_7d,
    a.actual_generation_solar_avg_next_24h,
    a.actual_generation_solar_avg_next_7d,
    a.actual_generation_wind_offshore_lead_1h,
    a.actual_generation_wind_offshore_lead_24h,
    a.actual_generation_wind_offshore_lead_7d,
    a.actual_generation_wind_offshore_avg_prev_24h,
    a.actual_generation_wind_offshore_avg_prev_7d,
    a.actual_generation_wind_offshore_avg_next_24h,
    a.actual_generation_wind_offshore_avg_next_7d,
    a.actual_generation_wind_onshore_lead_1h,
    a.actual_generation_wind_onshore_lead_24h,
    a.actual_generation_wind_onshore_lead_7d,
    a.actual_generation_wind_onshore_avg_prev_24h,
    a.actual_generation_wind_onshore_avg_prev_7d,
    a.actual_generation_wind_onshore_avg_next_24h,
    a.actual_generation_wind_onshore_avg_next_7d,
    a.day_ahead_load_total_forecast_mw_lead_1h,
    a.day_ahead_load_total_forecast_mw_lead_24h,
    a.day_ahead_load_total_forecast_mw_lead_7d,
    a.day_ahead_load_total_forecast_mw_avg_prev_24h,
    a.day_ahead_load_total_forecast_mw_stddev_prev_24h,
    a.day_ahead_load_total_forecast_mw_avg_prev_7d,
    a.day_ahead_load_total_forecast_mw_avg_next_24h,
    a.day_ahead_load_total_forecast_mw_stddev_next_24h,
    a.day_ahead_load_total_forecast_mw_avg_next_7d,
    a.day_ahead_residual_load_forecast_mw_lead_1h,
    a.day_ahead_residual_load_forecast_mw_lead_24h,
    a.day_ahead_residual_load_forecast_mw_lead_7d,
    a.day_ahead_residual_load_forecast_mw_avg_prev_24h,
    a.day_ahead_residual_load_forecast_mw_stddev_prev_24h,
    a.day_ahead_residual_load_forecast_mw_avg_prev_7d,
    a.day_ahead_residual_load_forecast_mw_avg_next_24h,
    a.day_ahead_residual_load_forecast_mw_stddev_next_24h,
    a.day_ahead_residual_load_forecast_mw_avg_next_7d,
    a.week_ahead_load_forecast_midpoint_mw_lead_1h,
    a.week_ahead_load_forecast_midpoint_mw_lead_24h,
    a.week_ahead_load_forecast_midpoint_mw_lead_7d,
    a.week_ahead_load_forecast_midpoint_mw_avg_prev_24h,
    a.week_ahead_load_forecast_midpoint_mw_stddev_prev_24h,
    a.week_ahead_load_forecast_midpoint_mw_avg_prev_7d,
    a.week_ahead_load_forecast_midpoint_mw_avg_next_24h,
    a.week_ahead_load_forecast_midpoint_mw_stddev_next_24h,
    a.week_ahead_load_forecast_midpoint_mw_avg_next_7d,
    a.day_ahead_price_eur_mwh_lead_1h,
    a.day_ahead_price_eur_mwh_lead_24h,
    a.day_ahead_price_eur_mwh_lead_7d,
    a.day_ahead_price_eur_mwh_avg_prev_24h,
    a.day_ahead_price_eur_mwh_min_prev_24h,
    a.day_ahead_price_eur_mwh_max_prev_24h,
    a.day_ahead_price_eur_mwh_stddev_prev_24h,
    a.day_ahead_price_eur_mwh_avg_prev_7d,
    a.day_ahead_price_eur_mwh_avg_next_24h,
    a.day_ahead_price_eur_mwh_min_next_24h,
    a.day_ahead_price_eur_mwh_max_next_24h,
    a.day_ahead_price_eur_mwh_stddev_next_24h,
    a.day_ahead_price_eur_mwh_avg_next_7d,
    a.rebap_preis_lead_1h,
    a.rebap_preis_lead_24h,
    a.rebap_preis_lead_7d,
    a.rebap_preis_avg_prev_24h,
    a.rebap_preis_stddev_prev_24h,
    a.rebap_preis_avg_next_24h,
    a.rebap_preis_stddev_next_24h,
    a.nrv_saldo_mw_lead_1h,
    a.nrv_saldo_mw_lead_24h,
    a.nrv_saldo_mw_lead_7d,
    a.nrv_saldo_mw_avg_prev_24h,
    a.nrv_saldo_mw_stddev_prev_24h,
    a.nrv_saldo_mw_avg_next_24h,
    a.nrv_saldo_mw_stddev_next_24h,
    a.pegel_wert_lead_1h,
    a.pegel_wert_lead_2h,
    a.pegel_wert_lead_4h,
    a.pegel_wert_lead_8h,
    a.pegel_wert_lead_16h,
    a.pegel_wert_lead_32h,
    a.pegel_wert_lead_64h,
    a.pegel_wert_lead_96h,
    a.pegel_wert_lead_168h,
    a.hourly_temperature_2m_lead_1h,
    a.hourly_temperature_2m_lead_2h,
    a.hourly_temperature_2m_lead_4h,
    a.hourly_temperature_2m_lead_8h,
    a.hourly_temperature_2m_lead_16h,
    a.hourly_temperature_2m_lead_32h,
    a.hourly_temperature_2m_lead_64h,
    a.hourly_temperature_2m_lead_96h,
    a.hourly_temperature_2m_lead_168h,
    a.hourly_et0_fao_evapotranspiration_lead_1h,
    a.hourly_et0_fao_evapotranspiration_lead_2h,
    a.hourly_et0_fao_evapotranspiration_lead_4h,
    a.hourly_et0_fao_evapotranspiration_lead_8h,
    a.hourly_et0_fao_evapotranspiration_lead_16h,
    a.hourly_et0_fao_evapotranspiration_lead_32h,
    a.hourly_et0_fao_evapotranspiration_lead_64h,
    a.hourly_et0_fao_evapotranspiration_lead_96h,
    a.hourly_et0_fao_evapotranspiration_lead_168h,
    a.hourly_rain_lead_1h,
    a.hourly_rain_lead_2h,
    a.hourly_rain_lead_4h,
    a.hourly_rain_lead_8h,
    a.hourly_rain_lead_16h,
    a.hourly_rain_lead_32h,
    a.hourly_rain_lead_64h,
    a.hourly_rain_lead_96h,
    a.hourly_rain_lead_168h,
    a.hourly_snowfall_lead_1h,
    a.hourly_snowfall_lead_2h,
    a.hourly_snowfall_lead_4h,
    a.hourly_snowfall_lead_8h,
    a.hourly_snowfall_lead_16h,
    a.hourly_snowfall_lead_32h,
    a.hourly_snowfall_lead_64h,
    a.hourly_snowfall_lead_96h,
    a.hourly_snowfall_lead_168h,
    a.hourly_snow_depth_lead_1h,
    a.hourly_snow_depth_lead_2h,
    a.hourly_snow_depth_lead_4h,
    a.hourly_snow_depth_lead_8h,
    a.hourly_snow_depth_lead_16h,
    a.hourly_snow_depth_lead_32h,
    a.hourly_snow_depth_lead_64h,
    a.hourly_snow_depth_lead_96h,
    a.hourly_snow_depth_lead_168h,
    a.hourly_dew_point_2m_lead_1h,
    a.hourly_dew_point_2m_lead_2h,
    a.hourly_dew_point_2m_lead_4h,
    a.hourly_dew_point_2m_lead_8h,
    a.hourly_dew_point_2m_lead_16h,
    a.hourly_dew_point_2m_lead_32h,
    a.hourly_dew_point_2m_lead_64h,
    a.hourly_dew_point_2m_lead_96h,
    a.hourly_dew_point_2m_lead_168h,
    a.hourly_relative_humidity_2m_lead_1h,
    a.hourly_relative_humidity_2m_lead_2h,
    a.hourly_relative_humidity_2m_lead_4h,
    a.hourly_relative_humidity_2m_lead_8h,
    a.hourly_relative_humidity_2m_lead_16h,
    a.hourly_relative_humidity_2m_lead_32h,
    a.hourly_relative_humidity_2m_lead_64h,
    a.hourly_relative_humidity_2m_lead_96h,
    a.hourly_relative_humidity_2m_lead_168h,
    a.hourly_weather_code_lead_1h,
    a.hourly_weather_code_lead_2h,
    a.hourly_weather_code_lead_4h,
    a.hourly_weather_code_lead_8h,
    a.hourly_weather_code_lead_16h,
    a.hourly_weather_code_lead_32h,
    a.hourly_weather_code_lead_64h,
    a.hourly_weather_code_lead_96h,
    a.hourly_weather_code_lead_168h,
    a.hourly_cloud_cover_lead_1h,
    a.hourly_cloud_cover_lead_2h,
    a.hourly_cloud_cover_lead_4h,
    a.hourly_cloud_cover_lead_8h,
    a.hourly_cloud_cover_lead_16h,
    a.hourly_cloud_cover_lead_32h,
    a.hourly_cloud_cover_lead_64h,
    a.hourly_cloud_cover_lead_96h,
    a.hourly_cloud_cover_lead_168h,
    a.hourly_wind_speed_10m_lead_1h,
    a.hourly_wind_speed_10m_lead_2h,
    a.hourly_wind_speed_10m_lead_4h,
    a.hourly_wind_speed_10m_lead_8h,
    a.hourly_wind_speed_10m_lead_16h,
    a.hourly_wind_speed_10m_lead_32h,
    a.hourly_wind_speed_10m_lead_64h,
    a.hourly_wind_speed_10m_lead_96h,
    a.hourly_wind_speed_10m_lead_168h,
    a.hourly_soil_temperature_0_to_7cm_lead_1h,
    a.hourly_soil_temperature_0_to_7cm_lead_2h,
    a.hourly_soil_temperature_0_to_7cm_lead_4h,
    a.hourly_soil_temperature_0_to_7cm_lead_8h,
    a.hourly_soil_temperature_0_to_7cm_lead_16h,
    a.hourly_soil_temperature_0_to_7cm_lead_32h,
    a.hourly_soil_temperature_0_to_7cm_lead_64h,
    a.hourly_soil_temperature_0_to_7cm_lead_96h,
    a.hourly_soil_temperature_0_to_7cm_lead_168h,
    a.hourly_soil_moisture_0_to_7cm_lead_1h,
    a.hourly_soil_moisture_0_to_7cm_lead_2h,
    a.hourly_soil_moisture_0_to_7cm_lead_4h,
    a.hourly_soil_moisture_0_to_7cm_lead_8h,
    a.hourly_soil_moisture_0_to_7cm_lead_16h,
    a.hourly_soil_moisture_0_to_7cm_lead_32h,
    a.hourly_soil_moisture_0_to_7cm_lead_64h,
    a.hourly_soil_moisture_0_to_7cm_lead_96h,
    a.hourly_soil_moisture_0_to_7cm_lead_168h,
    a.hourly_soil_moisture_7_to_28cm_lead_1h,
    a.hourly_soil_moisture_7_to_28cm_lead_2h,
    a.hourly_soil_moisture_7_to_28cm_lead_4h,
    a.hourly_soil_moisture_7_to_28cm_lead_8h,
    a.hourly_soil_moisture_7_to_28cm_lead_16h,
    a.hourly_soil_moisture_7_to_28cm_lead_32h,
    a.hourly_soil_moisture_7_to_28cm_lead_64h,
    a.hourly_soil_moisture_7_to_28cm_lead_96h,
    a.hourly_soil_moisture_7_to_28cm_lead_168h,
    a.hourly_soil_temperature_7_to_28cm_lead_1h,
    a.hourly_soil_temperature_7_to_28cm_lead_2h,
    a.hourly_soil_temperature_7_to_28cm_lead_4h,
    a.hourly_soil_temperature_7_to_28cm_lead_8h,
    a.hourly_soil_temperature_7_to_28cm_lead_16h,
    a.hourly_soil_temperature_7_to_28cm_lead_32h,
    a.hourly_soil_temperature_7_to_28cm_lead_64h,
    a.hourly_soil_temperature_7_to_28cm_lead_96h,
    a.hourly_soil_temperature_7_to_28cm_lead_168h,
    a.hourly_soil_moisture_28_to_100cm_lead_1h,
    a.hourly_soil_moisture_28_to_100cm_lead_2h,
    a.hourly_soil_moisture_28_to_100cm_lead_4h,
    a.hourly_soil_moisture_28_to_100cm_lead_8h,
    a.hourly_soil_moisture_28_to_100cm_lead_16h,
    a.hourly_soil_moisture_28_to_100cm_lead_32h,
    a.hourly_soil_moisture_28_to_100cm_lead_64h,
    a.hourly_soil_moisture_28_to_100cm_lead_96h,
    a.hourly_soil_moisture_28_to_100cm_lead_168h,
    a.hourly_soil_moisture_100_to_255cm_lead_1h,
    a.hourly_soil_moisture_100_to_255cm_lead_2h,
    a.hourly_soil_moisture_100_to_255cm_lead_4h,
    a.hourly_soil_moisture_100_to_255cm_lead_8h,
    a.hourly_soil_moisture_100_to_255cm_lead_16h,
    a.hourly_soil_moisture_100_to_255cm_lead_32h,
    a.hourly_soil_moisture_100_to_255cm_lead_64h,
    a.hourly_soil_moisture_100_to_255cm_lead_96h,
    a.hourly_soil_moisture_100_to_255cm_lead_168h,
    a.hourly_soil_temperature_28_to_100cm_lead_1h,
    a.hourly_soil_temperature_28_to_100cm_lead_2h,
    a.hourly_soil_temperature_28_to_100cm_lead_4h,
    a.hourly_soil_temperature_28_to_100cm_lead_8h,
    a.hourly_soil_temperature_28_to_100cm_lead_16h,
    a.hourly_soil_temperature_28_to_100cm_lead_32h,
    a.hourly_soil_temperature_28_to_100cm_lead_64h,
    a.hourly_soil_temperature_28_to_100cm_lead_96h,
    a.hourly_soil_temperature_28_to_100cm_lead_168h,
    a.hourly_soil_temperature_100_to_255cm_lead_1h,
    a.hourly_soil_temperature_100_to_255cm_lead_2h,
    a.hourly_soil_temperature_100_to_255cm_lead_4h,
    a.hourly_soil_temperature_100_to_255cm_lead_8h,
    a.hourly_soil_temperature_100_to_255cm_lead_16h,
    a.hourly_soil_temperature_100_to_255cm_lead_32h,
    a.hourly_soil_temperature_100_to_255cm_lead_64h,
    a.hourly_soil_temperature_100_to_255cm_lead_96h,
    a.hourly_soil_temperature_100_to_255cm_lead_168h,
    a.new_unplanned_outage_start_next_0_1h,
    a.new_unplanned_outage_start_next_1_2h,
    a.new_unplanned_outage_start_next_2_4h,
    a.new_unplanned_outage_start_next_4_8h,
    a.new_unplanned_outage_start_next_8_16h,
    a.new_unplanned_outage_start_next_16_32h,
    a.new_unplanned_outage_start_next_32_64h,
    a.new_unplanned_outage_start_next_64_96h,
    a.new_unplanned_outage_start_next_96_168h,
    a.unplanned_outage_active_next_0_1h,
    a.unplanned_outage_active_next_1_2h,
    a.unplanned_outage_active_next_2_4h,
    a.unplanned_outage_active_next_4_8h,
    a.unplanned_outage_active_next_8_16h,
    a.unplanned_outage_active_next_16_32h,
    a.unplanned_outage_active_next_32_64h,
    a.unplanned_outage_active_next_64_96h,
    a.unplanned_outage_active_next_96_168h
   FROM historical_features f
     LEFT JOIN analytics_features a ON a.resource_eic = f.resource_eic AND a."timestamp" = f."timestamp"
     LEFT JOIN outage_history_features outage_history ON outage_history.resource_eic = f.resource_eic AND outage_history."timestamp" = f."timestamp";
```

<a id="analytics-timeseries_history_warmup"></a>

## analytics.timeseries_history_warmup

- Type: `VIEW`
- Columns: `2`
- Rows: `613200`
- Comment: Dense 2015 resource-hour grid used only as pre-study outage-history support. analytics.timeseries joins source payloads onto these keys; final model views begin at 2016-01-01 Europe/Berlin.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` | Resource in the fixed evaluable power-plant cohort. |
| 2 | `timestamp` | `timestamp with time zone` | Hourly Europe/Berlin 2015 warm-up key stored as TIMESTAMPTZ. |

### Definition

```sql
WITH study_resources AS (
         SELECT DISTINCT matches.resource_eic
           FROM geo.evaluable_power_plant_gauge_station_matches matches
          WHERE matches.resource_eic IS NOT NULL
        ), bounds AS (
         SELECT '2015-01-01 00:00:00+01'::timestamp with time zone AS warmup_start,
            '2016-01-01 00:00:00+01'::timestamp with time zone AS study_start
        )
 SELECT resources.resource_eic,
    hours."timestamp"
   FROM study_resources resources
     CROSS JOIN bounds
     CROSS JOIN LATERAL generate_series(bounds.warmup_start, bounds.study_start - '01:00:00'::interval, '01:00:00'::interval) hours("timestamp");
```

<a id="entsoe-day_ahead_load_processed"></a>

## entsoe.day_ahead_load_processed

- Type: `MATERIALIZED VIEW`
- Columns: `6`
- Rows: `385728`
- Comment: Database-owned A01 total-load forward fill and residual-load calculation in MW; renewable source nulls are not imputed.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `total_forecast_mw` | `double precision` |  |
| 3 | `solar_mw` | `double precision` |  |
| 4 | `wind_offshore_mw` | `double precision` |  |
| 5 | `wind_onshore_mw` | `double precision` |  |
| 6 | `residual_load_mw` | `double precision` |  |

### Definition

```sql
WITH gap_filled AS (
         SELECT raw."timestamp",
            count(raw.total_forecast_mw) OVER (ORDER BY raw."timestamp") AS total_load_group,
            raw.total_forecast_mw,
            raw.solar_forecast_mw,
            raw.wind_offshore_forecast_mw,
            raw.wind_onshore_forecast_mw
           FROM entsoe.day_ahead_load_forecast_dedicated_renewables raw
        ), forward_filled AS (
         SELECT gap_filled."timestamp",
            first_value(gap_filled.total_forecast_mw) OVER (PARTITION BY gap_filled.total_load_group ORDER BY gap_filled."timestamp") AS total_forecast_mw,
            gap_filled.solar_forecast_mw AS solar_mw,
            gap_filled.wind_offshore_forecast_mw AS wind_offshore_mw,
            gap_filled.wind_onshore_forecast_mw AS wind_onshore_mw
           FROM gap_filled
        )
 SELECT "timestamp",
    total_forecast_mw,
    solar_mw,
    wind_offshore_mw,
    wind_onshore_mw,
    total_forecast_mw - (solar_mw + wind_offshore_mw + wind_onshore_mw) AS residual_load_mw
   FROM forward_filled
  ORDER BY "timestamp";
```

<a id="entsoe-day_ahead_prices_15min"></a>

## entsoe.day_ahead_prices_15min

- Type: `MATERIALIZED VIEW`
- Columns: `2`
- Rows: `385348`
- Comment: Exact 15-minute ENTSO-E day-ahead price raster: hourly prices are expanded before delivery day 2025-10-01; native 15-minute prices are preserved from that delivery day.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `price_eur_mwh` | `double precision` |  |

### Definition

```sql
SELECT expanded."timestamp",
    source.price_eur_mwh
   FROM entsoe.day_ahead_prices source
     CROSS JOIN LATERAL generate_series(source."timestamp", source."timestamp" + '00:45:00'::interval, '00:15:00'::interval) expanded("timestamp")
  WHERE source."timestamp" < '2025-10-01 00:00:00+02'::timestamp with time zone
UNION ALL
 SELECT source."timestamp",
    source.price_eur_mwh
   FROM entsoe.day_ahead_prices source
  WHERE source."timestamp" >= '2025-10-01 00:00:00+02'::timestamp with time zone;
```

<a id="entsoe-unavailability_timeseries"></a>

## entsoe.unavailability_timeseries

- Type: `MATERIALIZED VIEW`
- Columns: `9`
- Rows: `44537358`
- Comment: Canonical UTC 15-minute outage-bucket time series expanded from latest ENTSO-E unavailability periods and clipped at the 2015 warm-up boundary. A bucket exists exactly when its half-open quarter-hour has positive overlap with the clipped event period, including off-grid starts/ends and short carried-in tails.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `m_rid` | `character varying(50)` |  |
| 2 | `created_at` | `timestamp with time zone` |  |
| 3 | `timestamp` | `timestamp with time zone` |  |
| 4 | `doc_type` | `text` |  |
| 5 | `business_type` | `text` |  |
| 6 | `resource_name` | `text` |  |
| 7 | `resource_eic` | `text` |  |
| 8 | `nominal_power_mw` | `numeric` |  |
| 9 | `available_mw` | `numeric` |  |

### Definition

```sql
SELECT latest.m_rid,
    latest.created_at,
    ts.ts AS "timestamp",
    latest.doc_type,
    latest.business_type,
    latest.resource_name,
    latest.resource_eic,
    latest.nominal_power_mw,
    latest.available_mw
   FROM entsoe.unavailability_latest latest
     CROSS JOIN LATERAL ( SELECT GREATEST(latest.period_start, '2015-01-01 00:00:00+01'::timestamp with time zone) AS clipped_period_start) clipped
     CROSS JOIN LATERAL generate_series(date_bin('00:15:00'::interval, clipped.clipped_period_start, '1970-01-01 01:00:00+01'::timestamp with time zone), date_bin('00:15:00'::interval, latest.period_end - '00:00:00.000001'::interval, '1970-01-01 01:00:00+01'::timestamp with time zone), '00:15:00'::interval) ts(ts)
  WHERE latest.period_end > clipped.clipped_period_start;
```

<a id="entsoe-unavailability_timeseries_cleaned"></a>

## entsoe.unavailability_timeseries_cleaned

- Type: `MATERIALIZED VIEW`
- Columns: `9`
- Rows: `21012950`
- Comment: Deduplicated 15-minute outage time series, prioritizing unplanned outages, stronger capacity reductions, and newer source documents.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `m_rid` | `character varying(50)` |  |
| 2 | `created_at` | `timestamp with time zone` |  |
| 3 | `timestamp` | `timestamp with time zone` |  |
| 4 | `doc_type` | `text` |  |
| 5 | `business_type` | `text` |  |
| 6 | `resource_name` | `text` |  |
| 7 | `resource_eic` | `text` |  |
| 8 | `nominal_power_mw` | `numeric` |  |
| 9 | `available_mw` | `numeric` |  |

### Definition

```sql
SELECT DISTINCT ON (resource_eic, "timestamp") m_rid,
    created_at,
    "timestamp",
    doc_type,
    business_type,
    resource_name,
    resource_eic,
    nominal_power_mw,
    available_mw
   FROM entsoe.unavailability_timeseries
  ORDER BY resource_eic, "timestamp", (
        CASE
            WHEN business_type = 'Unplanned outage'::text THEN 0
            WHEN business_type = 'Planned maintenance'::text THEN 1
            ELSE 2
        END), available_mw, created_at DESC NULLS LAST, m_rid;
```

<a id="entsoe-actual_generation"></a>

## entsoe.actual_generation

- Type: `TABLE`
- Columns: `31`
- Rows: `385728`
- Comment: Raw ENTSO-E actual generation data by timestamp and energy carrier.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `Biomass_Actual Aggregated` | `double precision` |  |
| 3 | `Fossil Brown coal/Lignite_Actual Aggregated` | `double precision` |  |
| 4 | `Fossil Brown coal/Lignite_Actual Consumption` | `double precision` |  |
| 5 | `Fossil Coal-derived gas_Actual Aggregated` | `double precision` |  |
| 6 | `Fossil Coal-derived gas_Actual Consumption` | `double precision` |  |
| 7 | `Fossil Gas_Actual Aggregated` | `double precision` |  |
| 8 | `Fossil Gas_Actual Consumption` | `double precision` |  |
| 9 | `Fossil Hard coal_Actual Aggregated` | `double precision` |  |
| 10 | `Fossil Hard coal_Actual Consumption` | `double precision` |  |
| 11 | `Fossil Oil_Actual Aggregated` | `double precision` |  |
| 12 | `Fossil Oil_Actual Consumption` | `double precision` |  |
| 13 | `Geothermal_Actual Aggregated` | `double precision` |  |
| 14 | `Hydro Pumped Storage_Actual Aggregated` | `double precision` |  |
| 15 | `Hydro Pumped Storage_Actual Consumption` | `double precision` |  |
| 16 | `Hydro Run-of-river and poundage_Actual Aggregated` | `double precision` |  |
| 17 | `Hydro Run-of-river and poundage_Actual Consumption` | `double precision` |  |
| 18 | `Hydro Water Reservoir_Actual Aggregated` | `double precision` |  |
| 19 | `Hydro Water Reservoir_Actual Consumption` | `double precision` |  |
| 20 | `Nuclear_Actual Aggregated` | `double precision` |  |
| 21 | `Nuclear_Actual Consumption` | `double precision` |  |
| 22 | `Other_Actual Aggregated` | `double precision` |  |
| 23 | `Other renewable_Actual Aggregated` | `double precision` |  |
| 24 | `Solar_Actual Aggregated` | `double precision` |  |
| 25 | `Waste_Actual Aggregated` | `double precision` |  |
| 26 | `Waste_Actual Consumption` | `double precision` |  |
| 27 | `Wind Offshore_Actual Aggregated` | `double precision` |  |
| 28 | `Wind Onshore_Actual Aggregated` | `double precision` |  |
| 29 | `Solar_Actual Consumption` | `double precision` |  |
| 30 | `Other renewable_Actual Consumption` | `double precision` |  |
| 31 | `Wind Onshore_Actual Consumption` | `double precision` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="entsoe-allocated_eic_codes"></a>

## entsoe.allocated_eic_codes

- Type: `TABLE`
- Columns: `14`
- Rows: `1095`
- Comment: List of EIC codes allocated by ENTSO-E with associated metadata.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `mRID` | `character varying(50)` |  |
| 2 | `docStatus.value` | `text` |  |
| 3 | `attributeInstanceComponent.attribute` | `text` |  |
| 4 | `long_Names.name` | `text` |  |
| 5 | `display_Names.name` | `text` |  |
| 6 | `lastRequest_DateAndOrTime.date` | `text` |  |
| 7 | `deactivationRequested_DateAndOrTime.date` | `text` |  |
| 8 | `eICCode_MarketParticipant.streetAddress.townDetail` | `text` |  |
| 9 | `eICCode_MarketParticipant.vATCode_Names.name` | `text` |  |
| 10 | `eICCode_MarketParticipant.aCERCode_Names.name` | `text` |  |
| 11 | `description` | `text` |  |
| 12 | `eICResponsible_MarketParticipant.mRID` | `text` |  |
| 13 | `Function_Names.name` | `text` |  |
| 14 | `eICParent_MarketDocument.mRID` | `text` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="entsoe-day_ahead_load_forecast_dedicated_renewables"></a>

## entsoe.day_ahead_load_forecast_dedicated_renewables

- Type: `TABLE`
- Columns: `5`
- Rows: `385728`
- Comment: ENTSO-E A01 total-load and renewable generation forecasts in MW; documented source nulls are preserved.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `total_forecast_mw` | `double precision` |  |
| 3 | `solar_forecast_mw` | `double precision` |  |
| 4 | `wind_offshore_forecast_mw` | `double precision` | A01 offshore-wind forecast in MW; ENTSO-E has a documented 96-quarter-hour source gap on 2015-01-04 Europe/Berlin. |
| 5 | `wind_onshore_forecast_mw` | `double precision` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="entsoe-day_ahead_prices"></a>

## entsoe.day_ahead_prices

- Type: `TABLE`
- Columns: `2`
- Rows: `102967`
- Comment: ENTSO-E day-ahead prices from Transparency Platform delivery day 2015-01-05; hourly before delivery day 2025-10-01 and native 15-minute thereafter.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `price_eur_mwh` | `double precision` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="entsoe-unavailability_metadata"></a>

## entsoe.unavailability_metadata

- Type: `TABLE`
- Columns: `18`
- Rows: `696883`
- Comment: Metadata for ENTSO-E unavailability events and affected power plant units.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `m_rid` | `character varying(50)` |  |
| 2 | `revision_number` | `integer` |  |
| 3 | `doc_type` | `text` |  |
| 4 | `created_at` | `timestamp with time zone` |  |
| 5 | `doc_status` | `text` |  |
| 6 | `ts_start` | `timestamp with time zone` |  |
| 7 | `ts_end` | `timestamp with time zone` |  |
| 8 | `business_type` | `text` |  |
| 9 | `MapCode` | `text` |  |
| 10 | `MapTypeCode` | `text` |  |
| 11 | `EIC` | `text` |  |
| 12 | `resource_eic` | `text` |  |
| 13 | `resource_name` | `text` |  |
| 14 | `resource_location` | `text` |  |
| 15 | `psr_type` | `text` |  |
| 16 | `gen_unit_eic` | `text` |  |
| 17 | `gen_unit_name` | `text` |  |
| 18 | `nominal_power_mw` | `numeric` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="entsoe-unavailability_periods"></a>

## entsoe.unavailability_periods

- Type: `TABLE`
- Columns: `5`
- Rows: `1415654`
- Comment: Period and availability values for ENTSO-E unavailability events.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `m_rid` | `character varying(50)` |  |
| 2 | `revision_number` | `integer` |  |
| 3 | `period_start` | `timestamp with time zone` |  |
| 4 | `period_end` | `timestamp with time zone` |  |
| 5 | `available_mw` | `numeric` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="entsoe-week_ahead_load_forecast"></a>

## entsoe.week_ahead_load_forecast

- Type: `TABLE`
- Columns: `3`
- Rows: `3942`
- Comment: Daily ENTSO-E week-ahead load forecast (process type A31) with one minimum/maximum pair at Europe/Berlin local midnight.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `min_forecasted_load_mw` | `double precision` | Minimum forecasted load returned by ENTSO-E business type A60, in MW. |
| 3 | `max_forecasted_load_mw` | `double precision` | Maximum forecasted load returned by ENTSO-E business type A61, in MW. |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="entsoe-outage_power_plants"></a>

## entsoe.outage_power_plants

- Type: `VIEW`
- Columns: `11`
- Rows: `156`
- Comment: View listing distinct plant units with ENTSO-E outage metadata before the modelling cutoff, without business-type or PSR-type scope filtering.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `MapCode` | `text` |  |
| 3 | `MapTypeCode` | `text` |  |
| 4 | `EIC` | `text` |  |
| 5 | `resource_name` | `text` |  |
| 6 | `resource_location` | `text` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `gen_unit_eic` | `text` |  |
| 9 | `gen_unit_name` | `text` |  |
| 10 | `nominal_power_mw` | `numeric` |  |
| 11 | `letzte Aenderung` | `date` |  |

### Definition

```sql
SELECT DISTINCT ON (resource_eic) resource_eic,
    "MapCode",
    "MapTypeCode",
    "EIC",
    resource_name,
    resource_location,
    psr_type,
    gen_unit_eic,
    gen_unit_name,
    nominal_power_mw,
    ts_start::date AS "letzte Aenderung"
   FROM entsoe.unavailability_metadata t
  WHERE resource_eic IS NOT NULL AND ts_start < '2026-05-01 00:00:00+02'::timestamp with time zone
  ORDER BY resource_eic, ts_start;
```

<a id="entsoe-psr_type_outage_power_plants"></a>

## entsoe.psr_type_outage_power_plants

- Type: `VIEW`
- Columns: `11`
- Rows: `101`
- Comment: View listing distinct plant units with ENTSO-E outage metadata and relevant fossil or waste PSR types before the modelling cutoff, without restricting to unplanned outages.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `MapCode` | `text` |  |
| 3 | `MapTypeCode` | `text` |  |
| 4 | `EIC` | `text` |  |
| 5 | `resource_name` | `text` |  |
| 6 | `resource_location` | `text` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `gen_unit_eic` | `text` |  |
| 9 | `gen_unit_name` | `text` |  |
| 10 | `nominal_power_mw` | `numeric` |  |
| 11 | `letzte Aenderung` | `date` |  |

### Definition

```sql
WITH filter_list AS (
         SELECT DISTINCT unavailability_metadata.resource_eic
           FROM entsoe.unavailability_metadata
          WHERE unavailability_metadata.psr_type = ANY (ARRAY['Fossil Brown coal/Lignite'::text, 'Fossil Coal-derived gas'::text, 'Fossil Gas'::text, 'Fossil Hard coal'::text, 'Fossil Oil'::text, 'Waste'::text])
        )
 SELECT DISTINCT ON (t.resource_eic) t.resource_eic,
    t."MapCode",
    t."MapTypeCode",
    t."EIC",
    t.resource_name,
    t.resource_location,
    t.psr_type,
    t.gen_unit_eic,
    t.gen_unit_name,
    t.nominal_power_mw,
    t.ts_start::date AS "letzte Aenderung"
   FROM entsoe.unavailability_metadata t
     JOIN filter_list f ON t.resource_eic = f.resource_eic
  WHERE t.ts_start < '2026-05-01 00:00:00+02'::timestamp with time zone
  ORDER BY t.resource_eic, t.ts_start;
```

<a id="entsoe-unavailability"></a>

## entsoe.unavailability

- Type: `VIEW`
- Columns: `19`
- Rows: `1107377`
- Comment: Joined ENTSO-E outage metadata and availability periods keyed by m_rid and revision_number; periods already active at the 2015 warm-up boundary are retained.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `m_rid` | `character varying(50)` |  |
| 2 | `revision_number` | `integer` |  |
| 3 | `created_at` | `timestamp with time zone` |  |
| 4 | `doc_type` | `text` |  |
| 5 | `doc_status` | `text` |  |
| 6 | `business_type` | `text` |  |
| 7 | `MapCode` | `text` |  |
| 8 | `MapTypeCode` | `text` |  |
| 9 | `EIC` | `text` |  |
| 10 | `resource_eic` | `text` |  |
| 11 | `resource_name` | `text` |  |
| 12 | `resource_location` | `text` |  |
| 13 | `psr_type` | `text` |  |
| 14 | `gen_unit_eic` | `text` |  |
| 15 | `gen_unit_name` | `text` |  |
| 16 | `nominal_power_mw` | `numeric` |  |
| 17 | `available_mw` | `numeric` |  |
| 18 | `period_start` | `timestamp with time zone` |  |
| 19 | `period_end` | `timestamp with time zone` |  |

### Definition

```sql
SELECT m.m_rid,
    m.revision_number,
    m.created_at,
    m.doc_type,
    m.doc_status,
    m.business_type,
    m."MapCode",
    m."MapTypeCode",
    m."EIC",
    m.resource_eic,
    m.resource_name,
    m.resource_location,
    m.psr_type,
    m.gen_unit_eic,
    m.gen_unit_name,
    m.nominal_power_mw,
    p.available_mw,
    p.period_start,
    p.period_end
   FROM entsoe.unavailability_metadata m
     JOIN entsoe.unavailability_periods p ON m.m_rid::text = p.m_rid::text AND m.revision_number = p.revision_number
  WHERE p.period_end > '2015-01-01 00:00:00+01'::timestamp with time zone;
```

<a id="entsoe-unavailability_latest"></a>

## entsoe.unavailability_latest

- Type: `VIEW`
- Columns: `19`
- Rows: `191850`
- Comment: Latest ENTSO-E outage revision per m_rid using integer revision_number ordering, joined to matching period rows.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `m_rid` | `character varying(50)` |  |
| 2 | `revision_number` | `integer` |  |
| 3 | `created_at` | `timestamp with time zone` |  |
| 4 | `doc_type` | `text` |  |
| 5 | `doc_status` | `text` |  |
| 6 | `business_type` | `text` |  |
| 7 | `MapCode` | `text` |  |
| 8 | `MapTypeCode` | `text` |  |
| 9 | `EIC` | `text` |  |
| 10 | `resource_eic` | `text` |  |
| 11 | `resource_name` | `text` |  |
| 12 | `resource_location` | `text` |  |
| 13 | `psr_type` | `text` |  |
| 14 | `gen_unit_eic` | `text` |  |
| 15 | `gen_unit_name` | `text` |  |
| 16 | `nominal_power_mw` | `numeric` |  |
| 17 | `available_mw` | `numeric` |  |
| 18 | `period_start` | `timestamp with time zone` |  |
| 19 | `period_end` | `timestamp with time zone` |  |

### Definition

```sql
WITH latest_revisions AS (
         SELECT DISTINCT ON (unavailability_metadata.m_rid) unavailability_metadata.m_rid,
            unavailability_metadata.revision_number,
            unavailability_metadata.doc_type,
            unavailability_metadata.created_at,
            unavailability_metadata.doc_status,
            unavailability_metadata.ts_start,
            unavailability_metadata.ts_end,
            unavailability_metadata.business_type,
            unavailability_metadata."MapCode",
            unavailability_metadata."MapTypeCode",
            unavailability_metadata."EIC",
            unavailability_metadata.resource_eic,
            unavailability_metadata.resource_name,
            unavailability_metadata.resource_location,
            unavailability_metadata.psr_type,
            unavailability_metadata.gen_unit_eic,
            unavailability_metadata.gen_unit_name,
            unavailability_metadata.nominal_power_mw
           FROM entsoe.unavailability_metadata
          ORDER BY unavailability_metadata.m_rid, unavailability_metadata.revision_number DESC NULLS LAST, unavailability_metadata.created_at DESC NULLS LAST
        ), ranked_unavailability AS (
         SELECT m.m_rid,
            m.revision_number,
            m.created_at,
            m.doc_type,
            m.doc_status,
            m.business_type,
            m."MapCode",
            m."MapTypeCode",
            m."EIC",
            m.resource_eic,
            m.resource_name,
            m.resource_location,
            m.psr_type,
            m.gen_unit_eic,
            m.gen_unit_name,
            m.nominal_power_mw,
            p.available_mw,
            p.period_start,
            p.period_end,
            row_number() OVER (PARTITION BY m.resource_eic, p.period_start, p.period_end ORDER BY (
                CASE
                    WHEN m.business_type = 'Unplanned outage'::text THEN 0
                    WHEN m.business_type = 'Planned maintenance'::text THEN 1
                    ELSE 2
                END), p.available_mw, m.created_at DESC NULLS LAST, m.m_rid) AS row_num
           FROM latest_revisions m
             JOIN entsoe.unavailability_periods p ON m.m_rid::text = p.m_rid::text AND m.revision_number = p.revision_number
          WHERE p.period_end > '2015-01-01 00:00:00+01'::timestamp with time zone
        )
 SELECT m_rid,
    revision_number,
    created_at,
    doc_type,
    doc_status,
    business_type,
    "MapCode",
    "MapTypeCode",
    "EIC",
    resource_eic,
    resource_name,
    resource_location,
    psr_type,
    gen_unit_eic,
    gen_unit_name,
    nominal_power_mw,
    available_mw,
    period_start,
    period_end
   FROM ranked_unavailability
  WHERE row_num = 1;
```

<a id="entsoe-unplanned_outage_power_plants"></a>

## entsoe.unplanned_outage_power_plants

- Type: `VIEW`
- Columns: `11`
- Rows: `96`
- Comment: View listing the distinct plant units affected by unplanned outages.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `MapCode` | `text` |  |
| 3 | `MapTypeCode` | `text` |  |
| 4 | `EIC` | `text` |  |
| 5 | `resource_name` | `text` |  |
| 6 | `resource_location` | `text` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `gen_unit_eic` | `text` |  |
| 9 | `gen_unit_name` | `text` |  |
| 10 | `nominal_power_mw` | `numeric` |  |
| 11 | `letzte Aenderung` | `date` |  |

### Definition

```sql
WITH filter_list AS (
         SELECT DISTINCT unavailability_metadata.resource_eic
           FROM entsoe.unavailability_metadata
          WHERE unavailability_metadata.business_type = 'Unplanned outage'::text AND (unavailability_metadata.psr_type = ANY (ARRAY['Fossil Brown coal/Lignite'::text, 'Fossil Coal-derived gas'::text, 'Fossil Gas'::text, 'Fossil Hard coal'::text, 'Fossil Oil'::text, 'Waste'::text]))
        )
 SELECT DISTINCT ON (t.resource_eic) t.resource_eic,
    t."MapCode",
    t."MapTypeCode",
    t."EIC",
    t.resource_name,
    t.resource_location,
    t.psr_type,
    t.gen_unit_eic,
    t.gen_unit_name,
    t.nominal_power_mw,
    t.ts_start::date AS "letzte Aenderung"
   FROM entsoe.unavailability_metadata t
     JOIN filter_list f ON t.resource_eic = f.resource_eic
  WHERE t.ts_start < '2026-05-01 00:00:00+02'::timestamp with time zone
  ORDER BY t.resource_eic, t.ts_start;
```

<a id="geo-evaluable_power_plant_gauge_station_matches"></a>

## geo.evaluable_power_plant_gauge_station_matches

- Type: `MATERIALIZED VIEW`
- Columns: `39`
- Rows: `70`
- Comment: Resolved power plants whose exact nearest sufficiently covered PegelOnline station is less than 30 kilometers away.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `MapCode` | `text` |  |
| 3 | `MapTypeCode` | `text` |  |
| 4 | `EIC` | `text` |  |
| 5 | `resource_name` | `text` |  |
| 6 | `resource_location` | `text` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `gen_unit_eic` | `text` |  |
| 9 | `gen_unit_name` | `text` |  |
| 10 | `entsoe_nominal_power_mw` | `numeric` |  |
| 11 | `opsd_match_level` | `text` |  |
| 12 | `opsd_match_eic` | `text` |  |
| 13 | `nominal_power_mw` | `numeric` |  |
| 14 | `nominal_power_mw_source` | `text` |  |
| 15 | `nominal_power_mw_missing` | `boolean` |  |
| 16 | `letzte Aenderung` | `date` |  |
| 17 | `lat` | `numeric` |  |
| 18 | `lon` | `numeric` |  |
| 19 | `name_bnetza` | `text` |  |
| 20 | `company` | `text` |  |
| 21 | `street` | `text` |  |
| 22 | `postcode` | `text` |  |
| 23 | `city` | `text` |  |
| 24 | `state` | `text` |  |
| 25 | `status` | `text` |  |
| 26 | `eic_code_plant` | `text` |  |
| 27 | `nearest_station_uuid` | `uuid` |  |
| 28 | `nearest_station_number` | `character varying(50)` |  |
| 29 | `nearest_station_shortname` | `text` |  |
| 30 | `nearest_station_longname` | `text` |  |
| 31 | `nearest_station_km` | `numeric` |  |
| 32 | `nearest_station_agency` | `text` |  |
| 33 | `nearest_station_longitude` | `numeric` |  |
| 34 | `nearest_station_latitude` | `numeric` |  |
| 35 | `nearest_station_water_shortname` | `text` |  |
| 36 | `nearest_station_water_longname` | `text` |  |
| 37 | `nearest_station_valid_from` | `timestamp with time zone` |  |
| 38 | `nearest_station_valid_to` | `timestamp with time zone` |  |
| 39 | `distance_to_station_km` | `double precision` |  |

### Definition

```sql
SELECT resource_eic,
    "MapCode",
    "MapTypeCode",
    "EIC",
    resource_name,
    resource_location,
    psr_type,
    gen_unit_eic,
    gen_unit_name,
    entsoe_nominal_power_mw,
    opsd_match_level,
    opsd_match_eic,
    nominal_power_mw,
    nominal_power_mw_source,
    nominal_power_mw_missing,
    "letzte Aenderung",
    lat,
    lon,
    name_bnetza,
    company,
    street,
    postcode,
    city,
    state,
    status,
    eic_code_plant,
    nearest_station_uuid,
    nearest_station_number,
    nearest_station_shortname,
    nearest_station_longname,
    nearest_station_km,
    nearest_station_agency,
    nearest_station_longitude,
    nearest_station_latitude,
    nearest_station_water_shortname,
    nearest_station_water_longname,
    nearest_station_valid_from,
    nearest_station_valid_to,
    distance_to_station_km
   FROM geo.power_plant_gauge_station_matches matches
  WHERE distance_to_station_km < 30::double precision;
```

<a id="geo-power_plant_gauge_station_matches"></a>

## geo.power_plant_gauge_station_matches

- Type: `MATERIALIZED VIEW`
- Columns: `39`
- Rows: `96`
- Comment: Canonical resolved resource locations enriched with the nearest sufficiently covered PegelOnline station, ordered by exact Haversine distance and stable station keys.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `MapCode` | `text` |  |
| 3 | `MapTypeCode` | `text` |  |
| 4 | `EIC` | `text` |  |
| 5 | `resource_name` | `text` |  |
| 6 | `resource_location` | `text` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `gen_unit_eic` | `text` |  |
| 9 | `gen_unit_name` | `text` |  |
| 10 | `entsoe_nominal_power_mw` | `numeric` |  |
| 11 | `opsd_match_level` | `text` |  |
| 12 | `opsd_match_eic` | `text` |  |
| 13 | `nominal_power_mw` | `numeric` |  |
| 14 | `nominal_power_mw_source` | `text` |  |
| 15 | `nominal_power_mw_missing` | `boolean` |  |
| 16 | `letzte Aenderung` | `date` |  |
| 17 | `lat` | `numeric` |  |
| 18 | `lon` | `numeric` |  |
| 19 | `name_bnetza` | `text` |  |
| 20 | `company` | `text` |  |
| 21 | `street` | `text` |  |
| 22 | `postcode` | `text` |  |
| 23 | `city` | `text` |  |
| 24 | `state` | `text` |  |
| 25 | `status` | `text` |  |
| 26 | `eic_code_plant` | `text` |  |
| 27 | `nearest_station_uuid` | `uuid` |  |
| 28 | `nearest_station_number` | `character varying(50)` |  |
| 29 | `nearest_station_shortname` | `text` |  |
| 30 | `nearest_station_longname` | `text` |  |
| 31 | `nearest_station_km` | `numeric` |  |
| 32 | `nearest_station_agency` | `text` |  |
| 33 | `nearest_station_longitude` | `numeric` |  |
| 34 | `nearest_station_latitude` | `numeric` |  |
| 35 | `nearest_station_water_shortname` | `text` |  |
| 36 | `nearest_station_water_longname` | `text` |  |
| 37 | `nearest_station_valid_from` | `timestamp with time zone` |  |
| 38 | `nearest_station_valid_to` | `timestamp with time zone` |  |
| 39 | `distance_to_station_km` | `double precision` |  |

### Definition

```sql
WITH opsd_enrichment AS (
         SELECT opsd.eic_code_plant,
            max(opsd.name_bnetza) AS name_bnetza,
            max(opsd.company) AS company,
            max(opsd.street) AS street,
            max(opsd.postcode) AS postcode,
            max(opsd.city) AS city,
            max(opsd.state) AS state,
            max(opsd.status) AS status
           FROM geo.opsd_conventional_power_plants_de opsd
          WHERE opsd.eic_code_plant IS NOT NULL
          GROUP BY opsd.eic_code_plant
        ), mastr_mapping AS (
         SELECT DISTINCT ON (resolution.resource_eic) resolution.resource_eic AS entsoe_mrid,
            units."Anzeige-Name der Einheit",
            units."Betriebs-Status",
            units."Bundesland",
            units."Postleitzahl",
            units."Ort",
            units."Straße",
            units."Name des Anlagenbetreibers (nur Org.)"
           FROM geo.resource_location_resolutions resolution
             JOIN geo.mastr_name_matches matches ON matches.entsoe_mrid = resolution.resource_eic
             JOIN geo.mastr_units units ON units."MaStR-Nr. der Einheit" = matches.mastr_einheit_id AND units."Koordinate: Breitengrad (WGS84)" = resolution.lat AND units."Koordinate: Längengrad (WGS84)" = resolution.lon
          WHERE resolution.location_source = 'mastr'::text AND resolution.is_resolved AND matches.accepted_by_policy = 1::numeric AND matches.requires_manual_review IS FALSE AND matches.mastr_einheit_id IS NOT NULL
          ORDER BY resolution.resource_eic, matches.mastr_einheit_id, matches.entsoe_rowid
        ), power_plants AS (
         SELECT locations.resource_eic,
            locations."MapCode",
            locations."MapTypeCode",
            locations."EIC",
            locations.resource_name,
            locations.resource_location,
            locations.psr_type,
            locations.gen_unit_eic,
            locations.gen_unit_name,
            locations.entsoe_nominal_power_mw,
            locations.opsd_match_level,
            locations.opsd_match_eic,
            locations.nominal_power_mw,
            locations.nominal_power_mw_source,
            locations.nominal_power_mw_missing,
            locations."letzte Aenderung",
            locations.lat,
            locations.lon,
            COALESCE(NULLIF(opsd.name_bnetza, ''::text), NULLIF(mastr."Anzeige-Name der Einheit", ''::text), locations.resource_name) AS name_bnetza,
            COALESCE(NULLIF(opsd.company, ''::text), mastr."Name des Anlagenbetreibers (nur Org.)") AS company,
            COALESCE(NULLIF(opsd.street, ''::text), mastr."Straße") AS street,
            COALESCE(NULLIF(opsd.postcode, ''::text), mastr."Postleitzahl") AS postcode,
            COALESCE(NULLIF(opsd.city, ''::text), mastr."Ort") AS city,
            COALESCE(NULLIF(opsd.state, ''::text), mastr."Bundesland") AS state,
            COALESCE(NULLIF(opsd.status, ''::text), mastr."Betriebs-Status") AS status,
            opsd.eic_code_plant
           FROM geo.resource_locations locations
             LEFT JOIN opsd_enrichment opsd ON opsd.eic_code_plant = locations.resource_eic
             LEFT JOIN mastr_mapping mastr ON mastr.entsoe_mrid = locations.resource_eic
          WHERE locations.location_is_resolved
        )
 SELECT plants.resource_eic,
    plants."MapCode",
    plants."MapTypeCode",
    plants."EIC",
    plants.resource_name,
    plants.resource_location,
    plants.psr_type,
    plants.gen_unit_eic,
    plants.gen_unit_name,
    plants.entsoe_nominal_power_mw,
    plants.opsd_match_level,
    plants.opsd_match_eic,
    plants.nominal_power_mw,
    plants.nominal_power_mw_source,
    plants.nominal_power_mw_missing,
    plants."letzte Aenderung",
    plants.lat,
    plants.lon,
    plants.name_bnetza,
    plants.company,
    plants.street,
    plants.postcode,
    plants.city,
    plants.state,
    plants.status,
    plants.eic_code_plant,
    nearest.nearest_station_uuid,
    nearest.nearest_station_number,
    nearest.nearest_station_shortname,
    nearest.nearest_station_longname,
    nearest.nearest_station_km,
    nearest.nearest_station_agency,
    nearest.nearest_station_longitude,
    nearest.nearest_station_latitude,
    nearest.nearest_station_water_shortname,
    nearest.nearest_station_water_longname,
    nearest.nearest_station_valid_from,
    nearest.nearest_station_valid_to,
    nearest.distance_to_station_km
   FROM power_plants plants
     CROSS JOIN LATERAL ( SELECT candidate.uuid AS nearest_station_uuid,
            candidate.number AS nearest_station_number,
            candidate.shortname AS nearest_station_shortname,
            candidate.longname AS nearest_station_longname,
            candidate.km AS nearest_station_km,
            candidate.agency AS nearest_station_agency,
            candidate.longitude AS nearest_station_longitude,
            candidate.latitude AS nearest_station_latitude,
            candidate.water_shortname AS nearest_station_water_shortname,
            candidate.water_longname AS nearest_station_water_longname,
            candidate.valid_from AS nearest_station_valid_from,
            candidate.valid_to AS nearest_station_valid_to,
            candidate.distance_to_station_km
           FROM ( SELECT stations.uuid,
                    stations.number,
                    stations.shortname,
                    stations.longname,
                    stations.km,
                    stations.agency,
                    stations.longitude,
                    stations.latitude,
                    stations.water_shortname,
                    stations.water_longname,
                    stations.valid_from,
                    stations.valid_to,
                    2.0::double precision * 6371.0088::double precision * asin(sqrt(GREATEST(0.0::double precision, LEAST(1.0::double precision, power(sin(radians(stations.latitude::double precision - plants.lat::double precision) / 2.0::double precision), 2::double precision) + cos(radians(plants.lat::double precision)) * cos(radians(stations.latitude::double precision)) * power(sin(radians(stations.longitude::double precision - plants.lon::double precision) / 2.0::double precision), 2::double precision))))) AS distance_to_station_km
                   FROM pegel_online.stations_with_sufficient_water_level_history_15min stations
                  WHERE plants.lat IS NOT NULL AND plants.lon IS NOT NULL AND stations.latitude IS NOT NULL AND stations.longitude IS NOT NULL) candidate
          ORDER BY candidate.distance_to_station_km, candidate.number, candidate.uuid
         LIMIT 1) nearest;
```

<a id="geo-manual_power_plant_location_matches"></a>

## geo.manual_power_plant_location_matches

- Type: `TABLE`
- Columns: `7`
- Rows: `15`
- Comment: Manual web research mapping power-plant coordinates to resource EIC values, including the recorded verification URLs where available.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `Resource EIC` | `text` |  |
| 2 | `Kraftwerk Name` | `text` |  |
| 3 | `Ort` | `text` |  |
| 4 | `Breitengrad (Lat)` | `numeric` |  |
| 5 | `Längengrad (Long)` | `numeric` |  |
| 6 | `source_url_1` | `text` | First URL recorded while verifying the manually assigned power-plant location. |
| 7 | `source_url_2` | `text` | Second URL recorded while verifying the manually assigned power-plant location. |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="geo-mastr_name_matches"></a>

## geo.mastr_name_matches

- Type: `TABLE`
- Columns: `24`
- Rows: `1095`
- Comment: Deterministic ENTSO-E-to-MaStR proposals; active mastr_einheit_id is populated only for evidence-accepted matches.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `entsoe_rowid` | `text` |  |
| 2 | `entsoe_mrid` | `text` |  |
| 3 | `entsoe_long_name` | `text` |  |
| 4 | `entsoe_display_name` | `text` |  |
| 5 | `selected_entsoe_name` | `text` |  |
| 6 | `selected_source_column` | `text` |  |
| 7 | `mastr_rowid` | `text` |  |
| 8 | `mastr_einheit_id` | `text` |  |
| 9 | `mastr_name` | `text` |  |
| 10 | `match_score` | `numeric` |  |
| 11 | `long_name_score` | `text` |  |
| 12 | `display_name_score` | `text` |  |
| 13 | `accepted_by_policy` | `numeric` | One when the deterministic name and source-context policy accepts the proposed MaStR unit; zero otherwise. |
| 14 | `proposed_mastr_rowid` | `bigint` |  |
| 15 | `proposed_mastr_einheit_id` | `text` | Best deterministic candidate, retained for review even when the active match is rejected. |
| 16 | `proposed_mastr_name` | `text` |  |
| 17 | `candidate_count` | `integer` |  |
| 18 | `name_is_ambiguous` | `boolean` |  |
| 19 | `location_consistent` | `boolean` |  |
| 20 | `fuel_consistent` | `boolean` |  |
| 21 | `capacity_consistent` | `boolean` |  |
| 22 | `capacity_difference_ratio` | `double precision` |  |
| 23 | `decision_reason` | `text` |  |
| 24 | `requires_manual_review` | `boolean` | True when name ambiguity, a weak score, or conflicting source context prevents automatic use. |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="geo-mastr_units"></a>

## geo.mastr_units

- Type: `TABLE`
- Columns: `64`
- Rows: `88825`
- Comment: Imported MaStR unit data with location, asset, and coordinate information.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `MaStR-Nr. der Einheit` | `text` |  |
| 2 | `Anzeige-Name der Einheit` | `text` |  |
| 3 | `Betriebs-Status` | `text` |  |
| 4 | `Energieträger` | `text` |  |
| 5 | `Bruttoleistung der Einheit` | `text` |  |
| 6 | `Nettonennleistung der Einheit` | `text` |  |
| 7 | `Inbetriebnahmedatum der Einheit` | `text` |  |
| 8 | `Inbetriebnahmedatum der Einheit am aktuellen Standort` | `text` |  |
| 9 | `Registrierungsdatum der Einheit` | `text` |  |
| 10 | `Bundesland` | `text` |  |
| 11 | `Postleitzahl` | `text` |  |
| 12 | `Ort` | `text` |  |
| 13 | `Straße` | `text` |  |
| 14 | `Hausnummer` | `text` |  |
| 15 | `Gemarkung` | `text` |  |
| 16 | `Flurstück` | `text` |  |
| 17 | `Gemeindeschlüssel` | `text` |  |
| 18 | `Gemeinde` | `text` |  |
| 19 | `Landkreis` | `text` |  |
| 20 | `Koordinate: Breitengrad (WGS84)` | `numeric` |  |
| 21 | `Koordinate: Längengrad (WGS84)` | `numeric` |  |
| 22 | `Überwiegende Nutzungsart der Fläche vor Errichtung` | `text` |  |
| 23 | `Bereich der überwiegenden Nutzungsart der Fläche vor Errichtu` | `text` |  |
| 24 | `Größe der in Anspruch genommenen Fläche in Hektar` | `text` |  |
| 25 | `Zusätzliche Merkmale der Fläche und der aktuellen Flächennut` | `text` |  |
| 26 | `Technologie der Stromerzeugung` | `text` |  |
| 27 | `Volleinspeisung oder Teileinspeisung` | `text` |  |
| 28 | `Art der Solaranlage` | `text` |  |
| 29 | `Anzahl der Solar-Module` | `text` |  |
| 30 | `Hauptausrichtung der Solar-Module` | `text` |  |
| 31 | `Hauptneigungswinkel der Solar-Module` | `text` |  |
| 32 | `Nutzungsbereich des Gebäudes mit Solaranlage` | `text` |  |
| 33 | `Name des Solarparks` | `text` |  |
| 34 | `Lichte Höhe in Meter` | `text` |  |
| 35 | `Name des Windparks` | `text` |  |
| 36 | `Wind an Land oder auf See` | `text` |  |
| 37 | `Nabenhöhe der Windenergieanlage` | `text` |  |
| 38 | `Rotordurchmesser der Windenergieanlage` | `text` |  |
| 39 | `Hersteller der Windenergieanlage` | `text` |  |
| 40 | `Typenbezeichnung` | `text` |  |
| 41 | `Hauptbrennstoff der Einheit` | `text` |  |
| 42 | `MaStR-Nr. der Speichereinheit` | `text` |  |
| 43 | `Speichertechnologie` | `text` |  |
| 44 | `Nutzbare Speicherkapazität in kWh` | `text` |  |
| 45 | `Letzte Aktualisierung` | `text` |  |
| 46 | `Datum der endgültigen Stilllegung` | `text` |  |
| 47 | `Datum der geplanten Inbetriebnahme` | `text` |  |
| 48 | `Name des Anlagenbetreibers (nur Org.)` | `text` |  |
| 49 | `	MaStR-Nr. des Anlagenbetreibers` | `text` |  |
| 50 | `MaStR-Nr. der Genehmigung` | `text` |  |
| 51 | `Name des Anschluss-Netzbetreibers` | `text` |  |
| 52 | `MaStR-Nr. des Anschluss-Netzbetreibers` | `text` |  |
| 53 | `Netzbetreiberprüfung` | `text` |  |
| 54 | `Spannungsebene` | `text` |  |
| 55 | `MaStR-Nr. der Lokation` | `text` |  |
| 56 | `MaStR-Nr. der EEG-Anlage` | `text` |  |
| 57 | `EEG-Anlagenschlüssel` | `text` |  |
| 58 | `Inbetriebnahmedatum der EEG-Anlage` | `text` |  |
| 59 | `Installierte Leistung der EEG-Anlage` | `text` |  |
| 60 | `Zuschlagnummer (EEG/KWK-Ausschreibung)` | `text` |  |
| 61 | `MaStR-Nr. der KWK-Anlage` | `text` |  |
| 62 | `Inbetriebnahmedatum der KWK-Anlage` | `text` |  |
| 63 | `Elektrische KWK-Leistung` | `text` |  |
| 64 | `Thermische Nutzleistung in kW` | `text` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="geo-opsd_conventional_power_plants_de"></a>

## geo.opsd_conventional_power_plants_de

- Type: `TABLE`
- Columns: `38`
- Rows: `909`
- Comment: Imported OPSD data for German conventional power plants with coordinates and EIC codes. No primary key is enforced because id is not unique in the imported snapshot, and name_bnetza/block_bnetza combinations are also not unique.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `id` | `text` |  |
| 2 | `name_bnetza` | `text` |  |
| 3 | `block_bnetza` | `text` |  |
| 4 | `name_uba` | `text` |  |
| 5 | `company` | `text` |  |
| 6 | `street` | `text` |  |
| 7 | `postcode` | `text` |  |
| 8 | `city` | `text` |  |
| 9 | `state` | `text` |  |
| 10 | `country` | `text` |  |
| 11 | `capacity_net_bnetza` | `numeric(14,4)` |  |
| 12 | `capacity_gross_uba` | `numeric(14,4)` |  |
| 13 | `energy_source` | `text` |  |
| 14 | `technology` | `text` |  |
| 15 | `chp` | `boolean` |  |
| 16 | `chp_capacity_uba` | `numeric(14,4)` |  |
| 17 | `commissioned` | `bigint` |  |
| 18 | `commissioned_original` | `text` |  |
| 19 | `retrofit` | `bigint` |  |
| 20 | `shutdown` | `bigint` |  |
| 21 | `status` | `text` |  |
| 22 | `type` | `text` |  |
| 23 | `lat` | `numeric(10,6)` |  |
| 24 | `lon` | `numeric(10,6)` |  |
| 25 | `eic_code_plant` | `text` |  |
| 26 | `eic_code_block` | `text` |  |
| 27 | `efficiency_data` | `numeric(8,5)` |  |
| 28 | `efficiency_source` | `text` |  |
| 29 | `efficiency_estimate` | `numeric(8,5)` |  |
| 30 | `energy_source_level_1` | `text` |  |
| 31 | `energy_source_level_2` | `text` |  |
| 32 | `energy_source_level_3` | `text` |  |
| 33 | `eeg` | `boolean` |  |
| 34 | `network_node` | `text` |  |
| 35 | `voltage` | `text` |  |
| 36 | `network_operator` | `text` |  |
| 37 | `merge_comment` | `text` |  |
| 38 | `comment` | `text` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="geo-resource_location_reviews"></a>

## geo.resource_location_reviews

- Type: `TABLE`
- Columns: `11`
- Rows: `6`
- Comment: Versioned coordinate decisions for otherwise ambiguous resource locations; persisted rows must match the repository decision contract.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `reviewed_source` | `text` | Coordinate source whose ambiguous candidate set was reviewed. |
| 3 | `selected_lat` | `numeric(10,6)` |  |
| 4 | `selected_lon` | `numeric(10,6)` |  |
| 5 | `review_status` | `text` |  |
| 6 | `reviewed_by` | `text` |  |
| 7 | `reviewed_at` | `timestamp with time zone` |  |
| 8 | `decision_reason` | `text` | Human-readable evidence summary for the persisted coordinate decision. |
| 9 | `evidence_url_1` | `text` |  |
| 10 | `evidence_url_2` | `text` |  |
| 11 | `evidence_url_3` | `text` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="geo-resource_location_candidates"></a>

## geo.resource_location_candidates

- Type: `VIEW`
- Columns: `11`
- Rows: `109`
- Comment: Raw coordinate candidates for outage-relevant resources with explicit source priority manual, accepted MaStR, then OPSD.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `location_source` | `text` |  |
| 3 | `source_priority` | `integer` |  |
| 4 | `lat` | `numeric` |  |
| 5 | `lon` | `numeric` |  |
| 6 | `source_reference` | `text` |  |
| 7 | `source_url_1` | `text` |  |
| 8 | `source_url_2` | `text` |  |
| 9 | `source_url_3` | `text` |  |
| 10 | `candidate_decision` | `text` |  |
| 11 | `candidate_coordinate_valid` | `boolean` |  |

### Definition

```sql
SELECT plants.resource_eic,
    'manual'::text AS location_source,
    1 AS source_priority,
    manual."Breitengrad (Lat)" AS lat,
    manual."Längengrad (Long)" AS lon,
    concat('geo.manual_power_plant_location_matches:', COALESCE(manual."Kraftwerk Name", plants.resource_name, plants.resource_eic)) AS source_reference,
    manual.source_url_1,
    manual.source_url_2,
    NULL::text AS source_url_3,
    'manual coordinate record'::text AS candidate_decision,
    COALESCE(manual."Breitengrad (Lat)" >= '-90'::integer::numeric AND manual."Breitengrad (Lat)" <= 90::numeric AND manual."Längengrad (Long)" >= '-180'::integer::numeric AND manual."Längengrad (Long)" <= 180::numeric, false) AS candidate_coordinate_valid
   FROM entsoe.unplanned_outage_power_plants plants
     JOIN geo.manual_power_plant_location_matches manual ON manual."Resource EIC" = plants.resource_eic
UNION ALL
 SELECT plants.resource_eic,
    'mastr'::text AS location_source,
    2 AS source_priority,
    units."Koordinate: Breitengrad (WGS84)" AS lat,
    units."Koordinate: Längengrad (WGS84)" AS lon,
    concat('MaStR unit:', matches.mastr_einheit_id) AS source_reference,
    NULL::text AS source_url_1,
    NULL::text AS source_url_2,
    NULL::text AS source_url_3,
    matches.decision_reason AS candidate_decision,
    COALESCE(units."Koordinate: Breitengrad (WGS84)" >= '-90'::integer::numeric AND units."Koordinate: Breitengrad (WGS84)" <= 90::numeric AND units."Koordinate: Längengrad (WGS84)" >= '-180'::integer::numeric AND units."Koordinate: Längengrad (WGS84)" <= 180::numeric, false) AS candidate_coordinate_valid
   FROM entsoe.unplanned_outage_power_plants plants
     JOIN geo.mastr_name_matches matches ON matches.entsoe_mrid = plants.resource_eic
     JOIN geo.mastr_units units ON units."MaStR-Nr. der Einheit" = matches.mastr_einheit_id
  WHERE matches.accepted_by_policy = 1::numeric AND matches.requires_manual_review IS FALSE AND matches.mastr_einheit_id IS NOT NULL
UNION ALL
 SELECT plants.resource_eic,
    'opsd'::text AS location_source,
    3 AS source_priority,
    candidates.lat::numeric AS lat,
    candidates.lon::numeric AS lon,
    'geo.opsd_conventional_power_plants_de'::text AS source_reference,
    NULL::text AS source_url_1,
    NULL::text AS source_url_2,
    NULL::text AS source_url_3,
    'exact OPSD plant-EIC candidate'::text AS candidate_decision,
    COALESCE(candidates.lat >= '-90'::integer::numeric AND candidates.lat <= 90::numeric AND candidates.lon >= '-180'::integer::numeric AND candidates.lon <= 180::numeric, false) AS candidate_coordinate_valid
   FROM entsoe.unplanned_outage_power_plants plants
     JOIN ( SELECT DISTINCT opsd.lat,
            opsd.lon,
            opsd.eic_code_plant
           FROM geo.opsd_conventional_power_plants_de opsd
          WHERE opsd.eic_code_plant IS NOT NULL) candidates ON candidates.eic_code_plant = plants.resource_eic;
```

<a id="geo-resource_location_resolutions"></a>

## geo.resource_location_resolutions

- Type: `VIEW`
- Columns: `14`
- Rows: `103`
- Comment: One fail-closed resolution per resource and source; ambiguity is retained as status and never resolved by row order.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `location_source` | `text` |  |
| 3 | `source_priority` | `integer` |  |
| 4 | `source_row_count` | `integer` |  |
| 5 | `coordinate_candidate_count` | `integer` |  |
| 6 | `lat` | `numeric` |  |
| 7 | `lon` | `numeric` |  |
| 8 | `source_reference` | `text` |  |
| 9 | `source_url_1` | `text` |  |
| 10 | `source_url_2` | `text` |  |
| 11 | `source_url_3` | `text` |  |
| 12 | `review_status` | `text` |  |
| 13 | `is_resolved` | `boolean` |  |
| 14 | `resolution_reason` | `text` |  |

### Definition

```sql
WITH source_rollup AS (
         SELECT candidates.resource_eic,
            candidates.location_source,
            candidates.source_priority,
            count(*)::integer AS source_row_count,
            count(DISTINCT ROW(candidates.lat, candidates.lon)) FILTER (WHERE candidates.candidate_coordinate_valid)::integer AS coordinate_candidate_count,
            bool_or(NOT candidates.candidate_coordinate_valid) AS has_invalid_coordinate,
            min(candidates.lat) FILTER (WHERE candidates.candidate_coordinate_valid) AS unique_lat,
            min(candidates.lon) FILTER (WHERE candidates.candidate_coordinate_valid) AS unique_lon,
            string_agg(DISTINCT candidates.source_reference, ', '::text ORDER BY candidates.source_reference) AS candidate_source_references,
            string_agg(DISTINCT candidates.source_url_1, ', '::text ORDER BY candidates.source_url_1) FILTER (WHERE candidates.source_url_1 IS NOT NULL) AS candidate_url_1,
            string_agg(DISTINCT candidates.source_url_2, ', '::text ORDER BY candidates.source_url_2) FILTER (WHERE candidates.source_url_2 IS NOT NULL) AS candidate_url_2,
            string_agg(DISTINCT candidates.source_url_3, ', '::text ORDER BY candidates.source_url_3) FILTER (WHERE candidates.source_url_3 IS NOT NULL) AS candidate_url_3
           FROM geo.resource_location_candidates candidates
          GROUP BY candidates.resource_eic, candidates.location_source, candidates.source_priority
        ), annotated AS (
         SELECT rollup.resource_eic,
            rollup.location_source,
            rollup.source_priority,
            rollup.source_row_count,
            rollup.coordinate_candidate_count,
            rollup.has_invalid_coordinate,
            rollup.unique_lat,
            rollup.unique_lon,
            rollup.candidate_source_references,
            rollup.candidate_url_1,
            rollup.candidate_url_2,
            rollup.candidate_url_3,
            review.resource_eic AS review_resource_eic,
            review.selected_lat AS review_lat,
            review.selected_lon AS review_lon,
            review.evidence_url_1 AS review_url_1,
            review.evidence_url_2 AS review_url_2,
            review.evidence_url_3 AS review_url_3,
            (EXISTS ( SELECT 1
                   FROM geo.resource_location_candidates candidate
                  WHERE candidate.resource_eic = rollup.resource_eic AND candidate.location_source = rollup.location_source AND candidate.candidate_coordinate_valid AND candidate.lat = review.selected_lat AND candidate.lon = review.selected_lon)) AS review_matches_candidate
           FROM source_rollup rollup
             LEFT JOIN LATERAL ( SELECT current_review.resource_eic,
                    current_review.reviewed_source,
                    current_review.selected_lat,
                    current_review.selected_lon,
                    current_review.review_status,
                    current_review.reviewed_by,
                    current_review.reviewed_at,
                    current_review.decision_reason,
                    current_review.evidence_url_1,
                    current_review.evidence_url_2,
                    current_review.evidence_url_3
                   FROM geo.resource_location_reviews current_review
                  WHERE current_review.resource_eic = rollup.resource_eic AND current_review.reviewed_source = rollup.location_source AND current_review.review_status = 'accepted'::text
                  ORDER BY current_review.reviewed_at DESC
                 LIMIT 1) review ON true
        )
 SELECT resource_eic,
    location_source,
    source_priority,
    source_row_count,
    coordinate_candidate_count,
        CASE
            WHEN has_invalid_coordinate THEN NULL::numeric
            WHEN review_resource_eic IS NOT NULL AND review_matches_candidate THEN review_lat
            WHEN coordinate_candidate_count = 1 THEN unique_lat
            ELSE NULL::numeric
        END AS lat,
        CASE
            WHEN has_invalid_coordinate THEN NULL::numeric
            WHEN review_resource_eic IS NOT NULL AND review_matches_candidate THEN review_lon
            WHEN coordinate_candidate_count = 1 THEN unique_lon
            ELSE NULL::numeric
        END AS lon,
        CASE
            WHEN review_resource_eic IS NOT NULL AND review_matches_candidate THEN concat('geo.resource_location_reviews:', resource_eic)
            ELSE candidate_source_references
        END AS source_reference,
        CASE
            WHEN review_resource_eic IS NOT NULL AND review_matches_candidate THEN review_url_1
            ELSE candidate_url_1
        END AS source_url_1,
        CASE
            WHEN review_resource_eic IS NOT NULL AND review_matches_candidate THEN review_url_2
            ELSE candidate_url_2
        END AS source_url_2,
        CASE
            WHEN review_resource_eic IS NOT NULL AND review_matches_candidate THEN review_url_3
            ELSE candidate_url_3
        END AS source_url_3,
        CASE
            WHEN has_invalid_coordinate THEN concat('invalid_', location_source, '_coordinate')
            WHEN review_resource_eic IS NOT NULL AND NOT review_matches_candidate THEN concat('invalid_', location_source, '_review')
            WHEN location_source = 'manual'::text AND review_resource_eic IS NOT NULL AND review_matches_candidate THEN 'accepted_manual_reviewed'::text
            WHEN location_source = 'manual'::text AND coordinate_candidate_count = 1 THEN 'accepted_manual'::text
            WHEN location_source = 'manual'::text THEN 'ambiguous_manual'::text
            WHEN location_source = 'mastr'::text AND review_resource_eic IS NOT NULL AND review_matches_candidate THEN 'accepted_mastr_reviewed'::text
            WHEN location_source = 'mastr'::text AND coordinate_candidate_count = 1 THEN 'accepted_mastr'::text
            WHEN location_source = 'mastr'::text THEN 'ambiguous_mastr'::text
            WHEN location_source = 'opsd'::text AND review_resource_eic IS NOT NULL AND review_matches_candidate THEN 'accepted_opsd_reviewed'::text
            WHEN location_source = 'opsd'::text AND coordinate_candidate_count = 1 THEN 'accepted_opsd_unique'::text
            ELSE 'ambiguous_opsd'::text
        END AS review_status,
        CASE
            WHEN has_invalid_coordinate THEN false
            WHEN review_resource_eic IS NOT NULL THEN review_matches_candidate
            ELSE coordinate_candidate_count = 1
        END AS is_resolved,
        CASE
            WHEN has_invalid_coordinate THEN 'At least one row from the selected source has invalid coordinates.'::text
            WHEN review_resource_eic IS NOT NULL AND NOT review_matches_candidate THEN 'The persisted review does not match a current source candidate.'::text
            WHEN review_resource_eic IS NOT NULL AND review_matches_candidate THEN 'A versioned review selected one current source candidate.'::text
            WHEN coordinate_candidate_count = 1 THEN 'The source has exactly one distinct valid coordinate pair.'::text
            ELSE 'The source has multiple distinct coordinates and no accepted review.'::text
        END AS resolution_reason
   FROM annotated;
```

<a id="geo-resource_locations"></a>

## geo.resource_locations

- Type: `VIEW`
- Columns: `28`
- Rows: `96`
- Comment: Canonical one-row-per-resource location, OPSD identity, and static-capacity contract. Manual coordinates have priority over accepted MaStR and OPSD; ambiguity blocks fallback.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `MapCode` | `text` |  |
| 3 | `MapTypeCode` | `text` |  |
| 4 | `EIC` | `text` |  |
| 5 | `resource_name` | `text` |  |
| 6 | `resource_location` | `text` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `gen_unit_eic` | `text` |  |
| 9 | `gen_unit_name` | `text` |  |
| 10 | `entsoe_nominal_power_mw` | `numeric` |  |
| 11 | `opsd_match_level` | `text` |  |
| 12 | `opsd_match_eic` | `text` |  |
| 13 | `nominal_power_mw` | `numeric` |  |
| 14 | `nominal_power_mw_source` | `text` |  |
| 15 | `nominal_power_mw_missing` | `boolean` |  |
| 16 | `letzte Aenderung` | `date` |  |
| 17 | `lat` | `numeric` |  |
| 18 | `lon` | `numeric` |  |
| 19 | `location_source` | `text` |  |
| 20 | `location_source_priority` | `integer` |  |
| 21 | `location_review_status` | `text` |  |
| 22 | `location_candidate_count` | `integer` |  |
| 23 | `location_source_reference` | `text` |  |
| 24 | `location_source_url_1` | `text` |  |
| 25 | `location_source_url_2` | `text` |  |
| 26 | `location_source_url_3` | `text` |  |
| 27 | `location_is_resolved` | `boolean` |  |
| 28 | `location_resolution_reason` | `text` |  |

### Definition

```sql
WITH opsd_plant_identities AS (
         SELECT DISTINCT opsd.eic_code_plant AS resource_eic
           FROM geo.opsd_conventional_power_plants_de opsd
          WHERE opsd.eic_code_plant IS NOT NULL
        ), opsd_plant_2016 AS (
         SELECT opsd.eic_code_plant AS resource_eic,
            sum(opsd.capacity_net_bnetza) AS nominal_power_mw
           FROM geo.opsd_conventional_power_plants_de opsd
          WHERE opsd.eic_code_plant IS NOT NULL AND opsd.capacity_net_bnetza > 0::numeric AND (opsd.commissioned IS NULL OR opsd.commissioned <= 2016) AND (opsd.shutdown IS NULL OR opsd.shutdown >= 2016)
          GROUP BY opsd.eic_code_plant
         HAVING sum(opsd.capacity_net_bnetza) > 0::numeric
        ), latest_unavailability_metadata AS (
         SELECT DISTINCT ON (metadata.m_rid) metadata.m_rid,
            metadata.resource_eic,
            metadata.gen_unit_eic
           FROM entsoe.unavailability_metadata metadata
          ORDER BY metadata.m_rid, metadata.revision_number DESC NULLS LAST, metadata.created_at DESC NULLS LAST
        ), resource_gen_units AS (
         SELECT plants_1.resource_eic,
            count(DISTINCT metadata.gen_unit_eic) FILTER (WHERE metadata.gen_unit_eic IS NOT NULL) AS gen_unit_count,
            min(metadata.gen_unit_eic) FILTER (WHERE metadata.gen_unit_eic IS NOT NULL) AS only_gen_unit_eic
           FROM entsoe.unplanned_outage_power_plants plants_1
             LEFT JOIN latest_unavailability_metadata metadata ON metadata.resource_eic = plants_1.resource_eic
          GROUP BY plants_1.resource_eic
        ), unique_opsd_blocks AS (
         SELECT opsd.eic_code_block,
            min(opsd.capacity_net_bnetza) AS capacity_net_bnetza,
            min(opsd.commissioned) AS commissioned,
            min(opsd.shutdown) AS shutdown
           FROM geo.opsd_conventional_power_plants_de opsd
          WHERE opsd.eic_code_block IS NOT NULL
          GROUP BY opsd.eic_code_block
         HAVING count(*) = 1
        ), canonical_opsd_identity AS (
         SELECT plants_1.resource_eic,
                CASE
                    WHEN plant_identity.resource_eic IS NOT NULL THEN 'plant'::text
                    WHEN resource_gen_units.gen_unit_count = 1 AND unique_block.eic_code_block IS NOT NULL THEN 'block'::text
                    ELSE NULL::text
                END AS opsd_match_level,
                CASE
                    WHEN plant_identity.resource_eic IS NOT NULL THEN plants_1.resource_eic
                    WHEN resource_gen_units.gen_unit_count = 1 AND unique_block.eic_code_block IS NOT NULL THEN resource_gen_units.only_gen_unit_eic
                    ELSE NULL::text
                END AS opsd_match_eic
           FROM entsoe.unplanned_outage_power_plants plants_1
             LEFT JOIN opsd_plant_identities plant_identity ON plant_identity.resource_eic = plants_1.resource_eic
             LEFT JOIN resource_gen_units ON resource_gen_units.resource_eic = plants_1.resource_eic
             LEFT JOIN unique_opsd_blocks unique_block ON unique_block.eic_code_block = resource_gen_units.only_gen_unit_eic
        ), unique_opsd_blocks_2016 AS (
         SELECT unique_block.eic_code_block,
            unique_block.capacity_net_bnetza AS nominal_power_mw
           FROM unique_opsd_blocks unique_block
          WHERE unique_block.capacity_net_bnetza > 0::numeric AND (unique_block.commissioned IS NULL OR unique_block.commissioned <= 2016) AND (unique_block.shutdown IS NULL OR unique_block.shutdown >= 2016)
        ), resource_identity AS (
         SELECT identity_1.resource_eic,
            identity_1.opsd_match_level,
            identity_1.opsd_match_eic,
                CASE
                    WHEN identity_1.opsd_match_level = 'plant'::text THEN plant_capacity.nominal_power_mw
                    WHEN identity_1.opsd_match_level = 'block'::text THEN block_capacity.nominal_power_mw
                    ELSE NULL::numeric
                END AS nominal_power_mw,
                CASE
                    WHEN identity_1.opsd_match_level = 'plant'::text AND plant_capacity.resource_eic IS NOT NULL THEN 'opsd_plant_2016'::text
                    WHEN identity_1.opsd_match_level = 'block'::text AND block_capacity.eic_code_block IS NOT NULL THEN 'opsd_single_block_2016'::text
                    ELSE NULL::text
                END AS nominal_power_mw_source
           FROM canonical_opsd_identity identity_1
             LEFT JOIN opsd_plant_2016 plant_capacity ON identity_1.opsd_match_level = 'plant'::text AND plant_capacity.resource_eic = identity_1.opsd_match_eic
             LEFT JOIN unique_opsd_blocks_2016 block_capacity ON identity_1.opsd_match_level = 'block'::text AND block_capacity.eic_code_block = identity_1.opsd_match_eic
        )
 SELECT plants.resource_eic,
    plants."MapCode",
    plants."MapTypeCode",
    plants."EIC",
    plants.resource_name,
    plants.resource_location,
    plants.psr_type,
    plants.gen_unit_eic,
    plants.gen_unit_name,
    plants.nominal_power_mw AS entsoe_nominal_power_mw,
    identity.opsd_match_level,
    identity.opsd_match_eic,
    identity.nominal_power_mw,
    identity.nominal_power_mw_source,
    identity.nominal_power_mw IS NULL AS nominal_power_mw_missing,
    plants."letzte Aenderung",
    selected.lat,
    selected.lon,
    selected.location_source,
    selected.source_priority AS location_source_priority,
    COALESCE(selected.review_status, 'missing'::text) AS location_review_status,
    COALESCE(selected.coordinate_candidate_count, 0) AS location_candidate_count,
    selected.source_reference AS location_source_reference,
    selected.source_url_1 AS location_source_url_1,
    selected.source_url_2 AS location_source_url_2,
    selected.source_url_3 AS location_source_url_3,
    COALESCE(selected.is_resolved, false) AS location_is_resolved,
    COALESCE(selected.resolution_reason, 'No manual, accepted MaStR, or OPSD coordinate candidate exists.'::text) AS location_resolution_reason
   FROM entsoe.unplanned_outage_power_plants plants
     JOIN resource_identity identity USING (resource_eic)
     LEFT JOIN LATERAL ( SELECT resolution.resource_eic,
            resolution.location_source,
            resolution.source_priority,
            resolution.source_row_count,
            resolution.coordinate_candidate_count,
            resolution.lat,
            resolution.lon,
            resolution.source_reference,
            resolution.source_url_1,
            resolution.source_url_2,
            resolution.source_url_3,
            resolution.review_status,
            resolution.is_resolved,
            resolution.resolution_reason
           FROM geo.resource_location_resolutions resolution
          WHERE resolution.resource_eic = plants.resource_eic
          ORDER BY resolution.source_priority
         LIMIT 1) selected ON true;
```

<a id="market-rebap_imbalance_prices"></a>

## market.rebap_imbalance_prices

- Type: `TABLE`
- Columns: `3`
- Rows: `435356`
- Comment: Netztransparenz reBAP point-cloud data with imbalance energy prices and NRV balance values by timestamp.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `rebap_preis` | `double precision` |  |
| 3 | `nrv_saldo_mw` | `double precision` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="ml-known_at_t"></a>

## ml.known_at_t

- Type: `VIEW`
- Columns: `406`
- Rows: `5871168`
- Comment: Final theoretical time-t model view from 2016-01-01 Europe/Berlin onward, derived from ml.known_futures. Retains the separately named Open-Meteo forecast/synthesis hourly valid-time ladder through 168h and 11 local-date daily forecast summaries; forecast issue times and source publication delays are intentionally ignored. Synthetic historical values are explicitly treated as retrospective backcast interpolation based on realized valid-time weather and a modelled error, not as deployable real-time covariates. Excludes observed full-day aggregates, raw sunrise/sunset timestamp proxies, full-sample Pegel reference features, observed realized-weather and other observed leads, future windows, future deltas, SMARD columns, raw lifecycle audit columns, and same-hour outage-event payloads while retaining derived asset age, causal history features, supervised future labels, and the target, lifecycle, 8760-hour outage-history, and conditional 8760-hours-since-commissioning filters.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `lat` | `numeric` |  |
| 3 | `lon` | `numeric` |  |
| 4 | `state` | `text` |  |
| 5 | `nearest_station_number` | `character varying(50)` |  |
| 6 | `distance_to_station_km` | `double precision` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `nominal_power_mw` | `numeric` |  |
| 9 | `asset_age_years` | `double precision` |  |
| 10 | `unplanned_outage` | `boolean` |  |
| 11 | `timestamp` | `timestamp with time zone` |  |
| 12 | `pegel_wert` | `numeric` |  |
| 13 | `pegel_wert_24h_avg` | `numeric` |  |
| 14 | `pegel_wert_station_causal_zscore` | `double precision` |  |
| 15 | `is_holiday` | `boolean` |  |
| 16 | `hourly_temperature_2m` | `double precision` |  |
| 17 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 18 | `hourly_rain` | `double precision` |  |
| 19 | `hourly_snowfall` | `double precision` |  |
| 20 | `hourly_snow_depth` | `double precision` |  |
| 21 | `hourly_dew_point_2m` | `double precision` |  |
| 22 | `hourly_relative_humidity_2m` | `double precision` |  |
| 23 | `hourly_weather_code` | `integer` |  |
| 24 | `hourly_cloud_cover` | `double precision` |  |
| 25 | `hourly_wind_speed_10m` | `double precision` |  |
| 26 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 27 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 28 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 29 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 30 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 31 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 32 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 33 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 34 | `forecast_hourly_temperature_2m_lead_1h` | `double precision` |  |
| 35 | `forecast_hourly_temperature_2m_lead_2h` | `double precision` |  |
| 36 | `forecast_hourly_temperature_2m_lead_4h` | `double precision` |  |
| 37 | `forecast_hourly_temperature_2m_lead_8h` | `double precision` |  |
| 38 | `forecast_hourly_temperature_2m_lead_16h` | `double precision` |  |
| 39 | `forecast_hourly_temperature_2m_lead_32h` | `double precision` |  |
| 40 | `forecast_hourly_temperature_2m_lead_64h` | `double precision` |  |
| 41 | `forecast_hourly_temperature_2m_lead_96h` | `double precision` |  |
| 42 | `forecast_hourly_temperature_2m_lead_168h` | `double precision` |  |
| 43 | `forecast_hourly_et0_fao_evapotranspiration_lead_1h` | `double precision` |  |
| 44 | `forecast_hourly_et0_fao_evapotranspiration_lead_2h` | `double precision` |  |
| 45 | `forecast_hourly_et0_fao_evapotranspiration_lead_4h` | `double precision` |  |
| 46 | `forecast_hourly_et0_fao_evapotranspiration_lead_8h` | `double precision` |  |
| 47 | `forecast_hourly_et0_fao_evapotranspiration_lead_16h` | `double precision` |  |
| 48 | `forecast_hourly_et0_fao_evapotranspiration_lead_32h` | `double precision` |  |
| 49 | `forecast_hourly_et0_fao_evapotranspiration_lead_64h` | `double precision` |  |
| 50 | `forecast_hourly_et0_fao_evapotranspiration_lead_96h` | `double precision` |  |
| 51 | `forecast_hourly_et0_fao_evapotranspiration_lead_168h` | `double precision` |  |
| 52 | `forecast_hourly_rain_lead_1h` | `double precision` |  |
| 53 | `forecast_hourly_rain_lead_2h` | `double precision` |  |
| 54 | `forecast_hourly_rain_lead_4h` | `double precision` |  |
| 55 | `forecast_hourly_rain_lead_8h` | `double precision` |  |
| 56 | `forecast_hourly_rain_lead_16h` | `double precision` |  |
| 57 | `forecast_hourly_rain_lead_32h` | `double precision` |  |
| 58 | `forecast_hourly_rain_lead_64h` | `double precision` |  |
| 59 | `forecast_hourly_rain_lead_96h` | `double precision` |  |
| 60 | `forecast_hourly_rain_lead_168h` | `double precision` |  |
| 61 | `forecast_hourly_snowfall_lead_1h` | `double precision` |  |
| 62 | `forecast_hourly_snowfall_lead_2h` | `double precision` |  |
| 63 | `forecast_hourly_snowfall_lead_4h` | `double precision` |  |
| 64 | `forecast_hourly_snowfall_lead_8h` | `double precision` |  |
| 65 | `forecast_hourly_snowfall_lead_16h` | `double precision` |  |
| 66 | `forecast_hourly_snowfall_lead_32h` | `double precision` |  |
| 67 | `forecast_hourly_snowfall_lead_64h` | `double precision` |  |
| 68 | `forecast_hourly_snowfall_lead_96h` | `double precision` |  |
| 69 | `forecast_hourly_snowfall_lead_168h` | `double precision` |  |
| 70 | `forecast_hourly_snow_depth_lead_1h` | `double precision` |  |
| 71 | `forecast_hourly_snow_depth_lead_2h` | `double precision` |  |
| 72 | `forecast_hourly_snow_depth_lead_4h` | `double precision` |  |
| 73 | `forecast_hourly_snow_depth_lead_8h` | `double precision` |  |
| 74 | `forecast_hourly_snow_depth_lead_16h` | `double precision` |  |
| 75 | `forecast_hourly_snow_depth_lead_32h` | `double precision` |  |
| 76 | `forecast_hourly_snow_depth_lead_64h` | `double precision` |  |
| 77 | `forecast_hourly_snow_depth_lead_96h` | `double precision` |  |
| 78 | `forecast_hourly_snow_depth_lead_168h` | `double precision` |  |
| 79 | `forecast_hourly_dew_point_2m_lead_1h` | `double precision` |  |
| 80 | `forecast_hourly_dew_point_2m_lead_2h` | `double precision` |  |
| 81 | `forecast_hourly_dew_point_2m_lead_4h` | `double precision` |  |
| 82 | `forecast_hourly_dew_point_2m_lead_8h` | `double precision` |  |
| 83 | `forecast_hourly_dew_point_2m_lead_16h` | `double precision` |  |
| 84 | `forecast_hourly_dew_point_2m_lead_32h` | `double precision` |  |
| 85 | `forecast_hourly_dew_point_2m_lead_64h` | `double precision` |  |
| 86 | `forecast_hourly_dew_point_2m_lead_96h` | `double precision` |  |
| 87 | `forecast_hourly_dew_point_2m_lead_168h` | `double precision` |  |
| 88 | `forecast_hourly_relative_humidity_2m_lead_1h` | `double precision` |  |
| 89 | `forecast_hourly_relative_humidity_2m_lead_2h` | `double precision` |  |
| 90 | `forecast_hourly_relative_humidity_2m_lead_4h` | `double precision` |  |
| 91 | `forecast_hourly_relative_humidity_2m_lead_8h` | `double precision` |  |
| 92 | `forecast_hourly_relative_humidity_2m_lead_16h` | `double precision` |  |
| 93 | `forecast_hourly_relative_humidity_2m_lead_32h` | `double precision` |  |
| 94 | `forecast_hourly_relative_humidity_2m_lead_64h` | `double precision` |  |
| 95 | `forecast_hourly_relative_humidity_2m_lead_96h` | `double precision` |  |
| 96 | `forecast_hourly_relative_humidity_2m_lead_168h` | `double precision` |  |
| 97 | `forecast_hourly_weather_code_lead_1h` | `integer` |  |
| 98 | `forecast_hourly_weather_code_lead_2h` | `integer` |  |
| 99 | `forecast_hourly_weather_code_lead_4h` | `integer` |  |
| 100 | `forecast_hourly_weather_code_lead_8h` | `integer` |  |
| 101 | `forecast_hourly_weather_code_lead_16h` | `integer` |  |
| 102 | `forecast_hourly_weather_code_lead_32h` | `integer` |  |
| 103 | `forecast_hourly_weather_code_lead_64h` | `integer` |  |
| 104 | `forecast_hourly_weather_code_lead_96h` | `integer` |  |
| 105 | `forecast_hourly_weather_code_lead_168h` | `integer` |  |
| 106 | `forecast_hourly_cloud_cover_lead_1h` | `double precision` |  |
| 107 | `forecast_hourly_cloud_cover_lead_2h` | `double precision` |  |
| 108 | `forecast_hourly_cloud_cover_lead_4h` | `double precision` |  |
| 109 | `forecast_hourly_cloud_cover_lead_8h` | `double precision` |  |
| 110 | `forecast_hourly_cloud_cover_lead_16h` | `double precision` |  |
| 111 | `forecast_hourly_cloud_cover_lead_32h` | `double precision` |  |
| 112 | `forecast_hourly_cloud_cover_lead_64h` | `double precision` |  |
| 113 | `forecast_hourly_cloud_cover_lead_96h` | `double precision` |  |
| 114 | `forecast_hourly_cloud_cover_lead_168h` | `double precision` |  |
| 115 | `forecast_hourly_wind_speed_10m_lead_1h` | `double precision` |  |
| 116 | `forecast_hourly_wind_speed_10m_lead_2h` | `double precision` |  |
| 117 | `forecast_hourly_wind_speed_10m_lead_4h` | `double precision` |  |
| 118 | `forecast_hourly_wind_speed_10m_lead_8h` | `double precision` |  |
| 119 | `forecast_hourly_wind_speed_10m_lead_16h` | `double precision` |  |
| 120 | `forecast_hourly_wind_speed_10m_lead_32h` | `double precision` |  |
| 121 | `forecast_hourly_wind_speed_10m_lead_64h` | `double precision` |  |
| 122 | `forecast_hourly_wind_speed_10m_lead_96h` | `double precision` |  |
| 123 | `forecast_hourly_wind_speed_10m_lead_168h` | `double precision` |  |
| 124 | `forecast_hourly_soil_temperature_0_to_7cm_lead_1h` | `double precision` |  |
| 125 | `forecast_hourly_soil_temperature_0_to_7cm_lead_2h` | `double precision` |  |
| 126 | `forecast_hourly_soil_temperature_0_to_7cm_lead_4h` | `double precision` |  |
| 127 | `forecast_hourly_soil_temperature_0_to_7cm_lead_8h` | `double precision` |  |
| 128 | `forecast_hourly_soil_temperature_0_to_7cm_lead_16h` | `double precision` |  |
| 129 | `forecast_hourly_soil_temperature_0_to_7cm_lead_32h` | `double precision` |  |
| 130 | `forecast_hourly_soil_temperature_0_to_7cm_lead_64h` | `double precision` |  |
| 131 | `forecast_hourly_soil_temperature_0_to_7cm_lead_96h` | `double precision` |  |
| 132 | `forecast_hourly_soil_temperature_0_to_7cm_lead_168h` | `double precision` |  |
| 133 | `forecast_hourly_soil_moisture_0_to_7cm_lead_1h` | `double precision` |  |
| 134 | `forecast_hourly_soil_moisture_0_to_7cm_lead_2h` | `double precision` |  |
| 135 | `forecast_hourly_soil_moisture_0_to_7cm_lead_4h` | `double precision` |  |
| 136 | `forecast_hourly_soil_moisture_0_to_7cm_lead_8h` | `double precision` |  |
| 137 | `forecast_hourly_soil_moisture_0_to_7cm_lead_16h` | `double precision` |  |
| 138 | `forecast_hourly_soil_moisture_0_to_7cm_lead_32h` | `double precision` |  |
| 139 | `forecast_hourly_soil_moisture_0_to_7cm_lead_64h` | `double precision` |  |
| 140 | `forecast_hourly_soil_moisture_0_to_7cm_lead_96h` | `double precision` |  |
| 141 | `forecast_hourly_soil_moisture_0_to_7cm_lead_168h` | `double precision` |  |
| 142 | `forecast_hourly_soil_moisture_7_to_28cm_lead_1h` | `double precision` |  |
| 143 | `forecast_hourly_soil_moisture_7_to_28cm_lead_2h` | `double precision` |  |
| 144 | `forecast_hourly_soil_moisture_7_to_28cm_lead_4h` | `double precision` |  |
| 145 | `forecast_hourly_soil_moisture_7_to_28cm_lead_8h` | `double precision` |  |
| 146 | `forecast_hourly_soil_moisture_7_to_28cm_lead_16h` | `double precision` |  |
| 147 | `forecast_hourly_soil_moisture_7_to_28cm_lead_32h` | `double precision` |  |
| 148 | `forecast_hourly_soil_moisture_7_to_28cm_lead_64h` | `double precision` |  |
| 149 | `forecast_hourly_soil_moisture_7_to_28cm_lead_96h` | `double precision` |  |
| 150 | `forecast_hourly_soil_moisture_7_to_28cm_lead_168h` | `double precision` |  |
| 151 | `forecast_hourly_soil_temperature_7_to_28cm_lead_1h` | `double precision` |  |
| 152 | `forecast_hourly_soil_temperature_7_to_28cm_lead_2h` | `double precision` |  |
| 153 | `forecast_hourly_soil_temperature_7_to_28cm_lead_4h` | `double precision` |  |
| 154 | `forecast_hourly_soil_temperature_7_to_28cm_lead_8h` | `double precision` |  |
| 155 | `forecast_hourly_soil_temperature_7_to_28cm_lead_16h` | `double precision` |  |
| 156 | `forecast_hourly_soil_temperature_7_to_28cm_lead_32h` | `double precision` |  |
| 157 | `forecast_hourly_soil_temperature_7_to_28cm_lead_64h` | `double precision` |  |
| 158 | `forecast_hourly_soil_temperature_7_to_28cm_lead_96h` | `double precision` |  |
| 159 | `forecast_hourly_soil_temperature_7_to_28cm_lead_168h` | `double precision` |  |
| 160 | `forecast_hourly_soil_moisture_28_to_100cm_lead_1h` | `double precision` |  |
| 161 | `forecast_hourly_soil_moisture_28_to_100cm_lead_2h` | `double precision` |  |
| 162 | `forecast_hourly_soil_moisture_28_to_100cm_lead_4h` | `double precision` |  |
| 163 | `forecast_hourly_soil_moisture_28_to_100cm_lead_8h` | `double precision` |  |
| 164 | `forecast_hourly_soil_moisture_28_to_100cm_lead_16h` | `double precision` |  |
| 165 | `forecast_hourly_soil_moisture_28_to_100cm_lead_32h` | `double precision` |  |
| 166 | `forecast_hourly_soil_moisture_28_to_100cm_lead_64h` | `double precision` |  |
| 167 | `forecast_hourly_soil_moisture_28_to_100cm_lead_96h` | `double precision` |  |
| 168 | `forecast_hourly_soil_moisture_28_to_100cm_lead_168h` | `double precision` |  |
| 169 | `forecast_hourly_soil_moisture_100_to_255cm_lead_1h` | `double precision` |  |
| 170 | `forecast_hourly_soil_moisture_100_to_255cm_lead_2h` | `double precision` |  |
| 171 | `forecast_hourly_soil_moisture_100_to_255cm_lead_4h` | `double precision` |  |
| 172 | `forecast_hourly_soil_moisture_100_to_255cm_lead_8h` | `double precision` |  |
| 173 | `forecast_hourly_soil_moisture_100_to_255cm_lead_16h` | `double precision` |  |
| 174 | `forecast_hourly_soil_moisture_100_to_255cm_lead_32h` | `double precision` |  |
| 175 | `forecast_hourly_soil_moisture_100_to_255cm_lead_64h` | `double precision` |  |
| 176 | `forecast_hourly_soil_moisture_100_to_255cm_lead_96h` | `double precision` |  |
| 177 | `forecast_hourly_soil_moisture_100_to_255cm_lead_168h` | `double precision` |  |
| 178 | `forecast_hourly_soil_temperature_28_to_100cm_lead_1h` | `double precision` |  |
| 179 | `forecast_hourly_soil_temperature_28_to_100cm_lead_2h` | `double precision` |  |
| 180 | `forecast_hourly_soil_temperature_28_to_100cm_lead_4h` | `double precision` |  |
| 181 | `forecast_hourly_soil_temperature_28_to_100cm_lead_8h` | `double precision` |  |
| 182 | `forecast_hourly_soil_temperature_28_to_100cm_lead_16h` | `double precision` |  |
| 183 | `forecast_hourly_soil_temperature_28_to_100cm_lead_32h` | `double precision` |  |
| 184 | `forecast_hourly_soil_temperature_28_to_100cm_lead_64h` | `double precision` |  |
| 185 | `forecast_hourly_soil_temperature_28_to_100cm_lead_96h` | `double precision` |  |
| 186 | `forecast_hourly_soil_temperature_28_to_100cm_lead_168h` | `double precision` |  |
| 187 | `forecast_hourly_soil_temperature_100_to_255cm_lead_1h` | `double precision` |  |
| 188 | `forecast_hourly_soil_temperature_100_to_255cm_lead_2h` | `double precision` |  |
| 189 | `forecast_hourly_soil_temperature_100_to_255cm_lead_4h` | `double precision` |  |
| 190 | `forecast_hourly_soil_temperature_100_to_255cm_lead_8h` | `double precision` |  |
| 191 | `forecast_hourly_soil_temperature_100_to_255cm_lead_16h` | `double precision` |  |
| 192 | `forecast_hourly_soil_temperature_100_to_255cm_lead_32h` | `double precision` |  |
| 193 | `forecast_hourly_soil_temperature_100_to_255cm_lead_64h` | `double precision` |  |
| 194 | `forecast_hourly_soil_temperature_100_to_255cm_lead_96h` | `double precision` |  |
| 195 | `forecast_hourly_soil_temperature_100_to_255cm_lead_168h` | `double precision` |  |
| 196 | `forecast_daily_weather_code` | `integer` |  |
| 197 | `forecast_daily_temperature_2m_mean` | `double precision` |  |
| 198 | `forecast_daily_temperature_2m_max` | `double precision` |  |
| 199 | `forecast_daily_temperature_2m_min` | `double precision` |  |
| 200 | `forecast_daily_sunshine_duration` | `double precision` |  |
| 201 | `forecast_daily_precipitation_sum` | `double precision` |  |
| 202 | `forecast_daily_rain_sum` | `double precision` |  |
| 203 | `forecast_daily_snowfall_sum` | `double precision` |  |
| 204 | `forecast_daily_shortwave_radiation_sum` | `double precision` |  |
| 205 | `forecast_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 206 | `forecast_daily_wind_speed_10m_max` | `double precision` |  |
| 207 | `actual_generation_biomass` | `double precision` |  |
| 208 | `actual_generation_brown_coal` | `double precision` |  |
| 209 | `actual_generation_coal_gas` | `double precision` |  |
| 210 | `actual_generation_gas` | `double precision` |  |
| 211 | `actual_generation_hard_coal` | `double precision` |  |
| 212 | `actual_generation_oil` | `double precision` |  |
| 213 | `actual_generation_geothermal` | `double precision` |  |
| 214 | `actual_generation_hydro_pumped_storage` | `double precision` |  |
| 215 | `actual_generation_hydro_run_of_river` | `double precision` |  |
| 216 | `actual_generation_hydro_reservoir` | `double precision` |  |
| 217 | `actual_generation_nuclear` | `double precision` |  |
| 218 | `actual_generation_solar` | `double precision` |  |
| 219 | `actual_generation_waste` | `double precision` |  |
| 220 | `actual_generation_wind_offshore` | `double precision` |  |
| 221 | `actual_generation_wind_onshore` | `double precision` |  |
| 222 | `actual_generation_other` | `double precision` |  |
| 223 | `actual_generation_other_renewable` | `double precision` |  |
| 224 | `day_ahead_load_total_forecast_mw` | `double precision` |  |
| 225 | `day_ahead_solar_generation_forecast_mw` | `double precision` |  |
| 226 | `day_ahead_wind_offshore_generation_forecast_mw` | `double precision` |  |
| 227 | `day_ahead_wind_onshore_generation_forecast_mw` | `double precision` |  |
| 228 | `day_ahead_residual_load_forecast_mw` | `double precision` |  |
| 229 | `day_ahead_residual_load_share` | `double precision` |  |
| 230 | `week_ahead_load_forecast_min_mw` | `double precision` |  |
| 231 | `week_ahead_load_forecast_max_mw` | `double precision` |  |
| 232 | `week_ahead_load_forecast_midpoint_mw` | `double precision` |  |
| 233 | `day_ahead_price_eur_mwh` | `double precision` |  |
| 234 | `rebap_preis` | `double precision` |  |
| 235 | `nrv_saldo_mw` | `double precision` |  |
| 236 | `step_of_day` | `integer` |  |
| 237 | `day_of_week` | `integer` |  |
| 238 | `day_of_year` | `integer` |  |
| 239 | `week_of_year` | `integer` |  |
| 240 | `month_of_year` | `integer` |  |
| 241 | `quarter_of_year` | `integer` |  |
| 242 | `is_weekend` | `integer` |  |
| 243 | `is_winter` | `integer` |  |
| 244 | `is_summer` | `integer` |  |
| 245 | `hour_sin` | `double precision` |  |
| 246 | `hour_cos` | `double precision` |  |
| 247 | `dow_sin` | `double precision` |  |
| 248 | `dow_cos` | `double precision` |  |
| 249 | `doy_sin` | `double precision` |  |
| 250 | `doy_cos` | `double precision` |  |
| 251 | `month_sin` | `double precision` |  |
| 252 | `month_cos` | `double precision` |  |
| 253 | `unplanned_outage_lag_1h` | `boolean` |  |
| 254 | `unplanned_outage_lag_24h` | `boolean` |  |
| 255 | `unplanned_outage_lag_7d` | `boolean` |  |
| 256 | `unplanned_outage_count_prev_24h` | `bigint` |  |
| 257 | `unplanned_outage_count_prev_7d` | `bigint` |  |
| 258 | `unplanned_outage_ratio_prev_24h` | `double precision` |  |
| 259 | `unplanned_outage_ratio_prev_7d` | `double precision` |  |
| 260 | `hours_since_last_unplanned_outage_start` | `double precision` |  |
| 261 | `hours_since_last_unplanned_outage_end` | `double precision` |  |
| 262 | `has_observed_prior_unplanned_outage_start` | `boolean` |  |
| 263 | `has_observed_prior_unplanned_outage_end` | `boolean` |  |
| 264 | `unplanned_outage_starts_prev_30d` | `bigint` |  |
| 265 | `unplanned_outage_starts_prev_90d` | `bigint` |  |
| 266 | `unplanned_outage_starts_prev_365d` | `bigint` |  |
| 267 | `unplanned_outage_ratio_prev_30d` | `double precision` |  |
| 268 | `unplanned_outage_ratio_prev_90d` | `double precision` |  |
| 269 | `unplanned_outage_ratio_prev_365d` | `double precision` |  |
| 270 | `pegel_wert_lag_1h` | `numeric` |  |
| 271 | `pegel_wert_lag_24h` | `numeric` |  |
| 272 | `pegel_wert_lag_7d` | `numeric` |  |
| 273 | `pegel_wert_avg_prev_24h` | `numeric` |  |
| 274 | `pegel_wert_min_prev_24h` | `numeric` |  |
| 275 | `pegel_wert_max_prev_24h` | `numeric` |  |
| 276 | `pegel_wert_stddev_prev_24h` | `numeric` |  |
| 277 | `pegel_wert_avg_prev_7d` | `numeric` |  |
| 278 | `pegel_wert_stddev_prev_7d` | `numeric` |  |
| 279 | `pegel_wert_delta_prev_1h` | `numeric` |  |
| 280 | `pegel_wert_delta_prev_24h` | `numeric` |  |
| 281 | `pegel_wert_delta_prev_72h` | `numeric` |  |
| 282 | `hourly_temperature_2m_lag_1h` | `double precision` |  |
| 283 | `hourly_temperature_2m_lag_24h` | `double precision` |  |
| 284 | `hourly_temperature_2m_lag_7d` | `double precision` |  |
| 285 | `hourly_temperature_2m_avg_prev_24h` | `double precision` |  |
| 286 | `hourly_temperature_2m_min_prev_24h` | `double precision` |  |
| 287 | `hourly_temperature_2m_max_prev_24h` | `double precision` |  |
| 288 | `hourly_temperature_2m_stddev_prev_24h` | `double precision` |  |
| 289 | `hourly_temperature_2m_avg_prev_7d` | `double precision` |  |
| 290 | `hourly_temperature_2m_stddev_prev_7d` | `double precision` |  |
| 291 | `hourly_temperature_2m_delta_prev_1h` | `double precision` |  |
| 292 | `hourly_rain_lag_1h` | `double precision` |  |
| 293 | `hourly_rain_lag_24h` | `double precision` |  |
| 294 | `hourly_rain_lag_7d` | `double precision` |  |
| 295 | `hourly_rain_avg_prev_24h` | `double precision` |  |
| 296 | `hourly_rain_sum_prev_24h` | `double precision` |  |
| 297 | `hourly_rain_max_prev_24h` | `double precision` |  |
| 298 | `hourly_rain_avg_prev_7d` | `double precision` |  |
| 299 | `hourly_rain_sum_prev_7d` | `double precision` |  |
| 300 | `hourly_wind_speed_10m_lag_1h` | `double precision` |  |
| 301 | `hourly_wind_speed_10m_lag_24h` | `double precision` |  |
| 302 | `hourly_wind_speed_10m_lag_7d` | `double precision` |  |
| 303 | `hourly_wind_speed_10m_avg_prev_24h` | `double precision` |  |
| 304 | `hourly_wind_speed_10m_max_prev_24h` | `double precision` |  |
| 305 | `hourly_wind_speed_10m_stddev_prev_24h` | `double precision` |  |
| 306 | `hourly_wind_speed_10m_avg_prev_7d` | `double precision` |  |
| 307 | `hourly_wind_speed_10m_stddev_prev_7d` | `double precision` |  |
| 308 | `actual_generation_brown_coal_lag_1h` | `double precision` |  |
| 309 | `actual_generation_brown_coal_lag_24h` | `double precision` |  |
| 310 | `actual_generation_brown_coal_lag_7d` | `double precision` |  |
| 311 | `actual_generation_brown_coal_avg_prev_24h` | `double precision` |  |
| 312 | `actual_generation_brown_coal_avg_prev_7d` | `double precision` |  |
| 313 | `actual_generation_gas_lag_1h` | `double precision` |  |
| 314 | `actual_generation_gas_lag_24h` | `double precision` |  |
| 315 | `actual_generation_gas_lag_7d` | `double precision` |  |
| 316 | `actual_generation_gas_avg_prev_24h` | `double precision` |  |
| 317 | `actual_generation_gas_avg_prev_7d` | `double precision` |  |
| 318 | `actual_generation_hard_coal_lag_1h` | `double precision` |  |
| 319 | `actual_generation_hard_coal_lag_24h` | `double precision` |  |
| 320 | `actual_generation_hard_coal_lag_7d` | `double precision` |  |
| 321 | `actual_generation_hard_coal_avg_prev_24h` | `double precision` |  |
| 322 | `actual_generation_hard_coal_avg_prev_7d` | `double precision` |  |
| 323 | `actual_generation_hydro_run_of_river_lag_1h` | `double precision` |  |
| 324 | `actual_generation_hydro_run_of_river_lag_24h` | `double precision` |  |
| 325 | `actual_generation_hydro_run_of_river_lag_7d` | `double precision` |  |
| 326 | `actual_generation_hydro_run_of_river_avg_prev_24h` | `double precision` |  |
| 327 | `actual_generation_hydro_run_of_river_avg_prev_7d` | `double precision` |  |
| 328 | `actual_generation_hydro_reservoir_lag_1h` | `double precision` |  |
| 329 | `actual_generation_hydro_reservoir_lag_24h` | `double precision` |  |
| 330 | `actual_generation_hydro_reservoir_lag_7d` | `double precision` |  |
| 331 | `actual_generation_hydro_reservoir_avg_prev_24h` | `double precision` |  |
| 332 | `actual_generation_hydro_reservoir_avg_prev_7d` | `double precision` |  |
| 333 | `actual_generation_nuclear_lag_1h` | `double precision` |  |
| 334 | `actual_generation_nuclear_lag_24h` | `double precision` |  |
| 335 | `actual_generation_nuclear_lag_7d` | `double precision` |  |
| 336 | `actual_generation_nuclear_avg_prev_24h` | `double precision` |  |
| 337 | `actual_generation_nuclear_avg_prev_7d` | `double precision` |  |
| 338 | `actual_generation_solar_lag_1h` | `double precision` |  |
| 339 | `actual_generation_solar_lag_24h` | `double precision` |  |
| 340 | `actual_generation_solar_lag_7d` | `double precision` |  |
| 341 | `actual_generation_solar_avg_prev_24h` | `double precision` |  |
| 342 | `actual_generation_solar_avg_prev_7d` | `double precision` |  |
| 343 | `actual_generation_wind_offshore_lag_1h` | `double precision` |  |
| 344 | `actual_generation_wind_offshore_lag_24h` | `double precision` |  |
| 345 | `actual_generation_wind_offshore_lag_7d` | `double precision` |  |
| 346 | `actual_generation_wind_offshore_avg_prev_24h` | `double precision` |  |
| 347 | `actual_generation_wind_offshore_avg_prev_7d` | `double precision` |  |
| 348 | `actual_generation_wind_onshore_lag_1h` | `double precision` |  |
| 349 | `actual_generation_wind_onshore_lag_24h` | `double precision` |  |
| 350 | `actual_generation_wind_onshore_lag_7d` | `double precision` |  |
| 351 | `actual_generation_wind_onshore_avg_prev_24h` | `double precision` |  |
| 352 | `actual_generation_wind_onshore_avg_prev_7d` | `double precision` |  |
| 353 | `day_ahead_load_total_forecast_mw_lag_1h` | `double precision` |  |
| 354 | `day_ahead_load_total_forecast_mw_lag_24h` | `double precision` |  |
| 355 | `day_ahead_load_total_forecast_mw_lag_7d` | `double precision` |  |
| 356 | `day_ahead_load_total_forecast_mw_avg_prev_24h` | `double precision` |  |
| 357 | `day_ahead_load_total_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 358 | `day_ahead_load_total_forecast_mw_avg_prev_7d` | `double precision` |  |
| 359 | `day_ahead_residual_load_forecast_mw_lag_1h` | `double precision` |  |
| 360 | `day_ahead_residual_load_forecast_mw_lag_24h` | `double precision` |  |
| 361 | `day_ahead_residual_load_forecast_mw_lag_7d` | `double precision` |  |
| 362 | `day_ahead_residual_load_forecast_mw_avg_prev_24h` | `double precision` |  |
| 363 | `day_ahead_residual_load_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 364 | `day_ahead_residual_load_forecast_mw_avg_prev_7d` | `double precision` |  |
| 365 | `week_ahead_load_forecast_midpoint_mw_lag_1h` | `double precision` |  |
| 366 | `week_ahead_load_forecast_midpoint_mw_lag_24h` | `double precision` |  |
| 367 | `week_ahead_load_forecast_midpoint_mw_lag_7d` | `double precision` |  |
| 368 | `week_ahead_load_forecast_midpoint_mw_avg_prev_24h` | `double precision` |  |
| 369 | `week_ahead_load_forecast_midpoint_mw_stddev_prev_24h` | `double precision` |  |
| 370 | `week_ahead_load_forecast_midpoint_mw_avg_prev_7d` | `double precision` |  |
| 371 | `day_ahead_price_eur_mwh_lag_1h` | `double precision` |  |
| 372 | `day_ahead_price_eur_mwh_lag_24h` | `double precision` |  |
| 373 | `day_ahead_price_eur_mwh_lag_7d` | `double precision` |  |
| 374 | `day_ahead_price_eur_mwh_avg_prev_24h` | `double precision` |  |
| 375 | `day_ahead_price_eur_mwh_min_prev_24h` | `double precision` |  |
| 376 | `day_ahead_price_eur_mwh_max_prev_24h` | `double precision` |  |
| 377 | `day_ahead_price_eur_mwh_stddev_prev_24h` | `double precision` |  |
| 378 | `day_ahead_price_eur_mwh_avg_prev_7d` | `double precision` |  |
| 379 | `rebap_preis_lag_1h` | `double precision` |  |
| 380 | `rebap_preis_lag_24h` | `double precision` |  |
| 381 | `rebap_preis_lag_7d` | `double precision` |  |
| 382 | `rebap_preis_avg_prev_24h` | `double precision` |  |
| 383 | `rebap_preis_stddev_prev_24h` | `double precision` |  |
| 384 | `nrv_saldo_mw_lag_1h` | `double precision` |  |
| 385 | `nrv_saldo_mw_lag_24h` | `double precision` |  |
| 386 | `nrv_saldo_mw_lag_7d` | `double precision` |  |
| 387 | `nrv_saldo_mw_avg_prev_24h` | `double precision` |  |
| 388 | `nrv_saldo_mw_stddev_prev_24h` | `double precision` |  |
| 389 | `new_unplanned_outage_start_next_0_1h` | `boolean` |  |
| 390 | `new_unplanned_outage_start_next_1_2h` | `boolean` |  |
| 391 | `new_unplanned_outage_start_next_2_4h` | `boolean` |  |
| 392 | `new_unplanned_outage_start_next_4_8h` | `boolean` |  |
| 393 | `new_unplanned_outage_start_next_8_16h` | `boolean` |  |
| 394 | `new_unplanned_outage_start_next_16_32h` | `boolean` |  |
| 395 | `new_unplanned_outage_start_next_32_64h` | `boolean` |  |
| 396 | `new_unplanned_outage_start_next_64_96h` | `boolean` |  |
| 397 | `new_unplanned_outage_start_next_96_168h` | `boolean` |  |
| 398 | `unplanned_outage_active_next_0_1h` | `boolean` |  |
| 399 | `unplanned_outage_active_next_1_2h` | `boolean` |  |
| 400 | `unplanned_outage_active_next_2_4h` | `boolean` |  |
| 401 | `unplanned_outage_active_next_4_8h` | `boolean` |  |
| 402 | `unplanned_outage_active_next_8_16h` | `boolean` |  |
| 403 | `unplanned_outage_active_next_16_32h` | `boolean` |  |
| 404 | `unplanned_outage_active_next_32_64h` | `boolean` |  |
| 405 | `unplanned_outage_active_next_64_96h` | `boolean` |  |
| 406 | `unplanned_outage_active_next_96_168h` | `boolean` |  |

### Definition

```sql
SELECT resource_eic,
    lat,
    lon,
    state,
    nearest_station_number,
    distance_to_station_km,
    psr_type,
    nominal_power_mw,
    asset_age_years,
    unplanned_outage,
    "timestamp",
    pegel_wert,
    pegel_wert_24h_avg,
    pegel_wert_station_causal_zscore,
    is_holiday,
    hourly_temperature_2m,
    hourly_et0_fao_evapotranspiration,
    hourly_rain,
    hourly_snowfall,
    hourly_snow_depth,
    hourly_dew_point_2m,
    hourly_relative_humidity_2m,
    hourly_weather_code,
    hourly_cloud_cover,
    hourly_wind_speed_10m,
    hourly_soil_temperature_0_to_7cm,
    hourly_soil_moisture_0_to_7cm,
    hourly_soil_moisture_7_to_28cm,
    hourly_soil_temperature_7_to_28cm,
    hourly_soil_moisture_28_to_100cm,
    hourly_soil_moisture_100_to_255cm,
    hourly_soil_temperature_28_to_100cm,
    hourly_soil_temperature_100_to_255cm,
    forecast_hourly_temperature_2m_lead_1h,
    forecast_hourly_temperature_2m_lead_2h,
    forecast_hourly_temperature_2m_lead_4h,
    forecast_hourly_temperature_2m_lead_8h,
    forecast_hourly_temperature_2m_lead_16h,
    forecast_hourly_temperature_2m_lead_32h,
    forecast_hourly_temperature_2m_lead_64h,
    forecast_hourly_temperature_2m_lead_96h,
    forecast_hourly_temperature_2m_lead_168h,
    forecast_hourly_et0_fao_evapotranspiration_lead_1h,
    forecast_hourly_et0_fao_evapotranspiration_lead_2h,
    forecast_hourly_et0_fao_evapotranspiration_lead_4h,
    forecast_hourly_et0_fao_evapotranspiration_lead_8h,
    forecast_hourly_et0_fao_evapotranspiration_lead_16h,
    forecast_hourly_et0_fao_evapotranspiration_lead_32h,
    forecast_hourly_et0_fao_evapotranspiration_lead_64h,
    forecast_hourly_et0_fao_evapotranspiration_lead_96h,
    forecast_hourly_et0_fao_evapotranspiration_lead_168h,
    forecast_hourly_rain_lead_1h,
    forecast_hourly_rain_lead_2h,
    forecast_hourly_rain_lead_4h,
    forecast_hourly_rain_lead_8h,
    forecast_hourly_rain_lead_16h,
    forecast_hourly_rain_lead_32h,
    forecast_hourly_rain_lead_64h,
    forecast_hourly_rain_lead_96h,
    forecast_hourly_rain_lead_168h,
    forecast_hourly_snowfall_lead_1h,
    forecast_hourly_snowfall_lead_2h,
    forecast_hourly_snowfall_lead_4h,
    forecast_hourly_snowfall_lead_8h,
    forecast_hourly_snowfall_lead_16h,
    forecast_hourly_snowfall_lead_32h,
    forecast_hourly_snowfall_lead_64h,
    forecast_hourly_snowfall_lead_96h,
    forecast_hourly_snowfall_lead_168h,
    forecast_hourly_snow_depth_lead_1h,
    forecast_hourly_snow_depth_lead_2h,
    forecast_hourly_snow_depth_lead_4h,
    forecast_hourly_snow_depth_lead_8h,
    forecast_hourly_snow_depth_lead_16h,
    forecast_hourly_snow_depth_lead_32h,
    forecast_hourly_snow_depth_lead_64h,
    forecast_hourly_snow_depth_lead_96h,
    forecast_hourly_snow_depth_lead_168h,
    forecast_hourly_dew_point_2m_lead_1h,
    forecast_hourly_dew_point_2m_lead_2h,
    forecast_hourly_dew_point_2m_lead_4h,
    forecast_hourly_dew_point_2m_lead_8h,
    forecast_hourly_dew_point_2m_lead_16h,
    forecast_hourly_dew_point_2m_lead_32h,
    forecast_hourly_dew_point_2m_lead_64h,
    forecast_hourly_dew_point_2m_lead_96h,
    forecast_hourly_dew_point_2m_lead_168h,
    forecast_hourly_relative_humidity_2m_lead_1h,
    forecast_hourly_relative_humidity_2m_lead_2h,
    forecast_hourly_relative_humidity_2m_lead_4h,
    forecast_hourly_relative_humidity_2m_lead_8h,
    forecast_hourly_relative_humidity_2m_lead_16h,
    forecast_hourly_relative_humidity_2m_lead_32h,
    forecast_hourly_relative_humidity_2m_lead_64h,
    forecast_hourly_relative_humidity_2m_lead_96h,
    forecast_hourly_relative_humidity_2m_lead_168h,
    forecast_hourly_weather_code_lead_1h,
    forecast_hourly_weather_code_lead_2h,
    forecast_hourly_weather_code_lead_4h,
    forecast_hourly_weather_code_lead_8h,
    forecast_hourly_weather_code_lead_16h,
    forecast_hourly_weather_code_lead_32h,
    forecast_hourly_weather_code_lead_64h,
    forecast_hourly_weather_code_lead_96h,
    forecast_hourly_weather_code_lead_168h,
    forecast_hourly_cloud_cover_lead_1h,
    forecast_hourly_cloud_cover_lead_2h,
    forecast_hourly_cloud_cover_lead_4h,
    forecast_hourly_cloud_cover_lead_8h,
    forecast_hourly_cloud_cover_lead_16h,
    forecast_hourly_cloud_cover_lead_32h,
    forecast_hourly_cloud_cover_lead_64h,
    forecast_hourly_cloud_cover_lead_96h,
    forecast_hourly_cloud_cover_lead_168h,
    forecast_hourly_wind_speed_10m_lead_1h,
    forecast_hourly_wind_speed_10m_lead_2h,
    forecast_hourly_wind_speed_10m_lead_4h,
    forecast_hourly_wind_speed_10m_lead_8h,
    forecast_hourly_wind_speed_10m_lead_16h,
    forecast_hourly_wind_speed_10m_lead_32h,
    forecast_hourly_wind_speed_10m_lead_64h,
    forecast_hourly_wind_speed_10m_lead_96h,
    forecast_hourly_wind_speed_10m_lead_168h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_1h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_2h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_4h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_8h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_16h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_32h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_64h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_96h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_168h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_1h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_2h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_4h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_8h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_16h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_32h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_64h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_96h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_168h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_1h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_2h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_4h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_8h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_16h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_32h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_64h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_96h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_168h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_1h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_2h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_4h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_8h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_16h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_32h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_64h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_96h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_168h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_1h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_2h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_4h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_8h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_16h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_32h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_64h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_96h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_168h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_1h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_2h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_4h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_8h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_16h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_32h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_64h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_96h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_168h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_1h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_2h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_4h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_8h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_16h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_32h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_64h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_96h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_168h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_1h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_2h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_4h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_8h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_16h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_32h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_64h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_96h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_168h,
    forecast_daily_weather_code,
    forecast_daily_temperature_2m_mean,
    forecast_daily_temperature_2m_max,
    forecast_daily_temperature_2m_min,
    forecast_daily_sunshine_duration,
    forecast_daily_precipitation_sum,
    forecast_daily_rain_sum,
    forecast_daily_snowfall_sum,
    forecast_daily_shortwave_radiation_sum,
    forecast_daily_et0_fao_evapotranspiration,
    forecast_daily_wind_speed_10m_max,
    actual_generation_biomass,
    actual_generation_brown_coal,
    actual_generation_coal_gas,
    actual_generation_gas,
    actual_generation_hard_coal,
    actual_generation_oil,
    actual_generation_geothermal,
    actual_generation_hydro_pumped_storage,
    actual_generation_hydro_run_of_river,
    actual_generation_hydro_reservoir,
    actual_generation_nuclear,
    actual_generation_solar,
    actual_generation_waste,
    actual_generation_wind_offshore,
    actual_generation_wind_onshore,
    actual_generation_other,
    actual_generation_other_renewable,
    day_ahead_load_total_forecast_mw,
    day_ahead_solar_generation_forecast_mw,
    day_ahead_wind_offshore_generation_forecast_mw,
    day_ahead_wind_onshore_generation_forecast_mw,
    day_ahead_residual_load_forecast_mw,
    day_ahead_residual_load_share,
    week_ahead_load_forecast_min_mw,
    week_ahead_load_forecast_max_mw,
    week_ahead_load_forecast_midpoint_mw,
    day_ahead_price_eur_mwh,
    rebap_preis,
    nrv_saldo_mw,
    step_of_day,
    day_of_week,
    day_of_year,
    week_of_year,
    month_of_year,
    quarter_of_year,
    is_weekend,
    is_winter,
    is_summer,
    hour_sin,
    hour_cos,
    dow_sin,
    dow_cos,
    doy_sin,
    doy_cos,
    month_sin,
    month_cos,
    unplanned_outage_lag_1h,
    unplanned_outage_lag_24h,
    unplanned_outage_lag_7d,
    unplanned_outage_count_prev_24h,
    unplanned_outage_count_prev_7d,
    unplanned_outage_ratio_prev_24h,
    unplanned_outage_ratio_prev_7d,
    hours_since_last_unplanned_outage_start,
    hours_since_last_unplanned_outage_end,
    has_observed_prior_unplanned_outage_start,
    has_observed_prior_unplanned_outage_end,
    unplanned_outage_starts_prev_30d,
    unplanned_outage_starts_prev_90d,
    unplanned_outage_starts_prev_365d,
    unplanned_outage_ratio_prev_30d,
    unplanned_outage_ratio_prev_90d,
    unplanned_outage_ratio_prev_365d,
    pegel_wert_lag_1h,
    pegel_wert_lag_24h,
    pegel_wert_lag_7d,
    pegel_wert_avg_prev_24h,
    pegel_wert_min_prev_24h,
    pegel_wert_max_prev_24h,
    pegel_wert_stddev_prev_24h,
    pegel_wert_avg_prev_7d,
    pegel_wert_stddev_prev_7d,
    pegel_wert_delta_prev_1h,
    pegel_wert_delta_prev_24h,
    pegel_wert_delta_prev_72h,
    hourly_temperature_2m_lag_1h,
    hourly_temperature_2m_lag_24h,
    hourly_temperature_2m_lag_7d,
    hourly_temperature_2m_avg_prev_24h,
    hourly_temperature_2m_min_prev_24h,
    hourly_temperature_2m_max_prev_24h,
    hourly_temperature_2m_stddev_prev_24h,
    hourly_temperature_2m_avg_prev_7d,
    hourly_temperature_2m_stddev_prev_7d,
    hourly_temperature_2m_delta_prev_1h,
    hourly_rain_lag_1h,
    hourly_rain_lag_24h,
    hourly_rain_lag_7d,
    hourly_rain_avg_prev_24h,
    hourly_rain_sum_prev_24h,
    hourly_rain_max_prev_24h,
    hourly_rain_avg_prev_7d,
    hourly_rain_sum_prev_7d,
    hourly_wind_speed_10m_lag_1h,
    hourly_wind_speed_10m_lag_24h,
    hourly_wind_speed_10m_lag_7d,
    hourly_wind_speed_10m_avg_prev_24h,
    hourly_wind_speed_10m_max_prev_24h,
    hourly_wind_speed_10m_stddev_prev_24h,
    hourly_wind_speed_10m_avg_prev_7d,
    hourly_wind_speed_10m_stddev_prev_7d,
    actual_generation_brown_coal_lag_1h,
    actual_generation_brown_coal_lag_24h,
    actual_generation_brown_coal_lag_7d,
    actual_generation_brown_coal_avg_prev_24h,
    actual_generation_brown_coal_avg_prev_7d,
    actual_generation_gas_lag_1h,
    actual_generation_gas_lag_24h,
    actual_generation_gas_lag_7d,
    actual_generation_gas_avg_prev_24h,
    actual_generation_gas_avg_prev_7d,
    actual_generation_hard_coal_lag_1h,
    actual_generation_hard_coal_lag_24h,
    actual_generation_hard_coal_lag_7d,
    actual_generation_hard_coal_avg_prev_24h,
    actual_generation_hard_coal_avg_prev_7d,
    actual_generation_hydro_run_of_river_lag_1h,
    actual_generation_hydro_run_of_river_lag_24h,
    actual_generation_hydro_run_of_river_lag_7d,
    actual_generation_hydro_run_of_river_avg_prev_24h,
    actual_generation_hydro_run_of_river_avg_prev_7d,
    actual_generation_hydro_reservoir_lag_1h,
    actual_generation_hydro_reservoir_lag_24h,
    actual_generation_hydro_reservoir_lag_7d,
    actual_generation_hydro_reservoir_avg_prev_24h,
    actual_generation_hydro_reservoir_avg_prev_7d,
    actual_generation_nuclear_lag_1h,
    actual_generation_nuclear_lag_24h,
    actual_generation_nuclear_lag_7d,
    actual_generation_nuclear_avg_prev_24h,
    actual_generation_nuclear_avg_prev_7d,
    actual_generation_solar_lag_1h,
    actual_generation_solar_lag_24h,
    actual_generation_solar_lag_7d,
    actual_generation_solar_avg_prev_24h,
    actual_generation_solar_avg_prev_7d,
    actual_generation_wind_offshore_lag_1h,
    actual_generation_wind_offshore_lag_24h,
    actual_generation_wind_offshore_lag_7d,
    actual_generation_wind_offshore_avg_prev_24h,
    actual_generation_wind_offshore_avg_prev_7d,
    actual_generation_wind_onshore_lag_1h,
    actual_generation_wind_onshore_lag_24h,
    actual_generation_wind_onshore_lag_7d,
    actual_generation_wind_onshore_avg_prev_24h,
    actual_generation_wind_onshore_avg_prev_7d,
    day_ahead_load_total_forecast_mw_lag_1h,
    day_ahead_load_total_forecast_mw_lag_24h,
    day_ahead_load_total_forecast_mw_lag_7d,
    day_ahead_load_total_forecast_mw_avg_prev_24h,
    day_ahead_load_total_forecast_mw_stddev_prev_24h,
    day_ahead_load_total_forecast_mw_avg_prev_7d,
    day_ahead_residual_load_forecast_mw_lag_1h,
    day_ahead_residual_load_forecast_mw_lag_24h,
    day_ahead_residual_load_forecast_mw_lag_7d,
    day_ahead_residual_load_forecast_mw_avg_prev_24h,
    day_ahead_residual_load_forecast_mw_stddev_prev_24h,
    day_ahead_residual_load_forecast_mw_avg_prev_7d,
    week_ahead_load_forecast_midpoint_mw_lag_1h,
    week_ahead_load_forecast_midpoint_mw_lag_24h,
    week_ahead_load_forecast_midpoint_mw_lag_7d,
    week_ahead_load_forecast_midpoint_mw_avg_prev_24h,
    week_ahead_load_forecast_midpoint_mw_stddev_prev_24h,
    week_ahead_load_forecast_midpoint_mw_avg_prev_7d,
    day_ahead_price_eur_mwh_lag_1h,
    day_ahead_price_eur_mwh_lag_24h,
    day_ahead_price_eur_mwh_lag_7d,
    day_ahead_price_eur_mwh_avg_prev_24h,
    day_ahead_price_eur_mwh_min_prev_24h,
    day_ahead_price_eur_mwh_max_prev_24h,
    day_ahead_price_eur_mwh_stddev_prev_24h,
    day_ahead_price_eur_mwh_avg_prev_7d,
    rebap_preis_lag_1h,
    rebap_preis_lag_24h,
    rebap_preis_lag_7d,
    rebap_preis_avg_prev_24h,
    rebap_preis_stddev_prev_24h,
    nrv_saldo_mw_lag_1h,
    nrv_saldo_mw_lag_24h,
    nrv_saldo_mw_lag_7d,
    nrv_saldo_mw_avg_prev_24h,
    nrv_saldo_mw_stddev_prev_24h,
    new_unplanned_outage_start_next_0_1h,
    new_unplanned_outage_start_next_1_2h,
    new_unplanned_outage_start_next_2_4h,
    new_unplanned_outage_start_next_4_8h,
    new_unplanned_outage_start_next_8_16h,
    new_unplanned_outage_start_next_16_32h,
    new_unplanned_outage_start_next_32_64h,
    new_unplanned_outage_start_next_64_96h,
    new_unplanned_outage_start_next_96_168h,
    unplanned_outage_active_next_0_1h,
    unplanned_outage_active_next_1_2h,
    unplanned_outage_active_next_2_4h,
    unplanned_outage_active_next_4_8h,
    unplanned_outage_active_next_8_16h,
    unplanned_outage_active_next_16_32h,
    unplanned_outage_active_next_32_64h,
    unplanned_outage_active_next_64_96h,
    unplanned_outage_active_next_96_168h
   FROM ml.known_futures
  WHERE "timestamp" >= '2016-01-01 00:00:00+01'::timestamp with time zone AND new_unplanned_outage_start_next_96_168h IS NOT NULL AND unplanned_outage_active_next_96_168h IS NOT NULL;
```

<a id="ml-known_at_t_smard"></a>

## ml.known_at_t_smard

- Type: `VIEW`
- Columns: `417`
- Rows: `2829162`
- Comment: Final SMARD-enhanced theoretical time-t model view from 2016-01-01 Europe/Berlin onward: ml.known_at_t plus 10 fixed SMARD predictors and non-feature resource_group_id metadata, restricted to complete current, 24h, and 168h SMARD support and inheriting the target, lifecycle, and 8760-hour outage-history-support filters, including the dedicated 2015 warm-up. Upstream SMARD coverage counts and the smard_generation_available flag remain quality/eligibility fields and are not projected; source publication delays are not reconstructed.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `lat` | `numeric` |  |
| 3 | `lon` | `numeric` |  |
| 4 | `state` | `text` |  |
| 5 | `nearest_station_number` | `character varying(50)` |  |
| 6 | `distance_to_station_km` | `double precision` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `nominal_power_mw` | `numeric` |  |
| 9 | `asset_age_years` | `double precision` |  |
| 10 | `unplanned_outage` | `boolean` |  |
| 11 | `timestamp` | `timestamp with time zone` |  |
| 12 | `pegel_wert` | `numeric` |  |
| 13 | `pegel_wert_24h_avg` | `numeric` |  |
| 14 | `pegel_wert_station_causal_zscore` | `double precision` |  |
| 15 | `is_holiday` | `boolean` |  |
| 16 | `hourly_temperature_2m` | `double precision` |  |
| 17 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 18 | `hourly_rain` | `double precision` |  |
| 19 | `hourly_snowfall` | `double precision` |  |
| 20 | `hourly_snow_depth` | `double precision` |  |
| 21 | `hourly_dew_point_2m` | `double precision` |  |
| 22 | `hourly_relative_humidity_2m` | `double precision` |  |
| 23 | `hourly_weather_code` | `integer` |  |
| 24 | `hourly_cloud_cover` | `double precision` |  |
| 25 | `hourly_wind_speed_10m` | `double precision` |  |
| 26 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 27 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 28 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 29 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 30 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 31 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 32 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 33 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 34 | `forecast_hourly_temperature_2m_lead_1h` | `double precision` |  |
| 35 | `forecast_hourly_temperature_2m_lead_2h` | `double precision` |  |
| 36 | `forecast_hourly_temperature_2m_lead_4h` | `double precision` |  |
| 37 | `forecast_hourly_temperature_2m_lead_8h` | `double precision` |  |
| 38 | `forecast_hourly_temperature_2m_lead_16h` | `double precision` |  |
| 39 | `forecast_hourly_temperature_2m_lead_32h` | `double precision` |  |
| 40 | `forecast_hourly_temperature_2m_lead_64h` | `double precision` |  |
| 41 | `forecast_hourly_temperature_2m_lead_96h` | `double precision` |  |
| 42 | `forecast_hourly_temperature_2m_lead_168h` | `double precision` |  |
| 43 | `forecast_hourly_et0_fao_evapotranspiration_lead_1h` | `double precision` |  |
| 44 | `forecast_hourly_et0_fao_evapotranspiration_lead_2h` | `double precision` |  |
| 45 | `forecast_hourly_et0_fao_evapotranspiration_lead_4h` | `double precision` |  |
| 46 | `forecast_hourly_et0_fao_evapotranspiration_lead_8h` | `double precision` |  |
| 47 | `forecast_hourly_et0_fao_evapotranspiration_lead_16h` | `double precision` |  |
| 48 | `forecast_hourly_et0_fao_evapotranspiration_lead_32h` | `double precision` |  |
| 49 | `forecast_hourly_et0_fao_evapotranspiration_lead_64h` | `double precision` |  |
| 50 | `forecast_hourly_et0_fao_evapotranspiration_lead_96h` | `double precision` |  |
| 51 | `forecast_hourly_et0_fao_evapotranspiration_lead_168h` | `double precision` |  |
| 52 | `forecast_hourly_rain_lead_1h` | `double precision` |  |
| 53 | `forecast_hourly_rain_lead_2h` | `double precision` |  |
| 54 | `forecast_hourly_rain_lead_4h` | `double precision` |  |
| 55 | `forecast_hourly_rain_lead_8h` | `double precision` |  |
| 56 | `forecast_hourly_rain_lead_16h` | `double precision` |  |
| 57 | `forecast_hourly_rain_lead_32h` | `double precision` |  |
| 58 | `forecast_hourly_rain_lead_64h` | `double precision` |  |
| 59 | `forecast_hourly_rain_lead_96h` | `double precision` |  |
| 60 | `forecast_hourly_rain_lead_168h` | `double precision` |  |
| 61 | `forecast_hourly_snowfall_lead_1h` | `double precision` |  |
| 62 | `forecast_hourly_snowfall_lead_2h` | `double precision` |  |
| 63 | `forecast_hourly_snowfall_lead_4h` | `double precision` |  |
| 64 | `forecast_hourly_snowfall_lead_8h` | `double precision` |  |
| 65 | `forecast_hourly_snowfall_lead_16h` | `double precision` |  |
| 66 | `forecast_hourly_snowfall_lead_32h` | `double precision` |  |
| 67 | `forecast_hourly_snowfall_lead_64h` | `double precision` |  |
| 68 | `forecast_hourly_snowfall_lead_96h` | `double precision` |  |
| 69 | `forecast_hourly_snowfall_lead_168h` | `double precision` |  |
| 70 | `forecast_hourly_snow_depth_lead_1h` | `double precision` |  |
| 71 | `forecast_hourly_snow_depth_lead_2h` | `double precision` |  |
| 72 | `forecast_hourly_snow_depth_lead_4h` | `double precision` |  |
| 73 | `forecast_hourly_snow_depth_lead_8h` | `double precision` |  |
| 74 | `forecast_hourly_snow_depth_lead_16h` | `double precision` |  |
| 75 | `forecast_hourly_snow_depth_lead_32h` | `double precision` |  |
| 76 | `forecast_hourly_snow_depth_lead_64h` | `double precision` |  |
| 77 | `forecast_hourly_snow_depth_lead_96h` | `double precision` |  |
| 78 | `forecast_hourly_snow_depth_lead_168h` | `double precision` |  |
| 79 | `forecast_hourly_dew_point_2m_lead_1h` | `double precision` |  |
| 80 | `forecast_hourly_dew_point_2m_lead_2h` | `double precision` |  |
| 81 | `forecast_hourly_dew_point_2m_lead_4h` | `double precision` |  |
| 82 | `forecast_hourly_dew_point_2m_lead_8h` | `double precision` |  |
| 83 | `forecast_hourly_dew_point_2m_lead_16h` | `double precision` |  |
| 84 | `forecast_hourly_dew_point_2m_lead_32h` | `double precision` |  |
| 85 | `forecast_hourly_dew_point_2m_lead_64h` | `double precision` |  |
| 86 | `forecast_hourly_dew_point_2m_lead_96h` | `double precision` |  |
| 87 | `forecast_hourly_dew_point_2m_lead_168h` | `double precision` |  |
| 88 | `forecast_hourly_relative_humidity_2m_lead_1h` | `double precision` |  |
| 89 | `forecast_hourly_relative_humidity_2m_lead_2h` | `double precision` |  |
| 90 | `forecast_hourly_relative_humidity_2m_lead_4h` | `double precision` |  |
| 91 | `forecast_hourly_relative_humidity_2m_lead_8h` | `double precision` |  |
| 92 | `forecast_hourly_relative_humidity_2m_lead_16h` | `double precision` |  |
| 93 | `forecast_hourly_relative_humidity_2m_lead_32h` | `double precision` |  |
| 94 | `forecast_hourly_relative_humidity_2m_lead_64h` | `double precision` |  |
| 95 | `forecast_hourly_relative_humidity_2m_lead_96h` | `double precision` |  |
| 96 | `forecast_hourly_relative_humidity_2m_lead_168h` | `double precision` |  |
| 97 | `forecast_hourly_weather_code_lead_1h` | `integer` |  |
| 98 | `forecast_hourly_weather_code_lead_2h` | `integer` |  |
| 99 | `forecast_hourly_weather_code_lead_4h` | `integer` |  |
| 100 | `forecast_hourly_weather_code_lead_8h` | `integer` |  |
| 101 | `forecast_hourly_weather_code_lead_16h` | `integer` |  |
| 102 | `forecast_hourly_weather_code_lead_32h` | `integer` |  |
| 103 | `forecast_hourly_weather_code_lead_64h` | `integer` |  |
| 104 | `forecast_hourly_weather_code_lead_96h` | `integer` |  |
| 105 | `forecast_hourly_weather_code_lead_168h` | `integer` |  |
| 106 | `forecast_hourly_cloud_cover_lead_1h` | `double precision` |  |
| 107 | `forecast_hourly_cloud_cover_lead_2h` | `double precision` |  |
| 108 | `forecast_hourly_cloud_cover_lead_4h` | `double precision` |  |
| 109 | `forecast_hourly_cloud_cover_lead_8h` | `double precision` |  |
| 110 | `forecast_hourly_cloud_cover_lead_16h` | `double precision` |  |
| 111 | `forecast_hourly_cloud_cover_lead_32h` | `double precision` |  |
| 112 | `forecast_hourly_cloud_cover_lead_64h` | `double precision` |  |
| 113 | `forecast_hourly_cloud_cover_lead_96h` | `double precision` |  |
| 114 | `forecast_hourly_cloud_cover_lead_168h` | `double precision` |  |
| 115 | `forecast_hourly_wind_speed_10m_lead_1h` | `double precision` |  |
| 116 | `forecast_hourly_wind_speed_10m_lead_2h` | `double precision` |  |
| 117 | `forecast_hourly_wind_speed_10m_lead_4h` | `double precision` |  |
| 118 | `forecast_hourly_wind_speed_10m_lead_8h` | `double precision` |  |
| 119 | `forecast_hourly_wind_speed_10m_lead_16h` | `double precision` |  |
| 120 | `forecast_hourly_wind_speed_10m_lead_32h` | `double precision` |  |
| 121 | `forecast_hourly_wind_speed_10m_lead_64h` | `double precision` |  |
| 122 | `forecast_hourly_wind_speed_10m_lead_96h` | `double precision` |  |
| 123 | `forecast_hourly_wind_speed_10m_lead_168h` | `double precision` |  |
| 124 | `forecast_hourly_soil_temperature_0_to_7cm_lead_1h` | `double precision` |  |
| 125 | `forecast_hourly_soil_temperature_0_to_7cm_lead_2h` | `double precision` |  |
| 126 | `forecast_hourly_soil_temperature_0_to_7cm_lead_4h` | `double precision` |  |
| 127 | `forecast_hourly_soil_temperature_0_to_7cm_lead_8h` | `double precision` |  |
| 128 | `forecast_hourly_soil_temperature_0_to_7cm_lead_16h` | `double precision` |  |
| 129 | `forecast_hourly_soil_temperature_0_to_7cm_lead_32h` | `double precision` |  |
| 130 | `forecast_hourly_soil_temperature_0_to_7cm_lead_64h` | `double precision` |  |
| 131 | `forecast_hourly_soil_temperature_0_to_7cm_lead_96h` | `double precision` |  |
| 132 | `forecast_hourly_soil_temperature_0_to_7cm_lead_168h` | `double precision` |  |
| 133 | `forecast_hourly_soil_moisture_0_to_7cm_lead_1h` | `double precision` |  |
| 134 | `forecast_hourly_soil_moisture_0_to_7cm_lead_2h` | `double precision` |  |
| 135 | `forecast_hourly_soil_moisture_0_to_7cm_lead_4h` | `double precision` |  |
| 136 | `forecast_hourly_soil_moisture_0_to_7cm_lead_8h` | `double precision` |  |
| 137 | `forecast_hourly_soil_moisture_0_to_7cm_lead_16h` | `double precision` |  |
| 138 | `forecast_hourly_soil_moisture_0_to_7cm_lead_32h` | `double precision` |  |
| 139 | `forecast_hourly_soil_moisture_0_to_7cm_lead_64h` | `double precision` |  |
| 140 | `forecast_hourly_soil_moisture_0_to_7cm_lead_96h` | `double precision` |  |
| 141 | `forecast_hourly_soil_moisture_0_to_7cm_lead_168h` | `double precision` |  |
| 142 | `forecast_hourly_soil_moisture_7_to_28cm_lead_1h` | `double precision` |  |
| 143 | `forecast_hourly_soil_moisture_7_to_28cm_lead_2h` | `double precision` |  |
| 144 | `forecast_hourly_soil_moisture_7_to_28cm_lead_4h` | `double precision` |  |
| 145 | `forecast_hourly_soil_moisture_7_to_28cm_lead_8h` | `double precision` |  |
| 146 | `forecast_hourly_soil_moisture_7_to_28cm_lead_16h` | `double precision` |  |
| 147 | `forecast_hourly_soil_moisture_7_to_28cm_lead_32h` | `double precision` |  |
| 148 | `forecast_hourly_soil_moisture_7_to_28cm_lead_64h` | `double precision` |  |
| 149 | `forecast_hourly_soil_moisture_7_to_28cm_lead_96h` | `double precision` |  |
| 150 | `forecast_hourly_soil_moisture_7_to_28cm_lead_168h` | `double precision` |  |
| 151 | `forecast_hourly_soil_temperature_7_to_28cm_lead_1h` | `double precision` |  |
| 152 | `forecast_hourly_soil_temperature_7_to_28cm_lead_2h` | `double precision` |  |
| 153 | `forecast_hourly_soil_temperature_7_to_28cm_lead_4h` | `double precision` |  |
| 154 | `forecast_hourly_soil_temperature_7_to_28cm_lead_8h` | `double precision` |  |
| 155 | `forecast_hourly_soil_temperature_7_to_28cm_lead_16h` | `double precision` |  |
| 156 | `forecast_hourly_soil_temperature_7_to_28cm_lead_32h` | `double precision` |  |
| 157 | `forecast_hourly_soil_temperature_7_to_28cm_lead_64h` | `double precision` |  |
| 158 | `forecast_hourly_soil_temperature_7_to_28cm_lead_96h` | `double precision` |  |
| 159 | `forecast_hourly_soil_temperature_7_to_28cm_lead_168h` | `double precision` |  |
| 160 | `forecast_hourly_soil_moisture_28_to_100cm_lead_1h` | `double precision` |  |
| 161 | `forecast_hourly_soil_moisture_28_to_100cm_lead_2h` | `double precision` |  |
| 162 | `forecast_hourly_soil_moisture_28_to_100cm_lead_4h` | `double precision` |  |
| 163 | `forecast_hourly_soil_moisture_28_to_100cm_lead_8h` | `double precision` |  |
| 164 | `forecast_hourly_soil_moisture_28_to_100cm_lead_16h` | `double precision` |  |
| 165 | `forecast_hourly_soil_moisture_28_to_100cm_lead_32h` | `double precision` |  |
| 166 | `forecast_hourly_soil_moisture_28_to_100cm_lead_64h` | `double precision` |  |
| 167 | `forecast_hourly_soil_moisture_28_to_100cm_lead_96h` | `double precision` |  |
| 168 | `forecast_hourly_soil_moisture_28_to_100cm_lead_168h` | `double precision` |  |
| 169 | `forecast_hourly_soil_moisture_100_to_255cm_lead_1h` | `double precision` |  |
| 170 | `forecast_hourly_soil_moisture_100_to_255cm_lead_2h` | `double precision` |  |
| 171 | `forecast_hourly_soil_moisture_100_to_255cm_lead_4h` | `double precision` |  |
| 172 | `forecast_hourly_soil_moisture_100_to_255cm_lead_8h` | `double precision` |  |
| 173 | `forecast_hourly_soil_moisture_100_to_255cm_lead_16h` | `double precision` |  |
| 174 | `forecast_hourly_soil_moisture_100_to_255cm_lead_32h` | `double precision` |  |
| 175 | `forecast_hourly_soil_moisture_100_to_255cm_lead_64h` | `double precision` |  |
| 176 | `forecast_hourly_soil_moisture_100_to_255cm_lead_96h` | `double precision` |  |
| 177 | `forecast_hourly_soil_moisture_100_to_255cm_lead_168h` | `double precision` |  |
| 178 | `forecast_hourly_soil_temperature_28_to_100cm_lead_1h` | `double precision` |  |
| 179 | `forecast_hourly_soil_temperature_28_to_100cm_lead_2h` | `double precision` |  |
| 180 | `forecast_hourly_soil_temperature_28_to_100cm_lead_4h` | `double precision` |  |
| 181 | `forecast_hourly_soil_temperature_28_to_100cm_lead_8h` | `double precision` |  |
| 182 | `forecast_hourly_soil_temperature_28_to_100cm_lead_16h` | `double precision` |  |
| 183 | `forecast_hourly_soil_temperature_28_to_100cm_lead_32h` | `double precision` |  |
| 184 | `forecast_hourly_soil_temperature_28_to_100cm_lead_64h` | `double precision` |  |
| 185 | `forecast_hourly_soil_temperature_28_to_100cm_lead_96h` | `double precision` |  |
| 186 | `forecast_hourly_soil_temperature_28_to_100cm_lead_168h` | `double precision` |  |
| 187 | `forecast_hourly_soil_temperature_100_to_255cm_lead_1h` | `double precision` |  |
| 188 | `forecast_hourly_soil_temperature_100_to_255cm_lead_2h` | `double precision` |  |
| 189 | `forecast_hourly_soil_temperature_100_to_255cm_lead_4h` | `double precision` |  |
| 190 | `forecast_hourly_soil_temperature_100_to_255cm_lead_8h` | `double precision` |  |
| 191 | `forecast_hourly_soil_temperature_100_to_255cm_lead_16h` | `double precision` |  |
| 192 | `forecast_hourly_soil_temperature_100_to_255cm_lead_32h` | `double precision` |  |
| 193 | `forecast_hourly_soil_temperature_100_to_255cm_lead_64h` | `double precision` |  |
| 194 | `forecast_hourly_soil_temperature_100_to_255cm_lead_96h` | `double precision` |  |
| 195 | `forecast_hourly_soil_temperature_100_to_255cm_lead_168h` | `double precision` |  |
| 196 | `forecast_daily_weather_code` | `integer` |  |
| 197 | `forecast_daily_temperature_2m_mean` | `double precision` |  |
| 198 | `forecast_daily_temperature_2m_max` | `double precision` |  |
| 199 | `forecast_daily_temperature_2m_min` | `double precision` |  |
| 200 | `forecast_daily_sunshine_duration` | `double precision` |  |
| 201 | `forecast_daily_precipitation_sum` | `double precision` |  |
| 202 | `forecast_daily_rain_sum` | `double precision` |  |
| 203 | `forecast_daily_snowfall_sum` | `double precision` |  |
| 204 | `forecast_daily_shortwave_radiation_sum` | `double precision` |  |
| 205 | `forecast_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 206 | `forecast_daily_wind_speed_10m_max` | `double precision` |  |
| 207 | `actual_generation_biomass` | `double precision` |  |
| 208 | `actual_generation_brown_coal` | `double precision` |  |
| 209 | `actual_generation_coal_gas` | `double precision` |  |
| 210 | `actual_generation_gas` | `double precision` |  |
| 211 | `actual_generation_hard_coal` | `double precision` |  |
| 212 | `actual_generation_oil` | `double precision` |  |
| 213 | `actual_generation_geothermal` | `double precision` |  |
| 214 | `actual_generation_hydro_pumped_storage` | `double precision` |  |
| 215 | `actual_generation_hydro_run_of_river` | `double precision` |  |
| 216 | `actual_generation_hydro_reservoir` | `double precision` |  |
| 217 | `actual_generation_nuclear` | `double precision` |  |
| 218 | `actual_generation_solar` | `double precision` |  |
| 219 | `actual_generation_waste` | `double precision` |  |
| 220 | `actual_generation_wind_offshore` | `double precision` |  |
| 221 | `actual_generation_wind_onshore` | `double precision` |  |
| 222 | `actual_generation_other` | `double precision` |  |
| 223 | `actual_generation_other_renewable` | `double precision` |  |
| 224 | `day_ahead_load_total_forecast_mw` | `double precision` |  |
| 225 | `day_ahead_solar_generation_forecast_mw` | `double precision` |  |
| 226 | `day_ahead_wind_offshore_generation_forecast_mw` | `double precision` |  |
| 227 | `day_ahead_wind_onshore_generation_forecast_mw` | `double precision` |  |
| 228 | `day_ahead_residual_load_forecast_mw` | `double precision` |  |
| 229 | `day_ahead_residual_load_share` | `double precision` |  |
| 230 | `week_ahead_load_forecast_min_mw` | `double precision` |  |
| 231 | `week_ahead_load_forecast_max_mw` | `double precision` |  |
| 232 | `week_ahead_load_forecast_midpoint_mw` | `double precision` |  |
| 233 | `day_ahead_price_eur_mwh` | `double precision` |  |
| 234 | `rebap_preis` | `double precision` |  |
| 235 | `nrv_saldo_mw` | `double precision` |  |
| 236 | `step_of_day` | `integer` |  |
| 237 | `day_of_week` | `integer` |  |
| 238 | `day_of_year` | `integer` |  |
| 239 | `week_of_year` | `integer` |  |
| 240 | `month_of_year` | `integer` |  |
| 241 | `quarter_of_year` | `integer` |  |
| 242 | `is_weekend` | `integer` |  |
| 243 | `is_winter` | `integer` |  |
| 244 | `is_summer` | `integer` |  |
| 245 | `hour_sin` | `double precision` |  |
| 246 | `hour_cos` | `double precision` |  |
| 247 | `dow_sin` | `double precision` |  |
| 248 | `dow_cos` | `double precision` |  |
| 249 | `doy_sin` | `double precision` |  |
| 250 | `doy_cos` | `double precision` |  |
| 251 | `month_sin` | `double precision` |  |
| 252 | `month_cos` | `double precision` |  |
| 253 | `unplanned_outage_lag_1h` | `boolean` |  |
| 254 | `unplanned_outage_lag_24h` | `boolean` |  |
| 255 | `unplanned_outage_lag_7d` | `boolean` |  |
| 256 | `unplanned_outage_count_prev_24h` | `bigint` |  |
| 257 | `unplanned_outage_count_prev_7d` | `bigint` |  |
| 258 | `unplanned_outage_ratio_prev_24h` | `double precision` |  |
| 259 | `unplanned_outage_ratio_prev_7d` | `double precision` |  |
| 260 | `hours_since_last_unplanned_outage_start` | `double precision` |  |
| 261 | `hours_since_last_unplanned_outage_end` | `double precision` |  |
| 262 | `has_observed_prior_unplanned_outage_start` | `boolean` |  |
| 263 | `has_observed_prior_unplanned_outage_end` | `boolean` |  |
| 264 | `unplanned_outage_starts_prev_30d` | `bigint` |  |
| 265 | `unplanned_outage_starts_prev_90d` | `bigint` |  |
| 266 | `unplanned_outage_starts_prev_365d` | `bigint` |  |
| 267 | `unplanned_outage_ratio_prev_30d` | `double precision` |  |
| 268 | `unplanned_outage_ratio_prev_90d` | `double precision` |  |
| 269 | `unplanned_outage_ratio_prev_365d` | `double precision` |  |
| 270 | `pegel_wert_lag_1h` | `numeric` |  |
| 271 | `pegel_wert_lag_24h` | `numeric` |  |
| 272 | `pegel_wert_lag_7d` | `numeric` |  |
| 273 | `pegel_wert_avg_prev_24h` | `numeric` |  |
| 274 | `pegel_wert_min_prev_24h` | `numeric` |  |
| 275 | `pegel_wert_max_prev_24h` | `numeric` |  |
| 276 | `pegel_wert_stddev_prev_24h` | `numeric` |  |
| 277 | `pegel_wert_avg_prev_7d` | `numeric` |  |
| 278 | `pegel_wert_stddev_prev_7d` | `numeric` |  |
| 279 | `pegel_wert_delta_prev_1h` | `numeric` |  |
| 280 | `pegel_wert_delta_prev_24h` | `numeric` |  |
| 281 | `pegel_wert_delta_prev_72h` | `numeric` |  |
| 282 | `hourly_temperature_2m_lag_1h` | `double precision` |  |
| 283 | `hourly_temperature_2m_lag_24h` | `double precision` |  |
| 284 | `hourly_temperature_2m_lag_7d` | `double precision` |  |
| 285 | `hourly_temperature_2m_avg_prev_24h` | `double precision` |  |
| 286 | `hourly_temperature_2m_min_prev_24h` | `double precision` |  |
| 287 | `hourly_temperature_2m_max_prev_24h` | `double precision` |  |
| 288 | `hourly_temperature_2m_stddev_prev_24h` | `double precision` |  |
| 289 | `hourly_temperature_2m_avg_prev_7d` | `double precision` |  |
| 290 | `hourly_temperature_2m_stddev_prev_7d` | `double precision` |  |
| 291 | `hourly_temperature_2m_delta_prev_1h` | `double precision` |  |
| 292 | `hourly_rain_lag_1h` | `double precision` |  |
| 293 | `hourly_rain_lag_24h` | `double precision` |  |
| 294 | `hourly_rain_lag_7d` | `double precision` |  |
| 295 | `hourly_rain_avg_prev_24h` | `double precision` |  |
| 296 | `hourly_rain_sum_prev_24h` | `double precision` |  |
| 297 | `hourly_rain_max_prev_24h` | `double precision` |  |
| 298 | `hourly_rain_avg_prev_7d` | `double precision` |  |
| 299 | `hourly_rain_sum_prev_7d` | `double precision` |  |
| 300 | `hourly_wind_speed_10m_lag_1h` | `double precision` |  |
| 301 | `hourly_wind_speed_10m_lag_24h` | `double precision` |  |
| 302 | `hourly_wind_speed_10m_lag_7d` | `double precision` |  |
| 303 | `hourly_wind_speed_10m_avg_prev_24h` | `double precision` |  |
| 304 | `hourly_wind_speed_10m_max_prev_24h` | `double precision` |  |
| 305 | `hourly_wind_speed_10m_stddev_prev_24h` | `double precision` |  |
| 306 | `hourly_wind_speed_10m_avg_prev_7d` | `double precision` |  |
| 307 | `hourly_wind_speed_10m_stddev_prev_7d` | `double precision` |  |
| 308 | `actual_generation_brown_coal_lag_1h` | `double precision` |  |
| 309 | `actual_generation_brown_coal_lag_24h` | `double precision` |  |
| 310 | `actual_generation_brown_coal_lag_7d` | `double precision` |  |
| 311 | `actual_generation_brown_coal_avg_prev_24h` | `double precision` |  |
| 312 | `actual_generation_brown_coal_avg_prev_7d` | `double precision` |  |
| 313 | `actual_generation_gas_lag_1h` | `double precision` |  |
| 314 | `actual_generation_gas_lag_24h` | `double precision` |  |
| 315 | `actual_generation_gas_lag_7d` | `double precision` |  |
| 316 | `actual_generation_gas_avg_prev_24h` | `double precision` |  |
| 317 | `actual_generation_gas_avg_prev_7d` | `double precision` |  |
| 318 | `actual_generation_hard_coal_lag_1h` | `double precision` |  |
| 319 | `actual_generation_hard_coal_lag_24h` | `double precision` |  |
| 320 | `actual_generation_hard_coal_lag_7d` | `double precision` |  |
| 321 | `actual_generation_hard_coal_avg_prev_24h` | `double precision` |  |
| 322 | `actual_generation_hard_coal_avg_prev_7d` | `double precision` |  |
| 323 | `actual_generation_hydro_run_of_river_lag_1h` | `double precision` |  |
| 324 | `actual_generation_hydro_run_of_river_lag_24h` | `double precision` |  |
| 325 | `actual_generation_hydro_run_of_river_lag_7d` | `double precision` |  |
| 326 | `actual_generation_hydro_run_of_river_avg_prev_24h` | `double precision` |  |
| 327 | `actual_generation_hydro_run_of_river_avg_prev_7d` | `double precision` |  |
| 328 | `actual_generation_hydro_reservoir_lag_1h` | `double precision` |  |
| 329 | `actual_generation_hydro_reservoir_lag_24h` | `double precision` |  |
| 330 | `actual_generation_hydro_reservoir_lag_7d` | `double precision` |  |
| 331 | `actual_generation_hydro_reservoir_avg_prev_24h` | `double precision` |  |
| 332 | `actual_generation_hydro_reservoir_avg_prev_7d` | `double precision` |  |
| 333 | `actual_generation_nuclear_lag_1h` | `double precision` |  |
| 334 | `actual_generation_nuclear_lag_24h` | `double precision` |  |
| 335 | `actual_generation_nuclear_lag_7d` | `double precision` |  |
| 336 | `actual_generation_nuclear_avg_prev_24h` | `double precision` |  |
| 337 | `actual_generation_nuclear_avg_prev_7d` | `double precision` |  |
| 338 | `actual_generation_solar_lag_1h` | `double precision` |  |
| 339 | `actual_generation_solar_lag_24h` | `double precision` |  |
| 340 | `actual_generation_solar_lag_7d` | `double precision` |  |
| 341 | `actual_generation_solar_avg_prev_24h` | `double precision` |  |
| 342 | `actual_generation_solar_avg_prev_7d` | `double precision` |  |
| 343 | `actual_generation_wind_offshore_lag_1h` | `double precision` |  |
| 344 | `actual_generation_wind_offshore_lag_24h` | `double precision` |  |
| 345 | `actual_generation_wind_offshore_lag_7d` | `double precision` |  |
| 346 | `actual_generation_wind_offshore_avg_prev_24h` | `double precision` |  |
| 347 | `actual_generation_wind_offshore_avg_prev_7d` | `double precision` |  |
| 348 | `actual_generation_wind_onshore_lag_1h` | `double precision` |  |
| 349 | `actual_generation_wind_onshore_lag_24h` | `double precision` |  |
| 350 | `actual_generation_wind_onshore_lag_7d` | `double precision` |  |
| 351 | `actual_generation_wind_onshore_avg_prev_24h` | `double precision` |  |
| 352 | `actual_generation_wind_onshore_avg_prev_7d` | `double precision` |  |
| 353 | `day_ahead_load_total_forecast_mw_lag_1h` | `double precision` |  |
| 354 | `day_ahead_load_total_forecast_mw_lag_24h` | `double precision` |  |
| 355 | `day_ahead_load_total_forecast_mw_lag_7d` | `double precision` |  |
| 356 | `day_ahead_load_total_forecast_mw_avg_prev_24h` | `double precision` |  |
| 357 | `day_ahead_load_total_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 358 | `day_ahead_load_total_forecast_mw_avg_prev_7d` | `double precision` |  |
| 359 | `day_ahead_residual_load_forecast_mw_lag_1h` | `double precision` |  |
| 360 | `day_ahead_residual_load_forecast_mw_lag_24h` | `double precision` |  |
| 361 | `day_ahead_residual_load_forecast_mw_lag_7d` | `double precision` |  |
| 362 | `day_ahead_residual_load_forecast_mw_avg_prev_24h` | `double precision` |  |
| 363 | `day_ahead_residual_load_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 364 | `day_ahead_residual_load_forecast_mw_avg_prev_7d` | `double precision` |  |
| 365 | `week_ahead_load_forecast_midpoint_mw_lag_1h` | `double precision` |  |
| 366 | `week_ahead_load_forecast_midpoint_mw_lag_24h` | `double precision` |  |
| 367 | `week_ahead_load_forecast_midpoint_mw_lag_7d` | `double precision` |  |
| 368 | `week_ahead_load_forecast_midpoint_mw_avg_prev_24h` | `double precision` |  |
| 369 | `week_ahead_load_forecast_midpoint_mw_stddev_prev_24h` | `double precision` |  |
| 370 | `week_ahead_load_forecast_midpoint_mw_avg_prev_7d` | `double precision` |  |
| 371 | `day_ahead_price_eur_mwh_lag_1h` | `double precision` |  |
| 372 | `day_ahead_price_eur_mwh_lag_24h` | `double precision` |  |
| 373 | `day_ahead_price_eur_mwh_lag_7d` | `double precision` |  |
| 374 | `day_ahead_price_eur_mwh_avg_prev_24h` | `double precision` |  |
| 375 | `day_ahead_price_eur_mwh_min_prev_24h` | `double precision` |  |
| 376 | `day_ahead_price_eur_mwh_max_prev_24h` | `double precision` |  |
| 377 | `day_ahead_price_eur_mwh_stddev_prev_24h` | `double precision` |  |
| 378 | `day_ahead_price_eur_mwh_avg_prev_7d` | `double precision` |  |
| 379 | `rebap_preis_lag_1h` | `double precision` |  |
| 380 | `rebap_preis_lag_24h` | `double precision` |  |
| 381 | `rebap_preis_lag_7d` | `double precision` |  |
| 382 | `rebap_preis_avg_prev_24h` | `double precision` |  |
| 383 | `rebap_preis_stddev_prev_24h` | `double precision` |  |
| 384 | `nrv_saldo_mw_lag_1h` | `double precision` |  |
| 385 | `nrv_saldo_mw_lag_24h` | `double precision` |  |
| 386 | `nrv_saldo_mw_lag_7d` | `double precision` |  |
| 387 | `nrv_saldo_mw_avg_prev_24h` | `double precision` |  |
| 388 | `nrv_saldo_mw_stddev_prev_24h` | `double precision` |  |
| 389 | `new_unplanned_outage_start_next_0_1h` | `boolean` |  |
| 390 | `new_unplanned_outage_start_next_1_2h` | `boolean` |  |
| 391 | `new_unplanned_outage_start_next_2_4h` | `boolean` |  |
| 392 | `new_unplanned_outage_start_next_4_8h` | `boolean` |  |
| 393 | `new_unplanned_outage_start_next_8_16h` | `boolean` |  |
| 394 | `new_unplanned_outage_start_next_16_32h` | `boolean` |  |
| 395 | `new_unplanned_outage_start_next_32_64h` | `boolean` |  |
| 396 | `new_unplanned_outage_start_next_64_96h` | `boolean` |  |
| 397 | `new_unplanned_outage_start_next_96_168h` | `boolean` |  |
| 398 | `unplanned_outage_active_next_0_1h` | `boolean` |  |
| 399 | `unplanned_outage_active_next_1_2h` | `boolean` |  |
| 400 | `unplanned_outage_active_next_2_4h` | `boolean` |  |
| 401 | `unplanned_outage_active_next_4_8h` | `boolean` |  |
| 402 | `unplanned_outage_active_next_8_16h` | `boolean` |  |
| 403 | `unplanned_outage_active_next_16_32h` | `boolean` |  |
| 404 | `unplanned_outage_active_next_32_64h` | `boolean` |  |
| 405 | `unplanned_outage_active_next_64_96h` | `boolean` |  |
| 406 | `unplanned_outage_active_next_96_168h` | `boolean` |  |
| 407 | `resource_group_id` | `text` | Non-feature split group derived from the confirmed SMARD plant; EIC resources sharing this plant must remain in one resource-split partition. |
| 408 | `smard_generation_mw` | `double precision` |  |
| 409 | `smard_generation_mw_lag_1h` | `double precision` |  |
| 410 | `smard_generation_mw_lag_24h` | `double precision` |  |
| 411 | `smard_generation_mw_lag_7d` | `double precision` |  |
| 412 | `smard_generation_mw_avg_prev_24h` | `double precision` |  |
| 413 | `smard_generation_mw_avg_prev_7d` | `double precision` |  |
| 414 | `smard_generation_mw_min_prev_24h` | `double precision` |  |
| 415 | `smard_generation_mw_max_prev_24h` | `double precision` |  |
| 416 | `smard_generation_mw_stddev_prev_24h` | `double precision` |  |
| 417 | `smard_generation_mw_delta_prev_1h` | `double precision` |  |

### Definition

```sql
SELECT baseline.resource_eic,
    baseline.lat,
    baseline.lon,
    baseline.state,
    baseline.nearest_station_number,
    baseline.distance_to_station_km,
    baseline.psr_type,
    baseline.nominal_power_mw,
    baseline.asset_age_years,
    baseline.unplanned_outage,
    baseline."timestamp",
    baseline.pegel_wert,
    baseline.pegel_wert_24h_avg,
    baseline.pegel_wert_station_causal_zscore,
    baseline.is_holiday,
    baseline.hourly_temperature_2m,
    baseline.hourly_et0_fao_evapotranspiration,
    baseline.hourly_rain,
    baseline.hourly_snowfall,
    baseline.hourly_snow_depth,
    baseline.hourly_dew_point_2m,
    baseline.hourly_relative_humidity_2m,
    baseline.hourly_weather_code,
    baseline.hourly_cloud_cover,
    baseline.hourly_wind_speed_10m,
    baseline.hourly_soil_temperature_0_to_7cm,
    baseline.hourly_soil_moisture_0_to_7cm,
    baseline.hourly_soil_moisture_7_to_28cm,
    baseline.hourly_soil_temperature_7_to_28cm,
    baseline.hourly_soil_moisture_28_to_100cm,
    baseline.hourly_soil_moisture_100_to_255cm,
    baseline.hourly_soil_temperature_28_to_100cm,
    baseline.hourly_soil_temperature_100_to_255cm,
    baseline.forecast_hourly_temperature_2m_lead_1h,
    baseline.forecast_hourly_temperature_2m_lead_2h,
    baseline.forecast_hourly_temperature_2m_lead_4h,
    baseline.forecast_hourly_temperature_2m_lead_8h,
    baseline.forecast_hourly_temperature_2m_lead_16h,
    baseline.forecast_hourly_temperature_2m_lead_32h,
    baseline.forecast_hourly_temperature_2m_lead_64h,
    baseline.forecast_hourly_temperature_2m_lead_96h,
    baseline.forecast_hourly_temperature_2m_lead_168h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_1h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_2h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_4h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_8h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_16h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_32h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_64h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_96h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_168h,
    baseline.forecast_hourly_rain_lead_1h,
    baseline.forecast_hourly_rain_lead_2h,
    baseline.forecast_hourly_rain_lead_4h,
    baseline.forecast_hourly_rain_lead_8h,
    baseline.forecast_hourly_rain_lead_16h,
    baseline.forecast_hourly_rain_lead_32h,
    baseline.forecast_hourly_rain_lead_64h,
    baseline.forecast_hourly_rain_lead_96h,
    baseline.forecast_hourly_rain_lead_168h,
    baseline.forecast_hourly_snowfall_lead_1h,
    baseline.forecast_hourly_snowfall_lead_2h,
    baseline.forecast_hourly_snowfall_lead_4h,
    baseline.forecast_hourly_snowfall_lead_8h,
    baseline.forecast_hourly_snowfall_lead_16h,
    baseline.forecast_hourly_snowfall_lead_32h,
    baseline.forecast_hourly_snowfall_lead_64h,
    baseline.forecast_hourly_snowfall_lead_96h,
    baseline.forecast_hourly_snowfall_lead_168h,
    baseline.forecast_hourly_snow_depth_lead_1h,
    baseline.forecast_hourly_snow_depth_lead_2h,
    baseline.forecast_hourly_snow_depth_lead_4h,
    baseline.forecast_hourly_snow_depth_lead_8h,
    baseline.forecast_hourly_snow_depth_lead_16h,
    baseline.forecast_hourly_snow_depth_lead_32h,
    baseline.forecast_hourly_snow_depth_lead_64h,
    baseline.forecast_hourly_snow_depth_lead_96h,
    baseline.forecast_hourly_snow_depth_lead_168h,
    baseline.forecast_hourly_dew_point_2m_lead_1h,
    baseline.forecast_hourly_dew_point_2m_lead_2h,
    baseline.forecast_hourly_dew_point_2m_lead_4h,
    baseline.forecast_hourly_dew_point_2m_lead_8h,
    baseline.forecast_hourly_dew_point_2m_lead_16h,
    baseline.forecast_hourly_dew_point_2m_lead_32h,
    baseline.forecast_hourly_dew_point_2m_lead_64h,
    baseline.forecast_hourly_dew_point_2m_lead_96h,
    baseline.forecast_hourly_dew_point_2m_lead_168h,
    baseline.forecast_hourly_relative_humidity_2m_lead_1h,
    baseline.forecast_hourly_relative_humidity_2m_lead_2h,
    baseline.forecast_hourly_relative_humidity_2m_lead_4h,
    baseline.forecast_hourly_relative_humidity_2m_lead_8h,
    baseline.forecast_hourly_relative_humidity_2m_lead_16h,
    baseline.forecast_hourly_relative_humidity_2m_lead_32h,
    baseline.forecast_hourly_relative_humidity_2m_lead_64h,
    baseline.forecast_hourly_relative_humidity_2m_lead_96h,
    baseline.forecast_hourly_relative_humidity_2m_lead_168h,
    baseline.forecast_hourly_weather_code_lead_1h,
    baseline.forecast_hourly_weather_code_lead_2h,
    baseline.forecast_hourly_weather_code_lead_4h,
    baseline.forecast_hourly_weather_code_lead_8h,
    baseline.forecast_hourly_weather_code_lead_16h,
    baseline.forecast_hourly_weather_code_lead_32h,
    baseline.forecast_hourly_weather_code_lead_64h,
    baseline.forecast_hourly_weather_code_lead_96h,
    baseline.forecast_hourly_weather_code_lead_168h,
    baseline.forecast_hourly_cloud_cover_lead_1h,
    baseline.forecast_hourly_cloud_cover_lead_2h,
    baseline.forecast_hourly_cloud_cover_lead_4h,
    baseline.forecast_hourly_cloud_cover_lead_8h,
    baseline.forecast_hourly_cloud_cover_lead_16h,
    baseline.forecast_hourly_cloud_cover_lead_32h,
    baseline.forecast_hourly_cloud_cover_lead_64h,
    baseline.forecast_hourly_cloud_cover_lead_96h,
    baseline.forecast_hourly_cloud_cover_lead_168h,
    baseline.forecast_hourly_wind_speed_10m_lead_1h,
    baseline.forecast_hourly_wind_speed_10m_lead_2h,
    baseline.forecast_hourly_wind_speed_10m_lead_4h,
    baseline.forecast_hourly_wind_speed_10m_lead_8h,
    baseline.forecast_hourly_wind_speed_10m_lead_16h,
    baseline.forecast_hourly_wind_speed_10m_lead_32h,
    baseline.forecast_hourly_wind_speed_10m_lead_64h,
    baseline.forecast_hourly_wind_speed_10m_lead_96h,
    baseline.forecast_hourly_wind_speed_10m_lead_168h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_1h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_2h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_4h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_8h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_16h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_32h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_64h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_96h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_168h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_1h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_2h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_4h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_8h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_16h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_32h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_64h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_96h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_168h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_1h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_2h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_4h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_8h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_16h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_32h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_64h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_96h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_168h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_1h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_2h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_4h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_8h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_16h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_32h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_64h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_96h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_168h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_1h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_2h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_4h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_8h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_16h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_32h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_64h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_96h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_168h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_1h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_2h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_4h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_8h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_16h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_32h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_64h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_96h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_168h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_1h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_2h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_4h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_8h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_16h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_32h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_64h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_96h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_168h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_1h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_2h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_4h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_8h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_16h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_32h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_64h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_96h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_168h,
    baseline.forecast_daily_weather_code,
    baseline.forecast_daily_temperature_2m_mean,
    baseline.forecast_daily_temperature_2m_max,
    baseline.forecast_daily_temperature_2m_min,
    baseline.forecast_daily_sunshine_duration,
    baseline.forecast_daily_precipitation_sum,
    baseline.forecast_daily_rain_sum,
    baseline.forecast_daily_snowfall_sum,
    baseline.forecast_daily_shortwave_radiation_sum,
    baseline.forecast_daily_et0_fao_evapotranspiration,
    baseline.forecast_daily_wind_speed_10m_max,
    baseline.actual_generation_biomass,
    baseline.actual_generation_brown_coal,
    baseline.actual_generation_coal_gas,
    baseline.actual_generation_gas,
    baseline.actual_generation_hard_coal,
    baseline.actual_generation_oil,
    baseline.actual_generation_geothermal,
    baseline.actual_generation_hydro_pumped_storage,
    baseline.actual_generation_hydro_run_of_river,
    baseline.actual_generation_hydro_reservoir,
    baseline.actual_generation_nuclear,
    baseline.actual_generation_solar,
    baseline.actual_generation_waste,
    baseline.actual_generation_wind_offshore,
    baseline.actual_generation_wind_onshore,
    baseline.actual_generation_other,
    baseline.actual_generation_other_renewable,
    baseline.day_ahead_load_total_forecast_mw,
    baseline.day_ahead_solar_generation_forecast_mw,
    baseline.day_ahead_wind_offshore_generation_forecast_mw,
    baseline.day_ahead_wind_onshore_generation_forecast_mw,
    baseline.day_ahead_residual_load_forecast_mw,
    baseline.day_ahead_residual_load_share,
    baseline.week_ahead_load_forecast_min_mw,
    baseline.week_ahead_load_forecast_max_mw,
    baseline.week_ahead_load_forecast_midpoint_mw,
    baseline.day_ahead_price_eur_mwh,
    baseline.rebap_preis,
    baseline.nrv_saldo_mw,
    baseline.step_of_day,
    baseline.day_of_week,
    baseline.day_of_year,
    baseline.week_of_year,
    baseline.month_of_year,
    baseline.quarter_of_year,
    baseline.is_weekend,
    baseline.is_winter,
    baseline.is_summer,
    baseline.hour_sin,
    baseline.hour_cos,
    baseline.dow_sin,
    baseline.dow_cos,
    baseline.doy_sin,
    baseline.doy_cos,
    baseline.month_sin,
    baseline.month_cos,
    baseline.unplanned_outage_lag_1h,
    baseline.unplanned_outage_lag_24h,
    baseline.unplanned_outage_lag_7d,
    baseline.unplanned_outage_count_prev_24h,
    baseline.unplanned_outage_count_prev_7d,
    baseline.unplanned_outage_ratio_prev_24h,
    baseline.unplanned_outage_ratio_prev_7d,
    baseline.hours_since_last_unplanned_outage_start,
    baseline.hours_since_last_unplanned_outage_end,
    baseline.has_observed_prior_unplanned_outage_start,
    baseline.has_observed_prior_unplanned_outage_end,
    baseline.unplanned_outage_starts_prev_30d,
    baseline.unplanned_outage_starts_prev_90d,
    baseline.unplanned_outage_starts_prev_365d,
    baseline.unplanned_outage_ratio_prev_30d,
    baseline.unplanned_outage_ratio_prev_90d,
    baseline.unplanned_outage_ratio_prev_365d,
    baseline.pegel_wert_lag_1h,
    baseline.pegel_wert_lag_24h,
    baseline.pegel_wert_lag_7d,
    baseline.pegel_wert_avg_prev_24h,
    baseline.pegel_wert_min_prev_24h,
    baseline.pegel_wert_max_prev_24h,
    baseline.pegel_wert_stddev_prev_24h,
    baseline.pegel_wert_avg_prev_7d,
    baseline.pegel_wert_stddev_prev_7d,
    baseline.pegel_wert_delta_prev_1h,
    baseline.pegel_wert_delta_prev_24h,
    baseline.pegel_wert_delta_prev_72h,
    baseline.hourly_temperature_2m_lag_1h,
    baseline.hourly_temperature_2m_lag_24h,
    baseline.hourly_temperature_2m_lag_7d,
    baseline.hourly_temperature_2m_avg_prev_24h,
    baseline.hourly_temperature_2m_min_prev_24h,
    baseline.hourly_temperature_2m_max_prev_24h,
    baseline.hourly_temperature_2m_stddev_prev_24h,
    baseline.hourly_temperature_2m_avg_prev_7d,
    baseline.hourly_temperature_2m_stddev_prev_7d,
    baseline.hourly_temperature_2m_delta_prev_1h,
    baseline.hourly_rain_lag_1h,
    baseline.hourly_rain_lag_24h,
    baseline.hourly_rain_lag_7d,
    baseline.hourly_rain_avg_prev_24h,
    baseline.hourly_rain_sum_prev_24h,
    baseline.hourly_rain_max_prev_24h,
    baseline.hourly_rain_avg_prev_7d,
    baseline.hourly_rain_sum_prev_7d,
    baseline.hourly_wind_speed_10m_lag_1h,
    baseline.hourly_wind_speed_10m_lag_24h,
    baseline.hourly_wind_speed_10m_lag_7d,
    baseline.hourly_wind_speed_10m_avg_prev_24h,
    baseline.hourly_wind_speed_10m_max_prev_24h,
    baseline.hourly_wind_speed_10m_stddev_prev_24h,
    baseline.hourly_wind_speed_10m_avg_prev_7d,
    baseline.hourly_wind_speed_10m_stddev_prev_7d,
    baseline.actual_generation_brown_coal_lag_1h,
    baseline.actual_generation_brown_coal_lag_24h,
    baseline.actual_generation_brown_coal_lag_7d,
    baseline.actual_generation_brown_coal_avg_prev_24h,
    baseline.actual_generation_brown_coal_avg_prev_7d,
    baseline.actual_generation_gas_lag_1h,
    baseline.actual_generation_gas_lag_24h,
    baseline.actual_generation_gas_lag_7d,
    baseline.actual_generation_gas_avg_prev_24h,
    baseline.actual_generation_gas_avg_prev_7d,
    baseline.actual_generation_hard_coal_lag_1h,
    baseline.actual_generation_hard_coal_lag_24h,
    baseline.actual_generation_hard_coal_lag_7d,
    baseline.actual_generation_hard_coal_avg_prev_24h,
    baseline.actual_generation_hard_coal_avg_prev_7d,
    baseline.actual_generation_hydro_run_of_river_lag_1h,
    baseline.actual_generation_hydro_run_of_river_lag_24h,
    baseline.actual_generation_hydro_run_of_river_lag_7d,
    baseline.actual_generation_hydro_run_of_river_avg_prev_24h,
    baseline.actual_generation_hydro_run_of_river_avg_prev_7d,
    baseline.actual_generation_hydro_reservoir_lag_1h,
    baseline.actual_generation_hydro_reservoir_lag_24h,
    baseline.actual_generation_hydro_reservoir_lag_7d,
    baseline.actual_generation_hydro_reservoir_avg_prev_24h,
    baseline.actual_generation_hydro_reservoir_avg_prev_7d,
    baseline.actual_generation_nuclear_lag_1h,
    baseline.actual_generation_nuclear_lag_24h,
    baseline.actual_generation_nuclear_lag_7d,
    baseline.actual_generation_nuclear_avg_prev_24h,
    baseline.actual_generation_nuclear_avg_prev_7d,
    baseline.actual_generation_solar_lag_1h,
    baseline.actual_generation_solar_lag_24h,
    baseline.actual_generation_solar_lag_7d,
    baseline.actual_generation_solar_avg_prev_24h,
    baseline.actual_generation_solar_avg_prev_7d,
    baseline.actual_generation_wind_offshore_lag_1h,
    baseline.actual_generation_wind_offshore_lag_24h,
    baseline.actual_generation_wind_offshore_lag_7d,
    baseline.actual_generation_wind_offshore_avg_prev_24h,
    baseline.actual_generation_wind_offshore_avg_prev_7d,
    baseline.actual_generation_wind_onshore_lag_1h,
    baseline.actual_generation_wind_onshore_lag_24h,
    baseline.actual_generation_wind_onshore_lag_7d,
    baseline.actual_generation_wind_onshore_avg_prev_24h,
    baseline.actual_generation_wind_onshore_avg_prev_7d,
    baseline.day_ahead_load_total_forecast_mw_lag_1h,
    baseline.day_ahead_load_total_forecast_mw_lag_24h,
    baseline.day_ahead_load_total_forecast_mw_lag_7d,
    baseline.day_ahead_load_total_forecast_mw_avg_prev_24h,
    baseline.day_ahead_load_total_forecast_mw_stddev_prev_24h,
    baseline.day_ahead_load_total_forecast_mw_avg_prev_7d,
    baseline.day_ahead_residual_load_forecast_mw_lag_1h,
    baseline.day_ahead_residual_load_forecast_mw_lag_24h,
    baseline.day_ahead_residual_load_forecast_mw_lag_7d,
    baseline.day_ahead_residual_load_forecast_mw_avg_prev_24h,
    baseline.day_ahead_residual_load_forecast_mw_stddev_prev_24h,
    baseline.day_ahead_residual_load_forecast_mw_avg_prev_7d,
    baseline.week_ahead_load_forecast_midpoint_mw_lag_1h,
    baseline.week_ahead_load_forecast_midpoint_mw_lag_24h,
    baseline.week_ahead_load_forecast_midpoint_mw_lag_7d,
    baseline.week_ahead_load_forecast_midpoint_mw_avg_prev_24h,
    baseline.week_ahead_load_forecast_midpoint_mw_stddev_prev_24h,
    baseline.week_ahead_load_forecast_midpoint_mw_avg_prev_7d,
    baseline.day_ahead_price_eur_mwh_lag_1h,
    baseline.day_ahead_price_eur_mwh_lag_24h,
    baseline.day_ahead_price_eur_mwh_lag_7d,
    baseline.day_ahead_price_eur_mwh_avg_prev_24h,
    baseline.day_ahead_price_eur_mwh_min_prev_24h,
    baseline.day_ahead_price_eur_mwh_max_prev_24h,
    baseline.day_ahead_price_eur_mwh_stddev_prev_24h,
    baseline.day_ahead_price_eur_mwh_avg_prev_7d,
    baseline.rebap_preis_lag_1h,
    baseline.rebap_preis_lag_24h,
    baseline.rebap_preis_lag_7d,
    baseline.rebap_preis_avg_prev_24h,
    baseline.rebap_preis_stddev_prev_24h,
    baseline.nrv_saldo_mw_lag_1h,
    baseline.nrv_saldo_mw_lag_24h,
    baseline.nrv_saldo_mw_lag_7d,
    baseline.nrv_saldo_mw_avg_prev_24h,
    baseline.nrv_saldo_mw_stddev_prev_24h,
    baseline.new_unplanned_outage_start_next_0_1h,
    baseline.new_unplanned_outage_start_next_1_2h,
    baseline.new_unplanned_outage_start_next_2_4h,
    baseline.new_unplanned_outage_start_next_4_8h,
    baseline.new_unplanned_outage_start_next_8_16h,
    baseline.new_unplanned_outage_start_next_16_32h,
    baseline.new_unplanned_outage_start_next_32_64h,
    baseline.new_unplanned_outage_start_next_64_96h,
    baseline.new_unplanned_outage_start_next_96_168h,
    baseline.unplanned_outage_active_next_0_1h,
    baseline.unplanned_outage_active_next_1_2h,
    baseline.unplanned_outage_active_next_2_4h,
    baseline.unplanned_outage_active_next_4_8h,
    baseline.unplanned_outage_active_next_8_16h,
    baseline.unplanned_outage_active_next_16_32h,
    baseline.unplanned_outage_active_next_32_64h,
    baseline.unplanned_outage_active_next_64_96h,
    baseline.unplanned_outage_active_next_96_168h,
    smard_bridge.smard_power_plant AS resource_group_id,
    source.smard_generation_mw,
    source.smard_generation_mw_lag_1h,
    source.smard_generation_mw_lag_24h,
    source.smard_generation_mw_lag_7d,
    source.smard_generation_mw_avg_prev_24h,
    source.smard_generation_mw_avg_prev_7d,
    source.smard_generation_mw_min_prev_24h,
    source.smard_generation_mw_max_prev_24h,
    source.smard_generation_mw_stddev_prev_24h,
    source.smard_generation_mw_delta_prev_1h
   FROM ml.known_at_t baseline
     JOIN analytics.timeseries_features source ON source.resource_eic = baseline.resource_eic AND source."timestamp" = baseline."timestamp"
     JOIN analytics.smard_generation_by_resource_hour smard_bridge ON smard_bridge.resource_eic = source.resource_eic AND smard_bridge."timestamp" = source."timestamp"
  WHERE source.smard_generation_available IS TRUE AND source."timestamp" >= '2016-01-01 00:00:00+01'::timestamp with time zone AND smard_bridge.smard_power_plant IS NOT NULL AND source.smard_observed_hours_prev_24h = 24 AND source.smard_observed_hours_prev_168h = 168 AND source.smard_generation_mw IS NOT NULL AND source.smard_generation_mw_lag_1h IS NOT NULL AND source.smard_generation_mw_lag_24h IS NOT NULL AND source.smard_generation_mw_lag_7d IS NOT NULL AND source.smard_generation_mw_avg_prev_24h IS NOT NULL AND source.smard_generation_mw_avg_prev_7d IS NOT NULL AND source.smard_generation_mw_min_prev_24h IS NOT NULL AND source.smard_generation_mw_max_prev_24h IS NOT NULL AND source.smard_generation_mw_stddev_prev_24h IS NOT NULL AND source.smard_generation_mw_delta_prev_1h IS NOT NULL;
```

<a id="ml-known_futures"></a>

## ml.known_futures

- Type: `VIEW`
- Columns: `693`
- Rows: `5871168`
- Comment: Final known-futures retrospective model view from 2016-01-01 Europe/Berlin onward. Includes observed Pegel/hourly-weather point leads at the target endpoints through 168h, other source-specific observed leads, future-window and future-delta context, observed full-day weather summaries, plus separately named Open-Meteo forecast/synthesis hourly leads and local-date daily summaries; forecast issue times are intentionally ignored. Synthetic historical values are retrospective weather reconstructions based on realized valid-time weather and a modelled error, not deployable real-time covariates. Excludes same-hour outage-event payloads, SMARD columns, raw sunrise/sunset timestamp proxies, full-sample Pegel reference features, and raw lifecycle audit columns. Keeps derived asset age and causal history features, complete target windows through 168h inside the validated resource operating interval, and requires 8760 prior outage-history support hours, including the dedicated 2015 warm-up, plus 8760 hours since commissioning when that date is known.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `lat` | `numeric` |  |
| 3 | `lon` | `numeric` |  |
| 4 | `state` | `text` |  |
| 5 | `nearest_station_number` | `character varying(50)` |  |
| 6 | `distance_to_station_km` | `double precision` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `nominal_power_mw` | `numeric` |  |
| 9 | `asset_age_years` | `double precision` |  |
| 10 | `unplanned_outage` | `boolean` |  |
| 11 | `timestamp` | `timestamp with time zone` |  |
| 12 | `pegel_wert` | `numeric` |  |
| 13 | `pegel_wert_24h_avg` | `numeric` |  |
| 14 | `pegel_wert_station_causal_zscore` | `double precision` |  |
| 15 | `is_holiday` | `boolean` |  |
| 16 | `hourly_temperature_2m` | `double precision` |  |
| 17 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 18 | `hourly_rain` | `double precision` |  |
| 19 | `hourly_snowfall` | `double precision` |  |
| 20 | `hourly_snow_depth` | `double precision` |  |
| 21 | `hourly_dew_point_2m` | `double precision` |  |
| 22 | `hourly_relative_humidity_2m` | `double precision` |  |
| 23 | `hourly_weather_code` | `integer` |  |
| 24 | `hourly_cloud_cover` | `double precision` |  |
| 25 | `hourly_wind_speed_10m` | `double precision` |  |
| 26 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 27 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 28 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 29 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 30 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 31 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 32 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 33 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 34 | `forecast_hourly_temperature_2m_lead_1h` | `double precision` |  |
| 35 | `forecast_hourly_temperature_2m_lead_2h` | `double precision` |  |
| 36 | `forecast_hourly_temperature_2m_lead_4h` | `double precision` |  |
| 37 | `forecast_hourly_temperature_2m_lead_8h` | `double precision` |  |
| 38 | `forecast_hourly_temperature_2m_lead_16h` | `double precision` |  |
| 39 | `forecast_hourly_temperature_2m_lead_32h` | `double precision` |  |
| 40 | `forecast_hourly_temperature_2m_lead_64h` | `double precision` |  |
| 41 | `forecast_hourly_temperature_2m_lead_96h` | `double precision` |  |
| 42 | `forecast_hourly_temperature_2m_lead_168h` | `double precision` |  |
| 43 | `forecast_hourly_et0_fao_evapotranspiration_lead_1h` | `double precision` |  |
| 44 | `forecast_hourly_et0_fao_evapotranspiration_lead_2h` | `double precision` |  |
| 45 | `forecast_hourly_et0_fao_evapotranspiration_lead_4h` | `double precision` |  |
| 46 | `forecast_hourly_et0_fao_evapotranspiration_lead_8h` | `double precision` |  |
| 47 | `forecast_hourly_et0_fao_evapotranspiration_lead_16h` | `double precision` |  |
| 48 | `forecast_hourly_et0_fao_evapotranspiration_lead_32h` | `double precision` |  |
| 49 | `forecast_hourly_et0_fao_evapotranspiration_lead_64h` | `double precision` |  |
| 50 | `forecast_hourly_et0_fao_evapotranspiration_lead_96h` | `double precision` |  |
| 51 | `forecast_hourly_et0_fao_evapotranspiration_lead_168h` | `double precision` |  |
| 52 | `forecast_hourly_rain_lead_1h` | `double precision` |  |
| 53 | `forecast_hourly_rain_lead_2h` | `double precision` |  |
| 54 | `forecast_hourly_rain_lead_4h` | `double precision` |  |
| 55 | `forecast_hourly_rain_lead_8h` | `double precision` |  |
| 56 | `forecast_hourly_rain_lead_16h` | `double precision` |  |
| 57 | `forecast_hourly_rain_lead_32h` | `double precision` |  |
| 58 | `forecast_hourly_rain_lead_64h` | `double precision` |  |
| 59 | `forecast_hourly_rain_lead_96h` | `double precision` |  |
| 60 | `forecast_hourly_rain_lead_168h` | `double precision` |  |
| 61 | `forecast_hourly_snowfall_lead_1h` | `double precision` |  |
| 62 | `forecast_hourly_snowfall_lead_2h` | `double precision` |  |
| 63 | `forecast_hourly_snowfall_lead_4h` | `double precision` |  |
| 64 | `forecast_hourly_snowfall_lead_8h` | `double precision` |  |
| 65 | `forecast_hourly_snowfall_lead_16h` | `double precision` |  |
| 66 | `forecast_hourly_snowfall_lead_32h` | `double precision` |  |
| 67 | `forecast_hourly_snowfall_lead_64h` | `double precision` |  |
| 68 | `forecast_hourly_snowfall_lead_96h` | `double precision` |  |
| 69 | `forecast_hourly_snowfall_lead_168h` | `double precision` |  |
| 70 | `forecast_hourly_snow_depth_lead_1h` | `double precision` |  |
| 71 | `forecast_hourly_snow_depth_lead_2h` | `double precision` |  |
| 72 | `forecast_hourly_snow_depth_lead_4h` | `double precision` |  |
| 73 | `forecast_hourly_snow_depth_lead_8h` | `double precision` |  |
| 74 | `forecast_hourly_snow_depth_lead_16h` | `double precision` |  |
| 75 | `forecast_hourly_snow_depth_lead_32h` | `double precision` |  |
| 76 | `forecast_hourly_snow_depth_lead_64h` | `double precision` |  |
| 77 | `forecast_hourly_snow_depth_lead_96h` | `double precision` |  |
| 78 | `forecast_hourly_snow_depth_lead_168h` | `double precision` |  |
| 79 | `forecast_hourly_dew_point_2m_lead_1h` | `double precision` |  |
| 80 | `forecast_hourly_dew_point_2m_lead_2h` | `double precision` |  |
| 81 | `forecast_hourly_dew_point_2m_lead_4h` | `double precision` |  |
| 82 | `forecast_hourly_dew_point_2m_lead_8h` | `double precision` |  |
| 83 | `forecast_hourly_dew_point_2m_lead_16h` | `double precision` |  |
| 84 | `forecast_hourly_dew_point_2m_lead_32h` | `double precision` |  |
| 85 | `forecast_hourly_dew_point_2m_lead_64h` | `double precision` |  |
| 86 | `forecast_hourly_dew_point_2m_lead_96h` | `double precision` |  |
| 87 | `forecast_hourly_dew_point_2m_lead_168h` | `double precision` |  |
| 88 | `forecast_hourly_relative_humidity_2m_lead_1h` | `double precision` |  |
| 89 | `forecast_hourly_relative_humidity_2m_lead_2h` | `double precision` |  |
| 90 | `forecast_hourly_relative_humidity_2m_lead_4h` | `double precision` |  |
| 91 | `forecast_hourly_relative_humidity_2m_lead_8h` | `double precision` |  |
| 92 | `forecast_hourly_relative_humidity_2m_lead_16h` | `double precision` |  |
| 93 | `forecast_hourly_relative_humidity_2m_lead_32h` | `double precision` |  |
| 94 | `forecast_hourly_relative_humidity_2m_lead_64h` | `double precision` |  |
| 95 | `forecast_hourly_relative_humidity_2m_lead_96h` | `double precision` |  |
| 96 | `forecast_hourly_relative_humidity_2m_lead_168h` | `double precision` |  |
| 97 | `forecast_hourly_weather_code_lead_1h` | `integer` |  |
| 98 | `forecast_hourly_weather_code_lead_2h` | `integer` |  |
| 99 | `forecast_hourly_weather_code_lead_4h` | `integer` |  |
| 100 | `forecast_hourly_weather_code_lead_8h` | `integer` |  |
| 101 | `forecast_hourly_weather_code_lead_16h` | `integer` |  |
| 102 | `forecast_hourly_weather_code_lead_32h` | `integer` |  |
| 103 | `forecast_hourly_weather_code_lead_64h` | `integer` |  |
| 104 | `forecast_hourly_weather_code_lead_96h` | `integer` |  |
| 105 | `forecast_hourly_weather_code_lead_168h` | `integer` |  |
| 106 | `forecast_hourly_cloud_cover_lead_1h` | `double precision` |  |
| 107 | `forecast_hourly_cloud_cover_lead_2h` | `double precision` |  |
| 108 | `forecast_hourly_cloud_cover_lead_4h` | `double precision` |  |
| 109 | `forecast_hourly_cloud_cover_lead_8h` | `double precision` |  |
| 110 | `forecast_hourly_cloud_cover_lead_16h` | `double precision` |  |
| 111 | `forecast_hourly_cloud_cover_lead_32h` | `double precision` |  |
| 112 | `forecast_hourly_cloud_cover_lead_64h` | `double precision` |  |
| 113 | `forecast_hourly_cloud_cover_lead_96h` | `double precision` |  |
| 114 | `forecast_hourly_cloud_cover_lead_168h` | `double precision` |  |
| 115 | `forecast_hourly_wind_speed_10m_lead_1h` | `double precision` |  |
| 116 | `forecast_hourly_wind_speed_10m_lead_2h` | `double precision` |  |
| 117 | `forecast_hourly_wind_speed_10m_lead_4h` | `double precision` |  |
| 118 | `forecast_hourly_wind_speed_10m_lead_8h` | `double precision` |  |
| 119 | `forecast_hourly_wind_speed_10m_lead_16h` | `double precision` |  |
| 120 | `forecast_hourly_wind_speed_10m_lead_32h` | `double precision` |  |
| 121 | `forecast_hourly_wind_speed_10m_lead_64h` | `double precision` |  |
| 122 | `forecast_hourly_wind_speed_10m_lead_96h` | `double precision` |  |
| 123 | `forecast_hourly_wind_speed_10m_lead_168h` | `double precision` |  |
| 124 | `forecast_hourly_soil_temperature_0_to_7cm_lead_1h` | `double precision` |  |
| 125 | `forecast_hourly_soil_temperature_0_to_7cm_lead_2h` | `double precision` |  |
| 126 | `forecast_hourly_soil_temperature_0_to_7cm_lead_4h` | `double precision` |  |
| 127 | `forecast_hourly_soil_temperature_0_to_7cm_lead_8h` | `double precision` |  |
| 128 | `forecast_hourly_soil_temperature_0_to_7cm_lead_16h` | `double precision` |  |
| 129 | `forecast_hourly_soil_temperature_0_to_7cm_lead_32h` | `double precision` |  |
| 130 | `forecast_hourly_soil_temperature_0_to_7cm_lead_64h` | `double precision` |  |
| 131 | `forecast_hourly_soil_temperature_0_to_7cm_lead_96h` | `double precision` |  |
| 132 | `forecast_hourly_soil_temperature_0_to_7cm_lead_168h` | `double precision` |  |
| 133 | `forecast_hourly_soil_moisture_0_to_7cm_lead_1h` | `double precision` |  |
| 134 | `forecast_hourly_soil_moisture_0_to_7cm_lead_2h` | `double precision` |  |
| 135 | `forecast_hourly_soil_moisture_0_to_7cm_lead_4h` | `double precision` |  |
| 136 | `forecast_hourly_soil_moisture_0_to_7cm_lead_8h` | `double precision` |  |
| 137 | `forecast_hourly_soil_moisture_0_to_7cm_lead_16h` | `double precision` |  |
| 138 | `forecast_hourly_soil_moisture_0_to_7cm_lead_32h` | `double precision` |  |
| 139 | `forecast_hourly_soil_moisture_0_to_7cm_lead_64h` | `double precision` |  |
| 140 | `forecast_hourly_soil_moisture_0_to_7cm_lead_96h` | `double precision` |  |
| 141 | `forecast_hourly_soil_moisture_0_to_7cm_lead_168h` | `double precision` |  |
| 142 | `forecast_hourly_soil_moisture_7_to_28cm_lead_1h` | `double precision` |  |
| 143 | `forecast_hourly_soil_moisture_7_to_28cm_lead_2h` | `double precision` |  |
| 144 | `forecast_hourly_soil_moisture_7_to_28cm_lead_4h` | `double precision` |  |
| 145 | `forecast_hourly_soil_moisture_7_to_28cm_lead_8h` | `double precision` |  |
| 146 | `forecast_hourly_soil_moisture_7_to_28cm_lead_16h` | `double precision` |  |
| 147 | `forecast_hourly_soil_moisture_7_to_28cm_lead_32h` | `double precision` |  |
| 148 | `forecast_hourly_soil_moisture_7_to_28cm_lead_64h` | `double precision` |  |
| 149 | `forecast_hourly_soil_moisture_7_to_28cm_lead_96h` | `double precision` |  |
| 150 | `forecast_hourly_soil_moisture_7_to_28cm_lead_168h` | `double precision` |  |
| 151 | `forecast_hourly_soil_temperature_7_to_28cm_lead_1h` | `double precision` |  |
| 152 | `forecast_hourly_soil_temperature_7_to_28cm_lead_2h` | `double precision` |  |
| 153 | `forecast_hourly_soil_temperature_7_to_28cm_lead_4h` | `double precision` |  |
| 154 | `forecast_hourly_soil_temperature_7_to_28cm_lead_8h` | `double precision` |  |
| 155 | `forecast_hourly_soil_temperature_7_to_28cm_lead_16h` | `double precision` |  |
| 156 | `forecast_hourly_soil_temperature_7_to_28cm_lead_32h` | `double precision` |  |
| 157 | `forecast_hourly_soil_temperature_7_to_28cm_lead_64h` | `double precision` |  |
| 158 | `forecast_hourly_soil_temperature_7_to_28cm_lead_96h` | `double precision` |  |
| 159 | `forecast_hourly_soil_temperature_7_to_28cm_lead_168h` | `double precision` |  |
| 160 | `forecast_hourly_soil_moisture_28_to_100cm_lead_1h` | `double precision` |  |
| 161 | `forecast_hourly_soil_moisture_28_to_100cm_lead_2h` | `double precision` |  |
| 162 | `forecast_hourly_soil_moisture_28_to_100cm_lead_4h` | `double precision` |  |
| 163 | `forecast_hourly_soil_moisture_28_to_100cm_lead_8h` | `double precision` |  |
| 164 | `forecast_hourly_soil_moisture_28_to_100cm_lead_16h` | `double precision` |  |
| 165 | `forecast_hourly_soil_moisture_28_to_100cm_lead_32h` | `double precision` |  |
| 166 | `forecast_hourly_soil_moisture_28_to_100cm_lead_64h` | `double precision` |  |
| 167 | `forecast_hourly_soil_moisture_28_to_100cm_lead_96h` | `double precision` |  |
| 168 | `forecast_hourly_soil_moisture_28_to_100cm_lead_168h` | `double precision` |  |
| 169 | `forecast_hourly_soil_moisture_100_to_255cm_lead_1h` | `double precision` |  |
| 170 | `forecast_hourly_soil_moisture_100_to_255cm_lead_2h` | `double precision` |  |
| 171 | `forecast_hourly_soil_moisture_100_to_255cm_lead_4h` | `double precision` |  |
| 172 | `forecast_hourly_soil_moisture_100_to_255cm_lead_8h` | `double precision` |  |
| 173 | `forecast_hourly_soil_moisture_100_to_255cm_lead_16h` | `double precision` |  |
| 174 | `forecast_hourly_soil_moisture_100_to_255cm_lead_32h` | `double precision` |  |
| 175 | `forecast_hourly_soil_moisture_100_to_255cm_lead_64h` | `double precision` |  |
| 176 | `forecast_hourly_soil_moisture_100_to_255cm_lead_96h` | `double precision` |  |
| 177 | `forecast_hourly_soil_moisture_100_to_255cm_lead_168h` | `double precision` |  |
| 178 | `forecast_hourly_soil_temperature_28_to_100cm_lead_1h` | `double precision` |  |
| 179 | `forecast_hourly_soil_temperature_28_to_100cm_lead_2h` | `double precision` |  |
| 180 | `forecast_hourly_soil_temperature_28_to_100cm_lead_4h` | `double precision` |  |
| 181 | `forecast_hourly_soil_temperature_28_to_100cm_lead_8h` | `double precision` |  |
| 182 | `forecast_hourly_soil_temperature_28_to_100cm_lead_16h` | `double precision` |  |
| 183 | `forecast_hourly_soil_temperature_28_to_100cm_lead_32h` | `double precision` |  |
| 184 | `forecast_hourly_soil_temperature_28_to_100cm_lead_64h` | `double precision` |  |
| 185 | `forecast_hourly_soil_temperature_28_to_100cm_lead_96h` | `double precision` |  |
| 186 | `forecast_hourly_soil_temperature_28_to_100cm_lead_168h` | `double precision` |  |
| 187 | `forecast_hourly_soil_temperature_100_to_255cm_lead_1h` | `double precision` |  |
| 188 | `forecast_hourly_soil_temperature_100_to_255cm_lead_2h` | `double precision` |  |
| 189 | `forecast_hourly_soil_temperature_100_to_255cm_lead_4h` | `double precision` |  |
| 190 | `forecast_hourly_soil_temperature_100_to_255cm_lead_8h` | `double precision` |  |
| 191 | `forecast_hourly_soil_temperature_100_to_255cm_lead_16h` | `double precision` |  |
| 192 | `forecast_hourly_soil_temperature_100_to_255cm_lead_32h` | `double precision` |  |
| 193 | `forecast_hourly_soil_temperature_100_to_255cm_lead_64h` | `double precision` |  |
| 194 | `forecast_hourly_soil_temperature_100_to_255cm_lead_96h` | `double precision` |  |
| 195 | `forecast_hourly_soil_temperature_100_to_255cm_lead_168h` | `double precision` |  |
| 196 | `forecast_daily_weather_code` | `integer` |  |
| 197 | `forecast_daily_temperature_2m_mean` | `double precision` |  |
| 198 | `forecast_daily_temperature_2m_max` | `double precision` |  |
| 199 | `forecast_daily_temperature_2m_min` | `double precision` |  |
| 200 | `forecast_daily_sunshine_duration` | `double precision` |  |
| 201 | `forecast_daily_precipitation_sum` | `double precision` |  |
| 202 | `forecast_daily_rain_sum` | `double precision` |  |
| 203 | `forecast_daily_snowfall_sum` | `double precision` |  |
| 204 | `forecast_daily_shortwave_radiation_sum` | `double precision` |  |
| 205 | `forecast_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 206 | `forecast_daily_wind_speed_10m_max` | `double precision` |  |
| 207 | `daily_weather_code` | `integer` |  |
| 208 | `daily_temperature_2m_mean` | `double precision` |  |
| 209 | `daily_temperature_2m_max` | `double precision` |  |
| 210 | `daily_temperature_2m_min` | `double precision` |  |
| 211 | `daily_sunshine_duration` | `double precision` |  |
| 212 | `daily_precipitation_sum` | `double precision` |  |
| 213 | `daily_rain_sum` | `double precision` |  |
| 214 | `daily_snowfall_sum` | `double precision` |  |
| 215 | `daily_shortwave_radiation_sum` | `double precision` |  |
| 216 | `daily_et0_fao_evapotranspiration` | `double precision` |  |
| 217 | `daily_wind_speed_10m_max` | `double precision` |  |
| 218 | `actual_generation_biomass` | `double precision` |  |
| 219 | `actual_generation_brown_coal` | `double precision` |  |
| 220 | `actual_generation_coal_gas` | `double precision` |  |
| 221 | `actual_generation_gas` | `double precision` |  |
| 222 | `actual_generation_hard_coal` | `double precision` |  |
| 223 | `actual_generation_oil` | `double precision` |  |
| 224 | `actual_generation_geothermal` | `double precision` |  |
| 225 | `actual_generation_hydro_pumped_storage` | `double precision` |  |
| 226 | `actual_generation_hydro_run_of_river` | `double precision` |  |
| 227 | `actual_generation_hydro_reservoir` | `double precision` |  |
| 228 | `actual_generation_nuclear` | `double precision` |  |
| 229 | `actual_generation_solar` | `double precision` |  |
| 230 | `actual_generation_waste` | `double precision` |  |
| 231 | `actual_generation_wind_offshore` | `double precision` |  |
| 232 | `actual_generation_wind_onshore` | `double precision` |  |
| 233 | `actual_generation_other` | `double precision` |  |
| 234 | `actual_generation_other_renewable` | `double precision` |  |
| 235 | `day_ahead_load_total_forecast_mw` | `double precision` |  |
| 236 | `day_ahead_solar_generation_forecast_mw` | `double precision` |  |
| 237 | `day_ahead_wind_offshore_generation_forecast_mw` | `double precision` |  |
| 238 | `day_ahead_wind_onshore_generation_forecast_mw` | `double precision` |  |
| 239 | `day_ahead_residual_load_forecast_mw` | `double precision` |  |
| 240 | `day_ahead_residual_load_share` | `double precision` |  |
| 241 | `week_ahead_load_forecast_min_mw` | `double precision` |  |
| 242 | `week_ahead_load_forecast_max_mw` | `double precision` |  |
| 243 | `week_ahead_load_forecast_midpoint_mw` | `double precision` |  |
| 244 | `day_ahead_price_eur_mwh` | `double precision` |  |
| 245 | `rebap_preis` | `double precision` |  |
| 246 | `nrv_saldo_mw` | `double precision` |  |
| 247 | `step_of_day` | `integer` |  |
| 248 | `day_of_week` | `integer` |  |
| 249 | `day_of_year` | `integer` |  |
| 250 | `week_of_year` | `integer` |  |
| 251 | `month_of_year` | `integer` |  |
| 252 | `quarter_of_year` | `integer` |  |
| 253 | `is_weekend` | `integer` |  |
| 254 | `is_winter` | `integer` |  |
| 255 | `is_summer` | `integer` |  |
| 256 | `hour_sin` | `double precision` |  |
| 257 | `hour_cos` | `double precision` |  |
| 258 | `dow_sin` | `double precision` |  |
| 259 | `dow_cos` | `double precision` |  |
| 260 | `doy_sin` | `double precision` |  |
| 261 | `doy_cos` | `double precision` |  |
| 262 | `month_sin` | `double precision` |  |
| 263 | `month_cos` | `double precision` |  |
| 264 | `unplanned_outage_lag_1h` | `boolean` |  |
| 265 | `unplanned_outage_lag_24h` | `boolean` |  |
| 266 | `unplanned_outage_lag_7d` | `boolean` |  |
| 267 | `unplanned_outage_count_prev_24h` | `bigint` |  |
| 268 | `unplanned_outage_count_prev_7d` | `bigint` |  |
| 269 | `unplanned_outage_ratio_prev_24h` | `double precision` |  |
| 270 | `unplanned_outage_ratio_prev_7d` | `double precision` |  |
| 271 | `hours_since_last_unplanned_outage_start` | `double precision` |  |
| 272 | `hours_since_last_unplanned_outage_end` | `double precision` |  |
| 273 | `has_observed_prior_unplanned_outage_start` | `boolean` |  |
| 274 | `has_observed_prior_unplanned_outage_end` | `boolean` |  |
| 275 | `unplanned_outage_starts_prev_30d` | `bigint` |  |
| 276 | `unplanned_outage_starts_prev_90d` | `bigint` |  |
| 277 | `unplanned_outage_starts_prev_365d` | `bigint` |  |
| 278 | `unplanned_outage_ratio_prev_30d` | `double precision` |  |
| 279 | `unplanned_outage_ratio_prev_90d` | `double precision` |  |
| 280 | `unplanned_outage_ratio_prev_365d` | `double precision` |  |
| 281 | `pegel_wert_lag_1h` | `numeric` |  |
| 282 | `pegel_wert_lag_24h` | `numeric` |  |
| 283 | `pegel_wert_lag_7d` | `numeric` |  |
| 284 | `pegel_wert_avg_prev_24h` | `numeric` |  |
| 285 | `pegel_wert_min_prev_24h` | `numeric` |  |
| 286 | `pegel_wert_max_prev_24h` | `numeric` |  |
| 287 | `pegel_wert_stddev_prev_24h` | `numeric` |  |
| 288 | `pegel_wert_avg_prev_7d` | `numeric` |  |
| 289 | `pegel_wert_stddev_prev_7d` | `numeric` |  |
| 290 | `pegel_wert_avg_next_24h` | `numeric` |  |
| 291 | `pegel_wert_min_next_24h` | `numeric` |  |
| 292 | `pegel_wert_max_next_24h` | `numeric` |  |
| 293 | `pegel_wert_stddev_next_24h` | `numeric` |  |
| 294 | `pegel_wert_avg_next_7d` | `numeric` |  |
| 295 | `pegel_wert_stddev_next_7d` | `numeric` |  |
| 296 | `pegel_wert_delta_prev_1h` | `numeric` |  |
| 297 | `pegel_wert_delta_prev_24h` | `numeric` |  |
| 298 | `pegel_wert_delta_prev_72h` | `numeric` |  |
| 299 | `pegel_wert_delta_next_1h` | `numeric` |  |
| 300 | `hourly_temperature_2m_lag_1h` | `double precision` |  |
| 301 | `hourly_temperature_2m_lag_24h` | `double precision` |  |
| 302 | `hourly_temperature_2m_lag_7d` | `double precision` |  |
| 303 | `hourly_temperature_2m_avg_prev_24h` | `double precision` |  |
| 304 | `hourly_temperature_2m_min_prev_24h` | `double precision` |  |
| 305 | `hourly_temperature_2m_max_prev_24h` | `double precision` |  |
| 306 | `hourly_temperature_2m_stddev_prev_24h` | `double precision` |  |
| 307 | `hourly_temperature_2m_avg_prev_7d` | `double precision` |  |
| 308 | `hourly_temperature_2m_stddev_prev_7d` | `double precision` |  |
| 309 | `hourly_temperature_2m_avg_next_24h` | `double precision` |  |
| 310 | `hourly_temperature_2m_min_next_24h` | `double precision` |  |
| 311 | `hourly_temperature_2m_max_next_24h` | `double precision` |  |
| 312 | `hourly_temperature_2m_stddev_next_24h` | `double precision` |  |
| 313 | `hourly_temperature_2m_avg_next_7d` | `double precision` |  |
| 314 | `hourly_temperature_2m_stddev_next_7d` | `double precision` |  |
| 315 | `hourly_temperature_2m_delta_prev_1h` | `double precision` |  |
| 316 | `hourly_temperature_2m_delta_next_1h` | `double precision` |  |
| 317 | `hourly_rain_lag_1h` | `double precision` |  |
| 318 | `hourly_rain_lag_24h` | `double precision` |  |
| 319 | `hourly_rain_lag_7d` | `double precision` |  |
| 320 | `hourly_rain_avg_prev_24h` | `double precision` |  |
| 321 | `hourly_rain_sum_prev_24h` | `double precision` |  |
| 322 | `hourly_rain_max_prev_24h` | `double precision` |  |
| 323 | `hourly_rain_avg_prev_7d` | `double precision` |  |
| 324 | `hourly_rain_sum_prev_7d` | `double precision` |  |
| 325 | `hourly_rain_avg_next_24h` | `double precision` |  |
| 326 | `hourly_rain_sum_next_24h` | `double precision` |  |
| 327 | `hourly_rain_max_next_24h` | `double precision` |  |
| 328 | `hourly_rain_avg_next_7d` | `double precision` |  |
| 329 | `hourly_rain_sum_next_7d` | `double precision` |  |
| 330 | `hourly_wind_speed_10m_lag_1h` | `double precision` |  |
| 331 | `hourly_wind_speed_10m_lag_24h` | `double precision` |  |
| 332 | `hourly_wind_speed_10m_lag_7d` | `double precision` |  |
| 333 | `hourly_wind_speed_10m_avg_prev_24h` | `double precision` |  |
| 334 | `hourly_wind_speed_10m_max_prev_24h` | `double precision` |  |
| 335 | `hourly_wind_speed_10m_stddev_prev_24h` | `double precision` |  |
| 336 | `hourly_wind_speed_10m_avg_prev_7d` | `double precision` |  |
| 337 | `hourly_wind_speed_10m_stddev_prev_7d` | `double precision` |  |
| 338 | `hourly_wind_speed_10m_avg_next_24h` | `double precision` |  |
| 339 | `hourly_wind_speed_10m_max_next_24h` | `double precision` |  |
| 340 | `hourly_wind_speed_10m_stddev_next_24h` | `double precision` |  |
| 341 | `hourly_wind_speed_10m_avg_next_7d` | `double precision` |  |
| 342 | `hourly_wind_speed_10m_stddev_next_7d` | `double precision` |  |
| 343 | `actual_generation_brown_coal_lag_1h` | `double precision` |  |
| 344 | `actual_generation_brown_coal_lag_24h` | `double precision` |  |
| 345 | `actual_generation_brown_coal_lag_7d` | `double precision` |  |
| 346 | `actual_generation_brown_coal_lead_1h` | `double precision` |  |
| 347 | `actual_generation_brown_coal_lead_24h` | `double precision` |  |
| 348 | `actual_generation_brown_coal_lead_7d` | `double precision` |  |
| 349 | `actual_generation_brown_coal_avg_prev_24h` | `double precision` |  |
| 350 | `actual_generation_brown_coal_avg_prev_7d` | `double precision` |  |
| 351 | `actual_generation_brown_coal_avg_next_24h` | `double precision` |  |
| 352 | `actual_generation_brown_coal_avg_next_7d` | `double precision` |  |
| 353 | `actual_generation_gas_lag_1h` | `double precision` |  |
| 354 | `actual_generation_gas_lag_24h` | `double precision` |  |
| 355 | `actual_generation_gas_lag_7d` | `double precision` |  |
| 356 | `actual_generation_gas_lead_1h` | `double precision` |  |
| 357 | `actual_generation_gas_lead_24h` | `double precision` |  |
| 358 | `actual_generation_gas_lead_7d` | `double precision` |  |
| 359 | `actual_generation_gas_avg_prev_24h` | `double precision` |  |
| 360 | `actual_generation_gas_avg_prev_7d` | `double precision` |  |
| 361 | `actual_generation_gas_avg_next_24h` | `double precision` |  |
| 362 | `actual_generation_gas_avg_next_7d` | `double precision` |  |
| 363 | `actual_generation_hard_coal_lag_1h` | `double precision` |  |
| 364 | `actual_generation_hard_coal_lag_24h` | `double precision` |  |
| 365 | `actual_generation_hard_coal_lag_7d` | `double precision` |  |
| 366 | `actual_generation_hard_coal_lead_1h` | `double precision` |  |
| 367 | `actual_generation_hard_coal_lead_24h` | `double precision` |  |
| 368 | `actual_generation_hard_coal_lead_7d` | `double precision` |  |
| 369 | `actual_generation_hard_coal_avg_prev_24h` | `double precision` |  |
| 370 | `actual_generation_hard_coal_avg_prev_7d` | `double precision` |  |
| 371 | `actual_generation_hard_coal_avg_next_24h` | `double precision` |  |
| 372 | `actual_generation_hard_coal_avg_next_7d` | `double precision` |  |
| 373 | `actual_generation_hydro_run_of_river_lag_1h` | `double precision` |  |
| 374 | `actual_generation_hydro_run_of_river_lag_24h` | `double precision` |  |
| 375 | `actual_generation_hydro_run_of_river_lag_7d` | `double precision` |  |
| 376 | `actual_generation_hydro_run_of_river_lead_1h` | `double precision` |  |
| 377 | `actual_generation_hydro_run_of_river_lead_24h` | `double precision` |  |
| 378 | `actual_generation_hydro_run_of_river_lead_7d` | `double precision` |  |
| 379 | `actual_generation_hydro_run_of_river_avg_prev_24h` | `double precision` |  |
| 380 | `actual_generation_hydro_run_of_river_avg_prev_7d` | `double precision` |  |
| 381 | `actual_generation_hydro_run_of_river_avg_next_24h` | `double precision` |  |
| 382 | `actual_generation_hydro_run_of_river_avg_next_7d` | `double precision` |  |
| 383 | `actual_generation_hydro_reservoir_lag_1h` | `double precision` |  |
| 384 | `actual_generation_hydro_reservoir_lag_24h` | `double precision` |  |
| 385 | `actual_generation_hydro_reservoir_lag_7d` | `double precision` |  |
| 386 | `actual_generation_hydro_reservoir_lead_1h` | `double precision` |  |
| 387 | `actual_generation_hydro_reservoir_lead_24h` | `double precision` |  |
| 388 | `actual_generation_hydro_reservoir_lead_7d` | `double precision` |  |
| 389 | `actual_generation_hydro_reservoir_avg_prev_24h` | `double precision` |  |
| 390 | `actual_generation_hydro_reservoir_avg_prev_7d` | `double precision` |  |
| 391 | `actual_generation_hydro_reservoir_avg_next_24h` | `double precision` |  |
| 392 | `actual_generation_hydro_reservoir_avg_next_7d` | `double precision` |  |
| 393 | `actual_generation_nuclear_lag_1h` | `double precision` |  |
| 394 | `actual_generation_nuclear_lag_24h` | `double precision` |  |
| 395 | `actual_generation_nuclear_lag_7d` | `double precision` |  |
| 396 | `actual_generation_nuclear_lead_1h` | `double precision` |  |
| 397 | `actual_generation_nuclear_lead_24h` | `double precision` |  |
| 398 | `actual_generation_nuclear_lead_7d` | `double precision` |  |
| 399 | `actual_generation_nuclear_avg_prev_24h` | `double precision` |  |
| 400 | `actual_generation_nuclear_avg_prev_7d` | `double precision` |  |
| 401 | `actual_generation_nuclear_avg_next_24h` | `double precision` |  |
| 402 | `actual_generation_nuclear_avg_next_7d` | `double precision` |  |
| 403 | `actual_generation_solar_lag_1h` | `double precision` |  |
| 404 | `actual_generation_solar_lag_24h` | `double precision` |  |
| 405 | `actual_generation_solar_lag_7d` | `double precision` |  |
| 406 | `actual_generation_solar_lead_1h` | `double precision` |  |
| 407 | `actual_generation_solar_lead_24h` | `double precision` |  |
| 408 | `actual_generation_solar_lead_7d` | `double precision` |  |
| 409 | `actual_generation_solar_avg_prev_24h` | `double precision` |  |
| 410 | `actual_generation_solar_avg_prev_7d` | `double precision` |  |
| 411 | `actual_generation_solar_avg_next_24h` | `double precision` |  |
| 412 | `actual_generation_solar_avg_next_7d` | `double precision` |  |
| 413 | `actual_generation_wind_offshore_lag_1h` | `double precision` |  |
| 414 | `actual_generation_wind_offshore_lag_24h` | `double precision` |  |
| 415 | `actual_generation_wind_offshore_lag_7d` | `double precision` |  |
| 416 | `actual_generation_wind_offshore_lead_1h` | `double precision` |  |
| 417 | `actual_generation_wind_offshore_lead_24h` | `double precision` |  |
| 418 | `actual_generation_wind_offshore_lead_7d` | `double precision` |  |
| 419 | `actual_generation_wind_offshore_avg_prev_24h` | `double precision` |  |
| 420 | `actual_generation_wind_offshore_avg_prev_7d` | `double precision` |  |
| 421 | `actual_generation_wind_offshore_avg_next_24h` | `double precision` |  |
| 422 | `actual_generation_wind_offshore_avg_next_7d` | `double precision` |  |
| 423 | `actual_generation_wind_onshore_lag_1h` | `double precision` |  |
| 424 | `actual_generation_wind_onshore_lag_24h` | `double precision` |  |
| 425 | `actual_generation_wind_onshore_lag_7d` | `double precision` |  |
| 426 | `actual_generation_wind_onshore_lead_1h` | `double precision` |  |
| 427 | `actual_generation_wind_onshore_lead_24h` | `double precision` |  |
| 428 | `actual_generation_wind_onshore_lead_7d` | `double precision` |  |
| 429 | `actual_generation_wind_onshore_avg_prev_24h` | `double precision` |  |
| 430 | `actual_generation_wind_onshore_avg_prev_7d` | `double precision` |  |
| 431 | `actual_generation_wind_onshore_avg_next_24h` | `double precision` |  |
| 432 | `actual_generation_wind_onshore_avg_next_7d` | `double precision` |  |
| 433 | `day_ahead_load_total_forecast_mw_lag_1h` | `double precision` |  |
| 434 | `day_ahead_load_total_forecast_mw_lag_24h` | `double precision` |  |
| 435 | `day_ahead_load_total_forecast_mw_lag_7d` | `double precision` |  |
| 436 | `day_ahead_load_total_forecast_mw_lead_1h` | `double precision` |  |
| 437 | `day_ahead_load_total_forecast_mw_lead_24h` | `double precision` |  |
| 438 | `day_ahead_load_total_forecast_mw_lead_7d` | `double precision` |  |
| 439 | `day_ahead_load_total_forecast_mw_avg_prev_24h` | `double precision` |  |
| 440 | `day_ahead_load_total_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 441 | `day_ahead_load_total_forecast_mw_avg_prev_7d` | `double precision` |  |
| 442 | `day_ahead_load_total_forecast_mw_avg_next_24h` | `double precision` |  |
| 443 | `day_ahead_load_total_forecast_mw_stddev_next_24h` | `double precision` |  |
| 444 | `day_ahead_load_total_forecast_mw_avg_next_7d` | `double precision` |  |
| 445 | `day_ahead_residual_load_forecast_mw_lag_1h` | `double precision` |  |
| 446 | `day_ahead_residual_load_forecast_mw_lag_24h` | `double precision` |  |
| 447 | `day_ahead_residual_load_forecast_mw_lag_7d` | `double precision` |  |
| 448 | `day_ahead_residual_load_forecast_mw_lead_1h` | `double precision` |  |
| 449 | `day_ahead_residual_load_forecast_mw_lead_24h` | `double precision` |  |
| 450 | `day_ahead_residual_load_forecast_mw_lead_7d` | `double precision` |  |
| 451 | `day_ahead_residual_load_forecast_mw_avg_prev_24h` | `double precision` |  |
| 452 | `day_ahead_residual_load_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 453 | `day_ahead_residual_load_forecast_mw_avg_prev_7d` | `double precision` |  |
| 454 | `day_ahead_residual_load_forecast_mw_avg_next_24h` | `double precision` |  |
| 455 | `day_ahead_residual_load_forecast_mw_stddev_next_24h` | `double precision` |  |
| 456 | `day_ahead_residual_load_forecast_mw_avg_next_7d` | `double precision` |  |
| 457 | `week_ahead_load_forecast_midpoint_mw_lag_1h` | `double precision` |  |
| 458 | `week_ahead_load_forecast_midpoint_mw_lag_24h` | `double precision` |  |
| 459 | `week_ahead_load_forecast_midpoint_mw_lag_7d` | `double precision` |  |
| 460 | `week_ahead_load_forecast_midpoint_mw_lead_1h` | `double precision` |  |
| 461 | `week_ahead_load_forecast_midpoint_mw_lead_24h` | `double precision` |  |
| 462 | `week_ahead_load_forecast_midpoint_mw_lead_7d` | `double precision` |  |
| 463 | `week_ahead_load_forecast_midpoint_mw_avg_prev_24h` | `double precision` |  |
| 464 | `week_ahead_load_forecast_midpoint_mw_stddev_prev_24h` | `double precision` |  |
| 465 | `week_ahead_load_forecast_midpoint_mw_avg_prev_7d` | `double precision` |  |
| 466 | `week_ahead_load_forecast_midpoint_mw_avg_next_24h` | `double precision` |  |
| 467 | `week_ahead_load_forecast_midpoint_mw_stddev_next_24h` | `double precision` |  |
| 468 | `week_ahead_load_forecast_midpoint_mw_avg_next_7d` | `double precision` |  |
| 469 | `day_ahead_price_eur_mwh_lag_1h` | `double precision` |  |
| 470 | `day_ahead_price_eur_mwh_lag_24h` | `double precision` |  |
| 471 | `day_ahead_price_eur_mwh_lag_7d` | `double precision` |  |
| 472 | `day_ahead_price_eur_mwh_lead_1h` | `double precision` |  |
| 473 | `day_ahead_price_eur_mwh_lead_24h` | `double precision` |  |
| 474 | `day_ahead_price_eur_mwh_lead_7d` | `double precision` |  |
| 475 | `day_ahead_price_eur_mwh_avg_prev_24h` | `double precision` |  |
| 476 | `day_ahead_price_eur_mwh_min_prev_24h` | `double precision` |  |
| 477 | `day_ahead_price_eur_mwh_max_prev_24h` | `double precision` |  |
| 478 | `day_ahead_price_eur_mwh_stddev_prev_24h` | `double precision` |  |
| 479 | `day_ahead_price_eur_mwh_avg_prev_7d` | `double precision` |  |
| 480 | `day_ahead_price_eur_mwh_avg_next_24h` | `double precision` |  |
| 481 | `day_ahead_price_eur_mwh_min_next_24h` | `double precision` |  |
| 482 | `day_ahead_price_eur_mwh_max_next_24h` | `double precision` |  |
| 483 | `day_ahead_price_eur_mwh_stddev_next_24h` | `double precision` |  |
| 484 | `day_ahead_price_eur_mwh_avg_next_7d` | `double precision` |  |
| 485 | `rebap_preis_lag_1h` | `double precision` |  |
| 486 | `rebap_preis_lag_24h` | `double precision` |  |
| 487 | `rebap_preis_lag_7d` | `double precision` |  |
| 488 | `rebap_preis_lead_1h` | `double precision` |  |
| 489 | `rebap_preis_lead_24h` | `double precision` |  |
| 490 | `rebap_preis_lead_7d` | `double precision` |  |
| 491 | `rebap_preis_avg_prev_24h` | `double precision` |  |
| 492 | `rebap_preis_stddev_prev_24h` | `double precision` |  |
| 493 | `rebap_preis_avg_next_24h` | `double precision` |  |
| 494 | `rebap_preis_stddev_next_24h` | `double precision` |  |
| 495 | `nrv_saldo_mw_lag_1h` | `double precision` |  |
| 496 | `nrv_saldo_mw_lag_24h` | `double precision` |  |
| 497 | `nrv_saldo_mw_lag_7d` | `double precision` |  |
| 498 | `nrv_saldo_mw_lead_1h` | `double precision` |  |
| 499 | `nrv_saldo_mw_lead_24h` | `double precision` |  |
| 500 | `nrv_saldo_mw_lead_7d` | `double precision` |  |
| 501 | `nrv_saldo_mw_avg_prev_24h` | `double precision` |  |
| 502 | `nrv_saldo_mw_stddev_prev_24h` | `double precision` |  |
| 503 | `nrv_saldo_mw_avg_next_24h` | `double precision` |  |
| 504 | `nrv_saldo_mw_stddev_next_24h` | `double precision` |  |
| 505 | `pegel_wert_lead_1h` | `numeric` |  |
| 506 | `pegel_wert_lead_2h` | `numeric` |  |
| 507 | `pegel_wert_lead_4h` | `numeric` |  |
| 508 | `pegel_wert_lead_8h` | `numeric` |  |
| 509 | `pegel_wert_lead_16h` | `numeric` |  |
| 510 | `pegel_wert_lead_32h` | `numeric` |  |
| 511 | `pegel_wert_lead_64h` | `numeric` |  |
| 512 | `pegel_wert_lead_96h` | `numeric` |  |
| 513 | `pegel_wert_lead_168h` | `numeric` |  |
| 514 | `hourly_temperature_2m_lead_1h` | `double precision` |  |
| 515 | `hourly_temperature_2m_lead_2h` | `double precision` |  |
| 516 | `hourly_temperature_2m_lead_4h` | `double precision` |  |
| 517 | `hourly_temperature_2m_lead_8h` | `double precision` |  |
| 518 | `hourly_temperature_2m_lead_16h` | `double precision` |  |
| 519 | `hourly_temperature_2m_lead_32h` | `double precision` |  |
| 520 | `hourly_temperature_2m_lead_64h` | `double precision` |  |
| 521 | `hourly_temperature_2m_lead_96h` | `double precision` |  |
| 522 | `hourly_temperature_2m_lead_168h` | `double precision` |  |
| 523 | `hourly_et0_fao_evapotranspiration_lead_1h` | `double precision` |  |
| 524 | `hourly_et0_fao_evapotranspiration_lead_2h` | `double precision` |  |
| 525 | `hourly_et0_fao_evapotranspiration_lead_4h` | `double precision` |  |
| 526 | `hourly_et0_fao_evapotranspiration_lead_8h` | `double precision` |  |
| 527 | `hourly_et0_fao_evapotranspiration_lead_16h` | `double precision` |  |
| 528 | `hourly_et0_fao_evapotranspiration_lead_32h` | `double precision` |  |
| 529 | `hourly_et0_fao_evapotranspiration_lead_64h` | `double precision` |  |
| 530 | `hourly_et0_fao_evapotranspiration_lead_96h` | `double precision` |  |
| 531 | `hourly_et0_fao_evapotranspiration_lead_168h` | `double precision` |  |
| 532 | `hourly_rain_lead_1h` | `double precision` |  |
| 533 | `hourly_rain_lead_2h` | `double precision` |  |
| 534 | `hourly_rain_lead_4h` | `double precision` |  |
| 535 | `hourly_rain_lead_8h` | `double precision` |  |
| 536 | `hourly_rain_lead_16h` | `double precision` |  |
| 537 | `hourly_rain_lead_32h` | `double precision` |  |
| 538 | `hourly_rain_lead_64h` | `double precision` |  |
| 539 | `hourly_rain_lead_96h` | `double precision` |  |
| 540 | `hourly_rain_lead_168h` | `double precision` |  |
| 541 | `hourly_snowfall_lead_1h` | `double precision` |  |
| 542 | `hourly_snowfall_lead_2h` | `double precision` |  |
| 543 | `hourly_snowfall_lead_4h` | `double precision` |  |
| 544 | `hourly_snowfall_lead_8h` | `double precision` |  |
| 545 | `hourly_snowfall_lead_16h` | `double precision` |  |
| 546 | `hourly_snowfall_lead_32h` | `double precision` |  |
| 547 | `hourly_snowfall_lead_64h` | `double precision` |  |
| 548 | `hourly_snowfall_lead_96h` | `double precision` |  |
| 549 | `hourly_snowfall_lead_168h` | `double precision` |  |
| 550 | `hourly_snow_depth_lead_1h` | `double precision` |  |
| 551 | `hourly_snow_depth_lead_2h` | `double precision` |  |
| 552 | `hourly_snow_depth_lead_4h` | `double precision` |  |
| 553 | `hourly_snow_depth_lead_8h` | `double precision` |  |
| 554 | `hourly_snow_depth_lead_16h` | `double precision` |  |
| 555 | `hourly_snow_depth_lead_32h` | `double precision` |  |
| 556 | `hourly_snow_depth_lead_64h` | `double precision` |  |
| 557 | `hourly_snow_depth_lead_96h` | `double precision` |  |
| 558 | `hourly_snow_depth_lead_168h` | `double precision` |  |
| 559 | `hourly_dew_point_2m_lead_1h` | `double precision` |  |
| 560 | `hourly_dew_point_2m_lead_2h` | `double precision` |  |
| 561 | `hourly_dew_point_2m_lead_4h` | `double precision` |  |
| 562 | `hourly_dew_point_2m_lead_8h` | `double precision` |  |
| 563 | `hourly_dew_point_2m_lead_16h` | `double precision` |  |
| 564 | `hourly_dew_point_2m_lead_32h` | `double precision` |  |
| 565 | `hourly_dew_point_2m_lead_64h` | `double precision` |  |
| 566 | `hourly_dew_point_2m_lead_96h` | `double precision` |  |
| 567 | `hourly_dew_point_2m_lead_168h` | `double precision` |  |
| 568 | `hourly_relative_humidity_2m_lead_1h` | `double precision` |  |
| 569 | `hourly_relative_humidity_2m_lead_2h` | `double precision` |  |
| 570 | `hourly_relative_humidity_2m_lead_4h` | `double precision` |  |
| 571 | `hourly_relative_humidity_2m_lead_8h` | `double precision` |  |
| 572 | `hourly_relative_humidity_2m_lead_16h` | `double precision` |  |
| 573 | `hourly_relative_humidity_2m_lead_32h` | `double precision` |  |
| 574 | `hourly_relative_humidity_2m_lead_64h` | `double precision` |  |
| 575 | `hourly_relative_humidity_2m_lead_96h` | `double precision` |  |
| 576 | `hourly_relative_humidity_2m_lead_168h` | `double precision` |  |
| 577 | `hourly_weather_code_lead_1h` | `integer` |  |
| 578 | `hourly_weather_code_lead_2h` | `integer` |  |
| 579 | `hourly_weather_code_lead_4h` | `integer` |  |
| 580 | `hourly_weather_code_lead_8h` | `integer` |  |
| 581 | `hourly_weather_code_lead_16h` | `integer` |  |
| 582 | `hourly_weather_code_lead_32h` | `integer` |  |
| 583 | `hourly_weather_code_lead_64h` | `integer` |  |
| 584 | `hourly_weather_code_lead_96h` | `integer` |  |
| 585 | `hourly_weather_code_lead_168h` | `integer` |  |
| 586 | `hourly_cloud_cover_lead_1h` | `double precision` |  |
| 587 | `hourly_cloud_cover_lead_2h` | `double precision` |  |
| 588 | `hourly_cloud_cover_lead_4h` | `double precision` |  |
| 589 | `hourly_cloud_cover_lead_8h` | `double precision` |  |
| 590 | `hourly_cloud_cover_lead_16h` | `double precision` |  |
| 591 | `hourly_cloud_cover_lead_32h` | `double precision` |  |
| 592 | `hourly_cloud_cover_lead_64h` | `double precision` |  |
| 593 | `hourly_cloud_cover_lead_96h` | `double precision` |  |
| 594 | `hourly_cloud_cover_lead_168h` | `double precision` |  |
| 595 | `hourly_wind_speed_10m_lead_1h` | `double precision` |  |
| 596 | `hourly_wind_speed_10m_lead_2h` | `double precision` |  |
| 597 | `hourly_wind_speed_10m_lead_4h` | `double precision` |  |
| 598 | `hourly_wind_speed_10m_lead_8h` | `double precision` |  |
| 599 | `hourly_wind_speed_10m_lead_16h` | `double precision` |  |
| 600 | `hourly_wind_speed_10m_lead_32h` | `double precision` |  |
| 601 | `hourly_wind_speed_10m_lead_64h` | `double precision` |  |
| 602 | `hourly_wind_speed_10m_lead_96h` | `double precision` |  |
| 603 | `hourly_wind_speed_10m_lead_168h` | `double precision` |  |
| 604 | `hourly_soil_temperature_0_to_7cm_lead_1h` | `double precision` |  |
| 605 | `hourly_soil_temperature_0_to_7cm_lead_2h` | `double precision` |  |
| 606 | `hourly_soil_temperature_0_to_7cm_lead_4h` | `double precision` |  |
| 607 | `hourly_soil_temperature_0_to_7cm_lead_8h` | `double precision` |  |
| 608 | `hourly_soil_temperature_0_to_7cm_lead_16h` | `double precision` |  |
| 609 | `hourly_soil_temperature_0_to_7cm_lead_32h` | `double precision` |  |
| 610 | `hourly_soil_temperature_0_to_7cm_lead_64h` | `double precision` |  |
| 611 | `hourly_soil_temperature_0_to_7cm_lead_96h` | `double precision` |  |
| 612 | `hourly_soil_temperature_0_to_7cm_lead_168h` | `double precision` |  |
| 613 | `hourly_soil_moisture_0_to_7cm_lead_1h` | `double precision` |  |
| 614 | `hourly_soil_moisture_0_to_7cm_lead_2h` | `double precision` |  |
| 615 | `hourly_soil_moisture_0_to_7cm_lead_4h` | `double precision` |  |
| 616 | `hourly_soil_moisture_0_to_7cm_lead_8h` | `double precision` |  |
| 617 | `hourly_soil_moisture_0_to_7cm_lead_16h` | `double precision` |  |
| 618 | `hourly_soil_moisture_0_to_7cm_lead_32h` | `double precision` |  |
| 619 | `hourly_soil_moisture_0_to_7cm_lead_64h` | `double precision` |  |
| 620 | `hourly_soil_moisture_0_to_7cm_lead_96h` | `double precision` |  |
| 621 | `hourly_soil_moisture_0_to_7cm_lead_168h` | `double precision` |  |
| 622 | `hourly_soil_moisture_7_to_28cm_lead_1h` | `double precision` |  |
| 623 | `hourly_soil_moisture_7_to_28cm_lead_2h` | `double precision` |  |
| 624 | `hourly_soil_moisture_7_to_28cm_lead_4h` | `double precision` |  |
| 625 | `hourly_soil_moisture_7_to_28cm_lead_8h` | `double precision` |  |
| 626 | `hourly_soil_moisture_7_to_28cm_lead_16h` | `double precision` |  |
| 627 | `hourly_soil_moisture_7_to_28cm_lead_32h` | `double precision` |  |
| 628 | `hourly_soil_moisture_7_to_28cm_lead_64h` | `double precision` |  |
| 629 | `hourly_soil_moisture_7_to_28cm_lead_96h` | `double precision` |  |
| 630 | `hourly_soil_moisture_7_to_28cm_lead_168h` | `double precision` |  |
| 631 | `hourly_soil_temperature_7_to_28cm_lead_1h` | `double precision` |  |
| 632 | `hourly_soil_temperature_7_to_28cm_lead_2h` | `double precision` |  |
| 633 | `hourly_soil_temperature_7_to_28cm_lead_4h` | `double precision` |  |
| 634 | `hourly_soil_temperature_7_to_28cm_lead_8h` | `double precision` |  |
| 635 | `hourly_soil_temperature_7_to_28cm_lead_16h` | `double precision` |  |
| 636 | `hourly_soil_temperature_7_to_28cm_lead_32h` | `double precision` |  |
| 637 | `hourly_soil_temperature_7_to_28cm_lead_64h` | `double precision` |  |
| 638 | `hourly_soil_temperature_7_to_28cm_lead_96h` | `double precision` |  |
| 639 | `hourly_soil_temperature_7_to_28cm_lead_168h` | `double precision` |  |
| 640 | `hourly_soil_moisture_28_to_100cm_lead_1h` | `double precision` |  |
| 641 | `hourly_soil_moisture_28_to_100cm_lead_2h` | `double precision` |  |
| 642 | `hourly_soil_moisture_28_to_100cm_lead_4h` | `double precision` |  |
| 643 | `hourly_soil_moisture_28_to_100cm_lead_8h` | `double precision` |  |
| 644 | `hourly_soil_moisture_28_to_100cm_lead_16h` | `double precision` |  |
| 645 | `hourly_soil_moisture_28_to_100cm_lead_32h` | `double precision` |  |
| 646 | `hourly_soil_moisture_28_to_100cm_lead_64h` | `double precision` |  |
| 647 | `hourly_soil_moisture_28_to_100cm_lead_96h` | `double precision` |  |
| 648 | `hourly_soil_moisture_28_to_100cm_lead_168h` | `double precision` |  |
| 649 | `hourly_soil_moisture_100_to_255cm_lead_1h` | `double precision` |  |
| 650 | `hourly_soil_moisture_100_to_255cm_lead_2h` | `double precision` |  |
| 651 | `hourly_soil_moisture_100_to_255cm_lead_4h` | `double precision` |  |
| 652 | `hourly_soil_moisture_100_to_255cm_lead_8h` | `double precision` |  |
| 653 | `hourly_soil_moisture_100_to_255cm_lead_16h` | `double precision` |  |
| 654 | `hourly_soil_moisture_100_to_255cm_lead_32h` | `double precision` |  |
| 655 | `hourly_soil_moisture_100_to_255cm_lead_64h` | `double precision` |  |
| 656 | `hourly_soil_moisture_100_to_255cm_lead_96h` | `double precision` |  |
| 657 | `hourly_soil_moisture_100_to_255cm_lead_168h` | `double precision` |  |
| 658 | `hourly_soil_temperature_28_to_100cm_lead_1h` | `double precision` |  |
| 659 | `hourly_soil_temperature_28_to_100cm_lead_2h` | `double precision` |  |
| 660 | `hourly_soil_temperature_28_to_100cm_lead_4h` | `double precision` |  |
| 661 | `hourly_soil_temperature_28_to_100cm_lead_8h` | `double precision` |  |
| 662 | `hourly_soil_temperature_28_to_100cm_lead_16h` | `double precision` |  |
| 663 | `hourly_soil_temperature_28_to_100cm_lead_32h` | `double precision` |  |
| 664 | `hourly_soil_temperature_28_to_100cm_lead_64h` | `double precision` |  |
| 665 | `hourly_soil_temperature_28_to_100cm_lead_96h` | `double precision` |  |
| 666 | `hourly_soil_temperature_28_to_100cm_lead_168h` | `double precision` |  |
| 667 | `hourly_soil_temperature_100_to_255cm_lead_1h` | `double precision` |  |
| 668 | `hourly_soil_temperature_100_to_255cm_lead_2h` | `double precision` |  |
| 669 | `hourly_soil_temperature_100_to_255cm_lead_4h` | `double precision` |  |
| 670 | `hourly_soil_temperature_100_to_255cm_lead_8h` | `double precision` |  |
| 671 | `hourly_soil_temperature_100_to_255cm_lead_16h` | `double precision` |  |
| 672 | `hourly_soil_temperature_100_to_255cm_lead_32h` | `double precision` |  |
| 673 | `hourly_soil_temperature_100_to_255cm_lead_64h` | `double precision` |  |
| 674 | `hourly_soil_temperature_100_to_255cm_lead_96h` | `double precision` |  |
| 675 | `hourly_soil_temperature_100_to_255cm_lead_168h` | `double precision` |  |
| 676 | `new_unplanned_outage_start_next_0_1h` | `boolean` |  |
| 677 | `new_unplanned_outage_start_next_1_2h` | `boolean` |  |
| 678 | `new_unplanned_outage_start_next_2_4h` | `boolean` |  |
| 679 | `new_unplanned_outage_start_next_4_8h` | `boolean` |  |
| 680 | `new_unplanned_outage_start_next_8_16h` | `boolean` |  |
| 681 | `new_unplanned_outage_start_next_16_32h` | `boolean` |  |
| 682 | `new_unplanned_outage_start_next_32_64h` | `boolean` |  |
| 683 | `new_unplanned_outage_start_next_64_96h` | `boolean` |  |
| 684 | `new_unplanned_outage_start_next_96_168h` | `boolean` |  |
| 685 | `unplanned_outage_active_next_0_1h` | `boolean` |  |
| 686 | `unplanned_outage_active_next_1_2h` | `boolean` |  |
| 687 | `unplanned_outage_active_next_2_4h` | `boolean` |  |
| 688 | `unplanned_outage_active_next_4_8h` | `boolean` |  |
| 689 | `unplanned_outage_active_next_8_16h` | `boolean` |  |
| 690 | `unplanned_outage_active_next_16_32h` | `boolean` |  |
| 691 | `unplanned_outage_active_next_32_64h` | `boolean` |  |
| 692 | `unplanned_outage_active_next_64_96h` | `boolean` |  |
| 693 | `unplanned_outage_active_next_96_168h` | `boolean` |  |

### Definition

```sql
SELECT resource_eic,
    lat,
    lon,
    state,
    nearest_station_number,
    distance_to_station_km,
    psr_type,
    nominal_power_mw,
    asset_age_years,
    unplanned_outage,
    "timestamp",
    pegel_wert,
    pegel_wert_24h_avg,
    pegel_wert_station_causal_zscore,
    is_holiday,
    analytics_hourly_temperature_2m AS hourly_temperature_2m,
    analytics_hourly_et0_fao_evapotranspiration AS hourly_et0_fao_evapotranspiration,
    analytics_hourly_rain AS hourly_rain,
    analytics_hourly_snowfall AS hourly_snowfall,
    analytics_hourly_snow_depth AS hourly_snow_depth,
    analytics_hourly_dew_point_2m AS hourly_dew_point_2m,
    analytics_hourly_relative_humidity_2m AS hourly_relative_humidity_2m,
    analytics_hourly_weather_code AS hourly_weather_code,
    analytics_hourly_cloud_cover AS hourly_cloud_cover,
    analytics_hourly_wind_speed_10m AS hourly_wind_speed_10m,
    analytics_hourly_soil_temperature_0_to_7cm AS hourly_soil_temperature_0_to_7cm,
    analytics_hourly_soil_moisture_0_to_7cm AS hourly_soil_moisture_0_to_7cm,
    analytics_hourly_soil_moisture_7_to_28cm AS hourly_soil_moisture_7_to_28cm,
    analytics_hourly_soil_temperature_7_to_28cm AS hourly_soil_temperature_7_to_28cm,
    analytics_hourly_soil_moisture_28_to_100cm AS hourly_soil_moisture_28_to_100cm,
    analytics_hourly_soil_moisture_100_to_255cm AS hourly_soil_moisture_100_to_255cm,
    analytics_hourly_soil_temperature_28_to_100cm AS hourly_soil_temperature_28_to_100cm,
    analytics_hourly_soil_temperature_100_to_255cm AS hourly_soil_temperature_100_to_255cm,
    forecast_hourly_temperature_2m_lead_1h,
    forecast_hourly_temperature_2m_lead_2h,
    forecast_hourly_temperature_2m_lead_4h,
    forecast_hourly_temperature_2m_lead_8h,
    forecast_hourly_temperature_2m_lead_16h,
    forecast_hourly_temperature_2m_lead_32h,
    forecast_hourly_temperature_2m_lead_64h,
    forecast_hourly_temperature_2m_lead_96h,
    forecast_hourly_temperature_2m_lead_168h,
    forecast_hourly_et0_fao_evapotranspiration_lead_1h,
    forecast_hourly_et0_fao_evapotranspiration_lead_2h,
    forecast_hourly_et0_fao_evapotranspiration_lead_4h,
    forecast_hourly_et0_fao_evapotranspiration_lead_8h,
    forecast_hourly_et0_fao_evapotranspiration_lead_16h,
    forecast_hourly_et0_fao_evapotranspiration_lead_32h,
    forecast_hourly_et0_fao_evapotranspiration_lead_64h,
    forecast_hourly_et0_fao_evapotranspiration_lead_96h,
    forecast_hourly_et0_fao_evapotranspiration_lead_168h,
    forecast_hourly_rain_lead_1h,
    forecast_hourly_rain_lead_2h,
    forecast_hourly_rain_lead_4h,
    forecast_hourly_rain_lead_8h,
    forecast_hourly_rain_lead_16h,
    forecast_hourly_rain_lead_32h,
    forecast_hourly_rain_lead_64h,
    forecast_hourly_rain_lead_96h,
    forecast_hourly_rain_lead_168h,
    forecast_hourly_snowfall_lead_1h,
    forecast_hourly_snowfall_lead_2h,
    forecast_hourly_snowfall_lead_4h,
    forecast_hourly_snowfall_lead_8h,
    forecast_hourly_snowfall_lead_16h,
    forecast_hourly_snowfall_lead_32h,
    forecast_hourly_snowfall_lead_64h,
    forecast_hourly_snowfall_lead_96h,
    forecast_hourly_snowfall_lead_168h,
    forecast_hourly_snow_depth_lead_1h,
    forecast_hourly_snow_depth_lead_2h,
    forecast_hourly_snow_depth_lead_4h,
    forecast_hourly_snow_depth_lead_8h,
    forecast_hourly_snow_depth_lead_16h,
    forecast_hourly_snow_depth_lead_32h,
    forecast_hourly_snow_depth_lead_64h,
    forecast_hourly_snow_depth_lead_96h,
    forecast_hourly_snow_depth_lead_168h,
    forecast_hourly_dew_point_2m_lead_1h,
    forecast_hourly_dew_point_2m_lead_2h,
    forecast_hourly_dew_point_2m_lead_4h,
    forecast_hourly_dew_point_2m_lead_8h,
    forecast_hourly_dew_point_2m_lead_16h,
    forecast_hourly_dew_point_2m_lead_32h,
    forecast_hourly_dew_point_2m_lead_64h,
    forecast_hourly_dew_point_2m_lead_96h,
    forecast_hourly_dew_point_2m_lead_168h,
    forecast_hourly_relative_humidity_2m_lead_1h,
    forecast_hourly_relative_humidity_2m_lead_2h,
    forecast_hourly_relative_humidity_2m_lead_4h,
    forecast_hourly_relative_humidity_2m_lead_8h,
    forecast_hourly_relative_humidity_2m_lead_16h,
    forecast_hourly_relative_humidity_2m_lead_32h,
    forecast_hourly_relative_humidity_2m_lead_64h,
    forecast_hourly_relative_humidity_2m_lead_96h,
    forecast_hourly_relative_humidity_2m_lead_168h,
    forecast_hourly_weather_code_lead_1h,
    forecast_hourly_weather_code_lead_2h,
    forecast_hourly_weather_code_lead_4h,
    forecast_hourly_weather_code_lead_8h,
    forecast_hourly_weather_code_lead_16h,
    forecast_hourly_weather_code_lead_32h,
    forecast_hourly_weather_code_lead_64h,
    forecast_hourly_weather_code_lead_96h,
    forecast_hourly_weather_code_lead_168h,
    forecast_hourly_cloud_cover_lead_1h,
    forecast_hourly_cloud_cover_lead_2h,
    forecast_hourly_cloud_cover_lead_4h,
    forecast_hourly_cloud_cover_lead_8h,
    forecast_hourly_cloud_cover_lead_16h,
    forecast_hourly_cloud_cover_lead_32h,
    forecast_hourly_cloud_cover_lead_64h,
    forecast_hourly_cloud_cover_lead_96h,
    forecast_hourly_cloud_cover_lead_168h,
    forecast_hourly_wind_speed_10m_lead_1h,
    forecast_hourly_wind_speed_10m_lead_2h,
    forecast_hourly_wind_speed_10m_lead_4h,
    forecast_hourly_wind_speed_10m_lead_8h,
    forecast_hourly_wind_speed_10m_lead_16h,
    forecast_hourly_wind_speed_10m_lead_32h,
    forecast_hourly_wind_speed_10m_lead_64h,
    forecast_hourly_wind_speed_10m_lead_96h,
    forecast_hourly_wind_speed_10m_lead_168h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_1h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_2h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_4h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_8h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_16h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_32h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_64h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_96h,
    forecast_hourly_soil_temperature_0_to_7cm_lead_168h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_1h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_2h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_4h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_8h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_16h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_32h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_64h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_96h,
    forecast_hourly_soil_moisture_0_to_7cm_lead_168h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_1h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_2h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_4h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_8h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_16h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_32h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_64h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_96h,
    forecast_hourly_soil_moisture_7_to_28cm_lead_168h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_1h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_2h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_4h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_8h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_16h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_32h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_64h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_96h,
    forecast_hourly_soil_temperature_7_to_28cm_lead_168h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_1h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_2h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_4h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_8h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_16h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_32h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_64h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_96h,
    forecast_hourly_soil_moisture_28_to_100cm_lead_168h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_1h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_2h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_4h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_8h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_16h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_32h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_64h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_96h,
    forecast_hourly_soil_moisture_100_to_255cm_lead_168h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_1h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_2h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_4h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_8h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_16h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_32h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_64h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_96h,
    forecast_hourly_soil_temperature_28_to_100cm_lead_168h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_1h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_2h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_4h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_8h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_16h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_32h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_64h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_96h,
    forecast_hourly_soil_temperature_100_to_255cm_lead_168h,
    forecast_daily_weather_code,
    forecast_daily_temperature_2m_mean,
    forecast_daily_temperature_2m_max,
    forecast_daily_temperature_2m_min,
    forecast_daily_sunshine_duration,
    forecast_daily_precipitation_sum,
    forecast_daily_rain_sum,
    forecast_daily_snowfall_sum,
    forecast_daily_shortwave_radiation_sum,
    forecast_daily_et0_fao_evapotranspiration,
    forecast_daily_wind_speed_10m_max,
    analytics_daily_weather_code AS daily_weather_code,
    analytics_daily_temperature_2m_mean AS daily_temperature_2m_mean,
    analytics_daily_temperature_2m_max AS daily_temperature_2m_max,
    analytics_daily_temperature_2m_min AS daily_temperature_2m_min,
    analytics_daily_sunshine_duration AS daily_sunshine_duration,
    analytics_daily_precipitation_sum AS daily_precipitation_sum,
    analytics_daily_rain_sum AS daily_rain_sum,
    analytics_daily_snowfall_sum AS daily_snowfall_sum,
    analytics_daily_shortwave_radiation_sum AS daily_shortwave_radiation_sum,
    analytics_daily_et0_fao_evapotranspiration AS daily_et0_fao_evapotranspiration,
    analytics_daily_wind_speed_10m_max AS daily_wind_speed_10m_max,
    actual_generation_biomass,
    actual_generation_brown_coal,
    actual_generation_coal_gas,
    actual_generation_gas,
    actual_generation_hard_coal,
    actual_generation_oil,
    actual_generation_geothermal,
    actual_generation_hydro_pumped_storage,
    actual_generation_hydro_run_of_river,
    actual_generation_hydro_reservoir,
    actual_generation_nuclear,
    actual_generation_solar,
    actual_generation_waste,
    actual_generation_wind_offshore,
    actual_generation_wind_onshore,
    actual_generation_other,
    actual_generation_other_renewable,
    day_ahead_load_total_forecast_mw,
    day_ahead_solar_generation_forecast_mw,
    day_ahead_wind_offshore_generation_forecast_mw,
    day_ahead_wind_onshore_generation_forecast_mw,
    day_ahead_residual_load_forecast_mw,
    day_ahead_residual_load_share,
    week_ahead_load_forecast_min_mw,
    week_ahead_load_forecast_max_mw,
    week_ahead_load_forecast_midpoint_mw,
    day_ahead_price_eur_mwh,
    rebap_preis,
    nrv_saldo_mw,
    step_of_day,
    day_of_week,
    day_of_year,
    week_of_year,
    month_of_year,
    quarter_of_year,
    is_weekend,
    is_winter,
    is_summer,
    hour_sin,
    hour_cos,
    dow_sin,
    dow_cos,
    doy_sin,
    doy_cos,
    month_sin,
    month_cos,
    unplanned_outage_lag_1h,
    unplanned_outage_lag_24h,
    unplanned_outage_lag_7d,
    unplanned_outage_count_prev_24h,
    unplanned_outage_count_prev_7d,
    unplanned_outage_ratio_prev_24h,
    unplanned_outage_ratio_prev_7d,
    hours_since_last_unplanned_outage_start,
    hours_since_last_unplanned_outage_end,
    has_observed_prior_unplanned_outage_start,
    has_observed_prior_unplanned_outage_end,
    unplanned_outage_starts_prev_30d,
    unplanned_outage_starts_prev_90d,
    unplanned_outage_starts_prev_365d,
    unplanned_outage_ratio_prev_30d,
    unplanned_outage_ratio_prev_90d,
    unplanned_outage_ratio_prev_365d,
    pegel_wert_lag_1h,
    pegel_wert_lag_24h,
    pegel_wert_lag_7d,
    pegel_wert_avg_prev_24h,
    pegel_wert_min_prev_24h,
    pegel_wert_max_prev_24h,
    pegel_wert_stddev_prev_24h,
    pegel_wert_avg_prev_7d,
    pegel_wert_stddev_prev_7d,
    pegel_wert_avg_next_24h,
    pegel_wert_min_next_24h,
    pegel_wert_max_next_24h,
    pegel_wert_stddev_next_24h,
    pegel_wert_avg_next_7d,
    pegel_wert_stddev_next_7d,
    pegel_wert_delta_prev_1h,
    pegel_wert_delta_24h AS pegel_wert_delta_prev_24h,
    pegel_wert_delta_72h AS pegel_wert_delta_prev_72h,
    pegel_wert_delta_next_1h,
    analytics_hourly_temperature_2m_lag_1h AS hourly_temperature_2m_lag_1h,
    analytics_hourly_temperature_2m_lag_24h AS hourly_temperature_2m_lag_24h,
    analytics_hourly_temperature_2m_lag_7d AS hourly_temperature_2m_lag_7d,
    hourly_temperature_2m_avg_prev_24h,
    hourly_temperature_2m_min_prev_24h,
    hourly_temperature_2m_max_prev_24h,
    hourly_temperature_2m_stddev_prev_24h,
    hourly_temperature_2m_avg_prev_7d,
    hourly_temperature_2m_stddev_prev_7d,
    hourly_temperature_2m_avg_next_24h,
    hourly_temperature_2m_min_next_24h,
    hourly_temperature_2m_max_next_24h,
    hourly_temperature_2m_stddev_next_24h,
    hourly_temperature_2m_avg_next_7d,
    hourly_temperature_2m_stddev_next_7d,
    hourly_temperature_2m_delta_prev_1h,
    hourly_temperature_2m_delta_next_1h,
    analytics_hourly_rain_lag_1h AS hourly_rain_lag_1h,
    analytics_hourly_rain_lag_24h AS hourly_rain_lag_24h,
    hourly_rain_lag_7d,
    hourly_rain_avg_prev_24h,
    hourly_rain_sum_prev_24h,
    hourly_rain_max_prev_24h,
    hourly_rain_avg_prev_7d,
    hourly_rain_sum_prev_7d,
    hourly_rain_avg_next_24h,
    hourly_rain_sum_next_24h,
    hourly_rain_max_next_24h,
    hourly_rain_avg_next_7d,
    hourly_rain_sum_next_7d,
    analytics_hourly_wind_speed_10m_lag_1h AS hourly_wind_speed_10m_lag_1h,
    analytics_hourly_wind_speed_10m_lag_24h AS hourly_wind_speed_10m_lag_24h,
    hourly_wind_speed_10m_lag_7d,
    hourly_wind_speed_10m_avg_prev_24h,
    hourly_wind_speed_10m_max_prev_24h,
    hourly_wind_speed_10m_stddev_prev_24h,
    hourly_wind_speed_10m_avg_prev_7d,
    hourly_wind_speed_10m_stddev_prev_7d,
    hourly_wind_speed_10m_avg_next_24h,
    hourly_wind_speed_10m_max_next_24h,
    hourly_wind_speed_10m_stddev_next_24h,
    hourly_wind_speed_10m_avg_next_7d,
    hourly_wind_speed_10m_stddev_next_7d,
    actual_generation_brown_coal_lag_1h,
    actual_generation_brown_coal_lag_24h,
    actual_generation_brown_coal_lag_7d,
    actual_generation_brown_coal_lead_1h,
    actual_generation_brown_coal_lead_24h,
    actual_generation_brown_coal_lead_7d,
    actual_generation_brown_coal_avg_prev_24h,
    actual_generation_brown_coal_avg_prev_7d,
    actual_generation_brown_coal_avg_next_24h,
    actual_generation_brown_coal_avg_next_7d,
    actual_generation_gas_lag_1h,
    actual_generation_gas_lag_24h,
    actual_generation_gas_lag_7d,
    actual_generation_gas_lead_1h,
    actual_generation_gas_lead_24h,
    actual_generation_gas_lead_7d,
    actual_generation_gas_avg_prev_24h,
    actual_generation_gas_avg_prev_7d,
    actual_generation_gas_avg_next_24h,
    actual_generation_gas_avg_next_7d,
    actual_generation_hard_coal_lag_1h,
    actual_generation_hard_coal_lag_24h,
    actual_generation_hard_coal_lag_7d,
    actual_generation_hard_coal_lead_1h,
    actual_generation_hard_coal_lead_24h,
    actual_generation_hard_coal_lead_7d,
    actual_generation_hard_coal_avg_prev_24h,
    actual_generation_hard_coal_avg_prev_7d,
    actual_generation_hard_coal_avg_next_24h,
    actual_generation_hard_coal_avg_next_7d,
    actual_generation_hydro_run_of_river_lag_1h,
    actual_generation_hydro_run_of_river_lag_24h,
    actual_generation_hydro_run_of_river_lag_7d,
    actual_generation_hydro_run_of_river_lead_1h,
    actual_generation_hydro_run_of_river_lead_24h,
    actual_generation_hydro_run_of_river_lead_7d,
    actual_generation_hydro_run_of_river_avg_prev_24h,
    actual_generation_hydro_run_of_river_avg_prev_7d,
    actual_generation_hydro_run_of_river_avg_next_24h,
    actual_generation_hydro_run_of_river_avg_next_7d,
    actual_generation_hydro_reservoir_lag_1h,
    actual_generation_hydro_reservoir_lag_24h,
    actual_generation_hydro_reservoir_lag_7d,
    actual_generation_hydro_reservoir_lead_1h,
    actual_generation_hydro_reservoir_lead_24h,
    actual_generation_hydro_reservoir_lead_7d,
    actual_generation_hydro_reservoir_avg_prev_24h,
    actual_generation_hydro_reservoir_avg_prev_7d,
    actual_generation_hydro_reservoir_avg_next_24h,
    actual_generation_hydro_reservoir_avg_next_7d,
    actual_generation_nuclear_lag_1h,
    actual_generation_nuclear_lag_24h,
    actual_generation_nuclear_lag_7d,
    actual_generation_nuclear_lead_1h,
    actual_generation_nuclear_lead_24h,
    actual_generation_nuclear_lead_7d,
    actual_generation_nuclear_avg_prev_24h,
    actual_generation_nuclear_avg_prev_7d,
    actual_generation_nuclear_avg_next_24h,
    actual_generation_nuclear_avg_next_7d,
    actual_generation_solar_lag_1h,
    actual_generation_solar_lag_24h,
    actual_generation_solar_lag_7d,
    actual_generation_solar_lead_1h,
    actual_generation_solar_lead_24h,
    actual_generation_solar_lead_7d,
    actual_generation_solar_avg_prev_24h,
    actual_generation_solar_avg_prev_7d,
    actual_generation_solar_avg_next_24h,
    actual_generation_solar_avg_next_7d,
    actual_generation_wind_offshore_lag_1h,
    actual_generation_wind_offshore_lag_24h,
    actual_generation_wind_offshore_lag_7d,
    actual_generation_wind_offshore_lead_1h,
    actual_generation_wind_offshore_lead_24h,
    actual_generation_wind_offshore_lead_7d,
    actual_generation_wind_offshore_avg_prev_24h,
    actual_generation_wind_offshore_avg_prev_7d,
    actual_generation_wind_offshore_avg_next_24h,
    actual_generation_wind_offshore_avg_next_7d,
    actual_generation_wind_onshore_lag_1h,
    actual_generation_wind_onshore_lag_24h,
    actual_generation_wind_onshore_lag_7d,
    actual_generation_wind_onshore_lead_1h,
    actual_generation_wind_onshore_lead_24h,
    actual_generation_wind_onshore_lead_7d,
    actual_generation_wind_onshore_avg_prev_24h,
    actual_generation_wind_onshore_avg_prev_7d,
    actual_generation_wind_onshore_avg_next_24h,
    actual_generation_wind_onshore_avg_next_7d,
    day_ahead_load_total_forecast_mw_lag_1h,
    day_ahead_load_total_forecast_mw_lag_24h,
    day_ahead_load_total_forecast_mw_lag_7d,
    day_ahead_load_total_forecast_mw_lead_1h,
    day_ahead_load_total_forecast_mw_lead_24h,
    day_ahead_load_total_forecast_mw_lead_7d,
    day_ahead_load_total_forecast_mw_avg_prev_24h,
    day_ahead_load_total_forecast_mw_stddev_prev_24h,
    day_ahead_load_total_forecast_mw_avg_prev_7d,
    day_ahead_load_total_forecast_mw_avg_next_24h,
    day_ahead_load_total_forecast_mw_stddev_next_24h,
    day_ahead_load_total_forecast_mw_avg_next_7d,
    day_ahead_residual_load_forecast_mw_lag_1h,
    day_ahead_residual_load_forecast_mw_lag_24h,
    day_ahead_residual_load_forecast_mw_lag_7d,
    day_ahead_residual_load_forecast_mw_lead_1h,
    day_ahead_residual_load_forecast_mw_lead_24h,
    day_ahead_residual_load_forecast_mw_lead_7d,
    day_ahead_residual_load_forecast_mw_avg_prev_24h,
    day_ahead_residual_load_forecast_mw_stddev_prev_24h,
    day_ahead_residual_load_forecast_mw_avg_prev_7d,
    day_ahead_residual_load_forecast_mw_avg_next_24h,
    day_ahead_residual_load_forecast_mw_stddev_next_24h,
    day_ahead_residual_load_forecast_mw_avg_next_7d,
    week_ahead_load_forecast_midpoint_mw_lag_1h,
    week_ahead_load_forecast_midpoint_mw_lag_24h,
    week_ahead_load_forecast_midpoint_mw_lag_7d,
    week_ahead_load_forecast_midpoint_mw_lead_1h,
    week_ahead_load_forecast_midpoint_mw_lead_24h,
    week_ahead_load_forecast_midpoint_mw_lead_7d,
    week_ahead_load_forecast_midpoint_mw_avg_prev_24h,
    week_ahead_load_forecast_midpoint_mw_stddev_prev_24h,
    week_ahead_load_forecast_midpoint_mw_avg_prev_7d,
    week_ahead_load_forecast_midpoint_mw_avg_next_24h,
    week_ahead_load_forecast_midpoint_mw_stddev_next_24h,
    week_ahead_load_forecast_midpoint_mw_avg_next_7d,
    day_ahead_price_eur_mwh_lag_1h,
    day_ahead_price_eur_mwh_lag_24h,
    day_ahead_price_eur_mwh_lag_7d,
    day_ahead_price_eur_mwh_lead_1h,
    day_ahead_price_eur_mwh_lead_24h,
    day_ahead_price_eur_mwh_lead_7d,
    day_ahead_price_eur_mwh_avg_prev_24h,
    day_ahead_price_eur_mwh_min_prev_24h,
    day_ahead_price_eur_mwh_max_prev_24h,
    day_ahead_price_eur_mwh_stddev_prev_24h,
    day_ahead_price_eur_mwh_avg_prev_7d,
    day_ahead_price_eur_mwh_avg_next_24h,
    day_ahead_price_eur_mwh_min_next_24h,
    day_ahead_price_eur_mwh_max_next_24h,
    day_ahead_price_eur_mwh_stddev_next_24h,
    day_ahead_price_eur_mwh_avg_next_7d,
    rebap_preis_lag_1h,
    rebap_preis_lag_24h,
    rebap_preis_lag_7d,
    rebap_preis_lead_1h,
    rebap_preis_lead_24h,
    rebap_preis_lead_7d,
    rebap_preis_avg_prev_24h,
    rebap_preis_stddev_prev_24h,
    rebap_preis_avg_next_24h,
    rebap_preis_stddev_next_24h,
    nrv_saldo_mw_lag_1h,
    nrv_saldo_mw_lag_24h,
    nrv_saldo_mw_lag_7d,
    nrv_saldo_mw_lead_1h,
    nrv_saldo_mw_lead_24h,
    nrv_saldo_mw_lead_7d,
    nrv_saldo_mw_avg_prev_24h,
    nrv_saldo_mw_stddev_prev_24h,
    nrv_saldo_mw_avg_next_24h,
    nrv_saldo_mw_stddev_next_24h,
    pegel_wert_lead_1h,
    pegel_wert_lead_2h,
    pegel_wert_lead_4h,
    pegel_wert_lead_8h,
    pegel_wert_lead_16h,
    pegel_wert_lead_32h,
    pegel_wert_lead_64h,
    pegel_wert_lead_96h,
    pegel_wert_lead_168h,
    hourly_temperature_2m_lead_1h,
    hourly_temperature_2m_lead_2h,
    hourly_temperature_2m_lead_4h,
    hourly_temperature_2m_lead_8h,
    hourly_temperature_2m_lead_16h,
    hourly_temperature_2m_lead_32h,
    hourly_temperature_2m_lead_64h,
    hourly_temperature_2m_lead_96h,
    hourly_temperature_2m_lead_168h,
    hourly_et0_fao_evapotranspiration_lead_1h,
    hourly_et0_fao_evapotranspiration_lead_2h,
    hourly_et0_fao_evapotranspiration_lead_4h,
    hourly_et0_fao_evapotranspiration_lead_8h,
    hourly_et0_fao_evapotranspiration_lead_16h,
    hourly_et0_fao_evapotranspiration_lead_32h,
    hourly_et0_fao_evapotranspiration_lead_64h,
    hourly_et0_fao_evapotranspiration_lead_96h,
    hourly_et0_fao_evapotranspiration_lead_168h,
    hourly_rain_lead_1h,
    hourly_rain_lead_2h,
    hourly_rain_lead_4h,
    hourly_rain_lead_8h,
    hourly_rain_lead_16h,
    hourly_rain_lead_32h,
    hourly_rain_lead_64h,
    hourly_rain_lead_96h,
    hourly_rain_lead_168h,
    hourly_snowfall_lead_1h,
    hourly_snowfall_lead_2h,
    hourly_snowfall_lead_4h,
    hourly_snowfall_lead_8h,
    hourly_snowfall_lead_16h,
    hourly_snowfall_lead_32h,
    hourly_snowfall_lead_64h,
    hourly_snowfall_lead_96h,
    hourly_snowfall_lead_168h,
    hourly_snow_depth_lead_1h,
    hourly_snow_depth_lead_2h,
    hourly_snow_depth_lead_4h,
    hourly_snow_depth_lead_8h,
    hourly_snow_depth_lead_16h,
    hourly_snow_depth_lead_32h,
    hourly_snow_depth_lead_64h,
    hourly_snow_depth_lead_96h,
    hourly_snow_depth_lead_168h,
    hourly_dew_point_2m_lead_1h,
    hourly_dew_point_2m_lead_2h,
    hourly_dew_point_2m_lead_4h,
    hourly_dew_point_2m_lead_8h,
    hourly_dew_point_2m_lead_16h,
    hourly_dew_point_2m_lead_32h,
    hourly_dew_point_2m_lead_64h,
    hourly_dew_point_2m_lead_96h,
    hourly_dew_point_2m_lead_168h,
    hourly_relative_humidity_2m_lead_1h,
    hourly_relative_humidity_2m_lead_2h,
    hourly_relative_humidity_2m_lead_4h,
    hourly_relative_humidity_2m_lead_8h,
    hourly_relative_humidity_2m_lead_16h,
    hourly_relative_humidity_2m_lead_32h,
    hourly_relative_humidity_2m_lead_64h,
    hourly_relative_humidity_2m_lead_96h,
    hourly_relative_humidity_2m_lead_168h,
    hourly_weather_code_lead_1h,
    hourly_weather_code_lead_2h,
    hourly_weather_code_lead_4h,
    hourly_weather_code_lead_8h,
    hourly_weather_code_lead_16h,
    hourly_weather_code_lead_32h,
    hourly_weather_code_lead_64h,
    hourly_weather_code_lead_96h,
    hourly_weather_code_lead_168h,
    hourly_cloud_cover_lead_1h,
    hourly_cloud_cover_lead_2h,
    hourly_cloud_cover_lead_4h,
    hourly_cloud_cover_lead_8h,
    hourly_cloud_cover_lead_16h,
    hourly_cloud_cover_lead_32h,
    hourly_cloud_cover_lead_64h,
    hourly_cloud_cover_lead_96h,
    hourly_cloud_cover_lead_168h,
    hourly_wind_speed_10m_lead_1h,
    hourly_wind_speed_10m_lead_2h,
    hourly_wind_speed_10m_lead_4h,
    hourly_wind_speed_10m_lead_8h,
    hourly_wind_speed_10m_lead_16h,
    hourly_wind_speed_10m_lead_32h,
    hourly_wind_speed_10m_lead_64h,
    hourly_wind_speed_10m_lead_96h,
    hourly_wind_speed_10m_lead_168h,
    hourly_soil_temperature_0_to_7cm_lead_1h,
    hourly_soil_temperature_0_to_7cm_lead_2h,
    hourly_soil_temperature_0_to_7cm_lead_4h,
    hourly_soil_temperature_0_to_7cm_lead_8h,
    hourly_soil_temperature_0_to_7cm_lead_16h,
    hourly_soil_temperature_0_to_7cm_lead_32h,
    hourly_soil_temperature_0_to_7cm_lead_64h,
    hourly_soil_temperature_0_to_7cm_lead_96h,
    hourly_soil_temperature_0_to_7cm_lead_168h,
    hourly_soil_moisture_0_to_7cm_lead_1h,
    hourly_soil_moisture_0_to_7cm_lead_2h,
    hourly_soil_moisture_0_to_7cm_lead_4h,
    hourly_soil_moisture_0_to_7cm_lead_8h,
    hourly_soil_moisture_0_to_7cm_lead_16h,
    hourly_soil_moisture_0_to_7cm_lead_32h,
    hourly_soil_moisture_0_to_7cm_lead_64h,
    hourly_soil_moisture_0_to_7cm_lead_96h,
    hourly_soil_moisture_0_to_7cm_lead_168h,
    hourly_soil_moisture_7_to_28cm_lead_1h,
    hourly_soil_moisture_7_to_28cm_lead_2h,
    hourly_soil_moisture_7_to_28cm_lead_4h,
    hourly_soil_moisture_7_to_28cm_lead_8h,
    hourly_soil_moisture_7_to_28cm_lead_16h,
    hourly_soil_moisture_7_to_28cm_lead_32h,
    hourly_soil_moisture_7_to_28cm_lead_64h,
    hourly_soil_moisture_7_to_28cm_lead_96h,
    hourly_soil_moisture_7_to_28cm_lead_168h,
    hourly_soil_temperature_7_to_28cm_lead_1h,
    hourly_soil_temperature_7_to_28cm_lead_2h,
    hourly_soil_temperature_7_to_28cm_lead_4h,
    hourly_soil_temperature_7_to_28cm_lead_8h,
    hourly_soil_temperature_7_to_28cm_lead_16h,
    hourly_soil_temperature_7_to_28cm_lead_32h,
    hourly_soil_temperature_7_to_28cm_lead_64h,
    hourly_soil_temperature_7_to_28cm_lead_96h,
    hourly_soil_temperature_7_to_28cm_lead_168h,
    hourly_soil_moisture_28_to_100cm_lead_1h,
    hourly_soil_moisture_28_to_100cm_lead_2h,
    hourly_soil_moisture_28_to_100cm_lead_4h,
    hourly_soil_moisture_28_to_100cm_lead_8h,
    hourly_soil_moisture_28_to_100cm_lead_16h,
    hourly_soil_moisture_28_to_100cm_lead_32h,
    hourly_soil_moisture_28_to_100cm_lead_64h,
    hourly_soil_moisture_28_to_100cm_lead_96h,
    hourly_soil_moisture_28_to_100cm_lead_168h,
    hourly_soil_moisture_100_to_255cm_lead_1h,
    hourly_soil_moisture_100_to_255cm_lead_2h,
    hourly_soil_moisture_100_to_255cm_lead_4h,
    hourly_soil_moisture_100_to_255cm_lead_8h,
    hourly_soil_moisture_100_to_255cm_lead_16h,
    hourly_soil_moisture_100_to_255cm_lead_32h,
    hourly_soil_moisture_100_to_255cm_lead_64h,
    hourly_soil_moisture_100_to_255cm_lead_96h,
    hourly_soil_moisture_100_to_255cm_lead_168h,
    hourly_soil_temperature_28_to_100cm_lead_1h,
    hourly_soil_temperature_28_to_100cm_lead_2h,
    hourly_soil_temperature_28_to_100cm_lead_4h,
    hourly_soil_temperature_28_to_100cm_lead_8h,
    hourly_soil_temperature_28_to_100cm_lead_16h,
    hourly_soil_temperature_28_to_100cm_lead_32h,
    hourly_soil_temperature_28_to_100cm_lead_64h,
    hourly_soil_temperature_28_to_100cm_lead_96h,
    hourly_soil_temperature_28_to_100cm_lead_168h,
    hourly_soil_temperature_100_to_255cm_lead_1h,
    hourly_soil_temperature_100_to_255cm_lead_2h,
    hourly_soil_temperature_100_to_255cm_lead_4h,
    hourly_soil_temperature_100_to_255cm_lead_8h,
    hourly_soil_temperature_100_to_255cm_lead_16h,
    hourly_soil_temperature_100_to_255cm_lead_32h,
    hourly_soil_temperature_100_to_255cm_lead_64h,
    hourly_soil_temperature_100_to_255cm_lead_96h,
    hourly_soil_temperature_100_to_255cm_lead_168h,
    new_unplanned_outage_start_next_0_1h,
    new_unplanned_outage_start_next_1_2h,
    new_unplanned_outage_start_next_2_4h,
    new_unplanned_outage_start_next_4_8h,
    new_unplanned_outage_start_next_8_16h,
    new_unplanned_outage_start_next_16_32h,
    new_unplanned_outage_start_next_32_64h,
    new_unplanned_outage_start_next_64_96h,
    new_unplanned_outage_start_next_96_168h,
    unplanned_outage_active_next_0_1h,
    unplanned_outage_active_next_1_2h,
    unplanned_outage_active_next_2_4h,
    unplanned_outage_active_next_4_8h,
    unplanned_outage_active_next_8_16h,
    unplanned_outage_active_next_16_32h,
    unplanned_outage_active_next_32_64h,
    unplanned_outage_active_next_64_96h,
    unplanned_outage_active_next_96_168h
   FROM analytics.timeseries_features features
  WHERE is_observed_study_hour IS TRUE AND "timestamp" >= '2016-01-01 00:00:00+01'::timestamp with time zone AND outage_history_365d_complete IS TRUE AND new_unplanned_outage_start_next_96_168h IS NOT NULL AND unplanned_outage_active_next_96_168h IS NOT NULL AND (EXISTS ( SELECT 1
           FROM analytics.timeseries lifecycle
          WHERE lifecycle.resource_eic = features.resource_eic AND lifecycle."timestamp" = features."timestamp" AND (lifecycle.commissioned_on IS NULL OR features."timestamp" >= ((lifecycle.commissioned_on::timestamp without time zone AT TIME ZONE 'Europe/Berlin'::text) + '8760:00:00'::interval)) AND (lifecycle.decommissioned_on IS NULL OR lifecycle.last_entsoe_unplanned_outage_at >= ((lifecycle.decommissioned_on + 1)::timestamp without time zone AT TIME ZONE 'Europe/Berlin'::text) OR (features."timestamp" + '168:00:00'::interval) < ((lifecycle.decommissioned_on + 1)::timestamp without time zone AT TIME ZONE 'Europe/Berlin'::text))));
```

<a id="ml-known_futures_smard"></a>

## ml.known_futures_smard

- Type: `VIEW`
- Columns: `704`
- Rows: `2829162`
- Comment: Final SMARD-enhanced known-futures model view from 2016-01-01 Europe/Berlin onward: ml.known_futures plus 10 fixed SMARD predictors and non-feature resource_group_id metadata, restricted to complete current, 24h, and 168h SMARD support and inheriting the target, lifecycle, and 8760-hour outage-history-support filters, including the dedicated 2015 warm-up. Upstream SMARD coverage counts and the smard_generation_available flag remain quality/eligibility fields and are not projected.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `text` |  |
| 2 | `lat` | `numeric` |  |
| 3 | `lon` | `numeric` |  |
| 4 | `state` | `text` |  |
| 5 | `nearest_station_number` | `character varying(50)` |  |
| 6 | `distance_to_station_km` | `double precision` |  |
| 7 | `psr_type` | `text` |  |
| 8 | `nominal_power_mw` | `numeric` |  |
| 9 | `asset_age_years` | `double precision` |  |
| 10 | `unplanned_outage` | `boolean` |  |
| 11 | `timestamp` | `timestamp with time zone` |  |
| 12 | `pegel_wert` | `numeric` |  |
| 13 | `pegel_wert_24h_avg` | `numeric` |  |
| 14 | `pegel_wert_station_causal_zscore` | `double precision` |  |
| 15 | `is_holiday` | `boolean` |  |
| 16 | `hourly_temperature_2m` | `double precision` |  |
| 17 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 18 | `hourly_rain` | `double precision` |  |
| 19 | `hourly_snowfall` | `double precision` |  |
| 20 | `hourly_snow_depth` | `double precision` |  |
| 21 | `hourly_dew_point_2m` | `double precision` |  |
| 22 | `hourly_relative_humidity_2m` | `double precision` |  |
| 23 | `hourly_weather_code` | `integer` |  |
| 24 | `hourly_cloud_cover` | `double precision` |  |
| 25 | `hourly_wind_speed_10m` | `double precision` |  |
| 26 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 27 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 28 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 29 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 30 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 31 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 32 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 33 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 34 | `forecast_hourly_temperature_2m_lead_1h` | `double precision` |  |
| 35 | `forecast_hourly_temperature_2m_lead_2h` | `double precision` |  |
| 36 | `forecast_hourly_temperature_2m_lead_4h` | `double precision` |  |
| 37 | `forecast_hourly_temperature_2m_lead_8h` | `double precision` |  |
| 38 | `forecast_hourly_temperature_2m_lead_16h` | `double precision` |  |
| 39 | `forecast_hourly_temperature_2m_lead_32h` | `double precision` |  |
| 40 | `forecast_hourly_temperature_2m_lead_64h` | `double precision` |  |
| 41 | `forecast_hourly_temperature_2m_lead_96h` | `double precision` |  |
| 42 | `forecast_hourly_temperature_2m_lead_168h` | `double precision` |  |
| 43 | `forecast_hourly_et0_fao_evapotranspiration_lead_1h` | `double precision` |  |
| 44 | `forecast_hourly_et0_fao_evapotranspiration_lead_2h` | `double precision` |  |
| 45 | `forecast_hourly_et0_fao_evapotranspiration_lead_4h` | `double precision` |  |
| 46 | `forecast_hourly_et0_fao_evapotranspiration_lead_8h` | `double precision` |  |
| 47 | `forecast_hourly_et0_fao_evapotranspiration_lead_16h` | `double precision` |  |
| 48 | `forecast_hourly_et0_fao_evapotranspiration_lead_32h` | `double precision` |  |
| 49 | `forecast_hourly_et0_fao_evapotranspiration_lead_64h` | `double precision` |  |
| 50 | `forecast_hourly_et0_fao_evapotranspiration_lead_96h` | `double precision` |  |
| 51 | `forecast_hourly_et0_fao_evapotranspiration_lead_168h` | `double precision` |  |
| 52 | `forecast_hourly_rain_lead_1h` | `double precision` |  |
| 53 | `forecast_hourly_rain_lead_2h` | `double precision` |  |
| 54 | `forecast_hourly_rain_lead_4h` | `double precision` |  |
| 55 | `forecast_hourly_rain_lead_8h` | `double precision` |  |
| 56 | `forecast_hourly_rain_lead_16h` | `double precision` |  |
| 57 | `forecast_hourly_rain_lead_32h` | `double precision` |  |
| 58 | `forecast_hourly_rain_lead_64h` | `double precision` |  |
| 59 | `forecast_hourly_rain_lead_96h` | `double precision` |  |
| 60 | `forecast_hourly_rain_lead_168h` | `double precision` |  |
| 61 | `forecast_hourly_snowfall_lead_1h` | `double precision` |  |
| 62 | `forecast_hourly_snowfall_lead_2h` | `double precision` |  |
| 63 | `forecast_hourly_snowfall_lead_4h` | `double precision` |  |
| 64 | `forecast_hourly_snowfall_lead_8h` | `double precision` |  |
| 65 | `forecast_hourly_snowfall_lead_16h` | `double precision` |  |
| 66 | `forecast_hourly_snowfall_lead_32h` | `double precision` |  |
| 67 | `forecast_hourly_snowfall_lead_64h` | `double precision` |  |
| 68 | `forecast_hourly_snowfall_lead_96h` | `double precision` |  |
| 69 | `forecast_hourly_snowfall_lead_168h` | `double precision` |  |
| 70 | `forecast_hourly_snow_depth_lead_1h` | `double precision` |  |
| 71 | `forecast_hourly_snow_depth_lead_2h` | `double precision` |  |
| 72 | `forecast_hourly_snow_depth_lead_4h` | `double precision` |  |
| 73 | `forecast_hourly_snow_depth_lead_8h` | `double precision` |  |
| 74 | `forecast_hourly_snow_depth_lead_16h` | `double precision` |  |
| 75 | `forecast_hourly_snow_depth_lead_32h` | `double precision` |  |
| 76 | `forecast_hourly_snow_depth_lead_64h` | `double precision` |  |
| 77 | `forecast_hourly_snow_depth_lead_96h` | `double precision` |  |
| 78 | `forecast_hourly_snow_depth_lead_168h` | `double precision` |  |
| 79 | `forecast_hourly_dew_point_2m_lead_1h` | `double precision` |  |
| 80 | `forecast_hourly_dew_point_2m_lead_2h` | `double precision` |  |
| 81 | `forecast_hourly_dew_point_2m_lead_4h` | `double precision` |  |
| 82 | `forecast_hourly_dew_point_2m_lead_8h` | `double precision` |  |
| 83 | `forecast_hourly_dew_point_2m_lead_16h` | `double precision` |  |
| 84 | `forecast_hourly_dew_point_2m_lead_32h` | `double precision` |  |
| 85 | `forecast_hourly_dew_point_2m_lead_64h` | `double precision` |  |
| 86 | `forecast_hourly_dew_point_2m_lead_96h` | `double precision` |  |
| 87 | `forecast_hourly_dew_point_2m_lead_168h` | `double precision` |  |
| 88 | `forecast_hourly_relative_humidity_2m_lead_1h` | `double precision` |  |
| 89 | `forecast_hourly_relative_humidity_2m_lead_2h` | `double precision` |  |
| 90 | `forecast_hourly_relative_humidity_2m_lead_4h` | `double precision` |  |
| 91 | `forecast_hourly_relative_humidity_2m_lead_8h` | `double precision` |  |
| 92 | `forecast_hourly_relative_humidity_2m_lead_16h` | `double precision` |  |
| 93 | `forecast_hourly_relative_humidity_2m_lead_32h` | `double precision` |  |
| 94 | `forecast_hourly_relative_humidity_2m_lead_64h` | `double precision` |  |
| 95 | `forecast_hourly_relative_humidity_2m_lead_96h` | `double precision` |  |
| 96 | `forecast_hourly_relative_humidity_2m_lead_168h` | `double precision` |  |
| 97 | `forecast_hourly_weather_code_lead_1h` | `integer` |  |
| 98 | `forecast_hourly_weather_code_lead_2h` | `integer` |  |
| 99 | `forecast_hourly_weather_code_lead_4h` | `integer` |  |
| 100 | `forecast_hourly_weather_code_lead_8h` | `integer` |  |
| 101 | `forecast_hourly_weather_code_lead_16h` | `integer` |  |
| 102 | `forecast_hourly_weather_code_lead_32h` | `integer` |  |
| 103 | `forecast_hourly_weather_code_lead_64h` | `integer` |  |
| 104 | `forecast_hourly_weather_code_lead_96h` | `integer` |  |
| 105 | `forecast_hourly_weather_code_lead_168h` | `integer` |  |
| 106 | `forecast_hourly_cloud_cover_lead_1h` | `double precision` |  |
| 107 | `forecast_hourly_cloud_cover_lead_2h` | `double precision` |  |
| 108 | `forecast_hourly_cloud_cover_lead_4h` | `double precision` |  |
| 109 | `forecast_hourly_cloud_cover_lead_8h` | `double precision` |  |
| 110 | `forecast_hourly_cloud_cover_lead_16h` | `double precision` |  |
| 111 | `forecast_hourly_cloud_cover_lead_32h` | `double precision` |  |
| 112 | `forecast_hourly_cloud_cover_lead_64h` | `double precision` |  |
| 113 | `forecast_hourly_cloud_cover_lead_96h` | `double precision` |  |
| 114 | `forecast_hourly_cloud_cover_lead_168h` | `double precision` |  |
| 115 | `forecast_hourly_wind_speed_10m_lead_1h` | `double precision` |  |
| 116 | `forecast_hourly_wind_speed_10m_lead_2h` | `double precision` |  |
| 117 | `forecast_hourly_wind_speed_10m_lead_4h` | `double precision` |  |
| 118 | `forecast_hourly_wind_speed_10m_lead_8h` | `double precision` |  |
| 119 | `forecast_hourly_wind_speed_10m_lead_16h` | `double precision` |  |
| 120 | `forecast_hourly_wind_speed_10m_lead_32h` | `double precision` |  |
| 121 | `forecast_hourly_wind_speed_10m_lead_64h` | `double precision` |  |
| 122 | `forecast_hourly_wind_speed_10m_lead_96h` | `double precision` |  |
| 123 | `forecast_hourly_wind_speed_10m_lead_168h` | `double precision` |  |
| 124 | `forecast_hourly_soil_temperature_0_to_7cm_lead_1h` | `double precision` |  |
| 125 | `forecast_hourly_soil_temperature_0_to_7cm_lead_2h` | `double precision` |  |
| 126 | `forecast_hourly_soil_temperature_0_to_7cm_lead_4h` | `double precision` |  |
| 127 | `forecast_hourly_soil_temperature_0_to_7cm_lead_8h` | `double precision` |  |
| 128 | `forecast_hourly_soil_temperature_0_to_7cm_lead_16h` | `double precision` |  |
| 129 | `forecast_hourly_soil_temperature_0_to_7cm_lead_32h` | `double precision` |  |
| 130 | `forecast_hourly_soil_temperature_0_to_7cm_lead_64h` | `double precision` |  |
| 131 | `forecast_hourly_soil_temperature_0_to_7cm_lead_96h` | `double precision` |  |
| 132 | `forecast_hourly_soil_temperature_0_to_7cm_lead_168h` | `double precision` |  |
| 133 | `forecast_hourly_soil_moisture_0_to_7cm_lead_1h` | `double precision` |  |
| 134 | `forecast_hourly_soil_moisture_0_to_7cm_lead_2h` | `double precision` |  |
| 135 | `forecast_hourly_soil_moisture_0_to_7cm_lead_4h` | `double precision` |  |
| 136 | `forecast_hourly_soil_moisture_0_to_7cm_lead_8h` | `double precision` |  |
| 137 | `forecast_hourly_soil_moisture_0_to_7cm_lead_16h` | `double precision` |  |
| 138 | `forecast_hourly_soil_moisture_0_to_7cm_lead_32h` | `double precision` |  |
| 139 | `forecast_hourly_soil_moisture_0_to_7cm_lead_64h` | `double precision` |  |
| 140 | `forecast_hourly_soil_moisture_0_to_7cm_lead_96h` | `double precision` |  |
| 141 | `forecast_hourly_soil_moisture_0_to_7cm_lead_168h` | `double precision` |  |
| 142 | `forecast_hourly_soil_moisture_7_to_28cm_lead_1h` | `double precision` |  |
| 143 | `forecast_hourly_soil_moisture_7_to_28cm_lead_2h` | `double precision` |  |
| 144 | `forecast_hourly_soil_moisture_7_to_28cm_lead_4h` | `double precision` |  |
| 145 | `forecast_hourly_soil_moisture_7_to_28cm_lead_8h` | `double precision` |  |
| 146 | `forecast_hourly_soil_moisture_7_to_28cm_lead_16h` | `double precision` |  |
| 147 | `forecast_hourly_soil_moisture_7_to_28cm_lead_32h` | `double precision` |  |
| 148 | `forecast_hourly_soil_moisture_7_to_28cm_lead_64h` | `double precision` |  |
| 149 | `forecast_hourly_soil_moisture_7_to_28cm_lead_96h` | `double precision` |  |
| 150 | `forecast_hourly_soil_moisture_7_to_28cm_lead_168h` | `double precision` |  |
| 151 | `forecast_hourly_soil_temperature_7_to_28cm_lead_1h` | `double precision` |  |
| 152 | `forecast_hourly_soil_temperature_7_to_28cm_lead_2h` | `double precision` |  |
| 153 | `forecast_hourly_soil_temperature_7_to_28cm_lead_4h` | `double precision` |  |
| 154 | `forecast_hourly_soil_temperature_7_to_28cm_lead_8h` | `double precision` |  |
| 155 | `forecast_hourly_soil_temperature_7_to_28cm_lead_16h` | `double precision` |  |
| 156 | `forecast_hourly_soil_temperature_7_to_28cm_lead_32h` | `double precision` |  |
| 157 | `forecast_hourly_soil_temperature_7_to_28cm_lead_64h` | `double precision` |  |
| 158 | `forecast_hourly_soil_temperature_7_to_28cm_lead_96h` | `double precision` |  |
| 159 | `forecast_hourly_soil_temperature_7_to_28cm_lead_168h` | `double precision` |  |
| 160 | `forecast_hourly_soil_moisture_28_to_100cm_lead_1h` | `double precision` |  |
| 161 | `forecast_hourly_soil_moisture_28_to_100cm_lead_2h` | `double precision` |  |
| 162 | `forecast_hourly_soil_moisture_28_to_100cm_lead_4h` | `double precision` |  |
| 163 | `forecast_hourly_soil_moisture_28_to_100cm_lead_8h` | `double precision` |  |
| 164 | `forecast_hourly_soil_moisture_28_to_100cm_lead_16h` | `double precision` |  |
| 165 | `forecast_hourly_soil_moisture_28_to_100cm_lead_32h` | `double precision` |  |
| 166 | `forecast_hourly_soil_moisture_28_to_100cm_lead_64h` | `double precision` |  |
| 167 | `forecast_hourly_soil_moisture_28_to_100cm_lead_96h` | `double precision` |  |
| 168 | `forecast_hourly_soil_moisture_28_to_100cm_lead_168h` | `double precision` |  |
| 169 | `forecast_hourly_soil_moisture_100_to_255cm_lead_1h` | `double precision` |  |
| 170 | `forecast_hourly_soil_moisture_100_to_255cm_lead_2h` | `double precision` |  |
| 171 | `forecast_hourly_soil_moisture_100_to_255cm_lead_4h` | `double precision` |  |
| 172 | `forecast_hourly_soil_moisture_100_to_255cm_lead_8h` | `double precision` |  |
| 173 | `forecast_hourly_soil_moisture_100_to_255cm_lead_16h` | `double precision` |  |
| 174 | `forecast_hourly_soil_moisture_100_to_255cm_lead_32h` | `double precision` |  |
| 175 | `forecast_hourly_soil_moisture_100_to_255cm_lead_64h` | `double precision` |  |
| 176 | `forecast_hourly_soil_moisture_100_to_255cm_lead_96h` | `double precision` |  |
| 177 | `forecast_hourly_soil_moisture_100_to_255cm_lead_168h` | `double precision` |  |
| 178 | `forecast_hourly_soil_temperature_28_to_100cm_lead_1h` | `double precision` |  |
| 179 | `forecast_hourly_soil_temperature_28_to_100cm_lead_2h` | `double precision` |  |
| 180 | `forecast_hourly_soil_temperature_28_to_100cm_lead_4h` | `double precision` |  |
| 181 | `forecast_hourly_soil_temperature_28_to_100cm_lead_8h` | `double precision` |  |
| 182 | `forecast_hourly_soil_temperature_28_to_100cm_lead_16h` | `double precision` |  |
| 183 | `forecast_hourly_soil_temperature_28_to_100cm_lead_32h` | `double precision` |  |
| 184 | `forecast_hourly_soil_temperature_28_to_100cm_lead_64h` | `double precision` |  |
| 185 | `forecast_hourly_soil_temperature_28_to_100cm_lead_96h` | `double precision` |  |
| 186 | `forecast_hourly_soil_temperature_28_to_100cm_lead_168h` | `double precision` |  |
| 187 | `forecast_hourly_soil_temperature_100_to_255cm_lead_1h` | `double precision` |  |
| 188 | `forecast_hourly_soil_temperature_100_to_255cm_lead_2h` | `double precision` |  |
| 189 | `forecast_hourly_soil_temperature_100_to_255cm_lead_4h` | `double precision` |  |
| 190 | `forecast_hourly_soil_temperature_100_to_255cm_lead_8h` | `double precision` |  |
| 191 | `forecast_hourly_soil_temperature_100_to_255cm_lead_16h` | `double precision` |  |
| 192 | `forecast_hourly_soil_temperature_100_to_255cm_lead_32h` | `double precision` |  |
| 193 | `forecast_hourly_soil_temperature_100_to_255cm_lead_64h` | `double precision` |  |
| 194 | `forecast_hourly_soil_temperature_100_to_255cm_lead_96h` | `double precision` |  |
| 195 | `forecast_hourly_soil_temperature_100_to_255cm_lead_168h` | `double precision` |  |
| 196 | `forecast_daily_weather_code` | `integer` |  |
| 197 | `forecast_daily_temperature_2m_mean` | `double precision` |  |
| 198 | `forecast_daily_temperature_2m_max` | `double precision` |  |
| 199 | `forecast_daily_temperature_2m_min` | `double precision` |  |
| 200 | `forecast_daily_sunshine_duration` | `double precision` |  |
| 201 | `forecast_daily_precipitation_sum` | `double precision` |  |
| 202 | `forecast_daily_rain_sum` | `double precision` |  |
| 203 | `forecast_daily_snowfall_sum` | `double precision` |  |
| 204 | `forecast_daily_shortwave_radiation_sum` | `double precision` |  |
| 205 | `forecast_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 206 | `forecast_daily_wind_speed_10m_max` | `double precision` |  |
| 207 | `daily_weather_code` | `integer` |  |
| 208 | `daily_temperature_2m_mean` | `double precision` |  |
| 209 | `daily_temperature_2m_max` | `double precision` |  |
| 210 | `daily_temperature_2m_min` | `double precision` |  |
| 211 | `daily_sunshine_duration` | `double precision` |  |
| 212 | `daily_precipitation_sum` | `double precision` |  |
| 213 | `daily_rain_sum` | `double precision` |  |
| 214 | `daily_snowfall_sum` | `double precision` |  |
| 215 | `daily_shortwave_radiation_sum` | `double precision` |  |
| 216 | `daily_et0_fao_evapotranspiration` | `double precision` |  |
| 217 | `daily_wind_speed_10m_max` | `double precision` |  |
| 218 | `actual_generation_biomass` | `double precision` |  |
| 219 | `actual_generation_brown_coal` | `double precision` |  |
| 220 | `actual_generation_coal_gas` | `double precision` |  |
| 221 | `actual_generation_gas` | `double precision` |  |
| 222 | `actual_generation_hard_coal` | `double precision` |  |
| 223 | `actual_generation_oil` | `double precision` |  |
| 224 | `actual_generation_geothermal` | `double precision` |  |
| 225 | `actual_generation_hydro_pumped_storage` | `double precision` |  |
| 226 | `actual_generation_hydro_run_of_river` | `double precision` |  |
| 227 | `actual_generation_hydro_reservoir` | `double precision` |  |
| 228 | `actual_generation_nuclear` | `double precision` |  |
| 229 | `actual_generation_solar` | `double precision` |  |
| 230 | `actual_generation_waste` | `double precision` |  |
| 231 | `actual_generation_wind_offshore` | `double precision` |  |
| 232 | `actual_generation_wind_onshore` | `double precision` |  |
| 233 | `actual_generation_other` | `double precision` |  |
| 234 | `actual_generation_other_renewable` | `double precision` |  |
| 235 | `day_ahead_load_total_forecast_mw` | `double precision` |  |
| 236 | `day_ahead_solar_generation_forecast_mw` | `double precision` |  |
| 237 | `day_ahead_wind_offshore_generation_forecast_mw` | `double precision` |  |
| 238 | `day_ahead_wind_onshore_generation_forecast_mw` | `double precision` |  |
| 239 | `day_ahead_residual_load_forecast_mw` | `double precision` |  |
| 240 | `day_ahead_residual_load_share` | `double precision` |  |
| 241 | `week_ahead_load_forecast_min_mw` | `double precision` |  |
| 242 | `week_ahead_load_forecast_max_mw` | `double precision` |  |
| 243 | `week_ahead_load_forecast_midpoint_mw` | `double precision` |  |
| 244 | `day_ahead_price_eur_mwh` | `double precision` |  |
| 245 | `rebap_preis` | `double precision` |  |
| 246 | `nrv_saldo_mw` | `double precision` |  |
| 247 | `step_of_day` | `integer` |  |
| 248 | `day_of_week` | `integer` |  |
| 249 | `day_of_year` | `integer` |  |
| 250 | `week_of_year` | `integer` |  |
| 251 | `month_of_year` | `integer` |  |
| 252 | `quarter_of_year` | `integer` |  |
| 253 | `is_weekend` | `integer` |  |
| 254 | `is_winter` | `integer` |  |
| 255 | `is_summer` | `integer` |  |
| 256 | `hour_sin` | `double precision` |  |
| 257 | `hour_cos` | `double precision` |  |
| 258 | `dow_sin` | `double precision` |  |
| 259 | `dow_cos` | `double precision` |  |
| 260 | `doy_sin` | `double precision` |  |
| 261 | `doy_cos` | `double precision` |  |
| 262 | `month_sin` | `double precision` |  |
| 263 | `month_cos` | `double precision` |  |
| 264 | `unplanned_outage_lag_1h` | `boolean` |  |
| 265 | `unplanned_outage_lag_24h` | `boolean` |  |
| 266 | `unplanned_outage_lag_7d` | `boolean` |  |
| 267 | `unplanned_outage_count_prev_24h` | `bigint` |  |
| 268 | `unplanned_outage_count_prev_7d` | `bigint` |  |
| 269 | `unplanned_outage_ratio_prev_24h` | `double precision` |  |
| 270 | `unplanned_outage_ratio_prev_7d` | `double precision` |  |
| 271 | `hours_since_last_unplanned_outage_start` | `double precision` |  |
| 272 | `hours_since_last_unplanned_outage_end` | `double precision` |  |
| 273 | `has_observed_prior_unplanned_outage_start` | `boolean` |  |
| 274 | `has_observed_prior_unplanned_outage_end` | `boolean` |  |
| 275 | `unplanned_outage_starts_prev_30d` | `bigint` |  |
| 276 | `unplanned_outage_starts_prev_90d` | `bigint` |  |
| 277 | `unplanned_outage_starts_prev_365d` | `bigint` |  |
| 278 | `unplanned_outage_ratio_prev_30d` | `double precision` |  |
| 279 | `unplanned_outage_ratio_prev_90d` | `double precision` |  |
| 280 | `unplanned_outage_ratio_prev_365d` | `double precision` |  |
| 281 | `pegel_wert_lag_1h` | `numeric` |  |
| 282 | `pegel_wert_lag_24h` | `numeric` |  |
| 283 | `pegel_wert_lag_7d` | `numeric` |  |
| 284 | `pegel_wert_avg_prev_24h` | `numeric` |  |
| 285 | `pegel_wert_min_prev_24h` | `numeric` |  |
| 286 | `pegel_wert_max_prev_24h` | `numeric` |  |
| 287 | `pegel_wert_stddev_prev_24h` | `numeric` |  |
| 288 | `pegel_wert_avg_prev_7d` | `numeric` |  |
| 289 | `pegel_wert_stddev_prev_7d` | `numeric` |  |
| 290 | `pegel_wert_avg_next_24h` | `numeric` |  |
| 291 | `pegel_wert_min_next_24h` | `numeric` |  |
| 292 | `pegel_wert_max_next_24h` | `numeric` |  |
| 293 | `pegel_wert_stddev_next_24h` | `numeric` |  |
| 294 | `pegel_wert_avg_next_7d` | `numeric` |  |
| 295 | `pegel_wert_stddev_next_7d` | `numeric` |  |
| 296 | `pegel_wert_delta_prev_1h` | `numeric` |  |
| 297 | `pegel_wert_delta_prev_24h` | `numeric` |  |
| 298 | `pegel_wert_delta_prev_72h` | `numeric` |  |
| 299 | `pegel_wert_delta_next_1h` | `numeric` |  |
| 300 | `hourly_temperature_2m_lag_1h` | `double precision` |  |
| 301 | `hourly_temperature_2m_lag_24h` | `double precision` |  |
| 302 | `hourly_temperature_2m_lag_7d` | `double precision` |  |
| 303 | `hourly_temperature_2m_avg_prev_24h` | `double precision` |  |
| 304 | `hourly_temperature_2m_min_prev_24h` | `double precision` |  |
| 305 | `hourly_temperature_2m_max_prev_24h` | `double precision` |  |
| 306 | `hourly_temperature_2m_stddev_prev_24h` | `double precision` |  |
| 307 | `hourly_temperature_2m_avg_prev_7d` | `double precision` |  |
| 308 | `hourly_temperature_2m_stddev_prev_7d` | `double precision` |  |
| 309 | `hourly_temperature_2m_avg_next_24h` | `double precision` |  |
| 310 | `hourly_temperature_2m_min_next_24h` | `double precision` |  |
| 311 | `hourly_temperature_2m_max_next_24h` | `double precision` |  |
| 312 | `hourly_temperature_2m_stddev_next_24h` | `double precision` |  |
| 313 | `hourly_temperature_2m_avg_next_7d` | `double precision` |  |
| 314 | `hourly_temperature_2m_stddev_next_7d` | `double precision` |  |
| 315 | `hourly_temperature_2m_delta_prev_1h` | `double precision` |  |
| 316 | `hourly_temperature_2m_delta_next_1h` | `double precision` |  |
| 317 | `hourly_rain_lag_1h` | `double precision` |  |
| 318 | `hourly_rain_lag_24h` | `double precision` |  |
| 319 | `hourly_rain_lag_7d` | `double precision` |  |
| 320 | `hourly_rain_avg_prev_24h` | `double precision` |  |
| 321 | `hourly_rain_sum_prev_24h` | `double precision` |  |
| 322 | `hourly_rain_max_prev_24h` | `double precision` |  |
| 323 | `hourly_rain_avg_prev_7d` | `double precision` |  |
| 324 | `hourly_rain_sum_prev_7d` | `double precision` |  |
| 325 | `hourly_rain_avg_next_24h` | `double precision` |  |
| 326 | `hourly_rain_sum_next_24h` | `double precision` |  |
| 327 | `hourly_rain_max_next_24h` | `double precision` |  |
| 328 | `hourly_rain_avg_next_7d` | `double precision` |  |
| 329 | `hourly_rain_sum_next_7d` | `double precision` |  |
| 330 | `hourly_wind_speed_10m_lag_1h` | `double precision` |  |
| 331 | `hourly_wind_speed_10m_lag_24h` | `double precision` |  |
| 332 | `hourly_wind_speed_10m_lag_7d` | `double precision` |  |
| 333 | `hourly_wind_speed_10m_avg_prev_24h` | `double precision` |  |
| 334 | `hourly_wind_speed_10m_max_prev_24h` | `double precision` |  |
| 335 | `hourly_wind_speed_10m_stddev_prev_24h` | `double precision` |  |
| 336 | `hourly_wind_speed_10m_avg_prev_7d` | `double precision` |  |
| 337 | `hourly_wind_speed_10m_stddev_prev_7d` | `double precision` |  |
| 338 | `hourly_wind_speed_10m_avg_next_24h` | `double precision` |  |
| 339 | `hourly_wind_speed_10m_max_next_24h` | `double precision` |  |
| 340 | `hourly_wind_speed_10m_stddev_next_24h` | `double precision` |  |
| 341 | `hourly_wind_speed_10m_avg_next_7d` | `double precision` |  |
| 342 | `hourly_wind_speed_10m_stddev_next_7d` | `double precision` |  |
| 343 | `actual_generation_brown_coal_lag_1h` | `double precision` |  |
| 344 | `actual_generation_brown_coal_lag_24h` | `double precision` |  |
| 345 | `actual_generation_brown_coal_lag_7d` | `double precision` |  |
| 346 | `actual_generation_brown_coal_lead_1h` | `double precision` |  |
| 347 | `actual_generation_brown_coal_lead_24h` | `double precision` |  |
| 348 | `actual_generation_brown_coal_lead_7d` | `double precision` |  |
| 349 | `actual_generation_brown_coal_avg_prev_24h` | `double precision` |  |
| 350 | `actual_generation_brown_coal_avg_prev_7d` | `double precision` |  |
| 351 | `actual_generation_brown_coal_avg_next_24h` | `double precision` |  |
| 352 | `actual_generation_brown_coal_avg_next_7d` | `double precision` |  |
| 353 | `actual_generation_gas_lag_1h` | `double precision` |  |
| 354 | `actual_generation_gas_lag_24h` | `double precision` |  |
| 355 | `actual_generation_gas_lag_7d` | `double precision` |  |
| 356 | `actual_generation_gas_lead_1h` | `double precision` |  |
| 357 | `actual_generation_gas_lead_24h` | `double precision` |  |
| 358 | `actual_generation_gas_lead_7d` | `double precision` |  |
| 359 | `actual_generation_gas_avg_prev_24h` | `double precision` |  |
| 360 | `actual_generation_gas_avg_prev_7d` | `double precision` |  |
| 361 | `actual_generation_gas_avg_next_24h` | `double precision` |  |
| 362 | `actual_generation_gas_avg_next_7d` | `double precision` |  |
| 363 | `actual_generation_hard_coal_lag_1h` | `double precision` |  |
| 364 | `actual_generation_hard_coal_lag_24h` | `double precision` |  |
| 365 | `actual_generation_hard_coal_lag_7d` | `double precision` |  |
| 366 | `actual_generation_hard_coal_lead_1h` | `double precision` |  |
| 367 | `actual_generation_hard_coal_lead_24h` | `double precision` |  |
| 368 | `actual_generation_hard_coal_lead_7d` | `double precision` |  |
| 369 | `actual_generation_hard_coal_avg_prev_24h` | `double precision` |  |
| 370 | `actual_generation_hard_coal_avg_prev_7d` | `double precision` |  |
| 371 | `actual_generation_hard_coal_avg_next_24h` | `double precision` |  |
| 372 | `actual_generation_hard_coal_avg_next_7d` | `double precision` |  |
| 373 | `actual_generation_hydro_run_of_river_lag_1h` | `double precision` |  |
| 374 | `actual_generation_hydro_run_of_river_lag_24h` | `double precision` |  |
| 375 | `actual_generation_hydro_run_of_river_lag_7d` | `double precision` |  |
| 376 | `actual_generation_hydro_run_of_river_lead_1h` | `double precision` |  |
| 377 | `actual_generation_hydro_run_of_river_lead_24h` | `double precision` |  |
| 378 | `actual_generation_hydro_run_of_river_lead_7d` | `double precision` |  |
| 379 | `actual_generation_hydro_run_of_river_avg_prev_24h` | `double precision` |  |
| 380 | `actual_generation_hydro_run_of_river_avg_prev_7d` | `double precision` |  |
| 381 | `actual_generation_hydro_run_of_river_avg_next_24h` | `double precision` |  |
| 382 | `actual_generation_hydro_run_of_river_avg_next_7d` | `double precision` |  |
| 383 | `actual_generation_hydro_reservoir_lag_1h` | `double precision` |  |
| 384 | `actual_generation_hydro_reservoir_lag_24h` | `double precision` |  |
| 385 | `actual_generation_hydro_reservoir_lag_7d` | `double precision` |  |
| 386 | `actual_generation_hydro_reservoir_lead_1h` | `double precision` |  |
| 387 | `actual_generation_hydro_reservoir_lead_24h` | `double precision` |  |
| 388 | `actual_generation_hydro_reservoir_lead_7d` | `double precision` |  |
| 389 | `actual_generation_hydro_reservoir_avg_prev_24h` | `double precision` |  |
| 390 | `actual_generation_hydro_reservoir_avg_prev_7d` | `double precision` |  |
| 391 | `actual_generation_hydro_reservoir_avg_next_24h` | `double precision` |  |
| 392 | `actual_generation_hydro_reservoir_avg_next_7d` | `double precision` |  |
| 393 | `actual_generation_nuclear_lag_1h` | `double precision` |  |
| 394 | `actual_generation_nuclear_lag_24h` | `double precision` |  |
| 395 | `actual_generation_nuclear_lag_7d` | `double precision` |  |
| 396 | `actual_generation_nuclear_lead_1h` | `double precision` |  |
| 397 | `actual_generation_nuclear_lead_24h` | `double precision` |  |
| 398 | `actual_generation_nuclear_lead_7d` | `double precision` |  |
| 399 | `actual_generation_nuclear_avg_prev_24h` | `double precision` |  |
| 400 | `actual_generation_nuclear_avg_prev_7d` | `double precision` |  |
| 401 | `actual_generation_nuclear_avg_next_24h` | `double precision` |  |
| 402 | `actual_generation_nuclear_avg_next_7d` | `double precision` |  |
| 403 | `actual_generation_solar_lag_1h` | `double precision` |  |
| 404 | `actual_generation_solar_lag_24h` | `double precision` |  |
| 405 | `actual_generation_solar_lag_7d` | `double precision` |  |
| 406 | `actual_generation_solar_lead_1h` | `double precision` |  |
| 407 | `actual_generation_solar_lead_24h` | `double precision` |  |
| 408 | `actual_generation_solar_lead_7d` | `double precision` |  |
| 409 | `actual_generation_solar_avg_prev_24h` | `double precision` |  |
| 410 | `actual_generation_solar_avg_prev_7d` | `double precision` |  |
| 411 | `actual_generation_solar_avg_next_24h` | `double precision` |  |
| 412 | `actual_generation_solar_avg_next_7d` | `double precision` |  |
| 413 | `actual_generation_wind_offshore_lag_1h` | `double precision` |  |
| 414 | `actual_generation_wind_offshore_lag_24h` | `double precision` |  |
| 415 | `actual_generation_wind_offshore_lag_7d` | `double precision` |  |
| 416 | `actual_generation_wind_offshore_lead_1h` | `double precision` |  |
| 417 | `actual_generation_wind_offshore_lead_24h` | `double precision` |  |
| 418 | `actual_generation_wind_offshore_lead_7d` | `double precision` |  |
| 419 | `actual_generation_wind_offshore_avg_prev_24h` | `double precision` |  |
| 420 | `actual_generation_wind_offshore_avg_prev_7d` | `double precision` |  |
| 421 | `actual_generation_wind_offshore_avg_next_24h` | `double precision` |  |
| 422 | `actual_generation_wind_offshore_avg_next_7d` | `double precision` |  |
| 423 | `actual_generation_wind_onshore_lag_1h` | `double precision` |  |
| 424 | `actual_generation_wind_onshore_lag_24h` | `double precision` |  |
| 425 | `actual_generation_wind_onshore_lag_7d` | `double precision` |  |
| 426 | `actual_generation_wind_onshore_lead_1h` | `double precision` |  |
| 427 | `actual_generation_wind_onshore_lead_24h` | `double precision` |  |
| 428 | `actual_generation_wind_onshore_lead_7d` | `double precision` |  |
| 429 | `actual_generation_wind_onshore_avg_prev_24h` | `double precision` |  |
| 430 | `actual_generation_wind_onshore_avg_prev_7d` | `double precision` |  |
| 431 | `actual_generation_wind_onshore_avg_next_24h` | `double precision` |  |
| 432 | `actual_generation_wind_onshore_avg_next_7d` | `double precision` |  |
| 433 | `day_ahead_load_total_forecast_mw_lag_1h` | `double precision` |  |
| 434 | `day_ahead_load_total_forecast_mw_lag_24h` | `double precision` |  |
| 435 | `day_ahead_load_total_forecast_mw_lag_7d` | `double precision` |  |
| 436 | `day_ahead_load_total_forecast_mw_lead_1h` | `double precision` |  |
| 437 | `day_ahead_load_total_forecast_mw_lead_24h` | `double precision` |  |
| 438 | `day_ahead_load_total_forecast_mw_lead_7d` | `double precision` |  |
| 439 | `day_ahead_load_total_forecast_mw_avg_prev_24h` | `double precision` |  |
| 440 | `day_ahead_load_total_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 441 | `day_ahead_load_total_forecast_mw_avg_prev_7d` | `double precision` |  |
| 442 | `day_ahead_load_total_forecast_mw_avg_next_24h` | `double precision` |  |
| 443 | `day_ahead_load_total_forecast_mw_stddev_next_24h` | `double precision` |  |
| 444 | `day_ahead_load_total_forecast_mw_avg_next_7d` | `double precision` |  |
| 445 | `day_ahead_residual_load_forecast_mw_lag_1h` | `double precision` |  |
| 446 | `day_ahead_residual_load_forecast_mw_lag_24h` | `double precision` |  |
| 447 | `day_ahead_residual_load_forecast_mw_lag_7d` | `double precision` |  |
| 448 | `day_ahead_residual_load_forecast_mw_lead_1h` | `double precision` |  |
| 449 | `day_ahead_residual_load_forecast_mw_lead_24h` | `double precision` |  |
| 450 | `day_ahead_residual_load_forecast_mw_lead_7d` | `double precision` |  |
| 451 | `day_ahead_residual_load_forecast_mw_avg_prev_24h` | `double precision` |  |
| 452 | `day_ahead_residual_load_forecast_mw_stddev_prev_24h` | `double precision` |  |
| 453 | `day_ahead_residual_load_forecast_mw_avg_prev_7d` | `double precision` |  |
| 454 | `day_ahead_residual_load_forecast_mw_avg_next_24h` | `double precision` |  |
| 455 | `day_ahead_residual_load_forecast_mw_stddev_next_24h` | `double precision` |  |
| 456 | `day_ahead_residual_load_forecast_mw_avg_next_7d` | `double precision` |  |
| 457 | `week_ahead_load_forecast_midpoint_mw_lag_1h` | `double precision` |  |
| 458 | `week_ahead_load_forecast_midpoint_mw_lag_24h` | `double precision` |  |
| 459 | `week_ahead_load_forecast_midpoint_mw_lag_7d` | `double precision` |  |
| 460 | `week_ahead_load_forecast_midpoint_mw_lead_1h` | `double precision` |  |
| 461 | `week_ahead_load_forecast_midpoint_mw_lead_24h` | `double precision` |  |
| 462 | `week_ahead_load_forecast_midpoint_mw_lead_7d` | `double precision` |  |
| 463 | `week_ahead_load_forecast_midpoint_mw_avg_prev_24h` | `double precision` |  |
| 464 | `week_ahead_load_forecast_midpoint_mw_stddev_prev_24h` | `double precision` |  |
| 465 | `week_ahead_load_forecast_midpoint_mw_avg_prev_7d` | `double precision` |  |
| 466 | `week_ahead_load_forecast_midpoint_mw_avg_next_24h` | `double precision` |  |
| 467 | `week_ahead_load_forecast_midpoint_mw_stddev_next_24h` | `double precision` |  |
| 468 | `week_ahead_load_forecast_midpoint_mw_avg_next_7d` | `double precision` |  |
| 469 | `day_ahead_price_eur_mwh_lag_1h` | `double precision` |  |
| 470 | `day_ahead_price_eur_mwh_lag_24h` | `double precision` |  |
| 471 | `day_ahead_price_eur_mwh_lag_7d` | `double precision` |  |
| 472 | `day_ahead_price_eur_mwh_lead_1h` | `double precision` |  |
| 473 | `day_ahead_price_eur_mwh_lead_24h` | `double precision` |  |
| 474 | `day_ahead_price_eur_mwh_lead_7d` | `double precision` |  |
| 475 | `day_ahead_price_eur_mwh_avg_prev_24h` | `double precision` |  |
| 476 | `day_ahead_price_eur_mwh_min_prev_24h` | `double precision` |  |
| 477 | `day_ahead_price_eur_mwh_max_prev_24h` | `double precision` |  |
| 478 | `day_ahead_price_eur_mwh_stddev_prev_24h` | `double precision` |  |
| 479 | `day_ahead_price_eur_mwh_avg_prev_7d` | `double precision` |  |
| 480 | `day_ahead_price_eur_mwh_avg_next_24h` | `double precision` |  |
| 481 | `day_ahead_price_eur_mwh_min_next_24h` | `double precision` |  |
| 482 | `day_ahead_price_eur_mwh_max_next_24h` | `double precision` |  |
| 483 | `day_ahead_price_eur_mwh_stddev_next_24h` | `double precision` |  |
| 484 | `day_ahead_price_eur_mwh_avg_next_7d` | `double precision` |  |
| 485 | `rebap_preis_lag_1h` | `double precision` |  |
| 486 | `rebap_preis_lag_24h` | `double precision` |  |
| 487 | `rebap_preis_lag_7d` | `double precision` |  |
| 488 | `rebap_preis_lead_1h` | `double precision` |  |
| 489 | `rebap_preis_lead_24h` | `double precision` |  |
| 490 | `rebap_preis_lead_7d` | `double precision` |  |
| 491 | `rebap_preis_avg_prev_24h` | `double precision` |  |
| 492 | `rebap_preis_stddev_prev_24h` | `double precision` |  |
| 493 | `rebap_preis_avg_next_24h` | `double precision` |  |
| 494 | `rebap_preis_stddev_next_24h` | `double precision` |  |
| 495 | `nrv_saldo_mw_lag_1h` | `double precision` |  |
| 496 | `nrv_saldo_mw_lag_24h` | `double precision` |  |
| 497 | `nrv_saldo_mw_lag_7d` | `double precision` |  |
| 498 | `nrv_saldo_mw_lead_1h` | `double precision` |  |
| 499 | `nrv_saldo_mw_lead_24h` | `double precision` |  |
| 500 | `nrv_saldo_mw_lead_7d` | `double precision` |  |
| 501 | `nrv_saldo_mw_avg_prev_24h` | `double precision` |  |
| 502 | `nrv_saldo_mw_stddev_prev_24h` | `double precision` |  |
| 503 | `nrv_saldo_mw_avg_next_24h` | `double precision` |  |
| 504 | `nrv_saldo_mw_stddev_next_24h` | `double precision` |  |
| 505 | `pegel_wert_lead_1h` | `numeric` |  |
| 506 | `pegel_wert_lead_2h` | `numeric` |  |
| 507 | `pegel_wert_lead_4h` | `numeric` |  |
| 508 | `pegel_wert_lead_8h` | `numeric` |  |
| 509 | `pegel_wert_lead_16h` | `numeric` |  |
| 510 | `pegel_wert_lead_32h` | `numeric` |  |
| 511 | `pegel_wert_lead_64h` | `numeric` |  |
| 512 | `pegel_wert_lead_96h` | `numeric` |  |
| 513 | `pegel_wert_lead_168h` | `numeric` |  |
| 514 | `hourly_temperature_2m_lead_1h` | `double precision` |  |
| 515 | `hourly_temperature_2m_lead_2h` | `double precision` |  |
| 516 | `hourly_temperature_2m_lead_4h` | `double precision` |  |
| 517 | `hourly_temperature_2m_lead_8h` | `double precision` |  |
| 518 | `hourly_temperature_2m_lead_16h` | `double precision` |  |
| 519 | `hourly_temperature_2m_lead_32h` | `double precision` |  |
| 520 | `hourly_temperature_2m_lead_64h` | `double precision` |  |
| 521 | `hourly_temperature_2m_lead_96h` | `double precision` |  |
| 522 | `hourly_temperature_2m_lead_168h` | `double precision` |  |
| 523 | `hourly_et0_fao_evapotranspiration_lead_1h` | `double precision` |  |
| 524 | `hourly_et0_fao_evapotranspiration_lead_2h` | `double precision` |  |
| 525 | `hourly_et0_fao_evapotranspiration_lead_4h` | `double precision` |  |
| 526 | `hourly_et0_fao_evapotranspiration_lead_8h` | `double precision` |  |
| 527 | `hourly_et0_fao_evapotranspiration_lead_16h` | `double precision` |  |
| 528 | `hourly_et0_fao_evapotranspiration_lead_32h` | `double precision` |  |
| 529 | `hourly_et0_fao_evapotranspiration_lead_64h` | `double precision` |  |
| 530 | `hourly_et0_fao_evapotranspiration_lead_96h` | `double precision` |  |
| 531 | `hourly_et0_fao_evapotranspiration_lead_168h` | `double precision` |  |
| 532 | `hourly_rain_lead_1h` | `double precision` |  |
| 533 | `hourly_rain_lead_2h` | `double precision` |  |
| 534 | `hourly_rain_lead_4h` | `double precision` |  |
| 535 | `hourly_rain_lead_8h` | `double precision` |  |
| 536 | `hourly_rain_lead_16h` | `double precision` |  |
| 537 | `hourly_rain_lead_32h` | `double precision` |  |
| 538 | `hourly_rain_lead_64h` | `double precision` |  |
| 539 | `hourly_rain_lead_96h` | `double precision` |  |
| 540 | `hourly_rain_lead_168h` | `double precision` |  |
| 541 | `hourly_snowfall_lead_1h` | `double precision` |  |
| 542 | `hourly_snowfall_lead_2h` | `double precision` |  |
| 543 | `hourly_snowfall_lead_4h` | `double precision` |  |
| 544 | `hourly_snowfall_lead_8h` | `double precision` |  |
| 545 | `hourly_snowfall_lead_16h` | `double precision` |  |
| 546 | `hourly_snowfall_lead_32h` | `double precision` |  |
| 547 | `hourly_snowfall_lead_64h` | `double precision` |  |
| 548 | `hourly_snowfall_lead_96h` | `double precision` |  |
| 549 | `hourly_snowfall_lead_168h` | `double precision` |  |
| 550 | `hourly_snow_depth_lead_1h` | `double precision` |  |
| 551 | `hourly_snow_depth_lead_2h` | `double precision` |  |
| 552 | `hourly_snow_depth_lead_4h` | `double precision` |  |
| 553 | `hourly_snow_depth_lead_8h` | `double precision` |  |
| 554 | `hourly_snow_depth_lead_16h` | `double precision` |  |
| 555 | `hourly_snow_depth_lead_32h` | `double precision` |  |
| 556 | `hourly_snow_depth_lead_64h` | `double precision` |  |
| 557 | `hourly_snow_depth_lead_96h` | `double precision` |  |
| 558 | `hourly_snow_depth_lead_168h` | `double precision` |  |
| 559 | `hourly_dew_point_2m_lead_1h` | `double precision` |  |
| 560 | `hourly_dew_point_2m_lead_2h` | `double precision` |  |
| 561 | `hourly_dew_point_2m_lead_4h` | `double precision` |  |
| 562 | `hourly_dew_point_2m_lead_8h` | `double precision` |  |
| 563 | `hourly_dew_point_2m_lead_16h` | `double precision` |  |
| 564 | `hourly_dew_point_2m_lead_32h` | `double precision` |  |
| 565 | `hourly_dew_point_2m_lead_64h` | `double precision` |  |
| 566 | `hourly_dew_point_2m_lead_96h` | `double precision` |  |
| 567 | `hourly_dew_point_2m_lead_168h` | `double precision` |  |
| 568 | `hourly_relative_humidity_2m_lead_1h` | `double precision` |  |
| 569 | `hourly_relative_humidity_2m_lead_2h` | `double precision` |  |
| 570 | `hourly_relative_humidity_2m_lead_4h` | `double precision` |  |
| 571 | `hourly_relative_humidity_2m_lead_8h` | `double precision` |  |
| 572 | `hourly_relative_humidity_2m_lead_16h` | `double precision` |  |
| 573 | `hourly_relative_humidity_2m_lead_32h` | `double precision` |  |
| 574 | `hourly_relative_humidity_2m_lead_64h` | `double precision` |  |
| 575 | `hourly_relative_humidity_2m_lead_96h` | `double precision` |  |
| 576 | `hourly_relative_humidity_2m_lead_168h` | `double precision` |  |
| 577 | `hourly_weather_code_lead_1h` | `integer` |  |
| 578 | `hourly_weather_code_lead_2h` | `integer` |  |
| 579 | `hourly_weather_code_lead_4h` | `integer` |  |
| 580 | `hourly_weather_code_lead_8h` | `integer` |  |
| 581 | `hourly_weather_code_lead_16h` | `integer` |  |
| 582 | `hourly_weather_code_lead_32h` | `integer` |  |
| 583 | `hourly_weather_code_lead_64h` | `integer` |  |
| 584 | `hourly_weather_code_lead_96h` | `integer` |  |
| 585 | `hourly_weather_code_lead_168h` | `integer` |  |
| 586 | `hourly_cloud_cover_lead_1h` | `double precision` |  |
| 587 | `hourly_cloud_cover_lead_2h` | `double precision` |  |
| 588 | `hourly_cloud_cover_lead_4h` | `double precision` |  |
| 589 | `hourly_cloud_cover_lead_8h` | `double precision` |  |
| 590 | `hourly_cloud_cover_lead_16h` | `double precision` |  |
| 591 | `hourly_cloud_cover_lead_32h` | `double precision` |  |
| 592 | `hourly_cloud_cover_lead_64h` | `double precision` |  |
| 593 | `hourly_cloud_cover_lead_96h` | `double precision` |  |
| 594 | `hourly_cloud_cover_lead_168h` | `double precision` |  |
| 595 | `hourly_wind_speed_10m_lead_1h` | `double precision` |  |
| 596 | `hourly_wind_speed_10m_lead_2h` | `double precision` |  |
| 597 | `hourly_wind_speed_10m_lead_4h` | `double precision` |  |
| 598 | `hourly_wind_speed_10m_lead_8h` | `double precision` |  |
| 599 | `hourly_wind_speed_10m_lead_16h` | `double precision` |  |
| 600 | `hourly_wind_speed_10m_lead_32h` | `double precision` |  |
| 601 | `hourly_wind_speed_10m_lead_64h` | `double precision` |  |
| 602 | `hourly_wind_speed_10m_lead_96h` | `double precision` |  |
| 603 | `hourly_wind_speed_10m_lead_168h` | `double precision` |  |
| 604 | `hourly_soil_temperature_0_to_7cm_lead_1h` | `double precision` |  |
| 605 | `hourly_soil_temperature_0_to_7cm_lead_2h` | `double precision` |  |
| 606 | `hourly_soil_temperature_0_to_7cm_lead_4h` | `double precision` |  |
| 607 | `hourly_soil_temperature_0_to_7cm_lead_8h` | `double precision` |  |
| 608 | `hourly_soil_temperature_0_to_7cm_lead_16h` | `double precision` |  |
| 609 | `hourly_soil_temperature_0_to_7cm_lead_32h` | `double precision` |  |
| 610 | `hourly_soil_temperature_0_to_7cm_lead_64h` | `double precision` |  |
| 611 | `hourly_soil_temperature_0_to_7cm_lead_96h` | `double precision` |  |
| 612 | `hourly_soil_temperature_0_to_7cm_lead_168h` | `double precision` |  |
| 613 | `hourly_soil_moisture_0_to_7cm_lead_1h` | `double precision` |  |
| 614 | `hourly_soil_moisture_0_to_7cm_lead_2h` | `double precision` |  |
| 615 | `hourly_soil_moisture_0_to_7cm_lead_4h` | `double precision` |  |
| 616 | `hourly_soil_moisture_0_to_7cm_lead_8h` | `double precision` |  |
| 617 | `hourly_soil_moisture_0_to_7cm_lead_16h` | `double precision` |  |
| 618 | `hourly_soil_moisture_0_to_7cm_lead_32h` | `double precision` |  |
| 619 | `hourly_soil_moisture_0_to_7cm_lead_64h` | `double precision` |  |
| 620 | `hourly_soil_moisture_0_to_7cm_lead_96h` | `double precision` |  |
| 621 | `hourly_soil_moisture_0_to_7cm_lead_168h` | `double precision` |  |
| 622 | `hourly_soil_moisture_7_to_28cm_lead_1h` | `double precision` |  |
| 623 | `hourly_soil_moisture_7_to_28cm_lead_2h` | `double precision` |  |
| 624 | `hourly_soil_moisture_7_to_28cm_lead_4h` | `double precision` |  |
| 625 | `hourly_soil_moisture_7_to_28cm_lead_8h` | `double precision` |  |
| 626 | `hourly_soil_moisture_7_to_28cm_lead_16h` | `double precision` |  |
| 627 | `hourly_soil_moisture_7_to_28cm_lead_32h` | `double precision` |  |
| 628 | `hourly_soil_moisture_7_to_28cm_lead_64h` | `double precision` |  |
| 629 | `hourly_soil_moisture_7_to_28cm_lead_96h` | `double precision` |  |
| 630 | `hourly_soil_moisture_7_to_28cm_lead_168h` | `double precision` |  |
| 631 | `hourly_soil_temperature_7_to_28cm_lead_1h` | `double precision` |  |
| 632 | `hourly_soil_temperature_7_to_28cm_lead_2h` | `double precision` |  |
| 633 | `hourly_soil_temperature_7_to_28cm_lead_4h` | `double precision` |  |
| 634 | `hourly_soil_temperature_7_to_28cm_lead_8h` | `double precision` |  |
| 635 | `hourly_soil_temperature_7_to_28cm_lead_16h` | `double precision` |  |
| 636 | `hourly_soil_temperature_7_to_28cm_lead_32h` | `double precision` |  |
| 637 | `hourly_soil_temperature_7_to_28cm_lead_64h` | `double precision` |  |
| 638 | `hourly_soil_temperature_7_to_28cm_lead_96h` | `double precision` |  |
| 639 | `hourly_soil_temperature_7_to_28cm_lead_168h` | `double precision` |  |
| 640 | `hourly_soil_moisture_28_to_100cm_lead_1h` | `double precision` |  |
| 641 | `hourly_soil_moisture_28_to_100cm_lead_2h` | `double precision` |  |
| 642 | `hourly_soil_moisture_28_to_100cm_lead_4h` | `double precision` |  |
| 643 | `hourly_soil_moisture_28_to_100cm_lead_8h` | `double precision` |  |
| 644 | `hourly_soil_moisture_28_to_100cm_lead_16h` | `double precision` |  |
| 645 | `hourly_soil_moisture_28_to_100cm_lead_32h` | `double precision` |  |
| 646 | `hourly_soil_moisture_28_to_100cm_lead_64h` | `double precision` |  |
| 647 | `hourly_soil_moisture_28_to_100cm_lead_96h` | `double precision` |  |
| 648 | `hourly_soil_moisture_28_to_100cm_lead_168h` | `double precision` |  |
| 649 | `hourly_soil_moisture_100_to_255cm_lead_1h` | `double precision` |  |
| 650 | `hourly_soil_moisture_100_to_255cm_lead_2h` | `double precision` |  |
| 651 | `hourly_soil_moisture_100_to_255cm_lead_4h` | `double precision` |  |
| 652 | `hourly_soil_moisture_100_to_255cm_lead_8h` | `double precision` |  |
| 653 | `hourly_soil_moisture_100_to_255cm_lead_16h` | `double precision` |  |
| 654 | `hourly_soil_moisture_100_to_255cm_lead_32h` | `double precision` |  |
| 655 | `hourly_soil_moisture_100_to_255cm_lead_64h` | `double precision` |  |
| 656 | `hourly_soil_moisture_100_to_255cm_lead_96h` | `double precision` |  |
| 657 | `hourly_soil_moisture_100_to_255cm_lead_168h` | `double precision` |  |
| 658 | `hourly_soil_temperature_28_to_100cm_lead_1h` | `double precision` |  |
| 659 | `hourly_soil_temperature_28_to_100cm_lead_2h` | `double precision` |  |
| 660 | `hourly_soil_temperature_28_to_100cm_lead_4h` | `double precision` |  |
| 661 | `hourly_soil_temperature_28_to_100cm_lead_8h` | `double precision` |  |
| 662 | `hourly_soil_temperature_28_to_100cm_lead_16h` | `double precision` |  |
| 663 | `hourly_soil_temperature_28_to_100cm_lead_32h` | `double precision` |  |
| 664 | `hourly_soil_temperature_28_to_100cm_lead_64h` | `double precision` |  |
| 665 | `hourly_soil_temperature_28_to_100cm_lead_96h` | `double precision` |  |
| 666 | `hourly_soil_temperature_28_to_100cm_lead_168h` | `double precision` |  |
| 667 | `hourly_soil_temperature_100_to_255cm_lead_1h` | `double precision` |  |
| 668 | `hourly_soil_temperature_100_to_255cm_lead_2h` | `double precision` |  |
| 669 | `hourly_soil_temperature_100_to_255cm_lead_4h` | `double precision` |  |
| 670 | `hourly_soil_temperature_100_to_255cm_lead_8h` | `double precision` |  |
| 671 | `hourly_soil_temperature_100_to_255cm_lead_16h` | `double precision` |  |
| 672 | `hourly_soil_temperature_100_to_255cm_lead_32h` | `double precision` |  |
| 673 | `hourly_soil_temperature_100_to_255cm_lead_64h` | `double precision` |  |
| 674 | `hourly_soil_temperature_100_to_255cm_lead_96h` | `double precision` |  |
| 675 | `hourly_soil_temperature_100_to_255cm_lead_168h` | `double precision` |  |
| 676 | `new_unplanned_outage_start_next_0_1h` | `boolean` |  |
| 677 | `new_unplanned_outage_start_next_1_2h` | `boolean` |  |
| 678 | `new_unplanned_outage_start_next_2_4h` | `boolean` |  |
| 679 | `new_unplanned_outage_start_next_4_8h` | `boolean` |  |
| 680 | `new_unplanned_outage_start_next_8_16h` | `boolean` |  |
| 681 | `new_unplanned_outage_start_next_16_32h` | `boolean` |  |
| 682 | `new_unplanned_outage_start_next_32_64h` | `boolean` |  |
| 683 | `new_unplanned_outage_start_next_64_96h` | `boolean` |  |
| 684 | `new_unplanned_outage_start_next_96_168h` | `boolean` |  |
| 685 | `unplanned_outage_active_next_0_1h` | `boolean` |  |
| 686 | `unplanned_outage_active_next_1_2h` | `boolean` |  |
| 687 | `unplanned_outage_active_next_2_4h` | `boolean` |  |
| 688 | `unplanned_outage_active_next_4_8h` | `boolean` |  |
| 689 | `unplanned_outage_active_next_8_16h` | `boolean` |  |
| 690 | `unplanned_outage_active_next_16_32h` | `boolean` |  |
| 691 | `unplanned_outage_active_next_32_64h` | `boolean` |  |
| 692 | `unplanned_outage_active_next_64_96h` | `boolean` |  |
| 693 | `unplanned_outage_active_next_96_168h` | `boolean` |  |
| 694 | `resource_group_id` | `text` | Non-feature split group derived from the confirmed SMARD plant; EIC resources sharing this plant must remain in one resource-split partition. |
| 695 | `smard_generation_mw` | `double precision` |  |
| 696 | `smard_generation_mw_lag_1h` | `double precision` |  |
| 697 | `smard_generation_mw_lag_24h` | `double precision` |  |
| 698 | `smard_generation_mw_lag_7d` | `double precision` |  |
| 699 | `smard_generation_mw_avg_prev_24h` | `double precision` |  |
| 700 | `smard_generation_mw_avg_prev_7d` | `double precision` |  |
| 701 | `smard_generation_mw_min_prev_24h` | `double precision` |  |
| 702 | `smard_generation_mw_max_prev_24h` | `double precision` |  |
| 703 | `smard_generation_mw_stddev_prev_24h` | `double precision` |  |
| 704 | `smard_generation_mw_delta_prev_1h` | `double precision` |  |

### Definition

```sql
SELECT baseline.resource_eic,
    baseline.lat,
    baseline.lon,
    baseline.state,
    baseline.nearest_station_number,
    baseline.distance_to_station_km,
    baseline.psr_type,
    baseline.nominal_power_mw,
    baseline.asset_age_years,
    baseline.unplanned_outage,
    baseline."timestamp",
    baseline.pegel_wert,
    baseline.pegel_wert_24h_avg,
    baseline.pegel_wert_station_causal_zscore,
    baseline.is_holiday,
    baseline.hourly_temperature_2m,
    baseline.hourly_et0_fao_evapotranspiration,
    baseline.hourly_rain,
    baseline.hourly_snowfall,
    baseline.hourly_snow_depth,
    baseline.hourly_dew_point_2m,
    baseline.hourly_relative_humidity_2m,
    baseline.hourly_weather_code,
    baseline.hourly_cloud_cover,
    baseline.hourly_wind_speed_10m,
    baseline.hourly_soil_temperature_0_to_7cm,
    baseline.hourly_soil_moisture_0_to_7cm,
    baseline.hourly_soil_moisture_7_to_28cm,
    baseline.hourly_soil_temperature_7_to_28cm,
    baseline.hourly_soil_moisture_28_to_100cm,
    baseline.hourly_soil_moisture_100_to_255cm,
    baseline.hourly_soil_temperature_28_to_100cm,
    baseline.hourly_soil_temperature_100_to_255cm,
    baseline.forecast_hourly_temperature_2m_lead_1h,
    baseline.forecast_hourly_temperature_2m_lead_2h,
    baseline.forecast_hourly_temperature_2m_lead_4h,
    baseline.forecast_hourly_temperature_2m_lead_8h,
    baseline.forecast_hourly_temperature_2m_lead_16h,
    baseline.forecast_hourly_temperature_2m_lead_32h,
    baseline.forecast_hourly_temperature_2m_lead_64h,
    baseline.forecast_hourly_temperature_2m_lead_96h,
    baseline.forecast_hourly_temperature_2m_lead_168h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_1h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_2h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_4h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_8h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_16h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_32h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_64h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_96h,
    baseline.forecast_hourly_et0_fao_evapotranspiration_lead_168h,
    baseline.forecast_hourly_rain_lead_1h,
    baseline.forecast_hourly_rain_lead_2h,
    baseline.forecast_hourly_rain_lead_4h,
    baseline.forecast_hourly_rain_lead_8h,
    baseline.forecast_hourly_rain_lead_16h,
    baseline.forecast_hourly_rain_lead_32h,
    baseline.forecast_hourly_rain_lead_64h,
    baseline.forecast_hourly_rain_lead_96h,
    baseline.forecast_hourly_rain_lead_168h,
    baseline.forecast_hourly_snowfall_lead_1h,
    baseline.forecast_hourly_snowfall_lead_2h,
    baseline.forecast_hourly_snowfall_lead_4h,
    baseline.forecast_hourly_snowfall_lead_8h,
    baseline.forecast_hourly_snowfall_lead_16h,
    baseline.forecast_hourly_snowfall_lead_32h,
    baseline.forecast_hourly_snowfall_lead_64h,
    baseline.forecast_hourly_snowfall_lead_96h,
    baseline.forecast_hourly_snowfall_lead_168h,
    baseline.forecast_hourly_snow_depth_lead_1h,
    baseline.forecast_hourly_snow_depth_lead_2h,
    baseline.forecast_hourly_snow_depth_lead_4h,
    baseline.forecast_hourly_snow_depth_lead_8h,
    baseline.forecast_hourly_snow_depth_lead_16h,
    baseline.forecast_hourly_snow_depth_lead_32h,
    baseline.forecast_hourly_snow_depth_lead_64h,
    baseline.forecast_hourly_snow_depth_lead_96h,
    baseline.forecast_hourly_snow_depth_lead_168h,
    baseline.forecast_hourly_dew_point_2m_lead_1h,
    baseline.forecast_hourly_dew_point_2m_lead_2h,
    baseline.forecast_hourly_dew_point_2m_lead_4h,
    baseline.forecast_hourly_dew_point_2m_lead_8h,
    baseline.forecast_hourly_dew_point_2m_lead_16h,
    baseline.forecast_hourly_dew_point_2m_lead_32h,
    baseline.forecast_hourly_dew_point_2m_lead_64h,
    baseline.forecast_hourly_dew_point_2m_lead_96h,
    baseline.forecast_hourly_dew_point_2m_lead_168h,
    baseline.forecast_hourly_relative_humidity_2m_lead_1h,
    baseline.forecast_hourly_relative_humidity_2m_lead_2h,
    baseline.forecast_hourly_relative_humidity_2m_lead_4h,
    baseline.forecast_hourly_relative_humidity_2m_lead_8h,
    baseline.forecast_hourly_relative_humidity_2m_lead_16h,
    baseline.forecast_hourly_relative_humidity_2m_lead_32h,
    baseline.forecast_hourly_relative_humidity_2m_lead_64h,
    baseline.forecast_hourly_relative_humidity_2m_lead_96h,
    baseline.forecast_hourly_relative_humidity_2m_lead_168h,
    baseline.forecast_hourly_weather_code_lead_1h,
    baseline.forecast_hourly_weather_code_lead_2h,
    baseline.forecast_hourly_weather_code_lead_4h,
    baseline.forecast_hourly_weather_code_lead_8h,
    baseline.forecast_hourly_weather_code_lead_16h,
    baseline.forecast_hourly_weather_code_lead_32h,
    baseline.forecast_hourly_weather_code_lead_64h,
    baseline.forecast_hourly_weather_code_lead_96h,
    baseline.forecast_hourly_weather_code_lead_168h,
    baseline.forecast_hourly_cloud_cover_lead_1h,
    baseline.forecast_hourly_cloud_cover_lead_2h,
    baseline.forecast_hourly_cloud_cover_lead_4h,
    baseline.forecast_hourly_cloud_cover_lead_8h,
    baseline.forecast_hourly_cloud_cover_lead_16h,
    baseline.forecast_hourly_cloud_cover_lead_32h,
    baseline.forecast_hourly_cloud_cover_lead_64h,
    baseline.forecast_hourly_cloud_cover_lead_96h,
    baseline.forecast_hourly_cloud_cover_lead_168h,
    baseline.forecast_hourly_wind_speed_10m_lead_1h,
    baseline.forecast_hourly_wind_speed_10m_lead_2h,
    baseline.forecast_hourly_wind_speed_10m_lead_4h,
    baseline.forecast_hourly_wind_speed_10m_lead_8h,
    baseline.forecast_hourly_wind_speed_10m_lead_16h,
    baseline.forecast_hourly_wind_speed_10m_lead_32h,
    baseline.forecast_hourly_wind_speed_10m_lead_64h,
    baseline.forecast_hourly_wind_speed_10m_lead_96h,
    baseline.forecast_hourly_wind_speed_10m_lead_168h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_1h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_2h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_4h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_8h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_16h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_32h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_64h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_96h,
    baseline.forecast_hourly_soil_temperature_0_to_7cm_lead_168h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_1h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_2h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_4h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_8h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_16h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_32h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_64h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_96h,
    baseline.forecast_hourly_soil_moisture_0_to_7cm_lead_168h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_1h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_2h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_4h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_8h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_16h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_32h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_64h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_96h,
    baseline.forecast_hourly_soil_moisture_7_to_28cm_lead_168h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_1h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_2h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_4h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_8h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_16h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_32h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_64h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_96h,
    baseline.forecast_hourly_soil_temperature_7_to_28cm_lead_168h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_1h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_2h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_4h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_8h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_16h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_32h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_64h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_96h,
    baseline.forecast_hourly_soil_moisture_28_to_100cm_lead_168h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_1h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_2h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_4h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_8h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_16h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_32h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_64h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_96h,
    baseline.forecast_hourly_soil_moisture_100_to_255cm_lead_168h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_1h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_2h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_4h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_8h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_16h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_32h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_64h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_96h,
    baseline.forecast_hourly_soil_temperature_28_to_100cm_lead_168h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_1h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_2h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_4h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_8h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_16h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_32h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_64h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_96h,
    baseline.forecast_hourly_soil_temperature_100_to_255cm_lead_168h,
    baseline.forecast_daily_weather_code,
    baseline.forecast_daily_temperature_2m_mean,
    baseline.forecast_daily_temperature_2m_max,
    baseline.forecast_daily_temperature_2m_min,
    baseline.forecast_daily_sunshine_duration,
    baseline.forecast_daily_precipitation_sum,
    baseline.forecast_daily_rain_sum,
    baseline.forecast_daily_snowfall_sum,
    baseline.forecast_daily_shortwave_radiation_sum,
    baseline.forecast_daily_et0_fao_evapotranspiration,
    baseline.forecast_daily_wind_speed_10m_max,
    baseline.daily_weather_code,
    baseline.daily_temperature_2m_mean,
    baseline.daily_temperature_2m_max,
    baseline.daily_temperature_2m_min,
    baseline.daily_sunshine_duration,
    baseline.daily_precipitation_sum,
    baseline.daily_rain_sum,
    baseline.daily_snowfall_sum,
    baseline.daily_shortwave_radiation_sum,
    baseline.daily_et0_fao_evapotranspiration,
    baseline.daily_wind_speed_10m_max,
    baseline.actual_generation_biomass,
    baseline.actual_generation_brown_coal,
    baseline.actual_generation_coal_gas,
    baseline.actual_generation_gas,
    baseline.actual_generation_hard_coal,
    baseline.actual_generation_oil,
    baseline.actual_generation_geothermal,
    baseline.actual_generation_hydro_pumped_storage,
    baseline.actual_generation_hydro_run_of_river,
    baseline.actual_generation_hydro_reservoir,
    baseline.actual_generation_nuclear,
    baseline.actual_generation_solar,
    baseline.actual_generation_waste,
    baseline.actual_generation_wind_offshore,
    baseline.actual_generation_wind_onshore,
    baseline.actual_generation_other,
    baseline.actual_generation_other_renewable,
    baseline.day_ahead_load_total_forecast_mw,
    baseline.day_ahead_solar_generation_forecast_mw,
    baseline.day_ahead_wind_offshore_generation_forecast_mw,
    baseline.day_ahead_wind_onshore_generation_forecast_mw,
    baseline.day_ahead_residual_load_forecast_mw,
    baseline.day_ahead_residual_load_share,
    baseline.week_ahead_load_forecast_min_mw,
    baseline.week_ahead_load_forecast_max_mw,
    baseline.week_ahead_load_forecast_midpoint_mw,
    baseline.day_ahead_price_eur_mwh,
    baseline.rebap_preis,
    baseline.nrv_saldo_mw,
    baseline.step_of_day,
    baseline.day_of_week,
    baseline.day_of_year,
    baseline.week_of_year,
    baseline.month_of_year,
    baseline.quarter_of_year,
    baseline.is_weekend,
    baseline.is_winter,
    baseline.is_summer,
    baseline.hour_sin,
    baseline.hour_cos,
    baseline.dow_sin,
    baseline.dow_cos,
    baseline.doy_sin,
    baseline.doy_cos,
    baseline.month_sin,
    baseline.month_cos,
    baseline.unplanned_outage_lag_1h,
    baseline.unplanned_outage_lag_24h,
    baseline.unplanned_outage_lag_7d,
    baseline.unplanned_outage_count_prev_24h,
    baseline.unplanned_outage_count_prev_7d,
    baseline.unplanned_outage_ratio_prev_24h,
    baseline.unplanned_outage_ratio_prev_7d,
    baseline.hours_since_last_unplanned_outage_start,
    baseline.hours_since_last_unplanned_outage_end,
    baseline.has_observed_prior_unplanned_outage_start,
    baseline.has_observed_prior_unplanned_outage_end,
    baseline.unplanned_outage_starts_prev_30d,
    baseline.unplanned_outage_starts_prev_90d,
    baseline.unplanned_outage_starts_prev_365d,
    baseline.unplanned_outage_ratio_prev_30d,
    baseline.unplanned_outage_ratio_prev_90d,
    baseline.unplanned_outage_ratio_prev_365d,
    baseline.pegel_wert_lag_1h,
    baseline.pegel_wert_lag_24h,
    baseline.pegel_wert_lag_7d,
    baseline.pegel_wert_avg_prev_24h,
    baseline.pegel_wert_min_prev_24h,
    baseline.pegel_wert_max_prev_24h,
    baseline.pegel_wert_stddev_prev_24h,
    baseline.pegel_wert_avg_prev_7d,
    baseline.pegel_wert_stddev_prev_7d,
    baseline.pegel_wert_avg_next_24h,
    baseline.pegel_wert_min_next_24h,
    baseline.pegel_wert_max_next_24h,
    baseline.pegel_wert_stddev_next_24h,
    baseline.pegel_wert_avg_next_7d,
    baseline.pegel_wert_stddev_next_7d,
    baseline.pegel_wert_delta_prev_1h,
    baseline.pegel_wert_delta_prev_24h,
    baseline.pegel_wert_delta_prev_72h,
    baseline.pegel_wert_delta_next_1h,
    baseline.hourly_temperature_2m_lag_1h,
    baseline.hourly_temperature_2m_lag_24h,
    baseline.hourly_temperature_2m_lag_7d,
    baseline.hourly_temperature_2m_avg_prev_24h,
    baseline.hourly_temperature_2m_min_prev_24h,
    baseline.hourly_temperature_2m_max_prev_24h,
    baseline.hourly_temperature_2m_stddev_prev_24h,
    baseline.hourly_temperature_2m_avg_prev_7d,
    baseline.hourly_temperature_2m_stddev_prev_7d,
    baseline.hourly_temperature_2m_avg_next_24h,
    baseline.hourly_temperature_2m_min_next_24h,
    baseline.hourly_temperature_2m_max_next_24h,
    baseline.hourly_temperature_2m_stddev_next_24h,
    baseline.hourly_temperature_2m_avg_next_7d,
    baseline.hourly_temperature_2m_stddev_next_7d,
    baseline.hourly_temperature_2m_delta_prev_1h,
    baseline.hourly_temperature_2m_delta_next_1h,
    baseline.hourly_rain_lag_1h,
    baseline.hourly_rain_lag_24h,
    baseline.hourly_rain_lag_7d,
    baseline.hourly_rain_avg_prev_24h,
    baseline.hourly_rain_sum_prev_24h,
    baseline.hourly_rain_max_prev_24h,
    baseline.hourly_rain_avg_prev_7d,
    baseline.hourly_rain_sum_prev_7d,
    baseline.hourly_rain_avg_next_24h,
    baseline.hourly_rain_sum_next_24h,
    baseline.hourly_rain_max_next_24h,
    baseline.hourly_rain_avg_next_7d,
    baseline.hourly_rain_sum_next_7d,
    baseline.hourly_wind_speed_10m_lag_1h,
    baseline.hourly_wind_speed_10m_lag_24h,
    baseline.hourly_wind_speed_10m_lag_7d,
    baseline.hourly_wind_speed_10m_avg_prev_24h,
    baseline.hourly_wind_speed_10m_max_prev_24h,
    baseline.hourly_wind_speed_10m_stddev_prev_24h,
    baseline.hourly_wind_speed_10m_avg_prev_7d,
    baseline.hourly_wind_speed_10m_stddev_prev_7d,
    baseline.hourly_wind_speed_10m_avg_next_24h,
    baseline.hourly_wind_speed_10m_max_next_24h,
    baseline.hourly_wind_speed_10m_stddev_next_24h,
    baseline.hourly_wind_speed_10m_avg_next_7d,
    baseline.hourly_wind_speed_10m_stddev_next_7d,
    baseline.actual_generation_brown_coal_lag_1h,
    baseline.actual_generation_brown_coal_lag_24h,
    baseline.actual_generation_brown_coal_lag_7d,
    baseline.actual_generation_brown_coal_lead_1h,
    baseline.actual_generation_brown_coal_lead_24h,
    baseline.actual_generation_brown_coal_lead_7d,
    baseline.actual_generation_brown_coal_avg_prev_24h,
    baseline.actual_generation_brown_coal_avg_prev_7d,
    baseline.actual_generation_brown_coal_avg_next_24h,
    baseline.actual_generation_brown_coal_avg_next_7d,
    baseline.actual_generation_gas_lag_1h,
    baseline.actual_generation_gas_lag_24h,
    baseline.actual_generation_gas_lag_7d,
    baseline.actual_generation_gas_lead_1h,
    baseline.actual_generation_gas_lead_24h,
    baseline.actual_generation_gas_lead_7d,
    baseline.actual_generation_gas_avg_prev_24h,
    baseline.actual_generation_gas_avg_prev_7d,
    baseline.actual_generation_gas_avg_next_24h,
    baseline.actual_generation_gas_avg_next_7d,
    baseline.actual_generation_hard_coal_lag_1h,
    baseline.actual_generation_hard_coal_lag_24h,
    baseline.actual_generation_hard_coal_lag_7d,
    baseline.actual_generation_hard_coal_lead_1h,
    baseline.actual_generation_hard_coal_lead_24h,
    baseline.actual_generation_hard_coal_lead_7d,
    baseline.actual_generation_hard_coal_avg_prev_24h,
    baseline.actual_generation_hard_coal_avg_prev_7d,
    baseline.actual_generation_hard_coal_avg_next_24h,
    baseline.actual_generation_hard_coal_avg_next_7d,
    baseline.actual_generation_hydro_run_of_river_lag_1h,
    baseline.actual_generation_hydro_run_of_river_lag_24h,
    baseline.actual_generation_hydro_run_of_river_lag_7d,
    baseline.actual_generation_hydro_run_of_river_lead_1h,
    baseline.actual_generation_hydro_run_of_river_lead_24h,
    baseline.actual_generation_hydro_run_of_river_lead_7d,
    baseline.actual_generation_hydro_run_of_river_avg_prev_24h,
    baseline.actual_generation_hydro_run_of_river_avg_prev_7d,
    baseline.actual_generation_hydro_run_of_river_avg_next_24h,
    baseline.actual_generation_hydro_run_of_river_avg_next_7d,
    baseline.actual_generation_hydro_reservoir_lag_1h,
    baseline.actual_generation_hydro_reservoir_lag_24h,
    baseline.actual_generation_hydro_reservoir_lag_7d,
    baseline.actual_generation_hydro_reservoir_lead_1h,
    baseline.actual_generation_hydro_reservoir_lead_24h,
    baseline.actual_generation_hydro_reservoir_lead_7d,
    baseline.actual_generation_hydro_reservoir_avg_prev_24h,
    baseline.actual_generation_hydro_reservoir_avg_prev_7d,
    baseline.actual_generation_hydro_reservoir_avg_next_24h,
    baseline.actual_generation_hydro_reservoir_avg_next_7d,
    baseline.actual_generation_nuclear_lag_1h,
    baseline.actual_generation_nuclear_lag_24h,
    baseline.actual_generation_nuclear_lag_7d,
    baseline.actual_generation_nuclear_lead_1h,
    baseline.actual_generation_nuclear_lead_24h,
    baseline.actual_generation_nuclear_lead_7d,
    baseline.actual_generation_nuclear_avg_prev_24h,
    baseline.actual_generation_nuclear_avg_prev_7d,
    baseline.actual_generation_nuclear_avg_next_24h,
    baseline.actual_generation_nuclear_avg_next_7d,
    baseline.actual_generation_solar_lag_1h,
    baseline.actual_generation_solar_lag_24h,
    baseline.actual_generation_solar_lag_7d,
    baseline.actual_generation_solar_lead_1h,
    baseline.actual_generation_solar_lead_24h,
    baseline.actual_generation_solar_lead_7d,
    baseline.actual_generation_solar_avg_prev_24h,
    baseline.actual_generation_solar_avg_prev_7d,
    baseline.actual_generation_solar_avg_next_24h,
    baseline.actual_generation_solar_avg_next_7d,
    baseline.actual_generation_wind_offshore_lag_1h,
    baseline.actual_generation_wind_offshore_lag_24h,
    baseline.actual_generation_wind_offshore_lag_7d,
    baseline.actual_generation_wind_offshore_lead_1h,
    baseline.actual_generation_wind_offshore_lead_24h,
    baseline.actual_generation_wind_offshore_lead_7d,
    baseline.actual_generation_wind_offshore_avg_prev_24h,
    baseline.actual_generation_wind_offshore_avg_prev_7d,
    baseline.actual_generation_wind_offshore_avg_next_24h,
    baseline.actual_generation_wind_offshore_avg_next_7d,
    baseline.actual_generation_wind_onshore_lag_1h,
    baseline.actual_generation_wind_onshore_lag_24h,
    baseline.actual_generation_wind_onshore_lag_7d,
    baseline.actual_generation_wind_onshore_lead_1h,
    baseline.actual_generation_wind_onshore_lead_24h,
    baseline.actual_generation_wind_onshore_lead_7d,
    baseline.actual_generation_wind_onshore_avg_prev_24h,
    baseline.actual_generation_wind_onshore_avg_prev_7d,
    baseline.actual_generation_wind_onshore_avg_next_24h,
    baseline.actual_generation_wind_onshore_avg_next_7d,
    baseline.day_ahead_load_total_forecast_mw_lag_1h,
    baseline.day_ahead_load_total_forecast_mw_lag_24h,
    baseline.day_ahead_load_total_forecast_mw_lag_7d,
    baseline.day_ahead_load_total_forecast_mw_lead_1h,
    baseline.day_ahead_load_total_forecast_mw_lead_24h,
    baseline.day_ahead_load_total_forecast_mw_lead_7d,
    baseline.day_ahead_load_total_forecast_mw_avg_prev_24h,
    baseline.day_ahead_load_total_forecast_mw_stddev_prev_24h,
    baseline.day_ahead_load_total_forecast_mw_avg_prev_7d,
    baseline.day_ahead_load_total_forecast_mw_avg_next_24h,
    baseline.day_ahead_load_total_forecast_mw_stddev_next_24h,
    baseline.day_ahead_load_total_forecast_mw_avg_next_7d,
    baseline.day_ahead_residual_load_forecast_mw_lag_1h,
    baseline.day_ahead_residual_load_forecast_mw_lag_24h,
    baseline.day_ahead_residual_load_forecast_mw_lag_7d,
    baseline.day_ahead_residual_load_forecast_mw_lead_1h,
    baseline.day_ahead_residual_load_forecast_mw_lead_24h,
    baseline.day_ahead_residual_load_forecast_mw_lead_7d,
    baseline.day_ahead_residual_load_forecast_mw_avg_prev_24h,
    baseline.day_ahead_residual_load_forecast_mw_stddev_prev_24h,
    baseline.day_ahead_residual_load_forecast_mw_avg_prev_7d,
    baseline.day_ahead_residual_load_forecast_mw_avg_next_24h,
    baseline.day_ahead_residual_load_forecast_mw_stddev_next_24h,
    baseline.day_ahead_residual_load_forecast_mw_avg_next_7d,
    baseline.week_ahead_load_forecast_midpoint_mw_lag_1h,
    baseline.week_ahead_load_forecast_midpoint_mw_lag_24h,
    baseline.week_ahead_load_forecast_midpoint_mw_lag_7d,
    baseline.week_ahead_load_forecast_midpoint_mw_lead_1h,
    baseline.week_ahead_load_forecast_midpoint_mw_lead_24h,
    baseline.week_ahead_load_forecast_midpoint_mw_lead_7d,
    baseline.week_ahead_load_forecast_midpoint_mw_avg_prev_24h,
    baseline.week_ahead_load_forecast_midpoint_mw_stddev_prev_24h,
    baseline.week_ahead_load_forecast_midpoint_mw_avg_prev_7d,
    baseline.week_ahead_load_forecast_midpoint_mw_avg_next_24h,
    baseline.week_ahead_load_forecast_midpoint_mw_stddev_next_24h,
    baseline.week_ahead_load_forecast_midpoint_mw_avg_next_7d,
    baseline.day_ahead_price_eur_mwh_lag_1h,
    baseline.day_ahead_price_eur_mwh_lag_24h,
    baseline.day_ahead_price_eur_mwh_lag_7d,
    baseline.day_ahead_price_eur_mwh_lead_1h,
    baseline.day_ahead_price_eur_mwh_lead_24h,
    baseline.day_ahead_price_eur_mwh_lead_7d,
    baseline.day_ahead_price_eur_mwh_avg_prev_24h,
    baseline.day_ahead_price_eur_mwh_min_prev_24h,
    baseline.day_ahead_price_eur_mwh_max_prev_24h,
    baseline.day_ahead_price_eur_mwh_stddev_prev_24h,
    baseline.day_ahead_price_eur_mwh_avg_prev_7d,
    baseline.day_ahead_price_eur_mwh_avg_next_24h,
    baseline.day_ahead_price_eur_mwh_min_next_24h,
    baseline.day_ahead_price_eur_mwh_max_next_24h,
    baseline.day_ahead_price_eur_mwh_stddev_next_24h,
    baseline.day_ahead_price_eur_mwh_avg_next_7d,
    baseline.rebap_preis_lag_1h,
    baseline.rebap_preis_lag_24h,
    baseline.rebap_preis_lag_7d,
    baseline.rebap_preis_lead_1h,
    baseline.rebap_preis_lead_24h,
    baseline.rebap_preis_lead_7d,
    baseline.rebap_preis_avg_prev_24h,
    baseline.rebap_preis_stddev_prev_24h,
    baseline.rebap_preis_avg_next_24h,
    baseline.rebap_preis_stddev_next_24h,
    baseline.nrv_saldo_mw_lag_1h,
    baseline.nrv_saldo_mw_lag_24h,
    baseline.nrv_saldo_mw_lag_7d,
    baseline.nrv_saldo_mw_lead_1h,
    baseline.nrv_saldo_mw_lead_24h,
    baseline.nrv_saldo_mw_lead_7d,
    baseline.nrv_saldo_mw_avg_prev_24h,
    baseline.nrv_saldo_mw_stddev_prev_24h,
    baseline.nrv_saldo_mw_avg_next_24h,
    baseline.nrv_saldo_mw_stddev_next_24h,
    baseline.pegel_wert_lead_1h,
    baseline.pegel_wert_lead_2h,
    baseline.pegel_wert_lead_4h,
    baseline.pegel_wert_lead_8h,
    baseline.pegel_wert_lead_16h,
    baseline.pegel_wert_lead_32h,
    baseline.pegel_wert_lead_64h,
    baseline.pegel_wert_lead_96h,
    baseline.pegel_wert_lead_168h,
    baseline.hourly_temperature_2m_lead_1h,
    baseline.hourly_temperature_2m_lead_2h,
    baseline.hourly_temperature_2m_lead_4h,
    baseline.hourly_temperature_2m_lead_8h,
    baseline.hourly_temperature_2m_lead_16h,
    baseline.hourly_temperature_2m_lead_32h,
    baseline.hourly_temperature_2m_lead_64h,
    baseline.hourly_temperature_2m_lead_96h,
    baseline.hourly_temperature_2m_lead_168h,
    baseline.hourly_et0_fao_evapotranspiration_lead_1h,
    baseline.hourly_et0_fao_evapotranspiration_lead_2h,
    baseline.hourly_et0_fao_evapotranspiration_lead_4h,
    baseline.hourly_et0_fao_evapotranspiration_lead_8h,
    baseline.hourly_et0_fao_evapotranspiration_lead_16h,
    baseline.hourly_et0_fao_evapotranspiration_lead_32h,
    baseline.hourly_et0_fao_evapotranspiration_lead_64h,
    baseline.hourly_et0_fao_evapotranspiration_lead_96h,
    baseline.hourly_et0_fao_evapotranspiration_lead_168h,
    baseline.hourly_rain_lead_1h,
    baseline.hourly_rain_lead_2h,
    baseline.hourly_rain_lead_4h,
    baseline.hourly_rain_lead_8h,
    baseline.hourly_rain_lead_16h,
    baseline.hourly_rain_lead_32h,
    baseline.hourly_rain_lead_64h,
    baseline.hourly_rain_lead_96h,
    baseline.hourly_rain_lead_168h,
    baseline.hourly_snowfall_lead_1h,
    baseline.hourly_snowfall_lead_2h,
    baseline.hourly_snowfall_lead_4h,
    baseline.hourly_snowfall_lead_8h,
    baseline.hourly_snowfall_lead_16h,
    baseline.hourly_snowfall_lead_32h,
    baseline.hourly_snowfall_lead_64h,
    baseline.hourly_snowfall_lead_96h,
    baseline.hourly_snowfall_lead_168h,
    baseline.hourly_snow_depth_lead_1h,
    baseline.hourly_snow_depth_lead_2h,
    baseline.hourly_snow_depth_lead_4h,
    baseline.hourly_snow_depth_lead_8h,
    baseline.hourly_snow_depth_lead_16h,
    baseline.hourly_snow_depth_lead_32h,
    baseline.hourly_snow_depth_lead_64h,
    baseline.hourly_snow_depth_lead_96h,
    baseline.hourly_snow_depth_lead_168h,
    baseline.hourly_dew_point_2m_lead_1h,
    baseline.hourly_dew_point_2m_lead_2h,
    baseline.hourly_dew_point_2m_lead_4h,
    baseline.hourly_dew_point_2m_lead_8h,
    baseline.hourly_dew_point_2m_lead_16h,
    baseline.hourly_dew_point_2m_lead_32h,
    baseline.hourly_dew_point_2m_lead_64h,
    baseline.hourly_dew_point_2m_lead_96h,
    baseline.hourly_dew_point_2m_lead_168h,
    baseline.hourly_relative_humidity_2m_lead_1h,
    baseline.hourly_relative_humidity_2m_lead_2h,
    baseline.hourly_relative_humidity_2m_lead_4h,
    baseline.hourly_relative_humidity_2m_lead_8h,
    baseline.hourly_relative_humidity_2m_lead_16h,
    baseline.hourly_relative_humidity_2m_lead_32h,
    baseline.hourly_relative_humidity_2m_lead_64h,
    baseline.hourly_relative_humidity_2m_lead_96h,
    baseline.hourly_relative_humidity_2m_lead_168h,
    baseline.hourly_weather_code_lead_1h,
    baseline.hourly_weather_code_lead_2h,
    baseline.hourly_weather_code_lead_4h,
    baseline.hourly_weather_code_lead_8h,
    baseline.hourly_weather_code_lead_16h,
    baseline.hourly_weather_code_lead_32h,
    baseline.hourly_weather_code_lead_64h,
    baseline.hourly_weather_code_lead_96h,
    baseline.hourly_weather_code_lead_168h,
    baseline.hourly_cloud_cover_lead_1h,
    baseline.hourly_cloud_cover_lead_2h,
    baseline.hourly_cloud_cover_lead_4h,
    baseline.hourly_cloud_cover_lead_8h,
    baseline.hourly_cloud_cover_lead_16h,
    baseline.hourly_cloud_cover_lead_32h,
    baseline.hourly_cloud_cover_lead_64h,
    baseline.hourly_cloud_cover_lead_96h,
    baseline.hourly_cloud_cover_lead_168h,
    baseline.hourly_wind_speed_10m_lead_1h,
    baseline.hourly_wind_speed_10m_lead_2h,
    baseline.hourly_wind_speed_10m_lead_4h,
    baseline.hourly_wind_speed_10m_lead_8h,
    baseline.hourly_wind_speed_10m_lead_16h,
    baseline.hourly_wind_speed_10m_lead_32h,
    baseline.hourly_wind_speed_10m_lead_64h,
    baseline.hourly_wind_speed_10m_lead_96h,
    baseline.hourly_wind_speed_10m_lead_168h,
    baseline.hourly_soil_temperature_0_to_7cm_lead_1h,
    baseline.hourly_soil_temperature_0_to_7cm_lead_2h,
    baseline.hourly_soil_temperature_0_to_7cm_lead_4h,
    baseline.hourly_soil_temperature_0_to_7cm_lead_8h,
    baseline.hourly_soil_temperature_0_to_7cm_lead_16h,
    baseline.hourly_soil_temperature_0_to_7cm_lead_32h,
    baseline.hourly_soil_temperature_0_to_7cm_lead_64h,
    baseline.hourly_soil_temperature_0_to_7cm_lead_96h,
    baseline.hourly_soil_temperature_0_to_7cm_lead_168h,
    baseline.hourly_soil_moisture_0_to_7cm_lead_1h,
    baseline.hourly_soil_moisture_0_to_7cm_lead_2h,
    baseline.hourly_soil_moisture_0_to_7cm_lead_4h,
    baseline.hourly_soil_moisture_0_to_7cm_lead_8h,
    baseline.hourly_soil_moisture_0_to_7cm_lead_16h,
    baseline.hourly_soil_moisture_0_to_7cm_lead_32h,
    baseline.hourly_soil_moisture_0_to_7cm_lead_64h,
    baseline.hourly_soil_moisture_0_to_7cm_lead_96h,
    baseline.hourly_soil_moisture_0_to_7cm_lead_168h,
    baseline.hourly_soil_moisture_7_to_28cm_lead_1h,
    baseline.hourly_soil_moisture_7_to_28cm_lead_2h,
    baseline.hourly_soil_moisture_7_to_28cm_lead_4h,
    baseline.hourly_soil_moisture_7_to_28cm_lead_8h,
    baseline.hourly_soil_moisture_7_to_28cm_lead_16h,
    baseline.hourly_soil_moisture_7_to_28cm_lead_32h,
    baseline.hourly_soil_moisture_7_to_28cm_lead_64h,
    baseline.hourly_soil_moisture_7_to_28cm_lead_96h,
    baseline.hourly_soil_moisture_7_to_28cm_lead_168h,
    baseline.hourly_soil_temperature_7_to_28cm_lead_1h,
    baseline.hourly_soil_temperature_7_to_28cm_lead_2h,
    baseline.hourly_soil_temperature_7_to_28cm_lead_4h,
    baseline.hourly_soil_temperature_7_to_28cm_lead_8h,
    baseline.hourly_soil_temperature_7_to_28cm_lead_16h,
    baseline.hourly_soil_temperature_7_to_28cm_lead_32h,
    baseline.hourly_soil_temperature_7_to_28cm_lead_64h,
    baseline.hourly_soil_temperature_7_to_28cm_lead_96h,
    baseline.hourly_soil_temperature_7_to_28cm_lead_168h,
    baseline.hourly_soil_moisture_28_to_100cm_lead_1h,
    baseline.hourly_soil_moisture_28_to_100cm_lead_2h,
    baseline.hourly_soil_moisture_28_to_100cm_lead_4h,
    baseline.hourly_soil_moisture_28_to_100cm_lead_8h,
    baseline.hourly_soil_moisture_28_to_100cm_lead_16h,
    baseline.hourly_soil_moisture_28_to_100cm_lead_32h,
    baseline.hourly_soil_moisture_28_to_100cm_lead_64h,
    baseline.hourly_soil_moisture_28_to_100cm_lead_96h,
    baseline.hourly_soil_moisture_28_to_100cm_lead_168h,
    baseline.hourly_soil_moisture_100_to_255cm_lead_1h,
    baseline.hourly_soil_moisture_100_to_255cm_lead_2h,
    baseline.hourly_soil_moisture_100_to_255cm_lead_4h,
    baseline.hourly_soil_moisture_100_to_255cm_lead_8h,
    baseline.hourly_soil_moisture_100_to_255cm_lead_16h,
    baseline.hourly_soil_moisture_100_to_255cm_lead_32h,
    baseline.hourly_soil_moisture_100_to_255cm_lead_64h,
    baseline.hourly_soil_moisture_100_to_255cm_lead_96h,
    baseline.hourly_soil_moisture_100_to_255cm_lead_168h,
    baseline.hourly_soil_temperature_28_to_100cm_lead_1h,
    baseline.hourly_soil_temperature_28_to_100cm_lead_2h,
    baseline.hourly_soil_temperature_28_to_100cm_lead_4h,
    baseline.hourly_soil_temperature_28_to_100cm_lead_8h,
    baseline.hourly_soil_temperature_28_to_100cm_lead_16h,
    baseline.hourly_soil_temperature_28_to_100cm_lead_32h,
    baseline.hourly_soil_temperature_28_to_100cm_lead_64h,
    baseline.hourly_soil_temperature_28_to_100cm_lead_96h,
    baseline.hourly_soil_temperature_28_to_100cm_lead_168h,
    baseline.hourly_soil_temperature_100_to_255cm_lead_1h,
    baseline.hourly_soil_temperature_100_to_255cm_lead_2h,
    baseline.hourly_soil_temperature_100_to_255cm_lead_4h,
    baseline.hourly_soil_temperature_100_to_255cm_lead_8h,
    baseline.hourly_soil_temperature_100_to_255cm_lead_16h,
    baseline.hourly_soil_temperature_100_to_255cm_lead_32h,
    baseline.hourly_soil_temperature_100_to_255cm_lead_64h,
    baseline.hourly_soil_temperature_100_to_255cm_lead_96h,
    baseline.hourly_soil_temperature_100_to_255cm_lead_168h,
    baseline.new_unplanned_outage_start_next_0_1h,
    baseline.new_unplanned_outage_start_next_1_2h,
    baseline.new_unplanned_outage_start_next_2_4h,
    baseline.new_unplanned_outage_start_next_4_8h,
    baseline.new_unplanned_outage_start_next_8_16h,
    baseline.new_unplanned_outage_start_next_16_32h,
    baseline.new_unplanned_outage_start_next_32_64h,
    baseline.new_unplanned_outage_start_next_64_96h,
    baseline.new_unplanned_outage_start_next_96_168h,
    baseline.unplanned_outage_active_next_0_1h,
    baseline.unplanned_outage_active_next_1_2h,
    baseline.unplanned_outage_active_next_2_4h,
    baseline.unplanned_outage_active_next_4_8h,
    baseline.unplanned_outage_active_next_8_16h,
    baseline.unplanned_outage_active_next_16_32h,
    baseline.unplanned_outage_active_next_32_64h,
    baseline.unplanned_outage_active_next_64_96h,
    baseline.unplanned_outage_active_next_96_168h,
    smard_bridge.smard_power_plant AS resource_group_id,
    source.smard_generation_mw,
    source.smard_generation_mw_lag_1h,
    source.smard_generation_mw_lag_24h,
    source.smard_generation_mw_lag_7d,
    source.smard_generation_mw_avg_prev_24h,
    source.smard_generation_mw_avg_prev_7d,
    source.smard_generation_mw_min_prev_24h,
    source.smard_generation_mw_max_prev_24h,
    source.smard_generation_mw_stddev_prev_24h,
    source.smard_generation_mw_delta_prev_1h
   FROM ml.known_futures baseline
     JOIN analytics.timeseries_features source ON source.resource_eic = baseline.resource_eic AND source."timestamp" = baseline."timestamp"
     JOIN analytics.smard_generation_by_resource_hour smard_bridge ON smard_bridge.resource_eic = source.resource_eic AND smard_bridge."timestamp" = source."timestamp"
  WHERE source.smard_generation_available IS TRUE AND source."timestamp" >= '2016-01-01 00:00:00+01'::timestamp with time zone AND smard_bridge.smard_power_plant IS NOT NULL AND source.smard_observed_hours_prev_24h = 24 AND source.smard_observed_hours_prev_168h = 168 AND source.smard_generation_mw IS NOT NULL AND source.smard_generation_mw_lag_1h IS NOT NULL AND source.smard_generation_mw_lag_24h IS NOT NULL AND source.smard_generation_mw_lag_7d IS NOT NULL AND source.smard_generation_mw_avg_prev_24h IS NOT NULL AND source.smard_generation_mw_avg_prev_7d IS NOT NULL AND source.smard_generation_mw_min_prev_24h IS NOT NULL AND source.smard_generation_mw_max_prev_24h IS NOT NULL AND source.smard_generation_mw_stddev_prev_24h IS NOT NULL AND source.smard_generation_mw_delta_prev_1h IS NOT NULL;
```

<a id="open_meteo-forecast_error"></a>

## open_meteo.forecast_error

- Type: `MATERIALIZED VIEW`
- Columns: `96`
- Rows: `3366144`

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `date` | `date` |  |
| 3 | `resource_eic` | `character varying(50)` |  |
| 4 | `real_hourly_temperature_2m` | `double precision` |  |
| 5 | `real_hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 6 | `real_hourly_rain` | `double precision` |  |
| 7 | `real_hourly_snowfall` | `double precision` |  |
| 8 | `real_hourly_snow_depth` | `double precision` |  |
| 9 | `real_hourly_dew_point_2m` | `double precision` |  |
| 10 | `real_hourly_relative_humidity_2m` | `double precision` |  |
| 11 | `real_hourly_weather_code` | `integer` |  |
| 12 | `real_hourly_cloud_cover` | `double precision` |  |
| 13 | `real_hourly_wind_speed_10m` | `double precision` |  |
| 14 | `real_hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 15 | `real_hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 16 | `real_hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 17 | `real_hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 18 | `real_hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 19 | `real_hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 20 | `real_hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 21 | `real_hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 22 | `real_daily_weather_code` | `integer` |  |
| 23 | `real_daily_temperature_2m_mean` | `double precision` |  |
| 24 | `real_daily_temperature_2m_max` | `double precision` |  |
| 25 | `real_daily_temperature_2m_min` | `double precision` |  |
| 26 | `real_daily_sunshine_duration` | `double precision` |  |
| 27 | `real_daily_sunrise` | `bigint` |  |
| 28 | `real_daily_sunset` | `bigint` |  |
| 29 | `real_daily_precipitation_sum` | `double precision` |  |
| 30 | `real_daily_rain_sum` | `double precision` |  |
| 31 | `real_daily_snowfall_sum` | `double precision` |  |
| 32 | `real_daily_shortwave_radiation_sum` | `double precision` |  |
| 33 | `real_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 34 | `real_daily_wind_speed_10m_max` | `double precision` |  |
| 35 | `forecast_hourly_temperature_2m` | `double precision` |  |
| 36 | `forecast_hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 37 | `forecast_hourly_rain` | `double precision` |  |
| 38 | `forecast_hourly_snowfall` | `double precision` |  |
| 39 | `forecast_hourly_snow_depth` | `double precision` |  |
| 40 | `forecast_hourly_dew_point_2m` | `double precision` |  |
| 41 | `forecast_hourly_relative_humidity_2m` | `double precision` |  |
| 42 | `forecast_hourly_weather_code` | `integer` |  |
| 43 | `forecast_hourly_cloud_cover` | `double precision` |  |
| 44 | `forecast_hourly_wind_speed_10m` | `double precision` |  |
| 45 | `forecast_hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 46 | `forecast_hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 47 | `forecast_hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 48 | `forecast_hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 49 | `forecast_hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 50 | `forecast_hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 51 | `forecast_hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 52 | `forecast_hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 53 | `forecast_daily_weather_code` | `integer` |  |
| 54 | `forecast_daily_temperature_2m_mean` | `double precision` |  |
| 55 | `forecast_daily_temperature_2m_max` | `double precision` |  |
| 56 | `forecast_daily_temperature_2m_min` | `double precision` |  |
| 57 | `forecast_daily_sunshine_duration` | `double precision` |  |
| 58 | `forecast_daily_sunrise` | `bigint` |  |
| 59 | `forecast_daily_sunset` | `bigint` |  |
| 60 | `forecast_daily_precipitation_sum` | `double precision` |  |
| 61 | `forecast_daily_rain_sum` | `double precision` |  |
| 62 | `forecast_daily_snowfall_sum` | `double precision` |  |
| 63 | `forecast_daily_shortwave_radiation_sum` | `double precision` |  |
| 64 | `forecast_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 65 | `forecast_daily_wind_speed_10m_max` | `double precision` |  |
| 66 | `hourly_temperature_2m_error` | `double precision` |  |
| 67 | `hourly_et0_fao_evapotranspiration_error` | `double precision` |  |
| 68 | `hourly_rain_error` | `double precision` |  |
| 69 | `hourly_snowfall_error` | `double precision` |  |
| 70 | `hourly_snow_depth_error` | `double precision` |  |
| 71 | `hourly_dew_point_2m_error` | `double precision` |  |
| 72 | `hourly_relative_humidity_2m_error` | `double precision` |  |
| 73 | `hourly_weather_code_error` | `double precision` |  |
| 74 | `hourly_cloud_cover_error` | `double precision` |  |
| 75 | `hourly_wind_speed_10m_error` | `double precision` |  |
| 76 | `hourly_soil_temperature_0_to_7cm_error` | `double precision` |  |
| 77 | `hourly_soil_moisture_0_to_7cm_error` | `double precision` |  |
| 78 | `hourly_soil_moisture_7_to_28cm_error` | `double precision` |  |
| 79 | `hourly_soil_temperature_7_to_28cm_error` | `double precision` |  |
| 80 | `hourly_soil_moisture_28_to_100cm_error` | `double precision` |  |
| 81 | `hourly_soil_moisture_100_to_255cm_error` | `double precision` |  |
| 82 | `hourly_soil_temperature_28_to_100cm_error` | `double precision` |  |
| 83 | `hourly_soil_temperature_100_to_255cm_error` | `double precision` |  |
| 84 | `daily_weather_code_error` | `double precision` |  |
| 85 | `daily_temperature_2m_mean_error` | `double precision` |  |
| 86 | `daily_temperature_2m_max_error` | `double precision` |  |
| 87 | `daily_temperature_2m_min_error` | `double precision` |  |
| 88 | `daily_sunshine_duration_error` | `double precision` |  |
| 89 | `daily_sunrise_error` | `double precision` |  |
| 90 | `daily_sunset_error` | `double precision` |  |
| 91 | `daily_precipitation_sum_error` | `double precision` |  |
| 92 | `daily_rain_sum_error` | `double precision` |  |
| 93 | `daily_snowfall_sum_error` | `double precision` |  |
| 94 | `daily_shortwave_radiation_sum_error` | `double precision` |  |
| 95 | `daily_et0_fao_evapotranspiration_error` | `double precision` |  |
| 96 | `daily_wind_speed_10m_max_error` | `double precision` |  |

### Definition

```sql
SELECT h."timestamp",
    h.date,
    h.resource_eic,
    h.hourly_temperature_2m AS real_hourly_temperature_2m,
    h.hourly_et0_fao_evapotranspiration AS real_hourly_et0_fao_evapotranspiration,
    h.hourly_rain AS real_hourly_rain,
    h.hourly_snowfall AS real_hourly_snowfall,
    h.hourly_snow_depth AS real_hourly_snow_depth,
    h.hourly_dew_point_2m AS real_hourly_dew_point_2m,
    h.hourly_relative_humidity_2m AS real_hourly_relative_humidity_2m,
    h.hourly_weather_code AS real_hourly_weather_code,
    h.hourly_cloud_cover AS real_hourly_cloud_cover,
    h.hourly_wind_speed_10m AS real_hourly_wind_speed_10m,
    h.hourly_soil_temperature_0_to_7cm AS real_hourly_soil_temperature_0_to_7cm,
    h.hourly_soil_moisture_0_to_7cm AS real_hourly_soil_moisture_0_to_7cm,
    h.hourly_soil_moisture_7_to_28cm AS real_hourly_soil_moisture_7_to_28cm,
    h.hourly_soil_temperature_7_to_28cm AS real_hourly_soil_temperature_7_to_28cm,
    h.hourly_soil_moisture_28_to_100cm AS real_hourly_soil_moisture_28_to_100cm,
    h.hourly_soil_moisture_100_to_255cm AS real_hourly_soil_moisture_100_to_255cm,
    h.hourly_soil_temperature_28_to_100cm AS real_hourly_soil_temperature_28_to_100cm,
    h.hourly_soil_temperature_100_to_255cm AS real_hourly_soil_temperature_100_to_255cm,
    h.daily_weather_code AS real_daily_weather_code,
    h.daily_temperature_2m_mean AS real_daily_temperature_2m_mean,
    h.daily_temperature_2m_max AS real_daily_temperature_2m_max,
    h.daily_temperature_2m_min AS real_daily_temperature_2m_min,
    h.daily_sunshine_duration AS real_daily_sunshine_duration,
    h.daily_sunrise AS real_daily_sunrise,
    h.daily_sunset AS real_daily_sunset,
    h.daily_precipitation_sum AS real_daily_precipitation_sum,
    h.daily_rain_sum AS real_daily_rain_sum,
    h.daily_snowfall_sum AS real_daily_snowfall_sum,
    h.daily_shortwave_radiation_sum AS real_daily_shortwave_radiation_sum,
    h.daily_et0_fao_evapotranspiration AS real_daily_et0_fao_evapotranspiration,
    h.daily_wind_speed_10m_max AS real_daily_wind_speed_10m_max,
    f.hourly_temperature_2m AS forecast_hourly_temperature_2m,
    f.hourly_et0_fao_evapotranspiration AS forecast_hourly_et0_fao_evapotranspiration,
    f.hourly_rain AS forecast_hourly_rain,
    f.hourly_snowfall AS forecast_hourly_snowfall,
    f.hourly_snow_depth AS forecast_hourly_snow_depth,
    f.hourly_dew_point_2m AS forecast_hourly_dew_point_2m,
    f.hourly_relative_humidity_2m AS forecast_hourly_relative_humidity_2m,
    f.hourly_weather_code AS forecast_hourly_weather_code,
    f.hourly_cloud_cover AS forecast_hourly_cloud_cover,
    f.hourly_wind_speed_10m AS forecast_hourly_wind_speed_10m,
    f.hourly_soil_temperature_0_to_7cm AS forecast_hourly_soil_temperature_0_to_7cm,
    f.hourly_soil_moisture_0_to_7cm AS forecast_hourly_soil_moisture_0_to_7cm,
    f.hourly_soil_moisture_7_to_28cm AS forecast_hourly_soil_moisture_7_to_28cm,
    f.hourly_soil_temperature_7_to_28cm AS forecast_hourly_soil_temperature_7_to_28cm,
    f.hourly_soil_moisture_28_to_100cm AS forecast_hourly_soil_moisture_28_to_100cm,
    f.hourly_soil_moisture_100_to_255cm AS forecast_hourly_soil_moisture_100_to_255cm,
    f.hourly_soil_temperature_28_to_100cm AS forecast_hourly_soil_temperature_28_to_100cm,
    f.hourly_soil_temperature_100_to_255cm AS forecast_hourly_soil_temperature_100_to_255cm,
    f.daily_weather_code AS forecast_daily_weather_code,
    f.daily_temperature_2m_mean AS forecast_daily_temperature_2m_mean,
    f.daily_temperature_2m_max AS forecast_daily_temperature_2m_max,
    f.daily_temperature_2m_min AS forecast_daily_temperature_2m_min,
    f.daily_sunshine_duration AS forecast_daily_sunshine_duration,
    f.daily_sunrise AS forecast_daily_sunrise,
    f.daily_sunset AS forecast_daily_sunset,
    f.daily_precipitation_sum AS forecast_daily_precipitation_sum,
    f.daily_rain_sum AS forecast_daily_rain_sum,
    f.daily_snowfall_sum AS forecast_daily_snowfall_sum,
    f.daily_shortwave_radiation_sum AS forecast_daily_shortwave_radiation_sum,
    f.daily_et0_fao_evapotranspiration AS forecast_daily_et0_fao_evapotranspiration,
    f.daily_wind_speed_10m_max AS forecast_daily_wind_speed_10m_max,
    h.hourly_temperature_2m - f.hourly_temperature_2m AS hourly_temperature_2m_error,
    h.hourly_et0_fao_evapotranspiration - f.hourly_et0_fao_evapotranspiration AS hourly_et0_fao_evapotranspiration_error,
    h.hourly_rain - f.hourly_rain AS hourly_rain_error,
    h.hourly_snowfall - f.hourly_snowfall AS hourly_snowfall_error,
    h.hourly_snow_depth - f.hourly_snow_depth AS hourly_snow_depth_error,
    h.hourly_dew_point_2m - f.hourly_dew_point_2m AS hourly_dew_point_2m_error,
    h.hourly_relative_humidity_2m - f.hourly_relative_humidity_2m AS hourly_relative_humidity_2m_error,
    h.hourly_weather_code::double precision - f.hourly_weather_code::double precision AS hourly_weather_code_error,
    h.hourly_cloud_cover - f.hourly_cloud_cover AS hourly_cloud_cover_error,
    h.hourly_wind_speed_10m - f.hourly_wind_speed_10m AS hourly_wind_speed_10m_error,
    h.hourly_soil_temperature_0_to_7cm - f.hourly_soil_temperature_0_to_7cm AS hourly_soil_temperature_0_to_7cm_error,
    h.hourly_soil_moisture_0_to_7cm - f.hourly_soil_moisture_0_to_7cm AS hourly_soil_moisture_0_to_7cm_error,
    h.hourly_soil_moisture_7_to_28cm - f.hourly_soil_moisture_7_to_28cm AS hourly_soil_moisture_7_to_28cm_error,
    h.hourly_soil_temperature_7_to_28cm - f.hourly_soil_temperature_7_to_28cm AS hourly_soil_temperature_7_to_28cm_error,
    h.hourly_soil_moisture_28_to_100cm - f.hourly_soil_moisture_28_to_100cm AS hourly_soil_moisture_28_to_100cm_error,
    h.hourly_soil_moisture_100_to_255cm - f.hourly_soil_moisture_100_to_255cm AS hourly_soil_moisture_100_to_255cm_error,
    h.hourly_soil_temperature_28_to_100cm - f.hourly_soil_temperature_28_to_100cm AS hourly_soil_temperature_28_to_100cm_error,
    h.hourly_soil_temperature_100_to_255cm - f.hourly_soil_temperature_100_to_255cm AS hourly_soil_temperature_100_to_255cm_error,
    h.daily_weather_code::double precision - f.daily_weather_code::double precision AS daily_weather_code_error,
    h.daily_temperature_2m_mean - f.daily_temperature_2m_mean AS daily_temperature_2m_mean_error,
    h.daily_temperature_2m_max - f.daily_temperature_2m_max AS daily_temperature_2m_max_error,
    h.daily_temperature_2m_min - f.daily_temperature_2m_min AS daily_temperature_2m_min_error,
    h.daily_sunshine_duration - f.daily_sunshine_duration AS daily_sunshine_duration_error,
    h.daily_sunrise::double precision - f.daily_sunrise::double precision AS daily_sunrise_error,
    h.daily_sunset::double precision - f.daily_sunset::double precision AS daily_sunset_error,
    h.daily_precipitation_sum - f.daily_precipitation_sum AS daily_precipitation_sum_error,
    h.daily_rain_sum - f.daily_rain_sum AS daily_rain_sum_error,
    h.daily_snowfall_sum - f.daily_snowfall_sum AS daily_snowfall_sum_error,
    h.daily_shortwave_radiation_sum - f.daily_shortwave_radiation_sum AS daily_shortwave_radiation_sum_error,
    h.daily_et0_fao_evapotranspiration - f.daily_et0_fao_evapotranspiration AS daily_et0_fao_evapotranspiration_error,
    h.daily_wind_speed_10m_max - f.daily_wind_speed_10m_max AS daily_wind_speed_10m_max_error
   FROM open_meteo.historical_weather h
     JOIN open_meteo.historical_weather_forecast f ON h."timestamp" = f."timestamp" AND h.resource_eic::text = f.resource_eic::text;
```

<a id="open_meteo-forecast_error_features"></a>

## open_meteo.forecast_error_features

- Type: `MATERIALIZED VIEW`
- Columns: `456`
- Rows: `3366144`

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `date` | `date` |  |
| 3 | `resource_eic` | `character varying(50)` |  |
| 4 | `real_hourly_temperature_2m` | `double precision` |  |
| 5 | `real_hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 6 | `real_hourly_rain` | `double precision` |  |
| 7 | `real_hourly_snowfall` | `double precision` |  |
| 8 | `real_hourly_snow_depth` | `double precision` |  |
| 9 | `real_hourly_dew_point_2m` | `double precision` |  |
| 10 | `real_hourly_relative_humidity_2m` | `double precision` |  |
| 11 | `real_hourly_weather_code` | `integer` |  |
| 12 | `real_hourly_cloud_cover` | `double precision` |  |
| 13 | `real_hourly_wind_speed_10m` | `double precision` |  |
| 14 | `real_hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 15 | `real_hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 16 | `real_hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 17 | `real_hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 18 | `real_hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 19 | `real_hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 20 | `real_hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 21 | `real_hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 22 | `real_daily_weather_code` | `integer` |  |
| 23 | `real_daily_temperature_2m_mean` | `double precision` |  |
| 24 | `real_daily_temperature_2m_max` | `double precision` |  |
| 25 | `real_daily_temperature_2m_min` | `double precision` |  |
| 26 | `real_daily_sunshine_duration` | `double precision` |  |
| 27 | `real_daily_sunrise` | `bigint` |  |
| 28 | `real_daily_sunset` | `bigint` |  |
| 29 | `real_daily_precipitation_sum` | `double precision` |  |
| 30 | `real_daily_rain_sum` | `double precision` |  |
| 31 | `real_daily_snowfall_sum` | `double precision` |  |
| 32 | `real_daily_shortwave_radiation_sum` | `double precision` |  |
| 33 | `real_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 34 | `real_daily_wind_speed_10m_max` | `double precision` |  |
| 35 | `forecast_hourly_temperature_2m` | `double precision` |  |
| 36 | `forecast_hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 37 | `forecast_hourly_rain` | `double precision` |  |
| 38 | `forecast_hourly_snowfall` | `double precision` |  |
| 39 | `forecast_hourly_snow_depth` | `double precision` |  |
| 40 | `forecast_hourly_dew_point_2m` | `double precision` |  |
| 41 | `forecast_hourly_relative_humidity_2m` | `double precision` |  |
| 42 | `forecast_hourly_weather_code` | `integer` |  |
| 43 | `forecast_hourly_cloud_cover` | `double precision` |  |
| 44 | `forecast_hourly_wind_speed_10m` | `double precision` |  |
| 45 | `forecast_hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 46 | `forecast_hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 47 | `forecast_hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 48 | `forecast_hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 49 | `forecast_hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 50 | `forecast_hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 51 | `forecast_hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 52 | `forecast_hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 53 | `forecast_daily_weather_code` | `integer` |  |
| 54 | `forecast_daily_temperature_2m_mean` | `double precision` |  |
| 55 | `forecast_daily_temperature_2m_max` | `double precision` |  |
| 56 | `forecast_daily_temperature_2m_min` | `double precision` |  |
| 57 | `forecast_daily_sunshine_duration` | `double precision` |  |
| 58 | `forecast_daily_sunrise` | `bigint` |  |
| 59 | `forecast_daily_sunset` | `bigint` |  |
| 60 | `forecast_daily_precipitation_sum` | `double precision` |  |
| 61 | `forecast_daily_rain_sum` | `double precision` |  |
| 62 | `forecast_daily_snowfall_sum` | `double precision` |  |
| 63 | `forecast_daily_shortwave_radiation_sum` | `double precision` |  |
| 64 | `forecast_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 65 | `forecast_daily_wind_speed_10m_max` | `double precision` |  |
| 66 | `hourly_temperature_2m_error` | `double precision` |  |
| 67 | `hourly_et0_fao_evapotranspiration_error` | `double precision` |  |
| 68 | `hourly_rain_error` | `double precision` |  |
| 69 | `hourly_snowfall_error` | `double precision` |  |
| 70 | `hourly_snow_depth_error` | `double precision` |  |
| 71 | `hourly_dew_point_2m_error` | `double precision` |  |
| 72 | `hourly_relative_humidity_2m_error` | `double precision` |  |
| 73 | `hourly_weather_code_error` | `double precision` |  |
| 74 | `hourly_cloud_cover_error` | `double precision` |  |
| 75 | `hourly_wind_speed_10m_error` | `double precision` |  |
| 76 | `hourly_soil_temperature_0_to_7cm_error` | `double precision` |  |
| 77 | `hourly_soil_moisture_0_to_7cm_error` | `double precision` |  |
| 78 | `hourly_soil_moisture_7_to_28cm_error` | `double precision` |  |
| 79 | `hourly_soil_temperature_7_to_28cm_error` | `double precision` |  |
| 80 | `hourly_soil_moisture_28_to_100cm_error` | `double precision` |  |
| 81 | `hourly_soil_moisture_100_to_255cm_error` | `double precision` |  |
| 82 | `hourly_soil_temperature_28_to_100cm_error` | `double precision` |  |
| 83 | `hourly_soil_temperature_100_to_255cm_error` | `double precision` |  |
| 84 | `daily_weather_code_error` | `double precision` |  |
| 85 | `daily_temperature_2m_mean_error` | `double precision` |  |
| 86 | `daily_temperature_2m_max_error` | `double precision` |  |
| 87 | `daily_temperature_2m_min_error` | `double precision` |  |
| 88 | `daily_sunshine_duration_error` | `double precision` |  |
| 89 | `daily_sunrise_error` | `double precision` |  |
| 90 | `daily_sunset_error` | `double precision` |  |
| 91 | `daily_precipitation_sum_error` | `double precision` |  |
| 92 | `daily_rain_sum_error` | `double precision` |  |
| 93 | `daily_snowfall_sum_error` | `double precision` |  |
| 94 | `daily_shortwave_radiation_sum_error` | `double precision` |  |
| 95 | `daily_et0_fao_evapotranspiration_error` | `double precision` |  |
| 96 | `daily_wind_speed_10m_max_error` | `double precision` |  |
| 97 | `hour` | `integer` |  |
| 98 | `day_of_year` | `integer` |  |
| 99 | `month` | `integer` |  |
| 100 | `hour_sin` | `double precision` |  |
| 101 | `hour_cos` | `double precision` |  |
| 102 | `doy_sin` | `double precision` |  |
| 103 | `doy_cos` | `double precision` |  |
| 104 | `month_sin` | `double precision` |  |
| 105 | `month_cos` | `double precision` |  |
| 106 | `real_hourly_temperature_2m_lag_1h` | `double precision` |  |
| 107 | `real_hourly_temperature_2m_lag_3h` | `double precision` |  |
| 108 | `real_hourly_temperature_2m_lag_6h` | `double precision` |  |
| 109 | `real_hourly_temperature_2m_lag_24h` | `double precision` |  |
| 110 | `real_hourly_temperature_2m_delta_1h` | `double precision` |  |
| 111 | `real_hourly_temperature_2m_delta_24h` | `double precision` |  |
| 112 | `real_hourly_temperature_2m_avg_24h` | `double precision` |  |
| 113 | `real_hourly_temperature_2m_avg_7d` | `double precision` |  |
| 114 | `real_hourly_temperature_2m_avg_14d` | `double precision` |  |
| 115 | `real_hourly_temperature_2m_min_24h` | `double precision` |  |
| 116 | `real_hourly_temperature_2m_max_24h` | `double precision` |  |
| 117 | `real_hourly_temperature_2m_range_24h` | `double precision` |  |
| 118 | `real_hourly_temperature_2m_std_24h` | `double precision` |  |
| 119 | `real_hourly_et0_fao_evapotranspiration_lag_1h` | `double precision` |  |
| 120 | `real_hourly_et0_fao_evapotranspiration_lag_3h` | `double precision` |  |
| 121 | `real_hourly_et0_fao_evapotranspiration_lag_6h` | `double precision` |  |
| 122 | `real_hourly_et0_fao_evapotranspiration_lag_24h` | `double precision` |  |
| 123 | `real_hourly_et0_fao_evapotranspiration_delta_1h` | `double precision` |  |
| 124 | `real_hourly_et0_fao_evapotranspiration_delta_24h` | `double precision` |  |
| 125 | `real_hourly_et0_fao_evapotranspiration_avg_24h` | `double precision` |  |
| 126 | `real_hourly_et0_fao_evapotranspiration_avg_7d` | `double precision` |  |
| 127 | `real_hourly_et0_fao_evapotranspiration_avg_14d` | `double precision` |  |
| 128 | `real_hourly_et0_fao_evapotranspiration_min_24h` | `double precision` |  |
| 129 | `real_hourly_et0_fao_evapotranspiration_max_24h` | `double precision` |  |
| 130 | `real_hourly_et0_fao_evapotranspiration_range_24h` | `double precision` |  |
| 131 | `real_hourly_et0_fao_evapotranspiration_std_24h` | `double precision` |  |
| 132 | `real_hourly_rain_lag_1h` | `double precision` |  |
| 133 | `real_hourly_rain_lag_3h` | `double precision` |  |
| 134 | `real_hourly_rain_lag_6h` | `double precision` |  |
| 135 | `real_hourly_rain_lag_24h` | `double precision` |  |
| 136 | `real_hourly_rain_delta_1h` | `double precision` |  |
| 137 | `real_hourly_rain_delta_24h` | `double precision` |  |
| 138 | `real_hourly_rain_avg_24h` | `double precision` |  |
| 139 | `real_hourly_rain_avg_7d` | `double precision` |  |
| 140 | `real_hourly_rain_avg_14d` | `double precision` |  |
| 141 | `real_hourly_rain_min_24h` | `double precision` |  |
| 142 | `real_hourly_rain_max_24h` | `double precision` |  |
| 143 | `real_hourly_rain_range_24h` | `double precision` |  |
| 144 | `real_hourly_rain_std_24h` | `double precision` |  |
| 145 | `real_hourly_snowfall_lag_1h` | `double precision` |  |
| 146 | `real_hourly_snowfall_lag_3h` | `double precision` |  |
| 147 | `real_hourly_snowfall_lag_6h` | `double precision` |  |
| 148 | `real_hourly_snowfall_lag_24h` | `double precision` |  |
| 149 | `real_hourly_snowfall_delta_1h` | `double precision` |  |
| 150 | `real_hourly_snowfall_delta_24h` | `double precision` |  |
| 151 | `real_hourly_snowfall_avg_24h` | `double precision` |  |
| 152 | `real_hourly_snowfall_avg_7d` | `double precision` |  |
| 153 | `real_hourly_snowfall_avg_14d` | `double precision` |  |
| 154 | `real_hourly_snowfall_min_24h` | `double precision` |  |
| 155 | `real_hourly_snowfall_max_24h` | `double precision` |  |
| 156 | `real_hourly_snowfall_range_24h` | `double precision` |  |
| 157 | `real_hourly_snowfall_std_24h` | `double precision` |  |
| 158 | `real_hourly_snow_depth_lag_1h` | `double precision` |  |
| 159 | `real_hourly_snow_depth_lag_3h` | `double precision` |  |
| 160 | `real_hourly_snow_depth_lag_6h` | `double precision` |  |
| 161 | `real_hourly_snow_depth_lag_24h` | `double precision` |  |
| 162 | `real_hourly_snow_depth_delta_1h` | `double precision` |  |
| 163 | `real_hourly_snow_depth_delta_24h` | `double precision` |  |
| 164 | `real_hourly_snow_depth_avg_24h` | `double precision` |  |
| 165 | `real_hourly_snow_depth_avg_7d` | `double precision` |  |
| 166 | `real_hourly_snow_depth_avg_14d` | `double precision` |  |
| 167 | `real_hourly_snow_depth_min_24h` | `double precision` |  |
| 168 | `real_hourly_snow_depth_max_24h` | `double precision` |  |
| 169 | `real_hourly_snow_depth_range_24h` | `double precision` |  |
| 170 | `real_hourly_snow_depth_std_24h` | `double precision` |  |
| 171 | `real_hourly_dew_point_2m_lag_1h` | `double precision` |  |
| 172 | `real_hourly_dew_point_2m_lag_3h` | `double precision` |  |
| 173 | `real_hourly_dew_point_2m_lag_6h` | `double precision` |  |
| 174 | `real_hourly_dew_point_2m_lag_24h` | `double precision` |  |
| 175 | `real_hourly_dew_point_2m_delta_1h` | `double precision` |  |
| 176 | `real_hourly_dew_point_2m_delta_24h` | `double precision` |  |
| 177 | `real_hourly_dew_point_2m_avg_24h` | `double precision` |  |
| 178 | `real_hourly_dew_point_2m_avg_7d` | `double precision` |  |
| 179 | `real_hourly_dew_point_2m_avg_14d` | `double precision` |  |
| 180 | `real_hourly_dew_point_2m_min_24h` | `double precision` |  |
| 181 | `real_hourly_dew_point_2m_max_24h` | `double precision` |  |
| 182 | `real_hourly_dew_point_2m_range_24h` | `double precision` |  |
| 183 | `real_hourly_dew_point_2m_std_24h` | `double precision` |  |
| 184 | `real_hourly_relative_humidity_2m_lag_1h` | `double precision` |  |
| 185 | `real_hourly_relative_humidity_2m_lag_3h` | `double precision` |  |
| 186 | `real_hourly_relative_humidity_2m_lag_6h` | `double precision` |  |
| 187 | `real_hourly_relative_humidity_2m_lag_24h` | `double precision` |  |
| 188 | `real_hourly_relative_humidity_2m_delta_1h` | `double precision` |  |
| 189 | `real_hourly_relative_humidity_2m_delta_24h` | `double precision` |  |
| 190 | `real_hourly_relative_humidity_2m_avg_24h` | `double precision` |  |
| 191 | `real_hourly_relative_humidity_2m_avg_7d` | `double precision` |  |
| 192 | `real_hourly_relative_humidity_2m_avg_14d` | `double precision` |  |
| 193 | `real_hourly_relative_humidity_2m_min_24h` | `double precision` |  |
| 194 | `real_hourly_relative_humidity_2m_max_24h` | `double precision` |  |
| 195 | `real_hourly_relative_humidity_2m_range_24h` | `double precision` |  |
| 196 | `real_hourly_relative_humidity_2m_std_24h` | `double precision` |  |
| 197 | `real_hourly_cloud_cover_lag_1h` | `double precision` |  |
| 198 | `real_hourly_cloud_cover_lag_3h` | `double precision` |  |
| 199 | `real_hourly_cloud_cover_lag_6h` | `double precision` |  |
| 200 | `real_hourly_cloud_cover_lag_24h` | `double precision` |  |
| 201 | `real_hourly_cloud_cover_delta_1h` | `double precision` |  |
| 202 | `real_hourly_cloud_cover_delta_24h` | `double precision` |  |
| 203 | `real_hourly_cloud_cover_avg_24h` | `double precision` |  |
| 204 | `real_hourly_cloud_cover_avg_7d` | `double precision` |  |
| 205 | `real_hourly_cloud_cover_avg_14d` | `double precision` |  |
| 206 | `real_hourly_cloud_cover_min_24h` | `double precision` |  |
| 207 | `real_hourly_cloud_cover_max_24h` | `double precision` |  |
| 208 | `real_hourly_cloud_cover_range_24h` | `double precision` |  |
| 209 | `real_hourly_cloud_cover_std_24h` | `double precision` |  |
| 210 | `real_hourly_wind_speed_10m_lag_1h` | `double precision` |  |
| 211 | `real_hourly_wind_speed_10m_lag_3h` | `double precision` |  |
| 212 | `real_hourly_wind_speed_10m_lag_6h` | `double precision` |  |
| 213 | `real_hourly_wind_speed_10m_lag_24h` | `double precision` |  |
| 214 | `real_hourly_wind_speed_10m_delta_1h` | `double precision` |  |
| 215 | `real_hourly_wind_speed_10m_delta_24h` | `double precision` |  |
| 216 | `real_hourly_wind_speed_10m_avg_24h` | `double precision` |  |
| 217 | `real_hourly_wind_speed_10m_avg_7d` | `double precision` |  |
| 218 | `real_hourly_wind_speed_10m_avg_14d` | `double precision` |  |
| 219 | `real_hourly_wind_speed_10m_min_24h` | `double precision` |  |
| 220 | `real_hourly_wind_speed_10m_max_24h` | `double precision` |  |
| 221 | `real_hourly_wind_speed_10m_range_24h` | `double precision` |  |
| 222 | `real_hourly_wind_speed_10m_std_24h` | `double precision` |  |
| 223 | `real_hourly_soil_temperature_0_to_7cm_lag_1h` | `double precision` |  |
| 224 | `real_hourly_soil_temperature_0_to_7cm_lag_3h` | `double precision` |  |
| 225 | `real_hourly_soil_temperature_0_to_7cm_lag_6h` | `double precision` |  |
| 226 | `real_hourly_soil_temperature_0_to_7cm_lag_24h` | `double precision` |  |
| 227 | `real_hourly_soil_temperature_0_to_7cm_delta_1h` | `double precision` |  |
| 228 | `real_hourly_soil_temperature_0_to_7cm_delta_24h` | `double precision` |  |
| 229 | `real_hourly_soil_temperature_0_to_7cm_avg_24h` | `double precision` |  |
| 230 | `real_hourly_soil_temperature_0_to_7cm_avg_7d` | `double precision` |  |
| 231 | `real_hourly_soil_temperature_0_to_7cm_avg_14d` | `double precision` |  |
| 232 | `real_hourly_soil_temperature_0_to_7cm_min_24h` | `double precision` |  |
| 233 | `real_hourly_soil_temperature_0_to_7cm_max_24h` | `double precision` |  |
| 234 | `real_hourly_soil_temperature_0_to_7cm_range_24h` | `double precision` |  |
| 235 | `real_hourly_soil_temperature_0_to_7cm_std_24h` | `double precision` |  |
| 236 | `real_hourly_soil_moisture_0_to_7cm_lag_1h` | `double precision` |  |
| 237 | `real_hourly_soil_moisture_0_to_7cm_lag_3h` | `double precision` |  |
| 238 | `real_hourly_soil_moisture_0_to_7cm_lag_6h` | `double precision` |  |
| 239 | `real_hourly_soil_moisture_0_to_7cm_lag_24h` | `double precision` |  |
| 240 | `real_hourly_soil_moisture_0_to_7cm_delta_1h` | `double precision` |  |
| 241 | `real_hourly_soil_moisture_0_to_7cm_delta_24h` | `double precision` |  |
| 242 | `real_hourly_soil_moisture_0_to_7cm_avg_24h` | `double precision` |  |
| 243 | `real_hourly_soil_moisture_0_to_7cm_avg_7d` | `double precision` |  |
| 244 | `real_hourly_soil_moisture_0_to_7cm_avg_14d` | `double precision` |  |
| 245 | `real_hourly_soil_moisture_0_to_7cm_min_24h` | `double precision` |  |
| 246 | `real_hourly_soil_moisture_0_to_7cm_max_24h` | `double precision` |  |
| 247 | `real_hourly_soil_moisture_0_to_7cm_range_24h` | `double precision` |  |
| 248 | `real_hourly_soil_moisture_0_to_7cm_std_24h` | `double precision` |  |
| 249 | `real_hourly_soil_moisture_7_to_28cm_lag_1h` | `double precision` |  |
| 250 | `real_hourly_soil_moisture_7_to_28cm_lag_3h` | `double precision` |  |
| 251 | `real_hourly_soil_moisture_7_to_28cm_lag_6h` | `double precision` |  |
| 252 | `real_hourly_soil_moisture_7_to_28cm_lag_24h` | `double precision` |  |
| 253 | `real_hourly_soil_moisture_7_to_28cm_delta_1h` | `double precision` |  |
| 254 | `real_hourly_soil_moisture_7_to_28cm_delta_24h` | `double precision` |  |
| 255 | `real_hourly_soil_moisture_7_to_28cm_avg_24h` | `double precision` |  |
| 256 | `real_hourly_soil_moisture_7_to_28cm_avg_7d` | `double precision` |  |
| 257 | `real_hourly_soil_moisture_7_to_28cm_avg_14d` | `double precision` |  |
| 258 | `real_hourly_soil_moisture_7_to_28cm_min_24h` | `double precision` |  |
| 259 | `real_hourly_soil_moisture_7_to_28cm_max_24h` | `double precision` |  |
| 260 | `real_hourly_soil_moisture_7_to_28cm_range_24h` | `double precision` |  |
| 261 | `real_hourly_soil_moisture_7_to_28cm_std_24h` | `double precision` |  |
| 262 | `real_hourly_soil_temperature_7_to_28cm_lag_1h` | `double precision` |  |
| 263 | `real_hourly_soil_temperature_7_to_28cm_lag_3h` | `double precision` |  |
| 264 | `real_hourly_soil_temperature_7_to_28cm_lag_6h` | `double precision` |  |
| 265 | `real_hourly_soil_temperature_7_to_28cm_lag_24h` | `double precision` |  |
| 266 | `real_hourly_soil_temperature_7_to_28cm_delta_1h` | `double precision` |  |
| 267 | `real_hourly_soil_temperature_7_to_28cm_delta_24h` | `double precision` |  |
| 268 | `real_hourly_soil_temperature_7_to_28cm_avg_24h` | `double precision` |  |
| 269 | `real_hourly_soil_temperature_7_to_28cm_avg_7d` | `double precision` |  |
| 270 | `real_hourly_soil_temperature_7_to_28cm_avg_14d` | `double precision` |  |
| 271 | `real_hourly_soil_temperature_7_to_28cm_min_24h` | `double precision` |  |
| 272 | `real_hourly_soil_temperature_7_to_28cm_max_24h` | `double precision` |  |
| 273 | `real_hourly_soil_temperature_7_to_28cm_range_24h` | `double precision` |  |
| 274 | `real_hourly_soil_temperature_7_to_28cm_std_24h` | `double precision` |  |
| 275 | `real_hourly_soil_moisture_28_to_100cm_lag_1h` | `double precision` |  |
| 276 | `real_hourly_soil_moisture_28_to_100cm_lag_3h` | `double precision` |  |
| 277 | `real_hourly_soil_moisture_28_to_100cm_lag_6h` | `double precision` |  |
| 278 | `real_hourly_soil_moisture_28_to_100cm_lag_24h` | `double precision` |  |
| 279 | `real_hourly_soil_moisture_28_to_100cm_delta_1h` | `double precision` |  |
| 280 | `real_hourly_soil_moisture_28_to_100cm_delta_24h` | `double precision` |  |
| 281 | `real_hourly_soil_moisture_28_to_100cm_avg_24h` | `double precision` |  |
| 282 | `real_hourly_soil_moisture_28_to_100cm_avg_7d` | `double precision` |  |
| 283 | `real_hourly_soil_moisture_28_to_100cm_avg_14d` | `double precision` |  |
| 284 | `real_hourly_soil_moisture_28_to_100cm_min_24h` | `double precision` |  |
| 285 | `real_hourly_soil_moisture_28_to_100cm_max_24h` | `double precision` |  |
| 286 | `real_hourly_soil_moisture_28_to_100cm_range_24h` | `double precision` |  |
| 287 | `real_hourly_soil_moisture_28_to_100cm_std_24h` | `double precision` |  |
| 288 | `real_hourly_soil_moisture_100_to_255cm_lag_1h` | `double precision` |  |
| 289 | `real_hourly_soil_moisture_100_to_255cm_lag_3h` | `double precision` |  |
| 290 | `real_hourly_soil_moisture_100_to_255cm_lag_6h` | `double precision` |  |
| 291 | `real_hourly_soil_moisture_100_to_255cm_lag_24h` | `double precision` |  |
| 292 | `real_hourly_soil_moisture_100_to_255cm_delta_1h` | `double precision` |  |
| 293 | `real_hourly_soil_moisture_100_to_255cm_delta_24h` | `double precision` |  |
| 294 | `real_hourly_soil_moisture_100_to_255cm_avg_24h` | `double precision` |  |
| 295 | `real_hourly_soil_moisture_100_to_255cm_avg_7d` | `double precision` |  |
| 296 | `real_hourly_soil_moisture_100_to_255cm_avg_14d` | `double precision` |  |
| 297 | `real_hourly_soil_moisture_100_to_255cm_min_24h` | `double precision` |  |
| 298 | `real_hourly_soil_moisture_100_to_255cm_max_24h` | `double precision` |  |
| 299 | `real_hourly_soil_moisture_100_to_255cm_range_24h` | `double precision` |  |
| 300 | `real_hourly_soil_moisture_100_to_255cm_std_24h` | `double precision` |  |
| 301 | `real_hourly_soil_temperature_28_to_100cm_lag_1h` | `double precision` |  |
| 302 | `real_hourly_soil_temperature_28_to_100cm_lag_3h` | `double precision` |  |
| 303 | `real_hourly_soil_temperature_28_to_100cm_lag_6h` | `double precision` |  |
| 304 | `real_hourly_soil_temperature_28_to_100cm_lag_24h` | `double precision` |  |
| 305 | `real_hourly_soil_temperature_28_to_100cm_delta_1h` | `double precision` |  |
| 306 | `real_hourly_soil_temperature_28_to_100cm_delta_24h` | `double precision` |  |
| 307 | `real_hourly_soil_temperature_28_to_100cm_avg_24h` | `double precision` |  |
| 308 | `real_hourly_soil_temperature_28_to_100cm_avg_7d` | `double precision` |  |
| 309 | `real_hourly_soil_temperature_28_to_100cm_avg_14d` | `double precision` |  |
| 310 | `real_hourly_soil_temperature_28_to_100cm_min_24h` | `double precision` |  |
| 311 | `real_hourly_soil_temperature_28_to_100cm_max_24h` | `double precision` |  |
| 312 | `real_hourly_soil_temperature_28_to_100cm_range_24h` | `double precision` |  |
| 313 | `real_hourly_soil_temperature_28_to_100cm_std_24h` | `double precision` |  |
| 314 | `real_hourly_soil_temperature_100_to_255cm_lag_1h` | `double precision` |  |
| 315 | `real_hourly_soil_temperature_100_to_255cm_lag_3h` | `double precision` |  |
| 316 | `real_hourly_soil_temperature_100_to_255cm_lag_6h` | `double precision` |  |
| 317 | `real_hourly_soil_temperature_100_to_255cm_lag_24h` | `double precision` |  |
| 318 | `real_hourly_soil_temperature_100_to_255cm_delta_1h` | `double precision` |  |
| 319 | `real_hourly_soil_temperature_100_to_255cm_delta_24h` | `double precision` |  |
| 320 | `real_hourly_soil_temperature_100_to_255cm_avg_24h` | `double precision` |  |
| 321 | `real_hourly_soil_temperature_100_to_255cm_avg_7d` | `double precision` |  |
| 322 | `real_hourly_soil_temperature_100_to_255cm_avg_14d` | `double precision` |  |
| 323 | `real_hourly_soil_temperature_100_to_255cm_min_24h` | `double precision` |  |
| 324 | `real_hourly_soil_temperature_100_to_255cm_max_24h` | `double precision` |  |
| 325 | `real_hourly_soil_temperature_100_to_255cm_range_24h` | `double precision` |  |
| 326 | `real_hourly_soil_temperature_100_to_255cm_std_24h` | `double precision` |  |
| 327 | `real_daily_temperature_2m_mean_lag_1h` | `double precision` |  |
| 328 | `real_daily_temperature_2m_mean_lag_3h` | `double precision` |  |
| 329 | `real_daily_temperature_2m_mean_lag_6h` | `double precision` |  |
| 330 | `real_daily_temperature_2m_mean_lag_24h` | `double precision` |  |
| 331 | `real_daily_temperature_2m_mean_delta_1h` | `double precision` |  |
| 332 | `real_daily_temperature_2m_mean_delta_24h` | `double precision` |  |
| 333 | `real_daily_temperature_2m_mean_avg_24h` | `double precision` |  |
| 334 | `real_daily_temperature_2m_mean_avg_7d` | `double precision` |  |
| 335 | `real_daily_temperature_2m_mean_avg_14d` | `double precision` |  |
| 336 | `real_daily_temperature_2m_mean_min_24h` | `double precision` |  |
| 337 | `real_daily_temperature_2m_mean_max_24h` | `double precision` |  |
| 338 | `real_daily_temperature_2m_mean_range_24h` | `double precision` |  |
| 339 | `real_daily_temperature_2m_mean_std_24h` | `double precision` |  |
| 340 | `real_daily_temperature_2m_max_lag_1h` | `double precision` |  |
| 341 | `real_daily_temperature_2m_max_lag_3h` | `double precision` |  |
| 342 | `real_daily_temperature_2m_max_lag_6h` | `double precision` |  |
| 343 | `real_daily_temperature_2m_max_lag_24h` | `double precision` |  |
| 344 | `real_daily_temperature_2m_max_delta_1h` | `double precision` |  |
| 345 | `real_daily_temperature_2m_max_delta_24h` | `double precision` |  |
| 346 | `real_daily_temperature_2m_max_avg_24h` | `double precision` |  |
| 347 | `real_daily_temperature_2m_max_avg_7d` | `double precision` |  |
| 348 | `real_daily_temperature_2m_max_avg_14d` | `double precision` |  |
| 349 | `real_daily_temperature_2m_max_min_24h` | `double precision` |  |
| 350 | `real_daily_temperature_2m_max_max_24h` | `double precision` |  |
| 351 | `real_daily_temperature_2m_max_range_24h` | `double precision` |  |
| 352 | `real_daily_temperature_2m_max_std_24h` | `double precision` |  |
| 353 | `real_daily_temperature_2m_min_lag_1h` | `double precision` |  |
| 354 | `real_daily_temperature_2m_min_lag_3h` | `double precision` |  |
| 355 | `real_daily_temperature_2m_min_lag_6h` | `double precision` |  |
| 356 | `real_daily_temperature_2m_min_lag_24h` | `double precision` |  |
| 357 | `real_daily_temperature_2m_min_delta_1h` | `double precision` |  |
| 358 | `real_daily_temperature_2m_min_delta_24h` | `double precision` |  |
| 359 | `real_daily_temperature_2m_min_avg_24h` | `double precision` |  |
| 360 | `real_daily_temperature_2m_min_avg_7d` | `double precision` |  |
| 361 | `real_daily_temperature_2m_min_avg_14d` | `double precision` |  |
| 362 | `real_daily_temperature_2m_min_min_24h` | `double precision` |  |
| 363 | `real_daily_temperature_2m_min_max_24h` | `double precision` |  |
| 364 | `real_daily_temperature_2m_min_range_24h` | `double precision` |  |
| 365 | `real_daily_temperature_2m_min_std_24h` | `double precision` |  |
| 366 | `real_daily_sunshine_duration_lag_1h` | `double precision` |  |
| 367 | `real_daily_sunshine_duration_lag_3h` | `double precision` |  |
| 368 | `real_daily_sunshine_duration_lag_6h` | `double precision` |  |
| 369 | `real_daily_sunshine_duration_lag_24h` | `double precision` |  |
| 370 | `real_daily_sunshine_duration_delta_1h` | `double precision` |  |
| 371 | `real_daily_sunshine_duration_delta_24h` | `double precision` |  |
| 372 | `real_daily_sunshine_duration_avg_24h` | `double precision` |  |
| 373 | `real_daily_sunshine_duration_avg_7d` | `double precision` |  |
| 374 | `real_daily_sunshine_duration_avg_14d` | `double precision` |  |
| 375 | `real_daily_sunshine_duration_min_24h` | `double precision` |  |
| 376 | `real_daily_sunshine_duration_max_24h` | `double precision` |  |
| 377 | `real_daily_sunshine_duration_range_24h` | `double precision` |  |
| 378 | `real_daily_sunshine_duration_std_24h` | `double precision` |  |
| 379 | `real_daily_precipitation_sum_lag_1h` | `double precision` |  |
| 380 | `real_daily_precipitation_sum_lag_3h` | `double precision` |  |
| 381 | `real_daily_precipitation_sum_lag_6h` | `double precision` |  |
| 382 | `real_daily_precipitation_sum_lag_24h` | `double precision` |  |
| 383 | `real_daily_precipitation_sum_delta_1h` | `double precision` |  |
| 384 | `real_daily_precipitation_sum_delta_24h` | `double precision` |  |
| 385 | `real_daily_precipitation_sum_avg_24h` | `double precision` |  |
| 386 | `real_daily_precipitation_sum_avg_7d` | `double precision` |  |
| 387 | `real_daily_precipitation_sum_avg_14d` | `double precision` |  |
| 388 | `real_daily_precipitation_sum_min_24h` | `double precision` |  |
| 389 | `real_daily_precipitation_sum_max_24h` | `double precision` |  |
| 390 | `real_daily_precipitation_sum_range_24h` | `double precision` |  |
| 391 | `real_daily_precipitation_sum_std_24h` | `double precision` |  |
| 392 | `real_daily_rain_sum_lag_1h` | `double precision` |  |
| 393 | `real_daily_rain_sum_lag_3h` | `double precision` |  |
| 394 | `real_daily_rain_sum_lag_6h` | `double precision` |  |
| 395 | `real_daily_rain_sum_lag_24h` | `double precision` |  |
| 396 | `real_daily_rain_sum_delta_1h` | `double precision` |  |
| 397 | `real_daily_rain_sum_delta_24h` | `double precision` |  |
| 398 | `real_daily_rain_sum_avg_24h` | `double precision` |  |
| 399 | `real_daily_rain_sum_avg_7d` | `double precision` |  |
| 400 | `real_daily_rain_sum_avg_14d` | `double precision` |  |
| 401 | `real_daily_rain_sum_min_24h` | `double precision` |  |
| 402 | `real_daily_rain_sum_max_24h` | `double precision` |  |
| 403 | `real_daily_rain_sum_range_24h` | `double precision` |  |
| 404 | `real_daily_rain_sum_std_24h` | `double precision` |  |
| 405 | `real_daily_snowfall_sum_lag_1h` | `double precision` |  |
| 406 | `real_daily_snowfall_sum_lag_3h` | `double precision` |  |
| 407 | `real_daily_snowfall_sum_lag_6h` | `double precision` |  |
| 408 | `real_daily_snowfall_sum_lag_24h` | `double precision` |  |
| 409 | `real_daily_snowfall_sum_delta_1h` | `double precision` |  |
| 410 | `real_daily_snowfall_sum_delta_24h` | `double precision` |  |
| 411 | `real_daily_snowfall_sum_avg_24h` | `double precision` |  |
| 412 | `real_daily_snowfall_sum_avg_7d` | `double precision` |  |
| 413 | `real_daily_snowfall_sum_avg_14d` | `double precision` |  |
| 414 | `real_daily_snowfall_sum_min_24h` | `double precision` |  |
| 415 | `real_daily_snowfall_sum_max_24h` | `double precision` |  |
| 416 | `real_daily_snowfall_sum_range_24h` | `double precision` |  |
| 417 | `real_daily_snowfall_sum_std_24h` | `double precision` |  |
| 418 | `real_daily_shortwave_radiation_sum_lag_1h` | `double precision` |  |
| 419 | `real_daily_shortwave_radiation_sum_lag_3h` | `double precision` |  |
| 420 | `real_daily_shortwave_radiation_sum_lag_6h` | `double precision` |  |
| 421 | `real_daily_shortwave_radiation_sum_lag_24h` | `double precision` |  |
| 422 | `real_daily_shortwave_radiation_sum_delta_1h` | `double precision` |  |
| 423 | `real_daily_shortwave_radiation_sum_delta_24h` | `double precision` |  |
| 424 | `real_daily_shortwave_radiation_sum_avg_24h` | `double precision` |  |
| 425 | `real_daily_shortwave_radiation_sum_avg_7d` | `double precision` |  |
| 426 | `real_daily_shortwave_radiation_sum_avg_14d` | `double precision` |  |
| 427 | `real_daily_shortwave_radiation_sum_min_24h` | `double precision` |  |
| 428 | `real_daily_shortwave_radiation_sum_max_24h` | `double precision` |  |
| 429 | `real_daily_shortwave_radiation_sum_range_24h` | `double precision` |  |
| 430 | `real_daily_shortwave_radiation_sum_std_24h` | `double precision` |  |
| 431 | `real_daily_et0_fao_evapotranspiration_lag_1h` | `double precision` |  |
| 432 | `real_daily_et0_fao_evapotranspiration_lag_3h` | `double precision` |  |
| 433 | `real_daily_et0_fao_evapotranspiration_lag_6h` | `double precision` |  |
| 434 | `real_daily_et0_fao_evapotranspiration_lag_24h` | `double precision` |  |
| 435 | `real_daily_et0_fao_evapotranspiration_delta_1h` | `double precision` |  |
| 436 | `real_daily_et0_fao_evapotranspiration_delta_24h` | `double precision` |  |
| 437 | `real_daily_et0_fao_evapotranspiration_avg_24h` | `double precision` |  |
| 438 | `real_daily_et0_fao_evapotranspiration_avg_7d` | `double precision` |  |
| 439 | `real_daily_et0_fao_evapotranspiration_avg_14d` | `double precision` |  |
| 440 | `real_daily_et0_fao_evapotranspiration_min_24h` | `double precision` |  |
| 441 | `real_daily_et0_fao_evapotranspiration_max_24h` | `double precision` |  |
| 442 | `real_daily_et0_fao_evapotranspiration_range_24h` | `double precision` |  |
| 443 | `real_daily_et0_fao_evapotranspiration_std_24h` | `double precision` |  |
| 444 | `real_daily_wind_speed_10m_max_lag_1h` | `double precision` |  |
| 445 | `real_daily_wind_speed_10m_max_lag_3h` | `double precision` |  |
| 446 | `real_daily_wind_speed_10m_max_lag_6h` | `double precision` |  |
| 447 | `real_daily_wind_speed_10m_max_lag_24h` | `double precision` |  |
| 448 | `real_daily_wind_speed_10m_max_delta_1h` | `double precision` |  |
| 449 | `real_daily_wind_speed_10m_max_delta_24h` | `double precision` |  |
| 450 | `real_daily_wind_speed_10m_max_avg_24h` | `double precision` |  |
| 451 | `real_daily_wind_speed_10m_max_avg_7d` | `double precision` |  |
| 452 | `real_daily_wind_speed_10m_max_avg_14d` | `double precision` |  |
| 453 | `real_daily_wind_speed_10m_max_min_24h` | `double precision` |  |
| 454 | `real_daily_wind_speed_10m_max_max_24h` | `double precision` |  |
| 455 | `real_daily_wind_speed_10m_max_range_24h` | `double precision` |  |
| 456 | `real_daily_wind_speed_10m_max_std_24h` | `double precision` |  |

### Definition

```sql
WITH base AS (
         SELECT m."timestamp",
            m.date,
            m.resource_eic,
            m.real_hourly_temperature_2m,
            m.real_hourly_et0_fao_evapotranspiration,
            m.real_hourly_rain,
            m.real_hourly_snowfall,
            m.real_hourly_snow_depth,
            m.real_hourly_dew_point_2m,
            m.real_hourly_relative_humidity_2m,
            m.real_hourly_weather_code,
            m.real_hourly_cloud_cover,
            m.real_hourly_wind_speed_10m,
            m.real_hourly_soil_temperature_0_to_7cm,
            m.real_hourly_soil_moisture_0_to_7cm,
            m.real_hourly_soil_moisture_7_to_28cm,
            m.real_hourly_soil_temperature_7_to_28cm,
            m.real_hourly_soil_moisture_28_to_100cm,
            m.real_hourly_soil_moisture_100_to_255cm,
            m.real_hourly_soil_temperature_28_to_100cm,
            m.real_hourly_soil_temperature_100_to_255cm,
            m.real_daily_weather_code,
            m.real_daily_temperature_2m_mean,
            m.real_daily_temperature_2m_max,
            m.real_daily_temperature_2m_min,
            m.real_daily_sunshine_duration,
            m.real_daily_sunrise,
            m.real_daily_sunset,
            m.real_daily_precipitation_sum,
            m.real_daily_rain_sum,
            m.real_daily_snowfall_sum,
            m.real_daily_shortwave_radiation_sum,
            m.real_daily_et0_fao_evapotranspiration,
            m.real_daily_wind_speed_10m_max,
            m.forecast_hourly_temperature_2m,
            m.forecast_hourly_et0_fao_evapotranspiration,
            m.forecast_hourly_rain,
            m.forecast_hourly_snowfall,
            m.forecast_hourly_snow_depth,
            m.forecast_hourly_dew_point_2m,
            m.forecast_hourly_relative_humidity_2m,
            m.forecast_hourly_weather_code,
            m.forecast_hourly_cloud_cover,
            m.forecast_hourly_wind_speed_10m,
            m.forecast_hourly_soil_temperature_0_to_7cm,
            m.forecast_hourly_soil_moisture_0_to_7cm,
            m.forecast_hourly_soil_moisture_7_to_28cm,
            m.forecast_hourly_soil_temperature_7_to_28cm,
            m.forecast_hourly_soil_moisture_28_to_100cm,
            m.forecast_hourly_soil_moisture_100_to_255cm,
            m.forecast_hourly_soil_temperature_28_to_100cm,
            m.forecast_hourly_soil_temperature_100_to_255cm,
            m.forecast_daily_weather_code,
            m.forecast_daily_temperature_2m_mean,
            m.forecast_daily_temperature_2m_max,
            m.forecast_daily_temperature_2m_min,
            m.forecast_daily_sunshine_duration,
            m.forecast_daily_sunrise,
            m.forecast_daily_sunset,
            m.forecast_daily_precipitation_sum,
            m.forecast_daily_rain_sum,
            m.forecast_daily_snowfall_sum,
            m.forecast_daily_shortwave_radiation_sum,
            m.forecast_daily_et0_fao_evapotranspiration,
            m.forecast_daily_wind_speed_10m_max,
            m.hourly_temperature_2m_error,
            m.hourly_et0_fao_evapotranspiration_error,
            m.hourly_rain_error,
            m.hourly_snowfall_error,
            m.hourly_snow_depth_error,
            m.hourly_dew_point_2m_error,
            m.hourly_relative_humidity_2m_error,
            m.hourly_weather_code_error,
            m.hourly_cloud_cover_error,
            m.hourly_wind_speed_10m_error,
            m.hourly_soil_temperature_0_to_7cm_error,
            m.hourly_soil_moisture_0_to_7cm_error,
            m.hourly_soil_moisture_7_to_28cm_error,
            m.hourly_soil_temperature_7_to_28cm_error,
            m.hourly_soil_moisture_28_to_100cm_error,
            m.hourly_soil_moisture_100_to_255cm_error,
            m.hourly_soil_temperature_28_to_100cm_error,
            m.hourly_soil_temperature_100_to_255cm_error,
            m.daily_weather_code_error,
            m.daily_temperature_2m_mean_error,
            m.daily_temperature_2m_max_error,
            m.daily_temperature_2m_min_error,
            m.daily_sunshine_duration_error,
            m.daily_sunrise_error,
            m.daily_sunset_error,
            m.daily_precipitation_sum_error,
            m.daily_rain_sum_error,
            m.daily_snowfall_sum_error,
            m.daily_shortwave_radiation_sum_error,
            m.daily_et0_fao_evapotranspiration_error,
            m.daily_wind_speed_10m_max_error,
            EXTRACT(hour FROM m."timestamp")::integer AS hour,
            EXTRACT(doy FROM m."timestamp")::integer AS day_of_year,
            EXTRACT(month FROM m."timestamp")::integer AS month,
            sin(2::double precision * pi() * EXTRACT(hour FROM m."timestamp")::double precision / 24.0::double precision) AS hour_sin,
            cos(2::double precision * pi() * EXTRACT(hour FROM m."timestamp")::double precision / 24.0::double precision) AS hour_cos,
            sin(2::double precision * pi() * EXTRACT(doy FROM m."timestamp")::double precision / 365.25::double precision) AS doy_sin,
            cos(2::double precision * pi() * EXTRACT(doy FROM m."timestamp")::double precision / 365.25::double precision) AS doy_cos,
            sin(2::double precision * pi() * EXTRACT(month FROM m."timestamp")::double precision / 12.0::double precision) AS month_sin,
            cos(2::double precision * pi() * EXTRACT(month FROM m."timestamp")::double precision / 12.0::double precision) AS month_cos,
            lag(m.real_hourly_temperature_2m, 1) OVER w AS real_hourly_temperature_2m_lag_1h,
            lag(m.real_hourly_temperature_2m, 3) OVER w AS real_hourly_temperature_2m_lag_3h,
            lag(m.real_hourly_temperature_2m, 6) OVER w AS real_hourly_temperature_2m_lag_6h,
            lag(m.real_hourly_temperature_2m, 24) OVER w AS real_hourly_temperature_2m_lag_24h,
            m.real_hourly_temperature_2m - lag(m.real_hourly_temperature_2m, 1) OVER w AS real_hourly_temperature_2m_delta_1h,
            m.real_hourly_temperature_2m - lag(m.real_hourly_temperature_2m, 24) OVER w AS real_hourly_temperature_2m_delta_24h,
            avg(m.real_hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_avg_24h,
            avg(m.real_hourly_temperature_2m) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_avg_7d,
            avg(m.real_hourly_temperature_2m) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_avg_14d,
            min(m.real_hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_min_24h,
            max(m.real_hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_max_24h,
            max(m.real_hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_range_24h,
            stddev(m.real_hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_std_24h,
            lag(m.real_hourly_et0_fao_evapotranspiration, 1) OVER w AS real_hourly_et0_fao_evapotranspiration_lag_1h,
            lag(m.real_hourly_et0_fao_evapotranspiration, 3) OVER w AS real_hourly_et0_fao_evapotranspiration_lag_3h,
            lag(m.real_hourly_et0_fao_evapotranspiration, 6) OVER w AS real_hourly_et0_fao_evapotranspiration_lag_6h,
            lag(m.real_hourly_et0_fao_evapotranspiration, 24) OVER w AS real_hourly_et0_fao_evapotranspiration_lag_24h,
            m.real_hourly_et0_fao_evapotranspiration - lag(m.real_hourly_et0_fao_evapotranspiration, 1) OVER w AS real_hourly_et0_fao_evapotranspiration_delta_1h,
            m.real_hourly_et0_fao_evapotranspiration - lag(m.real_hourly_et0_fao_evapotranspiration, 24) OVER w AS real_hourly_et0_fao_evapotranspiration_delta_24h,
            avg(m.real_hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_avg_24h,
            avg(m.real_hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_avg_7d,
            avg(m.real_hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_avg_14d,
            min(m.real_hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_min_24h,
            max(m.real_hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_max_24h,
            max(m.real_hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_range_24h,
            stddev(m.real_hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_std_24h,
            lag(m.real_hourly_rain, 1) OVER w AS real_hourly_rain_lag_1h,
            lag(m.real_hourly_rain, 3) OVER w AS real_hourly_rain_lag_3h,
            lag(m.real_hourly_rain, 6) OVER w AS real_hourly_rain_lag_6h,
            lag(m.real_hourly_rain, 24) OVER w AS real_hourly_rain_lag_24h,
            m.real_hourly_rain - lag(m.real_hourly_rain, 1) OVER w AS real_hourly_rain_delta_1h,
            m.real_hourly_rain - lag(m.real_hourly_rain, 24) OVER w AS real_hourly_rain_delta_24h,
            avg(m.real_hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_avg_24h,
            avg(m.real_hourly_rain) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_rain_avg_7d,
            avg(m.real_hourly_rain) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_rain_avg_14d,
            min(m.real_hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_min_24h,
            max(m.real_hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_max_24h,
            max(m.real_hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_range_24h,
            stddev(m.real_hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_std_24h,
            lag(m.real_hourly_snowfall, 1) OVER w AS real_hourly_snowfall_lag_1h,
            lag(m.real_hourly_snowfall, 3) OVER w AS real_hourly_snowfall_lag_3h,
            lag(m.real_hourly_snowfall, 6) OVER w AS real_hourly_snowfall_lag_6h,
            lag(m.real_hourly_snowfall, 24) OVER w AS real_hourly_snowfall_lag_24h,
            m.real_hourly_snowfall - lag(m.real_hourly_snowfall, 1) OVER w AS real_hourly_snowfall_delta_1h,
            m.real_hourly_snowfall - lag(m.real_hourly_snowfall, 24) OVER w AS real_hourly_snowfall_delta_24h,
            avg(m.real_hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_avg_24h,
            avg(m.real_hourly_snowfall) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_avg_7d,
            avg(m.real_hourly_snowfall) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_avg_14d,
            min(m.real_hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_min_24h,
            max(m.real_hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_max_24h,
            max(m.real_hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_range_24h,
            stddev(m.real_hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_std_24h,
            lag(m.real_hourly_snow_depth, 1) OVER w AS real_hourly_snow_depth_lag_1h,
            lag(m.real_hourly_snow_depth, 3) OVER w AS real_hourly_snow_depth_lag_3h,
            lag(m.real_hourly_snow_depth, 6) OVER w AS real_hourly_snow_depth_lag_6h,
            lag(m.real_hourly_snow_depth, 24) OVER w AS real_hourly_snow_depth_lag_24h,
            m.real_hourly_snow_depth - lag(m.real_hourly_snow_depth, 1) OVER w AS real_hourly_snow_depth_delta_1h,
            m.real_hourly_snow_depth - lag(m.real_hourly_snow_depth, 24) OVER w AS real_hourly_snow_depth_delta_24h,
            avg(m.real_hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_avg_24h,
            avg(m.real_hourly_snow_depth) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_avg_7d,
            avg(m.real_hourly_snow_depth) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_avg_14d,
            min(m.real_hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_min_24h,
            max(m.real_hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_max_24h,
            max(m.real_hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_range_24h,
            stddev(m.real_hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_std_24h,
            lag(m.real_hourly_dew_point_2m, 1) OVER w AS real_hourly_dew_point_2m_lag_1h,
            lag(m.real_hourly_dew_point_2m, 3) OVER w AS real_hourly_dew_point_2m_lag_3h,
            lag(m.real_hourly_dew_point_2m, 6) OVER w AS real_hourly_dew_point_2m_lag_6h,
            lag(m.real_hourly_dew_point_2m, 24) OVER w AS real_hourly_dew_point_2m_lag_24h,
            m.real_hourly_dew_point_2m - lag(m.real_hourly_dew_point_2m, 1) OVER w AS real_hourly_dew_point_2m_delta_1h,
            m.real_hourly_dew_point_2m - lag(m.real_hourly_dew_point_2m, 24) OVER w AS real_hourly_dew_point_2m_delta_24h,
            avg(m.real_hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_avg_24h,
            avg(m.real_hourly_dew_point_2m) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_avg_7d,
            avg(m.real_hourly_dew_point_2m) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_avg_14d,
            min(m.real_hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_min_24h,
            max(m.real_hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_max_24h,
            max(m.real_hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_range_24h,
            stddev(m.real_hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_std_24h,
            lag(m.real_hourly_relative_humidity_2m, 1) OVER w AS real_hourly_relative_humidity_2m_lag_1h,
            lag(m.real_hourly_relative_humidity_2m, 3) OVER w AS real_hourly_relative_humidity_2m_lag_3h,
            lag(m.real_hourly_relative_humidity_2m, 6) OVER w AS real_hourly_relative_humidity_2m_lag_6h,
            lag(m.real_hourly_relative_humidity_2m, 24) OVER w AS real_hourly_relative_humidity_2m_lag_24h,
            m.real_hourly_relative_humidity_2m - lag(m.real_hourly_relative_humidity_2m, 1) OVER w AS real_hourly_relative_humidity_2m_delta_1h,
            m.real_hourly_relative_humidity_2m - lag(m.real_hourly_relative_humidity_2m, 24) OVER w AS real_hourly_relative_humidity_2m_delta_24h,
            avg(m.real_hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_avg_24h,
            avg(m.real_hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_avg_7d,
            avg(m.real_hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_avg_14d,
            min(m.real_hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_min_24h,
            max(m.real_hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_max_24h,
            max(m.real_hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_range_24h,
            stddev(m.real_hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_std_24h,
            lag(m.real_hourly_cloud_cover, 1) OVER w AS real_hourly_cloud_cover_lag_1h,
            lag(m.real_hourly_cloud_cover, 3) OVER w AS real_hourly_cloud_cover_lag_3h,
            lag(m.real_hourly_cloud_cover, 6) OVER w AS real_hourly_cloud_cover_lag_6h,
            lag(m.real_hourly_cloud_cover, 24) OVER w AS real_hourly_cloud_cover_lag_24h,
            m.real_hourly_cloud_cover - lag(m.real_hourly_cloud_cover, 1) OVER w AS real_hourly_cloud_cover_delta_1h,
            m.real_hourly_cloud_cover - lag(m.real_hourly_cloud_cover, 24) OVER w AS real_hourly_cloud_cover_delta_24h,
            avg(m.real_hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_avg_24h,
            avg(m.real_hourly_cloud_cover) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_avg_7d,
            avg(m.real_hourly_cloud_cover) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_avg_14d,
            min(m.real_hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_min_24h,
            max(m.real_hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_max_24h,
            max(m.real_hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_range_24h,
            stddev(m.real_hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_std_24h,
            lag(m.real_hourly_wind_speed_10m, 1) OVER w AS real_hourly_wind_speed_10m_lag_1h,
            lag(m.real_hourly_wind_speed_10m, 3) OVER w AS real_hourly_wind_speed_10m_lag_3h,
            lag(m.real_hourly_wind_speed_10m, 6) OVER w AS real_hourly_wind_speed_10m_lag_6h,
            lag(m.real_hourly_wind_speed_10m, 24) OVER w AS real_hourly_wind_speed_10m_lag_24h,
            m.real_hourly_wind_speed_10m - lag(m.real_hourly_wind_speed_10m, 1) OVER w AS real_hourly_wind_speed_10m_delta_1h,
            m.real_hourly_wind_speed_10m - lag(m.real_hourly_wind_speed_10m, 24) OVER w AS real_hourly_wind_speed_10m_delta_24h,
            avg(m.real_hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_avg_24h,
            avg(m.real_hourly_wind_speed_10m) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_avg_7d,
            avg(m.real_hourly_wind_speed_10m) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_avg_14d,
            min(m.real_hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_min_24h,
            max(m.real_hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_max_24h,
            max(m.real_hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_range_24h,
            stddev(m.real_hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_std_24h,
            lag(m.real_hourly_soil_temperature_0_to_7cm, 1) OVER w AS real_hourly_soil_temperature_0_to_7cm_lag_1h,
            lag(m.real_hourly_soil_temperature_0_to_7cm, 3) OVER w AS real_hourly_soil_temperature_0_to_7cm_lag_3h,
            lag(m.real_hourly_soil_temperature_0_to_7cm, 6) OVER w AS real_hourly_soil_temperature_0_to_7cm_lag_6h,
            lag(m.real_hourly_soil_temperature_0_to_7cm, 24) OVER w AS real_hourly_soil_temperature_0_to_7cm_lag_24h,
            m.real_hourly_soil_temperature_0_to_7cm - lag(m.real_hourly_soil_temperature_0_to_7cm, 1) OVER w AS real_hourly_soil_temperature_0_to_7cm_delta_1h,
            m.real_hourly_soil_temperature_0_to_7cm - lag(m.real_hourly_soil_temperature_0_to_7cm, 24) OVER w AS real_hourly_soil_temperature_0_to_7cm_delta_24h,
            avg(m.real_hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_avg_24h,
            avg(m.real_hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_avg_7d,
            avg(m.real_hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_avg_14d,
            min(m.real_hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_min_24h,
            max(m.real_hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_max_24h,
            max(m.real_hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_range_24h,
            stddev(m.real_hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_std_24h,
            lag(m.real_hourly_soil_moisture_0_to_7cm, 1) OVER w AS real_hourly_soil_moisture_0_to_7cm_lag_1h,
            lag(m.real_hourly_soil_moisture_0_to_7cm, 3) OVER w AS real_hourly_soil_moisture_0_to_7cm_lag_3h,
            lag(m.real_hourly_soil_moisture_0_to_7cm, 6) OVER w AS real_hourly_soil_moisture_0_to_7cm_lag_6h,
            lag(m.real_hourly_soil_moisture_0_to_7cm, 24) OVER w AS real_hourly_soil_moisture_0_to_7cm_lag_24h,
            m.real_hourly_soil_moisture_0_to_7cm - lag(m.real_hourly_soil_moisture_0_to_7cm, 1) OVER w AS real_hourly_soil_moisture_0_to_7cm_delta_1h,
            m.real_hourly_soil_moisture_0_to_7cm - lag(m.real_hourly_soil_moisture_0_to_7cm, 24) OVER w AS real_hourly_soil_moisture_0_to_7cm_delta_24h,
            avg(m.real_hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_avg_24h,
            avg(m.real_hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_avg_7d,
            avg(m.real_hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_avg_14d,
            min(m.real_hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_min_24h,
            max(m.real_hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_max_24h,
            max(m.real_hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_range_24h,
            stddev(m.real_hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_std_24h,
            lag(m.real_hourly_soil_moisture_7_to_28cm, 1) OVER w AS real_hourly_soil_moisture_7_to_28cm_lag_1h,
            lag(m.real_hourly_soil_moisture_7_to_28cm, 3) OVER w AS real_hourly_soil_moisture_7_to_28cm_lag_3h,
            lag(m.real_hourly_soil_moisture_7_to_28cm, 6) OVER w AS real_hourly_soil_moisture_7_to_28cm_lag_6h,
            lag(m.real_hourly_soil_moisture_7_to_28cm, 24) OVER w AS real_hourly_soil_moisture_7_to_28cm_lag_24h,
            m.real_hourly_soil_moisture_7_to_28cm - lag(m.real_hourly_soil_moisture_7_to_28cm, 1) OVER w AS real_hourly_soil_moisture_7_to_28cm_delta_1h,
            m.real_hourly_soil_moisture_7_to_28cm - lag(m.real_hourly_soil_moisture_7_to_28cm, 24) OVER w AS real_hourly_soil_moisture_7_to_28cm_delta_24h,
            avg(m.real_hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_avg_24h,
            avg(m.real_hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_avg_7d,
            avg(m.real_hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_avg_14d,
            min(m.real_hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_min_24h,
            max(m.real_hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_max_24h,
            max(m.real_hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_range_24h,
            stddev(m.real_hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_std_24h,
            lag(m.real_hourly_soil_temperature_7_to_28cm, 1) OVER w AS real_hourly_soil_temperature_7_to_28cm_lag_1h,
            lag(m.real_hourly_soil_temperature_7_to_28cm, 3) OVER w AS real_hourly_soil_temperature_7_to_28cm_lag_3h,
            lag(m.real_hourly_soil_temperature_7_to_28cm, 6) OVER w AS real_hourly_soil_temperature_7_to_28cm_lag_6h,
            lag(m.real_hourly_soil_temperature_7_to_28cm, 24) OVER w AS real_hourly_soil_temperature_7_to_28cm_lag_24h,
            m.real_hourly_soil_temperature_7_to_28cm - lag(m.real_hourly_soil_temperature_7_to_28cm, 1) OVER w AS real_hourly_soil_temperature_7_to_28cm_delta_1h,
            m.real_hourly_soil_temperature_7_to_28cm - lag(m.real_hourly_soil_temperature_7_to_28cm, 24) OVER w AS real_hourly_soil_temperature_7_to_28cm_delta_24h,
            avg(m.real_hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_avg_24h,
            avg(m.real_hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_avg_7d,
            avg(m.real_hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_avg_14d,
            min(m.real_hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_min_24h,
            max(m.real_hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_max_24h,
            max(m.real_hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_range_24h,
            stddev(m.real_hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_std_24h,
            lag(m.real_hourly_soil_moisture_28_to_100cm, 1) OVER w AS real_hourly_soil_moisture_28_to_100cm_lag_1h,
            lag(m.real_hourly_soil_moisture_28_to_100cm, 3) OVER w AS real_hourly_soil_moisture_28_to_100cm_lag_3h,
            lag(m.real_hourly_soil_moisture_28_to_100cm, 6) OVER w AS real_hourly_soil_moisture_28_to_100cm_lag_6h,
            lag(m.real_hourly_soil_moisture_28_to_100cm, 24) OVER w AS real_hourly_soil_moisture_28_to_100cm_lag_24h,
            m.real_hourly_soil_moisture_28_to_100cm - lag(m.real_hourly_soil_moisture_28_to_100cm, 1) OVER w AS real_hourly_soil_moisture_28_to_100cm_delta_1h,
            m.real_hourly_soil_moisture_28_to_100cm - lag(m.real_hourly_soil_moisture_28_to_100cm, 24) OVER w AS real_hourly_soil_moisture_28_to_100cm_delta_24h,
            avg(m.real_hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_avg_24h,
            avg(m.real_hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_avg_7d,
            avg(m.real_hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_avg_14d,
            min(m.real_hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_min_24h,
            max(m.real_hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_max_24h,
            max(m.real_hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_range_24h,
            stddev(m.real_hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_std_24h,
            lag(m.real_hourly_soil_moisture_100_to_255cm, 1) OVER w AS real_hourly_soil_moisture_100_to_255cm_lag_1h,
            lag(m.real_hourly_soil_moisture_100_to_255cm, 3) OVER w AS real_hourly_soil_moisture_100_to_255cm_lag_3h,
            lag(m.real_hourly_soil_moisture_100_to_255cm, 6) OVER w AS real_hourly_soil_moisture_100_to_255cm_lag_6h,
            lag(m.real_hourly_soil_moisture_100_to_255cm, 24) OVER w AS real_hourly_soil_moisture_100_to_255cm_lag_24h,
            m.real_hourly_soil_moisture_100_to_255cm - lag(m.real_hourly_soil_moisture_100_to_255cm, 1) OVER w AS real_hourly_soil_moisture_100_to_255cm_delta_1h,
            m.real_hourly_soil_moisture_100_to_255cm - lag(m.real_hourly_soil_moisture_100_to_255cm, 24) OVER w AS real_hourly_soil_moisture_100_to_255cm_delta_24h,
            avg(m.real_hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_avg_24h,
            avg(m.real_hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_avg_7d,
            avg(m.real_hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_avg_14d,
            min(m.real_hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_min_24h,
            max(m.real_hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_max_24h,
            max(m.real_hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_range_24h,
            stddev(m.real_hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_std_24h,
            lag(m.real_hourly_soil_temperature_28_to_100cm, 1) OVER w AS real_hourly_soil_temperature_28_to_100cm_lag_1h,
            lag(m.real_hourly_soil_temperature_28_to_100cm, 3) OVER w AS real_hourly_soil_temperature_28_to_100cm_lag_3h,
            lag(m.real_hourly_soil_temperature_28_to_100cm, 6) OVER w AS real_hourly_soil_temperature_28_to_100cm_lag_6h,
            lag(m.real_hourly_soil_temperature_28_to_100cm, 24) OVER w AS real_hourly_soil_temperature_28_to_100cm_lag_24h,
            m.real_hourly_soil_temperature_28_to_100cm - lag(m.real_hourly_soil_temperature_28_to_100cm, 1) OVER w AS real_hourly_soil_temperature_28_to_100cm_delta_1h,
            m.real_hourly_soil_temperature_28_to_100cm - lag(m.real_hourly_soil_temperature_28_to_100cm, 24) OVER w AS real_hourly_soil_temperature_28_to_100cm_delta_24h,
            avg(m.real_hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_avg_24h,
            avg(m.real_hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_avg_7d,
            avg(m.real_hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_avg_14d,
            min(m.real_hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_min_24h,
            max(m.real_hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_max_24h,
            max(m.real_hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_range_24h,
            stddev(m.real_hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_std_24h,
            lag(m.real_hourly_soil_temperature_100_to_255cm, 1) OVER w AS real_hourly_soil_temperature_100_to_255cm_lag_1h,
            lag(m.real_hourly_soil_temperature_100_to_255cm, 3) OVER w AS real_hourly_soil_temperature_100_to_255cm_lag_3h,
            lag(m.real_hourly_soil_temperature_100_to_255cm, 6) OVER w AS real_hourly_soil_temperature_100_to_255cm_lag_6h,
            lag(m.real_hourly_soil_temperature_100_to_255cm, 24) OVER w AS real_hourly_soil_temperature_100_to_255cm_lag_24h,
            m.real_hourly_soil_temperature_100_to_255cm - lag(m.real_hourly_soil_temperature_100_to_255cm, 1) OVER w AS real_hourly_soil_temperature_100_to_255cm_delta_1h,
            m.real_hourly_soil_temperature_100_to_255cm - lag(m.real_hourly_soil_temperature_100_to_255cm, 24) OVER w AS real_hourly_soil_temperature_100_to_255cm_delta_24h,
            avg(m.real_hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_avg_24h,
            avg(m.real_hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_avg_7d,
            avg(m.real_hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_avg_14d,
            min(m.real_hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_min_24h,
            max(m.real_hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_max_24h,
            max(m.real_hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_range_24h,
            stddev(m.real_hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_std_24h,
            lag(m.real_daily_temperature_2m_mean, 1) OVER w AS real_daily_temperature_2m_mean_lag_1h,
            lag(m.real_daily_temperature_2m_mean, 3) OVER w AS real_daily_temperature_2m_mean_lag_3h,
            lag(m.real_daily_temperature_2m_mean, 6) OVER w AS real_daily_temperature_2m_mean_lag_6h,
            lag(m.real_daily_temperature_2m_mean, 24) OVER w AS real_daily_temperature_2m_mean_lag_24h,
            m.real_daily_temperature_2m_mean - lag(m.real_daily_temperature_2m_mean, 1) OVER w AS real_daily_temperature_2m_mean_delta_1h,
            m.real_daily_temperature_2m_mean - lag(m.real_daily_temperature_2m_mean, 24) OVER w AS real_daily_temperature_2m_mean_delta_24h,
            avg(m.real_daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_avg_24h,
            avg(m.real_daily_temperature_2m_mean) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_avg_7d,
            avg(m.real_daily_temperature_2m_mean) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_avg_14d,
            min(m.real_daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_min_24h,
            max(m.real_daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_max_24h,
            max(m.real_daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_range_24h,
            stddev(m.real_daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_std_24h,
            lag(m.real_daily_temperature_2m_max, 1) OVER w AS real_daily_temperature_2m_max_lag_1h,
            lag(m.real_daily_temperature_2m_max, 3) OVER w AS real_daily_temperature_2m_max_lag_3h,
            lag(m.real_daily_temperature_2m_max, 6) OVER w AS real_daily_temperature_2m_max_lag_6h,
            lag(m.real_daily_temperature_2m_max, 24) OVER w AS real_daily_temperature_2m_max_lag_24h,
            m.real_daily_temperature_2m_max - lag(m.real_daily_temperature_2m_max, 1) OVER w AS real_daily_temperature_2m_max_delta_1h,
            m.real_daily_temperature_2m_max - lag(m.real_daily_temperature_2m_max, 24) OVER w AS real_daily_temperature_2m_max_delta_24h,
            avg(m.real_daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_avg_24h,
            avg(m.real_daily_temperature_2m_max) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_avg_7d,
            avg(m.real_daily_temperature_2m_max) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_avg_14d,
            min(m.real_daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_min_24h,
            max(m.real_daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_max_24h,
            max(m.real_daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_range_24h,
            stddev(m.real_daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_std_24h,
            lag(m.real_daily_temperature_2m_min, 1) OVER w AS real_daily_temperature_2m_min_lag_1h,
            lag(m.real_daily_temperature_2m_min, 3) OVER w AS real_daily_temperature_2m_min_lag_3h,
            lag(m.real_daily_temperature_2m_min, 6) OVER w AS real_daily_temperature_2m_min_lag_6h,
            lag(m.real_daily_temperature_2m_min, 24) OVER w AS real_daily_temperature_2m_min_lag_24h,
            m.real_daily_temperature_2m_min - lag(m.real_daily_temperature_2m_min, 1) OVER w AS real_daily_temperature_2m_min_delta_1h,
            m.real_daily_temperature_2m_min - lag(m.real_daily_temperature_2m_min, 24) OVER w AS real_daily_temperature_2m_min_delta_24h,
            avg(m.real_daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_avg_24h,
            avg(m.real_daily_temperature_2m_min) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_avg_7d,
            avg(m.real_daily_temperature_2m_min) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_avg_14d,
            min(m.real_daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_min_24h,
            max(m.real_daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_max_24h,
            max(m.real_daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_range_24h,
            stddev(m.real_daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_std_24h,
            lag(m.real_daily_sunshine_duration, 1) OVER w AS real_daily_sunshine_duration_lag_1h,
            lag(m.real_daily_sunshine_duration, 3) OVER w AS real_daily_sunshine_duration_lag_3h,
            lag(m.real_daily_sunshine_duration, 6) OVER w AS real_daily_sunshine_duration_lag_6h,
            lag(m.real_daily_sunshine_duration, 24) OVER w AS real_daily_sunshine_duration_lag_24h,
            m.real_daily_sunshine_duration - lag(m.real_daily_sunshine_duration, 1) OVER w AS real_daily_sunshine_duration_delta_1h,
            m.real_daily_sunshine_duration - lag(m.real_daily_sunshine_duration, 24) OVER w AS real_daily_sunshine_duration_delta_24h,
            avg(m.real_daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_avg_24h,
            avg(m.real_daily_sunshine_duration) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_avg_7d,
            avg(m.real_daily_sunshine_duration) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_avg_14d,
            min(m.real_daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_min_24h,
            max(m.real_daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_max_24h,
            max(m.real_daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_range_24h,
            stddev(m.real_daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_std_24h,
            lag(m.real_daily_precipitation_sum, 1) OVER w AS real_daily_precipitation_sum_lag_1h,
            lag(m.real_daily_precipitation_sum, 3) OVER w AS real_daily_precipitation_sum_lag_3h,
            lag(m.real_daily_precipitation_sum, 6) OVER w AS real_daily_precipitation_sum_lag_6h,
            lag(m.real_daily_precipitation_sum, 24) OVER w AS real_daily_precipitation_sum_lag_24h,
            m.real_daily_precipitation_sum - lag(m.real_daily_precipitation_sum, 1) OVER w AS real_daily_precipitation_sum_delta_1h,
            m.real_daily_precipitation_sum - lag(m.real_daily_precipitation_sum, 24) OVER w AS real_daily_precipitation_sum_delta_24h,
            avg(m.real_daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_avg_24h,
            avg(m.real_daily_precipitation_sum) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_avg_7d,
            avg(m.real_daily_precipitation_sum) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_avg_14d,
            min(m.real_daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_min_24h,
            max(m.real_daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_max_24h,
            max(m.real_daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_range_24h,
            stddev(m.real_daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_std_24h,
            lag(m.real_daily_rain_sum, 1) OVER w AS real_daily_rain_sum_lag_1h,
            lag(m.real_daily_rain_sum, 3) OVER w AS real_daily_rain_sum_lag_3h,
            lag(m.real_daily_rain_sum, 6) OVER w AS real_daily_rain_sum_lag_6h,
            lag(m.real_daily_rain_sum, 24) OVER w AS real_daily_rain_sum_lag_24h,
            m.real_daily_rain_sum - lag(m.real_daily_rain_sum, 1) OVER w AS real_daily_rain_sum_delta_1h,
            m.real_daily_rain_sum - lag(m.real_daily_rain_sum, 24) OVER w AS real_daily_rain_sum_delta_24h,
            avg(m.real_daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_avg_24h,
            avg(m.real_daily_rain_sum) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_avg_7d,
            avg(m.real_daily_rain_sum) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_avg_14d,
            min(m.real_daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_min_24h,
            max(m.real_daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_max_24h,
            max(m.real_daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_range_24h,
            stddev(m.real_daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_std_24h,
            lag(m.real_daily_snowfall_sum, 1) OVER w AS real_daily_snowfall_sum_lag_1h,
            lag(m.real_daily_snowfall_sum, 3) OVER w AS real_daily_snowfall_sum_lag_3h,
            lag(m.real_daily_snowfall_sum, 6) OVER w AS real_daily_snowfall_sum_lag_6h,
            lag(m.real_daily_snowfall_sum, 24) OVER w AS real_daily_snowfall_sum_lag_24h,
            m.real_daily_snowfall_sum - lag(m.real_daily_snowfall_sum, 1) OVER w AS real_daily_snowfall_sum_delta_1h,
            m.real_daily_snowfall_sum - lag(m.real_daily_snowfall_sum, 24) OVER w AS real_daily_snowfall_sum_delta_24h,
            avg(m.real_daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_avg_24h,
            avg(m.real_daily_snowfall_sum) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_avg_7d,
            avg(m.real_daily_snowfall_sum) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_avg_14d,
            min(m.real_daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_min_24h,
            max(m.real_daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_max_24h,
            max(m.real_daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_range_24h,
            stddev(m.real_daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_std_24h,
            lag(m.real_daily_shortwave_radiation_sum, 1) OVER w AS real_daily_shortwave_radiation_sum_lag_1h,
            lag(m.real_daily_shortwave_radiation_sum, 3) OVER w AS real_daily_shortwave_radiation_sum_lag_3h,
            lag(m.real_daily_shortwave_radiation_sum, 6) OVER w AS real_daily_shortwave_radiation_sum_lag_6h,
            lag(m.real_daily_shortwave_radiation_sum, 24) OVER w AS real_daily_shortwave_radiation_sum_lag_24h,
            m.real_daily_shortwave_radiation_sum - lag(m.real_daily_shortwave_radiation_sum, 1) OVER w AS real_daily_shortwave_radiation_sum_delta_1h,
            m.real_daily_shortwave_radiation_sum - lag(m.real_daily_shortwave_radiation_sum, 24) OVER w AS real_daily_shortwave_radiation_sum_delta_24h,
            avg(m.real_daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_avg_24h,
            avg(m.real_daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_avg_7d,
            avg(m.real_daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_avg_14d,
            min(m.real_daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_min_24h,
            max(m.real_daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_max_24h,
            max(m.real_daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_range_24h,
            stddev(m.real_daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_std_24h,
            lag(m.real_daily_et0_fao_evapotranspiration, 1) OVER w AS real_daily_et0_fao_evapotranspiration_lag_1h,
            lag(m.real_daily_et0_fao_evapotranspiration, 3) OVER w AS real_daily_et0_fao_evapotranspiration_lag_3h,
            lag(m.real_daily_et0_fao_evapotranspiration, 6) OVER w AS real_daily_et0_fao_evapotranspiration_lag_6h,
            lag(m.real_daily_et0_fao_evapotranspiration, 24) OVER w AS real_daily_et0_fao_evapotranspiration_lag_24h,
            m.real_daily_et0_fao_evapotranspiration - lag(m.real_daily_et0_fao_evapotranspiration, 1) OVER w AS real_daily_et0_fao_evapotranspiration_delta_1h,
            m.real_daily_et0_fao_evapotranspiration - lag(m.real_daily_et0_fao_evapotranspiration, 24) OVER w AS real_daily_et0_fao_evapotranspiration_delta_24h,
            avg(m.real_daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_avg_24h,
            avg(m.real_daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_avg_7d,
            avg(m.real_daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_avg_14d,
            min(m.real_daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_min_24h,
            max(m.real_daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_max_24h,
            max(m.real_daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_range_24h,
            stddev(m.real_daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_std_24h,
            lag(m.real_daily_wind_speed_10m_max, 1) OVER w AS real_daily_wind_speed_10m_max_lag_1h,
            lag(m.real_daily_wind_speed_10m_max, 3) OVER w AS real_daily_wind_speed_10m_max_lag_3h,
            lag(m.real_daily_wind_speed_10m_max, 6) OVER w AS real_daily_wind_speed_10m_max_lag_6h,
            lag(m.real_daily_wind_speed_10m_max, 24) OVER w AS real_daily_wind_speed_10m_max_lag_24h,
            m.real_daily_wind_speed_10m_max - lag(m.real_daily_wind_speed_10m_max, 1) OVER w AS real_daily_wind_speed_10m_max_delta_1h,
            m.real_daily_wind_speed_10m_max - lag(m.real_daily_wind_speed_10m_max, 24) OVER w AS real_daily_wind_speed_10m_max_delta_24h,
            avg(m.real_daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_avg_24h,
            avg(m.real_daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_avg_7d,
            avg(m.real_daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_avg_14d,
            min(m.real_daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_min_24h,
            max(m.real_daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_max_24h,
            max(m.real_daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min(m.real_daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_range_24h,
            stddev(m.real_daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_std_24h
           FROM open_meteo.forecast_error m
          WINDOW w AS (PARTITION BY m.resource_eic ORDER BY m."timestamp")
        )
 SELECT "timestamp",
    date,
    resource_eic,
    real_hourly_temperature_2m,
    real_hourly_et0_fao_evapotranspiration,
    real_hourly_rain,
    real_hourly_snowfall,
    real_hourly_snow_depth,
    real_hourly_dew_point_2m,
    real_hourly_relative_humidity_2m,
    real_hourly_weather_code,
    real_hourly_cloud_cover,
    real_hourly_wind_speed_10m,
    real_hourly_soil_temperature_0_to_7cm,
    real_hourly_soil_moisture_0_to_7cm,
    real_hourly_soil_moisture_7_to_28cm,
    real_hourly_soil_temperature_7_to_28cm,
    real_hourly_soil_moisture_28_to_100cm,
    real_hourly_soil_moisture_100_to_255cm,
    real_hourly_soil_temperature_28_to_100cm,
    real_hourly_soil_temperature_100_to_255cm,
    real_daily_weather_code,
    real_daily_temperature_2m_mean,
    real_daily_temperature_2m_max,
    real_daily_temperature_2m_min,
    real_daily_sunshine_duration,
    real_daily_sunrise,
    real_daily_sunset,
    real_daily_precipitation_sum,
    real_daily_rain_sum,
    real_daily_snowfall_sum,
    real_daily_shortwave_radiation_sum,
    real_daily_et0_fao_evapotranspiration,
    real_daily_wind_speed_10m_max,
    forecast_hourly_temperature_2m,
    forecast_hourly_et0_fao_evapotranspiration,
    forecast_hourly_rain,
    forecast_hourly_snowfall,
    forecast_hourly_snow_depth,
    forecast_hourly_dew_point_2m,
    forecast_hourly_relative_humidity_2m,
    forecast_hourly_weather_code,
    forecast_hourly_cloud_cover,
    forecast_hourly_wind_speed_10m,
    forecast_hourly_soil_temperature_0_to_7cm,
    forecast_hourly_soil_moisture_0_to_7cm,
    forecast_hourly_soil_moisture_7_to_28cm,
    forecast_hourly_soil_temperature_7_to_28cm,
    forecast_hourly_soil_moisture_28_to_100cm,
    forecast_hourly_soil_moisture_100_to_255cm,
    forecast_hourly_soil_temperature_28_to_100cm,
    forecast_hourly_soil_temperature_100_to_255cm,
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
    forecast_daily_wind_speed_10m_max,
    hourly_temperature_2m_error,
    hourly_et0_fao_evapotranspiration_error,
    hourly_rain_error,
    hourly_snowfall_error,
    hourly_snow_depth_error,
    hourly_dew_point_2m_error,
    hourly_relative_humidity_2m_error,
    hourly_weather_code_error,
    hourly_cloud_cover_error,
    hourly_wind_speed_10m_error,
    hourly_soil_temperature_0_to_7cm_error,
    hourly_soil_moisture_0_to_7cm_error,
    hourly_soil_moisture_7_to_28cm_error,
    hourly_soil_temperature_7_to_28cm_error,
    hourly_soil_moisture_28_to_100cm_error,
    hourly_soil_moisture_100_to_255cm_error,
    hourly_soil_temperature_28_to_100cm_error,
    hourly_soil_temperature_100_to_255cm_error,
    daily_weather_code_error,
    daily_temperature_2m_mean_error,
    daily_temperature_2m_max_error,
    daily_temperature_2m_min_error,
    daily_sunshine_duration_error,
    daily_sunrise_error,
    daily_sunset_error,
    daily_precipitation_sum_error,
    daily_rain_sum_error,
    daily_snowfall_sum_error,
    daily_shortwave_radiation_sum_error,
    daily_et0_fao_evapotranspiration_error,
    daily_wind_speed_10m_max_error,
    hour,
    day_of_year,
    month,
    hour_sin,
    hour_cos,
    doy_sin,
    doy_cos,
    month_sin,
    month_cos,
    real_hourly_temperature_2m_lag_1h,
    real_hourly_temperature_2m_lag_3h,
    real_hourly_temperature_2m_lag_6h,
    real_hourly_temperature_2m_lag_24h,
    real_hourly_temperature_2m_delta_1h,
    real_hourly_temperature_2m_delta_24h,
    real_hourly_temperature_2m_avg_24h,
    real_hourly_temperature_2m_avg_7d,
    real_hourly_temperature_2m_avg_14d,
    real_hourly_temperature_2m_min_24h,
    real_hourly_temperature_2m_max_24h,
    real_hourly_temperature_2m_range_24h,
    real_hourly_temperature_2m_std_24h,
    real_hourly_et0_fao_evapotranspiration_lag_1h,
    real_hourly_et0_fao_evapotranspiration_lag_3h,
    real_hourly_et0_fao_evapotranspiration_lag_6h,
    real_hourly_et0_fao_evapotranspiration_lag_24h,
    real_hourly_et0_fao_evapotranspiration_delta_1h,
    real_hourly_et0_fao_evapotranspiration_delta_24h,
    real_hourly_et0_fao_evapotranspiration_avg_24h,
    real_hourly_et0_fao_evapotranspiration_avg_7d,
    real_hourly_et0_fao_evapotranspiration_avg_14d,
    real_hourly_et0_fao_evapotranspiration_min_24h,
    real_hourly_et0_fao_evapotranspiration_max_24h,
    real_hourly_et0_fao_evapotranspiration_range_24h,
    real_hourly_et0_fao_evapotranspiration_std_24h,
    real_hourly_rain_lag_1h,
    real_hourly_rain_lag_3h,
    real_hourly_rain_lag_6h,
    real_hourly_rain_lag_24h,
    real_hourly_rain_delta_1h,
    real_hourly_rain_delta_24h,
    real_hourly_rain_avg_24h,
    real_hourly_rain_avg_7d,
    real_hourly_rain_avg_14d,
    real_hourly_rain_min_24h,
    real_hourly_rain_max_24h,
    real_hourly_rain_range_24h,
    real_hourly_rain_std_24h,
    real_hourly_snowfall_lag_1h,
    real_hourly_snowfall_lag_3h,
    real_hourly_snowfall_lag_6h,
    real_hourly_snowfall_lag_24h,
    real_hourly_snowfall_delta_1h,
    real_hourly_snowfall_delta_24h,
    real_hourly_snowfall_avg_24h,
    real_hourly_snowfall_avg_7d,
    real_hourly_snowfall_avg_14d,
    real_hourly_snowfall_min_24h,
    real_hourly_snowfall_max_24h,
    real_hourly_snowfall_range_24h,
    real_hourly_snowfall_std_24h,
    real_hourly_snow_depth_lag_1h,
    real_hourly_snow_depth_lag_3h,
    real_hourly_snow_depth_lag_6h,
    real_hourly_snow_depth_lag_24h,
    real_hourly_snow_depth_delta_1h,
    real_hourly_snow_depth_delta_24h,
    real_hourly_snow_depth_avg_24h,
    real_hourly_snow_depth_avg_7d,
    real_hourly_snow_depth_avg_14d,
    real_hourly_snow_depth_min_24h,
    real_hourly_snow_depth_max_24h,
    real_hourly_snow_depth_range_24h,
    real_hourly_snow_depth_std_24h,
    real_hourly_dew_point_2m_lag_1h,
    real_hourly_dew_point_2m_lag_3h,
    real_hourly_dew_point_2m_lag_6h,
    real_hourly_dew_point_2m_lag_24h,
    real_hourly_dew_point_2m_delta_1h,
    real_hourly_dew_point_2m_delta_24h,
    real_hourly_dew_point_2m_avg_24h,
    real_hourly_dew_point_2m_avg_7d,
    real_hourly_dew_point_2m_avg_14d,
    real_hourly_dew_point_2m_min_24h,
    real_hourly_dew_point_2m_max_24h,
    real_hourly_dew_point_2m_range_24h,
    real_hourly_dew_point_2m_std_24h,
    real_hourly_relative_humidity_2m_lag_1h,
    real_hourly_relative_humidity_2m_lag_3h,
    real_hourly_relative_humidity_2m_lag_6h,
    real_hourly_relative_humidity_2m_lag_24h,
    real_hourly_relative_humidity_2m_delta_1h,
    real_hourly_relative_humidity_2m_delta_24h,
    real_hourly_relative_humidity_2m_avg_24h,
    real_hourly_relative_humidity_2m_avg_7d,
    real_hourly_relative_humidity_2m_avg_14d,
    real_hourly_relative_humidity_2m_min_24h,
    real_hourly_relative_humidity_2m_max_24h,
    real_hourly_relative_humidity_2m_range_24h,
    real_hourly_relative_humidity_2m_std_24h,
    real_hourly_cloud_cover_lag_1h,
    real_hourly_cloud_cover_lag_3h,
    real_hourly_cloud_cover_lag_6h,
    real_hourly_cloud_cover_lag_24h,
    real_hourly_cloud_cover_delta_1h,
    real_hourly_cloud_cover_delta_24h,
    real_hourly_cloud_cover_avg_24h,
    real_hourly_cloud_cover_avg_7d,
    real_hourly_cloud_cover_avg_14d,
    real_hourly_cloud_cover_min_24h,
    real_hourly_cloud_cover_max_24h,
    real_hourly_cloud_cover_range_24h,
    real_hourly_cloud_cover_std_24h,
    real_hourly_wind_speed_10m_lag_1h,
    real_hourly_wind_speed_10m_lag_3h,
    real_hourly_wind_speed_10m_lag_6h,
    real_hourly_wind_speed_10m_lag_24h,
    real_hourly_wind_speed_10m_delta_1h,
    real_hourly_wind_speed_10m_delta_24h,
    real_hourly_wind_speed_10m_avg_24h,
    real_hourly_wind_speed_10m_avg_7d,
    real_hourly_wind_speed_10m_avg_14d,
    real_hourly_wind_speed_10m_min_24h,
    real_hourly_wind_speed_10m_max_24h,
    real_hourly_wind_speed_10m_range_24h,
    real_hourly_wind_speed_10m_std_24h,
    real_hourly_soil_temperature_0_to_7cm_lag_1h,
    real_hourly_soil_temperature_0_to_7cm_lag_3h,
    real_hourly_soil_temperature_0_to_7cm_lag_6h,
    real_hourly_soil_temperature_0_to_7cm_lag_24h,
    real_hourly_soil_temperature_0_to_7cm_delta_1h,
    real_hourly_soil_temperature_0_to_7cm_delta_24h,
    real_hourly_soil_temperature_0_to_7cm_avg_24h,
    real_hourly_soil_temperature_0_to_7cm_avg_7d,
    real_hourly_soil_temperature_0_to_7cm_avg_14d,
    real_hourly_soil_temperature_0_to_7cm_min_24h,
    real_hourly_soil_temperature_0_to_7cm_max_24h,
    real_hourly_soil_temperature_0_to_7cm_range_24h,
    real_hourly_soil_temperature_0_to_7cm_std_24h,
    real_hourly_soil_moisture_0_to_7cm_lag_1h,
    real_hourly_soil_moisture_0_to_7cm_lag_3h,
    real_hourly_soil_moisture_0_to_7cm_lag_6h,
    real_hourly_soil_moisture_0_to_7cm_lag_24h,
    real_hourly_soil_moisture_0_to_7cm_delta_1h,
    real_hourly_soil_moisture_0_to_7cm_delta_24h,
    real_hourly_soil_moisture_0_to_7cm_avg_24h,
    real_hourly_soil_moisture_0_to_7cm_avg_7d,
    real_hourly_soil_moisture_0_to_7cm_avg_14d,
    real_hourly_soil_moisture_0_to_7cm_min_24h,
    real_hourly_soil_moisture_0_to_7cm_max_24h,
    real_hourly_soil_moisture_0_to_7cm_range_24h,
    real_hourly_soil_moisture_0_to_7cm_std_24h,
    real_hourly_soil_moisture_7_to_28cm_lag_1h,
    real_hourly_soil_moisture_7_to_28cm_lag_3h,
    real_hourly_soil_moisture_7_to_28cm_lag_6h,
    real_hourly_soil_moisture_7_to_28cm_lag_24h,
    real_hourly_soil_moisture_7_to_28cm_delta_1h,
    real_hourly_soil_moisture_7_to_28cm_delta_24h,
    real_hourly_soil_moisture_7_to_28cm_avg_24h,
    real_hourly_soil_moisture_7_to_28cm_avg_7d,
    real_hourly_soil_moisture_7_to_28cm_avg_14d,
    real_hourly_soil_moisture_7_to_28cm_min_24h,
    real_hourly_soil_moisture_7_to_28cm_max_24h,
    real_hourly_soil_moisture_7_to_28cm_range_24h,
    real_hourly_soil_moisture_7_to_28cm_std_24h,
    real_hourly_soil_temperature_7_to_28cm_lag_1h,
    real_hourly_soil_temperature_7_to_28cm_lag_3h,
    real_hourly_soil_temperature_7_to_28cm_lag_6h,
    real_hourly_soil_temperature_7_to_28cm_lag_24h,
    real_hourly_soil_temperature_7_to_28cm_delta_1h,
    real_hourly_soil_temperature_7_to_28cm_delta_24h,
    real_hourly_soil_temperature_7_to_28cm_avg_24h,
    real_hourly_soil_temperature_7_to_28cm_avg_7d,
    real_hourly_soil_temperature_7_to_28cm_avg_14d,
    real_hourly_soil_temperature_7_to_28cm_min_24h,
    real_hourly_soil_temperature_7_to_28cm_max_24h,
    real_hourly_soil_temperature_7_to_28cm_range_24h,
    real_hourly_soil_temperature_7_to_28cm_std_24h,
    real_hourly_soil_moisture_28_to_100cm_lag_1h,
    real_hourly_soil_moisture_28_to_100cm_lag_3h,
    real_hourly_soil_moisture_28_to_100cm_lag_6h,
    real_hourly_soil_moisture_28_to_100cm_lag_24h,
    real_hourly_soil_moisture_28_to_100cm_delta_1h,
    real_hourly_soil_moisture_28_to_100cm_delta_24h,
    real_hourly_soil_moisture_28_to_100cm_avg_24h,
    real_hourly_soil_moisture_28_to_100cm_avg_7d,
    real_hourly_soil_moisture_28_to_100cm_avg_14d,
    real_hourly_soil_moisture_28_to_100cm_min_24h,
    real_hourly_soil_moisture_28_to_100cm_max_24h,
    real_hourly_soil_moisture_28_to_100cm_range_24h,
    real_hourly_soil_moisture_28_to_100cm_std_24h,
    real_hourly_soil_moisture_100_to_255cm_lag_1h,
    real_hourly_soil_moisture_100_to_255cm_lag_3h,
    real_hourly_soil_moisture_100_to_255cm_lag_6h,
    real_hourly_soil_moisture_100_to_255cm_lag_24h,
    real_hourly_soil_moisture_100_to_255cm_delta_1h,
    real_hourly_soil_moisture_100_to_255cm_delta_24h,
    real_hourly_soil_moisture_100_to_255cm_avg_24h,
    real_hourly_soil_moisture_100_to_255cm_avg_7d,
    real_hourly_soil_moisture_100_to_255cm_avg_14d,
    real_hourly_soil_moisture_100_to_255cm_min_24h,
    real_hourly_soil_moisture_100_to_255cm_max_24h,
    real_hourly_soil_moisture_100_to_255cm_range_24h,
    real_hourly_soil_moisture_100_to_255cm_std_24h,
    real_hourly_soil_temperature_28_to_100cm_lag_1h,
    real_hourly_soil_temperature_28_to_100cm_lag_3h,
    real_hourly_soil_temperature_28_to_100cm_lag_6h,
    real_hourly_soil_temperature_28_to_100cm_lag_24h,
    real_hourly_soil_temperature_28_to_100cm_delta_1h,
    real_hourly_soil_temperature_28_to_100cm_delta_24h,
    real_hourly_soil_temperature_28_to_100cm_avg_24h,
    real_hourly_soil_temperature_28_to_100cm_avg_7d,
    real_hourly_soil_temperature_28_to_100cm_avg_14d,
    real_hourly_soil_temperature_28_to_100cm_min_24h,
    real_hourly_soil_temperature_28_to_100cm_max_24h,
    real_hourly_soil_temperature_28_to_100cm_range_24h,
    real_hourly_soil_temperature_28_to_100cm_std_24h,
    real_hourly_soil_temperature_100_to_255cm_lag_1h,
    real_hourly_soil_temperature_100_to_255cm_lag_3h,
    real_hourly_soil_temperature_100_to_255cm_lag_6h,
    real_hourly_soil_temperature_100_to_255cm_lag_24h,
    real_hourly_soil_temperature_100_to_255cm_delta_1h,
    real_hourly_soil_temperature_100_to_255cm_delta_24h,
    real_hourly_soil_temperature_100_to_255cm_avg_24h,
    real_hourly_soil_temperature_100_to_255cm_avg_7d,
    real_hourly_soil_temperature_100_to_255cm_avg_14d,
    real_hourly_soil_temperature_100_to_255cm_min_24h,
    real_hourly_soil_temperature_100_to_255cm_max_24h,
    real_hourly_soil_temperature_100_to_255cm_range_24h,
    real_hourly_soil_temperature_100_to_255cm_std_24h,
    real_daily_temperature_2m_mean_lag_1h,
    real_daily_temperature_2m_mean_lag_3h,
    real_daily_temperature_2m_mean_lag_6h,
    real_daily_temperature_2m_mean_lag_24h,
    real_daily_temperature_2m_mean_delta_1h,
    real_daily_temperature_2m_mean_delta_24h,
    real_daily_temperature_2m_mean_avg_24h,
    real_daily_temperature_2m_mean_avg_7d,
    real_daily_temperature_2m_mean_avg_14d,
    real_daily_temperature_2m_mean_min_24h,
    real_daily_temperature_2m_mean_max_24h,
    real_daily_temperature_2m_mean_range_24h,
    real_daily_temperature_2m_mean_std_24h,
    real_daily_temperature_2m_max_lag_1h,
    real_daily_temperature_2m_max_lag_3h,
    real_daily_temperature_2m_max_lag_6h,
    real_daily_temperature_2m_max_lag_24h,
    real_daily_temperature_2m_max_delta_1h,
    real_daily_temperature_2m_max_delta_24h,
    real_daily_temperature_2m_max_avg_24h,
    real_daily_temperature_2m_max_avg_7d,
    real_daily_temperature_2m_max_avg_14d,
    real_daily_temperature_2m_max_min_24h,
    real_daily_temperature_2m_max_max_24h,
    real_daily_temperature_2m_max_range_24h,
    real_daily_temperature_2m_max_std_24h,
    real_daily_temperature_2m_min_lag_1h,
    real_daily_temperature_2m_min_lag_3h,
    real_daily_temperature_2m_min_lag_6h,
    real_daily_temperature_2m_min_lag_24h,
    real_daily_temperature_2m_min_delta_1h,
    real_daily_temperature_2m_min_delta_24h,
    real_daily_temperature_2m_min_avg_24h,
    real_daily_temperature_2m_min_avg_7d,
    real_daily_temperature_2m_min_avg_14d,
    real_daily_temperature_2m_min_min_24h,
    real_daily_temperature_2m_min_max_24h,
    real_daily_temperature_2m_min_range_24h,
    real_daily_temperature_2m_min_std_24h,
    real_daily_sunshine_duration_lag_1h,
    real_daily_sunshine_duration_lag_3h,
    real_daily_sunshine_duration_lag_6h,
    real_daily_sunshine_duration_lag_24h,
    real_daily_sunshine_duration_delta_1h,
    real_daily_sunshine_duration_delta_24h,
    real_daily_sunshine_duration_avg_24h,
    real_daily_sunshine_duration_avg_7d,
    real_daily_sunshine_duration_avg_14d,
    real_daily_sunshine_duration_min_24h,
    real_daily_sunshine_duration_max_24h,
    real_daily_sunshine_duration_range_24h,
    real_daily_sunshine_duration_std_24h,
    real_daily_precipitation_sum_lag_1h,
    real_daily_precipitation_sum_lag_3h,
    real_daily_precipitation_sum_lag_6h,
    real_daily_precipitation_sum_lag_24h,
    real_daily_precipitation_sum_delta_1h,
    real_daily_precipitation_sum_delta_24h,
    real_daily_precipitation_sum_avg_24h,
    real_daily_precipitation_sum_avg_7d,
    real_daily_precipitation_sum_avg_14d,
    real_daily_precipitation_sum_min_24h,
    real_daily_precipitation_sum_max_24h,
    real_daily_precipitation_sum_range_24h,
    real_daily_precipitation_sum_std_24h,
    real_daily_rain_sum_lag_1h,
    real_daily_rain_sum_lag_3h,
    real_daily_rain_sum_lag_6h,
    real_daily_rain_sum_lag_24h,
    real_daily_rain_sum_delta_1h,
    real_daily_rain_sum_delta_24h,
    real_daily_rain_sum_avg_24h,
    real_daily_rain_sum_avg_7d,
    real_daily_rain_sum_avg_14d,
    real_daily_rain_sum_min_24h,
    real_daily_rain_sum_max_24h,
    real_daily_rain_sum_range_24h,
    real_daily_rain_sum_std_24h,
    real_daily_snowfall_sum_lag_1h,
    real_daily_snowfall_sum_lag_3h,
    real_daily_snowfall_sum_lag_6h,
    real_daily_snowfall_sum_lag_24h,
    real_daily_snowfall_sum_delta_1h,
    real_daily_snowfall_sum_delta_24h,
    real_daily_snowfall_sum_avg_24h,
    real_daily_snowfall_sum_avg_7d,
    real_daily_snowfall_sum_avg_14d,
    real_daily_snowfall_sum_min_24h,
    real_daily_snowfall_sum_max_24h,
    real_daily_snowfall_sum_range_24h,
    real_daily_snowfall_sum_std_24h,
    real_daily_shortwave_radiation_sum_lag_1h,
    real_daily_shortwave_radiation_sum_lag_3h,
    real_daily_shortwave_radiation_sum_lag_6h,
    real_daily_shortwave_radiation_sum_lag_24h,
    real_daily_shortwave_radiation_sum_delta_1h,
    real_daily_shortwave_radiation_sum_delta_24h,
    real_daily_shortwave_radiation_sum_avg_24h,
    real_daily_shortwave_radiation_sum_avg_7d,
    real_daily_shortwave_radiation_sum_avg_14d,
    real_daily_shortwave_radiation_sum_min_24h,
    real_daily_shortwave_radiation_sum_max_24h,
    real_daily_shortwave_radiation_sum_range_24h,
    real_daily_shortwave_radiation_sum_std_24h,
    real_daily_et0_fao_evapotranspiration_lag_1h,
    real_daily_et0_fao_evapotranspiration_lag_3h,
    real_daily_et0_fao_evapotranspiration_lag_6h,
    real_daily_et0_fao_evapotranspiration_lag_24h,
    real_daily_et0_fao_evapotranspiration_delta_1h,
    real_daily_et0_fao_evapotranspiration_delta_24h,
    real_daily_et0_fao_evapotranspiration_avg_24h,
    real_daily_et0_fao_evapotranspiration_avg_7d,
    real_daily_et0_fao_evapotranspiration_avg_14d,
    real_daily_et0_fao_evapotranspiration_min_24h,
    real_daily_et0_fao_evapotranspiration_max_24h,
    real_daily_et0_fao_evapotranspiration_range_24h,
    real_daily_et0_fao_evapotranspiration_std_24h,
    real_daily_wind_speed_10m_max_lag_1h,
    real_daily_wind_speed_10m_max_lag_3h,
    real_daily_wind_speed_10m_max_lag_6h,
    real_daily_wind_speed_10m_max_lag_24h,
    real_daily_wind_speed_10m_max_delta_1h,
    real_daily_wind_speed_10m_max_delta_24h,
    real_daily_wind_speed_10m_max_avg_24h,
    real_daily_wind_speed_10m_max_avg_7d,
    real_daily_wind_speed_10m_max_avg_14d,
    real_daily_wind_speed_10m_max_min_24h,
    real_daily_wind_speed_10m_max_max_24h,
    real_daily_wind_speed_10m_max_range_24h,
    real_daily_wind_speed_10m_max_std_24h
   FROM base;
```

<a id="open_meteo-historical_rows_without_forecast"></a>

## open_meteo.historical_rows_without_forecast

- Type: `MATERIALIZED VIEW`
- Columns: `394`
- Rows: `5050368`

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `date` | `date` |  |
| 3 | `resource_eic` | `character varying(50)` |  |
| 4 | `real_hourly_temperature_2m` | `double precision` |  |
| 5 | `real_hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 6 | `real_hourly_rain` | `double precision` |  |
| 7 | `real_hourly_snowfall` | `double precision` |  |
| 8 | `real_hourly_snow_depth` | `double precision` |  |
| 9 | `real_hourly_dew_point_2m` | `double precision` |  |
| 10 | `real_hourly_relative_humidity_2m` | `double precision` |  |
| 11 | `real_hourly_weather_code` | `integer` |  |
| 12 | `real_hourly_cloud_cover` | `double precision` |  |
| 13 | `real_hourly_wind_speed_10m` | `double precision` |  |
| 14 | `real_hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 15 | `real_hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 16 | `real_hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 17 | `real_hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 18 | `real_hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 19 | `real_hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 20 | `real_hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 21 | `real_hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 22 | `real_daily_weather_code` | `integer` |  |
| 23 | `real_daily_temperature_2m_mean` | `double precision` |  |
| 24 | `real_daily_temperature_2m_max` | `double precision` |  |
| 25 | `real_daily_temperature_2m_min` | `double precision` |  |
| 26 | `real_daily_sunshine_duration` | `double precision` |  |
| 27 | `real_daily_sunrise` | `bigint` |  |
| 28 | `real_daily_sunset` | `bigint` |  |
| 29 | `real_daily_precipitation_sum` | `double precision` |  |
| 30 | `real_daily_rain_sum` | `double precision` |  |
| 31 | `real_daily_snowfall_sum` | `double precision` |  |
| 32 | `real_daily_shortwave_radiation_sum` | `double precision` |  |
| 33 | `real_daily_et0_fao_evapotranspiration` | `double precision` |  |
| 34 | `real_daily_wind_speed_10m_max` | `double precision` |  |
| 35 | `hour` | `integer` |  |
| 36 | `day_of_year` | `integer` |  |
| 37 | `month` | `integer` |  |
| 38 | `hour_sin` | `double precision` |  |
| 39 | `hour_cos` | `double precision` |  |
| 40 | `doy_sin` | `double precision` |  |
| 41 | `doy_cos` | `double precision` |  |
| 42 | `month_sin` | `double precision` |  |
| 43 | `month_cos` | `double precision` |  |
| 44 | `real_hourly_temperature_2m_lag_1h` | `double precision` |  |
| 45 | `real_hourly_temperature_2m_lag_3h` | `double precision` |  |
| 46 | `real_hourly_temperature_2m_lag_6h` | `double precision` |  |
| 47 | `real_hourly_temperature_2m_lag_24h` | `double precision` |  |
| 48 | `real_hourly_temperature_2m_delta_1h` | `double precision` |  |
| 49 | `real_hourly_temperature_2m_delta_24h` | `double precision` |  |
| 50 | `real_hourly_temperature_2m_avg_24h` | `double precision` |  |
| 51 | `real_hourly_temperature_2m_avg_7d` | `double precision` |  |
| 52 | `real_hourly_temperature_2m_avg_14d` | `double precision` |  |
| 53 | `real_hourly_temperature_2m_min_24h` | `double precision` |  |
| 54 | `real_hourly_temperature_2m_max_24h` | `double precision` |  |
| 55 | `real_hourly_temperature_2m_range_24h` | `double precision` |  |
| 56 | `real_hourly_temperature_2m_std_24h` | `double precision` |  |
| 57 | `real_hourly_et0_fao_evapotranspiration_lag_1h` | `double precision` |  |
| 58 | `real_hourly_et0_fao_evapotranspiration_lag_3h` | `double precision` |  |
| 59 | `real_hourly_et0_fao_evapotranspiration_lag_6h` | `double precision` |  |
| 60 | `real_hourly_et0_fao_evapotranspiration_lag_24h` | `double precision` |  |
| 61 | `real_hourly_et0_fao_evapotranspiration_delta_1h` | `double precision` |  |
| 62 | `real_hourly_et0_fao_evapotranspiration_delta_24h` | `double precision` |  |
| 63 | `real_hourly_et0_fao_evapotranspiration_avg_24h` | `double precision` |  |
| 64 | `real_hourly_et0_fao_evapotranspiration_avg_7d` | `double precision` |  |
| 65 | `real_hourly_et0_fao_evapotranspiration_avg_14d` | `double precision` |  |
| 66 | `real_hourly_et0_fao_evapotranspiration_min_24h` | `double precision` |  |
| 67 | `real_hourly_et0_fao_evapotranspiration_max_24h` | `double precision` |  |
| 68 | `real_hourly_et0_fao_evapotranspiration_range_24h` | `double precision` |  |
| 69 | `real_hourly_et0_fao_evapotranspiration_std_24h` | `double precision` |  |
| 70 | `real_hourly_rain_lag_1h` | `double precision` |  |
| 71 | `real_hourly_rain_lag_3h` | `double precision` |  |
| 72 | `real_hourly_rain_lag_6h` | `double precision` |  |
| 73 | `real_hourly_rain_lag_24h` | `double precision` |  |
| 74 | `real_hourly_rain_delta_1h` | `double precision` |  |
| 75 | `real_hourly_rain_delta_24h` | `double precision` |  |
| 76 | `real_hourly_rain_avg_24h` | `double precision` |  |
| 77 | `real_hourly_rain_avg_7d` | `double precision` |  |
| 78 | `real_hourly_rain_avg_14d` | `double precision` |  |
| 79 | `real_hourly_rain_min_24h` | `double precision` |  |
| 80 | `real_hourly_rain_max_24h` | `double precision` |  |
| 81 | `real_hourly_rain_range_24h` | `double precision` |  |
| 82 | `real_hourly_rain_std_24h` | `double precision` |  |
| 83 | `real_hourly_snowfall_lag_1h` | `double precision` |  |
| 84 | `real_hourly_snowfall_lag_3h` | `double precision` |  |
| 85 | `real_hourly_snowfall_lag_6h` | `double precision` |  |
| 86 | `real_hourly_snowfall_lag_24h` | `double precision` |  |
| 87 | `real_hourly_snowfall_delta_1h` | `double precision` |  |
| 88 | `real_hourly_snowfall_delta_24h` | `double precision` |  |
| 89 | `real_hourly_snowfall_avg_24h` | `double precision` |  |
| 90 | `real_hourly_snowfall_avg_7d` | `double precision` |  |
| 91 | `real_hourly_snowfall_avg_14d` | `double precision` |  |
| 92 | `real_hourly_snowfall_min_24h` | `double precision` |  |
| 93 | `real_hourly_snowfall_max_24h` | `double precision` |  |
| 94 | `real_hourly_snowfall_range_24h` | `double precision` |  |
| 95 | `real_hourly_snowfall_std_24h` | `double precision` |  |
| 96 | `real_hourly_snow_depth_lag_1h` | `double precision` |  |
| 97 | `real_hourly_snow_depth_lag_3h` | `double precision` |  |
| 98 | `real_hourly_snow_depth_lag_6h` | `double precision` |  |
| 99 | `real_hourly_snow_depth_lag_24h` | `double precision` |  |
| 100 | `real_hourly_snow_depth_delta_1h` | `double precision` |  |
| 101 | `real_hourly_snow_depth_delta_24h` | `double precision` |  |
| 102 | `real_hourly_snow_depth_avg_24h` | `double precision` |  |
| 103 | `real_hourly_snow_depth_avg_7d` | `double precision` |  |
| 104 | `real_hourly_snow_depth_avg_14d` | `double precision` |  |
| 105 | `real_hourly_snow_depth_min_24h` | `double precision` |  |
| 106 | `real_hourly_snow_depth_max_24h` | `double precision` |  |
| 107 | `real_hourly_snow_depth_range_24h` | `double precision` |  |
| 108 | `real_hourly_snow_depth_std_24h` | `double precision` |  |
| 109 | `real_hourly_dew_point_2m_lag_1h` | `double precision` |  |
| 110 | `real_hourly_dew_point_2m_lag_3h` | `double precision` |  |
| 111 | `real_hourly_dew_point_2m_lag_6h` | `double precision` |  |
| 112 | `real_hourly_dew_point_2m_lag_24h` | `double precision` |  |
| 113 | `real_hourly_dew_point_2m_delta_1h` | `double precision` |  |
| 114 | `real_hourly_dew_point_2m_delta_24h` | `double precision` |  |
| 115 | `real_hourly_dew_point_2m_avg_24h` | `double precision` |  |
| 116 | `real_hourly_dew_point_2m_avg_7d` | `double precision` |  |
| 117 | `real_hourly_dew_point_2m_avg_14d` | `double precision` |  |
| 118 | `real_hourly_dew_point_2m_min_24h` | `double precision` |  |
| 119 | `real_hourly_dew_point_2m_max_24h` | `double precision` |  |
| 120 | `real_hourly_dew_point_2m_range_24h` | `double precision` |  |
| 121 | `real_hourly_dew_point_2m_std_24h` | `double precision` |  |
| 122 | `real_hourly_relative_humidity_2m_lag_1h` | `double precision` |  |
| 123 | `real_hourly_relative_humidity_2m_lag_3h` | `double precision` |  |
| 124 | `real_hourly_relative_humidity_2m_lag_6h` | `double precision` |  |
| 125 | `real_hourly_relative_humidity_2m_lag_24h` | `double precision` |  |
| 126 | `real_hourly_relative_humidity_2m_delta_1h` | `double precision` |  |
| 127 | `real_hourly_relative_humidity_2m_delta_24h` | `double precision` |  |
| 128 | `real_hourly_relative_humidity_2m_avg_24h` | `double precision` |  |
| 129 | `real_hourly_relative_humidity_2m_avg_7d` | `double precision` |  |
| 130 | `real_hourly_relative_humidity_2m_avg_14d` | `double precision` |  |
| 131 | `real_hourly_relative_humidity_2m_min_24h` | `double precision` |  |
| 132 | `real_hourly_relative_humidity_2m_max_24h` | `double precision` |  |
| 133 | `real_hourly_relative_humidity_2m_range_24h` | `double precision` |  |
| 134 | `real_hourly_relative_humidity_2m_std_24h` | `double precision` |  |
| 135 | `real_hourly_cloud_cover_lag_1h` | `double precision` |  |
| 136 | `real_hourly_cloud_cover_lag_3h` | `double precision` |  |
| 137 | `real_hourly_cloud_cover_lag_6h` | `double precision` |  |
| 138 | `real_hourly_cloud_cover_lag_24h` | `double precision` |  |
| 139 | `real_hourly_cloud_cover_delta_1h` | `double precision` |  |
| 140 | `real_hourly_cloud_cover_delta_24h` | `double precision` |  |
| 141 | `real_hourly_cloud_cover_avg_24h` | `double precision` |  |
| 142 | `real_hourly_cloud_cover_avg_7d` | `double precision` |  |
| 143 | `real_hourly_cloud_cover_avg_14d` | `double precision` |  |
| 144 | `real_hourly_cloud_cover_min_24h` | `double precision` |  |
| 145 | `real_hourly_cloud_cover_max_24h` | `double precision` |  |
| 146 | `real_hourly_cloud_cover_range_24h` | `double precision` |  |
| 147 | `real_hourly_cloud_cover_std_24h` | `double precision` |  |
| 148 | `real_hourly_wind_speed_10m_lag_1h` | `double precision` |  |
| 149 | `real_hourly_wind_speed_10m_lag_3h` | `double precision` |  |
| 150 | `real_hourly_wind_speed_10m_lag_6h` | `double precision` |  |
| 151 | `real_hourly_wind_speed_10m_lag_24h` | `double precision` |  |
| 152 | `real_hourly_wind_speed_10m_delta_1h` | `double precision` |  |
| 153 | `real_hourly_wind_speed_10m_delta_24h` | `double precision` |  |
| 154 | `real_hourly_wind_speed_10m_avg_24h` | `double precision` |  |
| 155 | `real_hourly_wind_speed_10m_avg_7d` | `double precision` |  |
| 156 | `real_hourly_wind_speed_10m_avg_14d` | `double precision` |  |
| 157 | `real_hourly_wind_speed_10m_min_24h` | `double precision` |  |
| 158 | `real_hourly_wind_speed_10m_max_24h` | `double precision` |  |
| 159 | `real_hourly_wind_speed_10m_range_24h` | `double precision` |  |
| 160 | `real_hourly_wind_speed_10m_std_24h` | `double precision` |  |
| 161 | `real_hourly_soil_temperature_0_to_7cm_lag_1h` | `double precision` |  |
| 162 | `real_hourly_soil_temperature_0_to_7cm_lag_3h` | `double precision` |  |
| 163 | `real_hourly_soil_temperature_0_to_7cm_lag_6h` | `double precision` |  |
| 164 | `real_hourly_soil_temperature_0_to_7cm_lag_24h` | `double precision` |  |
| 165 | `real_hourly_soil_temperature_0_to_7cm_delta_1h` | `double precision` |  |
| 166 | `real_hourly_soil_temperature_0_to_7cm_delta_24h` | `double precision` |  |
| 167 | `real_hourly_soil_temperature_0_to_7cm_avg_24h` | `double precision` |  |
| 168 | `real_hourly_soil_temperature_0_to_7cm_avg_7d` | `double precision` |  |
| 169 | `real_hourly_soil_temperature_0_to_7cm_avg_14d` | `double precision` |  |
| 170 | `real_hourly_soil_temperature_0_to_7cm_min_24h` | `double precision` |  |
| 171 | `real_hourly_soil_temperature_0_to_7cm_max_24h` | `double precision` |  |
| 172 | `real_hourly_soil_temperature_0_to_7cm_range_24h` | `double precision` |  |
| 173 | `real_hourly_soil_temperature_0_to_7cm_std_24h` | `double precision` |  |
| 174 | `real_hourly_soil_moisture_0_to_7cm_lag_1h` | `double precision` |  |
| 175 | `real_hourly_soil_moisture_0_to_7cm_lag_3h` | `double precision` |  |
| 176 | `real_hourly_soil_moisture_0_to_7cm_lag_6h` | `double precision` |  |
| 177 | `real_hourly_soil_moisture_0_to_7cm_lag_24h` | `double precision` |  |
| 178 | `real_hourly_soil_moisture_0_to_7cm_delta_1h` | `double precision` |  |
| 179 | `real_hourly_soil_moisture_0_to_7cm_delta_24h` | `double precision` |  |
| 180 | `real_hourly_soil_moisture_0_to_7cm_avg_24h` | `double precision` |  |
| 181 | `real_hourly_soil_moisture_0_to_7cm_avg_7d` | `double precision` |  |
| 182 | `real_hourly_soil_moisture_0_to_7cm_avg_14d` | `double precision` |  |
| 183 | `real_hourly_soil_moisture_0_to_7cm_min_24h` | `double precision` |  |
| 184 | `real_hourly_soil_moisture_0_to_7cm_max_24h` | `double precision` |  |
| 185 | `real_hourly_soil_moisture_0_to_7cm_range_24h` | `double precision` |  |
| 186 | `real_hourly_soil_moisture_0_to_7cm_std_24h` | `double precision` |  |
| 187 | `real_hourly_soil_moisture_7_to_28cm_lag_1h` | `double precision` |  |
| 188 | `real_hourly_soil_moisture_7_to_28cm_lag_3h` | `double precision` |  |
| 189 | `real_hourly_soil_moisture_7_to_28cm_lag_6h` | `double precision` |  |
| 190 | `real_hourly_soil_moisture_7_to_28cm_lag_24h` | `double precision` |  |
| 191 | `real_hourly_soil_moisture_7_to_28cm_delta_1h` | `double precision` |  |
| 192 | `real_hourly_soil_moisture_7_to_28cm_delta_24h` | `double precision` |  |
| 193 | `real_hourly_soil_moisture_7_to_28cm_avg_24h` | `double precision` |  |
| 194 | `real_hourly_soil_moisture_7_to_28cm_avg_7d` | `double precision` |  |
| 195 | `real_hourly_soil_moisture_7_to_28cm_avg_14d` | `double precision` |  |
| 196 | `real_hourly_soil_moisture_7_to_28cm_min_24h` | `double precision` |  |
| 197 | `real_hourly_soil_moisture_7_to_28cm_max_24h` | `double precision` |  |
| 198 | `real_hourly_soil_moisture_7_to_28cm_range_24h` | `double precision` |  |
| 199 | `real_hourly_soil_moisture_7_to_28cm_std_24h` | `double precision` |  |
| 200 | `real_hourly_soil_temperature_7_to_28cm_lag_1h` | `double precision` |  |
| 201 | `real_hourly_soil_temperature_7_to_28cm_lag_3h` | `double precision` |  |
| 202 | `real_hourly_soil_temperature_7_to_28cm_lag_6h` | `double precision` |  |
| 203 | `real_hourly_soil_temperature_7_to_28cm_lag_24h` | `double precision` |  |
| 204 | `real_hourly_soil_temperature_7_to_28cm_delta_1h` | `double precision` |  |
| 205 | `real_hourly_soil_temperature_7_to_28cm_delta_24h` | `double precision` |  |
| 206 | `real_hourly_soil_temperature_7_to_28cm_avg_24h` | `double precision` |  |
| 207 | `real_hourly_soil_temperature_7_to_28cm_avg_7d` | `double precision` |  |
| 208 | `real_hourly_soil_temperature_7_to_28cm_avg_14d` | `double precision` |  |
| 209 | `real_hourly_soil_temperature_7_to_28cm_min_24h` | `double precision` |  |
| 210 | `real_hourly_soil_temperature_7_to_28cm_max_24h` | `double precision` |  |
| 211 | `real_hourly_soil_temperature_7_to_28cm_range_24h` | `double precision` |  |
| 212 | `real_hourly_soil_temperature_7_to_28cm_std_24h` | `double precision` |  |
| 213 | `real_hourly_soil_moisture_28_to_100cm_lag_1h` | `double precision` |  |
| 214 | `real_hourly_soil_moisture_28_to_100cm_lag_3h` | `double precision` |  |
| 215 | `real_hourly_soil_moisture_28_to_100cm_lag_6h` | `double precision` |  |
| 216 | `real_hourly_soil_moisture_28_to_100cm_lag_24h` | `double precision` |  |
| 217 | `real_hourly_soil_moisture_28_to_100cm_delta_1h` | `double precision` |  |
| 218 | `real_hourly_soil_moisture_28_to_100cm_delta_24h` | `double precision` |  |
| 219 | `real_hourly_soil_moisture_28_to_100cm_avg_24h` | `double precision` |  |
| 220 | `real_hourly_soil_moisture_28_to_100cm_avg_7d` | `double precision` |  |
| 221 | `real_hourly_soil_moisture_28_to_100cm_avg_14d` | `double precision` |  |
| 222 | `real_hourly_soil_moisture_28_to_100cm_min_24h` | `double precision` |  |
| 223 | `real_hourly_soil_moisture_28_to_100cm_max_24h` | `double precision` |  |
| 224 | `real_hourly_soil_moisture_28_to_100cm_range_24h` | `double precision` |  |
| 225 | `real_hourly_soil_moisture_28_to_100cm_std_24h` | `double precision` |  |
| 226 | `real_hourly_soil_moisture_100_to_255cm_lag_1h` | `double precision` |  |
| 227 | `real_hourly_soil_moisture_100_to_255cm_lag_3h` | `double precision` |  |
| 228 | `real_hourly_soil_moisture_100_to_255cm_lag_6h` | `double precision` |  |
| 229 | `real_hourly_soil_moisture_100_to_255cm_lag_24h` | `double precision` |  |
| 230 | `real_hourly_soil_moisture_100_to_255cm_delta_1h` | `double precision` |  |
| 231 | `real_hourly_soil_moisture_100_to_255cm_delta_24h` | `double precision` |  |
| 232 | `real_hourly_soil_moisture_100_to_255cm_avg_24h` | `double precision` |  |
| 233 | `real_hourly_soil_moisture_100_to_255cm_avg_7d` | `double precision` |  |
| 234 | `real_hourly_soil_moisture_100_to_255cm_avg_14d` | `double precision` |  |
| 235 | `real_hourly_soil_moisture_100_to_255cm_min_24h` | `double precision` |  |
| 236 | `real_hourly_soil_moisture_100_to_255cm_max_24h` | `double precision` |  |
| 237 | `real_hourly_soil_moisture_100_to_255cm_range_24h` | `double precision` |  |
| 238 | `real_hourly_soil_moisture_100_to_255cm_std_24h` | `double precision` |  |
| 239 | `real_hourly_soil_temperature_28_to_100cm_lag_1h` | `double precision` |  |
| 240 | `real_hourly_soil_temperature_28_to_100cm_lag_3h` | `double precision` |  |
| 241 | `real_hourly_soil_temperature_28_to_100cm_lag_6h` | `double precision` |  |
| 242 | `real_hourly_soil_temperature_28_to_100cm_lag_24h` | `double precision` |  |
| 243 | `real_hourly_soil_temperature_28_to_100cm_delta_1h` | `double precision` |  |
| 244 | `real_hourly_soil_temperature_28_to_100cm_delta_24h` | `double precision` |  |
| 245 | `real_hourly_soil_temperature_28_to_100cm_avg_24h` | `double precision` |  |
| 246 | `real_hourly_soil_temperature_28_to_100cm_avg_7d` | `double precision` |  |
| 247 | `real_hourly_soil_temperature_28_to_100cm_avg_14d` | `double precision` |  |
| 248 | `real_hourly_soil_temperature_28_to_100cm_min_24h` | `double precision` |  |
| 249 | `real_hourly_soil_temperature_28_to_100cm_max_24h` | `double precision` |  |
| 250 | `real_hourly_soil_temperature_28_to_100cm_range_24h` | `double precision` |  |
| 251 | `real_hourly_soil_temperature_28_to_100cm_std_24h` | `double precision` |  |
| 252 | `real_hourly_soil_temperature_100_to_255cm_lag_1h` | `double precision` |  |
| 253 | `real_hourly_soil_temperature_100_to_255cm_lag_3h` | `double precision` |  |
| 254 | `real_hourly_soil_temperature_100_to_255cm_lag_6h` | `double precision` |  |
| 255 | `real_hourly_soil_temperature_100_to_255cm_lag_24h` | `double precision` |  |
| 256 | `real_hourly_soil_temperature_100_to_255cm_delta_1h` | `double precision` |  |
| 257 | `real_hourly_soil_temperature_100_to_255cm_delta_24h` | `double precision` |  |
| 258 | `real_hourly_soil_temperature_100_to_255cm_avg_24h` | `double precision` |  |
| 259 | `real_hourly_soil_temperature_100_to_255cm_avg_7d` | `double precision` |  |
| 260 | `real_hourly_soil_temperature_100_to_255cm_avg_14d` | `double precision` |  |
| 261 | `real_hourly_soil_temperature_100_to_255cm_min_24h` | `double precision` |  |
| 262 | `real_hourly_soil_temperature_100_to_255cm_max_24h` | `double precision` |  |
| 263 | `real_hourly_soil_temperature_100_to_255cm_range_24h` | `double precision` |  |
| 264 | `real_hourly_soil_temperature_100_to_255cm_std_24h` | `double precision` |  |
| 265 | `real_daily_temperature_2m_mean_lag_1h` | `double precision` |  |
| 266 | `real_daily_temperature_2m_mean_lag_3h` | `double precision` |  |
| 267 | `real_daily_temperature_2m_mean_lag_6h` | `double precision` |  |
| 268 | `real_daily_temperature_2m_mean_lag_24h` | `double precision` |  |
| 269 | `real_daily_temperature_2m_mean_delta_1h` | `double precision` |  |
| 270 | `real_daily_temperature_2m_mean_delta_24h` | `double precision` |  |
| 271 | `real_daily_temperature_2m_mean_avg_24h` | `double precision` |  |
| 272 | `real_daily_temperature_2m_mean_avg_7d` | `double precision` |  |
| 273 | `real_daily_temperature_2m_mean_avg_14d` | `double precision` |  |
| 274 | `real_daily_temperature_2m_mean_min_24h` | `double precision` |  |
| 275 | `real_daily_temperature_2m_mean_max_24h` | `double precision` |  |
| 276 | `real_daily_temperature_2m_mean_range_24h` | `double precision` |  |
| 277 | `real_daily_temperature_2m_mean_std_24h` | `double precision` |  |
| 278 | `real_daily_temperature_2m_max_lag_1h` | `double precision` |  |
| 279 | `real_daily_temperature_2m_max_lag_3h` | `double precision` |  |
| 280 | `real_daily_temperature_2m_max_lag_6h` | `double precision` |  |
| 281 | `real_daily_temperature_2m_max_lag_24h` | `double precision` |  |
| 282 | `real_daily_temperature_2m_max_delta_1h` | `double precision` |  |
| 283 | `real_daily_temperature_2m_max_delta_24h` | `double precision` |  |
| 284 | `real_daily_temperature_2m_max_avg_24h` | `double precision` |  |
| 285 | `real_daily_temperature_2m_max_avg_7d` | `double precision` |  |
| 286 | `real_daily_temperature_2m_max_avg_14d` | `double precision` |  |
| 287 | `real_daily_temperature_2m_max_min_24h` | `double precision` |  |
| 288 | `real_daily_temperature_2m_max_max_24h` | `double precision` |  |
| 289 | `real_daily_temperature_2m_max_range_24h` | `double precision` |  |
| 290 | `real_daily_temperature_2m_max_std_24h` | `double precision` |  |
| 291 | `real_daily_temperature_2m_min_lag_1h` | `double precision` |  |
| 292 | `real_daily_temperature_2m_min_lag_3h` | `double precision` |  |
| 293 | `real_daily_temperature_2m_min_lag_6h` | `double precision` |  |
| 294 | `real_daily_temperature_2m_min_lag_24h` | `double precision` |  |
| 295 | `real_daily_temperature_2m_min_delta_1h` | `double precision` |  |
| 296 | `real_daily_temperature_2m_min_delta_24h` | `double precision` |  |
| 297 | `real_daily_temperature_2m_min_avg_24h` | `double precision` |  |
| 298 | `real_daily_temperature_2m_min_avg_7d` | `double precision` |  |
| 299 | `real_daily_temperature_2m_min_avg_14d` | `double precision` |  |
| 300 | `real_daily_temperature_2m_min_min_24h` | `double precision` |  |
| 301 | `real_daily_temperature_2m_min_max_24h` | `double precision` |  |
| 302 | `real_daily_temperature_2m_min_range_24h` | `double precision` |  |
| 303 | `real_daily_temperature_2m_min_std_24h` | `double precision` |  |
| 304 | `real_daily_sunshine_duration_lag_1h` | `double precision` |  |
| 305 | `real_daily_sunshine_duration_lag_3h` | `double precision` |  |
| 306 | `real_daily_sunshine_duration_lag_6h` | `double precision` |  |
| 307 | `real_daily_sunshine_duration_lag_24h` | `double precision` |  |
| 308 | `real_daily_sunshine_duration_delta_1h` | `double precision` |  |
| 309 | `real_daily_sunshine_duration_delta_24h` | `double precision` |  |
| 310 | `real_daily_sunshine_duration_avg_24h` | `double precision` |  |
| 311 | `real_daily_sunshine_duration_avg_7d` | `double precision` |  |
| 312 | `real_daily_sunshine_duration_avg_14d` | `double precision` |  |
| 313 | `real_daily_sunshine_duration_min_24h` | `double precision` |  |
| 314 | `real_daily_sunshine_duration_max_24h` | `double precision` |  |
| 315 | `real_daily_sunshine_duration_range_24h` | `double precision` |  |
| 316 | `real_daily_sunshine_duration_std_24h` | `double precision` |  |
| 317 | `real_daily_precipitation_sum_lag_1h` | `double precision` |  |
| 318 | `real_daily_precipitation_sum_lag_3h` | `double precision` |  |
| 319 | `real_daily_precipitation_sum_lag_6h` | `double precision` |  |
| 320 | `real_daily_precipitation_sum_lag_24h` | `double precision` |  |
| 321 | `real_daily_precipitation_sum_delta_1h` | `double precision` |  |
| 322 | `real_daily_precipitation_sum_delta_24h` | `double precision` |  |
| 323 | `real_daily_precipitation_sum_avg_24h` | `double precision` |  |
| 324 | `real_daily_precipitation_sum_avg_7d` | `double precision` |  |
| 325 | `real_daily_precipitation_sum_avg_14d` | `double precision` |  |
| 326 | `real_daily_precipitation_sum_min_24h` | `double precision` |  |
| 327 | `real_daily_precipitation_sum_max_24h` | `double precision` |  |
| 328 | `real_daily_precipitation_sum_range_24h` | `double precision` |  |
| 329 | `real_daily_precipitation_sum_std_24h` | `double precision` |  |
| 330 | `real_daily_rain_sum_lag_1h` | `double precision` |  |
| 331 | `real_daily_rain_sum_lag_3h` | `double precision` |  |
| 332 | `real_daily_rain_sum_lag_6h` | `double precision` |  |
| 333 | `real_daily_rain_sum_lag_24h` | `double precision` |  |
| 334 | `real_daily_rain_sum_delta_1h` | `double precision` |  |
| 335 | `real_daily_rain_sum_delta_24h` | `double precision` |  |
| 336 | `real_daily_rain_sum_avg_24h` | `double precision` |  |
| 337 | `real_daily_rain_sum_avg_7d` | `double precision` |  |
| 338 | `real_daily_rain_sum_avg_14d` | `double precision` |  |
| 339 | `real_daily_rain_sum_min_24h` | `double precision` |  |
| 340 | `real_daily_rain_sum_max_24h` | `double precision` |  |
| 341 | `real_daily_rain_sum_range_24h` | `double precision` |  |
| 342 | `real_daily_rain_sum_std_24h` | `double precision` |  |
| 343 | `real_daily_snowfall_sum_lag_1h` | `double precision` |  |
| 344 | `real_daily_snowfall_sum_lag_3h` | `double precision` |  |
| 345 | `real_daily_snowfall_sum_lag_6h` | `double precision` |  |
| 346 | `real_daily_snowfall_sum_lag_24h` | `double precision` |  |
| 347 | `real_daily_snowfall_sum_delta_1h` | `double precision` |  |
| 348 | `real_daily_snowfall_sum_delta_24h` | `double precision` |  |
| 349 | `real_daily_snowfall_sum_avg_24h` | `double precision` |  |
| 350 | `real_daily_snowfall_sum_avg_7d` | `double precision` |  |
| 351 | `real_daily_snowfall_sum_avg_14d` | `double precision` |  |
| 352 | `real_daily_snowfall_sum_min_24h` | `double precision` |  |
| 353 | `real_daily_snowfall_sum_max_24h` | `double precision` |  |
| 354 | `real_daily_snowfall_sum_range_24h` | `double precision` |  |
| 355 | `real_daily_snowfall_sum_std_24h` | `double precision` |  |
| 356 | `real_daily_shortwave_radiation_sum_lag_1h` | `double precision` |  |
| 357 | `real_daily_shortwave_radiation_sum_lag_3h` | `double precision` |  |
| 358 | `real_daily_shortwave_radiation_sum_lag_6h` | `double precision` |  |
| 359 | `real_daily_shortwave_radiation_sum_lag_24h` | `double precision` |  |
| 360 | `real_daily_shortwave_radiation_sum_delta_1h` | `double precision` |  |
| 361 | `real_daily_shortwave_radiation_sum_delta_24h` | `double precision` |  |
| 362 | `real_daily_shortwave_radiation_sum_avg_24h` | `double precision` |  |
| 363 | `real_daily_shortwave_radiation_sum_avg_7d` | `double precision` |  |
| 364 | `real_daily_shortwave_radiation_sum_avg_14d` | `double precision` |  |
| 365 | `real_daily_shortwave_radiation_sum_min_24h` | `double precision` |  |
| 366 | `real_daily_shortwave_radiation_sum_max_24h` | `double precision` |  |
| 367 | `real_daily_shortwave_radiation_sum_range_24h` | `double precision` |  |
| 368 | `real_daily_shortwave_radiation_sum_std_24h` | `double precision` |  |
| 369 | `real_daily_et0_fao_evapotranspiration_lag_1h` | `double precision` |  |
| 370 | `real_daily_et0_fao_evapotranspiration_lag_3h` | `double precision` |  |
| 371 | `real_daily_et0_fao_evapotranspiration_lag_6h` | `double precision` |  |
| 372 | `real_daily_et0_fao_evapotranspiration_lag_24h` | `double precision` |  |
| 373 | `real_daily_et0_fao_evapotranspiration_delta_1h` | `double precision` |  |
| 374 | `real_daily_et0_fao_evapotranspiration_delta_24h` | `double precision` |  |
| 375 | `real_daily_et0_fao_evapotranspiration_avg_24h` | `double precision` |  |
| 376 | `real_daily_et0_fao_evapotranspiration_avg_7d` | `double precision` |  |
| 377 | `real_daily_et0_fao_evapotranspiration_avg_14d` | `double precision` |  |
| 378 | `real_daily_et0_fao_evapotranspiration_min_24h` | `double precision` |  |
| 379 | `real_daily_et0_fao_evapotranspiration_max_24h` | `double precision` |  |
| 380 | `real_daily_et0_fao_evapotranspiration_range_24h` | `double precision` |  |
| 381 | `real_daily_et0_fao_evapotranspiration_std_24h` | `double precision` |  |
| 382 | `real_daily_wind_speed_10m_max_lag_1h` | `double precision` |  |
| 383 | `real_daily_wind_speed_10m_max_lag_3h` | `double precision` |  |
| 384 | `real_daily_wind_speed_10m_max_lag_6h` | `double precision` |  |
| 385 | `real_daily_wind_speed_10m_max_lag_24h` | `double precision` |  |
| 386 | `real_daily_wind_speed_10m_max_delta_1h` | `double precision` |  |
| 387 | `real_daily_wind_speed_10m_max_delta_24h` | `double precision` |  |
| 388 | `real_daily_wind_speed_10m_max_avg_24h` | `double precision` |  |
| 389 | `real_daily_wind_speed_10m_max_avg_7d` | `double precision` |  |
| 390 | `real_daily_wind_speed_10m_max_avg_14d` | `double precision` |  |
| 391 | `real_daily_wind_speed_10m_max_min_24h` | `double precision` |  |
| 392 | `real_daily_wind_speed_10m_max_max_24h` | `double precision` |  |
| 393 | `real_daily_wind_speed_10m_max_range_24h` | `double precision` |  |
| 394 | `real_daily_wind_speed_10m_max_std_24h` | `double precision` |  |

### Definition

```sql
WITH base AS (
         SELECT "real"."timestamp",
            "real".date,
            "real".resource_eic,
            "real".hourly_temperature_2m AS real_hourly_temperature_2m,
            "real".hourly_et0_fao_evapotranspiration AS real_hourly_et0_fao_evapotranspiration,
            "real".hourly_rain AS real_hourly_rain,
            "real".hourly_snowfall AS real_hourly_snowfall,
            "real".hourly_snow_depth AS real_hourly_snow_depth,
            "real".hourly_dew_point_2m AS real_hourly_dew_point_2m,
            "real".hourly_relative_humidity_2m AS real_hourly_relative_humidity_2m,
            "real".hourly_weather_code AS real_hourly_weather_code,
            "real".hourly_cloud_cover AS real_hourly_cloud_cover,
            "real".hourly_wind_speed_10m AS real_hourly_wind_speed_10m,
            "real".hourly_soil_temperature_0_to_7cm AS real_hourly_soil_temperature_0_to_7cm,
            "real".hourly_soil_moisture_0_to_7cm AS real_hourly_soil_moisture_0_to_7cm,
            "real".hourly_soil_moisture_7_to_28cm AS real_hourly_soil_moisture_7_to_28cm,
            "real".hourly_soil_temperature_7_to_28cm AS real_hourly_soil_temperature_7_to_28cm,
            "real".hourly_soil_moisture_28_to_100cm AS real_hourly_soil_moisture_28_to_100cm,
            "real".hourly_soil_moisture_100_to_255cm AS real_hourly_soil_moisture_100_to_255cm,
            "real".hourly_soil_temperature_28_to_100cm AS real_hourly_soil_temperature_28_to_100cm,
            "real".hourly_soil_temperature_100_to_255cm AS real_hourly_soil_temperature_100_to_255cm,
            "real".daily_weather_code AS real_daily_weather_code,
            "real".daily_temperature_2m_mean AS real_daily_temperature_2m_mean,
            "real".daily_temperature_2m_max AS real_daily_temperature_2m_max,
            "real".daily_temperature_2m_min AS real_daily_temperature_2m_min,
            "real".daily_sunshine_duration AS real_daily_sunshine_duration,
            "real".daily_sunrise AS real_daily_sunrise,
            "real".daily_sunset AS real_daily_sunset,
            "real".daily_precipitation_sum AS real_daily_precipitation_sum,
            "real".daily_rain_sum AS real_daily_rain_sum,
            "real".daily_snowfall_sum AS real_daily_snowfall_sum,
            "real".daily_shortwave_radiation_sum AS real_daily_shortwave_radiation_sum,
            "real".daily_et0_fao_evapotranspiration AS real_daily_et0_fao_evapotranspiration,
            "real".daily_wind_speed_10m_max AS real_daily_wind_speed_10m_max,
            EXTRACT(hour FROM "real"."timestamp")::integer AS hour,
            EXTRACT(doy FROM "real"."timestamp")::integer AS day_of_year,
            EXTRACT(month FROM "real"."timestamp")::integer AS month,
            sin(2::double precision * pi() * EXTRACT(hour FROM "real"."timestamp")::double precision / 24.0::double precision) AS hour_sin,
            cos(2::double precision * pi() * EXTRACT(hour FROM "real"."timestamp")::double precision / 24.0::double precision) AS hour_cos,
            sin(2::double precision * pi() * EXTRACT(doy FROM "real"."timestamp")::double precision / 365.25::double precision) AS doy_sin,
            cos(2::double precision * pi() * EXTRACT(doy FROM "real"."timestamp")::double precision / 365.25::double precision) AS doy_cos,
            sin(2::double precision * pi() * EXTRACT(month FROM "real"."timestamp")::double precision / 12.0::double precision) AS month_sin,
            cos(2::double precision * pi() * EXTRACT(month FROM "real"."timestamp")::double precision / 12.0::double precision) AS month_cos,
            lag("real".hourly_temperature_2m, 1) OVER w AS real_hourly_temperature_2m_lag_1h,
            lag("real".hourly_temperature_2m, 3) OVER w AS real_hourly_temperature_2m_lag_3h,
            lag("real".hourly_temperature_2m, 6) OVER w AS real_hourly_temperature_2m_lag_6h,
            lag("real".hourly_temperature_2m, 24) OVER w AS real_hourly_temperature_2m_lag_24h,
            "real".hourly_temperature_2m - lag("real".hourly_temperature_2m, 1) OVER w AS real_hourly_temperature_2m_delta_1h,
            "real".hourly_temperature_2m - lag("real".hourly_temperature_2m, 24) OVER w AS real_hourly_temperature_2m_delta_24h,
            avg("real".hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_avg_24h,
            avg("real".hourly_temperature_2m) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_avg_7d,
            avg("real".hourly_temperature_2m) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_avg_14d,
            min("real".hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_min_24h,
            max("real".hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_max_24h,
            max("real".hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_range_24h,
            stddev("real".hourly_temperature_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_temperature_2m_std_24h,
            lag("real".hourly_et0_fao_evapotranspiration, 1) OVER w AS real_hourly_et0_fao_evapotranspiration_lag_1h,
            lag("real".hourly_et0_fao_evapotranspiration, 3) OVER w AS real_hourly_et0_fao_evapotranspiration_lag_3h,
            lag("real".hourly_et0_fao_evapotranspiration, 6) OVER w AS real_hourly_et0_fao_evapotranspiration_lag_6h,
            lag("real".hourly_et0_fao_evapotranspiration, 24) OVER w AS real_hourly_et0_fao_evapotranspiration_lag_24h,
            "real".hourly_et0_fao_evapotranspiration - lag("real".hourly_et0_fao_evapotranspiration, 1) OVER w AS real_hourly_et0_fao_evapotranspiration_delta_1h,
            "real".hourly_et0_fao_evapotranspiration - lag("real".hourly_et0_fao_evapotranspiration, 24) OVER w AS real_hourly_et0_fao_evapotranspiration_delta_24h,
            avg("real".hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_avg_24h,
            avg("real".hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_avg_7d,
            avg("real".hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_avg_14d,
            min("real".hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_min_24h,
            max("real".hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_max_24h,
            max("real".hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_range_24h,
            stddev("real".hourly_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_et0_fao_evapotranspiration_std_24h,
            lag("real".hourly_rain, 1) OVER w AS real_hourly_rain_lag_1h,
            lag("real".hourly_rain, 3) OVER w AS real_hourly_rain_lag_3h,
            lag("real".hourly_rain, 6) OVER w AS real_hourly_rain_lag_6h,
            lag("real".hourly_rain, 24) OVER w AS real_hourly_rain_lag_24h,
            "real".hourly_rain - lag("real".hourly_rain, 1) OVER w AS real_hourly_rain_delta_1h,
            "real".hourly_rain - lag("real".hourly_rain, 24) OVER w AS real_hourly_rain_delta_24h,
            avg("real".hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_avg_24h,
            avg("real".hourly_rain) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_rain_avg_7d,
            avg("real".hourly_rain) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_rain_avg_14d,
            min("real".hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_min_24h,
            max("real".hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_max_24h,
            max("real".hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_range_24h,
            stddev("real".hourly_rain) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_rain_std_24h,
            lag("real".hourly_snowfall, 1) OVER w AS real_hourly_snowfall_lag_1h,
            lag("real".hourly_snowfall, 3) OVER w AS real_hourly_snowfall_lag_3h,
            lag("real".hourly_snowfall, 6) OVER w AS real_hourly_snowfall_lag_6h,
            lag("real".hourly_snowfall, 24) OVER w AS real_hourly_snowfall_lag_24h,
            "real".hourly_snowfall - lag("real".hourly_snowfall, 1) OVER w AS real_hourly_snowfall_delta_1h,
            "real".hourly_snowfall - lag("real".hourly_snowfall, 24) OVER w AS real_hourly_snowfall_delta_24h,
            avg("real".hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_avg_24h,
            avg("real".hourly_snowfall) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_avg_7d,
            avg("real".hourly_snowfall) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_avg_14d,
            min("real".hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_min_24h,
            max("real".hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_max_24h,
            max("real".hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_range_24h,
            stddev("real".hourly_snowfall) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snowfall_std_24h,
            lag("real".hourly_snow_depth, 1) OVER w AS real_hourly_snow_depth_lag_1h,
            lag("real".hourly_snow_depth, 3) OVER w AS real_hourly_snow_depth_lag_3h,
            lag("real".hourly_snow_depth, 6) OVER w AS real_hourly_snow_depth_lag_6h,
            lag("real".hourly_snow_depth, 24) OVER w AS real_hourly_snow_depth_lag_24h,
            "real".hourly_snow_depth - lag("real".hourly_snow_depth, 1) OVER w AS real_hourly_snow_depth_delta_1h,
            "real".hourly_snow_depth - lag("real".hourly_snow_depth, 24) OVER w AS real_hourly_snow_depth_delta_24h,
            avg("real".hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_avg_24h,
            avg("real".hourly_snow_depth) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_avg_7d,
            avg("real".hourly_snow_depth) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_avg_14d,
            min("real".hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_min_24h,
            max("real".hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_max_24h,
            max("real".hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_range_24h,
            stddev("real".hourly_snow_depth) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_snow_depth_std_24h,
            lag("real".hourly_dew_point_2m, 1) OVER w AS real_hourly_dew_point_2m_lag_1h,
            lag("real".hourly_dew_point_2m, 3) OVER w AS real_hourly_dew_point_2m_lag_3h,
            lag("real".hourly_dew_point_2m, 6) OVER w AS real_hourly_dew_point_2m_lag_6h,
            lag("real".hourly_dew_point_2m, 24) OVER w AS real_hourly_dew_point_2m_lag_24h,
            "real".hourly_dew_point_2m - lag("real".hourly_dew_point_2m, 1) OVER w AS real_hourly_dew_point_2m_delta_1h,
            "real".hourly_dew_point_2m - lag("real".hourly_dew_point_2m, 24) OVER w AS real_hourly_dew_point_2m_delta_24h,
            avg("real".hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_avg_24h,
            avg("real".hourly_dew_point_2m) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_avg_7d,
            avg("real".hourly_dew_point_2m) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_avg_14d,
            min("real".hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_min_24h,
            max("real".hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_max_24h,
            max("real".hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_range_24h,
            stddev("real".hourly_dew_point_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_dew_point_2m_std_24h,
            lag("real".hourly_relative_humidity_2m, 1) OVER w AS real_hourly_relative_humidity_2m_lag_1h,
            lag("real".hourly_relative_humidity_2m, 3) OVER w AS real_hourly_relative_humidity_2m_lag_3h,
            lag("real".hourly_relative_humidity_2m, 6) OVER w AS real_hourly_relative_humidity_2m_lag_6h,
            lag("real".hourly_relative_humidity_2m, 24) OVER w AS real_hourly_relative_humidity_2m_lag_24h,
            "real".hourly_relative_humidity_2m - lag("real".hourly_relative_humidity_2m, 1) OVER w AS real_hourly_relative_humidity_2m_delta_1h,
            "real".hourly_relative_humidity_2m - lag("real".hourly_relative_humidity_2m, 24) OVER w AS real_hourly_relative_humidity_2m_delta_24h,
            avg("real".hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_avg_24h,
            avg("real".hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_avg_7d,
            avg("real".hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_avg_14d,
            min("real".hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_min_24h,
            max("real".hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_max_24h,
            max("real".hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_range_24h,
            stddev("real".hourly_relative_humidity_2m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_relative_humidity_2m_std_24h,
            lag("real".hourly_cloud_cover, 1) OVER w AS real_hourly_cloud_cover_lag_1h,
            lag("real".hourly_cloud_cover, 3) OVER w AS real_hourly_cloud_cover_lag_3h,
            lag("real".hourly_cloud_cover, 6) OVER w AS real_hourly_cloud_cover_lag_6h,
            lag("real".hourly_cloud_cover, 24) OVER w AS real_hourly_cloud_cover_lag_24h,
            "real".hourly_cloud_cover - lag("real".hourly_cloud_cover, 1) OVER w AS real_hourly_cloud_cover_delta_1h,
            "real".hourly_cloud_cover - lag("real".hourly_cloud_cover, 24) OVER w AS real_hourly_cloud_cover_delta_24h,
            avg("real".hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_avg_24h,
            avg("real".hourly_cloud_cover) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_avg_7d,
            avg("real".hourly_cloud_cover) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_avg_14d,
            min("real".hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_min_24h,
            max("real".hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_max_24h,
            max("real".hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_range_24h,
            stddev("real".hourly_cloud_cover) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_cloud_cover_std_24h,
            lag("real".hourly_wind_speed_10m, 1) OVER w AS real_hourly_wind_speed_10m_lag_1h,
            lag("real".hourly_wind_speed_10m, 3) OVER w AS real_hourly_wind_speed_10m_lag_3h,
            lag("real".hourly_wind_speed_10m, 6) OVER w AS real_hourly_wind_speed_10m_lag_6h,
            lag("real".hourly_wind_speed_10m, 24) OVER w AS real_hourly_wind_speed_10m_lag_24h,
            "real".hourly_wind_speed_10m - lag("real".hourly_wind_speed_10m, 1) OVER w AS real_hourly_wind_speed_10m_delta_1h,
            "real".hourly_wind_speed_10m - lag("real".hourly_wind_speed_10m, 24) OVER w AS real_hourly_wind_speed_10m_delta_24h,
            avg("real".hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_avg_24h,
            avg("real".hourly_wind_speed_10m) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_avg_7d,
            avg("real".hourly_wind_speed_10m) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_avg_14d,
            min("real".hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_min_24h,
            max("real".hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_max_24h,
            max("real".hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_range_24h,
            stddev("real".hourly_wind_speed_10m) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_wind_speed_10m_std_24h,
            lag("real".hourly_soil_temperature_0_to_7cm, 1) OVER w AS real_hourly_soil_temperature_0_to_7cm_lag_1h,
            lag("real".hourly_soil_temperature_0_to_7cm, 3) OVER w AS real_hourly_soil_temperature_0_to_7cm_lag_3h,
            lag("real".hourly_soil_temperature_0_to_7cm, 6) OVER w AS real_hourly_soil_temperature_0_to_7cm_lag_6h,
            lag("real".hourly_soil_temperature_0_to_7cm, 24) OVER w AS real_hourly_soil_temperature_0_to_7cm_lag_24h,
            "real".hourly_soil_temperature_0_to_7cm - lag("real".hourly_soil_temperature_0_to_7cm, 1) OVER w AS real_hourly_soil_temperature_0_to_7cm_delta_1h,
            "real".hourly_soil_temperature_0_to_7cm - lag("real".hourly_soil_temperature_0_to_7cm, 24) OVER w AS real_hourly_soil_temperature_0_to_7cm_delta_24h,
            avg("real".hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_avg_24h,
            avg("real".hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_avg_7d,
            avg("real".hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_avg_14d,
            min("real".hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_min_24h,
            max("real".hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_max_24h,
            max("real".hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_range_24h,
            stddev("real".hourly_soil_temperature_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_0_to_7cm_std_24h,
            lag("real".hourly_soil_moisture_0_to_7cm, 1) OVER w AS real_hourly_soil_moisture_0_to_7cm_lag_1h,
            lag("real".hourly_soil_moisture_0_to_7cm, 3) OVER w AS real_hourly_soil_moisture_0_to_7cm_lag_3h,
            lag("real".hourly_soil_moisture_0_to_7cm, 6) OVER w AS real_hourly_soil_moisture_0_to_7cm_lag_6h,
            lag("real".hourly_soil_moisture_0_to_7cm, 24) OVER w AS real_hourly_soil_moisture_0_to_7cm_lag_24h,
            "real".hourly_soil_moisture_0_to_7cm - lag("real".hourly_soil_moisture_0_to_7cm, 1) OVER w AS real_hourly_soil_moisture_0_to_7cm_delta_1h,
            "real".hourly_soil_moisture_0_to_7cm - lag("real".hourly_soil_moisture_0_to_7cm, 24) OVER w AS real_hourly_soil_moisture_0_to_7cm_delta_24h,
            avg("real".hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_avg_24h,
            avg("real".hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_avg_7d,
            avg("real".hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_avg_14d,
            min("real".hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_min_24h,
            max("real".hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_max_24h,
            max("real".hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_range_24h,
            stddev("real".hourly_soil_moisture_0_to_7cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_0_to_7cm_std_24h,
            lag("real".hourly_soil_moisture_7_to_28cm, 1) OVER w AS real_hourly_soil_moisture_7_to_28cm_lag_1h,
            lag("real".hourly_soil_moisture_7_to_28cm, 3) OVER w AS real_hourly_soil_moisture_7_to_28cm_lag_3h,
            lag("real".hourly_soil_moisture_7_to_28cm, 6) OVER w AS real_hourly_soil_moisture_7_to_28cm_lag_6h,
            lag("real".hourly_soil_moisture_7_to_28cm, 24) OVER w AS real_hourly_soil_moisture_7_to_28cm_lag_24h,
            "real".hourly_soil_moisture_7_to_28cm - lag("real".hourly_soil_moisture_7_to_28cm, 1) OVER w AS real_hourly_soil_moisture_7_to_28cm_delta_1h,
            "real".hourly_soil_moisture_7_to_28cm - lag("real".hourly_soil_moisture_7_to_28cm, 24) OVER w AS real_hourly_soil_moisture_7_to_28cm_delta_24h,
            avg("real".hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_avg_24h,
            avg("real".hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_avg_7d,
            avg("real".hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_avg_14d,
            min("real".hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_min_24h,
            max("real".hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_max_24h,
            max("real".hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_range_24h,
            stddev("real".hourly_soil_moisture_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_7_to_28cm_std_24h,
            lag("real".hourly_soil_temperature_7_to_28cm, 1) OVER w AS real_hourly_soil_temperature_7_to_28cm_lag_1h,
            lag("real".hourly_soil_temperature_7_to_28cm, 3) OVER w AS real_hourly_soil_temperature_7_to_28cm_lag_3h,
            lag("real".hourly_soil_temperature_7_to_28cm, 6) OVER w AS real_hourly_soil_temperature_7_to_28cm_lag_6h,
            lag("real".hourly_soil_temperature_7_to_28cm, 24) OVER w AS real_hourly_soil_temperature_7_to_28cm_lag_24h,
            "real".hourly_soil_temperature_7_to_28cm - lag("real".hourly_soil_temperature_7_to_28cm, 1) OVER w AS real_hourly_soil_temperature_7_to_28cm_delta_1h,
            "real".hourly_soil_temperature_7_to_28cm - lag("real".hourly_soil_temperature_7_to_28cm, 24) OVER w AS real_hourly_soil_temperature_7_to_28cm_delta_24h,
            avg("real".hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_avg_24h,
            avg("real".hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_avg_7d,
            avg("real".hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_avg_14d,
            min("real".hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_min_24h,
            max("real".hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_max_24h,
            max("real".hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_range_24h,
            stddev("real".hourly_soil_temperature_7_to_28cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_7_to_28cm_std_24h,
            lag("real".hourly_soil_moisture_28_to_100cm, 1) OVER w AS real_hourly_soil_moisture_28_to_100cm_lag_1h,
            lag("real".hourly_soil_moisture_28_to_100cm, 3) OVER w AS real_hourly_soil_moisture_28_to_100cm_lag_3h,
            lag("real".hourly_soil_moisture_28_to_100cm, 6) OVER w AS real_hourly_soil_moisture_28_to_100cm_lag_6h,
            lag("real".hourly_soil_moisture_28_to_100cm, 24) OVER w AS real_hourly_soil_moisture_28_to_100cm_lag_24h,
            "real".hourly_soil_moisture_28_to_100cm - lag("real".hourly_soil_moisture_28_to_100cm, 1) OVER w AS real_hourly_soil_moisture_28_to_100cm_delta_1h,
            "real".hourly_soil_moisture_28_to_100cm - lag("real".hourly_soil_moisture_28_to_100cm, 24) OVER w AS real_hourly_soil_moisture_28_to_100cm_delta_24h,
            avg("real".hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_avg_24h,
            avg("real".hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_avg_7d,
            avg("real".hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_avg_14d,
            min("real".hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_min_24h,
            max("real".hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_max_24h,
            max("real".hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_range_24h,
            stddev("real".hourly_soil_moisture_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_28_to_100cm_std_24h,
            lag("real".hourly_soil_moisture_100_to_255cm, 1) OVER w AS real_hourly_soil_moisture_100_to_255cm_lag_1h,
            lag("real".hourly_soil_moisture_100_to_255cm, 3) OVER w AS real_hourly_soil_moisture_100_to_255cm_lag_3h,
            lag("real".hourly_soil_moisture_100_to_255cm, 6) OVER w AS real_hourly_soil_moisture_100_to_255cm_lag_6h,
            lag("real".hourly_soil_moisture_100_to_255cm, 24) OVER w AS real_hourly_soil_moisture_100_to_255cm_lag_24h,
            "real".hourly_soil_moisture_100_to_255cm - lag("real".hourly_soil_moisture_100_to_255cm, 1) OVER w AS real_hourly_soil_moisture_100_to_255cm_delta_1h,
            "real".hourly_soil_moisture_100_to_255cm - lag("real".hourly_soil_moisture_100_to_255cm, 24) OVER w AS real_hourly_soil_moisture_100_to_255cm_delta_24h,
            avg("real".hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_avg_24h,
            avg("real".hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_avg_7d,
            avg("real".hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_avg_14d,
            min("real".hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_min_24h,
            max("real".hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_max_24h,
            max("real".hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_range_24h,
            stddev("real".hourly_soil_moisture_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_moisture_100_to_255cm_std_24h,
            lag("real".hourly_soil_temperature_28_to_100cm, 1) OVER w AS real_hourly_soil_temperature_28_to_100cm_lag_1h,
            lag("real".hourly_soil_temperature_28_to_100cm, 3) OVER w AS real_hourly_soil_temperature_28_to_100cm_lag_3h,
            lag("real".hourly_soil_temperature_28_to_100cm, 6) OVER w AS real_hourly_soil_temperature_28_to_100cm_lag_6h,
            lag("real".hourly_soil_temperature_28_to_100cm, 24) OVER w AS real_hourly_soil_temperature_28_to_100cm_lag_24h,
            "real".hourly_soil_temperature_28_to_100cm - lag("real".hourly_soil_temperature_28_to_100cm, 1) OVER w AS real_hourly_soil_temperature_28_to_100cm_delta_1h,
            "real".hourly_soil_temperature_28_to_100cm - lag("real".hourly_soil_temperature_28_to_100cm, 24) OVER w AS real_hourly_soil_temperature_28_to_100cm_delta_24h,
            avg("real".hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_avg_24h,
            avg("real".hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_avg_7d,
            avg("real".hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_avg_14d,
            min("real".hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_min_24h,
            max("real".hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_max_24h,
            max("real".hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_range_24h,
            stddev("real".hourly_soil_temperature_28_to_100cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_28_to_100cm_std_24h,
            lag("real".hourly_soil_temperature_100_to_255cm, 1) OVER w AS real_hourly_soil_temperature_100_to_255cm_lag_1h,
            lag("real".hourly_soil_temperature_100_to_255cm, 3) OVER w AS real_hourly_soil_temperature_100_to_255cm_lag_3h,
            lag("real".hourly_soil_temperature_100_to_255cm, 6) OVER w AS real_hourly_soil_temperature_100_to_255cm_lag_6h,
            lag("real".hourly_soil_temperature_100_to_255cm, 24) OVER w AS real_hourly_soil_temperature_100_to_255cm_lag_24h,
            "real".hourly_soil_temperature_100_to_255cm - lag("real".hourly_soil_temperature_100_to_255cm, 1) OVER w AS real_hourly_soil_temperature_100_to_255cm_delta_1h,
            "real".hourly_soil_temperature_100_to_255cm - lag("real".hourly_soil_temperature_100_to_255cm, 24) OVER w AS real_hourly_soil_temperature_100_to_255cm_delta_24h,
            avg("real".hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_avg_24h,
            avg("real".hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_avg_7d,
            avg("real".hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_avg_14d,
            min("real".hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_min_24h,
            max("real".hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_max_24h,
            max("real".hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_range_24h,
            stddev("real".hourly_soil_temperature_100_to_255cm) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_hourly_soil_temperature_100_to_255cm_std_24h,
            lag("real".daily_temperature_2m_mean, 1) OVER w AS real_daily_temperature_2m_mean_lag_1h,
            lag("real".daily_temperature_2m_mean, 3) OVER w AS real_daily_temperature_2m_mean_lag_3h,
            lag("real".daily_temperature_2m_mean, 6) OVER w AS real_daily_temperature_2m_mean_lag_6h,
            lag("real".daily_temperature_2m_mean, 24) OVER w AS real_daily_temperature_2m_mean_lag_24h,
            "real".daily_temperature_2m_mean - lag("real".daily_temperature_2m_mean, 1) OVER w AS real_daily_temperature_2m_mean_delta_1h,
            "real".daily_temperature_2m_mean - lag("real".daily_temperature_2m_mean, 24) OVER w AS real_daily_temperature_2m_mean_delta_24h,
            avg("real".daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_avg_24h,
            avg("real".daily_temperature_2m_mean) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_avg_7d,
            avg("real".daily_temperature_2m_mean) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_avg_14d,
            min("real".daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_min_24h,
            max("real".daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_max_24h,
            max("real".daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_range_24h,
            stddev("real".daily_temperature_2m_mean) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_mean_std_24h,
            lag("real".daily_temperature_2m_max, 1) OVER w AS real_daily_temperature_2m_max_lag_1h,
            lag("real".daily_temperature_2m_max, 3) OVER w AS real_daily_temperature_2m_max_lag_3h,
            lag("real".daily_temperature_2m_max, 6) OVER w AS real_daily_temperature_2m_max_lag_6h,
            lag("real".daily_temperature_2m_max, 24) OVER w AS real_daily_temperature_2m_max_lag_24h,
            "real".daily_temperature_2m_max - lag("real".daily_temperature_2m_max, 1) OVER w AS real_daily_temperature_2m_max_delta_1h,
            "real".daily_temperature_2m_max - lag("real".daily_temperature_2m_max, 24) OVER w AS real_daily_temperature_2m_max_delta_24h,
            avg("real".daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_avg_24h,
            avg("real".daily_temperature_2m_max) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_avg_7d,
            avg("real".daily_temperature_2m_max) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_avg_14d,
            min("real".daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_min_24h,
            max("real".daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_max_24h,
            max("real".daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_range_24h,
            stddev("real".daily_temperature_2m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_max_std_24h,
            lag("real".daily_temperature_2m_min, 1) OVER w AS real_daily_temperature_2m_min_lag_1h,
            lag("real".daily_temperature_2m_min, 3) OVER w AS real_daily_temperature_2m_min_lag_3h,
            lag("real".daily_temperature_2m_min, 6) OVER w AS real_daily_temperature_2m_min_lag_6h,
            lag("real".daily_temperature_2m_min, 24) OVER w AS real_daily_temperature_2m_min_lag_24h,
            "real".daily_temperature_2m_min - lag("real".daily_temperature_2m_min, 1) OVER w AS real_daily_temperature_2m_min_delta_1h,
            "real".daily_temperature_2m_min - lag("real".daily_temperature_2m_min, 24) OVER w AS real_daily_temperature_2m_min_delta_24h,
            avg("real".daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_avg_24h,
            avg("real".daily_temperature_2m_min) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_avg_7d,
            avg("real".daily_temperature_2m_min) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_avg_14d,
            min("real".daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_min_24h,
            max("real".daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_max_24h,
            max("real".daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_range_24h,
            stddev("real".daily_temperature_2m_min) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_temperature_2m_min_std_24h,
            lag("real".daily_sunshine_duration, 1) OVER w AS real_daily_sunshine_duration_lag_1h,
            lag("real".daily_sunshine_duration, 3) OVER w AS real_daily_sunshine_duration_lag_3h,
            lag("real".daily_sunshine_duration, 6) OVER w AS real_daily_sunshine_duration_lag_6h,
            lag("real".daily_sunshine_duration, 24) OVER w AS real_daily_sunshine_duration_lag_24h,
            "real".daily_sunshine_duration - lag("real".daily_sunshine_duration, 1) OVER w AS real_daily_sunshine_duration_delta_1h,
            "real".daily_sunshine_duration - lag("real".daily_sunshine_duration, 24) OVER w AS real_daily_sunshine_duration_delta_24h,
            avg("real".daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_avg_24h,
            avg("real".daily_sunshine_duration) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_avg_7d,
            avg("real".daily_sunshine_duration) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_avg_14d,
            min("real".daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_min_24h,
            max("real".daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_max_24h,
            max("real".daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_range_24h,
            stddev("real".daily_sunshine_duration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_sunshine_duration_std_24h,
            lag("real".daily_precipitation_sum, 1) OVER w AS real_daily_precipitation_sum_lag_1h,
            lag("real".daily_precipitation_sum, 3) OVER w AS real_daily_precipitation_sum_lag_3h,
            lag("real".daily_precipitation_sum, 6) OVER w AS real_daily_precipitation_sum_lag_6h,
            lag("real".daily_precipitation_sum, 24) OVER w AS real_daily_precipitation_sum_lag_24h,
            "real".daily_precipitation_sum - lag("real".daily_precipitation_sum, 1) OVER w AS real_daily_precipitation_sum_delta_1h,
            "real".daily_precipitation_sum - lag("real".daily_precipitation_sum, 24) OVER w AS real_daily_precipitation_sum_delta_24h,
            avg("real".daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_avg_24h,
            avg("real".daily_precipitation_sum) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_avg_7d,
            avg("real".daily_precipitation_sum) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_avg_14d,
            min("real".daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_min_24h,
            max("real".daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_max_24h,
            max("real".daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_range_24h,
            stddev("real".daily_precipitation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_precipitation_sum_std_24h,
            lag("real".daily_rain_sum, 1) OVER w AS real_daily_rain_sum_lag_1h,
            lag("real".daily_rain_sum, 3) OVER w AS real_daily_rain_sum_lag_3h,
            lag("real".daily_rain_sum, 6) OVER w AS real_daily_rain_sum_lag_6h,
            lag("real".daily_rain_sum, 24) OVER w AS real_daily_rain_sum_lag_24h,
            "real".daily_rain_sum - lag("real".daily_rain_sum, 1) OVER w AS real_daily_rain_sum_delta_1h,
            "real".daily_rain_sum - lag("real".daily_rain_sum, 24) OVER w AS real_daily_rain_sum_delta_24h,
            avg("real".daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_avg_24h,
            avg("real".daily_rain_sum) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_avg_7d,
            avg("real".daily_rain_sum) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_avg_14d,
            min("real".daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_min_24h,
            max("real".daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_max_24h,
            max("real".daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_range_24h,
            stddev("real".daily_rain_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_rain_sum_std_24h,
            lag("real".daily_snowfall_sum, 1) OVER w AS real_daily_snowfall_sum_lag_1h,
            lag("real".daily_snowfall_sum, 3) OVER w AS real_daily_snowfall_sum_lag_3h,
            lag("real".daily_snowfall_sum, 6) OVER w AS real_daily_snowfall_sum_lag_6h,
            lag("real".daily_snowfall_sum, 24) OVER w AS real_daily_snowfall_sum_lag_24h,
            "real".daily_snowfall_sum - lag("real".daily_snowfall_sum, 1) OVER w AS real_daily_snowfall_sum_delta_1h,
            "real".daily_snowfall_sum - lag("real".daily_snowfall_sum, 24) OVER w AS real_daily_snowfall_sum_delta_24h,
            avg("real".daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_avg_24h,
            avg("real".daily_snowfall_sum) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_avg_7d,
            avg("real".daily_snowfall_sum) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_avg_14d,
            min("real".daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_min_24h,
            max("real".daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_max_24h,
            max("real".daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_range_24h,
            stddev("real".daily_snowfall_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_snowfall_sum_std_24h,
            lag("real".daily_shortwave_radiation_sum, 1) OVER w AS real_daily_shortwave_radiation_sum_lag_1h,
            lag("real".daily_shortwave_radiation_sum, 3) OVER w AS real_daily_shortwave_radiation_sum_lag_3h,
            lag("real".daily_shortwave_radiation_sum, 6) OVER w AS real_daily_shortwave_radiation_sum_lag_6h,
            lag("real".daily_shortwave_radiation_sum, 24) OVER w AS real_daily_shortwave_radiation_sum_lag_24h,
            "real".daily_shortwave_radiation_sum - lag("real".daily_shortwave_radiation_sum, 1) OVER w AS real_daily_shortwave_radiation_sum_delta_1h,
            "real".daily_shortwave_radiation_sum - lag("real".daily_shortwave_radiation_sum, 24) OVER w AS real_daily_shortwave_radiation_sum_delta_24h,
            avg("real".daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_avg_24h,
            avg("real".daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_avg_7d,
            avg("real".daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_avg_14d,
            min("real".daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_min_24h,
            max("real".daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_max_24h,
            max("real".daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_range_24h,
            stddev("real".daily_shortwave_radiation_sum) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_shortwave_radiation_sum_std_24h,
            lag("real".daily_et0_fao_evapotranspiration, 1) OVER w AS real_daily_et0_fao_evapotranspiration_lag_1h,
            lag("real".daily_et0_fao_evapotranspiration, 3) OVER w AS real_daily_et0_fao_evapotranspiration_lag_3h,
            lag("real".daily_et0_fao_evapotranspiration, 6) OVER w AS real_daily_et0_fao_evapotranspiration_lag_6h,
            lag("real".daily_et0_fao_evapotranspiration, 24) OVER w AS real_daily_et0_fao_evapotranspiration_lag_24h,
            "real".daily_et0_fao_evapotranspiration - lag("real".daily_et0_fao_evapotranspiration, 1) OVER w AS real_daily_et0_fao_evapotranspiration_delta_1h,
            "real".daily_et0_fao_evapotranspiration - lag("real".daily_et0_fao_evapotranspiration, 24) OVER w AS real_daily_et0_fao_evapotranspiration_delta_24h,
            avg("real".daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_avg_24h,
            avg("real".daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_avg_7d,
            avg("real".daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_avg_14d,
            min("real".daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_min_24h,
            max("real".daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_max_24h,
            max("real".daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_range_24h,
            stddev("real".daily_et0_fao_evapotranspiration) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_et0_fao_evapotranspiration_std_24h,
            lag("real".daily_wind_speed_10m_max, 1) OVER w AS real_daily_wind_speed_10m_max_lag_1h,
            lag("real".daily_wind_speed_10m_max, 3) OVER w AS real_daily_wind_speed_10m_max_lag_3h,
            lag("real".daily_wind_speed_10m_max, 6) OVER w AS real_daily_wind_speed_10m_max_lag_6h,
            lag("real".daily_wind_speed_10m_max, 24) OVER w AS real_daily_wind_speed_10m_max_lag_24h,
            "real".daily_wind_speed_10m_max - lag("real".daily_wind_speed_10m_max, 1) OVER w AS real_daily_wind_speed_10m_max_delta_1h,
            "real".daily_wind_speed_10m_max - lag("real".daily_wind_speed_10m_max, 24) OVER w AS real_daily_wind_speed_10m_max_delta_24h,
            avg("real".daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_avg_24h,
            avg("real".daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_avg_7d,
            avg("real".daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_avg_14d,
            min("real".daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_min_24h,
            max("real".daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_max_24h,
            max("real".daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - min("real".daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_range_24h,
            stddev("real".daily_wind_speed_10m_max) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS real_daily_wind_speed_10m_max_std_24h
           FROM open_meteo.historical_weather "real"
             LEFT JOIN open_meteo.historical_weather_forecast f ON f."timestamp" = "real"."timestamp" AND f.resource_eic::text = "real".resource_eic::text
          WHERE f."timestamp" IS NULL
          WINDOW w AS (PARTITION BY "real".resource_eic ORDER BY "real"."timestamp")
        )
 SELECT "timestamp",
    date,
    resource_eic,
    real_hourly_temperature_2m,
    real_hourly_et0_fao_evapotranspiration,
    real_hourly_rain,
    real_hourly_snowfall,
    real_hourly_snow_depth,
    real_hourly_dew_point_2m,
    real_hourly_relative_humidity_2m,
    real_hourly_weather_code,
    real_hourly_cloud_cover,
    real_hourly_wind_speed_10m,
    real_hourly_soil_temperature_0_to_7cm,
    real_hourly_soil_moisture_0_to_7cm,
    real_hourly_soil_moisture_7_to_28cm,
    real_hourly_soil_temperature_7_to_28cm,
    real_hourly_soil_moisture_28_to_100cm,
    real_hourly_soil_moisture_100_to_255cm,
    real_hourly_soil_temperature_28_to_100cm,
    real_hourly_soil_temperature_100_to_255cm,
    real_daily_weather_code,
    real_daily_temperature_2m_mean,
    real_daily_temperature_2m_max,
    real_daily_temperature_2m_min,
    real_daily_sunshine_duration,
    real_daily_sunrise,
    real_daily_sunset,
    real_daily_precipitation_sum,
    real_daily_rain_sum,
    real_daily_snowfall_sum,
    real_daily_shortwave_radiation_sum,
    real_daily_et0_fao_evapotranspiration,
    real_daily_wind_speed_10m_max,
    hour,
    day_of_year,
    month,
    hour_sin,
    hour_cos,
    doy_sin,
    doy_cos,
    month_sin,
    month_cos,
    real_hourly_temperature_2m_lag_1h,
    real_hourly_temperature_2m_lag_3h,
    real_hourly_temperature_2m_lag_6h,
    real_hourly_temperature_2m_lag_24h,
    real_hourly_temperature_2m_delta_1h,
    real_hourly_temperature_2m_delta_24h,
    real_hourly_temperature_2m_avg_24h,
    real_hourly_temperature_2m_avg_7d,
    real_hourly_temperature_2m_avg_14d,
    real_hourly_temperature_2m_min_24h,
    real_hourly_temperature_2m_max_24h,
    real_hourly_temperature_2m_range_24h,
    real_hourly_temperature_2m_std_24h,
    real_hourly_et0_fao_evapotranspiration_lag_1h,
    real_hourly_et0_fao_evapotranspiration_lag_3h,
    real_hourly_et0_fao_evapotranspiration_lag_6h,
    real_hourly_et0_fao_evapotranspiration_lag_24h,
    real_hourly_et0_fao_evapotranspiration_delta_1h,
    real_hourly_et0_fao_evapotranspiration_delta_24h,
    real_hourly_et0_fao_evapotranspiration_avg_24h,
    real_hourly_et0_fao_evapotranspiration_avg_7d,
    real_hourly_et0_fao_evapotranspiration_avg_14d,
    real_hourly_et0_fao_evapotranspiration_min_24h,
    real_hourly_et0_fao_evapotranspiration_max_24h,
    real_hourly_et0_fao_evapotranspiration_range_24h,
    real_hourly_et0_fao_evapotranspiration_std_24h,
    real_hourly_rain_lag_1h,
    real_hourly_rain_lag_3h,
    real_hourly_rain_lag_6h,
    real_hourly_rain_lag_24h,
    real_hourly_rain_delta_1h,
    real_hourly_rain_delta_24h,
    real_hourly_rain_avg_24h,
    real_hourly_rain_avg_7d,
    real_hourly_rain_avg_14d,
    real_hourly_rain_min_24h,
    real_hourly_rain_max_24h,
    real_hourly_rain_range_24h,
    real_hourly_rain_std_24h,
    real_hourly_snowfall_lag_1h,
    real_hourly_snowfall_lag_3h,
    real_hourly_snowfall_lag_6h,
    real_hourly_snowfall_lag_24h,
    real_hourly_snowfall_delta_1h,
    real_hourly_snowfall_delta_24h,
    real_hourly_snowfall_avg_24h,
    real_hourly_snowfall_avg_7d,
    real_hourly_snowfall_avg_14d,
    real_hourly_snowfall_min_24h,
    real_hourly_snowfall_max_24h,
    real_hourly_snowfall_range_24h,
    real_hourly_snowfall_std_24h,
    real_hourly_snow_depth_lag_1h,
    real_hourly_snow_depth_lag_3h,
    real_hourly_snow_depth_lag_6h,
    real_hourly_snow_depth_lag_24h,
    real_hourly_snow_depth_delta_1h,
    real_hourly_snow_depth_delta_24h,
    real_hourly_snow_depth_avg_24h,
    real_hourly_snow_depth_avg_7d,
    real_hourly_snow_depth_avg_14d,
    real_hourly_snow_depth_min_24h,
    real_hourly_snow_depth_max_24h,
    real_hourly_snow_depth_range_24h,
    real_hourly_snow_depth_std_24h,
    real_hourly_dew_point_2m_lag_1h,
    real_hourly_dew_point_2m_lag_3h,
    real_hourly_dew_point_2m_lag_6h,
    real_hourly_dew_point_2m_lag_24h,
    real_hourly_dew_point_2m_delta_1h,
    real_hourly_dew_point_2m_delta_24h,
    real_hourly_dew_point_2m_avg_24h,
    real_hourly_dew_point_2m_avg_7d,
    real_hourly_dew_point_2m_avg_14d,
    real_hourly_dew_point_2m_min_24h,
    real_hourly_dew_point_2m_max_24h,
    real_hourly_dew_point_2m_range_24h,
    real_hourly_dew_point_2m_std_24h,
    real_hourly_relative_humidity_2m_lag_1h,
    real_hourly_relative_humidity_2m_lag_3h,
    real_hourly_relative_humidity_2m_lag_6h,
    real_hourly_relative_humidity_2m_lag_24h,
    real_hourly_relative_humidity_2m_delta_1h,
    real_hourly_relative_humidity_2m_delta_24h,
    real_hourly_relative_humidity_2m_avg_24h,
    real_hourly_relative_humidity_2m_avg_7d,
    real_hourly_relative_humidity_2m_avg_14d,
    real_hourly_relative_humidity_2m_min_24h,
    real_hourly_relative_humidity_2m_max_24h,
    real_hourly_relative_humidity_2m_range_24h,
    real_hourly_relative_humidity_2m_std_24h,
    real_hourly_cloud_cover_lag_1h,
    real_hourly_cloud_cover_lag_3h,
    real_hourly_cloud_cover_lag_6h,
    real_hourly_cloud_cover_lag_24h,
    real_hourly_cloud_cover_delta_1h,
    real_hourly_cloud_cover_delta_24h,
    real_hourly_cloud_cover_avg_24h,
    real_hourly_cloud_cover_avg_7d,
    real_hourly_cloud_cover_avg_14d,
    real_hourly_cloud_cover_min_24h,
    real_hourly_cloud_cover_max_24h,
    real_hourly_cloud_cover_range_24h,
    real_hourly_cloud_cover_std_24h,
    real_hourly_wind_speed_10m_lag_1h,
    real_hourly_wind_speed_10m_lag_3h,
    real_hourly_wind_speed_10m_lag_6h,
    real_hourly_wind_speed_10m_lag_24h,
    real_hourly_wind_speed_10m_delta_1h,
    real_hourly_wind_speed_10m_delta_24h,
    real_hourly_wind_speed_10m_avg_24h,
    real_hourly_wind_speed_10m_avg_7d,
    real_hourly_wind_speed_10m_avg_14d,
    real_hourly_wind_speed_10m_min_24h,
    real_hourly_wind_speed_10m_max_24h,
    real_hourly_wind_speed_10m_range_24h,
    real_hourly_wind_speed_10m_std_24h,
    real_hourly_soil_temperature_0_to_7cm_lag_1h,
    real_hourly_soil_temperature_0_to_7cm_lag_3h,
    real_hourly_soil_temperature_0_to_7cm_lag_6h,
    real_hourly_soil_temperature_0_to_7cm_lag_24h,
    real_hourly_soil_temperature_0_to_7cm_delta_1h,
    real_hourly_soil_temperature_0_to_7cm_delta_24h,
    real_hourly_soil_temperature_0_to_7cm_avg_24h,
    real_hourly_soil_temperature_0_to_7cm_avg_7d,
    real_hourly_soil_temperature_0_to_7cm_avg_14d,
    real_hourly_soil_temperature_0_to_7cm_min_24h,
    real_hourly_soil_temperature_0_to_7cm_max_24h,
    real_hourly_soil_temperature_0_to_7cm_range_24h,
    real_hourly_soil_temperature_0_to_7cm_std_24h,
    real_hourly_soil_moisture_0_to_7cm_lag_1h,
    real_hourly_soil_moisture_0_to_7cm_lag_3h,
    real_hourly_soil_moisture_0_to_7cm_lag_6h,
    real_hourly_soil_moisture_0_to_7cm_lag_24h,
    real_hourly_soil_moisture_0_to_7cm_delta_1h,
    real_hourly_soil_moisture_0_to_7cm_delta_24h,
    real_hourly_soil_moisture_0_to_7cm_avg_24h,
    real_hourly_soil_moisture_0_to_7cm_avg_7d,
    real_hourly_soil_moisture_0_to_7cm_avg_14d,
    real_hourly_soil_moisture_0_to_7cm_min_24h,
    real_hourly_soil_moisture_0_to_7cm_max_24h,
    real_hourly_soil_moisture_0_to_7cm_range_24h,
    real_hourly_soil_moisture_0_to_7cm_std_24h,
    real_hourly_soil_moisture_7_to_28cm_lag_1h,
    real_hourly_soil_moisture_7_to_28cm_lag_3h,
    real_hourly_soil_moisture_7_to_28cm_lag_6h,
    real_hourly_soil_moisture_7_to_28cm_lag_24h,
    real_hourly_soil_moisture_7_to_28cm_delta_1h,
    real_hourly_soil_moisture_7_to_28cm_delta_24h,
    real_hourly_soil_moisture_7_to_28cm_avg_24h,
    real_hourly_soil_moisture_7_to_28cm_avg_7d,
    real_hourly_soil_moisture_7_to_28cm_avg_14d,
    real_hourly_soil_moisture_7_to_28cm_min_24h,
    real_hourly_soil_moisture_7_to_28cm_max_24h,
    real_hourly_soil_moisture_7_to_28cm_range_24h,
    real_hourly_soil_moisture_7_to_28cm_std_24h,
    real_hourly_soil_temperature_7_to_28cm_lag_1h,
    real_hourly_soil_temperature_7_to_28cm_lag_3h,
    real_hourly_soil_temperature_7_to_28cm_lag_6h,
    real_hourly_soil_temperature_7_to_28cm_lag_24h,
    real_hourly_soil_temperature_7_to_28cm_delta_1h,
    real_hourly_soil_temperature_7_to_28cm_delta_24h,
    real_hourly_soil_temperature_7_to_28cm_avg_24h,
    real_hourly_soil_temperature_7_to_28cm_avg_7d,
    real_hourly_soil_temperature_7_to_28cm_avg_14d,
    real_hourly_soil_temperature_7_to_28cm_min_24h,
    real_hourly_soil_temperature_7_to_28cm_max_24h,
    real_hourly_soil_temperature_7_to_28cm_range_24h,
    real_hourly_soil_temperature_7_to_28cm_std_24h,
    real_hourly_soil_moisture_28_to_100cm_lag_1h,
    real_hourly_soil_moisture_28_to_100cm_lag_3h,
    real_hourly_soil_moisture_28_to_100cm_lag_6h,
    real_hourly_soil_moisture_28_to_100cm_lag_24h,
    real_hourly_soil_moisture_28_to_100cm_delta_1h,
    real_hourly_soil_moisture_28_to_100cm_delta_24h,
    real_hourly_soil_moisture_28_to_100cm_avg_24h,
    real_hourly_soil_moisture_28_to_100cm_avg_7d,
    real_hourly_soil_moisture_28_to_100cm_avg_14d,
    real_hourly_soil_moisture_28_to_100cm_min_24h,
    real_hourly_soil_moisture_28_to_100cm_max_24h,
    real_hourly_soil_moisture_28_to_100cm_range_24h,
    real_hourly_soil_moisture_28_to_100cm_std_24h,
    real_hourly_soil_moisture_100_to_255cm_lag_1h,
    real_hourly_soil_moisture_100_to_255cm_lag_3h,
    real_hourly_soil_moisture_100_to_255cm_lag_6h,
    real_hourly_soil_moisture_100_to_255cm_lag_24h,
    real_hourly_soil_moisture_100_to_255cm_delta_1h,
    real_hourly_soil_moisture_100_to_255cm_delta_24h,
    real_hourly_soil_moisture_100_to_255cm_avg_24h,
    real_hourly_soil_moisture_100_to_255cm_avg_7d,
    real_hourly_soil_moisture_100_to_255cm_avg_14d,
    real_hourly_soil_moisture_100_to_255cm_min_24h,
    real_hourly_soil_moisture_100_to_255cm_max_24h,
    real_hourly_soil_moisture_100_to_255cm_range_24h,
    real_hourly_soil_moisture_100_to_255cm_std_24h,
    real_hourly_soil_temperature_28_to_100cm_lag_1h,
    real_hourly_soil_temperature_28_to_100cm_lag_3h,
    real_hourly_soil_temperature_28_to_100cm_lag_6h,
    real_hourly_soil_temperature_28_to_100cm_lag_24h,
    real_hourly_soil_temperature_28_to_100cm_delta_1h,
    real_hourly_soil_temperature_28_to_100cm_delta_24h,
    real_hourly_soil_temperature_28_to_100cm_avg_24h,
    real_hourly_soil_temperature_28_to_100cm_avg_7d,
    real_hourly_soil_temperature_28_to_100cm_avg_14d,
    real_hourly_soil_temperature_28_to_100cm_min_24h,
    real_hourly_soil_temperature_28_to_100cm_max_24h,
    real_hourly_soil_temperature_28_to_100cm_range_24h,
    real_hourly_soil_temperature_28_to_100cm_std_24h,
    real_hourly_soil_temperature_100_to_255cm_lag_1h,
    real_hourly_soil_temperature_100_to_255cm_lag_3h,
    real_hourly_soil_temperature_100_to_255cm_lag_6h,
    real_hourly_soil_temperature_100_to_255cm_lag_24h,
    real_hourly_soil_temperature_100_to_255cm_delta_1h,
    real_hourly_soil_temperature_100_to_255cm_delta_24h,
    real_hourly_soil_temperature_100_to_255cm_avg_24h,
    real_hourly_soil_temperature_100_to_255cm_avg_7d,
    real_hourly_soil_temperature_100_to_255cm_avg_14d,
    real_hourly_soil_temperature_100_to_255cm_min_24h,
    real_hourly_soil_temperature_100_to_255cm_max_24h,
    real_hourly_soil_temperature_100_to_255cm_range_24h,
    real_hourly_soil_temperature_100_to_255cm_std_24h,
    real_daily_temperature_2m_mean_lag_1h,
    real_daily_temperature_2m_mean_lag_3h,
    real_daily_temperature_2m_mean_lag_6h,
    real_daily_temperature_2m_mean_lag_24h,
    real_daily_temperature_2m_mean_delta_1h,
    real_daily_temperature_2m_mean_delta_24h,
    real_daily_temperature_2m_mean_avg_24h,
    real_daily_temperature_2m_mean_avg_7d,
    real_daily_temperature_2m_mean_avg_14d,
    real_daily_temperature_2m_mean_min_24h,
    real_daily_temperature_2m_mean_max_24h,
    real_daily_temperature_2m_mean_range_24h,
    real_daily_temperature_2m_mean_std_24h,
    real_daily_temperature_2m_max_lag_1h,
    real_daily_temperature_2m_max_lag_3h,
    real_daily_temperature_2m_max_lag_6h,
    real_daily_temperature_2m_max_lag_24h,
    real_daily_temperature_2m_max_delta_1h,
    real_daily_temperature_2m_max_delta_24h,
    real_daily_temperature_2m_max_avg_24h,
    real_daily_temperature_2m_max_avg_7d,
    real_daily_temperature_2m_max_avg_14d,
    real_daily_temperature_2m_max_min_24h,
    real_daily_temperature_2m_max_max_24h,
    real_daily_temperature_2m_max_range_24h,
    real_daily_temperature_2m_max_std_24h,
    real_daily_temperature_2m_min_lag_1h,
    real_daily_temperature_2m_min_lag_3h,
    real_daily_temperature_2m_min_lag_6h,
    real_daily_temperature_2m_min_lag_24h,
    real_daily_temperature_2m_min_delta_1h,
    real_daily_temperature_2m_min_delta_24h,
    real_daily_temperature_2m_min_avg_24h,
    real_daily_temperature_2m_min_avg_7d,
    real_daily_temperature_2m_min_avg_14d,
    real_daily_temperature_2m_min_min_24h,
    real_daily_temperature_2m_min_max_24h,
    real_daily_temperature_2m_min_range_24h,
    real_daily_temperature_2m_min_std_24h,
    real_daily_sunshine_duration_lag_1h,
    real_daily_sunshine_duration_lag_3h,
    real_daily_sunshine_duration_lag_6h,
    real_daily_sunshine_duration_lag_24h,
    real_daily_sunshine_duration_delta_1h,
    real_daily_sunshine_duration_delta_24h,
    real_daily_sunshine_duration_avg_24h,
    real_daily_sunshine_duration_avg_7d,
    real_daily_sunshine_duration_avg_14d,
    real_daily_sunshine_duration_min_24h,
    real_daily_sunshine_duration_max_24h,
    real_daily_sunshine_duration_range_24h,
    real_daily_sunshine_duration_std_24h,
    real_daily_precipitation_sum_lag_1h,
    real_daily_precipitation_sum_lag_3h,
    real_daily_precipitation_sum_lag_6h,
    real_daily_precipitation_sum_lag_24h,
    real_daily_precipitation_sum_delta_1h,
    real_daily_precipitation_sum_delta_24h,
    real_daily_precipitation_sum_avg_24h,
    real_daily_precipitation_sum_avg_7d,
    real_daily_precipitation_sum_avg_14d,
    real_daily_precipitation_sum_min_24h,
    real_daily_precipitation_sum_max_24h,
    real_daily_precipitation_sum_range_24h,
    real_daily_precipitation_sum_std_24h,
    real_daily_rain_sum_lag_1h,
    real_daily_rain_sum_lag_3h,
    real_daily_rain_sum_lag_6h,
    real_daily_rain_sum_lag_24h,
    real_daily_rain_sum_delta_1h,
    real_daily_rain_sum_delta_24h,
    real_daily_rain_sum_avg_24h,
    real_daily_rain_sum_avg_7d,
    real_daily_rain_sum_avg_14d,
    real_daily_rain_sum_min_24h,
    real_daily_rain_sum_max_24h,
    real_daily_rain_sum_range_24h,
    real_daily_rain_sum_std_24h,
    real_daily_snowfall_sum_lag_1h,
    real_daily_snowfall_sum_lag_3h,
    real_daily_snowfall_sum_lag_6h,
    real_daily_snowfall_sum_lag_24h,
    real_daily_snowfall_sum_delta_1h,
    real_daily_snowfall_sum_delta_24h,
    real_daily_snowfall_sum_avg_24h,
    real_daily_snowfall_sum_avg_7d,
    real_daily_snowfall_sum_avg_14d,
    real_daily_snowfall_sum_min_24h,
    real_daily_snowfall_sum_max_24h,
    real_daily_snowfall_sum_range_24h,
    real_daily_snowfall_sum_std_24h,
    real_daily_shortwave_radiation_sum_lag_1h,
    real_daily_shortwave_radiation_sum_lag_3h,
    real_daily_shortwave_radiation_sum_lag_6h,
    real_daily_shortwave_radiation_sum_lag_24h,
    real_daily_shortwave_radiation_sum_delta_1h,
    real_daily_shortwave_radiation_sum_delta_24h,
    real_daily_shortwave_radiation_sum_avg_24h,
    real_daily_shortwave_radiation_sum_avg_7d,
    real_daily_shortwave_radiation_sum_avg_14d,
    real_daily_shortwave_radiation_sum_min_24h,
    real_daily_shortwave_radiation_sum_max_24h,
    real_daily_shortwave_radiation_sum_range_24h,
    real_daily_shortwave_radiation_sum_std_24h,
    real_daily_et0_fao_evapotranspiration_lag_1h,
    real_daily_et0_fao_evapotranspiration_lag_3h,
    real_daily_et0_fao_evapotranspiration_lag_6h,
    real_daily_et0_fao_evapotranspiration_lag_24h,
    real_daily_et0_fao_evapotranspiration_delta_1h,
    real_daily_et0_fao_evapotranspiration_delta_24h,
    real_daily_et0_fao_evapotranspiration_avg_24h,
    real_daily_et0_fao_evapotranspiration_avg_7d,
    real_daily_et0_fao_evapotranspiration_avg_14d,
    real_daily_et0_fao_evapotranspiration_min_24h,
    real_daily_et0_fao_evapotranspiration_max_24h,
    real_daily_et0_fao_evapotranspiration_range_24h,
    real_daily_et0_fao_evapotranspiration_std_24h,
    real_daily_wind_speed_10m_max_lag_1h,
    real_daily_wind_speed_10m_max_lag_3h,
    real_daily_wind_speed_10m_max_lag_6h,
    real_daily_wind_speed_10m_max_lag_24h,
    real_daily_wind_speed_10m_max_delta_1h,
    real_daily_wind_speed_10m_max_delta_24h,
    real_daily_wind_speed_10m_max_avg_24h,
    real_daily_wind_speed_10m_max_avg_7d,
    real_daily_wind_speed_10m_max_avg_14d,
    real_daily_wind_speed_10m_max_min_24h,
    real_daily_wind_speed_10m_max_max_24h,
    real_daily_wind_speed_10m_max_range_24h,
    real_daily_wind_speed_10m_max_std_24h
   FROM base;
```

<a id="open_meteo-forecast"></a>

## open_meteo.forecast

- Type: `TABLE`
- Columns: `35`
- Rows: `16128`
- Comment: Current Open-Meteo weather forecasts by power plant location, target timestamp, and forecast run with hourly and daily weather variables.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `character varying(50)` | Canonical power-plant identity whose API request coordinates are resolved from geo.resource_locations. |
| 2 | `date` | `date` |  |
| 3 | `timestamp` | `timestamp with time zone` |  |
| 4 | `hourly_temperature_2m` | `double precision` |  |
| 5 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 6 | `hourly_rain` | `double precision` |  |
| 7 | `hourly_snowfall` | `double precision` |  |
| 8 | `hourly_snow_depth` | `double precision` |  |
| 9 | `hourly_dew_point_2m` | `double precision` |  |
| 10 | `hourly_relative_humidity_2m` | `double precision` |  |
| 11 | `hourly_weather_code` | `integer` |  |
| 12 | `hourly_cloud_cover` | `double precision` |  |
| 13 | `hourly_wind_speed_10m` | `double precision` |  |
| 14 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 15 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 16 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 17 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 18 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 19 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 20 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 21 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 22 | `daily_weather_code` | `integer` |  |
| 23 | `daily_temperature_2m_mean` | `double precision` |  |
| 24 | `daily_temperature_2m_max` | `double precision` |  |
| 25 | `daily_temperature_2m_min` | `double precision` |  |
| 26 | `daily_sunshine_duration` | `double precision` |  |
| 27 | `daily_sunrise` | `bigint` |  |
| 28 | `daily_sunset` | `bigint` |  |
| 29 | `daily_precipitation_sum` | `double precision` |  |
| 30 | `daily_rain_sum` | `double precision` |  |
| 31 | `daily_snowfall_sum` | `double precision` |  |
| 32 | `daily_shortwave_radiation_sum` | `double precision` |  |
| 33 | `daily_et0_fao_evapotranspiration` | `double precision` |  |
| 34 | `daily_wind_speed_10m_max` | `double precision` |  |
| 35 | `forecast_timestamp` | `timestamp with time zone` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="open_meteo-historical_source_sync_state"></a>

## open_meteo.historical_source_sync_state

- Type: `TABLE`
- Columns: `5`
- Rows: `192`
- Comment: Coordinate provenance by historical Open-Meteo source relation and resource, bootstrapped before geo rebuilds and updated after atomic replacement.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `source_relation` | `text` |  |
| 2 | `resource_eic` | `character varying(50)` |  |
| 3 | `source_latitude` | `double precision` | Latitude attributed to the stored resource weather rows. |
| 4 | `source_longitude` | `double precision` | Longitude attributed to the stored resource weather rows. |
| 5 | `location_state_updated_at` | `timestamp with time zone` | Time when coordinate provenance was bootstrapped or updated after atomic replacement. |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="open_meteo-historical_weather"></a>

## open_meteo.historical_weather

- Type: `TABLE`
- Columns: `34`
- Rows: `8416512`
- Comment: Historical Open-Meteo weather data by power plant location and timestamp with hourly and daily weather variables.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `character varying(50)` | Canonical power-plant identity whose API request coordinates are resolved from geo.resource_locations. |
| 2 | `date` | `date` |  |
| 3 | `timestamp` | `timestamp with time zone` |  |
| 4 | `hourly_temperature_2m` | `double precision` |  |
| 5 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 6 | `hourly_rain` | `double precision` |  |
| 7 | `hourly_snowfall` | `double precision` |  |
| 8 | `hourly_snow_depth` | `double precision` |  |
| 9 | `hourly_dew_point_2m` | `double precision` |  |
| 10 | `hourly_relative_humidity_2m` | `double precision` |  |
| 11 | `hourly_weather_code` | `integer` |  |
| 12 | `hourly_cloud_cover` | `double precision` |  |
| 13 | `hourly_wind_speed_10m` | `double precision` |  |
| 14 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 15 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 16 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 17 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 18 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 19 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 20 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 21 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 22 | `daily_weather_code` | `integer` |  |
| 23 | `daily_temperature_2m_mean` | `double precision` |  |
| 24 | `daily_temperature_2m_max` | `double precision` |  |
| 25 | `daily_temperature_2m_min` | `double precision` |  |
| 26 | `daily_sunshine_duration` | `double precision` |  |
| 27 | `daily_sunrise` | `bigint` |  |
| 28 | `daily_sunset` | `bigint` |  |
| 29 | `daily_precipitation_sum` | `double precision` |  |
| 30 | `daily_rain_sum` | `double precision` |  |
| 31 | `daily_snowfall_sum` | `double precision` |  |
| 32 | `daily_shortwave_radiation_sum` | `double precision` |  |
| 33 | `daily_et0_fao_evapotranspiration` | `double precision` |  |
| 34 | `daily_wind_speed_10m_max` | `double precision` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="open_meteo-historical_weather_forecast"></a>

## open_meteo.historical_weather_forecast

- Type: `TABLE`
- Columns: `34`
- Rows: `3437568`
- Comment: Historical Open-Meteo weather forecasts by power plant location and timestamp with hourly and daily weather variables.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `character varying(50)` | Canonical power-plant identity whose API request coordinates are resolved from geo.resource_locations. |
| 2 | `date` | `date` |  |
| 3 | `timestamp` | `timestamp with time zone` |  |
| 4 | `hourly_temperature_2m` | `double precision` |  |
| 5 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 6 | `hourly_rain` | `double precision` |  |
| 7 | `hourly_snowfall` | `double precision` |  |
| 8 | `hourly_snow_depth` | `double precision` |  |
| 9 | `hourly_dew_point_2m` | `double precision` |  |
| 10 | `hourly_relative_humidity_2m` | `double precision` |  |
| 11 | `hourly_weather_code` | `integer` |  |
| 12 | `hourly_cloud_cover` | `double precision` |  |
| 13 | `hourly_wind_speed_10m` | `double precision` |  |
| 14 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 15 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 16 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 17 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 18 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 19 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 20 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 21 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 22 | `daily_weather_code` | `integer` |  |
| 23 | `daily_temperature_2m_mean` | `double precision` |  |
| 24 | `daily_temperature_2m_max` | `double precision` |  |
| 25 | `daily_temperature_2m_min` | `double precision` |  |
| 26 | `daily_sunshine_duration` | `double precision` |  |
| 27 | `daily_sunrise` | `bigint` |  |
| 28 | `daily_sunset` | `bigint` |  |
| 29 | `daily_precipitation_sum` | `double precision` |  |
| 30 | `daily_rain_sum` | `double precision` |  |
| 31 | `daily_snowfall_sum` | `double precision` |  |
| 32 | `daily_shortwave_radiation_sum` | `double precision` |  |
| 33 | `daily_et0_fao_evapotranspiration` | `double precision` |  |
| 34 | `daily_wind_speed_10m_max` | `double precision` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="open_meteo-historical_weather_forecast_synth"></a>

## open_meteo.historical_weather_forecast_synth

- Type: `TABLE`
- Columns: `34`
- Rows: `5050368`
- Comment: Synthetic historical Open-Meteo forecasts with the same column layout as open_meteo.historical_weather_forecast.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `resource_eic` | `character varying(50)` |  |
| 2 | `date` | `date` |  |
| 3 | `timestamp` | `timestamp with time zone` |  |
| 4 | `hourly_temperature_2m` | `double precision` |  |
| 5 | `hourly_et0_fao_evapotranspiration` | `double precision` |  |
| 6 | `hourly_rain` | `double precision` |  |
| 7 | `hourly_snowfall` | `double precision` |  |
| 8 | `hourly_snow_depth` | `double precision` |  |
| 9 | `hourly_dew_point_2m` | `double precision` |  |
| 10 | `hourly_relative_humidity_2m` | `double precision` |  |
| 11 | `hourly_weather_code` | `integer` |  |
| 12 | `hourly_cloud_cover` | `double precision` |  |
| 13 | `hourly_wind_speed_10m` | `double precision` |  |
| 14 | `hourly_soil_temperature_0_to_7cm` | `double precision` |  |
| 15 | `hourly_soil_moisture_0_to_7cm` | `double precision` |  |
| 16 | `hourly_soil_moisture_7_to_28cm` | `double precision` |  |
| 17 | `hourly_soil_temperature_7_to_28cm` | `double precision` |  |
| 18 | `hourly_soil_moisture_28_to_100cm` | `double precision` |  |
| 19 | `hourly_soil_moisture_100_to_255cm` | `double precision` |  |
| 20 | `hourly_soil_temperature_28_to_100cm` | `double precision` |  |
| 21 | `hourly_soil_temperature_100_to_255cm` | `double precision` |  |
| 22 | `daily_weather_code` | `integer` |  |
| 23 | `daily_temperature_2m_mean` | `double precision` |  |
| 24 | `daily_temperature_2m_max` | `double precision` |  |
| 25 | `daily_temperature_2m_min` | `double precision` |  |
| 26 | `daily_sunshine_duration` | `double precision` |  |
| 27 | `daily_sunrise` | `bigint` |  |
| 28 | `daily_sunset` | `bigint` |  |
| 29 | `daily_precipitation_sum` | `double precision` |  |
| 30 | `daily_rain_sum` | `double precision` |  |
| 31 | `daily_snowfall_sum` | `double precision` |  |
| 32 | `daily_shortwave_radiation_sum` | `double precision` |  |
| 33 | `daily_et0_fao_evapotranspiration` | `double precision` |  |
| 34 | `daily_wind_speed_10m_max` | `double precision` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="pegel_online-stations_with_sufficient_water_level_history_15min"></a>

## pegel_online.stations_with_sufficient_water_level_history_15min

- Type: `MATERIALIZED VIEW`
- Columns: `12`
- Rows: `440`
- Comment: Materialized view containing PegelOnline stations with coordinates and sufficiently dense water-level history for evaluation.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `uuid` | `uuid` |  |
| 2 | `number` | `character varying(50)` |  |
| 3 | `shortname` | `text` |  |
| 4 | `longname` | `text` |  |
| 5 | `km` | `numeric` |  |
| 6 | `agency` | `text` |  |
| 7 | `longitude` | `numeric` |  |
| 8 | `latitude` | `numeric` |  |
| 9 | `water_shortname` | `text` |  |
| 10 | `water_longname` | `text` |  |
| 11 | `valid_from` | `timestamp with time zone` |  |
| 12 | `valid_to` | `timestamp with time zone` |  |

### Definition

```sql
WITH daily_check AS (
         SELECT water_level_history_15min.pegel_nr
           FROM pegel_online.water_level_history_15min
          GROUP BY water_level_history_15min.pegel_nr, (EXTRACT(year FROM water_level_history_15min."timestamp")), (EXTRACT(month FROM water_level_history_15min."timestamp")), (EXTRACT(day FROM water_level_history_15min."timestamp"))
         HAVING count(*) < 32
        )
 SELECT s.uuid,
    s.number,
    s.shortname,
    s.longname,
    s.km,
    s.agency,
    s.longitude,
    s.latitude,
    s.water_shortname,
    s.water_longname,
    s.valid_from,
    s.valid_to
   FROM pegel_online.stations s
     JOIN ( SELECT water_level_history.pegel_nr
           FROM pegel_online.water_level_history
          GROUP BY water_level_history.pegel_nr
         HAVING min(water_level_history."timestamp") < '2016-12-31 00:00:00+01'::timestamp with time zone) ph_filtered ON s.number::text = ph_filtered.pegel_nr::text
  WHERE s.latitude IS NOT NULL AND s.longitude IS NOT NULL AND NOT (s.number::text IN ( SELECT daily_check.pegel_nr::text AS pegel_nr
           FROM daily_check));
```

<a id="pegel_online-water_level_history_15min"></a>

## pegel_online.water_level_history_15min

- Type: `MATERIALIZED VIEW`
- Columns: `3`
- Rows: `206524829`
- Comment: Materialized view that filters PegelOnline water-level history to distinct measurements on a 15-minute grid since 2016.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `pegel_nr` | `character varying(50)` |  |
| 3 | `value` | `numeric` |  |

### Definition

```sql
SELECT DISTINCT ON (pegel_nr, "timestamp") "timestamp",
    pegel_nr,
    value
   FROM pegel_online.water_level_history
  WHERE (EXTRACT(minute FROM "timestamp")::integer % 15) = 0 AND EXTRACT(second FROM "timestamp") = 0::numeric AND "timestamp" > '2016-01-01 00:00:00+01'::timestamp with time zone
  ORDER BY pegel_nr, "timestamp", ctid;
```

<a id="pegel_online-water_level_history_interpolated_15_min"></a>

## pegel_online.water_level_history_interpolated_15_min

- Type: `MATERIALIZED VIEW`
- Columns: `4`
- Rows: `210400994`
- Comment: Materialized view that creates a complete 15-minute river-level time series per station and interpolates missing values using typical time patterns and local deviations.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `pegel_nr` | `character varying(50)` |  |
| 3 | `value` | `numeric` |  |
| 4 | `status` | `text` |  |

### Definition

```sql
WITH zeitraster AS (
         SELECT sub.pegel_nr,
            generate_series(sub.min_ts, sub.max_ts, '00:15:00'::interval) AS ts
           FROM ( SELECT source_new.pegel_nr,
                    min(source_new."timestamp") AS min_ts,
                    max(source_new."timestamp") AS max_ts
                   FROM pegel_online.water_level_history_15min source_new
                  GROUP BY source_new.pegel_nr) sub
        ), referenz_werte AS (
         SELECT source_new.pegel_nr,
            EXTRACT(dow FROM source_new."timestamp") AS wochentag,
            EXTRACT(hour FROM source_new."timestamp") AS stunde,
            EXTRACT(minute FROM source_new."timestamp") AS minute,
            avg(source_new.value) AS avg_value
           FROM pegel_online.water_level_history_15min source_new
          GROUP BY source_new.pegel_nr, (EXTRACT(dow FROM source_new."timestamp")), (EXTRACT(hour FROM source_new."timestamp")), (EXTRACT(minute FROM source_new."timestamp"))
        ), basis_daten AS (
         SELECT z.ts,
            z.pegel_nr,
            m.value AS original_value,
            r.avg_value,
            m.value - r.avg_value AS lokaler_offset
           FROM zeitraster z
             LEFT JOIN pegel_online.water_level_history_15min m ON z.ts = m."timestamp" AND z.pegel_nr::text = m.pegel_nr::text
             LEFT JOIN referenz_werte r ON z.pegel_nr::text = r.pegel_nr::text AND EXTRACT(dow FROM z.ts) = r.wochentag AND EXTRACT(hour FROM z.ts) = r.stunde AND EXTRACT(minute FROM z.ts) = r.minute
        ), offset_gruppierung AS (
         SELECT b.ts,
            b.pegel_nr,
            b.original_value,
            b.avg_value,
            b.lokaler_offset,
            count(b.lokaler_offset) OVER (PARTITION BY b.pegel_nr ORDER BY b.ts) AS grp
           FROM basis_daten b
        ), offset_berechnung AS (
         SELECT og.ts,
            og.pegel_nr,
            og.original_value,
            og.avg_value,
            first_value(og.lokaler_offset) OVER (PARTITION BY og.pegel_nr, og.grp ORDER BY og.ts) AS korrigierter_offset
           FROM offset_gruppierung og
        )
 SELECT ts AS "timestamp",
    pegel_nr,
        CASE
            WHEN original_value IS NOT NULL THEN original_value
            ELSE round(avg_value + COALESCE(korrigierter_offset, 0::numeric), 2)
        END AS value,
        CASE
            WHEN original_value IS NULL THEN 'interpoliert'::text
            ELSE 'original'::text
        END AS status
   FROM offset_berechnung;
```

<a id="pegel_online-water_level_reference_stats_monthly"></a>

## pegel_online.water_level_reference_stats_monthly

- Type: `MATERIALIZED VIEW`
- Columns: `11`
- Rows: `7386`
- Comment: Materialized view that calculates monthly reference statistics and quantiles for interpolated river levels by PegelOnline station.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `pegel_nr` | `character varying(50)` |  |
| 2 | `monat` | `numeric` |  |
| 3 | `quantile_1_percent` | `double precision` |  |
| 4 | `quantile_10_percent` | `double precision` |  |
| 5 | `quantile_25_percent` | `double precision` |  |
| 6 | `quantile_50_percent` | `double precision` |  |
| 7 | `quantile_75_percent` | `double precision` |  |
| 8 | `quantile_90_percent` | `double precision` |  |
| 9 | `quantile_99_percent` | `double precision` |  |
| 10 | `pegel_avg` | `numeric` |  |
| 11 | `datenpunkte_count` | `bigint` |  |

### Definition

```sql
WITH grouped AS MATERIALIZED (
         SELECT water_level_history_interpolated_15_min.pegel_nr,
            EXTRACT(month FROM water_level_history_interpolated_15_min."timestamp") AS monat,
            percentile_cont(ARRAY[0.01::double precision, 0.10::double precision, 0.25::double precision, 0.50::double precision, 0.75::double precision, 0.90::double precision, 0.99::double precision]) WITHIN GROUP (ORDER BY (water_level_history_interpolated_15_min.value::double precision)) AS quantiles,
            avg(water_level_history_interpolated_15_min.value) AS pegel_avg,
            count(*) AS datenpunkte_count
           FROM pegel_online.water_level_history_interpolated_15_min
          GROUP BY water_level_history_interpolated_15_min.pegel_nr, (EXTRACT(month FROM water_level_history_interpolated_15_min."timestamp"))
        )
 SELECT pegel_nr,
    monat,
    quantiles[1] AS quantile_1_percent,
    quantiles[2] AS quantile_10_percent,
    quantiles[3] AS quantile_25_percent,
    quantiles[4] AS quantile_50_percent,
    quantiles[5] AS quantile_75_percent,
    quantiles[6] AS quantile_90_percent,
    quantiles[7] AS quantile_99_percent,
    pegel_avg,
    datenpunkte_count
   FROM grouped;
```

<a id="pegel_online-water_level_reference_stats_overall"></a>

## pegel_online.water_level_reference_stats_overall

- Type: `MATERIALIZED VIEW`
- Columns: `10`
- Rows: `618`
- Comment: Materialized view that calculates station-wide reference statistics and quantiles for interpolated river levels across the full observation period.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `pegel_nr` | `character varying(50)` |  |
| 2 | `quantile_1_percent` | `double precision` |  |
| 3 | `quantile_10_percent` | `double precision` |  |
| 4 | `quantile_25_percent` | `double precision` |  |
| 5 | `quantile_50_percent` | `double precision` |  |
| 6 | `quantile_75_percent` | `double precision` |  |
| 7 | `quantile_90_percent` | `double precision` |  |
| 8 | `quantile_99_percent` | `double precision` |  |
| 9 | `pegel_avg` | `numeric` |  |
| 10 | `datenpunkte_count` | `bigint` |  |

### Definition

```sql
WITH grouped AS MATERIALIZED (
         SELECT water_level_history_interpolated_15_min.pegel_nr,
            percentile_cont(ARRAY[0.01::double precision, 0.10::double precision, 0.25::double precision, 0.50::double precision, 0.75::double precision, 0.90::double precision, 0.99::double precision]) WITHIN GROUP (ORDER BY (water_level_history_interpolated_15_min.value::double precision)) AS quantiles,
            avg(water_level_history_interpolated_15_min.value) AS pegel_avg,
            count(*) AS datenpunkte_count
           FROM pegel_online.water_level_history_interpolated_15_min
          GROUP BY water_level_history_interpolated_15_min.pegel_nr
        )
 SELECT pegel_nr,
    quantiles[1] AS quantile_1_percent,
    quantiles[2] AS quantile_10_percent,
    quantiles[3] AS quantile_25_percent,
    quantiles[4] AS quantile_50_percent,
    quantiles[5] AS quantile_75_percent,
    quantiles[6] AS quantile_90_percent,
    quantiles[7] AS quantile_99_percent,
    pegel_avg,
    datenpunkte_count
   FROM grouped;
```

<a id="pegel_online-air_temperature_measurements"></a>

## pegel_online.air_temperature_measurements

- Type: `TABLE`
- Columns: `3`
- Rows: `427478`
- Comment: Air-temperature measurements from PegelOnline stations.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `station_uuid` | `uuid` |  |
| 2 | `timestamp` | `timestamp with time zone` |  |
| 3 | `value` | `numeric` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="pegel_online-stations"></a>

## pegel_online.stations

- Type: `TABLE`
- Columns: `12`
- Rows: `787`
- Comment: Master data for PegelOnline measurement stations.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `uuid` | `uuid` |  |
| 2 | `number` | `character varying(50)` |  |
| 3 | `shortname` | `text` |  |
| 4 | `longname` | `text` |  |
| 5 | `km` | `numeric` |  |
| 6 | `agency` | `text` |  |
| 7 | `longitude` | `numeric` |  |
| 8 | `latitude` | `numeric` |  |
| 9 | `water_shortname` | `text` |  |
| 10 | `water_longname` | `text` |  |
| 11 | `valid_from` | `timestamp with time zone` |  |
| 12 | `valid_to` | `timestamp with time zone` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="pegel_online-water_level_history"></a>

## pegel_online.water_level_history

- Type: `TABLE`
- Columns: `3`
- Rows: `2379246728`
- Comment: PegelOnline water-level history by station and timestamp.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `timestamp` | `timestamp with time zone` |  |
| 2 | `pegel_nr` | `character varying(50)` |  |
| 3 | `value` | `numeric` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="pegel_online-water_level_measurements"></a>

## pegel_online.water_level_measurements

- Type: `TABLE`
- Columns: `3`
- Rows: `30813643`
- Comment: PegelOnline water-level measurements by station and timestamp.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `station_uuid` | `uuid` |  |
| 2 | `timestamp` | `timestamp with time zone` |  |
| 3 | `value` | `numeric` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="pegel_online-water_temperature_measurements"></a>

## pegel_online.water_temperature_measurements

- Type: `TABLE`
- Columns: `3`
- Rows: `3864113`
- Comment: Water-temperature measurements from PegelOnline stations.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `station_uuid` | `uuid` |  |
| 2 | `timestamp` | `timestamp with time zone` |  |
| 3 | `value` | `numeric` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="pegel_online-station_measurements"></a>

## pegel_online.station_measurements

- Type: `VIEW`
- Columns: `7`
- Rows: `30813643`
- Comment: View providing all PegelOnline data available through the API by station number.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `station_uuid` | `uuid` |  |
| 2 | `timestamp` | `timestamp with time zone` |  |
| 3 | `station_name` | `text` |  |
| 4 | `gewaesser` | `text` |  |
| 5 | `wasserstand_m` | `numeric` |  |
| 6 | `wassertemperatur_c` | `numeric` |  |
| 7 | `lufttemperatur_c` | `numeric` |  |

### Definition

```sql
SELECT w.station_uuid,
    w."timestamp",
    s.longname AS station_name,
    s.water_longname AS gewaesser,
    w.value AS wasserstand_m,
    wt.value AS wassertemperatur_c,
    lt.value AS lufttemperatur_c
   FROM pegel_online.water_level_measurements w
     LEFT JOIN pegel_online.stations s ON w.station_uuid = s.uuid
     LEFT JOIN pegel_online.water_temperature_measurements wt ON w.station_uuid = wt.station_uuid AND w."timestamp" = wt."timestamp"
     LEFT JOIN pegel_online.air_temperature_measurements lt ON w.station_uuid = lt.station_uuid AND w."timestamp" = lt."timestamp";
```

<a id="ref-german_holidays"></a>

## ref.german_holidays

- Type: `TABLE`
- Columns: `6`
- Rows: `1790`
- Comment: German holiday calendar by date, scope, and federal state. Null-dated Gruendonnerstag source rows for Baden-Wuerttemberg were removed because the source returned no date for this entry.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `holiday_date` | `date` |  |
| 2 | `holiday_name` | `text` |  |
| 3 | `holiday_type` | `text` |  |
| 4 | `scope` | `text` |  |
| 5 | `state_code` | `character varying(2)` |  |
| 6 | `bundesland` | `text` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="smard-power_plant_blocks"></a>

## smard.power_plant_blocks

- Type: `MATERIALIZED VIEW`
- Columns: `2`
- Rows: `144`
- Comment: Materialized view containing the distinct SMARD power plant and block names from imported generation data.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `Kraftwerk` | `text` |  |
| 2 | `Block` | `text` |  |

### Definition

```sql
SELECT DISTINCT "Kraftwerk",
    "Block"
   FROM smard.power_plant_generation;
```

<a id="smard-power_plant_generation"></a>

## smard.power_plant_generation

- Type: `TABLE`
- Columns: `4`
- Rows: `45091236`
- Comment: SMARD generation data by power plant and block.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `Timestamp` | `timestamp with time zone` | Absolute UTC instant parsed from SMARD Europe/Berlin wall time; both DST fallback occurrences are retained. |
| 2 | `Kraftwerk` | `text` |  |
| 3 | `Block` | `text` |  |
| 4 | `Leistung_MW` | `double precision` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="smard-power_plant_name_match_reviews"></a>

## smard.power_plant_name_match_reviews

- Type: `TABLE`
- Columns: `7`
- Rows: `51`
- Comment: Persisted manual SMARD decisions. reviewed_proposed_smard_kraftwerk_raw binds the decision to the proposal that was inspected; accepted_smard_kraftwerk_raw may record a corrected source plant.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `geo_resource_eic` | `text` |  |
| 2 | `reviewed_proposed_smard_kraftwerk_raw` | `text` |  |
| 3 | `accepted_smard_kraftwerk_raw` | `text` | Explicitly accepted SMARD source plant, possibly correcting the fuzzy proposal; NULL records rejection. |
| 4 | `is_accepted` | `boolean` |  |
| 5 | `reviewed_by` | `text` |  |
| 6 | `reviewed_at` | `timestamp with time zone` |  |
| 7 | `review_note` | `text` |  |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="smard-power_plant_name_matches"></a>

## smard.power_plant_name_matches

- Type: `TABLE`
- Columns: `13`
- Rows: `71`
- Comment: SMARD fuzzy-match evidence. Python writes the first nine columns; PostgreSQL generates diagnostics. No score activates a downstream match without a current manual review.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `geo_resource_eic` | `text` |  |
| 2 | `geo_resource_name` | `text` |  |
| 3 | `geo_resource_name_norm` | `text` |  |
| 4 | `proposed_smard_kraftwerk_raw` | `text` |  |
| 5 | `proposed_smard_kraftwerk_display` | `text` |  |
| 6 | `proposed_smard_kraftwerk_norm` | `text` |  |
| 7 | `match_score` | `double precision` |  |
| 8 | `runner_up_score` | `double precision` |  |
| 9 | `candidate_count` | `integer` |  |
| 10 | `score_margin` | `double precision` |  |
| 11 | `name_is_ambiguous` | `boolean` |  |
| 12 | `accepted_by_policy` | `boolean` | Conservative evidence diagnostic: score >= 90, one raw candidate, and runner-up margin >= 5. This flag never activates a match by itself. |
| 13 | `requires_manual_review` | `boolean` | Always true in the evidence relation because every active SMARD mapping requires an explicit persisted review. |

### Definition

```sql
-- no SQL definition exported for TABLE objects
```

<a id="smard-accepted_power_plant_name_matches"></a>

## smard.accepted_power_plant_name_matches

- Type: `VIEW`
- Columns: `20`
- Rows: `41`
- Comment: Only current, explicitly accepted manual SMARD decisions. match_score describes the fuzzy proposal and is not a quality score for a corrected accepted plant.

### Columns

| # | Column | Type | Comment |
|---:|---|---|---|
| 1 | `geo_resource_eic` | `text` |  |
| 2 | `geo_resource_name` | `text` |  |
| 3 | `geo_resource_name_norm` | `text` |  |
| 4 | `smard_kraftwerk_raw` | `text` |  |
| 5 | `proposed_smard_kraftwerk_raw` | `text` |  |
| 6 | `proposed_smard_kraftwerk_display` | `text` |  |
| 7 | `proposed_smard_kraftwerk_norm` | `text` |  |
| 8 | `match_score` | `double precision` |  |
| 9 | `runner_up_score` | `double precision` |  |
| 10 | `score_margin` | `double precision` |  |
| 11 | `candidate_count` | `integer` |  |
| 12 | `name_is_ambiguous` | `boolean` |  |
| 13 | `accepted_by_policy` | `boolean` |  |
| 14 | `reviewed_proposed_smard_kraftwerk_raw` | `text` |  |
| 15 | `accepted_smard_kraftwerk_raw` | `text` |  |
| 16 | `is_accepted` | `boolean` |  |
| 17 | `reviewed_by` | `text` |  |
| 18 | `reviewed_at` | `timestamp with time zone` |  |
| 19 | `review_note` | `text` |  |
| 20 | `match_was_overridden` | `boolean` |  |

### Definition

```sql
SELECT evidence.geo_resource_eic,
    evidence.geo_resource_name,
    evidence.geo_resource_name_norm,
    reviews.accepted_smard_kraftwerk_raw AS smard_kraftwerk_raw,
    evidence.proposed_smard_kraftwerk_raw,
    evidence.proposed_smard_kraftwerk_display,
    evidence.proposed_smard_kraftwerk_norm,
    evidence.match_score,
    evidence.runner_up_score,
    evidence.score_margin,
    evidence.candidate_count,
    evidence.name_is_ambiguous,
    evidence.accepted_by_policy,
    reviews.reviewed_proposed_smard_kraftwerk_raw,
    reviews.accepted_smard_kraftwerk_raw,
    reviews.is_accepted,
    reviews.reviewed_by,
    reviews.reviewed_at,
    reviews.review_note,
    reviews.accepted_smard_kraftwerk_raw IS DISTINCT FROM evidence.proposed_smard_kraftwerk_raw AS match_was_overridden
   FROM smard.power_plant_name_matches evidence
     JOIN smard.power_plant_name_match_reviews reviews ON reviews.geo_resource_eic = evidence.geo_resource_eic AND reviews.reviewed_proposed_smard_kraftwerk_raw = evidence.proposed_smard_kraftwerk_raw
  WHERE reviews.is_accepted AND reviews.accepted_smard_kraftwerk_raw IS NOT NULL;
```
