# Post-hoc event and alarm evaluation

`src/model/analyze_ml_models/evaluate_event_alarms.py` converts the stored
default `known_at_t` LightGBM baseline start-target decisions into an
event-level operating evaluation. It reads the existing
`test_predictions.parquet` files and does not refit a model or modify the model
archive. Before a prediction enters the evaluation, the workflow validates the
shared official model-data batch and applies the complete model-matrix audit to
its run generation: manifest context, full artifact hashes, bundle semantics,
stored metrics, and recomputed row-level metrics must all pass. The run manifest
and prediction file are checked again before and after the evaluation load so a
source cannot be exchanged between audit and use.

Run from the repository root:

```powershell
.\.conda\python.exe -m model.analyze_ml_models.evaluate_event_alarms
```

The command writes:

- `outputs/thesis_figures/event_alarm_evaluation.csv`: one row for each of the
  two test splits and nine start-target horizons, including model-data batch,
  run-generation, run-manifest, and prediction provenance.
- `outputs/thesis_figures/event_alarm_evaluation.json`: fixed definitions,
  scope, limitations, the validated source generations, and the SHA-256 of the
  summary CSV.

For a byte-identical relocated copy of the official four-file model-data batch,
pass `--model-data-dir PATH`. A structurally valid prediction without its
matching committed `run_manifest.json` is rejected.

## Definitions

The 0--1 h start-target artifact is the common event reference. A positive
target at origin `t` defines an event at `t + 1 h`. For another target named
`next_a_bh`, an alarm at origin `t` may match an event in the inclusive set of
integer lead hours `[a + 1, b]`.

Every row with `selected_prediction = 1` is a raw alarm. Within each resource
and horizon, alarms are processed chronologically. The first alarm is retained;
a later alarm is suppressed when its target window overlaps that of the most
recently retained alarm. A suppressed alarm does not extend the suppression
period. This is causal because the decision uses only the current origin and
the last alarm already issued. Consecutive alarms for the one-hour point
windows are not suppressed because they refer to different event hours.

Retained alarms are matched separately by resource. In chronological order,
each alarm receives the earliest still-unmatched eligible event in its target
window. An alarm and an event can each be used once. If several starts fall
inside one retained alarm window, this rule credits at most one of them.

An event enters a horizon's denominator only when at least one evaluated
at-risk origin can target it. An origin is retained only if its full target
window lies inside the same resource's event-time support in the 0--1 h
reference. Before computing metrics, the workflow verifies that every retained
horizon target equals the event truth reconstructed from that reference.
Inconsistent artifacts fail rather than being partially evaluated.

The reported operating metrics are:

- event detection rate: matched events divided by eligible events;
- median lead time: median event time minus alarm-origin time among matches;
- false alarms per at-risk resource-day: unmatched retained alarms divided by
  evaluated resource-hours divided by 24;
- deduplicated alarms per detected event: all retained alarms divided by
  matched events.

Ratios without a denominator are stored as missing values. The output also
reports raw, suppressed, retained, false, censored, eligible, detected, and
missed counts so the ratios can be reconstructed.

## Interpretation limits

This is a post-hoc evaluation of the stored final-test thresholds, not a
prospective alert-system trial. It has no user-specific cost model and does not
reconstruct source publication times. The chronological and resource-disjoint
splits contain different test populations, so their absolute values are
separate sensitivity results rather than paired estimates.
