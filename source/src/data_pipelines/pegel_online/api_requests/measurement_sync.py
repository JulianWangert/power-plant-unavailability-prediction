"""Shared synchronization loop for future live PegelOnline measurements."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import requests
from sqlalchemy import text
from sqlalchemy.engine import Engine

from data_pipelines.failure_reporting import raise_collected_errors
from data_pipelines.pegel_online.api_requests.measurement_time import (
    format_api_start,
    normalize_api_timestamps,
)
from environment.configloader import PegelOnlineApiConfig
from database.postgres_relations import dataframe_to_sql_on_conflict_do_update


@dataclass(frozen=True)
class MeasurementSeries:
    """Database and API contract for one PegelOnline measurement series."""

    label: str
    api_code: str
    table: str
    request_timeout_seconds: int = 15
    missing_series_is_empty: bool = True


def sync_measurement_series(
    engine: Engine,
    api_config: PegelOnlineApiConfig,
    series: MeasurementSeries,
) -> None:
    """Fetch one measurement series for every active station."""

    operation = f"PegelOnline {series.label} synchronization"
    errors: list[str] = []
    try:
        with engine.connect() as connection:
            stations = pd.read_sql(
                text(
                    "SELECT uuid::text AS uuid "
                    "FROM pegel_online.stations WHERE valid_to IS NULL"
                ),
                connection,
            )
    except Exception as exc:
        errors.append(f"active station query: {exc.__class__.__name__}: {exc}")
        raise_collected_errors(operation, errors)

    station_uuids = stations["uuid"].astype("string").str.strip().str.lower()
    with requests.Session() as session:
        for station_uuid in station_uuids:
            print(f"Station {station_uuid}")
            try:
                with engine.connect() as connection:
                    last_timestamp = connection.execute(
                        text(
                            f"SELECT MAX(timestamp) FROM {series.table} "
                            "WHERE station_uuid = :uuid"
                        ),
                        {"uuid": station_uuid},
                    ).scalar()

                response = session.get(
                    (
                        f"{api_config.base_url}/stations/{station_uuid}/"
                        f"{series.api_code}/measurements.json"
                    ),
                    params={
                        "start": format_api_start(
                            last_timestamp,
                            api_config.fallback_timespan,
                        )
                    },
                    timeout=series.request_timeout_seconds,
                )
                if response.status_code == 404 and series.missing_series_is_empty:
                    print("  No measurement series for this station.")
                    continue
                if response.status_code != 200:
                    errors.append(
                        f"station {station_uuid}: HTTP {response.status_code}"
                    )
                    continue

                payload = response.json()
                if not isinstance(payload, list):
                    raise ValueError("measurement response must be a JSON list")
                if not payload:
                    print("  No new measurements.")
                    continue

                measurements = pd.DataFrame(payload)
                measurements["station_uuid"] = station_uuid
                measurements["timestamp"] = normalize_api_timestamps(
                    measurements["timestamp"]
                )
                with engine.begin() as connection:
                    affected_rows = dataframe_to_sql_on_conflict_do_update(
                        measurements[["station_uuid", "timestamp", "value"]],
                        series.table,
                        connection,
                        conflict_columns=["station_uuid", "timestamp"],
                        update_columns=["value"],
                    )
                print(
                    f"  {affected_rows} values inserted/updated; "
                    "latest duplicate values kept"
                )
            except Exception as exc:
                errors.append(
                    f"station {station_uuid}: {exc.__class__.__name__}: {exc}"
                )

    raise_collected_errors(operation, errors)
