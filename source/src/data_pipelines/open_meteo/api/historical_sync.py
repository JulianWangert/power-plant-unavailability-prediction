"""Shared yearly synchronization loop for historical Open-Meteo sources."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import time

import pandas as pd
from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine

from database.postgres_relations import (
    inspector_get_columns,
    inspector_has_table,
    relation_sql,
)
from data_pipelines.failure_reporting import raise_collected_errors
from data_pipelines.open_meteo.api.open_meteo_common import (
    ensure_weather_table,
    hourly_period_is_complete,
    local_date_period_utc_bounds,
    load_power_plant_locations,
    upsert_dataframe,
    validate_location_frame,
    validate_weather_source_frame,
)


FetchHistoricalPeriod = Callable[
    [float, float, str, str, str, object],
    pd.DataFrame | None,
]

HISTORICAL_SYNC_STATE_RELATION = "open_meteo.historical_source_sync_state"
HISTORICAL_SOURCE_RELATIONS = frozenset(
    {
        "open_meteo.historical_weather",
        "open_meteo.historical_weather_forecast",
    }
)
HISTORICAL_SYNC_STATE_COLUMNS = (
    "source_relation",
    "resource_eic",
    "source_latitude",
    "source_longitude",
    "location_state_updated_at",
)
HISTORICAL_REPLACEMENT_BATCH_ROWS = 10_000
OPEN_METEO_RATE_LIMIT_MAX_ATTEMPTS = 3
OPEN_METEO_MINUTE_LIMIT_BACKOFF_SECONDS = 65.0
OPEN_METEO_RATE_LIMIT_RESET_BUFFER_SECONDS = 65.0
OPEN_METEO_RATE_LIMIT_SLEEP_CHUNK_SECONDS = 55.0
SECONDS_PER_HOUR = 3_600.0


@dataclass(frozen=True)
class HistoricalSourceSyncState:
    """Persisted coordinate provenance for one historical source resource."""

    source_relation: str
    resource_eic: str
    source_latitude: float
    source_longitude: float


@dataclass(frozen=True)
class HistoricalSyncConfig:
    """Source-specific settings for the shared historical sync loop."""

    table: str
    start_date: str
    end_date: str
    request_label: str
    empty_result_label: str
    operation_label: str
    request_delay_seconds: float = 0.2


def _open_meteo_rate_limit_retry(
    error: Exception,
) -> tuple[str, float] | None:
    """Return the named bounded wait for a retryable Open-Meteo rate limit."""

    message = str(error).casefold()
    if "minutely api request limit exceeded" in message:
        return "minute", OPEN_METEO_MINUTE_LIMIT_BACKOFF_SECONDS
    if "hourly api request limit exceeded" in message:
        seconds_into_hour = time.time() % SECONDS_PER_HOUR
        return (
            "hour",
            SECONDS_PER_HOUR
            - seconds_into_hour
            + OPEN_METEO_RATE_LIMIT_RESET_BUFFER_SECONDS,
        )
    return None


def _sleep_in_bounded_chunks(seconds: float) -> None:
    """Sleep without issuing one long blocking sleep call."""

    remaining = seconds
    while remaining > 0:
        chunk = min(remaining, OPEN_METEO_RATE_LIMIT_SLEEP_CHUNK_SECONDS)
        time.sleep(chunk)
        remaining -= chunk


def fetch_historical_period_with_rate_limit_retry(
    fetch_period: FetchHistoricalPeriod,
    latitude: float,
    longitude: float,
    resource_eic: str,
    start_date: str,
    end_date: str,
    openmeteo_client: object,
) -> pd.DataFrame | None:
    """Fetch one period with bounded waits for minute or hourly limits."""

    for attempt in range(1, OPEN_METEO_RATE_LIMIT_MAX_ATTEMPTS + 1):
        try:
            return fetch_period(
                latitude,
                longitude,
                resource_eic,
                start_date,
                end_date,
                openmeteo_client,
            )
        except Exception as exc:
            retry = _open_meteo_rate_limit_retry(exc)
            if retry is None or attempt == OPEN_METEO_RATE_LIMIT_MAX_ATTEMPTS:
                raise
            limit_name, backoff_seconds = retry
            print(
                f"  -> Open-Meteo {limit_name} limit reached; retrying "
                f"{resource_eic}/{start_date[:4]} after "
                f"{backoff_seconds:.0f} seconds "
                f"(attempt {attempt + 1}/"
                f"{OPEN_METEO_RATE_LIMIT_MAX_ATTEMPTS}).",
                flush=True,
            )
            _sleep_in_bounded_chunks(backoff_seconds)

    raise AssertionError("Unreachable Open-Meteo retry state.")


def _validate_historical_source_relation(source_relation: str) -> None:
    if source_relation not in HISTORICAL_SOURCE_RELATIONS:
        raise ValueError(
            f"Unsupported historical Open-Meteo source relation: {source_relation!r}."
        )


def require_historical_sync_state_contract(connection: Connection) -> None:
    """Require the canonical historical sync-state table contract."""

    inspector = inspect(connection)
    if not inspector_has_table(inspector, HISTORICAL_SYNC_STATE_RELATION):
        raise RuntimeError(
            f"Required table {HISTORICAL_SYNC_STATE_RELATION} does not exist. "
            "Run bootstrap_open_meteo_historical_sync_state.sql "
            "before historical synchronization."
        )

    actual_columns = inspector_get_columns(
        inspector,
        HISTORICAL_SYNC_STATE_RELATION,
    )
    actual_names = tuple(str(column["name"]) for column in actual_columns)
    actual_nullable = {
        str(column["name"]): bool(column.get("nullable", True))
        for column in actual_columns
    }
    relation = HISTORICAL_SYNC_STATE_RELATION.split(".", maxsplit=1)
    primary_key = inspector.get_pk_constraint(
        relation[1],
        schema=relation[0],
    )
    actual_primary_key = tuple(primary_key.get("constrained_columns") or ())
    errors: list[str] = []
    if actual_names != HISTORICAL_SYNC_STATE_COLUMNS:
        errors.append(
            f"column order={actual_names}, expected={HISTORICAL_SYNC_STATE_COLUMNS}"
        )
    nullable_columns = sorted(
        column
        for column in HISTORICAL_SYNC_STATE_COLUMNS
        if actual_nullable.get(column, True)
    )
    if nullable_columns:
        errors.append(f"nullable columns={nullable_columns}")
    expected_primary_key = ("source_relation", "resource_eic")
    if actual_primary_key != expected_primary_key:
        errors.append(
            f"primary key={actual_primary_key}, expected={expected_primary_key}"
        )
    if errors:
        raise RuntimeError(
            f"PostgreSQL table {HISTORICAL_SYNC_STATE_RELATION} violates its "
            f"documented contract: {'; '.join(errors)}. Rebuild it from "
            "bootstrap_open_meteo_historical_sync_state.sql and reimport the "
            "historical sources before synchronization."
        )


def load_historical_sync_state(
    connection: Connection,
    *,
    source_relation: str,
    resource_eic: str,
) -> HistoricalSourceSyncState | None:
    """Load persisted coordinate provenance for one source resource."""

    _validate_historical_source_relation(source_relation)
    row = (
        connection.execute(
            text(
                f"""
SELECT source_relation,
       resource_eic,
       source_latitude,
       source_longitude
FROM {relation_sql(HISTORICAL_SYNC_STATE_RELATION)}
WHERE source_relation = :source_relation
  AND resource_eic = :resource_eic
"""
            ),
            {
                "source_relation": source_relation,
                "resource_eic": resource_eic,
            },
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return HistoricalSourceSyncState(
        source_relation=str(row["source_relation"]),
        resource_eic=str(row["resource_eic"]),
        source_latitude=float(row["source_latitude"]),
        source_longitude=float(row["source_longitude"]),
    )


def historical_resource_has_rows(
    connection: Connection,
    *,
    source_relation: str,
    resource_eic: str,
) -> bool:
    """Return whether a historical source already contains rows for a resource."""

    _validate_historical_source_relation(source_relation)
    return bool(
        connection.execute(
            text(
                f"""
SELECT EXISTS (
    SELECT 1
    FROM {relation_sql(source_relation)}
    WHERE resource_eic = :resource_eic
)
"""
            ),
            {"resource_eic": resource_eic},
        ).scalar_one()
    )


def list_historical_resources_with_location_changes(
    engine: Engine,
    *,
    source_relation: str,
) -> tuple[str, ...]:
    """List canonical resources whose persisted weather coordinates changed."""

    _validate_historical_source_relation(source_relation)
    with engine.connect() as connection:
        require_historical_sync_state_contract(connection)
        rows = (
            connection.execute(
                text(
                    f"""
SELECT locations.resource_eic,
       state.resource_eic IS NOT NULL AS has_location_state,
       EXISTS (
           SELECT 1
           FROM {relation_sql(source_relation)} weather
           WHERE weather.resource_eic = locations.resource_eic
       ) AS has_weather_rows,
       COALESCE(
           state.source_latitude = locations.lat::double precision
           AND state.source_longitude = locations.lon::double precision,
           false
       ) AS location_state_matches
FROM geo.resource_locations locations
LEFT JOIN {relation_sql(HISTORICAL_SYNC_STATE_RELATION)} state
 ON state.source_relation = :source_relation
 AND state.resource_eic = locations.resource_eic
WHERE locations.location_is_resolved
ORDER BY locations.resource_eic
"""
                ),
                {"source_relation": source_relation},
            )
            .mappings()
            .all()
        )

    unsafe_resources = [
        str(row["resource_eic"])
        for row in rows
        if not bool(row["has_location_state"]) and bool(row["has_weather_rows"])
    ]
    if unsafe_resources:
        summary = ", ".join(unsafe_resources[:10])
        if len(unsafe_resources) > 10:
            summary += f", ... ({len(unsafe_resources)} total)"
        raise RuntimeError(
            f"{HISTORICAL_SYNC_STATE_RELATION} lacks {source_relation} coordinate "
            "provenance for resources that already contain weather rows: "
            f"{summary}. The canonical bootstrap cannot infer the coordinates "
            "that produced these rows; rebuild and reimport the affected "
            "historical source. Refusing an untraceable location refresh."
        )

    return tuple(
        str(row["resource_eic"])
        for row in rows
        if bool(row["has_location_state"]) and not bool(row["location_state_matches"])
    )


def historical_sync_state_matches(
    state: HistoricalSourceSyncState | None,
    *,
    source_relation: str,
    resource_eic: str,
    latitude: float,
    longitude: float,
) -> bool:
    """Return whether persisted state proves the requested source location."""

    if state is None:
        return False
    return (
        state.source_relation == source_relation
        and state.resource_eic == resource_eic
        and state.source_latitude == latitude
        and state.source_longitude == longitude
    )


def validate_complete_historical_period(
    dataframe: pd.DataFrame,
    *,
    resource_eic: str,
    start_date: str,
    end_date: str,
    context: str,
) -> pd.DataFrame:
    """Require one exact UTC-hour grid for an inclusive Berlin-local date range."""

    validated = validate_weather_source_frame(
        dataframe,
        context=context,
        expected_resource_eic=resource_eic,
    )
    period_start, period_end_exclusive = local_date_period_utc_bounds(
        start_date,
        end_date,
    )
    expected_timestamps = pd.date_range(
        start=period_start,
        end=period_end_exclusive,
        inclusive="left",
        freq="h",
    )
    actual_timestamps = pd.DatetimeIndex(validated["timestamp"]).sort_values()
    if not actual_timestamps.equals(expected_timestamps):
        missing = expected_timestamps.difference(actual_timestamps)
        extra = actual_timestamps.difference(expected_timestamps)
        raise ValueError(
            f"{context} does not cover the exact Europe/Berlin local-date hour "
            f"grid: missing={len(missing)}, extra={len(extra)}."
        )
    return validated.sort_values("timestamp").reset_index(drop=True)


def replace_historical_resource(
    connection: Connection,
    *,
    source_relation: str,
    dataframe: pd.DataFrame,
    resource_eic: str,
    latitude: float,
    longitude: float,
    start_date: str,
    end_date: str,
) -> None:
    """Atomically replace one resource history and publish its location state."""

    _validate_historical_source_relation(source_relation)
    connection.execute(
        text(
            f"DELETE FROM {relation_sql(source_relation)} "
            "WHERE resource_eic = :resource_eic"
        ),
        {"resource_eic": resource_eic},
    )
    for batch_start in range(0, len(dataframe), HISTORICAL_REPLACEMENT_BATCH_ROWS):
        batch = dataframe.iloc[
            batch_start : batch_start + HISTORICAL_REPLACEMENT_BATCH_ROWS
        ]
        upsert_dataframe(
            connection,
            source_relation,
            batch,
            ["resource_eic", "timestamp"],
        )
    if not hourly_period_is_complete(
        connection,
        source_relation,
        resource_eic,
        start_date,
        end_date,
    ):
        raise RuntimeError(
            f"Atomic replacement left {source_relation} incomplete for {resource_eic}."
        )
    connection.execute(
        text(
            f"""
INSERT INTO {relation_sql(HISTORICAL_SYNC_STATE_RELATION)} (
    source_relation,
    resource_eic,
    source_latitude,
    source_longitude,
    location_state_updated_at
) VALUES (
    :source_relation,
    :resource_eic,
    :source_latitude,
    :source_longitude,
    CURRENT_TIMESTAMP
)
ON CONFLICT (source_relation, resource_eic) DO UPDATE SET
    source_latitude = EXCLUDED.source_latitude,
    source_longitude = EXCLUDED.source_longitude,
    location_state_updated_at = EXCLUDED.location_state_updated_at
"""
        ),
        {
            "source_relation": source_relation,
            "resource_eic": resource_eic,
            "source_latitude": latitude,
            "source_longitude": longitude,
        },
    )


def sync_historical_source(
    *,
    engine: Engine,
    openmeteo_client: object,
    fetch_period: FetchHistoricalPeriod,
    config: HistoricalSyncConfig,
    resource_eic: str | None = None,
) -> None:
    """Synchronize every incomplete resource/period for one source."""

    _validate_historical_source_relation(config.table)
    scope = f" for {resource_eic}" if resource_eic else ""
    print(f"Loading locations from geo.resource_locations{scope}...")
    raw_locations = load_power_plant_locations(engine, resource_eic=resource_eic)
    if resource_eic is not None and raw_locations.empty:
        raise ValueError(
            f"Resource EIC {resource_eic!r} was not found in resolved geo.resource_locations."
        )
    locations = validate_location_frame(
        raw_locations,
        context="resolved geo.resource_locations",
    )
    with engine.begin() as connection:
        ensure_weather_table(connection, config.table)
        require_historical_sync_state_contract(connection)

    failures: list[str] = []
    request_count = 0
    start_year = datetime.strptime(config.start_date, "%Y-%m-%d").year
    end_year = datetime.strptime(config.end_date, "%Y-%m-%d").year

    sync_states: dict[str, HistoricalSourceSyncState | None] = {}
    unsafe_missing_state_eics: list[str] = []
    with engine.connect() as connection:
        for location_eic in locations["resource_eic"].astype(str):
            sync_state = load_historical_sync_state(
                connection,
                source_relation=config.table,
                resource_eic=location_eic,
            )
            if sync_state is None:
                if historical_resource_has_rows(
                    connection,
                    source_relation=config.table,
                    resource_eic=location_eic,
                ):
                    unsafe_missing_state_eics.append(location_eic)
            sync_states[location_eic] = sync_state
    if unsafe_missing_state_eics:
        missing_summary = ", ".join(unsafe_missing_state_eics[:10])
        if len(unsafe_missing_state_eics) > 10:
            missing_summary += f", ... ({len(unsafe_missing_state_eics)} total)"
        raise RuntimeError(
            f"{HISTORICAL_SYNC_STATE_RELATION} has no {config.table} location "
            "state for resources that already contain weather rows: "
            f"{missing_summary}. The empty canonical bootstrap cannot infer "
            "the coordinates that produced existing rows; rebuild and reimport "
            "the affected historical source before synchronization. Refusing "
            "to refresh weather without known coordinate provenance."
        )

    for _, location in locations.iterrows():
        location_eic = str(location["resource_eic"])
        latitude = float(location["lat"])
        longitude = float(location["lon"])
        print(f"Processing {location['resource_name']} ({location_eic})...")
        sync_state = sync_states[location_eic]
        if not historical_sync_state_matches(
            sync_state,
            source_relation=config.table,
            resource_eic=location_eic,
            latitude=latitude,
            longitude=longitude,
        ):
            refresh_reason = (
                "initial import"
                if sync_state is None
                else "location provenance changed"
            )
            print(
                f"  -> {refresh_reason}; "
                "fetching the complete configured period before replacement..."
            )
            try:
                period_frames: list[pd.DataFrame] = []
                for year in range(start_year, end_year + 1):
                    year_start = max(f"{year}-01-01", config.start_date)
                    year_end = min(f"{year}-12-31", config.end_date)
                    if request_count:
                        time.sleep(config.request_delay_seconds)
                    request_count += 1
                    dataframe = fetch_historical_period_with_rate_limit_retry(
                        fetch_period,
                        latitude,
                        longitude,
                        location_eic,
                        year_start,
                        year_end,
                        openmeteo_client,
                    )
                    if dataframe is None or dataframe.empty:
                        raise ValueError(
                            f"{year}: no {config.empty_result_label} "
                            "data received"
                        )
                    period_frames.append(
                        validate_complete_historical_period(
                            dataframe,
                            resource_eic=location_eic,
                            start_date=year_start,
                            end_date=year_end,
                            context=(
                                f"{config.table} full replacement for "
                                f"{location_eic}/{year}"
                            ),
                        )
                    )
                dataframe = pd.concat(period_frames, ignore_index=True)
                validated = validate_complete_historical_period(
                    dataframe,
                    resource_eic=location_eic,
                    start_date=config.start_date,
                    end_date=config.end_date,
                    context=(f"{config.table} full replacement for {location_eic}"),
                )
                with engine.begin() as connection:
                    replace_historical_resource(
                        connection,
                        source_relation=config.table,
                        dataframe=validated,
                        resource_eic=location_eic,
                        latitude=latitude,
                        longitude=longitude,
                        start_date=config.start_date,
                        end_date=config.end_date,
                    )
            except Exception as exc:
                message = (
                    f"{location_eic}: complete Open-Meteo {config.request_label} "
                    f"location refresh failed: {exc}"
                )
                print(f"  -> {message}")
                failures.append(message)
                continue
            print(f"  -> {len(validated)} records atomically replaced.")
            continue

        for year in range(start_year, end_year + 1):
            year_start = max(f"{year}-01-01", config.start_date)
            year_end = min(f"{year}-12-31", config.end_date)
            with engine.connect() as connection:
                is_complete = hourly_period_is_complete(
                    connection,
                    config.table,
                    location_eic,
                    year_start,
                    year_end,
                )
            if is_complete:
                print(f"  -> {year}: complete hourly coverage, skipping.")
                continue

            if request_count:
                time.sleep(config.request_delay_seconds)
            print(f"  -> {year}: coverage incomplete, calling API...")
            request_count += 1
            try:
                dataframe = fetch_historical_period_with_rate_limit_retry(
                    fetch_period,
                    latitude,
                    longitude,
                    location_eic,
                    year_start,
                    year_end,
                    openmeteo_client,
                )
            except Exception as exc:
                message = (
                    f"{location_eic}/{year}: Open-Meteo "
                    f"{config.request_label} request failed: {exc}"
                )
                print(f"  -> {message}")
                failures.append(message)
                continue

            if dataframe is None or dataframe.empty:
                message = (
                    f"{location_eic}/{year}: no "
                    f"{config.empty_result_label} data received"
                )
                print(f"  -> {message}")
                failures.append(message)
                continue

            try:
                validated = validate_complete_historical_period(
                    dataframe,
                    resource_eic=location_eic,
                    start_date=year_start,
                    end_date=year_end,
                    context=(
                        f"{config.table} repair for {location_eic}/{year}"
                    ),
                )
                with engine.begin() as connection:
                    upsert_dataframe(
                        connection,
                        config.table,
                        validated,
                        ["resource_eic", "timestamp"],
                    )
            except Exception as exc:
                message = (
                    f"{location_eic}/{year}: invalid or unwritable "
                    f"{config.empty_result_label} data: {exc}"
                )
                print(f"  -> {message}")
                failures.append(message)
                continue
            print(f"  -> {len(validated)} records saved/updated for {year}.")
            with engine.connect() as connection:
                is_complete = hourly_period_is_complete(
                    connection,
                    config.table,
                    location_eic,
                    year_start,
                    year_end,
                )
            if not is_complete:
                failures.append(
                    f"{location_eic}/{year}: database remains incomplete "
                    "for the EIC/hour grid"
                )

    raise_collected_errors(config.operation_label, failures)
