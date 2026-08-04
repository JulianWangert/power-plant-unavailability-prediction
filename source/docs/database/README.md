# Database Documentation

This directory contains the database-specific documentation contracts.

- [Table relationships](table_relationship.md) is the maintained reference for
  joins, keys, matching paths, and model-view lineage.
- [PostgreSQL object catalog](postgres_objects_catalog.md) is a generated
  snapshot of schemas, objects, columns, comments, definitions, and row counts.
- [PostgreSQL ER model](postgres_er_model.md) and its companion
  [SVG](postgres_er_model.svg) are generated from the configured live database.

Regeneration commands and snapshot caveats are documented in the
[workflow reference](../workflow_reference.md). For source provenance rather
than database structure, use the [source notes](../data_sources.md).
