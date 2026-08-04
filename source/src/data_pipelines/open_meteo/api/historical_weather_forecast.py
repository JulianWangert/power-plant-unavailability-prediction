"""Fetch historical Open-Meteo forecasts and store them in PostgreSQL."""

from datetime import datetime, timedelta

import pandas as pd

from data_pipelines.open_meteo.api.historical_sync import (
    HistoricalSyncConfig,
    sync_historical_source,
)
from data_pipelines.open_meteo.api.open_meteo_common import (
    DAILY_REQUEST_VARIABLES,
    HOURLY_REQUEST_VARIABLES,
    build_joined_weather_frame,
    create_openmeteo_client,
    get_open_meteo_engine,
    parse_resource_eic_args,
)


START_DATE = "2022-01-01"
END_DATE = "2026-01-31"
MAX_RANGE_RECURSION_DEPTH = 8
SYNC_CONFIG = HistoricalSyncConfig(
    table="open_meteo.historical_weather_forecast",
    start_date=START_DATE,
    end_date=END_DATE,
    request_label="historical-forecast",
    empty_result_label="historical forecast",
    operation_label="Historical Open-Meteo forecast synchronization",
)


def _fetch_historical_forecast_chunk(
    lat: float,
    lon: float,
    resource_eic: str,
    start_date: str,
    end_date: str,
    openmeteo_client: object,
) -> pd.DataFrame:
    """Fetch one historical forecast date range."""

    request_end_date = (
        (datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)).date().isoformat()
    )
    response = openmeteo_client.weather_api(
        "https://historical-forecast-api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date,
            "end_date": request_end_date,
            "hourly": HOURLY_REQUEST_VARIABLES,
            "daily": DAILY_REQUEST_VARIABLES,
            "timezone": "Europe/Berlin",
        },
        timeout=60,
    )[0]
    frame = build_joined_weather_frame(response, resource_eic)
    first_date = datetime.strptime(start_date, "%Y-%m-%d").date()
    last_date = datetime.strptime(end_date, "%Y-%m-%d").date()
    return frame.loc[frame["date"].between(first_date, last_date)].copy()


def _fetch_historical_forecast_recursive(
    lat: float,
    lon: float,
    resource_eic: str,
    start_date: str,
    end_date: str,
    openmeteo_client: object,
    depth: int = 0,
) -> pd.DataFrame | None:
    """Fetch a date range, bisecting it on timeout and gateway errors."""

    try:
        return _fetch_historical_forecast_chunk(
            lat,
            lon,
            resource_eic,
            start_date,
            end_date,
            openmeteo_client,
        )
    except Exception as exc:
        error_text = str(exc)
        should_split = depth < MAX_RANGE_RECURSION_DEPTH and (
            "504" in error_text
            or "Gateway Timeout" in error_text
            or "timeout" in error_text.lower()
        )
        start = datetime.strptime(start_date, "%Y-%m-%d")
        end = datetime.strptime(end_date, "%Y-%m-%d")
        if not should_split or start >= end:
            raise

        left_end_date = start + timedelta(days=(end - start).days // 2)
        left = _fetch_historical_forecast_recursive(
            lat,
            lon,
            resource_eic,
            start_date,
            left_end_date.date().isoformat(),
            openmeteo_client,
            depth=depth + 1,
        )
        right = _fetch_historical_forecast_recursive(
            lat,
            lon,
            resource_eic,
            (left_end_date.date() + timedelta(days=1)).isoformat(),
            end_date,
            openmeteo_client,
            depth=depth + 1,
        )
        frames = [
            frame for frame in (left, right) if frame is not None and not frame.empty
        ]
        if not frames:
            return None
        return frames[0] if len(frames) == 1 else pd.concat(frames, ignore_index=True)


def fetch_historical_forecast_for_location(
    lat: float,
    lon: float,
    resource_eic: str,
    start_date: str,
    end_date: str,
    openmeteo_client: object | None = None,
) -> pd.DataFrame | None:
    """Fetch joined historical forecast data for one location and date range."""

    return _fetch_historical_forecast_recursive(
        lat,
        lon,
        resource_eic,
        start_date,
        end_date,
        openmeteo_client or create_openmeteo_client(),
    )


def main() -> None:
    """Run the historical forecast synchronization."""

    args = parse_resource_eic_args(
        "Fetch historical Open-Meteo forecasts for all or one resource."
    )
    sync_historical_source(
        engine=get_open_meteo_engine(),
        openmeteo_client=create_openmeteo_client(),
        fetch_period=fetch_historical_forecast_for_location,
        config=SYNC_CONFIG,
        resource_eic=args.resource_eic,
    )


if __name__ == "__main__":
    main()
