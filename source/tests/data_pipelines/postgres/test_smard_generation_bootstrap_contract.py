from __future__ import annotations

from pathlib import Path
import re


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
DDL_PATH = (
    PROJECT_ROOT
    / "src"
    / "data_pipelines"
    / "postgres"
    / "source_preparation"
    / "bootstrap_smard_power_plant_generation.sql"
)


def test_smard_generation_bootstrap_is_idempotent_and_fail_closed() -> None:
    sql = DDL_PATH.read_text(encoding="utf-8")
    normalized_sql = re.sub(r"\s+", " ", sql)

    assert "CREATE SCHEMA IF NOT EXISTS smard" in sql
    assert (
        "CREATE TABLE IF NOT EXISTS smard.power_plant_generation ( "
        '"Timestamp" timestamp with time zone NOT NULL, '
        '"Kraftwerk" text NOT NULL, '
        '"Block" text NOT NULL, '
        '"Leistung_MW" double precision, '
        "CONSTRAINT pk_smard_power_plant_generation "
        'PRIMARY KEY ("Timestamp", "Kraftwerk", "Block") )'
        in normalized_sql
    )
    for column_contract in (
        "Timestamp:timestamp with time zone:NO",
        "Kraftwerk:text:NO",
        "Block:text:NO",
        "Leistung_MW:double precision:YES",
    ):
        assert column_contract in sql
    assert "pg_catalog.format_type(attribute.atttypid, attribute.atttypmod)" in sql

    assert "must be an ordinary table" in sql
    assert "column contract mismatch" in sql
    assert (
        "ARRAY['Timestamp', 'Kraftwerk', 'Block']::text[]" in normalized_sql
    )
    assert "primary-key contract mismatch" in sql
    assert (
        "CREATE INDEX IF NOT EXISTS "
        "power_plant_generation_kraftwerk_timestamp_idx "
        'ON smard.power_plant_generation ("Kraftwerk", "Timestamp")'
        in normalized_sql
    )
    assert "ARRAY['Kraftwerk', 'Timestamp']::text[]" in normalized_sql
    assert "actual_access_method IS DISTINCT FROM 'btree'::name" in sql
    assert "actual_is_ready IS DISTINCT FROM true" in sql
    assert "import index contract mismatch" in sql
    assert "COMMENT ON TABLE smard.power_plant_generation" in sql

    upper_sql = sql.upper()
    for forbidden_statement in (
        "ALTER TABLE",
        "DROP TABLE",
        "TRUNCATE TABLE",
        "DELETE FROM",
        "UPDATE SMARD.POWER_PLANT_GENERATION",
    ):
        assert forbidden_statement not in upper_sql
