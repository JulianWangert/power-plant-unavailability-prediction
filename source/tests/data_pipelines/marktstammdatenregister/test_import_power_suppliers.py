from __future__ import annotations

from pathlib import Path
import re

import pandas as pd
import pytest

from data_pipelines.marktstammdatenregister import import_power_suppliers


def _source_frame(
    *,
    unit_id: str | None = "SEE000000000001",
    latitude: str | None = "'51,2345'",
    longitude: str | None = "7,1234",
    postcode: str = "01234",
) -> pd.DataFrame:
    dataframe = pd.DataFrame(
        {
            column: pd.array([pd.NA], dtype="string")
            for column in import_power_suppliers.SOURCE_COLUMNS
        }
    )
    dataframe.loc[0, import_power_suppliers.UNIT_ID_COLUMN] = unit_id
    dataframe.loc[0, import_power_suppliers.LATITUDE_COLUMN] = latitude
    dataframe.loc[0, import_power_suppliers.LONGITUDE_COLUMN] = longitude
    dataframe.loc[0, "Postleitzahl"] = postcode
    dataframe.loc[0, "Bruttoleistung der Einheit"] = "180"
    return dataframe


def test_prepare_source_frame_matches_documented_target_contract() -> None:
    prepared = import_power_suppliers._prepare_source_frame(
        _source_frame(),
        source_label="fixture.csv",
    )

    assert tuple(prepared.columns) == import_power_suppliers.TARGET_COLUMNS
    assert "source_file" not in prepared.columns
    assert (
        "Bereich der überwiegenden Nutzungsart der Fläche vor Errichtung"
        not in prepared.columns
    )
    assert (
        "Zusätzliche Merkmale der Fläche und der aktuellen Flächennutzung"
        not in prepared.columns
    )
    assert prepared.loc[0, import_power_suppliers.LATITUDE_COLUMN] == pytest.approx(
        51.2345
    )
    assert prepared.loc[0, import_power_suppliers.LONGITUDE_COLUMN] == pytest.approx(
        7.1234
    )
    assert prepared.loc[0, "Postleitzahl"] == "01234"
    assert prepared.loc[0, "Bruttoleistung der Einheit"] == "180"
    assert str(prepared["Postleitzahl"].dtype) == "string"


def test_read_tabular_file_preserves_raw_text_columns(tmp_path: Path) -> None:
    source_path = tmp_path / "mastr.csv"
    _source_frame().to_csv(source_path, sep=";", index=False, encoding="utf-8-sig")

    loaded = import_power_suppliers._read_tabular_file(source_path)

    assert tuple(loaded.columns) == import_power_suppliers.SOURCE_COLUMNS
    assert loaded.loc[0, "Postleitzahl"] == "01234"
    assert loaded.loc[0, "Bruttoleistung der Einheit"] == "180"
    assert all(str(dtype) == "string" for dtype in loaded.dtypes)


def test_source_contract_requires_leading_tab_in_operator_column() -> None:
    dataframe = _source_frame().rename(
        columns={
            "\tMaStR-Nr. des Anlagenbetreibers": (
                "MaStR-Nr. des Anlagenbetreibers"
            )
        }
    )

    with pytest.raises(ValueError, match="documented 64-column MaStR source"):
        import_power_suppliers._prepare_source_frame(
            dataframe,
            source_label="fixture.csv",
        )


@pytest.mark.parametrize(
    ("column_name", "latitude", "longitude"),
    [
        (import_power_suppliers.LATITUDE_COLUMN, "not-a-number", "7,1"),
        (import_power_suppliers.LONGITUDE_COLUMN, "51,2", "not-a-number"),
    ],
)
def test_prepare_source_frame_rejects_invalid_nonblank_coordinate(
    column_name: str,
    latitude: str,
    longitude: str,
) -> None:
    with pytest.raises(ValueError, match=re.escape(column_name)):
        import_power_suppliers._prepare_source_frame(
            _source_frame(latitude=latitude, longitude=longitude),
            source_label="fixture.csv",
        )


def test_combined_import_requires_nonblank_unit_id() -> None:
    prepared = import_power_suppliers._prepare_source_frame(
        _source_frame(unit_id="   "),
        source_label="fixture.csv",
    )

    with pytest.raises(ValueError, match="must be nonblank"):
        import_power_suppliers._combine_source_frames([prepared])


def test_combined_import_rejects_duplicate_unit_id_across_files() -> None:
    first = import_power_suppliers._prepare_source_frame(
        _source_frame(),
        source_label="first.csv",
    )
    second = import_power_suppliers._prepare_source_frame(
        _source_frame(unit_id=" SEE000000000001 "),
        source_label="second.csv",
    )

    with pytest.raises(ValueError, match="unique across the complete import"):
        import_power_suppliers._combine_source_frames([first, second])
