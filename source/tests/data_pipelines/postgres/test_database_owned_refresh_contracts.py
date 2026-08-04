from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
import re

import pandas as pd
import pytest


from data_pipelines.postgres.matching import (
    build_mastr_name_matches as mastr_matching,
)
from data_pipelines.postgres.matching import (
    build_smard_name_matches as smard_matching,
)
from data_pipelines.postgres.model_views import (
    rebuild_model_views,
    rebuild_model_views_checkpointed,
)
from data_pipelines.postgres.source_preparation import rebuild_open_meteo_views
from data_pipelines.holidays import holiday
from data_pipelines.open_power_system_data import (
    import_conventional_powerplants as opsd_import,
)


class _NoDdlConnection:
    def execute(self, *_args: object, **_kwargs: object) -> None:
        raise AssertionError("Refresh code must not execute schema DDL.")


class _SingleConnectionEngine:
    def __init__(self, connection: object) -> None:
        self.connection = connection

    @contextmanager
    def begin(self) -> Iterator[object]:
        yield self.connection

    def dispose(self) -> None:
        pass


class _ContractInspector:
    def __init__(
        self, columns: list[dict[str, object]], *, table_exists: bool = True
    ) -> None:
        self.columns = columns
        self.table_exists = table_exists

    def has_table(self, _name: str, *, schema: str | None = None) -> bool:
        del schema
        return self.table_exists

    def get_columns(
        self, _name: str, *, schema: str | None = None
    ) -> list[dict[str, object]]:
        del schema
        return self.columns


def _contract_columns(contract: dict[str, str]) -> list[dict[str, object]]:
    return [
        {"name": column_name, "type": column_type}
        for column_name, column_type in contract.items()
    ]


def test_mastr_refresh_validates_current_schema_and_only_refreshes_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = _NoDdlConnection()
    inspector = _ContractInspector(
        _contract_columns(mastr_matching.MASTR_MATCH_COLUMN_CONTRACT)
    )
    events: list[tuple[str, object]] = []
    monkeypatch.setattr(mastr_matching, "inspect", lambda _connection: inspector)
    monkeypatch.setattr(
        mastr_matching,
        "clear_table_rows",
        lambda active_connection, table_name: events.append(
            ("clear", (active_connection, table_name))
        ),
    )

    def capture_write(
        dataframe: pd.DataFrame,
        table_name: str,
        active_connection: object,
        **kwargs: object,
    ) -> None:
        events.append(("write", (dataframe, table_name, active_connection, kwargs)))

    monkeypatch.setattr(
        mastr_matching, "dataframe_to_sql_on_conflict_do_nothing", capture_write
    )
    dataframe = pd.DataFrame(columns=mastr_matching.MASTR_MATCH_COLUMN_CONTRACT)

    mastr_matching._refresh_table_data(
        _SingleConnectionEngine(connection),
        dataframe,
        mastr_matching.OUTPUT_TABLE,
    )

    assert [event[0] for event in events] == ["clear", "write"]
    assert events[1][1][3] == {"create_if_missing": False}


def test_mastr_refresh_rejects_missing_evidence_columns_before_clearing_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    legacy_contract = dict(
        list(mastr_matching.MASTR_MATCH_COLUMN_CONTRACT.items())[:13]
    )
    inspector = _ContractInspector(_contract_columns(legacy_contract))
    monkeypatch.setattr(mastr_matching, "inspect", lambda _connection: inspector)
    monkeypatch.setattr(
        mastr_matching,
        "clear_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be cleared for an invalid schema."
        ),
    )

    with pytest.raises(ValueError, match="documented current database schema"):
        mastr_matching._refresh_table_data(
            _SingleConnectionEngine(_NoDdlConnection()),
            pd.DataFrame(),
            mastr_matching.OUTPUT_TABLE,
        )


def test_smard_refresh_writes_only_evidence_to_exact_sql_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = _NoDdlConnection()
    contract_columns = _contract_columns(smard_matching.SMARD_MATCH_COLUMN_CONTRACT)
    for column in contract_columns:
        if column["name"] in smard_matching.SMARD_GENERATED_COLUMNS:
            column["computed"] = {"persisted": True}
    inspector = _ContractInspector(contract_columns)
    events: list[tuple[str, object]] = []
    monkeypatch.setattr(smard_matching, "inspect", lambda _connection: inspector)
    monkeypatch.setattr(
        smard_matching,
        "clear_table_rows",
        lambda active_connection, table_name: events.append(
            ("clear", (active_connection, table_name))
        ),
    )

    def capture_write(
        dataframe: pd.DataFrame,
        table_name: str,
        active_connection: object,
        **kwargs: object,
    ) -> None:
        events.append(("write", (dataframe, table_name, active_connection, kwargs)))

    monkeypatch.setattr(
        smard_matching,
        "dataframe_to_sql_on_conflict_do_nothing",
        capture_write,
    )
    monkeypatch.setattr(
        smard_matching,
        "_read_accepted_count",
        lambda _connection: 0,
    )
    dataframe = pd.DataFrame(columns=smard_matching.SMARD_MATCH_WRITE_COLUMNS)

    smard_matching._refresh_table_data(
        _SingleConnectionEngine(connection),
        dataframe,
        smard_matching.OUTPUT_TABLE,
    )

    assert [event[0] for event in events] == ["clear", "write"]
    assert events[1][1][3] == {
        "conflict_columns": ["geo_resource_eic"],
        "create_if_missing": False,
    }
    assert "accepted_by_policy" not in dataframe.columns


def test_smard_refresh_requires_database_generated_decision_columns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inspector = _ContractInspector(
        _contract_columns(smard_matching.SMARD_MATCH_COLUMN_CONTRACT)
    )
    monkeypatch.setattr(smard_matching, "inspect", lambda _connection: inspector)
    monkeypatch.setattr(
        smard_matching,
        "clear_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be cleared when policy columns are writable."
        ),
    )

    with pytest.raises(ValueError, match="generated-column mismatches"):
        smard_matching._refresh_table_data(
            _SingleConnectionEngine(_NoDdlConnection()),
            pd.DataFrame(),
            smard_matching.OUTPUT_TABLE,
        )


def test_holiday_refresh_requires_exact_provisioned_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    invalid_contract = {**holiday.HOLIDAY_COLUMN_CONTRACT, "source": "text"}
    inspector = _ContractInspector(_contract_columns(invalid_contract))
    monkeypatch.setattr(holiday, "inspect", lambda _connection: inspector)
    monkeypatch.setattr(
        holiday,
        "clear_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be cleared for an invalid schema."
        ),
    )

    with pytest.raises(
        ValueError, match="exact six-column ref.german_holidays contract"
    ):
        holiday._refresh_table_data(
            _SingleConnectionEngine(_NoDdlConnection()),
            pd.DataFrame(),
            holiday.TARGET_TABLE_NAME,
        )


def test_holiday_refresh_only_clears_and_inserts_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = _NoDdlConnection()
    inspector = _ContractInspector(_contract_columns(holiday.HOLIDAY_COLUMN_CONTRACT))
    events: list[str] = []
    monkeypatch.setattr(holiday, "inspect", lambda _connection: inspector)
    monkeypatch.setattr(
        holiday, "clear_table_rows", lambda *_args: events.append("clear")
    )

    def capture_write(*_args: object, **kwargs: object) -> None:
        assert kwargs == {"con": connection, "create_if_missing": False}
        events.append("write")

    monkeypatch.setattr(
        holiday, "dataframe_to_sql_on_conflict_do_nothing", capture_write
    )
    holiday._refresh_table_data(
        _SingleConnectionEngine(connection),
        pd.DataFrame(columns=holiday.HOLIDAY_COLUMN_CONTRACT),
        holiday.TARGET_TABLE_NAME,
    )

    assert events == ["clear", "write"]


def test_holiday_api_session_closes_when_generation_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeSession:
        closed = False

        def close(self) -> None:
            self.closed = True

    session = FakeSession()
    monkeypatch.setattr(holiday.requests, "Session", lambda: session)
    monkeypatch.setattr(
        holiday,
        "_build_holidays_for_year",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("API failed")),
    )

    with pytest.raises(RuntimeError, match="API failed"):
        holiday.generate_german_holidays(2024, 2024)

    assert session.closed is True


def test_opsd_refresh_requires_the_versioned_table_bootstrap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inspector = _ContractInspector([], table_exists=False)
    monkeypatch.setattr(opsd_import, "inspect", lambda _engine: inspector)
    monkeypatch.setattr(
        opsd_import,
        "clear_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be cleared when the OPSD target is absent."
        ),
    )

    with pytest.raises(
        ValueError,
        match="bootstrap_opsd_conventional_power_plants.sql",
    ):
        opsd_import._refresh_table_data(
            object(),
            pd.DataFrame(),
            opsd_import.TABLE_NAME,
        )


def test_opsd_refresh_rejects_incomplete_source_before_clearing_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inspector = _ContractInspector([], table_exists=True)
    monkeypatch.setattr(opsd_import, "inspect", lambda _engine: inspector)
    monkeypatch.setattr(
        opsd_import,
        "clear_table_rows",
        lambda *_args, **_kwargs: pytest.fail(
            "Rows must not be cleared for an incomplete OPSD source frame."
        ),
    )
    incomplete = pd.DataFrame(columns=opsd_import.SOURCE_COLUMNS[:-1])

    with pytest.raises(
        ValueError,
        match="exact ordered 38-column OPSD source contract",
    ):
        opsd_import._refresh_table_data(
            object(),
            incomplete,
            opsd_import.TABLE_NAME,
        )


def test_model_rebuild_sets_calendar_timezone_before_sql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []

    class FakeConnection:
        def exec_driver_sql(self, statement: str) -> None:
            events.append(("driver_sql", statement))

    connection = FakeConnection()
    monkeypatch.setattr(
        rebuild_model_views,
        "get_postgres_engine",
        lambda section: _SingleConnectionEngine(connection),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "drop_dependent_model_views",
        lambda *_args, **_kwargs: events.append(("drop", None)),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_script_order_on_connection",
        lambda _connection, order, **_kwargs: events.append(("scripts", order)),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "synchronize_location_changed_historical_weather",
        lambda _engine: (events.append(("weather_sync", None)), True)[1],
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "refresh_open_meteo_derived_materializations",
        lambda _engine: events.append(("weather_derived", None)),
    )

    rebuild_model_views.rebuild_model_views(
        "test",
        rebuild_outage_views=True,
    )

    assert events == [
        ("driver_sql", rebuild_model_views.LOCAL_TIME_ZONE_STATEMENT),
        (
            "scripts",
            rebuild_model_views.SMARD_MATCH_CONTRACT_BOOTSTRAP_ORDER,
        ),
        (
            "scripts",
            rebuild_model_views.OPEN_METEO_SYNC_STATE_BOOTSTRAP_ORDER,
        ),
        ("drop", None),
        ("scripts", rebuild_model_views.OUTAGE_VIEW_SCRIPT_ORDER),
        ("scripts", rebuild_model_views.GEO_LOCATION_SCRIPT_ORDER),
        ("weather_sync", None),
        ("weather_derived", None),
        ("driver_sql", rebuild_model_views.LOCAL_TIME_ZONE_STATEMENT),
        ("scripts", rebuild_model_views.MODEL_VIEW_SCRIPT_ORDER),
    ]


def test_geo_only_builds_checkpoint_without_weather_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []
    engine = _SingleConnectionEngine(object())
    monkeypatch.setattr(
        rebuild_model_views,
        "get_postgres_engine",
        lambda section: (events.append(("engine", section)), engine)[1],
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "rebuild_geo_checkpoint",
        lambda active_engine, **kwargs: events.append(("geo", (active_engine, kwargs))),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "synchronize_location_changed_historical_weather",
        lambda _engine: pytest.fail("Geo-only must not synchronize Open-Meteo."),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "refresh_open_meteo_derived_materializations",
        lambda _engine: pytest.fail(
            "Geo-only must not refresh Open-Meteo materializations."
        ),
    )

    rebuild_model_views.rebuild_geo_only(
        "test",
        rebuild_outage_views=True,
    )

    assert events == [
        ("engine", "test"),
        (
            "geo",
            (
                engine,
                {"rebuild_outage_views": True},
            ),
        ),
    ]


def test_geo_only_cli_dispatches_with_optional_outage_views(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, bool]] = []
    monkeypatch.setattr(
        "sys.argv",
        [
            "rebuild_model_views",
            "--section",
            "test",
            "--geo-only",
            "--with-outage-views",
        ],
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "rebuild_geo_only",
        lambda section, *, rebuild_outage_views=False: calls.append(
            (section, rebuild_outage_views)
        ),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "rebuild_model_views",
        lambda *_args, **_kwargs: pytest.fail(
            "Geo-only must not dispatch the full model rebuild."
        ),
    )

    rebuild_model_views.main()

    assert calls == [("test", True)]


def test_geo_only_cli_rejects_another_only_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "sys.argv",
        [
            "rebuild_model_views",
            "--geo-only",
            "--through-timeseries-definitions",
        ],
    )

    with pytest.raises(SystemExit, match="2"):
        rebuild_model_views.main()


def test_model_rebuild_resolves_outage_sql_from_source_preparation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executed: list[tuple[str, str]] = []
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_sql",
        lambda _connection, name, sql: executed.append((name, sql)),
    )

    rebuild_model_views.execute_script_order_on_connection(
        object(),  # type: ignore[arg-type]
        rebuild_model_views.OUTAGE_VIEW_SCRIPT_ORDER,
    )

    assert executed[0][0] == "create_entsoe_unavailability_views.sql"
    assert "CREATE OR REPLACE VIEW entsoe.unavailability AS" in executed[0][1]


def test_model_rebuild_resolves_geo_sql_from_matching_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executed: list[tuple[str, str]] = []
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_sql",
        lambda _connection, name, sql: executed.append((name, sql)),
    )

    rebuild_model_views.execute_script_order_on_connection(
        object(),  # type: ignore[arg-type]
        rebuild_model_views.GEO_LOCATION_SCRIPT_ORDER,
    )

    assert executed[0][0] == "rebuild_geo_location_views.sql"
    assert "CREATE OR REPLACE VIEW geo.resource_locations AS" in executed[0][1]


def test_model_rebuild_resolves_smard_bootstrap_from_matching_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executed: list[tuple[str, str]] = []
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_sql",
        lambda _connection, name, sql: executed.append((name, sql)),
    )

    rebuild_model_views.execute_script_order_on_connection(
        object(),  # type: ignore[arg-type]
        rebuild_model_views.SMARD_MATCH_CONTRACT_BOOTSTRAP_ORDER,
    )

    assert executed[0][0] == "bootstrap_smard_match_contract.sql"
    assert "CREATE TABLE IF NOT EXISTS smard.power_plant_name_matches" in executed[0][1]


def test_history_warmup_precedes_timeseries_in_rebuild_orders_and_status() -> None:
    warmup_script = "v_timeseries_history_warmup.sql"
    timeseries_script = "mv_timeseries.sql"

    for order in (
        rebuild_model_views.MODEL_VIEW_SCRIPT_ORDER,
        rebuild_model_views_checkpointed.BASE_SCRIPT_ORDER,
    ):
        assert order.index(warmup_script) < order.index(timeseries_script)

    assert "is_history_warmup_hour" in (
        rebuild_model_views_checkpointed.BASE_REQUIRED_COLUMNS
    )
    assert {
        "commissioned_on",
        "decommissioned_on",
        "last_entsoe_unplanned_outage_at",
    } <= rebuild_model_views_checkpointed.BASE_REQUIRED_COLUMNS
    assert {"opsd_match_level", "opsd_match_eic"} <= (
        rebuild_model_views_checkpointed.BASE_REQUIRED_COLUMNS
    )
    assert {"opsd_match_level", "opsd_match_eic"} <= (
        rebuild_model_views_checkpointed.MODEL_FORBIDDEN_COLUMNS
    )
    outage_rolling_columns = {
        "unplanned_outage_count_prev_24h",
        "unplanned_outage_count_prev_7d",
        "unplanned_outage_ratio_prev_24h",
        "unplanned_outage_ratio_prev_7d",
    }
    assert outage_rolling_columns <= (
        rebuild_model_views_checkpointed.FEATURE_REQUIRED_COLUMNS
    )
    assert outage_rolling_columns <= (
        rebuild_model_views_checkpointed.MODEL_REQUIRED_COLUMNS
    )
    assert {f"analytics_{column}" for column in outage_rolling_columns} <= (
        rebuild_model_views_checkpointed.MODEL_FORBIDDEN_COLUMNS
    )
    rebuild_source = Path(rebuild_model_views.__file__).read_text(encoding="utf-8")
    assert "('analytics', 'timeseries_history_warmup')" in rebuild_source


def test_model_rebuild_compiles_script_sql_before_dbapi_execution() -> None:
    statements: list[str] = []

    class FakeConnection:
        def execute(self, statement: object) -> None:
            statements.append(str(statement))

    rebuild_model_views.execute_sql(
        FakeConnection(),  # type: ignore[arg-type]
        "percent_literal.sql",
        "SELECT format('%I', 'column_name')",
    )

    assert statements == ["SELECT format('%I', 'column_name')"]


def test_feature_resume_drops_dependent_views_before_rebuild(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []

    class FakeConnection:
        def exec_driver_sql(self, statement: str) -> None:
            events.append(("driver_sql", statement))

    connection = FakeConnection()
    monkeypatch.setattr(
        rebuild_model_views,
        "get_postgres_engine",
        lambda section: _SingleConnectionEngine(connection),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "drop_dependent_model_views",
        lambda active_connection: events.append(("drop", active_connection)),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_script_order_on_connection",
        lambda active_connection, order: events.append(
            ("scripts", (active_connection, order))
        ),
    )

    rebuild_model_views.rebuild_feature_and_entry_views("test")

    assert events == [
        ("driver_sql", rebuild_model_views.LOCAL_TIME_ZONE_STATEMENT),
        ("drop", connection),
        (
            "scripts",
            (
                connection,
                rebuild_model_views.FEATURE_AND_ENTRY_VIEW_SCRIPT_ORDER,
            ),
        ),
    ]


def test_no_data_renderer_keeps_ddl_and_skips_population_gates() -> None:
    timeseries_sql = (
        rebuild_model_views.MODEL_VIEW_SCRIPT_DIR / "mv_timeseries.sql"
    ).read_text(encoding="utf-8")
    feature_sql = (
        rebuild_model_views.MODEL_VIEW_SCRIPT_DIR / "mv_timeseries_features.sql"
    ).read_text(encoding="utf-8")
    entry_sql = (
        rebuild_model_views.MODEL_VIEW_SCRIPT_DIR / "v_model_information_sets.sql"
    ).read_text(encoding="utf-8")

    rendered_feature_sql = rebuild_model_views.render_script_sql(
        "mv_timeseries_features.sql",
        feature_sql,
        with_data=False,
    )
    rendered_entry_sql = rebuild_model_views.render_script_sql(
        "v_model_information_sets.sql",
        entry_sql,
        with_data=False,
    )
    rendered_timeseries_sql = rebuild_model_views.render_script_sql(
        "mv_timeseries.sql",
        timeseries_sql,
        with_data=False,
    )

    assert "WITH NO DATA;" in rendered_timeseries_sql
    assert (
        "Open-Meteo forecast sources violate the daily resource-date contract"
        not in (rendered_timeseries_sql)
    )
    assert "ANALYZE analytics.timeseries" not in rendered_timeseries_sql
    assert "frozen 70-resource" not in rendered_timeseries_sql
    assert "COMMENT ON MATERIALIZED VIEW analytics.timeseries" in (
        rendered_timeseries_sql
    )
    assert "WITH NO DATA;" in rendered_feature_sql
    assert "WITH DATA;" not in rendered_feature_sql
    assert "CREATE UNIQUE INDEX IF NOT EXISTS" in rendered_feature_sql
    assert "COMMENT ON MATERIALIZED VIEW analytics.timeseries_features" in (
        rendered_feature_sql
    )
    assert "ANALYZE analytics.timeseries_features" not in rendered_feature_sql
    assert "contains NULL key values" not in rendered_feature_sql
    assert "CREATE VIEW ml.known_futures AS" in rendered_entry_sql
    assert "CREATE VIEW ml.known_at_t_smard AS" in rendered_entry_sql
    assert "Final model entry view % is empty." not in rendered_entry_sql
    assert "pg_get_viewdef('ml.known_futures'::regclass, true)" in rendered_entry_sql
    assert rebuild_model_views.POPULATED_ONLY_VALIDATION_START not in (
        rendered_timeseries_sql + rendered_feature_sql + rendered_entry_sql
    )


def test_feature_resume_can_create_an_unpopulated_materialization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []

    class FakeConnection:
        def exec_driver_sql(self, statement: str) -> None:
            events.append(("driver_sql", statement))

    connection = FakeConnection()
    monkeypatch.setattr(
        rebuild_model_views,
        "get_postgres_engine",
        lambda section: _SingleConnectionEngine(connection),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "drop_dependent_model_views",
        lambda active_connection: events.append(("drop", active_connection)),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_script_order_on_connection",
        lambda active_connection, order, *, with_data=True: events.append(
            ("scripts", (active_connection, order, with_data))
        ),
    )

    rebuild_model_views.rebuild_feature_and_entry_views(
        "test",
        with_data=False,
    )

    assert events == [
        ("driver_sql", rebuild_model_views.LOCAL_TIME_ZONE_STATEMENT),
        ("drop", connection),
        (
            "scripts",
            (
                connection,
                rebuild_model_views.FEATURE_AND_ENTRY_VIEW_SCRIPT_ORDER,
                False,
            ),
        ),
    ]


def test_through_timeseries_mode_populates_only_upstream_relations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []

    class FakeConnection:
        def exec_driver_sql(self, statement: str) -> None:
            events.append(("driver_sql", statement))

    engine = _SingleConnectionEngine(FakeConnection())
    monkeypatch.setattr(
        rebuild_model_views,
        "get_postgres_engine",
        lambda section: engine,
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "rebuild_geo_and_sync_location_weather",
        lambda active_engine, **_kwargs: events.append(("geo", active_engine)),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_script_order_on_connection",
        lambda _connection, order, *, with_data=True: events.append(
            ("scripts", (order, with_data))
        ),
    )

    rebuild_model_views.rebuild_through_timeseries_definitions("test")

    assert events == [
        ("geo", engine),
        ("driver_sql", rebuild_model_views.LOCAL_TIME_ZONE_STATEMENT),
        ("scripts", (rebuild_model_views.PRE_TIMESERIES_SCRIPT_ORDER, True)),
        (
            "scripts",
            (
                rebuild_model_views.NO_DATA_TIMESERIES_AND_DOWNSTREAM_SCRIPT_ORDER,
                False,
            ),
        ),
    ]


def test_feature_projection_stays_within_the_explicit_consumer_contract() -> None:
    feature_sql = (
        rebuild_model_views.MODEL_VIEW_SCRIPT_DIR / "mv_timeseries_features.sql"
    ).read_text(encoding="utf-8")
    projection_match = re.search(
        r'\)\nSELECT\n(?P<body>    f\."resource_eic".*?)\nFROM historical_features f',
        feature_sql,
        flags=re.DOTALL,
    )
    assert projection_match is not None
    projection_lines = projection_match.group("body").splitlines()

    assert len(projection_lines) == 768
    for unused_column in (
        "hourly_temperature_2m_avg_24h",
        "actual_generation_biomass_avg_24h",
        "day_ahead_price_eur_mwh_stddev_7d",
        "analytics_daily_sunrise",
    ):
        assert f'"{unused_column}"' not in projection_match.group("body")

    for required_column in (
        "resource_eic",
        "pegel_relativer_rang",
        "analytics_hourly_temperature_2m",
        "forecast_daily_weather_code",
        "forecast_daily_temperature_2m_mean",
        "unplanned_outage_count_prev_7d",
        "new_unplanned_outage_start_next_96_168h",
    ):
        assert f'"{required_column}"' in projection_match.group("body")


def test_checkpointed_model_rebuild_runs_and_resumes_selected_phases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "rebuild_base_phase",
        lambda section, *, rebuild_outage_views=False: events.append(
            ("base", (section, rebuild_outage_views))
        ),
    )
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "rebuild_feature_phase",
        lambda section, *, validate_existing_base=True: events.append(
            ("features", (section, validate_existing_base))
        ),
    )
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "rebuild_entry_phase",
        lambda section, *, validate_existing_features=True: events.append(
            ("entry", (section, validate_existing_features))
        ),
    )

    rebuild_model_views_checkpointed.rebuild_checkpointed(
        "test",
        rebuild_outage_views=True,
    )
    rebuild_model_views_checkpointed.rebuild_checkpointed(
        "test",
        start_at="features",
    )
    rebuild_model_views_checkpointed.rebuild_checkpointed(
        "test",
        start_at="entry",
    )

    assert events == [
        ("base", ("test", True)),
        ("features", ("test", False)),
        ("entry", ("test", False)),
        ("features", ("test", True)),
        ("entry", ("test", False)),
        ("entry", ("test", True)),
    ]


def test_fresh_checkpoint_phases_rely_on_embedded_sql_invariant_gates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeConnection:
        def exec_driver_sql(self, _statement: str) -> None:
            pass

    connection = FakeConnection()
    checked_relations: list[tuple[str, str, dict[str, object]]] = []
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "get_postgres_engine",
        lambda section: _SingleConnectionEngine(connection),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "drop_dependent_model_views",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_script_order_on_connection",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "rebuild_geo_and_sync_location_weather",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "_validate_relation_columns",
        lambda _connection, schema, relation, **kwargs: checked_relations.append(
            (schema, relation, kwargs)
        ),
    )
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "_validate_base_invariants",
        lambda _connection: pytest.fail(
            "A freshly SQL-gated base must not be scanned again."
        ),
    )
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "_validate_feature_invariants",
        lambda _connection: pytest.fail(
            "Freshly SQL-gated features must not be scanned again."
        ),
    )
    rebuild_model_views_checkpointed.rebuild_base_phase("test")
    rebuild_model_views_checkpointed.rebuild_feature_phase(
        "test",
        validate_existing_base=False,
    )
    rebuild_model_views_checkpointed.rebuild_entry_phase(
        "test",
        validate_existing_features=False,
    )

    checked_by_relation = {
        (schema, relation): kwargs for schema, relation, kwargs in checked_relations
    }
    assert ("analytics", "timeseries") in checked_by_relation
    assert ("analytics", "timeseries_features") in checked_by_relation
    for model_view in rebuild_model_views_checkpointed.MODEL_VIEWS:
        assert model_view in checked_by_relation
        required = checked_by_relation[model_view]["required"]
        assert isinstance(required, set)
        assert set(rebuild_model_views_checkpointed.TARGET_COLUMNS) <= required
        assert {"resource_eic", "timestamp", "unplanned_outage"} <= required
        if model_view[1].endswith("_smard"):
            assert "resource_group_id" in required
        else:
            assert "resource_group_id" not in required


def test_resumed_checkpoint_phases_validate_reused_upstream_relations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeConnection:
        def exec_driver_sql(self, _statement: str) -> None:
            pass

    connection = FakeConnection()
    invariant_checks: list[str] = []
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "get_postgres_engine",
        lambda section: _SingleConnectionEngine(connection),
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "drop_dependent_model_views",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        rebuild_model_views,
        "execute_script_order_on_connection",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "_validate_relation_columns",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "_validate_base_invariants",
        lambda _connection: invariant_checks.append("base"),
    )
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "_validate_feature_invariants",
        lambda _connection: invariant_checks.append("features"),
    )
    rebuild_model_views_checkpointed.rebuild_feature_phase("test")
    rebuild_model_views_checkpointed.rebuild_entry_phase("test")

    assert invariant_checks == ["base", "features"]


def test_checkpointed_model_rebuild_rejects_invalid_phase_ranges() -> None:
    with pytest.raises(ValueError, match="must not come after"):
        rebuild_model_views_checkpointed.rebuild_checkpointed(
            "unused",
            start_at="entry",
            stop_after="base",
        )

    with pytest.raises(ValueError, match="requires --start-at base"):
        rebuild_model_views_checkpointed.rebuild_checkpointed(
            "unused",
            start_at="features",
            rebuild_outage_views=True,
        )


def test_checkpoint_invariant_gate_fails_on_first_invalid_row() -> None:
    class ScalarResult:
        def scalar_one(self) -> bool:
            return True

    class FakeConnection:
        def execute(self, statement: object) -> ScalarResult:
            assert "SELECT EXISTS" in str(statement)
            assert "SELECT 1 FROM broken_relation" in str(statement)
            return ScalarResult()

    with pytest.raises(RuntimeError, match="example invariant"):
        rebuild_model_views_checkpointed._assert_no_invalid_rows(
            FakeConnection(),  # type: ignore[arg-type]
            "example invariant",
            "SELECT 1 FROM broken_relation LIMIT 1",
        )


def test_feature_resume_invariants_reject_duplicate_resource_hour_grain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checks: list[tuple[str, str]] = []
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "_assert_no_invalid_rows",
        lambda _connection, name, statement: checks.append((name, statement)),
    )

    rebuild_model_views_checkpointed._validate_feature_invariants(
        object()  # type: ignore[arg-type]
    )

    duplicate_sql = dict(checks)["analytics.timeseries_features duplicate grain"]
    assert 'GROUP BY resource_eic, "timestamp"' in duplicate_sql
    assert "HAVING count(*) > 1" in duplicate_sql


def test_base_resume_invariants_require_warmup_and_observed_study_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    checks: list[tuple[str, str]] = []
    monkeypatch.setattr(
        rebuild_model_views_checkpointed,
        "_assert_no_invalid_rows",
        lambda _connection, name, statement: checks.append((name, statement)),
    )

    rebuild_model_views_checkpointed._validate_base_invariants(
        object()  # type: ignore[arg-type]
    )

    contract_sql = dict(checks)["analytics.timeseries key and outage-event contract"]
    assert "t.is_history_warmup_hour IS NULL" in contract_sql
    assert "t.is_observed_study_hour IS NULL" in contract_sql
    assert "t.is_history_warmup_hour = t.is_observed_study_hour" in contract_sql
    assert "TIMESTAMPTZ '2015-01-01 00:00:00+01'" in contract_sql
    assert "TIMESTAMPTZ '2016-01-01 00:00:00+01'" in contract_sql

    grid_sql = dict(checks)["analytics.timeseries hourly resource grid"]
    assert "count(*) <> 96432" in grid_sql
    assert "count(*) FILTER (WHERE is_history_warmup_hour) <> 8760" in grid_sql
    assert "count(*) FILTER (WHERE is_observed_study_hour) <> 87672" in grid_sql
    assert "TIMESTAMPTZ '2025-12-31 23:00:00+01'" in grid_sql
    assert 'max("timestamp") FILTER (WHERE is_history_warmup_hour)' in grid_sql
    assert 'min("timestamp") FILTER (WHERE is_observed_study_hour)' in grid_sql

    static_sql = dict(checks)["analytics.timeseries static nominal power"]
    assert "t.opsd_match_level" in static_sql
    assert "identity.opsd_match_level" in static_sql
    assert "t.opsd_match_eic" in static_sql
    assert "identity.opsd_match_eic" in static_sql

    lifecycle_sql = dict(checks)[
        "analytics.timeseries canonical OPSD lifecycle examples"
    ]
    assert "11WD2WILK000286V" in lifecycle_sql
    assert "11WD2WILH0001255" in lifecycle_sql
    assert "DATE '2015-10-30'" in lifecycle_sql
    assert "DATE '1963-01-01'" in lifecycle_sql
    assert "WHERE NOT EXISTS" in lifecycle_sql

    panel_size_sql = dict(checks)["analytics.timeseries frozen panel size"]
    assert "6750240" in panel_size_sql
    assert "<> 70" in panel_size_sql


def test_open_meteo_rebuild_sets_calendar_timezone_before_validation_and_sql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []

    class FakeConnection:
        def exec_driver_sql(self, statement: str) -> None:
            events.append(("driver_sql", statement))

        def execute(self, statement: object) -> None:
            events.append(("execute", str(statement)))

    connection = FakeConnection()
    monkeypatch.setattr(
        rebuild_open_meteo_views,
        "get_postgres_engine",
        lambda section: _SingleConnectionEngine(connection),
    )
    monkeypatch.setattr(
        rebuild_open_meteo_views,
        "build_rebuild_statements",
        lambda _schema, *, with_data: [("create_test", f"SELECT {int(with_data)}")],
    )
    monkeypatch.setattr(
        rebuild_open_meteo_views,
        "validate_required_objects",
        lambda *_args: events.append(("validate_objects", None)),
    )
    monkeypatch.setattr(
        rebuild_open_meteo_views,
        "validate_required_columns",
        lambda *_args: events.append(("validate_columns", None)),
    )
    rebuild_open_meteo_views.execute_rebuild("test", "open_meteo", with_data=True)

    assert events == [
        ("driver_sql", rebuild_open_meteo_views.LOCAL_TIME_ZONE_STATEMENT),
        ("validate_objects", None),
        ("validate_columns", None),
        ("execute", "SELECT 1"),
    ]


def test_open_meteo_refresh_is_atomic_full_chain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[tuple[str, object]] = []

    class FakeConnection:
        def exec_driver_sql(self, statement: str) -> None:
            events.append(("driver_sql", statement))

        def execute(self, statement: object) -> None:
            events.append(("execute", str(statement)))

    connection = FakeConnection()
    monkeypatch.setattr(
        rebuild_open_meteo_views,
        "get_postgres_engine",
        lambda section: _SingleConnectionEngine(connection),
    )
    monkeypatch.setattr(
        rebuild_open_meteo_views,
        "validate_required_objects",
        lambda *_args: events.append(("validate_objects", None)),
    )
    monkeypatch.setattr(
        rebuild_open_meteo_views,
        "validate_required_columns",
        lambda *_args: events.append(("validate_columns", None)),
    )
    rebuild_open_meteo_views.refresh_materialized_views(
        "test",
        "open_meteo",
    )

    assert events[:3] == [
        ("driver_sql", rebuild_open_meteo_views.LOCAL_TIME_ZONE_STATEMENT),
        ("validate_objects", None),
        ("validate_columns", None),
    ]
    assert [event for event in events if event[0] == "execute"] == [
        (
            "execute",
            f'REFRESH MATERIALIZED VIEW "open_meteo"."{view_name}"',
        )
        for view_name in rebuild_open_meteo_views.MATERIALIZED_VIEW_CREATE_ORDER
    ]
