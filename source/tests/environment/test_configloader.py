from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest


from environment import configloader


def _env_values(entsoe_api_key: str = "test-key") -> dict[str, str]:
    return {
        "DATABASE_ECHO": "false",
        "LOCAL_POSTGRESQL_POWERPLANT_UNAVAILABILITY_URL": "postgresql://user:pass@localhost/db",
        "DSEE_DATABASE_URL": "mysql://user:pass@localhost/source",
        "ENTSOE_API_API_KEY": entsoe_api_key,
        "PEGELONLINE_API_BASE_URL": "https://example.test/api",
        "PEGELONLINE_API_FALLBACK_TIMESPAN": "P7D",
    }


@pytest.fixture(autouse=True)
def clear_config_cache() -> Iterator[None]:
    configloader._load_config.cache_clear()
    yield
    configloader._load_config.cache_clear()


def test_get_config_returns_copy_of_cached_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def fake_parse_dotenv(_path: Path) -> dict[str, str]:
        nonlocal calls
        calls += 1
        return _env_values(entsoe_api_key="cached-key")

    monkeypatch.setattr(configloader, "_parse_dotenv", fake_parse_dotenv)
    monkeypatch.setattr(configloader.os, "environ", {})

    first_config = configloader.get_config()
    first_config.set(configloader.ENTSOE_API_SECTION, "api_key", "mutated-key")

    second_config = configloader.get_config()

    assert calls == 1
    assert second_config.get(configloader.ENTSOE_API_SECTION, "api_key") == "cached-key"


def test_reload_config_rereads_environment_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entsoe_api_key = "first-key"

    def fake_parse_dotenv(_path: Path) -> dict[str, str]:
        return _env_values(entsoe_api_key=entsoe_api_key)

    monkeypatch.setattr(configloader, "_parse_dotenv", fake_parse_dotenv)
    monkeypatch.setattr(configloader.os, "environ", {})

    assert configloader.get_entsoe_api_key() == "first-key"

    entsoe_api_key = "second-key"

    assert configloader.get_entsoe_api_key() == "first-key"
    assert (
        configloader.reload_config().get(configloader.ENTSOE_API_SECTION, "api_key")
        == "second-key"
    )
    assert configloader.get_entsoe_api_key() == "second-key"


def test_named_api_accessors_return_validated_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(configloader, "_parse_dotenv", lambda _path: _env_values())
    monkeypatch.setattr(configloader.os, "environ", {})

    pegelonline_config = configloader.get_pegelonline_api_config()

    assert configloader.get_entsoe_api_key() == "test-key"
    assert pegelonline_config.base_url == "https://example.test/api"
    assert pegelonline_config.fallback_timespan == "P7D"


def test_get_mysql_url_uses_declared_pymysql_driver() -> None:
    config = configloader._build_config_from_env(_env_values())

    assert (
        configloader.get_mysql_url(config=config)
        == "mysql+pymysql://user:pass@localhost/source"
    )


def test_require_config_value_rejects_missing_values() -> None:
    config = configloader._build_config_from_env({})

    with pytest.raises(KeyError, match="api_key"):
        configloader.require_config_value(
            configloader.ENTSOE_API_SECTION,
            "api_key",
            config=config,
        )


def test_get_config_ignores_unrelated_process_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(configloader, "_parse_dotenv", lambda _path: {})
    monkeypatch.setattr(configloader.os, "environ", {"UNRELATED_SETTING": "present"})

    with pytest.raises(FileNotFoundError, match="configuration not found"):
        configloader.get_config()


def test_process_environment_keys_are_case_insensitive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(configloader, "_parse_dotenv", lambda _path: {})
    monkeypatch.setattr(
        configloader.os,
        "environ",
        {"entsoe_api_api_key": "process-key"},
    )

    assert configloader.get_entsoe_api_key() == "process-key"
