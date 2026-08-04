from __future__ import annotations

from pathlib import Path


def _project_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    raise RuntimeError("Could not locate repository root from pyproject.toml")


PROJECT_ROOT = _project_root()
GEO_SQL_PATH = (
    PROJECT_ROOT
    / "src"
    / "data_pipelines"
    / "postgres"
    / "matching"
    / "rebuild_geo_location_views.sql"
)


def _read_geo_sql() -> str:
    return GEO_SQL_PATH.read_text(encoding="utf-8")


def test_geo_resolution_uses_explicit_priority_and_blocks_ambiguous_fallback() -> None:
    sql = _read_geo_sql()

    assert "'manual'::text AS location_source" in sql
    assert "1::integer AS source_priority" in sql
    assert "'mastr'::text AS location_source" in sql
    assert "2::integer AS source_priority" in sql
    assert "'opsd'::text AS location_source" in sql
    assert "3::integer AS source_priority" in sql
    assert "matches.accepted_by_policy = 1::numeric" in sql
    assert "matches.requires_manual_review IS FALSE" in sql
    assert "ORDER BY resolution.source_priority" in sql
    assert "LIMIT 1" in sql
    assert "THEN 'ambiguous_manual'" in sql
    assert "THEN 'ambiguous_mastr'" in sql
    assert "ELSE 'ambiguous_opsd'" in sql
    assert "WHERE locations.location_is_resolved" in sql


def test_geo_resolution_versions_all_six_audited_opsd_decisions() -> None:
    sql = _read_geo_sql()
    expected_coordinates = {
        "11WD2WBWK000317H": ("52.442230", "10.764540"),
        "11WD7BEEC5XHAKW5": ("51.491000", "6.727490"),
        "11WD7BISC5GKW23O": ("50.026426", "8.237935"),
        "11WD7NEUR-B-KW-B": ("51.036500", "6.613320"),
        "11WD7NORF5G--KWG": ("51.221160", "6.731930"),
        "11WD8BOXB1L----J": ("51.419180", "14.569800"),
    }

    for resource_eic, (lat, lon) in expected_coordinates.items():
        assert resource_eic in sql
        assert lat in sql
        assert lon in sql

    assert "ON CONFLICT (resource_eic, reviewed_source, reviewed_at) DO NOTHING" in sql
    assert "PRIMARY KEY (resource_eic, reviewed_source, reviewed_at)" in sql
    assert "ORDER BY current_review.reviewed_at DESC" in sql
    assert "six versioned repository decisions" in sql
    assert "review.selected_lat = expected.selected_lat" in sql
    assert "review.selected_lon = expected.selected_lon" in sql
    assert (
        "current accepted resource-location reviews do not match a current source candidate"
        in sql
    )
    assert "IndexOeffentlich/2227891" in sql
    assert "IndexOeffentlich/2237383" in sql
    assert "volkswagen-ag-stellt-heizkraftwerk-west-auf-erdgas-um-16148" in sql


def test_opsd_resolution_never_chooses_an_unreviewed_coordinate_by_row_order() -> None:
    sql = _read_geo_sql()
    resolution_view = sql.split(
        "CREATE OR REPLACE VIEW geo.resource_location_resolutions AS", 1
    )[1].split("COMMENT ON VIEW geo.resource_location_resolutions", 1)[0]

    assert "count(DISTINCT (candidates.lat, candidates.lon))" in resolution_view
    assert "review_matches_candidate" in resolution_view
    assert "accepted_manual_reviewed" in resolution_view
    assert "accepted_mastr_reviewed" in resolution_view
    assert "accepted_opsd_reviewed" in sql
    assert "ambiguous OPSD resources were resolved without an accepted review" in sql
    for legacy_view in (
        "geo.opsd_location_matches",
        "geo.opsd_unmatched_power_plants",
        "geo.mastr_location_matches",
        "geo.needs_manual_matching",
        "geo.power_plant_locations",
        "geo.relevant_matching_candidates_opsd",
        "geo.mastr_location_candidates",
    ):
        assert legacy_view not in sql


def test_geo_contract_is_condensed_to_six_relations() -> None:
    sql = _read_geo_sql()

    assert sql.count("CREATE TABLE IF NOT EXISTS geo.") == 1
    assert sql.count("CREATE OR REPLACE VIEW geo.") == 3
    assert sql.count("CREATE MATERIALIZED VIEW geo.") == 2


def test_geo_resource_contract_owns_opsd_identity_and_static_capacity() -> None:
    sql = _read_geo_sql()

    assert "canonical_opsd_identity AS (" in sql
    assert "identity.opsd_match_level" in sql
    assert "identity.opsd_match_eic" in sql
    assert "identity.nominal_power_mw_source" in sql
    assert "Unexpected evaluable identity coverage" in sql
    assert "FROM analytics.static_resource_capacity" not in sql


def test_nearest_station_orders_by_exact_haversine_then_stable_station_keys() -> None:
    sql = _read_geo_sql()
    gauge_sql = sql.split(
        "CREATE MATERIALIZED VIEW geo.power_plant_gauge_station_matches", 1
    )[1].split(
        "CREATE UNIQUE INDEX power_plant_gauge_station_matches_resource_eic_idx",
        1,
    )[0]
    nearest_sql = gauge_sql.split("CROSS JOIN LATERAL (", 1)[1]
    nearest_sql = nearest_sql[: nearest_sql.index("LIMIT 1")]
    order_sql = nearest_sql.split("ORDER BY", 1)[1]

    assert "asin(" in nearest_sql
    assert "sqrt(" in nearest_sql
    assert "GREATEST(" in nearest_sql
    assert "LEAST(" in nearest_sql
    assert "acos(" not in nearest_sql
    assert "abs(stations.latitude" not in nearest_sql
    assert "candidate.distance_to_station_km" in nearest_sql
    assert "candidate.number" in nearest_sql
    assert "candidate.uuid" in nearest_sql
    assert (
        order_sql.index("candidate.distance_to_station_km")
        < order_sql.index("candidate.number")
        < order_sql.index("candidate.uuid")
    )


def test_geo_build_recreates_and_validates_both_materializations() -> None:
    sql = _read_geo_sql()

    assert sql.lstrip().startswith("-- Canonical")
    assert "Executed inside the model rebuild transaction" in sql
    assert "BEGIN;" not in sql
    assert "COMMIT;" not in sql
    assert (
        "DROP MATERIALIZED VIEW IF EXISTS "
        "geo.evaluable_power_plant_gauge_station_matches;"
    ) in sql
    assert (
        "DROP MATERIALIZED VIEW IF EXISTS geo.power_plant_gauge_station_matches;"
    ) in sql
    assert (
        "CREATE UNIQUE INDEX power_plant_gauge_station_matches_resource_eic_idx" in sql
    )
    assert (
        "CREATE UNIQUE INDEX "
        "evaluable_power_plant_gauge_station_matches_resource_eic_idx"
    ) in sql
    assert "distance_to_station_km < 30::double precision" in sql
    assert "to_jsonb(expected) IS DISTINCT FROM to_jsonb(actual)" in sql
    assert "Geo gauge matching differs from the resolved resource key set" in sql


def test_checkpointed_base_bootstraps_weather_state_before_geo_and_base() -> None:
    checkpointed_source = (
        PROJECT_ROOT
        / "src"
        / "data_pipelines"
        / "postgres"
        / "model_views"
        / "rebuild_model_views_checkpointed.py"
    ).read_text(encoding="utf-8")
    rebuild_source = (
        PROJECT_ROOT
        / "src"
        / "data_pipelines"
        / "postgres"
        / "model_views"
        / "rebuild_model_views.py"
    ).read_text(encoding="utf-8")
    sync_state_call = rebuild_source.index(
        "OPEN_METEO_SYNC_STATE_BOOTSTRAP_ORDER",
        rebuild_source.index("def rebuild_geo_checkpoint"),
    )
    geo_call = rebuild_source.index(
        "GEO_LOCATION_SCRIPT_ORDER",
        sync_state_call,
    )
    weather_sync_call = rebuild_source.index(
        "synchronize_location_changed_historical_weather(engine)",
        geo_call,
    )
    geo_stage_call = checkpointed_source.index(
        "rebuild_model_views.rebuild_geo_and_sync_location_weather"
    )
    base_call = checkpointed_source.index("BASE_SCRIPT_ORDER", geo_stage_call)

    assert sync_state_call < geo_call < weather_sync_call
    assert geo_stage_call < base_call
