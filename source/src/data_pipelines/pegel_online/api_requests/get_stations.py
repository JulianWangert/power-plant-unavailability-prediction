"""Data pipeline workflow for get stations."""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import requests
from sqlalchemy import bindparam, text
from sqlalchemy.engine import Engine


from data_pipelines.failure_reporting import raise_collected_errors
from environment.configloader import (
    PegelOnlineApiConfig,
    get_postgres_engine,
    get_pegelonline_api_config,
)
from database.postgres_relations import dataframe_to_sql_on_conflict_do_nothing


def _normalize_uuid_series(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip().str.lower()


def fetch_station_data(api_config: PegelOnlineApiConfig) -> list[dict[str, object]]:
    """Fetch station data."""
    url = f"{api_config.base_url}/stations.json"
    params = {"includeCurrentMeasurement": "true"}

    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list):
        raise ValueError("PegelOnline stations response must be a JSON list.")
    return payload


def sync_stations(engine: Engine, api_config: PegelOnlineApiConfig) -> None:
    """Synchronize stations."""
    errors: list[str] = []
    try:
        stations_data_json = fetch_station_data(api_config)
    except Exception as exc:
        errors.append(f"station endpoint: {exc.__class__.__name__}: {exc}")
        raise_collected_errors("PegelOnline station synchronization", errors)

    if not stations_data_json:
        print("PegelOnline returned a valid empty station list.")
        return

    valid_stations: list[dict[str, object]] = []
    for index, station in enumerate(stations_data_json):
        if not isinstance(station, dict):
            errors.append(f"station row {index}: expected a JSON object")
            continue
        station_uuid = station.get("uuid")
        if not isinstance(station_uuid, str) or not station_uuid.strip():
            errors.append(f"station row {index}: missing or invalid uuid")
            continue
        valid_stations.append(station)

    raise_collected_errors("PegelOnline station synchronization", errors)

    df_api = pd.json_normalize(valid_stations)
    df_api.columns = [c.replace(".", "_") for c in df_api.columns]
    df_api["uuid"] = _normalize_uuid_series(df_api["uuid"])

    now = datetime.now().replace(microsecond=0)
    yesterday = now - timedelta(days=1)

    try:
        existing_uuids = _normalize_uuid_series(
            pd.read_sql(
                "SELECT uuid FROM pegel_online.stations WHERE valid_to IS NULL", engine
            )["uuid"]
        ).tolist()
    except Exception as exc:
        errors.append(f"station database read: {exc.__class__.__name__}: {exc}")
        raise_collected_errors("PegelOnline station synchronization", errors)

    df_new = df_api[~df_api["uuid"].isin(existing_uuids)].copy()
    df_new["valid_from"] = now.isoformat()
    df_new["valid_to"] = None

    api_uuids = df_api["uuid"].tolist()
    uuids_to_deactivate = [uuid for uuid in existing_uuids if uuid not in api_uuids]
    deactivate_stmt = text(
        """
            UPDATE pegel_online.stations SET valid_to = :val_to
            WHERE uuid IN :uuids AND valid_to IS NULL
        """
    ).bindparams(bindparam("uuids", expanding=True))

    try:
        with engine.begin() as connection:
            inserted_rows = 0
            if not df_new.empty:
                inserted_rows = dataframe_to_sql_on_conflict_do_nothing(
                    df_new,
                    "pegel_online.stations",
                    connection,
                )
            if uuids_to_deactivate:
                connection.execute(
                    deactivate_stmt,
                    {"val_to": yesterday.isoformat(), "uuids": uuids_to_deactivate},
                )
    except Exception as exc:
        errors.append(f"station database write: {exc.__class__.__name__}: {exc}")
        raise_collected_errors("PegelOnline station synchronization", errors)

    if not df_new.empty:
        skipped_rows = len(df_new) - inserted_rows
        print(
            f"Added {inserted_rows} new station(s), skipped {skipped_rows} duplicate version(s)."
        )

    if uuids_to_deactivate:
        print(f"Deactivated {len(uuids_to_deactivate)} station(s).")


def main() -> None:
    """Run the module command-line workflow."""
    api_config = get_pegelonline_api_config()
    engine = get_postgres_engine()

    print("Starting station synchronization...")
    sync_stations(engine, api_config)
    print("Finished.")


if __name__ == "__main__":
    main()
