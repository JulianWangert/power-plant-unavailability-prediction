"""Timestamp contracts for imports from the external DSEE database."""

from __future__ import annotations

import pandas as pd


def normalize_utc_timestamp_columns(
    dataframe: pd.DataFrame,
    columns: tuple[str, ...],
    *,
    source_label: str,
) -> pd.DataFrame:
    """Return a copy with DSEE UTC-naive timestamps localized to UTC.

    The DSEE writer stores UTC clock values in MySQL ``DATETIME`` columns, which
    do not retain timezone metadata. PostgreSQL ``TIMESTAMPTZ`` writers require
    timezone-aware values so the database session timezone cannot reinterpret
    those clock values.

    Args:
        dataframe: Source frame loaded from the DSEE MySQL database.
        columns: Timestamp columns governed by the DSEE UTC contract.
        source_label: Human-readable source name for validation errors.

    Returns:
        A copy whose selected columns contain timezone-aware UTC timestamps.

    Raises:
        ValueError: If a required timestamp column is missing or contains an
            invalid timestamp.
    """

    missing_columns = [column for column in columns if column not in dataframe.columns]
    if missing_columns:
        raise ValueError(
            f"{source_label} is missing UTC timestamp columns: {missing_columns}."
        )

    normalized = dataframe.copy()
    for column in columns:
        try:
            normalized[column] = pd.to_datetime(
                normalized[column],
                errors="raise",
                utc=True,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"{source_label} contains invalid UTC timestamps in column {column!r}."
            ) from exc
    return normalized
