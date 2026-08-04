"""Extend the published onset figures with compact and historical-rate benchmarks.

This is a publication-only bridge.  It consumes the already published,
hash-bound thesis provenance rather than reopening the central model audit,
then joins the separately audited 36-cell historical-rate benchmark.  The
learned-model inventory and its source artefacts remain unchanged.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import tempfile

import numpy as np
import pandas as pd

from model.analyze_ml_models.generate_thesis_result_figures import (
    FULL_START_SERIES_WITH_COMPACT_AND_RATE,
    SMARD_START_SERIES_WITH_RATE,
    _plot_start_average_precision,
    _plot_start_mcc,
)
from model.data_io.contracts import START_TARGET_COLUMNS
from model.run_generation_contract import sha256_file


PROJECT_ROOT = Path(__file__).resolve().parents[3]
WORKSPACE_ROOT = PROJECT_ROOT.parent
DEFAULT_PUBLISHED_CSV = (
    WORKSPACE_ROOT
    / "Thesis"
    / "figure_provenance"
    / "known_at_t_thesis_result_figures_provenance.csv"
)
DEFAULT_PUBLISHED_JSON = DEFAULT_PUBLISHED_CSV.with_suffix(".json")
DEFAULT_RATE_CSV = (
    PROJECT_ROOT / "outputs" / "thesis_figures" / "historical_rate_benchmark.csv"
)
DEFAULT_RATE_JSON = DEFAULT_RATE_CSV.with_suffix(".json")
DEFAULT_OUTPUT_DIR = (
    PROJECT_ROOT / "outputs" / "thesis_figures" / "historical_rate_publication_figures"
)

PUBLICATION_EXTENSION_CONTRACT_VERSION = 2
PUBLISHED_THESIS_PROVENANCE_CONTRACT_VERSION = 3
HISTORICAL_RATE_BENCHMARK_CONTRACT_VERSION = 2
PROVENANCE_CSV_FILENAME = "historical_rate_publication_figures_provenance.csv"
PROVENANCE_JSON_FILENAME = "historical_rate_publication_figures_provenance.json"

FULL_AP_ID = "baseline_start_average_precision"
FULL_MCC_ID = "baseline_start_mcc"
SMARD_DELTA_ID = "lightgbm_smard_vs_paired_baseline_start_deltas"
SMARD_AP_ID = "smard_cohort_start_average_precision"
SMARD_MCC_ID = "smard_cohort_start_mcc"
FIGURE_IDS = (FULL_AP_ID, FULL_MCC_ID, SMARD_AP_ID, SMARD_MCC_ID)
FIGURE_ROW_COUNTS = {
    FULL_AP_ID: 72,
    FULL_MCC_ID: 72,
    SMARD_AP_ID: 54,
    SMARD_MCC_ID: 54,
}
SPLITS = ("time", "resource_eic")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class HistoricalRatePublicationFigureError(RuntimeError):
    """Raised when a publication source violates its immutable contract."""


@dataclass(frozen=True)
class PublishedSource:
    frame: pd.DataFrame
    csv_path: Path
    json_path: Path
    csv_sha256: str
    json_sha256: str


@dataclass(frozen=True)
class RateSource:
    frame: pd.DataFrame
    metadata: dict[str, object]
    csv_path: Path
    json_path: Path
    csv_sha256: str
    json_sha256: str


def _regular_file(path: Path, *, label: str) -> Path:
    path = path.expanduser()
    if path.is_symlink():
        raise HistoricalRatePublicationFigureError(
            f"{label} must not be a symlink: {path}"
        )
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise HistoricalRatePublicationFigureError(f"Missing {label}: {path}") from exc
    if not resolved.is_file():
        raise HistoricalRatePublicationFigureError(f"{label} is not a file: {resolved}")
    return resolved


def _read_final_json(
    path: Path, *, label: str, contract_version: int
) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise HistoricalRatePublicationFigureError(
                    f"{label} contains duplicate key {key!r}: {path}"
                )
            value[key] = item
        return value

    try:
        payload = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=reject_duplicates,
        )
    except (OSError, json.JSONDecodeError) as exc:
        raise HistoricalRatePublicationFigureError(
            f"Cannot read {label}: {path}"
        ) from exc
    if not isinstance(payload, dict):
        raise HistoricalRatePublicationFigureError(
            f"{label} must contain a JSON object."
        )
    if payload.get("status") != "final":
        raise HistoricalRatePublicationFigureError(f"{label} is not final.")
    if payload.get("contract_version") != contract_version:
        raise HistoricalRatePublicationFigureError(
            f"{label} contract mismatch: expected {contract_version}, "
            f"found {payload.get('contract_version')!r}."
        )
    return payload


def _strict_boolean(value: object, *, label: str) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    normalised = str(value).strip().lower()
    if normalised == "true":
        return True
    if normalised == "false":
        return False
    raise HistoricalRatePublicationFigureError(
        f"{label} is not a strict boolean: {value!r}."
    )


def _normalise_grid(frame: pd.DataFrame, *, label: str) -> pd.DataFrame:
    required = {
        "split_strategy",
        "target_column",
        "target_window",
        "horizon_index",
    }
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise HistoricalRatePublicationFigureError(f"{label} lacks columns: {missing}")
    result = frame.copy()
    horizons = pd.to_numeric(result["horizon_index"], errors="raise")
    if not np.equal(horizons, np.floor(horizons)).all():
        raise HistoricalRatePublicationFigureError(
            f"{label} has non-integer horizon indices."
        )
    result["horizon_index"] = horizons.astype(int)
    expected_target = {
        index: target for index, target in enumerate(START_TARGET_COLUMNS)
    }
    start_mask = (
        result["target_group"].eq("start")
        if "target_group" in result.columns
        else pd.Series(True, index=result.index)
    )
    bad_target = result.loc[
        start_mask
        & result.apply(
            lambda row: (
                expected_target.get(int(row["horizon_index"])) != row["target_column"]
            ),
            axis=1,
        )
    ]
    if not bad_target.empty:
        raise HistoricalRatePublicationFigureError(
            f"{label} has target/horizon mismatches."
        )
    if not set(result["split_strategy"]).issubset(SPLITS):
        raise HistoricalRatePublicationFigureError(f"{label} has unsupported splits.")
    return result


def _assert_sha_column(frame: pd.DataFrame, column: str, *, label: str) -> None:
    if column not in frame.columns:
        raise HistoricalRatePublicationFigureError(f"{label} lacks {column}.")
    values = frame[column].astype("string")
    if values.isna().any() or not values.str.fullmatch(SHA256_PATTERN).all():
        raise HistoricalRatePublicationFigureError(
            f"{label} has missing or invalid {column} values."
        )


def _assert_nonempty_column(frame: pd.DataFrame, column: str, *, label: str) -> None:
    if column not in frame.columns:
        raise HistoricalRatePublicationFigureError(f"{label} lacks {column}.")
    values = frame[column].astype("string")
    if values.isna().any() or values.str.strip().eq("").any():
        raise HistoricalRatePublicationFigureError(
            f"{label} has missing or empty {column} values."
        )


def _assert_exact_cells(
    rows: pd.DataFrame,
    *,
    labels: tuple[str, ...],
    label: str,
) -> None:
    expected = {
        (split, target, candidate)
        for split in SPLITS
        for target in START_TARGET_COLUMNS
        for candidate in labels
    }
    actual = set(
        rows[["split_strategy", "target_column", "candidate_label"]].itertuples(
            index=False, name=None
        )
    )
    if actual != expected or len(rows) != len(expected):
        raise HistoricalRatePublicationFigureError(
            f"{label} is not the exact {len(expected)}-cell grid."
        )


def load_published_source(csv_path: Path, json_path: Path) -> PublishedSource:
    csv_path = _regular_file(csv_path, label="published provenance CSV")
    json_path = _regular_file(json_path, label="published provenance JSON")
    json_sha256 = sha256_file(json_path)
    metadata = _read_final_json(
        json_path,
        label="published provenance JSON",
        contract_version=PUBLISHED_THESIS_PROVENANCE_CONTRACT_VERSION,
    )
    csv_sha256 = sha256_file(csv_path)
    artifact_hashes = metadata.get("artifact_sha256")
    if not isinstance(artifact_hashes, dict):
        raise HistoricalRatePublicationFigureError(
            "Published provenance JSON lacks artifact_sha256."
        )
    expected_csv_hash = artifact_hashes.get("thesis_result_figures_provenance.csv")
    if expected_csv_hash != csv_sha256:
        raise HistoricalRatePublicationFigureError(
            "Published provenance CSV does not match its final JSON binding."
        )
    if metadata.get("information_set") != "known_at_t":
        raise HistoricalRatePublicationFigureError(
            "Published provenance is not the known_at_t figure set."
        )
    if (
        metadata.get("figure_set") != "full_known_at_t"
        or metadata.get("allow_incomplete") is not False
        or metadata.get("expected_cells") != 405
        or metadata.get("complete_cells") != 405
        or metadata.get("missing_cells") != 0
        or metadata.get("invalid_cells") != 0
    ):
        raise HistoricalRatePublicationFigureError(
            "Published provenance metadata is not the complete 405-cell final suite."
        )
    frame = _normalise_grid(pd.read_csv(csv_path), label="published provenance")
    if len(frame) != 405:
        raise HistoricalRatePublicationFigureError(
            f"Published provenance must contain 405 rows, found {len(frame)}."
        )
    required = {
        "figure_id",
        "metric",
        "candidate_label",
        "reference_label",
        "source_state",
        "status",
        "error",
        "value",
        "candidate_value",
        "reference_value",
        "candidate_run_id",
        "reference_run_id",
        "candidate_run_generation_id",
        "reference_run_generation_id",
        "candidate_predictions_sha256",
        "reference_predictions_sha256",
    }
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise HistoricalRatePublicationFigureError(
            f"Published provenance lacks columns: {missing}"
        )

    full_specs = (
        (FULL_AP_ID, "raw_average_precision"),
        (FULL_MCC_ID, "matthews_corrcoef"),
    )
    for figure_id, metric in full_specs:
        rows = frame.loc[
            (frame["figure_id"] == figure_id) & (frame["metric"] == metric)
        ]
        _assert_exact_cells(
            rows,
            labels=("Logistic regression", "LightGBM"),
            label=figure_id,
        )
        if (
            not rows["source_state"].eq("final").all()
            or not rows["status"].eq("complete").all()
        ):
            raise HistoricalRatePublicationFigureError(f"{figure_id} is not final.")
        if rows["error"].notna().any():
            raise HistoricalRatePublicationFigureError(f"{figure_id} contains errors.")
        if not np.isfinite(pd.to_numeric(rows["value"], errors="coerce")).all():
            raise HistoricalRatePublicationFigureError(
                f"{figure_id} has non-finite values."
            )
        _assert_sha_column(rows, "candidate_predictions_sha256", label=figure_id)
        for column in ("candidate_run_id", "candidate_run_generation_id"):
            _assert_nonempty_column(rows, column, label=figure_id)
    full_rows = frame.loc[frame["figure_id"].isin((FULL_AP_ID, FULL_MCC_ID))]
    for split in SPLITS:
        for target in START_TARGET_COLUMNS:
            for candidate_label in ("Logistic regression", "LightGBM"):
                pair = full_rows.loc[
                    (full_rows["split_strategy"] == split)
                    & (full_rows["target_column"] == target)
                    & (full_rows["candidate_label"] == candidate_label)
                ]
                for column in (
                    "candidate_run_id",
                    "candidate_run_generation_id",
                    "candidate_predictions_sha256",
                ):
                    if len(pair) != 2 or pair[column].nunique(dropna=False) != 1:
                        raise HistoricalRatePublicationFigureError(
                            "Published full-cohort AP/MCC rows use different run "
                            f"identities for {split}/{target}/{candidate_label}."
                        )

    smard_rows = frame.loc[
        (frame["figure_id"] == SMARD_DELTA_ID)
        & frame["metric"].isin(("raw_average_precision", "matthews_corrcoef"))
    ]
    if len(smard_rows) != 36:
        raise HistoricalRatePublicationFigureError(
            "Published SMARD onset deltas must contain 18 AP and 18 MCC cells."
        )
    for metric in ("raw_average_precision", "matthews_corrcoef"):
        _assert_exact_cells(
            smard_rows.loc[smard_rows["metric"] == metric],
            labels=("LightGBM, SMARD",),
            label=f"published SMARD onset {metric} deltas",
        )
    if not smard_rows["reference_label"].eq("LightGBM, paired baseline").all():
        raise HistoricalRatePublicationFigureError(
            "Published SMARD rows do not use the paired baseline reference."
        )
    paired_columns = {
        "paired_comparison_id",
        "paired_key_contract",
        "paired_target_contract",
        "paired_cluster_contract",
        "inference_interval_included",
    }
    missing_paired = sorted(paired_columns.difference(smard_rows.columns))
    if missing_paired:
        raise HistoricalRatePublicationFigureError(
            f"Published SMARD rows lack strict-pairing columns: {missing_paired}."
        )
    smard_ap_rows = smard_rows.loc[smard_rows["metric"] == "raw_average_precision"]
    _assert_nonempty_column(
        smard_ap_rows,
        "paired_comparison_id",
        label="published SMARD onset raw AP deltas",
    )
    if (
        not smard_ap_rows["inference_interval_included"]
        .map(
            lambda value: _strict_boolean(
                value,
                label="inference_interval_included",
            )
        )
        .all()
        or not smard_ap_rows["paired_key_contract"]
        .eq("exact_resource_eic_timestamp_identity")
        .all()
        or not smard_ap_rows["paired_target_contract"]
        .eq("exact_binary_target_identity")
        .all()
        or not smard_ap_rows["paired_cluster_contract"]
        .eq("exact_resource_group_id_identity")
        .all()
    ):
        raise HistoricalRatePublicationFigureError(
            "Published SMARD raw-AP rows do not carry the strict pairing contract."
        )
    if (
        not smard_rows["source_state"].eq("final").all()
        or not smard_rows["status"].eq("complete").all()
    ):
        raise HistoricalRatePublicationFigureError(
            "Published SMARD rows are not final."
        )
    for column in ("candidate_predictions_sha256", "reference_predictions_sha256"):
        _assert_sha_column(smard_rows, column, label="published SMARD onset deltas")
    for column in (
        "candidate_run_id",
        "reference_run_id",
        "candidate_run_generation_id",
        "reference_run_generation_id",
    ):
        _assert_nonempty_column(
            smard_rows,
            column,
            label="published SMARD onset deltas",
        )
    candidate = pd.to_numeric(smard_rows["candidate_value"], errors="coerce")
    reference = pd.to_numeric(smard_rows["reference_value"], errors="coerce")
    delta = pd.to_numeric(smard_rows["value"], errors="coerce")
    if not (
        np.isfinite(candidate).all()
        and np.isfinite(reference).all()
        and np.isfinite(delta).all()
        and np.allclose(delta, candidate - reference, rtol=0.0, atol=1e-12)
    ):
        raise HistoricalRatePublicationFigureError(
            "Published SMARD absolute values do not reconstruct their deltas."
        )
    identity_columns = (
        "candidate_run_id",
        "reference_run_id",
        "candidate_run_generation_id",
        "reference_run_generation_id",
        "candidate_predictions_sha256",
        "reference_predictions_sha256",
    )
    for split in SPLITS:
        for target in START_TARGET_COLUMNS:
            pair = smard_rows.loc[
                (smard_rows["split_strategy"] == split)
                & (smard_rows["target_column"] == target)
            ]
            if len(pair) != 2:
                raise HistoricalRatePublicationFigureError(
                    f"Published SMARD AP/MCC identity is incomplete for {split}/{target}."
                )
            for column in identity_columns:
                if pair[column].nunique(dropna=False) != 1:
                    raise HistoricalRatePublicationFigureError(
                        "Published SMARD AP/MCC rows use different run identities for "
                        f"{split}/{target}."
                    )
    if sha256_file(csv_path) != csv_sha256 or sha256_file(json_path) != json_sha256:
        raise HistoricalRatePublicationFigureError(
            "Published provenance changed while it was being validated."
        )
    return PublishedSource(
        frame=frame,
        csv_path=csv_path,
        json_path=json_path,
        csv_sha256=csv_sha256,
        json_sha256=json_sha256,
    )


def load_rate_source(csv_path: Path, json_path: Path) -> RateSource:
    csv_path = _regular_file(csv_path, label="historical-rate CSV")
    json_path = _regular_file(json_path, label="historical-rate JSON")
    json_sha256 = sha256_file(json_path)
    metadata = _read_final_json(
        json_path,
        label="historical-rate JSON",
        contract_version=HISTORICAL_RATE_BENCHMARK_CONTRACT_VERSION,
    )
    csv_sha256 = sha256_file(csv_path)
    if metadata.get("metrics_csv_sha256") != csv_sha256:
        raise HistoricalRatePublicationFigureError(
            "Historical-rate CSV does not match its final JSON binding."
        )
    if metadata.get("row_count") != 36:
        raise HistoricalRatePublicationFigureError(
            "Historical-rate metadata is not 36 cells."
        )
    scope = metadata.get("scope")
    expected_scope = {
        "information_set": "known_at_t",
        "information_set_invariant_score": True,
        "cohorts": ["full", "paired"],
        "split_strategies": list(SPLITS),
        "target_columns": list(START_TARGET_COLUMNS),
        "cell_count": 36,
    }
    if not isinstance(scope, dict) or any(
        scope.get(key) != value for key, value in expected_scope.items()
    ):
        raise HistoricalRatePublicationFigureError(
            "Historical-rate metadata does not declare the exact 36-cell scope."
        )
    population_contract = metadata.get("population_contract")
    if (
        not isinstance(population_contract, dict)
        or population_contract.get("all_cells_validated") is not True
    ):
        raise HistoricalRatePublicationFigureError(
            "Historical-rate metadata does not validate all test populations."
        )
    frame = _normalise_grid(pd.read_csv(csv_path), label="historical-rate benchmark")
    required = {
        "contract_version",
        "cohort",
        "information_set",
        "history_kappa",
        "history_availability_rule",
        "threshold_strict_constraints_satisfied",
        "n_samples",
        "positive_samples",
        "negative_samples",
        "positive_share",
        "raw_average_precision",
        "matthews_corrcoef",
        "broad_lightgbm_raw_average_precision",
        "broad_lightgbm_matthews_corrcoef",
        "compact_lightgbm_raw_average_precision",
        "compact_lightgbm_matthews_corrcoef",
        "test_population_digest",
        "population_identity_validated",
        "broad_prediction_sha256",
        "broad_run_id",
        "compact_prediction_sha256",
        "compact_run_id",
        "model_data_batch_id",
        "model_data_manifest_sha256",
    }
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise HistoricalRatePublicationFigureError(
            f"Historical-rate benchmark lacks columns: {missing}"
        )
    expected = {
        (cohort, split, target)
        for cohort in ("full", "paired")
        for split in SPLITS
        for target in START_TARGET_COLUMNS
    }
    actual = set(
        frame[["cohort", "split_strategy", "target_column"]].itertuples(
            index=False, name=None
        )
    )
    if actual != expected or len(frame) != 36:
        raise HistoricalRatePublicationFigureError(
            "Historical-rate benchmark is not the exact 36-cell grid."
        )
    if (
        not frame["contract_version"]
        .eq(HISTORICAL_RATE_BENCHMARK_CONTRACT_VERSION)
        .all()
    ):
        raise HistoricalRatePublicationFigureError(
            "Historical-rate CSV contract version is inconsistent."
        )
    if not frame["information_set"].eq("known_at_t").all():
        raise HistoricalRatePublicationFigureError(
            "Historical-rate benchmark is not known_at_t."
        )
    if not np.allclose(
        pd.to_numeric(frame["history_kappa"], errors="coerce"),
        8760.0,
        rtol=0.0,
        atol=0.0,
    ):
        raise HistoricalRatePublicationFigureError("Historical-rate kappa is not 8760.")
    if (
        not frame["history_availability_rule"]
        .eq("origin_timestamp_plus_upper_hour_strictly_before_prediction_timestamp")
        .all()
    ):
        raise HistoricalRatePublicationFigureError(
            "Historical-rate benchmark does not use strict causal availability."
        )
    frame["population_identity_validated"] = frame["population_identity_validated"].map(
        lambda value: _strict_boolean(value, label="population_identity_validated")
    )
    frame["threshold_strict_constraints_satisfied"] = frame[
        "threshold_strict_constraints_satisfied"
    ].map(
        lambda value: _strict_boolean(
            value,
            label="threshold_strict_constraints_satisfied",
        )
    )
    if not frame["population_identity_validated"].all():
        raise HistoricalRatePublicationFigureError(
            "Historical-rate populations are not all validated."
        )
    for column in (
        "test_population_digest",
        "broad_prediction_sha256",
        "compact_prediction_sha256",
        "model_data_manifest_sha256",
    ):
        _assert_sha_column(frame, column, label="historical-rate benchmark")
    numeric_columns = (
        "n_samples",
        "positive_samples",
        "negative_samples",
        "positive_share",
        "raw_average_precision",
        "matthews_corrcoef",
        "broad_lightgbm_raw_average_precision",
        "broad_lightgbm_matthews_corrcoef",
        "compact_lightgbm_raw_average_precision",
        "compact_lightgbm_matthews_corrcoef",
    )
    for column in numeric_columns:
        values = pd.to_numeric(frame[column], errors="coerce")
        if not np.isfinite(values).all():
            raise HistoricalRatePublicationFigureError(
                f"Historical-rate benchmark has non-finite {column}."
            )
        frame[column] = values
    if (
        (frame["n_samples"] <= 0).any()
        or (frame["positive_samples"] <= 0).any()
        or (frame["negative_samples"] <= 0).any()
        or not frame["negative_samples"]
        .eq(frame["n_samples"] - frame["positive_samples"])
        .all()
        or not np.equal(frame["n_samples"], np.floor(frame["n_samples"])).all()
        or not np.equal(
            frame["positive_samples"], np.floor(frame["positive_samples"])
        ).all()
    ):
        raise HistoricalRatePublicationFigureError(
            "Historical-rate benchmark has inconsistent test counts."
        )
    prevalence = frame["positive_share"].to_numpy(float)
    if np.any((prevalence <= 0.0) | (prevalence > 1.0)) or not np.allclose(
        prevalence,
        frame["positive_samples"].to_numpy(float) / frame["n_samples"].to_numpy(float),
        rtol=0.0,
        atol=1e-15,
    ):
        raise HistoricalRatePublicationFigureError(
            "Historical-rate benchmark has invalid prevalence."
        )
    for column in (
        "raw_average_precision",
        "broad_lightgbm_raw_average_precision",
        "compact_lightgbm_raw_average_precision",
    ):
        if not frame[column].between(0.0, 1.0).all():
            raise HistoricalRatePublicationFigureError(
                f"Historical-rate benchmark has out-of-range {column}."
            )
    for column in (
        "matthews_corrcoef",
        "broad_lightgbm_matthews_corrcoef",
        "compact_lightgbm_matthews_corrcoef",
    ):
        if not frame[column].between(-1.0, 1.0).all():
            raise HistoricalRatePublicationFigureError(
                f"Historical-rate benchmark has out-of-range {column}."
            )
    _assert_nonempty_column(frame, "broad_run_id", label="historical-rate benchmark")
    _assert_nonempty_column(frame, "compact_run_id", label="historical-rate benchmark")
    _assert_nonempty_column(
        frame,
        "model_data_batch_id",
        label="historical-rate benchmark",
    )
    batch_ids = sorted(frame["model_data_batch_id"].astype(str).unique())
    manifest_hashes = sorted(frame["model_data_manifest_sha256"].astype(str).unique())
    if (
        metadata.get("model_data_batch_ids") != batch_ids
        or metadata.get("model_data_manifest_sha256") != manifest_hashes
    ):
        raise HistoricalRatePublicationFigureError(
            "Historical-rate metadata disagrees with the CSV model-data batch."
        )
    if sha256_file(csv_path) != csv_sha256 or sha256_file(json_path) != json_sha256:
        raise HistoricalRatePublicationFigureError(
            "Historical-rate sources changed while they were being validated."
        )
    return RateSource(
        frame=frame,
        metadata=metadata,
        csv_path=csv_path,
        json_path=json_path,
        csv_sha256=csv_sha256,
        json_sha256=json_sha256,
    )


def _one(rows: pd.DataFrame, *, label: str) -> pd.Series:
    if len(rows) != 1:
        raise HistoricalRatePublicationFigureError(
            f"Expected exactly one source row for {label}, found {len(rows)}."
        )
    return rows.iloc[0]


def _base_record(
    *,
    figure_id: str,
    metric: str,
    candidate_label: str,
    value: float,
    reference_label: str,
    reference_value: float,
    rate_row: pd.Series,
    source_role: str,
    source_figure_id: str,
    source_run_id: object,
    source_run_generation_id: object,
    source_predictions_sha256: object,
    source_reference_run_id: object = "",
    source_reference_run_generation_id: object = "",
    source_reference_predictions_sha256: object = "",
) -> dict[str, object]:
    return {
        "contract_version": PUBLICATION_EXTENSION_CONTRACT_VERSION,
        "figure_id": figure_id,
        "cohort": rate_row["cohort"],
        "information_set": "known_at_t",
        "split_strategy": rate_row["split_strategy"],
        "target_column": rate_row["target_column"],
        "target_window": rate_row["target_window"],
        "horizon_index": int(rate_row["horizon_index"]),
        "metric": metric,
        "candidate_label": candidate_label,
        "reference_label": reference_label,
        "value": float(value),
        "reference_value": float(reference_value),
        "source_role": source_role,
        "source_figure_id": source_figure_id,
        "source_run_id": source_run_id,
        "source_run_generation_id": source_run_generation_id,
        "source_predictions_sha256": source_predictions_sha256,
        "source_reference_run_id": source_reference_run_id,
        "source_reference_run_generation_id": source_reference_run_generation_id,
        "source_reference_predictions_sha256": source_reference_predictions_sha256,
        "test_population_digest": rate_row["test_population_digest"],
        "population_identity_validated": bool(
            rate_row["population_identity_validated"]
        ),
        "history_kappa": float(rate_row["history_kappa"]),
        "threshold_strict_constraints_satisfied": (
            bool(rate_row["threshold_strict_constraints_satisfied"])
            if source_role == "historical_rate"
            else pd.NA
        ),
        "model_data_batch_id": rate_row["model_data_batch_id"],
        "model_data_manifest_sha256": rate_row["model_data_manifest_sha256"],
    }


def build_publication_rows(
    published: PublishedSource, rate: RateSource
) -> pd.DataFrame:
    records: list[dict[str, object]] = []
    for _, rate_row in rate.frame.sort_values(
        ["cohort", "split_strategy", "horizon_index"]
    ).iterrows():
        split = rate_row["split_strategy"]
        target = rate_row["target_column"]
        prevalence = float(rate_row["positive_share"])
        cohort = rate_row["cohort"]

        if cohort == "full":
            for figure_id, metric, rate_metric, reference_label, reference_value in (
                (
                    FULL_AP_ID,
                    "raw_average_precision",
                    "raw_average_precision",
                    "Test prevalence",
                    prevalence,
                ),
                (
                    FULL_MCC_ID,
                    "matthews_corrcoef",
                    "matthews_corrcoef",
                    "Constant-decision no-skill",
                    0.0,
                ),
            ):
                source_rows = published.frame.loc[
                    (published.frame["figure_id"] == figure_id)
                    & (published.frame["metric"] == metric)
                    & (published.frame["split_strategy"] == split)
                    & (published.frame["target_column"] == target)
                ]
                for candidate_label in ("Logistic regression", "LightGBM"):
                    source = _one(
                        source_rows.loc[
                            source_rows["candidate_label"] == candidate_label
                        ],
                        label=f"{figure_id}/{split}/{target}/{candidate_label}",
                    )
                    if metric == "raw_average_precision" and not np.isclose(
                        float(source["reference_value"]),
                        prevalence,
                        rtol=0.0,
                        atol=1e-15,
                    ):
                        raise HistoricalRatePublicationFigureError(
                            f"Published prevalence differs from rate population for {split}/{target}."
                        )
                    if candidate_label == "LightGBM":
                        broad_metric = f"broad_lightgbm_{metric}"
                        if (
                            source["candidate_predictions_sha256"]
                            != rate_row["broad_prediction_sha256"]
                            or source["candidate_run_generation_id"]
                            != rate_row["broad_run_id"]
                            or not np.isclose(
                                float(source["value"]),
                                float(rate_row[broad_metric]),
                                rtol=1e-12,
                                atol=1e-12,
                            )
                        ):
                            raise HistoricalRatePublicationFigureError(
                                f"Full LightGBM binding differs for {split}/{target}."
                            )
                    records.append(
                        _base_record(
                            figure_id=figure_id,
                            metric=metric,
                            candidate_label=(
                                "Default LightGBM"
                                if candidate_label == "LightGBM"
                                else candidate_label
                            ),
                            value=float(source["value"]),
                            reference_label=reference_label,
                            reference_value=reference_value,
                            rate_row=rate_row,
                            source_role="published_model",
                            source_figure_id=figure_id,
                            source_run_id=source["candidate_run_id"],
                            source_run_generation_id=source[
                                "candidate_run_generation_id"
                            ],
                            source_predictions_sha256=source[
                                "candidate_predictions_sha256"
                            ],
                        )
                    )
                compact_metric = f"compact_lightgbm_{metric}"
                records.append(
                    _base_record(
                        figure_id=figure_id,
                        metric=metric,
                        candidate_label="Compact LightGBM",
                        value=float(rate_row[compact_metric]),
                        reference_label=reference_label,
                        reference_value=reference_value,
                        rate_row=rate_row,
                        source_role="compact_model",
                        source_figure_id="calendar_history_lightgbm_start_benchmark",
                        source_run_id="",
                        source_run_generation_id=rate_row["compact_run_id"],
                        source_predictions_sha256=rate_row["compact_prediction_sha256"],
                    )
                )
                records.append(
                    _base_record(
                        figure_id=figure_id,
                        metric=metric,
                        candidate_label="Historical rate",
                        value=float(rate_row[rate_metric]),
                        reference_label=reference_label,
                        reference_value=reference_value,
                        rate_row=rate_row,
                        source_role="historical_rate",
                        source_figure_id="historical_rate_benchmark",
                        source_run_id="",
                        source_run_generation_id="",
                        source_predictions_sha256="",
                        source_reference_run_id=rate_row["broad_run_id"],
                        source_reference_predictions_sha256=rate_row[
                            "broad_prediction_sha256"
                        ],
                    )
                )
        elif cohort == "paired":
            for figure_id, metric, rate_metric, reference_label, reference_value in (
                (
                    SMARD_AP_ID,
                    "raw_average_precision",
                    "raw_average_precision",
                    "Test prevalence",
                    prevalence,
                ),
                (
                    SMARD_MCC_ID,
                    "matthews_corrcoef",
                    "matthews_corrcoef",
                    "Constant-decision no-skill",
                    0.0,
                ),
            ):
                delta = _one(
                    published.frame.loc[
                        (published.frame["figure_id"] == SMARD_DELTA_ID)
                        & (published.frame["metric"] == metric)
                        & (published.frame["split_strategy"] == split)
                        & (published.frame["target_column"] == target)
                    ],
                    label=f"{SMARD_DELTA_ID}/{metric}/{split}/{target}",
                )
                broad_metric = f"broad_lightgbm_{metric}"
                if (
                    delta["reference_predictions_sha256"]
                    != rate_row["broad_prediction_sha256"]
                    or delta["reference_run_generation_id"] != rate_row["broad_run_id"]
                    or not np.isclose(
                        float(delta["reference_value"]),
                        float(rate_row[broad_metric]),
                        rtol=1e-12,
                        atol=1e-12,
                    )
                ):
                    raise HistoricalRatePublicationFigureError(
                        f"Paired LightGBM binding differs for {split}/{target}."
                    )
                records.append(
                    _base_record(
                        figure_id=figure_id,
                        metric=metric,
                        candidate_label="LightGBM, paired baseline",
                        value=float(delta["reference_value"]),
                        reference_label=reference_label,
                        reference_value=reference_value,
                        rate_row=rate_row,
                        source_role="published_model",
                        source_figure_id=SMARD_DELTA_ID,
                        source_run_id=delta["reference_run_id"],
                        source_run_generation_id=delta["reference_run_generation_id"],
                        source_predictions_sha256=delta["reference_predictions_sha256"],
                    )
                )
                records.append(
                    _base_record(
                        figure_id=figure_id,
                        metric=metric,
                        candidate_label="LightGBM, SMARD",
                        value=float(delta["candidate_value"]),
                        reference_label=reference_label,
                        reference_value=reference_value,
                        rate_row=rate_row,
                        source_role="published_model",
                        source_figure_id=SMARD_DELTA_ID,
                        source_run_id=delta["candidate_run_id"],
                        source_run_generation_id=delta["candidate_run_generation_id"],
                        source_predictions_sha256=delta["candidate_predictions_sha256"],
                        source_reference_run_id=delta["reference_run_id"],
                        source_reference_run_generation_id=delta[
                            "reference_run_generation_id"
                        ],
                        source_reference_predictions_sha256=delta[
                            "reference_predictions_sha256"
                        ],
                    )
                )
                records.append(
                    _base_record(
                        figure_id=figure_id,
                        metric=metric,
                        candidate_label="Historical rate",
                        value=float(rate_row[rate_metric]),
                        reference_label=reference_label,
                        reference_value=reference_value,
                        rate_row=rate_row,
                        source_role="historical_rate",
                        source_figure_id="historical_rate_benchmark",
                        source_run_id="",
                        source_run_generation_id="",
                        source_predictions_sha256="",
                        source_reference_run_id=rate_row["broad_run_id"],
                        source_reference_predictions_sha256=rate_row[
                            "broad_prediction_sha256"
                        ],
                    )
                )
        else:  # pragma: no cover - guarded by the rate-source contract
            raise HistoricalRatePublicationFigureError(f"Unsupported cohort: {cohort}")

    result = pd.DataFrame.from_records(records).sort_values(
        ["figure_id", "split_strategy", "horizon_index", "candidate_label"]
    )
    expected_row_count = sum(FIGURE_ROW_COUNTS.values())
    if len(result) != expected_row_count:
        raise HistoricalRatePublicationFigureError(
            "Publication extension must contain "
            f"{expected_row_count} rows, found {len(result)}."
        )
    if result["figure_id"].value_counts().to_dict() != FIGURE_ROW_COUNTS:
        raise HistoricalRatePublicationFigureError(
            "Publication extension has unexpected per-figure row counts."
        )
    duplicate_columns = [
        "figure_id",
        "split_strategy",
        "target_column",
        "candidate_label",
    ]
    if result.duplicated(duplicate_columns).any():
        raise HistoricalRatePublicationFigureError(
            "Publication extension contains duplicate plot cells."
        )
    result["published_provenance_csv_sha256"] = published.csv_sha256
    result["published_provenance_json_sha256"] = published.json_sha256
    result["historical_rate_csv_sha256"] = rate.csv_sha256
    result["historical_rate_json_sha256"] = rate.json_sha256
    return result.reset_index(drop=True)


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _safe_output_directory(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved.drive.casefold() == "d:":
        raise HistoricalRatePublicationFigureError(
            "The publication extension must not write to the immutable D: model root."
        )
    return resolved


def generate_publication_figures(
    *,
    published_csv: Path = DEFAULT_PUBLISHED_CSV,
    published_json: Path = DEFAULT_PUBLISHED_JSON,
    rate_csv: Path = DEFAULT_RATE_CSV,
    rate_json: Path = DEFAULT_RATE_JSON,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, object]:
    published = load_published_source(published_csv, published_json)
    rate = load_rate_source(rate_csv, rate_json)
    records = build_publication_rows(published, rate)

    output_dir = _safe_output_directory(output_dir)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="historical-rate-publication-", dir=output_dir.parent
    ) as temporary_dir:
        stage = Path(temporary_dir)
        artefacts: list[Path] = []
        artefacts.extend(
            _plot_start_average_precision(
                records,
                output_dir=stage,
                provisional=False,
                figure_id=FULL_AP_ID,
                series_styles=FULL_START_SERIES_WITH_COMPACT_AND_RATE,
            )
        )
        artefacts.extend(
            _plot_start_mcc(
                records,
                output_dir=stage,
                provisional=False,
                figure_id=FULL_MCC_ID,
                series_styles=FULL_START_SERIES_WITH_COMPACT_AND_RATE,
            )
        )
        artefacts.extend(
            _plot_start_average_precision(
                records,
                output_dir=stage,
                provisional=False,
                figure_id=SMARD_AP_ID,
                series_styles=SMARD_START_SERIES_WITH_RATE,
            )
        )
        artefacts.extend(
            _plot_start_mcc(
                records,
                output_dir=stage,
                provisional=False,
                figure_id=SMARD_MCC_ID,
                series_styles=SMARD_START_SERIES_WITH_RATE,
            )
        )
        provenance_csv = stage / PROVENANCE_CSV_FILENAME
        records.to_csv(provenance_csv, index=False, lineterminator="\n")
        artefact_sha256 = {path.name: sha256_file(path) for path in sorted(artefacts)}
        artefact_sha256[provenance_csv.name] = sha256_file(provenance_csv)
        metadata: dict[str, object] = {
            "contract_version": PUBLICATION_EXTENSION_CONTRACT_VERSION,
            "status": "final",
            "information_set": "known_at_t",
            "scope": "publication-only extension; learned-model inventory unchanged",
            "row_count": len(records),
            "figure_ids": list(FIGURE_IDS),
            "figure_row_counts": {
                key: int(value)
                for key, value in records["figure_id"]
                .value_counts()
                .sort_index()
                .items()
            },
            "sources": {
                "published_provenance_csv": str(published.csv_path),
                "published_provenance_csv_sha256": published.csv_sha256,
                "published_provenance_json": str(published.json_path),
                "published_provenance_json_sha256": published.json_sha256,
                "historical_rate_csv": str(rate.csv_path),
                "historical_rate_csv_sha256": rate.csv_sha256,
                "historical_rate_json": str(rate.json_path),
                "historical_rate_json_sha256": rate.json_sha256,
            },
            "rate_direction_counts": rate.metadata.get("direction_counts"),
            "artefact_sha256": artefact_sha256,
        }
        provenance_json = stage / PROVENANCE_JSON_FILENAME
        _write_json(provenance_json, metadata)

        output_dir.mkdir(parents=True, exist_ok=True)
        for path in (*artefacts, provenance_csv, provenance_json):
            os.replace(path, output_dir / path.name)

    return {
        "status": "final",
        "output_dir": str(output_dir),
        "row_count": len(records),
        "artefacts": sorted(artefact_sha256),
        "provenance_json": PROVENANCE_JSON_FILENAME,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published-csv", type=Path, default=DEFAULT_PUBLISHED_CSV)
    parser.add_argument("--published-json", type=Path, default=DEFAULT_PUBLISHED_JSON)
    parser.add_argument("--rate-csv", type=Path, default=DEFAULT_RATE_CSV)
    parser.add_argument("--rate-json", type=Path, default=DEFAULT_RATE_JSON)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = generate_publication_figures(
        published_csv=args.published_csv,
        published_json=args.published_json,
        rate_csv=args.rate_csv,
        rate_json=args.rate_json,
        output_dir=args.output_dir,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
