"""Shared PegelOnline historical W/Q archive download and import logic."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
import unicodedata
from uuid import UUID
import zipfile

import numpy as np
import pandas as pd
import requests
from sqlalchemy import DateTime, Numeric, String, inspect, text
from sqlalchemy.engine import Engine
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from database.postgres_relations import (
    dataframe_to_sql_on_conflict_do_update,
    parse_relation,
    relation_sql,
)
from data_pipelines.failure_reporting import raise_collected_errors


PROJECT_ROOT = Path(__file__).resolve().parents[4]
STATIONS_URL = "https://www.pegelonline.wsv.de/webservices/rest-api/v2/stations.json"
ARCHIVE_METADATA_NAME = "zeitreiheninformation.txt"
STATION_NUMBER_PATTERN = re.compile(r"[0-9]{1,50}")
DATA_ZRID_PATTERN = re.compile(r"[A-Za-z0-9_-]+")
ARCHIVE_DIGEST_PATTERN = re.compile(r"[0-9a-f]{64}")
DATABASE_WRITE_CHUNK_ROWS = 50_000
DOWNLOAD_TIME_ZONE = "Europe/Berlin"


@dataclass(frozen=True)
class HistoricalSeriesSpec:
    """Immutable source and target contract for one PegelOnline time series."""

    timeseries_name: str
    label: str
    form_parameter: str
    form_parameter_is_prefix: bool
    allowed_units: tuple[str, ...]
    download_path: Path
    archive_prefix: str
    target_relation: str
    database_grid_minutes: int | None = None
    database_grid_late_tolerance_seconds: int = 0
    download_start_date: date | None = None
    download_end_date: date | None = None

    def __post_init__(self) -> None:
        """Reject invalid optional database-grid and download-date contracts."""
        grid_minutes = self.database_grid_minutes
        if grid_minutes is not None and (
            isinstance(grid_minutes, bool)
            or not isinstance(grid_minutes, int)
            or grid_minutes <= 0
            or 60 % grid_minutes != 0
        ):
            raise ValueError(
                "database_grid_minutes must be a positive divisor of 60 or None."
            )

        late_tolerance_seconds = self.database_grid_late_tolerance_seconds
        if (
            isinstance(late_tolerance_seconds, bool)
            or not isinstance(late_tolerance_seconds, int)
            or late_tolerance_seconds < 0
        ):
            raise ValueError(
                "database_grid_late_tolerance_seconds must be a non-negative integer."
            )
        if grid_minutes is None and late_tolerance_seconds != 0:
            raise ValueError(
                "database_grid_late_tolerance_seconds requires database_grid_minutes."
            )
        if late_tolerance_seconds >= 60:
            raise ValueError(
                "database_grid_late_tolerance_seconds must be shorter than one minute."
            )

        start_date = self.download_start_date
        end_date = self.download_end_date
        if (start_date is None) != (end_date is None):
            raise ValueError(
                "download_start_date and download_end_date must either both be "
                "configured or both be None."
            )
        if start_date is not None and (
            type(start_date) is not date or type(end_date) is not date
        ):
            raise ValueError(
                "download_start_date and download_end_date must be date values."
            )
        if start_date is not None and end_date is not None and start_date > end_date:
            raise ValueError(
                "download_start_date must be earlier than or equal to "
                "download_end_date."
            )

    def station_archive_glob(self, station_number: str) -> str:
        """Return the versioned archive glob for one station."""
        return f"{self.archive_prefix}_{station_number}_*.zip"

    @property
    def archive_glob(self) -> str:
        """Return the archive glob owned by this time-series contract."""
        return f"{self.archive_prefix}_*_*.zip"


@dataclass(frozen=True)
class StationReference:
    """Validated PegelOnline station identity from the official REST response."""

    number: str
    uuid: str
    unit: str
    equidistance: int


@dataclass(frozen=True)
class ValidatedArchive:
    """Identity and payload member selected from a validated ZIP archive."""

    station_number: str
    station_uuid: str
    unit: str
    equidistance: int
    start: pd.Timestamp
    end: pd.Timestamp
    json_member: str


@dataclass(frozen=True)
class VersionedArchiveIdentity:
    """Identity encoded in one immutable raw-archive filename."""

    station_number: str
    end_token: str
    digest: str


class ArchiveValidationError(ValueError):
    """Raised when a ZIP archive violates its station or series contract."""


class ArchiveUnavailableError(RuntimeError):
    """Raised when a station page has no long-run form for the requested series."""


DriverFactory = Callable[..., webdriver.Chrome | None]
ArchiveDownloader = Callable[..., Path | None]
ArchiveProcessor = Callable[..., bool]
EngineFactory = Callable[[], Engine]
TargetPreflight = Callable[[Engine], None]


def ensure_download_path(download_path: Path) -> None:
    """Create one series-specific ZIP download directory if needed."""
    download_path.mkdir(parents=True, exist_ok=True)


def parse_history_args(
    description: str, argv: Sequence[str] | None = None
) -> argparse.Namespace:
    """Parse common command-line options for a W or Q history importer."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--download",
        action="store_true",
        help=(
            "Freshly download selected archives before importing them. "
            "Default: import existing ZIPs only."
        ),
    )
    parser.add_argument(
        "--start-from-file-number",
        type=int,
        default=None,
        help="1-based entry number to start from. Omit to process from the beginning.",
    )
    parser.add_argument(
        "--station-number",
        action="append",
        default=[],
        help="Process one station number. Repeat the option for multiple stations.",
    )
    parser.add_argument(
        "--station-file",
        action="append",
        default=[],
        type=Path,
        help="Read station numbers from a UTF-8 file containing one number per line.",
    )
    parser.add_argument(
        "--replace-station",
        action="store_true",
        help=(
            "After archive validation, transactionally delete each station's current "
            "target rows before importing the validated date-bounded archive."
        ),
    )
    return parser.parse_args(argv)


def normalize_station_number(value: str, *, source: str) -> str:
    """Validate and normalize one numeric PegelOnline station number."""
    normalized = value.strip().lstrip("\ufeff")
    if not STATION_NUMBER_PATTERN.fullmatch(normalized):
        raise ValueError(
            f"Invalid PegelOnline station number {value!r} from {source}; "
            "expected 1 to 50 decimal digits."
        )
    return normalized


def resolve_station_selection(
    station_numbers: Sequence[str] | None,
    station_files: Sequence[Path] | None,
) -> tuple[str, ...]:
    """Validate and deterministically deduplicate explicit station selections."""
    candidates: list[tuple[str, str]] = []
    for index, number in enumerate(station_numbers or (), start=1):
        candidates.append((number, f"--station-number #{index}"))

    for station_file in station_files or ():
        if not station_file.is_file():
            raise FileNotFoundError(f"Station selection file not found: {station_file}")
        for line_number, value in enumerate(
            station_file.read_text(encoding="utf-8-sig").splitlines(), start=1
        ):
            if not value.strip():
                continue
            candidates.append((value, f"{station_file}:{line_number}"))

    selected: list[str] = []
    seen: set[str] = set()
    for value, source in candidates:
        number = normalize_station_number(value, source=source)
        if number in seen:
            continue
        seen.add(number)
        selected.append(number)
    return tuple(selected)


def resolve_start_index(total_items: int, start_from_file_number: int | None) -> int:
    """Convert a 1-based start number into a bounded 0-based index."""
    if total_items <= 0 or start_from_file_number is None:
        return 0
    if start_from_file_number < 1:
        raise ValueError("--start-from-file-number must be greater than or equal to 1.")
    return min(start_from_file_number - 1, total_items)


def print_start_info(
    start_from_file_number: int | None, start_index: int, total_items: int
) -> None:
    """Print the effective processing start position when one was requested."""
    if start_from_file_number is None:
        return
    display_index = start_index + 1 if start_index < total_items else total_items
    print(
        f"Starting from file number: {start_from_file_number} "
        f"(index {display_index} of {total_items})"
    )


def setup_driver(*, download: bool, download_path: Path) -> webdriver.Chrome | None:
    """Create a Chrome driver only when fresh downloads were explicitly requested."""
    if not download:
        return None

    incoming_path = download_path / ".incoming"
    incoming_path.mkdir(parents=True, exist_ok=True)
    options = webdriver.ChromeOptions()
    prefs = {
        "download.default_directory": str(incoming_path),
        "download.prompt_for_download": False,
        "directory_upgrade": True,
        "safebrowsing.enabled": True,
    }
    options.add_experimental_option("prefs", prefs)
    driver = webdriver.Chrome(options=options)
    try:
        driver.execute_cdp_cmd(
            "Emulation.setTimezoneOverride", {"timezoneId": DOWNLOAD_TIME_ZONE}
        )
    except Exception as exc:
        driver.quit()
        raise RuntimeError(
            f"Could not set browser timezone to {DOWNLOAD_TIME_ZONE}."
        ) from exc
    return driver


def parameter_form_xpath(spec: HistoricalSeriesSpec) -> str:
    """Return the semantic station-page form selector for one series."""
    class_predicate = (
        "contains(concat(' ', normalize-space(@class), ' '), ' wiski-download-form ')"
    )
    if spec.form_parameter_is_prefix:
        parameter_predicate = f"starts-with(@value, '{spec.form_parameter}')"
    else:
        parameter_predicate = f"@value='{spec.form_parameter}'"
    return (
        f"//form[{class_predicate}]"
        f"[.//input[@type='hidden' and @name='parameter' and {parameter_predicate}]]"
    )


def _validated_data_zrid(form: WebElement) -> str:
    data_zrid = (form.get_attribute("data-zrid") or "").strip()
    if not DATA_ZRID_PATTERN.fullmatch(data_zrid):
        raise RuntimeError(
            "PegelOnline history form has a missing or unsafe data-zrid value."
        )
    return data_zrid


def modal_link_selector(data_zrid: str) -> str:
    """Return the matching modal-link selector for a validated data-zrid."""
    if not DATA_ZRID_PATTERN.fullmatch(data_zrid):
        raise ValueError(f"Unsafe PegelOnline data-zrid: {data_zrid!r}")
    return f"a.open-wiski-download-modal-link[data-zrid='{data_zrid}']"


def scoped_form_selector(data_zrid: str, control_selector: str) -> str:
    """Scope a form control to the same validated data-zrid as its modal link."""
    if not DATA_ZRID_PATTERN.fullmatch(data_zrid):
        raise ValueError(f"Unsafe PegelOnline data-zrid: {data_zrid!r}")
    return f"form.wiski-download-form[data-zrid='{data_zrid}'] {control_selector}"


def configure_download_date_range(
    driver: webdriver.Chrome,
    wait: WebDriverWait,
    data_zrid: str,
    *,
    spec: HistoricalSeriesSpec,
) -> None:
    """Select and verify one explicit inclusive local-date download window."""
    date_range = wait.until(
        EC.presence_of_element_located(
            (
                By.CSS_SELECTOR,
                scoped_form_selector(data_zrid, "select.wiski-download-form-daterange"),
            )
        )
    )
    start_date = spec.download_start_date
    end_date = spec.download_end_date
    date_range_select = Select(date_range)
    if start_date is None or end_date is None:
        date_range_select.select_by_visible_text("Gesamter Zeitraum")
        return

    date_range_select.select_by_value("datepicker")
    for boundary, configured_date in (
        ("start", start_date),
        ("end", end_date),
    ):
        expected_value = configured_date.strftime("%d.%m.%Y")
        date_input = wait.until(
            EC.presence_of_element_located(
                (
                    By.CSS_SELECTOR,
                    scoped_form_selector(
                        data_zrid,
                        f"#wiski-download-datepicker-{boundary}-{data_zrid}",
                    ),
                )
            )
        )
        driver.execute_script(
            """
            const input = arguments[0];
            input.value = arguments[1];
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
            """,
            date_input,
            expected_value,
        )
        if date_input.get_attribute("value") != expected_value:
            raise RuntimeError(
                f"PegelOnline {boundary} date input did not retain {expected_value}."
            )


def download_window_utc_bounds(
    spec: HistoricalSeriesSpec,
) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Return the configured inclusive local dates as half-open UTC bounds."""
    start_date = spec.download_start_date
    end_date = spec.download_end_date
    if start_date is None or end_date is None:
        return None

    start = pd.Timestamp(start_date).tz_localize(DOWNLOAD_TIME_ZONE)
    end_exclusive = (pd.Timestamp(end_date) + pd.Timedelta(days=1)).tz_localize(
        DOWNLOAD_TIME_ZONE
    )
    return start.tz_convert("UTC"), end_exclusive.tz_convert("UTC")


def validate_archive_download_window(
    validated: ValidatedArchive,
    *,
    spec: HistoricalSeriesSpec,
) -> None:
    """Reject a fresh response containing timestamps outside its requested dates."""
    bounds = download_window_utc_bounds(spec)
    if bounds is None:
        return
    start, end_exclusive = bounds
    if validated.start < start or validated.end >= end_exclusive:
        raise ArchiveValidationError(
            "Archive interval escapes the requested inclusive local-date window "
            f"{spec.download_start_date.isoformat()}.."
            f"{spec.download_end_date.isoformat()} ({DOWNLOAD_TIME_ZONE}): "
            f"archive={validated.start.isoformat()}..{validated.end.isoformat()}."
        )


def _snapshot_download_files(download_path: Path) -> dict[Path, tuple[int, int]]:
    """Return size/mtime fingerprints for files in the browser download directory."""
    return {
        path: (path.stat().st_size, path.stat().st_mtime_ns)
        for path in download_path.iterdir()
        if path.is_file()
    }


def _parse_archive_metadata(raw_metadata: bytes) -> dict[str, str]:
    try:
        text_content = raw_metadata.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ArchiveValidationError(
            f"{ARCHIVE_METADATA_NAME} is not valid UTF-8."
        ) from exc

    metadata: dict[str, str] = {}
    for line_number, line in enumerate(text_content.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            raise ArchiveValidationError(
                f"{ARCHIVE_METADATA_NAME}:{line_number} is not a key=value row."
            )
        key, value = (part.strip() for part in stripped.split("=", maxsplit=1))
        if not key or not value:
            raise ArchiveValidationError(
                f"{ARCHIVE_METADATA_NAME}:{line_number} has an empty key or value."
            )
        if key in metadata:
            raise ArchiveValidationError(
                f"{ARCHIVE_METADATA_NAME} contains duplicate key {key!r}."
            )
        metadata[key] = value
    return metadata


def _normalize_uuid(value: str, *, source: str) -> str:
    try:
        return str(UUID(value.strip()))
    except (AttributeError, ValueError) as exc:
        raise ArchiveValidationError(
            f"Invalid station UUID {value!r} in {source}."
        ) from exc


def _normalize_equidistance(value: object, *, source: str) -> int:
    if isinstance(value, bool):
        raise ArchiveValidationError(
            f"Invalid equidistance {value!r} in {source}; expected positive minutes."
        )
    if isinstance(value, int):
        normalized = value
    elif isinstance(value, float) and value.is_integer():
        normalized = int(value)
    elif isinstance(value, str) and value.strip().isdigit():
        normalized = int(value.strip())
    else:
        raise ArchiveValidationError(
            f"Invalid equidistance {value!r} in {source}; expected positive minutes."
        )
    if normalized <= 0:
        raise ArchiveValidationError(
            f"Invalid equidistance {value!r} in {source}; expected positive minutes."
        )
    return normalized


def validate_archive(
    archive_path: Path,
    *,
    spec: HistoricalSeriesSpec,
    expected_station_number: str,
    expected_uuid: str | None = None,
    expected_unit: str | None = None,
    expected_equidistance: int | None = None,
) -> ValidatedArchive:
    """Validate ZIP integrity, payload presence, station identity, parameter, and unit."""
    expected_number = normalize_station_number(
        expected_station_number, source="expected station number"
    )
    try:
        with zipfile.ZipFile(archive_path) as archive:
            metadata_members = [
                name
                for name in archive.namelist()
                if Path(name).name.casefold() == ARCHIVE_METADATA_NAME.casefold()
            ]
            if len(metadata_members) != 1:
                raise ArchiveValidationError(
                    f"ZIP must contain exactly one {ARCHIVE_METADATA_NAME}; "
                    f"found {len(metadata_members)}."
                )
            json_members = sorted(
                name for name in archive.namelist() if name.lower().endswith(".json")
            )
            if len(json_members) != 1:
                raise ArchiveValidationError(
                    "ZIP must contain exactly one JSON time-series payload; "
                    f"found {len(json_members)}."
                )
            metadata = _parse_archive_metadata(archive.read(metadata_members[0]))
    except (OSError, zipfile.BadZipFile) as exc:
        raise ArchiveValidationError(
            f"Invalid ZIP archive {archive_path.name}: {exc}"
        ) from exc

    required_keys = {
        "station_number",
        "station_uuid",
        "timeseries_name",
        "timeseries_unit",
        "timeseries_equidistance",
        "start",
        "end",
        "quality",
    }
    missing_keys = sorted(required_keys.difference(metadata))
    if missing_keys:
        raise ArchiveValidationError(
            f"{ARCHIVE_METADATA_NAME} is missing required keys: {missing_keys}."
        )

    actual_number = normalize_station_number(
        metadata["station_number"], source=ARCHIVE_METADATA_NAME
    )
    if actual_number != expected_number:
        raise ArchiveValidationError(
            f"station_number mismatch: archive has {actual_number}, "
            f"expected {expected_number}."
        )

    actual_uuid = _normalize_uuid(
        metadata["station_uuid"], source=ARCHIVE_METADATA_NAME
    )
    if expected_uuid is not None:
        normalized_expected_uuid = _normalize_uuid(
            expected_uuid, source="official station payload"
        )
        if actual_uuid != normalized_expected_uuid:
            raise ArchiveValidationError(
                f"station_uuid mismatch: archive has {actual_uuid}, "
                f"expected {normalized_expected_uuid}."
            )

    actual_series = metadata["timeseries_name"].strip()
    if actual_series != spec.timeseries_name:
        raise ArchiveValidationError(
            f"timeseries_name mismatch: archive has {actual_series!r}, "
            f"expected {spec.timeseries_name!r}."
        )

    actual_unit = unicodedata.normalize("NFC", metadata["timeseries_unit"].strip())
    allowed_units = tuple(
        unicodedata.normalize("NFC", unit) for unit in spec.allowed_units
    )
    if actual_unit not in allowed_units:
        raise ArchiveValidationError(
            f"timeseries_unit mismatch: archive has {actual_unit!r}, "
            f"expected one of {allowed_units!r}."
        )
    if expected_unit is not None:
        normalized_expected_unit = unicodedata.normalize("NFC", expected_unit.strip())
        if actual_unit != normalized_expected_unit:
            raise ArchiveValidationError(
                f"timeseries_unit mismatch: archive has {actual_unit!r}, "
                f"official station payload has {normalized_expected_unit!r}."
            )

    actual_equidistance = _normalize_equidistance(
        metadata["timeseries_equidistance"], source=ARCHIVE_METADATA_NAME
    )
    if expected_equidistance is not None:
        normalized_expected_equidistance = _normalize_equidistance(
            expected_equidistance, source="official station payload"
        )
        if actual_equidistance != normalized_expected_equidistance:
            raise ArchiveValidationError(
                "timeseries_equidistance mismatch: archive has "
                f"{actual_equidistance}, official station payload has "
                f"{normalized_expected_equidistance}."
            )

    try:
        start = pd.Timestamp(metadata["start"])
        end = pd.Timestamp(metadata["end"])
    except (TypeError, ValueError) as exc:
        raise ArchiveValidationError(
            f"{ARCHIVE_METADATA_NAME} contains an invalid start or end timestamp."
        ) from exc
    if start.tzinfo is None or end.tzinfo is None:
        raise ArchiveValidationError(
            f"{ARCHIVE_METADATA_NAME} start and end must include UTC offsets."
        )
    if start.tz_convert("UTC") > end.tz_convert("UTC"):
        raise ArchiveValidationError(
            f"{ARCHIVE_METADATA_NAME} start timestamp is after end timestamp."
        )

    return ValidatedArchive(
        station_number=actual_number,
        station_uuid=actual_uuid,
        unit=actual_unit,
        equidistance=actual_equidistance,
        start=start.tz_convert("UTC"),
        end=end.tz_convert("UTC"),
        json_member=json_members[0],
    )


def archive_sha256(archive_path: Path) -> str:
    """Return the complete SHA-256 digest of one raw archive."""
    digest = hashlib.sha256()
    with archive_path.open("rb") as archive_file:
        for chunk in iter(lambda: archive_file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def archive_end_token(end: pd.Timestamp) -> str:
    """Return a filesystem-safe UTC metadata-end token."""
    if end.tzinfo is None:
        raise ValueError("Archive metadata end must include a UTC offset.")
    return end.tz_convert("UTC").strftime("%Y%m%dT%H%M%SZ")


def versioned_archive_filename(
    spec: HistoricalSeriesSpec,
    *,
    station_number: str,
    end: pd.Timestamp,
    digest: str,
) -> str:
    """Build the immutable raw filename from source identity and content hash."""
    normalized_number = normalize_station_number(
        station_number, source="archive filename"
    )
    if not ARCHIVE_DIGEST_PATTERN.fullmatch(digest):
        raise ValueError(f"Invalid SHA-256 digest for archive filename: {digest!r}")
    return (
        f"{spec.archive_prefix}_{normalized_number}_{archive_end_token(end)}_"
        f"{digest}.zip"
    )


def parse_versioned_archive_filename(
    spec: HistoricalSeriesSpec, filename: str
) -> VersionedArchiveIdentity:
    """Parse and validate one immutable raw-archive filename."""
    pattern = re.compile(
        rf"{re.escape(spec.archive_prefix)}_"
        rf"(?P<station>[0-9]{{1,50}})_"
        rf"(?P<end>[0-9]{{8}}T[0-9]{{6}}Z)_"
        rf"(?P<digest>[0-9a-f]{{64}})\.zip"
    )
    match = pattern.fullmatch(filename)
    if match is None:
        raise ArchiveValidationError(
            f"Archive filename violates the immutable {spec.label} contract: {filename}"
        )
    end_token = match.group("end")
    try:
        pd.to_datetime(
            end_token,
            format="%Y%m%dT%H%M%SZ",
            utc=True,
            errors="raise",
        )
    except (TypeError, ValueError) as exc:
        raise ArchiveValidationError(
            f"Archive filename has invalid metadata-end token: {filename}"
        ) from exc
    return VersionedArchiveIdentity(
        station_number=match.group("station"),
        end_token=end_token,
        digest=match.group("digest"),
    )


def validate_versioned_archive_path(
    archive_path: Path,
    *,
    spec: HistoricalSeriesSpec,
    expected_uuid: str | None = None,
    expected_unit: str | None = None,
    expected_equidistance: int | None = None,
) -> tuple[ValidatedArchive, str, pd.DataFrame]:
    """Validate archive content and its immutable station/end/hash filename."""
    identity = parse_versioned_archive_filename(spec, archive_path.name)
    validated = validate_archive(
        archive_path,
        spec=spec,
        expected_station_number=identity.station_number,
        expected_uuid=expected_uuid,
        expected_unit=expected_unit,
        expected_equidistance=expected_equidistance,
    )
    dataframe = _read_archive_frame(
        archive_path,
        validated,
        late_tolerance_seconds=spec.database_grid_late_tolerance_seconds,
    )
    digest = archive_sha256(archive_path)
    if identity.end_token != archive_end_token(validated.end):
        raise ArchiveValidationError(
            f"Archive filename metadata-end mismatch for {archive_path.name}."
        )
    if identity.digest != digest:
        raise ArchiveValidationError(
            f"Archive filename SHA-256 mismatch for {archive_path.name}."
        )
    return validated, digest, dataframe


def _persist_immutable_archive(
    staged_path: Path,
    *,
    download_path: Path,
    spec: HistoricalSeriesSpec,
    validated: ValidatedArchive,
) -> Path:
    digest = archive_sha256(staged_path)
    end_token = archive_end_token(validated.end)
    target_path = download_path / versioned_archive_filename(
        spec,
        station_number=validated.station_number,
        end=validated.end,
        digest=digest,
    )
    same_end_conflicts = sorted(
        path
        for path in download_path.glob(
            f"{spec.archive_prefix}_{validated.station_number}_{end_token}_*.zip"
        )
        if path.is_file() and path != target_path
    )
    if target_path.exists():
        if archive_sha256(target_path) != digest:
            raise ArchiveValidationError(
                f"Immutable archive hash collision at {target_path.name}."
            )
        staged_path.unlink(missing_ok=True)
        if same_end_conflicts:
            conflict_names = ", ".join(path.name for path in same_end_conflicts)
            raise ArchiveValidationError(
                "Differing immutable archives claim the same station and metadata "
                f"end ({target_path.name}; {conflict_names}); import is blocked."
            )
        print(f"  -> Identical archive already exists: {target_path.name}")
        return target_path

    try:
        os.link(staged_path, target_path)
    except FileExistsError as exc:
        if archive_sha256(target_path) != digest:
            raise ArchiveValidationError(
                f"Immutable archive changed concurrently: {target_path.name}."
            ) from exc
    except OSError:
        try:
            with staged_path.open("rb") as source, target_path.open("xb") as target:
                shutil.copyfileobj(source, target, length=1024 * 1024)
        except FileExistsError as exc:
            if archive_sha256(target_path) != digest:
                raise ArchiveValidationError(
                    f"Immutable archive changed concurrently: {target_path.name}."
                ) from exc
        except Exception:
            target_path.unlink(missing_ok=True)
            raise

    staged_path.unlink(missing_ok=True)
    if same_end_conflicts:
        conflict_names = ", ".join(path.name for path in same_end_conflicts)
        raise ArchiveValidationError(
            "Downloaded archive was retained, but differing immutable archives "
            "claim the same station and metadata end "
            f"({target_path.name}; {conflict_names}); import is blocked."
        )
    print(f"  -> Immutable archive saved: {target_path.name}")
    return target_path


def wait_for_and_replace(
    station_number: str,
    *,
    spec: HistoricalSeriesSpec,
    previous_files: dict[Path, tuple[int, int]],
    expected_uuid: str | None = None,
    expected_unit: str | None = None,
    expected_equidistance: int | None = None,
    timeout: int = 90,
    download_path: Path | None = None,
) -> Path | None:
    """Validate and immutably persist one completed browser download."""
    active_download_path = download_path or spec.download_path
    incoming_path = active_download_path / ".incoming"
    end_time = time.time() + timeout
    while time.time() < end_time:
        current_files = _snapshot_download_files(incoming_path)
        ready_files = [
            path
            for path, fingerprint in current_files.items()
            if path.suffix.lower() not in {".crdownload", ".tmp", ".part"}
            and previous_files.get(path) != fingerprint
        ]

        if ready_files:
            latest_file = max(ready_files, key=lambda path: path.stat().st_mtime)
            time.sleep(2)
            staged_path = (
                incoming_path / f".download_{station_number}_{time.time_ns()}.tmp"
            )
            try:
                latest_file.replace(staged_path)
                validated = validate_archive(
                    staged_path,
                    spec=spec,
                    expected_station_number=station_number,
                    expected_uuid=expected_uuid,
                    expected_unit=expected_unit,
                    expected_equidistance=expected_equidistance,
                )
                validate_archive_download_window(validated, spec=spec)
                _read_archive_frame(
                    staged_path,
                    validated,
                    late_tolerance_seconds=(spec.database_grid_late_tolerance_seconds),
                )
                return _persist_immutable_archive(
                    staged_path,
                    download_path=active_download_path,
                    spec=spec,
                    validated=validated,
                )
            except ArchiveValidationError as exc:
                staged_path.unlink(missing_ok=True)
                print(
                    f"  !!! Downloaded archive for {station_number} violates the "
                    f"{spec.timeseries_name} contract: {exc}"
                )
                return None
            except OSError as exc:
                if staged_path.exists() and not latest_file.exists():
                    try:
                        staged_path.replace(latest_file)
                    except OSError:
                        pass
                print(f"  !!! Could not persist archive for {station_number}: {exc}")
                return None
        time.sleep(2)
    return None


def download_station_archive(
    driver: webdriver.Chrome,
    station_number: str,
    *,
    spec: HistoricalSeriesSpec,
    expected_uuid: str | None = None,
    expected_unit: str | None = None,
    expected_equidistance: int | None = None,
    download_path: Path | None = None,
) -> Path | None:
    """Download one semantically selected long-run W or Q station archive."""
    active_download_path = download_path or spec.download_path
    driver.get(
        f"https://www.pegelonline.wsv.de/gast/stammdaten?pegelnr={station_number}"
    )
    wait = WebDriverWait(driver, 12)
    try:
        forms = wait.until(
            EC.presence_of_all_elements_located((By.XPATH, parameter_form_xpath(spec)))
        )
    except TimeoutException as exc:
        raise ArchiveUnavailableError(
            f"no long-run {spec.timeseries_name} form is available"
        ) from exc
    if len(forms) != 1:
        raise RuntimeError(
            f"station page exposes {len(forms)} matching long-run "
            f"{spec.timeseries_name} forms; expected exactly one"
        )
    form = forms[0]

    data_zrid = _validated_data_zrid(form)
    modal_link = wait.until(
        EC.element_to_be_clickable((By.CSS_SELECTOR, modal_link_selector(data_zrid)))
    )
    driver.execute_script("arguments[0].click();", modal_link)

    configure_download_date_range(driver, wait, data_zrid, spec=spec)

    checkbox = wait.until(
        EC.presence_of_element_located(
            (
                By.CSS_SELECTOR,
                scoped_form_selector(data_zrid, "input[type='checkbox']"),
            )
        )
    )
    if not checkbox.is_selected():
        driver.execute_script("arguments[0].click();", checkbox)

    submit = wait.until(
        EC.element_to_be_clickable(
            (
                By.CSS_SELECTOR,
                scoped_form_selector(
                    data_zrid, "input[type='submit'][value='Download']"
                ),
            )
        )
    )
    incoming_path = active_download_path / ".incoming"
    previous_files = _snapshot_download_files(incoming_path)
    driver.execute_script("arguments[0].click();", submit)

    saved_archive = wait_for_and_replace(
        station_number,
        spec=spec,
        previous_files=previous_files,
        expected_uuid=expected_uuid,
        expected_unit=expected_unit,
        expected_equidistance=expected_equidistance,
        download_path=active_download_path,
    )
    if saved_archive is None:
        return None

    try:
        close_button = wait.until(
            EC.element_to_be_clickable(
                (
                    By.CSS_SELECTOR,
                    f"a.wiski-download-confirm-close[data-zrid='{data_zrid}']",
                )
            )
        )
        driver.execute_script("arguments[0].click();", close_button)
    except Exception as exc:
        print(f"  -> Download modal could not be closed: {exc}")
    return saved_archive


def is_already_in_db(
    station_number: str,
    *,
    spec: HistoricalSeriesSpec,
    engine: Engine,
) -> bool:
    """Return whether historical target data already exists for this station."""
    query = text(
        f"SELECT 1 FROM {relation_sql(spec.target_relation)} "
        "WHERE pegel_nr = :nr LIMIT 1"
    )
    with engine.connect() as connection:
        return connection.execute(query, {"nr": station_number}).fetchone() is not None


def _read_archive_frame_unchecked(
    archive_path: Path,
    validated: ValidatedArchive,
    *,
    late_tolerance_seconds: int = 0,
) -> pd.DataFrame:
    with zipfile.ZipFile(archive_path) as archive:
        content = (
            archive.read(validated.json_member)
            .decode("utf-8")
            .replace(":.", ":0.")
            .replace(":-.", ":-0.")
        )

    def reject_nonstandard_constant(value: str) -> object:
        raise ArchiveValidationError(
            f"JSON payload contains non-standard numeric constant {value}."
        )

    payload = json.loads(content, parse_constant=reject_nonstandard_constant)
    del content
    dataframe = pd.DataFrame(payload)
    del payload
    required_columns = {"timestamp", "value"}
    missing_columns = sorted(required_columns.difference(dataframe.columns))
    if missing_columns:
        raise ArchiveValidationError(
            f"JSON payload is missing required columns: {missing_columns}."
        )
    if dataframe.empty:
        raise ArchiveValidationError("JSON time-series payload is empty.")
    raw_values = dataframe["value"]
    if raw_values.map(lambda value: isinstance(value, (bool, np.bool_))).any():
        raise ArchiveValidationError(
            "JSON payload contains boolean measurement values."
        )

    result = dataframe.loc[:, ["timestamp", "value"]].copy()
    result["timestamp"] = pd.to_datetime(
        result["timestamp"], format="ISO8601", utc=True, errors="raise"
    )
    result["value"] = pd.to_numeric(result["value"], errors="raise")
    if result["timestamp"].isna().any() or result["value"].isna().any():
        raise ArchiveValidationError(
            "JSON payload contains null timestamp or value rows."
        )
    if not np.isfinite(result["value"].to_numpy(dtype="float64")).all():
        raise ArchiveValidationError(
            "JSON payload contains non-finite measurement values."
        )
    if result["timestamp"].duplicated().any():
        raise ArchiveValidationError("JSON payload contains duplicate timestamps.")
    if not result["timestamp"].is_monotonic_increasing:
        raise ArchiveValidationError(
            "JSON payload timestamps must be strictly increasing."
        )

    actual_start = result["timestamp"].iloc[0]
    actual_end = result["timestamp"].iloc[-1]
    if actual_start != validated.start or actual_end != validated.end:
        raise ArchiveValidationError(
            "JSON payload interval does not match archive metadata: "
            f"payload={actual_start.isoformat()}..{actual_end.isoformat()}, "
            f"metadata={validated.start.isoformat()}..{validated.end.isoformat()}."
        )

    expected_step = pd.Timedelta(minutes=validated.equidistance)
    cadence_timestamps = result["timestamp"]
    if late_tolerance_seconds:
        minute_timestamps = cadence_timestamps.dt.floor("min")
        late_offsets = cadence_timestamps - minute_timestamps
        within_tolerance = late_offsets.le(pd.Timedelta(seconds=late_tolerance_seconds))
        cadence_timestamps = cadence_timestamps.where(
            ~within_tolerance, minute_timestamps
        )
        if cadence_timestamps.duplicated().any():
            raise ArchiveValidationError(
                "Timestamp late-tolerance validation maps multiple source "
                "observations to the same source-cadence instant."
            )
    timestamp_deltas = cadence_timestamps.diff().dropna()
    if (timestamp_deltas <= pd.Timedelta(0)).any() or (
        timestamp_deltas % expected_step != pd.Timedelta(0)
    ).any():
        raise ArchiveValidationError(
            "JSON payload timestamp gaps must be positive integer multiples of "
            f"the metadata equidistance ({validated.equidistance} minutes)."
        )
    return result


def _read_archive_frame(
    archive_path: Path,
    validated: ValidatedArchive,
    *,
    late_tolerance_seconds: int = 0,
) -> pd.DataFrame:
    try:
        return _read_archive_frame_unchecked(
            archive_path,
            validated,
            late_tolerance_seconds=late_tolerance_seconds,
        )
    except ArchiveValidationError:
        raise
    except (
        json.JSONDecodeError,
        OSError,
        OverflowError,
        TypeError,
        UnicodeDecodeError,
        ValueError,
        zipfile.BadZipFile,
    ) as exc:
        raise ArchiveValidationError(
            f"Invalid JSON time-series payload in {archive_path.name}: {exc}"
        ) from exc


def project_frame_to_database_grid(
    dataframe: pd.DataFrame,
    *,
    spec: HistoricalSeriesSpec,
) -> pd.DataFrame:
    """Return source rows aligned to the configured UTC database grid."""
    grid_minutes = spec.database_grid_minutes
    if grid_minutes is None:
        return dataframe

    timestamps = dataframe["timestamp"]
    try:
        timezone = timestamps.dt.tz
    except AttributeError as exc:
        raise ArchiveValidationError(
            "Database-grid projection requires datetime timestamps."
        ) from exc
    if timezone is None:
        raise ArchiveValidationError(
            "Database-grid projection requires timezone-aware timestamps."
        )
    timestamps = timestamps.dt.tz_convert("UTC")
    grid_timestamps = timestamps.dt.floor(f"{grid_minutes}min")
    late_offsets = timestamps - grid_timestamps
    late_tolerance = pd.Timedelta(seconds=spec.database_grid_late_tolerance_seconds)
    on_grid = late_offsets.le(late_tolerance)
    projected = dataframe.loc[on_grid].copy()
    if projected.empty:
        raise ArchiveValidationError(
            f"Archive contains no UTC {grid_minutes}-minute timestamps within "
            f"the configured late tolerance for target relation "
            f"{spec.target_relation}."
        )
    projected["timestamp"] = grid_timestamps.loc[on_grid]
    if projected["timestamp"].duplicated().any():
        raise ArchiveValidationError(
            "Database-grid projection maps multiple source observations to the "
            "same timestamp; refusing to deduplicate source values."
        )
    if not projected["timestamp"].is_monotonic_increasing:
        raise ArchiveValidationError(
            "Database-grid projection produced non-increasing timestamps."
        )
    return projected


def process_single_zip_to_db(
    zip_name: str,
    *,
    spec: HistoricalSeriesSpec,
    engine: Engine,
    force_append: bool = True,
    expected_uuid: str | None = None,
    expected_unit: str | None = None,
    expected_equidistance: int | None = None,
    replace_station: bool = False,
    download_path: Path | None = None,
) -> bool:
    """Validate one archive and transactionally upsert or replace its station rows."""
    active_download_path = download_path or spec.download_path
    if Path(zip_name).name != zip_name:
        print(f"  !!! Archive filename must not contain a path: {zip_name}")
        return False
    zip_path = active_download_path / zip_name

    if not force_append and replace_station:
        raise ValueError("replace_station cannot be combined with force_append=False.")

    try:
        validated, _digest, dataframe = validate_versioned_archive_path(
            zip_path,
            spec=spec,
            expected_uuid=expected_uuid,
            expected_unit=expected_unit,
            expected_equidistance=expected_equidistance,
        )
        source_row_count = len(dataframe)
        dataframe = project_frame_to_database_grid(dataframe, spec=spec)
        if spec.database_grid_minutes is not None:
            print(
                f"  -> Database projection retains {len(dataframe)}/"
                f"{source_row_count} UTC {spec.database_grid_minutes}-minute "
                "timestamps after applying a backward-only late tolerance of "
                f"{spec.database_grid_late_tolerance_seconds} second(s)."
            )
        if not force_append and is_already_in_db(
            validated.station_number, spec=spec, engine=engine
        ):
            print(
                f"  -> {validated.station_number} already exists in the "
                "database. Skipping import."
            )
            return True

        dataframe["pegel_nr"] = validated.station_number
        dataframe = dataframe.loc[:, ["timestamp", "pegel_nr", "value"]]

        with engine.begin() as connection:
            if replace_station:
                connection.execute(
                    text(
                        f"DELETE FROM {relation_sql(spec.target_relation)} "
                        "WHERE pegel_nr = :nr"
                    ),
                    {"nr": validated.station_number},
                )
            written_rows = 0
            for start_index in range(0, len(dataframe), DATABASE_WRITE_CHUNK_ROWS):
                dataframe_chunk = dataframe.iloc[
                    start_index : start_index + DATABASE_WRITE_CHUNK_ROWS
                ]
                written_rows += dataframe_to_sql_on_conflict_do_update(
                    dataframe_chunk,
                    spec.target_relation,
                    connection,
                    conflict_columns=["pegel_nr", "timestamp"],
                    update_columns=["value"],
                )
        action = "replaced" if replace_station else "inserted/updated"
        print(
            f"  -> {validated.station_number} imported successfully "
            f"({written_rows} rows {action})."
        )
        return True
    except Exception as exc:
        print(f"  !!! Error while processing {zip_name}: {exc}")
        return False


def fetch_available_stations(spec: HistoricalSeriesSpec) -> list[object]:
    """Fetch stations and returned series filtered to the exact W/Q parameter."""
    response = requests.get(
        STATIONS_URL,
        params={
            "timeseries": spec.timeseries_name,
            "includeTimeseries": "true",
        },
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list):
        raise ValueError("PegelOnline stations response must be a JSON list.")
    return payload


def select_station_references(
    station_payload: Sequence[object],
    selected_numbers: Sequence[str],
    *,
    spec: HistoricalSeriesSpec,
) -> tuple[list[StationReference], list[str], list[str]]:
    """Validate official station identities and apply an explicit selection."""
    stations_by_number: dict[str, StationReference] = {}
    conflicted_numbers: set[str] = set()
    errors: list[str] = []
    for index, station in enumerate(station_payload):
        if not isinstance(station, dict):
            errors.append(f"station row {index}: expected a JSON object")
            continue
        try:
            number_value = station.get("number")
            if not isinstance(number_value, str):
                raise ValueError("missing or invalid number")
            number = normalize_station_number(
                number_value, source=f"station row {index}"
            )
            uuid_value = station.get("uuid")
            if not isinstance(uuid_value, str):
                raise ValueError("missing or invalid uuid")
            station_uuid = _normalize_uuid(uuid_value, source=f"station row {index}")
            timeseries_value = station.get("timeseries")
            if not isinstance(timeseries_value, list):
                raise ValueError("missing or invalid timeseries list")
            matching_series = [
                series
                for series in timeseries_value
                if isinstance(series, dict)
                and series.get("shortname") == spec.timeseries_name
            ]
            if len(matching_series) != 1:
                raise ValueError(
                    f"expected exactly one {spec.timeseries_name} timeseries, "
                    f"found {len(matching_series)}"
                )
            unit_value = matching_series[0].get("unit")
            if not isinstance(unit_value, str) or not unit_value.strip():
                raise ValueError(
                    f"{spec.timeseries_name} timeseries has missing or invalid unit"
                )
            unit = unicodedata.normalize("NFC", unit_value.strip())
            allowed_units = tuple(
                unicodedata.normalize("NFC", value) for value in spec.allowed_units
            )
            if unit not in allowed_units:
                raise ValueError(
                    f"{spec.timeseries_name} timeseries unit {unit!r} is outside "
                    f"the supported source contract {allowed_units!r}"
                )
            equidistance = _normalize_equidistance(
                matching_series[0].get("equidistance"),
                source=f"station row {index} {spec.timeseries_name} timeseries",
            )
        except (ArchiveValidationError, ValueError) as exc:
            errors.append(f"station row {index}: {exc}")
            continue

        existing = stations_by_number.get(number)
        station_reference = StationReference(
            number=number,
            uuid=station_uuid,
            unit=unit,
            equidistance=equidistance,
        )
        if number in conflicted_numbers:
            errors.append(
                f"station row {index}: number {number} remains ambiguous after a "
                "conflicting station contract"
            )
            continue
        if existing is not None and existing != station_reference:
            errors.append(
                f"station row {index}: number {number} has conflicting station or "
                "timeseries contracts"
            )
            stations_by_number.pop(number)
            conflicted_numbers.add(number)
            continue
        stations_by_number[number] = station_reference

    if selected_numbers:
        unavailable = [
            number for number in selected_numbers if number not in stations_by_number
        ]
        selected = [
            stations_by_number[number]
            for number in selected_numbers
            if number in stations_by_number
        ]
        return selected, unavailable, errors

    return (
        [stations_by_number[number] for number in sorted(stations_by_number)],
        [],
        errors,
    )


def _selected_process_only_archives(
    *,
    spec: HistoricalSeriesSpec,
    download_path: Path,
    selected_numbers: Sequence[str],
) -> tuple[list[str], list[str]]:
    if selected_numbers:
        candidates_by_request = {
            number: sorted(
                path
                for path in download_path.glob(spec.station_archive_glob(number))
                if path.is_file()
            )
            for number in selected_numbers
        }
        candidate_paths = sorted(
            {
                path
                for candidates in candidates_by_request.values()
                for path in candidates
            }
        )
    else:
        candidates_by_request = {}
        candidate_paths = sorted(
            path for path in download_path.glob(spec.archive_glob) if path.is_file()
        )

    candidates_by_station: dict[str, dict[str, list[Path]]] = {}
    out_of_window_by_station: dict[str, list[Path]] = {}
    errors: list[str] = []
    for archive_path in candidate_paths:
        try:
            identity = parse_versioned_archive_filename(spec, archive_path.name)
        except ArchiveValidationError as exc:
            errors.append(f"ZIP {archive_path.name}: {exc}")
            continue
        try:
            archive_metadata = validate_archive(
                archive_path,
                spec=spec,
                expected_station_number=identity.station_number,
            )
        except ArchiveValidationError:
            # Preserve fail-closed selection: an otherwise newest malformed file
            # remains eligible and will block fallback during full import validation.
            pass
        else:
            try:
                validate_archive_download_window(archive_metadata, spec=spec)
            except ArchiveValidationError:
                out_of_window_by_station.setdefault(identity.station_number, []).append(
                    archive_path
                )
                continue
        candidates_by_station.setdefault(identity.station_number, {}).setdefault(
            identity.end_token, []
        ).append(archive_path)

    station_order = (
        list(selected_numbers)
        if selected_numbers
        else sorted(set(candidates_by_station) | set(out_of_window_by_station))
    )
    selected_archives: list[str] = []
    for station_number in station_order:
        end_groups = candidates_by_station.get(station_number, {})
        if not end_groups:
            outside_paths = out_of_window_by_station.get(station_number, [])
            if outside_paths:
                errors.append(
                    f"station {station_number}: no archive is contained in the "
                    "configured download window; ignored outside-window files: "
                    f"{', '.join(path.name for path in outside_paths)}"
                )
            elif not candidates_by_request.get(station_number):
                errors.append(
                    f"station {station_number}: no versioned {spec.timeseries_name} "
                    f"archive matches {spec.station_archive_glob(station_number)}"
                )
            else:
                errors.append(
                    f"station {station_number}: no archive has a valid immutable "
                    "filename"
                )
            continue

        ambiguous_groups = {
            end_token: paths
            for end_token, paths in end_groups.items()
            if len(paths) > 1
        }
        if ambiguous_groups:
            details = "; ".join(
                f"{end_token}: {', '.join(path.name for path in paths)}"
                for end_token, paths in sorted(ambiguous_groups.items())
            )
            errors.append(
                f"station {station_number}: ambiguous archives with the same "
                f"metadata end but differing content ({details})"
            )
            continue

        latest_end_token = max(end_groups)
        selected_path = end_groups[latest_end_token][0]
        selected_archives.append(selected_path.name)

    return selected_archives, errors


def _target_contract_error(spec: HistoricalSeriesSpec, detail: str) -> RuntimeError:
    if spec.timeseries_name == "Q":
        ddl_path = (
            "src/data_pipelines/postgres/source_preparation/"
            "provision_pegel_discharge_history.sql"
        )
    else:
        ddl_path = (
            "src/data_pipelines/postgres/source_preparation/"
            "bootstrap_pegel_water_level_history.sql"
        )
    return RuntimeError(
        f"Target relation {spec.target_relation} is not import-ready: {detail} "
        f"Create a missing target or rebuild an incompatible target from {ddl_path}; "
        "existing relations are not migrated."
    )


def validate_history_target_contract(
    engine: Engine, spec: HistoricalSeriesSpec
) -> None:
    """Fail before downloads when the raw W/Q target contract is unavailable."""
    relation = parse_relation(spec.target_relation)
    inspector = inspect(engine)
    if not inspector.has_table(relation.name, schema=relation.schema):
        raise _target_contract_error(spec, "relation is missing.")

    columns = inspector.get_columns(relation.name, schema=relation.schema)
    actual_names = tuple(str(column.get("name")) for column in columns)
    expected_names = ("timestamp", "pegel_nr", "value")
    if actual_names != expected_names:
        raise _target_contract_error(
            spec,
            f"expected columns {expected_names}, found {actual_names}.",
        )

    timestamp_column, station_column, value_column = columns
    timestamp_type = timestamp_column.get("type")
    station_type = station_column.get("type")
    value_type = value_column.get("type")
    column_types_are_valid = (
        isinstance(timestamp_type, DateTime)
        and bool(getattr(timestamp_type, "timezone", False))
        and getattr(timestamp_type, "precision", None) is None
        and isinstance(station_type, String)
        and getattr(station_type, "length", None) == 50
        and isinstance(value_type, Numeric)
        and getattr(value_type, "precision", None) is None
        and getattr(value_type, "scale", None) is None
    )
    actual_nullability = tuple(bool(column.get("nullable")) for column in columns)
    if not column_types_are_valid or actual_nullability != (False, False, True):
        raise _target_contract_error(
            spec,
            "expected timestamptz NOT NULL, varchar(50) NOT NULL, and numeric NULL.",
        )

    primary_key = inspector.get_pk_constraint(relation.name, schema=relation.schema)
    primary_key_columns = tuple(primary_key.get("constrained_columns") or ())
    if primary_key_columns != ("pegel_nr", "timestamp"):
        raise _target_contract_error(
            spec,
            f"expected primary key (pegel_nr, timestamp), found {primary_key_columns}.",
        )


def run_history_workflow(
    *,
    spec: HistoricalSeriesSpec,
    engine_factory: EngineFactory,
    driver_factory: DriverFactory,
    archive_downloader: ArchiveDownloader,
    archive_processor: ArchiveProcessor,
    start_from_file_number: int | None = None,
    download: bool = False,
    station_numbers: Sequence[str] | None = None,
    station_files: Sequence[Path] | None = None,
    replace_station: bool = False,
    download_path: Path | None = None,
    target_preflight: TargetPreflight | None = None,
) -> None:
    """Run one series-specific historical archive download/import workflow."""
    active_download_path = download_path or spec.download_path
    selected_numbers = resolve_station_selection(station_numbers, station_files)
    ensure_download_path(active_download_path)
    engine = engine_factory()
    driver: webdriver.Chrome | None = None
    errors: list[str] = []

    try:
        if target_preflight is not None:
            target_preflight(engine)
        driver = driver_factory(download=download, download_path=active_download_path)
        mode = "DOWNLOAD AND PROCESS" if download else "PROCESS ONLY"
        print(f"Mode: {mode} ({spec.timeseries_name})")

        if not download:
            zip_files, selection_errors = _selected_process_only_archives(
                spec=spec,
                download_path=active_download_path,
                selected_numbers=selected_numbers,
            )
            errors.extend(selection_errors)
            if not zip_files and not selection_errors:
                errors.append(
                    f"no PegelOnline {spec.timeseries_name} ZIP archives found in "
                    f"{active_download_path}"
                )
            total_files = len(zip_files)
            start_index = resolve_start_index(total_files, start_from_file_number)
            print_start_info(start_from_file_number, start_index, total_files)

            for index, zip_file in enumerate(
                zip_files[start_index:], start=start_index
            ):
                progress = f"[{index + 1}/{total_files}]"
                print(f"{progress} Processing file: {zip_file}")
                process_start = time.perf_counter()
                success = archive_processor(
                    zip_file,
                    engine=engine,
                    download_path=active_download_path,
                    replace_station=replace_station,
                )
                duration = time.perf_counter() - process_start
                status = "done" if success else "with errors"
                print(f"{progress} File {status}: {zip_file} ({duration:.2f}s)")
                if not success:
                    errors.append(f"ZIP {zip_file}: import failed")
        else:
            if driver is None:
                raise RuntimeError("Selenium driver was not initialized.")
            station_payload = fetch_available_stations(spec)
            stations, unavailable_numbers, payload_errors = select_station_references(
                station_payload, selected_numbers, spec=spec
            )
            errors.extend(payload_errors)
            for number in unavailable_numbers:
                print(
                    f"  -> Skipping station {number}: official API reports no "
                    f"{spec.timeseries_name} time series."
                )

            total_files = len(stations)
            start_index = resolve_start_index(total_files, start_from_file_number)
            print_start_info(start_from_file_number, start_index, total_files)

            for index, station in enumerate(stations[start_index:], start=start_index):
                progress = f"[{index + 1}/{total_files}]"
                print(f"\n{progress} Downloading station: {station.number}")
                try:
                    saved_archive = archive_downloader(
                        driver,
                        station.number,
                        expected_uuid=station.uuid,
                        expected_unit=station.unit,
                        expected_equidistance=station.equidistance,
                        download_path=active_download_path,
                    )
                except ArchiveUnavailableError as exc:
                    print(f"  -> Skipping station {station.number}: {exc}")
                    continue
                except Exception as exc:
                    errors.append(
                        f"station {station.number}: Selenium workflow failed: "
                        f"{exc.__class__.__name__}: {exc}"
                    )
                    print(
                        f"  !!! Selenium workflow failed for {station.number}: "
                        f"{str(exc)[:80]}"
                    )
                    continue

                if saved_archive is None:
                    errors.append(
                        f"station {station.number}: fresh download failed or timed out"
                    )
                    print(
                        f"  !!! Fresh download failed or timed out for {station.number}"
                    )
                    continue

                saved_archive = Path(saved_archive)
                if saved_archive.parent.resolve() != active_download_path.resolve():
                    errors.append(
                        f"station {station.number}: downloader returned archive "
                        f"outside {active_download_path}: {saved_archive}"
                    )
                    continue
                zip_file = saved_archive.name

                print(f"{progress} Processing file: {zip_file}")
                process_start = time.perf_counter()
                success = archive_processor(
                    zip_file,
                    engine=engine,
                    expected_uuid=station.uuid,
                    expected_unit=station.unit,
                    expected_equidistance=station.equidistance,
                    download_path=active_download_path,
                    replace_station=replace_station,
                )
                duration = time.perf_counter() - process_start
                status = "done" if success else "with errors"
                print(f"{progress} File {status}: {zip_file} ({duration:.2f}s)")
                if not success:
                    errors.append(
                        f"station {station.number}, ZIP {zip_file}: import failed"
                    )

        print("\nFinalizing database...")
        raise_collected_errors(
            f"PegelOnline historical {spec.timeseries_name} archive import", errors
        )
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception as exc:
                print(f"  -> Browser cleanup failed: {exc}")
        print("\nProgram finished.")
