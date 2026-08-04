# Bachelor Project Documentation

This directory is the navigation entry point for the data pipelines, database
objects, analysis, and modelling code used by the bachelor thesis. Detailed
commands live in the [workflow reference](workflow_reference.md); this file
stays intentionally short so that each contract has one obvious home.

## Start Here

- [Coding guidelines](CODING_GUIDELINES.md): authoritative Python, SQL,
  configuration, data-directory, testing, and documentation rules.
- [Environment guide](../environment/README.md): Windows and Linux/ROCm
  prerequisites, versioned profiles, locks, setup, and rebuild commands.
- [Workflow reference](workflow_reference.md): operational commands for
  ingestion, database rebuilds, Parquet exports, model training, evaluation,
  synthetic weather, and output handling.

## Find the Right Contract

| Task | Primary document | Supporting document |
|---|---|---|
| Add or change code, SQL, tests, configuration, or paths | [Coding guidelines](CODING_GUIDELINES.md) | [Project structure](project_structure.md) |
| Set up Windows or Linux/ROCm | [Environment guide](../environment/README.md) | [Workflow reference](workflow_reference.md) |
| Change ingestion or interpret source provenance | [Data sources](data_sources.md) | [Workflow reference](workflow_reference.md) |
| Change joins, matching, keys, or model-view lineage | [Table relationships](database/table_relationship.md) | [PostgreSQL object catalog](database/postgres_objects_catalog.md) |
| Inspect a PostgreSQL object or column | [PostgreSQL object catalog](database/postgres_objects_catalog.md) | [PostgreSQL ER model](database/postgres_er_model.md) |
| Repair or rebuild database-backed features | [Workflow reference](workflow_reference.md) | [Table relationships](database/table_relationship.md) |
| Understand EIC, OPSD, MaStR, or SMARD identity matching | [Matching guide](matching/name_matching_guide.md) | [Consolidated matching figure](matching/metadata_matching_flow.svg) |
| Export, train, or compare models | [Workflow reference](workflow_reference.md) | [Time-series to model flow](modelling/timeseries_to_model_flow.svg) |
| Inspect the common chronological model split and purges | [Generic model split](modelling/model_split_timeline.svg) | [Workflow reference](workflow_reference.md) |
| Inspect both tuned LightGBM arms, selection, and refitting | [Optuna figure guide](modelling/optuna_training/README.md) | [Two-stage selection and refit](modelling/optuna_training/two_stage_selection_and_refit.svg) |

The generated PostgreSQL catalog and ER artifacts are snapshots of the live
database named in their headers. Catalog objects include row counts captured
during export. For intended rebuild definitions, use the versioned SQL under
`src/data_pipelines/postgres/`; for logical join paths, use
`database/table_relationship.md` and verify the relevant catalog section.

The [generic model split](modelling/model_split_timeline.svg) is the primary
outer chronological contract for non-Optuna models. Time-split Optuna models
retain those train, calibration, threshold-selection, and test boundaries and
add search-validation and confirmation windows inside the outer training
period.

## Repository Map

```text
environment/                    # platform profiles, locks, and setup scripts
src/database/                   # shared PostgreSQL helpers
src/environment/                # runtime configuration loading
src/data_pipelines/             # ingestion, matching, SQL, and exports
src/exploratory_data_analysis/  # EDA code
src/model/                      # model data, training, and evaluation
tests/                          # domain-organized executable project contracts
docs/                           # maintained and generated documentation
data/                           # raw or source-like inputs
outputs/                        # generated analyses and model artefacts
```

## Documentation Areas

- [Database documentation](database/README.md): generated PostgreSQL catalog
  and ER artifacts plus the maintained relationship contract.
- [Matching documentation](matching/README.md): maintained English matching
  documentation, EIC resource analysis, and the consolidated figure.
- [Modelling documentation](modelling/README.md): model inputs, target windows,
  and the generic chronological split; `modelling/optuna_training/` contains
  the nested Optuna-specific views.
- [Test suite guide](../tests/README.md): test ownership, directory layout, and
  execution commands.
- The `docs/` root retains cross-cutting entry points, source notes, workflow
  commands, coding rules, and the generated repository map.

## Diagrams and Generated References

- [Matching documentation](matching/name_matching_guide.md):
  formal method, database, audit, limitation, and reproducibility contracts.
- [Source to time series](source_to_timeseries_flow.svg): ingestion and the
  construction of `analytics.timeseries`.
- [Consolidated matching contract](matching/metadata_matching_flow.svg): MaStR
  and SMARD evidence/release rules, coordinate-source assembly, canonical
  resource identity, current cohort, and downstream use.
- [Time series to models](modelling/timeseries_to_model_flow.svg): the primary
  theoretical `known_at_t` boundary, for which publication and forecast-issue
  timing are not replayed, the deliberately later-realised and
  leakage-permitting, non-operational `known_futures` sensitivity, model
  profiles, and evaluation. A
  [portrait version](modelling/timeseries_to_model_flow_portrait.svg) presents
  the design as explicit information-basis, comparison-family, target/holdout,
  and model-coverage layers for thesis-page placement.
- [Generic chronological model split](modelling/model_split_timeline.svg): the
  train, calibration, threshold-selection, test, and purge contract used
  directly by non-Optuna models and as the outer split for time-based Optuna.
- [Chronological Optuna data partitioning](modelling/optuna_training/chronological_data_partitioning.svg):
  nested search and confirmation windows within the generic outer split.
- [Two-stage Optuna selection and final refit](modelling/optuna_training/two_stage_selection_and_refit.svg):
  the shared search, confirmation, parameter-transfer, fresh-refit, and outer
  evaluation route, including the arm-specific natural-prevalence and 1:9
  fitting populations. The companion
  [Optuna figure guide](modelling/optuna_training/README.md) records the exact
  boundaries, defaults, sampling rules, and regeneration command.
- [Target-window grid](modelling/target_window_grid.svg): the nine non-overlapping model
  horizons through 168 hours.
- [Project structure](project_structure.md): generated repository tree with files.
- [PostgreSQL object catalog](database/postgres_objects_catalog.md): generated objects,
  captured row counts, columns, comments, and definitions.
- [PostgreSQL ER model](database/postgres_er_model.md): generated database overview with
  the companion [SVG](database/postgres_er_model.svg).
- [Graphify outputs](graphify/README.md): generated code and documentation
  knowledge graph, architecture report, and interactive visualization.

Documentation generators live in `docs/scripts/`. Run them from the repository
root with the project environment; database-derived generators additionally
require the configured live PostgreSQL database. Generated research outputs and
thesis assets follow the locations documented in the
[workflow reference](workflow_reference.md).

## Maintenance Rule

When a code change alters a command, relation, join key, profile, generated
artefact, or workflow order, update its primary contract in the same change.
Keep this README as an index and place operational detail in the workflow
reference or the domain-specific document above.
