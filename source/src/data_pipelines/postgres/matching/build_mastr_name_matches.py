"""Build the match table between ENTSO-E names and MaStR names."""

from __future__ import annotations

import argparse
import re
import unicodedata
from dataclasses import dataclass

import pandas as pd
from rapidfuzz import fuzz, process
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine


from environment.configloader import get_postgres_engine
from database.postgres_relations import (
    dataframe_to_sql_on_conflict_do_nothing,
    inspector_get_columns,
    inspector_has_table,
)
from database.table_refresh import clear_table_rows

OUTPUT_TABLE = "geo.mastr_name_matches"
ENTSOE_TABLE = "entsoe.allocated_eic_codes"
MASTR_TABLE = "geo.mastr_units"

RE_NON_ALPHANUM = re.compile(r"[^a-z0-9\s]")
RE_WHITESPACE = re.compile(r"\s+")

UMLAUT_MAP = str.maketrans(
    {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "ae", "Ö": "oe", "Ü": "ue"}
)
LOCATION_STOPWORDS = {
    "am",
    "an",
    "bei",
    "der",
    "die",
    "gmbh",
    "kraftwerk",
    "und",
    "werk",
}
PSR_FUEL_TERMS = {
    "fossil brown coal lignite": {"braunkohle", "brown coal", "lignite"},
    "fossil coal derived gas": {"coal gas", "kohlegas"},
    "fossil gas": {"erdgas", "gas"},
    "fossil hard coal": {"hard coal", "steinkohle"},
    "fossil oil": {"heizoel", "mineral oil", "mineraloel", "oil"},
    "waste": {"abfall", "waste"},
}
MASTR_CAPACITY_TO_MW = 1_000.0
CAPACITY_RELATIVE_TOLERANCE = 0.25
CAPACITY_ABSOLUTE_TOLERANCE_MW = 25.0
MASTR_MATCH_COLUMN_CONTRACT = {
    "entsoe_rowid": "text",
    "entsoe_mrid": "text",
    "entsoe_long_name": "text",
    "entsoe_display_name": "text",
    "selected_entsoe_name": "text",
    "selected_source_column": "text",
    "mastr_rowid": "text",
    "mastr_einheit_id": "text",
    "mastr_name": "text",
    "match_score": "numeric",
    "long_name_score": "text",
    "display_name_score": "text",
    "accepted_by_policy": "numeric",
    "proposed_mastr_rowid": "bigint",
    "proposed_mastr_einheit_id": "text",
    "proposed_mastr_name": "text",
    "candidate_count": "integer",
    "name_is_ambiguous": "boolean",
    "location_consistent": "boolean",
    "fuel_consistent": "boolean",
    "capacity_consistent": "boolean",
    "capacity_difference_ratio": "double precision",
    "decision_reason": "text",
    "requires_manual_review": "boolean",
}


@dataclass
class FuzzyHit:
    name: str | None
    score: float


def _get_target_engine_from_config() -> Engine:
    return get_postgres_engine()


def _normalize_name(value: object) -> str:
    """Normalize text for fuzzy matching."""
    if value is None or pd.isna(value):
        return ""

    text_value = str(value).lower().strip()

    if not text_value or text_value == "nan":
        return ""

    text_value = text_value.translate(UMLAUT_MAP)

    text_value = "".join(
        c
        for c in unicodedata.normalize("NFKD", text_value)
        if not unicodedata.combining(c)
    )

    text_value = RE_NON_ALPHANUM.sub(" ", text_value)

    return RE_WHITESPACE.sub(" ", text_value).strip()


def _fuzzy_best_match(query_name: str, choices: list[str]) -> FuzzyHit:
    if not query_name or not choices:
        return FuzzyHit(name=None, score=0.0)

    hit = process.extractOne(query_name, choices, scorer=fuzz.WRatio)

    if hit is None:
        return FuzzyHit(name=None, score=0.0)

    matched_name, score, _ = hit
    return FuzzyHit(name=matched_name, score=float(score))


def _read_entsoe_names(engine: Engine) -> pd.DataFrame:
    query = text(
        f"""
        WITH outage_context AS (
            SELECT DISTINCT ON (resource_eic)
                resource_eic,
                resource_location,
                psr_type,
                nominal_power_mw
            FROM entsoe.unavailability_metadata
            WHERE resource_eic IS NOT NULL
            ORDER BY resource_eic, ts_start DESC NULLS LAST, created_at DESC NULLS LAST
        )
        SELECT
            ROW_NUMBER() OVER (
                ORDER BY allocated."mRID", allocated."long_Names.name", allocated."display_Names.name"
            ) AS entsoe_rowid,
            allocated."mRID" AS entsoe_mrid,
            allocated."long_Names.name" AS entsoe_long_name,
            allocated."display_Names.name" AS entsoe_display_name,
            context.resource_location AS entsoe_resource_location,
            context.psr_type AS entsoe_psr_type,
            context.nominal_power_mw AS entsoe_nominal_power_mw
        FROM {ENTSOE_TABLE} AS allocated
        LEFT JOIN outage_context AS context
          ON context.resource_eic = allocated."mRID"
        ORDER BY allocated."mRID", allocated."long_Names.name", allocated."display_Names.name"
        """
    )
    return pd.read_sql_query(query, engine)


def _read_mastr_names(engine: Engine) -> pd.DataFrame:
    query = text(
        f"""
        SELECT
            ROW_NUMBER() OVER (ORDER BY "MaStR-Nr. der Einheit") AS mastr_rowid,
            "MaStR-Nr. der Einheit" AS mastr_einheit_id,
            "Anzeige-Name der Einheit" AS mastr_name,
            "Energieträger" AS mastr_energy_carrier,
            "Hauptbrennstoff der Einheit" AS mastr_main_fuel,
            "Nettonennleistung der Einheit" AS mastr_net_capacity,
            "Bruttoleistung der Einheit" AS mastr_gross_capacity,
            "Bundesland" AS mastr_state,
            "Postleitzahl" AS mastr_postal_code,
            "Ort" AS mastr_city,
            "Gemeinde" AS mastr_municipality,
            "Landkreis" AS mastr_district
        FROM {MASTR_TABLE}
        ORDER BY "MaStR-Nr. der Einheit"
        """
    )
    return pd.read_sql_query(query, engine)


def _parse_numeric(value: object) -> float | None:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text_value = str(value).strip().replace("\u00a0", "").replace(" ", "")
    text_value = re.sub(r"[^0-9,.-]", "", text_value)
    if not text_value:
        return None
    if "," in text_value:
        text_value = text_value.replace(".", "").replace(",", ".")
    try:
        return float(text_value)
    except ValueError:
        return None


def _location_signal(entsoe_row: object, candidate: pd.Series) -> bool | None:
    entsoe_text = _normalize_name(
        " ".join(
            str(value)
            for value in (
                entsoe_row.entsoe_resource_location,
                entsoe_row.entsoe_long_name,
                entsoe_row.entsoe_display_name,
            )
            if value is not None and not pd.isna(value)
        )
    )
    candidate_values = [
        candidate.get("mastr_postal_code"),
        candidate.get("mastr_city"),
        candidate.get("mastr_municipality"),
        candidate.get("mastr_district"),
        candidate.get("mastr_state"),
    ]
    candidate_text = _normalize_name(
        " ".join(
            str(value)
            for value in candidate_values
            if value is not None and not pd.isna(value)
        )
    )
    if not entsoe_text or not candidate_text:
        return None

    candidate_tokens = {
        token
        for token in candidate_text.split()
        if len(token) >= 4 and token not in LOCATION_STOPWORDS
    }
    if not candidate_tokens:
        return None
    entsoe_tokens = set(entsoe_text.split())
    return True if candidate_tokens.intersection(entsoe_tokens) else None


def _fuel_signal(entsoe_psr_type: object, candidate: pd.Series) -> bool | None:
    psr_type = _normalize_name(entsoe_psr_type)
    expected_terms = PSR_FUEL_TERMS.get(psr_type)
    candidate_fuel = _normalize_name(
        " ".join(
            str(value)
            for value in (
                candidate.get("mastr_energy_carrier"),
                candidate.get("mastr_main_fuel"),
            )
            if value is not None and not pd.isna(value)
        )
    )
    if expected_terms is None or not candidate_fuel:
        return None
    candidate_tokens = set(candidate_fuel.split())
    return any(
        set(_normalize_name(term).split()).issubset(candidate_tokens)
        for term in expected_terms
    )


def _capacity_signal(
    entsoe_nominal_power_mw: object,
    candidate: pd.Series,
) -> tuple[bool | None, float | None]:
    entsoe_capacity = _parse_numeric(entsoe_nominal_power_mw)
    mastr_capacity_raw = _parse_numeric(candidate.get("mastr_net_capacity"))
    if mastr_capacity_raw is None:
        mastr_capacity_raw = _parse_numeric(candidate.get("mastr_gross_capacity"))
    if entsoe_capacity is None or entsoe_capacity <= 0 or mastr_capacity_raw is None:
        return None, None

    mastr_capacity_mw = mastr_capacity_raw / MASTR_CAPACITY_TO_MW
    absolute_difference = abs(mastr_capacity_mw - entsoe_capacity)
    difference_ratio = absolute_difference / entsoe_capacity
    consistent = (
        absolute_difference <= CAPACITY_ABSOLUTE_TOLERANCE_MW
        or difference_ratio <= CAPACITY_RELATIVE_TOLERANCE
    )
    return consistent, difference_ratio


def _evaluate_candidate(entsoe_row: object, candidate: pd.Series) -> dict[str, object]:
    location_consistent = _location_signal(entsoe_row, candidate)
    fuel_consistent = _fuel_signal(entsoe_row.entsoe_psr_type, candidate)
    capacity_consistent, capacity_difference_ratio = _capacity_signal(
        entsoe_row.entsoe_nominal_power_mw,
        candidate,
    )
    signals = (location_consistent, fuel_consistent, capacity_consistent)
    return {
        "candidate": candidate,
        "location_consistent": location_consistent,
        "fuel_consistent": fuel_consistent,
        "capacity_consistent": capacity_consistent,
        "capacity_difference_ratio": capacity_difference_ratio,
        "corroboration_count": sum(signal is True for signal in signals),
        "conflict_count": sum(signal is False for signal in signals),
    }


def _select_candidate(
    entsoe_row: object,
    candidates: pd.DataFrame,
    match_score: float,
    min_score: float,
) -> tuple[pd.Series | None, dict[str, object], bool, str]:
    if candidates.empty:
        return None, {}, False, "no_name_candidate"

    evaluations = [
        _evaluate_candidate(entsoe_row, candidate)
        for _, candidate in candidates.sort_values(
            "mastr_einheit_id", kind="stable"
        ).iterrows()
    ]
    evaluations.sort(
        key=lambda item: (
            -int(item["corroboration_count"]),
            int(item["conflict_count"]),
            float(item["capacity_difference_ratio"])
            if item["capacity_difference_ratio"] is not None
            else float("inf"),
            str(item["candidate"]["mastr_einheit_id"]),
        )
    )
    selected = evaluations[0]

    if match_score < min_score:
        return selected["candidate"], selected, False, "name_score_below_threshold"
    if len(evaluations) == 1:
        if int(selected["conflict_count"]) > 0:
            return (
                selected["candidate"],
                selected,
                False,
                "unique_name_conflicts_with_source_context",
            )
        return (
            selected["candidate"],
            selected,
            True,
            "unique_name_without_context_conflict",
        )

    eligible = [
        item
        for item in evaluations
        if int(item["corroboration_count"]) > 0 and int(item["conflict_count"]) == 0
    ]
    if len(eligible) == 1 and eligible[0] is selected:
        return (
            selected["candidate"],
            selected,
            True,
            "ambiguous_name_resolved_by_context",
        )
    return (
        selected["candidate"],
        selected,
        False,
        "ambiguous_name_requires_manual_review",
    )


def _normalize_postgres_type(column_type: object) -> str:
    return str(column_type).strip().lower().replace("character varying", "varchar")


def _validate_mastr_match_table_contract(
    connection: Connection,
    table_name: str,
) -> None:
    """Require the complete documented MaStR match table contract."""

    inspector = inspect(connection)
    if not inspector_has_table(inspector, table_name):
        raise ValueError(
            f"Target table {table_name} does not exist. Provision the documented "
            "current database schema before rebuilding matches."
        )

    columns = inspector_get_columns(inspector, table_name)
    actual_names = tuple(str(column["name"]) for column in columns)
    expected_names = tuple(MASTR_MATCH_COLUMN_CONTRACT)
    actual_types = {
        str(column["name"]): _normalize_postgres_type(column["type"])
        for column in columns
    }
    expected_types = {
        name: _normalize_postgres_type(column_type)
        for name, column_type in MASTR_MATCH_COLUMN_CONTRACT.items()
    }

    missing_columns = sorted(set(expected_names).difference(actual_names))
    unexpected_columns = sorted(set(actual_names).difference(expected_names))
    type_mismatches = sorted(
        f"{name}: expected {expected_types[name]}, found {actual_types[name]}"
        for name in expected_names
        if name in actual_types and actual_types[name] != expected_types[name]
    )
    order_mismatch = (
        not missing_columns
        and not unexpected_columns
        and actual_names != expected_names
    )
    if not (missing_columns or unexpected_columns or type_mismatches or order_mismatch):
        return

    details: list[str] = []
    if missing_columns:
        details.append("missing columns: " + ", ".join(missing_columns))
    if unexpected_columns:
        details.append("unexpected columns: " + ", ".join(unexpected_columns))
    if type_mismatches:
        details.append("type mismatches: " + "; ".join(type_mismatches))
    if order_mismatch:
        details.append("column order differs from the documented contract")
    raise ValueError(
        f"Database contract mismatch for {table_name}: {'; '.join(details)}. "
        "Provision the documented current database schema before rebuilding matches."
    )


def _refresh_table_data(engine: Engine, df: pd.DataFrame, table_name: str) -> None:
    """Refresh table content while preserving the table object."""
    with engine.begin() as conn:
        _validate_mastr_match_table_contract(conn, table_name)
        clear_table_rows(conn, table_name)

        dataframe_to_sql_on_conflict_do_nothing(
            df,
            table_name,
            conn,
            create_if_missing=False,
        )


def build_name_matches(
    min_score: float = 80.0, output_table: str = OUTPUT_TABLE
) -> tuple[int, int]:
    """Build fuzzy matches between ENTSO-E names and MaStR names."""
    engine = _get_target_engine_from_config()

    entsoe_df = _read_entsoe_names(engine)
    mastr_df = _read_mastr_names(engine)

    if entsoe_df.empty:
        raise ValueError(f"Table {ENTSOE_TABLE} is empty.")
    if mastr_df.empty:
        raise ValueError(f"Table {MASTR_TABLE} is empty.")

    mastr_work = mastr_df.copy()
    mastr_work["mastr_name_norm"] = mastr_work["mastr_name"].map(_normalize_name)
    mastr_work = mastr_work[mastr_work["mastr_name_norm"] != ""]

    if mastr_work.empty:
        raise ValueError("No usable names found in MaStR.")

    mastr_work = mastr_work.sort_values(
        ["mastr_name_norm", "mastr_einheit_id"],
        kind="stable",
    )
    mastr_choices = sorted(mastr_work["mastr_name_norm"].unique().tolist())

    rows: list[dict[str, object]] = []

    for row in entsoe_df.itertuples(index=False):
        long_name_norm = _normalize_name(row.entsoe_long_name)
        display_name_norm = _normalize_name(row.entsoe_display_name)

        long_hit = _fuzzy_best_match(long_name_norm, mastr_choices)
        display_hit = _fuzzy_best_match(display_name_norm, mastr_choices)

        if display_hit.score > long_hit.score:
            selected_hit = display_hit
            selected_source = "display_Names.name"
            selected_entsoe_name = row.entsoe_display_name
        else:
            selected_hit = long_hit
            selected_source = "long_Names.name"
            selected_entsoe_name = row.entsoe_long_name

        if selected_hit.name is None:
            candidates = mastr_work.iloc[0:0]
        else:
            candidates = mastr_work.loc[
                mastr_work["mastr_name_norm"] == selected_hit.name
            ]
        matched, evidence, accepted, decision_reason = _select_candidate(
            row,
            candidates,
            selected_hit.score,
            min_score,
        )

        proposed_mastr_rowid = None if matched is None else matched["mastr_rowid"]
        proposed_mastr_einheit_id = (
            None if matched is None else matched["mastr_einheit_id"]
        )
        proposed_mastr_name = None if matched is None else matched["mastr_name"]

        rows.append(
            {
                "entsoe_rowid": row.entsoe_rowid,
                "entsoe_mrid": row.entsoe_mrid,
                "entsoe_long_name": row.entsoe_long_name,
                "entsoe_display_name": row.entsoe_display_name,
                "selected_entsoe_name": selected_entsoe_name,
                "selected_source_column": selected_source,
                "mastr_rowid": proposed_mastr_rowid if accepted else None,
                "mastr_einheit_id": proposed_mastr_einheit_id if accepted else None,
                "mastr_name": proposed_mastr_name if accepted else None,
                "proposed_mastr_rowid": proposed_mastr_rowid,
                "proposed_mastr_einheit_id": proposed_mastr_einheit_id,
                "proposed_mastr_name": proposed_mastr_name,
                "match_score": float(selected_hit.score),
                "long_name_score": float(long_hit.score),
                "display_name_score": float(display_hit.score),
                "accepted_by_policy": int(accepted),
                "candidate_count": len(candidates),
                "name_is_ambiguous": len(candidates) > 1,
                "location_consistent": evidence.get("location_consistent"),
                "fuel_consistent": evidence.get("fuel_consistent"),
                "capacity_consistent": evidence.get("capacity_consistent"),
                "capacity_difference_ratio": evidence.get("capacity_difference_ratio"),
                "decision_reason": decision_reason,
                "requires_manual_review": not accepted,
            }
        )

    result_df = pd.DataFrame(rows)
    _refresh_table_data(engine, result_df, output_table)

    accepted_count = int((result_df["accepted_by_policy"] == 1).sum())
    return len(result_df), accepted_count


def main() -> None:
    """Run the module command-line workflow."""
    parser = argparse.ArgumentParser(
        description="Fuzzy matching between ENTSO-E EIC names and MaStR names."
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=80.0,
        help="Minimum score threshold for accepted matches (default: 80).",
    )
    parser.add_argument(
        "--output-table",
        type=str,
        default=OUTPUT_TABLE,
        help=f"Target table in DB (default: {OUTPUT_TABLE}).",
    )
    args = parser.parse_args()

    total, accepted = build_name_matches(
        min_score=args.min_score, output_table=args.output_table
    )

    print("--- Matching finished ---")
    print(f"Table: {args.output_table}")
    print(f"Total processed: {total}")
    print(
        f"Evidence-accepted matches (minimum name score {args.min_score}): {accepted}"
    )


if __name__ == "__main__":
    main()
