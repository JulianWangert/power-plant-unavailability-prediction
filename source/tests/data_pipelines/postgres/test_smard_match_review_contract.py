from __future__ import annotations

from pathlib import Path

from data_pipelines.postgres.model_views import rebuild_model_views


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
POSTGRES_SCRIPTS_DIR = PROJECT_ROOT / "src" / "data_pipelines" / "postgres"
MATCHING_SCRIPTS_DIR = POSTGRES_SCRIPTS_DIR / "matching"
SOURCE_PREPARATION_SCRIPTS_DIR = POSTGRES_SCRIPTS_DIR / "source_preparation"
SMARD_BOOTSTRAP = "bootstrap_smard_match_contract.sql"


def _read_sql(filename: str) -> str:
    script_paths = [
        directory / filename
        for directory in (MATCHING_SCRIPTS_DIR, SOURCE_PREPARATION_SCRIPTS_DIR)
        if (directory / filename).exists()
    ]
    assert len(script_paths) == 1, filename
    return script_paths[0].read_text(encoding="utf-8")


def _compact(sql: str) -> str:
    return " ".join(sql.split())


def test_smard_bootstrap_owns_evidence_diagnostics_in_postgres() -> None:
    sql = _compact(_read_sql(SMARD_BOOTSTRAP))

    expected_columns = (
        "geo_resource_eic text PRIMARY KEY",
        "geo_resource_name text NOT NULL",
        "geo_resource_name_norm text NOT NULL",
        "proposed_smard_kraftwerk_raw text",
        "proposed_smard_kraftwerk_display text",
        "proposed_smard_kraftwerk_norm text",
        "match_score double precision NOT NULL",
        "runner_up_score double precision",
        "candidate_count integer NOT NULL",
        "score_margin double precision GENERATED ALWAYS AS",
        "name_is_ambiguous boolean GENERATED ALWAYS AS",
        "accepted_by_policy boolean GENERATED ALWAYS AS",
        "requires_manual_review boolean GENERATED ALWAYS AS (true) STORED",
    )
    positions = [sql.index(fragment) for fragment in expected_columns]

    assert positions == sorted(positions)
    assert "match_score >= 90.0::double precision" in sql
    assert "match_score - runner_up_score >= 5.0::double precision" in sql
    assert "accepted_by_policy IS NOT NULL" not in sql
    assert "CREATE TABLE IF NOT EXISTS smard.power_plant_name_matches" in sql
    assert "generated-expression, default, identity, or collation contract" in sql


def test_smard_bootstrap_requires_a_current_explicit_review() -> None:
    sql = _compact(_read_sql(SMARD_BOOTSTRAP))
    view_sql = sql.split(
        "CREATE VIEW smard.accepted_power_plant_name_matches AS", maxsplit=1
    )[1]

    review_columns = (
        "geo_resource_eic text PRIMARY KEY",
        "reviewed_proposed_smard_kraftwerk_raw text NOT NULL",
        "accepted_smard_kraftwerk_raw text",
        "is_accepted boolean NOT NULL",
        "reviewed_by text NOT NULL",
        "reviewed_at timestamp with time zone NOT NULL DEFAULT now()",
        "review_note text NOT NULL",
    )
    review_table_sql = sql.split(
        "CREATE TABLE IF NOT EXISTS smard.power_plant_name_match_reviews (",
        maxsplit=1,
    )[1].split(");", maxsplit=1)[0]
    positions = [review_table_sql.index(fragment) for fragment in review_columns]

    assert positions == sorted(positions)
    assert (
        "is_accepted = (accepted_smard_kraftwerk_raw IS NOT NULL)"
        in review_table_sql
    )
    assert (
        "reviews.accepted_smard_kraftwerk_raw AS smard_kraftwerk_raw" in view_sql
    )
    assert (
        "reviews.reviewed_proposed_smard_kraftwerk_raw = "
        "evidence.proposed_smard_kraftwerk_raw"
        in view_sql
    )
    assert "WHERE reviews.is_accepted" in view_sql
    assert "WHERE evidence.accepted_by_policy" not in view_sql
    assert "match_was_overridden" in view_sql


def test_smard_bootstrap_is_idempotent_and_fail_closed() -> None:
    sql = _read_sql(SMARD_BOOTSTRAP)
    upper_sql = sql.upper()

    assert not (
        MATCHING_SCRIPTS_DIR / "provision_smard_match_contract.sql"
    ).exists()
    assert upper_sql.count("CREATE TABLE IF NOT EXISTS") == 2
    assert upper_sql.count("CREATE INDEX IF NOT EXISTS") == 2
    assert "CREATE OR REPLACE VIEW" not in upper_sql
    assert "PG_GET_VIEWDEF" in upper_sql
    assert "FULL JOIN ACTUAL_CONSTRAINTS" in upper_sql
    assert "FULL JOIN ACTUAL_INDEXES" in upper_sql
    assert "incompatible view definition" in sql

    forbidden_fragments = (
        "DROP ",
        "ALTER ",
        "INSERT ",
        "UPDATE ",
        "DELETE ",
        "TRUNCATE ",
        "MERGE ",
        "BEGIN;",
        "COMMIT;",
        "MIGRAT",
        "BACKFILL",
        "PROVISION",
    )
    for fragment in forbidden_fragments:
        assert fragment not in upper_sql


def test_smard_curation_is_not_part_of_a_routine_model_rebuild() -> None:
    rebuild_scripts = (
        *rebuild_model_views.MODEL_VIEW_SCRIPT_ORDER,
        *rebuild_model_views.OUTAGE_VIEW_SCRIPT_ORDER,
    )
    assert "curate_smard_power_plant_name_matches.sql" not in rebuild_scripts


def test_smard_curation_is_explicit_fail_closed_and_versioned() -> None:
    sql = _read_sql("curate_smard_power_plant_name_matches.sql")

    assert sql.count("    ('11") == 51
    assert sql.count(", NULL, 'Rejected:") == 10
    assert "Expected exactly 51 versioned SMARD review decisions" in sql
    assert "Expected exactly 41 current manually accepted SMARD resources" in sql
    assert "ON CONFLICT (geo_resource_eic) DO NOTHING" in sql
    assert "conflicts with % persisted or stale manual decisions" in sql
    assert "contains an explicitly rejected legacy assignment" in sql

    corrected_pairs = (
        ("11WD8MITT5G----0", "Heizkraftwerk_Berlin_Mitte"),
        ("11WD7KWKN----KW1", "Kraftwerk_Knapsack_I"),
        ("11WD7KWKN1GBL203", "Kraftwerk_Knapsack_II"),
        ("11WD2HANN5C----0", "Gemeinschaftskraftwerk_Stöcken"),
        ("11WD2WILK000286V", "Kraftwerk_Onyx_Wilhelmshaven"),
        ("11WD2FFW-000203E", "Heizkraftwerk_West"),
        ("11WD7BISC5GKW23O", "Kraftwerk_Mainz"),
    )
    for resource_eic, smard_plant in corrected_pairs:
        assert f"('{resource_eic}'" in sql
        assert f"'{smard_plant}'" in sql

    rejected_eics = (
        "11WD7ENSD2SKW1-4",
        "11WD7ENSD5SKW3-E",
        "11WD7GKWE2S--KW8",
        "11WD2FARK000287K",
        "11WD7VOER1S--KWG",
        "11WD2WI1K000303F",
    )
    for resource_eic in rejected_eics:
        decision = next(
            line for line in sql.splitlines() if f"('{resource_eic}'" in line
        )
        assert ", NULL, 'Rejected:" in decision


def test_source_gate_rejects_legacy_or_unreviewed_smard_matches() -> None:
    sql = _read_sql("validate_repaired_sources_before_model_rebuild.sql")

    required_fragments = (
        "'smard.power_plant_name_match_reviews'",
        "SMARD match evidence table has % deviations from its exact 13-column/generated contract.",
        "attribute.attgenerated = 's' AS is_generated",
        "SMARD manual-review table has % deviations from its exact contract.",
        "SMARD manual-review table must preserve primary key (geo_resource_eic).",
        "evidence.match_score >= 90.0::double precision",
        "evidence.requires_manual_review IS DISTINCT FROM true",
        "SMARD manual reviews contain % stale, malformed, or unknown-source decisions.",
        "blocks.\"Kraftwerk\" = reviews.accepted_smard_kraftwerk_raw",
        "SMARD accepted-match view contains % rows without an exact current manual confirmation.",
        "SMARD accepted-match view omits % current manually accepted decisions.",
    )
    for fragment in required_fragments:
        assert fragment in sql

    assert "GROUP BY smard_kraftwerk_raw" not in sql
    assert "HAVING count(*) <> 1" in sql
