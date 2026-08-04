# AGENTS.md

## Repository Scope

This standalone Git repository contains the data pipelines, database logic,
analysis code, modelling code, tests, and technical documentation supporting
the bachelor thesis on power-plant unavailability and environmental time
series.

## Required Project Guidance

- Read `docs/CODING_GUIDELINES.md` before making code changes. It is the
  authoritative source for Python conventions, configuration and secret
  handling, database and SQL rules, data-directory policy, testing, and
  documentation synchronization.
- For work involving PostgreSQL schemas, tables, views, materialized views, or
  columns, locate each relevant schema-qualified object with targeted `rg`
  searches in `docs/database/postgres_objects_catalog.md`, then read only that object's
  section through the next `##` heading. Never load the complete generated
  catalog.
- For joins, matching logic, relationships, or database-backed exports, locate
  and read only the relevant sections of `docs/database/table_relationship.md`.
- Consult `docs/data_sources.md` for ingestion or data-provenance work and
  `docs/workflow_reference.md` for pipeline repair or refresh commands.
- Use `docs/README.md` as the documentation index when additional project
  context is required; do not load every document by default.
- If the requested change conflicts with project guidance or the documents
  disagree, identify the conflict before proceeding.

## Agent Work Habits

- Locate the smallest relevant files first with `rg` or `rg --files`.
- Avoid broad recursive reads in `.venv/`, `.conda/`, `.git/`, `__pycache__/`,
  `src/bachelor_projekt.egg-info/`, `data/`, `outputs/`, and large caches unless
  the task requires them.
- Preserve user changes and unrelated generated artifacts. Keep edits scoped
  and prefer incremental changes over broad rewrites.
- Prioritize reproducibility and traceable transformations. Do not invent
  research findings, metrics, schemas, table contents, or interpretations.

## Graphify

- The Graphify graph in `docs/graphify/` is scoped exclusively to this code
  repository: its source code, data pipelines, database logic, analysis and
  modelling code, tests, and repository-level technical documentation. It is
  not a knowledge graph of the bachelor thesis text.
- Never index files from the sibling `../Thesis/` project into this graph,
  including LaTeX sources, thesis PDFs, or generated thesis artifacts. Do not
  use this graph to query, draft, validate, or make claims about the thesis
  text; inspect the thesis project and follow its own `AGENTS.md` instead.
- For work spanning implementation and thesis prose, use this graph only as
  evidence about the code project. Check the thesis files separately rather
  than assuming the graph represents their wording, structure, citations, or
  conclusions.
- The Graphify output directory for this repository is `docs/graphify/`, not
  the package default `graphify-out/`. When using the global Graphify skill,
  treat every relative `graphify-out/` path in that skill as
  `docs/graphify/`.
- Graphify's active `docs/graphify/.graphify_python` marker contains one
  interpreter path. Use `docs/graphify/.graphify_python.windows` on native
  Windows and `docs/graphify/.graphify_python.linux` on Linux or WSL, copying
  the selected value to `.graphify_python` before direct Python module calls.
  A marker left by the other platform is stale local state, not evidence that
  WSL or Windows is required.
- Run Graphify commands with `GRAPHIFY_OUT=docs/graphify`,
  `GRAPHIFY_QUERY_LOG_DISABLE=1`,
  `UV_CACHE_DIR=/tmp/graphify-uv-cache`,
  `NUMBA_CACHE_DIR=/tmp/graphify-numba-cache`, and
  `MPLCONFIGDIR=/tmp/graphify-matplotlib`. The output override keeps queries,
  updates, exports, and generated metadata at the repository-specific path;
  the cache overrides keep `uv`, plotting, and optional Leiden clustering
  writable in sandboxed sessions.
- Do not create a root-level `graphify-out/` directory. Do not index `data/`,
  `outputs/`, or existing files under `docs/graphify/`.

## Verification

- Prefer the repository environment: `.\.conda\python.exe` on Windows or
  `./.venv/bin/python` on Linux/WSL when available, otherwise `python`.
- Run focused syntax checks and tests proportional to the change. Add targeted
  `pytest` coverage for new or heavily changed pure logic when practical.
- If full verification requires live APIs, database credentials, long-running
  pipelines, or large datasets, run the safest smaller check and report the
  skipped verification.

## Final Response Expectations

- Summarize changed files and their purpose, report verification performed and
  skipped, and mention material documentation or data assumptions.
