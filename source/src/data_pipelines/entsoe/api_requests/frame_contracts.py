"""Strict DataFrame and PostgreSQL contracts for ENTSO-E writers."""

from __future__ import annotations

from collections.abc import Iterable
import pandas as pd
from sqlalchemy.engine.reflection import Inspector
from sqlalchemy.sql.sqltypes import DateTime

from database.postgres_relations import inspector_get_columns, inspector_has_table


def normalize_column_name(column: object) -> str:
    """Flatten an entsoe-py column label to a stable plain string."""

    if isinstance(column, tuple):
        parts = [str(part).strip() for part in column if part not in ("", None)]
        return "_".join(parts).strip("'\"")
    return str(column).strip().strip("'\"")


def normalize_dataframe_columns(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with normalized entsoe-py column labels."""

    normalized = dataframe.copy()
    normalized.columns = [
        normalize_column_name(column) for column in normalized.columns
    ]
    return normalized


def require_exact_columns(
    columns: Iterable[object],
    expected_columns: Iterable[str],
    *,
    context: str,
) -> None:
    """Require one exact, duplicate-free column contract.

    Args:
        columns: Actual column labels.
        expected_columns: Required column labels.
        context: Human-readable source or target description.

    Raises:
        ValueError: If columns are duplicated, missing, or unexpected.
    """

    actual = [str(column) for column in columns]
    expected = list(expected_columns)
    if len(actual) != len(set(actual)):
        duplicates = sorted({column for column in actual if actual.count(column) > 1})
        raise ValueError(f"{context} contains duplicate columns: {duplicates}.")

    missing = sorted(set(expected).difference(actual))
    unexpected = sorted(set(actual).difference(expected))
    if missing or unexpected:
        raise ValueError(
            f"{context} violates its explicit column contract; "
            f"missing={missing}, unexpected={unexpected}, expected={expected}."
        )


def require_allowed_columns(
    columns: Iterable[object],
    *,
    required_columns: Iterable[str],
    allowed_columns: Iterable[str],
    context: str,
) -> tuple[str, ...]:
    """Validate a contract that permits a documented subset of data columns.

    Args:
        columns: Actual column labels.
        required_columns: Columns that must always be present.
        allowed_columns: Complete set of permitted columns.
        context: Human-readable source description.

    Returns:
        Present allowed columns in their original order.

    Raises:
        ValueError: If required columns are missing or unknown columns occur.
    """

    actual = [str(column) for column in columns]
    if len(actual) != len(set(actual)):
        duplicates = sorted({column for column in actual if actual.count(column) > 1})
        raise ValueError(f"{context} contains duplicate columns: {duplicates}.")

    required = set(required_columns)
    allowed = set(allowed_columns)
    missing = sorted(required.difference(actual))
    unexpected = sorted(set(actual).difference(allowed))
    if missing or unexpected:
        raise ValueError(
            f"{context} violates its explicit column contract; "
            f"missing={missing}, unexpected={unexpected}, allowed={sorted(allowed)}."
        )
    return tuple(column for column in actual if column in allowed)


def require_target_table_contract(
    inspector: Inspector,
    relation_name: str,
    expected_columns: Iterable[str],
    *,
    migration_hint: str | None = None,
    required_non_null_columns: Iterable[str] = (),
    required_timestamptz_columns: Iterable[str] = (),
) -> None:
    """Require an existing PostgreSQL table with the documented exact schema.

    Args:
        inspector: SQLAlchemy inspector for the active database.
        relation_name: Schema-qualified target table name.
        expected_columns: Complete expected table-column contract.
        migration_hint: Optional actionable migration command or filename.

    Raises:
        RuntimeError: If the table does not exist or its columns differ.
    """

    hint = (
        f" Apply {migration_hint} first."
        if migration_hint
        else " Provision the documented schema first."
    )
    non_null_columns = tuple(str(column) for column in required_non_null_columns)
    timestamptz_columns = tuple(str(column) for column in required_timestamptz_columns)
    if not inspector_has_table(inspector, relation_name):
        raise RuntimeError(
            f"Required ENTSO-E target table does not exist: {relation_name}.{hint}"
        )

    reflected_columns = inspector_get_columns(inspector, relation_name)
    actual_columns = [column["name"] for column in reflected_columns]
    try:
        require_exact_columns(
            actual_columns,
            expected_columns,
            context=f"PostgreSQL table {relation_name}",
        )
    except ValueError as exc:
        raise RuntimeError(f"{exc}{hint}") from exc

    reflected_by_name = {str(column["name"]): column for column in reflected_columns}
    unknown_required_columns = sorted(
        (set(non_null_columns) | set(timestamptz_columns)).difference(reflected_by_name)
    )
    if unknown_required_columns:
        raise ValueError(
            f"Target-table validation requested unknown required columns: {unknown_required_columns}."
        )
    nullable_violations = [
        column
        for column in non_null_columns
        if bool(reflected_by_name[column].get("nullable", True))
    ]
    timestamptz_violations = [
        column
        for column in timestamptz_columns
        if not isinstance(reflected_by_name[column].get("type"), DateTime)
        or not bool(reflected_by_name[column]["type"].timezone)
    ]
    if nullable_violations or timestamptz_violations:
        raise RuntimeError(
            f"PostgreSQL table {relation_name} violates its database-owned type/nullability contract; "
            f"nullable_required_non_null={nullable_violations}, "
            f"non_timestamptz={timestamptz_violations}.{hint}"
        )


def normalize_timestamp_column(frame: pd.DataFrame, *, context: str) -> pd.DataFrame:
    """Validate and normalize a unique, timezone-aware timestamp column.

    Args:
        frame: Frame containing an explicit ``timestamp`` column.
        context: Human-readable source description.

    Returns:
        A copy with UTC timestamps.

    Raises:
        ValueError: If timestamps are missing, invalid, or duplicated.
    """

    if "timestamp" not in frame.columns:
        raise ValueError(f"{context} is missing required column 'timestamp'.")
    normalized = frame.copy()
    raw_timestamps = normalized["timestamp"]
    if raw_timestamps.isna().any():
        raise ValueError(f"{context} contains missing timestamps.")
    parsed_values = raw_timestamps.map(pd.Timestamp)
    naive_mask = parsed_values.map(
        lambda value: value.tzinfo is None or value.utcoffset() is None
    )
    if bool(naive_mask.any()):
        examples = raw_timestamps.loc[naive_mask].astype(str).head(5).tolist()
        raise ValueError(
            f"{context} contains timezone-naive timestamps; explicit source offsets are required: {examples}."
        )
    normalized["timestamp"] = pd.to_datetime(raw_timestamps, utc=True, errors="raise")
    duplicated = normalized["timestamp"].duplicated(keep=False)
    if bool(duplicated.any()):
        duplicate_values = (
            normalized.loc[duplicated, "timestamp"].astype(str).unique().tolist()
        )
        raise ValueError(
            f"{context} contains duplicate timestamps: {duplicate_values[:5]}."
        )
    return normalized


def clip_time_index_to_half_open_period(
    frame: pd.DataFrame,
    period_start: pd.Timestamp,
    period_end: pd.Timestamp,
    *,
    context: str,
) -> pd.DataFrame:
    """Normalize a source index to UTC and retain only ``[period_start, period_end)``."""

    if not isinstance(frame.index, pd.DatetimeIndex):
        raise TypeError(f"{context} must use a pandas DatetimeIndex.")
    if period_start.tzinfo is None or period_end.tzinfo is None:
        raise ValueError(f"{context} request bounds must be timezone-aware.")
    normalized_start = period_start.tz_convert("UTC")
    normalized_end = period_end.tz_convert("UTC")
    if normalized_end <= normalized_start:
        raise ValueError(f"{context} period_end must be later than period_start.")
    if frame.index.tz is None:
        raise ValueError(f"{context} contains a timezone-naive DatetimeIndex.")

    normalized = frame.copy()
    normalized.index = frame.index.tz_convert("UTC")
    period_mask = (normalized.index >= normalized_start) & (
        normalized.index < normalized_end
    )
    return normalized.loc[period_mask].copy()
