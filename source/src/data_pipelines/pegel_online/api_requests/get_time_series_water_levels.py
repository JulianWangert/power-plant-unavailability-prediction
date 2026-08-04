"""Future-work synchronization of live PegelOnline water levels."""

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


WATER_LEVEL_SERIES = MeasurementSeries(
    label="water-level",
    api_code="W",
    table="pegel_online.water_level_measurements",
    request_timeout_seconds=20,
    missing_series_is_empty=False,
)


def sync_water_levels(engine: Engine, api_config: PegelOnlineApiConfig) -> None:
    """Fetch water-level measurements for every active station."""

    sync_measurement_series(engine, api_config, WATER_LEVEL_SERIES)


def main() -> None:
    """Run water-level synchronization."""

    engine = get_postgres_engine()
    sync_water_levels(engine, get_pegelonline_api_config())


if __name__ == "__main__":
    main()
