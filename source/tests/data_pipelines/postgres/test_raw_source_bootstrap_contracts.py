from __future__ import annotations

from pathlib import Path
import re


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
POSTGRES_SCRIPTS_DIR = PROJECT_ROOT / "src" / "data_pipelines" / "postgres"
SOURCE_PREPARATION_DIR = POSTGRES_SCRIPTS_DIR / "source_preparation"
MATCHING_DIR = POSTGRES_SCRIPTS_DIR / "matching"


def _read_sql(directory: Path, filename: str) -> str:
    return directory.joinpath(filename).read_text(encoding="utf-8")


def _compact(sql: str) -> str:
    compact_sql = " ".join(sql.split())
    compact_sql = re.sub(r"\[\s+", "[", compact_sql)
    return re.sub(r"\s+\]", "]", compact_sql)


def _column_contract(sql: str) -> tuple[str, ...]:
    return tuple(re.findall(r"'([^'\r\n]+:(?:NO|YES))'", sql))


def _assert_safe_fail_closed_bootstrap(
    sql: str,
    *,
    schema_name: str,
    table_names: tuple[str, ...],
) -> None:
    compact_sql = _compact(sql)
    created_tables = tuple(
        re.findall(
            r"CREATE TABLE IF NOT EXISTS\s+([A-Za-z0-9_.]+)",
            sql,
        )
    )

    assert f"CREATE SCHEMA IF NOT EXISTS {schema_name}" in compact_sql
    assert created_tables == table_names
    assert "must be an ordinary table" in sql
    assert "column contract mismatch" in sql
    assert "primary-key contract mismatch" in sql
    assert "pg_catalog.format_type(" in sql
    assert sql.count("RAISE EXCEPTION") >= 3

    destructive_statement = re.compile(
        r"(?im)^\s*(?:ALTER|DROP|TRUNCATE|INSERT|UPDATE|DELETE|MERGE)\b"
    )
    assert destructive_statement.search(sql) is None


def test_entsoe_bootstrap_declares_all_raw_table_contracts() -> None:
    sql = _read_sql(
        SOURCE_PREPARATION_DIR,
        "bootstrap_entsoe_source_tables.sql",
    )
    table_names = (
        "entsoe.actual_generation",
        "entsoe.allocated_eic_codes",
        "entsoe.day_ahead_load_forecast_dedicated_renewables",
        "entsoe.day_ahead_prices",
        "entsoe.unavailability_metadata",
        "entsoe.unavailability_periods",
        "entsoe.week_ahead_load_forecast",
    )
    _assert_safe_fail_closed_bootstrap(
        sql,
        schema_name="entsoe",
        table_names=table_names,
    )

    expected_columns = (
        "timestamp:timestamp with time zone:NO",
        "Biomass_Actual Aggregated:double precision:YES",
        "Fossil Brown coal/Lignite_Actual Aggregated:double precision:YES",
        "Fossil Brown coal/Lignite_Actual Consumption:double precision:YES",
        "Fossil Coal-derived gas_Actual Aggregated:double precision:YES",
        "Fossil Coal-derived gas_Actual Consumption:double precision:YES",
        "Fossil Gas_Actual Aggregated:double precision:YES",
        "Fossil Gas_Actual Consumption:double precision:YES",
        "Fossil Hard coal_Actual Aggregated:double precision:YES",
        "Fossil Hard coal_Actual Consumption:double precision:YES",
        "Fossil Oil_Actual Aggregated:double precision:YES",
        "Fossil Oil_Actual Consumption:double precision:YES",
        "Geothermal_Actual Aggregated:double precision:YES",
        "Hydro Pumped Storage_Actual Aggregated:double precision:YES",
        "Hydro Pumped Storage_Actual Consumption:double precision:YES",
        ("Hydro Run-of-river and poundage_Actual Aggregated:double precision:YES"),
        ("Hydro Run-of-river and poundage_Actual Consumption:double precision:YES"),
        "Hydro Water Reservoir_Actual Aggregated:double precision:YES",
        "Hydro Water Reservoir_Actual Consumption:double precision:YES",
        "Nuclear_Actual Aggregated:double precision:YES",
        "Nuclear_Actual Consumption:double precision:YES",
        "Other_Actual Aggregated:double precision:YES",
        "Other renewable_Actual Aggregated:double precision:YES",
        "Solar_Actual Aggregated:double precision:YES",
        "Waste_Actual Aggregated:double precision:YES",
        "Waste_Actual Consumption:double precision:YES",
        "Wind Offshore_Actual Aggregated:double precision:YES",
        "Wind Onshore_Actual Aggregated:double precision:YES",
        "Solar_Actual Consumption:double precision:YES",
        "Other renewable_Actual Consumption:double precision:YES",
        "Wind Onshore_Actual Consumption:double precision:YES",
        "mRID:character varying(50):NO",
        "docStatus.value:text:YES",
        "attributeInstanceComponent.attribute:text:YES",
        "long_Names.name:text:YES",
        "display_Names.name:text:YES",
        "lastRequest_DateAndOrTime.date:text:YES",
        "deactivationRequested_DateAndOrTime.date:text:YES",
        "eICCode_MarketParticipant.streetAddress.townDetail:text:YES",
        "eICCode_MarketParticipant.vATCode_Names.name:text:YES",
        "eICCode_MarketParticipant.aCERCode_Names.name:text:YES",
        "description:text:YES",
        "eICResponsible_MarketParticipant.mRID:text:YES",
        "Function_Names.name:text:YES",
        "eICParent_MarketDocument.mRID:text:YES",
        "timestamp:timestamp with time zone:NO",
        "total_forecast_mw:double precision:YES",
        "solar_forecast_mw:double precision:NO",
        "wind_offshore_forecast_mw:double precision:YES",
        "wind_onshore_forecast_mw:double precision:NO",
        "timestamp:timestamp with time zone:NO",
        "price_eur_mwh:double precision:NO",
        "m_rid:character varying(50):NO",
        "revision_number:integer:NO",
        "doc_type:text:YES",
        "created_at:timestamp with time zone:YES",
        "doc_status:text:YES",
        "ts_start:timestamp with time zone:YES",
        "ts_end:timestamp with time zone:YES",
        "business_type:text:YES",
        "MapCode:text:YES",
        "MapTypeCode:text:YES",
        "EIC:text:YES",
        "resource_eic:text:YES",
        "resource_name:text:YES",
        "resource_location:text:YES",
        "psr_type:text:YES",
        "gen_unit_eic:text:YES",
        "gen_unit_name:text:YES",
        "nominal_power_mw:numeric:YES",
        "m_rid:character varying(50):NO",
        "revision_number:integer:NO",
        "period_start:timestamp with time zone:NO",
        "period_end:timestamp with time zone:NO",
        "available_mw:numeric:YES",
        "timestamp:timestamp with time zone:NO",
        "min_forecasted_load_mw:double precision:NO",
        "max_forecasted_load_mw:double precision:NO",
    )
    assert _column_contract(sql) == expected_columns

    compact_sql = _compact(sql)
    for primary_key in (
        "ARRAY['timestamp']::text[]",
        "ARRAY['mRID']::text[]",
        "ARRAY['m_rid', 'revision_number']::text[]",
        ("ARRAY['m_rid', 'revision_number', 'period_start', 'period_end']::text[]"),
    ):
        assert primary_key in compact_sql

    expected_indexes = {
        "idx_unavailability_periods_mrid_revision": (
            "m_rid",
            "revision_number",
        ),
        "idx_unavailability_periods_period_start": ("period_start",),
        "idx_unavailability_periods_period_end": ("period_end",),
    }
    for index_name, columns in expected_indexes.items():
        column_sql = ", ".join(columns)
        assert (
            f"CREATE INDEX IF NOT EXISTS {index_name} "
            f"ON entsoe.unavailability_periods ({column_sql})" in compact_sql
        )
        array_sql = ", ".join(f"'{column}'" for column in columns)
        assert f"ARRAY[{array_sql}]::text[]" in compact_sql
        assert index_name in sql
    assert "index contract mismatch" in sql


def test_mastr_units_bootstrap_preserves_exact_64_column_contract() -> None:
    sql = _read_sql(
        SOURCE_PREPARATION_DIR,
        "bootstrap_mastr_units.sql",
    )
    _assert_safe_fail_closed_bootstrap(
        sql,
        schema_name="geo",
        table_names=("geo.mastr_units",),
    )
    expected_names = (
        "MaStR-Nr. der Einheit",
        "Anzeige-Name der Einheit",
        "Betriebs-Status",
        "Energieträger",
        "Bruttoleistung der Einheit",
        "Nettonennleistung der Einheit",
        "Inbetriebnahmedatum der Einheit",
        "Inbetriebnahmedatum der Einheit am aktuellen Standort",
        "Registrierungsdatum der Einheit",
        "Bundesland",
        "Postleitzahl",
        "Ort",
        "Straße",
        "Hausnummer",
        "Gemarkung",
        "Flurstück",
        "Gemeindeschlüssel",
        "Gemeinde",
        "Landkreis",
        "Koordinate: Breitengrad (WGS84)",
        "Koordinate: Längengrad (WGS84)",
        "Überwiegende Nutzungsart der Fläche vor Errichtung",
        "Bereich der überwiegenden Nutzungsart der Fläche vor Errichtu",
        "Größe der in Anspruch genommenen Fläche in Hektar",
        "Zusätzliche Merkmale der Fläche und der aktuellen Flächennut",
        "Technologie der Stromerzeugung",
        "Volleinspeisung oder Teileinspeisung",
        "Art der Solaranlage",
        "Anzahl der Solar-Module",
        "Hauptausrichtung der Solar-Module",
        "Hauptneigungswinkel der Solar-Module",
        "Nutzungsbereich des Gebäudes mit Solaranlage",
        "Name des Solarparks",
        "Lichte Höhe in Meter",
        "Name des Windparks",
        "Wind an Land oder auf See",
        "Nabenhöhe der Windenergieanlage",
        "Rotordurchmesser der Windenergieanlage",
        "Hersteller der Windenergieanlage",
        "Typenbezeichnung",
        "Hauptbrennstoff der Einheit",
        "MaStR-Nr. der Speichereinheit",
        "Speichertechnologie",
        "Nutzbare Speicherkapazität in kWh",
        "Letzte Aktualisierung",
        "Datum der endgültigen Stilllegung",
        "Datum der geplanten Inbetriebnahme",
        "Name des Anlagenbetreibers (nur Org.)",
        "\tMaStR-Nr. des Anlagenbetreibers",
        "MaStR-Nr. der Genehmigung",
        "Name des Anschluss-Netzbetreibers",
        "MaStR-Nr. des Anschluss-Netzbetreibers",
        "Netzbetreiberprüfung",
        "Spannungsebene",
        "MaStR-Nr. der Lokation",
        "MaStR-Nr. der EEG-Anlage",
        "EEG-Anlagenschlüssel",
        "Inbetriebnahmedatum der EEG-Anlage",
        "Installierte Leistung der EEG-Anlage",
        "Zuschlagnummer (EEG/KWK-Ausschreibung)",
        "MaStR-Nr. der KWK-Anlage",
        "Inbetriebnahmedatum der KWK-Anlage",
        "Elektrische KWK-Leistung",
        "Thermische Nutzleistung in kW",
    )
    expected_names_sql = sql.split(
        "expected_column_names text[] := ARRAY[",
        maxsplit=1,
    )[1].split("]::text[];", maxsplit=1)[0]
    declared_names = tuple(
        value.replace(r"\0009", "\t")
        for value in re.findall(r"(?:U&)?'([^']+)'", expected_names_sql)
    )
    table_definition = sql.split(
        "CREATE TABLE IF NOT EXISTS geo.mastr_units (",
        maxsplit=1,
    )[1].split(
        "    CONSTRAINT pk_geo_mastr_units",
        maxsplit=1,
    )[0]
    created_columns = tuple(
        (
            (unicode_name or quoted_name).replace(r"\0009", "\t"),
            data_type,
            bool(not_null),
        )
        for unicode_name, quoted_name, data_type, not_null in re.findall(
            (
                r'(?m)^\s+(?:U&"([^"]+)"|"([^"]+)")\s+'
                r"(text|numeric)(\s+NOT NULL)?,\s*$"
            ),
            table_definition,
        )
    )
    expected_created_columns = tuple(
        (
            name,
            "numeric" if ordinal_position in (20, 21) else "text",
            ordinal_position == 1,
        )
        for ordinal_position, name in enumerate(expected_names, start=1)
    )

    assert len(expected_names) == 64
    assert declared_names == expected_names
    assert created_columns == expected_created_columns
    assert "WHEN ordinal_position IN (20, 21) THEN 'numeric'" in sql
    assert "ELSE 'text'" in sql
    assert "ordinal_position = 1 THEN 'NO' ELSE 'YES'" in sql
    assert "source_file" not in sql
    assert "ARRAY['MaStR-Nr. der Einheit']::text[]" in _compact(sql)


def test_manual_location_bootstrap_declares_exact_contract() -> None:
    sql = _read_sql(
        MATCHING_DIR,
        "bootstrap_manual_location_match_contract.sql",
    )
    _assert_safe_fail_closed_bootstrap(
        sql,
        schema_name="geo",
        table_names=("geo.manual_power_plant_location_matches",),
    )

    assert _column_contract(sql) == (
        "Resource EIC:text:NO",
        "Kraftwerk Name:text:YES",
        "Ort:text:YES",
        "Breitengrad (Lat):numeric:YES",
        "Längengrad (Long):numeric:YES",
        "source_url_1:text:YES",
        "source_url_2:text:YES",
    )
    assert "ARRAY['Resource EIC']::text[]" in _compact(sql)


def test_rebap_bootstrap_declares_exact_contract() -> None:
    sql = _read_sql(
        SOURCE_PREPARATION_DIR,
        "bootstrap_rebap_imbalance_prices.sql",
    )
    _assert_safe_fail_closed_bootstrap(
        sql,
        schema_name="market",
        table_names=("market.rebap_imbalance_prices",),
    )

    assert _column_contract(sql) == (
        "timestamp:timestamp with time zone:NO",
        "rebap_preis:double precision:YES",
        "nrv_saldo_mw:double precision:YES",
    )
    assert "ARRAY['timestamp']::text[]" in _compact(sql)


def test_pegel_stations_bootstrap_declares_exact_contract() -> None:
    sql = _read_sql(
        SOURCE_PREPARATION_DIR,
        "bootstrap_pegel_stations.sql",
    )
    _assert_safe_fail_closed_bootstrap(
        sql,
        schema_name="pegel_online",
        table_names=("pegel_online.stations",),
    )

    assert _column_contract(sql) == (
        "uuid:uuid:NO",
        "number:character varying(50):YES",
        "shortname:text:YES",
        "longname:text:YES",
        "km:numeric:YES",
        "agency:text:YES",
        "longitude:numeric:YES",
        "latitude:numeric:YES",
        "water_shortname:text:YES",
        "water_longname:text:YES",
        "valid_from:timestamp with time zone:NO",
        "valid_to:timestamp with time zone:YES",
    )
    assert "ARRAY['uuid', 'valid_from']::text[]" in _compact(sql)


def test_german_holidays_bootstrap_declares_exact_contract() -> None:
    sql = _read_sql(
        SOURCE_PREPARATION_DIR,
        "bootstrap_german_holidays.sql",
    )
    _assert_safe_fail_closed_bootstrap(
        sql,
        schema_name="ref",
        table_names=("ref.german_holidays",),
    )

    assert _column_contract(sql) == (
        "holiday_date:date:NO",
        "holiday_name:text:NO",
        "holiday_type:text:YES",
        "scope:text:YES",
        "state_code:character varying(2):NO",
        "bundesland:text:YES",
    )
    assert "ARRAY['holiday_date', 'holiday_name', 'state_code']::text[]" in _compact(
        sql
    )


def test_opsd_bootstrap_declares_exact_keyless_contract() -> None:
    sql = _read_sql(
        SOURCE_PREPARATION_DIR,
        "bootstrap_opsd_conventional_power_plants.sql",
    )
    _assert_safe_fail_closed_bootstrap(
        sql,
        schema_name="geo",
        table_names=("geo.opsd_conventional_power_plants_de",),
    )
    expected_types = (
        ("id", "text"),
        ("name_bnetza", "text"),
        ("block_bnetza", "text"),
        ("name_uba", "text"),
        ("company", "text"),
        ("street", "text"),
        ("postcode", "text"),
        ("city", "text"),
        ("state", "text"),
        ("country", "text"),
        ("capacity_net_bnetza", "numeric(14,4)"),
        ("capacity_gross_uba", "numeric(14,4)"),
        ("energy_source", "text"),
        ("technology", "text"),
        ("chp", "boolean"),
        ("chp_capacity_uba", "numeric(14,4)"),
        ("commissioned", "bigint"),
        ("commissioned_original", "text"),
        ("retrofit", "bigint"),
        ("shutdown", "bigint"),
        ("status", "text"),
        ("type", "text"),
        ("lat", "numeric(10,6)"),
        ("lon", "numeric(10,6)"),
        ("eic_code_plant", "text"),
        ("eic_code_block", "text"),
        ("efficiency_data", "numeric(8,5)"),
        ("efficiency_source", "text"),
        ("efficiency_estimate", "numeric(8,5)"),
        ("energy_source_level_1", "text"),
        ("energy_source_level_2", "text"),
        ("energy_source_level_3", "text"),
        ("eeg", "boolean"),
        ("network_node", "text"),
        ("voltage", "text"),
        ("network_operator", "text"),
        ("merge_comment", "text"),
        ("comment", "text"),
    )
    expected_contract = tuple(
        f"{column}:{data_type}:YES" for column, data_type in expected_types
    )
    table_definition = (
        _compact(sql)
        .split(
            "CREATE TABLE IF NOT EXISTS geo.opsd_conventional_power_plants_de (",
            maxsplit=1,
        )[1]
        .split(");", maxsplit=1)[0]
    )

    assert len(expected_types) == 38
    assert _column_contract(sql) == expected_contract
    assert "PRIMARY KEY" not in table_definition.upper()
    assert "actual_primary_key IS NOT NULL" in _compact(sql)


def test_workflow_bootstraps_every_raw_target_before_its_writer() -> None:
    workflow = PROJECT_ROOT.joinpath("docs/workflow_reference.md").read_text(
        encoding="utf-8"
    )
    bootstrap_to_writers = {
        (
            "src/data_pipelines/postgres/source_preparation/"
            "bootstrap_entsoe_source_tables.sql"
        ): (
            "python -m data_pipelines.entsoe.import_allocated_eic_codes",
            "python -m data_pipelines.dsee.import_unavailability_metadata",
            "python -m data_pipelines.dsee.import_unavailability_periods",
            (
                "python -m data_pipelines.entsoe.api_requests."
                "actual_generation_per_psr_type"
            ),
            (
                "python -m data_pipelines.entsoe.api_requests."
                "day_ahead_load_forecast_dedicated_renewables"
            ),
            "python -m data_pipelines.entsoe.api_requests.day_ahead_prices",
            ("python -m data_pipelines.entsoe.api_requests.week_ahead_load_forecast"),
        ),
        ("src/data_pipelines/postgres/source_preparation/bootstrap_mastr_units.sql"): (
            "python -m data_pipelines.marktstammdatenregister.import_power_suppliers",
        ),
        (
            "src/data_pipelines/postgres/matching/"
            "bootstrap_manual_location_match_contract.sql"
        ): ("python -m data_pipelines.manual_matching.import",),
        (
            "src/data_pipelines/postgres/source_preparation/"
            "bootstrap_rebap_imbalance_prices.sql"
        ): ("python -m data_pipelines.netztransparenz.import_rebap",),
        (
            "src/data_pipelines/postgres/source_preparation/"
            "bootstrap_pegel_stations.sql"
        ): ("python -m data_pipelines.pegel_online.api_requests.get_stations",),
        (
            "src/data_pipelines/postgres/source_preparation/"
            "bootstrap_german_holidays.sql"
        ): ("python -m data_pipelines.holidays.holiday",),
        (
            "src/data_pipelines/postgres/source_preparation/"
            "bootstrap_opsd_conventional_power_plants.sql"
        ): (
            "python -m data_pipelines.open_power_system_data."
            "import_conventional_powerplants",
        ),
    }

    for bootstrap, writers in bootstrap_to_writers.items():
        bootstrap_position = workflow.index(bootstrap)
        for writer in writers:
            assert bootstrap_position < workflow.index(writer)
