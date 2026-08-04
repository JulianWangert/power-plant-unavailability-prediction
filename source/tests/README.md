# Test Suite

The test tree follows the ownership boundaries of the implementation. Keep new
tests in the narrowest matching area instead of adding files directly below
`tests/`.

```text
tests/
├── data_pipelines/              # ingestion, source contracts, and PostgreSQL workflows
├── database/                    # shared database helpers
├── docs/                        # documentation generators and generated assets
├── environment/                 # configuration and platform setup
├── exploratory_data_analysis/   # EDA queries, transformations, and reporting
├── model/
│   ├── baselines/               # persistence and naive baselines
│   ├── contracts/               # public APIs, paths, artifacts, and run identities
│   ├── data_io/                 # feature export, Parquet, preprocessing, and caches
│   ├── evaluation/              # metrics, reports, comparisons, and figures
│   └── training/                # training flows, preflight, launchers, and tuning
└── repository/                  # repository-wide hygiene rules
```

Source-specific pipeline tests belong below their source directory. The
`data_pipelines/test_source_regressions.py` collection preserves regression
coverage introduced during coordinated source repairs; new isolated regressions
should go directly into the responsible source directory.

Tests that need the repository root must locate the nearest parent containing
`pyproject.toml`; fixed `parents[...]` depths break when files move. Do not patch
`sys.path` in tests. The root `pyproject.toml` already exposes `src/` to pytest.

Run the complete suite with:

```powershell
.\.conda\python.exe -m pytest -q
```

Pytest discovers these directories recursively through `testpaths = ["tests"]`.
