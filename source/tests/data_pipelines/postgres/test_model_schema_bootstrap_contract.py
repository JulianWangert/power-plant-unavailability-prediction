from __future__ import annotations

from pathlib import Path
import re

import pytest

from data_pipelines.postgres.model_views import rebuild_model_views
from data_pipelines.postgres.model_views import rebuild_model_views_checkpointed


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
BOOTSTRAP_PATH = (
    PROJECT_ROOT
    / "src"
    / "data_pipelines"
    / "postgres"
    / "model_views"
    / "bootstrap_model_schemas.sql"
)


def test_model_schema_bootstrap_is_idempotent_and_non_destructive() -> None:
    sql = BOOTSTRAP_PATH.read_text(encoding="utf-8")

    assert "CREATE SCHEMA IF NOT EXISTS analytics;" in sql
    assert "CREATE SCHEMA IF NOT EXISTS ml;" in sql
    assert (
        re.search(
            r"(?im)^\s*(?:ALTER|DROP|TRUNCATE|INSERT|UPDATE|DELETE|MERGE)\b",
            sql,
        )
        is None
    )
    assert "BEGIN;" not in sql
    assert "COMMIT;" not in sql


def test_model_schema_bootstrap_precedes_every_clean_base_rebuild() -> None:
    bootstrap = rebuild_model_views.MODEL_SCHEMA_BOOTSTRAP_ORDER

    assert bootstrap == ("bootstrap_model_schemas.sql",)
    assert rebuild_model_views.MODEL_VIEW_SCRIPT_ORDER[:1] == bootstrap
    assert rebuild_model_views.PRE_TIMESERIES_SCRIPT_ORDER[:1] == bootstrap
    assert rebuild_model_views_checkpointed.BASE_SCRIPT_ORDER[:1] == bootstrap

    for order in (
        rebuild_model_views.MODEL_VIEW_SCRIPT_ORDER,
        rebuild_model_views.PRE_TIMESERIES_SCRIPT_ORDER,
        rebuild_model_views_checkpointed.BASE_SCRIPT_ORDER,
    ):
        first_analytics_script = min(
            order.index(script_name)
            for script_name in (
                "mv_smard_generation_by_resource_hour.sql",
                "v_timeseries_history_warmup.sql",
            )
            if script_name in order
        )
        assert order.index(bootstrap[0]) < first_analytics_script


def test_model_schema_bootstrap_resolves_from_model_view_directory(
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
        rebuild_model_views.MODEL_SCHEMA_BOOTSTRAP_ORDER,
    )

    assert executed == [
        (
            "bootstrap_model_schemas.sql",
            BOOTSTRAP_PATH.read_text(encoding="utf-8"),
        )
    ]
