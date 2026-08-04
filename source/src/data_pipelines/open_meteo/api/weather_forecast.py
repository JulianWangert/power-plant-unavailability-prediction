"""Fetch current weather forecasts from Open-Meteo and store in database."""

import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection


from data_pipelines.open_meteo.api.open_meteo_common import (
    DAILY_REQUEST_VARIABLES,
    HOURLY_REQUEST_VARIABLES,
    build_joined_weather_frame,
    create_openmeteo_client,
    ensure_weather_table,
    get_open_meteo_engine,
    load_power_plant_locations,
    parse_resource_eic_args,
    validate_location_frame,
    validate_weather_source_frame,
)
from data_pipelines.failure_reporting import raise_collected_errors
from database.postgres_relations import dataframe_to_sql_on_conflict_do_nothing

REQUEST_DELAY = 0.2
MAX_FORECAST_LEAD_HOURS = 168
FORECAST_HOURS = MAX_FORECAST_LEAD_HOURS + 1
# A 169-hour absolute horizon can span nine Berlin-local dates when the
# spring-forward transition moves a late-evening origin into the ninth date.
DAILY_FORECAST_DAYS = 9
FORECAST_KEY_COLUMNS = ["resource_eic", "timestamp"]
DAILY_COVERAGE_COLUMN = "daily_weather_code"
CONTINUOUS_FORECAST_LEAD_SOURCE_COLUMNS = (
    "hourly_temperature_2m",
    "hourly_et0_fao_evapotranspiration",
    "hourly_rain",
    "hourly_snowfall",
    "hourly_snow_depth",
    "hourly_dew_point_2m",
    "hourly_relative_humidity_2m",
    "hourly_cloud_cover",
    "hourly_wind_speed_10m",
    "hourly_soil_temperature_0_to_7cm",
    "hourly_soil_moisture_0_to_7cm",
    "hourly_soil_moisture_7_to_28cm",
    "hourly_soil_temperature_7_to_28cm",
    "hourly_soil_moisture_28_to_100cm",
    "hourly_soil_moisture_100_to_255cm",
    "hourly_soil_temperature_28_to_100cm",
    "hourly_soil_temperature_100_to_255cm",
)


def fetch_forecast_for_location(
    lat: float,
    lon: float,
    resource_eic: str,
    openmeteo_client: object | None = None,
) -> pd.DataFrame:
    """Fetch and join forecast hourly and daily data for one location."""

    client = openmeteo_client or create_openmeteo_client()
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": HOURLY_REQUEST_VARIABLES,
        "daily": DAILY_REQUEST_VARIABLES,
        "timezone": "Europe/Berlin",
        "forecast_hours": FORECAST_HOURS,
        "forecast_days": DAILY_FORECAST_DAYS,
    }

    responses = client.weather_api(url, params=params)
    response = responses[0]
    forecast_timestamp = datetime.now(timezone.utc)
    return build_joined_weather_frame(
        response,
        resource_eic,
        forecast_timestamp=forecast_timestamp,
    )


def replace_forecast_rows(
    connection: Connection,
    forecast_df: pd.DataFrame,
    *,
    resource_eic: str | None = None,
) -> int:
    """Atomically replace all or one resource's current-forecast snapshot."""

    if forecast_df.empty:
        raise ValueError("Current Open-Meteo forecast batch is empty.")

    prepared = validate_complete_forecast_frame(forecast_df)

    actual_resources = set(prepared["resource_eic"].astype(str))
    if resource_eic is None:
        connection.execute(text("TRUNCATE TABLE open_meteo.forecast"))
    else:
        if actual_resources != {str(resource_eic)}:
            raise RuntimeError(
                "Targeted current forecast contains an unexpected resource set: "
                f"expected={[str(resource_eic)]}, actual={sorted(actual_resources)}."
            )
        connection.execute(
            text("DELETE FROM open_meteo.forecast WHERE resource_eic = :resource_eic"),
            {"resource_eic": resource_eic},
        )

    written_rows = dataframe_to_sql_on_conflict_do_nothing(
        prepared,
        "open_meteo.forecast",
        connection,
    )
    if written_rows != len(prepared):
        raise RuntimeError(
            "Current Open-Meteo forecast write was incomplete: "
            f"expected {len(prepared)} inserted rows, wrote {written_rows}."
        )

    for resource_eic, resource_frame in prepared.groupby("resource_eic", sort=False):
        total_rows = connection.execute(
            text(
                """
                SELECT count(*)
                FROM open_meteo.forecast
                WHERE resource_eic = :resource_eic
                """
            ),
            {"resource_eic": resource_eic},
        ).scalar_one()
        expected_rows = len(resource_frame)
        if int(total_rows) != expected_rows:
            raise RuntimeError(
                f"Current Open-Meteo forecast database verification failed for {resource_eic}: "
                f"expected {expected_rows} EIC/timestamp rows, found {total_rows}."
            )
    return written_rows


def validate_complete_forecast_frame(forecast_df: pd.DataFrame) -> pd.DataFrame:
    """Validate complete current-hour through t+168h forecasts before mutation."""

    prepared = validate_weather_source_frame(
        forecast_df,
        context="Current Open-Meteo forecast frame",
    )
    if prepared.empty:
        raise ValueError("Current Open-Meteo forecast frame is empty.")
    if "date" not in prepared.columns:
        raise ValueError("Current Open-Meteo forecast frame is missing date.")
    if "forecast_timestamp" not in prepared.columns:
        raise ValueError(
            "Current Open-Meteo forecast frame is missing forecast_timestamp."
        )
    if DAILY_COVERAGE_COLUMN not in prepared.columns:
        raise ValueError(
            "Current Open-Meteo forecast frame is missing the daily coverage "
            f"column {DAILY_COVERAGE_COLUMN}."
        )
    missing_lead_sources = sorted(
        set(CONTINUOUS_FORECAST_LEAD_SOURCE_COLUMNS).difference(prepared.columns)
    )
    if missing_lead_sources:
        raise ValueError(
            "Current Open-Meteo forecast frame is missing continuous forecast-lead "
            f"source columns: {missing_lead_sources}."
        )
    if prepared["forecast_timestamp"].isna().any():
        raise ValueError(
            "Current Open-Meteo forecast frame contains null forecast_timestamp values."
        )
    if prepared[DAILY_COVERAGE_COLUMN].isna().any():
        raise ValueError(
            "Current Open-Meteo forecast frame has hourly rows without joined "
            "daily forecast data."
        )
    continuous_columns = list(CONTINUOUS_FORECAST_LEAD_SOURCE_COLUMNS)
    try:
        continuous_sources = prepared.loc[:, continuous_columns].apply(
            pd.to_numeric,
            errors="raise",
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "Current Open-Meteo forecast frame contains non-numeric continuous "
            "forecast-lead source values."
        ) from exc
    finite_values = np.isfinite(continuous_sources.to_numpy(dtype=float, copy=False))
    if not bool(finite_values.all()):
        invalid_columns = [
            column
            for column, column_is_finite in zip(
                CONTINUOUS_FORECAST_LEAD_SOURCE_COLUMNS,
                finite_values.all(axis=0),
                strict=True,
            )
            if not column_is_finite
        ]
        raise ValueError(
            "Current Open-Meteo forecast frame contains null, NaN, or infinite "
            f"continuous forecast-lead source values in: {invalid_columns}."
        )
    prepared.loc[:, continuous_columns] = continuous_sources
    prepared["forecast_timestamp"] = pd.to_datetime(
        prepared["forecast_timestamp"],
        utc=True,
        errors="raise",
    )
    for resource_eic, resource_frame in prepared.groupby("resource_eic", sort=False):
        if resource_frame["forecast_timestamp"].nunique() != 1:
            raise ValueError(
                f"Current Open-Meteo forecast frame has multiple run timestamps for {resource_eic}."
            )
        # `forecast_timestamp` remains retrieval metadata. The response's first
        # valid time is the model-grid origin, avoiding an hour-boundary race
        # while the HTTP request is in flight.
        actual_timestamps = pd.DatetimeIndex(resource_frame["timestamp"]).sort_values()
        grid_origin = actual_timestamps.min()
        forecast_timestamp = resource_frame["forecast_timestamp"].iloc[0]
        retrieval_hour = forecast_timestamp.floor("h")
        if not (
            retrieval_hour - pd.Timedelta(hours=1) <= grid_origin <= retrieval_hour
        ):
            raise ValueError(
                f"Current Open-Meteo forecast grid origin for {resource_eic} is "
                "not the retrieval hour or its hour-boundary predecessor."
            )
        expected_timestamps = pd.date_range(
            start=grid_origin,
            periods=FORECAST_HOURS,
            freq="h",
            tz="UTC",
        )
        if not actual_timestamps.equals(expected_timestamps):
            missing = expected_timestamps.difference(actual_timestamps)
            extra = actual_timestamps.difference(expected_timestamps)
            raise ValueError(
                f"Current Open-Meteo forecast grid mismatch for {resource_eic}: "
                f"missing={len(missing)}, extra={len(extra)}."
            )
        expected_dates = (
            resource_frame["timestamp"].dt.tz_convert("Europe/Berlin").dt.date
        )
        actual_dates = pd.to_datetime(resource_frame["date"], errors="raise").dt.date
        if not actual_dates.equals(expected_dates):
            raise ValueError(
                f"Current Open-Meteo forecast frame has incorrect Europe/Berlin dates for {resource_eic}."
            )

    return prepared


def main() -> None:
    """Run the module command-line workflow."""
    args = parse_resource_eic_args(
        "Fetch the current Open-Meteo forecast for all or one resource."
    )
    engine = get_open_meteo_engine()
    openmeteo_client = create_openmeteo_client(cache_responses=False)

    scope = f" for {args.resource_eic}" if args.resource_eic else ""
    print(f"Loading locations from geo.resource_locations{scope}...")
    raw_locations = load_power_plant_locations(
        engine,
        resource_eic=args.resource_eic,
    )
    if args.resource_eic is not None and raw_locations.empty:
        raise ValueError(
            f"Resource EIC {args.resource_eic!r} was not found in resolved geo.resource_locations."
        )
    locations = validate_location_frame(
        raw_locations,
        context="resolved geo.resource_locations",
    )

    with engine.begin() as conn:
        ensure_weather_table(
            conn,
            "open_meteo.forecast",
            include_forecast_timestamp=True,
            primary_key_columns=FORECAST_KEY_COLUMNS,
        )

    request_counter = 0
    failures: list[str] = []
    forecast_frames: list[pd.DataFrame] = []
    for _, location in locations.iterrows():
        resource_eic = location["resource_eic"]
        print(
            f"Processing forecast for {location['resource_name']} ({resource_eic})..."
        )

        if request_counter > 0:
            time.sleep(REQUEST_DELAY)

        try:
            forecast_df = fetch_forecast_for_location(
                location["lat"],
                location["lon"],
                resource_eic,
                openmeteo_client,
            )
        except Exception as exc:
            message = (
                f"{resource_eic}: current Open-Meteo forecast request failed: {exc}"
            )
            print(f"  -> {message}")
            failures.append(message)
            request_counter += 1
            continue
        request_counter += 1

        if forecast_df is None or forecast_df.empty:
            message = f"{resource_eic}: no current forecast data received"
            print(f"  -> {message}")
            failures.append(message)
            continue

        try:
            forecast_frames.append(validate_complete_forecast_frame(forecast_df))
        except Exception as exc:
            message = f"{resource_eic}: invalid current forecast response: {exc}"
            print(f"  -> {message}")
            failures.append(message)
            continue
        print(f"  -> {len(forecast_df)} records staged.")

    raise_collected_errors("Current Open-Meteo synchronization", failures)
    if not forecast_frames:
        raise RuntimeError(
            "Current Open-Meteo synchronization produced no validated frames."
        )
    forecast_batch = pd.concat(forecast_frames, ignore_index=True)
    expected_resources = set(locations["resource_eic"].astype(str))
    actual_resources = set(forecast_batch["resource_eic"].astype(str))
    if args.resource_eic is None and actual_resources != expected_resources:
        raise RuntimeError(
            "Current Open-Meteo batch resource set differs from resolved geo.resource_locations: "
            f"missing={sorted(expected_resources - actual_resources)}, "
            f"extra={sorted(actual_resources - expected_resources)}."
        )
    if args.resource_eic is not None and actual_resources != {str(args.resource_eic)}:
        raise RuntimeError(
            "Targeted current Open-Meteo batch resource set differs from the requested EIC: "
            f"expected={[str(args.resource_eic)]}, actual={sorted(actual_resources)}."
        )
    with engine.begin() as conn:
        written_rows = replace_forecast_rows(
            conn,
            forecast_batch,
            resource_eic=args.resource_eic,
        )
    if args.resource_eic is None:
        print(
            f"Atomic current-forecast refresh wrote {written_rows}/{len(forecast_batch)} rows."
        )
    else:
        print(
            f"Targeted current-forecast replacement for {args.resource_eic} "
            f"wrote {written_rows}/{len(forecast_batch)} rows."
        )


if __name__ == "__main__":
    main()
