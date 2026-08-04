# Predicting Power-Plant Unavailability in Germany

Bachelor's thesis and reproducible research code by Julian Wangert, completed at the University of Duisburg-Essen in 2026.

[Read the thesis (PDF)](thesis/Modelling_Power_Plant_Outages_in_Germany.pdf) · [Browse the source snapshot](source/) · [Open the technical documentation](source/docs/README.md)

<p align="center">
  <img src="source/docs/source_to_timeseries_flow.svg" alt="Six source families are prepared separately and combined into one hourly resource panel" width="100%">
</p>

## Project overview

This project studies whether cleaned, reported unplanned generation outages can be classified from operational, environmental, and resource-specific time-series data. It combines a PostgreSQL-based data pipeline with audited machine-learning workflows for outage-onset and active-state prediction.

The analysis covers 70 German fossil or waste production resources from 2016 to 2025. It compares regularised logistic regression and LightGBM with historical-rate and current-state persistence baselines. Validation uses both a later-period test and a prespecified holdout of 14 production resources, with separate calibration and threshold-selection blocks.

> This is a retrospective research benchmark, not a production warning system. The targets are reconciled ENTSO-E reports, not independently verified equipment failures, and historical publication states could not be replayed prospectively.

## At a glance

| Area | Implementation |
| --- | --- |
| Data engineering | Source ingestion, plant identity matching, PostgreSQL transformations, and resource-hour feature construction |
| Data sources | ENTSO-E outage disclosures plus energy-market, weather, hydrological, calendar, and plant metadata sources |
| Models | Regularised logistic regression and LightGBM |
| Baselines | Smoothed historical outage rates and current-state persistence |
| Evaluation | Nine forecast horizons, chronological and resource-disjoint tests, probability calibration, threshold selection, paired comparisons, and event-level alarm analysis |
| Supporting analysis | Optuna sensitivity analyses, SHAP-based interpretation, model audits, and generated thesis figures |
| Main stack | Python, SQL, PostgreSQL, pandas, scikit-learn, LightGBM, Optuna, and SHAP |

## How it works

1. **Ingest and prepare sources.** Each source family (ENTSO-E outage reports, plant registries, SMARD generation, PEGELONLINE water levels, Open-Meteo weather, market and calendar data) has its own importer and validation contract in [`source/src/data_pipelines/`](source/src/data_pipelines/). Provenance and retrieval windows are documented in [`data_sources.md`](source/docs/data_sources.md).
2. **Match identities and build the panel.** Reviewed links connect ENTSO-E resources, plant registries and gauge stations. PostgreSQL views then materialise one hourly row per production resource (diagram above).
3. **Define information sets and evaluate models.** Information sets fix which predictors enter each model. Logistic regression and LightGBM are compared with the baselines on a later period and on held-out resources, using separate calibration and threshold-selection blocks. Optuna is used for sensitivity analyses.

<p align="center">
  <img src="source/docs/modelling/timeseries_to_model_flow.svg" alt="Information sets, model profiles and evaluation routes" width="100%">
</p>

## Main findings

- Default LightGBM achieved higher average precision and lower calibrated two-class Brier scores than regularised logistic regression at all nine outage-onset horizons in both tests.
- Better ranking did not translate into a selective short-horizon warning rule: in the 0-1 hour window, the selected broad-model thresholds detected about half of eligible events but retained more than 170 alarms per detection in each test.
- For active outage states, LightGBM achieved higher raw average precision than persistence in all 18 comparisons, while persistence usually achieved the higher selected-threshold Matthews correlation coefficient.
- Compact, broad, SMARD-augmented, and gauge-ablated predictor sets produced horizon- and split-dependent differences. No predictor representation was a clear winner.

The thesis discusses the statistical and operational limits behind these results, including cohort selection, information timing, single-split uncertainty, and alarm workload.

## Repository layout

```text
.
├── README.md                  Project overview and release notes
├── CITATION.cff               Citation metadata
├── RELEASE_MANIFEST.json      Source and PDF provenance
├── source/                    Exact one-time export of the committed code state
│   ├── src/                   Pipelines, database helpers, analyses, and models
│   ├── tests/                 Executable project contracts
│   ├── docs/                  Technical and database documentation
│   └── environment/           Reproducible Windows and Linux environments
└── thesis/
    └── Modelling_Power_Plant_Outages_in_Germany.pdf
```

The `source/` directory was exported from commit `4c6fe16a79b30ed449fef275a02f4eb91d886f3b`. It contains all 319 files tracked at that commit and none of the original repository history or local uncommitted files.

## Reproducing the code environment

Start with the [environment guide](source/environment/README.md), then use the [workflow reference](source/docs/workflow_reference.md) for the ingestion, database, export, training, and evaluation steps. The project supports Python 3.11-3.14 and provides locked Windows and Linux environment profiles.

```bash
git clone https://github.com/JulianWangert/power-plant-unavailability-prediction.git
cd power-plant-unavailability-prediction/source

# Windows (requires uv)
.\environment\windows\setup.cmd

# Linux training environment with LightGBM and ROCm (requires uv)
bash environment/linux/setup.sh
```

Raw data, credentials, trained models, large model-input exports, and generated outputs are intentionally excluded. Reproduction therefore requires obtaining the underlying data from the documented providers under their respective access terms and rebuilding the PostgreSQL and model artefacts locally. The ENTSO-E outage records are read from an external DSEE MySQL extract, so a complete rebuild needs access to that database or a compatible extract.

> **Note on `source/SUBMISSION_README.md`:** that file describes the archive submitted for examination, which additionally contained the derived Parquet export `outputs/data_exports/analytics_timeseries.parquet` (6,750,240 resource-hour rows, 143 columns). The export is not part of this public release. The file is kept unchanged so that `source/` remains an exact export of the committed code state.

## Release scope

This repository is a static academic portfolio release. It combines:

1. the final committed source snapshot from the development repository; and
2. a public distribution copy of the compiled bachelor thesis.

The public PDF replaces only the official title page with a neutral distribution cover that omits private administrative details. The submitted PDF, protected title-page sources, and scientific content remain unchanged. Text extracted from pages 2 through 97 matches the official PDF page for page.

No open-source license is included. Public visibility does not by itself grant permission to reuse the code, thesis text, university branding, or third-party material.

## Citation

If you reference this work, please use the metadata in [`CITATION.cff`](CITATION.cff) or cite the thesis as:

> Wangert, Julian (2026). *Modelling expected and unexpected outages of power plants in Germany*. Bachelor's thesis, University of Duisburg-Essen.
