# Project Structure

Full tree. Omitted: local environments, Git internals, caches, raw data,
generated outputs, and common binary/cache artifacts.

```text
power-plant-unavailability/
|-- data/ (raw/source-like inputs omitted)
|-- docs/
|   |-- database/
|   |   |-- postgres_er_model.md
|   |   |-- postgres_er_model.svg
|   |   |-- postgres_objects_catalog.md
|   |   |-- README.md
|   |   `-- table_relationship.md
|   |-- graphify/
|   |   `-- README.md
|   |-- matching/
|   |   |-- eic_resource_structure.md
|   |   |-- metadata_matching_flow.svg
|   |   |-- name_matching_guide.md
|   |   `-- README.md
|   |-- modelling/
|   |   |-- optuna_training/
|   |   |   |-- chronological_data_partitioning.svg
|   |   |   |-- README.md
|   |   |   `-- two_stage_selection_and_refit.svg
|   |   |-- event_alarm_evaluation.md
|   |   |-- model_split_timeline.svg
|   |   |-- README.md
|   |   |-- target_window_grid.svg
|   |   |-- timeseries_to_model_flow.svg
|   |   `-- timeseries_to_model_flow_portrait.svg
|   |-- scripts/
|   |   |-- generate_data_flow_diagram.py
|   |   |-- generate_data_pipeline_database_diagram.py
|   |   |-- generate_metadata_matching_flow.py
|   |   |-- generate_model_performance_tables.py
|   |   |-- generate_model_split_timeline.py
|   |   |-- generate_model_view_columns.py
|   |   |-- generate_optuna_training_flow.py
|   |   |-- generate_project_structure.py
|   |   `-- generate_target_window_grid.py
|   |-- CODING_GUIDELINES.md
|   |-- data_sources.md
|   |-- project_structure.md
|   |-- README.md
|   |-- source_to_timeseries_flow.svg
|   |-- source_to_timeseries_flow_detailed_identity.svg
|   |-- source_to_timeseries_flow_detailed_integration.svg
|   `-- workflow_reference.md
|-- environment/
|   |-- linux/
|   |   |-- mount_model_root.sh
|   |   |-- pylock.toml
|   |   |-- pyproject.toml
|   |   |-- setup.sh
|   |   `-- verify_environment.py
|   |-- windows/
|   |   |-- pylock.toml
|   |   |-- pyproject.toml
|   |   `-- setup.cmd
|   `-- README.md
|-- outputs/ (generated analysis and model artifacts omitted)
|-- src/
|   |-- data_pipelines/
|   |   |-- dsee/
|   |   |   |-- import_unavailability_metadata.py
|   |   |   |-- import_unavailability_periods.py
|   |   |   `-- timestamp_contracts.py
|   |   |-- entsoe/
|   |   |   |-- api_requests/
|   |   |   |   |-- actual_generation_per_psr_type.py
|   |   |   |   |-- day_ahead_load_forecast_dedicated_renewables.py
|   |   |   |   |-- day_ahead_prices.py
|   |   |   |   |-- entsoe_completeness.py
|   |   |   |   |-- frame_contracts.py
|   |   |   |   `-- week_ahead_load_forecast.py
|   |   |   `-- import_allocated_eic_codes.py
|   |   |-- holidays/
|   |   |   |-- __init__.py
|   |   |   `-- holiday.py
|   |   |-- manual_matching/
|   |   |   `-- import.py
|   |   |-- marktstammdatenregister/
|   |   |   `-- import_power_suppliers.py
|   |   |-- netztransparenz/
|   |   |   `-- import_rebap.py
|   |   |-- open_meteo/
|   |   |   |-- api/
|   |   |   |   |-- historical_sync.py
|   |   |   |   |-- historical_weather.py
|   |   |   |   |-- historical_weather_forecast.py
|   |   |   |   |-- open_meteo_common.py
|   |   |   |   `-- weather_forecast.py
|   |   |   `-- synth_weather_forecast/
|   |   |       |-- inference/
|   |   |       |   |-- export_source_to_parquet.py
|   |   |       |   |-- predict_synth_forecasts_to_parquet.py
|   |   |       |   `-- write_synth_forecasts_to_db.py
|   |   |       |-- training/
|   |   |       |   |-- export_features_to_parquet.py
|   |   |       |   `-- xgb.py
|   |   |       |-- parquet_export.py
|   |   |       `-- weather_schema.py
|   |   |-- open_power_system_data/
|   |   |   `-- import_conventional_powerplants.py
|   |   |-- pegel_online/
|   |   |   |-- api_requests/
|   |   |   |   |-- get_stations.py
|   |   |   |   |-- get_time_series_air_temperature.py
|   |   |   |   |-- get_time_series_water_levels.py
|   |   |   |   |-- get_time_series_water_temperature.py
|   |   |   |   |-- measurement_sync.py
|   |   |   |   |-- measurement_time.py
|   |   |   |   `-- pegel_online_api_main.py
|   |   |   `-- web_scraper/
|   |   |       |-- discharge_webscraper.py
|   |   |       |-- historical_archive.py
|   |   |       `-- water_levels_webscraper.py
|   |   |-- postgres/
|   |   |   |-- matching/
|   |   |   |   |-- bootstrap_manual_location_match_contract.sql
|   |   |   |   |-- bootstrap_mastr_match_contract.sql
|   |   |   |   |-- bootstrap_smard_match_contract.sql
|   |   |   |   |-- build_mastr_name_matches.py
|   |   |   |   |-- build_smard_name_matches.py
|   |   |   |   |-- curate_smard_power_plant_name_matches.sql
|   |   |   |   `-- rebuild_geo_location_views.sql
|   |   |   |-- model_views/
|   |   |   |   |-- bootstrap_model_schemas.sql
|   |   |   |   |-- mv_smard_generation_by_resource_hour.sql
|   |   |   |   |-- mv_timeseries.sql
|   |   |   |   |-- mv_timeseries_features.sql
|   |   |   |   |-- rebuild_model_views.py
|   |   |   |   |-- rebuild_model_views_checkpointed.py
|   |   |   |   |-- refresh_outage_dependent_materializations.sql
|   |   |   |   |-- v_model_information_sets.sql
|   |   |   |   `-- v_timeseries_history_warmup.sql
|   |   |   |-- source_preparation/
|   |   |   |   |-- bootstrap_entsoe_source_tables.sql
|   |   |   |   |-- bootstrap_german_holidays.sql
|   |   |   |   |-- bootstrap_mastr_units.sql
|   |   |   |   |-- bootstrap_open_meteo_historical_sync_state.sql
|   |   |   |   |-- bootstrap_opsd_conventional_power_plants.sql
|   |   |   |   |-- bootstrap_pegel_history_materializations.sql
|   |   |   |   |-- bootstrap_pegel_stations.sql
|   |   |   |   |-- bootstrap_pegel_water_level_history.sql
|   |   |   |   |-- bootstrap_rebap_imbalance_prices.sql
|   |   |   |   |-- bootstrap_smard_power_plant_blocks.sql
|   |   |   |   |-- bootstrap_smard_power_plant_generation.sql
|   |   |   |   |-- create_entsoe_outage_power_plant_scope_views.sql
|   |   |   |   |-- create_entsoe_unavailability_views.sql
|   |   |   |   |-- provision_pegel_discharge_history.sql
|   |   |   |   |-- rebuild_open_meteo_views.py
|   |   |   |   |-- refresh_entsoe_source_materializations.sql
|   |   |   |   |-- refresh_pegel_history_materializations.sql
|   |   |   |   |-- validate_current_open_meteo_forecast.sql
|   |   |   |   `-- validate_repaired_sources_before_model_rebuild.sql
|   |   |   |-- tools/
|   |   |   |   |-- export_postgres_er_model.py
|   |   |   |   |-- export_postgres_objects_catalog.py
|   |   |   |   |-- export_timeseries_to_parquet.py
|   |   |   |   `-- run_sql_script.py
|   |   |   `-- README.md
|   |   |-- smard/
|   |   |   `-- import_generation_time_series.py
|   |   |-- __init__.py
|   |   `-- failure_reporting.py
|   |-- database/
|   |   |-- __init__.py
|   |   |-- postgres_relations.py
|   |   `-- table_refresh.py
|   |-- environment/
|   |   |-- .env.sample
|   |   |-- __init__.py
|   |   |-- configloader.py
|   |   `-- generate_sample_config.py
|   |-- exploratory_data_analysis/
|   |   |-- associations/
|   |   |   |-- water_level_outages/
|   |   |   |   |-- __init__.py
|   |   |   |   |-- quantile_rates.py
|   |   |   |   `-- rank_distribution.py
|   |   |   `-- __init__.py
|   |   |-- data_quality/
|   |   |   |-- input_missingness/
|   |   |   |   |-- __init__.py
|   |   |   |   |-- analysis.py
|   |   |   |   |-- contracts.py
|   |   |   |   |-- queries.py
|   |   |   |   |-- reporting.py
|   |   |   |   `-- workflow.py
|   |   |   |-- __init__.py
|   |   |   `-- nrv_missingness.py
|   |   |-- model_inputs/
|   |   |   |-- __init__.py
|   |   |   |-- feature_target_correlation.py
|   |   |   `-- resource_identity.py
|   |   |-- outages/
|   |   |   |-- __init__.py
|   |   |   `-- event_distribution.py
|   |   |-- overview/
|   |   |   |-- class_imbalance/
|   |   |   |   |-- __init__.py
|   |   |   |   |-- analysis.py
|   |   |   |   |-- contracts.py
|   |   |   |   |-- queries.py
|   |   |   |   |-- reporting.py
|   |   |   |   `-- workflow.py
|   |   |   |-- __init__.py
|   |   |   |-- descriptive_statistics.py
|   |   |   `-- multivariate_patterns.py
|   |   |-- timeseries/
|   |   |   |-- water_level/
|   |   |   |   |-- __init__.py
|   |   |   |   |-- data.py
|   |   |   |   `-- workflow.py
|   |   |   `-- __init__.py
|   |   |-- __init__.py
|   |   |-- common.py
|   |   |-- output_contract.py
|   |   |-- paths.py
|   |   `-- README.md
|   `-- model/
|       |-- analyze_ml_models/
|       |   |-- __init__.py
|       |   |-- evaluate_calendar_history_benchmark.py
|       |   |-- evaluate_event_alarms.py
|       |   |-- evaluate_historical_rate_benchmark.py
|       |   |-- evaluate_model_matrix.py
|       |   |-- generate_historical_rate_publication_figures.py
|       |   |-- generate_information_set_start_delta_figure.py
|       |   |-- generate_shap_reliance_figure.py
|       |   |-- generate_thesis_calibration_figures.py
|       |   |-- generate_thesis_result_figures.py
|       |   |-- model_performance_appendix.py
|       |   |-- plot_outage_start_feature_importance.py
|       |   `-- plot_test_positive_counts.py
|       |-- data_io/
|       |   |-- streaming/
|       |   |   |-- __init__.py
|       |   |   |-- cache.py
|       |   |   |-- contracts.py
|       |   |   |-- preprocessing.py
|       |   |   `-- runtime.py
|       |   |-- __init__.py
|       |   |-- categorical_features.py
|       |   |-- contracts.py
|       |   |-- export_features_to_parquet.py
|       |   |-- feature_sets.py
|       |   |-- parquet_contract.py
|       |   |-- parquet_io.py
|       |   `-- preprocessing.py
|       |-- evaluation/
|       |   |-- __init__.py
|       |   |-- binary_decision.py
|       |   |-- calibration_comparison.py
|       |   |-- fixed_threshold.py
|       |   |-- grid_summary.py
|       |   |-- metrics.py
|       |   |-- probability_calibration.py
|       |   `-- reporting.py
|       |-- training/
|       |   |-- __init__.py
|       |   |-- cache_lifecycle.py
|       |   |-- common.py
|       |   |-- gpu_lock.py
|       |   |-- lightgbm.py
|       |   |-- lightgbm_cli.py
|       |   |-- lightgbm_support.py
|       |   |-- logistic_regression.py
|       |   |-- logistic_regression_cli.py
|       |   `-- orchestrator.py
|       |-- __init__.py
|       |-- artifact_contract.py
|       |-- model_matrix_contract.py
|       |-- naive_current_state.py
|       |-- output_paths.py
|       |-- preflight.py
|       |-- run_generation_contract.py
|       |-- train_lightgbm.sh
|       |-- train_logistic_regression.cmd
|       `-- validate_model_artifact.py
|-- tests/
|   |-- data_pipelines/
|   |   |-- dsee/
|   |   |   `-- test_dsee_import_contracts.py
|   |   |-- entsoe/
|   |   |   |-- test_entsoe_writer_contracts.py
|   |   |   `-- test_import_allocated_eic_codes.py
|   |   |-- manual_matching/
|   |   |   `-- test_manual_matching_import.py
|   |   |-- marktstammdatenregister/
|   |   |   `-- test_import_power_suppliers.py
|   |   |-- open_meteo/
|   |   |   |-- test_open_meteo_raw_contracts.py
|   |   |   |-- test_synth_weather_pipeline.py
|   |   |   `-- test_synth_weather_training_contract.py
|   |   |-- pegel_online/
|   |   |   |-- test_historical_archive_scrapers.py
|   |   |   `-- test_water_level_history_ddl.py
|   |   |-- postgres/
|   |   |   |-- test_database_owned_refresh_contracts.py
|   |   |   |-- test_entsoe_clean_build_contracts.py
|   |   |   |-- test_export_timeseries_to_parquet.py
|   |   |   |-- test_geo_location_contract.py
|   |   |   |-- test_mastr_match_bootstrap_contract.py
|   |   |   |-- test_model_schema_bootstrap_contract.py
|   |   |   |-- test_model_sql_contract.py
|   |   |   |-- test_raw_source_bootstrap_contracts.py
|   |   |   |-- test_rebuild_workflow_contracts.py
|   |   |   |-- test_run_sql_script.py
|   |   |   |-- test_smard_generation_bootstrap_contract.py
|   |   |   |-- test_smard_generation_bridge_contract.py
|   |   |   |-- test_smard_match_review_contract.py
|   |   |   `-- test_source_materialization_bootstrap_contracts.py
|   |   |-- smard/
|   |   |   `-- test_smard_generation_import.py
|   |   `-- test_source_regressions.py
|   |-- database/
|   |   |-- test_postgres_relations.py
|   |   `-- test_table_refresh.py
|   |-- docs/
|   |   |-- test_data_pipeline_database_diagram.py
|   |   |-- test_data_sources_and_matching_docs.py
|   |   |-- test_docs_generators.py
|   |   |-- test_metadata_matching_flow.py
|   |   |-- test_optuna_training_flow.py
|   |   |-- test_svg_quality.py
|   |   `-- test_workflow_documentation.py
|   |-- environment/
|   |   |-- test_configloader.py
|   |   |-- test_environment_profiles.py
|   |   |-- test_generate_sample_config.py
|   |   `-- test_linux_environment_verifier.py
|   |-- exploratory_data_analysis/
|   |   |-- test_association_output_layouts.py
|   |   |-- test_class_imbalance_reporting.py
|   |   |-- test_class_imbalance_study_population.py
|   |   |-- test_eda_contracts.py
|   |   |-- test_eda_plot_design.py
|   |   |-- test_eda_status_source_contract.py
|   |   |-- test_event_distribution_visuals.py
|   |   |-- test_feature_target_correlation.py
|   |   |-- test_input_missingness.py
|   |   |-- test_multivariate_patterns.py
|   |   |-- test_nrv_missingness.py
|   |   |-- test_output_contract.py
|   |   |-- test_overview_outage_output_layouts.py
|   |   `-- test_resource_identity.py
|   |-- model/
|   |   |-- baselines/
|   |   |   `-- test_naive_current_state_baseline.py
|   |   |-- contracts/
|   |   |   |-- test_model_contracts.py
|   |   |   |-- test_model_output_paths.py
|   |   |   |-- test_model_package_api.py
|   |   |   `-- test_run_generation_contract.py
|   |   |-- data_io/
|   |   |   |-- test_export_features_to_parquet.py
|   |   |   |-- test_model_cache_contract.py
|   |   |   |-- test_model_feature_sets.py
|   |   |   |-- test_model_parquet_io.py
|   |   |   `-- test_model_preprocessor.py
|   |   |-- evaluation/
|   |   |   |-- test_calendar_history_benchmark.py
|   |   |   |-- test_calibration_comparison.py
|   |   |   |-- test_evaluate_model_matrix.py
|   |   |   |-- test_event_alarm_evaluation.py
|   |   |   |-- test_generate_historical_rate_publication_figures.py
|   |   |   |-- test_generate_information_set_start_delta_figure.py
|   |   |   |-- test_generate_thesis_calibration_figures.py
|   |   |   |-- test_generate_thesis_result_figures.py
|   |   |   |-- test_historical_rate_benchmark.py
|   |   |   |-- test_model_performance_appendix.py
|   |   |   |-- test_model_reporting.py
|   |   |   |-- test_outage_start_feature_importance.py
|   |   |   |-- test_probability_calibration.py
|   |   |   |-- test_test_positive_counts.py
|   |   |   `-- test_threshold_evaluation.py
|   |   `-- training/
|   |       |-- test_analytics_lightgbm_native_binary.py
|   |       |-- test_cache_lifecycle.py
|   |       |-- test_deferred_grid_summary.py
|   |       |-- test_gpu_lock.py
|   |       |-- test_lightgbm_optuna_search.py
|   |       |-- test_logistic_regression_training.py
|   |       |-- test_model_preflight.py
|   |       `-- test_training_orchestrator.py
|   |-- repository/
|   |   |-- test_distribution_contents.py
|   |   `-- test_repository_hygiene.py
|   `-- README.md
|-- .gitattributes
|-- .gitignore
|-- .graphifyignore
|-- AGENTS.md
|-- pyproject.toml
|-- README.md
`-- SUBMISSION_README.md
```
