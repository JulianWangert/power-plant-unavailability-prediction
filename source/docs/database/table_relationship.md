# Table Relationships and Key Columns

This document summarizes the logical relationships between the PostgreSQL objects used by the project. It is based on `docs/database/postgres_objects_catalog.md` generated at `2026-07-23T17:57:20+00:00` from the `.env` section `local PostgreSQL powerplant_unavailability`, plus the current SQL files under `src/data_pipelines/postgres/`.

The object catalog documents object definitions and columns, not a complete foreign-key inventory. Treat the relationships below as logical join paths derived from the view definitions and project SQL.

The generated catalog is a snapshot, not the only definition source. Current
repository SQL now provisions the ENTSO-E outage scope and source
materializations, the five derived PegelOnline W materializations, the SMARD
plant/block catalogue, and the model namespaces during a clean build. The
canonical Geo selection and station chain is repository-owned by
`src/data_pipelines/postgres/matching/rebuild_geo_location_views.sql`. Until the
next populated database rebuild and catalog export, these current SQL contracts
supersede older definitions retained in the generated snapshot.

## Canonical Join Keys

| Meaning | Canonical columns | Used in |
|---|---|---|
| Power plant / resource | `resource_eic` | outage views, geo views, Open-Meteo tables, `analytics.timeseries`, model views |
| ENTSO-E outage event revision | `m_rid`, `revision_number` | `entsoe.unavailability_metadata` <-> `entsoe.unavailability_periods` |
| Time-series timestamp | `timestamp` | weather, PegelOnline, prices, load, generation, outages, model views |
| PegelOnline station number | `nearest_station_number` <-> `pegel_nr` | geo-to-station views, PegelOnline history, `analytics.timeseries` |
| PegelOnline station UUID | `station_uuid` <-> `uuid` | live PegelOnline API measurement tables and station metadata |
| OPSD EIC match | `resource_eic` <-> `eic_code_plant` | OPSD geo matching |
| MaStR fuzzy match | `entsoe_mrid` <-> `resource_eic`, `mastr_einheit_id` <-> `MaStR-Nr. der Einheit` | ENTSO-E to MaStR matching |
| Holiday calendar | `(timestamp AT TIME ZONE 'Europe/Berlin')::date` <-> `holiday_date`, `state` <-> `bundesland` | `analytics.timeseries` |
| SMARD name match | `geo_resource_eic` | SMARD power-plant name matching |

## Relationship Overview

```mermaid
flowchart TD
    outage_meta["entsoe.unavailability_metadata"]
    outage_periods["entsoe.unavailability_periods"]
    latest["entsoe.unavailability_latest"]
    outage_quarters["entsoe.unavailability_timeseries"]
    outage_ts["entsoe.unavailability_timeseries_cleaned"]

    outage_meta --> latest
    outage_periods --> latest
    latest --> outage_quarters
    outage_quarters --> outage_ts

    outage_meta --> all_plants["entsoe.outage_power_plants"]
    outage_meta --> psr_plants["entsoe.psr_type_outage_power_plants"]
    outage_meta --> plants["entsoe.unplanned_outage_power_plants"]
    opsd["geo.opsd_conventional_power_plants_de"] --> location_candidates["geo.resource_location_candidates"]
    mastr_matches["geo.mastr_name_matches"] --> location_candidates
    mastr["geo.mastr_units"] --> location_candidates
    manual["geo.manual_power_plant_location_matches"] --> location_candidates
    plants --> location_candidates
    location_reviews["geo.resource_location_reviews"] --> location_resolutions["geo.resource_location_resolutions"]
    location_candidates --> location_resolutions
    location_resolutions --> geo["geo.resource_locations"]

    stations["pegel_online.stations"] --> station_quality["pegel_online.stations_with_sufficient_water_level_history_15min"]
    pegel_raw["pegel_online.water_level_history"] --> pegel_15m["pegel_online.water_level_history_15min"]
    pegel_raw --> station_quality
    pegel_15m --> pegel_interp["pegel_online.water_level_history_interpolated_15_min"]
    pegel_15m --> station_quality
    station_quality --> geo_station["geo.power_plant_gauge_station_matches"]
    geo --> geo_station
    geo_station --> geo_eval["geo.evaluable_power_plant_gauge_station_matches"]

    weather_hist_fc["open_meteo.historical_weather_forecast"]
    weather_synth["open_meteo.historical_weather_forecast_synth"]
    weather_real["open_meteo.historical_weather"]
    weather_state["open_meteo.historical_source_sync_state"]
    weather_hist_fc --> weather_state
    weather_real --> weather_state
    geo --> weather_state
    generation_raw["entsoe.actual_generation"]
    load_raw["entsoe.day_ahead_load_forecast_dedicated_renewables"] --> load["entsoe.day_ahead_load_processed"]
    week_load["entsoe.week_ahead_load_forecast"]
    prices["entsoe.day_ahead_prices"]
    rebap["market.rebap_imbalance_prices"]
    holidays["ref.german_holidays"]
    smard_raw["smard.power_plant_generation"] --> smard_bridge["analytics.smard_generation_by_resource_hour"]

    geo_eval --> timeseries["analytics.timeseries"]
    outage_ts --> timeseries
    pegel_interp --> timeseries
    weather_hist_fc --> timeseries
    weather_synth --> timeseries
    weather_real --> timeseries
    generation_raw --> timeseries
    load --> timeseries
    week_load --> timeseries
    prices --> timeseries
    rebap --> timeseries
    holidays --> timeseries
    smard_bridge --> timeseries

    pegel_interp --> pegel_stats["Pegel reference stats"]
    timeseries --> features["analytics.timeseries_features"]
    pegel_stats --> features
    features --> known_futures["ml.known_futures"]
    known_futures --> known_at_t["ml.known_at_t"]
    features --> known_futures_smard["ml.known_futures_smard"]
    known_futures --> known_futures_smard
    smard_bridge --> known_futures_smard
    features --> known_at_t_smard["ml.known_at_t_smard"]
    known_at_t --> known_at_t_smard
    smard_bridge --> known_at_t_smard
```

## ENTSO-E Unavailability

Raw sources:

- `entsoe.unavailability_metadata`: event and plant metadata. Important columns are `m_rid`, `revision_number`, `created_at`, `doc_type`, `doc_status`, `business_type`, `resource_eic`, `resource_name`, `resource_location`, `psr_type`, `gen_unit_eic`, `gen_unit_name`, `nominal_power_mw`, `ts_start`, `ts_end`.
- `entsoe.unavailability_periods`: event periods and available capacity. Important columns are `m_rid`, `revision_number`, `period_start`, `period_end`, `available_mw`.

Relationship path:

- `entsoe.unavailability` joins metadata and periods on `(m_rid, revision_number)` and retains every period whose `period_end` is later than `2015-01-01 00:00 Europe/Berlin`. This overlap rule keeps outages that began before the history boundary but remained active after it.
- `entsoe.unavailability_latest` selects the latest metadata revision per `m_rid` using integer `revision_number` ordering, applies the same period-overlap rule, then keeps one row per `(resource_eic, period_start, period_end)`.
- `entsoe.unavailability_timeseries` clips each latest period at the 2015 boundary and maps it to the canonical absolute UTC 15-minute buckets having positive half-open overlap with the event. `date_bin` floors the clipped start and `period_end - 1 microsecond`, so off-grid starts/ends and short final-hour tails remain visible without producing a bucket at an exclusive end boundary. Periods carried into 2015 are therefore clipped rather than discarded.
- `entsoe.unavailability_timeseries_cleaned` deduplicates on `(resource_eic, timestamp)`, prioritizing `business_type = 'Unplanned outage'`, stronger capacity reductions, and then the latest `created_at`.
- `analytics.timeseries` later selects an hourly outage candidate from every source slice in `[t-1h,t)` and stamps it at hour end `t`. Unplanned events outrank planned/other events. A clipped event active at the 2015 panel boundary is additionally carried onto the first warm-up key as a left-censored state, not a start.

The current outage time-series key is `timestamp`, not `timestamp_utc`.
`created_at` is database metadata in the local mirror and is not a reliable
source for publication-time analysis.

## Affected Plants and Geo Matching

The geo chain starts from plants with relevant unplanned outages:

- `entsoe.outage_power_plants` keeps one row per `resource_eic` from outage metadata before the modelling cutoff, without business-type or PSR-type scope filtering.
- `entsoe.psr_type_outage_power_plants` keeps one row per `resource_eic` for resources that occur with one of the fossil or waste `psr_type` values, without restricting to unplanned outages.
- `entsoe.unplanned_outage_power_plants` selects resources occurring in `entsoe.unavailability_metadata` with `business_type = 'Unplanned outage'` and a fossil/waste `psr_type`, keeps one row per `resource_eic`, uses `ts_start::date` as `letzte Aenderung`, and currently filters `ts_start < 2026-05-01`.

Geo coordinate sources:

- Manual: `geo.manual_power_plant_location_matches` maps `"Resource EIC"` to
  `"Breitengrad (Lat)"` and `"Längengrad (Long)"`. The nullable
  `source_url_1` and `source_url_2` columns preserve the web sources recorded
  in the Excel `Prüfquellen` sheet.
- Accepted MaStR: `geo.mastr_name_matches` contributes a coordinate candidate
  only when its active `mastr_einheit_id` is populated, its policy decision
  passed, and `requires_manual_review` is false. The unit coordinate comes from
  `geo.mastr_units`; a rejected or ambiguous proposal is never a location
  candidate.
- OPSD: `geo.resource_location_candidates` reads every distinct non-null
  `(eic_code_plant, lat, lon)` candidate directly from
  `geo.opsd_conventional_power_plants_de`. The exact EIC join establishes the
  candidate identity but does not by itself make multiple coordinates unique.

The repository-owned canonical Geo rebuild manages exactly six relations: one
persistent review table, three views, and two materialized station views.
Upstream source and name-matching relations are separate from this count.

| Relation | Type | Contract |
|---|---|---|
| `geo.resource_location_reviews` | table | Versioned accepted coordinate decisions keyed by `(resource_eic, reviewed_source, reviewed_at)`; the newest accepted decision for a resource/source is current. |
| `geo.resource_location_candidates` | view | Emits every manual, accepted-MaStR, and OPSD coordinate candidate with provenance, range validation, and explicit priority `manual = 1`, `mastr = 2`, `opsd = 3`. |
| `geo.resource_location_resolutions` | view | Produces one resolution per resource/source. Exactly one distinct valid coordinate resolves automatically; multiple coordinates require the current review to select an exact current candidate. Invalid coordinates or a stale review remain unresolved. |
| `geo.resource_locations` | view | Produces one canonical row for each of the 96 `entsoe.unplanned_outage_power_plants`. It carries location provenance and resolution status together with canonical OPSD plant/block identity, positive 2016 static capacity, capacity provenance, and missingness flags. The highest-priority available location source is selected; ambiguity or invalidity at that source blocks fallback. |
| `geo.power_plant_gauge_station_matches` | materialized view | Enriches every resolved resource and chooses the station by exact Haversine distance, then stable `number` and `uuid` tie-breakers. |
| `geo.evaluable_power_plant_gauge_station_matches` | materialized view | Keeps only exact nearest-station assignments with `distance_to_station_km < 30`. |

The six duplicated outage-relevant OPSD EICs have explicit versioned decisions.
For `11WD2WBWK000317H` (HKW West), the accepted OPSD candidate is
`(52.442230, 10.764540)` in Wolfsburg. The review retains the public MaStR
evidence for both block EICs and the operator source, and the SQL build fails if
the reviewed point is no longer a current OPSD candidate.

A read-only shadow comparison against the preceding database state found eight
canonical coordinate changes and 18 nearest-station changes. HKW West leaves
the `< 30 km` cohort at the corrected Wolfsburg location, while KW Mehrum enters
under exact Haversine ranking at approximately 29.357 km. Those coordinate-only
effects initially offset at 72 resources. After the validated W archive
replacement on 2026-07-21, four formerly selected stations fail the unchanged
history-coverage contract and two replacement-station distances exceed 30 km.
The current populated-build gate is therefore 70 resources and 6,750,240
resource-hours.

Main keys:

- Plant key: `resource_eic`.
- OPSD key: `eic_code_plant`.
- MaStR unit key: `"MaStR-Nr. der Einheit"`.
- Versioned location decision: `(resource_eic, reviewed_source, reviewed_at)`.
- Station assignment: `nearest_station_number`, `nearest_station_uuid`, `distance_to_station_km`.

## PegelOnline

The current submission uses station metadata and the historical water-level
materialization chain. `discharge_history` and the three live measurement
tables are retained as future-work sources and do not feed current model views.

Source and ingestion relations:

- `pegel_online.stations`: versioned station metadata keyed by
  `(uuid, valid_from)`; nullable `number` is the station identifier used by the
  historical water-level join path.
- `pegel_online.water_level_history`: quarter-hour UTC projection of validated
  historical W archives, keyed by `(pegel_nr, timestamp)`; exact quarters are
  retained and source timestamps no more than one second late are
  canonicalized backward, while the immutable ZIP remains complete at native
  source resolution within the fixed local-date download window. Its canonical
  clean-build DDL is
  `src/data_pipelines/postgres/source_preparation/bootstrap_pegel_water_level_history.sql`.
- `pegel_online.discharge_history`: separately provisioned historical discharge
  values in validated native resolution, keyed by `(pegel_nr, timestamp)`; Q
  rows never enter the water-level history relation.
- `pegel_online.water_level_measurements`, `pegel_online.water_temperature_measurements`, `pegel_online.air_temperature_measurements`: API measurement tables keyed by `(station_uuid, timestamp)`.

All PegelOnline timestamps are stored as `TIMESTAMPTZ` instants. API offsets are preserved while parsing and normalized to UTC; timezone-naive database values violate the ingestion contract. Historical ZIP archives are processed incrementally on every run and upsert `(pegel_nr, timestamp)` rows, so a partial station archive does not cause the entire station to be skipped.
The W and Q historical importers use disjoint raw directories and validate the
outer station number, UUID, parameter, unit, equidistance, archive interval,
quality field, and JSON-member count before persistence. An explicit repair mode
can transactionally replace one station only after the JSON endpoints match the
metadata interval and all strictly increasing timestamp gaps are positive
integer multiples of the source equidistance. Valid raw ZIPs use immutable
metadata-end/SHA-256 filenames; database replacement never overwrites those raw
versions. Fresh retrieval uses the inclusive local dates `2015-01-01` through
`2026-02-01` in a browser pinned to `Europe/Berlin`, and rejects responses whose
metadata interval escapes that window. Process-only imports ignore
outside-window legacy versions, choose the newest metadata-end candidate inside
the window, and require that exact file to validate, without falling back to an
older in-window archive; differing in-window archives with an identical metadata
end are rejected. Only after full validation, W database writes retain exact
UTC quarter hours or canonicalize timestamps no more than one second late
backward to the preceding quarter. They never round an earlier observation
forward; any resulting timestamp collision aborts the import. Q writes retain
the source timestamps without this tolerance. This projection never changes
the immutable raw ZIP.

Relationship path:

- `pegel_online.water_level_history_15min` keeps distinct
  `(pegel_nr, timestamp)` rows from the imported quarter-hour projection after
  `2016-01-01`; its raster predicate remains an explicit downstream guard.
- `pegel_online.water_level_history_interpolated_15_min` builds a complete 15-minute raster per `pegel_nr` and marks values as `original` or `interpoliert`.
- `pegel_online.stations_with_sufficient_water_level_history_15min` keeps stations with coordinates, early enough history, and sufficiently dense daily 15-minute coverage.
- `pegel_online.water_level_reference_stats_monthly` computes monthly station quantiles from the interpolated history by `(pegel_nr, month)`.
- `pegel_online.water_level_reference_stats_overall` computes station-wide quantiles from the interpolated history by `pegel_nr`. Both reference-statistics materializations calculate the seven probabilities with one array-valued `percentile_cont` aggregate per group and project the array back to the stable quantile-column contract.
- `pegel_online.station_measurements` joins API water level, water temperature, air temperature, and station metadata by `station_uuid` and `timestamp`; these live/API measurements are not carried into `analytics.timeseries_features`.

`pegel_online.discharge_history` is currently a raw provenance relation only.
It has no edge into the W materialization chain, station-eligibility logic,
geo matching, or model views.

In model views, the station relationship is:

- `geo.evaluable_power_plant_gauge_station_matches.nearest_station_number::text = pegel_online.water_level_history_interpolated_15_min.pegel_nr::text`.
- `analytics.timeseries` keeps hourly water levels by filtering against `date_trunc('hour', timestamp, 'UTC')`; all hourly buckets use explicit UTC semantics so DST fallback instants remain distinct.

## Open-Meteo Weather

API-backed raw weather tables use `(resource_eic, timestamp)` as the central key. The
resource EIC is the sole persisted location identity. Request coordinates are resolved from
resolved rows in `geo.resource_locations` when the API is called and are not
duplicated in weather rows:

- `open_meteo.historical_weather`: observed historical weather.
- `open_meteo.historical_weather_forecast`: historical forecasts.
- `open_meteo.forecast`: current forecasts with `forecast_timestamp` as run metadata.

`open_meteo.historical_weather_forecast_synth` stores generated historical
forecasts on the same `(resource_eic, timestamp)` weather-column contract. It is
not an API response.

Immutable archive responses may use the disposable request cache under `outputs/cache/open_meteo/`; it is reset when its SQLite file exceeds 1 GiB. Current forecast calls bypass that cache, and each successful resource fetch replaces its complete current horizon so an old payload cannot be stamped as a new forecast run. Historical yearly skip checks require every expected hourly timestamp in the requested local-calendar period and are allowed only after the persisted location state matches the current resolved coordinates from `geo.resource_locations`. A coordinate change therefore triggers a complete resource replacement instead of a yearly skip or a Python-side relabel.

Because the raw historical rows intentionally do not duplicate coordinates,
`open_meteo.historical_source_sync_state` records the coordinate provenance for
each `(source_relation, resource_eic)` in
`open_meteo.historical_weather` and
`open_meteo.historical_weather_forecast`. Its canonical DDL is
`src/data_pipelines/postgres/source_preparation/bootstrap_open_meteo_historical_sync_state.sql`.
The idempotent bootstrap creates an empty current table and never infers
coordinates or backfills existing weather rows. A successful historical source
replacement writes its exact request coordinates atomically with the validated
rows. After the canonical location changes, the staged rebuild planner selects
only resources that already have a provenance row and whose stored latitude or
longitude differs from the canonical location. New resources without state and
without rows remain outside this staged repair; a standalone historical sync
can initialize them. Existing weather rows without a provenance row are unsafe
and fail closed; they are never guessed or silently relabelled.

A selected historical resource is fetched and validated year by year. Only
after the complete resource interval has passed validation are its old rows
atomically replaced and its coordinate state updated. Unselected resources in
both raw historical tables remain untouched. The provenance table is an
Open-Meteo synchronization contract, not a ninth Geo-matching relation.

After staged synchronization has checked and, where necessary, replaced raw
resources, the rebuild always atomically refreshes the complete derived
materialized-view chain
`open_meteo.forecast_error`, `open_meteo.forecast_error_features`, and
`open_meteo.historical_rows_without_forecast`. That derived recomputation is
global and makes a retry self-healing after an interrupted prior refresh, while
API access and raw-row replacement stay restricted to the coordinate-changed
resources. The synthetic table is deliberately outside this step:
`open_meteo.historical_weather_forecast_synth` must be regenerated at daily
grain before a populated time-series rebuild.

Weather relationship path:

- `open_meteo.forecast_error` joins historical observed weather to historical forecasts on `(resource_eic, timestamp)` and computes forecast-error columns.
- `open_meteo.forecast_error_features` creates lag, delta, rolling, and cyclic features from `open_meteo.forecast_error`; missing error labels remain NULL rather than being converted to a false zero-error observation.
- `open_meteo.historical_rows_without_forecast` finds historical observed rows without historical forecast rows and creates features for synthetic forecast inference/training.
- The repair gate compares the generated Open-Meteo materializations directly with their raw source rows. The synthetic writer requires the exact output schema, non-null keys, and equality between the current inference-source, Parquet-output, and inserted row counts; the gate additionally compares the complete synthetic/source key sets.
- The three daily model targets are `daily_sunshine_duration_error`,
  `daily_shortwave_radiation_sum_error`, and
  `forecast_daily_weather_code`. Training validates and collapses each target
  to one row per `(resource_eic, Europe/Berlin local date)`; complete local
  dates, not hours from one date, are assigned to the chronological split.
  Inference likewise predicts one value per resource-day globally across
  Parquet row groups and broadcasts it to every hourly output row for that day.
- Dedicated XGBoost classifiers predict synthetic hourly and daily weather codes from the same inference-available feature matrix as the continuous error models; observed codes are inputs but are not copied into forecast-declared rows. Sunrise and sunset may be retained as deterministic astronomical values.
- Daily temperature mean/minimum/maximum, precipitation/rain/snowfall sums, ET0 sum, and maximum wind speed are not XGBoost targets. They remain NULL in `open_meteo.historical_weather_forecast_synth` and are reconstructed by `analytics.timeseries` from the synthetic hourly values.
- `analytics.timeseries` applies physical bounds only to non-NULL weather values. Missing observed payloads and missing synthetic hourly forecast-lead sources remain NULL instead of being reinterpreted as measured zero.
- `analytics.timeseries` builds `weather_forecast_hourly` from historical forecasts and synthetic historical backcasts. The operational current-forecast table is maintained and validated independently of the retrospective study materialization.

`analytics.timeseries` hourly and daily forecast-source priority:

1. `open_meteo.historical_weather_forecast`
2. `open_meteo.historical_weather_forecast_synth`

Hourly payload is selected per `(resource_eic, timestamp)`. The complete daily
tuple is selected once per `(resource_eic, Europe/Berlin local date)` with the
same source priority and then broadcast to every selected hourly row for that
day. Consequently one day cannot mix archived and synthetic daily fields, and
the nominal WMO weather code is never consolidated with `max(weather_code)`.
Build gates require the resulting `forecast_daily_*` tuple to be constant
within every resource-day.

The selected forecast weather appears in both the unprefixed hourly weather columns and the `forecast_*` columns. Observed weather from `open_meteo.historical_weather` is joined separately as `real_*` columns. `analytics.timeseries_features` exposes the selected local-date forecast summaries under `forecast_daily_*`, distinct from the observed full-day summaries retained under `analytics_daily_*`.

## Market, Generation, Calendar, and SMARD Context

Generation and load:

- `entsoe.actual_generation` stores ENTSO-E actual generation by `timestamp` and technology-specific columns.
- `analytics.timeseries` computes its quarter-level net values directly from `entsoe.actual_generation`: a missing aggregate remains NULL, while missing consumption is treated as zero only when that aggregate exists. The one explicit structural exception is German nuclear generation for source intervals beginning at `2023-04-16 00:00 Europe/Berlin`: the raw series ends exactly after the [final plants ceased operation on 15 April](https://www.bundesregierung.de/breg-de/schwerpunkte/bezahlbare-und-saubere-energie-1581908) and is represented as zero rather than an imputed pre-shutdown value. Under the hour-end contract, this first appears at model timestamp `2023-04-16 01:00 Europe/Berlin`. It then averages each field only for a complete set of four non-null MW quarters in `[t-1h,t)` and stamps the realized hour at `t`. It never samples only the minute-00 quarter, silently converts an unexplained aggregate gap to measured zero, or sums MW as if it were energy.
- `entsoe.day_ahead_load_forecast_dedicated_renewables` stores A01 total-load and solar/wind generation forecasts in MW on a 15-minute timestamp grid. Raw load values may be null between their hourly source anchors. Solar and wind-onshore values are required at every timestamp; the 96 missing wind-offshore quarters on 2015-01-04 Europe/Berlin are preserved as the documented ENTSO-E source gap.
- `entsoe.day_ahead_load_processed` owns the derived semantics: it forward-fills total load from its required hourly anchors and computes `residual_load_mw`. `analytics.timeseries` averages all four MW quarters of delivery hour `[t,t+1h)` and retains delivery-start stamp `t`, because these explicitly named A01 values are known forecasts rather than realized measurements. A field is hourly non-null only when all four source quarters for that field are non-null; the documented offshore gap therefore also leaves hourly offshore and residual load null.
- `entsoe.week_ahead_load_forecast` stores one non-null minimum/maximum A31 load-forecast pair per available Europe/Berlin calendar day. Historical 23:00/00:00/01:00 source anchors are normalized to the logical local date; documented ENTSO-E gaps in 2015, 2016, and 2019 remain absent rather than being imputed. The older single `Forecasted Load` field came from the default A01 endpoint and is not a week-ahead contract. `analytics.timeseries` joins each available A31 daily pair to every model hour of that local day, exposes both bounds, and derives `week_ahead_load_forecast_midpoint_mw` in SQL as `(min + max) / 2`.

Prices and balancing:

- `entsoe.day_ahead_prices` stores `price_eur_mwh` from the Transparency Platform's first delivery day, 2015-01-05, on the delivery-period MTU: hourly before delivery day 2025-10-01 and every 15 minutes from that day (both `Europe/Berlin` boundaries).
- `entsoe.day_ahead_prices_15min` expands only the historical hourly period and preserves native 15-minute prices after the MTU switch, yielding one exact 15-minute raster without duplicate timestamps. The hourly model view averages the four native quarter-hour prices after the switch; before it, the average equals the single hourly price. As an ex-ante delivery price, it retains delivery-start stamp `t` for `[t,t+1h)`.
- `market.rebap_imbalance_prices` stores realized `rebap_preis` and `nrv_saldo_mw` by quarter-hour start. Its local CSV importer maps the repeated `02A:xx`/`02B:xx` autumn-DST rows to distinct UTC instants after checking their `CEST`/`CET` labels, and rejects any timestamp that remains invalid. Native `N.A.` NRV balances remain NULL. `analytics.timeseries` accepts only complete four-quarter timestamp groups, averages `[t-1h,t)`, and stamps the result at hour end `t`; each hourly field remains NULL unless all four corresponding quarter values are non-null.

Calendar:

- `ref.german_holidays` is joined in `analytics.timeseries` on the explicit Europe/Berlin local calendar date of `timestamp` and `geo.state = bundesland`.
- Result columns are `holiday_name` and `is_holiday`.

SMARD:

- `smard.power_plant_generation` stores `Timestamp`, `Kraftwerk`, `Block`, `Leistung_MW`. Its canonical clean-build DDL is `src/data_pipelines/postgres/source_preparation/bootstrap_smard_power_plant_generation.sql`. `Timestamp` is `TIMESTAMPTZ`; the importer interprets source wall time in `Europe/Berlin`, assigns the two repeated DST-fallback occurrences to distinct UTC instants, and rejects an ambiguous source range that does not contain both occurrences.
- `smard.power_plant_blocks` exposes distinct `Kraftwerk` / `Block` combinations.
- `smard.power_plant_name_matches` stores fuzzy-match evidence and generated ambiguity diagnostics. Scores remain diagnostic only; no threshold activates a downstream match.
- `smard.power_plant_name_match_reviews` stores the persisted manual decision for each reviewed EIC. The reviewed proposal fingerprints the evidence that was inspected, and `accepted_smard_kraftwerk_raw` may explicitly correct that proposal. A changed matcher proposal therefore makes the old review stale instead of silently reusing it.
- `smard.accepted_power_plant_name_matches` is the fail-closed boundary consumed downstream. Its canonical DDL is `src/data_pipelines/postgres/matching/bootstrap_smard_match_contract.sql`, which creates missing current objects or validates them without modifying rows. The view exposes only current, explicitly accepted reviews, with at most one accepted plant per EIC. Routine model rebuilds preserve both evidence and reviews; rematching is a deliberate maintenance action followed by curation.
- `analytics.smard_generation_by_resource_hour` is the materialized bridge between the preserved accepted match and SMARD generation. It first sums non-null blocks per plant and absolute UTC quarter-hour, then averages only UTC-hour groups containing exactly four quarter-hours. Incomplete hours are omitted and complete values are stamped at the end of their source hour.
- `analytics.timeseries` joins the bridge by `resource_eic` and hour-end timestamp. The value remains plant-level context; it is not allocated or reinterpreted as measured EIC-unit generation.
- `analytics.timeseries_features` derives SMARD lag, rolling, and delta features with time-based `RANGE` windows. `ml.known_at_t` and `ml.known_futures` are the final SMARD-free model views. `ml.known_at_t_smard` and `ml.known_futures_smard` add exactly 10 SMARD predictors and keep only complete bridge, lag, and rolling rows. They also expose the bridge's `smard_power_plant` as the non-feature `resource_group_id`, so EICs sharing one confirmed plant stay in the same train, calibration, threshold, or test resource partition. Resource-based Optuna and logistic early-stopping validation reuse the same group mapping inside the outer training partition before expanding back to EIC sets. Baseline Parquets without this column use each EIC as its own group. `smard_generation_row_count`, `smard_block_count`, `smard_generation_quarter_count`, and `smard_generation_available` remain upstream quality or row-eligibility fields and are not projected into either model view. Four physical Parquet files are published atomically: one baseline and one SMARD-cohort file per information set. The paired baseline is a strict feature projection of the same physical SMARD Parquet, so paired and enhanced models necessarily use identical rows, grouping metadata, anchor state, and targets.
- These four views also own target completeness, lifecycle eligibility, and the complete 8,760-hour outage-history-support filter. Python fixes the matching feature profiles and exports each final relation directly; there is no separate `_complete` layer. The SMARD relations have more columns and fewer rows than their baselines.

## Central Time-Series Views

### `analytics.timeseries_history_warmup`

- Plain view containing the fixed evaluable resource cohort crossed with every hourly instant from `2015-01-01 00:00 Europe/Berlin` through the hour immediately before `2016-01-01 00:00 Europe/Berlin`.
- Provides exactly 8,760 dense predecessor keys per resource. Source payloads, especially the clipped ENTSO-E outage state, are joined later by `analytics.timeseries` at the same `(resource_eic, timestamp)` grain.
- Its primary purpose is to initialize causal outage transitions, recency, start counts, and active-state ratios before the study begins. Any available 2015 source payload can serve only as predecessor context; the warm-up rows are neither model rows nor target rows.
- Created by `src/data_pipelines/postgres/model_views/v_timeseries_history_warmup.sql` before the central materialization.

### `analytics.timeseries`

This is the central hourly base view for model and analysis views.

Primary key-like grain:

- One row per `(resource_eic, timestamp)` in the intended model grain.
- The key set is the union of the dense 2015 history-warm-up keys and exact `open_meteo.historical_weather` resource-hour keys from 2016 onward. Historical and synthetic forecast rows are left-joined as feature payload; forecast-only hours cannot extend either the warm-up or the observed 2016--2025 study grid.
- Uniquely indexed by `(resource_eic, timestamp)`.
- Timestamp `t` is the model origin. Realized interval sources (outages, actual generation, SMARD, reBAP/NRV) summarize `[t-1h,t)` and are therefore available in the theoretical time-`t` information set apart from unmodelled publication delay. Point/valid-time sources remain at `t`; explicitly named day-ahead load, renewable, and price fields describe delivery `[t,t+1h)` and intentionally keep delivery-start `t`.

Main inputs:

- Plant/station metadata: `geo.evaluable_power_plant_gauge_station_matches`,
  whose upstream `geo.resource_locations` row already carries canonical OPSD
  identity and static capacity.
- Outage-history key scaffold: `analytics.timeseries_history_warmup`.
- Canonical OPSD identity and static capacity:
  `geo.resource_locations.opsd_match_level`, `opsd_match_eic`,
  `nominal_power_mw`, `nominal_power_mw_source`, and
  `nominal_power_mw_missing`. A direct OPSD plant EIC always wins. Only when no
  direct plant identity exists may exactly one generation-unit EIC from the
  latest revision of each ENTSO-E outage document bridge to an OPSD block, and
  that block EIC must identify exactly one OPSD row globally. Capacity then uses
  the matched identity's positive 2016 baseline. Identity is retained even if
  no usable capacity exists. The current 70-resource cohort gate requires 55
  plant matches, 2 strict block matches, and 13 missing identities and
  capacities.
- Resource lifecycle metadata: accepted MaStR unit matches and the canonical
  OPSD plant/block identity already persisted in `geo.resource_locations`.
  Wilhelmshaven (`11WD2WILK000286V`) is canonically bridged to OPSD block
  `11WD2WILH0001255`, so its OPSD commissioning date is `2015-10-30`.
- Forecast weather: historical forecast and synthetic historical backcast.
- Observed weather: `open_meteo.historical_weather`.
- Pegel water levels: `pegel_online.water_level_history_interpolated_15_min`,
  restricted before hourly extraction to the distinct station numbers assigned
  by `geo.evaluable_power_plant_gauge_station_matches` and then reduced to
  hourly rows.
- Outages: `entsoe.unavailability_timeseries_cleaned`, reduced to hourly rows.
- Calendar: `ref.german_holidays`.
- Generation/load/prices/reBAP: ENTSO-E, SMARD, and Netztransparenz tables/views.

Relevant relationship columns:

- Identity, plant type, and location context: `resource_eic`, `psr_type`, `lat`, `lon`, `state`, `nearest_station_number`, `distance_to_station_km`, `timestamp`.
- Panel role: `is_history_warmup_hour` identifies only the dense 2015 predecessor grid; `is_observed_study_hour` identifies observed-weather rows from 2016 onward. Exactly one flag is true on every base row, and the two intervals meet without a gap.
- Lifecycle audit context: `commissioned_on`, `decommissioned_on`, and `last_entsoe_unplanned_outage_at`. An accepted MaStR date has priority. Otherwise, every OPSD row selected by the canonical plant/block identity is first resolved to its exact `commissioned_original` date or, for a year-only row, 1 January of that year; `commissioned_on` is the earliest of those resolved dates. This prevents a younger exact row from hiding an older year-only block. `decommissioned_on` is the last day of the latest shutdown year and is populated only when every selected OPSD row has a valid shutdown year and is marked as shut down. The ENTSO-E timestamp comes from the cleaned unplanned-outage timeline and is retained so a later outage can invalidate a stale or block-level shutdown boundary.
- Static capacity and outage state: `nominal_power_mw`, `nominal_power_mw_source`, and `nominal_power_mw_missing` come only from the OPSD-backed identity in `geo.resource_locations` and are constant by resource. They are never filled from an outage document. `unplanned_outage` is the hourly state label. At the 2015 left edge it is initialized only from an exact period satisfying `period_start <= t < period_end`, not from a quarter bucket that might begin before an event inside that quarter. The selected ENTSO-E event slice is retained separately as `outage_event_active`, `outage_business_type`, `outage_nominal_power_mw`, `outage_available_power_mw`, and `outage_capacity_consistent`; unavailable MW and available percent are derived only when the event capacities are internally consistent. These event fields are audit-only and never enter a model view.
- Pegel: `pegel_wert` contains only archive rows marked `original`. The future-informed interpolated value and its status are retained separately as audit fields and are excluded from all model views.
- SMARD: `smard_generation_mw`, source-row/block/quarter coverage, and `smard_generation_available`. The MW value is the mean of four complete quarter-hour plant totals after summing all non-null blocks per power plant and quarter-hour.
- Weather: unprefixed hourly weather columns, `forecast_*` weather columns, `real_*` weather columns.
- Calendar: only the derived `is_holiday` flag is carried forward.

Outage identifiers and source metadata such as `outage_m_rid`, `outage_created_at`, plant names, general plant registry context other than `psr_type`, station UUID/details, and `holiday_name` are intentionally removed before the shared feature materialization unless needed transiently inside a CTE. Event-capacity fields pass through the feature materialization only for audit and build validation, then are excluded from every model view. The three raw lifecycle columns, `nominal_power_mw_source`, `opsd_match_level`, and `opsd_match_eic` remain available only in `analytics.timeseries`; `commissioned_on_missing` and `nominal_power_mw_missing` remain upstream audit fields. The final model views expose the raw nullable `asset_age_years` and `nominal_power_mw` values instead of database-generated missingness predictors.

`analytics.timeseries` does not build model targets. Targets and feature windows are built in `analytics.timeseries_features`; the warm-up provides causal predecessor support, principally for outage-history windows, while target construction is restricted to observed study rows. Model entry views then select complete rows from 2016 onward and the relevant column definitions.

## Model Feature Views

### `analytics.timeseries_features`

Purpose:

- Compact shared materialized feature contract for both model information sets,
  direct feature-backed EDA queries, and build validation.
- Source: `analytics.timeseries`.
- Builds the feature and target superset once; `ml.known_futures` selects and filters the retrospective information set, and `ml.known_at_t` derives its narrower time-t information set from that explicit projection.
- Uses positional `lag`/`lead` for exact point offsets after the base relation has proved a unique, gap-free hourly grid. True multi-hour aggregates and outage-history windows retain timestamp-based `RANGE` frames. Target support is checked with exact endpoint `lead` values.
- Keeps forecast-weather columns and observed/future analytics columns; row completeness is handled by the entry views.
- Retains the 2015 base rows so causal windows, especially outage-history windows for the first 2016 study hours, can consume real predecessor state. Observed analytics and supervised targets are constructed only on `is_observed_study_hour = true`; warm-up rows therefore have no model-target role.

Relevant implementation notes:

- The project SQL creates this object in `src/data_pipelines/postgres/model_views/mv_timeseries_features.sql`.
- Its final projection is intentionally limited to 768 contract columns. Unused
  duplicate rolling families are left behind in upstream CTEs so PostgreSQL can
  prune their calculations without changing the established model, EDA, or
  validation contracts.
- It preserves the full `analytics.timeseries` key set and carries both panel-role flags. The 2015 rows remain available for auditing the causal history calculation, while their analytics fields and supervised targets are null and all final model views exclude them.
- The feature materialization keeps prefixed analytics columns where source and derived column names would otherwise collide.
- The feature materialization does not carry API-only PegelOnline measurement columns (`pegel_online_wasserstand_m`, `pegel_online_wassertemperatur_c`, `pegel_online_lufttemperatur_c`); water-level features are based on the historical archive-derived `pegel_wert`.
- The three raw resource lifecycle columns stay in `analytics.timeseries`; the feature materialization derives only `asset_age_years` and `commissioned_on_missing`. The model entry view uses the shared `(resource_eic, timestamp)` key to apply the raw eligibility bounds.
- Outage recency uses only starts and ends strictly before the row timestamp. Start counts and active-outage ratios use trailing 30d, 90d, and 365d time windows that also exclude the current hour; for early 2016 rows these causal windows can draw on the dedicated 2015 support interval.
- `pegel_wert_station_causal_zscore` uses each station's expanding mean and standard deviation through `t-1h`, after deduplicating station-hour values across resources. Water-level deltas over 24h and 72h use positional offsets on the validated hourly panel.
- `day_ahead_residual_load_share` divides the day-ahead residual-load forecast by the day-ahead total-load forecast. No system-wide installed-capacity series is currently available in this schema.
- The time-`t` information-set definition deliberately ignores forecast issue time and exposes 162 exact-horizon hourly weather-forecast features: 17 continuous variables plus the categorical hourly weather code at +1, +2, +4, +8, +16, +32, +64, +96, and +168 hours. It also exposes 11 `forecast_daily_*` summaries for the row's Europe/Berlin local date: weather code, mean/maximum/minimum temperature, sunshine duration, precipitation/rain/snowfall, shortwave radiation, ET0, and maximum wind speed. State variables are valid-time points; Open-Meteo rain, snowfall, and ET0 retain their source meaning as sums over the preceding hour. Each hourly offset uses `lead` on the validated hourly panel from the unprefixed forecast lineage, never from the observed `real_*` branch. The hourly and daily weather codes retain the synthetic XGBoost classifications and remain distinct from the realized weather-code features available only in `ml.known_futures`. Raw forecast sunrise/sunset values are not model features. The 2016--2021 values are post-hoc weather backcasts constructed from realized valid-time weather minus a modelled forecast error and are treated as retrospective reconstruction/interpolation inputs, not deployable covariates. The archived source from 2022 onward is a stitched valid-time series, not a single forecast run issued at `t`.
- SMARD lag, rolling, and delta columns are derived here from the hourly `smard_generation_mw` value in `analytics.timeseries`. Exact offsets use `lag` on the validated hourly panel, while rolling aggregates remain timestamp-based; missing source values remain `NULL` and are not imputed.
- Outage revision publication timing is intentionally not handled in this view.
- No outage-document capacity, availability level, or derivative is a predictor. The event payload remains audit-only through this layer.

### `ml.known_futures`

Purpose:

- Explicit retrospective oracle/sensitivity information-set view for studying observed relationships; it is not an operational forecast feature source.
- Source: `analytics.timeseries_features`.
- Relation type: plain PostgreSQL view.
- Begins explicitly at `2016-01-01 00:00 Europe/Berlin`; no 2015 warm-up row can enter this or any other final model view.
- Uses observed `real_*` weather and intentionally includes future water/weather features for analysis.
- Exposes `resource_eic`, `psr_type`, nullable static `nominal_power_mw`, `lat`, `lon`, `state`, `nearest_station_number`, and `distance_to_station_km` as plant/station context, plus nullable derived plant age; other plant, station, capacity-source, missingness-audit, and outage-revision metadata stay out of the model-entry contract.
- Does not expose future outage-state or future availability feature columns. Target-window columns remain available as labels and completeness filters.
- Keeps only rows whose new-start and active-outage `96_168h` targets are non-null. Because all shorter target windows share the same resource endpoint contract, this guarantees complete target coverage from `0_1h` through `96_168h`.
- When a commissioning date is available, keeps only rows at least 8760 hours after it, so a newly commissioned plant cannot obtain a complete history from pre-operation rows. Resources with a missing commissioning date remain eligible; the upstream audit flag is not projected into the model view. A decommissioning date is applied only when the cleaned ENTSO-E timeline contains no unplanned-outage timestamp after that date; rows whose maximum 168-hour target/feature horizon would cross the accepted decommissioning boundary are removed as right-censored. The lifecycle values themselves are not projected into the model view.
- Recreated by `src/data_pipelines/postgres/model_views/v_model_information_sets.sql`.
- `ml.known_at_t` derives from this explicit retrospective projection and repeats the maximum-horizon completeness guard.
- Requires exactly 8,760 preceding outage-history support hours per resource. For the first eligible 2016 rows these hours come from the dedicated 2015 warm-up; the support interval itself is never part of the modelling sample.
- Full-sample Pegel reference quantiles and SMARD columns remain available upstream but are excluded from this baseline information set.
- Exported directly to `outputs/model/data_io/known_futures.parquet`.

Relevant columns:

- Identity and outage context: `resource_eic`, `psr_type`, `nominal_power_mw`, `asset_age_years`, `lat`, `lon`, `state`, `nearest_station_number`, `distance_to_station_km`, `unplanned_outage`, `timestamp`. The end-stamped `unplanned_outage` value on row `t` represents the completed interval `[t-1h,t)` and is an explicitly allowlisted learned-model predictor; it does not expose the first target interval `[t,t+1h)`. Raw NULL values remain intact; logistic regression creates its numeric missing indicators and categorical missing dummies inside the fitted preprocessor, while LightGBM keeps native missing values.
- Pegel analytics: `pegel_wert`, `pegel_wert_24h_avg`, causal station anomaly, lags, previous-window statistics, leads, future-window statistics, and 1h/24h/72h backward deltas.
- Outage history: hours since the last strictly preceding start/end, trailing start counts, and active-outage ratios over 30d, 90d, and 365d.
- SMARD columns are joined directly from `analytics.timeseries_features` only by the explicit SMARD model profiles.
- Disjoint new-start targets: `new_unplanned_outage_start_next_0_1h`, `new_unplanned_outage_start_next_1_2h`, `new_unplanned_outage_start_next_2_4h`, `new_unplanned_outage_start_next_4_8h`, `new_unplanned_outage_start_next_8_16h`, `new_unplanned_outage_start_next_16_32h`, `new_unplanned_outage_start_next_32_64h`, `new_unplanned_outage_start_next_64_96h`, `new_unplanned_outage_start_next_96_168h`.
- Disjoint active-outage targets: `unplanned_outage_active_next_0_1h`, `unplanned_outage_active_next_1_2h`, `unplanned_outage_active_next_2_4h`, `unplanned_outage_active_next_4_8h`, `unplanned_outage_active_next_8_16h`, `unplanned_outage_active_next_16_32h`, `unplanned_outage_active_next_32_64h`, `unplanned_outage_active_next_64_96h`, `unplanned_outage_active_next_96_168h`.
- Additional forward-looking analytics columns include future/lead weather, water-level, generation, load, price, and balancing features, but not future outage-state or future availability features.
- Forecast weather remains separately identifiable: the 162 hourly valid-time leads and 11 local-date `forecast_daily_*` summaries are retained alongside the retrospective observed full-day `daily_*` summaries.
- Python model loading uses the exact fixed profile as a predictor allowlist. Row keys, grouping metadata and labels are loaded separately; extra Parquet columns are projected out and missing allowlisted columns fail closed.
- The explicit observed-weather and Pegel point ladders use the same nine target endpoints as the forecast-weather ladder. Their former 24h, 7d, and 128h point anchors are removed; independently defined 24h/7d future-window aggregates and the natural daily/weekly anchors of other source families remain.

### `ml.known_at_t`

- This is the default theoretical time-t information set. Source-specific
  publication delays are intentionally not reconstructed.
- It starts at `2016-01-01 00:00 Europe/Berlin` and inherits no warm-up rows from the feature materialization.
- It retains current, lagged, trailing-window, calendar, and supervised target
  columns plus the fixed 162 forecast-weather valid-time leads through +168h and
  11 separately named local-date `forecast_daily_*` summaries,
  while excluding observed lead, next-window, and future-delta predictors.
- Forecast issue time is deliberately outside this time-`t` information-set
  boundary. The retained forecast leads therefore must not be interpreted as
  an operational replay of exactly what had been published at each historical
  model origin.
- Synthetic 2016--2021 weather leads are explicitly a retrospective backcast
  interpolation based on realized valid-time weather and a modelled error. They
  contain no outage target but are not deployable real-time covariates.
- Observed full-day weather aggregates, raw observed or forecast sunrise/sunset epoch values, and
  full-sample Pegel ranks/quantile classes are excluded.
- All same-hour and historical outage-event capacity/availability fields are absent.
- It inherits target, lifecycle, the conditional 8760-hour post-commissioning guard, and complete 365-day history eligibility from
  `ml.known_futures` and is exported directly to
  `outputs/model/data_io/known_at_t.parquet`.
