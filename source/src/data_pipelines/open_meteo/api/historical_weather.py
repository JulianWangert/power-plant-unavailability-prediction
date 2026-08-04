"""Fetch historical Open-Meteo observations and store them in PostgreSQL."""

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


START_DATE = "2016-01-01"
END_DATE = "2025-12-31"
SYNC_CONFIG = HistoricalSyncConfig(
    table="open_meteo.historical_weather",
    start_date=START_DATE,
    end_date=END_DATE,
    request_label="historical",
    empty_result_label="historical weather",
    operation_label="Historical Open-Meteo synchronization",
)


def fetch_historical_weather_for_location(
    lat: float,
    lon: float,
    resource_eic: str,
    start_date: str,
    end_date: str,
    openmeteo_client: object | None = None,
) -> pd.DataFrame:
    """Fetch joined historical weather data for one location and date range."""

    client = openmeteo_client or create_openmeteo_client()
    request_end_date = (
        (datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)).date().isoformat()
    )
    response = client.weather_api(
        "https://archive-api.open-meteo.com/v1/archive",
        params={
            "latitude": lat,
            "longitude": lon,
            "start_date": start_date,
            "end_date": request_end_date,
            "hourly": HOURLY_REQUEST_VARIABLES,
            "daily": DAILY_REQUEST_VARIABLES,
            "timezone": "Europe/Berlin",
        },
    )[0]
    frame = build_joined_weather_frame(response, resource_eic)
    first_date = datetime.strptime(start_date, "%Y-%m-%d").date()
    last_date = datetime.strptime(end_date, "%Y-%m-%d").date()
    return frame.loc[frame["date"].between(first_date, last_date)].copy()


def main() -> None:
    """Run the historical observation synchronization."""

    args = parse_resource_eic_args(
        "Fetch historical Open-Meteo weather for all or one resource."
    )
    sync_historical_source(
        engine=get_open_meteo_engine(),
        openmeteo_client=create_openmeteo_client(),
        fetch_period=fetch_historical_weather_for_location,
        config=SYNC_CONFIG,
        resource_eic=args.resource_eic,
    )


if __name__ == "__main__":
    main()
