"""Future-work importer for PegelOnline historical discharge archives."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from sqlalchemy.engine import Engine
from selenium import webdriver

from data_pipelines.pegel_online.web_scraper import historical_archive
from data_pipelines.pegel_online.web_scraper.historical_archive import (
    HistoricalSeriesSpec,
)
from environment.configloader import get_postgres_engine


PROJECT_ROOT = historical_archive.PROJECT_ROOT
DOWNLOAD_PATH = PROJECT_ROOT / "data" / "pegel_downloads" / "discharge"
DISCHARGE_SPEC = HistoricalSeriesSpec(
    timeseries_name="Q",
    label="discharge",
    form_parameter="ABFLUSS",
    form_parameter_is_prefix=True,
    allowed_units=("m³/s",),
    download_path=DOWNLOAD_PATH,
    archive_prefix="discharge",
    target_relation="pegel_online.discharge_history",
    database_grid_minutes=None,
    database_grid_late_tolerance_seconds=0,
    download_start_date=date(2015, 1, 1),
    download_end_date=date(2026, 2, 1),
)

START_FROM_FILE_NUMBER: int | None = None


def get_target_engine() -> Engine:
    """Return the configured raw-data database engine."""
    return get_postgres_engine()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line options for the discharge history importer."""
    return historical_archive.parse_history_args(
        "Download/import strict PegelOnline discharge history ZIPs.", argv
    )


def setup_driver(
    *, download: bool, download_path: Path = DOWNLOAD_PATH
) -> webdriver.Chrome | None:
    """Create a Chrome driver only for explicit fresh downloads."""
    return historical_archive.setup_driver(
        download=download, download_path=download_path
    )


def download_station_archive(
    driver: webdriver.Chrome,
    station_number: str,
    *,
    expected_uuid: str | None = None,
    expected_unit: str | None = None,
    expected_equidistance: int | None = None,
    download_path: Path = DOWNLOAD_PATH,
) -> Path | None:
    """Download one strict long-run discharge archive."""
    return historical_archive.download_station_archive(
        driver,
        station_number,
        spec=DISCHARGE_SPEC,
        expected_uuid=expected_uuid,
        expected_unit=expected_unit,
        expected_equidistance=expected_equidistance,
        download_path=download_path,
    )


def process_single_zip_to_db(
    zip_name: str,
    force_append: bool = True,
    engine: Engine | None = None,
    download_path: Path = DOWNLOAD_PATH,
    *,
    expected_uuid: str | None = None,
    expected_unit: str | None = None,
    expected_equidistance: int | None = None,
    replace_station: bool = False,
) -> bool:
    """Validate and import one strict discharge archive."""
    return historical_archive.process_single_zip_to_db(
        zip_name,
        spec=DISCHARGE_SPEC,
        engine=engine or get_target_engine(),
        force_append=force_append,
        expected_uuid=expected_uuid,
        expected_unit=expected_unit,
        expected_equidistance=expected_equidistance,
        replace_station=replace_station,
        download_path=download_path,
    )


def main(
    start_from_file_number: int | None = None,
    *,
    download: bool = False,
    station_numbers: Sequence[str] | None = None,
    station_files: Sequence[Path] | None = None,
    replace_station: bool = False,
) -> None:
    """Download or process strict PegelOnline discharge history archives."""
    if start_from_file_number is None:
        start_from_file_number = START_FROM_FILE_NUMBER
    historical_archive.run_history_workflow(
        spec=DISCHARGE_SPEC,
        engine_factory=get_target_engine,
        driver_factory=setup_driver,
        archive_downloader=download_station_archive,
        archive_processor=process_single_zip_to_db,
        start_from_file_number=start_from_file_number,
        download=download,
        station_numbers=station_numbers,
        station_files=station_files,
        replace_station=replace_station,
        download_path=DOWNLOAD_PATH,
        target_preflight=lambda engine: (
            historical_archive.validate_history_target_contract(engine, DISCHARGE_SPEC)
        ),
    )


if __name__ == "__main__":
    args = parse_args()
    main(
        start_from_file_number=args.start_from_file_number,
        download=args.download,
        station_numbers=args.station_number,
        station_files=args.station_file,
        replace_station=args.replace_station,
    )
