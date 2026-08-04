"""Environment and configuration helper for configloader."""

import configparser
from dataclasses import dataclass
from functools import lru_cache
import os
import re
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine


ENV_FILE_NAME = ".env"

DATABASE_SECTION = "database"
POSTGRES_DEFAULT_SECTION = "local PostgreSQL powerplant_unavailability"
MYSQL_DEFAULT_SECTION = "DSEE_Database"
PEGELONLINE_API_SECTION = "pegelonline_API"
ENTSOE_API_SECTION = "ENTSOE_API"

POSTGRES_URL_PREFIXES = ("postgresql://", "postgresql+", "postgres://")
MYSQL_URL_PREFIXES = ("mysql://", "mysql+")

ENV_MAPPING: dict[str, tuple[str, ...]] = {
    "database": ("echo",),
    "local PostgreSQL powerplant_unavailability": ("url",),
    "pegelonline_API": (
        "base_url",
        "fallback_timespan",
    ),
    "ENTSOE_API": ("api_key",),
    "DSEE_Database": ("url",),
}


@dataclass(frozen=True)
class PegelOnlineApiConfig:
    """Runtime settings for PegelOnline API requests."""

    base_url: str
    fallback_timespan: str


def _to_env_key(section: str, option: str) -> str:
    section_key = re.sub(r"[^A-Za-z0-9]+", "_", section).strip("_").upper()
    option_key = re.sub(r"[^A-Za-z0-9]+", "_", option).strip("_").upper()
    return f"{section_key}_{option_key}"


MAPPED_ENV_KEYS = {
    _to_env_key(section, option)
    for section, options in ENV_MAPPING.items()
    for option in options
}


def _parse_dotenv(dotenv_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}

    if not dotenv_path.exists():
        return values

    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if line.lower().startswith("export "):
            line = line[7:].strip()

        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue

        values[key] = _strip_optional_quotes(value)

    return values


def _build_config_from_env(env_values: dict[str, str]) -> configparser.ConfigParser:
    # URLs often contain percent-encoded values (e.g. %26 in passwords).
    # Disable interpolation so these values are treated as plain text.
    config = configparser.ConfigParser(interpolation=None)

    for section, options in ENV_MAPPING.items():
        config.add_section(section)
        for option in options:
            env_key = _to_env_key(section, option)
            value = env_values.get(env_key)
            if value is not None:
                config.set(section, option, value)

    return config


def _strip_optional_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def _copy_config(config: configparser.ConfigParser) -> configparser.ConfigParser:
    copied_config = configparser.ConfigParser(interpolation=None)
    for section in config.sections():
        copied_config.add_section(section)
        for option, value in config.items(section, raw=True):
            copied_config.set(section, option, value)
    return copied_config


@lru_cache(maxsize=1)
def _load_config() -> configparser.ConfigParser:
    """Build the cached project configuration from `.env` and environment variables."""
    base_dir = Path(__file__).resolve().parent
    env_path = base_dir / ENV_FILE_NAME

    env_values = {
        key.upper(): value
        for key, value in _parse_dotenv(env_path).items()
        if key.upper() in MAPPED_ENV_KEYS
    }
    # Allow process environment variables to override .env values.
    process_values = {
        key.upper(): value
        for key, value in os.environ.items()
        if key.upper() in MAPPED_ENV_KEYS
    }
    env_values.update(process_values)

    if not env_values:
        raise FileNotFoundError(
            f"Environment configuration not found or empty: {env_path}"
        )

    config = _build_config_from_env(env_values)

    if not config.has_option(DATABASE_SECTION, "echo"):
        config.set(DATABASE_SECTION, "echo", "false")

    return config


def get_config() -> configparser.ConfigParser:
    """Return a copy of the cached project configuration."""
    return _copy_config(_load_config())


def reload_config() -> configparser.ConfigParser:
    """Reload the project configuration and return a fresh copy."""
    _load_config.cache_clear()
    return get_config()


def require_config_value(
    section: str,
    option: str,
    *,
    config: configparser.ConfigParser | None = None,
) -> str:
    """Return a required non-empty config value."""
    active_config = config if config is not None else get_config()

    if not active_config.has_section(section):
        raise KeyError(f"Missing section '{section}' in environment configuration.")
    if not active_config.has_option(section, option):
        raise KeyError(f"Missing '{option}' in section '{section}'.")

    value = _strip_optional_quotes(active_config.get(section, option)).strip()
    if not value:
        raise ValueError(f"Missing value for '{option}' in section '{section}'.")
    return value


def get_entsoe_api_key() -> str:
    """Return the configured ENTSO-E API key."""
    return require_config_value(ENTSOE_API_SECTION, "api_key")


def get_pegelonline_api_config() -> PegelOnlineApiConfig:
    """Return the configured PegelOnline API settings."""
    config = get_config()
    return PegelOnlineApiConfig(
        base_url=require_config_value(
            PEGELONLINE_API_SECTION, "base_url", config=config
        ),
        fallback_timespan=require_config_value(
            PEGELONLINE_API_SECTION,
            "fallback_timespan",
            config=config,
        ),
    )


def _require_url(
    section: str,
    allowed_prefixes: tuple[str, ...],
    database_type: str,
    *,
    config: configparser.ConfigParser | None = None,
) -> str:
    url = require_config_value(section, "url", config=config)
    if url.startswith(allowed_prefixes):
        return url
    raise ValueError(
        f"Section '{section}' contains invalid {database_type} URL in 'url'."
    )


def get_postgres_url(
    section: str = POSTGRES_DEFAULT_SECTION,
    *,
    config: configparser.ConfigParser | None = None,
) -> str:
    """Return PostgreSQL URL from a dedicated section URL key."""
    return _require_url(
        section=section,
        allowed_prefixes=POSTGRES_URL_PREFIXES,
        database_type="PostgreSQL",
        config=config,
    )


def get_postgres_engine(
    section: str = POSTGRES_DEFAULT_SECTION, echo: bool | None = None
) -> Engine:
    """Return a SQLAlchemy engine for the configured PostgreSQL section."""
    config = get_config()
    if echo is None:
        echo = config.getboolean("database", "echo", fallback=False)

    return create_engine(get_postgres_url(section=section, config=config), echo=echo)


def get_mysql_url(
    section: str = MYSQL_DEFAULT_SECTION,
    *,
    config: configparser.ConfigParser | None = None,
) -> str:
    """Return a MySQL URL with an explicitly declared project driver."""
    url = _require_url(
        section=section,
        allowed_prefixes=MYSQL_URL_PREFIXES,
        database_type="MySQL",
        config=config,
    )
    if url.startswith("mysql://"):
        return f"mysql+pymysql://{url.removeprefix('mysql://')}"
    return url


def get_mysql_engine(section: str = MYSQL_DEFAULT_SECTION) -> Engine:
    """Return a SQLAlchemy engine for the configured MySQL section."""
    config = get_config()
    return create_engine(get_mysql_url(section=section, config=config))


def _url_status(config: configparser.ConfigParser, section: str) -> str:
    """Return whether a URL is configured without exposing its value."""
    if config.has_section(section) and config.has_option(section, "url"):
        return "configured"
    return "missing"


if __name__ == "__main__":
    cfg = get_config()
    postgres_section = POSTGRES_DEFAULT_SECTION

    print("ConfigLoader loaded. PostgreSQL section ->", postgres_section)
    print(
        "ConfigLoader loaded. PostgreSQL URL status ->",
        _url_status(cfg, postgres_section),
    )
