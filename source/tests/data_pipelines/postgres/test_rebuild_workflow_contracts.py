from __future__ import annotations

import re
from pathlib import Path

from data_pipelines.postgres.tools.run_sql_script import split_sql_blocks


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
POSTGRES_SCRIPTS_DIR = PROJECT_ROOT / "src" / "data_pipelines" / "postgres"
SCRIPT_DIRS = (
    POSTGRES_SCRIPTS_DIR / "source_preparation",
    POSTGRES_SCRIPTS_DIR / "matching",
    POSTGRES_SCRIPTS_DIR / "model_views",
)


def _data_script_path(filename: str) -> Path:
    script_paths = [
        directory / filename
        for directory in SCRIPT_DIRS
        if (directory / filename).exists()
    ]
    assert len(script_paths) == 1, filename
    return script_paths[0]


def _read_data_script(filename: str) -> str:
    return _data_script_path(filename).read_text(encoding="utf-8")


def test_pegel_history_refresh_uses_dependency_order() -> None:
    sql = _read_data_script("refresh_pegel_history_materializations.sql")
    relation_names = (
        "pegel_online.water_level_history_15min",
        "pegel_online.water_level_history_interpolated_15_min",
        "pegel_online.water_level_reference_stats_monthly",
        "pegel_online.water_level_reference_stats_overall",
        "pegel_online.stations_with_sufficient_water_level_history_15min",
    )

    positions = [
        sql.index(f"REFRESH MATERIALIZED VIEW {name}") for name in relation_names
    ]

    assert positions == sorted(positions)
    assert "BEGIN;" not in sql
    assert "COMMIT;" not in sql

    blocks = split_sql_blocks(sql)
    assert [name for name, _block in blocks] == list(relation_names)
    for _name, block in blocks:
        assert block.count("REFRESH MATERIALIZED VIEW") == 1
        assert "SET statement_timeout = '10h';" in block


def test_outage_dependent_refresh_uses_one_transaction_block_per_mview() -> None:
    sql = _read_data_script("refresh_outage_dependent_materializations.sql")
    relation_names = (
        "entsoe.unavailability_timeseries",
        "entsoe.unavailability_timeseries_cleaned",
        "geo.power_plant_gauge_station_matches",
        "geo.evaluable_power_plant_gauge_station_matches",
        "analytics.smard_generation_by_resource_hour",
        "analytics.timeseries",
        "analytics.timeseries_features",
    )

    positions = [
        sql.index(f"REFRESH MATERIALIZED VIEW {name}") for name in relation_names
    ]

    assert positions == sorted(positions)
    assert "BEGIN;" not in sql
    assert "COMMIT;" not in sql

    blocks = split_sql_blocks(sql)
    assert [name for name, _block in blocks] == list(relation_names)
    for _name, block in blocks:
        assert block.count("REFRESH MATERIALIZED VIEW") == 1
        assert "SET statement_timeout = '10h';" in block
        assert "SET TIME ZONE 'Europe/Berlin';" in block


def test_pegel_reference_stats_bootstrap_uses_array_percentiles() -> None:
    sql = _read_data_script("bootstrap_pegel_history_materializations.sql")
    reference_stats_sql = sql[
        sql.index(
            "CREATE MATERIALIZED VIEW IF NOT EXISTS\n"
            "    pegel_online.water_level_reference_stats_monthly AS"
        ) : sql.index(
            "CREATE MATERIALIZED VIEW IF NOT EXISTS\n"
            "    pegel_online.stations_with_sufficient_water_level_history_15min AS"
        )
    ]
    normalized = reference_stats_sql.lower()

    assert normalized.count("create materialized view") == 2
    assert normalized.count("with grouped as materialized") == 2
    assert len(re.findall(r"percentile_cont\s*\(", normalized)) == 2
    assert not re.search(r"percentile_cont\s*\(\s*0\.", normalized)
    assert normalized.count("::double precision[]") == 2
    assert len(re.findall(r"(?m)^with no data;$", normalized)) == 2

    for quantile_index in range(1, 8):
        assert normalized.count(f"quantiles[{quantile_index}]") == 2


def test_pegel_reference_stats_full_audit_reuses_array_percentiles() -> None:
    sql = _read_data_script(
        "validate_repaired_sources_before_model_rebuild.sql"
    )

    reference_stats_sql = sql.split(
        "WITH grouped AS MATERIALIZED (", 1
    )[1].split("WITH daily_check AS (", 1)[0]

    assert len(re.findall(r"percentile_cont\s*\(", reference_stats_sql)) == 2
    assert not re.search(
        r"percentile_cont\s*\(\s*0\.", reference_stats_sql
    )
    assert reference_stats_sql.count("::double precision[]") == 2


def test_timeseries_limits_pegel_scan_to_evaluable_station_scope() -> None:
    sql = _read_data_script("mv_timeseries.sql")
    station_scope_sql = sql.split(
        "), pegel_station_scope AS MATERIALIZED (", 1
    )[1].split("), pegel_hourly AS MATERIALIZED (", 1)[0]
    pegel_hourly_sql = sql.split(
        "), pegel_hourly AS MATERIALIZED (", 1
    )[1].split("), outage_hour_source AS MATERIALIZED (", 1)[0]

    assert "SELECT DISTINCT" in station_scope_sql
    assert (
        "geo.nearest_station_number::text AS pegel_nr" in station_scope_sql
    )
    assert (
        "FROM geo.evaluable_power_plant_gauge_station_matches geo"
        in station_scope_sql
    )
    assert "WHERE geo.nearest_station_number IS NOT NULL" in station_scope_sql
    assert "JOIN pegel_station_scope scope" in pegel_hourly_sql
    assert "ON scope.pegel_nr = p.pegel_nr::text" in pegel_hourly_sql


def test_repaired_source_gate_checks_raw_and_persisted_contracts() -> None:
    sql = _read_data_script("validate_repaired_sources_before_model_rebuild.sql")

    required_fragments = (
        "RAISE EXCEPTION",
        "entsoe.week_ahead_load_forecast",
        "min_forecasted_load_mw",
        "max_forecasted_load_mw",
        "entsoe.day_ahead_load_processed",
        "forecast.solar_forecast_mw IS NULL",
        "forecast.wind_offshore_forecast_mw IS NULL",
        "forecast.wind_onshore_forecast_mw IS NULL",
        "price_eur_mwh IS NULL",
        "jsonb_each(to_jsonb(generation) - 'timestamp')",
        "derived.residual_load_mw",
        "derived.price_eur_mwh IS DISTINCT FROM expected.price_eur_mwh",
        "open_meteo.historical_rows_without_forecast",
        "open_meteo.historical_weather_forecast_synth",
        "pegel_online.water_level_history_interpolated_15_min",
        "pegel_online.water_level_reference_stats_monthly",
        "pegel_online.stations_with_sufficient_water_level_history_15min",
        "geo.power_plant_gauge_station_matches",
        "smard.power_plant_generation",
        "smard.power_plant_name_matches",
        "smard.accepted_power_plant_name_matches",
        "SMARD accepted-match view is missing",
        "SMARD match table must preserve primary key",
        "SMARD accepted-match view duplicates",
        "date_bin(",
    )

    for fragment in required_fragments:
        assert fragment in sql

    assert "Europe/Brussels" not in sql
    assert "TIMESTAMPTZ '2015-01-01 00:00:00+00'" in sql
    assert "TIMESTAMPTZ '2015-01-05 00:00:00 Europe/Berlin'" in sql
    assert "TIMESTAMPTZ '2025-10-01 00:00:00 Europe/Berlin'" in sql
    assert "IS DISTINCT FROM ROW" in sql
    assert "source_lat" not in sql
    assert "source_lon" not in sql


def test_routine_source_gate_covers_outage_rebap_and_holiday_contracts() -> None:
    sql = _read_data_script("validate_repaired_sources_before_model_rebuild.sql")
    routine_exit = sql.index("current_setting('pipeline.full_source_audit', true)")
    routine_sql = sql[:routine_exit]

    for relation_name in (
        "entsoe.unavailability_metadata",
        "entsoe.unavailability_periods",
        "market.rebap_imbalance_prices",
        "ref.german_holidays",
    ):
        assert f"'{relation_name}'" in routine_sql

    rebap_start = routine_sql.index("-- reBAP is a realized quarter-hour source")
    holiday_start = routine_sql.index("-- Holidays are a sparse event calendar")
    outage_start = routine_sql.index("-- Outage tables retain optional source fields")
    rebap_sql = routine_sql[rebap_start:holiday_start]
    holiday_sql = routine_sql[holiday_start:outage_start]
    outage_sql = routine_sql[outage_start:]

    for fragment in (
        "exact three-column type/order contract",
        "must preserve primary key (timestamp)",
        "date_bin(",
        "INTERVAL '15 minutes'",
        "TIMESTAMPTZ '1970-01-01 00:00:00+00'",
        'count(DISTINCT "timestamp") FILTER',
        "TIMESTAMPTZ '2015-01-01 00:00:00+01'",
        "TIMESTAMPTZ '2026-01-01 00:00:00+01'",
        "rebap_preis IS NULL",
        "nrv_saldo_mw IS NOT NULL",
        "native NRV NULLs alone are allowed",
    ):
        assert fragment in rebap_sql
    assert "nrv_saldo_mw IS NULL" not in rebap_sql

    for fragment in (
        "exact six-column type/order contract",
        "character varying(2)",
        "holiday_type NOT IN ('fixed', 'movable')",
        "scope NOT IN ('national', 'state')",
        "GROUP BY holiday_date, bundesland",
        "generate_series(2016, 2025)",
        "coverage.state_count, 0) <> 16",
        "coverage.bundesland_count, 0) <> 16",
    ):
        assert fragment in holiday_sql

    for fragment in (
        "ENTSO-E outage sources have",
        "entsoe.unavailability_metadata must preserve primary key",
        "entsoe.unavailability_periods must preserve primary key",
        "WITH latest_unplanned AS MATERIALIZED",
        "newer.revision_number > metadata.revision_number",
        "metadata.business_type = 'Unplanned outage'",
        "JOIN geo.evaluable_power_plant_gauge_station_matches evaluable",
        "period.period_end > period.period_start",
        "period.period_end <= period.period_start",
        "period.period_start >= TIMESTAMPTZ '2015-01-01 00:00:00+01'",
        "no valid latest-revision unplanned study-period start",
        "relevant to evaluable warm-up/study resources",
    ):
        assert fragment in outage_sql
    assert "orphan" not in outage_sql.lower()


def test_routine_source_gate_fails_closed_on_smard_generation_contract() -> None:
    sql = _read_data_script("validate_repaired_sources_before_model_rebuild.sql")
    routine_exit = sql.index("current_setting('pipeline.full_source_audit', true)")
    routine_sql = sql[:routine_exit]
    smard_start = routine_sql.index(
        "WITH required_columns(ordinal_position, column_name, data_type) AS (",
        routine_sql.index("'smard.power_plant_generation'"),
    )
    smard_end = routine_sql.index(
        "WITH required_columns(\n        ordinal_position,",
        smard_start,
    )
    smard_sql = routine_sql[smard_start:smard_end]

    for fragment in (
        "exact four-column type/order contract",
        "(1, 'Timestamp', 'timestamp with time zone')",
        "(2, 'Kraftwerk', 'text')",
        "(3, 'Block', 'text')",
        "(4, 'Leistung_MW', 'double precision')",
        "must preserve primary key (Timestamp, Kraftwerk, Block)",
        "WITH ORDINALITY AS key_column(attnum, ordinality)",
        "ARRAY['Timestamp', 'Kraftwerk', 'Block']::text[]",
        "INTERVAL '15 minutes'",
        '"Leistung_MW" IS NULL',
        '"Leistung_MW"::text IN (\'NaN\', \'Infinity\', \'-Infinity\')',
        "absolute quarter-hour/non-null/finite source contract",
    ):
        assert fragment in smard_sql


def test_full_source_gate_fails_closed_on_pegel_water_history_contract() -> None:
    sql = _read_data_script("validate_repaired_sources_before_model_rebuild.sql")
    pegel_start = sql.index(
        "WITH required_columns(\n        ordinal_position,",
        sql.index("FROM open_meteo.historical_rows_without_forecast source"),
    )
    pegel_end = sql.index("WITH expected AS (", pegel_start)
    pegel_sql = sql[pegel_start:pegel_end]

    for fragment in (
        "exact three-column type/order/nullability contract",
        "(1, 'timestamp', 'timestamp with time zone', false)",
        "(2, 'pegel_nr', 'character varying(50)', false)",
        "(3, 'value', 'numeric', true)",
        "must preserve primary key (pegel_nr, timestamp)",
        "ARRAY['pegel_nr', 'timestamp']::text[]",
        "INTERVAL '15 minutes'",
        "pegel_nr !~ '^[0-9]{1,50}$'",
        "value IS NULL",
        "value::text IN ('NaN', 'Infinity', '-Infinity')",
        "absolute quarter-hour/station/non-null/finite source contract",
    ):
        assert fragment in pegel_sql


def test_entsoe_refresh_covers_every_persisted_raw_source_transform() -> None:
    sql = _read_data_script("refresh_entsoe_source_materializations.sql")
    relation_names = (
        "entsoe.day_ahead_load_processed",
        "entsoe.day_ahead_prices_15min",
    )

    positions = [
        sql.index(f"REFRESH MATERIALIZED VIEW {name}") for name in relation_names
    ]

    assert positions == sorted(positions)


def test_workflow_requires_explicit_source_refresh_and_full_gate_before_rebuild() -> None:
    workflow = PROJECT_ROOT.joinpath("docs/workflow_reference.md").read_text(
        encoding="utf-8"
    )
    rebap_command = "python -m data_pipelines.netztransparenz.import_rebap"
    entsoe_refresh_command = (
        "python -m data_pipelines.postgres.tools.run_sql_script "
        "src/data_pipelines/postgres/source_preparation/"
        "refresh_entsoe_source_materializations.sql"
    )
    full_gate_command = (
        "python -m data_pipelines.postgres.tools.run_sql_script "
        "src/data_pipelines/postgres/source_preparation/"
        "validate_repaired_sources_before_model_rebuild.sql --full-source-audit"
    )
    rebuild_command = (
        "python -m data_pipelines.postgres.model_views.rebuild_model_views "
        "--with-outage-views"
    )

    positions = [
        workflow.index(command)
        for command in (
            rebap_command,
            entsoe_refresh_command,
            full_gate_command,
            rebuild_command,
        )
    ]
    assert positions == sorted(positions)
    assert "Neither model rebuild runner performs this\nimport automatically." in workflow


def test_workflow_bootstraps_current_schema_before_writers_and_rebuilds() -> None:
    workflow = PROJECT_ROOT.joinpath("docs/workflow_reference.md").read_text(
        encoding="utf-8"
    )
    smard_bootstrap = (
        "src/data_pipelines/postgres/source_preparation/"
        "bootstrap_smard_power_plant_generation.sql"
    )
    pegel_bootstrap = (
        "src/data_pipelines/postgres/source_preparation/"
        "bootstrap_pegel_water_level_history.sql"
    )
    smard_match_bootstrap = (
        "src/data_pipelines/postgres/matching/"
        "bootstrap_smard_match_contract.sql"
    )
    open_meteo_state_bootstrap = (
        "src/data_pipelines/postgres/source_preparation/"
        "bootstrap_open_meteo_historical_sync_state.sql"
    )

    assert workflow.index(smard_bootstrap) < workflow.index(
        "python -m data_pipelines.smard.import_generation_time_series"
    )
    assert workflow.index(pegel_bootstrap) < workflow.index(
        "python -m data_pipelines.pegel_online.web_scraper.water_levels_webscraper --download"
    )
    assert workflow.index(smard_match_bootstrap) < workflow.index(
        "python -m data_pipelines.postgres.matching.build_smard_name_matches"
    )
    assert workflow.index(open_meteo_state_bootstrap) < workflow.index(
        "python -m data_pipelines.open_meteo.api.historical_weather --resource-eic"
    )


def test_open_meteo_rebuild_and_gate_use_direct_data_contracts() -> None:
    rebuild_source = _data_script_path("rebuild_open_meteo_views.py").read_text(
        encoding="utf-8"
    )
    validation_sql = _read_data_script(
        "validate_repaired_sources_before_model_rebuild.sql"
    )

    assert "hashtextextended" not in rebuild_source
    assert "hashtextextended" not in validation_sql
    assert "refresh_metadata" not in rebuild_source
    assert "refresh_metadata" not in validation_sql
    assert "open_meteo.forecast_error_features is stale" in validation_sql
    assert "Synthetic weather keys differ from the inference source" in validation_sql


def test_open_meteo_feature_labels_preserve_missing_errors() -> None:
    rebuild_source = _data_script_path("rebuild_open_meteo_views.py").read_text(
        encoding="utf-8"
    )

    assert "COALESCE(m.{quote_identifier(f'{column}_error')}, 0" not in rebuild_source
    assert "f\"m.{quote_identifier(f'{column}_error')} \"" in rebuild_source


def test_synthetic_forecast_sanitization_preserves_hourly_nulls() -> None:
    sql = _read_data_script("mv_timeseries.sql")
    sanitized = sql.split("WITH synthetic_weather_sanitized AS MATERIALIZED (", 1)[
        1
    ].split("), synthetic_weather_prepared AS MATERIALIZED (", 1)[0]
    one_sided_columns = (
        "hourly_et0_fao_evapotranspiration",
        "hourly_rain",
        "hourly_snowfall",
        "hourly_snow_depth",
        "hourly_wind_speed_10m",
        "hourly_soil_moisture_0_to_7cm",
        "hourly_soil_moisture_7_to_28cm",
        "hourly_soil_moisture_28_to_100cm",
        "hourly_soil_moisture_100_to_255cm",
    )
    bounded_percent_columns = (
        "hourly_relative_humidity_2m",
        "hourly_cloud_cover",
    )
    passthrough_columns = (
        "hourly_temperature_2m",
        "hourly_dew_point_2m",
        "hourly_soil_temperature_0_to_7cm",
        "hourly_soil_temperature_7_to_28cm",
        "hourly_soil_temperature_28_to_100cm",
        "hourly_soil_temperature_100_to_255cm",
    )

    for column in one_sided_columns:
        assert (
            f"CASE WHEN w_1.{column} IS NULL THEN NULL::double precision "
            f"ELSE GREATEST(w_1.{column}, 0::double precision) END AS {column}"
            in sanitized
        )
    for column in bounded_percent_columns:
        assert (
            f"CASE WHEN w_1.{column} IS NULL THEN NULL::double precision "
            f"ELSE LEAST(GREATEST(w_1.{column}, 0::double precision), "
            f"100::double precision) END AS {column}" in sanitized
        )
    for column in passthrough_columns:
        assert f"w_1.{column}," in sanitized

    for column in (
        *one_sided_columns,
        *bounded_percent_columns,
        *passthrough_columns,
    ):
        assert f"COALESCE(w_1.{column}" not in sanitized

    assert "synthetic_weather_sanitized.daily_weather_code," in sql
    assert "synthetic_weather_sanitized.daily_sunshine_duration," in sql
    assert "synthetic_weather_sanitized.daily_shortwave_radiation_sum," in sql
    assert "max(synthetic_weather_sanitized.daily_weather_code)" not in sql
    assert "max(synthetic_weather_sanitized.hourly_weather_code)" not in sql
    assert "max(synthetic_weather_sanitized.daily_sunshine_duration)" not in sql
    assert (
        "max(synthetic_weather_sanitized.daily_shortwave_radiation_sum)"
        not in sql
    )
    assert "count(synth.daily_weather_code) <> count(*)" in sql
    assert "count(DISTINCT ROW(" in sql
    assert "synth.daily_weather_code," in sql
    assert "synth.daily_sunshine_duration," in sql
    assert "synth.daily_shortwave_radiation_sum" in sql
    assert "AT TIME ZONE 'Europe/Berlin'" in sql
    assert (
        "PARTITION BY synthetic_weather_sanitized.resource_eic, "
        "synthetic_weather_sanitized.date"
    ) in sql


def test_retrospective_timeseries_and_source_gate_exclude_current_forecast() -> None:
    timeseries_sql = _read_data_script("mv_timeseries.sql")
    gate_sql = _read_data_script("validate_repaired_sources_before_model_rebuild.sql")
    current_relation = re.compile(r"open_meteo\.forecast(?![A-Za-z0-9_])")
    forecast_union = timeseries_sql.split(
        "), weather_forecast_union AS MATERIALIZED (", 1
    )[1].split("), weather_forecast_daily AS MATERIALIZED (", 1)[0]

    assert current_relation.search(timeseries_sql) is None
    assert current_relation.search(gate_sql) is None
    assert "SELECT 1 AS source_priority" in forecast_union
    assert "SELECT 2 AS source_priority" in forecast_union
    assert "SELECT 3 AS source_priority" not in forecast_union
    assert "FROM open_meteo.historical_weather_forecast w_1" in forecast_union
    assert "FROM synthetic_weather_prepared w_1" in forecast_union
    assert "forecast_timestamp" not in forecast_union
    assert (
        "ORDER BY weather_forecast_union.resource_eic, "
        'weather_forecast_union."timestamp", '
        "weather_forecast_union.source_priority" in timeseries_sql
    )


def test_observed_weather_sanitization_preserves_all_source_nulls() -> None:
    sql = _read_data_script("mv_timeseries.sql")
    sanitized = sql.split("), real_weather_hourly AS MATERIALIZED (", 1)[1].split(
        "), panel_hours AS MATERIALIZED (", 1
    )[0]
    one_sided_columns = (
        "hourly_et0_fao_evapotranspiration",
        "hourly_rain",
        "hourly_snowfall",
        "hourly_snow_depth",
        "hourly_wind_speed_10m",
        "hourly_soil_moisture_0_to_7cm",
        "hourly_soil_moisture_7_to_28cm",
        "hourly_soil_moisture_28_to_100cm",
        "hourly_soil_moisture_100_to_255cm",
        "daily_sunshine_duration",
        "daily_precipitation_sum",
        "daily_rain_sum",
        "daily_snowfall_sum",
        "daily_shortwave_radiation_sum",
        "daily_et0_fao_evapotranspiration",
        "daily_wind_speed_10m_max",
    )
    bounded_percent_columns = (
        "hourly_relative_humidity_2m",
        "hourly_cloud_cover",
    )
    passthrough_columns = (
        "hourly_temperature_2m",
        "hourly_dew_point_2m",
        "hourly_weather_code",
        "hourly_soil_temperature_0_to_7cm",
        "hourly_soil_temperature_7_to_28cm",
        "hourly_soil_temperature_28_to_100cm",
        "hourly_soil_temperature_100_to_255cm",
        "daily_weather_code",
        "daily_temperature_2m_mean",
        "daily_temperature_2m_max",
        "daily_temperature_2m_min",
        "daily_sunrise",
        "daily_sunset",
    )
    sanitized_lines = {line.strip().rstrip(",") for line in sanitized.splitlines()}

    for column in one_sided_columns:
        assert (
            f"CASE WHEN w_1.{column} IS NULL THEN NULL::double precision "
            f"ELSE GREATEST(w_1.{column}, 0::double precision) END AS {column}"
            in sanitized
        )
    for column in bounded_percent_columns:
        assert (
            f"CASE WHEN w_1.{column} IS NULL THEN NULL::double precision "
            f"ELSE LEAST(GREATEST(w_1.{column}, 0::double precision), "
            f"100::double precision) END AS {column}" in sanitized
        )
    for column in passthrough_columns:
        assert (
            f"w_1.{column}" in sanitized_lines
            or f"w_1.{column} AS {column}" in sanitized_lines
        )

    assert "COALESCE(w_1." not in sanitized


def test_routine_gate_validates_used_historical_forecast_lead_values() -> None:
    sql = _read_data_script("validate_repaired_sources_before_model_rebuild.sql")
    gate_start = sql.index("-- Match analytics.timeseries source priority")
    gate_end = sql.index("IF has_invalid_forecast_weather THEN", gate_start)
    gate_sql = sql[gate_start:gate_end]
    routine_exit = sql.index("current_setting('pipeline.full_source_audit', true)")
    checked_columns = (
        "hourly_temperature_2m",
        "hourly_et0_fao_evapotranspiration",
        "hourly_rain",
        "hourly_snowfall",
        "hourly_snow_depth",
        "hourly_dew_point_2m",
        "hourly_relative_humidity_2m",
        "hourly_cloud_cover",
        "hourly_wind_speed_10m",
        "hourly_soil_temperature_0_to_7cm",
        "hourly_soil_moisture_0_to_7cm",
        "hourly_soil_moisture_7_to_28cm",
        "hourly_soil_temperature_7_to_28cm",
        "hourly_soil_moisture_28_to_100cm",
        "hourly_soil_moisture_100_to_255cm",
        "hourly_soil_temperature_28_to_100cm",
        "hourly_soil_temperature_100_to_255cm",
    )

    assert gate_start < routine_exit
    assert "WITH study_forecast_lead_sources AS NOT MATERIALIZED" in gate_sql
    assert "FROM open_meteo.historical_weather_forecast AS historical" in gate_sql
    assert "FROM open_meteo.historical_weather_forecast_synth AS synthetic" in gate_sql
    assert "AND NOT EXISTS (" in gate_sql
    assert "FROM open_meteo.historical_weather_forecast AS priority_one" in gate_sql
    assert "priority_one.resource_eic = synthetic.resource_eic" in gate_sql
    assert 'priority_one."timestamp" = synthetic."timestamp"' in gate_sql
    assert gate_sql.count("TIMESTAMPTZ '2016-01-01 00:00:00 Europe/Berlin'") == 2
    assert gate_sql.count("TIMESTAMPTZ '2026-01-01 00:00:00 Europe/Berlin'") == 2
    assert "SELECT EXISTS (" in gate_sql
    assert "hourly_weather_code" not in gate_sql
    assert "FROM open_meteo.forecast AS" not in gate_sql

    for column in checked_columns:
        assert gate_sql.count(f"source.{column} IS NULL") == 1
        assert (
            gate_sql.count(f"source.{column}::text IN ('NaN', 'Infinity', '-Infinity')")
            == 1
        )


def test_preflight_uses_haversine_as_the_only_nearest_station_order() -> None:
    sql = _read_data_script("validate_repaired_sources_before_model_rebuild.sql")
    geo_start = sql.index("WITH opsd_enrichment AS (")
    nearest_section = sql[sql.index("CROSS JOIN LATERAL (", geo_start) :]
    nearest_section = nearest_section[: nearest_section.index("LIMIT 1")]

    assert "candidate.distance_to_station_km" in nearest_section
    assert "candidate.number" in nearest_section
    assert "candidate.uuid" in nearest_section
    assert "asin(" in nearest_section
    assert "sqrt(" in nearest_section
    assert "acos(" not in nearest_section
    assert "GREATEST(" in nearest_section
    assert "0.0::double precision" in nearest_section
    assert "1.0::double precision" in nearest_section


def test_preflight_checks_exact_source_keys_and_values() -> None:
    sql = _read_data_script("validate_repaired_sources_before_model_rebuild.sql")

    for fragment in (
        'EXCEPT SELECT resource_eic, "timestamp" FROM actual',
        "date IS DISTINCT FROM (\"timestamp\" AT TIME ZONE 'Europe/Berlin')::date",
        "(field.key || '_error')",
        "(field.value #>> '{}')::double precision",
        "first_value(local_offset)",
        "actual.status IS DISTINCT FROM expected.status",
        "to_jsonb(actual) IS DISTINCT FROM to_jsonb(expected)",
        "Synthetic weather row count does not match its inference source",
        "Synthetic weather keys differ from the inference source",
    ):
        assert fragment in sql

    assert "forecast_timestamp >= CURRENT_TIMESTAMP" not in sql
    assert "forecast_timestamp <= CURRENT_TIMESTAMP" not in sql
    assert "forecast_timestamp < CURRENT_TIMESTAMP" not in sql
    assert "forecast_timestamp > CURRENT_TIMESTAMP" not in sql

    routine_exit = sql.index("current_setting('pipeline.full_source_audit', true)")
    exhaustive_entsoe_checks = sql.index("FROM entsoe.week_ahead_load_forecast")
    assert routine_exit < exhaustive_entsoe_checks
    assert "Routine source preflight passed" in sql[:exhaustive_entsoe_checks]
    assert (
        "Synthetic weather row count does not match its inference source"
        in sql[:exhaustive_entsoe_checks]
    )

    forecast_source = (
        PROJECT_ROOT
        / "src"
        / "data_pipelines"
        / "open_meteo"
        / "api"
        / "weather_forecast.py"
    ).read_text(encoding="utf-8")
    assert "MAX_FORECAST_LEAD_HOURS = 168" in forecast_source
    assert "FORECAST_HOURS = MAX_FORECAST_LEAD_HOURS + 1" in forecast_source
    assert "DAILY_FORECAST_DAYS = 9" in forecast_source
    assert '"forecast_hours": FORECAST_HOURS' in forecast_source
    assert '"forecast_days": DAILY_FORECAST_DAYS' in forecast_source


def test_optional_current_forecast_validator_owns_snapshot_contract() -> None:
    sql = _read_data_script("validate_current_open_meteo_forecast.sql")
    current_relation = re.compile(r"open_meteo\.forecast(?![A-Za-z0-9_])")
    checked_columns = (
        "hourly_temperature_2m",
        "hourly_et0_fao_evapotranspiration",
        "hourly_rain",
        "hourly_snowfall",
        "hourly_snow_depth",
        "hourly_dew_point_2m",
        "hourly_relative_humidity_2m",
        "hourly_cloud_cover",
        "hourly_wind_speed_10m",
        "hourly_soil_temperature_0_to_7cm",
        "hourly_soil_moisture_0_to_7cm",
        "hourly_soil_moisture_7_to_28cm",
        "hourly_soil_temperature_7_to_28cm",
        "hourly_soil_moisture_28_to_100cm",
        "hourly_soil_moisture_100_to_255cm",
        "hourly_soil_temperature_28_to_100cm",
        "hourly_soil_temperature_100_to_255cm",
    )

    assert current_relation.search(sql) is not None
    for fragment in (
        "Optional validation for the operational current Open-Meteo snapshot",
        "to_regclass('open_meteo.forecast') IS NULL",
        "to_regclass('geo.resource_locations') IS NULL",
        "daily_weather_code IS NULL",
        "date IS DISTINCT FROM (\"timestamp\" AT TIME ZONE 'Europe/Berlin')::date",
        "count(DISTINCT weather.forecast_timestamp) AS run_count",
        "WHERE runs.run_count = 1",
        "AND runs.start_timestamp IS NOT NULL",
        "INTERVAL '168 hours'",
        "row_count <> 169",
        "timestamp_count <> 169",
        "end_timestamp IS DISTINCT FROM start_timestamp + INTERVAL '168 hours'",
        "start_timestamp < date_trunc('hour', forecast_timestamp) - INTERVAL '1 hour'",
        "start_timestamp > date_trunc('hour', forecast_timestamp)",
        "single-run 169-hour UTC key contract",
        "Current Open-Meteo forecast validation passed",
    ):
        assert fragment in sql

    for column in checked_columns:
        assert sql.count(f"{column} IS NULL") == 1
        assert sql.count(f"{column}::text IN ('NaN', 'Infinity', '-Infinity')") == 1

    assert "hourly_weather_code" not in sql
    assert "forecast_timestamp >= CURRENT_TIMESTAMP" not in sql
    assert "forecast_timestamp <= CURRENT_TIMESTAMP" not in sql
    assert "forecast_timestamp < CURRENT_TIMESTAMP" not in sql
    assert "forecast_timestamp > CURRENT_TIMESTAMP" not in sql


def test_smard_match_builder_leaves_acceptance_to_database_contract() -> None:
    python_source = _read_data_script("build_smard_name_matches.py")
    assert "--min-score" not in python_source
    assert '"accepted_by_policy": int(' not in python_source
    assert '"runner_up_score": evidence.runner_up_score' in python_source
    assert '"candidate_count": len(candidates)' in python_source


def test_outage_view_script_leaves_transaction_control_to_python() -> None:
    sql = _read_data_script("create_entsoe_unavailability_views.sql")
    assert "BEGIN;" not in sql
    assert "COMMIT;" not in sql
