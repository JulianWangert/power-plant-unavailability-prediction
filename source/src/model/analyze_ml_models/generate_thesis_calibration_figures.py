"""Generate provenance-bound calibration figures for the thesis.

The workflow is a read-only consumer of completed model generations. It never
loads training data, republishes manifests, changes model status, or writes
inside a run directory. Derived figures and provenance are written only below
the requested summary directory.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

import matplotlib
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import average_precision_score, log_loss, precision_recall_curve

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, PercentFormatter

from model.analyze_ml_models.evaluate_model_matrix import (
    ModelRunSpec,
    load_prediction_artifact,
)
from model.artifact_contract import load_current_model_bundle
from model.data_io.contracts import (
    DEFAULT_INFORMATION_SET,
    START_TARGET_COLUMNS,
    parquet_path_for_model_profile,
)
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_FAMILY_LOGISTIC_REGRESSION,
    MODEL_PROFILE_BASELINE,
)
from model.output_paths import (
    DEFAULT_RUN_VARIANT,
    model_run_layout_from_runs_root,
)
from model.run_generation_contract import (
    InputBatchContext,
    RunGenerationContext,
    sha256_file,
    validate_run_generation,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
INFORMATION_SET = DEFAULT_INFORMATION_SET
FIGURE_CONTRACT_VERSION = 5
DEFAULT_CALIBRATION_BINS = 10
AXIS_PADDING_FRACTION = 0.08
MIN_PRECISION_RECALL_AXIS_UPPER = 0.05
MIN_PRECISION_RECALL_SCALE_RECALL = 0.01
PRECISION_RECALL_SCALE_QUANTILE = 0.99
RELIABILITY_SYMLOG_BASE = 10.0
RELIABILITY_SYMLOG_LINSCALE = 1.0
RELIABILITY_LINTHRESH_PREVALENCE_DIVISOR = 10.0
MIN_RELIABILITY_LINTHRESH = 1e-6
MAX_RELIABILITY_LINTHRESH = 1e-2
DEFAULT_RELIABILITY_LINTHRESH = 1e-4
CORE_ARTIFACT_ROLES = frozenset(
    {"model_bundle", "test_predictions", "metrics_json", "metrics_csv"}
)
CALIBRATION_ROLE = "probability_calibration_json"
THRESHOLD_ROLE = "threshold_selection_json"
PAIR_IDENTITY_COLUMNS = (
    "resource_eic",
    "timestamp",
    "resource_group_id",
    "target",
)
SPLIT_ORDER = ("time", "resource_eic")
SPLIT_LABELS = {
    "time": "Chronological split",
    "resource_eic": "Resource-disjoint split",
}
SPLIT_FILE_TOKENS = {
    "time": "chronological",
    "resource_eic": "resource_disjoint",
}
RELIABILITY_X_LABEL = "Mean predicted outage-start probability"
RELIABILITY_Y_LABEL = "Observed outage-start frequency"


@dataclass(frozen=True)
class HorizonSpec:
    """One preselected outage-start horizon shown in the figures."""

    label: str
    target_column: str
    file_token: str


@dataclass(frozen=True)
class FamilySpec:
    """Artifact and display identity for one learned model family."""

    key: str
    display_name: str
    manifest_family: str
    run_name: str
    color: str


@dataclass(frozen=True)
class OperatingPoint:
    """Positive-class performance at one fixed probability threshold."""

    threshold: float
    precision: float
    recall: float
    predicted_positive_count: int
    true_positive_count: int


@dataclass(frozen=True)
class RunCurves:
    """Small plotting payload derived from one validated final-test artifact."""

    family: FamilySpec
    raw_mean_probability: np.ndarray
    raw_observed_fraction: np.ndarray
    calibrated_mean_probability: np.ndarray
    calibrated_observed_fraction: np.ndarray
    raw_pr_recall: np.ndarray
    raw_pr_precision: np.ndarray
    selected_point: OperatingPoint
    raw_average_precision: float
    raw_binary_brier_score: float
    isotonic_binary_brier_score: float
    binary_brier_delta: float
    binary_brier_outcome: str
    raw_binary_log_loss: float
    isotonic_binary_log_loss: float
    binary_log_loss_delta: float
    binary_log_loss_outcome: str


@dataclass(frozen=True)
class ValidatedRun:
    """Manifest-bound run evidence retained until pair identity is checked."""

    family: FamilySpec
    predictions: pd.DataFrame
    provenance: dict[str, object]


@dataclass(frozen=True)
class PanelData:
    """Complete curves or an explicit gap for one split/horizon panel."""

    split_strategy: str
    horizon: HorizonSpec
    status: str
    error: str
    curves: tuple[RunCurves, ...]
    test_row_count: int | None
    positive_count: int | None
    prevalence: float | None
    test_population_sha256: str


@dataclass(frozen=True)
class FigureOutputs:
    """Paths written by one successful figure generation."""

    reliability_pdf: Path
    reliability_png: Path
    reliability_panel_pngs: tuple[Path, ...]
    precision_recall_pdf: Path
    precision_recall_png: Path
    provenance_csv: Path
    provenance_json: Path


@dataclass(frozen=True)
class ProbabilityAxisScale:
    """One readable probability-axis limit and its percentage tick locations."""

    upper: float
    ticks: tuple[float, ...]


@dataclass(frozen=True)
class ReliabilityAxisScale:
    """One complete-domain symmetric-log scale shared within a horizon."""

    linthresh: float
    ticks: tuple[float, ...]


HORIZONS = (
    HorizonSpec("0-1 h", START_TARGET_COLUMNS[0], "0_1"),
    HorizonSpec("8-16 h", START_TARGET_COLUMNS[4], "8_16"),
    HorizonSpec("96-168 h", START_TARGET_COLUMNS[8], "96_168"),
)
FAMILIES = (
    FamilySpec(
        key=MODEL_FAMILY_LIGHTGBM,
        display_name="LightGBM",
        manifest_family="analytics_lightgbm",
        run_name="lightgbm",
        color="#0072B2",
    ),
    FamilySpec(
        key=MODEL_FAMILY_LOGISTIC_REGRESSION,
        display_name="Logistic",
        manifest_family="analytics_logistic_regression",
        run_name="logistic_regression",
        color="#D55E00",
    ),
)


class CalibrationFigureError(RuntimeError):
    """Raised when a figure cannot be supported by current run evidence."""


def _load_json_object(path: Path, *, label: str) -> dict[str, object]:
    """Load one JSON object from a regular file."""

    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(f"Missing {label}: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read {label} {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label.capitalize()} must contain a JSON object: {path}")
    return value


def _artifact_paths_from_manifest(
    run_root: Path,
    manifest: Mapping[str, object],
) -> tuple[dict[str, Path], dict[str, str]]:
    """Return path and hash mappings declared by one run manifest."""

    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, Mapping):
        raise CalibrationFigureError(
            f"Run manifest has no artifact mapping: {run_root / 'run_manifest.json'}"
        )
    paths: dict[str, Path] = {}
    hashes: dict[str, str] = {}
    for role, entry in artifacts.items():
        if not isinstance(role, str) or not isinstance(entry, Mapping):
            raise CalibrationFigureError("Run-manifest artifact entries are invalid.")
        relative_path = entry.get("path")
        digest = entry.get("sha256")
        if not isinstance(relative_path, str) or not isinstance(digest, str):
            raise CalibrationFigureError(
                f"Run-manifest artifact {role!r} lacks a path or SHA-256."
            )
        paths[role] = run_root / Path(relative_path)
        hashes[role] = digest
    missing = sorted(
        CORE_ARTIFACT_ROLES.union({CALIBRATION_ROLE, THRESHOLD_ROLE}).difference(
            paths
        )
    )
    if missing:
        raise CalibrationFigureError(
            "Run manifest lacks required figure artifacts: " + ", ".join(missing)
        )
    return paths, hashes


def _manifest_context(
    manifest: Mapping[str, object],
    *,
    family: FamilySpec,
    split_strategy: str,
    target_column: str,
) -> RunGenerationContext:
    """Validate and return the expected semantic run context."""

    context = manifest.get("context")
    if not isinstance(context, Mapping):
        raise CalibrationFigureError("Run manifest has no context mapping.")
    expected_values = {
        "family": family.manifest_family,
        "profile": MODEL_PROFILE_BASELINE,
        "target": target_column,
        "split": split_strategy,
        "information_set": INFORMATION_SET,
        "run_variant": DEFAULT_RUN_VARIANT,
    }
    for field, expected in expected_values.items():
        actual = context.get(field)
        if actual != expected:
            raise CalibrationFigureError(
                f"Run-manifest context {field}={actual!r}; expected {expected!r}."
            )
    input_batch = context.get("input_batch")
    if not isinstance(input_batch, Mapping):
        raise CalibrationFigureError(
            "Thesis figures require an official manifest-bound input batch."
        )
    batch_id = input_batch.get("batch_id")
    manifest_sha256 = input_batch.get("manifest_sha256")
    if not isinstance(batch_id, str) or not isinstance(manifest_sha256, str):
        raise CalibrationFigureError("Run manifest has an invalid input-batch context.")
    return RunGenerationContext(
        family=family.manifest_family,
        profile=MODEL_PROFILE_BASELINE,
        target=target_column,
        split=split_strategy,
        information_set=INFORMATION_SET,
        run_variant=DEFAULT_RUN_VARIANT,
        input_batch=InputBatchContext(
            batch_id=batch_id,
            manifest_sha256=manifest_sha256,
        ),
    )


def _prediction_spec(
    family: FamilySpec,
    *,
    split_strategy: str,
    target_column: str,
) -> ModelRunSpec:
    """Return the matrix identity expected inside one prediction artifact."""

    return ModelRunSpec(
        model_family=family.key,
        model_profile=MODEL_PROFILE_BASELINE,
        split_strategy=split_strategy,
        target_column=target_column,
        run_name=family.run_name,
        prediction_model_type=MODEL_PROFILE_BASELINE,
    )


def _assert_threshold_match(
    value: object,
    expected: float,
    *,
    label: str,
) -> None:
    try:
        actual = float(value)
    except (TypeError, ValueError) as exc:
        raise CalibrationFigureError(f"{label} is not numeric: {value!r}.") from exc
    if not np.isfinite(actual) or not np.isclose(
        actual,
        expected,
        rtol=1e-12,
        atol=1e-12,
    ):
        raise CalibrationFigureError(
            f"{label}={actual!r} does not match prediction threshold {expected!r}."
        )


def _load_validated_run(
    runs_root: Path,
    *,
    family: FamilySpec,
    split_strategy: str,
    horizon: HorizonSpec,
    input_parquet: Path | None = None,
) -> ValidatedRun:
    """Load one current run after manifest, bundle, and analysis validation."""

    runs_root = Path(runs_root).resolve()
    layout = model_run_layout_from_runs_root(
        runs_root,
        model_family=family.key,
        model_profile=MODEL_PROFILE_BASELINE,
        target_column=horizon.target_column,
        split_strategy=split_strategy,
        run_variant=DEFAULT_RUN_VARIANT,
    )
    manifest_path = layout.manifest_path
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise FileNotFoundError(f"Missing current run manifest: {manifest_path}")
    manifest_bytes = manifest_path.read_bytes()
    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CalibrationFigureError(
            f"Cannot parse current run manifest {manifest_path}: {exc}"
        ) from exc
    if not isinstance(manifest, dict):
        raise CalibrationFigureError(
            f"Run manifest must contain a JSON object: {manifest_path}"
        )
    expected_context = _manifest_context(
        manifest,
        family=family,
        split_strategy=split_strategy,
        target_column=horizon.target_column,
    )
    artifact_paths, artifact_hashes = _artifact_paths_from_manifest(
        layout.run_dir,
        manifest,
    )
    additional_artifacts = {
        role: path
        for role, path in artifact_paths.items()
        if role not in CORE_ARTIFACT_ROLES
    }
    validated_manifest = validate_run_generation(
        layout.run_dir,
        expected_context=expected_context,
        model_bundle=artifact_paths["model_bundle"],
        test_predictions=artifact_paths["test_predictions"],
        metrics_json=artifact_paths["metrics_json"],
        metrics_csv=artifact_paths["metrics_csv"],
        additional_artifacts=additional_artifacts,
    )
    if manifest_path.read_bytes() != manifest_bytes:
        raise CalibrationFigureError(
            f"Run manifest changed while evidence was loaded: {manifest_path}"
        )
    if validated_manifest.get("run_id") != manifest.get("run_id"):
        raise CalibrationFigureError("Validated run generation changed unexpectedly.")

    model_path = artifact_paths["model_bundle"]
    if input_parquet is None:
        input_parquet = parquet_path_for_model_profile(
            INFORMATION_SET,
            MODEL_PROFILE_BASELINE,
        )
    try:
        bundle = load_current_model_bundle(
            model_path,
            expected_model_family=family.manifest_family,
            expected_input_parquet=input_parquet,
            expected_target_column=horizon.target_column,
            expected_split_strategy=split_strategy,
            expected_information_set=INFORMATION_SET,
            expected_model_profile=MODEL_PROFILE_BASELINE,
            require_full_run=True,
            expected_training_sampling_strategy=None,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        raise CalibrationFigureError(
            f"Cannot validate manifest-bound model bundle {model_path}: {exc}"
        ) from exc
    calibrator = bundle.get("probability_calibrator")
    if calibrator is None or getattr(calibrator, "method", None) != "isotonic":
        raise CalibrationFigureError(
            f"Model bundle does not contain the expected isotonic calibrator: {model_path}"
        )

    spec = _prediction_spec(
        family,
        split_strategy=split_strategy,
        target_column=horizon.target_column,
    )
    predictions = load_prediction_artifact(
        artifact_paths["test_predictions"],
        spec=spec,
        information_set=INFORMATION_SET,
        retained_v1_manifest_sha256=artifact_hashes["test_predictions"],
    )
    selected_threshold = float(predictions.attrs["decision_threshold"])
    calibration = _load_json_object(
        artifact_paths[CALIBRATION_ROLE],
        label="probability-calibration artifact",
    )
    threshold = _load_json_object(
        artifact_paths[THRESHOLD_ROLE],
        label="threshold-selection artifact",
    )
    if calibration.get("applied") is not True or calibration.get("method") != (
        "isotonic"
    ):
        raise CalibrationFigureError(
            "Primary probability calibration must be applied isotonic calibration: "
            f"{artifact_paths[CALIBRATION_ROLE]}"
        )
    _assert_threshold_match(
        calibration.get("decision_threshold"),
        selected_threshold,
        label="Calibration decision threshold",
    )
    _assert_threshold_match(
        threshold.get("decision_threshold"),
        selected_threshold,
        label="Selected decision threshold",
    )

    context = validated_manifest["context"]
    if not isinstance(context, Mapping):
        raise CalibrationFigureError(
            f"Run manifest has no valid context: {manifest_path}"
        )
    input_batch = context["input_batch"]
    if not isinstance(input_batch, Mapping):
        raise CalibrationFigureError(
            f"Run manifest has no valid input batch: {manifest_path}"
        )
    bundle_contract = bundle.get("bundle_contract")
    data_contract = bundle.get("data_contract")
    if not isinstance(bundle_contract, Mapping):
        raise CalibrationFigureError(
            f"Model bundle has no valid bundle contract: {model_path}"
        )
    if not isinstance(data_contract, Mapping):
        raise CalibrationFigureError(
            f"Model bundle has no valid data contract: {model_path}"
        )
    provenance = {
        "model_family": family.key,
        "model_label": family.display_name,
        "model_profile": MODEL_PROFILE_BASELINE,
        "split_strategy": split_strategy,
        "horizon": horizon.label,
        "target_column": horizon.target_column,
        "run_variant": DEFAULT_RUN_VARIANT,
        "artifact_status": "complete",
        "pair_status": "pending",
        "error": "",
        "run_generation_id": str(validated_manifest["run_id"]),
        "run_manifest_path": str(manifest_path.resolve()),
        "run_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "input_batch_id": str(input_batch["batch_id"]),
        "input_batch_manifest_sha256": str(input_batch["manifest_sha256"]),
        "model_bundle_path": str(model_path.resolve()),
        "model_bundle_sha256": artifact_hashes["model_bundle"],
        "test_predictions_path": str(
            artifact_paths["test_predictions"].resolve()
        ),
        "test_predictions_sha256": artifact_hashes["test_predictions"],
        "probability_calibration_path": str(
            artifact_paths[CALIBRATION_ROLE].resolve()
        ),
        "probability_calibration_sha256": artifact_hashes[CALIBRATION_ROLE],
        "threshold_selection_path": str(
            artifact_paths[THRESHOLD_ROLE].resolve()
        ),
        "threshold_selection_sha256": artifact_hashes[THRESHOLD_ROLE],
        "bound_artifact_hashes_json": json.dumps(
            artifact_hashes,
            sort_keys=True,
            separators=(",", ":"),
        ),
        "serialized_runtime_versions_json": json.dumps(
            bundle_contract.get("runtime_versions", {}),
            sort_keys=True,
            separators=(",", ":"),
        ),
        "decision_threshold": selected_threshold,
        "input_signature": str(data_contract["input_signature"]),
        "test_row_count": int(len(predictions)),
        "positive_count": int(predictions["target"].sum()),
        "prevalence": float(predictions["target"].mean()),
        "test_population_sha256": "",
        "pr_curve_score": None,
        "raw_average_precision": None,
        "operating_point_score": None,
        "operating_point_source": None,
        "selected_test_precision": None,
        "selected_test_recall": None,
        "raw_binary_brier_score": None,
        "isotonic_binary_brier_score": None,
        "binary_brier_delta": None,
        "binary_brier_outcome": None,
        "raw_binary_log_loss": None,
        "isotonic_binary_log_loss": None,
        "binary_log_loss_delta": None,
        "binary_log_loss_outcome": None,
    }
    return ValidatedRun(
        family=family,
        predictions=predictions,
        provenance=provenance,
    )


def _test_population_sha256(frame: pd.DataFrame) -> str:
    """Hash ordered test keys, groups, and targets."""

    row_hashes = pd.util.hash_pandas_object(
        frame.loc[:, PAIR_IDENTITY_COLUMNS],
        index=False,
        categorize=True,
    ).to_numpy(dtype=np.uint64)
    return hashlib.sha256(row_hashes.tobytes()).hexdigest()


def _assert_identical_test_population(
    left: pd.DataFrame,
    right: pd.DataFrame,
) -> str:
    """Require exact ordered test keys, groups, and targets for a model pair."""

    left_identity = left.loc[:, PAIR_IDENTITY_COLUMNS]
    right_identity = right.loc[:, PAIR_IDENTITY_COLUMNS]
    if not left_identity.equals(right_identity):
        if len(left_identity) != len(right_identity):
            detail = f"row counts differ ({len(left_identity)} vs {len(right_identity)})"
        else:
            unequal = np.flatnonzero(
                ~left_identity.eq(right_identity).all(axis=1).to_numpy()
            )
            first = int(unequal[0]) if len(unequal) else -1
            detail = f"first ordered key/target mismatch at row {first}"
        raise CalibrationFigureError(
            "LightGBM and Logistic final-test populations are not identical: "
            + detail
            + "."
        )
    return _test_population_sha256(left)


def _binary_operating_point(
    target: np.ndarray,
    probability: np.ndarray,
    *,
    threshold: float,
) -> OperatingPoint:
    """Return positive-class precision and recall at one threshold."""

    if not np.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must be finite and lie in [0, 1].")
    prediction = probability >= threshold
    positive = target == 1
    true_positive = int(np.count_nonzero(prediction & positive))
    predicted_positive = int(np.count_nonzero(prediction))
    actual_positive = int(np.count_nonzero(positive))
    precision = (
        float(true_positive / predicted_positive)
        if predicted_positive > 0
        else 0.0
    )
    recall = float(true_positive / actual_positive) if actual_positive > 0 else 0.0
    return OperatingPoint(
        threshold=float(threshold),
        precision=precision,
        recall=recall,
        predicted_positive_count=predicted_positive,
        true_positive_count=true_positive,
    )


def _reliability_points(
    target: np.ndarray,
    probability: np.ndarray,
    *,
    bins: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Return equal-frequency reliability points in plotting order."""

    if bins < 2:
        raise ValueError("calibration bins must be at least 2.")
    observed, predicted = calibration_curve(
        target,
        probability,
        n_bins=bins,
        strategy="quantile",
    )
    if not len(observed) or len(observed) != len(predicted):
        raise CalibrationFigureError("Calibration curve produced no usable bins.")
    return (
        np.asarray(predicted, dtype=float),
        np.asarray(observed, dtype=float),
    )


def _binary_probability_scores(
    target: np.ndarray,
    probability: np.ndarray,
) -> tuple[float, float]:
    """Return positive-class binary Brier score and natural-log loss."""

    target_array = np.asarray(target, dtype=np.int8)
    probability_array = np.asarray(probability, dtype=float)
    if target_array.ndim != 1 or probability_array.ndim != 1:
        raise ValueError("Binary probability scores require one-dimensional arrays.")
    if len(target_array) != len(probability_array) or len(target_array) == 0:
        raise ValueError("Target and probability arrays must be non-empty and aligned.")
    if not np.isin(target_array, (0, 1)).all():
        raise ValueError("Binary probability scores require targets in {0, 1}.")
    if not np.isfinite(probability_array).all() or not (
        (probability_array >= 0.0) & (probability_array <= 1.0)
    ).all():
        raise ValueError("Binary probabilities must be finite and lie in [0, 1].")
    brier = float(np.mean(np.square(probability_array - target_array)))
    probabilities = np.column_stack(
        (1.0 - probability_array, probability_array)
    )
    binary_log_loss = float(log_loss(target_array, probabilities, labels=[0, 1]))
    return brier, binary_log_loss


def _score_outcome(raw: float, isotonic: float, *, atol: float = 1e-12) -> str:
    """Classify lower-is-better isotonic score change against the raw score."""

    delta = isotonic - raw
    if delta < -atol:
        return "improved"
    if delta > atol:
        return "worsened"
    return "unchanged"


def _run_curves(run: ValidatedRun, *, calibration_bins: int) -> RunCurves:
    """Reduce one validated prediction table to plot points and metrics."""

    target = run.predictions["target"].to_numpy(dtype=np.int8)
    raw = run.predictions["raw_probability"].to_numpy(dtype=float)
    calibrated = run.predictions["calibrated_probability"].to_numpy(dtype=float)
    raw_predicted, raw_observed = _reliability_points(
        target,
        raw,
        bins=calibration_bins,
    )
    calibrated_predicted, calibrated_observed = _reliability_points(
        target,
        calibrated,
        bins=calibration_bins,
    )
    precision, recall, _ = precision_recall_curve(target, raw)
    selected_point = _binary_operating_point(
        target,
        calibrated,
        threshold=float(run.predictions.attrs["decision_threshold"]),
    )
    raw_brier, raw_log_loss = _binary_probability_scores(target, raw)
    isotonic_brier, isotonic_log_loss = _binary_probability_scores(
        target,
        calibrated,
    )
    return RunCurves(
        family=run.family,
        raw_mean_probability=raw_predicted,
        raw_observed_fraction=raw_observed,
        calibrated_mean_probability=calibrated_predicted,
        calibrated_observed_fraction=calibrated_observed,
        raw_pr_recall=np.asarray(recall, dtype=float),
        raw_pr_precision=np.asarray(precision, dtype=float),
        selected_point=selected_point,
        raw_average_precision=float(average_precision_score(target, raw)),
        raw_binary_brier_score=raw_brier,
        isotonic_binary_brier_score=isotonic_brier,
        binary_brier_delta=isotonic_brier - raw_brier,
        binary_brier_outcome=_score_outcome(raw_brier, isotonic_brier),
        raw_binary_log_loss=raw_log_loss,
        isotonic_binary_log_loss=isotonic_log_loss,
        binary_log_loss_delta=isotonic_log_loss - raw_log_loss,
        binary_log_loss_outcome=_score_outcome(raw_log_loss, isotonic_log_loss),
    )


def _gap_provenance(
    *,
    family: FamilySpec,
    split_strategy: str,
    horizon: HorizonSpec,
    error: str,
) -> dict[str, object]:
    """Return an explicit provenance row for an unavailable run."""

    return {
        "model_family": family.key,
        "model_label": family.display_name,
        "model_profile": MODEL_PROFILE_BASELINE,
        "split_strategy": split_strategy,
        "horizon": horizon.label,
        "target_column": horizon.target_column,
        "run_variant": DEFAULT_RUN_VARIANT,
        "artifact_status": "gap",
        "pair_status": "gap",
        "error": error,
    }


def collect_figure_data(
    runs_root: Path,
    *,
    allow_incomplete: bool,
    calibration_bins: int,
    input_parquet: Path | None = None,
) -> tuple[tuple[PanelData, ...], list[dict[str, object]]]:
    """Validate all preselected pairs and return compact plotting payloads."""

    panels: list[PanelData] = []
    provenance_rows: list[dict[str, object]] = []
    for split_strategy in SPLIT_ORDER:
        for horizon in HORIZONS:
            loaded: dict[str, ValidatedRun] = {}
            errors: dict[str, str] = {}
            for family in FAMILIES:
                try:
                    loaded[family.key] = _load_validated_run(
                        runs_root,
                        family=family,
                        split_strategy=split_strategy,
                        horizon=horizon,
                        input_parquet=input_parquet,
                    )
                except Exception as exc:
                    contextual = (
                        f"{family.display_name}, {SPLIT_LABELS[split_strategy]}, "
                        f"{horizon.label}: {type(exc).__name__}: {exc}"
                    )
                    if not allow_incomplete:
                        raise CalibrationFigureError(contextual) from exc
                    errors[family.key] = contextual

            pair_error = ""
            population_digest = ""
            if len(loaded) == len(FAMILIES):
                try:
                    population_digest = _assert_identical_test_population(
                        loaded[MODEL_FAMILY_LIGHTGBM].predictions,
                        loaded[MODEL_FAMILY_LOGISTIC_REGRESSION].predictions,
                    )
                except Exception as exc:
                    contextual = (
                        f"{SPLIT_LABELS[split_strategy]}, {horizon.label}: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    if not allow_incomplete:
                        raise CalibrationFigureError(contextual) from exc
                    pair_error = contextual
            else:
                missing_labels = [
                    family.display_name
                    for family in FAMILIES
                    if family.key not in loaded
                ]
                pair_error = "Missing or invalid pair member: " + ", ".join(
                    missing_labels
                )

            panel_complete = not errors and not pair_error
            curves: tuple[RunCurves, ...] = ()
            row_count: int | None = None
            positive_count: int | None = None
            prevalence: float | None = None
            if panel_complete:
                curves = tuple(
                    _run_curves(loaded[family.key], calibration_bins=calibration_bins)
                    for family in FAMILIES
                )
                reference = loaded[MODEL_FAMILY_LIGHTGBM].predictions
                row_count = int(len(reference))
                positive_count = int(reference["target"].sum())
                prevalence = float(reference["target"].mean())

            panel_error = pair_error or "; ".join(errors.values())
            for family in FAMILIES:
                if family.key not in loaded:
                    provenance_rows.append(
                        _gap_provenance(
                            family=family,
                            split_strategy=split_strategy,
                            horizon=horizon,
                            error=errors.get(family.key, panel_error),
                        )
                    )
                    continue
                row = dict(loaded[family.key].provenance)
                row["pair_status"] = "complete" if panel_complete else "gap"
                row["error"] = "" if panel_complete else panel_error
                row["test_population_sha256"] = population_digest
                if panel_complete:
                    curve = next(
                        value for value in curves if value.family.key == family.key
                    )
                    row.update(
                        {
                            "pr_curve_score": "raw_probability",
                            "raw_average_precision": curve.raw_average_precision,
                            "operating_point_score": "calibrated_probability",
                            "operating_point_source": (
                                "held_out_selected_threshold"
                            ),
                            "selected_test_precision": curve.selected_point.precision,
                            "selected_test_recall": curve.selected_point.recall,
                            "raw_binary_brier_score": (
                                curve.raw_binary_brier_score
                            ),
                            "isotonic_binary_brier_score": (
                                curve.isotonic_binary_brier_score
                            ),
                            "binary_brier_delta": curve.binary_brier_delta,
                            "binary_brier_outcome": curve.binary_brier_outcome,
                            "raw_binary_log_loss": curve.raw_binary_log_loss,
                            "isotonic_binary_log_loss": (
                                curve.isotonic_binary_log_loss
                            ),
                            "binary_log_loss_delta": curve.binary_log_loss_delta,
                            "binary_log_loss_outcome": (
                                curve.binary_log_loss_outcome
                            ),
                        }
                    )
                provenance_rows.append(row)

            panels.append(
                PanelData(
                    split_strategy=split_strategy,
                    horizon=horizon,
                    status="complete" if panel_complete else "gap",
                    error=panel_error,
                    curves=curves,
                    test_row_count=row_count,
                    positive_count=positive_count,
                    prevalence=prevalence,
                    test_population_sha256=population_digest,
                )
            )
            del loaded
    return tuple(panels), provenance_rows


def _panel_map(panels: Sequence[PanelData]) -> dict[tuple[str, str], PanelData]:
    """Index panels by split strategy and target column."""

    return {
        (panel.split_strategy, panel.horizon.target_column): panel
        for panel in panels
    }


def _mark_gap(ax: plt.Axes) -> None:
    """Render a visibly unavailable panel without embedding long error text."""

    ax.set_facecolor("#F2F2F2")
    ax.text(
        0.5,
        0.5,
        "Unavailable\n(see provenance)",
        transform=ax.transAxes,
        ha="center",
        va="center",
        fontsize=9,
        color="#555555",
    )


def _annotate_panel_summary(ax: plt.Axes, panel: PanelData, *, include_ap: bool) -> None:
    """Add compact sample and metric context to one complete panel."""

    if panel.test_row_count is None or panel.prevalence is None:
        raise CalibrationFigureError(
            "A complete calibration panel is missing sample metadata."
        )
    lines = [
        f"n = {panel.test_row_count:,}",
        f"prevalence = {panel.prevalence:.3%}",
    ]
    if include_ap:
        for curve in panel.curves:
            lines.append(
                f"raw AP {curve.family.display_name} = "
                f"{curve.raw_average_precision:.3f}"
            )
    vertical_position = 0.97 if include_ap else 0.03
    vertical_alignment = "top" if include_ap else "bottom"
    ax.text(
        0.98,
        vertical_position,
        "\n".join(lines),
        transform=ax.transAxes,
        ha="right",
        va=vertical_alignment,
        fontsize=7.2,
        bbox={
            "boxstyle": "round,pad=0.25",
            "facecolor": "white",
            "edgecolor": "#CCCCCC",
            "alpha": 0.9,
        },
    )


def _nice_probability_axis_scale(
    values: Sequence[float] | np.ndarray,
    *,
    minimum_upper: float,
) -> ProbabilityAxisScale:
    """Return a padded, rounded probability scale with four to five intervals."""

    array = np.asarray(values, dtype=float)
    finite = array[np.isfinite(array)]
    if len(finite) and ((finite < 0.0) | (finite > 1.0)).any():
        raise ValueError("Probability-axis values must lie in [0, 1].")
    maximum = float(finite.max()) if len(finite) else 0.0
    padded = min(
        1.0,
        max(minimum_upper, maximum * (1.0 + AXIS_PADDING_FRACTION)),
    )
    rough_step = padded / 4.0
    exponent = float(np.floor(np.log10(rough_step)))
    magnitude = 10.0**exponent
    normalized = rough_step / magnitude
    nice_fraction = next(
        candidate
        for candidate in (1.0, 2.0, 2.5, 5.0, 10.0)
        if normalized <= candidate
    )
    step = nice_fraction * magnitude
    upper = min(1.0, float(np.ceil(padded / step) * step))
    tick_count = int(np.floor(upper / step + 1e-10))
    ticks = tuple(float(index * step) for index in range(tick_count + 1))
    if not np.isclose(ticks[-1], upper):
        ticks = (*ticks, upper)
    return ProbabilityAxisScale(upper=upper, ticks=ticks)


def _percent_decimals(ticks: Sequence[float]) -> int:
    """Return enough decimal places to distinguish adjacent percentage ticks."""

    if len(ticks) < 2:
        return 0
    percent_step = min(np.diff(np.asarray(ticks, dtype=float))) * 100.0
    for decimals in range(4):
        scaled = percent_step * (10.0**decimals)
        if np.isclose(scaled, round(scaled), rtol=0.0, atol=1e-9):
            return decimals
    return 4


def _format_probability_axes(
    ax: plt.Axes,
    *,
    x_scale: ProbabilityAxisScale,
    y_scale: ProbabilityAxisScale,
) -> None:
    """Apply explicit probability limits and percentage ticks to one panel."""

    ax.set_xlim(0.0, x_scale.upper)
    ax.set_ylim(0.0, y_scale.upper)
    ax.set_xticks(x_scale.ticks)
    ax.set_yticks(y_scale.ticks)
    ax.xaxis.set_major_formatter(
        PercentFormatter(
            xmax=1.0,
            decimals=_percent_decimals(x_scale.ticks),
        )
    )
    ax.yaxis.set_major_formatter(
        PercentFormatter(
            xmax=1.0,
            decimals=_percent_decimals(y_scale.ticks),
        )
    )
    ax.grid(True, color="#D9D9D9", linewidth=0.55, alpha=0.8)
    ax.tick_params(labelsize=8)


def _probability_percent_label(value: float, _position: float) -> str:
    """Format probability ticks without hiding rare-event decades."""

    if np.isclose(value, 0.0):
        return "0%"
    percent = value * 100.0
    decimals = 0 if percent >= 1.0 else max(
        1,
        int(np.ceil(-np.log10(percent))),
    )
    return f"{percent:.{decimals}f}%"


def _reliability_axis_scales(
    panels: Sequence[PanelData],
) -> dict[str, ReliabilityAxisScale]:
    """Return one complete-domain symlog scale shared by split per horizon."""

    scales: dict[str, ReliabilityAxisScale] = {}
    for horizon in HORIZONS:
        prevalences = [
            float(panel.prevalence)
            for panel in panels
            if panel.horizon.target_column == horizon.target_column
            and panel.status == "complete"
            and panel.prevalence is not None
            and panel.prevalence > 0.0
        ]
        if prevalences:
            reference = (
                min(prevalences) / RELIABILITY_LINTHRESH_PREVALENCE_DIVISOR
            )
            linthresh = float(
                np.clip(
                    10.0 ** np.floor(np.log10(reference)),
                    MIN_RELIABILITY_LINTHRESH,
                    MAX_RELIABILITY_LINTHRESH,
                )
            )
        else:
            linthresh = DEFAULT_RELIABILITY_LINTHRESH
        first_exponent = int(round(np.log10(linthresh)))
        ticks = (0.0,) + tuple(
            float(10.0**exponent)
            for exponent in range(first_exponent, 1)
        )
        scales[horizon.target_column] = ReliabilityAxisScale(
            linthresh=linthresh,
            ticks=ticks,
        )
    return scales


def _format_reliability_axes(
    ax: plt.Axes,
    *,
    scale: ReliabilityAxisScale,
) -> None:
    """Apply one complete-domain symmetric-log probability transform."""

    transform_kwargs = {
        "base": RELIABILITY_SYMLOG_BASE,
        "linthresh": scale.linthresh,
        "linscale": RELIABILITY_SYMLOG_LINSCALE,
    }
    ax.set_xscale("symlog", **transform_kwargs)
    ax.set_yscale("symlog", **transform_kwargs)
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.set_xticks(scale.ticks)
    ax.set_yticks(scale.ticks)
    ax.xaxis.set_major_formatter(FuncFormatter(_probability_percent_label))
    ax.yaxis.set_major_formatter(FuncFormatter(_probability_percent_label))
    ax.grid(True, color="#D9D9D9", linewidth=0.55, alpha=0.8)
    ax.tick_params(labelsize=8)


def _validate_reliability_points(panels: Sequence[PanelData]) -> None:
    """Fail closed rather than hide out-of-domain reliability evidence."""

    for panel in panels:
        if panel.status != "complete":
            continue
        for curve in panel.curves:
            for values in (
                curve.raw_mean_probability,
                curve.raw_observed_fraction,
                curve.calibrated_mean_probability,
                curve.calibrated_observed_fraction,
            ):
                array = np.asarray(values, dtype=float)
                if not np.isfinite(array).all() or (
                    (array < 0.0) | (array > 1.0)
                ).any():
                    raise CalibrationFigureError(
                        "Reliability points must be finite and lie in the "
                        "complete [0, 1] probability domain."
                    )


def _reliability_caption(calibration_bins: int) -> str:
    """Return the recommended caption matching the rendered axis contract."""

    return (
        f"Reliability in {calibration_bins} equal-frequency bins for raw and "
        "isotonic probabilities at 0-1, 8-16 and 96-168 hours. Axes use a "
        "symmetric-log probability transform that preserves zero and shows the "
        "complete 0-100% domain. Within each horizon, both splits share "
        "identical x/y transforms and limits; the prevalence-derived linear-core "
        "threshold is recorded in provenance. The dotted diagonal denotes "
        "perfect calibration."
    )


def _precision_recall_y_scales(
    panels: Sequence[PanelData],
) -> dict[str, ProbabilityAxisScale]:
    """Return a robust PR precision scale shared by both splits per horizon."""

    scales: dict[str, ProbabilityAxisScale] = {}
    for horizon in HORIZONS:
        values: list[float] = []
        for panel in panels:
            if (
                panel.horizon.target_column != horizon.target_column
                or panel.status != "complete"
            ):
                continue
            if panel.prevalence is not None:
                values.append(panel.prevalence)
            for curve in panel.curves:
                supported = curve.raw_pr_recall >= MIN_PRECISION_RECALL_SCALE_RECALL
                supported_precision = curve.raw_pr_precision[supported]
                if len(supported_precision):
                    values.append(
                        float(
                            np.quantile(
                                supported_precision,
                                PRECISION_RECALL_SCALE_QUANTILE,
                            )
                        )
                    )
                values.append(curve.selected_point.precision)
        scales[horizon.target_column] = _nice_probability_axis_scale(
            values,
            minimum_upper=MIN_PRECISION_RECALL_AXIS_UPPER,
        )
    return scales


def _draw_reliability_panel(
    ax: plt.Axes,
    panel: PanelData,
    *,
    scale: ReliabilityAxisScale,
) -> None:
    """Draw one raw-versus-isotonic reliability panel."""

    ax.plot(
        [0.0, 1.0],
        [0.0, 1.0],
        color="#666666",
        linestyle=":",
        linewidth=1.1,
        zorder=1,
    )
    if panel.status == "complete":
        for curve in panel.curves:
            ax.plot(
                curve.raw_mean_probability,
                curve.raw_observed_fraction,
                color=curve.family.color,
                linestyle="--",
                linewidth=1.25,
                marker="o",
                markersize=3.8,
                markerfacecolor="white",
                markeredgewidth=0.8,
                clip_on=False,
                zorder=2,
            )
            ax.plot(
                curve.calibrated_mean_probability,
                curve.calibrated_observed_fraction,
                color=curve.family.color,
                linestyle="-",
                linewidth=1.55,
                marker="s",
                markersize=3.8,
                markeredgewidth=0.5,
                clip_on=False,
                zorder=3,
            )
        _annotate_panel_summary(ax, panel, include_ap=False)
    else:
        _mark_gap(ax)
    _format_reliability_axes(ax, scale=scale)


def _reliability_panel_figure(
    panel: PanelData,
    *,
    scale: ReliabilityAxisScale,
) -> plt.Figure:
    """Return one self-contained reliability panel with explicit axis labels."""

    fig, ax = plt.subplots(figsize=(6.0, 4.5))
    _draw_reliability_panel(ax, panel, scale=scale)
    ax.set_title(panel.horizon.label, fontsize=10.5, fontweight="semibold")
    ax.set_xlabel(RELIABILITY_X_LABEL, fontsize=9.5, labelpad=7)
    ax.set_ylabel(RELIABILITY_Y_LABEL, fontsize=9.5, labelpad=7)
    fig.subplots_adjust(left=0.22, right=0.98, top=0.90, bottom=0.20)
    return fig


def _reliability_figure(panels: Sequence[PanelData]) -> plt.Figure:
    """Return the six-panel raw-versus-isotonic reliability figure."""

    _validate_reliability_points(panels)
    lookup = _panel_map(panels)
    scales = _reliability_axis_scales(panels)
    fig, axes = plt.subplots(
        2,
        3,
        figsize=(11.7, 7.4),
        sharex="col",
        sharey="col",
    )
    for row, split_strategy in enumerate(SPLIT_ORDER):
        for column, horizon in enumerate(HORIZONS):
            ax = axes[row, column]
            panel = lookup[(split_strategy, horizon.target_column)]
            _draw_reliability_panel(
                ax,
                panel,
                scale=scales[horizon.target_column],
            )
            if row == 0:
                ax.set_title(horizon.label, fontsize=10.5, fontweight="semibold")
            if column == 0:
                ax.annotate(
                    SPLIT_LABELS[split_strategy],
                    xy=(-0.23, 0.5),
                    xycoords="axes fraction",
                    rotation=90,
                    ha="center",
                    va="center",
                    fontsize=9.5,
                    fontweight="semibold",
                )

    handles: list[Line2D] = [
        Line2D([0], [0], color="#666666", linestyle=":", label="Ideal"),
    ]
    for family in FAMILIES:
        handles.extend(
            [
                Line2D(
                    [0],
                    [0],
                    color=family.color,
                    linestyle="--",
                    marker="o",
                    markerfacecolor="white",
                    label=f"{family.display_name}, raw",
                ),
                Line2D(
                    [0],
                    [0],
                    color=family.color,
                    linestyle="-",
                    marker="s",
                    label=f"{family.display_name}, isotonic",
                ),
            ]
        )
    fig.supxlabel(RELIABILITY_X_LABEL, fontsize=10.5, y=0.12)
    fig.supylabel(RELIABILITY_Y_LABEL, fontsize=10.5, x=0.025)
    fig.text(
        0.53,
        0.075,
        (
            "Symmetric-log axes preserve zero and show every bin over 0-100%; "
            "both splits share identical x/y transforms within each horizon. "
            "Linear-core thresholds are prevalence-derived and recorded in provenance."
        ),
        ha="center",
        va="center",
        fontsize=7.7,
        color="#444444",
    )
    fig.legend(
        handles=handles,
        loc="lower center",
        bbox_to_anchor=(0.53, 0.018),
        ncol=5,
        frameon=False,
        fontsize=8.5,
    )
    fig.subplots_adjust(
        left=0.15,
        right=0.985,
        top=0.94,
        bottom=0.20,
        wspace=0.18,
        hspace=0.18,
    )
    return fig


def _precision_recall_figure(panels: Sequence[PanelData]) -> plt.Figure:
    """Return raw-score PR curves with calibrated held-out operating points."""

    lookup = _panel_map(panels)
    y_scales = _precision_recall_y_scales(panels)
    recall_scale = ProbabilityAxisScale(
        upper=1.0,
        ticks=tuple(np.linspace(0.0, 1.0, 6)),
    )
    fig, axes = plt.subplots(
        2,
        3,
        figsize=(11.7, 7.4),
        sharex=True,
        sharey="col",
    )
    for row, split_strategy in enumerate(SPLIT_ORDER):
        for column, horizon in enumerate(HORIZONS):
            ax = axes[row, column]
            panel = lookup[(split_strategy, horizon.target_column)]
            y_scale = y_scales[horizon.target_column]
            if panel.status == "complete":
                if panel.prevalence is None:
                    raise CalibrationFigureError(
                        "A complete precision-recall panel is missing prevalence."
                    )
                ax.axhline(
                    panel.prevalence,
                    color="#666666",
                    linestyle=":",
                    linewidth=1.1,
                    zorder=1,
                )
                for curve in panel.curves:
                    ax.plot(
                        curve.raw_pr_recall,
                        curve.raw_pr_precision,
                        color=curve.family.color,
                        linewidth=1.55,
                        zorder=2,
                    )
                    ax.scatter(
                        [curve.selected_point.recall],
                        [curve.selected_point.precision],
                        color=curve.family.color,
                        marker="o",
                        s=34,
                        edgecolor="white",
                        linewidth=0.55,
                        zorder=4,
                    )
                _annotate_panel_summary(ax, panel, include_ap=True)
            else:
                _mark_gap(ax)
            _format_probability_axes(
                ax,
                x_scale=recall_scale,
                y_scale=y_scale,
            )
            if row == 0:
                ax.set_title(horizon.label, fontsize=10.5, fontweight="semibold")
            if column == 0:
                ax.annotate(
                    SPLIT_LABELS[split_strategy],
                    xy=(-0.23, 0.5),
                    xycoords="axes fraction",
                    rotation=90,
                    ha="center",
                    va="center",
                    fontsize=9.5,
                    fontweight="semibold",
                )

    handles = [
        Line2D([0], [0], color=FAMILIES[0].color, label="LightGBM, raw-score PR"),
        Line2D([0], [0], color=FAMILIES[1].color, label="Logistic, raw-score PR"),
        Line2D(
            [0],
            [0],
            color="#666666",
            linestyle=":",
            label="Prevalence",
        ),
        Line2D(
            [0],
            [0],
            color="#222222",
            marker="o",
            linestyle="none",
            label="Calibrated held-out selected-threshold test point",
        ),
    ]
    fig.supxlabel("Positive-class recall", fontsize=10.5, y=0.12)
    fig.supylabel("Positive-class precision", fontsize=10.5, x=0.025)
    fig.text(
        0.53,
        0.075,
        (
            "Curves and AP use raw scores; circles use calibrated probabilities "
            "at the held-out selected threshold. Precision zoom is shared by split "
            "within horizon (99th percentile at recall >= 1%, plus operating points)."
        ),
        ha="center",
        va="center",
        fontsize=7.7,
        color="#444444",
    )
    fig.legend(
        handles=handles,
        loc="lower center",
        bbox_to_anchor=(0.53, 0.018),
        ncol=4,
        frameon=False,
        fontsize=8.3,
    )
    fig.subplots_adjust(
        left=0.15,
        right=0.985,
        top=0.94,
        bottom=0.20,
        wspace=0.18,
        hspace=0.18,
    )
    return fig


def _temporary_sibling(path: Path) -> Path:
    return path.with_name(f".{path.name}.{uuid4().hex}.tmp")


def _atomic_save_figure(fig: plt.Figure, path: Path, *, dpi: int = 300) -> None:
    """Save one figure through a same-directory atomic replacement."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = _temporary_sibling(path)
    output_format = path.suffix.removeprefix(".").lower()
    if output_format not in {"pdf", "png"}:
        raise ValueError(f"Unsupported figure format: {path.suffix}")
    metadata: dict[str, object]
    if output_format == "pdf":
        metadata = {
            "Creator": "generate_thesis_calibration_figures",
            "CreationDate": None,
            "ModDate": None,
        }
    else:
        metadata = {"Software": "generate_thesis_calibration_figures"}
    try:
        fig.savefig(
            temporary,
            format=output_format,
            dpi=dpi,
            metadata=metadata,
            facecolor="white",
        )
        if not temporary.is_file() or temporary.stat().st_size <= 0:
            raise RuntimeError(f"Figure was not written completely: {temporary}")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    """Write one CSV through a same-directory atomic replacement."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = _temporary_sibling(path)
    try:
        frame.to_csv(temporary, index=False, lineterminator="\n")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _atomic_write_json(value: Mapping[str, object], path: Path) -> None:
    """Write one stable JSON object through an atomic replacement."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = _temporary_sibling(path)
    try:
        temporary.write_text(
            json.dumps(
                value,
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def generate_thesis_calibration_figures(
    *,
    runs_root: Path,
    output_dir: Path,
    input_parquet: Path | None = None,
    allow_incomplete: bool = False,
    calibration_bins: int = DEFAULT_CALIBRATION_BINS,
) -> FigureOutputs:
    """Generate figures and hash-rich provenance from current run generations."""

    resolved_input_parquet = (
        Path(input_parquet)
        if input_parquet is not None
        else parquet_path_for_model_profile(
            INFORMATION_SET,
            MODEL_PROFILE_BASELINE,
        )
    )
    panels, provenance_rows = collect_figure_data(
        Path(runs_root),
        allow_incomplete=allow_incomplete,
        calibration_bins=calibration_bins,
        input_parquet=resolved_input_parquet,
    )
    output_dir = Path(output_dir)
    reliability_pdf = output_dir / "reliability_raw_vs_isotonic.pdf"
    reliability_png = output_dir / "reliability_raw_vs_isotonic.png"
    reliability_panel_pngs = tuple(
        output_dir
        / (
            "reliability_raw_vs_isotonic_"
            f"{horizon.file_token}_{SPLIT_FILE_TOKENS[split_strategy]}.png"
        )
        for split_strategy in SPLIT_ORDER
        for horizon in HORIZONS
    )
    precision_recall_pdf = output_dir / "precision_recall_raw_ranking.pdf"
    precision_recall_png = output_dir / "precision_recall_raw_ranking.png"
    provenance_csv = output_dir / "provenance.csv"
    provenance_json = output_dir / "provenance.json"

    reliability = _reliability_figure(panels)
    try:
        _atomic_save_figure(reliability, reliability_pdf)
        _atomic_save_figure(reliability, reliability_png)
    finally:
        plt.close(reliability)
    panel_lookup = _panel_map(panels)
    reliability_scales = _reliability_axis_scales(panels)
    for panel_path, (split_strategy, horizon) in zip(
        reliability_panel_pngs,
        (
            (split_strategy, horizon)
            for split_strategy in SPLIT_ORDER
            for horizon in HORIZONS
        ),
        strict=True,
    ):
        panel = panel_lookup[(split_strategy, horizon.target_column)]
        panel_figure = _reliability_panel_figure(
            panel,
            scale=reliability_scales[horizon.target_column],
        )
        try:
            _atomic_save_figure(panel_figure, panel_path)
        finally:
            plt.close(panel_figure)
    precision_recall = _precision_recall_figure(panels)
    try:
        _atomic_save_figure(precision_recall, precision_recall_pdf)
        _atomic_save_figure(precision_recall, precision_recall_png)
    finally:
        plt.close(precision_recall)

    figure_hashes = {
        reliability_pdf.name: sha256_file(reliability_pdf),
        reliability_png.name: sha256_file(reliability_png),
        **{
            path.name: sha256_file(path)
            for path in reliability_panel_pngs
        },
        precision_recall_pdf.name: sha256_file(precision_recall_pdf),
        precision_recall_png.name: sha256_file(precision_recall_png),
    }
    for row in provenance_rows:
        row["figure_hashes_json"] = json.dumps(
            figure_hashes,
            sort_keys=True,
            separators=(",", ":"),
        )
    provenance_frame = pd.DataFrame(provenance_rows).sort_values(
        ["split_strategy", "target_column", "model_family"],
        kind="mergesort",
    )
    _atomic_write_csv(provenance_frame, provenance_csv)
    csv_sha256 = sha256_file(provenance_csv)
    gap_panels = [panel for panel in panels if panel.status != "complete"]
    precision_recall_scales = _precision_recall_y_scales(panels)
    provenance_payload: dict[str, object] = {
        "contract_version": FIGURE_CONTRACT_VERSION,
        "generated_at_utc": datetime.now(timezone.utc).isoformat().replace(
            "+00:00", "Z"
        ),
        "information_set": INFORMATION_SET,
        "model_profile": MODEL_PROFILE_BASELINE,
        "run_variant": DEFAULT_RUN_VARIANT,
        "runs_root": str(Path(runs_root).resolve()),
        "input_parquet": str(resolved_input_parquet.resolve()),
        "output_dir": str(output_dir.resolve()),
        "allow_incomplete": allow_incomplete,
        "calibration_bins": calibration_bins,
        "calibration_bin_strategy": "quantile",
        "figure_semantics": {
            "reliability": {
                "curves": "raw and isotonic calibrated probabilities",
                "recommended_caption": _reliability_caption(calibration_bins),
                "axis_policy": (
                    "complete [0, 1] symmetric-log x/y domain with zero "
                    "preserved; all finite reliability points are shown; "
                    "identical transforms and limits are shared by both splits "
                    "within each horizon"
                ),
                "axis_labels": {
                    "x": RELIABILITY_X_LABEL,
                    "y": RELIABILITY_Y_LABEL,
                },
                "standalone_panel_outputs": [
                    path.name for path in reliability_panel_pngs
                ],
                "linthresh_rule": (
                    "one decade at or below one tenth of the lower split "
                    "prevalence, clamped to "
                    f"[{MIN_RELIABILITY_LINTHRESH:g}, "
                    f"{MAX_RELIABILITY_LINTHRESH:g}]"
                ),
                "all_points_visible": True,
                "column_scales": {
                    horizon.label: {
                        "scale": "symlog",
                        "domain": [0.0, 1.0],
                        "base": RELIABILITY_SYMLOG_BASE,
                        "linscale": RELIABILITY_SYMLOG_LINSCALE,
                        "linthresh": reliability_scales[
                            horizon.target_column
                        ].linthresh,
                        "ticks": list(
                            reliability_scales[horizon.target_column].ticks
                        ),
                    }
                    for horizon in HORIZONS
                },
            },
            "precision_recall": {
                "curve_score": "raw_probability",
                "curve_metric": "raw average precision",
                "operating_point_score": "calibrated_probability",
                "operating_point_source": "held-out selected threshold",
                "fixed_0_5_diagnostic_plotted": False,
                "axis_policy": (
                    "full recall range; horizon-specific precision zoom shared "
                    "by both splits; upper limits use the configured quantile of "
                    "raw-curve precision at supported recall plus prevalence and "
                    "calibrated operating points"
                ),
                "precision_scale_minimum_recall": (
                    MIN_PRECISION_RECALL_SCALE_RECALL
                ),
                "precision_scale_quantile": PRECISION_RECALL_SCALE_QUANTILE,
                "column_precision_scales": {
                    horizon.label: {
                        "upper": precision_recall_scales[
                            horizon.target_column
                        ].upper,
                        "ticks": list(
                            precision_recall_scales[horizon.target_column].ticks
                        ),
                    }
                    for horizon in HORIZONS
                },
            },
        },
        "selected_horizons": [
            {
                "label": horizon.label,
                "target_column": horizon.target_column,
            }
            for horizon in HORIZONS
        ],
        "split_strategies": list(SPLIT_ORDER),
        "expected_run_count": len(SPLIT_ORDER) * len(HORIZONS) * len(FAMILIES),
        "complete_panel_count": len(panels) - len(gap_panels),
        "gap_panel_count": len(gap_panels),
        "gap_panels": [
            {
                "split_strategy": panel.split_strategy,
                "target_column": panel.horizon.target_column,
                "error": panel.error,
            }
            for panel in gap_panels
        ],
        "calibration_score_convention": {
            "brier": (
                "positive-class binary mean squared probability error: "
                "mean((p_positive - y)^2)"
            ),
            "log_loss": "binary natural-log cross-entropy",
            "delta": "isotonic minus raw; negative values indicate improvement",
            "population": (
                "the same manifest-bound final-test rows recorded by each "
                "test_predictions_sha256"
            ),
        },
        "raw_to_isotonic_test_score_outcomes": {
            metric: {
                outcome: sum(
                    1
                    for row in provenance_rows
                    if row.get(field) == outcome
                )
                for outcome in ("improved", "unchanged", "worsened")
            }
            | {
                "unavailable": sum(
                    1
                    for row in provenance_rows
                    if row.get(field) not in {"improved", "unchanged", "worsened"}
                )
            }
            for metric, field in (
                ("positive_class_binary_brier", "binary_brier_outcome"),
                ("binary_log_loss", "binary_log_loss_outcome"),
            )
        },
        "input_runs": provenance_rows,
        "outputs": {
            **figure_hashes,
            provenance_csv.name: csv_sha256,
        },
        "read_only_run_contract": True,
    }
    _atomic_write_json(provenance_payload, provenance_json)
    return FigureOutputs(
        reliability_pdf=reliability_pdf,
        reliability_png=reliability_png,
        reliability_panel_pngs=reliability_panel_pngs,
        precision_recall_pdf=precision_recall_pdf,
        precision_recall_png=precision_recall_png,
        provenance_csv=provenance_csv,
        provenance_json=provenance_json,
    )


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Generate manifest-bound known_at_t calibration and precision-recall "
            "figures for preselected full-baseline outage-start horizons."
        )
    )
    parser.add_argument(
        "--runs-root",
        type=Path,
        default=MODEL_OUTPUT_ROOT / INFORMATION_SET / "runs",
        help="Canonical known_at_t runs directory.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=(
            MODEL_OUTPUT_ROOT
            / INFORMATION_SET
            / "summaries"
            / "thesis_calibration_figures"
        ),
        help="Derived summary directory; run directories are never written.",
    )
    parser.add_argument(
        "--input-parquet",
        type=Path,
        default=parquet_path_for_model_profile(
            INFORMATION_SET,
            MODEL_PROFILE_BASELINE,
        ),
        help="Manifest-bound known_at_t baseline input Parquet.",
    )
    parser.add_argument(
        "--calibration-bins",
        type=int,
        default=DEFAULT_CALIBRATION_BINS,
        help="Equal-frequency bins per reliability curve (default: 10).",
    )
    parser.add_argument(
        "--allow-incomplete",
        action="store_true",
        help=(
            "Render explicit unavailable panels and provenance gaps instead of "
            "failing when a preselected model pair is incomplete or invalid."
        ),
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """Run the thesis calibration figure workflow."""

    args = _parse_args(argv)
    outputs = generate_thesis_calibration_figures(
        runs_root=args.runs_root,
        output_dir=args.output_dir,
        input_parquet=args.input_parquet,
        allow_incomplete=args.allow_incomplete,
        calibration_bins=args.calibration_bins,
    )
    print("Thesis calibration figures written:")
    for path in (
        outputs.reliability_pdf,
        outputs.reliability_png,
        *outputs.reliability_panel_pngs,
        outputs.precision_recall_pdf,
        outputs.precision_recall_png,
        outputs.provenance_csv,
        outputs.provenance_json,
    ):
        print(f"- {path}")


if __name__ == "__main__":
    main()
