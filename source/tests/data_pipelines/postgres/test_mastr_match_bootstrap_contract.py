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
    / "matching"
    / "bootstrap_mastr_match_contract.sql"
)


def _read_ddl() -> str:
    return DDL_PATH.read_text(encoding="utf-8")


def test_mastr_match_bootstrap_declares_the_current_table_contract() -> None:
    sql = _read_ddl()
    normalized_sql = re.sub(r"\s+", " ", sql)
    table_definition = normalized_sql.split(
        "CREATE TABLE IF NOT EXISTS geo.mastr_name_matches (", maxsplit=1
    )[1].split(");", maxsplit=1)[0]
    expected_columns = (
        "entsoe_rowid text",
        "entsoe_mrid text NOT NULL",
        "entsoe_long_name text",
        "entsoe_display_name text",
        "selected_entsoe_name text",
        "selected_source_column text",
        "mastr_rowid text",
        "mastr_einheit_id text",
        "mastr_name text",
        "match_score numeric",
        "long_name_score text",
        "display_name_score text",
        "accepted_by_policy numeric",
        "proposed_mastr_rowid bigint",
        "proposed_mastr_einheit_id text",
        "proposed_mastr_name text",
        "candidate_count integer",
        "name_is_ambiguous boolean",
        "location_consistent boolean",
        "fuel_consistent boolean",
        "capacity_consistent boolean",
        "capacity_difference_ratio double precision",
        "decision_reason text",
        "requires_manual_review boolean",
    )
    positions = [table_definition.index(column) for column in expected_columns]

    assert positions == sorted(positions)
    assert len(positions) == 24
    assert (
        "CONSTRAINT pk_geo_mastr_name_matches PRIMARY KEY (entsoe_mrid)"
        in table_definition
    )
    assert "accepted_by_threshold" not in sql


def test_mastr_match_bootstrap_is_idempotent_and_fails_closed() -> None:
    sql = _read_ddl()
    upper_sql = sql.upper()

    assert "CREATE SCHEMA IF NOT EXISTS geo" in sql
    assert upper_sql.count("CREATE TABLE IF NOT EXISTS") == 1
    assert "must be a permanent ordinary table without row-level security" in sql
    assert "FULL JOIN actual_columns AS actual USING (ordinal_position)" in sql
    assert "FULL JOIN actual_constraints AS actual USING (constraint_name)" in sql
    assert "FULL JOIN actual_indexes AS actual USING (index_name)" in sql
    assert "exact 24-column" in sql
    assert "exact primary-key contract" in sql
    assert "exact index contract" in sql
    assert "COMMENT ON COLUMN geo.mastr_name_matches.accepted_by_policy" in sql

    forbidden_fragments = (
        "ALTER ",
        "DROP ",
        "TRUNCATE ",
        "INSERT ",
        "UPDATE ",
        "DELETE ",
        "MERGE ",
        "RENAME ",
        "MIGRAT",
        "BACKFILL",
        "CREATE OR REPLACE",
    )
    for fragment in forbidden_fragments:
        assert fragment not in upper_sql


def test_mastr_match_bootstrap_validates_non_column_contracts() -> None:
    sql = _read_ddl()
    normalized_sql = re.sub(r"\s+", " ", sql)

    assert "relation.relpersistence" in sql
    assert "relation.relrowsecurity" in sql
    assert "relation.relforcerowsecurity" in sql
    assert "attribute.attgenerated = 's' AS is_generated" in normalized_sql
    assert "attribute.attidentity <> '' AS is_identity" in normalized_sql
    assert "attribute.attcollation = type_record.typcollation" in normalized_sql
    assert "ARRAY['entsoe_mrid']::text[]" in normalized_sql
    assert "access_method.amname AS access_method" in normalized_sql
    assert "index_record.indpred IS NOT NULL AS has_predicate" in normalized_sql
    assert "index_record.indexprs IS NOT NULL AS has_expression" in normalized_sql
