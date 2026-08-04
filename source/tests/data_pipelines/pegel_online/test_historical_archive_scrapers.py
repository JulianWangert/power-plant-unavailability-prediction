from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
import json
from pathlib import Path
import zipfile

import pandas as pd
import pytest
from sqlalchemy import Numeric, String
from sqlalchemy.dialects.postgresql import TIMESTAMP

from data_pipelines.pegel_online.web_scraper import discharge_webscraper
from data_pipelines.pegel_online.web_scraper import historical_archive
from data_pipelines.pegel_online.web_scraper import water_levels_webscraper


STATION_UUID = "915d76e1-3bf9-4e37-9a9a-4d144cd771cc"


def _write_archive(
    path: Path,
    *,
    station_number: str = "123",
    station_uuid: str = STATION_UUID,
    timeseries_name: str = "W",
    unit: str = "cm",
    equidistance: int = 15,
    include_json: bool = True,
    start: str = "2024-01-01T00:00:00+01:00",
    end: str = "2024-01-01T00:00:00+01:00",
    measurements: list[dict[str, object]] | None = None,
) -> None:
    metadata = "\n".join(
        [
            f"station_number={station_number}",
            f"station_uuid={station_uuid}",
            f"timeseries_name={timeseries_name}",
            f"timeseries_unit={unit}",
            f"timeseries_equidistance={equidistance}",
            f"start={start}",
            f"end={end}",
            "quality=unchecked",
        ]
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("zeitreiheninformation.txt", metadata)
        if include_json:
            archive.writestr(
                "measurements.json",
                json.dumps(
                    measurements
                    or [
                        {
                            "timestamp": "2024-01-01T00:00:00+01:00",
                            "value": 12.0,
                        }
                    ]
                ),
            )


def _assign_versioned_name(
    archive_path: Path,
    *,
    spec: historical_archive.HistoricalSeriesSpec,
    station_number: str = "123",
    end: str = "2024-01-01T00:00:00+01:00",
) -> Path:
    digest = historical_archive.archive_sha256(archive_path)
    target_path = archive_path.with_name(
        historical_archive.versioned_archive_filename(
            spec,
            station_number=station_number,
            end=pd.Timestamp(end),
            digest=digest,
        )
    )
    archive_path.replace(target_path)
    return target_path


def test_series_specs_have_disjoint_filesystem_and_database_contracts() -> None:
    water = water_levels_webscraper.WATER_LEVEL_SPEC
    discharge = discharge_webscraper.DISCHARGE_SPEC

    assert water.download_path != discharge.download_path
    assert water.download_path.name == "water_level"
    assert discharge.download_path.name == "discharge"
    assert water.target_relation == "pegel_online.water_level_history"
    assert discharge.target_relation == "pegel_online.discharge_history"
    assert water.database_grid_minutes == 15
    assert discharge.database_grid_minutes is None
    assert water.database_grid_late_tolerance_seconds == 1
    assert discharge.database_grid_late_tolerance_seconds == 0
    assert water.download_start_date == date(2015, 1, 1)
    assert water.download_end_date == date(2026, 2, 1)
    assert discharge.download_start_date == date(2015, 1, 1)
    assert discharge.download_end_date == date(2026, 2, 1)
    assert water.station_archive_glob("123") != discharge.station_archive_glob("123")


def test_series_spec_rejects_invalid_download_date_contracts() -> None:
    with pytest.raises(ValueError, match="must either both be configured"):
        replace(
            water_levels_webscraper.WATER_LEVEL_SPEC,
            download_end_date=None,
        )
    with pytest.raises(ValueError, match="earlier than or equal"):
        replace(
            water_levels_webscraper.WATER_LEVEL_SPEC,
            download_start_date=date(2026, 2, 2),
        )


@pytest.mark.parametrize("invalid_tolerance", [-1, True, 1.5])
def test_series_spec_rejects_invalid_grid_late_tolerance(
    invalid_tolerance: object,
) -> None:
    with pytest.raises(ValueError, match="non-negative integer"):
        replace(
            water_levels_webscraper.WATER_LEVEL_SPEC,
            database_grid_late_tolerance_seconds=invalid_tolerance,
        )

    with pytest.raises(ValueError, match="requires database_grid_minutes"):
        replace(
            discharge_webscraper.DISCHARGE_SPEC,
            database_grid_late_tolerance_seconds=1,
        )

    with pytest.raises(ValueError, match="shorter than one minute"):
        replace(
            water_levels_webscraper.WATER_LEVEL_SPEC,
            database_grid_late_tolerance_seconds=60,
        )


def test_parameter_forms_and_controls_are_selected_by_series_and_data_zrid() -> None:
    water_xpath = historical_archive.parameter_form_xpath(
        water_levels_webscraper.WATER_LEVEL_SPEC
    )
    discharge_xpath = historical_archive.parameter_form_xpath(
        discharge_webscraper.DISCHARGE_SPEC
    )

    assert "@value='WASSERSTAND ROHDATEN'" in water_xpath
    assert "starts-with(@value, 'ABFLUSS')" in discharge_xpath
    assert "@name='parameter'" in water_xpath
    assert "@name='parameter'" in discharge_xpath
    assert historical_archive.modal_link_selector("zr_123") == (
        "a.open-wiski-download-modal-link[data-zrid='zr_123']"
    )
    assert historical_archive.scoped_form_selector(
        "zr_123", "input[type='checkbox']"
    ) == ("form.wiski-download-form[data-zrid='zr_123'] input[type='checkbox']")


def test_explicit_download_date_range_uses_scoped_german_datepicker_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected_values: list[str] = []
    located_selectors: list[str] = []

    class DateInput:
        def __init__(self) -> None:
            self.value = ""

        def get_attribute(self, name: str) -> str | None:
            return self.value if name == "value" else None

    class Driver:
        def execute_script(
            self, script: str, date_input: DateInput, value: str
        ) -> None:
            assert "dispatchEvent(new Event('input'" in script
            assert "dispatchEvent(new Event('change'" in script
            date_input.value = value

    start_input = DateInput()
    end_input = DateInput()
    date_range = object()

    class Wait:
        def until(self, locator: tuple[str, str]) -> object:
            selector = locator[1]
            located_selectors.append(selector)
            if selector.endswith("select.wiski-download-form-daterange"):
                return date_range
            if selector.endswith("#wiski-download-datepicker-start-zr_123"):
                return start_input
            if selector.endswith("#wiski-download-datepicker-end-zr_123"):
                return end_input
            raise AssertionError(f"unexpected selector: {selector}")

    class FakeSelect:
        def __init__(self, element: object) -> None:
            assert element is date_range

        def select_by_value(self, value: str) -> None:
            selected_values.append(value)

        def select_by_visible_text(self, value: str) -> None:
            pytest.fail(f"explicit window must not select {value}")

    monkeypatch.setattr(
        historical_archive.EC,
        "presence_of_element_located",
        lambda locator: locator,
    )
    monkeypatch.setattr(historical_archive, "Select", FakeSelect)

    historical_archive.configure_download_date_range(
        Driver(),  # type: ignore[arg-type]
        Wait(),  # type: ignore[arg-type]
        "zr_123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )

    assert selected_values == ["datepicker"]
    assert start_input.value == "01.01.2015"
    assert end_input.value == "01.02.2026"
    assert all(
        selector.startswith("form.wiski-download-form[data-zrid='zr_123'] ")
        for selector in located_selectors
    )


def test_download_browser_uses_berlin_timezone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cdp_calls: list[tuple[str, dict[str, str]]] = []

    class Driver:
        def execute_cdp_cmd(self, command: str, parameters: dict[str, str]) -> None:
            cdp_calls.append((command, parameters))

        def quit(self) -> None:
            pytest.fail("valid timezone override must not close the browser")

    driver = Driver()

    def create_driver(*, options: object) -> Driver:
        _ = options
        return driver

    monkeypatch.setattr(
        historical_archive.webdriver,
        "Chrome",
        create_driver,
    )

    configured = historical_archive.setup_driver(
        download=True,
        download_path=tmp_path,
    )

    assert configured is driver
    assert cdp_calls == [
        (
            "Emulation.setTimezoneOverride",
            {"timezoneId": "Europe/Berlin"},
        )
    ]


@pytest.mark.parametrize(
    ("unit", "equidistance"), [("cm", 15), ("m+NN", 1), ("m+PNP", 15)]
)
def test_water_archive_accepts_api_matched_source_unit_and_equidistance(
    tmp_path: Path, unit: str, equidistance: int
) -> None:
    archive_path = tmp_path / "pegel_123.zip"
    _write_archive(archive_path, unit=unit, equidistance=equidistance)

    validated = historical_archive.validate_archive(
        archive_path,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        expected_station_number="123",
        expected_uuid=STATION_UUID,
        expected_unit=unit,
        expected_equidistance=equidistance,
    )

    assert validated.unit == unit
    assert validated.equidistance == equidistance


def test_water_database_projection_snaps_at_most_one_second_backward() -> None:
    timestamps = pd.DatetimeIndex(
        [
            pd.Timestamp("2024-01-01T00:00:00+01:00").tz_convert("UTC"),
            pd.Timestamp("2024-01-01T00:14:59+01:00").tz_convert("UTC"),
            pd.Timestamp("2024-01-01T00:15:00+01:00").tz_convert("UTC"),
            pd.Timestamp("2024-01-01T00:30:00.500000+01:00").tz_convert("UTC"),
            pd.Timestamp("2024-01-01T00:45:01+01:00").tz_convert("UTC"),
            pd.Timestamp("2024-01-01T01:00:01.000001+01:00").tz_convert("UTC"),
            pd.Timestamp("2024-10-27T02:00:01+02:00").tz_convert("UTC"),
            pd.Timestamp("2024-10-27T02:00:01+01:00").tz_convert("UTC"),
        ]
    )
    dataframe = pd.DataFrame({"timestamp": timestamps, "value": range(len(timestamps))})

    projected = historical_archive.project_frame_to_database_grid(
        dataframe,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )

    assert projected["timestamp"].tolist() == [
        timestamps[0],
        timestamps[2],
        timestamps[3].floor("15min"),
        timestamps[4].floor("15min"),
        timestamps[6].floor("15min"),
        timestamps[7].floor("15min"),
    ]
    assert projected["timestamp"].is_unique


def test_water_database_projection_rejects_timestamp_collisions() -> None:
    dataframe = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                ["2024-01-01T00:00:00Z", "2024-01-01T00:00:01Z"],
                utc=True,
            ),
            "value": [1.0, 2.0],
        }
    )

    with pytest.raises(
        historical_archive.ArchiveValidationError, match="multiple source"
    ):
        historical_archive.project_frame_to_database_grid(
            dataframe,
            spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        )


def test_water_database_projection_normalizes_timezone_before_dst_floor() -> None:
    local_timestamps = pd.Series(
        pd.to_datetime(
            ["2024-10-27T00:00:01Z", "2024-10-27T01:00:01Z"], utc=True
        ).tz_convert("Europe/Berlin")
    )
    dataframe = pd.DataFrame({"timestamp": local_timestamps, "value": [1.0, 2.0]})

    projected = historical_archive.project_frame_to_database_grid(
        dataframe,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )

    assert projected["timestamp"].tolist() == [
        pd.Timestamp("2024-10-27T00:00:00Z"),
        pd.Timestamp("2024-10-27T01:00:00Z"),
    ]


def test_discharge_database_projection_preserves_native_seconds() -> None:
    dataframe = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                ["2024-01-01T00:00:01Z", "2024-01-01T00:05:01Z"],
                utc=True,
            ),
            "value": [1.0, 2.0],
        }
    )

    projected = historical_archive.project_frame_to_database_grid(
        dataframe,
        spec=discharge_webscraper.DISCHARGE_SPEC,
    )

    pd.testing.assert_frame_equal(projected, dataframe)


@pytest.mark.parametrize(
    ("source_minutes", "expected_minutes"),
    [
        (1, [0, 15, 30, 45]),
        (5, [0, 15, 30, 45]),
        (10, [0, 30]),
        (15, [0, 15, 30, 45]),
    ],
)
def test_water_database_projection_is_timestamp_based_across_source_cadences(
    source_minutes: int, expected_minutes: list[int]
) -> None:
    timestamps = pd.date_range(
        "2024-01-01T00:00:01Z",
        periods=60 // source_minutes,
        freq=f"{source_minutes}min",
    )
    dataframe = pd.DataFrame({"timestamp": timestamps, "value": range(len(timestamps))})

    projected = historical_archive.project_frame_to_database_grid(
        dataframe,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )

    assert projected["timestamp"].dt.minute.tolist() == expected_minutes


def test_fresh_download_window_is_inclusive_in_berlin_local_time() -> None:
    validated = historical_archive.ValidatedArchive(
        station_number="123",
        station_uuid=STATION_UUID,
        unit="cm",
        equidistance=15,
        start=pd.Timestamp("2015-01-01T00:00:00+01:00").tz_convert("UTC"),
        end=pd.Timestamp("2026-02-01T23:59:59+01:00").tz_convert("UTC"),
        json_member="measurements.json",
    )

    historical_archive.validate_archive_download_window(
        validated,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )
    assert historical_archive.download_window_utc_bounds(
        water_levels_webscraper.WATER_LEVEL_SPEC
    ) == (
        pd.Timestamp("2015-01-01T00:00:00+01:00").tz_convert("UTC"),
        pd.Timestamp("2026-02-02T00:00:00+01:00").tz_convert("UTC"),
    )


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (
            "2014-12-31T23:59:59+01:00",
            "2026-02-01T23:45:00+01:00",
        ),
        (
            "2015-01-01T00:00:00+01:00",
            "2026-02-02T00:00:00+01:00",
        ),
    ],
)
def test_fresh_download_window_rejects_timestamps_outside_requested_dates(
    start: str, end: str
) -> None:
    validated = historical_archive.ValidatedArchive(
        station_number="123",
        station_uuid=STATION_UUID,
        unit="cm",
        equidistance=15,
        start=pd.Timestamp(start).tz_convert("UTC"),
        end=pd.Timestamp(end).tz_convert("UTC"),
        json_member="measurements.json",
    )

    with pytest.raises(
        historical_archive.ArchiveValidationError,
        match="escapes the requested inclusive local-date window",
    ):
        historical_archive.validate_archive_download_window(
            validated,
            spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        )


@pytest.mark.parametrize(
    ("archive_kwargs", "expected_kwargs", "message"),
    [
        ({"station_number": "999"}, {}, "station_number mismatch"),
        (
            {},
            {"expected_uuid": "1f27d888-7463-4a05-a424-7f07d3f083da"},
            "station_uuid mismatch",
        ),
        ({"timeseries_name": "Q", "unit": "m³/s"}, {}, "timeseries_name mismatch"),
        ({"unit": "m³/s"}, {}, "timeseries_unit mismatch"),
        (
            {},
            {"expected_unit": "m+NN"},
            "official station payload",
        ),
        (
            {"equidistance": 1},
            {"expected_equidistance": 15},
            "timeseries_equidistance mismatch",
        ),
        ({"include_json": False}, {}, "exactly one JSON"),
    ],
)
def test_archive_identity_parameter_unit_and_payload_mismatches_fail_closed(
    tmp_path: Path,
    archive_kwargs: dict[str, object],
    expected_kwargs: dict[str, object],
    message: str,
) -> None:
    archive_path = tmp_path / "pegel_123.zip"
    _write_archive(archive_path, **archive_kwargs)

    with pytest.raises(historical_archive.ArchiveValidationError, match=message):
        historical_archive.validate_archive(
            archive_path,
            spec=water_levels_webscraper.WATER_LEVEL_SPEC,
            expected_station_number="123",
            **expected_kwargs,
        )


def test_rejected_download_preserves_existing_valid_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    incoming_path = tmp_path / ".incoming"
    incoming_path.mkdir()
    unversioned_target = tmp_path / "existing.zip"
    _write_archive(unversioned_target)
    target_path = _assign_versioned_name(
        unversioned_target,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )
    original_bytes = target_path.read_bytes()
    _write_archive(
        incoming_path / "download.zip",
        station_number="999",
        timeseries_name="Q",
        unit="m³/s",
    )
    monkeypatch.setattr(historical_archive.time, "sleep", lambda _seconds: None)

    assert not historical_archive.wait_for_and_replace(
        "123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        previous_files={},
        timeout=1,
        download_path=tmp_path,
    )
    assert target_path.read_bytes() == original_bytes


def test_fresh_download_outside_configured_dates_is_not_persisted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    incoming_path = tmp_path / ".incoming"
    incoming_path.mkdir()
    _write_archive(
        incoming_path / "download.zip",
        start="2014-12-31T23:45:00+01:00",
        end="2015-01-01T00:00:00+01:00",
        measurements=[
            {"timestamp": "2014-12-31T23:45:00+01:00", "value": 1.0},
            {"timestamp": "2015-01-01T00:00:00+01:00", "value": 2.0},
        ],
    )
    monkeypatch.setattr(historical_archive.time, "sleep", lambda _seconds: None)

    assert (
        historical_archive.wait_for_and_replace(
            "123",
            spec=water_levels_webscraper.WATER_LEVEL_SPEC,
            previous_files={},
            timeout=1,
            download_path=tmp_path,
        )
        is None
    )
    assert list(tmp_path.glob("pegel_123_*_*.zip")) == []
    assert list(incoming_path.iterdir()) == []


@pytest.mark.parametrize("bad_value", ["not-numeric", float("inf"), True])
def test_invalid_json_download_preserves_existing_valid_archive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bad_value: object,
) -> None:
    incoming_path = tmp_path / ".incoming"
    incoming_path.mkdir()
    unversioned_target = tmp_path / "existing.zip"
    _write_archive(unversioned_target)
    target_path = _assign_versioned_name(
        unversioned_target,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )
    original_bytes = target_path.read_bytes()
    _write_archive(
        incoming_path / "download.zip",
        measurements=[
            {
                "timestamp": "2024-01-01T00:00:00+01:00",
                "value": bad_value,
            }
        ],
    )
    monkeypatch.setattr(historical_archive.time, "sleep", lambda _seconds: None)

    assert not historical_archive.wait_for_and_replace(
        "123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        previous_files={},
        timeout=1,
        download_path=tmp_path,
    )
    assert target_path.read_bytes() == original_bytes


def test_valid_download_is_versioned_without_overwriting_prior_raw_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    incoming_path = tmp_path / ".incoming"
    incoming_path.mkdir()
    previous_unversioned = tmp_path / "existing.zip"
    _write_archive(
        previous_unversioned,
        measurements=[{"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0}],
    )
    previous_path = _assign_versioned_name(
        previous_unversioned,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )
    previous_bytes = previous_path.read_bytes()
    _write_archive(
        incoming_path / "download.zip",
        end="2024-01-01T00:15:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:00:00+01:00", "value": 2.0},
            {"timestamp": "2024-01-01T00:15:00+01:00", "value": 3.0},
        ],
    )
    monkeypatch.setattr(historical_archive.time, "sleep", lambda _seconds: None)

    saved_path = historical_archive.wait_for_and_replace(
        "123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        previous_files={},
        timeout=1,
        download_path=tmp_path,
    )

    assert saved_path is not None
    assert saved_path != previous_path
    assert previous_path.read_bytes() == previous_bytes
    assert len(list(tmp_path.glob("pegel_123_*_*.zip"))) == 2


def test_same_end_differing_download_is_retained_but_not_importable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    incoming_path = tmp_path / ".incoming"
    incoming_path.mkdir()
    existing_unversioned = tmp_path / "existing.zip"
    _write_archive(
        existing_unversioned,
        measurements=[{"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0}],
    )
    existing_path = _assign_versioned_name(
        existing_unversioned,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )
    existing_bytes = existing_path.read_bytes()
    _write_archive(
        incoming_path / "download.zip",
        measurements=[{"timestamp": "2024-01-01T00:00:00+01:00", "value": 2.0}],
    )
    monkeypatch.setattr(historical_archive.time, "sleep", lambda _seconds: None)

    saved_path = historical_archive.wait_for_and_replace(
        "123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        previous_files={},
        timeout=1,
        download_path=tmp_path,
    )

    assert saved_path is None
    assert existing_path.read_bytes() == existing_bytes
    assert len(list(tmp_path.glob("pegel_123_*_*.zip"))) == 2


def test_identical_download_reuses_existing_immutable_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    incoming_path = tmp_path / ".incoming"
    incoming_path.mkdir()
    first_download = incoming_path / "download.zip"
    _write_archive(first_download)
    monkeypatch.setattr(historical_archive.time, "sleep", lambda _seconds: None)

    first_saved = historical_archive.wait_for_and_replace(
        "123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        previous_files={},
        timeout=1,
        download_path=tmp_path,
    )
    assert first_saved is not None
    (incoming_path / "same.zip").write_bytes(first_saved.read_bytes())

    second_saved = historical_archive.wait_for_and_replace(
        "123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        previous_files={},
        timeout=1,
        download_path=tmp_path,
    )

    assert second_saved == first_saved
    assert len(list(tmp_path.glob("pegel_123_*_*.zip"))) == 1


def test_fresh_water_download_accepts_mixed_one_second_jitter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    incoming_path = tmp_path / ".incoming"
    incoming_path.mkdir()
    downloaded_path = incoming_path / "download.zip"
    _write_archive(
        downloaded_path,
        equidistance=1,
        start="2024-01-01T00:14:00+01:00",
        end="2024-01-01T00:16:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:14:00+01:00", "value": 1.0},
            {"timestamp": "2024-01-01T00:15:01+01:00", "value": 2.0},
            {"timestamp": "2024-01-01T00:16:00+01:00", "value": 3.0},
        ],
    )
    raw_download = downloaded_path.read_bytes()
    monkeypatch.setattr(historical_archive.time, "sleep", lambda _seconds: None)

    saved_path = historical_archive.wait_for_and_replace(
        "123",
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        previous_files={},
        expected_equidistance=1,
        timeout=1,
        download_path=tmp_path,
    )

    assert saved_path is not None
    assert saved_path.read_bytes() == raw_download


def test_payload_interval_allows_real_gaps_only_on_equidistance_grid(
    tmp_path: Path,
) -> None:
    valid_path = tmp_path / "pegel_123.zip"
    _write_archive(
        valid_path,
        start="2024-01-01T00:00:00+01:00",
        end="2024-01-01T01:00:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0},
            {"timestamp": "2024-01-01T00:30:00+01:00", "value": 2.0},
            {"timestamp": "2024-01-01T01:00:00+01:00", "value": 3.0},
        ],
    )
    validated = historical_archive.validate_archive(
        valid_path,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        expected_station_number="123",
    )

    assert len(historical_archive._read_archive_frame(valid_path, validated)) == 3

    misaligned_path = tmp_path / "pegel_456.zip"
    _write_archive(
        misaligned_path,
        station_number="456",
        start="2024-01-01T00:00:00+01:00",
        end="2024-01-01T01:00:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0},
            {"timestamp": "2024-01-01T00:20:00+01:00", "value": 2.0},
            {"timestamp": "2024-01-01T01:00:00+01:00", "value": 3.0},
        ],
    )
    misaligned = historical_archive.validate_archive(
        misaligned_path,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        expected_station_number="456",
    )

    with pytest.raises(
        historical_archive.ArchiveValidationError,
        match="positive integer multiples",
    ):
        historical_archive._read_archive_frame(misaligned_path, misaligned)


def test_payload_cadence_rejects_jitter_above_one_second(
    tmp_path: Path,
) -> None:
    archive_path = tmp_path / "pegel_123.zip"
    _write_archive(
        archive_path,
        start="2024-01-01T00:00:00+01:00",
        end="2024-01-01T00:30:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0},
            {
                "timestamp": "2024-01-01T00:15:01.000001+01:00",
                "value": 2.0,
            },
            {"timestamp": "2024-01-01T00:30:00+01:00", "value": 3.0},
        ],
    )
    validated = historical_archive.validate_archive(
        archive_path,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        expected_station_number="123",
    )

    with pytest.raises(
        historical_archive.ArchiveValidationError,
        match="positive integer multiples",
    ):
        historical_archive._read_archive_frame(
            archive_path,
            validated,
            late_tolerance_seconds=1,
        )


def test_archive_requires_one_json_and_complete_stable_metadata(
    tmp_path: Path,
) -> None:
    multiple_json_path = tmp_path / "multiple_json.zip"
    _write_archive(multiple_json_path)
    with zipfile.ZipFile(multiple_json_path, "a") as archive:
        archive.writestr("second.json", "[]")

    with pytest.raises(
        historical_archive.ArchiveValidationError,
        match="exactly one JSON",
    ):
        historical_archive.validate_archive(
            multiple_json_path,
            spec=water_levels_webscraper.WATER_LEVEL_SPEC,
            expected_station_number="123",
        )

    incomplete_path = tmp_path / "incomplete_metadata.zip"
    with zipfile.ZipFile(incomplete_path, "w") as archive:
        archive.writestr(
            "zeitreiheninformation.txt",
            "\n".join(
                [
                    "station_number=123",
                    f"station_uuid={STATION_UUID}",
                    "timeseries_name=W",
                    "timeseries_unit=cm",
                    "timeseries_equidistance=15",
                ]
            ),
        )
        archive.writestr("measurements.json", "[]")

    with pytest.raises(
        historical_archive.ArchiveValidationError,
        match="missing required keys.*end.*quality.*start",
    ):
        historical_archive.validate_archive(
            incomplete_path,
            spec=water_levels_webscraper.WATER_LEVEL_SPEC,
            expected_station_number="123",
        )


def test_station_selection_is_validated_and_deduplicated_in_input_order(
    tmp_path: Path,
) -> None:
    station_file = tmp_path / "stations.txt"
    station_file.write_text("200\n300\n100\n", encoding="utf-8")

    selected = historical_archive.resolve_station_selection(
        ["100", "200", "100"], [station_file]
    )

    assert selected == ("100", "200", "300")
    with pytest.raises(ValueError, match="station number"):
        historical_archive.resolve_station_selection(["12A"], [])


def test_process_only_selects_latest_complete_immutable_station_version(
    tmp_path: Path,
) -> None:
    older_unversioned = tmp_path / "older.zip"
    _write_archive(
        older_unversioned,
        end="2024-01-01T00:15:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0},
            {"timestamp": "2024-01-01T00:15:00+01:00", "value": 2.0},
        ],
    )
    _assign_versioned_name(
        older_unversioned,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        end="2024-01-01T00:15:00+01:00",
    )
    latest_unversioned = tmp_path / "latest.zip"
    _write_archive(
        latest_unversioned,
        end="2024-01-01T00:30:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0},
            {"timestamp": "2024-01-01T00:30:00+01:00", "value": 3.0},
        ],
    )
    latest_path = _assign_versioned_name(
        latest_unversioned,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        end="2024-01-01T00:30:00+01:00",
    )

    selected, errors = historical_archive._selected_process_only_archives(
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        download_path=tmp_path,
        selected_numbers=["123"],
    )

    assert selected == [latest_path.name]
    assert errors == []


def test_process_only_ignores_legacy_archive_outside_active_download_window(
    tmp_path: Path,
) -> None:
    bounded_unversioned = tmp_path / "bounded.zip"
    bounded_end = "2026-02-01T23:45:00+01:00"
    _write_archive(
        bounded_unversioned,
        start="2015-01-01T00:00:00+01:00",
        end=bounded_end,
    )
    bounded_path = _assign_versioned_name(
        bounded_unversioned,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        end=bounded_end,
    )
    legacy_unversioned = tmp_path / "legacy_full_history.zip"
    legacy_end = "2026-07-20T16:15:00+02:00"
    _write_archive(
        legacy_unversioned,
        start="2000-01-01T01:00:00+01:00",
        end=legacy_end,
    )
    legacy_path = _assign_versioned_name(
        legacy_unversioned,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        end=legacy_end,
    )

    selected, errors = historical_archive._selected_process_only_archives(
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        download_path=tmp_path,
        selected_numbers=["123"],
    )

    assert selected == [bounded_path.name]
    assert legacy_path.name not in selected
    assert errors == []


def test_process_only_never_falls_back_from_invalid_newest_archive(
    tmp_path: Path,
) -> None:
    older_unversioned = tmp_path / "older.zip"
    _write_archive(older_unversioned)
    older_path = _assign_versioned_name(
        older_unversioned,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
    )
    newest_unversioned = tmp_path / "newest.zip"
    _write_archive(
        newest_unversioned,
        end="2024-01-01T00:15:00+01:00",
        measurements=[{"timestamp": "2024-01-01T00:00:00+01:00", "value": 2.0}],
    )
    newest_path = _assign_versioned_name(
        newest_unversioned,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        end="2024-01-01T00:15:00+01:00",
    )

    selected, errors = historical_archive._selected_process_only_archives(
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        download_path=tmp_path,
        selected_numbers=["123"],
    )

    assert selected == [newest_path.name]
    assert older_path.name not in selected
    assert errors == []

    class Engine:
        @contextmanager
        def begin(self) -> Iterator[None]:
            pytest.fail("invalid newest archive must fail before a transaction")
            yield

    assert not water_levels_webscraper.process_single_zip_to_db(
        newest_path.name,
        engine=Engine(),
        download_path=tmp_path,
        replace_station=True,
    )


def test_process_only_rejects_same_end_with_differing_content(
    tmp_path: Path,
) -> None:
    for index, value in enumerate((1.0, 2.0), start=1):
        unversioned_path = tmp_path / f"download_{index}.zip"
        _write_archive(
            unversioned_path,
            measurements=[
                {
                    "timestamp": "2024-01-01T00:00:00+01:00",
                    "value": value,
                }
            ],
        )
        _assign_versioned_name(
            unversioned_path,
            spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        )

    selected, errors = historical_archive._selected_process_only_archives(
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        download_path=tmp_path,
        selected_numbers=["123"],
    )

    assert selected == []
    assert len(errors) == 1
    assert "ambiguous archives with the same metadata end" in errors[0]


@pytest.mark.parametrize("module", [water_levels_webscraper, discharge_webscraper])
def test_both_clis_expose_targeted_selection_and_explicit_replacement(
    module: object, tmp_path: Path
) -> None:
    station_file = tmp_path / "stations.txt"
    station_file.write_text("123\n", encoding="utf-8")

    args = module.parse_args(  # type: ignore[attr-defined]
        [
            "--download",
            "--station-number",
            "456",
            "--station-file",
            str(station_file),
            "--replace-station",
        ]
    )

    assert args.download is True
    assert args.station_number == ["456"]
    assert args.station_file == [station_file]
    assert args.replace_station is True


def test_station_api_filter_and_matching_timeseries_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> list[dict[str, object]]:
            return []

    def fake_get(url: str, *, params: dict[str, str], timeout: int) -> Response:
        calls.append({"url": url, "params": params, "timeout": timeout})
        return Response()

    monkeypatch.setattr(historical_archive.requests, "get", fake_get)

    assert (
        historical_archive.fetch_available_stations(discharge_webscraper.DISCHARGE_SPEC)
        == []
    )
    assert calls[0]["params"] == {
        "timeseries": "Q",
        "includeTimeseries": "true",
    }

    payload = [
        {
            "number": "123",
            "uuid": STATION_UUID,
            "timeseries": [
                {"shortname": "W", "unit": "cm", "equidistance": 15},
                {"shortname": "Q", "unit": "m³/s", "equidistance": 15},
            ],
        }
    ]
    stations, unavailable, errors = historical_archive.select_station_references(
        payload, ["123", "999"], spec=discharge_webscraper.DISCHARGE_SPEC
    )

    assert stations == [
        historical_archive.StationReference("123", STATION_UUID, "m³/s", 15)
    ]
    assert unavailable == ["999"]
    assert errors == []


def test_missing_long_run_form_is_an_availability_skip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = [
        {
            "number": "123",
            "uuid": STATION_UUID,
            "timeseries": [{"shortname": "Q", "unit": "m³/s", "equidistance": 15}],
        }
    ]
    monkeypatch.setattr(
        historical_archive, "fetch_available_stations", lambda _spec: payload
    )

    class Connection:
        def execute(self, _statement: object) -> None:
            return None

    class Engine:
        @contextmanager
        def begin(self) -> Iterator[Connection]:
            yield Connection()

    class Driver:
        def __init__(self) -> None:
            self.quit_called = False

        def quit(self) -> None:
            self.quit_called = True

    driver = Driver()

    def unavailable(*_args: object, **_kwargs: object) -> bool:
        raise historical_archive.ArchiveUnavailableError("no long-run Q form")

    historical_archive.run_history_workflow(
        spec=discharge_webscraper.DISCHARGE_SPEC,
        engine_factory=Engine,
        driver_factory=lambda **_kwargs: driver,
        archive_downloader=unavailable,
        archive_processor=lambda *_args, **_kwargs: pytest.fail(
            "unavailable archive must not be imported"
        ),
        download=True,
        station_numbers=["123"],
        download_path=tmp_path,
    )

    assert driver.quit_called


def test_discharge_target_preflight_fails_before_browser_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(discharge_webscraper, "DOWNLOAD_PATH", tmp_path)
    monkeypatch.setattr(discharge_webscraper, "get_target_engine", lambda: object())

    def missing_target(_engine: object, _spec: object) -> None:
        raise RuntimeError(
            "Run src/data_pipelines/postgres/source_preparation/"
            "provision_pegel_discharge_history.sql first."
        )

    monkeypatch.setattr(
        historical_archive, "validate_history_target_contract", missing_target
    )
    monkeypatch.setattr(
        discharge_webscraper,
        "setup_driver",
        lambda **_kwargs: pytest.fail(
            "target preflight must fail before browser construction"
        ),
    )

    with pytest.raises(RuntimeError, match="provision_pegel_discharge_history.sql"):
        discharge_webscraper.main(download=True)


def test_water_target_error_names_canonical_bootstrap() -> None:
    error = historical_archive._target_contract_error(
        water_levels_webscraper.WATER_LEVEL_SPEC,
        "relation is missing.",
    )

    assert "bootstrap_pegel_water_level_history.sql" in str(error)


@pytest.mark.parametrize("defect", ["timestamp_precision", "numeric_typmod"])
def test_water_target_rejects_type_modifiers(
    defect: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    timestamp_type = TIMESTAMP(timezone=True)
    value_type = Numeric()
    if defect == "timestamp_precision":
        timestamp_type = TIMESTAMP(timezone=True, precision=0)
    else:
        value_type = Numeric(10, 2)

    class IncompatibleInspector:
        def has_table(self, _name: str, *, schema: str | None = None) -> bool:
            _ = schema
            return True

        def get_columns(
            self,
            _name: str,
            *,
            schema: str | None = None,
        ) -> list[dict[str, object]]:
            _ = schema
            return [
                {
                    "name": "timestamp",
                    "type": timestamp_type,
                    "nullable": False,
                },
                {
                    "name": "pegel_nr",
                    "type": String(50),
                    "nullable": False,
                },
                {"name": "value", "type": value_type, "nullable": True},
            ]

        def get_pk_constraint(
            self,
            _name: str,
            *,
            schema: str | None = None,
        ) -> dict[str, object]:
            _ = schema
            return {"constrained_columns": ["pegel_nr", "timestamp"]}

    monkeypatch.setattr(
        historical_archive,
        "inspect",
        lambda _engine: IncompatibleInspector(),
    )

    with pytest.raises(
        RuntimeError,
        match="bootstrap_pegel_water_level_history.sql",
    ):
        historical_archive.validate_history_target_contract(
            object(),
            water_levels_webscraper.WATER_LEVEL_SPEC,
        )


def test_discharge_replacement_deletes_and_writes_only_q_target_transactionally(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unversioned_path = tmp_path / "download.zip"
    _write_archive(
        unversioned_path,
        timeseries_name="Q",
        unit="m³/s",
        equidistance=5,
        end="2024-01-01T00:15:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0},
            {"timestamp": "2024-01-01T00:05:00+01:00", "value": 2.0},
            {"timestamp": "2024-01-01T00:10:00+01:00", "value": 3.0},
            {"timestamp": "2024-01-01T00:15:00+01:00", "value": 4.0},
        ],
    )
    archive_path = _assign_versioned_name(
        unversioned_path,
        spec=discharge_webscraper.DISCHARGE_SPEC,
        end="2024-01-01T00:15:00+01:00",
    )
    statements: list[tuple[str, dict[str, str] | None]] = []
    writes: list[tuple[str, object, pd.DataFrame]] = []

    class Connection:
        def execute(
            self, statement: object, parameters: dict[str, str] | None = None
        ) -> None:
            statements.append((str(statement), parameters))

    connection = Connection()

    class Engine:
        @contextmanager
        def begin(self) -> Iterator[Connection]:
            yield connection

    def capture_write(
        dataframe: pd.DataFrame,
        relation: str,
        active_connection: object,
        **_kwargs: object,
    ) -> int:
        writes.append((relation, active_connection, dataframe.copy()))
        return len(dataframe)

    monkeypatch.setattr(
        historical_archive,
        "dataframe_to_sql_on_conflict_do_update",
        capture_write,
    )
    monkeypatch.setattr(historical_archive, "DATABASE_WRITE_CHUNK_ROWS", 1)

    assert discharge_webscraper.process_single_zip_to_db(
        archive_path.name,
        engine=Engine(),
        download_path=tmp_path,
        expected_uuid=STATION_UUID,
        expected_unit="m³/s",
        expected_equidistance=5,
        replace_station=True,
    )
    assert len(statements) == 1
    assert 'DELETE FROM "pegel_online"."discharge_history"' in statements[0][0]
    assert "water_level_history" not in statements[0][0]
    assert statements[0][1] == {"nr": "123"}
    assert len(writes) == 4
    assert all(write[0] == "pegel_online.discharge_history" for write in writes)
    assert all(write[1] is connection for write in writes)
    assert [
        station_number
        for _relation, _connection, frame in writes
        for station_number in frame["pegel_nr"].tolist()
    ] == ["123", "123", "123", "123"]


def test_water_replacement_accepts_mixed_one_second_jitter_and_preserves_raw(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unversioned_path = tmp_path / "download.zip"
    _write_archive(
        unversioned_path,
        equidistance=1,
        start="2024-01-01T00:14:00+01:00",
        end="2024-01-01T00:16:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:14:00+01:00", "value": 1.0},
            {"timestamp": "2024-01-01T00:15:01+01:00", "value": 2.0},
            {"timestamp": "2024-01-01T00:16:00+01:00", "value": 3.0},
        ],
    )
    archive_path = _assign_versioned_name(
        unversioned_path,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        end="2024-01-01T00:16:00+01:00",
    )
    original_archive = archive_path.read_bytes()
    statements: list[tuple[str, dict[str, str] | None]] = []
    writes: list[pd.DataFrame] = []

    class Connection:
        def execute(
            self, statement: object, parameters: dict[str, str] | None = None
        ) -> None:
            statements.append((str(statement), parameters))

    connection = Connection()

    class Engine:
        @contextmanager
        def begin(self) -> Iterator[Connection]:
            yield connection

    def capture_write(
        dataframe: pd.DataFrame,
        relation: str,
        active_connection: object,
        **_kwargs: object,
    ) -> int:
        assert relation == "pegel_online.water_level_history"
        assert active_connection is connection
        writes.append(dataframe.copy())
        return len(dataframe)

    monkeypatch.setattr(
        historical_archive,
        "dataframe_to_sql_on_conflict_do_update",
        capture_write,
    )

    assert water_levels_webscraper.process_single_zip_to_db(
        archive_path.name,
        engine=Engine(),
        download_path=tmp_path,
        expected_uuid=STATION_UUID,
        expected_unit="cm",
        expected_equidistance=1,
        replace_station=True,
    )

    assert len(statements) == 1
    assert 'DELETE FROM "pegel_online"."water_level_history"' in statements[0][0]
    assert statements[0][1] == {"nr": "123"}
    assert len(writes) == 1
    assert writes[0]["timestamp"].tolist() == [
        pd.Timestamp("2024-01-01T00:15:00+01:00").tz_convert("UTC")
    ]
    assert writes[0]["value"].tolist() == [2.0]
    assert archive_path.read_bytes() == original_archive
    with zipfile.ZipFile(archive_path) as archive:
        payload = json.loads(archive.read("measurements.json"))
    assert len(payload) == 3


def test_empty_water_projection_fails_before_database_transaction(
    tmp_path: Path,
) -> None:
    unversioned_path = tmp_path / "download.zip"
    _write_archive(
        unversioned_path,
        equidistance=15,
        start="2024-01-01T00:07:00+01:00",
        end="2024-01-01T00:22:00+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:07:00+01:00", "value": 1.0},
            {"timestamp": "2024-01-01T00:22:00+01:00", "value": 2.0},
        ],
    )
    archive_path = _assign_versioned_name(
        unversioned_path,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        end="2024-01-01T00:22:00+01:00",
    )

    class Engine:
        @contextmanager
        def begin(self) -> Iterator[None]:
            pytest.fail("empty database projection must fail before a transaction")
            yield

    assert not water_levels_webscraper.process_single_zip_to_db(
        archive_path.name,
        engine=Engine(),
        download_path=tmp_path,
        expected_equidistance=15,
        replace_station=True,
    )


def test_water_late_tolerance_collision_fails_before_database_transaction(
    tmp_path: Path,
) -> None:
    unversioned_path = tmp_path / "download.zip"
    _write_archive(
        unversioned_path,
        equidistance=15,
        start="2024-01-01T00:00:00+01:00",
        end="2024-01-01T00:00:01+01:00",
        measurements=[
            {"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0},
            {"timestamp": "2024-01-01T00:00:01+01:00", "value": 2.0},
        ],
    )
    archive_path = _assign_versioned_name(
        unversioned_path,
        spec=water_levels_webscraper.WATER_LEVEL_SPEC,
        end="2024-01-01T00:00:01+01:00",
    )

    class Engine:
        @contextmanager
        def begin(self) -> Iterator[None]:
            pytest.fail("timestamp collision must fail before a transaction")
            yield

    assert not water_levels_webscraper.process_single_zip_to_db(
        archive_path.name,
        engine=Engine(),
        download_path=tmp_path,
        expected_equidistance=15,
        replace_station=True,
    )


def test_replacement_validation_failure_never_opens_database_transaction(
    tmp_path: Path,
) -> None:
    unversioned_path = tmp_path / "download.zip"
    _write_archive(
        unversioned_path,
        station_number="999",
        timeseries_name="Q",
        unit="m³/s",
    )
    archive_path = _assign_versioned_name(
        unversioned_path,
        spec=discharge_webscraper.DISCHARGE_SPEC,
        station_number="123",
    )

    class Engine:
        @contextmanager
        def begin(self) -> Iterator[None]:
            pytest.fail("invalid archive must fail before database replacement")
            yield

    assert not discharge_webscraper.process_single_zip_to_db(
        archive_path.name,
        engine=Engine(),
        download_path=tmp_path,
        replace_station=True,
    )


def test_partial_payload_cannot_trigger_station_replacement(
    tmp_path: Path,
) -> None:
    unversioned_path = tmp_path / "download.zip"
    _write_archive(
        unversioned_path,
        timeseries_name="Q",
        unit="m³/s",
        start="2024-01-01T00:00:00+01:00",
        end="2024-01-01T01:00:00+01:00",
        measurements=[{"timestamp": "2024-01-01T00:00:00+01:00", "value": 1.0}],
    )
    archive_path = _assign_versioned_name(
        unversioned_path,
        spec=discharge_webscraper.DISCHARGE_SPEC,
        end="2024-01-01T01:00:00+01:00",
    )

    class Engine:
        @contextmanager
        def begin(self) -> Iterator[None]:
            pytest.fail("partial archive must fail before station DELETE")
            yield

    assert not discharge_webscraper.process_single_zip_to_db(
        archive_path.name,
        engine=Engine(),
        download_path=tmp_path,
        replace_station=True,
    )


def test_repository_sql_provisions_only_the_discharge_history_contract() -> None:
    repository_root = next(
        parent
        for parent in Path(__file__).resolve().parents
        if (parent / "pyproject.toml").is_file()
    )
    sql_path = (
        repository_root
        / "src"
        / "data_pipelines"
        / "postgres"
        / "source_preparation"
        / "provision_pegel_discharge_history.sql"
    )
    sql_text = sql_path.read_text(encoding="utf-8")

    assert "CREATE TABLE IF NOT EXISTS pegel_online.discharge_history" in sql_text
    assert 'PRIMARY KEY (pegel_nr, "timestamp")' in sql_text
    assert "CREATE INDEX" not in sql_text
    assert "DROP TABLE" not in sql_text
    assert "water_level_history" not in sql_text
