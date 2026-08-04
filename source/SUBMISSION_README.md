# Submission Supplement

This archive contains the source-code supplement for the bachelor thesis on
German power-plant unavailability and environmental time series.

## Contents

It includes the implementation, SQL transformations, tests, technical
documentation, environment definitions, and
`outputs/data_exports/analytics_timeseries.parquet`. The Parquet file is a
derived export of `analytics.timeseries` with 6,750,240 resource-hour rows and
143 columns; it is not a raw DSEE database copy. It is provided for examination
and does not grant reuse rights beyond the applicable source terms.

`AGENTS.md` and `.graphifyignore` are retained to document repository and
automated-analysis scope.

## Exclusions

Git metadata, credentials and local configuration, raw files under `data/`,
virtual environments, caches, trained models, and local Graphify runtime or
session artifacts are excluded.

## Getting started

See `README.md`, `docs/README.md`, `docs/workflow_reference.md`, and
`environment/README.md`. A complete rebuild requires access to the documented
external sources and the DSEE database or a compatible extract.
