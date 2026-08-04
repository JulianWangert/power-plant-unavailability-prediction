"""Build the match table between geo resources and SMARD power plant time series."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

import pandas as pd
from rapidfuzz import fuzz, process
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine


from database.table_refresh import clear_table_rows
from environment.configloader import get_postgres_engine
from database.postgres_relations import (
    dataframe_to_sql_on_conflict_do_nothing,
    inspector_get_columns,
    inspector_has_table,
)


OUTPUT_TABLE = "smard.power_plant_name_matches"
ACCEPTED_VIEW = "smard.accepted_power_plant_name_matches"
GEO_VIEW = "geo.evaluable_power_plant_gauge_station_matches"
SMARD_VIEW = "smard.power_plant_blocks"

SMARD_MATCH_COLUMN_CONTRACT = {
    "geo_resource_eic": "text",
    "geo_resource_name": "text",
    "geo_resource_name_norm": "text",
    "proposed_smard_kraftwerk_raw": "text",
    "proposed_smard_kraftwerk_display": "text",
    "proposed_smard_kraftwerk_norm": "text",
    "match_score": "double precision",
    "runner_up_score": "double precision",
    "candidate_count": "integer",
    "score_margin": "double precision",
    "name_is_ambiguous": "boolean",
    "accepted_by_policy": "boolean",
    "requires_manual_review": "boolean",
}
SMARD_MATCH_WRITE_COLUMNS = tuple(SMARD_MATCH_COLUMN_CONTRACT)[:9]
SMARD_GENERATED_COLUMNS = frozenset(tuple(SMARD_MATCH_COLUMN_CONTRACT)[9:])

RE_NON_ALPHANUM = re.compile(r"[^a-z0-9\s]")
RE_WHITESPACE = re.compile(r"\s+")
UMLAUT_MAP = str.maketrans(
    {
        "ä": "ae",
        "ö": "oe",
        "ü": "ue",
        "ß": "ss",
        "Ä": "ae",
        "Ö": "oe",
        "Ü": "ue",
    }
)


@dataclass(frozen=True)
class FuzzyEvidence:
    name: str | None
    score: float
    runner_up_score: float | None


def _get_target_engine() -> Engine:
    return get_postgres_engine()


def _normalize_name(value: object) -> str:
    if value is None:
        return ""

    text_value = str(value).strip().lower().replace("_", " ")
    if not text_value or text_value == "nan":
        return ""

    text_value = text_value.translate(UMLAUT_MAP)
    text_value = "".join(
        char
        for char in unicodedata.normalize("NFKD", text_value)
        if not unicodedata.combining(char)
    )
    text_value = RE_NON_ALPHANUM.sub(" ", text_value)
    return RE_WHITESPACE.sub(" ", text_value).strip()


def _fuzzy_match_evidence(query_name: str, choices: list[str]) -> FuzzyEvidence:
    """Return the best distinct normalized name plus its runner-up score."""
    if not query_name or not choices:
        return FuzzyEvidence(name=None, score=0.0, runner_up_score=None)

    hits = process.extract(query_name, choices, scorer=fuzz.WRatio, limit=2)
    if not hits:
        return FuzzyEvidence(name=None, score=0.0, runner_up_score=None)

    matched_name, score, _ = hits[0]
    runner_up_score = float(hits[1][1]) if len(hits) > 1 else None
    return FuzzyEvidence(
        name=matched_name,
        score=float(score),
        runner_up_score=runner_up_score,
    )


def _read_geo_names(engine: Engine) -> pd.DataFrame:
    query = text(
        f'SELECT DISTINCT "resource_eic" AS geo_resource_eic, '
        f'"resource_name" AS geo_resource_name '
        f"FROM {GEO_VIEW} "
        f'WHERE "resource_name" IS NOT NULL '
        f'ORDER BY "resource_eic", "resource_name"'
    )
    return pd.read_sql_query(query, engine)


def _read_smard_names(engine: Engine) -> pd.DataFrame:
    query = text(
        f"""
		SELECT DISTINCT
			"Kraftwerk" AS smard_power_plant_raw,
			REPLACE("Kraftwerk", '_', ' ') AS smard_power_plant_display
		FROM {SMARD_VIEW}
		WHERE "Kraftwerk" IS NOT NULL
		ORDER BY "Kraftwerk"
		"""
    )
    return pd.read_sql_query(query, engine)


def _normalize_postgres_type(column_type: object) -> str:
    return str(column_type).strip().lower().replace("character varying", "varchar")


def _validate_smard_match_table_contract(
    connection: Connection,
    table_name: str,
) -> None:
    """Require the exact SQL-owned SMARD evidence table before replacing rows."""
    inspector = inspect(connection)
    if not inspector_has_table(inspector, table_name):
        raise ValueError(
            f"Target table {table_name} does not exist. Run "
            "bootstrap_smard_match_contract.sql before rebuilding matches."
        )
    if not inspector_has_table(inspector, ACCEPTED_VIEW):
        raise ValueError(
            f"Required acceptance view {ACCEPTED_VIEW} does not exist. Run "
            "bootstrap_smard_match_contract.sql before rebuilding matches."
        )

    columns = inspector_get_columns(inspector, table_name)
    actual_names = tuple(str(column["name"]) for column in columns)
    expected_names = tuple(SMARD_MATCH_COLUMN_CONTRACT)
    actual_types = {
        str(column["name"]): _normalize_postgres_type(column["type"])
        for column in columns
    }
    expected_types = {
        name: _normalize_postgres_type(column_type)
        for name, column_type in SMARD_MATCH_COLUMN_CONTRACT.items()
    }

    missing_columns = sorted(set(expected_names).difference(actual_names))
    unexpected_columns = sorted(set(actual_names).difference(expected_names))
    type_mismatches = sorted(
        f"{name}: expected {expected_types[name]}, found {actual_types[name]}"
        for name in expected_names
        if name in actual_types and actual_types[name] != expected_types[name]
    )
    generation_mismatches = sorted(
        str(column["name"])
        for column in columns
        if (column.get("computed") is not None)
        != (str(column["name"]) in SMARD_GENERATED_COLUMNS)
    )
    order_mismatch = (
        not missing_columns
        and not unexpected_columns
        and actual_names != expected_names
    )
    if not (
        missing_columns
        or unexpected_columns
        or type_mismatches
        or generation_mismatches
        or order_mismatch
    ):
        return

    details: list[str] = []
    if missing_columns:
        details.append("missing columns: " + ", ".join(missing_columns))
    if unexpected_columns:
        details.append("unexpected columns: " + ", ".join(unexpected_columns))
    if type_mismatches:
        details.append("type mismatches: " + "; ".join(type_mismatches))
    if generation_mismatches:
        details.append(
            "generated-column mismatches: " + ", ".join(generation_mismatches)
        )
    if order_mismatch:
        details.append("column order differs from the documented contract")
    raise ValueError(
        f"Database contract mismatch for {table_name}: {'; '.join(details)}. "
        "Apply bootstrap_smard_match_contract.sql to a clean current schema before "
        "rebuilding matches."
    )


def _read_accepted_count(connection: Connection) -> int:
    """Read the effective match count from the database-owned acceptance view."""
    return int(
        connection.execute(text(f"SELECT count(*) FROM {ACCEPTED_VIEW}")).scalar_one()
    )


def _refresh_table_data(
    engine: Engine,
    df: pd.DataFrame,
    table_name: str,
) -> int:
    """Replace evidence rows without creating or altering database objects in Python."""

    with engine.begin() as conn:
        _validate_smard_match_table_contract(conn, table_name)
        clear_table_rows(conn, table_name)
        dataframe_to_sql_on_conflict_do_nothing(
            df,
            table_name,
            conn,
            conflict_columns=["geo_resource_eic"],
            create_if_missing=False,
        )
        return _read_accepted_count(conn)


def build_smard_matchtable() -> tuple[int, int]:
    """Write fuzzy-match evidence and let PostgreSQL decide which matches are active."""
    engine = _get_target_engine()

    geo_df = _read_geo_names(engine)
    smard_df = _read_smard_names(engine)

    if geo_df.empty:
        raise ValueError(f"Table {GEO_VIEW} is empty.")
    if smard_df.empty:
        raise ValueError(f"Table {SMARD_VIEW} is empty.")

    smard_work = smard_df.copy()
    smard_work["smard_power_plant_norm"] = smard_work["smard_power_plant_display"].map(
        _normalize_name
    )
    smard_work = smard_work[smard_work["smard_power_plant_norm"] != ""]

    if smard_work.empty:
        raise ValueError(
            "No usable power plant names found in smard.power_plant_blocks."
        )

    smard_work = smard_work.sort_values(
        ["smard_power_plant_norm", "smard_power_plant_raw"],
        kind="stable",
    )
    smard_choices = sorted(smard_work["smard_power_plant_norm"].unique().tolist())

    rows: list[dict[str, object]] = []

    for row in geo_df.itertuples(index=False):
        geo_name_norm = _normalize_name(row.geo_resource_name)
        evidence = _fuzzy_match_evidence(geo_name_norm, smard_choices)
        if evidence.name is None:
            candidates = smard_work.iloc[0:0]
        else:
            candidates = smard_work.loc[
                smard_work["smard_power_plant_norm"] == evidence.name
            ]
        matched = None if candidates.empty else candidates.iloc[0]

        rows.append(
            {
                "geo_resource_eic": row.geo_resource_eic,
                "geo_resource_name": row.geo_resource_name,
                "geo_resource_name_norm": geo_name_norm,
                "proposed_smard_kraftwerk_raw": (
                    None if matched is None else matched["smard_power_plant_raw"]
                ),
                "proposed_smard_kraftwerk_display": (
                    None if matched is None else matched["smard_power_plant_display"]
                ),
                "proposed_smard_kraftwerk_norm": evidence.name,
                "match_score": evidence.score,
                "runner_up_score": evidence.runner_up_score,
                "candidate_count": len(candidates),
            }
        )

    result_df = pd.DataFrame(rows, columns=SMARD_MATCH_WRITE_COLUMNS)
    if result_df["geo_resource_eic"].duplicated().any():
        duplicates = sorted(
            result_df.loc[
                result_df["geo_resource_eic"].duplicated(keep=False),
                "geo_resource_eic",
            ]
            .astype(str)
            .unique()
        )
        raise ValueError(
            "SMARD evidence source contains duplicate geo_resource_eic values: "
            + ", ".join(duplicates[:10])
        )
    accepted_count = _refresh_table_data(engine, result_df, OUTPUT_TABLE)
    return len(result_df), accepted_count


def main() -> None:
    """Run the module command-line workflow."""
    total, accepted = build_smard_matchtable()

    print("--- Matching finished ---")
    print(f"Evidence table: {OUTPUT_TABLE}")
    print(f"Total processed: {total}")
    print(f"Matches active through current manual reviews: {accepted}")


if __name__ == "__main__":
    main()
