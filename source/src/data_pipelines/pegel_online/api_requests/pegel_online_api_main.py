"""Future-work pipeline for live PegelOnline measurements."""

from __future__ import annotations


from data_pipelines.pegel_online.api_requests.get_stations import sync_stations
from data_pipelines.pegel_online.api_requests.get_time_series_air_temperature import (
    sync_air_temperature,
)
from data_pipelines.pegel_online.api_requests.get_time_series_water_levels import (
    sync_water_levels,
)
from data_pipelines.pegel_online.api_requests.get_time_series_water_temperature import (
    sync_water_temperature,
)
from environment.configloader import get_pegelonline_api_config, get_postgres_engine


def main() -> None:
    """Run the future-work PegelOnline measurement synchronization pipeline."""
    api_config = get_pegelonline_api_config()
    engine = get_postgres_engine()

    print("=== Starting future-work PegelOnline measurement pipeline ===\n")

    print("Step 1: Synchronizing stations...")
    sync_stations(engine, api_config)
    print("Station update finished.\n")

    print("Step 2: Loading time series...")

    print("\n--- Water level (W) ---")
    sync_water_levels(engine, api_config)

    print("--- Water temperature (WT) ---")
    sync_water_temperature(engine, api_config)

    print("\n--- Air temperature (LT) ---")
    sync_air_temperature(engine, api_config)

    print("\n=== All processes finished successfully! ===")


if __name__ == "__main__":
    main()
