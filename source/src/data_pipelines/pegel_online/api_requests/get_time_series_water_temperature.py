"""Future-work synchronization of PegelOnline water temperatures."""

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


WATER_TEMPERATURE_SERIES = MeasurementSeries(
    label="water-temperature",
    api_code="WT",
    table="pegel_online.water_temperature_measurements",
)


def sync_water_temperature(engine: Engine, api_config: PegelOnlineApiConfig) -> None:
    """Fetch water-temperature measurements for every active station."""

    sync_measurement_series(engine, api_config, WATER_TEMPERATURE_SERIES)


def main() -> None:
    """Run water-temperature synchronization."""

    engine = get_postgres_engine()
    sync_water_temperature(engine, get_pegelonline_api_config())


if __name__ == "__main__":
    main()
