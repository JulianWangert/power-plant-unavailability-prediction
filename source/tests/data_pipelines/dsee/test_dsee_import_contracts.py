from __future__ import annotations

import pandas as pd
import pytest

from data_pipelines.dsee import import_unavailability_metadata
from data_pipelines.dsee import import_unavailability_periods


def _metadata_frame() -> pd.DataFrame:
    values: dict[str, list[object]] = {
        column: [None] for column in import_unavailability_metadata.TARGET_COLUMNS
    }
    values["m_rid"] = ["document-1"]
    values["revision_number"] = ["1"]
    values["doc_status"] = ["Active"]
    values["resource_eic"] = ["11WTEST000000001"]
    values["created_at"] = [pd.Timestamp("2025-09-28 13:25:52")]
    values["ts_start"] = [pd.Timestamp("2016-11-15 17:00:00")]
    values["ts_end"] = [pd.Timestamp("2016-11-15 23:30:00")]
    return pd.DataFrame(values)


def _period_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "m_rid": ["document-1"],
            "revision_number": ["1"],
            "period_start": [pd.Timestamp("2024-01-01 00:00:00")],
            "period_end": [pd.Timestamp("2024-01-01 01:00:00")],
            "available_mw": [100.0],
        }
    )


def test_metadata_refresh_rejects_incomplete_projection_before_replace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incomplete = _metadata_frame().drop(columns="resource_location")
    monkeypatch.setattr(
        import_unavailability_metadata,
        "replace_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be replaced for incomplete metadata."
        ),
    )

    with pytest.raises(
        ValueError,
        match="exact ordered 18-column unavailability-metadata contract",
    ):
        import_unavailability_metadata._refresh_table_data(
            object(),
            incomplete,
            import_unavailability_metadata.TARGET_TABLE_NAME,
        )


def test_metadata_refresh_rejects_incompatible_target_before_replace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        import_unavailability_metadata,
        "inspect",
        lambda _engine: object(),
    )
    monkeypatch.setattr(
        import_unavailability_metadata,
        "inspector_has_table",
        lambda *_args: True,
    )
    monkeypatch.setattr(
        import_unavailability_metadata,
        "inspector_get_columns",
        lambda *_args: [{"name": "m_rid"}],
    )
    monkeypatch.setattr(
        import_unavailability_metadata,
        "replace_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be replaced for an incompatible metadata target."
        ),
    )

    with pytest.raises(
        ValueError,
        match="exact ordered 18-column unavailability-metadata contract",
    ):
        import_unavailability_metadata._refresh_table_data(
            object(),
            _metadata_frame(),
            import_unavailability_metadata.TARGET_TABLE_NAME,
        )


def test_metadata_copy_uses_exact_source_and_target_projection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_engine = object()
    target_engine = object()
    captured_query = ""
    captured_frame: pd.DataFrame | None = None

    def fake_read_sql_query(
        query: object,
        _engine: object,
        **_kwargs: object,
    ) -> pd.DataFrame:
        nonlocal captured_query
        captured_query = str(query)
        return _metadata_frame()

    def capture_refresh(
        _engine: object,
        dataframe: pd.DataFrame,
        _table_name: str,
    ) -> None:
        nonlocal captured_frame
        captured_frame = dataframe.copy()

    monkeypatch.setattr(
        import_unavailability_metadata,
        "_get_mysql_engine_from_config",
        lambda: source_engine,
    )
    monkeypatch.setattr(
        import_unavailability_metadata,
        "_get_target_engine_from_config",
        lambda: target_engine,
    )
    monkeypatch.setattr(
        import_unavailability_metadata.pd,
        "read_sql_query",
        fake_read_sql_query,
    )
    monkeypatch.setattr(
        import_unavailability_metadata,
        "_refresh_table_data",
        capture_refresh,
    )

    import_unavailability_metadata.copy_unavailability_metadata()

    assert "SELECT *" not in captured_query.upper()
    assert captured_frame is not None
    assert (
        tuple(captured_frame.columns) == import_unavailability_metadata.TARGET_COLUMNS
    )
    expected_timestamps = {
        "created_at": pd.Timestamp("2025-09-28T13:25:52Z"),
        "ts_start": pd.Timestamp("2016-11-15T17:00:00Z"),
        "ts_end": pd.Timestamp("2016-11-15T23:30:00Z"),
    }
    for column, expected in expected_timestamps.items():
        assert str(captured_frame[column].dt.tz) == "UTC"
        assert captured_frame.loc[0, column] == expected


def test_period_refresh_rejects_incomplete_projection_before_replace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    incomplete = _period_frame().drop(columns="available_mw")
    monkeypatch.setattr(
        import_unavailability_periods,
        "replace_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be replaced for incomplete periods."
        ),
    )

    with pytest.raises(ValueError, match="exact ordered column contract"):
        import_unavailability_periods._refresh_table_data(
            object(),
            incomplete,
            import_unavailability_periods.TARGET_TABLE_NAME,
        )


def test_period_refresh_rejects_incompatible_target_before_replace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        import_unavailability_periods,
        "inspect",
        lambda _engine: object(),
    )
    monkeypatch.setattr(
        import_unavailability_periods,
        "inspector_has_table",
        lambda *_args: True,
    )
    monkeypatch.setattr(
        import_unavailability_periods,
        "inspector_get_columns",
        lambda *_args: [{"name": "m_rid"}],
    )
    monkeypatch.setattr(
        import_unavailability_periods,
        "replace_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be replaced for an incompatible period target."
        ),
    )

    with pytest.raises(
        ValueError,
        match="exact ordered five-column unavailability-period contract",
    ):
        import_unavailability_periods._refresh_table_data(
            object(),
            _period_frame(),
            import_unavailability_periods.TARGET_TABLE_NAME,
        )


def test_period_copy_uses_exact_source_and_target_projection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_engine = object()
    target_engine = object()
    source_query = ""
    captured_frame: pd.DataFrame | None = None

    def fake_read_sql_query(query: object, engine: object) -> pd.DataFrame:
        nonlocal source_query
        if engine is target_engine:
            return pd.DataFrame(
                {
                    "m_rid": ["document-1"],
                    "revision_number": [1],
                }
            )
        assert engine is source_engine
        source_query = str(query)
        return _period_frame()

    def capture_refresh(
        _engine: object,
        dataframe: pd.DataFrame,
        _table_name: str,
    ) -> None:
        nonlocal captured_frame
        captured_frame = dataframe.copy()

    monkeypatch.setattr(
        import_unavailability_periods,
        "_get_mysql_engine_from_config",
        lambda: source_engine,
    )
    monkeypatch.setattr(
        import_unavailability_periods,
        "_get_target_engine_from_config",
        lambda: target_engine,
    )
    monkeypatch.setattr(
        import_unavailability_periods.pd,
        "read_sql_query",
        fake_read_sql_query,
    )
    monkeypatch.setattr(
        import_unavailability_periods,
        "_refresh_table_data",
        capture_refresh,
    )

    import_unavailability_periods.copy_unavailability_periods()

    assert "SELECT *" not in source_query.upper()
    assert captured_frame is not None
    assert tuple(captured_frame.columns) == import_unavailability_periods.TARGET_COLUMNS
    assert str(captured_frame["period_start"].dt.tz) == "UTC"
    assert str(captured_frame["period_end"].dt.tz) == "UTC"
    assert captured_frame.loc[0, "period_start"] == pd.Timestamp("2024-01-01T00:00:00Z")
    assert captured_frame.loc[0, "period_end"] == pd.Timestamp("2024-01-01T01:00:00Z")
