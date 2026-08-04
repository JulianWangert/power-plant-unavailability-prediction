# Modelling Documentation

This directory contains the shared modelling diagrams and the more specific
Optuna training views.

## Split Contract

The [generic chronological model split](model_split_timeline.svg) is the shared
outer contract: training/fitting, probability calibration, threshold selection,
one-time testing, and the purge windows between them. It directly describes the
chronological runs of the non-Optuna model families.

Time-based Optuna training follows the same outer boundaries. It adds
search-validation and confirmation windows inside the outer training period;
it does not replace the generic split. Resource-disjoint runs are a separate
split strategy and are not depicted by the chronological timeline.

The [Optuna figure guide](optuna_training/README.md) explains the two
complementary views and records their exact defaults. Both figures show the
shared chronological two-stage selection boundaries and distinguish the
natural-prevalence and sampled arms at their tuning and final-fitting
populations:

- [Chronological partitioning](optuna_training/chronological_data_partitioning.svg)
  shows where the nested selection and outer evaluation blocks lie in time.
- [Two-stage selection and final refit](optuna_training/two_stage_selection_and_refit.svg)
  shows how candidates are searched, confirmed, and transferred into a fresh
  final fit.

## Other Model Contracts

- [Time series to models](timeseries_to_model_flow.svg) distinguishes the
  primary theoretical `known_at_t` boundary, whose publication delays,
  revisions, and forecast issue times are not historically replayed, from the
  deliberately later-realised, leakage-permitting `known_futures` sensitivity.
  The latter is retrospective and non-operational. The figure then routes both
  information sets through the shared evaluation matrix, including the complete
  72-cell full- and paired-cohort calendar/history profile route within
  LightGBM. The [portrait layout](timeseries_to_model_flow_portrait.svg)
  presents the same experimental design in a thesis-page reading order that
  separates information bases, row cohorts, predictor profiles, target and
  holdout schemes, and model coverage.
- [Target-window grid](target_window_grid.svg) shows the nine non-overlapping
  prediction horizons through 168 hours.
- [Event-level alarm evaluation](event_alarm_evaluation.md) defines censoring,
  suppression, episode matching, lead-time, and provenance for the post-hoc
  alarm analysis.

Operational training and evaluation detail remains in the
[workflow reference](../workflow_reference.md).
