from __future__ import annotations

from pathlib import Path
import re


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
DATA_SCRIPTS_DIR = (
    PROJECT_ROOT / "src" / "data_pipelines" / "postgres" / "model_views"
)
SOURCE_PREPARATION_SCRIPTS_DIR = (
    PROJECT_ROOT / "src" / "data_pipelines" / "postgres" / "source_preparation"
)

ANALYTICS_TARGET_PREFIXES = (
    "new_unplanned_outage_start_next_",
    "unplanned_outage_active_next_",
)

OBSERVED_FUTURE_FEATURE_MARKERS = (
    "_lead_",
    "_avg_next_",
    "_min_next_",
    "_max_next_",
    "_stddev_next_",
    "_sum_next_",
    "_delta_next_",
)

OBSERVED_FULL_DAY_WEATHER_COLUMNS = {
    "daily_weather_code",
    "daily_temperature_2m_mean",
    "daily_temperature_2m_max",
    "daily_temperature_2m_min",
    "daily_sunshine_duration",
    "daily_precipitation_sum",
    "daily_rain_sum",
    "daily_snowfall_sum",
    "daily_shortwave_radiation_sum",
    "daily_et0_fao_evapotranspiration",
    "daily_wind_speed_10m_max",
}

FORECAST_HOURLY_WEATHER_COLUMNS = (
    "hourly_temperature_2m",
    "hourly_et0_fao_evapotranspiration",
    "hourly_rain",
    "hourly_snowfall",
    "hourly_snow_depth",
    "hourly_dew_point_2m",
    "hourly_relative_humidity_2m",
    "hourly_weather_code",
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
FORECAST_VALID_TIME_LEAD_HOURS = (1, 2, 4, 8, 16, 32, 64, 96, 168)
FORECAST_WEATHER_LEAD_COLUMNS = tuple(
    f"forecast_{column}_lead_{horizon}h"
    for column in FORECAST_HOURLY_WEATHER_COLUMNS
    for horizon in FORECAST_VALID_TIME_LEAD_HOURS
)
FORECAST_DAILY_WEATHER_COLUMNS = (
    "forecast_daily_weather_code",
    "forecast_daily_temperature_2m_mean",
    "forecast_daily_temperature_2m_max",
    "forecast_daily_temperature_2m_min",
    "forecast_daily_sunshine_duration",
    "forecast_daily_precipitation_sum",
    "forecast_daily_rain_sum",
    "forecast_daily_snowfall_sum",
    "forecast_daily_shortwave_radiation_sum",
    "forecast_daily_et0_fao_evapotranspiration",
    "forecast_daily_wind_speed_10m_max",
)
OBSERVED_MULTISCALE_LEAD_HOURS = (1, 2, 4, 8, 16, 32, 64, 96, 168)
OBSERVED_HOURLY_WEATHER_COLUMNS = (
    "hourly_temperature_2m",
    "hourly_et0_fao_evapotranspiration",
    "hourly_rain",
    "hourly_snowfall",
    "hourly_snow_depth",
    "hourly_dew_point_2m",
    "hourly_relative_humidity_2m",
    "hourly_weather_code",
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
OBSERVED_MULTISCALE_LEAD_BASE_COLUMNS = (
    "pegel_wert",
    *OBSERVED_HOURLY_WEATHER_COLUMNS,
)
OBSERVED_MULTISCALE_LEAD_COLUMNS = tuple(
    f"{column}_lead_{horizon}h"
    for column in OBSERVED_MULTISCALE_LEAD_BASE_COLUMNS
    for horizon in OBSERVED_MULTISCALE_LEAD_HOURS
)

FULL_SAMPLE_PEGEL_REFERENCE_COLUMNS = {
    "pegel_relativer_rang",
    "monthly_quantile_class",
    "overall_quantile_class",
}

ACTUAL_GENERATION_COLUMNS = {
    "actual_generation_biomass",
    "actual_generation_brown_coal",
    "actual_generation_coal_gas",
    "actual_generation_gas",
    "actual_generation_hard_coal",
    "actual_generation_oil",
    "actual_generation_geothermal",
    "actual_generation_hydro_pumped_storage",
    "actual_generation_hydro_run_of_river",
    "actual_generation_hydro_reservoir",
    "actual_generation_nuclear",
    "actual_generation_solar",
    "actual_generation_waste",
    "actual_generation_wind_offshore",
    "actual_generation_wind_onshore",
    "actual_generation_other",
    "actual_generation_other_renewable",
}

ALLOWED_CONTEXT_COLUMNS = {
    "resource_eic",
    "state",
    "lat",
    "lon",
    "nearest_station_number",
    "distance_to_station_km",
    "psr_type",
    "nominal_power_mw",
    "asset_age_years",
}

FORBIDDEN_METADATA_COLUMNS = {
    "commissioned_on",
    "decommissioned_on",
    "last_entsoe_unplanned_outage_at",
    "resource_name",
    "geo_resource_name",
    "gen_unit_eic",
    "gen_unit_name",
    "name_bnetza",
    "company",
    "outage_m_rid",
    "outage_created_at",
    "outage_resource_name",
    "nearest_station_uuid",
    "nearest_station_shortname",
    "nearest_station_longname",
    "nearest_station_km",
    "nearest_station_agency",
    "nearest_station_longitude",
    "nearest_station_latitude",
    "pegel_online_wasserstand_m",
    "pegel_online_wassertemperatur_c",
    "pegel_online_lufttemperatur_c",
}

VIEW_SELECT_RE = re.compile(
    r"CREATE VIEW\s+ml\.known_futures\s+AS\s+SELECT(?P<select>.*?)"
    r"\nFROM\s+analytics\.timeseries_features\s+AS\s+features",
    re.IGNORECASE | re.DOTALL,
)
SELECT_COLUMN_RE = re.compile(
    r'^\s*"(?P<source>[^"]+)"(?:\s+AS\s+"(?P<alias>[^"]+)")?,?\s*$',
    re.IGNORECASE,
)


def _view_output_columns(sql_file_name: str) -> set[str]:
    sql_text = (DATA_SCRIPTS_DIR / sql_file_name).read_text(encoding="utf-8")
    match = VIEW_SELECT_RE.search(sql_text)
    assert match is not None, f"Could not parse SELECT list from {sql_file_name}"

    columns: set[str] = set()
    for line in match.group("select").splitlines():
        column_match = SELECT_COLUMN_RE.match(line)
        if column_match is None:
            continue
        columns.add(column_match.group("alias") or column_match.group("source"))
    return columns


def _named_view_output_columns(
    sql_file_name: str,
    *,
    view_name: str,
    source_relation: str,
) -> set[str]:
    sql_text = (DATA_SCRIPTS_DIR / sql_file_name).read_text(encoding="utf-8")
    view_select_re = re.compile(
        rf"CREATE VIEW\s+{re.escape(view_name)}\s+AS\s+SELECT"
        rf"(?P<select>.*?)\nFROM\s+",
        re.IGNORECASE | re.DOTALL,
    )
    match = view_select_re.search(sql_text)
    assert match is not None, f"Could not parse SELECT list for {view_name}"
    statement_tail = sql_text[match.end() :].split(";", 1)[0]
    assert statement_tail.startswith(source_relation), (
        f"Expected {view_name} to select from {source_relation}"
    )

    columns: set[str] = set()
    for line in match.group("select").splitlines():
        column_match = SELECT_COLUMN_RE.match(line)
        if column_match is not None:
            columns.add(column_match.group("alias") or column_match.group("source"))
    return columns


def _named_view_output_column_sequence(
    sql_file_name: str,
    *,
    view_name: str,
    source_relation: str,
) -> list[str]:
    sql_text = (DATA_SCRIPTS_DIR / sql_file_name).read_text(encoding="utf-8")
    view_select_re = re.compile(
        rf"CREATE VIEW\s+{re.escape(view_name)}\s+AS\s+SELECT"
        rf"(?P<select>.*?)\nFROM\s+",
        re.IGNORECASE | re.DOTALL,
    )
    match = view_select_re.search(sql_text)
    assert match is not None, f"Could not parse SELECT list for {view_name}"
    statement_tail = sql_text[match.end() :].split(";", 1)[0]
    assert statement_tail.startswith(source_relation), (
        f"Expected {view_name} to select from {source_relation}"
    )

    columns: list[str] = []
    for line in match.group("select").splitlines():
        column_match = SELECT_COLUMN_RE.match(line)
        if column_match is not None:
            columns.append(column_match.group("alias") or column_match.group("source"))
    return columns


def _named_view_statement(sql_text: str, view_name: str) -> str:
    match = re.search(
        rf"CREATE VIEW\s+{re.escape(view_name)}\s+AS\s+",
        sql_text,
        re.IGNORECASE,
    )
    assert match is not None, f"Could not find definition for {view_name}"
    return sql_text[match.start() :].split(";", 1)[0]


def _has_future_marker(column: str) -> bool:
    return "_lead_" in column or "_next_" in column


def _is_analytics_target_column(column: str) -> bool:
    return column.startswith(ANALYTICS_TARGET_PREFIXES)


def _is_outage_or_availability_future_proxy(column: str) -> bool:
    if not _has_future_marker(column) or _is_analytics_target_column(column):
        return False
    return column.startswith(("unplanned_outage", "outage_", "available_mw"))


def test_context_metadata_contract_for_model_views() -> None:
    columns = _view_output_columns("v_model_information_sets.sql")

    assert ALLOWED_CONTEXT_COLUMNS <= columns
    assert not sorted(FORBIDDEN_METADATA_COLUMNS & columns)


def test_hybrid_availability_and_event_payloads_are_excluded_from_model_views() -> None:
    required_columns = {
        "rebap_preis",
        "nrv_saldo_mw",
        *ACTUAL_GENERATION_COLUMNS,
    }
    forbidden_availability = {
        "available_mw",
        "available_mw_percent",
        "available_mw_lag_1h",
        "available_mw_percent_lag_1h",
        "outage_event_active",
        "outage_business_type",
        "outage_nominal_power_mw",
        "outage_available_power_mw",
        "outage_capacity_consistent",
        "outage_unavailable_power_mw",
        "outage_available_power_percent",
    }

    columns = _view_output_columns("v_model_information_sets.sql")

    assert required_columns <= columns
    assert not forbidden_availability & columns


def test_analytics_view_keeps_general_leads_but_no_outage_proxy_future_features() -> (
    None
):
    columns = _view_output_columns("v_model_information_sets.sql")

    assert {
        "pegel_wert_lead_96h",
        "hourly_temperature_2m_lead_168h",
        "actual_generation_gas_lead_1h",
        "rebap_preis_avg_next_24h",
        "nrv_saldo_mw_avg_next_24h",
    } <= columns
    assert {
        "new_unplanned_outage_start_next_0_1h",
        "unplanned_outage_active_next_96_168h",
    } <= columns

    violations = sorted(
        column for column in columns if _is_outage_or_availability_future_proxy(column)
    )

    assert not violations


def test_known_at_t_excludes_observed_future_predictors_but_retains_targets() -> None:
    columns = _named_view_output_columns(
        "v_model_information_sets.sql",
        view_name="ml.known_at_t",
        source_relation="ml.known_futures",
    )

    assert {
        "new_unplanned_outage_start_next_0_1h",
        "unplanned_outage_active_next_96_168h",
        "psr_type",
        "nominal_power_mw",
        "asset_age_years",
        "pegel_wert_station_causal_zscore",
        "pegel_wert_delta_prev_24h",
        "pegel_wert_delta_prev_72h",
        "day_ahead_residual_load_share",
        "has_observed_prior_unplanned_outage_start",
        "has_observed_prior_unplanned_outage_end",
    } <= columns
    assert not {"available_mw", "available_mw_percent"} & columns
    assert not {"daily_sunrise", "daily_sunset"} & columns
    assert not OBSERVED_FULL_DAY_WEATHER_COLUMNS & columns
    assert set(FORECAST_DAILY_WEATHER_COLUMNS) <= columns
    assert not FULL_SAMPLE_PEGEL_REFERENCE_COLUMNS & columns
    assert not {column for column in columns if column.startswith("smard_")}
    violations = sorted(
        column
        for column in columns
        if not _is_analytics_target_column(column)
        and column not in FORECAST_WEATHER_LEAD_COLUMNS
        and any(marker in column for marker in OBSERVED_FUTURE_FEATURE_MARKERS)
    )
    assert not violations


def test_theoretical_forecast_weather_ladder_is_distinct_and_complete() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    historical_features = feature_sql.split(
        "), historical_features AS NOT MATERIALIZED (", 1
    )[1].split("), analytics_features AS NOT MATERIALIZED (", 1)[0]
    analytics_features = feature_sql.split(
        "), analytics_features AS NOT MATERIALIZED (", 1
    )[1]

    assert len(FORECAST_WEATHER_LEAD_COLUMNS) == 162
    assert not re.search(
        r"forecast_hourly_[a-z0-9_]+_lead_128h", feature_sql + model_sql
    )

    for variable in FORECAST_HOURLY_WEATHER_COLUMNS:
        assert f"t.{variable}," in historical_features
        assert f"t.real_{variable}" not in historical_features
        assert f"t.real_{variable} AS {variable}" in analytics_features
        for horizon in FORECAST_VALID_TIME_LEAD_HOURS:
            forecast_column = f"forecast_{variable}_lead_{horizon}h"
            expression = f"lead({variable}, {horizon}) OVER w AS {forecast_column},"

            assert historical_features.count(expression) == 1
            assert feature_sql.count(f'f."{forecast_column}"') == 1
            assert f'a."{forecast_column}"' not in feature_sql

    for forecast_column in FORECAST_DAILY_WEATHER_COLUMNS:
        source_column = forecast_column.removeprefix("forecast_")
        assert f'f."{source_column}" AS "{forecast_column}"' in feature_sql
        assert f'a."{source_column}" AS "{forecast_column}"' not in feature_sql

    for view_name, source_relation, next_column in (
        (
            "ml.known_futures",
            "analytics.timeseries_features AS features",
            "daily_weather_code",
        ),
        ("ml.known_at_t", "ml.known_futures", "actual_generation_biomass"),
    ):
        sequence = _named_view_output_column_sequence(
            "v_model_information_sets.sql",
            view_name=view_name,
            source_relation=source_relation,
        )
        forecast_columns = tuple(
            column
            for column in sequence
            if column.startswith("forecast_hourly_") and "_lead_" in column
        )
        weather_anchor = sequence.index("hourly_soil_temperature_100_to_255cm")

        assert forecast_columns == FORECAST_WEATHER_LEAD_COLUMNS
        assert (
            tuple(
                sequence[
                    weather_anchor + 1 : weather_anchor
                    + 1
                    + len(FORECAST_WEATHER_LEAD_COLUMNS)
                ]
            )
            == FORECAST_WEATHER_LEAD_COLUMNS
        )
        forecast_daily_start = (
            weather_anchor + 1 + len(FORECAST_WEATHER_LEAD_COLUMNS)
        )
        forecast_daily_end = forecast_daily_start + len(
            FORECAST_DAILY_WEATHER_COLUMNS
        )
        assert tuple(sequence[forecast_daily_start:forecast_daily_end]) == (
            FORECAST_DAILY_WEATHER_COLUMNS
        )
        assert sequence[forecast_daily_end] == next_column

    assert "through 168h" in model_sql
    assert "11 local-date daily forecast summaries" in model_sql
    assert "forecast issue times are intentionally ignored" in model_sql


def test_observed_pegel_weather_leads_use_target_endpoint_grid_without_aliases() -> (
    None
):
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    analytics_features = feature_sql.split(
        "), analytics_features AS NOT MATERIALIZED (", 1
    )[1]

    assert len(OBSERVED_MULTISCALE_LEAD_COLUMNS) == 171
    for variable in OBSERVED_HOURLY_WEATHER_COLUMNS:
        assert f"t.real_{variable} AS {variable}" in analytics_features

    for variable in OBSERVED_MULTISCALE_LEAD_BASE_COLUMNS:
        for horizon in OBSERVED_MULTISCALE_LEAD_HOURS:
            column = f"{variable}_lead_{horizon}h"
            expression = f"lead({variable}, {horizon}) OVER w AS {column},"

            assert analytics_features.count(expression) == 1
            assert feature_sql.count(f'a."{column}"') == 1
            assert f'f."{column}"' not in feature_sql

        assert f"AS {variable}_lead_128h," not in feature_sql
        assert f"{variable}_lead_128h" not in model_sql

    superseded_point_lead_bases = (
        "pegel_wert",
        "hourly_temperature_2m",
        "hourly_rain",
        "hourly_wind_speed_10m",
    )
    for variable in superseded_point_lead_bases:
        for alias in (f"{variable}_lead_24h", f"{variable}_lead_7d"):
            assert f"AS {alias}," not in feature_sql
            assert f'a."{alias}"' not in feature_sql
            assert f'"{alias}",' not in model_sql

    retained_seven_day_windows = {
        "pegel_wert_avg_next_7d",
        "pegel_wert_stddev_next_7d",
        "hourly_temperature_2m_avg_next_7d",
        "hourly_temperature_2m_stddev_next_7d",
        "hourly_rain_avg_next_7d",
        "hourly_rain_sum_next_7d",
        "hourly_wind_speed_10m_avg_next_7d",
        "hourly_wind_speed_10m_stddev_next_7d",
    }
    assert all(f'"{column}",' in model_sql for column in retained_seven_day_windows)
    retained_other_family_point_leads = {
        "actual_generation_gas_lead_24h",
        "actual_generation_gas_lead_7d",
        "rebap_preis_lead_24h",
        "rebap_preis_lead_7d",
    }
    assert all(
        f'"{column}",' in model_sql for column in retained_other_family_point_leads
    )

    known_futures_sequence = _named_view_output_column_sequence(
        "v_model_information_sets.sql",
        view_name="ml.known_futures",
        source_relation="analytics.timeseries_features AS features",
    )
    known_at_t_columns = _named_view_output_columns(
        "v_model_information_sets.sql",
        view_name="ml.known_at_t",
        source_relation="ml.known_futures",
    )
    expected_set = set(OBSERVED_MULTISCALE_LEAD_COLUMNS)
    observed_sequence = tuple(
        column for column in known_futures_sequence if column in expected_set
    )

    assert observed_sequence == OBSERVED_MULTISCALE_LEAD_COLUMNS
    assert len(known_futures_sequence) == len(set(known_futures_sequence))
    assert expected_set.isdisjoint(known_at_t_columns)


def test_final_model_views_combine_selection_and_completeness_contracts() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )

    assert "CREATE VIEW ml.known_futures AS" in model_sql
    legacy_relations = (
        "ml.known_at_t_smard_complete",
        "ml.known_futures_smard_complete",
        "ml.known_at_t_complete",
        "ml.known_futures_complete",
        "ml.timeseries_analytics_smard_complete",
        "ml.timeseries_analytics_complete",
        "ml.timeseries_forecast_complete",
        "ml.timeseries_forecast",
        "analytics.timeseries_analytics_smard",
        "analytics.timeseries_analytics",
        "analytics.known_at_t_smard",
        "analytics.known_futures_smard",
        "analytics.known_at_t",
        "analytics.known_futures",
    )
    for relation_name in legacy_relations:
        assert relation_name not in feature_sql
        assert relation_name not in model_sql
    current_entry_views = (
        "ml.known_at_t_smard",
        "ml.known_futures_smard",
        "ml.known_at_t",
        "ml.known_futures",
    )
    for relation_name in current_entry_views:
        drop_statement = f"DROP VIEW IF EXISTS {relation_name};"
        assert feature_sql.count(drop_statement) == 1
        assert model_sql.count(drop_statement) == 1
    feature_drop = (
        "DROP MATERIALIZED VIEW IF EXISTS analytics.timeseries_features;"
    )
    assert feature_sql.count(feature_drop) == 1
    assert feature_sql.index(feature_drop) < feature_sql.index(
        "CREATE MATERIALIZED VIEW analytics.timeseries_features"
    )
    known_futures_columns = _named_view_output_columns(
        "v_model_information_sets.sql",
        view_name="ml.known_futures",
        source_relation="analytics.timeseries_features AS features",
    )
    assert not FULL_SAMPLE_PEGEL_REFERENCE_COLUMNS & known_futures_columns
    assert not {
        column for column in known_futures_columns if column.startswith("smard_")
    }
    assert model_sql.count('"new_unplanned_outage_start_next_96_168h" IS NOT NULL') == 2
    assert model_sql.count('"unplanned_outage_active_next_96_168h" IS NOT NULL') == 2
    assert "CREATE VIEW ml.known_at_t AS" in model_sql
    assert "CREATE VIEW ml.known_at_t_smard AS" in model_sql
    assert "CREATE VIEW ml.known_futures_smard AS" in model_sql
    assert model_sql.count("CREATE VIEW ml.") == 4
    assert model_sql.count("JOIN analytics.timeseries_features AS source") == 2
    assert (
        model_sql.count(
            "JOIN analytics.smard_generation_by_resource_hour AS smard_bridge"
        )
        == 2
    )
    assert 'source."smard_generation_available" IS TRUE' in model_sql
    assert model_sql.count('source."smard_generation_available"') == 2
    assert 'features."is_observed_study_hour" IS TRUE' in model_sql
    assert 'features."outage_history_365d_complete" IS TRUE' in model_sql
    assert "first_eligible_timestamp" not in model_sql
    assert model_sql.count('source."smard_observed_hours_prev_24h" = 24') == 2
    assert model_sql.count('source."smard_observed_hours_prev_168h" = 168') == 2
    assert "Prediction-time model information set" not in model_sql


def test_two_scan_export_view_pairs_have_identical_key_cohorts() -> None:
    """Guard the SQL assumptions that make two physical export scans safe."""

    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    known_futures_columns = _named_view_output_column_sequence(
        "v_model_information_sets.sql",
        view_name="ml.known_futures",
        source_relation="analytics.timeseries_features AS features",
    )
    known_at_t_columns = _named_view_output_column_sequence(
        "v_model_information_sets.sql",
        view_name="ml.known_at_t",
        source_relation="ml.known_futures",
    )
    known_at_t_column_set = set(known_at_t_columns)
    assert [
        column for column in known_futures_columns if column in known_at_t_column_set
    ] == known_at_t_columns

    known_futures = " ".join(
        _named_view_statement(model_sql, "ml.known_futures").split()
    )
    known_at_t = " ".join(
        _named_view_statement(model_sql, "ml.known_at_t").split()
    )
    narrow_filter = known_at_t.split(" FROM ml.known_futures WHERE ", 1)
    assert len(narrow_filter) == 2
    assert narrow_filter[1] == (
        '"timestamp" >= TIMESTAMPTZ \'2016-01-01 00:00:00+01\' '
        'AND "new_unplanned_outage_start_next_96_168h" IS NOT NULL '
        'AND "unplanned_outage_active_next_96_168h" IS NOT NULL'
    )
    for redundant_wide_predicate in (
        'features."timestamp" >= TIMESTAMPTZ \'2016-01-01 00:00:00+01\'',
        'features."new_unplanned_outage_start_next_96_168h" IS NOT NULL',
        'features."unplanned_outage_active_next_96_168h" IS NOT NULL',
    ):
        assert redundant_wide_predicate in known_futures

    known_futures_smard = _named_view_statement(
        model_sql,
        "ml.known_futures_smard",
    ).split("SELECT", 1)[1]
    known_at_t_smard = _named_view_statement(
        model_sql,
        "ml.known_at_t_smard",
    ).split("SELECT", 1)[1]
    normalized_at_t_smard = known_at_t_smard.replace(
        "FROM ml.known_at_t AS baseline",
        "FROM ml.known_futures AS baseline",
    )
    assert normalized_at_t_smard == known_futures_smard


def test_all_final_model_views_explicitly_reject_2015_warmup_rows() -> None:
    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    study_floor = "TIMESTAMPTZ '2016-01-01 00:00:00+01'"

    for view_name in (
        "ml.known_futures",
        "ml.known_at_t",
        "ml.known_futures_smard",
        "ml.known_at_t_smard",
    ):
        statement = _named_view_statement(model_sql, view_name)
        assert statement.count(study_floor) == 1, (
            f"{view_name} must declare the study-period lower bound exactly once"
        )

    known_futures = _named_view_statement(model_sql, "ml.known_futures")
    assert 'features."is_observed_study_hour" IS TRUE' in known_futures


def test_model_outage_rolling_features_use_the_history_warmup() -> None:
    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    match = VIEW_SELECT_RE.search(model_sql)
    assert match is not None
    projection = match.group("select")

    rolling_columns = (
        "unplanned_outage_count_prev_24h",
        "unplanned_outage_count_prev_7d",
        "unplanned_outage_ratio_prev_24h",
        "unplanned_outage_ratio_prev_7d",
    )
    for column in rolling_columns:
        assert f'    "{column}",' in projection
        assert f'"analytics_{column}" AS "{column}"' not in projection

    known_futures = _named_view_statement(model_sql, "ml.known_futures")
    assert "SELECT features.*" not in known_futures
    assert "FROM analytics.timeseries_features AS features" in known_futures
    assert "pg_get_viewdef('ml.known_futures'::regclass" in model_sql
    assert (
        "ml.known_futures projects outage rolling features without the 2015 "
        "history warm-up"
    ) in model_sql


def test_final_model_entry_views_fail_closed_on_empty_or_label_free_cohorts() -> None:
    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )

    for view_name in (
        "ml.known_at_t",
        "ml.known_futures",
        "ml.known_at_t_smard",
        "ml.known_futures_smard",
    ):
        assert f"'{view_name}'" in model_sql
    assert "Final model entry view % is empty." in model_sql
    assert "count(DISTINCT resource_group_id) AS resource_group_count" in model_sql
    assert "num_nonnulls(" in model_sql
    assert ") <> 18" in model_sql
    assert "AS start_positive_support" in model_sql
    assert "AS start_negative_support" in model_sql
    assert "AS active_positive_support" in model_sql
    assert "AS active_negative_support" in model_sql
    assert "AS start_risk_row_count" in model_sql
    assert model_sql.count("WHERE unplanned_outage IS FALSE") == 19
    assert model_sql.count("array_fill(true, ARRAY[9])") == 4
    assert "resource_group_count < 4" in model_sql
    assert (
        "Final model entry cohorts fail key, group, target-null, risk-set, or "
        "per-target binary label-support invariants."
    ) in model_sql
    assert "Wilhelmshaven bypasses its 8,760-hour commissioning guard." in model_sql
    assert "TIMESTAMPTZ '2016-10-29 01:00:00+02'" in model_sql


def test_resource_lifecycle_bounds_and_derived_age_features_have_separate_roles() -> (
    None
):
    timeseries_sql = (DATA_SCRIPTS_DIR / "mv_timeseries.sql").read_text(
        encoding="utf-8"
    )
    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    model_columns = _view_output_columns("v_model_information_sets.sql")
    lifecycle_columns = {
        "commissioned_on",
        "decommissioned_on",
        "last_entsoe_unplanned_outage_at",
    }

    for column in lifecycle_columns:
        assert f"AS {column}" in timeseries_sql
    assert "matches.accepted_by_policy = 1::numeric" in timeseries_sql
    assert "btrim(opsd.commissioned_original)" in timeseries_sql
    assert "THEN make_date(opsd.commissioned::integer, 1, 1)" in timeseries_sql
    assert "min(opsd.commissioned) FILTER" not in timeseries_sql
    assert "opsd.shutdown BETWEEN 1 AND 9999" in timeseries_sql
    assert "opsd.status = 'shutdown'::text" in timeseries_sql
    assert (
        "FROM geo.evaluable_power_plant_gauge_station_matches AS identity"
        in timeseries_sql
    )
    assert "identity.opsd_match_level = 'plant'::text" in timeseries_sql
    assert "identity.opsd_match_level = 'block'::text" in timeseries_sql
    assert "opsd.eic_code_plant = identity.opsd_match_eic" in timeseries_sql
    assert "opsd.eic_code_block = identity.opsd_match_eic" in timeseries_sql
    assert "DATE '2015-10-30'" in timeseries_sql
    assert "DATE '1963-01-01'" in timeseries_sql
    assert "max(outage_hour_candidates.source_timestamp) FILTER" in timeseries_sql

    assert lifecycle_columns.isdisjoint(model_columns)
    assert "asset_age_years" in model_columns
    assert {
        "nominal_power_mw_missing",
        "commissioned_on_missing",
    }.isdisjoint(model_columns)
    assert "FROM analytics.timeseries AS lifecycle" in model_sql
    assert "lifecycle.commissioned_on IS NULL" in model_sql
    assert ") + INTERVAL '8760 hours'" in model_sql
    assert "lifecycle.decommissioned_on IS NULL" in model_sql
    assert "lifecycle.last_entsoe_unplanned_outage_at >=" in model_sql
    assert "features.\"timestamp\" + INTERVAL '168 hours'" in model_sql


def test_added_history_features_are_strictly_backward_looking() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )

    assert "RANGE BETWEEN UNBOUNDED PRECEDING" in feature_sql
    assert "AND INTERVAL '1 hour' PRECEDING" in feature_sql
    assert "INTERVAL '720 hours' PRECEDING" in feature_sql
    assert "INTERVAL '2160 hours' PRECEDING" in feature_sql
    assert "INTERVAL '8760 hours' PRECEDING" in feature_sql
    assert (
        "pegel_wert - lag(pegel_wert, 72) OVER w AS pegel_wert_delta_72h"
        in feature_sql
    )
    assert "pegel_wert_station_causal_zscore" in feature_sql
    assert "hours_since_last_unplanned_outage_start" in feature_sql
    assert "hours_since_last_unplanned_outage_end" in feature_sql
    assert "has_observed_prior_unplanned_outage_start" in feature_sql
    assert "has_observed_prior_unplanned_outage_end" in feature_sql
    assert "outage_history_observed_hours_prev_365d" in feature_sql
    assert "outage_history_365d_complete" in feature_sql
    assert "outage_event_flags AS NOT MATERIALIZED" in feature_sql
    assert "outage_history_windows AS NOT MATERIALIZED" in feature_sql
    assert "outage_history_features AS NOT MATERIALIZED" in feature_sql


def test_exact_point_offsets_use_one_shared_window_order() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    timeseries_sql = (DATA_SCRIPTS_DIR / "mv_timeseries.sql").read_text(
        encoding="utf-8"
    )

    singleton_range = re.compile(
        r"OVER\s*\(\s*w\s+RANGE\s+BETWEEN\s+"
        r"INTERVAL\s+'([^']+)'\s+(PRECEDING|FOLLOWING)\s+AND\s+"
        r"INTERVAL\s+'\1'\s+\2\s*\)",
        flags=re.IGNORECASE,
    )

    assert not singleton_range.search(feature_sql)
    assert "one row per resource and UTC hour" in feature_sql
    assert (
        'CREATE UNIQUE INDEX IF NOT EXISTS timeseries_resource_timestamp_uidx'
        in timeseries_sql
    )
    assert "HAVING count(*) <> 96432" in timeseries_sql
    assert "extract(epoch FROM max(\"timestamp\") - min(\"timestamp\"))" in timeseries_sql
    assert "contains a gap or invalid boundary" in timeseries_sql
    assert "lag(pegel_wert, 24) OVER w AS pegel_wert_lag_24h" in feature_sql
    assert "lead(pegel_wert, 168) OVER w AS pegel_wert_lead_168h" in feature_sql
    assert (
        "avg(pegel_wert) OVER (w RANGE BETWEEN INTERVAL '24 hours' PRECEDING "
        "AND INTERVAL '1 hour' PRECEDING) AS pegel_wert_avg_24h"
        in feature_sql
    )


def test_analytics_system_windows_omit_unprojected_duplicate_lags() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    analytics_features = feature_sql.split(
        "), analytics_features AS NOT MATERIALIZED (", 1
    )[1]
    system_series = (
        "actual_generation_brown_coal",
        "actual_generation_gas",
        "actual_generation_hard_coal",
        "actual_generation_hydro_run_of_river",
        "actual_generation_hydro_reservoir",
        "actual_generation_nuclear",
        "actual_generation_solar",
        "actual_generation_wind_offshore",
        "actual_generation_wind_onshore",
        "day_ahead_load_total_forecast_mw",
        "day_ahead_residual_load_forecast_mw",
        "week_ahead_load_forecast_midpoint_mw",
        "day_ahead_price_eur_mwh",
        "rebap_preis",
        "nrv_saldo_mw",
    )

    for variable in system_series:
        for horizon, suffix in ((1, "1h"), (24, "24h"), (168, "7d")):
            assert f"lag({variable}, {horizon}) OVER w" not in analytics_features
            assert f"lead({variable}, {horizon}) OVER w" in analytics_features
            assert f'f."{variable}_lag_{suffix}"' in feature_sql

    for alias in (
        "step_of_day",
        "day_of_week",
        "day_of_year",
        "week_of_year",
        "month_of_year",
        "quarter_of_year",
        "is_weekend",
        "is_winter",
        "is_summer",
        "hour_sin",
        "hour_cos",
        "dow_sin",
        "dow_cos",
        "doy_sin",
        "doy_cos",
        "month_sin",
        "month_cos",
        "unplanned_outage_lag_1h",
        "unplanned_outage_lag_24h",
        "unplanned_outage_lag_7d",
        "pegel_wert_lag_1h",
        "pegel_wert_lag_24h",
        "pegel_wert_lag_7d",
    ):
        assert f"AS {alias}" not in analytics_features


def test_timeseries_history_warmup_grid_and_panel_flags_are_explicit() -> None:
    warmup_sql = (DATA_SCRIPTS_DIR / "v_timeseries_history_warmup.sql").read_text(
        encoding="utf-8"
    )
    timeseries_sql = (DATA_SCRIPTS_DIR / "mv_timeseries.sql").read_text(
        encoding="utf-8"
    )
    compact_warmup_sql = " ".join(warmup_sql.split())
    compact_timeseries_sql = " ".join(timeseries_sql.split())

    assert "CREATE OR REPLACE VIEW analytics.timeseries_history_warmup AS" in warmup_sql
    assert (
        "FROM geo.evaluable_power_plant_gauge_station_matches AS matches" in warmup_sql
    )
    assert "TIMESTAMPTZ '2015-01-01 00:00:00+01' AS warmup_start" in warmup_sql
    assert "TIMESTAMPTZ '2016-01-01 00:00:00+01' AS study_start" in warmup_sql
    assert "bounds.study_start - INTERVAL '1 hour'" in compact_warmup_sql
    assert "INTERVAL '1 hour'" in compact_warmup_sql

    assert "FROM analytics.timeseries_history_warmup warmup" in timeseries_sql
    assert "true AS is_history_warmup_hour" in timeseries_sql
    assert "false AS is_history_warmup_hour" in timeseries_sql
    assert "true AS is_observed_study_hour" in timeseries_sql
    assert "false AS is_observed_study_hour" in timeseries_sql
    assert "panel.is_history_warmup_hour" in timeseries_sql
    assert "panel.is_observed_study_hour" in timeseries_sql
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    assert 'f."is_history_warmup_hour"' in feature_sql
    assert "contains an invalid warm-up/study classification" in feature_sql
    assert (
        "WHERE observed.\"timestamp\" >= TIMESTAMPTZ '2016-01-01 00:00:00+01'"
    ) in compact_timeseries_sql
    assert (
        "AND observed.\"timestamp\" < TIMESTAMPTZ '2026-01-01 00:00:00+01'"
    ) in compact_timeseries_sql
    assert "count(*) FILTER (WHERE is_history_warmup_hour) <> 8760" in timeseries_sql
    assert "is_history_warmup_hour = is_observed_study_hour" in timeseries_sql


def test_outage_start_requires_exact_inactive_t_minus_one_predecessor() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    compact_sql = " ".join(feature_sql.split())

    assert 'lag(t."timestamp") OVER w AS predecessor_timestamp' in compact_sql
    assert (
        "lag(COALESCE(t.unplanned_outage, false)) OVER w "
        "AS predecessor_unplanned_outage_active"
    ) in compact_sql
    assert (
        "predecessor_timestamp = \"timestamp\" - INTERVAL '1 hour' "
        "AND predecessor_unplanned_outage_active IS FALSE "
        "AS new_unplanned_outage_start"
    ) in compact_sql
    assert (
        'lag(t."timestamp") OVER w = t."timestamp" - INTERVAL \'1 hour\''
    ) in compact_sql
    assert (
        "lag(COALESCE(t.unplanned_outage, false)) OVER w IS FALSE "
        "AS new_unplanned_outage_start"
    ) in compact_sql
    assert "AND NOT COALESCE(bool_or(t.unplanned_outage)" not in compact_sql
    assert 'outage_history."new_unplanned_outage_start"' in feature_sql
    assert 'outage_history."new_unplanned_outage_end"' in feature_sql
    assert (
        "contains an outage transition without an exact t-1 predecessor state"
        in feature_sql
    )
    assert (
        "treats a left-censored panel-edge outage as an observed start" in feature_sql
    )
    assert "lacks the full 2015 outage-history warm-up" in feature_sql


def test_interval_sources_use_explicit_hourly_time_semantics() -> None:
    sql = (DATA_SCRIPTS_DIR / "mv_timeseries.sql").read_text(encoding="utf-8")
    compact = " ".join(sql.split())

    # Realized quarter-hour values are complete means over [t-1h, t), stamped t.
    assert (
        "date_trunc('hour'::text, ag_1.\"timestamp\", 'UTC'::text) "
        "+ INTERVAL '1 hour' AS \"timestamp\""
    ) in compact
    assert "CASE WHEN count(ag_1.gas) = 4 THEN avg(ag_1.gas) END" in compact
    assert 'count(DISTINCT ag_1."timestamp") = 4' in compact
    assert "FROM entsoe.actual_generation ag_raw" in compact
    assert "FROM entsoe.net_generation" not in compact
    assert (
        'CASE WHEN ag_raw."Fossil Gas_Actual Aggregated" IS NOT NULL '
        'THEN ag_raw."Fossil Gas_Actual Aggregated" - '
        'COALESCE(ag_raw."Fossil Gas_Actual Consumption", 0::double precision) '
        "END AS gas"
    ) in compact
    assert ('ag_raw."Wind Offshore_Actual Aggregated" AS wind_offshore') in compact
    assert (
        'WHEN ag_raw."timestamp" >= '
        "TIMESTAMPTZ '2023-04-16 00:00:00+02' "
        "THEN 0::double precision END AS nuclear"
    ) in compact
    direct_generation_columns = {
        "biomass": "Biomass_Actual Aggregated",
        "geothermal": "Geothermal_Actual Aggregated",
        "wind_offshore": "Wind Offshore_Actual Aggregated",
        "other": "Other_Actual Aggregated",
    }
    net_generation_columns = {
        "brown_coal": (
            "Fossil Brown coal/Lignite_Actual Aggregated",
            "Fossil Brown coal/Lignite_Actual Consumption",
        ),
        "coal_gas": (
            "Fossil Coal-derived gas_Actual Aggregated",
            "Fossil Coal-derived gas_Actual Consumption",
        ),
        "gas": (
            "Fossil Gas_Actual Aggregated",
            "Fossil Gas_Actual Consumption",
        ),
        "hard_coal": (
            "Fossil Hard coal_Actual Aggregated",
            "Fossil Hard coal_Actual Consumption",
        ),
        "oil": (
            "Fossil Oil_Actual Aggregated",
            "Fossil Oil_Actual Consumption",
        ),
        "hydro_pumped_storage": (
            "Hydro Pumped Storage_Actual Aggregated",
            "Hydro Pumped Storage_Actual Consumption",
        ),
        "hydro_run_of_river": (
            "Hydro Run-of-river and poundage_Actual Aggregated",
            "Hydro Run-of-river and poundage_Actual Consumption",
        ),
        "hydro_reservoir": (
            "Hydro Water Reservoir_Actual Aggregated",
            "Hydro Water Reservoir_Actual Consumption",
        ),
        "nuclear": (
            "Nuclear_Actual Aggregated",
            "Nuclear_Actual Consumption",
        ),
        "solar": (
            "Solar_Actual Aggregated",
            "Solar_Actual Consumption",
        ),
        "waste": (
            "Waste_Actual Aggregated",
            "Waste_Actual Consumption",
        ),
        "wind_onshore": (
            "Wind Onshore_Actual Aggregated",
            "Wind Onshore_Actual Consumption",
        ),
        "other_renewable": (
            "Other renewable_Actual Aggregated",
            "Other renewable_Actual Consumption",
        ),
    }
    for alias, aggregate in direct_generation_columns.items():
        assert f'ag_raw."{aggregate}" AS {alias}' in compact
        assert f'COALESCE(ag_raw."{aggregate}"' not in compact
    for alias, (aggregate, consumption) in net_generation_columns.items():
        assert f'WHEN ag_raw."{aggregate}" IS NOT NULL' in compact
        assert (
            f'ag_raw."{aggregate}" - '
            f'COALESCE(ag_raw."{consumption}", 0::double precision)'
        ) in compact
        assert f'COALESCE(ag_raw."{aggregate}"' not in compact
    for alias in (*direct_generation_columns, *net_generation_columns):
        assert (
            f"CASE WHEN count(ag_1.{alias}) = 4 "
            f"THEN avg(ag_1.{alias}) END AS actual_generation_{alias}"
        ) in compact
    assert (
        "date_trunc('hour'::text, rebap_1.\"timestamp\", 'UTC'::text) "
        "+ INTERVAL '1 hour' AS \"timestamp\""
    ) in compact
    assert 'count(DISTINCT rebap_1."timestamp") = 4' in compact

    # A01 is ex-ante context for delivery [t,t+1h), so it keeps delivery start t.
    assert (
        "date_trunc('hour'::text, dal_1.\"timestamp\", 'UTC'::text) AS \"timestamp\""
    ) in compact
    assert (
        "CASE WHEN count(dal_1.wind_offshore_mw) = 4 "
        "THEN avg(dal_1.wind_offshore_mw) END"
    ) in compact
    assert 'count(DISTINCT dal_1."timestamp") = 4' in compact

    # Outage state is also end-stamped, with one explicit left-edge state only.
    assert (
        "date_trunc('hour'::text, u.\"timestamp\", 'UTC'::text) "
        "+ INTERVAL '1 hour' AS \"timestamp\""
    ) in compact
    assert ("TIMESTAMPTZ '2015-01-01 00:00:00+01' AS \"timestamp\"") in compact
    assert (
        "FROM entsoe.unavailability_latest u WHERE u.period_start <= "
        "TIMESTAMPTZ '2015-01-01 00:00:00+01' AND u.period_end > "
        "TIMESTAMPTZ '2015-01-01 00:00:00+01'"
    ) in compact

    assert 'WHERE ag_1."timestamp" = date_trunc' not in sql
    assert 'WHERE dal_1."timestamp" = date_trunc' not in sql
    assert "sum(ag_1.gas)" not in sql


def test_smard_quality_counts_are_not_model_predictors() -> None:
    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    forbidden = {
        "smard_generation_row_count",
        "smard_block_count",
        "smard_generation_quarter_count",
    }

    assert all(column not in model_sql for column in forbidden)
    assert "plus 10 fixed SMARD predictors" in model_sql
    assert 'source."smard_observed_hours_prev_24h" = 24' in model_sql
    assert 'source."smard_observed_hours_prev_168h" = 168' in model_sql
    for view_name in ("ml.known_at_t_smard", "ml.known_futures_smard"):
        statement = _named_view_statement(model_sql, view_name)
        assert 'smard_bridge."smard_power_plant" AS "resource_group_id"' in statement
        assert 'smard_bridge."smard_power_plant" IS NOT NULL' in statement
        assert statement.count('"resource_group_id"') == 1
    assert (
        model_sql.count(
            "EIC resources sharing this plant must remain in one resource-split partition"
        )
        == 2
    )


def test_feature_materialization_uses_observed_grid_and_unique_key_contract() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )

    assert "WHERE t.is_observed_study_hour IS TRUE" in feature_sql
    assert "real_hourly_temperature_2m IS NOT NULL" not in feature_sql
    assert "observed_study_hours_next_168h = 168" in feature_sql
    assert (
        "CREATE UNIQUE INDEX IF NOT EXISTS timeseries_features_resource_timestamp_uidx"
    ) in feature_sql
    assert "ANALYZE analytics.timeseries_features" in feature_sql
    for target_index in (
        "timeseries_features_analytics_target_0_1h_idx",
        "timeseries_features_analytics_target_96_168h_idx",
        "timeseries_features_analytics_active_target_0_1h_idx",
        "timeseries_features_analytics_active_target_96_168h_idx",
    ):
        assert target_index not in feature_sql
    assert "key set differs from analytics.timeseries" in feature_sql
    assert "lacks a complete target window" in feature_sql


def test_large_model_relations_refresh_planner_statistics_after_rebuild() -> None:
    timeseries_sql = (DATA_SCRIPTS_DIR / "mv_timeseries.sql").read_text(
        encoding="utf-8"
    )
    smard_sql = (
        DATA_SCRIPTS_DIR / "mv_smard_generation_by_resource_hour.sql"
    ).read_text(encoding="utf-8")

    assert "ANALYZE analytics.timeseries;" in timeseries_sql
    assert "ANALYZE analytics.smard_generation_by_resource_hour;" in smard_sql


def test_future_target_support_uses_one_lead_window_contract() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    outage_start_flags = feature_sql.split(
        "), outage_start_flags AS NOT MATERIALIZED (", 1
    )[1].split("), targets AS NOT MATERIALIZED (", 1)[0]

    for horizon_hours in (1, 2, 4, 8, 16, 32, 64, 96, 168):
        assert f'lead(t."timestamp", {horizon_hours}) OVER w' in feature_sql
        assert f"lead(t.is_observed_study_hour, {horizon_hours}) OVER w" not in feature_sql
    assert "FROM analytics.timeseries AS t" in outage_start_flags
    assert "WHERE t.is_observed_study_hour IS TRUE" in outage_start_flags
    assert "FROM base" not in outage_start_flags
    assert (
        "count(*) OVER (w RANGE BETWEEN INTERVAL '1 hour' FOLLOWING" not in feature_sql
    )


def test_feature_materialization_keeps_event_payload_only_for_audit() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )
    model_sql = (DATA_SCRIPTS_DIR / "v_model_information_sets.sql").read_text(
        encoding="utf-8"
    )
    audit_columns = {
        "outage_event_active",
        "outage_business_type",
        "outage_nominal_power_mw",
        "outage_available_power_mw",
        "outage_capacity_consistent",
        "outage_unavailable_power_mw",
        "outage_available_power_percent",
    }

    assert all(f'f."{column}"' in feature_sql for column in audit_columns)
    assert all(f'"{column}",' not in model_sql for column in audit_columns)
    assert "available_mw" not in feature_sql
    assert "available_mw_percent" not in feature_sql


def test_unavailability_latest_uses_integer_revision_number() -> None:
    sql_text = (
        SOURCE_PREPARATION_SCRIPTS_DIR / "create_entsoe_unavailability_views.sql"
    ).read_text(encoding="utf-8")

    assert "m.revision_number = p.revision_number" in sql_text
    assert "revision_number DESC NULLS LAST" in sql_text
    assert "created_at DESC NULLS LAST" in sql_text


def test_unavailability_periods_overlap_and_clip_the_warmup_boundary() -> None:
    sql_text = (
        SOURCE_PREPARATION_SCRIPTS_DIR / "create_entsoe_unavailability_views.sql"
    ).read_text(encoding="utf-8")
    compact_sql = " ".join(sql_text.split())
    warmup_boundary = "TIMESTAMPTZ '2015-01-01 00:00:00+01'"

    assert sql_text.count(f"WHERE p.period_end > {warmup_boundary}") == 2
    assert f"WHERE p.period_start > {warmup_boundary}" not in sql_text
    assert f"GREATEST( latest.period_start, {warmup_boundary} )" in compact_sql
    assert "AS clipped_period_start" in compact_sql
    assert (
        "date_bin( INTERVAL '15 minutes', clipped.clipped_period_start" in compact_sql
    )
    assert (
        "date_bin( INTERVAL '15 minutes', latest.period_end - INTERVAL '1 microsecond'"
    ) in compact_sql
    assert compact_sql.count("TIMESTAMPTZ '1970-01-01 00:00:00+00'") >= 2
    assert "WHERE latest.period_end > clipped.clipped_period_start" in compact_sql


def test_model_rebuild_can_refresh_unavailability_views_explicitly() -> None:
    sql_text = (DATA_SCRIPTS_DIR / "rebuild_model_views.py").read_text(encoding="utf-8")

    assert "create_entsoe_unavailability_views.sql" in sql_text
    assert "--with-outage-views" in sql_text


def test_shared_features_exclude_the_single_day_ahead_target() -> None:
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )

    assert "next_15_39h" not in feature_sql
    assert "next_36h" not in feature_sql
    assert "), historical_features AS NOT MATERIALIZED" in feature_sql
    assert "timeseries_features_forecast_target_idx" not in feature_sql


def test_baseline_view_excludes_smard_features() -> None:
    columns = _view_output_columns("v_model_information_sets.sql")

    assert not {column for column in columns if column.startswith("smard_")}
