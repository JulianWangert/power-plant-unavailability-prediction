"""Pure class-imbalance aggregation and summary transformations."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from exploratory_data_analysis.overview.class_imbalance.contracts import (
    COUNT_COLUMNS,
    NO_OUTAGE,
    PLANNED_CLASS_LABEL,
    POSITIVE_CLASS_LABELS,
    PSR_RESOURCE_COUNT_COLUMN,
    STAGE_META_COLUMNS,
    StageDefinition,
)


def aggregate_duplicate_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Aggregate duplicate rows."""
    if frame.empty:
        return frame
    group_columns = [*STAGE_META_COLUMNS, "psr_type", "class_label"]
    aggregations = {column: "sum" for column in COUNT_COLUMNS}
    aggregations[PSR_RESOURCE_COUNT_COLUMN] = "max"
    return (
        frame.groupby(group_columns, as_index=False, dropna=False)
        .agg(aggregations)
        .sort_values(["stage_order", "psr_type", "class_label"], kind="mergesort")
        .reset_index(drop=True)
    )


def aggregate_doc_type_duplicate_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Aggregate doc type duplicate rows."""
    if frame.empty:
        return frame
    group_columns = [*STAGE_META_COLUMNS, "psr_type", "doc_type", "class_label"]
    return (
        frame.groupby(group_columns, as_index=False, dropna=False)[COUNT_COLUMNS]
        .sum()
        .sort_values(
            ["stage_order", "psr_type", "doc_type", "class_label"], kind="mergesort"
        )
        .reset_index(drop=True)
    )


def complete_missing_class_rows(
    frame: pd.DataFrame, definitions: dict[str, StageDefinition]
) -> pd.DataFrame:
    """Handle complete missing class rows."""
    if frame.empty:
        return frame

    completed_rows: list[dict[str, object]] = []
    for stage_key, stage_frame in frame.groupby("stage_key", sort=False, dropna=False):
        definition = definitions.get(str(stage_key))
        if definition is None:
            continue
        metadata = {
            column: stage_frame[column].iloc[0] for column in STAGE_META_COLUMNS
        }
        existing = stage_frame.set_index(["psr_type", "class_label"], drop=False)
        psr_types = sorted(
            stage_frame["psr_type"].dropna().astype(str).unique().tolist()
        )
        psr_resource_counts = (
            stage_frame.groupby("psr_type", dropna=False)[PSR_RESOURCE_COUNT_COLUMN]
            .max()
            .to_dict()
        )
        for psr_type in psr_types:
            for class_label in definition.expected_classes:
                key = (psr_type, class_label)
                if key in existing.index:
                    row = existing.loc[key]
                    if isinstance(row, pd.DataFrame):
                        row = row.iloc[0]
                    completed_rows.append(row.to_dict())
                else:
                    completed_rows.append(
                        {
                            **metadata,
                            "psr_type": psr_type,
                            "class_label": class_label,
                            **{column: 0.0 for column in COUNT_COLUMNS},
                            PSR_RESOURCE_COUNT_COLUMN: psr_resource_counts.get(
                                psr_type, 0.0
                            ),
                        }
                    )

    completed = pd.DataFrame(completed_rows)
    return completed.sort_values(
        ["stage_order", "psr_type", "class_label"], kind="mergesort"
    ).reset_index(drop=True)


def add_distribution_metrics(
    frame: pd.DataFrame, group_columns: list[str]
) -> pd.DataFrame:
    """Add distribution metrics."""
    if frame.empty:
        return frame
    result = frame.copy()
    totals = result.groupby(group_columns, dropna=False)["observation_count"].transform(
        "sum"
    )
    max_counts = result.groupby(group_columns, dropna=False)[
        "observation_count"
    ].transform("max")
    result["total_observation_count"] = totals
    result["row_share_percent"] = np.where(
        totals > 0, result["observation_count"] / totals * 100.0, np.nan
    )
    result["majority_to_class_ratio"] = np.where(
        result["observation_count"] > 0,
        max_counts / result["observation_count"],
        np.nan,
    )
    return result


def build_overall_distribution(by_psr_distribution: pd.DataFrame) -> pd.DataFrame:
    """Build overall distribution."""
    if by_psr_distribution.empty:
        return by_psr_distribution.drop(columns=["psr_type"], errors="ignore")
    group_columns = [*STAGE_META_COLUMNS, "class_label"]
    count_columns = COUNT_COLUMNS
    overall = (
        by_psr_distribution.groupby(group_columns, as_index=False, dropna=False)[
            count_columns
        ]
        .sum()
        .sort_values(["stage_order", "class_label"], kind="mergesort")
        .reset_index(drop=True)
    )
    return add_distribution_metrics(overall, STAGE_META_COLUMNS)


def add_doc_type_distribution_metrics(
    frame: pd.DataFrame, group_columns: list[str]
) -> pd.DataFrame:
    """Add doc type distribution metrics."""
    if frame.empty:
        return frame
    result = frame.copy()
    class_totals = result.groupby(group_columns, dropna=False)[
        "observation_count"
    ].transform("sum")
    result["class_observation_count"] = class_totals
    result["doc_type_share_within_class_percent"] = np.where(
        class_totals > 0,
        result["observation_count"] / class_totals * 100.0,
        np.nan,
    )
    return result


def build_overall_doc_type_distribution(
    by_psr_doc_type_counts: pd.DataFrame,
) -> pd.DataFrame:
    """Build overall doc type distribution."""
    if by_psr_doc_type_counts.empty:
        return by_psr_doc_type_counts.drop(columns=["psr_type"], errors="ignore")
    group_columns = [*STAGE_META_COLUMNS, "doc_type", "class_label"]
    overall = (
        by_psr_doc_type_counts.groupby(group_columns, as_index=False, dropna=False)[
            COUNT_COLUMNS
        ]
        .sum()
        .sort_values(["stage_order", "doc_type", "class_label"], kind="mergesort")
        .reset_index(drop=True)
    )
    return add_doc_type_distribution_metrics(
        overall, [*STAGE_META_COLUMNS, "class_label"]
    )



def _ratio_or_inf(numerator: float, denominator: float) -> float:
    if denominator == 0 and numerator > 0:
        return math.inf
    if denominator == 0:
        return math.nan
    return numerator / denominator


def build_summary(distribution: pd.DataFrame, group_columns: list[str]) -> pd.DataFrame:
    """Build summary."""
    rows: list[dict[str, object]] = []
    if distribution.empty:
        return pd.DataFrame()

    for group_values, group in distribution.groupby(
        group_columns, sort=False, dropna=False
    ):
        if not isinstance(group_values, tuple):
            group_values = (group_values,)
        group_data = dict(zip(group_columns, group_values, strict=False))
        working = group.copy()
        total = float(working["observation_count"].sum())
        if total <= 0:
            continue
        majority = working.sort_values(
            ["observation_count", "class_label"],
            ascending=[False, True],
            kind="mergesort",
        ).iloc[0]
        minority = working.sort_values(
            ["observation_count", "class_label"],
            ascending=[True, True],
            kind="mergesort",
        ).iloc[0]
        positive_count = float(
            working.loc[
                working["class_label"].isin(POSITIVE_CLASS_LABELS), "observation_count"
            ].sum()
        )
        planned_count = float(
            working.loc[
                working["class_label"] == PLANNED_CLASS_LABEL, "observation_count"
            ].sum()
        )
        no_outage_count = float(
            working.loc[working["class_label"] == NO_OUTAGE, "observation_count"].sum()
        )
        resource_eic_count = math.nan
        if PSR_RESOURCE_COUNT_COLUMN in working.columns:
            resource_eic_count = float(working[PSR_RESOURCE_COUNT_COLUMN].max())
        rows.append(
            {
                **group_data,
                "total_observation_count": total,
                "resource_eic_count": resource_eic_count,
                "class_count": int(working["class_label"].nunique()),
                "majority_class": majority["class_label"],
                "majority_count": float(majority["observation_count"]),
                "majority_share_percent": float(majority["observation_count"])
                / total
                * 100.0,
                "minority_class": minority["class_label"],
                "minority_count": float(minority["observation_count"]),
                "minority_share_percent": float(minority["observation_count"])
                / total
                * 100.0,
                "imbalance_ratio_majority_to_minority": _ratio_or_inf(
                    float(majority["observation_count"]),
                    float(minority["observation_count"]),
                ),
                "unplanned_or_positive_count": positive_count,
                "unplanned_or_positive_share_percent": positive_count / total * 100.0,
                "planned_count": planned_count,
                "planned_share_percent": planned_count / total * 100.0,
                "no_outage_count": no_outage_count,
                "no_outage_share_percent": no_outage_count / total * 100.0,
            }
        )

    return (
        pd.DataFrame(rows)
        .sort_values(group_columns, kind="mergesort")
        .reset_index(drop=True)
    )
