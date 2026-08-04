"""Exploratory analysis workflow for common."""

from __future__ import annotations

import pandas as pd
from sqlalchemy.engine import Engine

from environment.configloader import get_postgres_engine


NO_OUTAGE = "No outage"
OUTAGE_TYPES = ["Planned maintenance", "Unplanned outage"]
STATUS_ORDER = [NO_OUTAGE, *OUTAGE_TYPES]
STATUS_COLORS = {
    NO_OUTAGE: "#4c78a8",
    "Planned maintenance": "#f4b400",
    "Unplanned outage": "#db4437",
}
DEFAULT_MIN_ANALYSIS_YEAR = 2016
DEFAULT_MAX_ANALYSIS_YEAR = 2025
LOCAL_TIMEZONE = "Europe/Berlin"


def outage_status_value_sql(value_expression: str) -> str:
    """Return the three-class status expression for one business-type value."""

    return f"""
    CASE
        WHEN {value_expression} = 'Planned maintenance' THEN 'Planned maintenance'
        WHEN {value_expression} = 'Unplanned outage' THEN 'Unplanned outage'
        ELSE 'No outage'
    END
    """


def model_hour_end_sql(timestamp_expression: str) -> str:
    """Map a quarter-hour interval start to its enclosing model hour end."""

    return (
        f"date_trunc('hour', {timestamp_expression}, 'UTC') "
        "+ INTERVAL '1 hour'"
    )


def get_target_engine() -> Engine:
    """Return the configured SQLAlchemy engine for the active PostgreSQL backend."""
    return get_postgres_engine()


def normalize_scalar(value: object) -> str:
    """Convert scalar values to stripped strings while handling null values."""
    if pd.isna(value):
        return ""
    return str(value).strip()


def normalize_business_type(value: object) -> str:
    """Map raw outage labels to the three EDA status classes."""
    normalized = normalize_scalar(value)
    if normalized in OUTAGE_TYPES:
        return normalized
    return NO_OUTAGE
