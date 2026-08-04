# Optuna LightGBM Training Figures

This directory documents the time-split, two-stage Optuna protocol used by
both tuning arms of the LightGBM sensitivity runs. The figure set deliberately
contains two complementary views:

1. [Chronological data partitioning](chronological_data_partitioning.svg)
   answers **where each data block lies in time**.
2. [Two-stage selection and final refit](two_stage_selection_and_refit.svg)
   answers **what each block does and what reaches the final model**.

Keeping exact defaults and sampling rules in this README avoids an overloaded
all-in-one diagram. The figures remain readable at document width, while this
page provides the technical detail needed to reproduce and audit them.

## Scope and reading order

The figures describe the chronological split only. Resource-disjoint runs use a
different split strategy and are not represented here. The natural-prevalence
and sampled arms share the chronological search, confirmation, calibration,
threshold, and test boundaries. Arm-specific boxes show their two differences:
the natural-prevalence arm uses a target-independent reservoir sample during
tuning and all eligible rows during final fitting, whereas the sampled arm uses
a 1:9 case-control pool at both stages.

Read the partitioning figure first. Its percentages are nominal time boundaries;
the drawn widths and purge gaps are schematic. Then read the selection figure
from Stage 1 to Stage 2. Solid arrows show data or model-flow dependencies. The
dashed green arrow transfers only the confirmed configuration into the fresh
final refit.

The colours are consistent across both figures:

- yellow: eligible source interval;
- purple: fitting sample;
- blue: search validation or probability calibration;
- amber: search and ranking;
- teal: independent confirmation or threshold selection;
- green: selected configuration or fresh refit;
- grey: purge gap or untouched final test.

Every box is also labelled in text, so colour is not required to interpret the
workflow.

## Chronological partitions

| Block | Nominal interval | Sampling and purpose |
|---|---:|---|
| Optuna training | 0--48% | Each arm uses one fixed sample shared by its trials. The natural-prevalence arm draws a target-independent reservoir sample; the sampled arm builds a 1:9 case-control pool. The trial-training cap is 160,000 rows for each arm. |
| Search validation | 48--51% | Target-independent reservoir sample with natural class prevalence in expectation, capped at 100,000 rows. Used for early stopping and trial ranking. |
| Confirmation | 51--60% | Later natural-distribution holdout. `confirmation_validation_rows=0` means unbounded, so all eligible rows are used by default. |
| Outer fitting interval | 0--60% | Reread for the final models. The natural-prevalence arm uses every eligible row; the sampled arm draws a fresh 1:9 pool. Neither applies the Optuna row cap. |
| Probability calibration | 60--70% | Separate natural-distribution block used only to fit probability calibration. |
| Threshold selection | 70--80% | Separate natural-distribution block used to choose the Matthews correlation coefficient threshold. |
| Final test | 80--100% | Untouched natural-distribution block used once for final evaluation. |

A fixed 168-hour purge protects every downstream boundary. For example, the
Optuna training data end 168 hours before the nominal 48% boundary, search
validation ends 168 hours before 51%, and confirmation ends 168 hours before
60%. Purges likewise separate the outer fitting, calibration,
threshold-selection, and test blocks.

## Selection and refit contract

The default search runs 100 trials per arm. Search-validation average precision
is both the early-stopping metric and the trial-ranking objective. The Top 5
completed trials in each arm advance to confirmation.

Each candidate is retrained on its arm's fixed trial-training sample using its
search-derived boosting-iteration count. Confirmation compares average
precision on the same later holdout without further early stopping or threshold
reselection.

Only the confirmed hyperparameters and fixed search-derived iteration count are
transferred for each arm. The fitted tuning models are discarded. Final
training rereads the outer fitting interval, uses all eligible rows for the
natural-prevalence arm or creates a fresh 1:9 sample for the sampled arm, and
trains each LightGBM model from scratch without the 160,000-row Optuna cap.
Calibration, threshold selection, and final testing then use their own
untouched blocks.

## Sources of truth

The figures import their values from the implementation rather than duplicating
numeric literals:

- split fractions, sampling contracts, and the 25%/75% inner holdout division:
  [streaming contracts](../../../src/model/data_io/streaming/contracts.py);
- purge duration: [data contracts](../../../src/model/data_io/contracts.py);
- default trial count, row caps, and confirmation Top-K:
  [LightGBM support](../../../src/model/training/lightgbm_support.py);
- frame loading, two-stage selection, and fresh final fitting:
  [LightGBM training](../../../src/model/training/lightgbm.py);
- operational detail and cache contracts:
  [workflow reference](../../workflow_reference.md).

## Regeneration

The SVG files are generated assets; edit the generator, not the SVG markup:

```powershell
python -m docs.scripts.generate_optuna_training_flow
```

To synchronize SVG, vector PDF, and 300 dpi PNG versions with the thesis image
directory:

```powershell
python -m docs.scripts.generate_optuna_training_flow --thesis-images-dir ../Thesis/images
```

The generator writes deterministic, self-contained SVGs with accessible title
and description elements. Focused verification is available with:

```powershell
python -m pytest tests/docs/test_optuna_training_flow.py tests/docs/test_svg_quality.py -q
```
