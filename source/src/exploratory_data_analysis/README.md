# Exploratory Data Analysis

This package groups EDA workflows by the question they answer:

- `overview/`: compact study-scope, descriptive, multivariate, and
  class-imbalance summaries.
- `data_quality/`: source-to-model missingness and completeness audits.
- `model_inputs/`: exported model-cohort identity and feature/target checks.
- `outages/`: event-level outage distributions.
- `associations/water_level_outages/`: descriptive water-level/outage rates and
  distribution comparisons. These are associations, not causal estimates.
- `timeseries/water_level/`: resource-level outage/water-level time-series plots.

Every workflow owns one directory below
`outputs/exploratory_data_analysis/<domain>/<workflow>/`. Its files are split
consistently into `figures/`, `tables/`, `reports/`, `metadata/`, and
`intermediates/`; `manifest.json` records the generated inventory. Figures are
kept only when they add a distinct, interpretable view. Supporting CSVs do not
need a second chart when a denser figure already communicates the same result.
The canonical domains above are the only supported import and CLI paths.

The association source package has an additional topical
`water_level_outages/` namespace. Output roots intentionally keep the common
two-segment `<domain>/<workflow>` contract, using
`associations/water_level_quantile_rates/` and
`associations/water_level_rank_distribution/` as stable workflow IDs.
The quantile workflow combines planned and unplanned monthly rates into one
faceted heatmap per quantile definition, uses sparse annual ticks, and spells
out month-specific versus study-period quantiles in figure titles.

Shared status labels, colors, business-type normalization and database-engine
setup live in `common.py`. Hourly EDA consumes the canonical
`outage_business_type` already stored on the analytics views. Cleaned
quarter-hour rows are aggregated to hours only for source-metadata audits such
as `doc_type`; event-level analyses query latest-revision events directly.
Panel-based analyses require `is_observed_study_hour = true`, so the 2015
history warm-up cannot enter study denominators. The descriptive and multivariate
broader raw-event summaries select events by `MIN(period_start)` from 2016
through the configured maximum analysis year and identify that population
separately from the 70-resource hourly panel.

For class-imbalance tables and the two PSR-type percentage figures, use `overview/class_imbalance/workflow.py` as the canonical script. It compares raw ENTSO-E metadata/events, cleaned 15-minute outage intervals, hourly active-outage rows, hourly new-start rows, and the analytics target windows. Outage-class stages exclude `No outage` and focus on `Planned maintenance` versus `Unplanned outage`; the hourly new-start stage separates ongoing planned and unplanned outage hours from true no-outage operation. The script also documents `doc_type` distributions for `Production unavailability` and `Generation unavailability` as explanatory data-characterization outputs. Other EDA scripts cover narrower slices and can be used for supporting checks.

The resource-level water-level time-series workflow writes only the compact
daily absolute and normalized views by default. Use `--include-diagnostics`
only when hourly and per-year variants are needed for a targeted investigation;
those additional files are classified below `figures/diagnostics/`.

For Parquet-based model feature correlations, use
`model_inputs/feature_target_correlation.py`.
It reads projected batches from the primary theoretical time-t
`outputs/model/data_io/known_at_t.parquet` export. The projection controls
explicit future markers but does not replay source-publication, revision, or
forecast-issue timing. The workflow computes Pearson correlations between
numeric/boolean input features and all documented target columns
and writes one non-duplicated correlation matrix plus focused per-target
diagnostics under
`outputs/exploratory_data_analysis/model_inputs/feature_target_correlation/`.
The full matrix remains available as CSV; the overview figure is limited to
the 30 input features with the strongest absolute correlation across all
target horizons, while all 18 per-target plots remain diagnostics.
Use `--max-rows` for a quick sample run; omit it for full Parquet processing.

For the identity and aggregation structure of the final model cohort, run
`python -m exploratory_data_analysis.model_inputs.resource_identity`. The
workflow validates and streams the published `known_at_t` baseline and SMARD
Parquets, then enriches their exact resource cohorts from the latest ENTSO-E
document revisions, canonical OPSD identity relation, and reviewed SMARD
mapping. It writes the complete `resource_eic`--`gen_unit_eic` graph, exact
recorded-coordinate groups, OPSD match routes, final SMARD groups, selected
Neurath/Ensdorf/Rheinhafen/Knapsack examples, thesis-ready figures, and a
methodological Markdown summary below
`outputs/exploratory_data_analysis/model_inputs/resource_identity/`. Exact
coordinate equality is reported only as a descriptive proxy and never as a
verified physical site ID. The cohort is bound to the Parquet manifest; the
separately loaded database enrichment is recorded by snapshot metadata and
content hashes rather than presented as part of the export batch.

For the NRV source and feature audit, run
`python -m exploratory_data_analysis.data_quality.nrv_missingness`. The workflow
compares the latest local Netztransparenz point-cloud CSV with the NRV columns
in `analytics.timeseries_features`, `ml.known_at_t`, and
`ml.known_futures`. It aligns quarter-hour source intervals to model hour-end
timestamps, classifies incomplete source hours, and separately audits autumn
DST rows that a legacy timestamp parser would reject; the production importer
normalizes these markers. The workflow writes
tables, a Markdown summary, and a monthly heatmap below
`outputs/exploratory_data_analysis/data_quality/nrv_missingness/`.
Base-column counts are also reported per resource so lifecycle-specific model
intervals are not mistaken for one uniform time grid. If a concurrent database
refresh locks the audited relations, the command exits after a short lock
timeout and can be rerun once the refresh completes.

For the comprehensive PostgreSQL input-table audit, run
`python -m exploratory_data_analysis.data_quality.input_missingness.workflow`.
It separates explicit nulls inside native source rows from missing joined fields
in `analytics.timeseries`, reports complete/partial/fully missing source families
by year and resource, and checks all fixed features in the four final `ml`
model views. Thesis-ready CSV tables, figures, and a Markdown methodology and
findings summary are written below
`outputs/exploratory_data_analysis/data_quality/input_missingness/`.
The model-feature figure shows equal gaps shared by both information sets once
and separates additional or genuinely differing features. Native-source NULLs
are aggregated by source family in the figure; the column-level CSV retains
the complete source-column names.

The outage event-distribution workflow shows full duration ECDFs on a
logarithmic duration axis. Its month-by-hour diagnostic describes event-start
interactions with Pearson residuals after removing the two marginal
distributions; it does not assign an event's full duration to its start cell.

The multivariate overview combines planned and unplanned seasonality into
facets with one shared scale. Active-outage and new-start stress maps share one
multi-panel figure but retain separately labelled scales because they measure
different outcomes. Feature contrasts use a non-clipping symmetric-log color
normalization, with the complete numeric values printed in each cell.
