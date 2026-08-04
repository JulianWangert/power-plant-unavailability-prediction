from __future__ import annotations

from pathlib import Path
import re

from data_pipelines.postgres.model_views import rebuild_model_views


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
SOURCE_PREPARATION_DIR = (
    PROJECT_ROOT / "src" / "data_pipelines" / "postgres" / "source_preparation"
)


def _read_source_preparation_sql(filename: str) -> str:
    return SOURCE_PREPARATION_DIR.joinpath(filename).read_text(encoding="utf-8")


def _compact(sql: str) -> str:
    return " ".join(sql.split())


def test_entsoe_source_materializations_are_provisioned_before_refresh() -> None:
    sql = _read_source_preparation_sql("refresh_entsoe_source_materializations.sql")
    relation_contracts = (
        (
            "entsoe.day_ahead_load_forecast_dedicated_renewables",
            "entsoe.day_ahead_load_processed",
        ),
        (
            "entsoe.day_ahead_prices",
            "entsoe.day_ahead_prices_15min",
        ),
    )

    for dependency, target in relation_contracts:
        create_statement = f"CREATE MATERIALIZED VIEW IF NOT EXISTS {target} AS"
        refresh_statement = f"REFRESH MATERIALIZED VIEW {target};"
        assert dependency in sql
        assert create_statement in sql
        assert refresh_statement in sql
        assert sql.index(create_statement) < sql.index(refresh_statement)

    assert sql.startswith("-- Canonical ENTSO-E source transformations")
    assert "BEGIN;" in sql
    assert sql.rstrip().endswith("COMMIT;")
    assert "SET LOCAL TIME ZONE 'Europe/Berlin';" in sql
    assert "relation_kind IS DISTINCT FROM 'r'::\"char\"" in sql
    assert "relation_kind IS DISTINCT FROM 'm'::\"char\"" in sql
    assert "must be an ordinary table" in sql
    assert "must be a materialized view" in sql
    assert "column contract mismatch" in sql
    assert "definition contract mismatch" in sql
    assert "pg_get_viewdef(relation_oid, true)" in sql

    destructive_statement = re.compile(
        r"(?im)^\s*(?:ALTER|DROP|TRUNCATE|INSERT|UPDATE|DELETE|MERGE)\b"
    )
    assert destructive_statement.search(sql) is None


def test_entsoe_load_materialization_preserves_current_a01_semantics() -> None:
    sql = _compact(
        _read_source_preparation_sql("refresh_entsoe_source_materializations.sql")
    )

    assert (
        'count(raw.total_forecast_mw) OVER ( ORDER BY raw."timestamp" ) '
        "AS total_load_group"
    ) in sql
    assert (
        "first_value(gap_filled.total_forecast_mw) OVER ( "
        "PARTITION BY gap_filled.total_load_group "
        'ORDER BY gap_filled."timestamp" ) AS total_forecast_mw'
    ) in sql
    assert "gap_filled.solar_forecast_mw AS solar_mw" in sql
    assert "gap_filled.wind_offshore_forecast_mw AS wind_offshore_mw" in sql
    assert "gap_filled.wind_onshore_forecast_mw AS wind_onshore_mw" in sql
    assert (
        "total_forecast_mw - (solar_mw + wind_offshore_mw + wind_onshore_mw) "
        "AS residual_load_mw"
    ) in sql
    assert "COALESCE" not in sql
    for column_contract in (
        "timestamp:timestamp with time zone",
        "total_forecast_mw:double precision",
        "solar_mw:double precision",
        "wind_offshore_mw:double precision",
        "wind_onshore_mw:double precision",
        "residual_load_mw:double precision",
    ):
        assert column_contract in sql


def test_entsoe_price_materialization_preserves_the_mtu_switch() -> None:
    sql = _compact(
        _read_source_preparation_sql("refresh_entsoe_source_materializations.sql")
    )

    assert "CROSS JOIN LATERAL generate_series(" in sql
    assert "source.\"timestamp\" + INTERVAL '45 minutes'" in sql
    assert "INTERVAL '15 minutes'" in sql
    assert sql.count("TIMESTAMPTZ '2025-10-01 00:00:00+02'") == 2
    assert (
        "WHERE source.\"timestamp\" < TIMESTAMPTZ '2025-10-01 00:00:00+02' UNION ALL"
    ) in sql
    assert (
        'WHERE source."timestamp" >= '
        "TIMESTAMPTZ '2025-10-01 00:00:00+02' WITH NO DATA"
    ) in sql
    assert "timestamp:timestamp with time zone" in sql
    assert "price_eur_mwh:double precision" in sql


def test_outage_scope_views_include_the_current_unplanned_contract() -> None:
    sql = _read_source_preparation_sql(
        "create_entsoe_outage_power_plant_scope_views.sql"
    )
    compact_sql = _compact(sql)
    scope_relations = (
        "entsoe.outage_power_plants",
        "entsoe.psr_type_outage_power_plants",
        "entsoe.unplanned_outage_power_plants",
    )
    create_positions = [
        sql.index(f"CREATE OR REPLACE VIEW {relation} AS")
        for relation in scope_relations
    ]

    assert create_positions == sorted(create_positions)
    assert "BEGIN;" not in sql
    assert "COMMIT;" not in sql
    assert "must be an ordinary table" in sql
    assert "must be an ordinary view" in sql
    assert "column contract mismatch" in sql
    assert "unavailability_metadata.business_type = 'Unplanned outage'" in compact_sql
    assert (
        "unavailability_metadata.psr_type = ANY "
        "( ARRAY[ 'Fossil Brown coal/Lignite'::text," in compact_sql
    )
    assert (
        "WHERE t.ts_start < "
        "'2026-05-01 00:00:00+02'::timestamp with time zone" in compact_sql
    )
    assert "SELECT DISTINCT ON (t.resource_eic)" in compact_sql
    assert 't.ts_start::date AS "letzte Aenderung"' in compact_sql
    assert "ORDER BY t.resource_eic, t.ts_start" in compact_sql
    assert "COMMENT ON VIEW entsoe.unplanned_outage_power_plants IS" in compact_sql

    destructive_statement = re.compile(
        r"(?im)^\s*(?:ALTER|DROP|TRUNCATE|INSERT|UPDATE|DELETE|MERGE)\b"
    )
    assert destructive_statement.search(sql) is None


def test_outage_rebuild_installs_scope_views_before_geo_consumers() -> None:
    assert rebuild_model_views.OUTAGE_VIEW_SCRIPT_ORDER == (
        "create_entsoe_unavailability_views.sql",
        "create_entsoe_outage_power_plant_scope_views.sql",
    )

    geo_sql = PROJECT_ROOT.joinpath(
        "src",
        "data_pipelines",
        "postgres",
        "matching",
        "rebuild_geo_location_views.sql",
    ).read_text(encoding="utf-8")
    assert "FROM entsoe.unplanned_outage_power_plants" in geo_sql
