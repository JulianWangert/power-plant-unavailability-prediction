# Python Coding Guidelines (Bachelor Projekt)

This document defines the coding conventions for this repository.
It is tailored to the current project structure (data pipelines, ETL scripts, and analysis scripts).

---

## Table of Contents

1. [Scope and Goals](#1-scope-and-goals)
2. [Project Structure](#2-project-structure)
3. [File Layout](#3-file-layout)
4. [Naming Conventions](#4-naming-conventions)
5. [Imports](#5-imports)
6. [Type Hints](#6-type-hints)
7. [Functions and Modules](#7-functions-and-modules)
8. [Docstrings](#8-docstrings)
9. [Comments and Language](#9-comments-and-language)
10. [Configuration and Secrets](#10-configuration-and-secrets)
11. [Database and SQL Conventions](#11-database-and-sql-conventions)
12. [DataFrames and Time Series](#12-dataframes-and-time-series)
13. [Logging and Errors](#13-logging-and-errors)
14. [Paths and Filesystem](#14-paths-and-filesystem)
15. [Scripts and CLI Entry Points](#15-scripts-and-cli-entry-points)
16. [Testing Strategy](#16-testing-strategy)
17. [Dependency and Environment Management](#17-dependency-and-environment-management)
18. [Current-Only Code Evolution](#18-current-only-code-evolution)

---

## 1. Scope and Goals

These guidelines apply to all Python code in this repository, especially:

- `src/data_pipelines/`
- `src/environment/`
- `src/exploratory_data_analysis/`
- `src/model/`
- helper scripts in project root

Primary goals:

- reproducible ETL and analysis runs
- clear and safe data transformations
- maintainable Python modules (not only one-off scripts)

---

## 2. Project Structure

Use this folder responsibility model:

```text
src/database/
    postgres_relations.py         # validated relation names and DataFrame writers
    table_refresh.py              # transactional table refresh helpers

src/data_pipelines/
    dsee/                          # external DSEE database imports
    entsoe/                        # ENTSO-E ingestion
    marktstammdatenregister/        # MaStR ingestion
    pegel_online/                   # Pegelonline ingestion
    postgres/
        source_preparation/         # source-derived views, refreshes, validation
        matching/                   # MaStR/SMARD matching and review contracts
        model_views/                # analytics/model SQL and rebuild runners
        tools/                      # PostgreSQL exports and administration

src/environment/
    configloader.py                # central config access
    generate_sample_config.py      # sanitized .env.sample generator

src/exploratory_data_analysis/
    common.py                      # shared EDA status labels, DB engine and normalization helpers
    output_contract.py             # canonical workflow output layout and manifests
    overview/                      # scope, descriptive, multivariate and class-balance summaries
    data_quality/                  # source and model-input completeness audits
    model_inputs/                  # model-cohort identity and feature/target checks
    outages/                       # outage-event distribution analyses
    associations/                 # descriptive cross-domain associations
    timeseries/                    # resource-level time-series plots

src/model/
    data_io/                       # feature contracts, export, preprocessing and streaming caches
    training/                      # LightGBM and logistic-regression training workflows
    evaluation/                    # metrics, calibration and decision evaluation
    analyze_ml_models/             # model-matrix evaluation and publication-ready result artifacts
    artifact_contract.py           # validated immutable model-artifact versions and digests
    model_matrix_contract.py       # supported model/profile/split combinations

data/
    immutable raw inputs

outputs/
    generated pipeline, EDA and model artifacts

docs/
    documentation and coding guidelines
```

Rules:

- Keep reusable logic in importable modules, not inside long `main()` blocks.
- Keep cross-pipeline database persistence helpers in `src/database/`.
- Keep source-specific logic separated (ENTSO-E, PegelOnline, MaStR).
- Do not mix EDA plotting logic into ingestion modules.

---

## 3. File Layout

Recommended order per Python file:

1. module docstring (if non-trivial)
2. standard library imports
3. third-party imports
4. local imports
5. module constants
6. helper functions
7. public functions / `main()`

Example:

```python
from __future__ import annotations

from pathlib import Path
import logging

import pandas as pd
from sqlalchemy.engine import Engine

from environment.configloader import get_postgres_engine

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_data(engine: Engine) -> pd.DataFrame:
    ...


def main() -> None:
    ...


if __name__ == "__main__":
    main()
```

---

## 4. Naming Conventions

| Element | Convention | Example |
|---|---|---|
| Module/file | `snake_case.py` | `get_time_series_water_levels.py` |
| Class | `PascalCase` | `ConfigLoader` |
| Function | `snake_case` | `prepare_unavailability_frame` |
| Variable | `snake_case` | `resource_eic`, `db_path` |
| Constant | `UPPER_SNAKE_CASE` | `PROJECT_ROOT`, `ANALYSIS_DIR` |

Language policy for new code:

- Use English identifiers for all new symbols.
- If a database column is German, keep original column names at I/O boundaries and map internally.

Bad for new modules:

- file names with spaces
- file names with hyphens (hard to import as Python module)

---

## 5. Imports

Use three import blocks separated by one blank line:

```python
# 1) stdlib
from pathlib import Path
import logging

# 2) third-party
import pandas as pd
from sqlalchemy import create_engine

# 3) local
from environment.configloader import get_config
```

Rules:

- Avoid wildcard imports.
- Prefer absolute imports from `src` package roots.
- Keep relative imports only for tight intra-package modules.
- Remove unused imports before commit.

---

## 6. Type Hints

Type hints are required for all new/changed public functions.

```python
def find_db_path() -> Path:
    ...


def merge_timeseries(unavailability_df: pd.DataFrame, pegel_df: pd.DataFrame) -> pd.DataFrame:
    ...
```

Rules:

- Use `X | None` for nullable values (Python 3.10+).
- Avoid `Any` unless unavoidable; document why if used.
- Explicitly annotate `-> None`.

---

## 7. Functions and Modules

Function-level rules:

- One clear responsibility per function.
- Keep I/O and transformation logic separate.
- Validate required DataFrame columns before transformation.
- Raise specific exceptions (`KeyError`, `ValueError`, `FileNotFoundError`) with actionable messages.

Module-level rules:

- Keep side effects out of import time.
- Use `if __name__ == "__main__":` for script execution.
- Extract repeated steps into helpers (e.g., config parsing, timestamp normalization).

---

## 8. Docstrings

Use Google-style docstrings for public functions and reusable helpers.

```python
def load_filtered_view(engine: Engine) -> pd.DataFrame:
    """Load all plant/station rows below the distance threshold.

    Args:
        engine: SQLAlchemy engine for the project PostgreSQL database.

    Returns:
        DataFrame with filtered rows from the SQL view.
    """
```

For short, obvious private helpers, docstrings are optional.

---

## 9. Comments and Language

- Prefer English comments and docstrings for all new code.
- Keep comments lean: explain why a decision is non-obvious, document source quirks, or name data/SQL constraints that are not clear from the code itself.
- Do not comment routine control flow, obvious assignments, or the next operation in a step-by-step manner.
- Avoid section banners, numbered step comments, and decorative separator comments. Use functions, constants, and short docstrings for structure.
- Do not leave change-history comments such as "previously", "now", "removed", "fixed", "old", or "replaces". Code and documentation should describe the current behavior.
- Use `TODO:` and `FIXME:` tags with concrete action.
- For SQL files, keep header comments short: purpose, source/target objects, and important leakage or refresh constraints only.
- For READMEs, document current workflows and assumptions. Avoid migration notes unless they are required for users to run the project safely.

Good:

```python
# Keep original DB column names at the boundary, then normalize for analysis.
```

Avoid:

```python
# increment i
i += 1
```

Also avoid:

```python
# Step 1: load config
config = get_config()

# Removed old wide-table export; now only long format is used.
```

---

## 10. Configuration and Secrets

Configuration is centralized in `src/environment/configloader.py` and `src/environment/.env`.

Rules:

- Never hardcode API keys, DB passwords, or host credentials.
- Read secrets only from config/environment and keep them out of VCS.
- Keep the project database URL in `LOCAL_POSTGRESQL_POWERPLANT_UNAVAILABILITY_URL`.
- Keep section names stable to avoid breaking dependent scripts.
- Prefer named helpers from `configloader.py` such as `get_postgres_engine()`,
  `get_mysql_engine()`, `get_entsoe_api_key()`, and
  `get_pegelonline_api_config()` over direct section/option access in new code.
- `get_config()` returns a copy of the cached runtime configuration. Use
  `reload_config()` only when a long-running or test process intentionally needs
  to reread `.env` and process environment values.

---

## 11. Database and SQL Conventions

- Use parameterized SQL queries, preferably SQLAlchemy `text()` bind parameters.
- Never build SQL with raw string interpolation from user/config input.
- Keep SQL close to the function that consumes it unless reused broadly.
- Name query helpers clearly (`load_unavailability_for_resource`, `load_pegel_for_station`).
- Do not use fuzzy/heuristic column detection (for example substring matching like `"lat" in col_name`).
- For known sources and views, require explicit expected column names based on `docs/database/postgres_objects_catalog.md` and `docs/database/table_relationship.md`.
- If required columns are missing, raise a clear error instead of trying fallback guesses.

### PostgreSQL as the semantic source of truth

PostgreSQL is the source of truth for derived datasets, feature values, labels,
classifications, joins, timestamp semantics, and aggregations exposed to analysis
and modelling code. Correct semantic defects in the responsible SQL view,
materialized view, migration, or upstream ETL step. Do not compensate for a known
database-layer defect in Python after loading the data. Python consumers must
validate the documented schema and value contract and raise an actionable error
when it is violated.

### Existing table handling (refresh instead of recreate)

When a target table already exists and a pipeline run should "recreate" its data, do not drop and recreate the table by default.

Preferred approach:

- Keep the existing table object (schema, data types, indexes, constraints).
- Remove rows only, then insert fresh data.
- Preserve dependent database objects (especially views, foreign keys, grants, triggers).

Operational rule:

- Use `TRUNCATE TABLE` where safe.
- Avoid `DROP TABLE ...` unless a schema migration is explicitly intended and reviewed.

Reason:

- Dropping tables can break dependent views and foreign-key relations.
- Refreshing rows keeps structure and types stable across pipeline runs.

For SQLAlchemy engine creation:

- Use centralized URL building helpers from config.
- Quote credentials where needed.

---

## 12. DataFrames and Time Series

Rules for pandas-based transformations:

- Parse timestamps explicitly with timezone awareness where needed.
- Validate required columns early.
- Define required input/output columns as explicit constants for each source/view, not as runtime name-guessing heuristics.
- Avoid silent coercion without follow-up validation.
- Prefer deterministic sorting before merges/exports.
- Keep output schema explicit and stable.

Merging guidance:

- Define expected output columns in one place.
- For missing source data, return empty frames with explicit schema.
- Use clear names for normalized fields (`business_type_normalized`, `pegelstand_percent`).

---

## 13. Logging and Errors

Current scripts often use `print()`. This is acceptable for small CLI scripts, but new reusable modules should use `logging`.

Rules:

- Use `logging.getLogger(__name__)` in library-style modules.
- Keep user-facing progress output concise in script `main()`.
- Do not swallow exceptions silently.
- Include enough context in errors to debug data issues (section name, file path, missing columns).

---

## 14. Paths and Filesystem

- Use `pathlib.Path` for all file operations.
- Build paths from `PROJECT_ROOT` or config-derived roots.
- Ensure output folders exist with `mkdir(parents=True, exist_ok=True)`.
- Sanitize dynamic file names (for example `resource_eic` exports).

### Data directory policy

- The `data/` folder is reserved for raw input data only. Analysis scripts MUST NOT write derived data, intermediate files, or generated figures into `data/`.
- Analysis outputs (plots, summaries, derived CSVs, intermediate caches) belong in a separate project-level `outputs/` directory, ideally under a subfolder such as `outputs/analysis/`.
- EDA workflows MUST use `exploratory_data_analysis.output_contract` and own
  exactly one `outputs/exploratory_data_analysis/<domain>/<workflow>/` root.
  Store publication-ready plots in `figures/`, compact result data in
  `tables/`, narrative output in `reports/`, provenance in `metadata/`, and
  large reusable detail extracts in `intermediates/`. Do not introduce generic
  `artefacts/` folders or place files directly in the workflow root; finalize
  successful runs with `manifest.json`.
- Ingestion and ETL pipelines may write to project-managed storage locations (databases or `outputs/`), but must not overwrite raw source files under `data/`.
- CI and scripts should treat files under `data/` as immutable inputs; pipeline runs must write produced artifacts to dedicated output folders and, if necessary, copy raw inputs there as read-only references.

---

## 15. Scripts and CLI Entry Points

Script modules should expose a `main() -> None` and call it under `if __name__ == "__main__":`.

Execution recommendations:

- Prefer module execution where possible: `python -m ...`
- Keep script startup deterministic and idempotent where feasible.
- Print key checkpoints for long-running sync jobs.

---

## 16. Testing Strategy

This repository has a broad automated regression suite. New or heavily changed logic
should still add focused tests where practical, and existing tests should remain
behavior-oriented and maintainable.

Minimum target for new core logic:

- unit tests for pure transformations (pandas helpers)
- tests for config parsing
- tests for SQL query helper behavior with focused fixtures or mocked database access

Framework recommendation:

- `pytest` with focused fixtures

Test layout:

- Mirror the implementation's ownership boundaries below `tests/` (for example,
  `tests/data_pipelines/`, `tests/exploratory_data_analysis/`, and `tests/model/`).
- Put cross-cutting repository, documentation, and environment contracts in their
  dedicated top-level test areas.
- Keep test module names unique across the tree and place new tests in the
  narrowest responsible subsystem.
- Locate the repository root by a stable sentinel such as `pyproject.toml` when a
  test needs project files; do not rely on a fixed `Path.parents[...]` depth.

---

## 17. Dependency and Environment Management

- Keep the installable project's runtime and development dependencies in the
  root `pyproject.toml`.
- Keep each platform-specific dependency profile, setup script, and generated
  `pylock.toml` together under `environment/<platform>/`; document ownership and
  commands in `environment/README.md`.
- Do not edit generated locks manually. Update the affected platform
  `pyproject.toml` and regenerate its lock; also update the root dependency when
  the change applies to a regular project installation.
- Add new dependency only if required and document purpose briefly in PR/commit.
- Use the project `.conda` environment on Windows or `.venv` on Linux and
  install from the matching versioned lock file.

---

## 18. Current-Only Code Evolution

The repository supports its current documented interfaces and schemas only.

- Update every internal caller in the same change when renaming or changing an interface.
- Remove superseded modules, entry points, arguments, aliases, and schema fallbacks instead of retaining compatibility shims.
- Keep migrations only when they are required to build the current structure from a clean environment. Integrate current DDL into canonical bootstrap or rebuild paths.
- Reject stale external artifacts and schemas with an actionable error; do not
  add silent coercion or fallback loading. A retained artifact reader is allowed
  only for exact, explicitly listed versions of immutable, manifest-bound
  evidence. It must validate the original serialized digest, normalize only in
  memory, never rewrite the artifact, and keep all new writes on the current
  contract.
- Preserve behaviour only for the current documented contract and cover the replacement path with tests.

---

Last updated: 2026-08-01
