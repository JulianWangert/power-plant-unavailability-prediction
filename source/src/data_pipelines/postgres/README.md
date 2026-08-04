# PostgreSQL Pipeline Workflows

This package contains executable PostgreSQL workflows and versioned SQL. Shared
database helpers remain in `src/database/`; source-specific ingestion remains in
the corresponding package under `src/data_pipelines/`.

The directories are organized by responsibility:

- `source_preparation/`: source-derived views, materialization refreshes, and
  validation gates.
- `matching/`: MaStR and SMARD matching, review contracts, and matching refreshes.
- `model_views/`: analytics/model relations and their transactional or
  checkpointed rebuild runners.
- `tools/`: administrative exports, generic SQL execution, and relation comments.

The common dependency flow is source ingestion -> source preparation -> matching
-> model views -> exports. Matching and source refreshes are maintenance steps,
so not every command runs on every rebuild. Use `docs/workflow_reference.md` for
the supported commands and exact ordering.
