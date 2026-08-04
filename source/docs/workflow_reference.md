# Workflow Reference

This operational reference supports a bachelor thesis on links between German power plant
unavailability and water, weather, calendar, generation, load, and market time
series. PostgreSQL contains the finalized data objects used by the analysis and
modelling workflows. Database-changing commands below are deliberate rebuild
operations, not routine maintenance. Use the definition-only checkpoint when
the canonical Geo and upstream state should be committed without starting the
expensive time-series population.

Use the concise [documentation index](README.md) to choose the authoritative
document for a task. This guide retains the detailed setup, pipeline, export,
training, evaluation, and output commands.

## Contents

- [Documentation maintenance](#documentation-maintenance)
- [Setup](#setup)
- [Configuration](#configuration)
- [Canonical schema bootstrap](#canonical-schema-bootstrap)
- [Common pipeline commands](#common-pipeline-commands)
- [Clean-database build sequence](#clean-database-build-sequence)
- [Analysis and modelling](#analysis-and-modelling)
- [Synthetic Open-Meteo forecasts](#synthetic-open-meteo-forecasts)
- [Data and output rules](#data-and-output-rules)

## Documentation Maintenance

Documentation-only generators live in `docs/scripts/`; repository-facing
generated documentation stays under `docs/`, while explicitly requested thesis
copies are written to `../Thesis/`. Database, matching, and modelling material
uses the corresponding domain directory. The documentation index lists the
authoritative contract for each topic.

```powershell
python -m docs.scripts.generate_project_structure
python -m docs.scripts.generate_project_structure --directories-only --output ../Thesis/short_project_structure.md
python -m docs.scripts.generate_data_flow_diagram
python -m docs.scripts.generate_data_pipeline_database_diagram
python -m docs.scripts.generate_metadata_matching_flow
python -m docs.scripts.generate_optuna_training_flow
python -m docs.scripts.generate_target_window_grid
python -m docs.scripts.generate_model_split_timeline
```

The project-structure command writes the complete generated file-level tree to
`docs/project_structure.md`. The second command writes the compact
directory-only tree directly to the versioned thesis artifact at
`../Thesis/short_project_structure.md`.

The data-flow command writes the source-to-time-series and
time-series-to-model SVGs to `docs/` and `docs/modelling/`, respectively. Use
the synchronized export for matching thesis SVG, vector PDF, and 300 dpi PNG
assets:

```powershell
python -m docs.scripts.generate_data_flow_diagram --thesis-images-dir ../Thesis/images
```

The detailed pipeline command writes two landscape SVG pages:
`docs/source_to_timeseries_flow_detailed_identity.svg` and
`docs/source_to_timeseries_flow_detailed_integration.svg`. The first page shows
the OPSD, MaStR, and coordinate decisions. The second shows gauge selection,
SMARD review, panel construction, and model export. Straight or right-angle
arrows keep the routes outside other nodes. Each page includes the same key for
node shapes, role and status colours, and solid versus rejected or stale paths.
Node text is measured during generation and reduced only when needed to retain
an internal margin. Refresh the synchronized thesis SVG, vector PDF, and 300
dpi PNG assets with:

```powershell
python -m docs.scripts.generate_data_pipeline_database_diagram --thesis-images-dir ../Thesis/images
```

The metadata-matching command writes the consolidated MaStR, SMARD, location,
cohort, and downstream contract to `docs/matching/metadata_matching_flow.svg`.
To refresh the matching figure as synchronized thesis SVG, vector PDF, and
300 dpi PNG assets, run from the repository root:

```powershell
python -m docs.scripts.generate_metadata_matching_flow --thesis-images-dir ../Thesis/images
```

The target-grid generator writes `docs/modelling/target_window_grid.svg`, reads
the window boundaries from the versioned model contract, and marks 168 hours as
the one-week interpretation horizon. To refresh the documentation SVG and
synchronized thesis SVG, vector PDF, and 300 dpi PNG assets, run:

```powershell
python -m docs.scripts.generate_target_window_grid --thesis-images-dir ../Thesis/images
```

The model-split generator writes
[the generic chronological split](modelling/model_split_timeline.svg). It is the
direct split contract for all non-Optuna models and the outer split contract for
time-based Optuna models. Optuna adds nested search-validation and confirmation
windows inside its outer training period without changing the downstream
calibration, threshold-selection, or test blocks. After regenerating the
repository SVG, write its thesis SVG, vector PDF, and 300 dpi PNG copies with:

```powershell
python -m docs.scripts.generate_model_split_timeline --output-dir ../Thesis/images --formats svg pdf png
```

The Optuna-flow generator writes two complementary accessible figures below
`docs/modelling/optuna_training/`. The
[chronological partitioning figure](modelling/optuna_training/chronological_data_partitioning.svg)
connects the inner Optuna windows to the outer calibration, threshold-selection,
and test sets. The
[two-stage selection figure](modelling/optuna_training/two_stage_selection_and_refit.svg)
shows the search, independent confirmation, configuration transfer, and fresh
final refit. The accompanying
[figure guide](modelling/optuna_training/README.md) records the row budgets,
sampling rules, sources of truth, and visual design contract. Both figures show
the shared chronological selection boundaries and distinguish the
natural-prevalence and sampled arms at their tuning and final-fitting
populations. Optional
synchronized thesis SVG, vector PDF, and 300 dpi PNG assets use the same
interface:

```powershell
python -m docs.scripts.generate_optuna_training_flow --thesis-images-dir ../Thesis/images
```

Generate the thesis-appendix column overview for all four final ML model views,
including the two SMARD-enhanced profiles:

```powershell
python -m docs.scripts.generate_model_view_columns
```

By default, this writes `../Thesis/appendix/model_view_columns.md` and the
included appendix chapter `../Thesis/appendix/model_view_columns.tex`. Use
`--output` and `--tex-output` to write these files elsewhere.

Generate the complete cell-level model-performance audit. Without
`--information-set` or `--metrics`, the renderer audits both
information sets, recomputes every metric from the manifest-bound row-level
test predictions, and renders all 738 validated cells:

```powershell
python -m docs.scripts.generate_model_performance_tables
```

The LaTeX audit is written to
`outputs/model/model_performance_audit/validated_model_performance_cells.tex`.
It is deliberately separate from the compact, curated
`../Thesis/appendix/model_performance_tables.tex` chapter and is not inserted
into `../Thesis/appendix.tex`. The renderer refuses to overwrite that curated
chapter. Use `--tex-output` only to relocate the separate audit artifact.

For a CSV-only audit, or to prepare one information set before the combined
render, invoke the exporter directly. Repeating `--information-set` on the
combined audit renderer selects an explicit subset; for example, one
`--information-set known_at_t` argument produces only the primary information
set rather than silently requiring `known_futures`.

```powershell
python -m model.analyze_ml_models.model_performance_appendix --information-set known_at_t
python -m model.analyze_ml_models.model_performance_appendix --information-set known_futures
```

The `known_at_t` audit matrix contains the fixed 378-fit official comparison
matrix: 252 default fits, 108 downsampled outage-start fits, nine
`baseline`/`time` full-population Optuna start fits, and nine matching
downsampled Optuna start fits. The auxiliary
`calendar_history` LightGBM profiles produced by the combined launcher feed a
dedicated 72-cell evaluation matrix; they remain separate from this cross-family
performance appendix because they are LightGBM-only onset benchmarks.
The default block comprises the 150-run scientific comparison core, the other
48 standard-profile Logistic start-horizon fits, 36 additive no-Pegel LightGBM
fits, and 18 additive no-Pegel Logistic fits. The downsampled block contains all
54 standard-profile LightGBM and all 54 standard-profile Logistic start-horizon
fits. Downsampled outage-active and no-Pegel fits are not part of
that launcher design. The equivalent complete `known_futures` audit has 360
fits because both predefined Optuna phases are `known_at_t`-only. The canonical
generator fails closed if either information set is incomplete. Use an explicit
`--information-set known_at_t` subset only for a deliberately scoped audit,
not as the canonical combined audit export. Historical training-runtime
versions are retained as provenance in the CSV,
while all reported metrics are independently reconstructed from the
manifest-bound predictions in the current audit environment.

Database-derived documentation is generated by the database tooling because
these scripts inspect the live PostgreSQL schema and use the project database
configuration. Their generated artifacts are written to `docs/database/`.

```powershell
python -m data_pipelines.postgres.tools.export_postgres_objects_catalog --include-view-row-counts --row-count-mode exact
python -m data_pipelines.postgres.tools.export_postgres_er_model
```

The catalog command performs exact `count(*)` queries for tables, materialized
views, and normal views. On this database it can take several minutes. The ER
export writes Markdown and a standalone SVG.

## Setup

Platform profiles, prerequisites, lock generation, environment setup, and
rebuild commands are documented in the
[environment guide](../environment/README.md).

## Configuration

Runtime configuration is loaded by `src/environment/configloader.py` from
`src/environment/.env`; process environment variables override values from that
file. The `.env` file is ignored because it may contain database URLs, API keys,
and credentials.

The loader keeps a cached per-process configuration snapshot. Use
`reload_config()` only when a test or long-running process intentionally needs
to reread `.env` and process environment values. New code should prefer named
helpers such as `get_postgres_engine()`, `get_mysql_engine()`,
`get_entsoe_api_key()`, and `get_pegelonline_api_config()` over direct section
access through `get_config()`.

Relevant configuration groups:

- `database`: shared SQLAlchemy runtime settings.
- `local PostgreSQL powerplant_unavailability`: PostgreSQL connection used by current workflows.
- `pegelonline_API`: PegelOnline API settings.
- `ENTSOE_API`: ENTSO-E API credentials.
- `DSEE_Database`: external source connection used by the DSEE import scripts.

Generate a sanitized sample from a local `.env` with:

```powershell
python -m environment.generate_sample_config
```

## Canonical Schema Bootstrap

A clean PostgreSQL build starts by establishing every repository-owned relation
that must exist before its writer. Run all canonical DDL commands below before
any writer, importer, matching builder, or model-view rebuild. The scripts create
missing current objects, validate existing objects against the exact contract,
and fail without altering incompatible structures:

```powershell
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_entsoe_source_tables.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_mastr_units.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/matching/bootstrap_manual_location_match_contract.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_rebap_imbalance_prices.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_pegel_stations.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_pegel_water_level_history.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_pegel_history_materializations.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_german_holidays.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_opsd_conventional_power_plants.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_smard_power_plant_generation.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_smard_power_plant_blocks.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/matching/bootstrap_mastr_match_contract.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/matching/bootstrap_smard_match_contract.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/bootstrap_open_meteo_historical_sync_state.sql
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/model_views/bootstrap_model_schemas.sql
```

These scripts are idempotent current-schema bootstraps, not migrations. They do
not alter columns or constraints and do not drop, backfill, or rewrite existing
data. Required missing indexes are created idempotently; an incompatible
same-name index fails closed. The source bootstraps establish the empty ENTSO-E,
MaStR, manual-location, reBAP, PegelOnline station and W-history, German-holiday,
OPSD, and SMARD targets before their writers run. They also install the five
empty PegelOnline history materializations in dependency order and the empty
SMARD plant/block catalogue. The MaStR matching bootstrap establishes the empty
current proposal table with `accepted_by_policy`; it never renames columns or
rewrites match evidence. The SMARD matching bootstrap
establishes empty evidence and review tables plus the accepted-match view; it
never changes persisted evidence or review decisions. The Open-Meteo bootstrap
establishes an empty coordinate-provenance table. Historical source
synchronization writes provenance only together with a validated full-resource
replacement; existing weather rows without provenance fail closed and must be
reimported under the current contract. The model-schema bootstrap establishes
the otherwise empty `analytics` and `ml` namespaces; both regular model rebuild
runners also execute it before their first model object.

## Common Pipeline Commands

Most commands require the project environment plus valid database credentials;
API imports also require the matching API settings. After the complete bootstrap
above, run the source writers before the matching builder:

```powershell
python -m data_pipelines.pegel_online.api_requests.get_stations
python -m data_pipelines.entsoe.import_allocated_eic_codes
python -m data_pipelines.entsoe.api_requests.actual_generation_per_psr_type
python -m data_pipelines.entsoe.api_requests.day_ahead_load_forecast_dedicated_renewables
python -m data_pipelines.entsoe.api_requests.day_ahead_prices
python -m data_pipelines.entsoe.api_requests.week_ahead_load_forecast
python -m data_pipelines.marktstammdatenregister.import_power_suppliers
python -m data_pipelines.manual_matching.import
python -m data_pipelines.open_power_system_data.import_conventional_powerplants
python -m data_pipelines.dsee.import_unavailability_metadata
python -m data_pipelines.dsee.import_unavailability_periods
python -m data_pipelines.holidays.holiday
python -m data_pipelines.netztransparenz.import_rebap
python -m data_pipelines.postgres.matching.build_mastr_name_matches
```

The MaStR matching builder runs only after both
`entsoe.unavailability_metadata` and `geo.mastr_units` have been populated. The
reBAP command is an explicit source-import step. It selects the newest local
`data/netztransparenz/reBAP Punktewolke*.csv`, validates it completely, and then
replaces `market.rebap_imbalance_prices` transactionally. Model-view rebuilders
never import or rewrite that source table implicitly.

After bootstrapping the SMARD raw target and placing the source ZIPs under
`data/smard/`, import generation history with:

```powershell
python -m data_pipelines.smard.import_generation_time_series
```

SMARD proposal evidence depends on the canonical Geo checkpoint. Run its builder
and version-controlled review only at the corresponding step in the clean-build
sequence below.

### PegelOnline Historical W/Q Archives

Historical water levels (`W`) are part of the current submission pipeline.
Historical discharge (`Q`) and the live PegelOnline measurement synchronizers
are retained as tested future work. Neither supplies a current model feature,
and neither is run by the canonical rebuild.

Water-level and discharge history use separate CLIs, raw directories, archive
names, and PostgreSQL targets. Establish the W target with the canonical
raw-table bootstrap above before the current import. The optional Q target uses
the fail-closed future-work provisioner shown below. Both DDL scripts refuse an
incompatible existing column or primary-key contract and never drop or replace
an existing table. Regenerate the PostgreSQL catalog and ER artifacts only
after the selected bootstraps, source imports, and dependent materialization
rebuilds are complete; do not add a not-yet-created relation manually to the
generated snapshots.

Download and import the current historical W source with:

```powershell
python -m data_pipelines.pegel_online.web_scraper.water_levels_webscraper --download
```

The retained future-work Q path is initialized and run independently:

```powershell
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/provision_pegel_discharge_history.sql
python -m data_pipelines.pegel_online.web_scraper.discharge_webscraper --download
```

The future live-measurement workflow remains callable for later experiments,
but its water-level, water-temperature, and air-temperature tables are outside
the current feature contract:

```powershell
python -m data_pipelines.pegel_online.api_requests.pegel_online_api_main
```

For a targeted recovery, repeat `--station-number` or provide a UTF-8 file with
one station number per line. Inputs are validated and deduplicated while
preserving their first-seen order:

```powershell
python -m data_pipelines.pegel_online.web_scraper.water_levels_webscraper --download --station-file path/to/stations.txt
python -m data_pipelines.pegel_online.web_scraper.discharge_webscraper --download --station-number 24300600 --station-number 501060
```

Without `--download`, each command imports only existing files from its
series-specific directory and never launches a browser. The complete source
window, archive naming, identity validation, timestamp projection, and raw-file
immutability contract lives in [Data Sources](data_sources.md); database keys
and downstream lineage live in
[Table Relationships](database/table_relationship.md#pegelonline).

Ordinary imports upsert `(pegel_nr, timestamp)`. For a targeted recovery from a
validated archive, add `--replace-station`; it validates first and then replaces
that station's database rows in one transaction while leaving all raw archive
versions untouched. Use it when stale off-grid W rows must be removed, since an
ordinary upsert cannot delete them.

After changing W history, rebuild the five downstream PegelOnline
materializations with:

```powershell
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/refresh_pegel_history_materializations.sql
```

The SQL file contains five named blocks in dependency order. The runner uses an
autocommit connection and sends each block in a separate call, so every
`REFRESH MATERIALIZED VIEW` receives and commits its own transaction before the
next block starts. Each block applies a 10-hour `statement_timeout`. If a later
refresh fails, earlier committed materializations remain available and the
failed block can be selected explicitly with `--block <schema.relation>`.

The materialization order and join keys are documented once in
[Table Relationships](database/table_relationship.md#pegelonline).

## Clean-Database Build Sequence

For a rebuild from a pristine PostgreSQL database, use this dependency order:

1. Run the complete canonical bootstrap block above. Supply the external,
   ignored source artifacts documented in `docs/data_sources.md`, then run the
   common source writers, the SMARD generation import, and the historical W
   import.
2. Populate the source-owned materializations before Geo consumes them:

   ```powershell
   python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/refresh_entsoe_source_materializations.sql
   python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/refresh_pegel_history_materializations.sql
   ```

3. Build the outage scope and canonical locations without touching not-yet-
   created Open-Meteo raw tables:

   ```powershell
   python -m data_pipelines.postgres.model_views.rebuild_model_views --geo-only --with-outage-views
   ```

4. With Geo and the SMARD plant/block catalogue populated, build match evidence
   and apply the version-controlled review:

   ```powershell
   python -m data_pipelines.postgres.matching.build_smard_name_matches
   python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/matching/curate_smard_power_plant_name_matches.sql
   ```

5. Populate both historical Open-Meteo raw sources from the now-resolved
   `geo.resource_locations`, then create and populate their derived
   materializations:

   ```powershell
   python -m data_pipelines.open_meteo.api.historical_weather
   python -m data_pipelines.open_meteo.api.historical_weather_forecast
   python -m data_pipelines.postgres.source_preparation.rebuild_open_meteo_views
   ```

6. Complete the five-command synthetic Open-Meteo training, inference, and
   database-write workflow in the dedicated section below. It creates the
   validated `open_meteo.historical_weather_forecast_synth` target when absent.
7. Run the exhaustive source audit and only then the populated model rebuild:

   ```powershell
   python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/validate_repaired_sources_before_model_rebuild.sql --full-source-audit
   python -m data_pipelines.postgres.model_views.rebuild_model_views --with-outage-views
   ```

The `--geo-only` checkpoint deliberately performs no historical-weather API
request and no Open-Meteo derived refresh. This breaks the clean-build dependency
cycle without weakening the normal rebuild: all other model-rebuild modes retain
their existing Geo, selective weather synchronization, and derived-refresh
behavior.

Database workflow modules are organized by responsibility under
`data_pipelines.postgres`; use the commands documented here.

Refresh or rebuild the Open-Meteo-derived materialized views:

```powershell
python -m data_pipelines.postgres.source_preparation.rebuild_open_meteo_views --status
python -m data_pipelines.postgres.source_preparation.rebuild_open_meteo_views
python -m data_pipelines.postgres.source_preparation.rebuild_open_meteo_views --with-no-data
python -m data_pipelines.postgres.source_preparation.rebuild_open_meteo_views --refresh-only
```

That script manages `open_meteo.forecast_error`,
`open_meteo.forecast_error_features`, and
`open_meteo.historical_rows_without_forecast`. The unflagged command recreates
and populates all three; `--with-no-data` installs unpopulated definitions, and
`--refresh-only` requires those definitions to exist. Canonical resource location,
OPSD identity, and static capacity live together in `geo.resource_locations`.
The dense `analytics.timeseries_history_warmup` key view, joined hourly base view
`analytics.timeseries`, shared feature materialization `analytics.timeseries_features`, and
the four final model views `ml.known_at_t`, `ml.known_futures`,
`ml.known_at_t_smard`, and `ml.known_futures_smard` are defined in the
versioned SQL scripts under
`src/data_pipelines/postgres/model_views/`.
Run `v_timeseries_history_warmup.sql` before `mv_timeseries.sql`, then run
`mv_timeseries_features.sql` before `v_model_information_sets.sql` because the
model views select from the shared feature materialization. The final views own
feature selection, target and lifecycle eligibility, the exact 8,760-hour
outage-history-support requirement, the corresponding post-commissioning requirement when a
commissioning date is known, and SMARD completeness where applicable; there is no
separate `_complete` layer.

On a pristine database, run `--geo-only --with-outage-views` after the raw-source
and ENTSO-E/Pegel materialization steps. The mode installs the persistent
matching and Open-Meteo provenance contracts, safely removes stale dependent
model relations if present, rebuilds the outage scope and canonical Geo chain,
and commits that checkpoint. It neither requires nor accesses the two historical
Open-Meteo raw tables, so they can be populated from the resulting
`geo.resource_locations`.

To commit the reviewed Geo/weather correction and stop before the expensive
time-series population, use:

```powershell
python -m data_pipelines.postgres.model_views.rebuild_model_views --through-timeseries-definitions
```

This mode performs two deliberate checkpoints:

1. Before dropping dependent model relations, it runs the idempotent SMARD
   matching and Open-Meteo sync-state bootstraps as exact contract checks. The
   bootstraps never populate either contract. It then rebuilds the canonical Geo
   chain, commits it, and refreshes only coordinate-changed resources that
   already have provenance in each historical Open-Meteo raw source. Existing
   raw weather rows without provenance stop the rebuild instead of being
   attributed to inferred coordinates. After that planning/synchronization stage,
   the workflow always atomically refreshes the complete derived chain
   `open_meteo.forecast_error`, `open_meteo.forecast_error_features`, and
   `open_meteo.historical_rows_without_forecast` from those raw tables. This
   makes a retry self-healing if an earlier process stopped after committing raw
   replacements but before completing the derived refresh. The recomputation is
   global; API calls and raw-row replacement remain restricted to the
   coordinate-changed resources.
2. It fully materializes `analytics.smard_generation_by_resource_hour` and
   `analytics.timeseries_history_warmup`, then creates
   `analytics.timeseries`, `analytics.timeseries_features`, and the four `ml`
   entry views as definitions with the two materialized views `WITH NO DATA`.

It then stops. `analytics.timeseries` and
`analytics.timeseries_features` are intentionally unpopulated, and queries of
them or their dependent `ml` views fail until a later populated rebuild. The
mode never executes the full time-series calculation. Add
`--with-outage-views` only when the ENTSO-E outage chain must also be rebuilt;
`--through-timeseries-definitions` cannot be combined with an `*-only` mode or
`--with-no-data`.

This checkpoint does not retrain, infer, or rewrite
`open_meteo.historical_weather_forecast_synth`. That table therefore remains a
separate, intentionally stale stage even when the three derived Open-Meteo
materializations were refreshed. Before a populated `analytics.timeseries`
rebuild, complete the daily-grain synthetic training, inference, and
database-write chain below. The populated SQL preflight rejects synthetic rows
whose three daily target values are not constant within every resource-day.

For a fast definition-only replacement of the feature materialization and its
dependent entry views, use:

```powershell
python -m data_pipelines.postgres.model_views.rebuild_model_views --features-and-entry-views-only --with-no-data
```

This atomically recreates `analytics.timeseries_features` with `WITH NO DATA`,
retains its unique index and comments, recreates the four `ml` view definitions,
and skips only checks that require populated rows. The materialized view and all
dependent entry views are intentionally unqueryable until the feature relation
is populated. Run the same command without `--with-no-data` for the normal
populated rebuild with all SQL invariant gates.

The canonical Geo/location chain is deliberately limited to six relations: one
persistent review table (`geo.resource_location_reviews`), three views
(`geo.resource_location_candidates`, `geo.resource_location_resolutions`, and
`geo.resource_locations`), and the two station-assignment materializations.
Coordinate source priority is
`manual > accepted MaStR > OPSD`. The newest accepted versioned review must
still select an exact current source candidate; an invalid or ambiguous
higher-priority source blocks fallback. Nearest stations are ordered by exact
Haversine distance followed by station `number` and `uuid`. The verified
coordinate-only shadow result changes eight coordinates and 18 station
assignments; HKW West leaves and KW Mehrum enters the `< 30 km` cohort, which
initially kept 72 resources. After the validated W archive replacement on
2026-07-21, four previously selected stations no longer satisfy the fixed
history-coverage contract. Two affected resources have replacement stations at
30.199 km and 30.539 km and therefore leave the strict cohort. The current
populated-build gate is 70 resources and 6,750,240 resource-hours.

Persistent upstream inputs remain separate: the manual coordinate table, MaStR
name matches and units, and the raw OPSD table. SMARD also remains its own
two-table-plus-accepted-view review contract because it maps resources to
plant-level generation rather than to a resource location or OPSD identity.

`geo.resource_locations` is the single one-row-per-scope-resource contract for
location provenance, OPSD plant/block identity, and `nominal_power_mw`. Direct
plant identity has
priority; a block identity is allowed only through exactly one generation-unit
EIC across the latest revisions of the ENTSO-E outage documents, and that EIC
must identify exactly one OPSD row globally. Capacity and
lifecycle then consume that same persisted identity. For the audited 70-resource
study cohort, its build gate requires 55 exact OPSD plant matches, two globally
unique single-block matches, and 13 explicit missing identities and capacities.
Those 13 rows retain NULL capacity and set `nominal_power_mw_missing=true`.
ENTSO-E event-reported nominal and available
power remain separately named audit fields in `analytics.timeseries`; they never
fill or overwrite static capacity and are never projected into a model view.
The `analytics.timeseries` key set combines a dense 2015 resource-hour warm-up
with exact historical observed-weather resource hours from 2016 onward. The
warm-up contributes exactly 8,760 predecessor hours per resource, principally
for causal outage transitions and history windows; it is not a model or target
interval.
`is_history_warmup_hour` and `is_observed_study_hour` make the two roles explicit.
Historical and synthetic forecast rows supply joined feature payload only;
forecast-only hours cannot extend the warm-up or the observed 2016--2025 study
grid. The operational current-forecast snapshot is maintained independently and
is not referenced by the retrospective study materialization.

The central timestamp is the model origin. Realized interval sources use one
consistent hour-end contract: outage state, actual generation, SMARD, and
reBAP/NRV at `t` summarize `[t-1h,t)`; complete MW quarters are averaged, never
summed or sampled at minute 00. Actual-generation net values are derived from
the raw ENTSO-E aggregate columns so a missing aggregate stays NULL; missing
consumption is zero only when the corresponding aggregate exists. German
nuclear generation is the documented structural exception and is fixed to
zero for source intervals beginning at `2023-04-16 00:00 Europe/Berlin`, after
the final plants ceased operation; the hour-end feature therefore starts this
zero regime at model timestamp `01:00`. Explicitly
named A01 day-ahead load/renewable
forecasts and day-ahead prices are the exception: they retain delivery-start
`t` for `[t,t+1h)` because they are ex-ante delivery information. Nullable A01
fields are emitted only when all four delivery quarters are present.

Import `market.rebap_imbalance_prices` explicitly with the reBAP command above
before the final source audit and model rebuild. The importer preserves
both autumn-DST fallback hours by resolving `02A:xx`/`02B:xx` with their
`CEST`/`CET` labels. Native `N.A.` NRV balances remain NULL by design; only the
parser-added DST gaps are repaired. Neither model rebuild runner performs this
import automatically.

For a targeted historical import, pass an exact EIC to both raw-source scripts;
without the option they retain the full-run behavior:

```powershell
python -m data_pipelines.open_meteo.api.historical_weather --resource-eic <RESOURCE_EIC>
python -m data_pipelines.open_meteo.api.historical_weather_forecast --resource-eic <RESOURCE_EIC>
python -m data_pipelines.open_meteo.api.weather_forecast --resource-eic <RESOURCE_EIC>
```

The filter selects a resolved resource from `geo.resource_locations`, validates
its coordinates, and applies the existing completeness checks only to that resource.
Immutable archive requests share the disposable cache at
`outputs/cache/open_meteo/requests.sqlite`; it is reset automatically above
1 GiB. Current forecasts always bypass this cache.
Historical coordinate provenance is stored separately in
`open_meteo.historical_source_sync_state`, keyed by source relation and EIC;
the raw weather-table schema is not extended with duplicate latitude or
longitude columns. The canonical bootstrap creates this table empty and never
derives provenance from Geo relations or existing weather rows. Run it before
the first historical import. A missing state row is accepted only for a
resource with no existing source rows; the successful full-resource import
then writes the source rows and their exact request coordinates atomically. If
rows already exist without state, synchronization fails closed because the
coordinate that generated them cannot be established.

When an existing state and canonical coordinates differ, the importer downloads and
validates the complete configured period year by year, then replaces only that
resource and updates its state in one transaction. The Historical Forecast
client retains its existing recursive range split only when a large request
fails. Explicit Open-Meteo minute- and hour-limit errors are retried at most
twice after bounded waits; daily and monthly quota errors remain visible and do
not modify the resource. Other resources are never truncated. The
model-view rebuild planner performs this operation only for the exact
coordinate-changed EICs with existing state in each of
`open_meteo.historical_weather` and
`open_meteo.historical_weather_forecast`; it does not run an all-resource
weather refresh. New resources without state and without rows are ignored by
the staged planner and can be initialized by a standalone historical sync. With
the reviewed Geo contract, the comparison identifies eight coordinate-changed
resources in both historical sources.

Full runs require the documented current raw-table schema; importers validate
that schema instead of altering existing tables. SMARD plant generation is first materialized
by `mv_smard_generation_by_resource_hour.sql`, joined by `mv_timeseries.sql`, and
converted into lag and rolling features by `mv_timeseries_features.sql`.

After reimporting `entsoe.day_ahead_load_forecast_dedicated_renewables` or
`entsoe.day_ahead_prices`, explicitly refresh the persisted ENTSO-E source
transformations before a model rebuild:

```powershell
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/refresh_entsoe_source_materializations.sql
```

The model rebuild does not silently refresh or import these source relations.
After the ENTSO-E refresh and the explicit reBAP import, run the exhaustive,
read-only source gate. It compares the persisted ENTSO-E transformations with
their raw inputs and rejects stale or invalid source contracts before any model
relation is dropped:

```powershell
python -m data_pipelines.postgres.tools.run_sql_script src/data_pipelines/postgres/source_preparation/validate_repaired_sources_before_model_rebuild.sql --full-source-audit
```

The ENTSO-E outage view chain is defined in
`src/data_pipelines/postgres/source_preparation/create_entsoe_unavailability_views.sql`.
It selects latest outage revisions by integer `revision_number`; `created_at` is
kept only as database metadata and deterministic tie-breaker. It is not used to
infer publication timing. Periods are admitted when they overlap the interval
from `2015-01-01 00:00 Europe/Berlin` onward (`period_end` is later than the
boundary), and expansion begins at the later of the original period start and
that boundary. Expansion uses canonical UTC quarter-hour buckets with positive
overlap, so off-grid starts/ends and short final-hour tails remain visible.
Outages already active when the warm-up begins are clipped, not discarded. To rebuild that chain together with the model
materializations, run:

```powershell
python -m data_pipelines.postgres.model_views.rebuild_model_views --with-outage-views
```

For long local rebuilds where preserving completed stages is more important
than an all-or-nothing swap, use the checkpointed runner:

```powershell
python -m data_pipelines.postgres.model_views.rebuild_model_views_checkpointed --with-outage-views
```

After the canonical Geo checkpoint, it commits the SMARD bridge, the 2015
history-warm-up view, and `analytics.timeseries`, then
`analytics.timeseries_features`, and finally the four model views in three
separate phases. Resume an interrupted feature phase with
`--start-at features`, or rebuild only the entry views with
`--start-at entry`. The first base rebuild after this warm-up change must use
`--with-outage-views`; resumed feature or entry phases reuse that committed base
and omit the flag. The trade-off is temporary model-view downtime between the
base checkpoint and the final entry-view checkpoint. Both the regular and
checkpointed workflows first commit the canonical Geo checkpoint, perform the
selective historical-weather repair, and only then build the model chain. The
regular command builds that remaining model chain in one transaction; it is not
atomic across the preceding Geo commit and external API refresh.

The committed PostgreSQL object catalog is a generated database snapshot, not
the source of truth for repository SQL that has not yet been applied. After an
intentional database rebuild, regenerate the catalog and ER snapshot with the
commands in [Documentation Maintenance](#documentation-maintenance).

## Analysis and Modelling

### Exploratory data analysis

EDA scripts read from documented PostgreSQL objects and write generated files
under `outputs/exploratory_data_analysis/<domain>/<workflow>/`. Every workflow
uses the same `figures/`, `tables/`, `reports/`, `metadata/`, and
`intermediates/` subdirectories and records managed files in `manifest.json`.
This keeps large reusable extracts separate from result tables and lets a
rerun remove only outputs owned by that workflow.
Hourly status analyses consume the canonical `outage_business_type` stored on
the analytics views. They do not rebuild the panel state from cleaned
quarter-hour slices. Cleaned rows are aggregated to hours only for
source-metadata audits such as `doc_type`; event-level analyses query
latest-revision events directly. Panel-based EDA filters
`is_observed_study_hour = true`, excluding the 2015 history warm-up from every
study denominator. The descriptive and multivariate latest-revision ENTSO-E event
summaries use the event start (`MIN(period_start)`) to select local calendar
years 2016 through the configured maximum analysis year and document that
source population separately from the 70-resource hourly panel.

```powershell
python -m exploratory_data_analysis.overview.class_imbalance.workflow
python -m exploratory_data_analysis.overview.descriptive_statistics
python -m exploratory_data_analysis.overview.multivariate_patterns
python -m exploratory_data_analysis.data_quality.input_missingness.workflow
python -m exploratory_data_analysis.data_quality.nrv_missingness
python -m exploratory_data_analysis.outages.event_distribution
python -m exploratory_data_analysis.associations.water_level_outages.rank_distribution
python -m exploratory_data_analysis.associations.water_level_outages.quantile_rates
python -m exploratory_data_analysis.timeseries.water_level.workflow
python -m exploratory_data_analysis.model_inputs.resource_identity
python -m exploratory_data_analysis.model_inputs.feature_target_correlation
```

Method definitions, population scopes, diagnostic switches, and interpretation
limits belong to the
[EDA package guide](../src/exploratory_data_analysis/README.md). This workflow
reference intentionally retains only the supported commands and output
locations so those methodological contracts are not maintained twice.

### Data exports

Export the central hourly time series without derived feature or target columns:

```powershell
python -m data_pipelines.postgres.tools.export_timeseries_to_parquet
```

The command streams `analytics.timeseries` into
`outputs/data_exports/analytics_timeseries.parquet` using one repeatable-read
snapshot, Zstandard compression, and atomic file replacement. Timestamps are
normalized to UTC. The view's unconstrained PostgreSQL `numeric` measurements
are stored as Parquet `float64` values. Use `--output` to select another path or
`--chunk-rows` to adjust the memory/throughput trade-off.

Export SQL-built model views before model training:

```powershell
python -m model.data_io.export_features_to_parquet
```

The export stages and validates four Zstandard-compressed Parquet files below
`outputs/model/data_io/`: a full baseline and a complete-SMARD-cohort dataset
for each information set. An exclusive output-directory lock prevents concurrent
batch exporters. The default command also refuses to run unless this large-output
directory is contained by the external Windows model-root junction or the exact
Linux model-root mountpoint, preventing a missing mount from silently filling the
repository drive.
Publication replaces the four data files first and commits the
manifest last; readers validate that commit marker and fail closed during the short
publication window, while an ordinary publication error triggers rollback to the
previous batch. Closed staged Parquets and the staged manifest are flushed with
`fsync` before replacement; POSIX additionally syncs the final parent directory
after the manifest-last commit. The paired baseline is a strict column projection of
the same physical SMARD Parquet used by the enhanced model, so both profiles
necessarily use identical rows and split groups. `known_at_t` is the theoretical time-t
training default: it ignores source-specific publication delays and
excludes observed lead, next-window, future-delta, and full-day observed weather
aggregates. It explicitly retains 162 forecast-weather valid-time point features:
17 continuous hourly variables plus the categorical hourly weather code at the
target endpoints +1, +2, +4, +8, +16, +32, +64, +96, and +168 hours. These
are supplemented by 11 `forecast_daily_*` summaries for the row's Europe/Berlin
local date: weather code, mean/maximum/minimum temperature, sunshine duration,
precipitation/rain/snowfall, shortwave radiation, ET0, and maximum wind speed.
These features use the synthetic forecast source for 2016--2021 and the archived
historical-forecast source from 2022 onward. They do not assert that one
particular forecast run was published by the model origin; forecast issue time is
outside this theoretical information-set definition. The current-forecast importer
requests 169 consecutive hourly points from the current hour through `t + 168h`;
its daily payload covers nine local dates so the same contract survives the
Europe/Berlin spring-forward transition. That operational snapshot and its
optional validator are independent of the retrospective model rebuild. The
hourly forecast weather-code leads and `forecast_daily_weather_code` retain the
synthetic XGBoost classifications and are handled as categorical model inputs.
Raw observed and forecast `daily_sunrise` and `daily_sunset` epoch values are excluded from
both information sets because they act as near-perfect absolute-time proxies.
`known_futures` deliberately retains later-realised predictors. It is a
leakage-permitting, retrospective sensitivity rather than an operational
forecast specification and must be selected explicitly. Both information sets
expose plant type, time-invariant OPSD nominal capacity, plant age, causal
outage recency and 30/90/365d history, a causally
expanding station-normalized water-level anomaly, 24/72h water-level changes, and
the day-ahead residual-load share. The end-stamped `unplanned_outage` state is
also an explicit predictor: on a row stamped at `t` it describes the completed
source interval `[t-1h,t)`, while the `0_1h` targets describe `[t,t+1h)`. Raw
missing values remain NULL in the database
views and Parquet exports. Logistic-regression preprocessing adds training-contract
missing indicators for the selected nullable numeric inputs and a missing dummy
for every active categorical input before fitting; LightGBM receives numeric NaN
and categorical NA natively. Database audit fields such as the static-capacity and
commissioning-date missingness flags are not model predictors. Learned water-level
features use original Pegel observations only.
They expose the target grid from `0_1h` through `96_168h`. ENTSO-E event capacity,
event availability, their ratios, and every lag or rolling derivative of those
fields are excluded from all learned-model profiles. Full-sample Pegel ranks and quantile
classes are also excluded until their reference distribution is fixed before
evaluation or learned from training data only.
Python training is fail-closed on the fixed feature profile. It reads only those
allowlisted predictors plus the active target, row keys, grouping metadata, and
other explicitly requested labels; unknown Parquet columns are ignored and a missing
allowlisted predictor aborts the run.
This restriction prevents explicit future-marker leakage; it is not a complete
historical publication-time replay of every source and revision.
The retained Open-Meteo columns are exact-horizon hourly forecasts, not observed
target-window summaries. State variables are valid-time points; rain, snowfall,
and ET0 retain Open-Meteo's source meaning as sums over the preceding hour. The
2016--2021 synthetic rows are post-hoc backcasts and
are constructed from realized valid-time weather minus a modelled forecast error.
The study treats them as retrospective weather-reconstruction/interpolation inputs;
they contain no outage target, but they are not deployable real-time covariates.
In the preserved overlap export, all eight soil-temperature and soil-moisture
error labels are identically zero. Their zero test MAE/RMSE therefore records
source-field identity, not predictive skill; the corresponding synthetic soil
fields reproduce the realized values. The reported thesis retains these columns
under the stated retrospective backcast convention and discloses their source
identity; no separate soil-variable ablation is part of the final design.
The 2022 onward historical source is likewise a stitched valid-time series rather
than one fixed run issued at `t`. In `known_futures`, the separate observed-weather
and Pegel point ladders use the same nine target endpoints. Their former 24h, 7d,
and 128h point anchors are absent; 24h/7d window aggregates remain distinct.
The final model views require 8,760 consecutive predecessor hours of
outage-history support,
at least 8,760 hours since commissioning when a commissioning date is known, and
complete target support across all configured windows;
tree-model scripts train the target grid by default. Passing `--target` trains
one explicit target; otherwise `--target-group active` and `--target-group all`
select predefined grids.

### Model training

The LightGBM and logistic-regression implementations live under
`src/model/training/`, with separate `*_cli.py` entry points. The
current-state persistence baseline remains `src/model/naive_current_state.py`.
All three use `known_at_t` by default and write under
`outputs/model/known_at_t/`. Pass
`--information-set known_futures` to train the retrospective profile; its
outputs are isolated below `outputs/model/known_futures/`. Metrics from that
profile must not be interpreted as operational forecast performance.
The current-state persistence baseline predicts active-outage targets from the
end-stamped `unplanned_outage` state. Learned models receive the same state as an
explicit predictor: persistence copies it unchanged, whereas LightGBM estimates
the target from that state together with the remaining profile features. For
start targets the risk-set restriction `unplanned_outage == 0` makes this feature
constant by construction. Direct learned-model development grids can be run
with:

```bash
python -m model.training.lightgbm_cli --target-group all
python -m model.training.lightgbm_cli --information-set known_futures --target-group all
```

Persistence is not part of either public training launcher. The strict
evaluation matrix requires only the nine active-outage targets for both
information sets, both cohorts, and both split strategies. Generate all 72
required cells explicitly with:

```bash
for information_set in known_at_t known_futures; do
  for cohort in baseline paired_baseline; do
    for split in time resource_eic; do
      python -m model.naive_current_state \
        --information-set "${information_set}" \
        --cohort-profile "${cohort}" \
        --split-strategy "${split}" \
        --target-group active
    done
  done
done
```

Keep exploratory start-target persistence outputs outside the official runs
roots because they are not members of the strict comparison matrix.

The SMARD evidence table and its persisted manual-review table are preserved
during routine rebuilds. A fuzzy score is never sufficient for activation; the
accepted view contains only current, explicitly confirmed reviews and becomes
fail-closed when a refreshed proposal no longer matches the proposal that was
reviewed. `analytics.smard_generation_by_resource_hour` is rebuilt from that
accepted view:
it sums non-null blocks per power plant and quarter-hour, averages four complete
UTC quarter-hours, and stamps the value at hour end. `analytics.timeseries`
joins only this bridge. The SMARD value is plant-level context and is not
allocated to individual EIC units.

The exporter writes four physical Parquet files for six logical Python
feature/cohort profiles. The full baselines are `known_at_t.parquet` and
`known_futures.parquet`. Both paired-baseline profiles project only baseline
features from `known_at_t_smard.parquet` or `known_futures_smard.parquet`; the
SMARD profiles read those same files and additionally select 10 fixed SMARD
predictors. The reduced-cohort files carry the non-feature `resource_group_id`,
derived from the confirmed SMARD plant,
so resource-based evaluation cannot place EICs sharing one plant-level series
in different partitions. SMARD row, block, and quarter counts remain upstream
quality fields and are not predictors. All four files must contain data, have a
fixed Arrow schema, UTC timestamps, unique ordered `(timestamp, resource_eic)`
keys, CRC32 Parquet page checksums, and the documented target/profile columns. A manifest is committed only
after the complete staged batch passes validation; publication failure restores
the previous batch. The exporter performs two sorted database scans inside one
shared repeatable-read, read-only transaction and therefore one PostgreSQL snapshot:
`ml.known_futures` supplies both
baseline files, and `ml.known_futures_smard` supplies both reduced-cohort files.
For each streamed chunk, the narrower `known_at_t` columns are projected locally;
the exporter first verifies against live view metadata that this is an
order-preserving, type- and nullability-compatible projection. It also requires
identical row counts and key bounds within each pair. The manifest and every
Parquet footer distinguish `source_relation`, the logical view contract represented
by that file (`ml.known_at_t`, `ml.known_futures`, `ml.known_at_t_smard`, or
`ml.known_futures_smard`), from `scan_relation`, the wider relation actually read.
This preserves exact provenance without repeating the two expensive database
sorts.

There are exactly two public training launchers:

```cmd
rem Native Windows: complete Logistic matrix.
src\model\train_logistic_regression.cmd
```

```bash
# Bash: complete LightGBM campaign.
bash src/model/train_lightgbm.sh

# Print the complete LightGBM plan without fitting models.
DRY_RUN=1 bash src/model/train_lightgbm.sh
```

Both launchers default to `SKIP_COMPLETED_MODELS=1`. Every requested durable
artifact is validated against the current input and run contract; valid cells
are skipped and only missing or invalid cells are trained. Set
`SKIP_COMPLETED_MODELS=0` explicitly only when the complete requested campaign
must be refitted.

The LightGBM launcher additionally defaults to
`LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS=0`. A complete existing fit is therefore
left untouched even when its optional derived calibration comparison predates
the current comparison contract. Set that flag to `1` only for a deliberate
comparison refresh; it schedules `--calibration-only` work and never refits the
underlying model.

The Logistic launcher runs all nine start targets, both information sets, all
four standard profiles, and both split strategies. It runs the default variant
for every profile and the downsampled variant only for `baseline`,
`paired_baseline`, and `smard`. Targets retain the `96_168h`-to-`0_1h` order.

The LightGBM launcher owns one fixed sequential campaign:

1. standard `known_at_t` matrix;
2. compact `known_at_t` calendar/history onset matrix;
3. full-population Optuna sensitivity for
   `known_at_t`/`baseline`/`time`;
4. matching downsampled Optuna sensitivity for the same cells;
5. standard `known_futures` matrix;
6. compact `known_futures` calendar/history onset matrix.

Each standard phase covers all four standard profiles and both splits, using
the default variant for all 18 start and active targets and the downsampled
variant for the nine start targets of `baseline`, `paired_baseline`, and
`smard`. No-Pegel remains default-only. Each compact phase contains
`calendar_history` on the full cohort and `paired_calendar_history` on the
complete-SMARD cohort, both splits, the nine start targets, and neither
downsampling nor Optuna. The phases write to `standard/known_at_t/`,
`benchmark/calendar_history/known_at_t/`, `optuna/full_population/`,
`optuna/downsampled/`,
`standard/known_futures/`, and
`benchmark/calendar_history/known_futures/` log roots. Cache-bounded step logs
are stored in the corresponding `known_at_t-lightgbm/` or
`known_futures-lightgbm/` child directory.

The auxiliary `calendar_history` profile reuses the full-baseline Parquet and
row cohort but projects exactly 18 predictors: `psr_type`, the current outage
state, holiday/weekend indicators, cyclic hour/day-of-week/day-of-year terms,
hours since the previous outage start and end with their observation flags,
and resource-specific 30-day/365-day start counts and active-state ratios. The
`paired_calendar_history` profile projects the same predictors from the
complete-SMARD Parquet, retains its `resource_group_id` split metadata, and
therefore shares rows and split groups with `paired_baseline` and `smard`.
Neither compact profile uses SMARD generation predictors. Their history windows
end at `t-1h`; resource identity, geography, capacity, age, weather, hydrology,
system, market, SMARD, and future-lead predictors are excluded. The compact
starter runs both profiles for `known_at_t` and `known_futures`, using default
LightGBM without Optuna or downsampling for all nine onset horizons under both
`time` and `resource_eic`. This produces 72 independently fitted auxiliary
cells, all of which enter the dedicated calendar/history evaluation matrix.

Each cache-bounded standard family phase preflights its complete matrix once per
information set, then processes one target at a time. The calendar/history and
each Optuna phase are separate orchestrator invocations and therefore perform
their own preflight. All profile, split, and applicable variant
consumers finish and their durable artifacts are revalidated before the exact
`<information-set>/<model-family>/<profile>/<split>/<target>/` cache roots are
removed. A failed subprocess aborts before that target's cleanup, leaving its
cache available for a resumed run. The launcher records that failure, continues
with the remaining independent targets and campaign phases, and returns a
non-zero status after the complete plan has been attempted. Per-target
subprocesses defer the canonical grid summary; the launcher publishes the
complete summary only after every target for that information set succeeds.
Split metadata, resource-partition sidecars, and shared Logistic statistics are
outside these deleted roots and remain reusable. `DRY_RUN=1` prints every
planned cleanup path without deleting it.

Only the Logistic wrapper accepts `MODEL_INFORMATION_SETS=known_at_t`,
`MODEL_INFORMATION_SETS=known_futures`, or the default ordered pair. Its
`MODEL_INFORMATION_SET_WORKERS=2` mode runs the two information sets
concurrently in isolated cache namespaces. The fixed LightGBM campaign always
runs its six phases in the documented order and overwrites caller attempts to
narrow `MODEL_INFORMATION_SETS`, `MODEL_TYPES`, `LIGHTGBM_TARGETS`, or the
family `RUN_*` flags. Each cache root must have only one writer.
The integrated model-root layout uses `outputs/model/cache` automatically. Set
`MODEL_CACHE_ROOT` only when the cache should live at a different explicit
path; on Windows, for example, use
`set MODEL_CACHE_ROOT=D:\bachelor_project_model\cache`.

#### Advanced direct orchestrator use

Model scripts read the exported Parquet handoff because the training host is not
expected to have database access. Environment parsing, planning, completion
checks, preflight, logging, and subprocess execution live in the internal
`model.training.orchestrator` module; the two public launchers project their
fixed family campaigns into it. Individual model CLIs remain available for
development workflows outside those campaigns. The module is not a third public
launcher: its environment variables configure direct
`python -m model.training.orchestrator` invocations only, while the public
wrappers deliberately overwrite their campaign-defining model, target, and
family flags. Its internal single-matrix mode retains this `known_at_t`
sequence:

1. all 18 LightGBM targets (nine starts and nine active-state windows) for the
   full baseline, paired baseline, and SMARD profile with `time` splitting;
2. the same three LightGBM grids with `resource_eic` splitting;
3. the nine-target active-state persistence baseline on the full and paired
   cohorts under both split strategies;
4. logistic regression for all nine start targets under both splits and all
   three profiles, starting with `96_168h`.

The LightGBM and persistence grids follow ascending horizon order; Logistic
uses descending order to make the longest horizon available first. This gives
198 model-target evaluations: 108 LightGBM fits, 36 persistence evaluations,
and 54 logistic-regression fits. Chronological splits use the calibrated 60/10/10/20
evaluation contract with a fixed purge. For resource-disjoint splits,
calibration and threshold selection receive the rounded nominal 10% group
counts. Testing receives the rounded nominal 20% count, except that it is raised
to eight once the nominal share reaches seven groups and nearest rounding still
falls below the eight-cluster inference minimum; fitting receives the remaining
target-eligible groups. Smaller cohorts retain the rounded nominal allocation
and can still fail the eight-cluster preflight. The final 35-group
paired-baseline/SMARD cohort therefore uses 19/4/4/8 groups for fitting,
calibration, threshold selection, and testing. Full-baseline files
treat each EIC as its own group; paired and SMARD files assign complete confirmed
SMARD-plant groups and then expand them back to EIC sets for the existing
training interfaces. Logistic early stopping uses an internal chronological
validation block for `time` and a deterministic, disjoint subset of the outer
training resource groups for `resource_eic`; both variants refit the selected
logistic configuration on the complete training partition. The two-stage
LightGBM Optuna workflow is deliberately restricted to `time`, because its
second validation set must be chronologically later than search validation.

Before the first fit, the launcher runs one batch-wide support preflight
over every enabled profile, split strategy, target, and partition. Train,
calibration, threshold selection, and test must each contain at least 20
positive and 20 negative rows; exactly 20 is valid. When logistic early stopping
is enabled, its inner fit and validation partitions must satisfy the same
contract. Every target-specific test population must additionally contain at
least eight distinct `resource_group_id` clusters for the paired multiplier
intervals. Full-baseline Parquets without that column use `resource_eic` as the
cluster ID. Both class and cluster counts use only target-eligible rows, so
start targets are counted in their actual risk set,
`unplanned_outage == 0`. Target eligibility therefore precedes group enumeration
and allocation; the assignment itself does not inspect class values. The
preflight verifies that the resulting test partition has at least eight eligible
groups for each target. Time-split targets are counted together in one narrow
Parquet pass per physical input; resource-split counts and groups are aggregated from the
source-signature-bound split metadata without changing the deterministic
assignment. The gate collects all deficient combinations before exiting and
writes their profile, split, target, partition, actual/required class counts,
and actual/required test-cluster counts to
`outputs/model/training_logs/<run_id>/model_matrix_preflight.json`.
Consequently, a later sparse target cannot fail only after earlier expensive
fits have completed. Direct LightGBM, logistic-regression, and current-state
grid CLIs run the same complete gate before entering their target loop. The
batch launcher marks its child commands only after the global matrix gate has
passed, avoiding duplicate Parquet scans while preserving the standalone-CLI
contract.

For selected development subsets, prefer the explicit family CLIs and their
`--help` contracts rather than relying on internal orchestrator environment
variables. Compare paired baseline with SMARD to isolate the association of the
10 additional predictors on the same resource-hour cohort. Compare full
baseline with paired baseline to describe cohort restriction; a direct
full-baseline/SMARD comparison conflates cohort and predictor-set differences.

The optional `no_pegel_baseline` profile is an additive LightGBM and Logistic
sensitivity analysis. It reads the same baseline Parquet, retains the same
cohort and split assignments, and removes the direct water-level predictors,
the nearest-station identifier, and the station distance only at feature
selection time. The `known_futures` variant also removes all future Pegel
aggregates and lead columns. The standard LightGBM launcher runs this profile
for both information sets, both split strategies, and all 18 targets (72 fits);
the Logistic launcher runs all nine start targets under the same information
sets and splits (36 fits). Both are default-only. Use the standard launcher
for the complete campaign. For a focused No-Pegel run, invoke the two family
CLIs explicitly:

```bash
for information_set in known_at_t known_futures; do
  for split in time resource_eic; do
    python -m model.training.lightgbm_cli \
      --information-set "${information_set}" \
      --model-type no_pegel_baseline --split-strategy "${split}" \
      --target-group all
    python -m model.training.logistic_regression_cli \
      --information-set "${information_set}" \
      --model-type no_pegel_baseline --split-strategy "${split}" \
      --target-group start
  done
done
```

The original `baseline`, `paired_baseline`, and `smard` profile tuple and
the published Parquet manifest remain unchanged. Model artifacts must match one
of the exact readable family versions documented below; every other bundle
requires retraining. New training always writes the current family version.

The matrix preflight (or the first standalone `resource_eic` run) for each Parquet
creates a source-signature-bound
`*.resource_partitions.*.json` sidecar beside the exported model Parquet. It stores
the deterministic train, calibration, threshold, and test group assignments,
the resource-to-group mapping, and their expanded EIC sets, and is reused by
later model families for the same Parquet and target. Paired baseline and SMARD
share the same file and therefore the same source signature, resources, and
`resource_group_id` mapping. Logistic sufficient statistics are stored once per
physical Parquet namespace below
`outputs/model/cache/shared_statistics/logistic_regression/<dataset>-<path-digest>/`.
Entries remain keyed by the exact target, sampling contract, and leakage-free
fitting split;
paired baseline and SMARD fit the common SMARD superset once for an identical
entry and derive their separate fitted feature contracts from it. LightGBM uses
two run-independent target caches. `dataset/` contains the native binary,
preprocessor, target array, and bounded feature sample, keyed by the exact
source, row selection, feature order, preprocessing state, LightGBM version,
and binning parameters. `tuning/` contains separate Optuna training,
search-validation, and confirmation-validation frames, keyed additionally by
their independent row caps, sampling strategy, and inner split contract.
Calibration, threshold selection, and final test prediction are
processed together in one projected Parquet pass.
Model caches default to the dedicated `outputs/model/cache` root. Set
`MODEL_CACHE_ROOT` to override that location; the configured directory contains
isolated `<information_set>/<model_family>/...` trees and the dataset-level
`shared_statistics/...` namespaces. Durable run artifacts remain under
`outputs/model/<information_set>/runs/`.

Current model bundles remain valid when an input Parquet is relocated, copied,
or restored with byte-identical content. The input signature is the complete
SHA-256 hash of the file bytes; it contains no path, size, modification time, or
other filesystem metadata. The bundle and its manifest-bound predictions must
agree on that exact content hash. Hashing streams the complete file in bounded
chunks. Any byte-level content change therefore invalidates the artifact and
requires retraining.

Every calibrated binary LightGBM fit and every logistic fit automatically
writes two decision evaluations from the exact same calibrated test
probabilities. The primary `analysis/` directory uses the threshold selected on
the dedicated threshold block; the
fixed `0.5` control is stored inside the same fit at
`evaluations/threshold_0_5/`. Logical comparison labels still retain their fit
identity (`default -> threshold_0_5`, `optuna -> optuna_threshold_0_5`,
`downsampled -> downsampled_threshold_0_5`, and `downsampled_optuna ->
downsampled_optuna_threshold_0_5`), but they are not separate trained runs. The
control directory carries its own metrics, reports, `threshold_control.json`,
and calibration provenance. For calibrated LightGBM and logistic launcher runs,
`SKIP_COMPLETED_MODELS=1` considers a fit complete only when both evaluations
and the applied calibration metadata exist. If the calibration block contains
too few positive or negative cases for probability
calibration, the matrix preflight fails before training instead of silently
evaluating raw probabilities or aborting after earlier fits.

Calibrated LightGBM fits additionally write a `calibrations/` family directly
inside the fitted run. Its `isotonic/` and `sigmoid/` children fit both methods
on the same raw calibration scores and select a separate MCC threshold for each
method on the same threshold block. Shared `calibration_metrics.csv`,
`calibration_metrics.json`, `calibration_curve_points.csv`, and
`calibration_curves.png` files compare Brier score, log loss, expected
calibration error, and calibration curves on the unchanged final test block;
`calibrators.joblib` stores both fitted calibrators and thresholds. Each method
directory contains its own `probability_calibration.json` and
`threshold_selection.json`. The comparison is an exploratory sensitivity
analysis: the final test results must not be used to choose a production
calibration method. These derived files have their own
`calibrations/calibration_comparison.json` completion marker and do not modify
the primary model bundle, the published isotonic `analysis/`, or the
generation-bound `run_manifest.json`.
ROC AUC and average precision use the raw model scores as the primary ranking
metrics; their calibrated counterparts are retained under explicit names.
Probability-quality and hard-decision metrics use calibrated scores.
The launcher and direct LightGBM CLIs use bounded Parquet batches; set
`LIGHTGBM_CHUNK_ROWS` or pass `--chunk-rows` to override the batch size.
Optuna and downsampled diagnostics are explicit sensitivity workflows and are
not part of the default single-information-set launcher matrix. The Python
launcher keeps their identities separate: `LIGHTGBM_OPTUNA=1` with
`LIGHTGBM_DOWNSAMPLED=0` writes `optuna`; `LIGHTGBM_DOWNSAMPLED=1` alone writes
`downsampled`; enabling both writes `downsampled_optuna`. Logistic regression
uses `LOGISTIC_DOWNSAMPLED=1` for its `downsampled` variant. Numeric Optuna
controls are owned by `LightGBMOptunaSettings` and `DEFAULT_OPTUNA_SETTINGS` in
`src/model/training/orchestrator.py`; the launcher projects those settings into
the model subprocess command. The optional
`lightgbm_both_then_downsampled_start_then_logistic_all` sequence completes the
fixed and downsampled LightGBM grids for `known_at_t` before starting either
LightGBM grid for `known_futures`. It then completes the fixed and downsampled
Logistic grids in the same information-set order.
Downsampling is training-only: every run starts from the original exported model Parquet, and
the calibration, threshold-selection, and test partitions retain their
original class distribution. The streaming model data layer applies the
deterministic 1:9 case-control selection while it reads the training partition;
it does not create a separate downsampled source file. LightGBM may create or
reuse target-specific data below
`cache/<information_set>/lightgbm/<profile>/<split>/<target>/dataset/`.
Default, downsampled, and Optuna fits share that directory, while distinct
selection contracts still produce distinct hashed entries. Optuna samples live
below the sibling `tuning/<contract-hash>/` directory. No raw SQL filter is
accepted by the model export command. Downsampled model artifacts use the
human-readable `downsampled` run variant. Optuna on the natural training
distribution uses `optuna`; runs that combine downsampling and Optuna use
`downsampled_optuna`.
The two-stage Optuna selection workflow is time-split only. The
[chronological partitioning figure](modelling/optuna_training/chronological_data_partitioning.svg)
shows where each data set begins and ends, while the
[selection and refit figure](modelling/optuna_training/two_stage_selection_and_refit.svg)
shows what each set does and what reaches the final model. Both figures depict
the natural-prevalence and sampled arms: they share the time boundaries and
later evaluation blocks but use the distinct fitting populations described
below.
The full-population arm selects at most 160,000 rows directly from the complete
eligible inner training window, retaining the natural class distribution in
expectation. The
downsampled arm first derives the 1:9 case-control pool and only then applies
the same independent training cap. All positive rows are retained when that
pool fits below the cap; if the cap binds, both classes are sampled
proportionally so the 1:9 ratio is preserved. Selected negative rows are
allocated over the joint strata UTC calendar year-quarter x
`resource_group_id`; `resource_eic` is used only when the group column is absent
from the Parquet schema. Integer quotas use deterministic largest-remainder
allocation with seeded tie-breaking and without minimum quotas. Rare strata can
therefore receive zero rows, which is logged; the policy does not promise that
every period or resource group is represented.

The nominal inner holdout remains 48--60% of the chronological timeline. Its
first 25% in time is the search-validation window, starting at 48% and ending
168 hours before the 51% confirmation boundary. A target-independent reservoir
selects at most 100,000 rows from that earlier window and retains the natural
class distribution in expectation. The later confirmation window starts at 51%
and ends 168 hours before the 60% calibration boundary. Its default row limit is
zero, meaning that the complete eligible later window is retained with its
natural class distribution. A further 168-hour purge separates the inner
training window from search validation.

The 100 Optuna trials use only the search-validation sample for
average-precision early stopping and their average-precision search objective.
The five best completed search trials are then
retrained on the identical bounded trial-training sample with each trial's
fixed search-derived `max_iter`. Confirmation scores are computed on the later
block without further early stopping or threshold reselection, and the confirmed
winner supplies the parameters and fixed iteration count for the final fit. The
final LightGBM fit rereads the complete outer fitting interval through 60%
minus the calibration purge and has no Optuna row cap. The full-population arm
uses every eligible fitting row; the downsampled arm applies the ordinary
global unstratified 1:9 sampler. Neither merely consumes rows left over from
tuning. Calibration, threshold selection, and final testing retain their
separate natural-distribution blocks. The versioned tuning sampling and
selection contracts embedded in the cache and `optuna_best_params.json`
invalidate older cached frames and completed runs after this policy change.
The two public launchers validate and skip complete model runs by default
(`SKIP_COMPLETED_MODELS=1`).
New model artifacts use LightGBM version 6, logistic regression version 11, and
current-state persistence version 4. At the model-serialization layer, the
retained reader also recognizes exactly LightGBM version 5 and logistic
regression version 10. Current writes and ordinary current-only validation use
the version-5 data contract with a complete SHA-256 input-content hash. A
narrow manifest-bound retained reader may additionally consume an immutable,
run-manifest-bound version-4 bundle together with its matching Prediction-v1
table. It first validates each original serialized full-file SHA-256, the exact
legacy signature schemas, the original 40-character input-contract digest, and
the current input file's relocatable size/edge identity; it never rewrites the
retained artifacts. Unknown or mixed v1/v5 and v2/v4 pairs remain stale. For
otherwise current retained bundles, the original preprocessing
digest is validated before the old `medians` state is normalized in memory to
`numeric_fill_values`; neither the bundle nor its manifest is rewritten. All
new training and cache writes use only `numeric_fill_values`, and the
training-cache contract is version 7.
Bundle, data, cache, and split-plan schema versions remain exact; no other
historical model version or generic fallback is accepted.
Final Joblib bundles are staged beside their destinations and atomically
replaced. Each LightGBM bundle is the commit pointer for an immutable,
generation-named native booster and validates that booster's path and content
signature, so readers cannot observe a bundle paired with another generation.
If a complete run directory is relocated between hosts, a reader may resolve
the booster only to the same generation-named file immediately beside the
manifest-bound bundle. The relocation is accepted only when the complete
SHA-256 content hash matches exactly. File size, modification time, and absolute
path are not part of that signature. A different generation name, directory
layout, or content hash remains a hard validation failure; relocation does not
rewrite, upgrade, or otherwise modify the model.
After the bundle is committed, every run publishes the version-2
`run_manifest.json` as its last atomic commit marker. The marker gives the run generation a new ID and
binds the exact model bundle, test predictions, JSON/CSV metrics, and required
family-specific analysis and fixed-threshold artifacts by relative path, byte
size, and full-file SHA-256. Its context also fixes the model family, profile,
target, split, fit variant, information set, and the model-data batch ID plus
`manifest.json` SHA-256. An
interrupted rerun therefore invalidates the previous marker as soon as a bound
artifact changes; only the final atomic marker replacement makes the new
generation resumable or auditable.
After a model or data contract change that alters model semantics, re-export the
Parquets where required, clear obsolete caches, and retrain.
With `SKIP_COMPLETED_MODELS=1`, the launcher skips a run only when its expected
files are non-empty, both calibration files state `applied=true`, and the model
bundle matches an explicitly readable family version plus the version-5 data
contract, input-content hash, target, split strategy, information set, model
profile, preprocessor, and serialized full-run split plan. This permits exactly
LightGBM versions 5 and 6, logistic-regression versions 10 and 11, and
persistence version 4 under the validation and in-memory normalization rules
above. Recorded Python and
modelling-package versions remain provenance and are reported by audits, but a
runtime-version difference alone does not invalidate an otherwise valid
artifact. The run-generation marker must also
bind the exact current artifacts and official input-batch ID. Its recorded
model-data manifest SHA-256 remains provenance, while the current manifest and
selected Parquet are validated against the official data contract before a run
is resumed. A manifest SHA-256 difference alone does not invalidate a run with
the same validated batch ID. Smoke-limited, train-limited, sampled, partially
overwritten, or mixed-generation outputs are never skipped.
The downsampled sensitivity variant is the explicit exception to the unsampled
condition: it remains unlimited and official-batch-bound, but its bundle must
declare exactly the deterministic `case_control_1_to_9` training strategy. When
only part of a target grid needs resuming, the launcher rebuilds the derived
grid summary from the canonical per-run metrics of the complete requested target
list, so a partial subprocess cannot leave a truncated or stale summary.
When `LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS=1` and a current LightGBM fit is
complete but its calibration comparison is missing, resume schedules a
`--calibration-only` evaluation instead of sending that target through model
fitting again. This reads the validated bundle's stored input signature and
serialized split plan, regenerates raw calibration, threshold, and test
predictions in one projected Parquet pass, and leaves every primary run artifact
byte-for-byte unchanged. The public LightGBM launcher keeps this refresh disabled
by default so an ordinary resume trains only missing or invalid model cells.
Keep `SKIP_COMPLETED_MODELS=0` for a fresh final matrix run.
Durable model outputs use the normalized layout
`outputs/model/<information_set>/runs/<family>/<profile>/<split>/<target_slug>/<fit_variant>/`.
The `baseline` profile and `time` split are explicit rather than hidden in a
flattened model name. Every run folder represents exactly one fit and contains
`model/` for serialized bundles, `analysis/` for its primary evaluation, and the
final `run_manifest.json`. When a fit has evaluation-only controls, its
`evaluations/` directory is created lazily; persistence and explicitly
uncalibrated runs do not receive an empty placeholder. Calibrated LightGBM runs
also contain `calibrations/{isotonic,sigmoid}/` as a method-family dimension;
the shared booster and primary evaluation are not duplicated below it. Target
folder names shorten outage target columns to match
the scorer-view labels, for example `unplanned_outage_active_next_0_1h` becomes
`outage_active_next_0_1h`; the original target column is still written to
metrics and model metadata for traceability. Standard fit variants are `default`,
`optuna`, `downsampled`, and `downsampled_optuna`; the explicit uncalibrated
LightGBM diagnostic uses `no_calibration_70_10_20_threshold`. That identity is
selected automatically by `--disable-probability-calibration`, is limited to
the chronological `time` split, and cannot be combined with downsampling or
Optuna. Target-grid metrics use the
separate normalized summary tree
`outputs/model/<information_set>/summaries/target_grid/<family>/<profile>/<split>/<fit_variant>/`
and therefore never masquerade as fitted runs. Every family writes the shared
`grid_metrics.csv`, `grid_metrics.json`, and `grid_metadata.json` contract there.
SHAP plot output is limited to the global mean-absolute bar chart and, for a
binary target, the positive-class beeswarm plot. The beeswarm displays at most
20 predictors, colours numerical predictors by their observed value, and shows
unordered categorical predictors in neutral grey. Explanations use
tree-path-dependent TreeSHAP on the raw-margin scale; CSV, JSON, and warning
text diagnostics remain in the same `analysis/shap/` folder.

Regenerate the publication-facing 0--1-hour positive-class beeswarm with:

```powershell
python -m model.analyze_ml_models.generate_shap_reliance_figure
```

The generator reloads the current run-bound model bundle, reconstructs the
deterministic class-stratified test reservoir, and requires its reproduced
mean-absolute SHAP values to match the archived diagnostic before writing the
PNG and JSON provenance sidecar under `outputs/thesis_figures/`. It refuses to
write into the immutable model-output archive.

Non-SHAP model analysis plots are limited to the scorer-view confusion matrix,
precision-recall curves, calibration curves, and probability distributions;
curve-point CSVs, reports, metrics, and other JSON/CSV diagnostics remain
available for traceability.
LightGBM and logistic training default to streaming Parquet backends. Logistic
regression uses an incremental log-loss `SGDClassifier` backend with explicit
L1, L2, or elastic-net regularization. By default it selects up to 20 epochs
with early stopping inside the outer fitting block, then refits a fresh model
on that complete block for the selected number of epochs. Chronological splits
use 10% for isotonic probability calibration, the following 10% for decision-
threshold selection by Matthews correlation coefficient, and the final 20% for
test evaluation; resource splits use the discrete group allocation described
above. The selected and fixed `0.5` decision rules are
both evaluated on that same final block after calibration. Configure launcher
runs with `LOGISTIC_MAX_EPOCHS`, `LOGISTIC_MIN_EPOCHS`,
`LOGISTIC_EARLY_STOPPING_PATIENCE`, `LOGISTIC_EARLY_STOPPING_MIN_DELTA`,
`LOGISTIC_PENALTY`, `LOGISTIC_ALPHA`, and `LOGISTIC_L1_RATIO`; set
`LOGISTIC_EARLY_STOPPING=0` to fit exactly the maximum epoch count. Each run
writes `early_stopping.json`, `early_stopping.csv`,
`probability_calibration.json`, and `threshold_selection.json` alongside the
standard analysis artifacts. Shared streaming Parquet helpers live in
the focused modules under `src/model/data_io/streaming/`.
Stable model-data APIs are exported from `model.data_io` and
`model.data_io.streaming`. Metrics, calibration, threshold selection, and
per-run reporting are owned by `model.evaluation`; `model.analyze_ml_models`
contains only post-training comparison and feature-importance entry points.

```python
from model.data_io import DEFAULT_INFORMATION_SET, FeaturePreprocessor
from model.data_io.streaming import infer_model_streaming_split_plan
from model.evaluation import normalize_probabilities
from model.training import train_lightgbm_model, train_logistic_model
```

The source remains a chronologically ordered Parquet file and is never loaded
completely into memory. Projected Arrow batches and row groups keep peak Python
memory bounded. The first split lookup creates a small,
source-signature-bound `*.parquet.split_metadata.*.json` sidecar with distinct
timestamps and resource identifiers for all target columns present in the
export. It also records the explicit resource-group mapping when present and
otherwise records each EIC as its own group. Later targets and reruns reuse that
index. Because the model export is
chronologically ordered, bounded train and validation readers skip row groups
outside their timestamp bounds and stop after crossing the upper boundary.

Logistic regression uses vectorized training-split means for numeric imputation;
the former per-value P² median pass is not part of the current Logistic contract.
Every numeric feature with missing values in its fitting block receives an
explicit, unscaled missing indicator, and configured categorical features retain
their explicit missing dummies. Scaling parameters are calculated after mean
imputation from the same leakage-free fitting rows. Separate inner-selection and
full-fit preprocessors therefore never consume calibration, threshold, or test
rows. Their reusable metadata lives in the dataset-level shared-statistics cache
described above. Dense one-hot train arrays and internal validation arrays remain
model- and split-specific below the target cache because their row selection and
feature matrices are not interchangeable. The external cache root keeps these
multi-gigabyte temporary arrays away from the synchronized repository filesystem.
Existing local caches are not moved or removed automatically.
The arrays are Float32/Int32 disk-backed files: they are written in chunks and
each SGD epoch reads them in bounded batches, so neither the complete source
data nor the complete feature matrix must fit in RAM. Calibration, threshold
selection, and final test evaluation share one projected source-Parquet pass. The pass retains
the identifiers, targets, raw and calibrated probabilities needed for the atomic
row-level prediction artefact, plus a bounded SHAP sample; the complete feature
matrix is not retained in memory.

LightGBM defaults to `device_type="gpu"`, the OpenCL backend included in the
pinned official Linux wheel, and automatically retries with CPU when GPU fitting
fails. Set `LIGHTGBM_DEVICE_TYPE=cpu|gpu|cuda` for `train_lightgbm.sh`
when another backend is required; `cuda` requires a separate CUDA-enabled
LightGBM build. GPU fits are serialized across launcher and direct-CLI processes
with an operating-system file lock, preventing concurrent LightGBM jobs from
contending for one accelerator. Set `LIGHTGBM_GPU_LOCK_PATH` to distinct paths
only when separate physical GPUs should be used concurrently. Fallback messages
include the original exception type and message so OpenCL, ROCm, and build errors
remain diagnosable. It also defaults to native categorical handling and bounded
histogram bins to keep memory usage manageable. If the OpenCL histogram produces
an invalid empty split in single precision, native training retries on the GPU
with double-precision accumulation before falling back to CPU.
LightGBM pre-scans the projected Parquet training partition for row counts and
bounded categorical levels. A Parquet-backed `lightgbm.Sequence` builds the
native binned dataset in bounded batches and atomically persists a `.bin` cache;
numeric NaNs remain native, so this pass does not fit unused numeric imputation or
scaling statistics. No intermediate CSV is written. The cache is reused only when the complete
source, split, selection, preprocessing, feature-order, LightGBM-version, and
dataset-parameter contract matches. Run-specific weights are not persisted in
the binary and therefore do not fragment otherwise identical dataset caches;
labels and weights are set explicitly when the binary is loaded. Cache artifact
signatures contain only complete SHA-256 hashes of the file bytes, so a
byte-identical relocation does not invalidate the entry. Calibration, threshold selection,
and test prediction share one projected source pass, while a small deterministic
training reservoir supports SHAP explanations. LightGBM uses chronological
60/10/10/20 boundaries: 60% for Optuna/base fitting, 10% for probability
calibration, 10% for threshold selection, and the final 20% for one-time test
evaluation. Resource-based splits use the discrete group-count rule described
above.
These outer boundaries and their purge windows are summarized in the
[generic model-split timeline](modelling/model_split_timeline.svg). The timeline
directly specifies every non-Optuna chronological run. Time-based Optuna runs
follow the same outer contract and subdivide only the outer fitting interval for
search and confirmation.
Chronological boundaries use the same fixed 168h purge for every model and target;
resource-disjoint splits do not require a temporal purge. Both decision
variants consume the same isotonic-calibrated probabilities. When the time-only
Optuna workflow is enabled, its deterministic training, search-validation, and
confirmation-validation frames are persisted as Parquet and reused only for an
exact tuning and selection contract. The default is 100 trials with a seeded,
grouped multivariate TPE
sampler, 20 startup trials, the documented reference configuration enqueued as
the first candidate, and validation-average-precision early stopping with a
patience of 100 rounds. Average precision is the fixed Search and Confirmation
objective and is not exposed as a configurable training option. The study
maximizes unweighted validation average precision, while every
candidate fit applies its sampled class-balance strength; a strength of zero is
the explicit unweighted candidate in that search dimension. Decision thresholds
are not taken from either Optuna validation block: MCC selects them on the
dedicated threshold partition after the final fit. Confirmation likewise never
reselects a threshold. A fixed tuning sample that contains fewer than two
observed classes produces one pruned trial and a documented reference-parameter
fallback, so a rare target does not abort the remaining model batch.
Chronological studies use the fixed internal holdout interval from 48% to 60%
of the timeline. Search validation occupies the first quarter of that interval
and confirmation the later three quarters, with the standard purge at every
boundary. The two-stage confirmation contract is not available for
resource-based Optuna runs. The CLI
exposes `--optuna-trials`, `--optuna-timeout`,
`--optuna-early-stopping-rounds`, `--optuna-training-rows`,
`--optuna-search-validation-rows`, `--optuna-confirmation-validation-rows`,
`--optuna-confirmation-top-k`, and
`--optuna-sampling-strategy`; specifying `--optuna-trials` also enables tuning.
`--threshold-tuning-rows` independently caps the non-Optuna decision-threshold
selection sample; use `0` for all eligible rows.
For example:

```powershell
python -m model.training.lightgbm_cli --target new_unplanned_outage_start_next_0_1h --optuna-trials 150 --optuna-timeout 7200
```

To backfill the isotonic/sigmoid comparison for one or two already-complete
downsampled runs without repeating LightGBM fitting, use the same canonical run
selectors and add `--calibration-only`:

```powershell
python -m model.training.lightgbm_cli --calibration-only --target new_unplanned_outage_start_next_0_1h --information-set known_at_t --model-type paired_baseline --input-parquet outputs/model/data_io/known_at_t_smard.parquet --split-strategy time --downsampled

python -m model.training.lightgbm_cli --calibration-only --grid-targets new_unplanned_outage_start_next_0_1h new_unplanned_outage_start_next_1_2h --information-set known_at_t --model-type paired_baseline --input-parquet outputs/model/data_io/known_at_t_smard.parquet --split-strategy time --downsampled
```

The command validates each current model bundle and its original input
signature, deserializes the stored split plan, and performs one held-out scoring
pass per target. It never enters preprocessing fit, native-dataset construction,
Optuna, or LightGBM training. `--calibration-only` deliberately rejects smoke
tests and the `no_calibration_70_10_20_threshold` variant because those fits do
not expose an untouched calibration block. Both fresh and calibration-only
runs write the method folders below the canonical `calibrations/` directory.

The versioned Optuna search space is defined as follows:

| Effective parameter | Search and transformation |
| --- | --- |
| Boosting rounds | Integer-log from 200 to 2,000; the best early-stopped iteration is used for the final full-training fit. |
| Learning rate | Float-log from 0.005 to 0.10. |
| Maximum depth | Integer step size 1 from 3 to 12. |
| Maximum leaves | Logarithmic transform from 8 to `min(256, 2**max_depth)`, so no trial requests more leaves than its depth can represent. |
| Minimum rows per leaf | Integer-log from 5 to 1,000. |
| Minimum split gain | Categorical zero/positive hurdle; positive values are float-log from `1e-4` to 20. |
| Row and feature fractions | Linear float step size 0.05 over 0.60--1.00 and 0.50--1.00, respectively. Row sampling is activated with `bagging_freq=1` whenever the fraction is below one. |
| L1 and L2 penalties | Separate categorical zero/positive hurdles; positive values are float-log over `1e-6`--10 and `1e-3`--500. |
| Class-balance strength | Binary-only linear float step size 0.05 from 0 to 1. |
| Positive-weight multiplier | Fixed at the caller-provided value rather than tuned jointly with class-balance strength, because both otherwise control the same effective positive/negative weight ratio. |

`max_bin=63`, the device backend, and native categorical feature handling remain
fixed configuration rather than search dimensions. For a downsampled Optuna
run, the 1:9 case-control policy is applied only to the internal tuning-training
rows, matching the final fit; search and confirmation validation retain their
natural class distributions. `optuna_best_params.json` distinguishes the best
search trial from the independently confirmed winner and records the effective
parameters used for final refitting, the raw Optuna parameters and
distributions, the complete search space description, sampler settings, all
three row counts, exact time boundaries, and early-stopping patience. The
companion confirmation table records the search and confirmation scores of each
Top-K candidate.
The selected threshold is reused for reports and scorer views in the primary
`analysis/` directory. Each fitted run atomically writes Zstandard-compressed
`analysis/test_predictions.parquet` with resource, split-group ID, timestamp,
target, raw score, calibrated score, selected decision, and versioned run
context. The realised SHAP sample class counts are written to
`analysis/shap/shap_sample_composition.json`. The SHAP status metadata also
records the explained class, perturbation convention, model-output scale, and
beeswarm display limit.
Per-target disk-backed streaming caches are retained and reused when their
cache key still matches. Removing a `dataset/` entry forces native dataset
reconstruction; removing a `tuning/` entry forces Optuna frame resampling;
remove them manually when disk space or a forced rebuild requires it. Model
analysis writes the model name and target column into `metrics.json` and
`metrics.csv`; the scorer-view
confusion-matrix image uses a combined one-line model and target label so
target-specific outputs remain traceable. Downsampled and Optuna-tuned runs
append the run variants in one parenthesized suffix, for example
`(Downsampled, Optuna)`.
Training logs remain under `outputs/model/training_logs/`.

### Model evaluation and thesis artifacts

Run the strict current-contract central model comparison after the complete training
matrix has finished:

```bash
python -m model.analyze_ml_models.evaluate_model_matrix
```

To reproduce the retained manifest-bound v1/v4 result generation, enable the
exception explicitly:

```bash
python -m model.analyze_ml_models.evaluate_model_matrix --allow-historical-runtime-versions
```

This mode still performs the complete row-level, model-bundle, run-generation,
paired-population, and model-data checks. Its final audit sidecar records the
exact mode `strict_retained_prediction_v1_model_data_v4`; it is not a generic
fallback and does not change any writer contract.

While training is still in progress, an explicitly provisional comparison can
be produced from the complete, fully validated runs available at that moment:

```bash
python -m model.analyze_ml_models.evaluate_model_matrix --allow-incomplete
```

The positive-class support of an extended downsampled LightGBM diagnostic grid
has a separate central figure. It contains one panel each for outage-start and
outage-active targets, uses the nine forecast horizons on the x-axis, and shows
chronological and resource-disjoint test counts as separate bars. Unlike the
official appendix matrix, this optional diagnostic additionally requires
downsampled outage-active fits. The default command reads the `baseline`
profile and fails closed until all 36 target/split cells are present:

```bash
python -m model.analyze_ml_models.plot_test_positive_counts
```

While the sensitivity fits are still running, write an explicitly provisional
version instead:

```bash
python -m model.analyze_ml_models.plot_test_positive_counts --allow-incomplete
```

Final outputs are written below
`outputs/model/<information_set>/summaries/test_positive_counts/lightgbm/<profile>/<variant>/`;
previews use the separate `test_positive_counts_provisional` summary tree. Each
directory contains the central PNG/PDF pair, its exact plot-data CSV, and JSON
completeness metadata. The CSV records the source `metrics.json` path and
SHA-256 for every included cell. Use `--model-profile` to select a different
cohort and `--run-variant downsampled_optuna` for the tuned sensitivity variant.
These are natural test-distribution counts: the 1:9 downsampling policy changes
only the training partition and never the calibration, threshold-selection, or
test partitions. This plot reader also accepts Prediction-v1 only when the
complete version-2 run manifest has already validated that exact Parquet by
full SHA-256; there is no inference fallback or user-facing compatibility flag.

The provisional command writes to
`outputs/model/<information_set>/summaries/model_comparison_provisional/`, so it
cannot replace the final comparison. It always audits the 150-cell scientific
core plus every present run in the 252-cell default allowlist, uses only rows
with `status=complete` for metric tables and figures, and records the included
run count in `provisional_comparison_status.json`. Paired confidence
intervals are omitted until the strict 150/150 matrix is complete. To keep a
preview portable across training and analysis hosts, `--model-data-dir PATH`
can point to a relocated copy of the same manifest-bound four-file batch. The
preview validates every committed run-generation artifact by full SHA-256 and
cross-checks the committed JSON and CSV metric files. It does not load the
row-level prediction tables, recompute AP or MCC, deserialize model bundles, or
claim runtime-level model compatibility; the status JSON records these limits.

Before reading model outputs, the command revalidates the complete four-file
Parquet batch, all pair invariants, and the three profile mappings. It records
the shared batch ID and full `manifest.json` SHA-256 in every audit and result
table. The command then fails closed unless exactly 150 full, current default
core runs pass the run-generation, bundle, live profile-Parquet signature,
calibration, threshold, metrics, and row-level prediction contracts: 108
LightGBM cells, 36 current-state persistence cells, and 6 logistic cells across
the full baseline, paired baseline, and SMARD profiles and both split
strategies. The other 102 documented default launcher runs are allowlisted:
when present, they are audited and included in the metric exports, but their
absence does not change the 150-run comparison requirement. An invalid present
allowlisted run still fails the strict audit. Smoke-limited, sampled, missing,
stale, mixed-generation, mixed-export, or unknown default artifacts outside the
matrix and the auxiliary allowlist still fail closed.

The only inventory-only exception is the exact set of 18 archived
`known_at_t/lightgbm/no_identity_baseline` default onset-prediction paths from
the predecessor batch (nine horizons under each split strategy). These files
may remain in the immutable runs archive, but they are not current run specs,
are not audited, and never enter metrics, appendix tables, or figures. No-EIC
paths under `known_futures`, active targets, or any non-default variant remain
unexpected and therefore fail closed.

Raw average precision is the primary imbalance-sensitive ranking metric, with
target prevalence as its no-skill reference; raw ROC-AUC remains a secondary
ranking metric. MCC reports the threshold-dependent performance of the final
decision rule selected on the dedicated threshold block. It is not interpreted
as a substitute for ranking performance, positive-class precision, or recall.
The horizon-wise matrix retains raw ranking metrics, MCC, and target prevalence;
the target-run metrics additionally retain positive-class precision, recall,
and the selected threshold. Results are not averaged across target horizons.
The analysis preregisters 98 same-population
contrasts (SMARD versus paired baseline, LightGBM versus logistic regression,
and LightGBM versus persistence). Every contrast requires identical
`(resource_eic, timestamp)` keys, targets, and `resource_group_id` values. It
does not pair time against resource splits or the full against the paired
cohort. Cluster-sensitivity intervals use paired influence differences and a
deterministic cluster-multiplier distribution over `resource_group_id`. Raw AP
and ROC-AUC use the stored raw scores; selected-threshold MCC uses the stored
binary decisions. Each run's validation-selected threshold and fitted
calibrator remain fixed, with no test-set threshold reselection. The intervals
are conditional on the fixed fitted models, calibrators, decision rules, and
observed test clusters.

Outputs are written below
`outputs/model/<information_set>/summaries/model_comparison/`:
the complete matrix audit (CSV and JSON), horizon-level raw metrics, a
completeness summary, the paired-comparison audit, paired interval data, and
PNG/PDF figures for the raw-metric matrices, paired deltas, and four
target-and-metric-specific diagnostics: separate outage-start and outage-active
figures for MCC and for raw average precision. MCC and raw average precision
are never mixed in the same figure. Every figure shows both split strategies;
the raw-average-precision figures additionally show prevalence as the no-skill
reference. Both outage-active figures include the full- and paired-cohort
current-state persistence baselines; no persistence line is defined for the
outage-start risk set. A failed audit removes prior success outputs so stale
results cannot be mistaken for a valid comparison.

Generate the provenance-bound result figures used by the thesis only after the
central comparison above has completed successfully:

```bash
python -m model.analyze_ml_models.generate_thesis_result_figures
```

The default `known_at_t` suite writes PNG and vector PDF versions of the
test-sample/prevalence overview, the nine-horizon outage-start AP and MCC
comparisons, LightGBM-minus-persistence outage-active raw-AP/MCC/F1 deltas,
SMARD-minus-paired-baseline deltas for both targets,
no-Pegel-baseline-minus-full-baseline deltas
for both targets, and the baseline/time downsampled-Optuna-minus-default
sensitivity. Each delta panel reports raw AP, the calibrated two-class Brier
sum, and MCC with an explicit zero reference. The no-Pegel comparisons require
equal SHA-256 digests of the strictly audited, sorted
`(resource_eic, timestamp, resource_group_id, target)` test populations. The
Optuna sensitivity is restricted to the exact two manifest-bound LightGBM
generations. Their complete manifest hashes are checked, JSON and CSV metrics
are cross-validated, and prediction rows must match in bounded-memory streaming
order on `(resource_eic, timestamp, target)`. AP is computed from raw scores.
In the final suite, the persistence and SMARD raw-AP and selected-threshold MCC
rows reuse the strict paired 95% cluster-multiplier intervals and record the
cluster count, few-cluster flag, fixed decision thresholds, dependence
assumptions, and randomization settings in the per-cell provenance. The
resource-disjoint panels visibly flag the 14-cluster caution. Persistence F1,
SMARD Brier, and all no-Pegel and Optuna rows remain point differences without
inferential intervals. A provisional persistence preview shows raw-AP and MCC
points without intervals.

During training, produce an explicitly provisional thesis preview with gaps for
missing or invalid cells:

```bash
python -m model.analyze_ml_models.evaluate_model_matrix --allow-incomplete
python -m model.analyze_ml_models.generate_thesis_result_figures --allow-incomplete
```

Pending points remain visible as gaps and markers, and every provisional figure
is labelled accordingly. Because the provisional matrix deliberately does not
load prediction rows, its no-Pegel panels remain pending until the strict audit
has established the exact test-population digests, even when stored metrics for
both runs already exist. Final outputs live below
`outputs/model/known_at_t/summaries/thesis_result_figures/`; previews use the
separate `thesis_result_figures_provisional/` tree. The provenance CSV records
every plotted cell and source artifact. The provenance JSON is written last as
the atomic completion marker. `--comparison-dir`, `--runs-root`, and
`--output-dir` are explicit relocation overrides; the command never discovers
an alternative run or comparison directory automatically.

The reduced `known_futures` figure suite intentionally contains only the
nine-horizon outage-start AP and MCC panels. It does not plot either the
no-Pegel or Optuna sensitivity. Generate its strict, final form only after the
complete central comparison has passed:

```bash
python -m model.analyze_ml_models.evaluate_model_matrix \
  --information-set known_futures
python -m model.analyze_ml_models.generate_thesis_result_figures \
  --information-set known_futures
```

Final outputs are isolated below
`outputs/model/known_futures/summaries/thesis_result_figures/`. During training,
the explicit `--allow-incomplete` flag on both commands instead publishes
labelled provisional figures with gaps below
`outputs/model/known_futures/summaries/thesis_result_figures_provisional/`.

Generate the complementary calibration diagnostics for the primary
`known_at_t` full baseline with:

```bash
python -m model.analyze_ml_models.generate_thesis_calibration_figures
```

When the manifest-bound model-data export is mounted outside the repository,
pass its exact path with `--input-parquet`; the default remains
`outputs/model/data_io/known_at_t.parquet`.

This read-only workflow preselects the 0--1 h, 8--16 h, and 96--168 h
outage-start targets for the chronological and resource-disjoint splits. It
requires current default LightGBM and Logistic bundles, applied isotonic
calibration, and their persisted selected thresholds. Every run-generation
marker and all artifacts bound by it are rehashed before use. The two model
families must have exactly identical ordered
`(resource_eic, timestamp, resource_group_id, target)` final-test rows within
each panel. The reliability figure compares raw and isotonic-calibrated
positive-class probabilities with equal-frequency bins. The precision-recall
figure uses calibrated probabilities and shows target prevalence, the selected
threshold applied to the untouched test block, and a diagnostic 0.5 operating
point.

PDF, PNG, CSV, and JSON outputs are written below
`outputs/model/known_at_t/summaries/thesis_calibration_figures/`. Provenance
records the run-generation, bundle, prediction, calibration, threshold, and
complete bound-artifact SHA-256 values. For each of the 12 runs, the same
manifest-bound test predictions also yield raw and isotonic positive-class
binary Brier scores, binary natural-log losses, isotonic-minus-raw deltas, and
an improved/unchanged/worsened classification. The JSON aggregates those
outcome counts and states the score convention explicitly. The generator never
writes to a model run or republishes a run manifest. It fails closed by
default. In addition to the six-panel reliability figure, it writes one
self-contained PNG per split and horizon. Every standalone panel labels mean
predicted outage-start probability on the x-axis and observed outage-start
frequency on the y-axis. During an incomplete training cycle, the explicit preview mode
renders unavailable panels and records `artifact_status` and `pair_status`
gaps instead of using an unpaired or invalid run:

```bash
python -m model.analyze_ml_models.generate_thesis_calibration_figures --allow-incomplete
```

### Thesis-specific post-hoc evaluations

After the complete default onset grid is available, derive event-level alarm
measures from its stored selected decisions:

```powershell
python -m model.analyze_ml_models.evaluate_event_alarms
```

The output locations, censoring, suppression, episode-matching, and provenance
contracts are maintained in the
[event-level alarm evaluation guide](modelling/event_alarm_evaluation.md).

Evaluate the complete 72-cell calendar/history matrix with:

```powershell
python -m model.analyze_ml_models.evaluate_calendar_history_benchmark
```

The evaluator compares `calendar_history` with `baseline` on the full cohort and
`paired_calendar_history` with `paired_baseline` on the complete-SMARD cohort.
It covers `known_at_t` and `known_futures`, all nine outage-start horizons, and
both split strategies. The evaluator accepts retained historical prediction
contracts only through their explicit run-manifest binding, rechecks the
official model-data batch, model bundle, prediction and metric hashes,
recomputes the complete metric contract, and requires an identical final-test
population digest within every cohort-matched pair. It writes
`outputs/thesis_figures/calendar_history_lightgbm_start_benchmark.csv` and a
JSON sidecar containing the exact 18-predictor definition, direction counts,
fixed-cell delta summaries, run-generation provenance, and output hashes.
Use `--known-at-t-runs-root`, `--known-futures-runs-root`, and
`--model-data-dir` when the immutable model archive and official Parquet export
were relocated. The comparison is descriptive for the 72 independently fitted
pairs; it has no conditional interval or repeated-run uncertainty and is not a
smoothed-rate or discrete-time hazard benchmark.

## Synthetic Open-Meteo Forecasts

The synthetic forecast workflow lives under
`src/data_pipelines/open_meteo/synth_weather_forecast/`.

```text
# Windows or database host
python -m data_pipelines.open_meteo.synth_weather_forecast.training.export_features_to_parquet

# Linux training host
python -m data_pipelines.open_meteo.synth_weather_forecast.training.xgb

# Windows or database host
python -m data_pipelines.open_meteo.synth_weather_forecast.inference.export_source_to_parquet

# Linux inference host, then Windows/database host
python -m data_pipelines.open_meteo.synth_weather_forecast.inference.predict_synth_forecasts_to_parquet
python -m data_pipelines.open_meteo.synth_weather_forecast.inference.write_synth_forecasts_to_db
```

Training and inference Parquet caches are written under
`outputs/data_pipelines/open_meteo/synth_weather_forecast/` and are ignored by Git.
The database exporters stream one repeatable-read snapshot and use Zstandard
compression with atomic file replacement.
Trained Open-Meteo XGBoost regression and classification artifacts, component
models, logs, feature-importance plots, and SHAP summaries are written under
`outputs/model/open_meteo_synth_weather_forecast/`. Transfer that complete
directory between training and inference hosts; the bundle alone is incomplete.
Open-Meteo SHAP beeswarms follow the same display convention as the main model
diagnostics: numerical inputs are coloured by value, while weather-code and
encoded resource-identity inputs are rendered in neutral grey.

After a historical-weather repair, refresh the three derived Open-Meteo
materializations, export fresh training features, retrain XGBoost, and only then
run the inference chain above. Training uses chronological 70/15/15 splits over
complete `Europe/Berlin` local dates. Early stopping uses validation; metrics in
`test_metrics.csv` and the hash-bound `test_metrics.json` use only the untouched
test block. The database writer validates schema, keys, source row count, and
inserted row count before atomically replacing the synthetic table.

The daily-target grain, reconstructed daily fields, archived-versus-synthetic
source priority, and downstream join semantics are maintained in
[Table Relationships](database/table_relationship.md#open-meteo-weather).

## Data and Output Rules

- Treat `data/` as raw or source-like input storage.
- Write generated analysis outputs, figures, model artifacts, reports, and
  derived summaries to `outputs/`.
- Write generated Parquet caches below `outputs/` in the subfolder matching
  their source workflow.
- Do not commit real secrets, generated Parquet caches, local virtual
  environments, or model artifacts.
- Prefer deterministic ordering before inserts and exports.
- Preserve existing database objects during refreshes; dropping tables or views
  should be an intentional schema migration.
