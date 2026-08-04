from __future__ import annotations

from pathlib import Path
import re


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
SOURCE_PREPARATION_DIR = (
    PROJECT_ROOT / "src" / "data_pipelines" / "postgres" / "source_preparation"
)
PEGEL_BOOTSTRAP = (
    SOURCE_PREPARATION_DIR / "bootstrap_pegel_history_materializations.sql"
)
SMARD_BOOTSTRAP = SOURCE_PREPARATION_DIR / "bootstrap_smard_power_plant_blocks.sql"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _compact(sql: str) -> str:
    return " ".join(sql.split())


def _assert_non_destructive(sql: str) -> None:
    destructive_statement = re.compile(
        r"(?im)^\s*(?:ALTER|DROP|TRUNCATE|INSERT|UPDATE|DELETE|MERGE)\b"
    )
    assert destructive_statement.search(sql) is None
    assert "CREATE OR REPLACE" not in sql.upper()


def test_pegel_history_bootstrap_creates_exact_dependency_order() -> None:
    sql = _read(PEGEL_BOOTSTRAP)
    relation_names = (
        "pegel_online.water_level_history_15min",
        "pegel_online.water_level_history_interpolated_15_min",
        "pegel_online.water_level_reference_stats_monthly",
        "pegel_online.water_level_reference_stats_overall",
        "pegel_online.stations_with_sufficient_water_level_history_15min",
    )
    created_relations = tuple(
        re.findall(
            r"CREATE MATERIALIZED VIEW IF NOT EXISTS\s+"
            r"([a-z0-9_.]+)",
            sql,
        )
    )

    assert created_relations == relation_names
    assert sql.count("WITH NO DATA;") == 5
    assert sql.count("must be a materialized view") == 1
    assert sql.count("column contract mismatch") == 1
    assert sql.count("materialized-view definition mismatch") == 1
    assert "pg_get_viewdef(relation_oid, true)" in sql
    assert "pg_catalog.format_type(" in sql
    assert "SET LOCAL TIME ZONE 'Europe/Berlin';" in sql

    for raw_dependency in (
        "pegel_online.water_level_history",
        "pegel_online.stations",
    ):
        assert f"('{raw_dependency}')" in sql
    assert "must be an ordinary table before PegelOnline" in sql
    for index_name in (
        "water_level_reference_stats_monthly_pegel_month_uidx",
        "water_level_reference_stats_overall_pegel_uidx",
    ):
        assert f"CREATE UNIQUE INDEX IF NOT EXISTS {index_name}" in _compact(sql)
        assert index_name in sql
    assert "index contract mismatch" in sql
    assert "actual_is_unique IS DISTINCT FROM true" in sql
    _assert_non_destructive(sql)


def test_pegel_history_bootstrap_preserves_current_formulas() -> None:
    sql = _read(PEGEL_BOOTSTRAP)
    compact_sql = _compact(sql)

    for column_contract in (
        "timestamp:timestamp with time zone:YES",
        "pegel_nr:character varying(50):YES",
        "value:numeric:YES",
        "status:text:YES",
        "uuid:uuid:YES",
        "number:character varying(50):YES",
        "monat:numeric:YES",
        "quantile_1_percent:double precision:YES",
        "quantile_99_percent:double precision:YES",
        "pegel_avg:numeric:YES",
        "datenpunkte_count:bigint:YES",
        "valid_from:timestamp with time zone:YES",
        "valid_to:timestamp with time zone:YES",
    ):
        assert column_contract in sql

    for formula_fragment in (
        'SELECT DISTINCT ON (pegel_nr, "timestamp")',
        '(EXTRACT(minute FROM "timestamp")::integer % 15) = 0',
        'EXTRACT(second FROM "timestamp") = 0::numeric',
        "TIMESTAMPTZ '2016-01-01 00:00:00 Europe/Berlin'",
        'ORDER BY pegel_nr, "timestamp", ctid',
        "generate_series(",
        "'00:15:00'::interval",
        "avg(source_new.value) AS avg_value",
        "count(b.lokaler_offset) OVER (",
        "PARTITION BY b.pegel_nr",
        "first_value(og.lokaler_offset) OVER (",
        "PARTITION BY og.pegel_nr, og.grp",
        "COALESCE(korrigierter_offset, 0::numeric)",
        "WHEN original_value IS NULL THEN 'interpoliert'::text",
        "ELSE 'original'::text",
        "WITH grouped AS MATERIALIZED (",
        "::double precision[]",
        "percentile_cont(",
        "quantiles[1] AS quantile_1_percent",
        "quantiles[7] AS quantile_99_percent",
        "HAVING count(*) < 32",
        "TIMESTAMPTZ '2016-12-31 00:00:00 Europe/Berlin'",
        "s.latitude IS NOT NULL",
        "s.longitude IS NOT NULL",
    ):
        assert formula_fragment in sql

    assert compact_sql.index(
        "pegel_online.water_level_history_15min AS"
    ) < compact_sql.index("pegel_online.water_level_history_interpolated_15_min AS")
    assert compact_sql.index(
        "pegel_online.water_level_history_interpolated_15_min AS"
    ) < compact_sql.index("pegel_online.water_level_reference_stats_monthly AS")
    assert compact_sql.index(
        "pegel_online.water_level_reference_stats_monthly AS"
    ) < compact_sql.index("pegel_online.water_level_reference_stats_overall AS")
    assert compact_sql.index(
        "pegel_online.water_level_reference_stats_overall AS"
    ) < compact_sql.index(
        "pegel_online.stations_with_sufficient_water_level_history_15min AS"
    )


def test_pegel_refresh_script_uses_bootstrap_dependency_order() -> None:
    refresh_sql = _read(
        SOURCE_PREPARATION_DIR / "refresh_pegel_history_materializations.sql"
    )
    relation_names = (
        "pegel_online.water_level_history_15min",
        "pegel_online.water_level_history_interpolated_15_min",
        "pegel_online.water_level_reference_stats_monthly",
        "pegel_online.water_level_reference_stats_overall",
        "pegel_online.stations_with_sufficient_water_level_history_15min",
    )
    positions = [
        refresh_sql.index(f"REFRESH MATERIALIZED VIEW {relation_name}")
        for relation_name in relation_names
    ]

    assert positions == sorted(positions)
    for relation_name in relation_names:
        assert relation_name in _read(PEGEL_BOOTSTRAP)


def test_smard_blocks_bootstrap_is_idempotent_and_fail_closed() -> None:
    sql = _read(SMARD_BOOTSTRAP)
    compact_sql = _compact(sql)

    assert (
        "CREATE MATERIALIZED VIEW IF NOT EXISTS "
        "smard.power_plant_blocks AS" in compact_sql
    )
    assert (
        'SELECT DISTINCT "Kraftwerk", "Block" '
        "FROM smard.power_plant_generation WITH NO DATA;" in compact_sql
    )
    assert "smard.power_plant_generation must be an ordinary table" in sql
    assert "smard.power_plant_blocks must be a materialized view" in sql
    assert "Kraftwerk:text:YES" in sql
    assert "Block:text:YES" in sql
    assert "column contract mismatch" in sql
    assert "pg_get_viewdef(" in sql
    assert "materialized-view definition mismatch" in sql
    assert "COMMENT ON MATERIALIZED VIEW smard.power_plant_blocks" in sql
    _assert_non_destructive(sql)


def test_smard_importer_refreshes_the_bootstrapped_materialization() -> None:
    importer = PROJECT_ROOT.joinpath(
        "src/data_pipelines/smard/import_generation_time_series.py"
    ).read_text(encoding="utf-8")

    assert "SELECT to_regclass('smard.power_plant_blocks')" in importer
    assert '"REFRESH MATERIALIZED VIEW smard.power_plant_blocks"' in importer
