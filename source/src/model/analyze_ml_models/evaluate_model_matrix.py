"""Audit and compare complete or explicitly provisional model matrices."""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field as dataclass_field
import hashlib
import json
from pathlib import Path
import re

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, matthews_corrcoef, roc_auc_score

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from model.artifact_contract import (
    LIGHTGBM_BOOSTER_CONTRACT_VERSION,
    MODEL_BUNDLE_CONTRACT_VERSION,
    MODEL_DATA_CONTRACT_VERSION,
    contract_digest,
    input_file_signature,
    is_readable_model_version,
    runtime_versions,
    validate_model_bundle,
)
from model.data_io.contracts import (
    ACTIVE_TARGET_COLUMNS,
    DEFAULT_INFORMATION_SET,
    INFORMATION_SET_CHOICES,
    MODEL_DATA_MANIFEST_PATH,
    START_TARGET_COLUMNS,
    parquet_path_for_model_profile,
    validate_information_set,
)
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_NO_PEGEL_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
)
from model.data_io.parquet_contract import validate_model_data_batch
from model.data_io.parquet_io import validate_parquet_input_for_profile
from model.data_io.streaming.contracts import (
    CASE_CONTROL_SAMPLING_STRATEGY,
    SPLIT_STRATEGY_CHOICES,
)
from model.evaluation.reporting import (
    TEST_PREDICTIONS_CONTRACT_VERSION,
    compute_extended_metrics,
)
from model.evaluation.fixed_threshold import fixed_threshold_artifact_paths
from model.model_matrix_contract import (
    MIN_PAIRED_CLUSTER_COUNT,
    MODEL_FAMILY_LIGHTGBM,
    MODEL_FAMILY_LOGISTIC_REGRESSION as MODEL_FAMILY_LOGISTIC,
    MODEL_FAMILY_PERSISTENCE,
    MODEL_PROFILE_BASELINE,
    MODEL_PROFILE_PAIRED_BASELINE,
    MODEL_PROFILE_SMARD,
    MODEL_PROFILES,
)
from model.output_paths import (
    DEFAULT_RUN_VARIANT,
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
    DOWNSAMPLED_RUN_VARIANT,
    OPTUNA_RUN_VARIANT,
    aggregate_summary_output_dir,
    model_run_layout_from_runs_root,
)
from model.run_generation_contract import (
    InputBatchContext,
    RunGenerationContext,
    run_manifest_path,
    sha256_file,
    validate_run_generation,
    validate_run_generation_artifact_binding,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
MODEL_COMPARISON_CONTRACT_VERSION = 9
EXPECTED_MODEL_RUN_COUNT = 150
ALLOWED_DEFAULT_MODEL_RUN_COUNT = 252
DOCUMENTED_AUXILIARY_DEFAULT_RUN_COUNTS = {
    INFORMATION_SET_KNOWN_AT_T: 36,
    INFORMATION_SET_KNOWN_FUTURES: 36,
}
ARCHIVED_NO_IDENTITY_MODEL_PROFILE = "no_identity_baseline"
ARCHIVED_NO_IDENTITY_PREDICTION_COUNT = 18
EXPECTED_PAIRED_COMPARISON_COUNT = 162
DEFAULT_CONFIDENCE_LEVEL = 0.95
DEFAULT_MULTIPLIER_DRAWS = 9_999
DEFAULT_RANDOM_SEED = 42
SAMPLED_RUN_VARIANTS = (
    DOWNSAMPLED_RUN_VARIANT,
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
)
OPTUNA_RUN_VARIANTS = (
    OPTUNA_RUN_VARIANT,
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
)
MODEL_DATA_PROFILE_ALIASES = {
    MODEL_TYPE_CALENDAR_HISTORY: MODEL_PROFILE_BASELINE,
    MODEL_TYPE_NO_PEGEL_BASELINE: MODEL_PROFILE_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY: MODEL_PROFILE_PAIRED_BASELINE,
}
RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION = 1
RETAINED_MODEL_DATA_CONTRACT_VERSION = 4
RETAINED_HISTORICAL_VALIDATION_MODE = "strict_retained_prediction_v1_model_data_v4"
RETAINED_SIGNATURE_SAMPLE_BYTES = 64 * 1024
RETAINED_INPUT_SIGNATURE_FIELDS = frozenset(
    {"path", "size_bytes", "mtime_ns", "edge_blake2b"}
)
RETAINED_DATA_CONTRACT_FIELDS = frozenset(
    {
        "version",
        "input_signature",
        "target_column",
        "split_plan",
        "source_limit",
        "train_limit",
        "training_sampling_strategy",
        "preprocessor_signature",
    }
)
RETAINED_LIGHTGBM_BOOSTER_CONTRACT_VERSION = 1
RETAINED_LIGHTGBM_BOOSTER_FIELDS = frozenset({"version", "generation", "signature"})

PRIMARY_METRICS = ("raw_average_precision", "raw_roc_auc")
PAIRED_INFERENCE_METRICS = (*PRIMARY_METRICS, "matthews_corrcoef")
CORE_METRIC_ARTIFACT_FIELDS = (
    "n_samples",
    "support_class_0",
    "support_class_1",
    "matthews_corrcoef",
    "raw_roc_auc",
    "raw_average_precision",
    "roc_auc",
    "average_precision",
    "ranking_probability_source",
    "probability_metric_source",
    "target_name",
)
FULL_NUMERIC_METRIC_FIELDS = (
    "n_samples",
    "accuracy",
    "n_classes",
    "precision_class_0",
    "recall_class_0",
    "f1_class_0",
    "support_class_0",
    "precision_class_1",
    "recall_class_1",
    "f1_class_1",
    "support_class_1",
    "macro_precision",
    "macro_recall",
    "macro_f1",
    "balanced_accuracy",
    "cohen_kappa",
    "matthews_corrcoef",
    "mean_prediction_confidence",
    "brier_multiclass",
    "log_loss",
    "roc_auc",
    "average_precision",
    "raw_roc_auc",
    "raw_average_precision",
    "calibrated_roc_auc",
    "calibrated_average_precision",
)
FULL_METRIC_ARTIFACT_FIELDS = (
    *FULL_NUMERIC_METRIC_FIELDS,
    "ranking_probability_source",
    "probability_metric_source",
    "model_name",
    "target_name",
)
KEY_COLUMNS = ("resource_eic", "timestamp")
REQUIRED_PREDICTION_COLUMNS = {
    *KEY_COLUMNS,
    "resource_group_id",
    "target",
    "raw_probability",
    "calibrated_probability",
    "selected_prediction",
    "split",
    "split_strategy",
    "information_set",
    "model_type",
    "profile",
    "model_name",
    "target_name",
    "input_signature",
    "decision_threshold",
    "test_predictions_contract_version",
}
CORE_RUN_GENERATION_ROLES = {
    "model_bundle",
    "test_predictions",
    "metrics_json",
    "metrics_csv",
}
MODEL_ARTIFACT_CONTRACTS = {
    MODEL_FAMILY_LIGHTGBM: (
        "lightgbm_model.joblib",
        "analytics_lightgbm",
    ),
    MODEL_FAMILY_LOGISTIC: (
        "logistic_regression_model.joblib",
        "analytics_logistic_regression",
    ),
    MODEL_FAMILY_PERSISTENCE: (
        "naive_current_state_model.joblib",
        "analytics_naive_current_state",
    ),
}
STALE_SUCCESS_OUTPUTS = (
    "model_matrix_metrics.csv",
    "model_matrix_summary.csv",
    "paired_comparison_audit.csv",
    "paired_metric_intervals.csv",
    "paired_raw_metric_intervals.csv",
    "provisional_comparison_status.json",
)
MATRIX_AUDIT_OUTPUTS = (
    "model_matrix_audit.csv",
    "model_matrix_audit.json",
)
SUCCESS_FIGURE_PATTERNS = (
    "raw_ranking_metric_matrix_*.png",
    "raw_ranking_metric_matrix_*.pdf",
    "mcc_average_precision_outage_*.png",
    "mcc_average_precision_outage_*.pdf",
    "mcc_outage_*.png",
    "mcc_outage_*.pdf",
    "raw_average_precision_outage_*.png",
    "raw_average_precision_outage_*.pdf",
    "paired_*_metric_intervals.png",
    "paired_*_metric_intervals.pdf",
    "paired_*_raw_metric_intervals.png",
    "paired_*_raw_metric_intervals.pdf",
)
SERIES_STYLES = {
    (MODEL_FAMILY_LIGHTGBM, MODEL_PROFILE_BASELINE): (
        "LightGBM, full baseline",
        "#0072B2",
        "o",
        "-",
    ),
    (MODEL_FAMILY_LIGHTGBM, MODEL_PROFILE_PAIRED_BASELINE): (
        "LightGBM, paired baseline",
        "#56B4E9",
        "s",
        "-",
    ),
    (MODEL_FAMILY_LIGHTGBM, MODEL_PROFILE_SMARD): (
        "LightGBM, SMARD",
        "#009E73",
        "D",
        "-",
    ),
    (MODEL_FAMILY_LIGHTGBM, MODEL_TYPE_NO_PEGEL_BASELINE): (
        "LightGBM, no Pegel",
        "#7B3294",
        "h",
        "-",
    ),
    (MODEL_FAMILY_LOGISTIC, MODEL_PROFILE_BASELINE): (
        "Logistic, full baseline",
        "#D55E00",
        "^",
        "none",
    ),
    (MODEL_FAMILY_LOGISTIC, MODEL_PROFILE_PAIRED_BASELINE): (
        "Logistic, paired baseline",
        "#E69F00",
        "v",
        "none",
    ),
    (MODEL_FAMILY_LOGISTIC, MODEL_PROFILE_SMARD): (
        "Logistic, SMARD",
        "#CC79A7",
        "P",
        "none",
    ),
    (MODEL_FAMILY_LOGISTIC, MODEL_TYPE_NO_PEGEL_BASELINE): (
        "Logistic, no Pegel",
        "#A6611A",
        "p",
        "none",
    ),
    (MODEL_FAMILY_PERSISTENCE, MODEL_PROFILE_BASELINE): (
        "Current-state persistence, full cohort",
        "#4D4D4D",
        "X",
        "--",
    ),
    (MODEL_FAMILY_PERSISTENCE, MODEL_PROFILE_PAIRED_BASELINE): (
        "Current-state persistence, paired cohort",
        "#999999",
        "*",
        "--",
    ),
}
AVERAGE_PRECISION_REFERENCE_STYLES = {
    MODEL_PROFILE_BASELINE: (
        "Raw AP no-skill, full cohort",
        "#4D4D4D",
        ":",
    ),
    MODEL_PROFILE_PAIRED_BASELINE: (
        "Raw AP no-skill, paired/SMARD cohort",
        "#999999",
        ":",
    ),
}
TARGET_GROUP_LABELS = {
    "start": "Outage-start targets",
    "active": "Outage-active targets",
}
SPLIT_STRATEGY_LABELS = {
    "time": "Chronological split",
    "resource_eic": "Resource-disjoint split",
}


class ModelMatrixAuditError(RuntimeError):
    """Raised when the current model matrix cannot be compared safely."""


@dataclass(frozen=True)
class ModelRunSpec:
    """One required fitted run in a current model matrix."""

    model_family: str
    model_profile: str
    split_strategy: str
    target_column: str
    run_name: str
    prediction_model_type: str
    run_variant: str = DEFAULT_RUN_VARIANT

    @property
    def run_id(self) -> str:
        """Return the stable identity used in reports and comparisons."""

        base_id = "/".join(
            (
                self.model_family,
                self.model_profile,
                self.split_strategy,
                self.target_column,
            )
        )
        if self.run_variant == DEFAULT_RUN_VARIANT:
            return base_id
        return f"{base_id}/{self.run_variant}"

    def analysis_dir(self, runs_root: Path) -> Path:
        """Return the exact current analysis directory for this run."""

        return model_run_layout_from_runs_root(
            runs_root,
            model_family=self.model_family,
            model_profile=self.model_profile,
            split_strategy=self.split_strategy,
            target_column=self.target_column,
            run_variant=self.run_variant,
        ).analysis_dir


@dataclass(frozen=True)
class PairedComparisonSpec:
    """One preregistered contrast on an identical final-test population."""

    comparison_kind: str
    candidate: ModelRunSpec
    reference: ModelRunSpec

    @property
    def comparison_id(self) -> str:
        """Return a stable identifier for deterministic inference."""

        return (
            f"{self.comparison_kind}:{self.candidate.run_id}:vs:{self.reference.run_id}"
        )


@dataclass(frozen=True)
class ModelDataProfileInput:
    """Validated content identity for one logical model-data profile."""

    path: Path
    sha256: str
    size_bytes: int | None = None
    edge_blake2b: str | None = None


@dataclass(frozen=True)
class ModelDataManifestSnapshot:
    """Validated content identity for one model-data batch manifest."""

    path: Path
    sha256: str


@dataclass(frozen=True)
class ModelDataBatchMetadata:
    """Validated identity of the official model-data export batch."""

    batch_id: str
    manifest_sha256: str
    profile_inputs: Mapping[str, ModelDataProfileInput] = dataclass_field(
        default_factory=dict,
        repr=False,
    )
    manifest_snapshots: tuple[ModelDataManifestSnapshot, ...] = dataclass_field(
        default_factory=tuple,
        repr=False,
    )

    def as_dict(self) -> dict[str, str]:
        """Return the batch identity as a serializable contract mapping."""

        return {
            "batch_id": self.batch_id,
            "manifest_sha256": self.manifest_sha256,
        }

    def input_for_profile(self, model_profile: str) -> ModelDataProfileInput:
        """Return the validated physical input for one logical model profile."""

        contract_profile = MODEL_DATA_PROFILE_ALIASES.get(
            model_profile,
            model_profile,
        )
        profile_input = self.profile_inputs.get(contract_profile)
        if profile_input is None:
            raise ModelMatrixAuditError(
                "Validated model-data batch has no input snapshot for profile "
                f"{model_profile!r}."
            )
        if (
            not isinstance(profile_input.sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", profile_input.sha256) is None
        ):
            raise ModelMatrixAuditError(
                "Validated model-data batch has an invalid input SHA-256 for "
                f"profile {model_profile!r}."
            )
        has_size = profile_input.size_bytes is not None
        has_edge_digest = profile_input.edge_blake2b is not None
        if has_size != has_edge_digest:
            raise ModelMatrixAuditError(
                "Validated model-data batch has an incomplete retained identity "
                f"for profile {model_profile!r}."
            )
        if has_size and (
            type(profile_input.size_bytes) is not int
            or profile_input.size_bytes < 0
            or not isinstance(profile_input.edge_blake2b, str)
            or re.fullmatch(r"[0-9a-f]{40}", profile_input.edge_blake2b) is None
        ):
            raise ModelMatrixAuditError(
                "Validated model-data batch has an invalid retained identity for "
                f"profile {model_profile!r}."
            )
        return ModelDataProfileInput(
            path=Path(profile_input.path).resolve(),
            sha256=profile_input.sha256,
            size_bytes=profile_input.size_bytes,
            edge_blake2b=profile_input.edge_blake2b,
        )


@dataclass(frozen=True)
class ModelBundleAuditResult:
    """Validated bundle path and the already-loaded bundle mapping."""

    model_path: Path
    bundle: Mapping[str, object]
    runtime_compatible: bool = True
    serialized_runtime_versions: Mapping[str, object] | None = None


@dataclass(frozen=True)
class MatrixAuditResult:
    """Detailed audit rows plus unexpected current-variant artifacts."""

    rows: pd.DataFrame
    unexpected_prediction_paths: tuple[str, ...]
    model_data_batch_id: str | None = None
    model_data_manifest_sha256: str | None = None

    @property
    def complete_count(self) -> int:
        """Return how many audited runs passed every artifact check."""

        return int((self.rows["status"] == "complete").sum())

    @property
    def required_complete_count(self) -> int:
        """Return how many scientific core runs passed every artifact check."""

        required_run_ids = {spec.run_id for spec in expected_model_runs()}
        required_rows = self.rows.loc[self.rows["run_id"].isin(required_run_ids)]
        return int((required_rows["status"] == "complete").sum())

    @property
    def supplemental_count(self) -> int:
        """Return how many present allowlisted sensitivity runs were audited."""

        required_run_ids = {spec.run_id for spec in expected_model_runs()}
        return int((~self.rows["run_id"].isin(required_run_ids)).sum())

    @property
    def is_complete(self) -> bool:
        """Return whether the core and every present allowed run are valid."""

        required_run_ids = {spec.run_id for spec in expected_model_runs()}
        required_rows = self.rows.loc[self.rows["run_id"].isin(required_run_ids)]
        return (
            len(required_rows) == EXPECTED_MODEL_RUN_COUNT
            and set(required_rows["run_id"]) == required_run_ids
            and self.required_complete_count == EXPECTED_MODEL_RUN_COUNT
            and self.complete_count == len(self.rows)
            and not self.unexpected_prediction_paths
            and not self.inconsistent_signature_profiles
        )

    @property
    def inconsistent_signature_profiles(self) -> tuple[str, ...]:
        """Return profiles assembled from more than one exported Parquet content."""

        if "input_signature_digest" not in self.rows.columns:
            return tuple(sorted(MODEL_PROFILES))
        complete = self.rows.loc[self.rows["status"] == "complete"]
        inconsistent = []
        profiles = (*MODEL_PROFILES, MODEL_TYPE_NO_PEGEL_BASELINE)
        for profile in profiles:
            all_profile_rows = self.rows.loc[self.rows["model_profile"] == profile]
            if profile == MODEL_TYPE_NO_PEGEL_BASELINE and all_profile_rows.empty:
                continue
            profile_rows = complete.loc[complete["model_profile"] == profile]
            if profile_rows["input_signature_digest"].nunique(dropna=False) != 1:
                inconsistent.append(profile)
        return tuple(inconsistent)


def _stable_model_data_file_identity(input_path: Path) -> tuple[str, int, str]:
    """Hash one stable file snapshot using the current and retained algorithms."""

    candidate = Path(input_path)
    if candidate.is_symlink() or not candidate.is_file():
        raise FileNotFoundError(
            f"Validated model-data input is missing or invalid: {candidate}."
        )
    path = candidate.resolve()
    before = path.stat()
    sha256 = hashlib.sha256()
    edge_digest = hashlib.blake2b(digest_size=20)
    bytes_read = 0
    with path.open("rb") as file:
        first = file.read(RETAINED_SIGNATURE_SAMPLE_BYTES)
        sha256.update(first)
        bytes_read += len(first)
        while chunk := file.read(1024 * 1024):
            sha256.update(chunk)
            bytes_read += len(chunk)
        edge_digest.update(first)
        if before.st_size > RETAINED_SIGNATURE_SAMPLE_BYTES:
            file.seek(max(0, before.st_size - RETAINED_SIGNATURE_SAMPLE_BYTES))
            edge_digest.update(file.read(RETAINED_SIGNATURE_SAMPLE_BYTES))
    after = path.stat()
    before_state = (
        int(before.st_dev),
        int(before.st_ino),
        int(before.st_size),
        int(before.st_mtime_ns),
    )
    after_state = (
        int(after.st_dev),
        int(after.st_ino),
        int(after.st_size),
        int(after.st_mtime_ns),
    )
    if before_state != after_state or bytes_read != before.st_size:
        raise ModelMatrixAuditError(
            f"Validated model-data input changed while it was hashed: {path}."
        )
    return sha256.hexdigest(), int(after.st_size), edge_digest.hexdigest()


def _retained_relocatable_file_identity(input_path: Path) -> tuple[int, str]:
    """Return the exact path-independent identity serialized by data contract v4."""

    _sha256, size_bytes, edge_blake2b = _stable_model_data_file_identity(input_path)
    return size_bytes, edge_blake2b


@dataclass(frozen=True)
class PairedEvaluationResult:
    """Per-comparison audit rows and per-metric interval rows."""

    audit_rows: pd.DataFrame
    interval_rows: pd.DataFrame

    @property
    def is_complete(self) -> bool:
        """Return whether every preregistered comparison was estimable."""

        audit_complete = bool(
            len(self.audit_rows) == EXPECTED_PAIRED_COMPARISON_COUNT
            and (self.audit_rows["status"] == "complete").all()
        )
        required_columns = {"comparison_id", "metric"}
        if not audit_complete or not required_columns.issubset(
            self.interval_rows.columns
        ):
            return False
        expected_keys = {
            (str(comparison_id), metric)
            for comparison_id in self.audit_rows["comparison_id"]
            for metric in PAIRED_INFERENCE_METRICS
        }
        actual_keys = list(
            zip(
                self.interval_rows["comparison_id"].astype(str),
                self.interval_rows["metric"].astype(str),
                strict=True,
            )
        )
        return (
            len(actual_keys) == len(expected_keys) and set(actual_keys) == expected_keys
        )


@dataclass(frozen=True)
class RankingMetricInfluence:
    """Raw ranking metrics and their empirical influence values."""

    raw_roc_auc: float
    raw_average_precision: float
    raw_roc_auc_influence: np.ndarray
    raw_average_precision_influence: np.ndarray


@dataclass(frozen=True)
class BinaryMccInfluence:
    """Selected-threshold binary MCC and its empirical influence values."""

    matthews_corrcoef: float
    matthews_corrcoef_influence: np.ndarray


@dataclass(frozen=True)
class AlignedPredictionPair:
    """Strictly aligned candidate/reference prediction inputs for one contrast."""

    target: np.ndarray
    candidate_raw_probability: np.ndarray
    reference_raw_probability: np.ndarray
    candidate_selected_prediction: np.ndarray
    reference_selected_prediction: np.ndarray
    candidate_decision_threshold: float
    reference_decision_threshold: float
    cluster_ids: np.ndarray


def _validate_official_model_data_profiles(
    information_set: str,
    *,
    model_data_dir: Path | None = None,
) -> ModelDataBatchMetadata:
    """Validate every official profile and return its shared export identity."""

    information_set = validate_information_set(information_set)
    profile_paths = {
        model_profile: (
            parquet_path_for_model_profile(information_set, model_profile)
            if model_data_dir is None
            else Path(model_data_dir)
            / parquet_path_for_model_profile(
                information_set,
                model_profile,
            ).name
        )
        for model_profile in MODEL_PROFILES
    }
    profile_manifest_paths = {
        model_profile: (input_path.parent / MODEL_DATA_MANIFEST_PATH.name).resolve()
        for model_profile, input_path in profile_paths.items()
    }
    manifest_contracts: dict[Path, tuple[str, str]] = {}
    manifest_bytes_by_path: dict[Path, bytes] = {}
    for manifest_path in dict.fromkeys(profile_manifest_paths.values()):
        manifest_bytes = manifest_path.read_bytes()
        manifest = validate_model_data_batch(manifest_path)
        if manifest_path.read_bytes() != manifest_bytes:
            raise ModelMatrixAuditError(
                "Model-data manifest changed while it was being validated: "
                f"{manifest_path}."
            )
        manifest_contracts[manifest_path] = (
            str(manifest["batch_id"]),
            hashlib.sha256(manifest_bytes).hexdigest(),
        )
        manifest_bytes_by_path[manifest_path] = manifest_bytes

    profile_contracts: dict[str, tuple[str, str]] = {}
    validated_profile_paths: dict[str, Path] = {}
    for model_profile in MODEL_PROFILES:
        expected_manifest_path = profile_manifest_paths[model_profile]
        expected_manifest_bytes = manifest_bytes_by_path[expected_manifest_path]
        if expected_manifest_path.read_bytes() != expected_manifest_bytes:
            raise ModelMatrixAuditError(
                "Model-data manifest changed before profile validation: "
                f"{expected_manifest_path}."
            )
        validated_path = validate_parquet_input_for_profile(
            profile_paths[model_profile],
            information_set=information_set,
            model_type=model_profile,
        )
        manifest_path = (
            validated_path.parent / MODEL_DATA_MANIFEST_PATH.name
        ).resolve()
        if manifest_path != expected_manifest_path:
            raise ModelMatrixAuditError(
                "Validated model-data profile resolved to an unexpected manifest: "
                f"{manifest_path}."
            )
        if manifest_path.read_bytes() != expected_manifest_bytes:
            raise ModelMatrixAuditError(
                "Model-data manifest changed during profile validation: "
                f"{manifest_path}."
            )
        profile_contracts[model_profile] = manifest_contracts[manifest_path]
        validated_profile_paths[model_profile] = validated_path.resolve()

    batch_ids = {batch_id for batch_id, _manifest_sha256 in profile_contracts.values()}
    if len(batch_ids) != 1:
        details = ", ".join(
            f"{profile}={profile_contracts[profile][0]}" for profile in MODEL_PROFILES
        )
        raise ModelMatrixAuditError(
            "Official model-data profiles must share one export batch; "
            f"found {details}."
        )
    manifest_sha256_values = {
        manifest_sha256 for _batch_id, manifest_sha256 in profile_contracts.values()
    }
    if len(manifest_sha256_values) != 1:
        details = ", ".join(
            f"{profile}={profile_contracts[profile][1]}" for profile in MODEL_PROFILES
        )
        raise ModelMatrixAuditError(
            "Official model-data profiles must share one manifest snapshot; "
            f"found {details}."
        )
    identities_by_path: dict[Path, tuple[str, int, str]] = {}
    profile_inputs: dict[str, ModelDataProfileInput] = {}
    for model_profile in MODEL_PROFILES:
        input_path = validated_profile_paths[model_profile]
        identity = identities_by_path.get(input_path)
        if identity is None:
            identity = _stable_model_data_file_identity(input_path)
            identities_by_path[input_path] = identity
        sha256, size_bytes, edge_blake2b = identity
        profile_inputs[model_profile] = ModelDataProfileInput(
            path=input_path,
            sha256=sha256,
            size_bytes=size_bytes,
            edge_blake2b=edge_blake2b,
        )

    for manifest_path, expected_manifest_bytes in manifest_bytes_by_path.items():
        if manifest_path.read_bytes() != expected_manifest_bytes:
            raise ModelMatrixAuditError(
                "Model-data manifest changed while official profiles were being "
                f"validated: {manifest_path}."
            )

    batch_id, manifest_sha256 = profile_contracts[MODEL_PROFILES[0]]
    return ModelDataBatchMetadata(
        batch_id=batch_id,
        manifest_sha256=manifest_sha256,
        profile_inputs=profile_inputs,
        manifest_snapshots=tuple(
            ModelDataManifestSnapshot(
                path=manifest_path,
                sha256=hashlib.sha256(manifest_bytes).hexdigest(),
            )
            for manifest_path, manifest_bytes in sorted(
                manifest_bytes_by_path.items(),
                key=lambda item: str(item[0]),
            )
        ),
    )


def _assert_model_data_batch_unchanged(
    metadata: ModelDataBatchMetadata,
) -> None:
    """Rehash validated manifests and profile inputs at an audit boundary."""

    if (
        not isinstance(metadata.manifest_sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", metadata.manifest_sha256) is None
    ):
        raise ModelMatrixAuditError(
            "Validated model-data batch has an invalid provenance manifest SHA-256."
        )
    expected_manifests_by_path: dict[Path, str] = {}
    for snapshot in metadata.manifest_snapshots:
        manifest_path = Path(snapshot.path).resolve()
        if (
            not isinstance(snapshot.sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", snapshot.sha256) is None
        ):
            raise ModelMatrixAuditError(
                "Validated model-data batch has an invalid manifest SHA-256 for "
                f"{manifest_path}."
            )
        if snapshot.sha256 != metadata.manifest_sha256:
            raise ModelMatrixAuditError(
                "Validated model-data manifest snapshot disagrees with the batch "
                f"provenance SHA-256 for {manifest_path}."
            )
        previous = expected_manifests_by_path.setdefault(
            manifest_path,
            snapshot.sha256,
        )
        if previous != snapshot.sha256:
            raise ModelMatrixAuditError(
                "Validated model-data batch maps one manifest path to conflicting "
                f"SHA-256 values: {manifest_path}."
            )
    for manifest_path, expected_sha256 in expected_manifests_by_path.items():
        if input_file_signature(manifest_path) != expected_sha256:
            raise ModelMatrixAuditError(
                "Validated model-data manifest changed during model evaluation: "
                f"{manifest_path}."
            )

    expected_by_path: dict[Path, tuple[str, int | None, str | None]] = {}
    for model_profile in sorted(metadata.profile_inputs):
        profile_input = metadata.input_for_profile(model_profile)
        identity = (
            profile_input.sha256,
            profile_input.size_bytes,
            profile_input.edge_blake2b,
        )
        previous = expected_by_path.setdefault(
            profile_input.path,
            identity,
        )
        if previous != identity:
            raise ModelMatrixAuditError(
                "Validated model-data profiles map one path to conflicting content "
                f"identities: {profile_input.path}."
            )
    for input_path, (
        expected_sha256,
        _size_bytes,
        _edge_blake2b,
    ) in expected_by_path.items():
        if input_file_signature(input_path) != expected_sha256:
            raise ModelMatrixAuditError(
                "Validated model-data input changed during model evaluation: "
                f"{input_path}."
            )


def _attach_model_data_batch(
    frame: pd.DataFrame,
    metadata: ModelDataBatchMetadata,
) -> pd.DataFrame:
    enriched = frame.copy()
    enriched["model_data_batch_id"] = metadata.batch_id
    enriched["model_data_manifest_sha256"] = metadata.manifest_sha256
    return enriched


def _attach_model_data_batch_to_matrix_audit(
    result: MatrixAuditResult,
    metadata: ModelDataBatchMetadata,
) -> MatrixAuditResult:
    return MatrixAuditResult(
        rows=_attach_model_data_batch(result.rows, metadata),
        unexpected_prediction_paths=result.unexpected_prediction_paths,
        model_data_batch_id=metadata.batch_id,
        model_data_manifest_sha256=metadata.manifest_sha256,
    )


def _attach_model_data_batch_to_paired_evaluation(
    result: PairedEvaluationResult,
    metadata: ModelDataBatchMetadata,
) -> PairedEvaluationResult:
    return PairedEvaluationResult(
        audit_rows=_attach_model_data_batch(result.audit_rows, metadata),
        interval_rows=_attach_model_data_batch(result.interval_rows, metadata),
    )


def _run_generation_context(
    spec: ModelRunSpec,
    *,
    information_set: str,
    model_data_batch: ModelDataBatchMetadata,
) -> RunGenerationContext:
    return RunGenerationContext(
        family=MODEL_ARTIFACT_CONTRACTS[spec.model_family][1],
        profile=spec.model_profile,
        target=spec.target_column,
        split=spec.split_strategy,
        information_set=information_set,
        run_variant=spec.run_variant,
        input_batch=InputBatchContext(
            batch_id=model_data_batch.batch_id,
            manifest_sha256=model_data_batch.manifest_sha256,
        ),
    )


def _run_generation_additional_artifacts(
    spec: ModelRunSpec,
    *,
    analysis_dir: Path,
    model_path: Path,
    bundle: Mapping[str, object],
) -> dict[str, Path]:
    if spec.model_family == MODEL_FAMILY_PERSISTENCE:
        return {}
    artifacts = {
        "classification_report_json": analysis_dir / "classification_report.json",
        "probability_calibration_json": analysis_dir / "probability_calibration.json",
        "threshold_selection_json": analysis_dir / "threshold_selection.json",
    }
    if spec.model_family == MODEL_FAMILY_LIGHTGBM:
        booster_model_file = bundle.get("booster_model_file")
        if not isinstance(booster_model_file, str) or not booster_model_file:
            raise ValueError("Validated LightGBM bundle has no native booster path.")
        booster_contract = bundle.get("native_booster_contract")
        generation = (
            booster_contract.get("generation")
            if isinstance(booster_contract, Mapping)
            else None
        )
        if isinstance(generation, str) and generation:
            resolved_model_path = model_path.resolve()
            booster_path = resolved_model_path.with_name(
                f"{resolved_model_path.stem}.{generation}.txt"
            )
        else:
            booster_path = Path(booster_model_file)
            if not booster_path.is_absolute():
                booster_path = model_path.resolve().parent / booster_path
        artifacts["native_booster"] = booster_path
        if spec.run_variant in OPTUNA_RUN_VARIANTS:
            artifacts.update(
                {
                    "optuna_best_params_json": analysis_dir / "optuna_best_params.json",
                    "optuna_trials_csv": analysis_dir / "optuna_trials.csv",
                    "optuna_confirmation_csv": analysis_dir / "optuna_confirmation.csv",
                }
            )
    elif spec.model_family == MODEL_FAMILY_LOGISTIC:
        artifacts.update(
            {
                "coefficients_csv": analysis_dir / "coefficients.csv",
                "early_stopping_json": analysis_dir / "early_stopping.json",
                "early_stopping_csv": analysis_dir / "early_stopping.csv",
            }
        )
    else:
        raise ValueError(f"Unsupported model family: {spec.model_family!r}.")
    artifacts.update(fixed_threshold_artifact_paths(analysis_dir))
    return artifacts


def _expected_additional_artifact_roles(
    spec: ModelRunSpec,
    *,
    analysis_dir: Path,
) -> set[str]:
    if spec.model_family == MODEL_FAMILY_PERSISTENCE:
        return set()
    roles = {
        "classification_report_json",
        "probability_calibration_json",
        "threshold_selection_json",
        *fixed_threshold_artifact_paths(analysis_dir),
    }
    if spec.model_family == MODEL_FAMILY_LIGHTGBM:
        roles.add("native_booster")
        if spec.run_variant in OPTUNA_RUN_VARIANTS:
            roles.update(
                {
                    "optuna_best_params_json",
                    "optuna_trials_csv",
                    "optuna_confirmation_csv",
                }
            )
    elif spec.model_family == MODEL_FAMILY_LOGISTIC:
        roles.update(
            {
                "coefficients_csv",
                "early_stopping_json",
                "early_stopping_csv",
            }
        )
    else:
        raise ValueError(f"Unsupported model family: {spec.model_family!r}.")
    return roles


def _manifest_bound_additional_artifacts(
    spec: ModelRunSpec,
    *,
    analysis_dir: Path,
    marker_bytes: bytes,
) -> dict[str, Path]:
    """Resolve expected auxiliary artifacts without deserializing the model."""

    try:
        manifest = json.loads(marker_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ModelMatrixAuditError(
            f"Cannot parse captured run-generation marker for {analysis_dir}: {exc}"
        ) from exc
    if not isinstance(manifest, dict) or not isinstance(
        manifest.get("artifacts"), dict
    ):
        raise ModelMatrixAuditError(
            f"Run-generation marker has no artifact mapping: {analysis_dir}."
        )
    manifest_artifacts = manifest["artifacts"]
    if not isinstance(manifest_artifacts, dict):
        raise ModelMatrixAuditError(
            f"Run-generation marker has no artifact mapping: {analysis_dir}."
        )
    expected_roles = _expected_additional_artifact_roles(
        spec,
        analysis_dir=analysis_dir,
    )
    actual_roles = set(manifest_artifacts).difference(CORE_RUN_GENERATION_ROLES)
    if actual_roles != expected_roles:
        missing = sorted(expected_roles.difference(actual_roles))
        unexpected = sorted(actual_roles.difference(expected_roles))
        raise ModelMatrixAuditError(
            "Run-generation auxiliary roles do not match the model family: "
            f"missing={missing}, unexpected={unexpected}."
        )
    run_root = analysis_dir.parent
    artifacts: dict[str, Path] = {}
    for role in sorted(expected_roles):
        entry = manifest_artifacts[role]
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise ModelMatrixAuditError(
                f"Run-generation artifact {role!r} has no valid path."
            )
        artifacts[role] = run_root / str(entry["path"])
    return artifacts


def _capture_run_manifest_bytes(run_root: Path) -> tuple[Path, bytes]:
    marker_path = run_manifest_path(run_root)
    if not marker_path.is_file() or marker_path.is_symlink():
        raise ModelMatrixAuditError(
            f"Run-generation commit marker is missing or invalid: {marker_path}."
        )
    try:
        marker_bytes = marker_path.read_bytes()
    except OSError as exc:
        raise ModelMatrixAuditError(
            f"Cannot capture run-generation commit marker {marker_path}: {exc}"
        ) from exc
    return marker_path, marker_bytes


def _assert_run_manifest_unchanged(
    marker_path: Path,
    marker_bytes: bytes,
) -> None:
    if not marker_path.is_file() or marker_path.is_symlink():
        raise ModelMatrixAuditError(
            f"Run-generation commit marker changed during audit: {marker_path}."
        )
    try:
        current_bytes = marker_path.read_bytes()
    except OSError as exc:
        raise ModelMatrixAuditError(
            f"Cannot re-read run-generation commit marker {marker_path}: {exc}"
        ) from exc
    if current_bytes != marker_bytes:
        raise ModelMatrixAuditError(
            f"Run-generation commit marker changed during audit: {marker_path}."
        )


def _run_name(model_family: str, model_profile: str) -> str:
    if model_family == MODEL_FAMILY_PERSISTENCE:
        if model_profile == MODEL_PROFILE_BASELINE:
            return "naive_current_state"
        if model_profile == MODEL_PROFILE_PAIRED_BASELINE:
            return "naive_current_state_paired_baseline"
        raise ValueError(
            "Persistence is defined only for baseline and paired_baseline."
        )
    if model_family not in (MODEL_FAMILY_LIGHTGBM, MODEL_FAMILY_LOGISTIC):
        raise ValueError(f"Unsupported model family: {model_family}")
    if model_profile == MODEL_PROFILE_BASELINE:
        return model_family
    if model_profile == MODEL_TYPE_NO_PEGEL_BASELINE:
        return f"{model_family}_{MODEL_TYPE_NO_PEGEL_BASELINE}"
    if model_profile in (MODEL_PROFILE_PAIRED_BASELINE, MODEL_PROFILE_SMARD):
        return f"{model_family}_{model_profile}"
    raise ValueError(f"Unsupported model profile: {model_profile}")


def _prediction_model_type(model_family: str, model_profile: str) -> str:
    if model_family == MODEL_FAMILY_PERSISTENCE:
        return f"persistence_{model_profile}"
    return model_profile


def expected_model_runs() -> tuple[ModelRunSpec, ...]:
    """Return the exact 150-run scientific core matrix."""

    specs: list[ModelRunSpec] = []
    all_targets = (*START_TARGET_COLUMNS, *ACTIVE_TARGET_COLUMNS)
    for split_strategy in SPLIT_STRATEGY_CHOICES:
        for model_profile in MODEL_PROFILES:
            for target_column in all_targets:
                specs.append(
                    ModelRunSpec(
                        model_family=MODEL_FAMILY_LIGHTGBM,
                        model_profile=model_profile,
                        split_strategy=split_strategy,
                        target_column=target_column,
                        run_name=_run_name(MODEL_FAMILY_LIGHTGBM, model_profile),
                        prediction_model_type=_prediction_model_type(
                            MODEL_FAMILY_LIGHTGBM, model_profile
                        ),
                    )
                )
        for model_profile in MODEL_PROFILES:
            specs.append(
                ModelRunSpec(
                    model_family=MODEL_FAMILY_LOGISTIC,
                    model_profile=model_profile,
                    split_strategy=split_strategy,
                    target_column=START_TARGET_COLUMNS[0],
                    run_name=_run_name(MODEL_FAMILY_LOGISTIC, model_profile),
                    prediction_model_type=_prediction_model_type(
                        MODEL_FAMILY_LOGISTIC, model_profile
                    ),
                )
            )
        for model_profile in (
            MODEL_PROFILE_BASELINE,
            MODEL_PROFILE_PAIRED_BASELINE,
        ):
            for target_column in ACTIVE_TARGET_COLUMNS:
                specs.append(
                    ModelRunSpec(
                        model_family=MODEL_FAMILY_PERSISTENCE,
                        model_profile=model_profile,
                        split_strategy=split_strategy,
                        target_column=target_column,
                        run_name=_run_name(MODEL_FAMILY_PERSISTENCE, model_profile),
                        prediction_model_type=_prediction_model_type(
                            MODEL_FAMILY_PERSISTENCE, model_profile
                        ),
                    )
                )
    if len(specs) != EXPECTED_MODEL_RUN_COUNT:
        raise AssertionError(
            f"Current matrix definition has {len(specs)} instead of "
            f"{EXPECTED_MODEL_RUN_COUNT} runs."
        )
    return tuple(specs)


def allowed_default_model_runs() -> tuple[ModelRunSpec, ...]:
    """Return every legitimate default run produced by documented launchers."""

    specs = list(expected_model_runs())
    core_run_ids = {spec.run_id for spec in specs}
    for split_strategy in SPLIT_STRATEGY_CHOICES:
        for model_profile in MODEL_PROFILES:
            for target_column in START_TARGET_COLUMNS[1:]:
                specs.append(
                    ModelRunSpec(
                        model_family=MODEL_FAMILY_LOGISTIC,
                        model_profile=model_profile,
                        split_strategy=split_strategy,
                        target_column=target_column,
                        run_name=_run_name(MODEL_FAMILY_LOGISTIC, model_profile),
                        prediction_model_type=_prediction_model_type(
                            MODEL_FAMILY_LOGISTIC,
                            model_profile,
                        ),
                    )
                )
        for target_column in (*START_TARGET_COLUMNS, *ACTIVE_TARGET_COLUMNS):
            specs.append(
                ModelRunSpec(
                    model_family=MODEL_FAMILY_LIGHTGBM,
                    model_profile=MODEL_TYPE_NO_PEGEL_BASELINE,
                    split_strategy=split_strategy,
                    target_column=target_column,
                    run_name=_run_name(
                        MODEL_FAMILY_LIGHTGBM,
                        MODEL_TYPE_NO_PEGEL_BASELINE,
                    ),
                    prediction_model_type=_prediction_model_type(
                        MODEL_FAMILY_LIGHTGBM,
                        MODEL_TYPE_NO_PEGEL_BASELINE,
                    ),
                )
            )
        for target_column in START_TARGET_COLUMNS:
            specs.append(
                ModelRunSpec(
                    model_family=MODEL_FAMILY_LOGISTIC,
                    model_profile=MODEL_TYPE_NO_PEGEL_BASELINE,
                    split_strategy=split_strategy,
                    target_column=target_column,
                    run_name=_run_name(
                        MODEL_FAMILY_LOGISTIC,
                        MODEL_TYPE_NO_PEGEL_BASELINE,
                    ),
                    prediction_model_type=_prediction_model_type(
                        MODEL_FAMILY_LOGISTIC,
                        MODEL_TYPE_NO_PEGEL_BASELINE,
                    ),
                )
            )
    if len(specs) != ALLOWED_DEFAULT_MODEL_RUN_COUNT:
        raise AssertionError(
            f"Default-run allowlist has {len(specs)} instead of "
            f"{ALLOWED_DEFAULT_MODEL_RUN_COUNT} runs."
        )
    run_ids = [spec.run_id for spec in specs]
    if len(run_ids) != len(set(run_ids)):
        raise AssertionError("Default-run allowlist contains duplicate identities.")
    if not core_run_ids.issubset(run_ids):
        raise AssertionError("Default-run allowlist does not contain the core matrix.")
    return tuple(specs)


def documented_auxiliary_default_runs(
    information_set: str,
) -> tuple[ModelRunSpec, ...]:
    """Return runs covered by dedicated auxiliary evaluation matrices."""

    information_set = validate_information_set(information_set)
    model_profiles = (
        MODEL_TYPE_CALENDAR_HISTORY,
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
    )

    specs = tuple(
        ModelRunSpec(
            model_family=MODEL_FAMILY_LIGHTGBM,
            model_profile=model_profile,
            split_strategy=split_strategy,
            target_column=target_column,
            run_name=f"{MODEL_FAMILY_LIGHTGBM}_{model_profile}",
            prediction_model_type=model_profile,
        )
        for model_profile in model_profiles
        for split_strategy in SPLIT_STRATEGY_CHOICES
        for target_column in START_TARGET_COLUMNS
    )
    expected_count = DOCUMENTED_AUXILIARY_DEFAULT_RUN_COUNTS[information_set]
    if len(specs) != expected_count:
        raise AssertionError(
            "Documented auxiliary-run allowlist has "
            f"{len(specs)} instead of {expected_count} runs."
        )
    return specs


def archived_no_identity_prediction_paths(
    information_set: str,
    runs_root: Path,
) -> frozenset[Path]:
    """Return exact lexical archived No-EIC paths ignored by inventories only."""

    information_set = validate_information_set(information_set)
    if information_set != INFORMATION_SET_KNOWN_AT_T:
        return frozenset()

    paths = frozenset(
        (
            model_run_layout_from_runs_root(
                runs_root,
                model_family=MODEL_FAMILY_LIGHTGBM,
                model_profile=ARCHIVED_NO_IDENTITY_MODEL_PROFILE,
                split_strategy=split_strategy,
                target_column=target_column,
                run_variant=DEFAULT_RUN_VARIANT,
            ).analysis_dir
            / "test_predictions.parquet"
        )
        for split_strategy in SPLIT_STRATEGY_CHOICES
        for target_column in START_TARGET_COLUMNS
    )
    if len(paths) != ARCHIVED_NO_IDENTITY_PREDICTION_COUNT:
        raise AssertionError(
            "Archived No-EIC prediction allowlist has "
            f"{len(paths)} instead of {ARCHIVED_NO_IDENTITY_PREDICTION_COUNT} paths."
        )
    return paths


def _prediction_inventory_identity(path: Path, inventory_root: Path) -> str:
    """Return a lexical run identity below an already-normalized inventory root."""

    try:
        return path.relative_to(inventory_root).as_posix()
    except ValueError as exc:
        raise ValueError(
            f"Prediction inventory path {path} is outside runs root {inventory_root}."
        ) from exc


def expected_paired_comparisons() -> tuple[PairedComparisonSpec, ...]:
    """Return the 162 contrasts whose prediction populations must be identical."""

    runs = {
        (
            spec.model_family,
            spec.model_profile,
            spec.split_strategy,
            spec.target_column,
        ): spec
        for spec in allowed_default_model_runs()
    }

    def get(
        family: str, profile: str, split_strategy: str, target_column: str
    ) -> ModelRunSpec:
        return runs[(family, profile, split_strategy, target_column)]

    comparisons: list[PairedComparisonSpec] = []
    for split_strategy in SPLIT_STRATEGY_CHOICES:
        for family, targets in (
            (MODEL_FAMILY_LIGHTGBM, (*START_TARGET_COLUMNS, *ACTIVE_TARGET_COLUMNS)),
            (MODEL_FAMILY_LOGISTIC, START_TARGET_COLUMNS),
        ):
            for target_column in targets:
                comparisons.append(
                    PairedComparisonSpec(
                        comparison_kind="smard_vs_paired_baseline",
                        candidate=get(
                            family,
                            MODEL_PROFILE_SMARD,
                            split_strategy,
                            target_column,
                        ),
                        reference=get(
                            family,
                            MODEL_PROFILE_PAIRED_BASELINE,
                            split_strategy,
                            target_column,
                        ),
                    )
                )

        for model_profile in MODEL_PROFILES:
            for target_column in START_TARGET_COLUMNS:
                comparisons.append(
                    PairedComparisonSpec(
                        comparison_kind="lightgbm_vs_logistic_regression",
                        candidate=get(
                            MODEL_FAMILY_LIGHTGBM,
                            model_profile,
                            split_strategy,
                            target_column,
                        ),
                        reference=get(
                            MODEL_FAMILY_LOGISTIC,
                            model_profile,
                            split_strategy,
                            target_column,
                        ),
                    )
                )

        persistence_profile_by_learned_profile = {
            MODEL_PROFILE_BASELINE: MODEL_PROFILE_BASELINE,
            MODEL_PROFILE_PAIRED_BASELINE: MODEL_PROFILE_PAIRED_BASELINE,
            MODEL_PROFILE_SMARD: MODEL_PROFILE_PAIRED_BASELINE,
        }
        for (
            model_profile,
            persistence_profile,
        ) in persistence_profile_by_learned_profile.items():
            for target_column in ACTIVE_TARGET_COLUMNS:
                comparisons.append(
                    PairedComparisonSpec(
                        comparison_kind="lightgbm_vs_persistence",
                        candidate=get(
                            MODEL_FAMILY_LIGHTGBM,
                            model_profile,
                            split_strategy,
                            target_column,
                        ),
                        reference=get(
                            MODEL_FAMILY_PERSISTENCE,
                            persistence_profile,
                            split_strategy,
                            target_column,
                        ),
                    )
                )
    if len(comparisons) != EXPECTED_PAIRED_COMPARISON_COUNT:
        raise AssertionError(
            f"Current comparison definition has {len(comparisons)} instead of "
            f"{EXPECTED_PAIRED_COMPARISON_COUNT} contrasts."
        )
    return tuple(comparisons)


def _relative_label(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def _single_value(frame: pd.DataFrame, column: str, path: Path) -> object:
    values = frame[column].drop_duplicates()
    if len(values) != 1:
        raise ValueError(
            f"{path} must contain exactly one value in context column '{column}'; "
            f"found {len(values)}."
        )
    return values.iloc[0]


def _validate_prediction_context(
    frame: pd.DataFrame,
    *,
    spec: ModelRunSpec,
    information_set: str,
    path: Path,
    prediction_contract_version: int,
) -> None:
    expected = {
        "split": "test",
        "split_strategy": spec.split_strategy,
        "information_set": information_set,
        "model_type": spec.prediction_model_type,
        "profile": f"{information_set}/{spec.prediction_model_type}",
        "model_name": spec.run_name,
        "target_name": spec.target_column,
        "test_predictions_contract_version": prediction_contract_version,
    }
    for column, expected_value in expected.items():
        actual = _single_value(frame, column, path)
        if str(actual) != str(expected_value):
            raise ValueError(
                f"{path} has {column}={actual!r}; expected {expected_value!r}."
            )
    signature = str(_single_value(frame, "input_signature", path)).strip()
    signature_pattern = (
        r"[0-9a-f]{40}"
        if prediction_contract_version == RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION
        else r"[0-9a-f]{64}"
    )
    if re.fullmatch(signature_pattern, signature) is None:
        label = (
            "40-character retained-v1"
            if prediction_contract_version == RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION
            else "SHA-256"
        )
        raise ValueError(f"{path} has an invalid {label} input_signature digest.")
    threshold = float(_single_value(frame, "decision_threshold", path))
    if not np.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
        raise ValueError(f"{path} has an invalid decision_threshold: {threshold!r}.")


def load_prediction_artifact(
    path: Path,
    *,
    spec: ModelRunSpec,
    information_set: str,
    retained_v1_manifest_sha256: str | None = None,
) -> pd.DataFrame:
    """Load one current artifact or an explicitly manifest-bound retained v1."""

    if not path.is_file():
        raise FileNotFoundError(f"Missing test prediction artifact: {path}")
    if retained_v1_manifest_sha256 is not None:
        if (
            not isinstance(retained_v1_manifest_sha256, str)
            or re.fullmatch(r"[0-9a-f]{64}", retained_v1_manifest_sha256) is None
        ):
            raise ValueError("Retained prediction binding must be one SHA-256 digest.")
        if sha256_file(path) != retained_v1_manifest_sha256:
            raise ValueError(
                f"Retained prediction artifact does not match its run manifest: {path}."
            )
    frame = pd.read_parquet(path)
    if (
        retained_v1_manifest_sha256 is not None
        and sha256_file(path) != retained_v1_manifest_sha256
    ):
        raise ValueError(
            f"Retained prediction artifact changed while it was loaded: {path}."
        )
    if frame.empty:
        raise ValueError(f"Test prediction artifact is empty: {path}")
    missing = sorted(REQUIRED_PREDICTION_COLUMNS.difference(frame.columns))
    if missing:
        raise KeyError(f"{path} is missing prediction columns: {', '.join(missing)}")
    serialized_contract_version = _single_value(
        frame,
        "test_predictions_contract_version",
        path,
    )
    if isinstance(serialized_contract_version, bool) or not isinstance(
        serialized_contract_version,
        (int, np.integer),
    ):
        raise ValueError(f"{path} has a non-integer test_predictions_contract_version.")
    prediction_contract_version = int(serialized_contract_version)
    if prediction_contract_version == RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION:
        if retained_v1_manifest_sha256 is None:
            raise ValueError(
                f"{path} uses retained test_predictions contract v1 without an "
                "explicit run-manifest binding."
            )
    elif prediction_contract_version != TEST_PREDICTIONS_CONTRACT_VERSION:
        raise ValueError(
            f"{path} has unsupported test_predictions_contract_version="
            f"{prediction_contract_version!r}."
        )
    _validate_prediction_context(
        frame,
        spec=spec,
        information_set=information_set,
        path=path,
        prediction_contract_version=prediction_contract_version,
    )

    resources = frame["resource_eic"].astype("string")
    groups = frame["resource_group_id"].astype("string")
    if resources.isna().any() or resources.str.strip().eq("").any():
        raise ValueError(f"{path} contains missing or blank resource_eic values.")
    if groups.isna().any() or groups.str.strip().eq("").any():
        raise ValueError(f"{path} contains missing or blank resource_group_id values.")
    resource_group_mapping = pd.DataFrame(
        {"resource_eic": resources, "resource_group_id": groups}
    ).drop_duplicates()
    conflicting_resources = resource_group_mapping.loc[
        resource_group_mapping.duplicated("resource_eic", keep=False),
        "resource_eic",
    ].drop_duplicates()
    if not conflicting_resources.empty:
        preview = ", ".join(conflicting_resources.astype(str).head(5))
        raise ValueError(
            f"{path} maps resource_eic values to multiple resource_group_id values: "
            f"{preview}."
        )
    if spec.model_profile == MODEL_PROFILE_BASELINE and not resources.reset_index(
        drop=True
    ).equals(groups.reset_index(drop=True)):
        raise ValueError(
            f"{path} must use resource_eic as the full-baseline cluster fallback."
        )
    timestamps = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
    if timestamps.isna().any():
        raise ValueError(f"{path} contains invalid timestamps.")
    target = pd.to_numeric(frame["target"], errors="coerce")
    if target.isna().any() or not target.isin((0, 1)).all():
        raise ValueError(f"{path} contains non-binary target values.")
    if target.nunique() != 2:
        raise ValueError(f"{path} must contain both target classes.")

    normalized = pd.DataFrame(
        {
            "resource_eic": resources,
            "timestamp": timestamps,
            "resource_group_id": groups,
            "target": target.astype(np.int8),
        }
    )
    for column in (
        "raw_probability",
        "calibrated_probability",
        "selected_prediction",
    ):
        values = pd.to_numeric(frame[column], errors="coerce")
        if values.isna().any() or not np.isfinite(values.to_numpy(dtype=float)).all():
            raise ValueError(f"{path} contains invalid {column} values.")
        if column != "selected_prediction" and not values.between(0.0, 1.0).all():
            raise ValueError(f"{path} contains {column} values outside [0, 1].")
        if column == "selected_prediction" and not values.isin((0, 1)).all():
            raise ValueError(f"{path} contains non-binary selected_prediction values.")
        normalized[column] = values
    if normalized.duplicated(list(KEY_COLUMNS)).any():
        raise ValueError(f"{path} contains duplicate (resource_eic, timestamp) keys.")
    normalized = normalized.sort_values(
        list(KEY_COLUMNS), kind="mergesort"
    ).reset_index(drop=True)
    normalized.attrs["input_signature"] = str(
        _single_value(frame, "input_signature", path)
    )
    normalized.attrs["decision_threshold"] = float(
        _single_value(frame, "decision_threshold", path)
    )
    normalized.attrs["test_predictions_contract_version"] = prediction_contract_version
    expected_selected = (
        normalized["calibrated_probability"] >= normalized.attrs["decision_threshold"]
    ).astype(np.int8)
    if not np.array_equal(
        normalized["selected_prediction"].to_numpy(dtype=np.int8),
        expected_selected.to_numpy(dtype=np.int8),
    ):
        raise ValueError(
            f"{path} selected_prediction disagrees with calibrated_probability "
            "and decision_threshold."
        )
    return normalized


def _load_metrics(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing metrics artifact: {path}")
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError(f"Metrics artifact must contain a JSON object: {path}")
    required = {
        "n_samples",
        "support_class_0",
        "support_class_1",
        "matthews_corrcoef",
        "raw_roc_auc",
        "raw_average_precision",
        "roc_auc",
        "average_precision",
        "ranking_probability_source",
        "probability_metric_source",
        "target_name",
    }
    missing = sorted(required.difference(value))
    if missing:
        raise KeyError(f"{path} is missing metric fields: {', '.join(missing)}")
    return value


def _load_metrics_csv(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing metrics CSV artifact: {path}")
    frame = pd.read_csv(path)
    if len(frame) != 1:
        raise ValueError(f"Metrics CSV must contain exactly one row: {path}")
    return frame.iloc[0].to_dict()


def _assert_metrics_artifacts_match(
    metrics_json: dict[str, object],
    metrics_csv: dict[str, object],
    *,
    csv_path: Path,
    fields: tuple[str, ...] = CORE_METRIC_ARTIFACT_FIELDS,
) -> None:
    for field in fields:
        if field not in metrics_json:
            raise KeyError(f"metrics.json is missing metric field: {field}")
        if field not in metrics_csv:
            raise KeyError(f"{csv_path} is missing metric field: {field}")
        json_value = metrics_json[field]
        csv_value = metrics_csv[field]
        if isinstance(json_value, (int, float)) and not isinstance(json_value, bool):
            if not np.isclose(
                float(json_value), float(csv_value), rtol=1e-12, atol=1e-12
            ):
                raise ValueError(
                    f"{csv_path} disagrees with metrics.json for {field}: "
                    f"{csv_value!r} != {json_value!r}."
                )
        elif str(csv_value) != str(json_value):
            raise ValueError(
                f"{csv_path} disagrees with metrics.json for {field}: "
                f"{csv_value!r} != {json_value!r}."
            )


def _expected_training_sampling_strategy(spec: ModelRunSpec) -> str | None:
    """Return the training-sampling contract for one official run variant."""

    if spec.run_variant == DEFAULT_RUN_VARIANT:
        return None
    if (
        spec.run_variant == OPTUNA_RUN_VARIANT
        and spec.model_family == MODEL_FAMILY_LIGHTGBM
    ):
        return None
    if spec.run_variant == DOWNSAMPLED_RUN_VARIANT and spec.model_family in (
        MODEL_FAMILY_LIGHTGBM,
        MODEL_FAMILY_LOGISTIC,
    ):
        return CASE_CONTROL_SAMPLING_STRATEGY
    if (
        spec.run_variant == DOWNSAMPLED_OPTUNA_RUN_VARIANT
        and spec.model_family == MODEL_FAMILY_LIGHTGBM
    ):
        return CASE_CONTROL_SAMPLING_STRATEGY
    raise ValueError(
        "Unsupported model/run-variant combination: "
        f"{spec.model_family!r}/{spec.run_variant!r}."
    )


def _load_json_object(path: Path, label: str) -> dict[str, object]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing {label} artifact: {path}")
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError(f"{label} must contain a JSON object: {path}")
    return value


def _validate_historical_model_bundle_contract(
    bundle: Mapping[str, object],
    *,
    spec: ModelRunSpec,
    expected_model_family: str,
    information_set: str,
    model_path: Path,
) -> None:
    """Validate immutable run identity without requiring today's runtime paths."""

    bundle_contract = bundle.get("bundle_contract")
    data_contract = bundle.get("data_contract")
    if not isinstance(bundle_contract, Mapping) or not isinstance(
        data_contract,
        Mapping,
    ):
        raise ValueError(f"Model bundle has no bundle/data contract: {model_path}")
    if bundle_contract.get("version") != MODEL_BUNDLE_CONTRACT_VERSION:
        raise ValueError(f"Model bundle uses an unsupported contract: {model_path}")
    if data_contract.get("version") not in {
        RETAINED_MODEL_DATA_CONTRACT_VERSION,
        MODEL_DATA_CONTRACT_VERSION,
    }:
        raise ValueError(
            f"Model bundle uses an unsupported data contract: {model_path}"
        )
    if bundle_contract.get("model_family") != expected_model_family:
        raise ValueError(
            f"{model_path} has model family "
            f"{bundle_contract.get('model_family')!r}; expected "
            f"{expected_model_family!r}."
        )
    if not is_readable_model_version(
        expected_model_family,
        bundle_contract.get("model_version"),
    ):
        raise ValueError(
            f"Model bundle uses an unsupported model version: {model_path}"
        )
    if data_contract.get("target_column") != spec.target_column:
        raise ValueError(
            f"{model_path} targets {data_contract.get('target_column')!r}; "
            f"expected {spec.target_column!r}."
        )
    if bundle.get("split_strategy") != spec.split_strategy:
        raise ValueError(
            f"{model_path} has split strategy {bundle.get('split_strategy')!r}; "
            f"expected {spec.split_strategy!r}."
        )
    if bundle.get("information_set") != information_set:
        raise ValueError(
            f"{model_path} belongs to information set "
            f"{bundle.get('information_set')!r}; expected {information_set!r}."
        )
    if "preprocessor_signature" not in data_contract:
        raise ValueError(f"Model bundle has no preprocessor contract: {model_path}")


def _validated_retained_file_signature(
    value: object,
    *,
    label: str,
) -> Mapping[str, object]:
    """Validate the exact bounded file-signature schema used by retained v4."""

    if not isinstance(value, Mapping) or set(value) != RETAINED_INPUT_SIGNATURE_FIELDS:
        raise ValueError(f"{label} has no exact retained v4 input-signature mapping.")
    source_path = value.get("path")
    size_bytes = value.get("size_bytes")
    mtime_ns = value.get("mtime_ns")
    edge_blake2b = value.get("edge_blake2b")
    if (
        not isinstance(source_path, str)
        or not source_path.strip()
        or "\0" in source_path
    ):
        raise ValueError(f"{label} has an invalid retained v4 source path.")
    if type(size_bytes) is not int or size_bytes <= 0:
        raise ValueError(f"{label} has an invalid retained v4 size_bytes.")
    if type(mtime_ns) is not int or mtime_ns < 0:
        raise ValueError(f"{label} has an invalid retained v4 mtime_ns.")
    if (
        not isinstance(edge_blake2b, str)
        or re.fullmatch(r"[0-9a-f]{40}", edge_blake2b) is None
    ):
        raise ValueError(f"{label} has an invalid retained v4 edge_blake2b.")
    return value


def _validate_retained_v4_input_signature(
    input_signature: object,
    *,
    prediction_input_signature: str,
    model_data_input: ModelDataProfileInput,
    model_path: Path,
) -> None:
    """Validate one exact v4 signature and its current relocatable identity."""

    validated_signature = _validated_retained_file_signature(
        input_signature,
        label=str(model_path),
    )
    size_bytes = validated_signature["size_bytes"]
    edge_blake2b = validated_signature["edge_blake2b"]
    original_digest = contract_digest(dict(validated_signature))
    if original_digest != prediction_input_signature:
        raise ValueError(
            f"{model_path} and retained test_predictions.parquet have different "
            "original v4 input signatures."
        )
    if model_data_input.size_bytes is None or model_data_input.edge_blake2b is None:
        raise ModelMatrixAuditError(
            "Retained v4 validation requires the validated current model-data "
            f"edge identity for {model_data_input.path}."
        )
    if (
        size_bytes != model_data_input.size_bytes
        or edge_blake2b != model_data_input.edge_blake2b
    ):
        raise ValueError(
            f"{model_path} does not match the validated current model-data edge "
            f"identity for {model_data_input.path}."
        )


def _serialized_basename(value: str) -> str:
    """Return one basename from a serialized POSIX or Windows path."""

    return value.replace("\\", "/").rsplit("/", 1)[-1]


def _normalize_retained_v4_bundle_for_validation(
    bundle: Mapping[str, object],
    *,
    model_path: Path,
    expected_model_family: str,
    model_data_input: ModelDataProfileInput,
) -> dict[str, object]:
    """Normalize exact manifest-bound v4 evidence in memory for full validation."""

    data_contract = bundle.get("data_contract")
    if not isinstance(data_contract, Mapping) or set(data_contract) != (
        RETAINED_DATA_CONTRACT_FIELDS
    ):
        raise ValueError(
            f"{model_path} does not use the exact retained model-data-v4 schema."
        )
    normalized = dict(bundle)
    normalized_data_contract = dict(data_contract)
    normalized_data_contract["version"] = MODEL_DATA_CONTRACT_VERSION
    normalized_data_contract["input_signature"] = model_data_input.sha256
    normalized["data_contract"] = normalized_data_contract

    if expected_model_family == "analytics_lightgbm":
        booster_contract = bundle.get("native_booster_contract")
        serialized_booster_path = bundle.get("booster_model_file")
        if (
            not isinstance(booster_contract, Mapping)
            or set(booster_contract) != RETAINED_LIGHTGBM_BOOSTER_FIELDS
            or booster_contract.get("version")
            != RETAINED_LIGHTGBM_BOOSTER_CONTRACT_VERSION
            or not isinstance(serialized_booster_path, str)
            or not serialized_booster_path.strip()
        ):
            raise ValueError(
                f"{model_path} does not use the exact retained LightGBM "
                "native-booster-v1 contract."
            )
        generation = booster_contract.get("generation")
        if (
            not isinstance(generation, str)
            or re.fullmatch(r"[0-9a-f]{32}", generation) is None
        ):
            raise ValueError(
                f"{model_path} has an invalid retained native-booster generation."
            )
        booster_path = model_path.resolve().with_name(
            f"{model_path.stem}.{generation}.txt"
        )
        if _serialized_basename(serialized_booster_path) != booster_path.name:
            raise ValueError(
                f"{model_path} points to a different retained native-booster "
                "generation."
            )
        signature = _validated_retained_file_signature(
            booster_contract.get("signature"),
            label=f"{model_path} native booster",
        )
        validate_run_generation_artifact_binding(
            model_path.parent.parent,
            role="native_booster",
            artifact_path=booster_path,
        )
        booster_sha256, booster_size, booster_edge = _stable_model_data_file_identity(
            booster_path
        )
        if (
            signature["size_bytes"] != booster_size
            or signature["edge_blake2b"] != booster_edge
        ):
            raise ValueError(
                f"{model_path} native booster does not match its retained v1 signature."
            )
        normalized["booster_model_file"] = str(booster_path)
        normalized["native_booster_contract"] = {
            "version": LIGHTGBM_BOOSTER_CONTRACT_VERSION,
            "generation": generation,
            "signature": booster_sha256,
        }
    elif "booster_model_file" in bundle or "native_booster_contract" in bundle:
        raise ValueError(
            f"{model_path} mixes a retained non-LightGBM bundle with booster metadata."
        )
    return normalized


def _audit_model_bundle(
    spec: ModelRunSpec,
    *,
    analysis_dir: Path,
    information_set: str,
    prediction_input_signature: str,
    prediction_threshold: float,
    model_data_input: ModelDataProfileInput | None = None,
    allow_historical_runtime_versions: bool = False,
) -> ModelBundleAuditResult:
    filename, model_family = MODEL_ARTIFACT_CONTRACTS[spec.model_family]
    expected_training_sampling_strategy = _expected_training_sampling_strategy(spec)
    model_path = analysis_dir.parent / "model" / filename
    if not model_path.is_file():
        raise FileNotFoundError(f"Missing current model bundle: {model_path}")
    retained_binding = None
    if allow_historical_runtime_versions:
        retained_binding = validate_run_generation_artifact_binding(
            analysis_dir.parent,
            role="model_bundle",
            artifact_path=model_path,
        )
    try:
        bundle = joblib.load(model_path)
    except Exception as exc:
        raise ValueError(
            f"Cannot load current model bundle {model_path}: {exc}"
        ) from exc
    if not isinstance(bundle, Mapping):
        raise ValueError(f"Model artifact is not a bundle mapping: {model_path}")
    if allow_historical_runtime_versions:
        current_binding = validate_run_generation_artifact_binding(
            analysis_dir.parent,
            role="model_bundle",
            artifact_path=model_path,
        )
        if current_binding != retained_binding:
            raise ModelMatrixAuditError(
                f"Run-generation marker changed while loading {model_path}."
            )
    current_runtime_versions = runtime_versions()
    bundle_contract = bundle.get("bundle_contract")
    serialized_runtime_value = (
        bundle_contract.get("runtime_versions")
        if isinstance(bundle_contract, Mapping)
        else None
    )
    serialized_runtime_versions = (
        serialized_runtime_value
        if isinstance(serialized_runtime_value, Mapping)
        else None
    )
    runtime_compatible = (
        serialized_runtime_versions is not None
        and dict(serialized_runtime_versions) == current_runtime_versions
    )
    data_contract = bundle.get("data_contract")
    if not isinstance(data_contract, Mapping):
        raise ValueError(f"Model bundle has no data_contract mapping: {model_path}")
    if model_data_input is None:
        raise ModelMatrixAuditError(
            "Model-bundle validation requires a validated model-data input "
            f"snapshot for profile {spec.model_profile!r}."
        )
    bundle_for_validation: Mapping[str, object] = bundle
    data_contract_version = data_contract.get("version")
    if allow_historical_runtime_versions:
        if serialized_runtime_versions is None:
            raise ValueError(
                f"Model bundle has no runtime_versions mapping: {model_path}"
            )
        if data_contract_version == RETAINED_MODEL_DATA_CONTRACT_VERSION:
            _validate_historical_model_bundle_contract(
                bundle,
                spec=spec,
                expected_model_family=model_family,
                information_set=information_set,
                model_path=model_path,
            )
            bundle_for_validation = _normalize_retained_v4_bundle_for_validation(
                bundle,
                model_path=model_path,
                expected_model_family=model_family,
                model_data_input=model_data_input,
            )
        elif data_contract_version != MODEL_DATA_CONTRACT_VERSION:
            raise ValueError(
                f"{model_path} uses unsupported model-data contract "
                f"{data_contract_version!r}."
            )
    validate_model_bundle(
        bundle_for_validation,
        artifact_path=model_path,
        expected_model_family=model_family,
        expected_target_column=spec.target_column,
        expected_split_strategy=spec.split_strategy,
        expected_information_set=information_set,
        expected_model_profile=spec.model_profile,
        require_full_run=True,
        expected_training_sampling_strategy=expected_training_sampling_strategy,
        validate_input_signature=False,
    )
    for field in ("source_limit", "train_limit"):
        if field not in data_contract or data_contract[field] is not None:
            raise ValueError(
                f"{model_path} is not a full primary run: data_contract.{field} "
                f"must be null, found {data_contract.get(field)!r}."
            )
    if data_contract.get("training_sampling_strategy") != (
        expected_training_sampling_strategy
    ):
        raise ValueError(
            f"{model_path} has data_contract.training_sampling_strategy="
            f"{data_contract.get('training_sampling_strategy')!r}; expected "
            f"{expected_training_sampling_strategy!r}."
        )
    split_plan = data_contract.get("split_plan")
    if not isinstance(split_plan, Mapping) or (
        split_plan.get("split_strategy") != spec.split_strategy
    ):
        raise ValueError(
            f"{model_path} does not use split strategy {spec.split_strategy!r}."
        )
    if split_plan.get("source_row_limit") is not None:
        raise ValueError(
            f"{model_path} has a limited split plan and is not a full primary run."
        )
    input_signature = data_contract.get("input_signature")
    if data_contract_version == RETAINED_MODEL_DATA_CONTRACT_VERSION:
        if not allow_historical_runtime_versions:
            raise ValueError(
                f"{model_path} uses retained model-data contract v4 without "
                "explicit historical validation."
            )
        if model_data_input is None:
            raise ModelMatrixAuditError(
                "Retained v4 validation requires a validated model-data input "
                f"snapshot for profile {spec.model_profile!r}."
            )
        _validate_retained_v4_input_signature(
            input_signature,
            prediction_input_signature=prediction_input_signature,
            model_data_input=model_data_input,
            model_path=model_path,
        )
    elif data_contract_version == MODEL_DATA_CONTRACT_VERSION:
        if (
            not isinstance(input_signature, str)
            or re.fullmatch(r"[0-9a-f]{64}", input_signature) is None
        ):
            raise ValueError(f"{model_path} has no valid SHA-256 input content hash.")
        if model_data_input is None:
            raise ModelMatrixAuditError(
                "Current model-bundle validation requires a validated model-data "
                f"input snapshot for profile {spec.model_profile!r}."
            )
        if input_signature != model_data_input.sha256:
            raise ValueError(
                f"{model_path} does not match validated model-data input "
                f"{model_data_input.path}."
            )
        if input_signature != prediction_input_signature:
            raise ValueError(
                f"{model_path} and test_predictions.parquet have different "
                "input signatures."
            )
    else:
        raise ValueError(
            f"{model_path} uses unsupported model-data contract "
            f"{data_contract_version!r}."
        )

    if spec.model_family in (MODEL_FAMILY_LIGHTGBM, MODEL_FAMILY_LOGISTIC):
        information_set_metadata = bundle.get("information_set_metadata")
        if not isinstance(information_set_metadata, Mapping) or (
            information_set_metadata.get("model_type") != spec.model_profile
        ):
            raise ValueError(
                f"{model_path} does not identify model profile {spec.model_profile!r}."
            )
        if bundle.get("probability_calibrator") is None:
            raise ValueError(f"{model_path} has no applied probability calibrator.")
        calibration = _load_json_object(
            analysis_dir / "probability_calibration.json",
            "probability calibration",
        )
        if calibration.get("applied") is not True:
            raise ValueError(
                f"{analysis_dir / 'probability_calibration.json'} is not applied."
            )
        threshold = _load_json_object(
            analysis_dir / "threshold_selection.json",
            "threshold selection",
        )
        for value, label in (
            (calibration.get("decision_threshold"), "calibration threshold"),
            (threshold.get("decision_threshold"), "selected threshold"),
        ):
            if value is None or not np.isclose(
                float(value), prediction_threshold, rtol=1e-12, atol=1e-12
            ):
                raise ValueError(
                    f"{analysis_dir} {label} does not match the persisted "
                    "prediction threshold."
                )
        if spec.model_family == MODEL_FAMILY_LOGISTIC:
            for filename in (
                "coefficients.csv",
                "early_stopping.json",
                "early_stopping.csv",
            ):
                path = analysis_dir / filename
                if not path.is_file() or path.stat().st_size == 0:
                    raise FileNotFoundError(
                        f"Missing logistic analysis artifact: {path}"
                    )
    else:
        if bundle.get("cohort_profile") != spec.model_profile:
            raise ValueError(
                f"{model_path} does not identify persistence cohort "
                f"{spec.model_profile!r}."
            )
    return ModelBundleAuditResult(
        model_path=model_path,
        bundle=bundle,
        runtime_compatible=runtime_compatible,
        serialized_runtime_versions=(
            dict(serialized_runtime_versions)
            if serialized_runtime_versions is not None
            else None
        ),
    )


def _target_metadata(target_column: str) -> tuple[str, str]:
    if target_column.startswith("new_unplanned_outage_start_next_"):
        return "start", target_column.removeprefix("new_unplanned_outage_start_next_")
    if target_column.startswith("unplanned_outage_active_next_"):
        return "active", target_column.removeprefix("unplanned_outage_active_next_")
    raise ValueError(f"Unsupported target column: {target_column}")


def _assert_metric_close(
    metrics: dict[str, object], field: str, expected: float, path: Path
) -> None:
    actual = float(metrics[field])
    if not np.isfinite(actual) or not np.isclose(
        actual, expected, rtol=1e-10, atol=1e-12
    ):
        raise ValueError(
            f"{path} has {field}={actual!r}, but test predictions yield {expected!r}."
        )


def _assert_full_metrics_recomputed(
    metrics: dict[str, object],
    predictions: pd.DataFrame,
    *,
    spec: ModelRunSpec,
    metrics_path: Path,
) -> None:
    """Recompute every canonical numeric metric from persisted predictions."""

    target = predictions["target"].to_numpy(dtype=np.int8)
    raw_probability = predictions["raw_probability"].to_numpy(dtype=float)
    calibrated_probability = predictions["calibrated_probability"].to_numpy(dtype=float)
    calibrated_probabilities = np.column_stack(
        (1.0 - calibrated_probability, calibrated_probability)
    )
    positive_class_threshold = (
        None
        if spec.model_family == MODEL_FAMILY_PERSISTENCE
        else float(predictions.attrs["decision_threshold"])
    )
    recomputed = compute_extended_metrics(
        target,
        calibrated_probabilities,
        class_count=2,
        positive_class_threshold=positive_class_threshold,
    )
    calibrated_roc_auc = float(recomputed.pop("roc_auc"))
    calibrated_average_precision = float(recomputed.pop("average_precision"))
    raw_roc_auc = float(roc_auc_score(target, raw_probability))
    raw_average_precision = float(average_precision_score(target, raw_probability))
    expected = {
        **recomputed,
        "roc_auc": raw_roc_auc,
        "average_precision": raw_average_precision,
        "raw_roc_auc": raw_roc_auc,
        "raw_average_precision": raw_average_precision,
        "calibrated_roc_auc": calibrated_roc_auc,
        "calibrated_average_precision": calibrated_average_precision,
    }
    missing = sorted(set(FULL_NUMERIC_METRIC_FIELDS).difference(expected))
    if missing:
        raise AssertionError(
            "Extended metric recomputation omitted fields: " + ", ".join(missing)
        )
    for field in FULL_NUMERIC_METRIC_FIELDS:
        _assert_metric_close(metrics, field, float(expected[field]), metrics_path)
    if positive_class_threshold is None:
        if "positive_class_threshold" in metrics:
            raise ValueError(
                f"{metrics_path} must not define positive_class_threshold for "
                "the current-state persistence rule."
            )
    else:
        _assert_metric_close(
            metrics,
            "positive_class_threshold",
            positive_class_threshold,
            metrics_path,
        )


def _test_population_digest(predictions: pd.DataFrame) -> str:
    """Hash the sorted final-test identity, grouping, and target labels."""

    population = predictions.loc[
        :, ("resource_eic", "timestamp", "resource_group_id", "target")
    ]
    row_hashes = pd.util.hash_pandas_object(
        population,
        index=False,
        categorize=True,
    ).to_numpy(dtype=np.uint64)
    return hashlib.sha256(row_hashes.tobytes()).hexdigest()


def _manifest_artifact_sha256(
    generation_manifest: Mapping[str, object],
    role: str,
) -> str:
    artifacts = generation_manifest.get("artifacts")
    if not isinstance(artifacts, Mapping):
        raise ModelMatrixAuditError("Validated run manifest has no artifacts mapping.")
    entry = artifacts.get(role)
    if not isinstance(entry, Mapping):
        raise ModelMatrixAuditError(
            f"Validated run manifest has no {role!r} artifact entry."
        )
    digest = entry.get("sha256")
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ModelMatrixAuditError(
            f"Validated run manifest has an invalid {role!r} SHA-256."
        )
    return digest


def _audit_run(
    spec: ModelRunSpec,
    *,
    runs_root: Path,
    information_set: str,
    model_data_batch: ModelDataBatchMetadata,
    validate_model_bundle_semantics: bool = True,
    recompute_prediction_metrics: bool = True,
    require_full_metric_contract: bool = False,
    allow_historical_runtime_versions: bool = False,
) -> dict[str, object]:
    if validate_model_bundle_semantics and not recompute_prediction_metrics:
        raise ValueError(
            "Model-bundle semantic validation requires row-level predictions."
        )
    if require_full_metric_contract and not (
        validate_model_bundle_semantics and recompute_prediction_metrics
    ):
        raise ValueError(
            "The full metric contract requires model-bundle validation and "
            "row-level metric recomputation."
        )
    analysis_dir = spec.analysis_dir(runs_root)
    run_root = analysis_dir.parent
    marker_path, marker_bytes = _capture_run_manifest_bytes(run_root)
    model_data_input = (
        model_data_batch.input_for_profile(spec.model_profile)
        if recompute_prediction_metrics or validate_model_bundle_semantics
        else None
    )
    prediction_path = analysis_dir / "test_predictions.parquet"
    metrics_path = analysis_dir / "metrics.json"
    metrics_csv_path = analysis_dir / "metrics.csv"
    predictions = None
    if recompute_prediction_metrics:
        retained_v1_manifest_sha256 = None
        if allow_historical_runtime_versions:
            retained_manifest = validate_run_generation_artifact_binding(
                run_root,
                role="test_predictions",
                artifact_path=prediction_path,
            )
            _assert_run_manifest_unchanged(marker_path, marker_bytes)
            retained_v1_manifest_sha256 = _manifest_artifact_sha256(
                retained_manifest,
                "test_predictions",
            )
        predictions = load_prediction_artifact(
            prediction_path,
            spec=spec,
            information_set=information_set,
            retained_v1_manifest_sha256=retained_v1_manifest_sha256,
        )
    metrics = _load_metrics(metrics_path)
    metrics_csv = _load_metrics_csv(metrics_csv_path)
    metric_artifact_fields = CORE_METRIC_ARTIFACT_FIELDS
    if require_full_metric_contract:
        metric_artifact_fields = FULL_METRIC_ARTIFACT_FIELDS
        if spec.model_family != MODEL_FAMILY_PERSISTENCE:
            metric_artifact_fields = (
                *metric_artifact_fields,
                "positive_class_threshold",
            )
    _assert_metrics_artifacts_match(
        metrics,
        metrics_csv,
        csv_path=metrics_csv_path,
        fields=metric_artifact_fields,
    )
    if validate_model_bundle_semantics:
        if predictions is None:
            raise ModelMatrixAuditError(
                f"Model semantics require validated predictions: {analysis_dir}."
            )
        model_audit = _audit_model_bundle(
            spec,
            analysis_dir=analysis_dir,
            information_set=information_set,
            prediction_input_signature=str(predictions.attrs["input_signature"]),
            prediction_threshold=float(predictions.attrs["decision_threshold"]),
            model_data_input=model_data_input,
            allow_historical_runtime_versions=allow_historical_runtime_versions,
        )
    else:
        model_audit = ModelBundleAuditResult(
            model_path=(
                analysis_dir.parent
                / "model"
                / MODEL_ARTIFACT_CONTRACTS[spec.model_family][0]
            ),
            bundle={},
        )
    if str(metrics["target_name"]) != spec.target_column:
        raise ValueError(
            f"{metrics_path} targets {metrics['target_name']!r}; expected "
            f"{spec.target_column!r}."
        )
    if metrics["ranking_probability_source"] != "raw":
        raise ValueError(f"{metrics_path} does not declare raw ranking probabilities.")
    if metrics["probability_metric_source"] != "calibrated":
        raise ValueError(
            f"{metrics_path} does not declare calibrated probability metrics."
        )
    if predictions is not None:
        target = predictions["target"].to_numpy(dtype=np.int8)
        raw_probability = predictions["raw_probability"].to_numpy(dtype=float)
        selected_prediction = predictions["selected_prediction"].to_numpy(dtype=np.int8)
        raw_roc_auc = float(roc_auc_score(target, raw_probability))
        raw_average_precision = float(average_precision_score(target, raw_probability))
        selected_matthews_corrcoef = float(
            matthews_corrcoef(target, selected_prediction)
        )
        positive_count = int(target.sum())
        negative_count = int(len(target) - positive_count)
        n_samples = len(target)
        expected_fields = {
            "n_samples": n_samples,
            "support_class_0": negative_count,
            "support_class_1": positive_count,
        }
        for field, expected in expected_fields.items():
            if int(metrics[field]) != expected:
                raise ValueError(
                    f"{metrics_path} has {field}={metrics[field]!r}; "
                    f"expected {expected}."
                )
        for field, expected in (
            ("raw_roc_auc", raw_roc_auc),
            ("roc_auc", raw_roc_auc),
            ("raw_average_precision", raw_average_precision),
            ("average_precision", raw_average_precision),
            ("matthews_corrcoef", selected_matthews_corrcoef),
        ):
            _assert_metric_close(metrics, field, expected, metrics_path)
        if require_full_metric_contract:
            _assert_full_metrics_recomputed(
                metrics,
                predictions,
                spec=spec,
                metrics_path=metrics_path,
            )
        resource_count: object = int(predictions["resource_eic"].nunique())
        cluster_count: object = int(predictions["resource_group_id"].nunique())
        if model_data_input is None:
            raise AssertionError("Prediction audit lost its model-data snapshot.")
        input_signature_digest = model_data_input.sha256
        test_population_digest: object = _test_population_digest(predictions)
    else:
        counts: dict[str, int] = {}
        for field in ("n_samples", "support_class_0", "support_class_1"):
            value = float(metrics[field])
            if not np.isfinite(value) or value < 0 or not value.is_integer():
                raise ValueError(
                    f"{metrics_path} has invalid non-negative count {field}={value!r}."
                )
            counts[field] = int(value)
        n_samples = counts["n_samples"]
        negative_count = counts["support_class_0"]
        positive_count = counts["support_class_1"]
        if n_samples <= 0 or negative_count <= 0 or positive_count <= 0:
            raise ValueError(
                f"{metrics_path} must report a non-empty two-class test set."
            )
        if negative_count + positive_count != n_samples:
            raise ValueError(f"{metrics_path} class supports do not sum to n_samples.")
        raw_roc_auc = float(metrics["raw_roc_auc"])
        raw_average_precision = float(metrics["raw_average_precision"])
        selected_matthews_corrcoef = float(metrics["matthews_corrcoef"])
        for field, value, lower, upper in (
            ("raw_roc_auc", raw_roc_auc, 0.0, 1.0),
            ("raw_average_precision", raw_average_precision, 0.0, 1.0),
            ("matthews_corrcoef", selected_matthews_corrcoef, -1.0, 1.0),
        ):
            if not np.isfinite(value) or not lower <= value <= upper:
                raise ValueError(f"{metrics_path} has invalid {field}={value!r}.")
        for field, expected in (
            ("roc_auc", raw_roc_auc),
            ("average_precision", raw_average_precision),
        ):
            actual = float(metrics[field])
            if not np.isclose(actual, expected, rtol=1e-12, atol=1e-12):
                raise ValueError(
                    f"{metrics_path} has {field}={actual!r}; expected {expected!r}."
                )
        resource_count = pd.NA
        cluster_count = pd.NA
        input_signature_digest = ""
        test_population_digest = ""

    if validate_model_bundle_semantics and not allow_historical_runtime_versions:
        additional_artifacts = _run_generation_additional_artifacts(
            spec,
            analysis_dir=analysis_dir,
            model_path=model_audit.model_path,
            bundle=model_audit.bundle,
        )
    else:
        additional_artifacts = _manifest_bound_additional_artifacts(
            spec,
            analysis_dir=analysis_dir,
            marker_bytes=marker_bytes,
        )

    generation_manifest = validate_run_generation(
        run_root,
        expected_context=_run_generation_context(
            spec,
            information_set=information_set,
            model_data_batch=model_data_batch,
        ),
        model_bundle=model_audit.model_path,
        test_predictions=prediction_path,
        metrics_json=metrics_path,
        metrics_csv=metrics_csv_path,
        additional_artifacts=additional_artifacts,
    )
    _assert_run_manifest_unchanged(marker_path, marker_bytes)
    run_generation_id = generation_manifest.get("run_id")
    if not isinstance(run_generation_id, str):
        raise ModelMatrixAuditError(
            f"Validated run-generation marker has no run_id: {marker_path}."
        )
    if require_full_metric_contract:
        metrics_json_sha256 = _manifest_artifact_sha256(
            generation_manifest,
            "metrics_json",
        )
        metrics_csv_sha256 = _manifest_artifact_sha256(
            generation_manifest,
            "metrics_csv",
        )
        predictions_sha256 = _manifest_artifact_sha256(
            generation_manifest,
            "test_predictions",
        )
    else:
        metrics_json_sha256 = ""
        metrics_csv_sha256 = ""
        predictions_sha256 = ""

    target_group, target_window = _target_metadata(spec.target_column)
    row = {
        "run_id": spec.run_id,
        "run_generation_id": run_generation_id,
        "model_family": spec.model_family,
        "model_profile": spec.model_profile,
        "split_strategy": spec.split_strategy,
        "target_group": target_group,
        "target_window": target_window,
        "target_column": spec.target_column,
        "run_name": spec.run_name,
        "run_variant": spec.run_variant,
        "downsampled": spec.run_variant in SAMPLED_RUN_VARIANTS,
        "training_sampling_strategy": _expected_training_sampling_strategy(spec),
        "decision_rule": (
            "current_state"
            if spec.model_family == MODEL_FAMILY_PERSISTENCE
            else "selected_threshold"
        ),
        "status": "complete",
        "error": "",
        "prediction_path": _relative_label(prediction_path, runs_root),
        "metrics_path": _relative_label(metrics_path, runs_root),
        "metrics_csv_path": _relative_label(metrics_csv_path, runs_root),
        "model_path": _relative_label(model_audit.model_path, runs_root),
        "run_manifest_path": _relative_label(marker_path, runs_root),
        "run_manifest_sha256": hashlib.sha256(marker_bytes).hexdigest(),
        "metrics_json_sha256": metrics_json_sha256,
        "metrics_csv_sha256": metrics_csv_sha256,
        "predictions_sha256": predictions_sha256,
        "model_data_batch_id": model_data_batch.batch_id,
        "model_data_manifest_sha256": model_data_batch.manifest_sha256,
        "model_runtime_compatible": model_audit.runtime_compatible,
        "model_version": (
            int(model_audit.bundle["bundle_contract"]["model_version"])
            if validate_model_bundle_semantics
            else pd.NA
        ),
        "serialized_runtime_versions": json.dumps(
            model_audit.serialized_runtime_versions,
            sort_keys=True,
            separators=(",", ":"),
        ),
        "audit_runtime_versions": json.dumps(
            runtime_versions(),
            sort_keys=True,
            separators=(",", ":"),
        ),
        "n_samples": n_samples,
        "support_class_0": negative_count,
        "support_class_1": positive_count,
        "negative_samples": negative_count,
        "positive_samples": positive_count,
        "resource_count": resource_count,
        "cluster_count": cluster_count,
        "input_signature_digest": input_signature_digest,
        "test_population_digest": test_population_digest,
        "raw_roc_auc": raw_roc_auc,
        "raw_average_precision": raw_average_precision,
        "positive_share": positive_count / n_samples,
        "matthews_corrcoef": selected_matthews_corrcoef,
        "ranking_probability_source": metrics["ranking_probability_source"],
        "probability_metric_source": metrics["probability_metric_source"],
        "model_name": metrics.get("model_name", ""),
        "primary_ranking_probability_source": "raw_probability",
    }
    for field in FULL_NUMERIC_METRIC_FIELDS:
        if field in metrics:
            row.setdefault(field, metrics[field])
    row["positive_class_threshold"] = metrics.get(
        "positive_class_threshold",
        pd.NA,
    )
    return row


def _failed_audit_row(
    spec: ModelRunSpec,
    *,
    runs_root: Path,
    status: str,
    error: Exception,
) -> dict[str, object]:
    analysis_dir = spec.analysis_dir(runs_root)
    target_group, target_window = _target_metadata(spec.target_column)
    return {
        "run_id": spec.run_id,
        "run_generation_id": "",
        "model_family": spec.model_family,
        "model_profile": spec.model_profile,
        "split_strategy": spec.split_strategy,
        "target_group": target_group,
        "target_window": target_window,
        "target_column": spec.target_column,
        "run_name": spec.run_name,
        "run_variant": spec.run_variant,
        "downsampled": spec.run_variant in SAMPLED_RUN_VARIANTS,
        "status": status,
        "error": str(error),
        "prediction_path": _relative_label(
            analysis_dir / "test_predictions.parquet", runs_root
        ),
        "metrics_path": _relative_label(analysis_dir / "metrics.json", runs_root),
        "metrics_csv_path": _relative_label(analysis_dir / "metrics.csv", runs_root),
        "model_path": _relative_label(
            analysis_dir.parent
            / "model"
            / MODEL_ARTIFACT_CONTRACTS[spec.model_family][0],
            runs_root,
        ),
    }


def audit_model_matrix(
    runs_root: Path,
    *,
    model_data_batch: ModelDataBatchMetadata,
    information_set: str = DEFAULT_INFORMATION_SET,
    validate_model_bundle_semantics: bool = True,
    recompute_prediction_metrics: bool = True,
    allow_historical_runtime_versions: bool = False,
) -> MatrixAuditResult:
    """Audit the core and every present allowlisted default sensitivity run."""

    information_set = validate_information_set(information_set)
    required_specs = expected_model_runs()
    allowed_specs = allowed_default_model_runs()
    required_run_ids = {spec.run_id for spec in required_specs}
    specs = tuple(
        spec
        for spec in allowed_specs
        if spec.run_id in required_run_ids
        or (spec.analysis_dir(runs_root) / "test_predictions.parquet").is_file()
    )
    rows: list[dict[str, object]] = []
    inventory_root = Path(runs_root).resolve()
    expected_predictions = {
        _prediction_inventory_identity(
            spec.analysis_dir(inventory_root) / "test_predictions.parquet",
            inventory_root,
        )
        for spec in (
            *allowed_specs,
            *documented_auxiliary_default_runs(information_set),
        )
    }
    expected_predictions.update(
        _prediction_inventory_identity(path, inventory_root)
        for path in archived_no_identity_prediction_paths(
            information_set,
            inventory_root,
        )
    )
    for spec in specs:
        try:
            rows.append(
                _audit_run(
                    spec,
                    runs_root=runs_root,
                    information_set=information_set,
                    model_data_batch=model_data_batch,
                    validate_model_bundle_semantics=validate_model_bundle_semantics,
                    recompute_prediction_metrics=recompute_prediction_metrics,
                    allow_historical_runtime_versions=(
                        allow_historical_runtime_versions
                    ),
                )
            )
        except FileNotFoundError as exc:
            rows.append(
                _failed_audit_row(
                    spec,
                    runs_root=runs_root,
                    status="missing",
                    error=exc,
                )
            )
        except Exception as exc:
            rows.append(
                _failed_audit_row(
                    spec,
                    runs_root=runs_root,
                    status="invalid",
                    error=exc,
                )
            )

    found_predictions = {
        _prediction_inventory_identity(path, inventory_root)
        for path in inventory_root.glob("**/default/analysis/test_predictions.parquet")
    }
    unexpected = tuple(sorted(found_predictions.difference(expected_predictions)))
    return _attach_model_data_batch_to_matrix_audit(
        MatrixAuditResult(
            rows=pd.DataFrame(rows),
            unexpected_prediction_paths=unexpected,
        ),
        model_data_batch,
    )


def _atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    temporary_path.unlink(missing_ok=True)
    try:
        frame.to_csv(temporary_path, index=False)
        temporary_path.replace(path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def _atomic_write_json(value: dict[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    temporary_path.unlink(missing_ok=True)
    try:
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(value, file, indent=2)
        temporary_path.replace(path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def _write_matrix_audit_status(
    result: MatrixAuditResult,
    *,
    json_path: Path,
    information_set: str,
    validation_mode: str,
    csv_paths: Sequence[Path],
) -> None:
    """Publish the status only after every bound CSV exists and is hashed."""

    information_set = validate_information_set(information_set)
    resolved_csv_paths = tuple(Path(path) for path in csv_paths)
    csv_names = [path.name for path in resolved_csv_paths]
    if not resolved_csv_paths or len(csv_names) != len(set(csv_names)):
        raise ValueError("Matrix-audit CSV bindings must be non-empty and unique.")
    if any(path.suffix.casefold() != ".csv" for path in resolved_csv_paths):
        raise ValueError("Matrix-audit status may bind only CSV artifacts.")
    csv_sha256 = {path.name: input_file_signature(path) for path in resolved_csv_paths}
    audit_csv_sha256 = csv_sha256.get("model_matrix_audit.csv")
    if audit_csv_sha256 is None:
        raise ValueError("Matrix-audit status must bind model_matrix_audit.csv.")
    _atomic_write_json(
        {
            "contract_version": MODEL_COMPARISON_CONTRACT_VERSION,
            "information_set": information_set,
            "audit_csv_sha256": audit_csv_sha256,
            "csv_sha256": csv_sha256,
            "validation_mode": validation_mode,
            "status": "complete" if result.is_complete else "failed",
            "expected_runs": EXPECTED_MODEL_RUN_COUNT,
            "allowed_default_runs": ALLOWED_DEFAULT_MODEL_RUN_COUNT,
            "audited_runs": len(result.rows),
            "complete_runs": result.complete_count,
            "required_complete_runs": result.required_complete_count,
            "audited_supplemental_runs": result.supplemental_count,
            "model_data_batch_id": result.model_data_batch_id,
            "model_data_manifest_sha256": result.model_data_manifest_sha256,
            "missing_runs": int((result.rows["status"] == "missing").sum()),
            "invalid_runs": int((result.rows["status"] == "invalid").sum()),
            "inconsistent_signature_profiles": list(
                result.inconsistent_signature_profiles
            ),
            "unexpected_default_prediction_artifacts": list(
                result.unexpected_prediction_paths
            ),
        },
        json_path,
    )


def require_complete_matrix(result: MatrixAuditResult) -> None:
    """Raise unless the 150-run core and every present allowed run are valid."""

    if result.is_complete:
        return
    missing_count = int((result.rows["status"] == "missing").sum())
    invalid_count = int((result.rows["status"] == "invalid").sum())
    raise ModelMatrixAuditError(
        "Model comparison requires an exact 150/150 current matrix; "
        f"required_complete={result.required_complete_count}, "
        f"audited_supplemental={result.supplemental_count}, "
        f"complete={result.complete_count}, missing={missing_count}, "
        f"invalid={invalid_count}, "
        f"unexpected={len(result.unexpected_prediction_paths)}. "
        f"mixed_input_profiles={list(result.inconsistent_signature_profiles)}. "
        "See model_matrix_audit.csv for every failing run."
    )


def _load_prediction_for_pairing(
    prediction_path: Path,
    *,
    spec: ModelRunSpec,
    information_set: str,
    allow_historical_runtime_versions: bool,
) -> pd.DataFrame:
    """Load a paired artifact with an exact manifest token when v1 is allowed."""

    marker_path = None
    marker_bytes = None
    retained_v1_manifest_sha256 = None
    if allow_historical_runtime_versions:
        run_root = prediction_path.parent.parent
        marker_path, marker_bytes = _capture_run_manifest_bytes(run_root)
        retained_manifest = validate_run_generation_artifact_binding(
            run_root,
            role="test_predictions",
            artifact_path=prediction_path,
        )
        _assert_run_manifest_unchanged(marker_path, marker_bytes)
        retained_v1_manifest_sha256 = _manifest_artifact_sha256(
            retained_manifest,
            "test_predictions",
        )
    predictions = load_prediction_artifact(
        prediction_path,
        spec=spec,
        information_set=information_set,
        retained_v1_manifest_sha256=retained_v1_manifest_sha256,
    )
    if marker_path is not None and marker_bytes is not None:
        _assert_run_manifest_unchanged(marker_path, marker_bytes)
    return predictions


def _aligned_pair(
    comparison: PairedComparisonSpec,
    *,
    runs_root: Path,
    information_set: str,
    allow_historical_runtime_versions: bool = False,
) -> AlignedPredictionPair:
    candidate_path = (
        comparison.candidate.analysis_dir(runs_root) / "test_predictions.parquet"
    )
    reference_path = (
        comparison.reference.analysis_dir(runs_root) / "test_predictions.parquet"
    )
    candidate = _load_prediction_for_pairing(
        candidate_path,
        spec=comparison.candidate,
        information_set=information_set,
        allow_historical_runtime_versions=allow_historical_runtime_versions,
    )
    reference = _load_prediction_for_pairing(
        reference_path,
        spec=comparison.reference,
        information_set=information_set,
        allow_historical_runtime_versions=allow_historical_runtime_versions,
    )
    if len(candidate) != len(reference):
        raise ValueError(
            f"Paired artifacts have different row counts: {len(candidate)} != "
            f"{len(reference)}."
        )
    candidate_resources = candidate["resource_eic"].to_numpy(dtype=str)
    reference_resources = reference["resource_eic"].to_numpy(dtype=str)
    candidate_timestamps = candidate["timestamp"].array.asi8
    reference_timestamps = reference["timestamp"].array.asi8
    if not np.array_equal(
        candidate_resources, reference_resources
    ) or not np.array_equal(candidate_timestamps, reference_timestamps):
        raise ValueError(
            "Paired artifacts do not have identical (resource_eic, timestamp) key sets."
        )
    candidate_target = candidate["target"].to_numpy(dtype=np.int8)
    reference_target = reference["target"].to_numpy(dtype=np.int8)
    if not np.array_equal(candidate_target, reference_target):
        raise ValueError(
            "Paired artifacts have different target values on shared keys."
        )
    candidate_groups = candidate["resource_group_id"].to_numpy(dtype=str)
    reference_groups = reference["resource_group_id"].to_numpy(dtype=str)
    if not np.array_equal(candidate_groups, reference_groups):
        raise ValueError(
            "Paired artifacts have different resource_group_id values on shared keys."
        )
    return AlignedPredictionPair(
        target=candidate_target,
        candidate_raw_probability=candidate["raw_probability"].to_numpy(dtype=float),
        reference_raw_probability=reference["raw_probability"].to_numpy(dtype=float),
        candidate_selected_prediction=candidate["selected_prediction"].to_numpy(
            dtype=np.int8
        ),
        reference_selected_prediction=reference["selected_prediction"].to_numpy(
            dtype=np.int8
        ),
        candidate_decision_threshold=float(candidate.attrs["decision_threshold"]),
        reference_decision_threshold=float(reference.attrs["decision_threshold"]),
        cluster_ids=candidate_groups,
    )


def ranking_metric_influence(
    target: np.ndarray,
    score: np.ndarray,
) -> RankingMetricInfluence:
    """Compute tie-correct raw AUC/AP and O(N log N) influence values."""

    y = np.asarray(target, dtype=np.int8)
    scores = np.asarray(score, dtype=float)
    if y.ndim != 1 or scores.ndim != 1 or len(y) != len(scores):
        raise ValueError("target and score must be aligned one-dimensional arrays.")
    if len(y) == 0 or not np.isin(y, (0, 1)).all():
        raise ValueError("target must be a non-empty binary array.")
    if not np.isfinite(scores).all():
        raise ValueError("score must contain only finite values.")
    positive_count = int(y.sum())
    negative_count = int(len(y) - positive_count)
    if positive_count == 0 or negative_count == 0:
        raise ValueError("Raw AUC/AP influence requires both target classes.")

    order = np.argsort(-scores, kind="mergesort")
    sorted_scores = scores[order]
    sorted_target = y[order]
    group_starts = np.r_[0, np.flatnonzero(np.diff(sorted_scores) != 0) + 1]
    group_ends = np.r_[group_starts[1:], len(y)]
    group_counts = group_ends - group_starts
    group_positive = np.add.reduceat(sorted_target.astype(np.int64), group_starts)
    group_negative = group_counts - group_positive
    cumulative_count = np.cumsum(group_counts)
    cumulative_positive = np.cumsum(group_positive)
    cumulative_negative = np.cumsum(group_negative)
    group_precision = cumulative_positive / cumulative_count
    group_index = np.repeat(np.arange(len(group_starts)), group_counts)

    negative_below = negative_count - cumulative_negative
    positive_above = cumulative_positive - group_positive
    positive_auc_component = (negative_below + 0.5 * group_negative) / negative_count
    negative_auc_component = (positive_above + 0.5 * group_positive) / positive_count
    raw_roc_auc = float(np.dot(group_positive, positive_auc_component) / positive_count)
    positive_fraction = positive_count / len(y)
    sorted_auc_influence = np.where(
        sorted_target == 1,
        (positive_auc_component[group_index] - raw_roc_auc) / positive_fraction,
        (negative_auc_component[group_index] - raw_roc_auc) / (1.0 - positive_fraction),
    )

    raw_average_precision = float(
        np.dot(group_positive, group_precision) / positive_count
    )
    suffix_positive_over_count = np.cumsum((group_positive / cumulative_count)[::-1])[
        ::-1
    ]
    suffix_precision_weight = np.cumsum(
        (group_positive * group_precision / cumulative_count)[::-1]
    )[::-1]
    row_precision = group_precision[group_index]
    sorted_ap_influence = (
        sorted_target * (row_precision - raw_average_precision)
        + sorted_target * suffix_positive_over_count[group_index]
        - suffix_precision_weight[group_index]
    ) / positive_fraction

    auc_influence = np.empty(len(y), dtype=float)
    ap_influence = np.empty(len(y), dtype=float)
    auc_influence[order] = sorted_auc_influence
    ap_influence[order] = sorted_ap_influence
    expected_auc = float(roc_auc_score(y, scores))
    expected_ap = float(average_precision_score(y, scores))
    if not np.isclose(raw_roc_auc, expected_auc, rtol=1e-12, atol=1e-12):
        raise AssertionError(
            "Tie-correct AUC influence implementation drifted from sklearn."
        )
    if not np.isclose(raw_average_precision, expected_ap, rtol=1e-12, atol=1e-12):
        raise AssertionError(
            "Tie-correct AP influence implementation drifted from sklearn."
        )
    return RankingMetricInfluence(
        raw_roc_auc=raw_roc_auc,
        raw_average_precision=raw_average_precision,
        raw_roc_auc_influence=auc_influence,
        raw_average_precision_influence=ap_influence,
    )


def binary_mcc_influence(
    target: np.ndarray,
    selected_prediction: np.ndarray,
) -> BinaryMccInfluence:
    """Compute selected-threshold binary MCC and empirical influence values."""

    y = np.asarray(target, dtype=np.int8)
    prediction = np.asarray(selected_prediction, dtype=np.int8)
    if y.ndim != 1 or prediction.ndim != 1 or len(y) != len(prediction):
        raise ValueError(
            "target and selected_prediction must be aligned one-dimensional arrays."
        )
    if len(y) == 0 or not np.isin(y, (0, 1)).all():
        raise ValueError("target must be a non-empty binary array.")
    if not np.isin(prediction, (0, 1)).all():
        raise ValueError("selected_prediction must be a binary array.")

    cell_index = 2 * y + prediction
    cell_probability = np.bincount(cell_index, minlength=4).astype(float) / len(y)
    true_negative, false_positive, false_negative, true_positive = cell_probability
    predicted_positive = true_positive + false_positive
    actual_positive = true_positive + false_negative
    actual_negative = true_negative + false_positive
    predicted_negative = true_negative + false_negative
    margins = np.array(
        [predicted_positive, actual_positive, actual_negative, predicted_negative]
    )
    if np.any(margins <= 0.0):
        raise ValueError(
            "Selected-threshold MCC influence is undefined when a confusion-matrix "
            "margin is zero."
        )

    numerator = true_positive * true_negative - false_positive * false_negative
    denominator = float(np.sqrt(np.prod(margins)))
    metric = float(numerator / denominator)
    numerator_gradient = np.array(
        [true_positive, -false_negative, -false_positive, true_negative]
    )
    log_denominator_gradient = 0.5 * np.array(
        [
            1.0 / actual_negative + 1.0 / predicted_negative,
            1.0 / predicted_positive + 1.0 / actual_negative,
            1.0 / actual_positive + 1.0 / predicted_negative,
            1.0 / predicted_positive + 1.0 / actual_positive,
        ]
    )
    metric_gradient = numerator_gradient / denominator - (
        metric * log_denominator_gradient
    )
    influence = metric_gradient[cell_index] - float(
        np.dot(cell_probability, metric_gradient)
    )

    expected_metric = float(matthews_corrcoef(y, prediction))
    if not np.isclose(metric, expected_metric, rtol=1e-12, atol=1e-12):
        raise AssertionError(
            "Selected-threshold MCC influence implementation drifted from sklearn."
        )
    return BinaryMccInfluence(
        matthews_corrcoef=metric,
        matthews_corrcoef_influence=influence,
    )


def _comparison_seed(base_seed: int, comparison_id: str, metric: str) -> int:
    digest = hashlib.sha256(
        f"{base_seed}:{comparison_id}:{metric}".encode("utf-8")
    ).digest()
    return int.from_bytes(digest[:8], "big") % (2**32)


def _validate_inference_configuration(
    *, confidence_level: float, multiplier_draws: int
) -> None:
    try:
        normalized_confidence_level = float(confidence_level)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "confidence_level must be a finite number strictly between 0 and 1."
        ) from exc
    if (
        isinstance(confidence_level, (bool, np.bool_))
        or not np.isfinite(normalized_confidence_level)
        or not 0.0 < normalized_confidence_level < 1.0
    ):
        raise ValueError(
            "confidence_level must be a finite number strictly between 0 and 1."
        )
    if (
        isinstance(multiplier_draws, (bool, np.bool_))
        or not isinstance(multiplier_draws, (int, np.integer))
        or multiplier_draws < 999
    ):
        raise ValueError("multiplier_draws must be an integer of at least 999.")


def paired_cluster_influence_interval(
    *,
    candidate_metric: float,
    reference_metric: float,
    candidate_influence: np.ndarray,
    reference_influence: np.ndarray,
    cluster_ids: np.ndarray,
    confidence_level: float,
    multiplier_draws: int,
    random_seed: int,
) -> dict[str, float | int | str]:
    """Return a paired cluster-multiplier interval for one fixed-model delta."""

    _validate_inference_configuration(
        confidence_level=confidence_level,
        multiplier_draws=multiplier_draws,
    )
    candidate_values = np.asarray(candidate_influence, dtype=float)
    reference_values = np.asarray(reference_influence, dtype=float)
    clusters = np.asarray(cluster_ids, dtype=str)
    row_count = len(candidate_values)
    if (
        candidate_values.ndim != 1
        or reference_values.ndim != 1
        or clusters.ndim != 1
        or len(reference_values) != row_count
        or len(clusters) != row_count
    ):
        raise ValueError("Paired influence values and cluster IDs must be aligned.")
    cluster_codes, unique_clusters = pd.factorize(clusters, sort=True)
    cluster_count = len(unique_clusters)
    if cluster_count < MIN_PAIRED_CLUSTER_COUNT:
        raise ValueError(
            f"Paired cluster inference requires at least {MIN_PAIRED_CLUSTER_COUNT} "
            f"resource_group_id clusters; found {cluster_count}."
        )
    influence_difference = candidate_values - reference_values
    cluster_sums = np.bincount(
        cluster_codes,
        weights=influence_difference,
        minlength=cluster_count,
    )
    cluster_sums = cluster_sums - cluster_sums.mean()
    cluster_sums *= np.sqrt(cluster_count / (cluster_count - 1))
    standard_error = float(np.sqrt(np.dot(cluster_sums, cluster_sums)) / row_count)

    rng = np.random.default_rng(random_seed)
    perturbations = np.empty(multiplier_draws, dtype=float)
    batch_size = 1_024
    for start in range(0, multiplier_draws, batch_size):
        end = min(start + batch_size, multiplier_draws)
        weights = rng.integers(
            0,
            2,
            size=(end - start, cluster_count),
            dtype=np.int8,
        )
        weights = weights.astype(float) * 2.0 - 1.0
        perturbations[start:end] = weights @ cluster_sums / row_count
    alpha = 1.0 - confidence_level
    lower_offset, upper_offset = np.quantile(
        perturbations,
        (alpha / 2.0, 1.0 - alpha / 2.0),
    )
    difference = float(candidate_metric - reference_metric)
    return {
        "candidate_value": float(candidate_metric),
        "reference_value": float(reference_metric),
        "difference": difference,
        "ci_lower": float(difference + lower_offset),
        "ci_upper": float(difference + upper_offset),
        "standard_error": standard_error,
        "confidence_level": confidence_level,
        "cluster_count": cluster_count,
        "few_clusters": cluster_count < 30,
        "cluster_unit": "resource_group_id",
        "inference_method": "paired_cluster_multiplier_influence_function",
        "inference_scope": (
            "conditional_on_fixed_fitted_models_calibrators_decision_rules_"
            "and_observed_test_clusters"
        ),
        "dependence_scope": "arbitrary_within_resource_group; independent_between_groups",
        "multiplier_distribution": "rademacher",
        "multiplier_draws": multiplier_draws,
        "random_seed": random_seed,
    }


def _evaluate_comparison(
    comparison: PairedComparisonSpec,
    *,
    runs_root: Path,
    information_set: str,
    confidence_level: float,
    multiplier_draws: int,
    random_seed: int,
    allow_historical_runtime_versions: bool = False,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    pair = _aligned_pair(
        comparison,
        runs_root=runs_root,
        information_set=information_set,
        allow_historical_runtime_versions=allow_historical_runtime_versions,
    )
    candidate = ranking_metric_influence(pair.target, pair.candidate_raw_probability)
    reference = ranking_metric_influence(pair.target, pair.reference_raw_probability)
    candidate_mcc = binary_mcc_influence(
        pair.target, pair.candidate_selected_prediction
    )
    reference_mcc = binary_mcc_influence(
        pair.target, pair.reference_selected_prediction
    )
    metric_results = {
        "raw_average_precision": (
            candidate.raw_average_precision,
            reference.raw_average_precision,
            candidate.raw_average_precision_influence,
            reference.raw_average_precision_influence,
        ),
        "raw_roc_auc": (
            candidate.raw_roc_auc,
            reference.raw_roc_auc,
            candidate.raw_roc_auc_influence,
            reference.raw_roc_auc_influence,
        ),
        "matthews_corrcoef": (
            candidate_mcc.matthews_corrcoef,
            reference_mcc.matthews_corrcoef,
            candidate_mcc.matthews_corrcoef_influence,
            reference_mcc.matthews_corrcoef_influence,
        ),
    }
    interval_rows: list[dict[str, object]] = []
    for metric in PAIRED_INFERENCE_METRICS:
        (
            candidate_metric,
            reference_metric,
            candidate_influence,
            reference_influence,
        ) = metric_results[metric]
        metric_seed = _comparison_seed(random_seed, comparison.comparison_id, metric)
        interval = paired_cluster_influence_interval(
            candidate_metric=float(candidate_metric),
            reference_metric=float(reference_metric),
            candidate_influence=candidate_influence,
            reference_influence=reference_influence,
            cluster_ids=pair.cluster_ids,
            confidence_level=confidence_level,
            multiplier_draws=multiplier_draws,
            random_seed=metric_seed,
        )
        interval_rows.append(
            {
                "comparison_id": comparison.comparison_id,
                "comparison_kind": comparison.comparison_kind,
                "candidate_run_id": comparison.candidate.run_id,
                "reference_run_id": comparison.reference.run_id,
                "candidate_model_family": comparison.candidate.model_family,
                "candidate_model_profile": comparison.candidate.model_profile,
                "reference_model_family": comparison.reference.model_family,
                "reference_model_profile": comparison.reference.model_profile,
                "split_strategy": comparison.candidate.split_strategy,
                "target_column": comparison.candidate.target_column,
                "metric": metric,
                "metric_input": (
                    "selected_prediction"
                    if metric == "matthews_corrcoef"
                    else "raw_probability"
                ),
                "candidate_decision_threshold": pair.candidate_decision_threshold,
                "reference_decision_threshold": pair.reference_decision_threshold,
                "candidate_predicted_positive_count": int(
                    pair.candidate_selected_prediction.sum()
                ),
                "reference_predicted_positive_count": int(
                    pair.reference_selected_prediction.sum()
                ),
                "decision_rule_scope": (
                    "persisted_fixed_per_run_no_reselection"
                    if metric == "matthews_corrcoef"
                    else "not_applicable_raw_ranking_metric"
                ),
                "row_count": len(pair.target),
                "positive_count": int(pair.target.sum()),
                "negative_count": int(len(pair.target) - pair.target.sum()),
                **interval,
            }
        )
    audit_row = {
        "comparison_id": comparison.comparison_id,
        "comparison_kind": comparison.comparison_kind,
        "candidate_run_id": comparison.candidate.run_id,
        "reference_run_id": comparison.reference.run_id,
        "split_strategy": comparison.candidate.split_strategy,
        "target_column": comparison.candidate.target_column,
        "status": "complete",
        "error": "",
        "row_count": len(pair.target),
        "cluster_count": int(pd.Series(pair.cluster_ids).nunique()),
        "key_contract": "exact_resource_eic_timestamp_identity",
        "target_contract": "exact_binary_target_identity",
        "cluster_contract": "exact_resource_group_id_identity",
    }
    return audit_row, interval_rows


def evaluate_paired_comparisons(
    runs_root: Path,
    *,
    information_set: str = DEFAULT_INFORMATION_SET,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    multiplier_draws: int = DEFAULT_MULTIPLIER_DRAWS,
    random_seed: int = DEFAULT_RANDOM_SEED,
    allow_historical_runtime_versions: bool = False,
) -> PairedEvaluationResult:
    """Evaluate all strict same-population contrasts without pseudo-pairing."""

    _validate_inference_configuration(
        confidence_level=confidence_level,
        multiplier_draws=multiplier_draws,
    )
    information_set = validate_information_set(information_set)
    audit_rows: list[dict[str, object]] = []
    interval_rows: list[dict[str, object]] = []
    for comparison in expected_paired_comparisons():
        try:
            audit_row, comparison_intervals = _evaluate_comparison(
                comparison,
                runs_root=runs_root,
                information_set=information_set,
                confidence_level=confidence_level,
                multiplier_draws=multiplier_draws,
                random_seed=random_seed,
                allow_historical_runtime_versions=(allow_historical_runtime_versions),
            )
            audit_rows.append(audit_row)
            interval_rows.extend(comparison_intervals)
        except Exception as exc:
            audit_rows.append(
                {
                    "comparison_id": comparison.comparison_id,
                    "comparison_kind": comparison.comparison_kind,
                    "candidate_run_id": comparison.candidate.run_id,
                    "reference_run_id": comparison.reference.run_id,
                    "split_strategy": comparison.candidate.split_strategy,
                    "target_column": comparison.candidate.target_column,
                    "status": "invalid",
                    "error": str(exc),
                }
            )
    return PairedEvaluationResult(
        audit_rows=pd.DataFrame(audit_rows),
        interval_rows=pd.DataFrame(interval_rows),
    )


def _matrix_metrics(audit_rows: pd.DataFrame) -> pd.DataFrame:
    columns = [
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
        "negative_samples",
        "positive_samples",
        "resource_count",
        "cluster_count",
        "input_signature_digest",
        "raw_roc_auc",
        "raw_average_precision",
        "positive_share",
        "matthews_corrcoef",
        "primary_ranking_probability_source",
        "prediction_path",
        "metrics_path",
        "metrics_csv_path",
        "model_path",
    ]
    return audit_rows.loc[:, columns].copy()


def _matrix_summary(metrics: pd.DataFrame) -> pd.DataFrame:
    return (
        metrics.groupby(
            [
                "model_data_batch_id",
                "model_data_manifest_sha256",
                "model_family",
                "model_profile",
                "split_strategy",
                "target_group",
            ],
            sort=True,
            observed=True,
        )
        .agg(
            run_generation_id=(
                "run_generation_id",
                lambda values: json.dumps(
                    sorted(str(value) for value in values),
                    separators=(",", ":"),
                ),
            ),
            run_count=("run_id", "size"),
            expected_target_cells=("target_column", "nunique"),
        )
        .reset_index()
    )


def _remove_success_outputs(output_dir: Path) -> None:
    for filename in STALE_SUCCESS_OUTPUTS:
        (output_dir / filename).unlink(missing_ok=True)
    for pattern in SUCCESS_FIGURE_PATTERNS:
        for path in output_dir.glob(pattern):
            path.unlink(missing_ok=True)


def _remove_matrix_audit_outputs(output_dir: Path) -> None:
    for filename in MATRIX_AUDIT_OUTPUTS:
        (output_dir / filename).unlink(missing_ok=True)


def _save_figure(fig: plt.Figure, path: Path) -> None:
    temporary_path = path.with_name(f"{path.stem}.tmp{path.suffix}")
    temporary_path.unlink(missing_ok=True)
    try:
        fig.savefig(
            temporary_path,
            dpi=220 if path.suffix == ".png" else None,
            bbox_inches="tight",
        )
        temporary_path.replace(path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def save_raw_metric_matrix_figures(
    metrics: pd.DataFrame,
    output_dir: Path,
) -> dict[str, Path]:
    """Plot horizon-wise raw ROC-AUC/AP without aggregating target estimands."""

    output_paths: dict[str, Path] = {}
    window_order = [_target_metadata(target)[1] for target in START_TARGET_COLUMNS]
    for split_strategy in SPLIT_STRATEGY_CHOICES:
        split_data = metrics.loc[metrics["split_strategy"] == split_strategy]
        fig, axes = plt.subplots(2, 2, figsize=(14.5, 8.5), sharex=True)
        legend_handles: dict[str, object] = {}
        for row_index, target_group in enumerate(("start", "active")):
            group_data = split_data.loc[split_data["target_group"] == target_group]
            for column_index, (metric, metric_label) in enumerate(
                (
                    ("raw_roc_auc", "Raw ROC-AUC"),
                    ("raw_average_precision", "Raw average precision"),
                )
            ):
                ax = axes[row_index, column_index]
                for (family, profile), (
                    label,
                    color,
                    marker,
                    linestyle,
                ) in SERIES_STYLES.items():
                    series = group_data.loc[
                        (group_data["model_family"] == family)
                        & (group_data["model_profile"] == profile)
                    ].copy()
                    if series.empty:
                        continue
                    series["window_position"] = series["target_window"].map(
                        {window: index for index, window in enumerate(window_order)}
                    )
                    series = series.sort_values("window_position")
                    line = ax.plot(
                        series["window_position"],
                        series[metric],
                        label=label,
                        color=color,
                        marker=marker,
                        linestyle=linestyle,
                        linewidth=1.6,
                        markersize=5.5,
                    )[0]
                    legend_handles.setdefault(label, line)
                if metric == "raw_roc_auc":
                    ax.axhline(0.5, color="#777777", linewidth=0.8, linestyle=":")
                ax.set_ylim(0.0, 1.0)
                ax.set_ylabel(metric_label)
                ax.set_title(f"{target_group.capitalize()} targets: {metric_label}")
                ax.grid(True, axis="y", alpha=0.3)
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
        for ax in axes[-1, :]:
            ax.set_xticks(range(len(window_order)))
            ax.set_xticklabels(window_order, rotation=35, ha="right")
            ax.set_xlabel("Target window")
        fig.suptitle(
            f"Primary raw ranking metrics ({split_strategy} split)", fontsize=13
        )
        fig.legend(
            legend_handles.values(),
            legend_handles.keys(),
            loc="lower center",
            ncol=3,
            frameon=False,
        )
        fig.tight_layout(rect=(0.0, 0.13, 1.0, 0.96))
        for suffix in ("png", "pdf"):
            path = output_dir / f"raw_ranking_metric_matrix_{split_strategy}.{suffix}"
            _save_figure(fig, path)
            output_paths[f"raw_matrix_{split_strategy}_{suffix}"] = path
        plt.close(fig)
    return output_paths


def _metric_axis_limits(
    values: pd.Series,
    *,
    lower_bound: float,
    upper_bound: float,
    minimum_span: float,
    include_zero: bool,
) -> tuple[float, float]:
    numeric = pd.to_numeric(values, errors="coerce")
    finite = numeric.loc[np.isfinite(numeric)]
    if finite.empty:
        raise ValueError("Cannot plot a metric without finite values.")
    value_min = float(finite.min())
    value_max = float(finite.max())
    span = max(value_max - value_min, minimum_span)
    padding = 0.08 * span
    lower = value_min - padding
    upper = value_max + padding
    if include_zero:
        lower = min(lower, -0.02)
        upper = max(upper, 0.02)
    return max(lower_bound, lower), min(upper_bound, upper)


def _target_window_plot_metadata() -> tuple[list[str], list[str], dict[str, int]]:
    window_order = [_target_metadata(target)[1] for target in START_TARGET_COLUMNS]
    window_labels = [
        f"{window.removesuffix('h').replace('_', '–')} h" for window in window_order
    ]
    return (
        window_order,
        window_labels,
        {window: position for position, window in enumerate(window_order)},
    )


def _validated_target_group_metrics(
    metrics: pd.DataFrame,
    target_group: str,
    *,
    require_persistence: bool = True,
) -> pd.DataFrame:
    group_data = metrics.loc[metrics["target_group"] == target_group].copy()
    if group_data.empty:
        raise ValueError(f"No metrics available for target group {target_group!r}.")
    persistence_data = group_data.loc[
        group_data["model_family"] == MODEL_FAMILY_PERSISTENCE
    ]
    if target_group == "start" and not persistence_data.empty:
        raise ValueError("Outage-start metrics must not contain persistence runs.")
    if target_group == "active" and require_persistence and persistence_data.empty:
        raise ValueError(
            "Outage-active figures require current-state persistence runs."
        )
    for split_strategy in SPLIT_STRATEGY_CHOICES:
        split_data = group_data.loc[group_data["split_strategy"] == split_strategy]
        if split_data.empty:
            raise ValueError(
                f"No {split_strategy!r} metrics available for {target_group!r}."
            )
        if (
            target_group == "active"
            and require_persistence
            and not bool((split_data["model_family"] == MODEL_FAMILY_PERSISTENCE).any())
        ):
            raise ValueError(
                "Every outage-active split must contain current-state "
                f"persistence metrics; missing for {split_strategy!r}."
            )
    return group_data


def _plot_model_metric_series(
    ax: plt.Axes,
    split_data: pd.DataFrame,
    *,
    metric: str,
    target_group: str,
    window_positions: dict[str, int],
) -> dict[str, object]:
    legend_handles: dict[str, object] = {}
    for (family, profile), (
        label,
        color,
        marker,
        linestyle,
    ) in SERIES_STYLES.items():
        series = split_data.loc[
            (split_data["model_family"] == family)
            & (split_data["model_profile"] == profile)
        ].copy()
        if series.empty:
            continue
        series["window_position"] = series["target_window"].map(window_positions)
        if series["window_position"].isna().any():
            raise ValueError(f"Unsupported target window in {target_group!r} metrics.")
        series = series.sort_values("window_position")
        line = ax.plot(
            series["window_position"],
            series[metric],
            label=label,
            color=color,
            marker=marker,
            linestyle=linestyle,
            linewidth=1.6,
            markersize=5.5,
        )[0]
        legend_handles.setdefault(label, line)
    return legend_handles


def _configure_target_metric_axis(
    ax: plt.Axes,
    *,
    window_order: list[str],
    window_labels: list[str],
    y_limits: tuple[float, float],
    split_strategy: str,
    panel_label: str,
) -> None:
    ax.grid(True, axis="y", alpha=0.3)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlim(-0.4, len(window_order) - 0.6)
    ax.set_ylim(*y_limits)
    ax.set_xticks(range(len(window_order)))
    ax.set_xticklabels(window_labels, rotation=35, ha="right")
    ax.set_xlabel("Target window")
    ax.set_title(
        f"({panel_label}) {SPLIT_STRATEGY_LABELS[split_strategy]}",
        loc="left",
    )


def save_mcc_figures(
    metrics: pd.DataFrame,
    output_dir: Path,
    *,
    require_persistence: bool = True,
) -> dict[str, Path]:
    """Plot MCC in separate outage-start and outage-active figures."""

    output_paths: dict[str, Path] = {}
    output_dir.mkdir(parents=True, exist_ok=True)
    window_order, window_labels, window_positions = _target_window_plot_metadata()
    for target_group, target_group_label in TARGET_GROUP_LABELS.items():
        group_data = _validated_target_group_metrics(
            metrics,
            target_group,
            require_persistence=require_persistence,
        )
        y_limits = _metric_axis_limits(
            group_data["matthews_corrcoef"],
            lower_bound=-1.0,
            upper_bound=1.0,
            minimum_span=0.08,
            include_zero=True,
        )
        fig, axes = plt.subplots(
            1,
            len(SPLIT_STRATEGY_CHOICES),
            figsize=(14.5, 5.2),
            sharex=True,
            sharey=True,
            squeeze=False,
        )
        legend_handles: dict[str, object] = {}
        for column_index, split_strategy in enumerate(SPLIT_STRATEGY_CHOICES):
            ax = axes[0, column_index]
            split_data = group_data.loc[group_data["split_strategy"] == split_strategy]
            ax.axhline(
                0.0,
                color="#777777",
                linewidth=0.8,
                linestyle=":",
                label="_nolegend_",
            )
            legend_handles.update(
                _plot_model_metric_series(
                    ax,
                    split_data,
                    metric="matthews_corrcoef",
                    target_group=target_group,
                    window_positions=window_positions,
                )
            )
            _configure_target_metric_axis(
                ax,
                window_order=window_order,
                window_labels=window_labels,
                y_limits=y_limits,
                split_strategy=split_strategy,
                panel_label=chr(ord("a") + column_index),
            )
        axes[0, 0].set_ylabel("Matthews correlation coefficient")
        fig.suptitle(f"{target_group_label}: MCC", fontsize=13)
        fig.legend(
            legend_handles.values(),
            legend_handles.keys(),
            loc="lower center",
            ncol=3,
            frameon=False,
        )
        fig.tight_layout(rect=(0.0, 0.18, 1.0, 0.94))
        for suffix in ("png", "pdf"):
            path = output_dir / f"mcc_outage_{target_group}.{suffix}"
            _save_figure(fig, path)
            output_paths[f"mcc_{target_group}_{suffix}"] = path
        plt.close(fig)
    return output_paths


def save_raw_average_precision_figures(
    metrics: pd.DataFrame,
    output_dir: Path,
    *,
    require_persistence: bool = True,
) -> dict[str, Path]:
    """Plot raw AP in separate outage-start and outage-active figures."""

    output_paths: dict[str, Path] = {}
    output_dir.mkdir(parents=True, exist_ok=True)
    window_order, window_labels, window_positions = _target_window_plot_metadata()
    for target_group, target_group_label in TARGET_GROUP_LABELS.items():
        group_data = _validated_target_group_metrics(
            metrics,
            target_group,
            require_persistence=require_persistence,
        )
        reference_values = group_data.loc[
            (group_data["model_family"] == MODEL_FAMILY_LIGHTGBM)
            & group_data["model_profile"].isin(
                (MODEL_PROFILE_BASELINE, MODEL_PROFILE_PAIRED_BASELINE)
            ),
            "positive_share",
        ]
        y_limits = _metric_axis_limits(
            pd.concat(
                [group_data["raw_average_precision"], reference_values],
                ignore_index=True,
            ),
            lower_bound=0.0,
            upper_bound=1.0,
            minimum_span=0.05,
            include_zero=True,
        )
        fig, axes = plt.subplots(
            1,
            len(SPLIT_STRATEGY_CHOICES),
            figsize=(14.5, 5.4),
            sharex=True,
            sharey=True,
            squeeze=False,
        )
        legend_handles: dict[str, object] = {}
        for column_index, split_strategy in enumerate(SPLIT_STRATEGY_CHOICES):
            ax = axes[0, column_index]
            split_data = group_data.loc[group_data["split_strategy"] == split_strategy]
            legend_handles.update(
                _plot_model_metric_series(
                    ax,
                    split_data,
                    metric="raw_average_precision",
                    target_group=target_group,
                    window_positions=window_positions,
                )
            )
            for profile, (
                label,
                color,
                linestyle,
            ) in AVERAGE_PRECISION_REFERENCE_STYLES.items():
                reference = split_data.loc[
                    (split_data["model_family"] == MODEL_FAMILY_LIGHTGBM)
                    & (split_data["model_profile"] == profile)
                ].copy()
                if reference.empty:
                    raise ValueError(
                        f"Missing {profile!r} prevalence reference for "
                        f"{target_group!r}/{split_strategy!r}."
                    )
                reference["window_position"] = reference["target_window"].map(
                    window_positions
                )
                reference = reference.sort_values("window_position")
                line = ax.plot(
                    reference["window_position"],
                    reference["positive_share"],
                    label=label,
                    color=color,
                    linestyle=linestyle,
                    linewidth=1.3,
                )[0]
                legend_handles.setdefault(label, line)
            _configure_target_metric_axis(
                ax,
                window_order=window_order,
                window_labels=window_labels,
                y_limits=y_limits,
                split_strategy=split_strategy,
                panel_label=chr(ord("a") + column_index),
            )
        axes[0, 0].set_ylabel("Raw average precision")
        fig.suptitle(
            f"{target_group_label}: raw average precision",
            fontsize=13,
        )
        fig.legend(
            legend_handles.values(),
            legend_handles.keys(),
            loc="lower center",
            ncol=4,
            frameon=False,
        )
        fig.tight_layout(rect=(0.0, 0.2, 1.0, 0.94))
        for suffix in ("png", "pdf"):
            path = output_dir / f"raw_average_precision_outage_{target_group}.{suffix}"
            _save_figure(fig, path)
            output_paths[f"raw_ap_{target_group}_{suffix}"] = path
        plt.close(fig)
    return output_paths


def _paired_axis_label(row: pd.Series) -> str:
    _, window = _target_metadata(str(row["target_column"]))
    candidate = f"{row['candidate_model_family']}/{row['candidate_model_profile']}"
    return f"{row['split_strategy']} | {candidate} | {window}"


def save_paired_interval_figures(
    intervals: pd.DataFrame,
    output_dir: Path,
) -> dict[str, Path]:
    """Plot every preregistered paired metric delta and its cluster interval."""

    output_paths: dict[str, Path] = {}
    colors = {"time": "#0072B2", "resource_eic": "#D55E00"}
    for comparison_kind in sorted(intervals["comparison_kind"].unique()):
        comparison_data = intervals.loc[intervals["comparison_kind"] == comparison_kind]
        comparison_ids = list(dict.fromkeys(comparison_data["comparison_id"]))
        width = max(12.0, min(22.0, 4.0 + 0.32 * len(comparison_ids)))
        fig, axes = plt.subplots(
            len(PAIRED_INFERENCE_METRICS),
            1,
            figsize=(width, 12.0),
            sharex=True,
        )
        labels: list[str] = []
        for metric_index, metric in enumerate(PAIRED_INFERENCE_METRICS):
            ax = axes[metric_index]
            metric_data = comparison_data.loc[
                comparison_data["metric"] == metric
            ].set_index("comparison_id")
            metric_data = metric_data.loc[comparison_ids].reset_index()
            labels = [_paired_axis_label(row) for _, row in metric_data.iterrows()]
            x_values = np.arange(len(metric_data))
            for split_strategy in SPLIT_STRATEGY_CHOICES:
                mask = metric_data["split_strategy"] == split_strategy
                selected = metric_data.loc[mask]
                selected_x = x_values[mask.to_numpy()]
                lower = selected["difference"] - selected["ci_lower"]
                upper = selected["ci_upper"] - selected["difference"]
                ax.errorbar(
                    selected_x,
                    selected["difference"],
                    yerr=np.vstack((lower, upper)),
                    fmt="o",
                    markersize=4.5,
                    capsize=2.0,
                    color=colors[str(split_strategy)],
                    label=f"{split_strategy} split",
                )
            ax.axhline(0.0, color="#555555", linewidth=0.9, linestyle=":")
            ax.set_ylabel(f"Delta {metric}")
            ax.grid(True, axis="y", alpha=0.3)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            if metric_index == 0:
                ax.legend(frameon=False, ncol=2)
        axes[-1].set_xticks(np.arange(len(labels)))
        axes[-1].set_xticklabels(labels, rotation=70, ha="right", fontsize=7)
        axes[-1].set_xlabel("Strictly paired comparison cell")
        fig.suptitle(
            f"Paired metric differences: {comparison_kind.replace('_', ' ')}",
            fontsize=13,
        )
        fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.96))
        for suffix in ("png", "pdf"):
            path = output_dir / f"paired_{comparison_kind}_metric_intervals.{suffix}"
            _save_figure(fig, path)
            output_paths[f"paired_{comparison_kind}_{suffix}"] = path
        plt.close(fig)
    return output_paths


def run_model_matrix_evaluation(
    *,
    runs_root: Path,
    output_dir: Path,
    information_set: str = DEFAULT_INFORMATION_SET,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    multiplier_draws: int = DEFAULT_MULTIPLIER_DRAWS,
    random_seed: int = DEFAULT_RANDOM_SEED,
    allow_incomplete: bool = False,
    allow_historical_runtime_versions: bool = False,
    model_data_dir: Path | None = None,
) -> dict[str, Path]:
    """Run the strict comparison or an explicitly provisional partial one."""

    _validate_inference_configuration(
        confidence_level=confidence_level,
        multiplier_draws=multiplier_draws,
    )
    if allow_incomplete and allow_historical_runtime_versions:
        raise ValueError(
            "Retained historical validation cannot be combined with the "
            "provisional incomplete-matrix mode."
        )
    information_set = validate_information_set(information_set)
    output_dir.mkdir(parents=True, exist_ok=True)
    _remove_success_outputs(output_dir)
    _remove_matrix_audit_outputs(output_dir)
    if model_data_dir is None:
        model_data_batch = _validate_official_model_data_profiles(information_set)
    else:
        model_data_batch = _validate_official_model_data_profiles(
            information_set,
            model_data_dir=model_data_dir,
        )
    audit = audit_model_matrix(
        runs_root,
        model_data_batch=model_data_batch,
        information_set=information_set,
        validate_model_bundle_semantics=not allow_incomplete,
        recompute_prediction_metrics=not allow_incomplete,
        allow_historical_runtime_versions=allow_historical_runtime_versions,
    )
    _assert_model_data_batch_unchanged(model_data_batch)
    audit_csv = output_dir / "model_matrix_audit.csv"
    audit_json = output_dir / "model_matrix_audit.json"
    if allow_incomplete:
        validation_mode = "provisional_stored_metrics"
    elif allow_historical_runtime_versions:
        validation_mode = RETAINED_HISTORICAL_VALIDATION_MODE
    else:
        validation_mode = "strict"
    _atomic_write_csv(audit.rows, audit_csv)
    if not audit.is_complete and not allow_incomplete:
        _write_matrix_audit_status(
            audit,
            json_path=audit_json,
            information_set=information_set,
            validation_mode=validation_mode,
            csv_paths=(audit_csv,),
        )
        require_complete_matrix(audit)

    audit_rows = audit.rows
    provisional = allow_incomplete
    if provisional:
        audit_rows = audit_rows.loc[audit_rows["status"] == "complete"]
        if audit_rows.empty:
            raise ModelMatrixAuditError(
                "Provisional model comparison requires at least one complete "
                "validated run."
            )

    metrics = _matrix_metrics(audit_rows)
    summary = _matrix_summary(metrics)
    metrics_path = output_dir / "model_matrix_metrics.csv"
    summary_path = output_dir / "model_matrix_summary.csv"
    paths = {
        "audit_csv": audit_csv,
        "audit_json": audit_json,
        "metrics": metrics_path,
        "summary": summary_path,
    }
    if provisional:
        status_path = output_dir / "provisional_comparison_status.json"
        status = {
            "contract_version": MODEL_COMPARISON_CONTRACT_VERSION,
            "status": "provisional",
            "expected_runs": EXPECTED_MODEL_RUN_COUNT,
            "included_runs": int(len(metrics)),
            "missing_runs": int((audit.rows["status"] == "missing").sum()),
            "invalid_runs": int((audit.rows["status"] == "invalid").sum()),
            "unexpected_default_prediction_artifacts": list(
                audit.unexpected_prediction_paths
            ),
            "model_families": sorted(
                str(value) for value in metrics["model_family"].unique()
            ),
            "paired_inference_included": False,
            "run_generation_sha256_validated": True,
            "model_bundle_semantics_validated": False,
            "prediction_metrics_recomputed": False,
            "prediction_rows_loaded": False,
            "metrics_json_csv_crosschecked": True,
            "input_signature_consistency_checked": False,
            "model_data_batch_id": audit.model_data_batch_id,
            "model_data_manifest_sha256": audit.model_data_manifest_sha256,
        }
        paths["provisional_status"] = status_path
        try:
            _atomic_write_csv(metrics, metrics_path)
            _atomic_write_csv(summary, summary_path)
            _atomic_write_json(status, status_path)
            paths.update(save_raw_metric_matrix_figures(metrics, output_dir))
            paths.update(
                save_mcc_figures(
                    metrics,
                    output_dir,
                    require_persistence=False,
                )
            )
            paths.update(
                save_raw_average_precision_figures(
                    metrics,
                    output_dir,
                    require_persistence=False,
                )
            )
            _write_matrix_audit_status(
                audit,
                json_path=audit_json,
                information_set=information_set,
                validation_mode=validation_mode,
                csv_paths=(audit_csv, metrics_path, summary_path),
            )
        except Exception:
            _remove_success_outputs(output_dir)
            audit_json.unlink(missing_ok=True)
            raise
        return paths

    paired = _attach_model_data_batch_to_paired_evaluation(
        evaluate_paired_comparisons(
            runs_root,
            information_set=information_set,
            confidence_level=confidence_level,
            multiplier_draws=multiplier_draws,
            random_seed=random_seed,
            allow_historical_runtime_versions=allow_historical_runtime_versions,
        ),
        model_data_batch,
    )
    paired_audit_path = output_dir / "paired_comparison_audit.csv"
    _atomic_write_csv(paired.audit_rows, paired_audit_path)
    if not paired.is_complete:
        _remove_success_outputs(output_dir)
        _atomic_write_csv(paired.audit_rows, paired_audit_path)
        invalid_count = int((paired.audit_rows["status"] != "complete").sum())
        raise ModelMatrixAuditError(
            f"Paired comparison audit failed for {invalid_count} of "
            f"{EXPECTED_PAIRED_COMPARISON_COUNT} preregistered contrasts. See "
            "paired_comparison_audit.csv; no interval table was published."
        )

    intervals_path = output_dir / "paired_metric_intervals.csv"
    paths.update(
        {
            "paired_audit": paired_audit_path,
            "paired_intervals": intervals_path,
        }
    )
    try:
        _atomic_write_csv(metrics, metrics_path)
        _atomic_write_csv(summary, summary_path)
        _atomic_write_csv(paired.interval_rows, intervals_path)
        paths.update(save_raw_metric_matrix_figures(metrics, output_dir))
        paths.update(save_mcc_figures(metrics, output_dir))
        paths.update(save_raw_average_precision_figures(metrics, output_dir))
        paths.update(save_paired_interval_figures(paired.interval_rows, output_dir))
        _write_matrix_audit_status(
            audit,
            json_path=audit_json,
            information_set=information_set,
            validation_mode=validation_mode,
            csv_paths=(
                audit_csv,
                metrics_path,
                summary_path,
                paired_audit_path,
                intervals_path,
            ),
        )
    except Exception:
        _remove_success_outputs(output_dir)
        audit_json.unlink(missing_ok=True)
        raise
    return paths


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for strict model comparison."""

    parser = argparse.ArgumentParser(
        description=(
            "Audit the exact 150-run scientific core plus present allowlisted "
            "default sensitivities, then compare primary raw average precision, "
            "secondary raw ROC-AUC, thresholded MCC, and strict paired "
            "cluster-aware intervals."
        )
    )
    parser.add_argument(
        "--information-set",
        choices=INFORMATION_SET_CHOICES,
        default=DEFAULT_INFORMATION_SET,
    )
    parser.add_argument("--runs-root", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--model-data-dir",
        type=Path,
        default=None,
        help="Override the directory containing the four-file model-data batch.",
    )
    parser.add_argument(
        "--confidence-level", type=float, default=DEFAULT_CONFIDENCE_LEVEL
    )
    parser.add_argument(
        "--multiplier-draws", type=int, default=DEFAULT_MULTIPLIER_DRAWS
    )
    parser.add_argument("--random-seed", type=int, default=DEFAULT_RANDOM_SEED)
    parser.add_argument(
        "--allow-incomplete",
        action="store_true",
        help=(
            "Write a clearly separated provisional comparison from complete, "
            "validated runs without paired inference."
        ),
    )
    parser.add_argument(
        "--allow-historical-runtime-versions",
        action="store_true",
        help=(
            "Explicitly allow only manifest-bound Prediction v1 artifacts and "
            "model-data contract v4 bundles retained by the historical reader."
        ),
    )
    return parser.parse_args()


def main() -> None:
    """Run the complete current model comparison from the command line."""

    args = parse_args()
    information_set = validate_information_set(args.information_set)
    runs_root = args.runs_root or MODEL_OUTPUT_ROOT / information_set / "runs"
    summary_name = (
        "model_comparison_provisional" if args.allow_incomplete else "model_comparison"
    )
    output_dir = args.output_dir or aggregate_summary_output_dir(
        runs_root.parent, summary_name
    )
    paths = run_model_matrix_evaluation(
        runs_root=runs_root,
        output_dir=output_dir,
        information_set=information_set,
        confidence_level=args.confidence_level,
        multiplier_draws=args.multiplier_draws,
        random_seed=args.random_seed,
        allow_incomplete=args.allow_incomplete,
        allow_historical_runtime_versions=args.allow_historical_runtime_versions,
        model_data_dir=args.model_data_dir,
    )
    audit_status = json.loads(paths["audit_json"].read_text(encoding="utf-8"))
    if "provisional_status" in paths:
        print(
            "Provisional model comparison complete: "
            f"{audit_status['complete_runs']}/{EXPECTED_MODEL_RUN_COUNT} runs."
        )
    else:
        print(
            f"Model matrix audit complete: {EXPECTED_MODEL_RUN_COUNT}/"
            f"{EXPECTED_MODEL_RUN_COUNT}."
        )
    for label, path in paths.items():
        print(f"Wrote {label}: {path}")


if __name__ == "__main__":
    main()
