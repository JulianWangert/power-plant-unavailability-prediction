"""Generate compact, provenance-bound result figures for the thesis.

The primary figures consume one explicit central model-comparison export. The
no-Pegel sensitivity requires matching strict test-population digests. The
Optuna sensitivity is deliberately separate: its nine canonical run pairs are
resolved without filesystem discovery, validated against their immutable run
manifests, and compared in bounded Parquet batches.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re

import matplotlib
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from model.analyze_ml_models.evaluate_model_matrix import (
    MODEL_COMPARISON_CONTRACT_VERSION,
    MODEL_OUTPUT_ROOT,
    PAIRED_INFERENCE_METRICS,
    RETAINED_HISTORICAL_VALIDATION_MODE,
    RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION,
    ModelRunSpec,
    allowed_default_model_runs,
)
from model.data_io.contracts import (
    INFORMATION_SET_CHOICES,
    START_TARGET_COLUMNS,
    validate_information_set,
)
from model.data_io.feature_sets import MODEL_TYPE_NO_PEGEL_BASELINE
from model.evaluation.reporting import TEST_PREDICTIONS_CONTRACT_VERSION
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_FAMILY_LOGISTIC_REGRESSION,
    MODEL_FAMILY_PERSISTENCE,
    MODEL_PROFILE_BASELINE,
    MODEL_PROFILE_PAIRED_BASELINE,
    MODEL_PROFILE_SMARD,
)
from model.output_paths import (
    DEFAULT_RUN_VARIANT,
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
    aggregate_summary_output_dir,
)
from model.run_generation_contract import (
    CORE_ARTIFACT_ROLES,
    InputBatchContext,
    RunGenerationContext,
    sha256_file,
    validate_run_generation,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
THESIS_FIGURE_CONTRACT_VERSION = 3
INFORMATION_SET = "known_at_t"
SPLIT_STRATEGIES = ("time", "resource_eic")
SENSITIVITY_SPLIT = "time"
PREDICTION_BATCH_ROWS = 65_536

SOURCE_METRICS_FILENAME = "model_matrix_metrics.csv"
SOURCE_SUMMARY_FILENAME = "model_matrix_summary.csv"
SOURCE_AUDIT_FILENAME = "model_matrix_audit.csv"
SOURCE_AUDIT_STATUS_FILENAME = "model_matrix_audit.json"
SOURCE_PROVISIONAL_STATUS_FILENAME = "provisional_comparison_status.json"
SOURCE_PAIRED_AUDIT_FILENAME = "paired_comparison_audit.csv"
SOURCE_PAIRED_INTERVALS_FILENAME = "paired_metric_intervals.csv"
PROVISIONAL_SOURCE_CSV_FILENAMES = (
    SOURCE_AUDIT_FILENAME,
    SOURCE_METRICS_FILENAME,
    SOURCE_SUMMARY_FILENAME,
)
FINAL_SOURCE_CSV_FILENAMES = (
    *PROVISIONAL_SOURCE_CSV_FILENAMES,
    SOURCE_PAIRED_AUDIT_FILENAME,
    SOURCE_PAIRED_INTERVALS_FILENAME,
)
PROVENANCE_CSV_FILENAME = "thesis_result_figures_provenance.csv"
PROVENANCE_JSON_FILENAME = "thesis_result_figures_provenance.json"

FIGURE_STEMS = (
    "full_baseline_test_sample_prevalence",
    "baseline_start_average_precision",
    "baseline_start_mcc",
    "lightgbm_vs_persistence_active_deltas",
    "lightgbm_smard_vs_paired_baseline_start_deltas",
    "lightgbm_smard_vs_paired_baseline_active_deltas",
    "lightgbm_no_pegel_vs_full_baseline_start_deltas",
    "lightgbm_no_pegel_vs_full_baseline_active_deltas",
    "lightgbm_downsampled_optuna_start_deltas",
)
SMARD_RAW_AP_FOREST_STEM = "lightgbm_smard_vs_paired_baseline_raw_ap_forest"
FIGURE_IDS = {
    "sample_prevalence": "full_baseline_test_sample_prevalence",
    "start_ap": "baseline_start_average_precision",
    "start_mcc": "baseline_start_mcc",
    "persistence": "lightgbm_vs_persistence_active_deltas",
    "smard_start": "lightgbm_smard_vs_paired_baseline_start_deltas",
    "smard_active": "lightgbm_smard_vs_paired_baseline_active_deltas",
    "no_pegel_start": "lightgbm_no_pegel_vs_full_baseline_start_deltas",
    "no_pegel_active": "lightgbm_no_pegel_vs_full_baseline_active_deltas",
    "sensitivity": "lightgbm_downsampled_optuna_start_deltas",
}

METRIC_LABELS = {
    "n_samples_positive_share": "Test observations and positive share",
    "raw_average_precision": "Raw average precision",
    "matthews_corrcoef": "MCC",
    "f1_class_1": "Positive-class F1",
    "brier_multiclass": "Two-class Brier score",
}
FAMILY_LABELS = {
    MODEL_FAMILY_LOGISTIC_REGRESSION: "Logistic regression",
    MODEL_FAMILY_LIGHTGBM: "LightGBM",
    MODEL_FAMILY_PERSISTENCE: "Persistence",
}
SPLIT_LABELS = {
    "time": "Chronological split",
    "resource_eic": "Resource-disjoint split",
}
COLORS = {
    "blue": "#0072B2",
    "orange": "#D55E00",
    "green": "#009E73",
    "purple": "#7B3294",
    "grey": "#666666",
}

FULL_START_SERIES = (
    ("Logistic regression", COLORS["orange"], "^"),
    ("LightGBM", COLORS["blue"], "o"),
)
FULL_START_SERIES_WITH_COMPACT_AND_RATE = (
    ("Logistic regression", COLORS["orange"], "^"),
    ("Default LightGBM", COLORS["blue"], "o"),
    ("Compact LightGBM", COLORS["green"], "D"),
    ("Historical rate", COLORS["purple"], "s"),
)
SMARD_START_SERIES_WITH_RATE = (
    ("LightGBM, paired baseline", COLORS["blue"], "o"),
    ("LightGBM, SMARD", COLORS["green"], "D"),
    ("Historical rate", COLORS["purple"], "s"),
)

SOURCE_METRICS_COLUMNS = {
    "run_id",
    "run_generation_id",
    "model_data_batch_id",
    "model_data_manifest_sha256",
    "model_family",
    "model_profile",
    "split_strategy",
    "target_group",
    "target_window",
    "target_column",
    "n_samples",
    "positive_samples",
    "raw_average_precision",
    "positive_share",
    "matthews_corrcoef",
    "prediction_path",
    "metrics_path",
    "metrics_csv_path",
}
SOURCE_AUDIT_COLUMNS = {
    "run_id",
    "run_generation_id",
    "model_family",
    "model_profile",
    "split_strategy",
    "target_column",
    "run_variant",
    "status",
    "error",
    "run_manifest_path",
    "test_population_digest",
    "metrics_json_sha256",
    "metrics_csv_sha256",
    "predictions_sha256",
}
SOURCE_PAIRED_AUDIT_COLUMNS = {
    "comparison_id",
    "comparison_kind",
    "candidate_run_id",
    "reference_run_id",
    "split_strategy",
    "target_column",
    "status",
    "error",
    "row_count",
    "cluster_count",
    "key_contract",
    "target_contract",
    "cluster_contract",
    "model_data_batch_id",
    "model_data_manifest_sha256",
}
SOURCE_PAIRED_INTERVAL_COLUMNS = {
    "comparison_id",
    "comparison_kind",
    "candidate_run_id",
    "reference_run_id",
    "candidate_model_profile",
    "reference_model_profile",
    "split_strategy",
    "target_column",
    "metric",
    "metric_input",
    "candidate_decision_threshold",
    "reference_decision_threshold",
    "candidate_predicted_positive_count",
    "reference_predicted_positive_count",
    "decision_rule_scope",
    "row_count",
    "positive_count",
    "negative_count",
    "candidate_value",
    "reference_value",
    "difference",
    "ci_lower",
    "ci_upper",
    "standard_error",
    "confidence_level",
    "cluster_count",
    "few_clusters",
    "cluster_unit",
    "inference_method",
    "inference_scope",
    "dependence_scope",
    "multiplier_distribution",
    "multiplier_draws",
    "random_seed",
    "model_data_batch_id",
    "model_data_manifest_sha256",
}
FULL_METRIC_FIELDS = (
    "raw_average_precision",
    "matthews_corrcoef",
    "f1_class_1",
    "brier_multiclass",
)
PAIR_IDENTITY_COLUMNS = ("resource_eic", "timestamp", "target")
PREDICTION_CONTEXT = {
    "split": "test",
    "split_strategy": SENSITIVITY_SPLIT,
    "information_set": INFORMATION_SET,
    "model_type": MODEL_PROFILE_BASELINE,
    "profile": f"{INFORMATION_SET}/{MODEL_PROFILE_BASELINE}",
    "model_name": MODEL_FAMILY_LIGHTGBM,
}
SUPPORTED_PREDICTION_CONTRACT_VERSIONS = frozenset(
    {
        RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION,
        TEST_PREDICTIONS_CONTRACT_VERSION,
    }
)


class ThesisResultFigureError(RuntimeError):
    """Raised when a requested figure cannot be generated reproducibly."""


@dataclass(frozen=True)
class ComparisonSource:
    """Validated central comparison files and their joined run rows."""

    information_set: str
    state: str
    metrics: pd.DataFrame
    audit: pd.DataFrame
    status: Mapping[str, object]
    source_hashes: Mapping[str, str]
    paired_audit: pd.DataFrame | None
    paired_intervals: pd.DataFrame | None


@dataclass(frozen=True)
class ManifestMetricEvidence:
    """Manifest-bound full metrics for one central-comparison run."""

    metrics: Mapping[str, object]
    run_manifest_path: Path
    run_manifest_sha256: str
    metrics_path: Path
    metrics_sha256: str
    predictions_sha256: str


@dataclass(frozen=True)
class SensitivityRunEvidence:
    """Validated immutable evidence for one sensitivity run."""

    spec: ModelRunSpec
    run_generation_id: str
    input_batch: InputBatchContext
    metrics: Mapping[str, object]
    run_manifest_path: Path
    run_manifest_sha256: str
    metrics_path: Path
    metrics_sha256: str
    predictions_path: Path
    predictions_sha256: str


def _json_object(path: Path, label: str) -> dict[str, object]:
    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(f"Missing or invalid {label}: {path}.")

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError(f"{label} contains duplicate key {key!r}: {path}.")
            value[key] = item
        return value

    try:
        value = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=reject_duplicates,
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot parse {label} {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} must contain one JSON object: {path}.")
    return value


def _relative_label(path: Path, root: Path = PROJECT_ROOT) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def _resolve_reported_path(root: Path, value: object, label: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty path string.")
    raw = Path(value)
    if raw.is_absolute():
        candidate = raw.resolve()
    else:
        pure = PurePosixPath(value)
        if "\\" in value or pure.is_absolute() or ".." in pure.parts:
            raise ValueError(f"{label} is not a safe relative path: {value!r}.")
        candidate = (root / Path(*pure.parts)).resolve()
    resolved_root = root.resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(
            f"{label} resolves outside {resolved_root}: {candidate}."
        ) from exc
    if candidate.is_symlink():
        raise ValueError(f"{label} must not be a symbolic link: {candidate}.")
    return candidate


def _require_columns(frame: pd.DataFrame, required: set[str], label: str) -> None:
    missing = sorted(required.difference(frame.columns))
    if missing:
        raise KeyError(f"{label} is missing columns: {', '.join(missing)}.")


def _strict_boolean(value: object, *, label: str) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    normalized = str(value).strip().lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise ThesisResultFigureError(f"{label} is not a strict boolean: {value!r}.")


def _assert_equal_column(
    joined: pd.DataFrame,
    column: str,
    *,
    left_suffix: str = "_metrics",
    right_suffix: str = "_audit",
) -> None:
    left = joined[f"{column}{left_suffix}"].fillna("").astype(str)
    right = joined[f"{column}{right_suffix}"].fillna("").astype(str)
    if not left.equals(right):
        raise ThesisResultFigureError(
            f"Central metrics and audit disagree for column {column!r}."
        )


def _capture_bound_csvs(
    paths: Mapping[str, Path],
    *,
    audit_status: Mapping[str, object],
) -> tuple[dict[str, bytes], dict[str, str]]:
    expected_hashes = audit_status.get("csv_sha256")
    if not isinstance(expected_hashes, Mapping):
        raise ThesisResultFigureError(
            "The central model-comparison status has no CSV SHA-256 map."
        )
    expected_names = set(paths)
    actual_names = set(expected_hashes)
    if actual_names != expected_names:
        raise ThesisResultFigureError(
            "The central model-comparison CSV SHA-256 map is not exact: "
            f"missing={sorted(expected_names.difference(actual_names))}, "
            f"unexpected={sorted(actual_names.difference(expected_names))}."
        )

    captured: dict[str, bytes] = {}
    actual_hashes: dict[str, str] = {}
    for filename, path in paths.items():
        try:
            payload = path.read_bytes()
        except OSError as exc:
            raise ThesisResultFigureError(
                f"Could not read central model-comparison CSV {path}: {exc}."
            ) from exc
        digest = hashlib.sha256(payload).hexdigest()
        expected_digest = expected_hashes.get(filename)
        if (
            not isinstance(expected_digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", expected_digest) is None
            or expected_digest != digest
        ):
            digest_label = (
                "audit_csv_sha256/csv_sha256"
                if filename == SOURCE_AUDIT_FILENAME
                else "csv_sha256"
            )
            raise ThesisResultFigureError(
                f"The central model-comparison {digest_label} entry for "
                f"{filename} does not match the consumed bytes."
            )
        captured[filename] = payload
        actual_hashes[filename] = digest
    return captured, actual_hashes


def load_comparison_source(
    comparison_dir: Path,
    *,
    allow_incomplete: bool,
    information_set: str = INFORMATION_SET,
) -> ComparisonSource:
    """Load one exact final or provisional central comparison export.

    No sibling directory or run tree is searched when a file is missing.
    """

    information_set = validate_information_set(information_set)
    comparison_dir = Path(comparison_dir)
    metrics_path = comparison_dir / SOURCE_METRICS_FILENAME
    summary_path = comparison_dir / SOURCE_SUMMARY_FILENAME
    audit_path = comparison_dir / SOURCE_AUDIT_FILENAME
    audit_status_path = comparison_dir / SOURCE_AUDIT_STATUS_FILENAME
    for path, label in (
        (metrics_path, "central model-matrix metrics"),
        (summary_path, "central model-matrix summary"),
        (audit_path, "central model-matrix audit"),
        (audit_status_path, "central model-matrix audit status"),
    ):
        if not path.is_file() or path.is_symlink():
            raise FileNotFoundError(f"Missing or invalid {label}: {path}.")

    audit_status = _json_object(audit_status_path, "model-matrix audit status")
    if audit_status.get("contract_version") != MODEL_COMPARISON_CONTRACT_VERSION:
        raise ThesisResultFigureError(
            "The central model-comparison contract version is not current."
        )
    if audit_status.get("information_set") != information_set:
        raise ThesisResultFigureError(
            "The central model-comparison information_set does not match the "
            f"requested source: expected {information_set!r}, found "
            f"{audit_status.get('information_set')!r}."
        )
    validation_mode = audit_status.get("validation_mode")
    provisional_path = comparison_dir / SOURCE_PROVISIONAL_STATUS_FILENAME
    source_files = [metrics_path, summary_path, audit_path, audit_status_path]
    if (
        validation_mode
        in {
            "strict",
            RETAINED_HISTORICAL_VALIDATION_MODE,
        }
        and audit_status.get("status") == "complete"
    ):
        state = "final"
        if provisional_path.exists():
            raise ThesisResultFigureError(
                f"Final comparison directory contains stale provisional status: {provisional_path}."
            )
        paired_audit_path = comparison_dir / SOURCE_PAIRED_AUDIT_FILENAME
        paired_intervals_path = comparison_dir / SOURCE_PAIRED_INTERVALS_FILENAME
        for path, label in (
            (paired_audit_path, "strict paired-comparison audit"),
            (paired_intervals_path, "strict paired metric intervals"),
        ):
            if not path.is_file() or path.is_symlink():
                raise FileNotFoundError(f"Missing or invalid {label}: {path}.")
        source_files.extend((paired_audit_path, paired_intervals_path))
        csv_paths = {
            filename: comparison_dir / filename
            for filename in FINAL_SOURCE_CSV_FILENAMES
        }
    elif validation_mode == "provisional_stored_metrics":
        state = "provisional"
        paired_audit_path = None
        paired_intervals_path = None
        if not allow_incomplete:
            raise ThesisResultFigureError(
                "A provisional central comparison requires --allow-incomplete."
            )
        provisional = _json_object(
            provisional_path,
            "provisional comparison status",
        )
        source_files.append(provisional_path)
        expected_flags = {
            "status": "provisional",
            "paired_inference_included": False,
            "run_generation_sha256_validated": True,
            "metrics_json_csv_crosschecked": True,
        }
        for key, expected in expected_flags.items():
            if provisional.get(key) != expected:
                raise ThesisResultFigureError(
                    f"Provisional comparison status has {key}={provisional.get(key)!r}; "
                    f"expected {expected!r}."
                )
        audit_status = {**audit_status, "provisional_status": provisional}
        csv_paths = {
            filename: comparison_dir / filename
            for filename in PROVISIONAL_SOURCE_CSV_FILENAMES
        }
    else:
        raise ThesisResultFigureError(
            "Central comparison status is neither a complete accepted final export "
            "nor an explicit provisional stored-metrics export."
        )

    captured_csvs, captured_csv_hashes = _capture_bound_csvs(
        csv_paths,
        audit_status=audit_status,
    )
    audit_csv_sha256 = captured_csv_hashes[SOURCE_AUDIT_FILENAME]
    if audit_status.get("audit_csv_sha256") != audit_csv_sha256:
        raise ThesisResultFigureError(
            "The central model-comparison audit_csv_sha256 does not match the "
            "consumed model_matrix_audit.csv bytes."
        )

    metrics = pd.read_csv(io.BytesIO(captured_csvs[SOURCE_METRICS_FILENAME]))
    audit = pd.read_csv(
        io.BytesIO(captured_csvs[SOURCE_AUDIT_FILENAME]),
        keep_default_na=False,
    )
    if metrics.empty or audit.empty:
        raise ThesisResultFigureError(
            "Central comparison metrics and audit must be non-empty."
        )
    _require_columns(metrics, SOURCE_METRICS_COLUMNS, str(metrics_path))
    _require_columns(audit, SOURCE_AUDIT_COLUMNS, str(audit_path))
    if metrics["run_id"].duplicated().any() or audit["run_id"].duplicated().any():
        raise ThesisResultFigureError(
            "Central comparison files contain duplicate run_id values."
        )

    complete_audit = audit.loc[audit["status"] == "complete"].copy()
    if set(metrics["run_id"].astype(str)) != set(complete_audit["run_id"].astype(str)):
        raise ThesisResultFigureError(
            "model_matrix_metrics.csv does not contain exactly the complete audit rows."
        )
    if int(audit_status.get("complete_runs", -1)) != len(metrics):
        raise ThesisResultFigureError(
            "The audit status complete-run count disagrees with model_matrix_metrics.csv."
        )
    provisional_status = audit_status.get("provisional_status")
    if isinstance(provisional_status, Mapping) and int(
        provisional_status.get("included_runs", -1)
    ) != len(metrics):
        raise ThesisResultFigureError(
            "The provisional included-run count disagrees with model_matrix_metrics.csv."
        )

    audit_columns = [
        "run_id",
        "run_generation_id",
        "model_family",
        "model_profile",
        "split_strategy",
        "target_column",
        "run_variant",
        "status",
        "error",
        "run_manifest_path",
        "test_population_digest",
        "metrics_json_sha256",
        "metrics_csv_sha256",
        "predictions_sha256",
    ]
    joined = metrics.merge(
        complete_audit.loc[:, audit_columns],
        on="run_id",
        how="inner",
        suffixes=("_metrics", "_audit"),
        validate="one_to_one",
    )
    for column in (
        "run_generation_id",
        "model_family",
        "model_profile",
        "split_strategy",
        "target_column",
    ):
        _assert_equal_column(joined, column)
        joined[column] = joined.pop(f"{column}_metrics")
        joined = joined.drop(columns=f"{column}_audit")
    if not joined["run_variant"].eq(DEFAULT_RUN_VARIANT).all():
        raise ThesisResultFigureError(
            "Central comparison result figures accept only default run variants."
        )

    numeric_limits = {
        "raw_average_precision": (0.0, 1.0),
        "positive_share": (0.0, 1.0),
        "matthews_corrcoef": (-1.0, 1.0),
    }
    for field, (lower, upper) in numeric_limits.items():
        values = pd.to_numeric(joined[field], errors="coerce")
        if values.isna().any() or not values.between(lower, upper).all():
            raise ThesisResultFigureError(
                f"Central comparison contains invalid {field} values."
            )
        joined[field] = values.astype(float)
    for field in ("n_samples", "positive_samples"):
        values = pd.to_numeric(joined[field], errors="coerce")
        if (
            values.isna().any()
            or (values <= 0).any()
            or not np.equal(values, np.floor(values)).all()
        ):
            raise ThesisResultFigureError(
                f"Central comparison contains invalid {field}."
            )
        joined[field] = values.astype(np.int64)

    batch_ids = joined["model_data_batch_id"].astype(str).unique()
    manifest_hashes = joined["model_data_manifest_sha256"].astype(str).unique()
    if len(batch_ids) != 1 or len(manifest_hashes) != 1:
        raise ThesisResultFigureError(
            "Central comparison rows do not share one model-data batch identity."
        )
    if (
        audit_status.get("model_data_batch_id") != batch_ids[0]
        or audit_status.get("model_data_manifest_sha256") != manifest_hashes[0]
    ):
        raise ThesisResultFigureError(
            "Central comparison rows disagree with the audit's model-data provenance."
        )

    paired_audit: pd.DataFrame | None = None
    paired_intervals: pd.DataFrame | None = None
    if state == "final":
        if paired_audit_path is None or paired_intervals_path is None:
            raise AssertionError("Final comparison did not resolve paired outputs.")
        paired_audit = pd.read_csv(
            io.BytesIO(captured_csvs[SOURCE_PAIRED_AUDIT_FILENAME]),
            keep_default_na=False,
        )
        paired_intervals = pd.read_csv(
            io.BytesIO(captured_csvs[SOURCE_PAIRED_INTERVALS_FILENAME])
        )
        _require_columns(
            paired_audit,
            SOURCE_PAIRED_AUDIT_COLUMNS,
            str(paired_audit_path),
        )
        _require_columns(
            paired_intervals,
            SOURCE_PAIRED_INTERVAL_COLUMNS,
            str(paired_intervals_path),
        )
        if paired_audit.empty or paired_intervals.empty:
            raise ThesisResultFigureError(
                "Strict paired audit and interval tables must be non-empty."
            )
        if (
            paired_audit["comparison_id"].duplicated().any()
            or paired_intervals[["comparison_id", "metric"]].duplicated().any()
        ):
            raise ThesisResultFigureError(
                "Strict paired outputs contain duplicate comparison identities."
            )
        if not paired_audit["status"].eq("complete").all():
            raise ThesisResultFigureError(
                "Strict paired-comparison audit contains incomplete rows."
            )
        if set(paired_audit["comparison_id"].astype(str)) != set(
            paired_intervals["comparison_id"].astype(str)
        ):
            raise ThesisResultFigureError(
                "Strict paired audit and interval tables cover different comparisons."
            )
        valid_run_ids = set(complete_audit["run_id"].astype(str))
        reported_run_ids = set(paired_audit["candidate_run_id"].astype(str)) | set(
            paired_audit["reference_run_id"].astype(str)
        )
        if not reported_run_ids.issubset(valid_run_ids):
            raise ThesisResultFigureError(
                "Strict paired output references a run outside the complete audit."
            )
        for frame, label in (
            (paired_audit, "paired audit"),
            (paired_intervals, "paired intervals"),
        ):
            if not frame["model_data_batch_id"].astype(str).eq(batch_ids[0]).all():
                raise ThesisResultFigureError(
                    f"{label} has a different model-data batch identity."
                )
            if (
                not frame["model_data_manifest_sha256"]
                .astype(str)
                .eq(manifest_hashes[0])
                .all()
            ):
                raise ThesisResultFigureError(
                    f"{label} has a different model-data manifest hash."
                )
        expected_contracts = {
            "key_contract": "exact_resource_eic_timestamp_identity",
            "target_contract": "exact_binary_target_identity",
            "cluster_contract": "exact_resource_group_id_identity",
        }
        for field, expected in expected_contracts.items():
            if not paired_audit[field].astype(str).eq(expected).all():
                raise ThesisResultFigureError(
                    f"Strict paired audit violates {field}={expected!r}."
                )
        if not paired_intervals["metric"].isin(PAIRED_INFERENCE_METRICS).all():
            raise ThesisResultFigureError(
                "Strict paired intervals contain an unsupported metric."
            )
        expected_interval_keys = {
            (str(comparison_id), metric)
            for comparison_id in paired_audit["comparison_id"]
            for metric in PAIRED_INFERENCE_METRICS
        }
        actual_interval_keys = set(
            zip(
                paired_intervals["comparison_id"].astype(str),
                paired_intervals["metric"].astype(str),
                strict=True,
            )
        )
        if actual_interval_keys != expected_interval_keys:
            raise ThesisResultFigureError(
                "Strict paired intervals do not cover every required comparison-metric cell."
            )
        numeric_columns = (
            "row_count",
            "positive_count",
            "negative_count",
            "candidate_decision_threshold",
            "reference_decision_threshold",
            "candidate_predicted_positive_count",
            "reference_predicted_positive_count",
            "candidate_value",
            "reference_value",
            "difference",
            "ci_lower",
            "ci_upper",
            "standard_error",
            "confidence_level",
            "cluster_count",
            "multiplier_draws",
            "random_seed",
        )
        for field in numeric_columns:
            values = pd.to_numeric(paired_intervals[field], errors="coerce")
            if (
                values.isna().any()
                or not np.isfinite(values.to_numpy(dtype=float)).all()
            ):
                raise ThesisResultFigureError(
                    f"Strict paired intervals contain invalid {field}."
                )
            paired_intervals[field] = values
        for field in (
            "candidate_decision_threshold",
            "reference_decision_threshold",
        ):
            if not paired_intervals[field].between(0.0, 1.0).all():
                raise ThesisResultFigureError(
                    f"Strict paired intervals contain invalid {field}."
                )
        for field in (
            "candidate_predicted_positive_count",
            "reference_predicted_positive_count",
        ):
            values = paired_intervals[field]
            if (
                not np.equal(values, np.floor(values)).all()
                or (values < 0).any()
                or (values > paired_intervals["row_count"]).any()
            ):
                raise ThesisResultFigureError(
                    f"Strict paired intervals contain invalid {field}."
                )
        expected_metric_input = paired_intervals["metric"].map(
            {
                "raw_average_precision": "raw_probability",
                "raw_roc_auc": "raw_probability",
                "matthews_corrcoef": "selected_prediction",
            }
        )
        expected_decision_rule_scope = paired_intervals["metric"].map(
            {
                "raw_average_precision": "not_applicable_raw_ranking_metric",
                "raw_roc_auc": "not_applicable_raw_ranking_metric",
                "matthews_corrcoef": "persisted_fixed_per_run_no_reselection",
            }
        )
        if not paired_intervals["metric_input"].astype(str).equals(
            expected_metric_input
        ) or not paired_intervals["decision_rule_scope"].astype(str).equals(
            expected_decision_rule_scope
        ):
            raise ThesisResultFigureError(
                "Strict paired intervals violate the metric-input or fixed-decision-rule contract."
            )
        if not np.isclose(
            paired_intervals["confidence_level"].to_numpy(dtype=float),
            0.95,
            rtol=0.0,
            atol=1e-12,
        ).all():
            raise ThesisResultFigureError(
                "Thesis persistence intervals require the preregistered 95% level."
            )
        expected_difference = (
            paired_intervals["candidate_value"] - paired_intervals["reference_value"]
        )
        if not np.isclose(
            paired_intervals["difference"],
            expected_difference,
            rtol=1e-12,
            atol=1e-12,
        ).all():
            raise ThesisResultFigureError(
                "Strict paired interval differences violate candidate minus reference."
            )
        if (
            (paired_intervals["ci_lower"] > paired_intervals["difference"]).any()
            or (paired_intervals["difference"] > paired_intervals["ci_upper"]).any()
            or (paired_intervals["standard_error"] < 0.0).any()
        ):
            raise ThesisResultFigureError(
                "Strict paired interval bounds or standard errors are invalid."
            )
        paired_intervals["few_clusters"] = paired_intervals["few_clusters"].map(
            lambda value: _strict_boolean(value, label="few_clusters")
        )
        expected_few_clusters = paired_intervals["cluster_count"] < 30
        if not paired_intervals["few_clusters"].equals(expected_few_clusters):
            raise ThesisResultFigureError(
                "Strict paired few-cluster flags disagree with cluster counts."
            )
        if (
            not paired_intervals["cluster_unit"]
            .astype(str)
            .eq("resource_group_id")
            .all()
            or not paired_intervals["inference_method"]
            .astype(str)
            .eq("paired_cluster_multiplier_influence_function")
            .all()
        ):
            raise ThesisResultFigureError(
                "Strict paired intervals declare an unsupported cluster method."
            )
        expected_inference_metadata = {
            "inference_scope": (
                "conditional_on_fixed_fitted_models_calibrators_decision_rules_"
                "and_observed_test_clusters"
            ),
            "dependence_scope": (
                "arbitrary_within_resource_group; independent_between_groups"
            ),
            "multiplier_distribution": "rademacher",
        }
        for field, expected in expected_inference_metadata.items():
            if not paired_intervals[field].astype(str).eq(expected).all():
                raise ThesisResultFigureError(
                    f"Strict paired intervals violate {field}={expected!r}."
                )

    captured_paths = set(csv_paths.values())
    source_hashes = {
        _relative_label(path): sha256_file(path)
        for path in source_files
        if path not in captured_paths
    }
    source_hashes.update(
        {
            _relative_label(csv_paths[filename]): digest
            for filename, digest in captured_csv_hashes.items()
        }
    )
    return ComparisonSource(
        information_set=information_set,
        state=state,
        metrics=joined,
        audit=audit,
        status=audit_status,
        source_hashes=source_hashes,
        paired_audit=paired_audit,
        paired_intervals=paired_intervals,
    )


def _manifest_artifact_entry(
    manifest: Mapping[str, object],
    role: str,
) -> Mapping[str, object]:
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, Mapping):
        raise ThesisResultFigureError("Run manifest has no artifacts mapping.")
    entry = artifacts.get(role)
    if not isinstance(entry, Mapping):
        raise ThesisResultFigureError(f"Run manifest has no {role!r} artifact entry.")
    path = entry.get("path")
    digest = entry.get("sha256")
    if not isinstance(path, str) or not path:
        raise ThesisResultFigureError(f"Run manifest {role!r} path is invalid.")
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ThesisResultFigureError(f"Run manifest {role!r} SHA-256 is invalid.")
    return entry


def _manifest_artifact_path(
    run_root: Path,
    entry: Mapping[str, object],
    role: str,
) -> Path:
    return _resolve_reported_path(run_root, entry.get("path"), f"manifest {role} path")


def _assert_metric_match(
    left: Mapping[str, object],
    right: Mapping[str, object],
    field: str,
    *,
    label: str,
) -> None:
    if field not in left or field not in right:
        raise KeyError(f"{label} is missing metric field {field!r}.")
    left_value = left[field]
    right_value = right[field]
    if isinstance(left_value, (int, float)) and not isinstance(left_value, bool):
        if not np.isclose(
            float(left_value),
            float(right_value),
            rtol=1e-12,
            atol=1e-12,
        ):
            raise ThesisResultFigureError(
                f"{label} disagrees for {field}: {left_value!r} != {right_value!r}."
            )
    elif str(left_value) != str(right_value):
        raise ThesisResultFigureError(
            f"{label} disagrees for {field}: {left_value!r} != {right_value!r}."
        )


def _read_manifest_bound_main_metrics(
    row: pd.Series,
    *,
    runs_root: Path,
    information_set: str,
) -> ManifestMetricEvidence:
    manifest_path = _resolve_reported_path(
        runs_root,
        row["run_manifest_path"],
        "central audit run_manifest_path",
    )
    manifest_bytes = manifest_path.read_bytes()
    manifest = _json_object(manifest_path, "run manifest")
    if manifest.get("run_id") != str(row["run_generation_id"]):
        raise ThesisResultFigureError(
            f"Run-generation ID mismatch for {row['run_id']!r}."
        )
    context = manifest.get("context")
    if not isinstance(context, Mapping):
        raise ThesisResultFigureError(f"Run manifest has no context: {manifest_path}.")
    expected_context = {
        "information_set": information_set,
        "profile": str(row["model_profile"]),
        "target": str(row["target_column"]),
        "split": str(row["split_strategy"]),
        "run_variant": DEFAULT_RUN_VARIANT,
    }
    for field, expected_value in expected_context.items():
        if context.get(field) != expected_value:
            raise ThesisResultFigureError(
                f"Run manifest context has {field}={context.get(field)!r}; "
                f"expected {expected_value!r}: {manifest_path}."
            )
    run_root = manifest_path.parent
    metrics_entry = _manifest_artifact_entry(manifest, "metrics_json")
    metrics_csv_entry = _manifest_artifact_entry(manifest, "metrics_csv")
    predictions_entry = _manifest_artifact_entry(manifest, "test_predictions")
    metrics_path = _manifest_artifact_path(run_root, metrics_entry, "metrics_json")
    reported_metrics_path = _resolve_reported_path(
        runs_root,
        row["metrics_path"],
        "central metrics_path",
    )
    if metrics_path != reported_metrics_path:
        raise ThesisResultFigureError(
            f"Central comparison points to a metrics file outside its run manifest: {row['run_id']}."
        )
    metrics_csv_path = _manifest_artifact_path(
        run_root, metrics_csv_entry, "metrics_csv"
    )
    reported_metrics_csv_path = _resolve_reported_path(
        runs_root,
        row["metrics_csv_path"],
        "central metrics_csv_path",
    )
    if metrics_csv_path != reported_metrics_csv_path:
        raise ThesisResultFigureError(
            f"Central comparison points to a metrics CSV outside its run manifest: {row['run_id']}."
        )

    expected_metrics_sha256 = str(metrics_entry["sha256"])
    expected_metrics_csv_sha256 = str(metrics_csv_entry["sha256"])
    if sha256_file(metrics_path) != expected_metrics_sha256:
        raise ThesisResultFigureError(
            f"Manifest-bound metrics hash failed: {metrics_path}."
        )
    if sha256_file(metrics_csv_path) != expected_metrics_csv_sha256:
        raise ThesisResultFigureError(
            f"Manifest-bound metrics CSV hash failed: {metrics_csv_path}."
        )
    metrics = _json_object(metrics_path, "metrics JSON")
    metrics_csv_frame = pd.read_csv(metrics_csv_path)
    if len(metrics_csv_frame) != 1:
        raise ThesisResultFigureError(
            f"Metrics CSV must contain one row: {metrics_csv_path}."
        )
    metrics_csv = metrics_csv_frame.iloc[0].to_dict()
    for field in (
        "target_name",
        "n_samples",
        "support_class_1",
        *FULL_METRIC_FIELDS,
    ):
        _assert_metric_match(metrics, metrics_csv, field, label=str(metrics_csv_path))
    if str(metrics["target_name"]) != str(row["target_column"]):
        raise ThesisResultFigureError(
            f"Metrics target does not match central comparison for {row['run_id']}."
        )
    for field in ("raw_average_precision", "matthews_corrcoef"):
        _assert_metric_match(
            metrics,
            row.to_dict(),
            field,
            label=f"central comparison row {row['run_id']}",
        )
    if int(metrics["n_samples"]) != int(row["n_samples"]) or int(
        metrics["support_class_1"]
    ) != int(row["positive_samples"]):
        raise ThesisResultFigureError(
            f"Metrics supports disagree with central comparison for {row['run_id']}."
        )
    for field, lower, upper in (
        ("f1_class_1", 0.0, 1.0),
        ("brier_multiclass", 0.0, 2.0),
    ):
        value = float(metrics[field])
        if not np.isfinite(value) or not lower <= value <= upper:
            raise ThesisResultFigureError(
                f"Invalid manifest-bound {field} for {row['run_id']}: {value!r}."
            )
    if (
        sha256_file(metrics_path) != expected_metrics_sha256
        or sha256_file(metrics_csv_path) != expected_metrics_csv_sha256
    ):
        raise ThesisResultFigureError(
            f"Metric artifacts changed while being read for {row['run_id']}."
        )
    if manifest_path.read_bytes() != manifest_bytes:
        raise ThesisResultFigureError(
            f"Run manifest changed while being read for {row['run_id']}."
        )
    row_metrics_digest = str(row.get("metrics_json_sha256", ""))
    if row_metrics_digest and row_metrics_digest != expected_metrics_sha256:
        raise ThesisResultFigureError(
            f"Central audit metrics hash disagrees with the manifest for {row['run_id']}."
        )
    row_predictions_digest = str(row.get("predictions_sha256", ""))
    if row_predictions_digest and row_predictions_digest != str(
        predictions_entry["sha256"]
    ):
        raise ThesisResultFigureError(
            f"Central audit prediction hash disagrees with the manifest for {row['run_id']}."
        )
    return ManifestMetricEvidence(
        metrics=metrics,
        run_manifest_path=manifest_path,
        run_manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
        metrics_path=metrics_path,
        metrics_sha256=expected_metrics_sha256,
        predictions_sha256=str(predictions_entry["sha256"]),
    )


def _spec_lookup() -> dict[tuple[str, str, str, str], ModelRunSpec]:
    return {
        (
            spec.model_family,
            spec.model_profile,
            spec.split_strategy,
            spec.target_column,
        ): spec
        for spec in allowed_default_model_runs()
    }


def _horizon_label(target_column: str) -> str:
    match = re.search(r"_next_(\d+)_(\d+)h$", target_column)
    if match is None:
        raise ValueError(f"Unsupported target column: {target_column!r}.")
    return f"{match.group(1)}–{match.group(2)} h"


def _blank_provenance_row(
    *,
    figure_id: str,
    target_group: str,
    target_column: str,
    split_strategy: str,
    metric: str,
    candidate_label: str,
    reference_label: str,
    source_kind: str,
    source_state: str,
) -> dict[str, object]:
    return {
        "figure_id": figure_id,
        "target_group": target_group,
        "target_window": _horizon_label(target_column),
        "target_column": target_column,
        "horizon_index": START_TARGET_COLUMNS.index(
            target_column.replace(
                "unplanned_outage_active", "new_unplanned_outage_start"
            )
        ),
        "split_strategy": split_strategy,
        "metric": metric,
        "candidate_label": candidate_label,
        "reference_label": reference_label,
        "source_kind": source_kind,
        "source_state": source_state,
        "status": "missing",
        "error": "",
        "value": np.nan,
        "candidate_value": np.nan,
        "reference_value": np.nan,
        "candidate_run_id": "",
        "reference_run_id": "",
        "candidate_run_generation_id": "",
        "reference_run_generation_id": "",
        "candidate_manifest_path": "",
        "reference_manifest_path": "",
        "candidate_manifest_sha256": "",
        "reference_manifest_sha256": "",
        "candidate_metrics_path": "",
        "reference_metrics_path": "",
        "candidate_metrics_sha256": "",
        "reference_metrics_sha256": "",
        "candidate_predictions_sha256": "",
        "reference_predictions_sha256": "",
        "identity_target_sha256": "",
        "identity_target_rows": np.nan,
        "paired_comparison_id": "",
        "metric_input": "",
        "candidate_decision_threshold": np.nan,
        "reference_decision_threshold": np.nan,
        "candidate_predicted_positive_count": np.nan,
        "reference_predicted_positive_count": np.nan,
        "decision_rule_scope": "",
        "ci_lower": np.nan,
        "ci_upper": np.nan,
        "standard_error": np.nan,
        "confidence_level": np.nan,
        "cluster_count": np.nan,
        "few_clusters": np.nan,
        "cluster_unit": "",
        "inference_method": "",
        "inference_scope": "",
        "dependence_scope": "",
        "multiplier_distribution": "",
        "multiplier_draws": np.nan,
        "random_seed": np.nan,
        "paired_key_contract": "",
        "paired_target_contract": "",
        "paired_cluster_contract": "",
        "inference_interval_included": False,
    }


def _central_value(
    source: ComparisonSource,
    spec: ModelRunSpec,
    metric: str,
    *,
    runs_root: Path,
    evidence_cache: dict[str, ManifestMetricEvidence],
) -> tuple[float, pd.Series, ManifestMetricEvidence]:
    selected = source.metrics.loc[source.metrics["run_id"] == spec.run_id]
    if len(selected) != 1:
        audit = source.audit.loc[source.audit["run_id"] == spec.run_id]
        if len(audit) == 1:
            status = str(audit.iloc[0]["status"])
            error = str(audit.iloc[0]["error"])
            raise FileNotFoundError(f"{spec.run_id} is {status}: {error}")
        raise FileNotFoundError(
            f"{spec.run_id} is absent from the central comparison audit."
        )
    row = selected.iloc[0]
    evidence = evidence_cache.get(spec.run_id)
    if evidence is None:
        evidence = _read_manifest_bound_main_metrics(
            row,
            runs_root=runs_root,
            information_set=source.information_set,
        )
        evidence_cache[spec.run_id] = evidence
    if metric in row and pd.notna(row[metric]):
        value = float(row[metric])
    else:
        if metric not in evidence.metrics:
            raise KeyError(f"{spec.run_id} metrics are missing {metric!r}.")
        value = float(evidence.metrics[metric])
    if not np.isfinite(value):
        raise ThesisResultFigureError(f"{spec.run_id} has non-finite {metric}.")
    return value, row, evidence


def _run_provenance(
    row: pd.Series,
    evidence: ManifestMetricEvidence,
) -> dict[str, object]:
    return {
        "run_id": str(row["run_id"]),
        "run_generation_id": str(row["run_generation_id"]),
        "manifest_path": _relative_label(evidence.run_manifest_path),
        "manifest_sha256": evidence.run_manifest_sha256,
        "metrics_path": _relative_label(evidence.metrics_path),
        "metrics_sha256": evidence.metrics_sha256,
        "predictions_sha256": evidence.predictions_sha256,
    }


def _same_population(candidate: pd.Series, reference: pd.Series) -> None:
    for field in ("n_samples", "positive_samples"):
        if int(candidate[field]) != int(reference[field]):
            raise ThesisResultFigureError(
                f"Compared central runs disagree on {field}: "
                f"{candidate['run_id']} != {reference['run_id']}."
            )
    if not np.isclose(
        float(candidate["positive_share"]),
        float(reference["positive_share"]),
        rtol=0.0,
        atol=1e-15,
    ):
        raise ThesisResultFigureError(
            "Compared central runs have different prevalence."
        )
    candidate_digest = str(candidate.get("test_population_digest", ""))
    reference_digest = str(reference.get("test_population_digest", ""))
    if candidate_digest and reference_digest and candidate_digest != reference_digest:
        raise ThesisResultFigureError(
            "Compared central runs have different validated test-population digests."
        )


def _exact_test_population_digest(
    candidate: pd.Series,
    reference: pd.Series,
) -> str:
    """Require the strict audit's exact sorted test-population identity."""

    _same_population(candidate, reference)
    candidate_digest = str(candidate.get("test_population_digest", ""))
    reference_digest = str(reference.get("test_population_digest", ""))
    for label, digest in (
        ("candidate", candidate_digest),
        ("reference", reference_digest),
    ):
        if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ThesisResultFigureError(
                "Exact paired sensitivity requires a strict test-population "
                f"digest for the {label} run."
            )
    if candidate_digest != reference_digest:
        raise ThesisResultFigureError(
            "Exact paired sensitivity runs have different sorted "
            "(resource_eic, timestamp, resource_group_id, target) populations."
        )
    return candidate_digest


def _paired_metric_interval_metadata(
    source: ComparisonSource,
    candidate: ModelRunSpec,
    reference: ModelRunSpec,
    *,
    metric: str,
    candidate_row: pd.Series,
    reference_row: pd.Series,
    candidate_value: float,
    reference_value: float,
) -> dict[str, object]:
    """Resolve one paired 95% metric cluster-sensitivity interval and audit."""

    if source.state == "provisional":
        return {}
    if metric not in PAIRED_INFERENCE_METRICS:
        raise ThesisResultFigureError(
            f"No strict paired interval is defined for metric {metric!r}."
        )
    if source.paired_audit is None or source.paired_intervals is None:
        raise ThesisResultFigureError(
            "Final paired metric inference requires strict paired comparison outputs."
        )
    if (
        candidate.model_family == MODEL_FAMILY_LIGHTGBM
        and reference.model_family == MODEL_FAMILY_PERSISTENCE
    ):
        comparison_kind = "lightgbm_vs_persistence"
    elif (
        candidate.model_family == reference.model_family
        and candidate.model_profile == MODEL_PROFILE_SMARD
        and reference.model_profile == MODEL_PROFILE_PAIRED_BASELINE
    ):
        comparison_kind = "smard_vs_paired_baseline"
    else:
        raise ThesisResultFigureError(
            "No strict paired comparison is defined for "
            f"{candidate.run_id} versus {reference.run_id}."
        )
    selected = source.paired_intervals.loc[
        (source.paired_intervals["comparison_kind"] == comparison_kind)
        & (source.paired_intervals["candidate_run_id"] == candidate.run_id)
        & (source.paired_intervals["reference_run_id"] == reference.run_id)
        & (source.paired_intervals["metric"] == metric)
    ]
    if len(selected) != 1:
        raise ThesisResultFigureError(
            "Strict paired output does not contain exactly one "
            f"{comparison_kind} {metric} interval for {candidate.run_id}."
        )
    interval = selected.iloc[0]
    comparison_id = str(interval["comparison_id"])
    audit = source.paired_audit.loc[
        source.paired_audit["comparison_id"] == comparison_id
    ]
    if len(audit) != 1:
        raise ThesisResultFigureError(
            f"Strict paired audit has no unique row for {comparison_id}."
        )
    audit_row = audit.iloc[0]
    expected_context = {
        "candidate_run_id": candidate.run_id,
        "reference_run_id": reference.run_id,
        "split_strategy": candidate.split_strategy,
        "target_column": candidate.target_column,
    }
    for field, expected in expected_context.items():
        if str(interval[field]) != expected or str(audit_row[field]) != expected:
            raise ThesisResultFigureError(
                f"Strict paired {comparison_kind} context disagrees on {field}."
            )
    expected_counts = {
        "row_count": int(candidate_row["n_samples"]),
        "positive_count": int(candidate_row["positive_samples"]),
        "negative_count": int(candidate_row["n_samples"])
        - int(candidate_row["positive_samples"]),
    }
    for field, expected in expected_counts.items():
        if int(interval[field]) != expected:
            raise ThesisResultFigureError(
                f"Strict paired {comparison_kind} interval has "
                f"{field}={interval[field]!r}; expected {expected}."
            )
    if int(audit_row["row_count"]) != expected_counts["row_count"] or int(
        audit_row["cluster_count"]
    ) != int(interval["cluster_count"]):
        raise ThesisResultFigureError(
            f"Strict paired {comparison_kind} audit disagrees on rows or clusters."
        )
    _same_population(candidate_row, reference_row)
    for actual, expected, label in (
        (float(interval["candidate_value"]), candidate_value, "candidate value"),
        (float(interval["reference_value"]), reference_value, "reference value"),
        (
            float(interval["difference"]),
            candidate_value - reference_value,
            "difference",
        ),
    ):
        if not np.isclose(actual, expected, rtol=1e-12, atol=1e-12):
            raise ThesisResultFigureError(
                f"Strict paired {comparison_kind} {label} disagrees with "
                "central metrics."
            )
    return {
        "paired_comparison_id": comparison_id,
        "metric_input": str(interval["metric_input"]),
        "candidate_decision_threshold": float(interval["candidate_decision_threshold"]),
        "reference_decision_threshold": float(interval["reference_decision_threshold"]),
        "candidate_predicted_positive_count": int(
            interval["candidate_predicted_positive_count"]
        ),
        "reference_predicted_positive_count": int(
            interval["reference_predicted_positive_count"]
        ),
        "decision_rule_scope": str(interval["decision_rule_scope"]),
        "ci_lower": float(interval["ci_lower"]),
        "ci_upper": float(interval["ci_upper"]),
        "standard_error": float(interval["standard_error"]),
        "confidence_level": float(interval["confidence_level"]),
        "cluster_count": int(interval["cluster_count"]),
        "few_clusters": bool(interval["few_clusters"]),
        "cluster_unit": str(interval["cluster_unit"]),
        "inference_method": str(interval["inference_method"]),
        "inference_scope": str(interval["inference_scope"]),
        "dependence_scope": str(interval["dependence_scope"]),
        "multiplier_distribution": str(interval["multiplier_distribution"]),
        "multiplier_draws": int(interval["multiplier_draws"]),
        "random_seed": int(interval["random_seed"]),
        "paired_key_contract": str(audit_row["key_contract"]),
        "paired_target_contract": str(audit_row["target_contract"]),
        "paired_cluster_contract": str(audit_row["cluster_contract"]),
        "inference_interval_included": True,
    }


def _absolute_cell(
    source: ComparisonSource,
    spec: ModelRunSpec,
    *,
    figure_id: str,
    metric: str,
    candidate_label: str,
    reference_label: str = "",
    reference_value_field: str | None = None,
    runs_root: Path,
    evidence_cache: dict[str, ManifestMetricEvidence],
) -> dict[str, object]:
    cell = _blank_provenance_row(
        figure_id=figure_id,
        target_group="start",
        target_column=spec.target_column,
        split_strategy=spec.split_strategy,
        metric=metric,
        candidate_label=candidate_label,
        reference_label=reference_label,
        source_kind="model_comparison",
        source_state=source.state,
    )
    cell["candidate_run_id"] = spec.run_id
    try:
        value, row, evidence = _central_value(
            source,
            spec,
            metric,
            runs_root=runs_root,
            evidence_cache=evidence_cache,
        )
        provenance = _run_provenance(row, evidence)
        cell.update(
            {
                "status": "complete",
                "value": value,
                "candidate_value": value,
                "reference_value": (
                    float(row[reference_value_field])
                    if reference_value_field is not None
                    else np.nan
                ),
                "candidate_run_generation_id": provenance["run_generation_id"],
                "candidate_manifest_path": provenance["manifest_path"],
                "candidate_manifest_sha256": provenance["manifest_sha256"],
                "candidate_metrics_path": provenance["metrics_path"],
                "candidate_metrics_sha256": provenance["metrics_sha256"],
                "candidate_predictions_sha256": provenance["predictions_sha256"],
            }
        )
    except FileNotFoundError as exc:
        cell["status"] = "missing"
        cell["error"] = str(exc)
    except Exception as exc:
        cell["status"] = "invalid"
        cell["error"] = str(exc)
    return cell


def _sample_prevalence_cell(
    source: ComparisonSource,
    spec: ModelRunSpec,
    *,
    target_group: str,
    runs_root: Path,
    evidence_cache: dict[str, ManifestMetricEvidence],
) -> dict[str, object]:
    cell = _blank_provenance_row(
        figure_id=FIGURE_IDS["sample_prevalence"],
        target_group=target_group,
        target_column=spec.target_column,
        split_strategy=spec.split_strategy,
        metric="n_samples_positive_share",
        candidate_label="Full-baseline final test observations",
        reference_label="Positive share",
        source_kind="model_comparison",
        source_state=source.state,
    )
    cell["candidate_run_id"] = spec.run_id
    try:
        sample_count, row, evidence = _central_value(
            source,
            spec,
            "n_samples",
            runs_root=runs_root,
            evidence_cache=evidence_cache,
        )
        provenance = _run_provenance(row, evidence)
        positive_share = float(row["positive_share"])
        cell.update(
            {
                "status": "complete",
                "value": sample_count,
                "candidate_value": sample_count,
                "reference_value": positive_share,
                "candidate_run_generation_id": provenance["run_generation_id"],
                "candidate_manifest_path": provenance["manifest_path"],
                "candidate_manifest_sha256": provenance["manifest_sha256"],
                "candidate_metrics_path": provenance["metrics_path"],
                "candidate_metrics_sha256": provenance["metrics_sha256"],
                "candidate_predictions_sha256": provenance["predictions_sha256"],
            }
        )
    except FileNotFoundError as exc:
        cell["status"] = "missing"
        cell["error"] = str(exc)
    except Exception as exc:
        cell["status"] = "invalid"
        cell["error"] = str(exc)
    return cell


def _delta_cell(
    source: ComparisonSource,
    candidate: ModelRunSpec,
    reference: ModelRunSpec,
    *,
    figure_id: str,
    target_group: str,
    metric: str,
    candidate_label: str,
    reference_label: str,
    runs_root: Path,
    evidence_cache: dict[str, ManifestMetricEvidence],
    require_exact_population_digest: bool = False,
    include_strict_paired_interval: bool = False,
) -> dict[str, object]:
    cell = _blank_provenance_row(
        figure_id=figure_id,
        target_group=target_group,
        target_column=candidate.target_column,
        split_strategy=candidate.split_strategy,
        metric=metric,
        candidate_label=candidate_label,
        reference_label=reference_label,
        source_kind="model_comparison",
        source_state=source.state,
    )
    cell["candidate_run_id"] = candidate.run_id
    cell["reference_run_id"] = reference.run_id
    try:
        candidate_value, candidate_row, candidate_evidence = _central_value(
            source,
            candidate,
            metric,
            runs_root=runs_root,
            evidence_cache=evidence_cache,
        )
        reference_value, reference_row, reference_evidence = _central_value(
            source,
            reference,
            metric,
            runs_root=runs_root,
            evidence_cache=evidence_cache,
        )
        _same_population(candidate_row, reference_row)
        identity_digest = (
            _exact_test_population_digest(candidate_row, reference_row)
            if require_exact_population_digest
            else ""
        )
        candidate_provenance = _run_provenance(candidate_row, candidate_evidence)
        reference_provenance = _run_provenance(reference_row, reference_evidence)
        interval_metadata = (
            _paired_metric_interval_metadata(
                source,
                candidate,
                reference,
                metric=metric,
                candidate_row=candidate_row,
                reference_row=reference_row,
                candidate_value=candidate_value,
                reference_value=reference_value,
            )
            if include_strict_paired_interval
            else {}
        )
        cell.update(
            {
                "status": "complete",
                "value": candidate_value - reference_value,
                "candidate_value": candidate_value,
                "reference_value": reference_value,
                "candidate_run_generation_id": candidate_provenance[
                    "run_generation_id"
                ],
                "reference_run_generation_id": reference_provenance[
                    "run_generation_id"
                ],
                "candidate_manifest_path": candidate_provenance["manifest_path"],
                "reference_manifest_path": reference_provenance["manifest_path"],
                "candidate_manifest_sha256": candidate_provenance["manifest_sha256"],
                "reference_manifest_sha256": reference_provenance["manifest_sha256"],
                "candidate_metrics_path": candidate_provenance["metrics_path"],
                "reference_metrics_path": reference_provenance["metrics_path"],
                "candidate_metrics_sha256": candidate_provenance["metrics_sha256"],
                "reference_metrics_sha256": reference_provenance["metrics_sha256"],
                "candidate_predictions_sha256": candidate_provenance[
                    "predictions_sha256"
                ],
                "reference_predictions_sha256": reference_provenance[
                    "predictions_sha256"
                ],
                "identity_target_sha256": identity_digest,
                "identity_target_rows": (
                    int(candidate_row["n_samples"])
                    if require_exact_population_digest
                    else np.nan
                ),
                **interval_metadata,
            }
        )
    except FileNotFoundError as exc:
        cell["status"] = "missing"
        cell["error"] = str(exc)
    except Exception as exc:
        cell["status"] = "invalid"
        cell["error"] = str(exc)
    return cell


def build_start_figure_provenance(
    source: ComparisonSource,
    *,
    runs_root: Path,
) -> list[dict[str, object]]:
    """Build the nine-horizon full-baseline Logistic/LightGBM preview."""

    specs = _spec_lookup()
    evidence_cache: dict[str, ManifestMetricEvidence] = {}
    rows: list[dict[str, object]] = []
    for split in SPLIT_STRATEGIES:
        for target in START_TARGET_COLUMNS:
            for family in (
                MODEL_FAMILY_LOGISTIC_REGRESSION,
                MODEL_FAMILY_LIGHTGBM,
            ):
                spec = specs[(family, MODEL_PROFILE_BASELINE, split, target)]
                rows.append(
                    _absolute_cell(
                        source,
                        spec,
                        figure_id=FIGURE_IDS["start_ap"],
                        metric="raw_average_precision",
                        candidate_label=FAMILY_LABELS[family],
                        reference_label="Test prevalence",
                        reference_value_field="positive_share",
                        runs_root=runs_root,
                        evidence_cache=evidence_cache,
                    )
                )
                rows.append(
                    _absolute_cell(
                        source,
                        spec,
                        figure_id=FIGURE_IDS["start_mcc"],
                        metric="matthews_corrcoef",
                        candidate_label=FAMILY_LABELS[family],
                        runs_root=runs_root,
                        evidence_cache=evidence_cache,
                    )
                )
    return rows


def build_main_figure_provenance(
    source: ComparisonSource,
    *,
    runs_root: Path,
) -> list[dict[str, object]]:
    """Build every requested central-comparison figure cell in stable order."""

    specs = _spec_lookup()
    evidence_cache: dict[str, ManifestMetricEvidence] = {}
    rows = build_start_figure_provenance(source, runs_root=runs_root)

    active_targets = tuple(
        target.replace(
            "new_unplanned_outage_start",
            "unplanned_outage_active",
        )
        for target in START_TARGET_COLUMNS
    )
    for target_group, targets in (
        ("start", START_TARGET_COLUMNS),
        ("active", active_targets),
    ):
        for split in SPLIT_STRATEGIES:
            for target in targets:
                rows.append(
                    _sample_prevalence_cell(
                        source,
                        specs[
                            (
                                MODEL_FAMILY_LIGHTGBM,
                                MODEL_PROFILE_BASELINE,
                                split,
                                target,
                            )
                        ],
                        target_group=target_group,
                        runs_root=runs_root,
                        evidence_cache=evidence_cache,
                    )
                )
    for split in SPLIT_STRATEGIES:
        for target in active_targets:
            candidate = specs[
                (MODEL_FAMILY_LIGHTGBM, MODEL_PROFILE_BASELINE, split, target)
            ]
            reference = specs[
                (MODEL_FAMILY_PERSISTENCE, MODEL_PROFILE_BASELINE, split, target)
            ]
            for metric in (
                "raw_average_precision",
                "matthews_corrcoef",
                "f1_class_1",
            ):
                rows.append(
                    _delta_cell(
                        source,
                        candidate,
                        reference,
                        figure_id=FIGURE_IDS["persistence"],
                        target_group="active",
                        metric=metric,
                        candidate_label="LightGBM, full baseline",
                        reference_label="Persistence, full cohort",
                        runs_root=runs_root,
                        evidence_cache=evidence_cache,
                        include_strict_paired_interval=(
                            metric in {"raw_average_precision", "matthews_corrcoef"}
                        ),
                    )
                )

    for target_group, targets, figure_id in (
        ("start", START_TARGET_COLUMNS, FIGURE_IDS["smard_start"]),
        ("active", active_targets, FIGURE_IDS["smard_active"]),
    ):
        for split in SPLIT_STRATEGIES:
            for target in targets:
                candidate = specs[
                    (MODEL_FAMILY_LIGHTGBM, MODEL_PROFILE_SMARD, split, target)
                ]
                reference = specs[
                    (
                        MODEL_FAMILY_LIGHTGBM,
                        MODEL_PROFILE_PAIRED_BASELINE,
                        split,
                        target,
                    )
                ]
                for metric in (
                    "raw_average_precision",
                    "brier_multiclass",
                    "matthews_corrcoef",
                ):
                    rows.append(
                        _delta_cell(
                            source,
                            candidate,
                            reference,
                            figure_id=figure_id,
                            target_group=target_group,
                            metric=metric,
                            candidate_label="LightGBM, SMARD",
                            reference_label="LightGBM, paired baseline",
                            runs_root=runs_root,
                            evidence_cache=evidence_cache,
                            include_strict_paired_interval=(
                                metric in {"raw_average_precision", "matthews_corrcoef"}
                            ),
                        )
                    )

    for target_group, targets, figure_id in (
        ("start", START_TARGET_COLUMNS, FIGURE_IDS["no_pegel_start"]),
        ("active", active_targets, FIGURE_IDS["no_pegel_active"]),
    ):
        for split in SPLIT_STRATEGIES:
            for target in targets:
                candidate = specs[
                    (
                        MODEL_FAMILY_LIGHTGBM,
                        MODEL_TYPE_NO_PEGEL_BASELINE,
                        split,
                        target,
                    )
                ]
                reference = specs[
                    (MODEL_FAMILY_LIGHTGBM, MODEL_PROFILE_BASELINE, split, target)
                ]
                for metric in (
                    "raw_average_precision",
                    "brier_multiclass",
                    "matthews_corrcoef",
                ):
                    rows.append(
                        _delta_cell(
                            source,
                            candidate,
                            reference,
                            figure_id=figure_id,
                            target_group=target_group,
                            metric=metric,
                            candidate_label="LightGBM, no-Pegel baseline",
                            reference_label="LightGBM, full baseline",
                            runs_root=runs_root,
                            evidence_cache=evidence_cache,
                            require_exact_population_digest=True,
                        )
                    )
    return rows


def _input_batch_from_manifest(manifest: Mapping[str, object]) -> InputBatchContext:
    context = manifest.get("context")
    if not isinstance(context, Mapping):
        raise ThesisResultFigureError("Run manifest has no context mapping.")
    input_batch = context.get("input_batch")
    if not isinstance(input_batch, Mapping):
        raise ThesisResultFigureError(
            "Sensitivity run has no model-data batch context."
        )
    batch_id = input_batch.get("batch_id")
    manifest_sha256 = input_batch.get("manifest_sha256")
    if not isinstance(batch_id, str) or not batch_id:
        raise ThesisResultFigureError("Sensitivity run has an invalid batch_id.")
    if (
        not isinstance(manifest_sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", manifest_sha256) is None
    ):
        raise ThesisResultFigureError(
            "Sensitivity run has an invalid model-data manifest SHA-256."
        )
    return InputBatchContext(batch_id=batch_id, manifest_sha256=manifest_sha256)


def _sensitivity_specs() -> tuple[tuple[ModelRunSpec, ModelRunSpec], ...]:
    specs = _spec_lookup()
    pairs = []
    for target in START_TARGET_COLUMNS:
        default = specs[
            (
                MODEL_FAMILY_LIGHTGBM,
                MODEL_PROFILE_BASELINE,
                SENSITIVITY_SPLIT,
                target,
            )
        ]
        pairs.append(
            (
                default,
                replace(default, run_variant=DOWNSAMPLED_OPTUNA_RUN_VARIANT),
            )
        )
    return tuple(pairs)


def _validate_sensitivity_run(
    spec: ModelRunSpec,
    *,
    runs_root: Path,
) -> SensitivityRunEvidence:
    run_root = spec.analysis_dir(runs_root).parent
    manifest_path = run_root / "run_manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise FileNotFoundError(f"Missing sensitivity run manifest: {manifest_path}.")
    manifest_bytes = manifest_path.read_bytes()
    manifest = _json_object(manifest_path, "sensitivity run manifest")
    input_batch = _input_batch_from_manifest(manifest)
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, Mapping):
        raise ThesisResultFigureError(
            "Sensitivity run manifest has no artifacts mapping."
        )
    artifact_paths: dict[str, Path] = {}
    for role in artifacts:
        if not isinstance(role, str):
            raise ThesisResultFigureError("Sensitivity artifact role must be a string.")
        artifact_paths[role] = _manifest_artifact_path(
            run_root,
            _manifest_artifact_entry(manifest, role),
            role,
        )
    missing_core = sorted(set(CORE_ARTIFACT_ROLES).difference(artifact_paths))
    if missing_core:
        raise ThesisResultFigureError(
            "Sensitivity manifest is missing core artifacts: " + ", ".join(missing_core)
        )
    additional = {
        role: path
        for role, path in artifact_paths.items()
        if role not in CORE_ARTIFACT_ROLES
    }
    validated = validate_run_generation(
        run_root,
        expected_context=RunGenerationContext(
            family="analytics_lightgbm",
            profile=MODEL_PROFILE_BASELINE,
            target=spec.target_column,
            split=SENSITIVITY_SPLIT,
            information_set=INFORMATION_SET,
            run_variant=spec.run_variant,
            input_batch=input_batch,
        ),
        model_bundle=artifact_paths["model_bundle"],
        test_predictions=artifact_paths["test_predictions"],
        metrics_json=artifact_paths["metrics_json"],
        metrics_csv=artifact_paths["metrics_csv"],
        additional_artifacts=additional,
    )
    if manifest_path.read_bytes() != manifest_bytes:
        raise ThesisResultFigureError(
            f"Sensitivity run manifest changed during validation: {manifest_path}."
        )
    run_generation_id = validated.get("run_id")
    if not isinstance(run_generation_id, str):
        raise ThesisResultFigureError("Validated sensitivity manifest has no run_id.")

    metrics_entry = _manifest_artifact_entry(validated, "metrics_json")
    predictions_entry = _manifest_artifact_entry(validated, "test_predictions")
    metrics = _json_object(artifact_paths["metrics_json"], "sensitivity metrics JSON")
    metrics_csv_frame = pd.read_csv(artifact_paths["metrics_csv"])
    if len(metrics_csv_frame) != 1:
        raise ThesisResultFigureError(
            f"Sensitivity metrics CSV must contain one row: {artifact_paths['metrics_csv']}."
        )
    metrics_csv = metrics_csv_frame.iloc[0].to_dict()
    for field in (
        "target_name",
        "n_samples",
        "support_class_0",
        "support_class_1",
        "ranking_probability_source",
        "probability_metric_source",
        *FULL_METRIC_FIELDS,
    ):
        _assert_metric_match(
            metrics,
            metrics_csv,
            field,
            label=str(artifact_paths["metrics_csv"]),
        )
    if str(metrics["target_name"]) != spec.target_column:
        raise ThesisResultFigureError(
            f"Sensitivity metrics target mismatch for {spec.run_id}."
        )
    if (
        metrics["ranking_probability_source"] != "raw"
        or metrics["probability_metric_source"] != "calibrated"
    ):
        raise ThesisResultFigureError(
            f"Sensitivity metrics declare unsupported probability sources: {spec.run_id}."
        )
    for field, lower, upper in (
        ("raw_average_precision", 0.0, 1.0),
        ("brier_multiclass", 0.0, 2.0),
        ("matthews_corrcoef", -1.0, 1.0),
    ):
        value = float(metrics[field])
        if not np.isfinite(value) or not lower <= value <= upper:
            raise ThesisResultFigureError(
                f"Sensitivity metrics have invalid {field}={value!r}: {spec.run_id}."
            )
    return SensitivityRunEvidence(
        spec=spec,
        run_generation_id=run_generation_id,
        input_batch=input_batch,
        metrics=metrics,
        run_manifest_path=manifest_path,
        run_manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
        metrics_path=artifact_paths["metrics_json"],
        metrics_sha256=str(metrics_entry["sha256"]),
        predictions_path=artifact_paths["test_predictions"],
        predictions_sha256=str(predictions_entry["sha256"]),
    )


def _normalized_pair_array(array: pa.Array, column: str) -> pa.Array:
    if column == "resource_eic":
        return pc.cast(array, pa.string())
    if column == "timestamp":
        return pc.cast(array, pa.timestamp("ns", tz="UTC"))
    if column == "target":
        return pc.cast(array, pa.int8())
    return pc.cast(array, pa.string())


def _validate_prediction_batch_context(
    batch: pa.RecordBatch,
    *,
    target_column: str,
    path: Path,
) -> int:
    expected = {**PREDICTION_CONTEXT, "target_name": target_column}
    for column, expected_value in expected.items():
        array = _normalized_pair_array(
            batch.column(batch.schema.get_field_index(column)),
            column,
        )
        expected_text = str(expected_value)
        if array.null_count or not pc.all(pc.equal(array, expected_text)).as_py():
            raise ThesisResultFigureError(
                f"{path} has inconsistent prediction context column {column!r}."
            )
    contract_column = "test_predictions_contract_version"
    contract_array = _normalized_pair_array(
        batch.column(batch.schema.get_field_index(contract_column)),
        contract_column,
    )
    contract_values = set(pc.unique(contract_array).to_pylist())
    allowed_values = {
        str(version) for version in SUPPORTED_PREDICTION_CONTRACT_VERSIONS
    }
    if (
        contract_array.null_count
        or len(contract_values) != 1
        or not contract_values.issubset(allowed_values)
    ):
        raise ThesisResultFigureError(
            f"{path} has unsupported or mixed prediction contract versions."
        )
    return int(next(iter(contract_values)))


def _prediction_batches(
    path: Path,
    *,
    target_column: str,
    batch_rows: int,
) -> tuple[pq.ParquetFile, Iterator[pa.RecordBatch]]:
    try:
        parquet_file = pq.ParquetFile(path, page_checksum_verification=True)
    except TypeError:
        parquet_file = pq.ParquetFile(path)
    required = (
        *PAIR_IDENTITY_COLUMNS,
        *PREDICTION_CONTEXT,
        "test_predictions_contract_version",
        "target_name",
    )
    missing = sorted(set(required).difference(parquet_file.schema_arrow.names))
    if missing:
        raise KeyError(f"{path} is missing prediction columns: {', '.join(missing)}.")

    def batches() -> Iterator[pa.RecordBatch]:
        prediction_contract_version: int | None = None
        for batch in parquet_file.iter_batches(
            batch_size=batch_rows,
            columns=list(required),
            use_threads=False,
        ):
            batch_contract_version = _validate_prediction_batch_context(
                batch,
                target_column=target_column,
                path=path,
            )
            if prediction_contract_version is None:
                prediction_contract_version = batch_contract_version
            elif prediction_contract_version != batch_contract_version:
                raise ThesisResultFigureError(
                    f"{path} mixes prediction contract versions across batches."
                )
            yield batch

    return parquet_file, batches()


def compare_prediction_identity_streaming(
    left: SensitivityRunEvidence,
    right: SensitivityRunEvidence,
    *,
    batch_rows: int = PREDICTION_BATCH_ROWS,
) -> tuple[int, str]:
    """Prove exact ordered test-key/target equality using bounded batches."""

    if batch_rows <= 0:
        raise ValueError("batch_rows must be positive.")
    if left.spec.target_column != right.spec.target_column:
        raise ValueError("Sensitivity pair target columns must match.")
    if left.input_batch != right.input_batch:
        raise ThesisResultFigureError(
            "Sensitivity pair was trained from different model-data batch identities."
        )
    left_file, left_batches = _prediction_batches(
        left.predictions_path,
        target_column=left.spec.target_column,
        batch_rows=batch_rows,
    )
    right_file, right_batches = _prediction_batches(
        right.predictions_path,
        target_column=right.spec.target_column,
        batch_rows=batch_rows,
    )
    left_rows = left_file.metadata.num_rows
    right_rows = right_file.metadata.num_rows
    if left_rows != right_rows:
        raise ThesisResultFigureError(
            f"Sensitivity predictions have different row counts: {left_rows} != {right_rows}."
        )
    for evidence, row_count in ((left, left_rows), (right, right_rows)):
        if int(evidence.metrics["n_samples"]) != row_count:
            raise ThesisResultFigureError(
                f"Prediction row count disagrees with metrics for {evidence.spec.run_id}."
            )

    left_batch = next(left_batches, None)
    right_batch = next(right_batches, None)
    left_offset = 0
    right_offset = 0
    compared_rows = 0
    population_digest = hashlib.sha256()
    while left_batch is not None and right_batch is not None:
        length = min(
            left_batch.num_rows - left_offset,
            right_batch.num_rows - right_offset,
        )
        digest_frame: dict[str, object] = {}
        for column in PAIR_IDENTITY_COLUMNS:
            left_array = _normalized_pair_array(
                left_batch.column(left_batch.schema.get_field_index(column)).slice(
                    left_offset, length
                ),
                column,
            )
            right_array = _normalized_pair_array(
                right_batch.column(right_batch.schema.get_field_index(column)).slice(
                    right_offset, length
                ),
                column,
            )
            if left_array.null_count or right_array.null_count:
                raise ThesisResultFigureError(
                    f"Sensitivity prediction identity contains null {column} values."
                )
            if not left_array.equals(right_array):
                raise ThesisResultFigureError(
                    "Sensitivity predictions do not have identical ordered "
                    f"(resource_eic, timestamp, target) rows near offset {compared_rows}."
                )
            digest_frame[column] = left_array.to_pandas()
        target = np.asarray(digest_frame["target"], dtype=np.int8)
        if not np.isin(target, (0, 1)).all():
            raise ThesisResultFigureError(
                "Sensitivity prediction targets are not binary."
            )
        resources = pd.Series(digest_frame["resource_eic"], dtype="string")
        if resources.str.strip().eq("").any():
            raise ThesisResultFigureError(
                "Sensitivity prediction keys contain blank resources."
            )
        row_hashes = pd.util.hash_pandas_object(
            pd.DataFrame(digest_frame),
            index=False,
            categorize=False,
        ).to_numpy(dtype=np.uint64)
        population_digest.update(row_hashes.tobytes())
        compared_rows += length
        left_offset += length
        right_offset += length
        if left_offset == left_batch.num_rows:
            left_batch = next(left_batches, None)
            left_offset = 0
        if right_offset == right_batch.num_rows:
            right_batch = next(right_batches, None)
            right_offset = 0
    if left_batch is not None or right_batch is not None or compared_rows != left_rows:
        raise ThesisResultFigureError(
            "Sensitivity prediction iterators ended at different ordered rows."
        )
    return compared_rows, population_digest.hexdigest()


def _sensitivity_run_provenance(evidence: SensitivityRunEvidence) -> dict[str, object]:
    return {
        "run_id": evidence.spec.run_id,
        "run_generation_id": evidence.run_generation_id,
        "manifest_path": _relative_label(evidence.run_manifest_path),
        "manifest_sha256": evidence.run_manifest_sha256,
        "metrics_path": _relative_label(evidence.metrics_path),
        "metrics_sha256": evidence.metrics_sha256,
        "predictions_sha256": evidence.predictions_sha256,
    }


def build_sensitivity_provenance(
    *,
    runs_root: Path,
    batch_rows: int,
) -> list[dict[str, object]]:
    """Build the nine exact default-versus-Optuna sensitivity cells."""

    rows: list[dict[str, object]] = []
    for default_spec, tuned_spec in _sensitivity_specs():
        base = {
            metric: _blank_provenance_row(
                figure_id=FIGURE_IDS["sensitivity"],
                target_group="start",
                target_column=default_spec.target_column,
                split_strategy=SENSITIVITY_SPLIT,
                metric=metric,
                candidate_label="LightGBM, downsampled Optuna",
                reference_label="LightGBM, default",
                source_kind="exact_run_pair",
                source_state="manifest_validated",
            )
            for metric in (
                "raw_average_precision",
                "brier_multiclass",
                "matthews_corrcoef",
            )
        }
        for cell in base.values():
            cell["candidate_run_id"] = tuned_spec.run_id
            cell["reference_run_id"] = default_spec.run_id
        try:
            default = _validate_sensitivity_run(default_spec, runs_root=runs_root)
            tuned = _validate_sensitivity_run(tuned_spec, runs_root=runs_root)
            identity_rows, identity_digest = compare_prediction_identity_streaming(
                default,
                tuned,
                batch_rows=batch_rows,
            )
            default_provenance = _sensitivity_run_provenance(default)
            tuned_provenance = _sensitivity_run_provenance(tuned)
            for metric, cell in base.items():
                candidate_value = float(tuned.metrics[metric])
                reference_value = float(default.metrics[metric])
                cell.update(
                    {
                        "status": "complete",
                        "value": candidate_value - reference_value,
                        "candidate_value": candidate_value,
                        "reference_value": reference_value,
                        "candidate_run_generation_id": tuned_provenance[
                            "run_generation_id"
                        ],
                        "reference_run_generation_id": default_provenance[
                            "run_generation_id"
                        ],
                        "candidate_manifest_path": tuned_provenance["manifest_path"],
                        "reference_manifest_path": default_provenance["manifest_path"],
                        "candidate_manifest_sha256": tuned_provenance[
                            "manifest_sha256"
                        ],
                        "reference_manifest_sha256": default_provenance[
                            "manifest_sha256"
                        ],
                        "candidate_metrics_path": tuned_provenance["metrics_path"],
                        "reference_metrics_path": default_provenance["metrics_path"],
                        "candidate_metrics_sha256": tuned_provenance["metrics_sha256"],
                        "reference_metrics_sha256": default_provenance[
                            "metrics_sha256"
                        ],
                        "candidate_predictions_sha256": tuned_provenance[
                            "predictions_sha256"
                        ],
                        "reference_predictions_sha256": default_provenance[
                            "predictions_sha256"
                        ],
                        "identity_target_sha256": identity_digest,
                        "identity_target_rows": identity_rows,
                    }
                )
        except FileNotFoundError as exc:
            for cell in base.values():
                cell["status"] = "missing"
                cell["error"] = str(exc)
        except Exception as exc:
            for cell in base.values():
                cell["status"] = "invalid"
                cell["error"] = str(exc)
        rows.extend(base.values())
    return rows


def _figure_context() -> Mapping[str, object]:
    return {
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.titlesize": 10.5,
        "axes.labelsize": 9.5,
        "legend.fontsize": 8.5,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    }


def _save_figure(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.stem}.tmp{path.suffix}")
    temporary.unlink(missing_ok=True)
    try:
        fig.savefig(
            temporary,
            dpi=240 if path.suffix == ".png" else None,
            bbox_inches="tight",
            metadata={"Creator": "power-plant-unavailability thesis figure workflow"},
        )
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _save_figure_pair(fig: plt.Figure, output_dir: Path, stem: str) -> list[Path]:
    paths = [output_dir / f"{stem}.png", output_dir / f"{stem}.pdf"]
    for path in paths:
        _save_figure(fig, path)
    plt.close(fig)
    return paths


def _stamp_figure(
    fig: plt.Figure,
    *,
    provisional: bool,
    final_text: str = "Point estimates only",
    font_size: float = 7.2,
) -> None:
    fig.text(
        0.995,
        0.008,
        (
            "PROVISIONAL · pending cells appear as gaps · point estimates only"
            if provisional
            else final_text
        ),
        ha="right",
        va="bottom",
        fontsize=font_size,
        color=COLORS["grey"],
    )


def _annotate_missing(ax: plt.Axes, x: float) -> None:
    ax.text(
        x,
        0.04,
        "pending",
        transform=ax.get_xaxis_transform(),
        ha="center",
        va="bottom",
        rotation=90,
        fontsize=7,
        color=COLORS["grey"],
    )


def _plot_sample_prevalence(
    data: pd.DataFrame,
    *,
    output_dir: Path,
    provisional: bool,
) -> list[Path]:
    figure_id = FIGURE_IDS["sample_prevalence"]
    selected = data.loc[data["figure_id"] == figure_id]
    with plt.rc_context(_figure_context()):
        fig, axes = plt.subplots(2, 2, figsize=(9.2, 5.7), sharex=True)
        legend_handles: list[object] = []
        legend_labels: list[str] = []
        for row_index, target_group in enumerate(("start", "active")):
            for column_index, split in enumerate(SPLIT_STRATEGIES):
                ax = axes[row_index, column_index]
                rows = selected.loc[
                    (selected["target_group"] == target_group)
                    & (selected["split_strategy"] == split)
                ].sort_values("horizon_index")
                if len(rows) != len(START_TARGET_COLUMNS):
                    raise ThesisResultFigureError(
                        "Sample/prevalence figure does not contain all nine horizons."
                    )
                x = np.arange(len(START_TARGET_COLUMNS))
                samples = pd.to_numeric(rows["value"], errors="coerce").to_numpy(
                    dtype=float
                )
                prevalence = pd.to_numeric(
                    rows["reference_value"], errors="coerce"
                ).to_numpy(dtype=float)
                bars = ax.bar(
                    x,
                    samples,
                    width=0.72,
                    color=COLORS["blue"],
                    alpha=0.78,
                    label="Test observations",
                )
                prevalence_axis = ax.twinx()
                line = prevalence_axis.plot(
                    x,
                    prevalence,
                    color=COLORS["orange"],
                    marker="o",
                    markersize=3.8,
                    linewidth=1.35,
                    label="Positive share",
                )[0]
                prevalence_axis.set_ylim(bottom=0.0)
                prevalence_axis.spines["top"].set_visible(False)
                prevalence_axis.set_ylabel("Positive share")
                for position, value in zip(x, samples, strict=True):
                    if not np.isfinite(value):
                        _annotate_missing(ax, float(position))
                ax.grid(axis="y", color="#D9D9D9", linewidth=0.6)
                ax.set_axisbelow(True)
                ax.set_ylabel("Test observations")
                ax.set_title(
                    f"{target_group.capitalize()} targets · {SPLIT_LABELS[split]}"
                )
                if not legend_handles:
                    legend_handles.extend((bars, line))
                    legend_labels.extend(("Test observations", "Positive share"))
        horizon_labels = [_horizon_label(target) for target in START_TARGET_COLUMNS]
        for ax in axes[-1, :]:
            ax.set_xticks(
                np.arange(len(horizon_labels)),
                horizon_labels,
                rotation=35,
                ha="right",
            )
            ax.set_xlabel("Look-ahead target window")
        fig.legend(
            legend_handles,
            legend_labels,
            loc="lower center",
            ncol=2,
            frameon=False,
            bbox_to_anchor=(0.5, 0.045),
        )
        fig.tight_layout(rect=(0.0, 0.15, 1.0, 1.0))
        _stamp_figure(fig, provisional=provisional)
        return _save_figure_pair(fig, output_dir, figure_id)


def _ordered_start_model_values(
    split_data: pd.DataFrame,
    *,
    figure_id: str,
    split: str,
    label: str,
) -> np.ndarray:
    rows = split_data.loc[split_data["candidate_label"] == label].sort_values(
        "horizon_index"
    )
    if len(rows) != len(START_TARGET_COLUMNS):
        raise ThesisResultFigureError(
            f"Figure data does not have nine {figure_id}/{split}/{label} cells."
        )
    return pd.to_numeric(rows["value"], errors="coerce").to_numpy(dtype=float)


def _start_prevalence_values(split_data: pd.DataFrame, *, split: str) -> np.ndarray:
    prevalence_values: list[float] = []
    for horizon_index in range(len(START_TARGET_COLUMNS)):
        values = pd.to_numeric(
            split_data.loc[
                split_data["horizon_index"] == horizon_index,
                "reference_value",
            ],
            errors="coerce",
        ).dropna()
        if not values.empty and not np.allclose(
            values,
            values.iloc[0],
            rtol=0.0,
            atol=1e-15,
        ):
            raise ThesisResultFigureError(
                f"Start AP rows disagree on prevalence for {split}, "
                f"horizon index {horizon_index}."
            )
        prevalence_values.append(float(values.iloc[0]) if not values.empty else np.nan)
    prevalence = np.asarray(prevalence_values, dtype=float)
    if np.any(np.isfinite(prevalence) & (prevalence <= 0.0)):
        raise ThesisResultFigureError(
            f"Start AP prevalence must be positive for every complete {split} cell."
        )
    return prevalence


def _plot_start_average_precision(
    data: pd.DataFrame,
    *,
    output_dir: Path,
    provisional: bool,
    figure_id: str = FIGURE_IDS["start_ap"],
    series_styles: Sequence[tuple[str, str, str]] = FULL_START_SERIES,
) -> list[Path]:
    if not series_styles:
        raise ValueError("series_styles must contain at least one series.")
    selected = data.loc[data["figure_id"] == figure_id]
    with plt.rc_context(_figure_context()):
        fig, axes = plt.subplots(
            2,
            2,
            figsize=(9.2, 6.0),
            sharex="col",
            sharey="row",
            squeeze=False,
        )
        offsets = np.linspace(-0.14, 0.14, num=len(series_styles))
        if len(series_styles) == 1:
            offsets[:] = 0.0
        plotted_ap: list[float] = []
        plotted_lift: list[float] = []
        legend_handles: dict[str, object] = {}
        x = np.arange(len(START_TARGET_COLUMNS))
        for column_index, split in enumerate(SPLIT_STRATEGIES):
            ap_axis = axes[0, column_index]
            lift_axis = axes[1, column_index]
            split_data = selected.loc[selected["split_strategy"] == split]
            prevalence = _start_prevalence_values(split_data, split=split)
            plotted_ap.extend(prevalence[np.isfinite(prevalence)].tolist())
            prevalence_handle = ap_axis.scatter(
                x,
                prevalence,
                color=COLORS["grey"],
                marker="_",
                s=90,
                linewidths=1.8,
                label="Test prevalence",
                zorder=3,
            )
            legend_handles.setdefault("Test prevalence", prevalence_handle)
            for (label, color, marker), offset in zip(
                series_styles,
                offsets,
                strict=True,
            ):
                values = _ordered_start_model_values(
                    split_data,
                    figure_id=figure_id,
                    split=split,
                    label=label,
                )
                plotted_ap.extend(values[np.isfinite(values)].tolist())
                lift = np.full(values.shape, np.nan, dtype=float)
                valid_lift = (
                    np.isfinite(values) & np.isfinite(prevalence) & (prevalence > 0.0)
                )
                lift[valid_lift] = values[valid_lift] / prevalence[valid_lift]
                plotted_lift.extend(lift[np.isfinite(lift)].tolist())
                ap_handle = ap_axis.scatter(
                    x + offset,
                    values,
                    marker=marker,
                    s=30,
                    color=color,
                    edgecolor="white",
                    linewidth=0.6,
                    label=label,
                    zorder=4,
                )
                lift_axis.scatter(
                    x + offset,
                    lift,
                    marker=marker,
                    s=30,
                    color=color,
                    edgecolor="white",
                    linewidth=0.6,
                    zorder=4,
                )
                legend_handles.setdefault(label, ap_handle)
                for position, value in zip(x, values, strict=True):
                    if not np.isfinite(value):
                        _annotate_missing(ap_axis, float(position + offset))
                        _annotate_missing(lift_axis, float(position + offset))
            lift_axis.axhline(
                1.0,
                color=COLORS["grey"],
                linestyle=(0, (2, 2)),
                linewidth=1.0,
            )
            ap_axis.set_title(SPLIT_LABELS[split])
            lift_axis.set_xticks(
                x,
                [_horizon_label(target) for target in START_TARGET_COLUMNS],
                rotation=35,
                ha="right",
            )
            lift_axis.set_xlabel("Look-ahead target window")
            for ax in (ap_axis, lift_axis):
                ax.grid(axis="y", color="#D9D9D9", linewidth=0.6)
                ax.set_axisbelow(True)
        ap_upper = max(0.01, max(plotted_ap, default=0.01) * 1.18)
        axes[0, 0].set_ylim(0.0, min(1.0, ap_upper))
        lift_upper = max(1.1, max(plotted_lift, default=1.0) * 1.15)
        axes[1, 0].set_ylim(0.0, lift_upper)
        axes[0, 0].set_ylabel("Raw average precision")
        axes[1, 0].set_ylabel("AP / test prevalence")
        fig.legend(
            legend_handles.values(),
            legend_handles.keys(),
            loc="lower center",
            ncol=(
                3
                if len(legend_handles) >= 5
                else (2 if len(legend_handles) > 3 else len(legend_handles))
            ),
            frameon=False,
            bbox_to_anchor=(0.5, 0.025),
        )
        fig.tight_layout(rect=(0.0, 0.18, 1.0, 1.0))
        _stamp_figure(
            fig,
            provisional=provisional,
            final_text=(
                "Unconnected target-window estimates | "
                "AP/prevalence is descriptive lift | point estimates only"
            ),
        )
        return _save_figure_pair(fig, output_dir, figure_id)


def _plot_start_mcc(
    data: pd.DataFrame,
    *,
    output_dir: Path,
    provisional: bool,
    figure_id: str = FIGURE_IDS["start_mcc"],
    series_styles: Sequence[tuple[str, str, str]] = FULL_START_SERIES,
) -> list[Path]:
    if not series_styles:
        raise ValueError("series_styles must contain at least one series.")
    selected = data.loc[data["figure_id"] == figure_id]
    with plt.rc_context(_figure_context()):
        fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.8), sharey=True)
        plotted_values: list[float] = []
        legend_handles: dict[str, object] = {}
        x = np.arange(len(START_TARGET_COLUMNS))
        offsets = np.linspace(-0.14, 0.14, num=len(series_styles))
        if len(series_styles) == 1:
            offsets[:] = 0.0
        for ax, split in zip(axes, SPLIT_STRATEGIES, strict=True):
            split_data = selected.loc[selected["split_strategy"] == split]
            for (label, color, marker), offset in zip(
                series_styles,
                offsets,
                strict=True,
            ):
                values = _ordered_start_model_values(
                    split_data,
                    figure_id=figure_id,
                    split=split,
                    label=label,
                )
                plotted_values.extend(values[np.isfinite(values)].tolist())
                point_handle = ax.scatter(
                    x + offset,
                    values,
                    marker=marker,
                    s=30,
                    color=color,
                    edgecolor="white",
                    linewidth=0.6,
                    label=label,
                    zorder=4,
                )
                legend_handles.setdefault(label, point_handle)
                for position, value in zip(x, values, strict=True):
                    if not np.isfinite(value):
                        _annotate_missing(ax, float(position + offset))
            ax.set_title(SPLIT_LABELS[split])
            ax.set_xticks(
                x,
                [_horizon_label(target) for target in START_TARGET_COLUMNS],
                rotation=35,
                ha="right",
            )
            ax.set_xlabel("Look-ahead target window")
            ax.grid(axis="y", color="#D9D9D9", linewidth=0.6)
            ax.set_axisbelow(True)
            ax.axhline(0.0, color="#999999", linewidth=0.8)
        limit = max(
            0.1,
            max((abs(value) for value in plotted_values), default=0.1) * 1.2,
        )
        axes[0].set_ylim(-min(1.0, limit), min(1.0, limit))
        axes[0].set_ylabel(METRIC_LABELS["matthews_corrcoef"])
        fig.legend(
            legend_handles.values(),
            legend_handles.keys(),
            loc="lower center",
            ncol=len(legend_handles),
            frameon=False,
            bbox_to_anchor=(0.5, 0.045),
        )
        fig.tight_layout(rect=(0.0, 0.17, 1.0, 1.0))
        _stamp_figure(
            fig,
            provisional=provisional,
            final_text=(
                "Unconnected target-window estimates | "
                "selected-threshold MCC point estimates only"
            ),
        )
        return _save_figure_pair(fig, output_dir, figure_id)


def _paired_interval_panel_title(title: str, rows: pd.DataFrame) -> str:
    interval_rows = rows.loc[rows["inference_interval_included"].eq(True)]
    if interval_rows.empty:
        return title
    confidence_levels = pd.to_numeric(
        interval_rows["confidence_level"], errors="coerce"
    ).drop_duplicates()
    cluster_counts = pd.to_numeric(
        interval_rows["cluster_count"], errors="coerce"
    ).drop_duplicates()
    few_cluster_flags = interval_rows["few_clusters"].drop_duplicates()
    if (
        len(confidence_levels) != 1
        or len(cluster_counts) != 1
        or len(few_cluster_flags) != 1
    ):
        raise ThesisResultFigureError(
            "Cluster-sensitivity panel has inconsistent cluster metadata."
        )
    confidence = 100.0 * float(confidence_levels.iloc[0])
    cluster_count = int(cluster_counts.iloc[0])
    caution = " | few-cluster caution" if bool(few_cluster_flags.iloc[0]) else ""
    return (
        f"{title}\n{confidence:.0f}% cluster sensitivity | "
        f"{cluster_count} clusters{caution}"
    )


def _interval_plot_arrays(
    rows: pd.DataFrame,
    values: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    included = rows["inference_interval_included"].eq(True).to_numpy()
    lower = pd.to_numeric(rows["ci_lower"], errors="coerce").to_numpy(dtype=float)
    upper = pd.to_numeric(rows["ci_upper"], errors="coerce").to_numpy(dtype=float)
    finite_interval = (
        included & np.isfinite(values) & np.isfinite(lower) & np.isfinite(upper)
    )
    if np.any(finite_interval & ((lower > values) | (upper < values))):
        raise ThesisResultFigureError(
            "Cluster-sensitivity interval does not contain its point estimate."
        )
    return finite_interval, lower, upper


def _plot_persistence_comparison(
    data: pd.DataFrame,
    *,
    output_dir: Path,
    provisional: bool,
) -> list[Path]:
    figure_id = FIGURE_IDS["persistence"]
    selected = data.loc[data["figure_id"] == figure_id]
    persistence_context = {
        **_figure_context(),
        "font.size": 11.0,
        "axes.titlesize": 12.0,
        "axes.labelsize": 11.5,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
    }
    with plt.rc_context(persistence_context):
        fig, axes = plt.subplots(
            2,
            2,
            figsize=(9.2, 6.0),
            sharex=True,
            sharey="row",
            squeeze=False,
        )
        x = np.arange(len(START_TARGET_COLUMNS))
        ap_scale_values: list[float] = [0.0]
        mcc_scale_values: list[float] = [0.0]
        for column_index, split in enumerate(SPLIT_STRATEGIES):
            ap_axis = axes[0, column_index]
            mcc_axis = axes[1, column_index]
            ap_rows = selected.loc[
                (selected["split_strategy"] == split)
                & (selected["metric"] == "raw_average_precision")
            ].sort_values("horizon_index")
            if len(ap_rows) != len(START_TARGET_COLUMNS):
                raise ThesisResultFigureError(
                    f"Persistence raw-AP panel does not have nine {split} cells."
                )
            ap_values = pd.to_numeric(ap_rows["value"], errors="coerce").to_numpy(
                dtype=float
            )
            interval_mask, lower, upper = _interval_plot_arrays(ap_rows, ap_values)
            point_only_mask = np.isfinite(ap_values) & ~interval_mask
            if not provisional and point_only_mask.any():
                raise ThesisResultFigureError(
                    f"Final persistence raw-AP panel lacks paired intervals for {split}."
                )
            if interval_mask.any():
                centers = ap_values[interval_mask]
                ap_axis.errorbar(
                    x[interval_mask],
                    centers,
                    yerr=np.vstack(
                        (
                            centers - lower[interval_mask],
                            upper[interval_mask] - centers,
                        )
                    ),
                    fmt="o",
                    linestyle="none",
                    markersize=4.8,
                    capsize=2.5,
                    color=COLORS["blue"],
                    markeredgecolor="white",
                    markeredgewidth=0.55,
                    zorder=4,
                )
                ap_scale_values.extend(lower[interval_mask].tolist())
                ap_scale_values.extend(upper[interval_mask].tolist())
            if point_only_mask.any():
                ap_axis.scatter(
                    x[point_only_mask],
                    ap_values[point_only_mask],
                    marker="o",
                    s=28,
                    color=COLORS["blue"],
                    edgecolor="white",
                    linewidth=0.55,
                    zorder=4,
                )
                ap_scale_values.extend(ap_values[point_only_mask].tolist())
            for position, value in zip(x, ap_values, strict=True):
                if not np.isfinite(value):
                    _annotate_missing(ap_axis, float(position))
            ap_axis.axhline(
                0.0,
                color=COLORS["grey"],
                linestyle=(0, (2, 2)),
                linewidth=1.0,
            )
            ap_axis.set_title(
                _paired_interval_panel_title(SPLIT_LABELS[split], ap_rows)
            )

            mcc_rows = selected.loc[
                (selected["split_strategy"] == split)
                & (selected["metric"] == "matthews_corrcoef")
            ].sort_values("horizon_index")
            if len(mcc_rows) != len(START_TARGET_COLUMNS):
                raise ThesisResultFigureError(
                    f"Persistence MCC panel does not have nine {split} cells."
                )
            mcc_values = pd.to_numeric(mcc_rows["value"], errors="coerce").to_numpy(
                dtype=float
            )
            interval_mask, lower, upper = _interval_plot_arrays(mcc_rows, mcc_values)
            point_only_mask = np.isfinite(mcc_values) & ~interval_mask
            if not provisional and point_only_mask.any():
                raise ThesisResultFigureError(
                    f"Final persistence MCC panel lacks paired intervals for {split}."
                )
            if interval_mask.any():
                centers = mcc_values[interval_mask]
                mcc_axis.errorbar(
                    x[interval_mask],
                    centers,
                    yerr=np.vstack(
                        (
                            centers - lower[interval_mask],
                            upper[interval_mask] - centers,
                        )
                    ),
                    fmt="o",
                    linestyle="none",
                    markersize=4.8,
                    capsize=2.5,
                    color=COLORS["blue"],
                    markeredgecolor="white",
                    markeredgewidth=0.55,
                    zorder=4,
                )
                mcc_scale_values.extend(lower[interval_mask].tolist())
                mcc_scale_values.extend(upper[interval_mask].tolist())
            if point_only_mask.any():
                mcc_axis.scatter(
                    x[point_only_mask],
                    mcc_values[point_only_mask],
                    marker="o",
                    s=28,
                    color=COLORS["blue"],
                    edgecolor="white",
                    linewidth=0.55,
                    zorder=4,
                )
                mcc_scale_values.extend(mcc_values[point_only_mask].tolist())
            for position, value in zip(x, mcc_values, strict=True):
                if not np.isfinite(value):
                    _annotate_missing(mcc_axis, float(position))
            mcc_axis.axhline(
                0.0,
                color=COLORS["grey"],
                linestyle=(0, (2, 2)),
                linewidth=1.0,
            )
            mcc_axis.set_xticks(
                x,
                [_horizon_label(target) for target in START_TARGET_COLUMNS],
                rotation=35,
                ha="right",
            )
            mcc_axis.set_xlabel("Look-ahead target window")
            for ax in (ap_axis, mcc_axis):
                ax.grid(axis="y", color="#D9D9D9", linewidth=0.6)
                ax.set_axisbelow(True)
        ap_limit = max(
            0.01,
            max((abs(value) for value in ap_scale_values), default=0.01) * 1.15,
        )
        axes[0, 0].set_ylim(-min(1.0, ap_limit), min(1.0, ap_limit))
        mcc_limit = max(
            0.01,
            max((abs(value) for value in mcc_scale_values), default=0.01) * 1.15,
        )
        axes[1, 0].set_ylim(-min(2.0, mcc_limit), min(2.0, mcc_limit))
        axes[0, 0].set_ylabel("Delta raw AP")
        axes[1, 0].set_ylabel("Delta MCC\n(selected threshold)")
        fig.suptitle("LightGBM versus persistence (full cohort)", fontsize=13.0)
        fig.tight_layout(rect=(0.0, 0.08, 1.0, 0.96))
        _stamp_figure(
            fig,
            provisional=provisional,
            final_text=(
                "Raw AP and selected-threshold MCC: 95% conditional cluster sensitivity"
            ),
            font_size=9.5,
        )
        return _save_figure_pair(fig, output_dir, figure_id)


def _annotate_missing_forest(ax: plt.Axes, y: float) -> None:
    ax.text(
        0.02,
        y,
        "pending",
        transform=ax.get_yaxis_transform(),
        ha="left",
        va="center",
        fontsize=7,
        color=COLORS["grey"],
    )


def _plot_smard_raw_ap_forest(
    data: pd.DataFrame,
    *,
    output_dir: Path,
    provisional: bool,
) -> list[Path]:
    selected = data.loc[
        data["figure_id"].isin((FIGURE_IDS["smard_start"], FIGURE_IDS["smard_active"]))
        & data["metric"].eq("raw_average_precision")
    ]
    with plt.rc_context(_figure_context()):
        fig, axes = plt.subplots(
            2,
            2,
            figsize=(9.2, 7.2),
            sharex=True,
            sharey=True,
            squeeze=False,
        )
        y = np.arange(len(START_TARGET_COLUMNS))
        scale_values: list[float] = [0.0]
        for row_index, target_group in enumerate(("start", "active")):
            for column_index, split in enumerate(SPLIT_STRATEGIES):
                ax = axes[row_index, column_index]
                rows = selected.loc[
                    (selected["target_group"] == target_group)
                    & (selected["split_strategy"] == split)
                ].sort_values("horizon_index")
                if len(rows) != len(START_TARGET_COLUMNS):
                    raise ThesisResultFigureError(
                        "SMARD raw-AP forest panel does not contain all nine "
                        f"{target_group}/{split} horizons."
                    )
                values = pd.to_numeric(rows["value"], errors="coerce").to_numpy(
                    dtype=float
                )
                interval_mask, lower, upper = _interval_plot_arrays(rows, values)
                point_only_mask = np.isfinite(values) & ~interval_mask
                if not provisional and point_only_mask.any():
                    raise ThesisResultFigureError(
                        "Final SMARD raw-AP forest lacks paired intervals for "
                        f"{target_group}/{split}."
                    )
                if interval_mask.any():
                    centers = values[interval_mask]
                    ax.errorbar(
                        centers,
                        y[interval_mask],
                        xerr=np.vstack(
                            (
                                centers - lower[interval_mask],
                                upper[interval_mask] - centers,
                            )
                        ),
                        fmt="o",
                        linestyle="none",
                        markersize=4.6,
                        capsize=2.3,
                        color=COLORS["green"],
                        markeredgecolor="white",
                        markeredgewidth=0.55,
                        zorder=4,
                    )
                    scale_values.extend(lower[interval_mask].tolist())
                    scale_values.extend(upper[interval_mask].tolist())
                if point_only_mask.any():
                    ax.scatter(
                        values[point_only_mask],
                        y[point_only_mask],
                        marker="D",
                        s=27,
                        color=COLORS["green"],
                        edgecolor="white",
                        linewidth=0.55,
                        zorder=4,
                    )
                    scale_values.extend(values[point_only_mask].tolist())
                for position, value in zip(y, values, strict=True):
                    if not np.isfinite(value):
                        _annotate_missing_forest(ax, float(position))
                ax.axvline(
                    0.0,
                    color=COLORS["grey"],
                    linestyle=(0, (2, 2)),
                    linewidth=1.0,
                )
                ax.grid(axis="x", color="#D9D9D9", linewidth=0.6)
                ax.set_axisbelow(True)
                ax.set_title(
                    _paired_interval_panel_title(
                        f"{target_group.capitalize()} | {SPLIT_LABELS[split]}",
                        rows,
                    )
                )
                if column_index == 0:
                    ax.set_ylabel("Look-ahead target window")
        horizon_labels = [_horizon_label(target) for target in START_TARGET_COLUMNS]
        axes[0, 0].set_yticks(y, horizon_labels)
        axes[0, 0].invert_yaxis()
        limit = max(
            0.01,
            max((abs(value) for value in scale_values), default=0.01) * 1.12,
        )
        axes[0, 0].set_xlim(-min(1.0, limit), min(1.0, limit))
        for ax in axes[-1, :]:
            ax.set_xlabel("Raw AP difference (SMARD - paired baseline)")
        fig.suptitle(
            "SMARD profile minus paired baseline: raw average precision",
            fontsize=11.5,
        )
        fig.tight_layout(rect=(0.0, 0.06, 1.0, 0.96))
        _stamp_figure(
            fig,
            provisional=provisional,
            final_text=(
                "95% conditional cluster sensitivity | few-cluster panels marked"
            ),
        )
        return _save_figure_pair(
            fig,
            output_dir,
            SMARD_RAW_AP_FOREST_STEM,
        )


def _delta_axis(
    ax: plt.Axes,
    rows: pd.DataFrame,
    *,
    color: str,
    marker: str,
) -> None:
    ordered = rows.sort_values("horizon_index")
    if len(ordered) != len(START_TARGET_COLUMNS):
        raise ThesisResultFigureError(
            "Delta figure does not contain all nine horizons."
        )
    x = np.arange(len(START_TARGET_COLUMNS))
    values = pd.to_numeric(ordered["value"], errors="coerce").to_numpy(dtype=float)
    ax.plot(
        x,
        values,
        color=color,
        marker=marker,
        markersize=4.5,
        linewidth=1.5,
    )
    interval_mask = ordered["inference_interval_included"].eq(True).to_numpy()
    finite_interval_mask = (
        interval_mask
        & np.isfinite(values)
        & np.isfinite(
            pd.to_numeric(ordered["ci_lower"], errors="coerce").to_numpy(dtype=float)
        )
        & np.isfinite(
            pd.to_numeric(ordered["ci_upper"], errors="coerce").to_numpy(dtype=float)
        )
    )
    if finite_interval_mask.any():
        lower = pd.to_numeric(ordered["ci_lower"], errors="coerce").to_numpy(
            dtype=float
        )[finite_interval_mask]
        upper = pd.to_numeric(ordered["ci_upper"], errors="coerce").to_numpy(
            dtype=float
        )[finite_interval_mask]
        centers = values[finite_interval_mask]
        ax.errorbar(
            x[finite_interval_mask],
            centers,
            yerr=np.vstack((centers - lower, upper - centers)),
            fmt="none",
            ecolor=color,
            elinewidth=1.0,
            capsize=2.5,
            capthick=1.0,
        )
    for position, value in zip(x, values, strict=True):
        if not np.isfinite(value):
            _annotate_missing(ax, float(position))
    ax.axhline(0.0, color="#777777", linestyle=(0, (2, 2)), linewidth=1.0)
    ax.grid(axis="y", color="#D9D9D9", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.margins(x=0.05)


def _plot_delta_grid(
    data: pd.DataFrame,
    *,
    figure_id: str,
    metrics: Sequence[str],
    splits: Sequence[str],
    output_dir: Path,
    provisional: bool,
    color: str,
    marker: str,
    contrast_label: str,
    final_footer: str = "Point estimates only",
) -> list[Path]:
    selected = data.loc[data["figure_id"] == figure_id]
    with plt.rc_context(_figure_context()):
        fig, axes = plt.subplots(
            len(metrics),
            len(splits),
            figsize=(8.9 if len(splits) == 2 else 6.5, 2.55 * len(metrics)),
            sharex=True,
            squeeze=False,
        )
        for row_index, metric in enumerate(metrics):
            for column_index, split in enumerate(splits):
                ax = axes[row_index, column_index]
                rows = selected.loc[
                    (selected["metric"] == metric)
                    & (selected["split_strategy"] == split)
                ]
                _delta_axis(ax, rows, color=color, marker=marker)
                ax.set_ylabel(f"Δ {METRIC_LABELS[metric]}")
                if row_index == 0:
                    title = SPLIT_LABELS[split]
                    interval_rows = rows.loc[
                        rows["inference_interval_included"].eq(True)
                    ]
                    if not interval_rows.empty:
                        confidence_levels = pd.to_numeric(
                            interval_rows["confidence_level"], errors="coerce"
                        ).drop_duplicates()
                        cluster_counts = pd.to_numeric(
                            interval_rows["cluster_count"], errors="coerce"
                        ).drop_duplicates()
                        few_cluster_flags = interval_rows[
                            "few_clusters"
                        ].drop_duplicates()
                        if (
                            len(confidence_levels) != 1
                            or len(cluster_counts) != 1
                            or len(few_cluster_flags) != 1
                        ):
                            raise ThesisResultFigureError(
                                "Cluster-sensitivity panel has inconsistent cluster metadata."
                            )
                        confidence = 100.0 * float(confidence_levels.iloc[0])
                        cluster_count = int(cluster_counts.iloc[0])
                        caution = (
                            " · few-cluster caution"
                            if bool(few_cluster_flags.iloc[0])
                            else ""
                        )
                        title += (
                            f"\n{confidence:.0f}% cluster sensitivity | "
                            f"{cluster_count} clusters{caution}"
                        )
                    ax.set_title(title)
        horizon_labels = [_horizon_label(target) for target in START_TARGET_COLUMNS]
        for ax in axes[-1, :]:
            ax.set_xticks(
                np.arange(len(horizon_labels)), horizon_labels, rotation=35, ha="right"
            )
            ax.set_xlabel("Look-ahead target window")
        fig.suptitle(contrast_label, fontsize=11.5)
        fig.tight_layout(rect=(0.0, 0.035, 1.0, 0.965))
        _stamp_figure(
            fig,
            provisional=provisional,
            final_text=final_footer,
        )
        return _save_figure_pair(fig, output_dir, figure_id)


def _atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.unlink(missing_ok=True)
    try:
        frame.to_csv(temporary, index=False)
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _atomic_write_json(value: Mapping[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.unlink(missing_ok=True)
    try:
        temporary.write_text(
            json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False),
            encoding="utf-8",
        )
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _json_records(frame: pd.DataFrame) -> list[dict[str, object]]:
    normalized = frame.astype(object).where(pd.notna(frame), None)
    return normalized.to_dict(orient="records")


def _sorted_provenance(rows: Sequence[Mapping[str, object]]) -> pd.DataFrame:
    frame = pd.DataFrame(rows)
    figure_rank = {figure_id: index for index, figure_id in enumerate(FIGURE_STEMS)}
    metric_rank = {
        "n_samples_positive_share": 0,
        "raw_average_precision": 1,
        "brier_multiclass": 2,
        "matthews_corrcoef": 3,
        "f1_class_1": 4,
    }
    split_rank = {split: index for index, split in enumerate(SPLIT_STRATEGIES)}
    frame = frame.assign(
        _figure=frame["figure_id"].map(figure_rank),
        _metric=frame["metric"].map(metric_rank),
        _split=frame["split_strategy"].map(split_rank),
    )
    if frame[["_figure", "_metric", "_split"]].isna().any().any():
        raise ThesisResultFigureError("Figure provenance contains an unknown identity.")
    return (
        frame.sort_values(
            ["_figure", "_metric", "_split", "horizon_index", "candidate_label"],
            kind="mergesort",
        )
        .drop(columns=["_figure", "_metric", "_split"])
        .reset_index(drop=True)
    )


def generate_thesis_result_figures(
    *,
    runs_root: Path,
    comparison_dir: Path,
    output_dir: Path,
    information_set: str = INFORMATION_SET,
    allow_incomplete: bool = False,
    prediction_batch_rows: int = PREDICTION_BATCH_ROWS,
) -> dict[str, Path]:
    """Generate the full known-at-t suite or a known-futures start preview."""

    information_set = validate_information_set(information_set)
    source = load_comparison_source(
        comparison_dir,
        allow_incomplete=allow_incomplete,
        information_set=information_set,
    )
    full_known_at_t_suite = information_set == INFORMATION_SET
    if full_known_at_t_suite:
        rows = build_main_figure_provenance(source, runs_root=runs_root)
        rows.extend(
            build_sensitivity_provenance(
                runs_root=runs_root,
                batch_rows=prediction_batch_rows,
            )
        )
        active_figure_stems = FIGURE_STEMS
    else:
        rows = build_start_figure_provenance(source, runs_root=runs_root)
        active_figure_stems = (
            FIGURE_IDS["start_ap"],
            FIGURE_IDS["start_mcc"],
        )
    provenance = _sorted_provenance(rows)
    incomplete = provenance.loc[provenance["status"] != "complete"]
    if not allow_incomplete and not incomplete.empty:
        preview = "; ".join(
            f"{row.figure_id}/{row.target_window}/{row.split_strategy}/{row.metric}: "
            f"{row.status} ({row.error})"
            for row in incomplete.head(5).itertuples()
        )
        raise ThesisResultFigureError(
            f"Thesis result figures are incomplete ({len(incomplete)} cells): {preview}"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    provenance_json_path = output_dir / PROVENANCE_JSON_FILENAME
    provenance_json_path.unlink(missing_ok=True)
    provisional = source.state == "provisional" or not incomplete.empty
    output_paths: dict[str, Path] = {}
    if full_known_at_t_suite:
        for path in _plot_sample_prevalence(
            provenance,
            output_dir=output_dir,
            provisional=provisional,
        ):
            output_paths[path.stem + path.suffix] = path
    for path in _plot_start_average_precision(
        provenance,
        output_dir=output_dir,
        provisional=provisional,
    ):
        output_paths[path.stem + path.suffix] = path
    for path in _plot_start_mcc(
        provenance,
        output_dir=output_dir,
        provisional=provisional,
    ):
        output_paths[path.stem + path.suffix] = path
    if full_known_at_t_suite:
        for path in _plot_persistence_comparison(
            provenance,
            output_dir=output_dir,
            provisional=provisional,
        ):
            output_paths[path.stem + path.suffix] = path
        for figure_id in (FIGURE_IDS["smard_start"], FIGURE_IDS["smard_active"]):
            for path in _plot_delta_grid(
                provenance,
                figure_id=figure_id,
                metrics=(
                    "raw_average_precision",
                    "brier_multiclass",
                    "matthews_corrcoef",
                ),
                splits=SPLIT_STRATEGIES,
                output_dir=output_dir,
                provisional=provisional,
                color=COLORS["green"],
                marker="D",
                contrast_label="LightGBM: SMARD - paired baseline",
                final_footer=(
                    "Raw AP/MCC: 95% conditional cluster sensitivity | "
                    "Brier: point estimates"
                ),
            ):
                output_paths[path.stem + path.suffix] = path
        for path in _plot_smard_raw_ap_forest(
            provenance,
            output_dir=output_dir,
            provisional=provisional,
        ):
            output_paths[path.stem + path.suffix] = path
        for figure_id in (
            FIGURE_IDS["no_pegel_start"],
            FIGURE_IDS["no_pegel_active"],
        ):
            for path in _plot_delta_grid(
                provenance,
                figure_id=figure_id,
                metrics=(
                    "raw_average_precision",
                    "brier_multiclass",
                    "matthews_corrcoef",
                ),
                splits=SPLIT_STRATEGIES,
                output_dir=output_dir,
                provisional=provisional,
                color=COLORS["orange"],
                marker="^",
                contrast_label=(
                    "LightGBM: no-Pegel baseline − full baseline\n"
                    "Positive favours no-Pegel for AP/MCC; negative favours "
                    "no-Pegel for Brier"
                ),
            ):
                output_paths[path.stem + path.suffix] = path
        for path in _plot_delta_grid(
            provenance,
            figure_id=FIGURE_IDS["sensitivity"],
            metrics=(
                "raw_average_precision",
                "brier_multiclass",
                "matthews_corrcoef",
            ),
            splits=(SENSITIVITY_SPLIT,),
            output_dir=output_dir,
            provisional=provisional,
            color=COLORS["purple"],
            marker="s",
            contrast_label="LightGBM: downsampled Optuna − default",
        ):
            output_paths[path.stem + path.suffix] = path

    provenance_csv_path = output_dir / PROVENANCE_CSV_FILENAME
    _atomic_write_csv(provenance, provenance_csv_path)
    figure_completeness = []
    for figure_id in active_figure_stems:
        figure_rows = provenance.loc[provenance["figure_id"] == figure_id]
        figure_completeness.append(
            {
                "figure_id": figure_id,
                "expected_cells": len(figure_rows),
                "complete_cells": int((figure_rows["status"] == "complete").sum()),
                "missing_cells": int((figure_rows["status"] == "missing").sum()),
                "invalid_cells": int((figure_rows["status"] == "invalid").sum()),
            }
        )
    artifact_hashes = {
        _relative_label(path, output_dir): sha256_file(path)
        for path in (*output_paths.values(), provenance_csv_path)
    }
    interval_cells = provenance["inference_interval_included"].eq(True)
    few_cluster_interval_cells = interval_cells & provenance["few_clusters"].eq(True)
    status = {
        "contract_version": THESIS_FIGURE_CONTRACT_VERSION,
        "status": "provisional" if provisional else "final",
        "information_set": information_set,
        "figure_set": ("full_known_at_t" if full_known_at_t_suite else "start_preview"),
        "central_comparison_state": source.state,
        "allow_incomplete": allow_incomplete,
        "inference_intervals_included": bool(interval_cells.any()),
        "inference_interval_cells": int(interval_cells.sum()),
        "few_cluster_interval_cells": int(few_cluster_interval_cells.sum()),
        "interpretation": (
            "All panels report point estimates or arithmetic differences. In a "
            "final known_at_t suite, persistence and SMARD raw-AP and selected-threshold "
            "MCC rows add strict 95% conditional cluster-sensitivity diagnostics; F1, "
            "Brier, no-Pegel, and Optuna deltas remain point estimates."
        ),
        "expected_cells": len(provenance),
        "complete_cells": int((provenance["status"] == "complete").sum()),
        "missing_cells": int((provenance["status"] == "missing").sum()),
        "invalid_cells": int((provenance["status"] == "invalid").sum()),
        "optuna_sensitivity_included": full_known_at_t_suite,
        "no_pegel_sensitivity_included": full_known_at_t_suite,
        "prediction_pair_batch_rows": (
            prediction_batch_rows if full_known_at_t_suite else None
        ),
        "central_comparison_source_sha256": dict(source.source_hashes),
        "figure_completeness": figure_completeness,
        "artifact_sha256": artifact_hashes,
        "cells": _json_records(provenance),
    }
    _atomic_write_json(status, provenance_json_path)
    output_paths["provenance_csv"] = provenance_csv_path
    output_paths["provenance_json"] = provenance_json_path
    return output_paths


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description=(
            "Generate provenance-bound Chapter-5 figures from one validated central "
            "comparison. known_at_t adds exact no-Pegel and baseline/time Optuna "
            "sensitivities; known_futures publishes a reduced start AP/MCC suite. "
            "--allow-incomplete makes either suite explicitly provisional."
        )
    )
    parser.add_argument(
        "--information-set",
        choices=INFORMATION_SET_CHOICES,
        default=INFORMATION_SET,
    )
    parser.add_argument("--runs-root", type=Path)
    parser.add_argument("--comparison-dir", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument(
        "--allow-incomplete",
        action="store_true",
        help="Publish a provisional result with missing or invalid cells retained as gaps.",
    )
    parser.add_argument(
        "--prediction-batch-rows",
        type=int,
        default=PREDICTION_BATCH_ROWS,
        help="Maximum Parquet rows held per side during sensitivity identity checks.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the figure workflow from the command line."""

    args = parse_args(argv)
    information_set = validate_information_set(args.information_set)
    runs_root = args.runs_root or MODEL_OUTPUT_ROOT / information_set / "runs"
    comparison_name = (
        "model_comparison_provisional" if args.allow_incomplete else "model_comparison"
    )
    comparison_dir = args.comparison_dir or aggregate_summary_output_dir(
        runs_root.parent,
        comparison_name,
    )
    output_name = (
        "thesis_result_figures_provisional"
        if args.allow_incomplete
        else "thesis_result_figures"
    )
    output_dir = args.output_dir or aggregate_summary_output_dir(
        runs_root.parent,
        output_name,
    )
    paths = generate_thesis_result_figures(
        runs_root=runs_root,
        comparison_dir=comparison_dir,
        output_dir=output_dir,
        information_set=information_set,
        allow_incomplete=args.allow_incomplete,
        prediction_batch_rows=args.prediction_batch_rows,
    )
    status = _json_object(paths["provenance_json"], "thesis figure provenance")
    print(
        f"Thesis result figures {status['status']}: "
        f"{status['complete_cells']}/{status['expected_cells']} cells."
    )
    for label, path in paths.items():
        print(f"Wrote {label}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
