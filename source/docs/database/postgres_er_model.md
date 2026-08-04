# PostgreSQL ER Model

- Generated at (UTC): `2026-08-02T08:43:35+00:00`
- Source section in `.env`: `local PostgreSQL powerplant_unavailability`
- Schema filter: `all non-system schemas`
- Include views: `True`
- Include view dependencies: `True`
- Column mode: `keys`
- Relations exported: `60`
- Foreign keys exported: `0`
- View dependency edges exported: `82`

The Mermaid diagram uses sanitized entity names in the form `schema__relation`.
`uses` edges come from PostgreSQL view dependencies.

```mermaid
erDiagram
    pegel_online__air_temperature_measurements ||--o{ pegel_online__station_measurements : "uses"
    pegel_online__stations ||--o{ pegel_online__station_measurements : "uses"
    pegel_online__water_level_measurements ||--o{ pegel_online__station_measurements : "uses"
    pegel_online__water_temperature_measurements ||--o{ pegel_online__station_measurements : "uses"
    entsoe__unavailability_metadata ||--o{ entsoe__unplanned_outage_power_plants : "uses"
    smard__power_plant_generation ||--o{ smard__power_plant_blocks : "uses"
    pegel_online__water_level_history ||--o{ pegel_online__water_level_history_15min : "uses"
    pegel_online__water_level_history_15min ||--o{ pegel_online__water_level_history_interpolated_15_min : "uses"
    pegel_online__water_level_history ||--o{ pegel_online__stations_with_sufficient_water_level_history_15min : "uses"
    pegel_online__stations ||--o{ pegel_online__stations_with_sufficient_water_level_history_15min : "uses"
    pegel_online__water_level_history_15min ||--o{ pegel_online__stations_with_sufficient_water_level_history_15min : "uses"
    entsoe__unavailability_metadata ||--o{ entsoe__outage_power_plants : "uses"
    entsoe__unavailability_metadata ||--o{ entsoe__psr_type_outage_power_plants : "uses"
    open_meteo__historical_weather ||--o{ open_meteo__forecast_error : "uses"
    open_meteo__historical_weather_forecast ||--o{ open_meteo__forecast_error : "uses"
    open_meteo__forecast_error ||--o{ open_meteo__forecast_error_features : "uses"
    open_meteo__historical_weather ||--o{ open_meteo__historical_rows_without_forecast : "uses"
    open_meteo__historical_weather_forecast ||--o{ open_meteo__historical_rows_without_forecast : "uses"
    entsoe__day_ahead_load_forecast_dedicated_renewables ||--o{ entsoe__day_ahead_load_processed : "uses"
    entsoe__day_ahead_prices ||--o{ entsoe__day_ahead_prices_15min : "uses"
    smard__power_plant_name_matches ||--o{ smard__accepted_power_plant_name_matches : "uses"
    smard__power_plant_name_match_reviews ||--o{ smard__accepted_power_plant_name_matches : "uses"
    geo__mastr_name_matches ||--o{ geo__resource_location_candidates : "uses"
    geo__mastr_units ||--o{ geo__resource_location_candidates : "uses"
    entsoe__unplanned_outage_power_plants ||--o{ geo__resource_location_candidates : "uses"
    geo__opsd_conventional_power_plants_de ||--o{ geo__resource_location_candidates : "uses"
    geo__manual_power_plant_location_matches ||--o{ geo__resource_location_candidates : "uses"
    geo__resource_location_reviews ||--o{ geo__resource_location_resolutions : "uses"
    geo__resource_location_candidates ||--o{ geo__resource_location_resolutions : "uses"
    entsoe__unavailability_metadata ||--o{ geo__resource_locations : "uses"
    entsoe__unplanned_outage_power_plants ||--o{ geo__resource_locations : "uses"
    geo__opsd_conventional_power_plants_de ||--o{ geo__resource_locations : "uses"
    geo__resource_location_resolutions ||--o{ geo__resource_locations : "uses"
    geo__mastr_name_matches ||--o{ geo__power_plant_gauge_station_matches : "uses"
    geo__mastr_units ||--o{ geo__power_plant_gauge_station_matches : "uses"
    geo__opsd_conventional_power_plants_de ||--o{ geo__power_plant_gauge_station_matches : "uses"
    pegel_online__stations_with_sufficient_water_level_history_15min ||--o{ geo__power_plant_gauge_station_matches : "uses"
    geo__resource_location_resolutions ||--o{ geo__power_plant_gauge_station_matches : "uses"
    geo__resource_locations ||--o{ geo__power_plant_gauge_station_matches : "uses"
    geo__power_plant_gauge_station_matches ||--o{ geo__evaluable_power_plant_gauge_station_matches : "uses"
    pegel_online__water_level_history_interpolated_15_min ||--o{ pegel_online__water_level_reference_stats_monthly : "uses"
    pegel_online__water_level_history_interpolated_15_min ||--o{ pegel_online__water_level_reference_stats_overall : "uses"
    entsoe__unavailability_metadata ||--o{ entsoe__unavailability : "uses"
    entsoe__unavailability_periods ||--o{ entsoe__unavailability : "uses"
    entsoe__unavailability_metadata ||--o{ entsoe__unavailability_latest : "uses"
    entsoe__unavailability_periods ||--o{ entsoe__unavailability_latest : "uses"
    entsoe__unavailability_latest ||--o{ entsoe__unavailability_timeseries : "uses"
    entsoe__unavailability_timeseries ||--o{ entsoe__unavailability_timeseries_cleaned : "uses"
    smard__power_plant_generation ||--o{ analytics__smard_generation_by_resource_hour : "uses"
    smard__accepted_power_plant_name_matches ||--o{ analytics__smard_generation_by_resource_hour : "uses"
    geo__evaluable_power_plant_gauge_station_matches ||--o{ analytics__smard_generation_by_resource_hour : "uses"
    geo__evaluable_power_plant_gauge_station_matches ||--o{ analytics__timeseries_history_warmup : "uses"
    geo__mastr_name_matches ||--o{ analytics__timeseries : "uses"
    geo__mastr_units ||--o{ analytics__timeseries : "uses"
    geo__opsd_conventional_power_plants_de ||--o{ analytics__timeseries : "uses"
    entsoe__actual_generation ||--o{ analytics__timeseries : "uses"
    entsoe__week_ahead_load_forecast ||--o{ analytics__timeseries : "uses"
    entsoe__day_ahead_prices ||--o{ analytics__timeseries : "uses"
    ref__german_holidays ||--o{ analytics__timeseries : "uses"
    pegel_online__water_level_history_interpolated_15_min ||--o{ analytics__timeseries : "uses"
    open_meteo__historical_weather ||--o{ analytics__timeseries : "uses"
    open_meteo__historical_weather_forecast ||--o{ analytics__timeseries : "uses"
    open_meteo__historical_weather_forecast_synth ||--o{ analytics__timeseries : "uses"
    market__rebap_imbalance_prices ||--o{ analytics__timeseries : "uses"
    entsoe__day_ahead_load_processed ||--o{ analytics__timeseries : "uses"
    geo__evaluable_power_plant_gauge_station_matches ||--o{ analytics__timeseries : "uses"
    entsoe__unavailability_latest ||--o{ analytics__timeseries : "uses"
    entsoe__unavailability_timeseries_cleaned ||--o{ analytics__timeseries : "uses"
    analytics__smard_generation_by_resource_hour ||--o{ analytics__timeseries : "uses"
    analytics__timeseries_history_warmup ||--o{ analytics__timeseries : "uses"
    pegel_online__water_level_reference_stats_monthly ||--o{ analytics__timeseries_features : "uses"
    pegel_online__water_level_reference_stats_overall ||--o{ analytics__timeseries_features : "uses"
    analytics__timeseries ||--o{ analytics__timeseries_features : "uses"
    analytics__timeseries ||--o{ ml__known_futures : "uses"
    analytics__timeseries_features ||--o{ ml__known_futures : "uses"
    ml__known_futures ||--o{ ml__known_at_t : "uses"
    analytics__smard_generation_by_resource_hour ||--o{ ml__known_futures_smard : "uses"
    analytics__timeseries_features ||--o{ ml__known_futures_smard : "uses"
    ml__known_futures ||--o{ ml__known_futures_smard : "uses"
    analytics__smard_generation_by_resource_hour ||--o{ ml__known_at_t_smard : "uses"
    analytics__timeseries_features ||--o{ ml__known_at_t_smard : "uses"
    ml__known_at_t ||--o{ ml__known_at_t_smard : "uses"
    analytics__smard_generation_by_resource_hour {
        materialized_view relation_type "analytics.smard_generation_by_resource_hour"
    }
    analytics__timeseries {
        materialized_view relation_type "analytics.timeseries"
    }
    analytics__timeseries_features {
        materialized_view relation_type "analytics.timeseries_features"
    }
    analytics__timeseries_history_warmup {
        view relation_type "analytics.timeseries_history_warmup"
    }
    entsoe__day_ahead_load_processed {
        materialized_view relation_type "entsoe.day_ahead_load_processed"
    }
    entsoe__day_ahead_prices_15min {
        materialized_view relation_type "entsoe.day_ahead_prices_15min"
    }
    entsoe__unavailability_timeseries {
        materialized_view relation_type "entsoe.unavailability_timeseries"
    }
    entsoe__unavailability_timeseries_cleaned {
        materialized_view relation_type "entsoe.unavailability_timeseries_cleaned"
    }
    entsoe__actual_generation {
        timestamp_with_time_zone timestamp PK
    }
    entsoe__allocated_eic_codes {
        character_varying_50 mRID PK
    }
    entsoe__day_ahead_load_forecast_dedicated_renewables {
        timestamp_with_time_zone timestamp PK
    }
    entsoe__day_ahead_prices {
        timestamp_with_time_zone timestamp PK
    }
    entsoe__unavailability_metadata {
        character_varying_50 m_rid PK
        integer revision_number PK
    }
    entsoe__unavailability_periods {
        character_varying_50 m_rid PK
        integer revision_number PK
        timestamp_with_time_zone period_start PK
        timestamp_with_time_zone period_end PK
    }
    entsoe__week_ahead_load_forecast {
        timestamp_with_time_zone timestamp PK
    }
    entsoe__outage_power_plants {
        view relation_type "entsoe.outage_power_plants"
    }
    entsoe__psr_type_outage_power_plants {
        view relation_type "entsoe.psr_type_outage_power_plants"
    }
    entsoe__unavailability {
        view relation_type "entsoe.unavailability"
    }
    entsoe__unavailability_latest {
        view relation_type "entsoe.unavailability_latest"
    }
    entsoe__unplanned_outage_power_plants {
        view relation_type "entsoe.unplanned_outage_power_plants"
    }
    geo__evaluable_power_plant_gauge_station_matches {
        materialized_view relation_type "geo.evaluable_power_plant_gauge_station_matches"
    }
    geo__power_plant_gauge_station_matches {
        materialized_view relation_type "geo.power_plant_gauge_station_matches"
    }
    geo__manual_power_plant_location_matches {
        text Resource_EIC PK "source: Resource EIC"
    }
    geo__mastr_name_matches {
        text entsoe_mrid PK
    }
    geo__mastr_units {
        text MaStR_Nr_der_Einheit PK "source: MaStR-Nr. der Einheit"
    }
    geo__opsd_conventional_power_plants_de {
        table relation_type "geo.opsd_conventional_power_plants_de"
    }
    geo__resource_location_reviews {
        text resource_eic PK
        text reviewed_source PK "Coordinate source whose ambiguous candidate set was reviewed."
        timestamp_with_time_zone reviewed_at PK
    }
    geo__resource_location_candidates {
        view relation_type "geo.resource_location_candidates"
    }
    geo__resource_location_resolutions {
        view relation_type "geo.resource_location_resolutions"
    }
    geo__resource_locations {
        view relation_type "geo.resource_locations"
    }
    market__rebap_imbalance_prices {
        timestamp_with_time_zone timestamp PK
    }
    ml__known_at_t {
        view relation_type "ml.known_at_t"
    }
    ml__known_at_t_smard {
        view relation_type "ml.known_at_t_smard"
    }
    ml__known_futures {
        view relation_type "ml.known_futures"
    }
    ml__known_futures_smard {
        view relation_type "ml.known_futures_smard"
    }
    open_meteo__forecast_error {
        materialized_view relation_type "open_meteo.forecast_error"
    }
    open_meteo__forecast_error_features {
        materialized_view relation_type "open_meteo.forecast_error_features"
    }
    open_meteo__historical_rows_without_forecast {
        materialized_view relation_type "open_meteo.historical_rows_without_forecast"
    }
    open_meteo__forecast {
        character_varying_50 resource_eic PK "Canonical power-plant identity whose API request coordinates are resolved from geo.resource_locations."
        timestamp_with_time_zone timestamp PK
    }
    open_meteo__historical_source_sync_state {
        text source_relation PK
        character_varying_50 resource_eic PK
    }
    open_meteo__historical_weather {
        character_varying_50 resource_eic PK "Canonical power-plant identity whose API request coordinates are resolved from geo.resource_locations."
        timestamp_with_time_zone timestamp PK
    }
    open_meteo__historical_weather_forecast {
        character_varying_50 resource_eic PK "Canonical power-plant identity whose API request coordinates are resolved from geo.resource_locations."
        timestamp_with_time_zone timestamp PK
    }
    open_meteo__historical_weather_forecast_synth {
        character_varying_50 resource_eic PK
        timestamp_with_time_zone timestamp PK
    }
    pegel_online__stations_with_sufficient_water_level_history_15min {
        materialized_view relation_type "pegel_online.stations_with_sufficient_water_level_history_15min"
    }
    pegel_online__water_level_history_15min {
        materialized_view relation_type "pegel_online.water_level_history_15min"
    }
    pegel_online__water_level_history_interpolated_15_min {
        materialized_view relation_type "pegel_online.water_level_history_interpolated_15_min"
    }
    pegel_online__water_level_reference_stats_monthly {
        materialized_view relation_type "pegel_online.water_level_reference_stats_monthly"
    }
    pegel_online__water_level_reference_stats_overall {
        materialized_view relation_type "pegel_online.water_level_reference_stats_overall"
    }
    pegel_online__air_temperature_measurements {
        uuid station_uuid PK
        timestamp_with_time_zone timestamp PK
    }
    pegel_online__stations {
        uuid uuid PK
        timestamp_with_time_zone valid_from PK
    }
    pegel_online__water_level_history {
        timestamp_with_time_zone timestamp PK
        character_varying_50 pegel_nr PK
    }
    pegel_online__water_level_measurements {
        uuid station_uuid PK
        timestamp_with_time_zone timestamp PK
    }
    pegel_online__water_temperature_measurements {
        uuid station_uuid PK
        timestamp_with_time_zone timestamp PK
    }
    pegel_online__station_measurements {
        view relation_type "pegel_online.station_measurements"
    }
    ref__german_holidays {
        date holiday_date PK
        text holiday_name PK
        character_varying_2 state_code PK
    }
    smard__power_plant_blocks {
        materialized_view relation_type "smard.power_plant_blocks"
    }
    smard__power_plant_generation {
        timestamp_with_time_zone Timestamp PK "Absolute UTC instant parsed from SMARD Europe/Berlin wall time; both DST fallback occurrences are retained."
        text Kraftwerk PK
        text Block PK
    }
    smard__power_plant_name_match_reviews {
        text geo_resource_eic PK
    }
    smard__power_plant_name_matches {
        text geo_resource_eic PK
    }
    smard__accepted_power_plant_name_matches {
        view relation_type "smard.accepted_power_plant_name_matches"
    }
```

## Relation Index

| Relation | Type | Columns | Primary key |
|---|---|---:|---|
| `analytics.smard_generation_by_resource_hour` | `MATERIALIZED VIEW` | 9 |  |
| `analytics.timeseries` | `MATERIALIZED VIEW` | 143 |  |
| `analytics.timeseries_features` | `MATERIALIZED VIEW` | 768 |  |
| `analytics.timeseries_history_warmup` | `VIEW` | 2 |  |
| `entsoe.day_ahead_load_processed` | `MATERIALIZED VIEW` | 6 |  |
| `entsoe.day_ahead_prices_15min` | `MATERIALIZED VIEW` | 2 |  |
| `entsoe.unavailability_timeseries` | `MATERIALIZED VIEW` | 9 |  |
| `entsoe.unavailability_timeseries_cleaned` | `MATERIALIZED VIEW` | 9 |  |
| `entsoe.actual_generation` | `TABLE` | 31 | `timestamp` |
| `entsoe.allocated_eic_codes` | `TABLE` | 14 | `mRID` |
| `entsoe.day_ahead_load_forecast_dedicated_renewables` | `TABLE` | 5 | `timestamp` |
| `entsoe.day_ahead_prices` | `TABLE` | 2 | `timestamp` |
| `entsoe.unavailability_metadata` | `TABLE` | 18 | `m_rid`, `revision_number` |
| `entsoe.unavailability_periods` | `TABLE` | 5 | `m_rid`, `revision_number`, `period_start`, `period_end` |
| `entsoe.week_ahead_load_forecast` | `TABLE` | 3 | `timestamp` |
| `entsoe.outage_power_plants` | `VIEW` | 11 |  |
| `entsoe.psr_type_outage_power_plants` | `VIEW` | 11 |  |
| `entsoe.unavailability` | `VIEW` | 19 |  |
| `entsoe.unavailability_latest` | `VIEW` | 19 |  |
| `entsoe.unplanned_outage_power_plants` | `VIEW` | 11 |  |
| `geo.evaluable_power_plant_gauge_station_matches` | `MATERIALIZED VIEW` | 39 |  |
| `geo.power_plant_gauge_station_matches` | `MATERIALIZED VIEW` | 39 |  |
| `geo.manual_power_plant_location_matches` | `TABLE` | 7 | `Resource EIC` |
| `geo.mastr_name_matches` | `TABLE` | 24 | `entsoe_mrid` |
| `geo.mastr_units` | `TABLE` | 64 | `MaStR-Nr. der Einheit` |
| `geo.opsd_conventional_power_plants_de` | `TABLE` | 38 |  |
| `geo.resource_location_reviews` | `TABLE` | 11 | `resource_eic`, `reviewed_source`, `reviewed_at` |
| `geo.resource_location_candidates` | `VIEW` | 11 |  |
| `geo.resource_location_resolutions` | `VIEW` | 14 |  |
| `geo.resource_locations` | `VIEW` | 28 |  |
| `market.rebap_imbalance_prices` | `TABLE` | 3 | `timestamp` |
| `ml.known_at_t` | `VIEW` | 406 |  |
| `ml.known_at_t_smard` | `VIEW` | 417 |  |
| `ml.known_futures` | `VIEW` | 693 |  |
| `ml.known_futures_smard` | `VIEW` | 704 |  |
| `open_meteo.forecast_error` | `MATERIALIZED VIEW` | 96 |  |
| `open_meteo.forecast_error_features` | `MATERIALIZED VIEW` | 456 |  |
| `open_meteo.historical_rows_without_forecast` | `MATERIALIZED VIEW` | 394 |  |
| `open_meteo.forecast` | `TABLE` | 35 | `resource_eic`, `timestamp` |
| `open_meteo.historical_source_sync_state` | `TABLE` | 5 | `source_relation`, `resource_eic` |
| `open_meteo.historical_weather` | `TABLE` | 34 | `resource_eic`, `timestamp` |
| `open_meteo.historical_weather_forecast` | `TABLE` | 34 | `resource_eic`, `timestamp` |
| `open_meteo.historical_weather_forecast_synth` | `TABLE` | 34 | `resource_eic`, `timestamp` |
| `pegel_online.stations_with_sufficient_water_level_history_15min` | `MATERIALIZED VIEW` | 12 |  |
| `pegel_online.water_level_history_15min` | `MATERIALIZED VIEW` | 3 |  |
| `pegel_online.water_level_history_interpolated_15_min` | `MATERIALIZED VIEW` | 4 |  |
| `pegel_online.water_level_reference_stats_monthly` | `MATERIALIZED VIEW` | 11 |  |
| `pegel_online.water_level_reference_stats_overall` | `MATERIALIZED VIEW` | 10 |  |
| `pegel_online.air_temperature_measurements` | `TABLE` | 3 | `station_uuid`, `timestamp` |
| `pegel_online.stations` | `TABLE` | 12 | `uuid`, `valid_from` |
| `pegel_online.water_level_history` | `TABLE` | 3 | `pegel_nr`, `timestamp` |
| `pegel_online.water_level_measurements` | `TABLE` | 3 | `station_uuid`, `timestamp` |
| `pegel_online.water_temperature_measurements` | `TABLE` | 3 | `station_uuid`, `timestamp` |
| `pegel_online.station_measurements` | `VIEW` | 7 |  |
| `ref.german_holidays` | `TABLE` | 6 | `holiday_date`, `holiday_name`, `state_code` |
| `smard.power_plant_blocks` | `MATERIALIZED VIEW` | 2 |  |
| `smard.power_plant_generation` | `TABLE` | 4 | `Timestamp`, `Kraftwerk`, `Block` |
| `smard.power_plant_name_match_reviews` | `TABLE` | 7 | `geo_resource_eic` |
| `smard.power_plant_name_matches` | `TABLE` | 13 | `geo_resource_eic` |
| `smard.accepted_power_plant_name_matches` | `VIEW` | 20 |  |