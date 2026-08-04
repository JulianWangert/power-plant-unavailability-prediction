"""Shared categorical normalization and output-name helpers."""

from __future__ import annotations

import re

import pandas as pd


def normalize_category_values(values: pd.Series) -> pd.Series:
    """Normalize categorical values while preserving missing entries."""

    normalized = values.astype("string").str.strip()
    return normalized.mask(normalized == "", pd.NA)


def safe_category_suffix(value: str) -> str:
    """Return a bounded identifier-safe suffix for one category value."""

    suffix = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").lower()
    return suffix[:80] or "value"


def categorical_output_name(
    column: str,
    category: str,
    used_names: set[str],
) -> str:
    """Build a unique one-hot output column name."""

    base_name = f"{column}__{safe_category_suffix(category)}"
    if base_name not in used_names:
        used_names.add(base_name)
        return base_name

    suffix = 2
    while f"{base_name}_{suffix}" in used_names:
        suffix += 1
    name = f"{base_name}_{suffix}"
    used_names.add(name)
    return name
