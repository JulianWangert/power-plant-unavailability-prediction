# Power Plant Unavailability

This repository contains the data pipelines, PostgreSQL transformations,
exploratory analyses, and modelling workflows for a bachelor thesis on German
power-plant unavailability and environmental time series.

## Project Areas

- `src/data_pipelines/`: source ingestion, matching, database rebuilds, and exports
- `src/database/`: shared PostgreSQL access and persistence helpers
- `src/exploratory_data_analysis/`: descriptive analyses and thesis figures
- `src/model/`: model data preparation, training, evaluation, and reporting
- `tests/`: domain-organized executable project contracts
- `docs/`: technical documentation and generated database references
- `environment/`: reproducible Windows and Linux environment profiles

## Documentation

Start with the [project documentation](docs/README.md). See the
[environment guide](environment/README.md) for setup, the
[workflow reference](docs/workflow_reference.md) for database workflows, and
the [coding guidelines](docs/CODING_GUIDELINES.md) for repository conventions.

Local source data under `data/` and generated artefacts under `outputs/` are
not version-controlled. Their reconstruction and handling are documented in
the workflow reference.
