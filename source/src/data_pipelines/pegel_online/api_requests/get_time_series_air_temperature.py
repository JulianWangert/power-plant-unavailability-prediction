"""Future-work synchronization of PegelOnline air-temperature measurements."""

from __future__ import annotations

from sqlalchemy.engine import Engine

from data_pipelines.pegel_online.api_requests.measurement_sync import (
    MeasurementSeries,
    sync_measurement_series,
)
from environment.configloader import (
    PegelOnlineApiConfig,
    get_postgres_engine,
    get_pegelonline_api_config,
)


AIR_TEMPERATURE_SERIES = MeasurementSeries(
    label="air-temperature",
    api_code="LT",
    table="pegel_online.air_temperature_measurements",
)


def sync_air_temperature(engine: Engine, api_config: PegelOnlineApiConfig) -> None:
    """Fetch air-temperature measurements for every active station."""

    sync_measurement_series(engine, api_config, AIR_TEMPERATURE_SERIES)


def main() -> None:
    """Run air-temperature synchronization."""

    engine = get_postgres_engine()
    sync_air_temperature(engine, get_pegelonline_api_config())


if __name__ == "__main__":
    main()
