"""Contracts for the canonical PegelOnline water-level history bootstrap."""

from pathlib import Path


def _repository_root() -> Path:
    return next(
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "pyproject.toml").is_file()
    )


def test_water_level_history_bootstrap_defines_exact_current_contract() -> None:
    sql_path = (
        _repository_root()
        / "src"
        / "data_pipelines"
        / "postgres"
        / "source_preparation"
        / "bootstrap_pegel_water_level_history.sql"
    )
    sql = sql_path.read_text(encoding="utf-8")

    expected_table_definition = """CREATE TABLE IF NOT EXISTS pegel_online.water_level_history (
    "timestamp" timestamp with time zone NOT NULL,
    pegel_nr character varying(50) NOT NULL,
    value numeric,
    CONSTRAINT water_level_history_pkey PRIMARY KEY (pegel_nr, "timestamp")
);"""
    expected_column_contract = """ARRAY[
        'timestamp:timestamp with time zone:NO',
        'pegel_nr:character varying(50):NO',
        'value:numeric:YES'
    ]::text[]"""

    assert "CREATE SCHEMA IF NOT EXISTS pegel_online;" in sql
    assert expected_table_definition in sql
    assert expected_column_contract in sql
    assert "actual_relation_kind IS DISTINCT FROM 'r'" in sql
    assert "ARRAY['pegel_nr', 'timestamp']::text[]" in sql
    assert "RAISE EXCEPTION" in sql
    assert "CREATE INDEX" not in sql
    assert "COMMENT ON TABLE pegel_online.water_level_history" in sql
    assert sql.count("COMMENT ON COLUMN pegel_online.water_level_history") == 3


def test_water_level_history_bootstrap_has_no_destructive_or_compatibility_sql() -> (
    None
):
    sql_path = (
        _repository_root()
        / "src"
        / "data_pipelines"
        / "postgres"
        / "source_preparation"
        / "bootstrap_pegel_water_level_history.sql"
    )
    normalized_sql = sql_path.read_text(encoding="utf-8").upper()

    for forbidden_statement in (
        "ALTER TABLE",
        "DELETE FROM",
        "DROP ",
        "TRUNCATE ",
        "UPDATE ",
    ):
        assert forbidden_statement not in normalized_sql
