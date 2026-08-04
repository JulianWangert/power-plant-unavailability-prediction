"""Tidy-table transformations for input missingness counts."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import numpy as np
import pandas as pd

from exploratory_data_analysis.data_quality.input_missingness.contracts import (
    INPUT_FAMILIES,
    InputFamily,
    ModelInputProfile,
    NativeSourceProfile,
)
from exploratory_data_analysis.data_quality.input_missingness.queries import (
    family_complete_alias,
    family_fully_missing_alias,
    non_null_alias,
)


def missing_percent(missing_count: int, row_count: int) -> float:
    """Return a percentage while preserving an empty population as NaN."""

    if row_count <= 0:
        return float("nan")
    return 100.0 * missing_count / row_count


def _analysis_year(value: object) -> object:
    if pd.isna(value):
        return pd.NA
    return int(value)


def reshape_column_counts(
    raw_counts: pd.DataFrame,
    *,
    columns: tuple[str, ...],
    dataset: str,
    relation: str,
    column_metadata: Mapping[str, Mapping[str, str]] | None = None,
) -> pd.DataFrame:
    """Convert wide SQL non-null counts into a stable long-form table."""

    records: list[dict[str, object]] = []
    metadata = column_metadata or {}
    for row in raw_counts.itertuples(index=False):
        row_values = row._asdict()
        row_count = int(row_values["row_count"])
        for index, column in enumerate(columns):
            non_null_count = int(row_values[non_null_alias(index)])
            missing_count = row_count - non_null_count
            record: dict[str, object] = {
                "dataset": dataset,
                "relation": relation,
                "scope": str(row_values["scope"]),
                "analysis_year": _analysis_year(row_values["analysis_year"]),
                "column": column,
                "row_count": row_count,
                "non_null_count": non_null_count,
                "missing_count": missing_count,
                "missing_percent": missing_percent(missing_count, row_count),
            }
            record.update(metadata.get(column, {}))
            records.append(record)

    result = pd.DataFrame.from_records(records)
    if not result.empty:
        result["analysis_year"] = result["analysis_year"].astype("Int64")
    return result


def central_column_metadata(
    families: Iterable[InputFamily] = INPUT_FAMILIES,
) -> dict[str, dict[str, str]]:
    """Return explicit provenance metadata for central input columns."""

    metadata: dict[str, dict[str, str]] = {}
    for family in families:
        for column in family.columns:
            if column in metadata:
                raise ValueError(
                    f"Central input column '{column}' belongs to multiple families."
                )
            metadata[column] = {
                "family": family.name,
                "family_label": family.label,
                "source_relation": family.source_relation,
                "analysis_role": family.analysis_role,
                "interpretation": family.interpretation,
                "column_role": "input value",
            }
    return metadata


def native_column_metadata(
    profile: NativeSourceProfile,
) -> dict[str, dict[str, str]]:
    """Return key/value roles for one native source profile."""

    keys = set(profile.key_columns)
    return {
        column: {
            "family": profile.name,
            "family_label": profile.label,
            "source_relation": profile.qualified_relation,
            "analysis_role": "native source row",
            "interpretation": profile.interpretation,
            "column_role": "key" if column in keys else "input value",
        }
        for column in profile.columns
    }


def model_column_metadata(
    profile: ModelInputProfile,
) -> dict[str, dict[str, str]]:
    """Return contract metadata for exact model feature columns."""

    return {
        column: {
            "information_set": profile.information_set,
            "model_type": profile.model_type,
            "column_role": "fixed model feature",
        }
        for column in profile.feature_columns
    }


def reshape_family_counts(
    raw_counts: pd.DataFrame,
    *,
    families: tuple[InputFamily, ...] = INPUT_FAMILIES,
    dataset: str,
    relation: str,
    resource_column: str | None = None,
) -> pd.DataFrame:
    """Build complete, partial, and all-fields-missing family counts."""

    records: list[dict[str, object]] = []
    for row in raw_counts.itertuples(index=False):
        row_values = row._asdict()
        row_count = int(row_values["row_count"])
        for index, family in enumerate(families):
            complete_count = int(row_values[family_complete_alias(index)])
            fully_missing_count = int(row_values[family_fully_missing_alias(index)])
            partial_missing_count = row_count - complete_count - fully_missing_count
            if partial_missing_count < 0:
                raise ValueError(
                    f"Negative partial-missing count for family '{family.name}'."
                )
            any_missing_count = row_count - complete_count
            record: dict[str, object] = {
                "dataset": dataset,
                "relation": relation,
                "family": family.name,
                "family_label": family.label,
                "source_relation": family.source_relation,
                "analysis_role": family.analysis_role,
                "interpretation": family.interpretation,
                "row_count": row_count,
                "complete_row_count": complete_count,
                "partial_missing_row_count": partial_missing_count,
                "fully_missing_row_count": fully_missing_count,
                "rows_with_any_missing": any_missing_count,
                "rows_with_any_missing_percent": missing_percent(
                    any_missing_count, row_count
                ),
                "fully_missing_percent": missing_percent(
                    fully_missing_count, row_count
                ),
            }
            if "scope" in row_values:
                record["scope"] = str(row_values["scope"])
            if "analysis_year" in row_values:
                record["analysis_year"] = _analysis_year(row_values["analysis_year"])
            if resource_column is not None:
                record["resource_eic"] = str(row_values[resource_column])
            records.append(record)

    result = pd.DataFrame.from_records(records)
    if "analysis_year" in result.columns:
        result["analysis_year"] = result["analysis_year"].astype("Int64")
    return result


def reshape_model_completeness(
    raw_counts: pd.DataFrame,
    *,
    profile: ModelInputProfile,
) -> pd.DataFrame:
    """Attach model-contract metadata to row-level completeness counts."""

    result = raw_counts.copy()
    result.insert(0, "dataset", profile.dataset)
    result.insert(1, "relation", profile.qualified_relation)
    result.insert(2, "information_set", profile.information_set)
    result.insert(3, "model_type", profile.model_type)
    result.insert(4, "feature_count", len(profile.feature_columns))
    result["analysis_year"] = (
        result["analysis_year"].map(_analysis_year).astype("Int64")
    )
    result["rows_with_any_missing_feature"] = result[
        "rows_with_any_missing_feature"
    ].astype("int64")
    result["row_count"] = result["row_count"].astype("int64")
    result["rows_with_any_missing_feature_percent"] = np.where(
        result["row_count"] > 0,
        100.0 * result["rows_with_any_missing_feature"] / result["row_count"],
        np.nan,
    )
    result["complete_row_count"] = (
        result["row_count"] - result["rows_with_any_missing_feature"]
    )
    return result


def population_counts_match(
    completeness: pd.DataFrame,
    *,
    left_dataset: str,
    right_dataset: str,
) -> bool:
    """Return whether two model views have identical yearly population counts."""

    columns = ["scope", "analysis_year", "row_count"]
    left = (
        completeness.loc[completeness["dataset"] == left_dataset, columns]
        .sort_values(["scope", "analysis_year"], na_position="last")
        .reset_index(drop=True)
    )
    right = (
        completeness.loc[completeness["dataset"] == right_dataset, columns]
        .sort_values(["scope", "analysis_year"], na_position="last")
        .reset_index(drop=True)
    )
    return left.equals(right)


def project_model_feature_missingness(
    canonical: pd.DataFrame,
    *,
    canonical_profile: ModelInputProfile,
    target_profile: ModelInputProfile,
) -> pd.DataFrame:
    """Project shared-column counts from a verified superset model relation."""

    if canonical_profile.information_set != "known_futures":
        raise ValueError("Canonical model feature audit must use known_futures.")
    if canonical_profile.model_type != target_profile.model_type:
        raise ValueError("Canonical and target model types must match.")

    required = set(target_profile.feature_columns)
    available = set(canonical["column"].astype(str))
    missing = sorted(required.difference(available))
    if missing:
        raise ValueError(
            "Canonical audit lacks target features: " + ", ".join(missing[:10])
        )

    projected = canonical.loc[canonical["column"].isin(required)].copy()
    projected["dataset"] = target_profile.dataset
    projected["relation"] = target_profile.qualified_relation
    projected["information_set"] = target_profile.information_set
    projected["model_type"] = target_profile.model_type
    projected["audit_source_relation"] = canonical_profile.qualified_relation
    projected["population_projection"] = (
        "shared SQL row population and shared feature projection"
    )
    order = {
        column: index for index, column in enumerate(target_profile.feature_columns)
    }
    projected["_feature_order"] = projected["column"].map(order)
    projected = projected.sort_values(
        ["scope", "analysis_year", "_feature_order"],
        na_position="last",
    ).drop(columns="_feature_order")
    return projected.reset_index(drop=True)
