from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from data_pipelines.entsoe import import_allocated_eic_codes


def _allocated_eic_record() -> dict[str, str]:
    record = {
        column: f"value-{index}"
        for index, column in enumerate(
            import_allocated_eic_codes.TARGET_COLUMNS,
            start=1,
        )
    }
    record["mRID"] = "11WTEST000000001"
    return record


def _allocated_eic_frame() -> pd.DataFrame:
    return pd.DataFrame.from_records([_allocated_eic_record()])


def test_default_xml_path_uses_linux_safe_lowercase_directory() -> None:
    assert import_allocated_eic_codes.DEFAULT_XML_RELATIVE_PATH.parts == (
        "data",
        "entsoe",
        "allocated-eic-codes.xml",
    )


def test_loader_returns_the_exact_ordered_allocated_eic_projection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    xml_path = tmp_path / "allocated-eic-codes.xml"
    xml_path.write_text("<root />", encoding="utf-8")
    monkeypatch.setattr(
        import_allocated_eic_codes,
        "_iter_eic_records",
        lambda _path: iter([_allocated_eic_record()]),
    )

    result = import_allocated_eic_codes.load_allocated_eic_codes(xml_path)

    assert tuple(result.columns) == import_allocated_eic_codes.TARGET_COLUMNS
    assert result["mRID"].tolist() == ["11WTEST000000001"]


def test_loader_rejects_incomplete_allocated_eic_projection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    xml_path = tmp_path / "allocated-eic-codes.xml"
    xml_path.write_text("<root />", encoding="utf-8")
    incomplete_record = _allocated_eic_record()
    incomplete_record.pop("description")
    monkeypatch.setattr(
        import_allocated_eic_codes,
        "_iter_eic_records",
        lambda _path: iter([incomplete_record]),
    )

    with pytest.raises(ValueError, match="exact ordered allocated-EIC 14-column"):
        import_allocated_eic_codes.load_allocated_eic_codes(xml_path)


def test_refresh_rejects_incomplete_projection_before_replacing_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incomplete = _allocated_eic_frame().drop(columns="description")
    monkeypatch.setattr(
        import_allocated_eic_codes,
        "replace_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be replaced for an incomplete allocated-EIC frame."
        ),
    )

    with pytest.raises(ValueError, match="exact ordered allocated-EIC 14-column"):
        import_allocated_eic_codes._refresh_table_data(
            object(),
            incomplete,
            import_allocated_eic_codes.TARGET_TABLE_NAME,
        )


def test_refresh_rejects_incompatible_target_before_replacing_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        import_allocated_eic_codes,
        "inspect",
        lambda _engine: object(),
    )
    monkeypatch.setattr(
        import_allocated_eic_codes,
        "inspector_has_table",
        lambda *_args: True,
    )
    monkeypatch.setattr(
        import_allocated_eic_codes,
        "inspector_get_columns",
        lambda *_args: [{"name": "mRID"}],
    )
    monkeypatch.setattr(
        import_allocated_eic_codes,
        "replace_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be replaced for an incompatible target table."
        ),
    )

    with pytest.raises(ValueError, match="exact ordered allocated-EIC 14-column"):
        import_allocated_eic_codes._refresh_table_data(
            object(),
            _allocated_eic_frame(),
            import_allocated_eic_codes.TARGET_TABLE_NAME,
        )


def test_main_does_not_dump_the_import_dataframe(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dataframe = _allocated_eic_frame()
    dataframe.loc[0, "display_Names.name"] = "debug-dump-sentinel"
    monkeypatch.setattr(
        import_allocated_eic_codes,
        "load_allocated_eic_codes",
        lambda: dataframe,
    )
    monkeypatch.setattr(
        import_allocated_eic_codes,
        "write_allocated_eic_codes_to_rawdb",
        lambda _dataframe: None,
    )

    import_allocated_eic_codes.main()

    captured = capsys.readouterr().out
    assert "debug-dump-sentinel" not in captured
