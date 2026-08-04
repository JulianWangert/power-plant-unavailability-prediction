from __future__ import annotations

import importlib

import pandas as pd
import pytest


manual_matching_import = importlib.import_module(
    "data_pipelines.manual_matching.import"
)


def _match_frame(resource_eics: list[str]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Resource EIC": resource_eics,
            "Kraftwerk Name": [
                f"Plant {index}" for index, _ in enumerate(resource_eics, start=1)
            ],
            "Ort": ["Testort"] * len(resource_eics),
            "Breitengrad (Lat)": [51.0] * len(resource_eics),
            "Längengrad (Long)": [7.0] * len(resource_eics),
        }
    )


def _provenance_frame(resource_eics: list[str]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Resource EIC": resource_eics,
            "Kraftwerk": ["Testkraftwerk"] * len(resource_eics),
            "Prüfstatus": ["geprüft"] * len(resource_eics),
            "Begründung": ["Testbeleg"] * len(resource_eics),
            "Quelle 1": ["https://example.com/primary"] * len(resource_eics),
            "Quelle 2": ["https://example.com/secondary"] * len(resource_eics),
        }
    )


def _target_frame(resource_eics: list[str]) -> pd.DataFrame:
    dataframe = _match_frame(resource_eics)
    dataframe["source_url_1"] = "https://example.com/primary"
    dataframe["source_url_2"] = "https://example.com/secondary"
    return dataframe.loc[:, list(manual_matching_import.TARGET_COLUMNS)]


def test_merge_source_provenance_preserves_unresearched_matches_as_null() -> None:
    matches = _match_frame(["with-source", "without-source"])
    provenance = _provenance_frame(["with-source"])

    result = manual_matching_import._merge_source_provenance(matches, provenance)

    assert tuple(result.columns) == manual_matching_import.TARGET_COLUMNS
    assert result.loc[0, "source_url_1"] == "https://example.com/primary"
    assert result.loc[0, "source_url_2"] == "https://example.com/secondary"
    assert pd.isna(result.loc[1, "source_url_1"])
    assert pd.isna(result.loc[1, "source_url_2"])


def test_merge_source_provenance_rejects_unknown_resource_eic() -> None:
    matches = _match_frame(["known"])
    provenance = _provenance_frame(["unknown"])

    with pytest.raises(ValueError, match="unknown Resource EIC"):
        manual_matching_import._merge_source_provenance(matches, provenance)


def test_merge_source_provenance_rejects_incomplete_match_projection() -> None:
    matches = _match_frame(["resource"]).drop(columns="Ort")
    provenance = _provenance_frame(["resource"])

    with pytest.raises(ValueError, match="exact ordered column contract"):
        manual_matching_import._merge_source_provenance(matches, provenance)


def test_refresh_rejects_incomplete_frame_before_inspecting_or_replacing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataframe = _target_frame(["resource"]).drop(columns="Ort")
    monkeypatch.setattr(
        manual_matching_import,
        "inspect",
        lambda _engine: pytest.fail(
            "The target must not be inspected for an incomplete source frame."
        ),
    )
    monkeypatch.setattr(
        manual_matching_import,
        "replace_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be replaced for an incomplete source frame."
        ),
    )

    with pytest.raises(ValueError, match="exact ordered column contract"):
        manual_matching_import._refresh_table_data(
            object(),
            dataframe,
            manual_matching_import.TARGET_TABLE_NAME,
        )


def test_manual_location_import_requires_current_provenance_columns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataframe = _target_frame(["resource"])
    monkeypatch.setattr(manual_matching_import, "inspect", lambda _engine: object())
    monkeypatch.setattr(
        manual_matching_import, "inspector_has_table", lambda *_args: True
    )
    monkeypatch.setattr(
        manual_matching_import,
        "inspector_get_columns",
        lambda *_args: [{"name": "Resource EIC"}],
    )
    monkeypatch.setattr(
        manual_matching_import,
        "replace_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be replaced for an incompatible target table."
        ),
    )

    with pytest.raises(RuntimeError, match="exact ordered manual-location contract"):
        manual_matching_import._refresh_table_data(
            object(), dataframe, manual_matching_import.TARGET_TABLE_NAME
        )
