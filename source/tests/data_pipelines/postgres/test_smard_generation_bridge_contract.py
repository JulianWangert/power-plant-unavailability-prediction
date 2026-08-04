from __future__ import annotations

from pathlib import Path


from data_pipelines.postgres.model_views import rebuild_model_views


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
DATA_SCRIPTS_DIR = (
    PROJECT_ROOT / "src" / "data_pipelines" / "postgres" / "model_views"
)


def test_smard_bridge_preserves_the_match_table_and_materializes_complete_hours() -> (
    None
):
    bridge_sql = (
        DATA_SCRIPTS_DIR / "mv_smard_generation_by_resource_hour.sql"
    ).read_text(encoding="utf-8")

    assert (
        "CREATE MATERIALIZED VIEW analytics.smard_generation_by_resource_hour"
        in bridge_sql
    )
    assert "FROM smard.accepted_power_plant_name_matches AS matches" in bridge_sql
    assert "JOIN current_geo_resources AS geo" in bridge_sql
    quarter_sum = bridge_sql.index(
        'sum(generation."Leistung_MW") AS smard_generation_mw'
    )
    hourly_average = bridge_sql.index("avg(smard_generation_mw) AS smard_generation_mw")
    assert quarter_sum < hourly_average
    assert 'GROUP BY generation."Kraftwerk", generation."Timestamp"' in bridge_sql
    assert (
        "date_trunc('hour', source_timestamp, 'UTC') + INTERVAL '1 hour'" in bridge_sql
    )
    assert "HAVING count(DISTINCT source_timestamp) = 4" in bridge_sql
    assert "smard_generation_quarter_count" in bridge_sql
    assert "smard_generation_quarter_count <> 4" in bridge_sql
    assert "date_bin(" in bridge_sql
    assert (
        "CREATE UNIQUE INDEX smard_generation_by_resource_hour_resource_timestamp_uidx"
        in bridge_sql
    )
    assert "DROP TABLE smard.power_plant_name_matches" not in bridge_sql
    assert "INSERT INTO smard.power_plant_name_matches" not in bridge_sql
    assert "UPDATE smard.power_plant_name_matches" not in bridge_sql


def test_model_views_use_only_the_materialized_smard_bridge() -> None:
    base_sql = (DATA_SCRIPTS_DIR / "mv_timeseries.sql").read_text(encoding="utf-8")
    feature_sql = (DATA_SCRIPTS_DIR / "mv_timeseries_features.sql").read_text(
        encoding="utf-8"
    )

    assert "LEFT JOIN analytics.smard_generation_by_resource_hour smard" in base_sql
    assert "FROM smard.power_plant_generation" not in base_sql
    assert "smard.accepted_power_plant_name_matches" not in base_sql
    assert "t.smard_generation_mw" in feature_sql
    assert (
        "lag(smard_generation_mw, 1) OVER w AS smard_generation_mw_lag_1h"
        in feature_sql
    )
    assert (
        "avg(smard_generation_mw) OVER (w RANGE BETWEEN INTERVAL '24 hours' "
        "PRECEDING AND INTERVAL '1 hour' PRECEDING) "
        "AS smard_generation_mw_avg_prev_24h"
        in feature_sql
    )


def test_full_rebuild_creates_the_smard_bridge_before_the_base_timeseries() -> None:
    order = rebuild_model_views.MODEL_VIEW_SCRIPT_ORDER
    assert order.index("mv_smard_generation_by_resource_hour.sql") < order.index(
        "mv_timeseries.sql"
    )
    assert (
        rebuild_model_views.BASE_TIMESERIES_RELATION
        not in rebuild_model_views.DEPENDENT_RELATIONS
    )
    assert (
        rebuild_model_views.SMARD_GENERATION_BRIDGE_RELATION
        not in rebuild_model_views.DEPENDENT_RELATIONS
    )
    assert (
        rebuild_model_views.HISTORY_WARMUP_RELATION
        not in rebuild_model_views.DEPENDENT_RELATIONS
    )
    assert rebuild_model_views.DEPENDENT_RELATIONS == (
        ("ml", "known_at_t_smard"),
        ("ml", "known_futures_smard"),
        ("ml", "known_at_t"),
        ("ml", "known_futures"),
        ("analytics", "timeseries_features"),
    )
