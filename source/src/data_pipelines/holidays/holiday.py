"""Data pipeline workflow for holiday."""

from __future__ import annotations

from argparse import ArgumentParser
from datetime import date
import time
import re

import pandas as pd
import requests
from sqlalchemy import inspect
from sqlalchemy.engine import Connection, Engine


from environment.configloader import get_postgres_engine
from database.postgres_relations import (
    dataframe_to_sql_on_conflict_do_nothing,
    inspector_get_columns,
    inspector_has_table,
)
from database.table_refresh import clear_table_rows


TARGET_TABLE_NAME = "ref.german_holidays"
FEIERTAGE_API_BASE_URL = "https://feiertage-api.de/api/"
HOLIDAY_COLUMN_CONTRACT = {
    "holiday_date": "date",
    "holiday_name": "text",
    "holiday_type": "text",
    "scope": "text",
    "state_code": "varchar(2)",
    "bundesland": "text",
}
HOLIDAY_TABLE_PROVISIONING_HINT = (
    "Provision the exact six-column ref.german_holidays contract by running "
    "src/data_pipelines/postgres/source_preparation/bootstrap_german_holidays.sql "
    "before the holiday import."
)

DEFAULT_START_YEAR = 2016
DEFAULT_END_YEAR = 2025
REQUEST_TIMEOUT_SECONDS = 30
MAX_REQUEST_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 2.0

STATE_CODE_TO_BUNDESLAND: dict[str, str] = {
    "BW": "Baden-Württemberg",
    "BY": "Bayern",
    "BE": "Berlin",
    "BB": "Brandenburg",
    "HB": "Bremen",
    "HH": "Hamburg",
    "HE": "Hessen",
    "MV": "Mecklenburg-Vorpommern",
    "NI": "Niedersachsen",
    "NW": "Nordrhein-Westfalen",
    "RP": "Rheinland-Pfalz",
    "SL": "Saarland",
    "SN": "Sachsen",
    "ST": "Sachsen-Anhalt",
    "SH": "Schleswig-Holstein",
    "TH": "Thüringen",
}

HOLIDAY_TYPE_BY_NAME: dict[str, str] = {
    "Neujahrstag": "fixed",
    "Heilige Drei Könige": "fixed",
    "Tag der Arbeit": "fixed",
    "Tag der Deutschen Einheit": "fixed",
    "Internationaler Frauentag": "fixed",
    "Augsburger Friedensfest": "fixed",
    "Mariä Himmelfahrt": "fixed",
    "Reformationstag": "fixed",
    "Allerheiligen": "fixed",
    "Weltkindertag": "fixed",
    "1. Weihnachtstag": "fixed",
    "2. Weihnachtstag": "fixed",
    "Karfreitag": "movable",
    "Ostermontag": "movable",
    "Christi Himmelfahrt": "movable",
    "Pfingstmontag": "movable",
    "Fronleichnam": "movable",
    "Buß- und Bettag": "movable",
}


def _normalize_holiday_name(name: str) -> str:
    return re.sub(r"\s+", " ", name).strip()


def _holiday_type_for_name(name: str) -> str:
    return HOLIDAY_TYPE_BY_NAME.get(name, "fixed")


def _fetch_holiday_payload(
    session: requests.Session, year: int, land_code: str
) -> dict[str, dict[str, str]]:
    params = {"jahr": year, "nur_land": land_code}
    last_error: Exception | None = None

    for attempt in range(1, MAX_REQUEST_ATTEMPTS + 1):
        try:
            response = session.get(
                FEIERTAGE_API_BASE_URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError(
                    f"Unexpected API payload type for {year}/{land_code}: {type(payload)!r}"
                )
            return payload
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            if attempt == MAX_REQUEST_ATTEMPTS:
                raise RuntimeError(
                    f"Failed to fetch Feiertage API data for {year}/{land_code}"
                ) from exc
            time.sleep(RETRY_DELAY_SECONDS * attempt)

    if last_error is not None:
        raise last_error
    raise RuntimeError(f"Failed to fetch Feiertage API data for {year}/{land_code}")


def _add_api_holiday(
    rows: list[dict[str, object]],
    holiday_date: date,
    holiday_name: str,
    holiday_type: str,
    scope: str,
    state_code: str,
) -> None:
    rows.append(
        {
            "holiday_date": holiday_date,
            "holiday_name": holiday_name,
            "holiday_type": holiday_type,
            "scope": scope,
            "state_code": state_code,
            "bundesland": STATE_CODE_TO_BUNDESLAND.get(state_code),
        }
    )


def _build_holidays_for_year(
    session: requests.Session, year: int
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    national_payload = _fetch_holiday_payload(session, year, "NATIONAL")
    national_names = {_normalize_holiday_name(name) for name in national_payload.keys()}

    for state_code in STATE_CODE_TO_BUNDESLAND:
        state_payload = _fetch_holiday_payload(session, year, state_code)
        for raw_name, details in state_payload.items():
            holiday_name = _normalize_holiday_name(raw_name)
            raw_date = details.get("datum")
            if raw_date in (None, ""):
                print(
                    f"Skipping {holiday_name} for {state_code}/{year}: source returned no date."
                )
                continue
            holiday_date = pd.to_datetime(raw_date, errors="raise").date()
            is_national = holiday_name in national_names
            scope = "national" if is_national else "state"
            _add_api_holiday(
                rows,
                holiday_date,
                holiday_name,
                _holiday_type_for_name(holiday_name),
                scope,
                state_code,
            )

    return rows


def generate_german_holidays(start_year: int, end_year: int) -> pd.DataFrame:
    """Generate German public holidays from feiertage-api.de for a year range."""
    if start_year > end_year:
        raise ValueError("start_year must be less than or equal to end_year")

    session = requests.Session()
    rows: list[dict[str, object]] = []
    try:
        for year in range(start_year, end_year + 1):
            rows.extend(_build_holidays_for_year(session, year))
    finally:
        session.close()

    holidays_df = pd.DataFrame.from_records(rows)
    holidays_df = holidays_df.sort_values(
        ["holiday_date", "holiday_name", "state_code"], na_position="first"
    )
    return holidays_df.reset_index(drop=True)


def _normalize_postgres_type(column_type: object) -> str:
    return str(column_type).strip().lower().replace("character varying", "varchar")


def _validate_holiday_table_contract(
    connection: Connection,
    table_name: str,
) -> None:
    """Require the exact database-provisioned holiday table contract."""

    inspector = inspect(connection)
    if not inspector_has_table(inspector, table_name):
        raise ValueError(
            f"Target table {table_name} does not exist. {HOLIDAY_TABLE_PROVISIONING_HINT}"
        )

    columns = inspector_get_columns(inspector, table_name)
    actual_names = tuple(str(column["name"]) for column in columns)
    expected_names = tuple(HOLIDAY_COLUMN_CONTRACT)
    actual_types = {
        str(column["name"]): _normalize_postgres_type(column["type"])
        for column in columns
    }
    expected_types = {
        name: _normalize_postgres_type(column_type)
        for name, column_type in HOLIDAY_COLUMN_CONTRACT.items()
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
        details.append("column order differs from the provisioned contract")
    raise ValueError(
        f"Database contract mismatch for {table_name}: {'; '.join(details)}. "
        f"{HOLIDAY_TABLE_PROVISIONING_HINT}"
    )


def _refresh_table_data(engine: Engine, df: pd.DataFrame, table_name: str) -> None:
    with engine.begin() as conn:
        _validate_holiday_table_contract(conn, table_name)
        clear_table_rows(conn, table_name)

        dataframe_to_sql_on_conflict_do_nothing(
            df,
            table_name,
            con=conn,
            create_if_missing=False,
        )


def write_holidays_to_db(
    holidays_df: pd.DataFrame,
    table_name: str = TARGET_TABLE_NAME,
) -> None:
    """Write the holiday DataFrame to the configured database."""
    engine = get_postgres_engine()
    _refresh_table_data(engine, holidays_df, table_name)


def _build_argument_parser() -> ArgumentParser:
    parser = ArgumentParser(
        description="Generate German public holidays and write them to the raw database."
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=DEFAULT_START_YEAR,
        help="First year to generate. Defaults to 2016.",
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=DEFAULT_END_YEAR,
        help="Last year to generate. Defaults to 2025.",
    )
    parser.add_argument(
        "--table-name",
        type=str,
        default=TARGET_TABLE_NAME,
        help="Target table name in the database.",
    )
    return parser


def main() -> None:
    """Generate holidays for the configured year range and persist them."""
    parser = _build_argument_parser()
    args = parser.parse_args()

    start_year = args.start_year
    end_year = args.end_year

    holidays_df = generate_german_holidays(start_year, end_year)
    write_holidays_to_db(holidays_df, table_name=args.table_name)

    print(f"Generated rows: {len(holidays_df):,}")
    print(f"Years: {start_year} to {end_year}")
    print(f"Table: {args.table_name}")
    print(holidays_df.head().to_string(index=False))


if __name__ == "__main__":
    main()
