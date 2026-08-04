# Data Sources

This document is the provenance contract for external and reviewed source data
used by the repository. Operational commands and rebuild order are maintained
in the [workflow reference](workflow_reference.md); database keys, joins, and
derived semantics are maintained in the
[table-relationship contract](database/table_relationship.md).

## DSEE MySQL Unavailability Records

The project imports ENTSO-E unavailability records from the externally
maintained DSEE MySQL database configured through the central environment
configuration. This source is not a public HTTP endpoint and its credentials
must not be stored in the repository.

Two source tables are copied into PostgreSQL:

| DSEE source | PostgreSQL target | Import scope |
|---|---|---|
| `unavailability_metadata` | `entsoe.unavailability_metadata` | Active documents whose `resource_eic` starts with the German EIC prefix `11W` |
| `unavailability_periods` | `entsoe.unavailability_periods` | Period rows whose `(m_rid, revision_number)` occurs in the imported metadata |

Both imports replace the target rows only after validating the exact current
table contract. Source timestamps are normalized as UTC instants. Metadata
must be imported before periods because the imported metadata keys define the
period scope.

## ENTSO-E Transparency Platform

- Provider portal: https://transparency.entsoe.eu/
- Web API guide: https://transparency.entsoe.eu/content/static_content/Static%20content/web%20api/Guide.html

The API pipelines use `entsoe-py` with the configured ENTSO-E API key. Their
current default import period ends with calendar year 2025:

| Feed and client request | Area and period | PostgreSQL target |
|---|---|---|
| Actual generation by production type, `query_generation` | Germany (`DE`), 2015-01-01 through 2025-12-31 | `entsoe.actual_generation` |
| Day-ahead total-load forecast plus wind and solar forecasts, `query_load_forecast(..., process_type="A01")` and `query_wind_and_solar_forecast` | Germany (`DE`), 2015-01-01 through 2025-12-31 | `entsoe.day_ahead_load_forecast_dedicated_renewables` |
| Week-ahead minimum and maximum load forecast, `query_load_forecast(..., process_type="A31")` | Germany (`DE`), local dates in 2015 through 2025 | `entsoe.week_ahead_load_forecast` |
| Day-ahead prices, `query_day_ahead_prices` | `DE_AT_LU` before 2018-10-01 and `DE_LU` from that date; 2015-01-05 through 2025-12-31 | `entsoe.day_ahead_prices` |

Actual generation and A01 data use a 15-minute target grid. The A31 feed
stores one minimum/maximum pair per available Europe/Berlin local date. Price
data remain on the delivery-period MTU: hourly before delivery day 2025-10-01
and native 15-minute values from that date.

### Allocated EIC codes

Download the allocated-EIC XML export from
https://www.entsoe.eu/data/energy-identification-codes-eic/ and store it at
`data/entsoe/allocated-eic-codes.xml`. The `entsoe` directory name is lowercase
because paths are case-sensitive on Linux. The import target is
`entsoe.allocated_eic_codes`.

## PegelOnline Water Level and Discharge

- Provider portal: https://www.pegelonline.wsv.de/
- REST API documentation: https://www.pegelonline.wsv.de/webservice/dokuRestapi
- Historical W/Q download help: https://www.pegelonline.wsv.de/gast/hilfe#hilfe_dwl_langfr_w_q

Submission scope uses historical water levels (`W`) only. The discharge (`Q`)
importer and target contract remain in the repository as tested future work;
they are not inputs to the current materialization or model pipeline.

The historical browser workflow ingests two separate source contracts:

- water level (`W`) archives are stored under
  `data/pegel_downloads/water_level/`; after complete source validation, only
  UTC quarter-hour observations, including source timestamps no more than one
  second late that can be canonicalized backward unambiguously, persist to
  `pegel_online.water_level_history`. Its canonical clean-build DDL is
  `src/data_pipelines/postgres/source_preparation/bootstrap_pegel_water_level_history.sql`;
- discharge (`Q`) archives are stored under `data/pegel_downloads/discharge/`
  and all validated source observations persist to
  `pegel_online.discharge_history` in their native temporal resolution.

Fresh W and Q retrievals select the explicit PEGELONLINE datepicker window
`01.01.2015` through `01.02.2026`. The provider treats both local calendar
dates as inclusive, so the requested upper bound is
`2026-02-02 00:00 Europe/Berlin` exclusive. Chrome is pinned to
`Europe/Berlin` before the provider's JavaScript converts those dates to ISO
timestamps. A fresh response is rejected if its metadata interval escapes that
window; stations whose available series starts later or ends earlier remain
valid.

Station discovery uses `stations.json?timeseries=W&includeTimeseries=true` or
`timeseries=Q&includeTimeseries=true`. The returned station UUID, unit, and
equidistance are matched to the exact W/Q time series and validated against
`zeitreiheninformation.txt` both before a downloaded ZIP can be persisted and
before its immediate database import. Offline process-only runs do not refetch
the REST payload; they revalidate the stored archive identity, parameter, unit,
equidistance, interval, payload, filename, and SHA-256 contract instead. W source
units may be `cm`, `m+NN`, or
`m+PNP`; Q currently uses `m³/s`. The archive metadata also has to match the
requested station number, contain parseable offset-aware start/end timestamps,
and identify exactly one JSON payload. Payload timestamps must be strictly
increasing and unique, cover the metadata start/end points, and use positive
integer multiples of the advertised equidistance; real measurement gaps may
therefore span more than one base interval. For W only, this cadence check
canonicalizes a timestamp no more than one second after an exact UTC minute
backward for validation, so an isolated `:01` does not invalidate an otherwise
regular source sequence. The returned frame and immutable archive retain the
original source timestamps at this stage. Q cadence validation has no such
tolerance. Provider archives label their quality in the metadata (commonly
`unchecked`); the pipeline preserves the source values without treating that
label as independent verification.

The W database projection is applied only after the complete JSON payload has
passed identity, endpoint, ordering, uniqueness, and equidistance validation.
It retains exact UTC quarter hours and source timestamps at most one second
late, canonicalizing the latter backward to their preceding quarter hour. For
example, `00:15:01` becomes `00:15:00`, whereas `00:14:59` is not promoted to
`00:15:00` and offsets greater than one second are excluded. This is not
nearest-neighbour rounding: the projection does not aggregate, interpolate, or
select every fourth source row, and it fails rather than deduplicating if two
source observations would map to one database timestamp. Thus a 10-minute
source series would contribute only observations at or no more than one second
after `:00` and `:30`. The study-period cutoff remains a downstream
materialization concern rather than an importer filter. Q has no 15-minute
downstream contract and therefore preserves native timestamps without this
tolerance.

Accepted raw downloads are immutable. Their filenames encode the series,
station number, metadata end in UTC, and full SHA-256 digest, for example
`pegel_123_20240101T000000Z_<sha256>.zip`. An identical response reuses the
existing file; different content is stored as another version and never
overwrites a prior raw input. If differing content claims the same station and
metadata end, both raw versions are retained but import is blocked. Process-only
runs ignore legacy archives outside the configured date window, select the
newest metadata-end candidate inside it, and require that exact file to pass the
complete import validation; they never fall back to an older in-window archive.
Database projection does not modify these full-resolution, date-bounded ZIP
files.

The former root `data/pegel_downloads/pegel_*.zip` files are not inputs to the
current W or Q defaults. They predate identity/parameter validation and must not
be moved into either series directory without passing the current contract.

## Open Power System Data Conventional Power Plants

- Source: https://data.open-power-system-data.org/conventional_power_plants/
- Local input: `data/open_power_system_data/conventional_power_plants_DE.csv`
- PostgreSQL target: `geo.opsd_conventional_power_plants_de`

The importer requires the documented German conventional-power-plant CSV
schema. The source provides plant and block EICs, coordinates, capacity,
lifecycle, technology, and operator metadata used by the Geo matching and
time-series contracts.

## SMARD Power-Plant Generation

- Download center: https://www.smard.de/home/downloadcenter/download-marktdaten/
- Download selection used for the current raw source set:
  https://www.smard.de/home/downloadcenter/download-marktdaten/?downloadAttributes=%7B%22selectedCategory%22:1,%22selectedSubCategory%22:1,%22selectedRegion%22:%22DE%22,%22selectedFileType%22:%22CSV%22,%22from%22:1451602800000,%22to%22:1767221999999%7D
- Local inputs: ZIP archives below `data/smard/`
- PostgreSQL target: `smard.power_plant_generation`

The canonical clean-build DDL is
`src/data_pipelines/postgres/source_preparation/bootstrap_smard_power_plant_generation.sql`;
the ZIP importer validates that target before writing and does not create or
migrate an incompatible table.

## Open-Meteo Weather

All Open-Meteo calls use the canonical coordinates resolved from
`geo.resource_locations`, request `Europe/Berlin` time, and persist
`resource_eic` as the location identity.

| Source | Current request period | PostgreSQL target |
|---|---|---|
| Archive API, https://archive-api.open-meteo.com/v1/archive | 2016-01-01 through 2025-12-31 | `open_meteo.historical_weather` |
| Historical Forecast API, https://historical-forecast-api.open-meteo.com/v1/forecast | 2022-01-01 through 2026-01-31 | `open_meteo.historical_weather_forecast` |
| Forecast API, https://api.open-meteo.com/v1/forecast | Current 169-hour horizon plus daily fields for nine local dates | `open_meteo.forecast` |

The synthetic historical forecast table is model-generated and is not an
external Open-Meteo response.

The two historical source tables share coordinate provenance in
`open_meteo.historical_source_sync_state`. Its canonical clean-build DDL is
`src/data_pipelines/postgres/source_preparation/bootstrap_open_meteo_historical_sync_state.sql`.
The bootstrap is data-free: each historical importer publishes the exact
request coordinates only after a complete resource replacement succeeds.
Existing weather rows without provenance are rejected rather than backfilled
from a Geo relation.

## German Public Holidays

- API: https://feiertage-api.de/api/
- Default import period: 2016 through 2025, inclusive
- PostgreSQL target: `ref.german_holidays`

The importer requests every federal state plus the national holiday set,
classifies each returned dated entry as national or state-specific, and stores
one row per holiday and state. Entries for which the API returns no date are
skipped explicitly rather than assigned an inferred date.

## Manual Power-Plant Location Matches

The reviewed workbook is a source-like input and is therefore not versioned
under the repository-wide `data/` policy. Supply it at
`data/manual_matching/kraftwerksmatching_geo.xlsx` before running
`python -m data_pipelines.manual_matching.import`. The importer requires exactly
these sheets and columns:

- `Tabelle1`: `Resource EIC`, `Kraftwerk Name`, `Ort`,
  `Breitengrad (Lat)`, and `Längengrad (Long)`;
- `Prüfquellen`: `Resource EIC`, `Kraftwerk`, `Prüfstatus`, `Begründung`,
  `Quelle 1`, and `Quelle 2`.

The currently reviewed local artifact has SHA-256
`4145c9684f65a94c8d9505a6d57cd952b71f9b3af3cd1f7788df43effde92f8b`.
Treat a different digest as a new source version that requires review before
import.

## Marktstammdatenregister Generation Units

- Source listing: https://www.marktstammdatenregister.de/MaStR/Einheit/Einheiten/OeffentlicheEinheitenuebersicht#stromerzeugung
- Local inputs: CSV or Excel files below `data/marktstammdatenregister/`
- PostgreSQL target: `geo.mastr_units`

The importer consumes the documented 64-column generation-unit export,
validates unique nonblank MaStR unit identifiers, and normalizes only the two
coordinate columns before replacing the target rows. The implementation module
retains its historical `import_power_suppliers` name, but the imported objects
are generation units rather than supplier records.

## Netztransparenz Imbalance Prices

- Source: https://www.netztransparenz.de/de-de/Regelenergie/Ausgleichsenergiepreis/reBAP
- Local input: newest `reBAP Punktewolke*.csv` below `data/netztransparenz/`
- PostgreSQL target: `market.rebap_imbalance_prices`

The source provides quarter-hourly reBAP prices and NRV balance values. The
importer uses the reported CET/CEST label to disambiguate repeated autumn-clock
hours and preserves native missing NRV balances.
