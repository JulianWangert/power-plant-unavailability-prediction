"""Explicit relation and column contracts for the input-missingness EDA."""

from __future__ import annotations

from dataclasses import dataclass

from exploratory_data_analysis.output_contract import eda_output_layout
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_SMARD,
    get_model_feature_set,
)


OUTPUT_LAYOUT = eda_output_layout("data_quality", "input_missingness")
OUTPUT_DIR = OUTPUT_LAYOUT.root

HOURLY_WEATHER_COLUMNS: tuple[str, ...] = (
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
DAILY_WEATHER_COLUMNS: tuple[str, ...] = (
    "daily_weather_code",
    "daily_temperature_2m_mean",
    "daily_temperature_2m_max",
    "daily_temperature_2m_min",
    "daily_sunshine_duration",
    "daily_sunrise",
    "daily_sunset",
    "daily_precipitation_sum",
    "daily_rain_sum",
    "daily_snowfall_sum",
    "daily_shortwave_radiation_sum",
    "daily_et0_fao_evapotranspiration",
    "daily_wind_speed_10m_max",
)
ACTUAL_GENERATION_COLUMNS: tuple[str, ...] = (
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
)
RAW_ACTUAL_GENERATION_COLUMNS: tuple[str, ...] = (
    "Biomass_Actual Aggregated",
    "Fossil Brown coal/Lignite_Actual Aggregated",
    "Fossil Brown coal/Lignite_Actual Consumption",
    "Fossil Coal-derived gas_Actual Aggregated",
    "Fossil Coal-derived gas_Actual Consumption",
    "Fossil Gas_Actual Aggregated",
    "Fossil Gas_Actual Consumption",
    "Fossil Hard coal_Actual Aggregated",
    "Fossil Hard coal_Actual Consumption",
    "Fossil Oil_Actual Aggregated",
    "Fossil Oil_Actual Consumption",
    "Geothermal_Actual Aggregated",
    "Hydro Pumped Storage_Actual Aggregated",
    "Hydro Pumped Storage_Actual Consumption",
    "Hydro Run-of-river and poundage_Actual Aggregated",
    "Hydro Run-of-river and poundage_Actual Consumption",
    "Hydro Water Reservoir_Actual Aggregated",
    "Hydro Water Reservoir_Actual Consumption",
    "Nuclear_Actual Aggregated",
    "Nuclear_Actual Consumption",
    "Other_Actual Aggregated",
    "Other renewable_Actual Aggregated",
    "Solar_Actual Aggregated",
    "Waste_Actual Aggregated",
    "Waste_Actual Consumption",
    "Wind Offshore_Actual Aggregated",
    "Wind Onshore_Actual Aggregated",
    "Solar_Actual Consumption",
    "Other renewable_Actual Consumption",
    "Wind Onshore_Actual Consumption",
)


@dataclass(frozen=True)
class InputFamily:
    """One explicit family of columns in ``analytics.timeseries``."""

    name: str
    label: str
    source_relation: str
    columns: tuple[str, ...]
    analysis_role: str
    interpretation: str


INPUT_FAMILIES: tuple[InputFamily, ...] = (
    InputFamily(
        name="plant_station_metadata",
        label="Plant and station metadata",
        source_relation="geo.evaluable_power_plant_gauge_station_matches",
        columns=(
            "resource_eic",
            "lat",
            "lon",
            "state",
            "nearest_station_number",
            "distance_to_station_km",
        ),
        analysis_role="baseline model input",
        interpretation="Static plant identity, coordinates, state, and assigned gauge.",
    ),
    InputFamily(
        name="resource_lifecycle",
        label="Resource lifecycle metadata",
        source_relation="geo.mastr_name_matches; geo.mastr_units; geo.opsd_conventional_power_plants_de; entsoe.unavailability_timeseries_cleaned",
        columns=(
            "commissioned_on",
            "decommissioned_on",
            "last_entsoe_unplanned_outage_at",
        ),
        analysis_role="eligibility metadata",
        interpretation="Optional audit fields used for row eligibility, not model predictors.",
    ),
    InputFamily(
        name="water_level",
        label="PegelOnline water level",
        source_relation="pegel_online.water_level_history_interpolated_15_min",
        columns=(
            "pegel_wert",
            "pegel_wert_including_interpolation",
            "pegel_wert_status",
        ),
        analysis_role="causal model input plus provenance audit",
        interpretation=(
            "Only archive rows marked original feed model features; the "
            "future-informed interpolated value and status remain audit-only."
        ),
    ),
    InputFamily(
        name="availability_capacity",
        label="Static and outage-event capacity",
        source_relation="geo.evaluable_power_plant_gauge_station_matches (canonical OPSD identity); entsoe.unavailability_timeseries_cleaned",
        columns=(
            "nominal_power_mw",
            "nominal_power_mw_source",
            "nominal_power_mw_missing",
            "outage_event_active",
            "outage_nominal_power_mw",
            "outage_available_power_mw",
            "outage_capacity_consistent",
            "outage_unavailable_power_mw",
            "outage_available_power_percent",
        ),
        analysis_role="static feature and event-level audit input",
        interpretation=(
            "Plant nominal power remains static and OPSD-derived, with explicit "
            "source and missingness; ENTSO-E affected-unit capacity and "
            "quality-gated derivatives are retained separately on event hours."
        ),
    ),
    InputFamily(
        name="forecast_weather_hourly",
        label="Forecast weather (hourly)",
        source_relation="open_meteo.historical_weather_forecast; open_meteo.historical_weather_forecast_synth",
        columns=HOURLY_WEATHER_COLUMNS,
        analysis_role="baseline model input",
        interpretation="Priority-selected historical forecast or synthetic weather backcast.",
    ),
    InputFamily(
        name="forecast_weather_daily",
        label="Forecast weather (daily)",
        source_relation="open_meteo.historical_weather_forecast; open_meteo.historical_weather_forecast_synth",
        columns=tuple(f"forecast_{column}" for column in DAILY_WEATHER_COLUMNS),
        analysis_role="weather context",
        interpretation="Daily forecast fields; selected synthetic aggregates are reconstructed in SQL.",
    ),
    InputFamily(
        name="observed_weather_hourly",
        label="Observed weather (hourly)",
        source_relation="open_meteo.historical_weather",
        columns=tuple(f"real_{column}" for column in HOURLY_WEATHER_COLUMNS),
        analysis_role="known-futures context",
        interpretation="Observed weather joined separately from forecast weather.",
    ),
    InputFamily(
        name="observed_weather_daily",
        label="Observed weather (daily)",
        source_relation="open_meteo.historical_weather",
        columns=tuple(f"real_{column}" for column in DAILY_WEATHER_COLUMNS),
        analysis_role="known-futures context",
        interpretation="Observed daily weather used only by retrospective information sets.",
    ),
    InputFamily(
        name="actual_generation",
        label="ENTSO-E net generation",
        source_relation="entsoe.actual_generation",
        columns=ACTUAL_GENERATION_COLUMNS,
        analysis_role="baseline model input",
        interpretation=(
            "Hourly national net generation derived directly from raw aggregates "
            "without hiding unexplained aggregate gaps as zero."
        ),
    ),
    InputFamily(
        name="day_ahead_load",
        label="Day-ahead load and renewables",
        source_relation="entsoe.day_ahead_load_processed",
        columns=(
            "day_ahead_load_total_forecast_mw",
            "day_ahead_solar_generation_forecast_mw",
            "day_ahead_wind_offshore_generation_forecast_mw",
            "day_ahead_wind_onshore_generation_forecast_mw",
            "day_ahead_residual_load_forecast_mw",
        ),
        analysis_role="baseline model input",
        interpretation="A01 load and renewable forecasts; renewable source gaps are not imputed.",
    ),
    InputFamily(
        name="week_ahead_load",
        label="Week-ahead load",
        source_relation="entsoe.week_ahead_load_forecast",
        columns=(
            "week_ahead_load_forecast_min_mw",
            "week_ahead_load_forecast_max_mw",
            "week_ahead_load_forecast_midpoint_mw",
        ),
        analysis_role="baseline model input",
        interpretation="Daily A31 minimum, maximum, and SQL-derived midpoint.",
    ),
    InputFamily(
        name="day_ahead_price",
        label="Day-ahead price",
        source_relation="entsoe.day_ahead_prices",
        columns=("day_ahead_price_eur_mwh",),
        analysis_role="baseline model input",
        interpretation="Hourly mean at the source delivery-period resolution.",
    ),
    InputFamily(
        name="rebap",
        label="reBAP and NRV balance",
        source_relation="market.rebap_imbalance_prices",
        columns=("rebap_preis", "nrv_saldo_mw"),
        analysis_role="baseline model input",
        interpretation="Hourly means of balancing price and system balance.",
    ),
    InputFamily(
        name="smard_generation",
        label="SMARD plant generation",
        source_relation="analytics.smard_generation_by_resource_hour",
        columns=(
            "smard_generation_mw",
            "smard_generation_row_count",
            "smard_block_count",
            "smard_generation_quarter_count",
        ),
        analysis_role="optional SMARD profile input",
        interpretation="Plant-level context retained only for complete four-quarter source hours.",
    ),
    InputFamily(
        name="calendar",
        label="Holiday calendar",
        source_relation="ref.german_holidays",
        columns=("is_holiday",),
        analysis_role="baseline model input",
        interpretation="Non-null boolean derived from the state/date holiday join.",
    ),
)


@dataclass(frozen=True)
class NativeSourceProfile:
    """Columns consumed from one native input relation."""

    name: str
    label: str
    schema: str
    relation: str
    columns: tuple[str, ...]
    key_columns: tuple[str, ...]
    timestamp_column: str | None = None
    date_column: str | None = None
    scope_predicate: str | None = None
    interpretation: str = ""

    @property
    def qualified_relation(self) -> str:
        """Return the schema-qualified relation name."""

        return f"{self.schema}.{self.relation}"


RAW_WEATHER_COLUMNS: tuple[str, ...] = (
    "resource_eic",
    "date",
    "timestamp",
    *HOURLY_WEATHER_COLUMNS,
    *DAILY_WEATHER_COLUMNS,
)
RESOURCE_SCOPE_PREDICATE = """
source.resource_eic::text IN (
    SELECT resource_eic::text
    FROM geo.evaluable_power_plant_gauge_station_matches
)
""".strip()
STATION_SCOPE_PREDICATE = """
source.pegel_nr::text IN (
    SELECT nearest_station_number::text
    FROM geo.evaluable_power_plant_gauge_station_matches
)
AND source."timestamp" = date_trunc('hour', source."timestamp", 'UTC')
""".strip()

NATIVE_SOURCE_PROFILES: tuple[NativeSourceProfile, ...] = (
    NativeSourceProfile(
        name="plant_station_metadata",
        label="Plant and station metadata",
        schema="geo",
        relation="evaluable_power_plant_gauge_station_matches",
        columns=(
            "resource_eic",
            "lat",
            "lon",
            "state",
            "nearest_station_number",
            "distance_to_station_km",
        ),
        key_columns=("resource_eic",),
        interpretation="Only fields consumed by the central timeseries are audited.",
    ),
    NativeSourceProfile(
        name="opsd_resource_lifecycle",
        label="OPSD resource lifecycle",
        schema="geo",
        relation="opsd_conventional_power_plants_de",
        columns=(
            "eic_code_plant",
            "eic_code_block",
            "capacity_net_bnetza",
            "commissioned_original",
            "commissioned",
            "shutdown",
            "status",
        ),
        key_columns=("eic_code_plant",),
        scope_predicate="""
source.eic_code_plant::text IN (
    SELECT resource_eic::text
    FROM geo.evaluable_power_plant_gauge_station_matches
)
OR source.eic_code_block::text IN (
    SELECT DISTINCT metadata.gen_unit_eic::text
    FROM entsoe.unavailability_metadata AS metadata
    WHERE metadata.resource_eic::text IN (
        SELECT resource_eic::text
        FROM geo.evaluable_power_plant_gauge_station_matches
    )
)
""".strip(),
        interpretation=(
            "Plant-EIC rows and strict single-unit block candidates used by the "
            "static-capacity and lifecycle contracts; date fields may be year-granular."
        ),
    ),
    NativeSourceProfile(
        name="mastr_resource_matches",
        label="Accepted MaStR resource matches",
        schema="geo",
        relation="mastr_name_matches",
        columns=("entsoe_mrid", "mastr_einheit_id", "accepted_by_policy"),
        key_columns=("entsoe_mrid", "mastr_einheit_id"),
        scope_predicate="""
source.accepted_by_policy = 1::numeric
AND source.entsoe_mrid::text IN (
    SELECT resource_eic::text
    FROM geo.evaluable_power_plant_gauge_station_matches
)
""".strip(),
        interpretation="Only evidence-accepted mappings consumed by lifecycle derivation.",
    ),
    NativeSourceProfile(
        name="mastr_resource_lifecycle",
        label="Matched MaStR lifecycle fields",
        schema="geo",
        relation="mastr_units",
        columns=(
            "MaStR-Nr. der Einheit",
            "Inbetriebnahmedatum der Einheit",
            "Datum der endgültigen Stilllegung",
        ),
        key_columns=("MaStR-Nr. der Einheit",),
        scope_predicate="""
source."MaStR-Nr. der Einheit" IN (
    SELECT matches.mastr_einheit_id
    FROM geo.mastr_name_matches AS matches
    WHERE matches.accepted_by_policy = 1::numeric
      AND matches.entsoe_mrid::text IN (
          SELECT resource_eic::text
          FROM geo.evaluable_power_plant_gauge_station_matches
      )
)
""".strip(),
        interpretation="Exact-day fields used ahead of OPSD lifecycle fallbacks.",
    ),
    NativeSourceProfile(
        name="forecast_weather_historical",
        label="Historical weather forecasts",
        schema="open_meteo",
        relation="historical_weather_forecast",
        columns=RAW_WEATHER_COLUMNS,
        key_columns=("resource_eic", "timestamp"),
        timestamp_column="timestamp",
        scope_predicate=RESOURCE_SCOPE_PREDICATE,
    ),
    NativeSourceProfile(
        name="forecast_weather_synthetic",
        label="Synthetic historical weather forecasts",
        schema="open_meteo",
        relation="historical_weather_forecast_synth",
        columns=RAW_WEATHER_COLUMNS,
        key_columns=("resource_eic", "timestamp"),
        timestamp_column="timestamp",
        scope_predicate=RESOURCE_SCOPE_PREDICATE,
        interpretation="Some daily fields and weather codes are intentionally unmodelled in the synthetic source.",
    ),
    NativeSourceProfile(
        name="forecast_weather_current",
        label="Current weather forecasts",
        schema="open_meteo",
        relation="forecast",
        columns=(*RAW_WEATHER_COLUMNS, "forecast_timestamp"),
        key_columns=("resource_eic", "timestamp", "forecast_timestamp"),
        timestamp_column="timestamp",
        scope_predicate=RESOURCE_SCOPE_PREDICATE,
    ),
    NativeSourceProfile(
        name="observed_weather",
        label="Observed historical weather",
        schema="open_meteo",
        relation="historical_weather",
        columns=RAW_WEATHER_COLUMNS,
        key_columns=("resource_eic", "timestamp"),
        timestamp_column="timestamp",
        scope_predicate=RESOURCE_SCOPE_PREDICATE,
    ),
    NativeSourceProfile(
        name="water_level",
        label="Interpolated hourly water level",
        schema="pegel_online",
        relation="water_level_history_interpolated_15_min",
        columns=("timestamp", "pegel_nr", "value", "status"),
        key_columns=("timestamp", "pegel_nr"),
        timestamp_column="timestamp",
        scope_predicate=STATION_SCOPE_PREDICATE,
    ),
    NativeSourceProfile(
        name="outages",
        label="Cleaned outage intervals",
        schema="entsoe",
        relation="unavailability_timeseries_cleaned",
        columns=(
            "m_rid",
            "created_at",
            "timestamp",
            "doc_type",
            "business_type",
            "resource_name",
            "resource_eic",
            "nominal_power_mw",
            "available_mw",
        ),
        key_columns=("m_rid", "timestamp", "resource_eic"),
        timestamp_column="timestamp",
        scope_predicate=RESOURCE_SCOPE_PREDICATE,
    ),
    NativeSourceProfile(
        name="actual_generation",
        label="ENTSO-E actual generation quarters",
        schema="entsoe",
        relation="actual_generation",
        columns=("timestamp", *RAW_ACTUAL_GENERATION_COLUMNS),
        key_columns=("timestamp",),
        timestamp_column="timestamp",
        interpretation=(
            "All raw quarter-hours and aggregate/consumption fields are audited; "
            "the model data mart applies null-preserving net-generation semantics."
        ),
    ),
    NativeSourceProfile(
        name="day_ahead_load",
        label="Processed day-ahead load and renewables",
        schema="entsoe",
        relation="day_ahead_load_processed",
        columns=(
            "timestamp",
            "total_forecast_mw",
            "solar_mw",
            "wind_offshore_mw",
            "wind_onshore_mw",
            "residual_load_mw",
        ),
        key_columns=("timestamp",),
        timestamp_column="timestamp",
        scope_predicate="source.\"timestamp\" = date_trunc('hour', source.\"timestamp\", 'UTC')",
        interpretation="Renewable source gaps remain null after total-load forward filling.",
    ),
    NativeSourceProfile(
        name="week_ahead_load",
        label="Week-ahead load",
        schema="entsoe",
        relation="week_ahead_load_forecast",
        columns=("timestamp", "min_forecasted_load_mw", "max_forecasted_load_mw"),
        key_columns=("timestamp",),
        timestamp_column="timestamp",
        interpretation="Absent source days are coverage gaps rather than null rows.",
    ),
    NativeSourceProfile(
        name="day_ahead_price",
        label="Day-ahead prices",
        schema="entsoe",
        relation="day_ahead_prices",
        columns=("timestamp", "price_eur_mwh"),
        key_columns=("timestamp",),
        timestamp_column="timestamp",
    ),
    NativeSourceProfile(
        name="rebap",
        label="reBAP and NRV balance",
        schema="market",
        relation="rebap_imbalance_prices",
        columns=("timestamp", "rebap_preis", "nrv_saldo_mw"),
        key_columns=("timestamp",),
        timestamp_column="timestamp",
    ),
    NativeSourceProfile(
        name="holiday_calendar",
        label="German holiday calendar",
        schema="ref",
        relation="german_holidays",
        columns=("holiday_date", "holiday_name", "bundesland"),
        key_columns=("holiday_date", "holiday_name", "bundesland"),
        date_column="holiday_date",
    ),
    NativeSourceProfile(
        name="smard_generation",
        label="SMARD resource-hour bridge",
        schema="analytics",
        relation="smard_generation_by_resource_hour",
        columns=(
            "resource_eic",
            "smard_power_plant",
            "timestamp",
            "smard_generation_mw",
            "smard_generation_row_count",
            "smard_block_count",
            "smard_generation_quarter_count",
            "smard_match_score",
            "smard_matched_resource_count",
        ),
        key_columns=("resource_eic", "timestamp"),
        timestamp_column="timestamp",
    ),
)


@dataclass(frozen=True)
class ModelInputProfile:
    """One fixed model input relation and feature contract."""

    dataset: str
    information_set: str
    model_type: str
    schema: str
    relation: str
    feature_columns: tuple[str, ...]

    @property
    def qualified_relation(self) -> str:
        """Return the schema-qualified relation name."""

        return f"{self.schema}.{self.relation}"


def _model_profile(
    information_set: str,
    model_type: str,
    relation: str,
) -> ModelInputProfile:
    feature_set = get_model_feature_set(information_set, model_type)
    return ModelInputProfile(
        dataset=f"{information_set}_{model_type}",
        information_set=information_set,
        model_type=model_type,
        schema="ml",
        relation=relation,
        feature_columns=feature_set.feature_columns,
    )


MODEL_INPUT_PROFILES: tuple[ModelInputProfile, ...] = (
    _model_profile(
        INFORMATION_SET_KNOWN_AT_T,
        MODEL_TYPE_BASELINE,
        "known_at_t",
    ),
    _model_profile(
        INFORMATION_SET_KNOWN_FUTURES,
        MODEL_TYPE_BASELINE,
        "known_futures",
    ),
    _model_profile(
        INFORMATION_SET_KNOWN_AT_T,
        MODEL_TYPE_SMARD,
        "known_at_t_smard",
    ),
    _model_profile(
        INFORMATION_SET_KNOWN_FUTURES,
        MODEL_TYPE_SMARD,
        "known_futures_smard",
    ),
)

CANONICAL_MODEL_AUDIT_DATASETS: tuple[str, ...] = (
    "known_futures_baseline",
    "known_futures_smard",
)
