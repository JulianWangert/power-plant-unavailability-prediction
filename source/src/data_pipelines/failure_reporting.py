"""Shared helpers for failing batch pipelines after collecting item errors."""

from __future__ import annotations

import re


SENSITIVE_PARAMETER_PATTERN = re.compile(
    r"(?i)(?P<key>securitytoken|api[_-]?key|access[_-]?token|token|password)"
    r"(?:['\"])?"
    r"(?P<separator>\s*(?:=|:|%3d)\s*)"
    r"(?:['\"])?"
    r"(?P<value>[^&\s#'\";,]+)"
)


def redact_sensitive_text(value: object) -> str:
    """Return text with common credential-bearing parameter values removed."""

    return SENSITIVE_PARAMETER_PATTERN.sub(
        lambda match: f"{match.group('key')}{match.group('separator')}[REDACTED]",
        str(value),
    )


def raise_collected_errors(
    operation: str,
    errors: list[str],
    *,
    sample_limit: int = 10,
) -> None:
    """Raise one actionable error after a batch has processed every item."""

    if not errors:
        return
    if sample_limit <= 0:
        raise ValueError("sample_limit must be greater than zero.")

    safe_operation = redact_sensitive_text(operation)
    safe_errors = [redact_sensitive_text(error) for error in errors]
    details = "; ".join(safe_errors[:sample_limit])
    remaining_count = len(errors) - sample_limit
    if remaining_count > 0:
        details = f"{details}; ... and {remaining_count} more"
    raise RuntimeError(f"{safe_operation} failed with {len(errors)} error(s): {details}")
