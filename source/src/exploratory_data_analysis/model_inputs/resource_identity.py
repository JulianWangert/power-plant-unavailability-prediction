"""Analyze EIC resource, generation-unit, OPSD, and SMARD structures.

The workflow binds its cohorts to the published model Parquets, enriches them
from the canonical PostgreSQL relations, and writes thesis-ready descriptive
tables and figures. Identical recorded coordinates are reported as a proxy
only; they are not interpreted as a verified physical plant identifier.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import textwrap

import matplotlib
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection, Engine

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from exploratory_data_analysis.common import get_target_engine
from exploratory_data_analysis.output_contract import (
    EdaOutputLayout,
    eda_output_layout,
)
from model.data_io.contracts import (
    KNOWN_AT_T_PARQUET_PATH,
    KNOWN_AT_T_SMARD_PARQUET_PATH,
    MODEL_DATA_MANIFEST_PATH,
)
from model.data_io.parquet_contract import (
    load_model_data_manifest,
    validate_parquet_file_against_manifest,
)


OUTPUT_LAYOUT = eda_output_layout("model_inputs", "resource_identity")
OUTPUT_DIR = OUTPUT_LAYOUT.root
DEFAULT_BATCH_ROWS = 250_000
DEFAULT_STATEMENT_TIMEOUT_MINUTES = 5
PARQUET_BASELINE_COLUMNS = (
    "resource_eic",
    "lat",
    "lon",
    "psr_type",
    "state",
)
PARQUET_SMARD_COLUMNS = ("resource_eic", "resource_group_id")
TEXT_COLUMNS = {
    "resource_eic",
    "resource_group_id",
    "psr_type",
    "state",
}
EIC_CHARSET = frozenset("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-")
FIGURE_COLORS = {
    "resource": "#4C78A8",
    "unit": "#F58518",
    "coordinate": "#54A24B",
    "smard": "#B279A2",
    "missing": "#9D9D9D",
}
CASE_STUDIES: Mapping[str, tuple[str, ...]] = {
    "Neurath": ("11WD7NEUR-B-KW-B",),
    "Ensdorf": ("11WD7ENSD2SKW1-4", "11WD7ENSD5SKW3-E"),
    "Rheinhafen": ("11WD4DAXLA-2S--6", "11WD4DAXLA-S---T"),
    "Knapsack": ("11WD7KWKN----KW1", "11WD7KWKN1GBL203"),
}
CASE_INTERPRETATIONS: Mapping[str, str] = {
    "Neurath": (
        "One ENTSO-E resource represents several reported generation units."
    ),
    "Ensdorf": (
        "Two model resources have identical recorded coordinates but no final "
        "SMARD grouping."
    ),
    "Rheinhafen": (
        "Two model resources share both identical recorded coordinates and one "
        "final SMARD plant group."
    ),
    "Knapsack": (
        "Two model resources have identical recorded coordinates but remain in "
        "different final SMARD plant groups."
    ),
}


@dataclass(frozen=True)
class DatabaseInputs:
    """Database frames used to enrich the Parquet-defined model cohorts."""

    resource_metadata: pd.DataFrame
    latest_metadata: pd.DataFrame
    opsd_matches: pd.DataFrame
    opsd_components: pd.DataFrame
    accepted_smard_matches: pd.DataFrame
    smard_blocks: pd.DataFrame
    snapshot_metadata: dict[str, str]


@dataclass(frozen=True)
class EicStructureAnalysis:
    """Deterministic tables produced by the EIC structure analysis."""

    resource_mapping: pd.DataFrame
    resource_gen_unit_edges: pd.DataFrame
    gen_units_per_resource_distribution: pd.DataFrame
    exact_coordinate_group_summary: pd.DataFrame
    exact_coordinate_size_distribution: pd.DataFrame
    smard_resource_group_summary: pd.DataFrame
    smard_group_size_distribution: pd.DataFrame
    opsd_match_level_summary: pd.DataFrame
    selected_eic_examples: pd.DataFrame
    cohort_scope_summary: pd.DataFrame
    aggregation_rules: pd.DataFrame


def _require_columns(
    frame: pd.DataFrame,
    required_columns: Iterable[str],
    *,
    source_name: str,
) -> None:
    missing = sorted(set(required_columns).difference(frame.columns))
    if missing:
        raise KeyError(f"{source_name} is missing required columns: {missing}.")


def _normalize_text(series: pd.Series) -> pd.Series:
    normalized = series.astype("string").str.strip()
    return normalized.mask(normalized.eq(""))


def _stable_join(values: Iterable[object], separator: str = " | ") -> str:
    normalized = sorted(
        {
            str(value).strip()
            for value in values
            if not pd.isna(value) and str(value).strip()
        }
    )
    return separator.join(normalized)


def _canonical_hash_scalar(value: object) -> dict[str, str]:
    """Encode one scalar without conflating nulls, text, or scalar types."""

    if pd.isna(value):
        return {"kind": "null"}
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, (datetime, pd.Timestamp)):
        return {
            "kind": f"{type(value).__module__}.{type(value).__qualname__}",
            "value": value.isoformat(),
        }
    return {
        "kind": f"{type(value).__module__}.{type(value).__qualname__}",
        "value": repr(value),
    }


def _dataframe_content_sha256(frame: pd.DataFrame) -> str:
    """Return a typed, row-order-independent digest of one enrichment frame."""

    rows = [
        json.dumps(
            [_canonical_hash_scalar(value) for value in row],
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        for row in frame.itertuples(index=False, name=None)
    ]
    rows.sort()
    canonical = {
        "columns": [
            {"name": str(column), "dtype": str(frame[column].dtype)}
            for column in frame.columns
        ],
        "rows": rows,
    }
    payload = json.dumps(
        canonical,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _eic_object_type(value: object) -> str | None:
    if pd.isna(value):
        return None
    code = str(value).strip()
    return code[2] if len(code) >= 3 else None


def _eic_format_is_valid(value: object) -> bool:
    if pd.isna(value):
        return False
    code = str(value).strip()
    return len(code) == 16 and set(code).issubset(EIC_CHARSET)


def _normalize_static_value(column: str, value: object) -> object:
    if pd.isna(value):
        return None
    if column in TEXT_COLUMNS:
        normalized = str(value).strip()
        return normalized or None
    if isinstance(value, np.generic):
        return value.item()
    return value


def _validate_functional_mapping(
    frame: pd.DataFrame,
    *,
    key_column: str,
    value_column: str,
    source_name: str,
) -> None:
    _require_columns(
        frame,
        (key_column, value_column),
        source_name=source_name,
    )
    populated = frame.dropna(subset=[key_column, value_column]).copy()
    if populated.empty:
        return
    counts = populated.groupby(key_column, sort=True)[value_column].nunique()
    invalid = counts[counts > 1]
    if not invalid.empty:
        examples = invalid.index.astype(str).tolist()[:10]
        raise ValueError(
            f"{source_name} is not a functional {key_column} -> {value_column} "
            f"mapping; conflicting keys include {examples}."
        )


def _one_row_per_key(
    frame: pd.DataFrame,
    *,
    key_column: str,
    source_name: str,
) -> pd.DataFrame:
    deduplicated = frame.drop_duplicates().copy()
    duplicated = deduplicated[key_column].duplicated(keep=False)
    if bool(duplicated.any()):
        examples = sorted(
            deduplicated.loc[duplicated, key_column].astype(str).unique().tolist()
        )[:10]
        raise ValueError(
            f"{source_name} contains multiple rows for {key_column}: {examples}."
        )
    return deduplicated


def load_parquet_resource_snapshot(
    input_path: Path,
    *,
    columns: Sequence[str],
    batch_rows: int = DEFAULT_BATCH_ROWS,
    required_non_null_columns: Sequence[str] = (),
) -> pd.DataFrame:
    """Stream one Parquet and retain one validated static row per resource.

    Args:
        input_path: Published model Parquet path.
        columns: Static columns to retain. ``resource_eic`` is mandatory.
        batch_rows: Maximum number of source rows converted per Arrow batch.
        required_non_null_columns: Static columns that must be populated.

    Returns:
        One row per resource plus its source-row count.
    """

    if batch_rows <= 0:
        raise ValueError("batch_rows must be greater than zero.")
    if "resource_eic" not in columns:
        raise ValueError("columns must include resource_eic.")

    path = Path(input_path)
    parquet_file = pq.ParquetFile(path)
    try:
        missing = sorted(set(columns).difference(parquet_file.schema_arrow.names))
        if missing:
            raise KeyError(f"{path} is missing required columns: {missing}.")

        static_values: dict[str, tuple[object, ...]] = {}
        row_counts: dict[str, int] = {}
        for batch in parquet_file.iter_batches(
            batch_size=batch_rows,
            columns=list(columns),
        ):
            chunk = batch.to_pandas()
            chunk["resource_eic"] = _normalize_text(chunk["resource_eic"])
            if bool(chunk["resource_eic"].isna().any()):
                raise ValueError(f"{path} contains missing or blank resource_eic values.")

            counts = chunk["resource_eic"].value_counts(sort=False)
            for resource_eic, count in counts.items():
                key = str(resource_eic)
                row_counts[key] = row_counts.get(key, 0) + int(count)

            for row in chunk.drop_duplicates().itertuples(index=False, name=None):
                normalized = tuple(
                    _normalize_static_value(column, value)
                    for column, value in zip(columns, row, strict=True)
                )
                resource_eic = normalized[columns.index("resource_eic")]
                if not isinstance(resource_eic, str):
                    raise ValueError(
                        f"{path} contains a non-text resource_eic value: "
                        f"{resource_eic!r}."
                    )
                previous = static_values.get(resource_eic)
                if previous is not None and previous != normalized:
                    raise ValueError(
                        f"{path} contains time-varying values for static resource "
                        f"columns on {resource_eic}: {previous} versus {normalized}."
                    )
                static_values[resource_eic] = normalized
    finally:
        parquet_file.close()

    if not static_values:
        raise ValueError(f"{path} contains no model resources.")

    rows = [
        {
            **dict(zip(columns, values, strict=True)),
            "source_row_count": row_counts[resource_eic],
        }
        for resource_eic, values in sorted(static_values.items())
    ]
    result = pd.DataFrame(rows)
    for column in required_non_null_columns:
        if column not in result.columns:
            raise KeyError(f"{path} is missing required column {column}.")
        if bool(result[column].isna().any()):
            resources = result.loc[result[column].isna(), "resource_eic"].tolist()
            raise ValueError(
                f"{path} contains missing {column} values for resources "
                f"{resources[:10]}."
            )
    return result


def _read_expanding_query(
    connection: Connection,
    query: str,
    *,
    parameter_name: str,
    values: Sequence[str],
) -> pd.DataFrame:
    if not values:
        raise ValueError(f"{parameter_name} must contain at least one value.")
    statement = text(query).bindparams(bindparam(parameter_name, expanding=True))
    return pd.read_sql_query(
        statement,
        connection,
        params={parameter_name: list(values)},
    )


def load_database_inputs(
    engine: Engine,
    *,
    resource_eics: Sequence[str],
    smard_groups: Sequence[str],
    statement_timeout_minutes: int = DEFAULT_STATEMENT_TIMEOUT_MINUTES,
) -> DatabaseInputs:
    """Load all EIC enrichment frames in one repeatable-read snapshot."""

    if statement_timeout_minutes <= 0:
        raise ValueError("statement_timeout_minutes must be greater than zero.")
    resources = tuple(sorted(set(resource_eics)))
    groups = tuple(sorted(set(smard_groups)))
    if not resources:
        raise ValueError("resource_eics must contain at least one value.")

    connection = engine.connect().execution_options(isolation_level="REPEATABLE READ")
    try:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.execute(
                text(
                    "SELECT set_config('statement_timeout', :timeout, true)"
                ),
                {"timeout": f"{statement_timeout_minutes}min"},
            )
            snapshot = pd.read_sql_query(
                text(
                    """
                    SELECT current_database() AS database_name,
                           transaction_timestamp()::text AS transaction_timestamp,
                           txid_current_snapshot()::text AS transaction_snapshot
                    """
                ),
                connection,
            ).iloc[0]

            resource_metadata = _read_expanding_query(
                connection,
                """
                SELECT resource_eic,
                       "MapCode" AS map_code,
                       "MapTypeCode" AS map_type_code,
                       "EIC" AS area_eic,
                       resource_name,
                       resource_location,
                       psr_type,
                       lat::double precision AS lat,
                       lon::double precision AS lon,
                       name_bnetza,
                       city,
                       state,
                       eic_code_plant
                FROM geo.evaluable_power_plant_gauge_station_matches
                WHERE resource_eic IN :resource_eics
                ORDER BY resource_eic
                """,
                parameter_name="resource_eics",
                values=resources,
            )

            latest_metadata = _read_expanding_query(
                connection,
                """
                WITH latest_document AS MATERIALIZED (
                    SELECT DISTINCT ON (metadata.m_rid)
                           metadata.m_rid,
                           metadata.resource_eic,
                           metadata.resource_name,
                           metadata.resource_location,
                           metadata.psr_type,
                           metadata.gen_unit_eic,
                           metadata.gen_unit_name
                    FROM entsoe.unavailability_metadata AS metadata
                    ORDER BY metadata.m_rid,
                             metadata.revision_number DESC NULLS LAST,
                             metadata.created_at DESC NULLS LAST
                )
                SELECT m_rid,
                       resource_eic,
                       resource_name,
                       resource_location,
                       psr_type,
                       gen_unit_eic,
                       gen_unit_name
                FROM latest_document
                WHERE resource_eic IN :resource_eics
                ORDER BY resource_eic, gen_unit_eic, m_rid
                """,
                parameter_name="resource_eics",
                values=resources,
            )

            opsd_matches = _read_expanding_query(
                connection,
                """
                SELECT resource_eic,
                       opsd_match_level,
                       opsd_match_eic,
                       nominal_power_mw::double precision AS nominal_power_mw,
                       nominal_power_mw_source,
                       nominal_power_mw_missing
                FROM geo.evaluable_power_plant_gauge_station_matches
                WHERE resource_eic IN :resource_eics
                ORDER BY resource_eic
                """,
                parameter_name="resource_eics",
                values=resources,
            )

            opsd_components = _read_expanding_query(
                connection,
                """
                SELECT capacity.resource_eic,
                       count(*)::bigint AS opsd_identity_row_count,
                       count(*) FILTER (
                           WHERE opsd.capacity_net_bnetza > 0::numeric
                             AND (opsd.commissioned IS NULL OR opsd.commissioned <= 2016)
                             AND (opsd.shutdown IS NULL OR opsd.shutdown >= 2016)
                       )::bigint AS opsd_capacity_component_count,
                       count(DISTINCT opsd.eic_code_block)::bigint
                           AS opsd_distinct_block_eic_count,
                       sum(opsd.capacity_net_bnetza) FILTER (
                           WHERE opsd.capacity_net_bnetza > 0::numeric
                             AND (opsd.commissioned IS NULL OR opsd.commissioned <= 2016)
                             AND (opsd.shutdown IS NULL OR opsd.shutdown >= 2016)
                       )::double precision AS opsd_component_capacity_sum_2016
                FROM geo.evaluable_power_plant_gauge_station_matches AS capacity
                JOIN geo.opsd_conventional_power_plants_de AS opsd
                  ON (
                       capacity.opsd_match_level = 'plant'
                   AND opsd.eic_code_plant = capacity.opsd_match_eic
                  )
                  OR (
                       capacity.opsd_match_level = 'block'
                   AND opsd.eic_code_block = capacity.opsd_match_eic
                  )
                WHERE capacity.resource_eic IN :resource_eics
                GROUP BY capacity.resource_eic
                ORDER BY capacity.resource_eic
                """,
                parameter_name="resource_eics",
                values=resources,
            )

            accepted_smard_matches = _read_expanding_query(
                connection,
                """
                SELECT geo_resource_eic AS resource_eic,
                       smard_kraftwerk_raw AS accepted_smard_group_id,
                       match_was_overridden,
                       review_note
                FROM smard.accepted_power_plant_name_matches
                WHERE geo_resource_eic IN :resource_eics
                ORDER BY geo_resource_eic
                """,
                parameter_name="resource_eics",
                values=resources,
            )

            if groups:
                smard_blocks = _read_expanding_query(
                    connection,
                    """
                    SELECT "Kraftwerk" AS resource_group_id,
                           "Block" AS block_name
                    FROM smard.power_plant_blocks
                    WHERE "Kraftwerk" IN :smard_groups
                    ORDER BY "Kraftwerk", "Block"
                    """,
                    parameter_name="smard_groups",
                    values=groups,
                )
            else:
                smard_blocks = pd.DataFrame(
                    columns=["resource_group_id", "block_name"]
                )
    finally:
        connection.close()

    return DatabaseInputs(
        resource_metadata=resource_metadata,
        latest_metadata=latest_metadata,
        opsd_matches=opsd_matches,
        opsd_components=opsd_components,
        accepted_smard_matches=accepted_smard_matches,
        smard_blocks=smard_blocks,
        snapshot_metadata={
            "database_name": str(snapshot["database_name"]),
            "transaction_timestamp": str(snapshot["transaction_timestamp"]),
            "transaction_snapshot": str(snapshot["transaction_snapshot"]),
        },
    )


def _prepare_resource_base(
    baseline_resources: pd.DataFrame,
    resource_metadata: pd.DataFrame,
) -> pd.DataFrame:
    _require_columns(
        baseline_resources,
        (*PARQUET_BASELINE_COLUMNS, "source_row_count"),
        source_name="baseline Parquet resource snapshot",
    )
    baseline = baseline_resources.copy()
    for column in ("resource_eic", "psr_type", "state"):
        baseline[column] = _normalize_text(baseline[column])
    baseline["lat"] = pd.to_numeric(baseline["lat"], errors="coerce")
    baseline["lon"] = pd.to_numeric(baseline["lon"], errors="coerce")
    baseline["source_row_count"] = pd.to_numeric(
        baseline["source_row_count"], errors="raise"
    ).astype("int64")
    baseline = _one_row_per_key(
        baseline,
        key_column="resource_eic",
        source_name="baseline Parquet resource snapshot",
    ).rename(
        columns={
            "lat": "model_lat",
            "lon": "model_lon",
            "psr_type": "model_psr_type",
            "state": "model_state",
            "source_row_count": "baseline_model_row_count",
        }
    )

    metadata_columns = (
        "resource_eic",
        "map_code",
        "map_type_code",
        "area_eic",
        "resource_name",
        "resource_location",
        "psr_type",
        "lat",
        "lon",
        "name_bnetza",
        "city",
        "state",
        "eic_code_plant",
    )
    _require_columns(
        resource_metadata,
        metadata_columns,
        source_name="geo resource metadata",
    )
    metadata = resource_metadata.loc[:, metadata_columns].copy()
    for column in set(metadata_columns).difference({"lat", "lon"}):
        metadata[column] = _normalize_text(metadata[column])
    metadata["lat"] = pd.to_numeric(metadata["lat"], errors="coerce")
    metadata["lon"] = pd.to_numeric(metadata["lon"], errors="coerce")
    metadata = _one_row_per_key(
        metadata,
        key_column="resource_eic",
        source_name="geo resource metadata",
    ).rename(
        columns={
            "lat": "geo_lat",
            "lon": "geo_lon",
            "psr_type": "geo_psr_type",
            "state": "geo_state",
        }
    )

    baseline_set = set(baseline["resource_eic"].dropna().astype(str))
    metadata_set = set(metadata["resource_eic"].dropna().astype(str))
    missing_metadata = sorted(baseline_set.difference(metadata_set))
    if missing_metadata:
        raise ValueError(
            "Geo metadata is missing baseline resources: "
            f"{missing_metadata[:10]}."
        )
    metadata = metadata[metadata["resource_eic"].isin(baseline_set)]
    merged = baseline.merge(metadata, on="resource_eic", how="left", validate="1:1")

    for model_column, geo_column, label in (
        ("model_lat", "geo_lat", "latitude"),
        ("model_lon", "geo_lon", "longitude"),
    ):
        null_mismatch = merged[model_column].isna().ne(
            merged[geo_column].isna()
        )
        if bool(null_mismatch.any()):
            resources = merged.loc[null_mismatch, "resource_eic"].tolist()
            raise ValueError(
                f"Parquet and geo {label} missingness differ for resources "
                f"{resources[:10]}."
            )

        comparable = merged[model_column].notna()
        value_mismatch = pd.Series(False, index=merged.index)
        value_mismatch.loc[comparable] = ~np.isclose(
            merged.loc[comparable, model_column],
            merged.loc[comparable, geo_column],
            rtol=0.0,
            atol=1e-10,
        )
        if bool(value_mismatch.any()):
            resources = merged.loc[value_mismatch, "resource_eic"].tolist()
            raise ValueError(
                f"Parquet and geo {label} differ for resources "
                f"{resources[:10]}."
            )

    for model_column, geo_column, label in (
        ("model_psr_type", "geo_psr_type", "psr_type"),
        ("model_state", "geo_state", "state"),
    ):
        null_mismatch = merged[model_column].isna().ne(
            merged[geo_column].isna()
        )
        if bool(null_mismatch.any()):
            resources = merged.loc[null_mismatch, "resource_eic"].tolist()
            raise ValueError(
                f"Parquet and geo {label} missingness differ for resources "
                f"{resources[:10]}."
            )
        comparable = merged[model_column].notna() & merged[geo_column].notna()
        mismatch = comparable & merged[model_column].ne(merged[geo_column])
        if bool(mismatch.any()):
            resources = merged.loc[mismatch, "resource_eic"].tolist()
            raise ValueError(
                f"Parquet and geo {label} differ for resources {resources[:10]}."
            )

    merged["lat"] = merged["model_lat"]
    merged["lon"] = merged["model_lon"]
    merged["psr_type"] = merged["model_psr_type"]
    merged["state"] = merged["model_state"]
    merged["resource_eic_object_type"] = merged["resource_eic"].map(
        _eic_object_type
    )
    merged["resource_eic_format_valid"] = merged["resource_eic"].map(
        _eic_format_is_valid
    )
    merged["area_eic_object_type"] = merged["area_eic"].map(_eic_object_type)
    return merged.drop(
        columns=[
            "model_lat",
            "model_lon",
            "model_psr_type",
            "model_state",
            "geo_lat",
            "geo_lon",
            "geo_psr_type",
            "geo_state",
        ]
    )


def _prepare_unit_graph(
    latest_metadata: pd.DataFrame,
    *,
    resource_eics: set[str],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    required = (
        "m_rid",
        "resource_eic",
        "resource_name",
        "resource_location",
        "psr_type",
        "gen_unit_eic",
        "gen_unit_name",
    )
    _require_columns(
        latest_metadata,
        required,
        source_name="latest ENTSO-E metadata",
    )
    frame = latest_metadata.loc[:, required].copy()
    for column in required:
        frame[column] = _normalize_text(frame[column])
    frame = frame[frame["resource_eic"].isin(resource_eics)].drop_duplicates()

    metadata_audit = (
        frame.groupby("resource_eic", sort=True, dropna=False)
        .agg(
            latest_document_count=("m_rid", "nunique"),
            latest_resource_name_count=("resource_name", "nunique"),
            latest_resource_names=("resource_name", _stable_join),
            latest_resource_location_count=("resource_location", "nunique"),
            latest_resource_locations=("resource_location", _stable_join),
            latest_psr_type_count=("psr_type", "nunique"),
            latest_psr_types=("psr_type", _stable_join),
        )
        .reset_index()
    )

    unit_rows = frame.dropna(subset=["gen_unit_eic"]).copy()
    if unit_rows.empty:
        edges = pd.DataFrame(
            columns=[
                "resource_eic",
                "gen_unit_eic",
                "gen_unit_names",
                "gen_unit_name_count",
                "latest_document_count",
                "gen_unit_resource_count",
                "gen_unit_resource_eics",
                "gen_unit_shared_across_resources",
                "gen_unit_eic_object_type",
                "gen_unit_eic_format_valid",
            ]
        )
    else:
        edges = (
            unit_rows.groupby(
                ["resource_eic", "gen_unit_eic"],
                sort=True,
                dropna=False,
            )
            .agg(
                gen_unit_names=("gen_unit_name", _stable_join),
                gen_unit_name_count=("gen_unit_name", "nunique"),
                latest_document_count=("m_rid", "nunique"),
            )
            .reset_index()
        )
        shared = (
            edges.groupby("gen_unit_eic", sort=True)
            .agg(
                gen_unit_resource_count=("resource_eic", "nunique"),
                gen_unit_resource_eics=("resource_eic", _stable_join),
            )
            .reset_index()
        )
        edges = edges.merge(shared, on="gen_unit_eic", how="left", validate="m:1")
        edges["gen_unit_shared_across_resources"] = (
            edges["gen_unit_resource_count"] > 1
        )
        edges["gen_unit_eic_object_type"] = edges["gen_unit_eic"].map(
            _eic_object_type
        )
        edges["gen_unit_eic_format_valid"] = edges["gen_unit_eic"].map(
            _eic_format_is_valid
        )

    if edges.empty:
        unit_summary = pd.DataFrame(
            columns=[
                "resource_eic",
                "gen_unit_count",
                "gen_unit_eics",
                "gen_unit_names",
                "shared_gen_unit_count",
            ]
        )
    else:
        unit_summary = (
            edges.groupby("resource_eic", sort=True)
            .agg(
                gen_unit_count=("gen_unit_eic", "nunique"),
                gen_unit_eics=("gen_unit_eic", _stable_join),
                gen_unit_names=("gen_unit_names", _stable_join),
                shared_gen_unit_count=(
                    "gen_unit_shared_across_resources",
                    "sum",
                ),
            )
            .reset_index()
        )
    return edges, unit_summary, metadata_audit


def _prepare_opsd_mapping(
    opsd_matches: pd.DataFrame,
    opsd_components: pd.DataFrame,
    *,
    resource_eics: set[str],
) -> pd.DataFrame:
    match_columns = (
        "resource_eic",
        "opsd_match_level",
        "opsd_match_eic",
        "nominal_power_mw",
        "nominal_power_mw_source",
        "nominal_power_mw_missing",
    )
    _require_columns(
        opsd_matches,
        match_columns,
        source_name="canonical OPSD matches",
    )
    matches = opsd_matches.loc[:, match_columns].copy()
    for column in (
        "resource_eic",
        "opsd_match_level",
        "opsd_match_eic",
        "nominal_power_mw_source",
    ):
        matches[column] = _normalize_text(matches[column])
    matches = matches[matches["resource_eic"].isin(resource_eics)]
    matches = _one_row_per_key(
        matches,
        key_column="resource_eic",
        source_name="canonical OPSD matches",
    )
    missing_resources = sorted(
        resource_eics.difference(matches["resource_eic"].dropna().astype(str))
    )
    if missing_resources:
        raise ValueError(
            "Canonical OPSD metadata is missing baseline resources: "
            f"{missing_resources[:10]}."
        )
    invalid_levels = sorted(
        set(matches["opsd_match_level"].dropna().astype(str)).difference(
            {"plant", "block"}
        )
    )
    if invalid_levels:
        raise ValueError(f"Unexpected OPSD match levels: {invalid_levels}.")
    invalid_plant = matches[
        matches["opsd_match_level"].eq("plant")
        & matches["opsd_match_eic"].ne(matches["resource_eic"])
    ]
    if not invalid_plant.empty:
        raise ValueError(
            "Direct OPSD plant matches must use resource_eic as opsd_match_eic."
        )
    invalid_block = matches[
        matches["opsd_match_level"].eq("block")
        & matches["opsd_match_eic"].isna()
    ]
    if not invalid_block.empty:
        raise ValueError("OPSD block matches require a populated opsd_match_eic.")

    component_columns = (
        "resource_eic",
        "opsd_identity_row_count",
        "opsd_capacity_component_count",
        "opsd_distinct_block_eic_count",
        "opsd_component_capacity_sum_2016",
    )
    _require_columns(
        opsd_components,
        component_columns,
        source_name="OPSD component summary",
    )
    components = opsd_components.loc[:, component_columns].copy()
    components["resource_eic"] = _normalize_text(components["resource_eic"])
    components = components[components["resource_eic"].isin(resource_eics)]
    components = _one_row_per_key(
        components,
        key_column="resource_eic",
        source_name="OPSD component summary",
    )
    merged = matches.merge(
        components,
        on="resource_eic",
        how="left",
        validate="1:1",
    )
    for column in (
        "opsd_identity_row_count",
        "opsd_capacity_component_count",
        "opsd_distinct_block_eic_count",
    ):
        merged[column] = (
            pd.to_numeric(merged[column], errors="coerce").fillna(0).astype("int64")
        )
    merged["nominal_power_mw"] = pd.to_numeric(
        merged["nominal_power_mw"], errors="coerce"
    )
    merged["opsd_component_capacity_sum_2016"] = pd.to_numeric(
        merged["opsd_component_capacity_sum_2016"], errors="coerce"
    )
    merged["nominal_power_mw_missing"] = merged[
        "nominal_power_mw_missing"
    ].astype("boolean")
    merged["opsd_match_route"] = merged["opsd_match_level"].fillna("missing")
    merged["opsd_capacity_aggregates_multiple_rows"] = (
        merged["opsd_match_level"].eq("plant")
        & merged["opsd_capacity_component_count"].gt(1)
    )

    comparable = merged[
        merged[["nominal_power_mw", "opsd_component_capacity_sum_2016"]]
        .notna()
        .all(axis=1)
    ]
    mismatch = ~np.isclose(
        comparable["nominal_power_mw"],
        comparable["opsd_component_capacity_sum_2016"],
        rtol=0.0,
        atol=1e-6,
    )
    if bool(mismatch.any()):
        resources = comparable.loc[mismatch, "resource_eic"].tolist()
        raise ValueError(
            "Canonical OPSD capacity differs from the eligible component sum for "
            f"resources {resources[:10]}."
        )
    return merged


def _prepare_smard_mappings(
    smard_resources: pd.DataFrame,
    accepted_smard_matches: pd.DataFrame,
    *,
    resource_eics: set[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    _require_columns(
        smard_resources,
        (*PARQUET_SMARD_COLUMNS, "source_row_count"),
        source_name="SMARD Parquet resource snapshot",
    )
    final_mapping = smard_resources.loc[
        :, [*PARQUET_SMARD_COLUMNS, "source_row_count"]
    ].copy()
    final_mapping["resource_eic"] = _normalize_text(final_mapping["resource_eic"])
    final_mapping["resource_group_id"] = _normalize_text(
        final_mapping["resource_group_id"]
    )
    if bool(final_mapping[["resource_eic", "resource_group_id"]].isna().any().any()):
        raise ValueError("Final SMARD Parquet mapping contains missing identifiers.")
    final_mapping = _one_row_per_key(
        final_mapping,
        key_column="resource_eic",
        source_name="SMARD Parquet resource snapshot",
    ).rename(columns={"source_row_count": "smard_model_row_count"})
    outside = sorted(
        set(final_mapping["resource_eic"].astype(str)).difference(resource_eics)
    )
    if outside:
        raise ValueError(
            f"SMARD Parquet resources are outside the baseline cohort: {outside[:10]}."
        )
    _validate_functional_mapping(
        final_mapping,
        key_column="resource_eic",
        value_column="resource_group_id",
        source_name="SMARD Parquet resource snapshot",
    )

    accepted_columns = (
        "resource_eic",
        "accepted_smard_group_id",
        "match_was_overridden",
        "review_note",
    )
    _require_columns(
        accepted_smard_matches,
        accepted_columns,
        source_name="accepted SMARD matches",
    )
    accepted = accepted_smard_matches.loc[:, accepted_columns].copy()
    for column in ("resource_eic", "accepted_smard_group_id", "review_note"):
        accepted[column] = _normalize_text(accepted[column])
    accepted = accepted[accepted["resource_eic"].isin(resource_eics)]
    accepted = _one_row_per_key(
        accepted,
        key_column="resource_eic",
        source_name="accepted SMARD matches",
    )
    _validate_functional_mapping(
        accepted,
        key_column="resource_eic",
        value_column="accepted_smard_group_id",
        source_name="accepted SMARD matches",
    )

    validation = final_mapping.merge(
        accepted[["resource_eic", "accepted_smard_group_id"]],
        on="resource_eic",
        how="left",
        validate="1:1",
    )
    mismatch = validation["accepted_smard_group_id"].isna() | validation[
        "resource_group_id"
    ].ne(validation["accepted_smard_group_id"])
    if bool(mismatch.any()):
        resources = validation.loc[mismatch, "resource_eic"].tolist()
        raise ValueError(
            "Final SMARD groups do not match the accepted database mapping for "
            f"resources {resources[:10]}."
        )
    return final_mapping, accepted


def _assign_exact_coordinate_groups(
    resource_mapping: pd.DataFrame,
    edges: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    mapping = resource_mapping.copy()
    valid = mapping.dropna(subset=["lat", "lon"]).copy()
    coordinates = (
        valid[["lat", "lon"]]
        .drop_duplicates()
        .sort_values(["lat", "lon"], kind="mergesort")
        .reset_index(drop=True)
    )
    coordinates["exact_coordinate_group_id"] = [
        f"coord_{index:03d}" for index in range(1, len(coordinates) + 1)
    ]
    mapping = mapping.merge(
        coordinates,
        on=["lat", "lon"],
        how="left",
        validate="m:1",
    )

    valid_mapping = mapping.dropna(subset=["exact_coordinate_group_id"]).copy()
    coordinate_summary = (
        valid_mapping.groupby("exact_coordinate_group_id", sort=True)
        .agg(
            lat=("lat", "first"),
            lon=("lon", "first"),
            resource_count=("resource_eic", "nunique"),
            resource_eics=("resource_eic", _stable_join),
            resource_names=("resource_name", _stable_join),
            gen_unit_count_sum=("gen_unit_count", "sum"),
            final_smard_mapped_resource_count=("resource_group_id", "count"),
            final_smard_group_count=("resource_group_id", "nunique"),
            final_smard_group_ids=("resource_group_id", _stable_join),
        )
        .reset_index()
    )

    if edges.empty or coordinate_summary.empty:
        distinct_units = pd.DataFrame(
            columns=["exact_coordinate_group_id", "distinct_gen_unit_count"]
        )
    else:
        edge_coordinates = edges.merge(
            mapping[["resource_eic", "exact_coordinate_group_id"]],
            on="resource_eic",
            how="left",
            validate="m:1",
        ).dropna(subset=["exact_coordinate_group_id"])
        distinct_units = (
            edge_coordinates.groupby("exact_coordinate_group_id", sort=True)[
                "gen_unit_eic"
            ]
            .nunique()
            .rename("distinct_gen_unit_count")
            .reset_index()
        )
    coordinate_summary = coordinate_summary.merge(
        distinct_units,
        on="exact_coordinate_group_id",
        how="left",
        validate="1:1",
    )
    coordinate_summary["distinct_gen_unit_count"] = (
        pd.to_numeric(
            coordinate_summary["distinct_gen_unit_count"], errors="coerce"
        )
        .fillna(0)
        .astype("int64")
    )

    def classify_group(row: pd.Series) -> str:
        mapped = int(row["final_smard_mapped_resource_count"])
        resources = int(row["resource_count"])
        groups = int(row["final_smard_group_count"])
        if mapped == 0:
            return "no_final_smard_mapping"
        if mapped < resources:
            return "partial_final_smard_mapping"
        if groups == 1:
            return "shared_final_smard_group"
        return "different_final_smard_groups"

    coordinate_summary["smard_relationship"] = coordinate_summary.apply(
        classify_group,
        axis=1,
    )
    coordinate_summary["multi_resource_group"] = coordinate_summary[
        "resource_count"
    ].gt(1)

    membership = coordinate_summary[
        [
            "exact_coordinate_group_id",
            "resource_count",
            "resource_eics",
            "smard_relationship",
        ]
    ].rename(
        columns={
            "resource_count": "exact_coordinate_resource_count",
            "resource_eics": "exact_coordinate_resource_eics",
            "smard_relationship": "exact_coordinate_smard_relationship",
        }
    )
    mapping = mapping.merge(
        membership,
        on="exact_coordinate_group_id",
        how="left",
        validate="m:1",
    )
    mapping["exact_coordinate_resource_count"] = (
        pd.to_numeric(
            mapping["exact_coordinate_resource_count"], errors="coerce"
        )
        .fillna(0)
        .astype("int64")
    )
    mapping["identical_coordinates_shared_by_resources"] = mapping[
        "exact_coordinate_resource_count"
    ].gt(1)

    size_distribution = (
        coordinate_summary.groupby("resource_count", sort=True)
        .agg(coordinate_group_count=("exact_coordinate_group_id", "nunique"))
        .reset_index()
        .rename(columns={"resource_count": "resources_per_coordinate_group"})
    )
    size_distribution["represented_resource_count"] = (
        size_distribution["resources_per_coordinate_group"]
        * size_distribution["coordinate_group_count"]
    )
    return mapping, coordinate_summary, size_distribution


def _build_smard_group_tables(
    resource_mapping: pd.DataFrame,
    edges: pd.DataFrame,
    smard_blocks: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    final_resources = resource_mapping.dropna(subset=["resource_group_id"]).copy()
    if final_resources.empty:
        empty_summary = pd.DataFrame(
            columns=[
                "resource_group_id",
                "resource_count",
                "resource_eics",
                "resource_names",
            ]
        )
        empty_distribution = pd.DataFrame(
            columns=["resources_per_smard_group", "smard_group_count"]
        )
        return empty_summary, empty_distribution

    group_summary = (
        final_resources.groupby("resource_group_id", sort=True)
        .agg(
            resource_count=("resource_eic", "nunique"),
            resource_eics=("resource_eic", _stable_join),
            resource_names=("resource_name", _stable_join),
            exact_coordinate_group_count=(
                "exact_coordinate_group_id",
                "nunique",
            ),
            exact_coordinate_group_ids=(
                "exact_coordinate_group_id",
                _stable_join,
            ),
            resources_with_recorded_coordinates=(
                "exact_coordinate_group_id",
                "count",
            ),
            gen_unit_count_sum=("gen_unit_count", "sum"),
        )
        .reset_index()
    )
    group_summary["multi_resource_group"] = group_summary["resource_count"].gt(1)
    group_summary["all_resources_share_exact_coordinates"] = (
        group_summary["exact_coordinate_group_count"].eq(1)
        & group_summary["resources_with_recorded_coordinates"].eq(
            group_summary["resource_count"]
        )
    )

    if edges.empty:
        distinct_units = pd.DataFrame(
            columns=["resource_group_id", "distinct_gen_unit_count"]
        )
    else:
        edge_groups = edges.merge(
            final_resources[["resource_eic", "resource_group_id"]],
            on="resource_eic",
            how="inner",
            validate="m:1",
        )
        distinct_units = (
            edge_groups.groupby("resource_group_id", sort=True)["gen_unit_eic"]
            .nunique()
            .rename("distinct_gen_unit_count")
            .reset_index()
        )
    group_summary = group_summary.merge(
        distinct_units,
        on="resource_group_id",
        how="left",
        validate="1:1",
    )
    group_summary["distinct_gen_unit_count"] = (
        pd.to_numeric(group_summary["distinct_gen_unit_count"], errors="coerce")
        .fillna(0)
        .astype("int64")
    )

    _require_columns(
        smard_blocks,
        ("resource_group_id", "block_name"),
        source_name="SMARD plant blocks",
    )
    blocks = smard_blocks.loc[:, ["resource_group_id", "block_name"]].copy()
    blocks["resource_group_id"] = _normalize_text(blocks["resource_group_id"])
    blocks["block_name"] = _normalize_text(blocks["block_name"])
    blocks = blocks[
        blocks["resource_group_id"].isin(group_summary["resource_group_id"])
    ].drop_duplicates()
    block_summary = (
        blocks.groupby("resource_group_id", sort=True)
        .agg(
            smard_catalog_block_count=("block_name", "nunique"),
            smard_catalog_blocks=("block_name", _stable_join),
        )
        .reset_index()
    )
    group_summary = group_summary.merge(
        block_summary,
        on="resource_group_id",
        how="left",
        validate="1:1",
    )
    group_summary["smard_catalog_block_count"] = (
        pd.to_numeric(
            group_summary["smard_catalog_block_count"], errors="coerce"
        )
        .fillna(0)
        .astype("int64")
    )
    group_summary["smard_catalog_blocks"] = group_summary[
        "smard_catalog_blocks"
    ].fillna("")

    size_distribution = (
        group_summary.groupby("resource_count", sort=True)
        .agg(smard_group_count=("resource_group_id", "nunique"))
        .reset_index()
        .rename(columns={"resource_count": "resources_per_smard_group"})
    )
    size_distribution["represented_resource_count"] = (
        size_distribution["resources_per_smard_group"]
        * size_distribution["smard_group_count"]
    )
    return group_summary, size_distribution


def _build_selected_examples(resource_mapping: pd.DataFrame) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for case_order, (case_name, resource_eics) in enumerate(CASE_STUDIES.items(), 1):
        selected = resource_mapping[
            resource_mapping["resource_eic"].isin(resource_eics)
        ].copy()
        if selected.empty:
            continue
        selected["case_order"] = case_order
        selected["case_name"] = case_name
        selected["case_interpretation"] = CASE_INTERPRETATIONS[case_name]
        resource_order = {eic: index for index, eic in enumerate(resource_eics, 1)}
        selected["resource_order"] = selected["resource_eic"].map(resource_order)
        frames.append(selected)
    if not frames:
        return pd.DataFrame(
            columns=["case_order", "case_name", "resource_order", "resource_eic"]
        )
    return (
        pd.concat(frames, ignore_index=True)
        .sort_values(["case_order", "resource_order"], kind="mergesort")
        .reset_index(drop=True)
    )


def _build_aggregation_rules() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "layer": "ENTSO-E target grain",
                "input_identity": "resource_eic and gen_unit_eic in latest outage documents",
                "transformation": (
                    "Retain model rows and targets at resource_eic x timestamp; "
                    "deduplicate resource-to-unit edges after selecting the latest "
                    "revision of each m_rid."
                ),
                "resulting_use": (
                    "gen_unit_eic is descriptive and supports the strict OPSD block "
                    "fallback; unit rows are not separate model targets."
                ),
                "predictor_fields": (
                    "resource_eic is categorical; gen_unit_eic is excluded"
                ),
            },
            {
                "layer": "OPSD static enrichment",
                "input_identity": "OPSD eic_code_plant or globally unique eic_code_block",
                "transformation": (
                    "Prefer a direct plant EIC and sum positive 2016-active OPSD rows; "
                    "otherwise allow exactly one latest ENTSO-E gen_unit_eic to match "
                    "one globally unique OPSD block."
                ),
                "resulting_use": (
                    "One canonical capacity and lifecycle identity per resource_eic."
                ),
                "predictor_fields": (
                    "nominal_power_mw is included; OPSD identity fields are excluded"
                ),
            },
            {
                "layer": "SMARD generation context",
                "input_identity": "reviewed resource_eic to SMARD Kraftwerk mapping",
                "transformation": (
                    "Sum non-null blocks per plant and UTC quarter-hour, then average "
                    "only complete four-quarter hours."
                ),
                "resulting_use": (
                    "Repeat the plant-hour context on every accepted resource_eic; "
                    "resource_group_id is split metadata and is excluded from predictors."
                ),
                "predictor_fields": (
                    "derived SMARD generation features are included; "
                    "resource_group_id is excluded"
                ),
            },
            {
                "layer": "Exact-coordinate diagnostic",
                "input_identity": "exact exported (lat, lon) pair",
                "transformation": "Group equal recorded coordinate pairs without tolerance.",
                "resulting_use": (
                    "Descriptive co-location proxy only; no resource rows, targets, or "
                    "current partitions are changed."
                ),
                "predictor_fields": (
                    "lat and lon are included; the derived coordinate group is excluded"
                ),
            },
        ]
    )


def analyze_eic_structure(
    *,
    baseline_resources: pd.DataFrame,
    smard_resources: pd.DataFrame,
    resource_metadata: pd.DataFrame,
    latest_metadata: pd.DataFrame,
    opsd_matches: pd.DataFrame,
    opsd_components: pd.DataFrame,
    accepted_smard_matches: pd.DataFrame,
    smard_blocks: pd.DataFrame,
) -> EicStructureAnalysis:
    """Build the complete descriptive EIC structure analysis from source frames."""

    resource_mapping = _prepare_resource_base(
        baseline_resources,
        resource_metadata,
    )
    resource_eics = set(resource_mapping["resource_eic"].dropna().astype(str))
    edges, unit_summary, metadata_audit = _prepare_unit_graph(
        latest_metadata,
        resource_eics=resource_eics,
    )
    resource_mapping = resource_mapping.merge(
        unit_summary,
        on="resource_eic",
        how="left",
        validate="1:1",
    ).merge(
        metadata_audit,
        on="resource_eic",
        how="left",
        validate="1:1",
    )
    resource_mapping["gen_unit_count"] = (
        pd.to_numeric(resource_mapping["gen_unit_count"], errors="coerce")
        .fillna(0)
        .astype("int64")
    )
    resource_mapping["shared_gen_unit_count"] = (
        pd.to_numeric(resource_mapping["shared_gen_unit_count"], errors="coerce")
        .fillna(0)
        .astype("int64")
    )
    for column in ("gen_unit_eics", "gen_unit_names"):
        resource_mapping[column] = resource_mapping[column].fillna("")
    for column in (
        "latest_document_count",
        "latest_resource_name_count",
        "latest_resource_location_count",
        "latest_psr_type_count",
    ):
        resource_mapping[column] = (
            pd.to_numeric(resource_mapping[column], errors="coerce")
            .fillna(0)
            .astype("int64")
        )
    for column in (
        "latest_resource_names",
        "latest_resource_locations",
        "latest_psr_types",
    ):
        resource_mapping[column] = resource_mapping[column].fillna("")
    resource_mapping["unit_structure"] = np.select(
        [
            resource_mapping["gen_unit_count"].eq(0),
            resource_mapping["gen_unit_count"].eq(1),
        ],
        ["no_gen_unit", "single_gen_unit"],
        default="multiple_gen_units",
    )

    opsd = _prepare_opsd_mapping(
        opsd_matches,
        opsd_components,
        resource_eics=resource_eics,
    )
    resource_mapping = resource_mapping.merge(
        opsd,
        on="resource_eic",
        how="left",
        validate="1:1",
    )

    final_smard, accepted_smard = _prepare_smard_mappings(
        smard_resources,
        accepted_smard_matches,
        resource_eics=resource_eics,
    )
    resource_mapping = resource_mapping.merge(
        accepted_smard,
        on="resource_eic",
        how="left",
        validate="1:1",
    ).merge(
        final_smard,
        on="resource_eic",
        how="left",
        validate="1:1",
    )
    resource_mapping["in_baseline_model_cohort"] = True
    resource_mapping["in_final_smard_model_cohort"] = resource_mapping[
        "resource_group_id"
    ].notna()
    resource_mapping["has_accepted_smard_match"] = resource_mapping[
        "accepted_smard_group_id"
    ].notna()
    resource_mapping["smard_model_row_count"] = (
        pd.to_numeric(resource_mapping["smard_model_row_count"], errors="coerce")
        .fillna(0)
        .astype("int64")
    )

    final_group_members = (
        final_smard.groupby("resource_group_id", sort=True)
        .agg(
            smard_resource_count=("resource_eic", "nunique"),
            smard_resource_eics=("resource_eic", _stable_join),
        )
        .reset_index()
    )
    resource_mapping = resource_mapping.merge(
        final_group_members,
        on="resource_group_id",
        how="left",
        validate="m:1",
    )
    resource_mapping["smard_resource_count"] = (
        pd.to_numeric(resource_mapping["smard_resource_count"], errors="coerce")
        .fillna(0)
        .astype("int64")
    )
    resource_mapping["smard_resource_eics"] = resource_mapping[
        "smard_resource_eics"
    ].fillna("")

    resource_mapping, coordinate_summary, coordinate_distribution = (
        _assign_exact_coordinate_groups(resource_mapping, edges)
    )
    smard_group_summary, smard_distribution = _build_smard_group_tables(
        resource_mapping,
        edges,
        smard_blocks,
    )

    unit_distribution = (
        resource_mapping.groupby("gen_unit_count", sort=True)
        .agg(resource_count=("resource_eic", "nunique"))
        .reset_index()
    )
    resource_count = int(resource_mapping["resource_eic"].nunique())
    unit_distribution["resource_share"] = (
        unit_distribution["resource_count"] / resource_count
    )

    opsd_summary = (
        resource_mapping.groupby("opsd_match_route", sort=True)
        .agg(
            resource_count=("resource_eic", "nunique"),
            capacity_component_count=("opsd_capacity_component_count", "sum"),
        )
        .reset_index()
    )
    route_order = pd.CategoricalDtype(
        categories=["plant", "block", "missing"],
        ordered=True,
    )
    opsd_summary["opsd_match_route"] = opsd_summary[
        "opsd_match_route"
    ].astype(route_order)
    opsd_summary = opsd_summary.sort_values(
        "opsd_match_route", kind="mergesort"
    ).reset_index(drop=True)
    opsd_summary["resource_share"] = opsd_summary["resource_count"] / resource_count
    opsd_summary["opsd_match_route"] = opsd_summary[
        "opsd_match_route"
    ].astype("string")

    multi_coordinate_groups = coordinate_summary[
        coordinate_summary["resource_count"] > 1
    ]
    multi_smard_groups = smard_group_summary[
        smard_group_summary["resource_count"] > 1
    ]
    shared_units = edges[edges["gen_unit_shared_across_resources"]]
    scope_summary = pd.DataFrame(
        [
            {
                "baseline_model_row_count": int(
                    resource_mapping["baseline_model_row_count"].sum()
                ),
                "baseline_resource_count": resource_count,
                "resource_gen_unit_edge_count": int(len(edges)),
                "distinct_gen_unit_count": int(edges["gen_unit_eic"].nunique()),
                "shared_gen_unit_count": int(
                    shared_units["gen_unit_eic"].nunique()
                ),
                "gen_unit_edges_with_multiple_names": int(
                    edges["gen_unit_name_count"].gt(1).sum()
                ),
                "resources_without_gen_unit": int(
                    resource_mapping["gen_unit_count"].eq(0).sum()
                ),
                "resources_with_one_gen_unit": int(
                    resource_mapping["gen_unit_count"].eq(1).sum()
                ),
                "resources_with_multiple_gen_units": int(
                    resource_mapping["gen_unit_count"].gt(1).sum()
                ),
                "exact_coordinate_group_count": int(
                    coordinate_summary["exact_coordinate_group_id"].nunique()
                ),
                "exact_coordinate_multi_resource_group_count": int(
                    len(multi_coordinate_groups)
                ),
                "resources_in_multi_coordinate_groups": int(
                    multi_coordinate_groups["resource_count"].sum()
                ),
                "resources_with_missing_coordinates": int(
                    resource_mapping[["lat", "lon"]].isna().any(axis=1).sum()
                ),
                "opsd_plant_match_count": int(
                    resource_mapping["opsd_match_route"].eq("plant").sum()
                ),
                "opsd_block_match_count": int(
                    resource_mapping["opsd_match_route"].eq("block").sum()
                ),
                "opsd_missing_match_count": int(
                    resource_mapping["opsd_match_route"].eq("missing").sum()
                ),
                "opsd_plant_resources_with_multiple_rows": int(
                    resource_mapping[
                        "opsd_capacity_aggregates_multiple_rows"
                    ].sum()
                ),
                "max_opsd_identity_row_count": int(
                    resource_mapping["opsd_identity_row_count"].max()
                ),
                "accepted_smard_resource_count": int(
                    accepted_smard["resource_eic"].nunique()
                ),
                "accepted_smard_group_count": int(
                    accepted_smard["accepted_smard_group_id"].nunique()
                ),
                "accepted_smard_resources_not_in_final_cohort": int(
                    (
                        resource_mapping["has_accepted_smard_match"]
                        & ~resource_mapping["in_final_smard_model_cohort"]
                    ).sum()
                ),
                "final_smard_model_row_count": int(
                    final_smard["smard_model_row_count"].sum()
                ),
                "final_smard_resource_count": int(
                    final_smard["resource_eic"].nunique()
                ),
                "final_smard_group_count": int(
                    final_smard["resource_group_id"].nunique()
                ),
                "final_smard_multi_resource_group_count": int(
                    len(multi_smard_groups)
                ),
                "resources_in_multi_smard_groups": int(
                    multi_smard_groups["resource_count"].sum()
                ),
                "resource_name_variation_count": int(
                    resource_mapping["latest_resource_name_count"].gt(1).sum()
                ),
                "resource_location_variation_count": int(
                    resource_mapping["latest_resource_location_count"].gt(1).sum()
                ),
                "psr_type_variation_count": int(
                    resource_mapping["latest_psr_type_count"].gt(1).sum()
                ),
                "resource_eic_w_type_count": int(
                    resource_mapping["resource_eic_object_type"].eq("W").sum()
                ),
            }
        ]
    )

    selected_examples = _build_selected_examples(resource_mapping)
    return EicStructureAnalysis(
        resource_mapping=resource_mapping.sort_values(
            "resource_eic", kind="mergesort"
        ).reset_index(drop=True),
        resource_gen_unit_edges=edges.sort_values(
            ["resource_eic", "gen_unit_eic"], kind="mergesort"
        ).reset_index(drop=True),
        gen_units_per_resource_distribution=unit_distribution,
        exact_coordinate_group_summary=coordinate_summary,
        exact_coordinate_size_distribution=coordinate_distribution,
        smard_resource_group_summary=smard_group_summary,
        smard_group_size_distribution=smard_distribution,
        opsd_match_level_summary=opsd_summary,
        selected_eic_examples=selected_examples,
        cohort_scope_summary=scope_summary,
        aggregation_rules=_build_aggregation_rules(),
    )


def _save_figure(fig: plt.Figure, output_base: Path) -> None:
    fig.savefig(output_base.with_suffix(".png"), dpi=200, bbox_inches="tight")
    fig.savefig(output_base.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def _plot_grouping_scope(summary: pd.DataFrame, output_dir: Path) -> None:
    row = summary.iloc[0]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.2))
    panels = (
        (
            axes[0],
            ["resource_eic", "Exact-coordinate\ngroups"],
            [
                int(row["baseline_resource_count"]),
                int(row["exact_coordinate_group_count"]),
            ],
            [FIGURE_COLORS["resource"], FIGURE_COLORS["coordinate"]],
            "Full baseline cohort",
        ),
        (
            axes[1],
            ["resource_eic", "SMARD\nresource_group_id"],
            [
                int(row["final_smard_resource_count"]),
                int(row["final_smard_group_count"]),
            ],
            [FIGURE_COLORS["resource"], FIGURE_COLORS["smard"]],
            "Final SMARD cohort",
        ),
    )
    for ax, labels, values, colors, title in panels:
        bars = ax.bar(labels, values, color=colors, edgecolor="white", width=0.62)
        ax.bar_label(bars, padding=3, fontsize=11)
        ax.set_ylim(0, max(values) * 1.18)
        ax.set_ylabel("Count")
        ax.set_title(title)
        ax.grid(True, axis="y", alpha=0.22)
    fig.suptitle("Separate grouping layers used in the analysis", fontsize=14)
    fig.text(
        0.5,
        0.01,
        (
            "Exact coordinates are a descriptive proxy; SMARD groups describe the "
            "reviewed plant-generation mapping. The panels have different cohorts."
        ),
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.06, 1, 0.94))
    _save_figure(fig, output_dir / "grouping_scope_overview")


def _plot_group_size_distributions(
    coordinate_distribution: pd.DataFrame,
    smard_distribution: pd.DataFrame,
    output_dir: Path,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 5.2))
    panels = (
        (
            axes[0],
            coordinate_distribution,
            "resources_per_coordinate_group",
            "coordinate_group_count",
            FIGURE_COLORS["coordinate"],
            "Exact recorded coordinates",
        ),
        (
            axes[1],
            smard_distribution,
            "resources_per_smard_group",
            "smard_group_count",
            FIGURE_COLORS["smard"],
            "Final SMARD groups",
        ),
    )
    for ax, frame, x_column, y_column, color, title in panels:
        bars = ax.bar(
            frame[x_column].astype(str),
            frame[y_column],
            color=color,
            edgecolor="white",
        )
        ax.bar_label(bars, padding=3)
        ax.set_xlabel("resource_eic per group")
        ax.set_ylabel("Groups")
        ax.set_title(title)
        ax.grid(True, axis="y", alpha=0.22)
    fig.suptitle("Group-size distributions", fontsize=14)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    _save_figure(fig, output_dir / "group_size_distributions")


def _plot_opsd_routes(summary: pd.DataFrame, output_dir: Path) -> None:
    labels = {
        "plant": "Direct plant EIC",
        "block": "Strict block fallback",
        "missing": "No canonical match",
    }
    colors = {
        "plant": FIGURE_COLORS["resource"],
        "block": FIGURE_COLORS["unit"],
        "missing": FIGURE_COLORS["missing"],
    }
    routes = summary["opsd_match_route"].astype(str).tolist()
    fig, ax = plt.subplots(figsize=(8.8, 5.3))
    bars = ax.bar(
        [labels[route] for route in routes],
        summary["resource_count"],
        color=[colors[route] for route in routes],
        edgecolor="white",
    )
    ax.bar_label(bars, padding=3)
    ax.set_ylabel("Model resources")
    ax.set_title("Canonical OPSD identity route")
    ax.grid(True, axis="y", alpha=0.22)
    _save_figure(fig, output_dir / "opsd_matching_routes")


def _format_unit_box(row: pd.Series) -> str:
    units = [value.strip() for value in str(row["gen_unit_eics"]).split("|")]
    units = [value for value in units if value]
    if not units:
        return "0 gen_unit_eic"
    return f"{len(units)} gen_unit_eic\n" + "\n".join(units)


def _plot_selected_examples(examples: pd.DataFrame, output_dir: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(16, 11))
    for ax, case_name in zip(axes.flat, CASE_STUDIES, strict=True):
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.axis("off")
        subset = examples[examples["case_name"].eq(case_name)].copy()
        ax.set_title(case_name, loc="left", fontsize=14, fontweight="bold")
        if subset.empty:
            ax.text(0.05, 0.5, "Case resources not present in this cohort.")
            continue
        subset = subset.sort_values("resource_order", kind="mergesort")
        y_positions = (
            [0.57]
            if len(subset) == 1
            else np.linspace(0.72, 0.40, len(subset)).tolist()
        )
        for (_, row), y_position in zip(
            subset.iterrows(), y_positions, strict=True
        ):
            resource_label = str(row["resource_eic"])
            if pd.notna(row.get("resource_name")):
                resource_label += f"\n{str(row['resource_name'])[:32]}"
            ax.text(
                0.02,
                y_position,
                resource_label,
                va="center",
                fontsize=7.5,
                bbox={
                    "boxstyle": "round,pad=0.35",
                    "facecolor": "#D9E8F5",
                    "edgecolor": FIGURE_COLORS["resource"],
                },
            )
            ax.text(
                0.37,
                y_position,
                _format_unit_box(row),
                va="center",
                fontsize=6.5,
                family="monospace",
                bbox={
                    "boxstyle": "round,pad=0.30",
                    "facecolor": "#FDE5CF",
                    "edgecolor": FIGURE_COLORS["unit"],
                },
            )
            smard_label = (
                str(row["resource_group_id"])
                if pd.notna(row["resource_group_id"])
                else "not in final SMARD cohort"
            )
            ax.text(
                0.75,
                y_position,
                "SMARD\n" + "\n".join(textwrap.wrap(smard_label, width=24)),
                va="center",
                fontsize=7,
                bbox={
                    "boxstyle": "round,pad=0.30",
                    "facecolor": "#F0E1ED",
                    "edgecolor": FIGURE_COLORS["smard"],
                },
            )
            ax.annotate(
                "",
                xy=(0.36, y_position),
                xytext=(0.29, y_position),
                arrowprops={"arrowstyle": "->", "color": "#666666"},
            )
            ax.annotate(
                "",
                xy=(0.74, y_position),
                xytext=(0.66, y_position),
                arrowprops={"arrowstyle": "->", "color": "#666666"},
            )

        coordinate_groups = subset["exact_coordinate_group_id"].dropna().nunique()
        missing_coordinate_count = int(
            subset["exact_coordinate_group_id"].isna().sum()
        )
        if (
            len(subset) > 1
            and coordinate_groups == 1
            and missing_coordinate_count == 0
        ):
            coordinate_text = "identical recorded coordinates"
        elif missing_coordinate_count > 0:
            coordinate_text = (
                f"{coordinate_groups} exact-coordinate group(s); "
                f"{missing_coordinate_count} resource(s) without coordinates"
            )
        else:
            coordinate_text = f"{coordinate_groups} exact-coordinate group(s)"
        ax.text(
            0.02,
            0.13,
            "Coordinate diagnostic: " + coordinate_text,
            fontsize=8,
            color=FIGURE_COLORS["coordinate"],
            fontweight="bold",
        )
        ax.text(
            0.02,
            0.05,
            textwrap.fill(CASE_INTERPRETATIONS[case_name], width=92),
            fontsize=7.5,
        )
    fig.suptitle(
        "Selected resource, unit, coordinate, and SMARD mapping structures",
        fontsize=16,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    _save_figure(fig, output_dir / "selected_eic_grouping_examples")


def _markdown_table(frame: pd.DataFrame, columns: Sequence[str]) -> list[str]:
    selected = frame.loc[:, columns]
    header = "| " + " | ".join(columns) + " |"
    separator = "| " + " | ".join("---" for _ in columns) + " |"

    def format_cell(value: object) -> str:
        if pd.isna(value):
            return ""
        return str(value).replace("|", "\\|").replace("\n", " ")

    rows = [
        "| " + " | ".join(format_cell(value) for value in row) + " |"
        for row in selected.itertuples(index=False, name=None)
    ]
    return [header, separator, *rows]


def write_markdown_summary(
    analysis: EicStructureAnalysis,
    output_path: Path,
    *,
    metadata: Mapping[str, object],
) -> None:
    """Write a thesis-oriented Markdown summary of the computed structures."""

    summary = analysis.cohort_scope_summary.iloc[0]
    multi_coordinate = analysis.exact_coordinate_group_summary[
        analysis.exact_coordinate_group_summary["resource_count"] > 1
    ]
    multi_smard = analysis.smard_resource_group_summary[
        analysis.smard_resource_group_summary["resource_count"] > 1
    ]
    shared_units = analysis.resource_gen_unit_edges[
        analysis.resource_gen_unit_edges["gen_unit_shared_across_resources"]
    ].drop_duplicates(subset=["gen_unit_eic"])
    accepted_not_final = analysis.resource_mapping[
        analysis.resource_mapping["has_accepted_smard_match"]
        & ~analysis.resource_mapping["in_final_smard_model_cohort"]
    ]
    lines = [
        "# EIC Resource Structure Analysis",
        "",
        (
            "The model cohort is bound to model-data batch "
            f"`{metadata.get('model_data_batch_id', 'unknown')}`. Database "
            "enrichment is read from the separately recorded repeatable-read "
            "snapshot and content-hashed in `metadata/analysis_metadata.json`; "
            "it is not "
            "jointly versioned with or part of the Parquet batch. The analysis "
            "does not redefine the model target or row grain."
        ),
        "",
        "## Cohort and ENTSO-E unit graph",
        "",
        (
            f"The final baseline cohort contains {int(summary['baseline_resource_count'])} "
            "`resource_eic` values. Latest-revision ENTSO-E documents yield "
            f"{int(summary['resource_gen_unit_edge_count'])} distinct resource-unit "
            f"associations involving {int(summary['distinct_gen_unit_count'])} "
            "distinct `gen_unit_eic` values."
        ),
        "",
        *_markdown_table(
            analysis.gen_units_per_resource_distribution.assign(
                resource_share=lambda frame: frame["resource_share"].map(
                    lambda value: f"{value:.1%}"
                )
            ),
            ("gen_unit_count", "resource_count", "resource_share"),
        ),
        "",
        (
            f"{int(summary['shared_gen_unit_count'])} generation-unit EICs are linked "
            "to more than one resource EIC. The relation is therefore a graph, not "
            "a strict one-to-many hierarchy."
        ),
        "",
    ]
    if not shared_units.empty:
        lines.extend(
            [
                "### Generation-unit EICs shared by resources",
                "",
                *_markdown_table(
                    shared_units,
                    (
                        "gen_unit_eic",
                        "gen_unit_resource_count",
                        "gen_unit_resource_eics",
                    ),
                ),
                "",
            ]
        )
    lines.extend(
        [
            (
                f"{int(summary['gen_unit_edges_with_multiple_names'])} resource-unit "
                "associations have more than one distinct generation-unit label in "
                "the latest documents. All labels are preserved in the edge table "
                "instead of selecting an arbitrary name."
            ),
            "",
            "## Exact recorded coordinates",
            "",
            (
                f"The {int(summary['baseline_resource_count'])} resources form "
                f"{int(summary['exact_coordinate_group_count'])} exact `(lat, lon)` "
                f"groups. {int(summary['exact_coordinate_multi_resource_group_count'])} "
                "groups contain more than one resource, covering "
                f"{int(summary['resources_in_multi_coordinate_groups'])} resources."
            ),
            "",
            (
                "Exact equality is only a descriptive co-location proxy. Coordinates "
                "can be source-dependent or rounded; equal coordinates do not prove one "
                "physical site, and slightly different coordinates do not prove separate "
                "sites. These groups are not used to merge rows or targets."
            ),
            "",
        ]
    )
    if not multi_coordinate.empty:
        lines.extend(
            [
                "### Multi-resource exact-coordinate groups",
                "",
                *_markdown_table(
                    multi_coordinate,
                    (
                        "exact_coordinate_group_id",
                        "resource_count",
                        "resource_eics",
                        "final_smard_group_ids",
                        "smard_relationship",
                    ),
                ),
                "",
            ]
        )

    lines.extend(
        [
            "## OPSD enrichment",
            "",
            (
                f"The canonical OPSD route is a direct plant EIC for "
                f"{int(summary['opsd_plant_match_count'])} resources, a strict "
                f"single-block fallback for {int(summary['opsd_block_match_count'])}, "
                f"and missing for {int(summary['opsd_missing_match_count'])}. "
                f"Among direct matches, "
                f"{int(summary['opsd_plant_resources_with_multiple_rows'])} resources "
                "aggregate more than one eligible OPSD row."
            ),
            "",
            (
                "A direct plant identity always has priority. The block fallback is "
                "permitted only when the latest ENTSO-E documents yield exactly one "
                "generation-unit EIC and that block EIC identifies exactly one OPSD "
                "row globally. The resulting identity is used for static capacity and "
                "lifecycle enrichment, not as a model predictor."
            ),
            "",
            "## SMARD aggregation and final grouping",
            "",
            (
                f"The reviewed database mapping accepts "
                f"{int(summary['accepted_smard_resource_count'])} resources in "
                f"{int(summary['accepted_smard_group_count'])} SMARD plants. After "
                "the model-view completeness filters, the physical SMARD Parquet "
                f"contains {int(summary['final_smard_resource_count'])} resources in "
                f"{int(summary['final_smard_group_count'])} `resource_group_id` groups."
            ),
            "",
            (
                "SMARD block values are summed to a plant-quarter total, and only "
                "complete four-quarter groups are averaged to an hourly plant value. "
                "That plant-level context is then repeated on each accepted resource "
                "EIC; it is not divided among units. `resource_group_id` is excluded "
                "from predictors and keeps resources with the same SMARD series in "
                "one resource-split partition."
            ),
            "",
            (
                "The `smard_catalog_block_count` field is descriptive context from "
                "the source-wide SMARD block catalogue. It does not establish that "
                "every listed block contributed a non-null value to every complete "
                "model hour."
            ),
            "",
        ]
    )
    if not accepted_not_final.empty:
        lines.extend(
            [
                (
                    f"{int(summary['accepted_smard_resources_not_in_final_cohort'])} "
                    "accepted resource does not enter the final SMARD Parquet after "
                    "the row-eligibility and complete-history filters. This is a cohort "
                    "filtering result, not a rejected SMARD match."
                ),
                "",
                *_markdown_table(
                    accepted_not_final,
                    (
                        "resource_eic",
                        "resource_name",
                        "accepted_smard_group_id",
                    ),
                ),
                "",
            ]
        )
    if not multi_smard.empty:
        lines.extend(
            [
                "### Multi-resource final SMARD groups",
                "",
                *_markdown_table(
                    multi_smard,
                    (
                        "resource_group_id",
                        "resource_count",
                        "resource_eics",
                        "exact_coordinate_group_count",
                        "smard_catalog_block_count",
                    ),
                ),
                "",
            ]
        )

    lines.extend(
        [
            "## Thesis-ready interpretation",
            "",
            (
                f"The final model population comprises "
                f"{int(summary['baseline_resource_count'])} ENTSO-E resource EICs, "
                f"which are linked to {int(summary['distinct_gen_unit_count'])} "
                "distinct generation-unit EICs through "
                f"{int(summary['resource_gen_unit_edge_count'])} associations. The "
                "mapping is not one-to-one: individual resources may summarize "
                "several reported generation units, while a small number of unit EICs "
                "occur under multiple resource EICs. Model observations and outage "
                "targets nevertheless remain at the `(resource_eic, timestamp)` "
                "grain. OPSD information is reduced to one canonical resource-level "
                "capacity and lifecycle identity. SMARD generation is first aggregated "
                "from blocks to plant-hour values and then supplied as shared context "
                "to the mapped resource EICs; its plant identifier is used exclusively "
                "for grouped splitting."
            ),
            "",
            "## Output files",
            "",
            "- Compact result tables are stored in `tables/`.",
            "- Row-level mappings are stored in `intermediates/`.",
            "- Provenance JSON is stored in `metadata/`.",
            (
                "- Every figure is available as a 200 dpi PNG and vector PDF "
                "in `figures/`."
            ),
            (
                "- `intermediates/resource_identity_mapping.csv` contains one "
                "row per baseline resource."
            ),
            (
                "- `intermediates/resource_gen_unit_edges.csv` preserves the "
                "many-to-many unit graph."
            ),
            "",
        ]
    )
    output_path.write_text("\n".join(lines), encoding="utf-8")


def write_analysis_outputs(
    analysis: EicStructureAnalysis,
    *,
    output_dir: Path,
    metadata: Mapping[str, object],
) -> None:
    """Persist all deterministic tables, figures, and provenance metadata."""

    layout = EdaOutputLayout.for_root(
        Path(output_dir),
        domain="model_inputs",
        workflow="resource_identity",
    )
    tables = {
        "shared_gen_unit_summary.csv": analysis.resource_gen_unit_edges[
            analysis.resource_gen_unit_edges["gen_unit_shared_across_resources"]
        ][
            [
                "gen_unit_eic",
                "gen_unit_resource_count",
                "gen_unit_resource_eics",
                "gen_unit_eic_object_type",
                "gen_unit_eic_format_valid",
            ]
        ].drop_duplicates(subset=["gen_unit_eic"]),
        "gen_units_per_resource_distribution.csv": (
            analysis.gen_units_per_resource_distribution
        ),
        "exact_coordinate_group_summary.csv": (
            analysis.exact_coordinate_group_summary
        ),
        "exact_coordinate_size_distribution.csv": (
            analysis.exact_coordinate_size_distribution
        ),
        "smard_resource_group_summary.csv": analysis.smard_resource_group_summary,
        "smard_group_size_distribution.csv": (
            analysis.smard_group_size_distribution
        ),
        "opsd_match_level_summary.csv": analysis.opsd_match_level_summary,
        "selected_eic_examples.csv": analysis.selected_eic_examples,
        "cohort_scope_summary.csv": analysis.cohort_scope_summary,
        "aggregation_rules.csv": analysis.aggregation_rules,
        "accepted_smard_not_in_final_cohort.csv": analysis.resource_mapping[
            analysis.resource_mapping["has_accepted_smard_match"]
            & ~analysis.resource_mapping["in_final_smard_model_cohort"]
        ][
            [
                "resource_eic",
                "resource_name",
                "accepted_smard_group_id",
                "baseline_model_row_count",
                "match_was_overridden",
                "review_note",
            ]
        ],
    }
    detail_tables = {
        "resource_identity_mapping.csv": analysis.resource_mapping,
        "resource_gen_unit_edges.csv": analysis.resource_gen_unit_edges,
    }

    layout.cleanup_from_manifest()
    layout.prepare()
    for file_name, frame in tables.items():
        frame.to_csv(layout.tables / file_name, index=False)
    for file_name, frame in detail_tables.items():
        frame.to_csv(layout.intermediates / file_name, index=False)

    (layout.metadata / "analysis_metadata.json").write_text(
        json.dumps(
            dict(metadata),
            indent=2,
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    write_markdown_summary(
        analysis,
        layout.reports / "resource_identity_summary.md",
        metadata=metadata,
    )
    _plot_grouping_scope(analysis.cohort_scope_summary, layout.figures)
    _plot_group_size_distributions(
        analysis.exact_coordinate_size_distribution,
        analysis.smard_group_size_distribution,
        layout.figures,
    )
    _plot_opsd_routes(analysis.opsd_match_level_summary, layout.figures)
    _plot_selected_examples(analysis.selected_eic_examples, layout.figures)
    scope = analysis.cohort_scope_summary.iloc[0]
    layout.finalize(
        generator=__name__,
        metadata={
            "model_data_batch_id": str(
                metadata.get("model_data_batch_id", "unknown")
            ),
            "baseline_resource_count": int(scope["baseline_resource_count"]),
            "final_smard_resource_count": int(
                scope["final_smard_resource_count"]
            ),
        },
    )


def run_eic_resource_structure_analysis(
    *,
    baseline_parquet: Path = KNOWN_AT_T_PARQUET_PATH,
    smard_parquet: Path = KNOWN_AT_T_SMARD_PARQUET_PATH,
    manifest_path: Path = MODEL_DATA_MANIFEST_PATH,
    output_dir: Path = OUTPUT_DIR,
    batch_rows: int = DEFAULT_BATCH_ROWS,
    statement_timeout_minutes: int = DEFAULT_STATEMENT_TIMEOUT_MINUTES,
    engine: Engine | None = None,
) -> EicStructureAnalysis:
    """Run the EIC structure workflow against one published model-data batch."""

    baseline_path = Path(baseline_parquet)
    smard_path = Path(smard_parquet)
    manifest = Path(manifest_path)
    baseline_entry = validate_parquet_file_against_manifest(
        baseline_path,
        manifest,
    )
    smard_entry = validate_parquet_file_against_manifest(
        smard_path,
        manifest,
    )
    manifest_data = load_model_data_manifest(manifest)

    baseline_resources = load_parquet_resource_snapshot(
        baseline_path,
        columns=PARQUET_BASELINE_COLUMNS,
        batch_rows=batch_rows,
    )
    smard_resources = load_parquet_resource_snapshot(
        smard_path,
        columns=PARQUET_SMARD_COLUMNS,
        batch_rows=batch_rows,
        required_non_null_columns=("resource_group_id",),
    )

    owns_engine = engine is None
    database_engine = get_target_engine() if engine is None else engine
    try:
        database_inputs = load_database_inputs(
            database_engine,
            resource_eics=baseline_resources["resource_eic"].astype(str).tolist(),
            smard_groups=smard_resources["resource_group_id"].astype(str).tolist(),
            statement_timeout_minutes=statement_timeout_minutes,
        )
    finally:
        if owns_engine:
            database_engine.dispose()

    database_enrichment_frames = {
        "resource_metadata": database_inputs.resource_metadata,
        "latest_metadata": database_inputs.latest_metadata,
        "opsd_matches": database_inputs.opsd_matches,
        "opsd_components": database_inputs.opsd_components,
        "accepted_smard_matches": database_inputs.accepted_smard_matches,
        "smard_blocks": database_inputs.smard_blocks,
    }
    database_enrichment_inputs = {
        name: {
            "row_count": int(len(frame)),
            "columns": [str(column) for column in frame.columns],
            "content_sha256": _dataframe_content_sha256(frame),
        }
        for name, frame in database_enrichment_frames.items()
    }

    analysis = analyze_eic_structure(
        baseline_resources=baseline_resources,
        smard_resources=smard_resources,
        resource_metadata=database_inputs.resource_metadata,
        latest_metadata=database_inputs.latest_metadata,
        opsd_matches=database_inputs.opsd_matches,
        opsd_components=database_inputs.opsd_components,
        accepted_smard_matches=database_inputs.accepted_smard_matches,
        smard_blocks=database_inputs.smard_blocks,
    )
    metadata: dict[str, object] = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "model_data_batch_id": manifest_data["batch_id"],
        "manifest_path": str(manifest.absolute()),
        "baseline_parquet": str(baseline_path.absolute()),
        "baseline_manifest_row_count": int(baseline_entry["row_count"]),
        "smard_parquet": str(smard_path.absolute()),
        "smard_manifest_row_count": int(smard_entry["row_count"]),
        "parquet_batch_rows": int(batch_rows),
        "database_snapshot": database_inputs.snapshot_metadata,
        "database_enrichment_not_part_of_parquet_batch": True,
        "database_enrichment_inputs": database_enrichment_inputs,
        "database_enrichment_contract": (
            "The resource cohorts are bound to the manifest-validated Parquet "
            "batch. Enrichment is read from one separately recorded read-only "
            "database snapshot; its input frames are content-hashed here but are "
            "not jointly versioned with the Parquet export."
        ),
        "source_relations": [
            "entsoe.unavailability_metadata",
            "geo.evaluable_power_plant_gauge_station_matches",
            "geo.opsd_conventional_power_plants_de",
            "smard.accepted_power_plant_name_matches",
            "smard.power_plant_blocks",
        ],
        "latest_revision_rule": (
            "DISTINCT ON (m_rid), ordered by revision_number DESC NULLS LAST "
            "and created_at DESC NULLS LAST"
        ),
        "coordinate_group_definition": (
            "Exact equality of non-null lat and lon exported in the baseline "
            "Parquet; descriptive proxy only, not a verified plant_site_group_id."
        ),
        "smard_group_definition": (
            "resource_group_id from the physical final SMARD Parquet after all "
            "model-view completeness filters"
        ),
    }
    write_analysis_outputs(analysis, output_dir=Path(output_dir), metadata=metadata)
    print(f"EIC resource-structure analysis written to {Path(output_dir).resolve()}")
    return analysis


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the EIC structure workflow."""

    parser = argparse.ArgumentParser(
        description=(
            "Analyze resource_eic, gen_unit_eic, OPSD, coordinate, and SMARD "
            "group structures for the published model cohort."
        )
    )
    parser.add_argument(
        "--baseline-parquet",
        type=Path,
        default=KNOWN_AT_T_PARQUET_PATH,
    )
    parser.add_argument(
        "--smard-parquet",
        type=Path,
        default=KNOWN_AT_T_SMARD_PARQUET_PATH,
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=MODEL_DATA_MANIFEST_PATH,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="Workflow root for canonical figures, tables, reports, and metadata.",
    )
    parser.add_argument("--batch-rows", type=int, default=DEFAULT_BATCH_ROWS)
    parser.add_argument(
        "--statement-timeout-minutes",
        type=int,
        default=DEFAULT_STATEMENT_TIMEOUT_MINUTES,
    )
    return parser.parse_args()


def main() -> None:
    """Run the command-line EIC resource-structure analysis."""

    args = parse_args()
    run_eic_resource_structure_analysis(
        baseline_parquet=args.baseline_parquet,
        smard_parquet=args.smard_parquet,
        manifest_path=args.manifest,
        output_dir=args.output_dir,
        batch_rows=args.batch_rows,
        statement_timeout_minutes=args.statement_timeout_minutes,
    )


if __name__ == "__main__":
    main()
