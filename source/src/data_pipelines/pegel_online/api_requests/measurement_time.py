"""Timestamp handling for future live PegelOnline measurements."""

from __future__ import annotations

import pandas as pd


def normalize_api_timestamps(values: pd.Series) -> pd.Series:
    """Parse API timestamps as timezone-aware UTC instants."""

    parsed = pd.to_datetime(values, utc=True, errors="coerce")
    if parsed.isna().any():
        invalid = values[parsed.isna()].astype(str).unique().tolist()
        raise ValueError(f"Invalid PegelOnline timestamps: {invalid[:5]}")
    return parsed


def format_api_start(last_timestamp: object, fallback: str) -> str:
    """Format a database timestamptz value for a PegelOnline API request."""

    if last_timestamp is None or pd.isna(last_timestamp):
        return fallback

    timestamp = pd.Timestamp(last_timestamp)
    if timestamp.tzinfo is None:
        raise ValueError(
            "PegelOnline measurement timestamp is timezone-naive; "
            "the database column must be TIMESTAMPTZ."
        )
    return timestamp.isoformat()
