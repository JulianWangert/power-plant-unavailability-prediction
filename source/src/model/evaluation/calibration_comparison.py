"""Evaluation-only comparison of binary probability calibration methods."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import csv
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re

import joblib
import numpy as np
import pandas as pd

from model.artifact_contract import atomic_joblib_dump, input_file_signature
from model.evaluation import binary_decision
from model.evaluation.metrics import normalize_probabilities
from model.evaluation.probability_calibration import (
    fit_streaming_probability_calibrator,
)
from model.evaluation.reporting import compute_extended_metrics
from model.output_paths import probability_calibrations_dir, run_variant_slug
from model.run_generation_contract import (
    INPUT_BATCH_CONTEXT_FIELDS,
    RUN_GENERATION_CONTEXT_FIELDS,
    RUN_GENERATION_HASH_ALGORITHM,
    RUN_GENERATION_MANIFEST_VERSION,
)


CALIBRATION_COMPARISON_CONTRACT_VERSION = 3
DEFAULT_CALIBRATION_COMPARISON_METHODS = ("isotonic", "sigmoid")
CALIBRATION_COMPARISON_COMPLETION_FILENAME = "calibration_comparison.json"
CALIBRATION_COMPARISON_FILENAMES = (
    CALIBRATION_COMPARISON_COMPLETION_FILENAME,
    "calibration_metrics.csv",
    "calibration_metrics.json",
    "calibration_curve_points.csv",
    "calibration_curves.png",
    "calibrators.joblib",
)
CALIBRATION_COMPARISON_COMPLETION_FIELDS = frozenset(
    {
        "contract_version",
        "status",
        "target_column",
        "methods",
        "shared_calibration_rows",
        "shared_threshold_rows",
        "shared_test_rows",
        "partition_metadata",
        "source_context",
        "seal",
        "interpretation",
    }
)
CALIBRATION_COMPARISON_SEAL_FIELDS = frozenset(
    {
        "hash_algorithm",
        "input_parquet_sha256",
        "model_bundle_sha256",
        "run_generation_id",
        "run_manifest_sha256",
        "artifacts",
    }
)
CALIBRATION_COMPARISON_ARTIFACT_SIGNATURE_FIELDS = frozenset(
    {"sha256", "size_bytes"}
)
CALIBRATION_COMPARISON_INTERPRETATION = (
    "Exploratory test-set calibration comparison. Production method selection "
    "must not be based on the final test block."
)
_RUN_MANIFEST_FIELDS = frozenset(
    {
        "manifest_version",
        "run_id",
        "created_at_utc",
        "hash_algorithm",
        "context",
        "artifacts",
    }
)
_RUN_MANIFEST_ARTIFACT_FIELDS = frozenset({"path", "size_bytes", "sha256"})
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
_RUN_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class CalibrationComparisonResult:
    """Artifacts and fitted state from one calibration-method comparison."""

    output_dir: Path
    metrics: dict[str, dict[str, float | str]]
    calibrators: dict[str, binary_decision.BinaryProbabilityCalibrator]
    decision_thresholds: dict[str, float]
    completion_metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class CalibrationComparisonSourceBinding:
    """Current model/run identity to which a comparison seal is bound."""

    input_parquet_sha256: str
    model_bundle_sha256: str
    run_generation_id: str
    run_manifest_sha256: str


def calibration_comparison_artifact_paths(
    source_analysis_dir: Path,
    *,
    methods: Sequence[str] = DEFAULT_CALIBRATION_COMPARISON_METHODS,
) -> tuple[Path, ...]:
    """Return every file required for a complete comparison evaluation."""

    output_dir = probability_calibrations_dir(source_analysis_dir)
    shared_paths = tuple(output_dir / name for name in CALIBRATION_COMPARISON_FILENAMES)
    method_paths = tuple(
        path
        for method in _validate_methods(methods)
        for path in (
            output_dir / method / "probability_calibration.json",
            output_dir / method / "threshold_selection.json",
        )
    )
    return (*shared_paths, *method_paths)


def _validate_methods(methods: Sequence[str]) -> tuple[str, ...]:
    normalized = tuple(str(method) for method in methods)
    if not normalized:
        raise ValueError("methods must contain at least one calibration method.")
    if len(set(normalized)) != len(normalized):
        raise ValueError("methods must not contain duplicates.")
    unsupported = sorted(
        set(normalized).difference(binary_decision.PROBABILITY_CALIBRATION_METHODS)
    )
    if unsupported:
        valid = ", ".join(binary_decision.PROBABILITY_CALIBRATION_METHODS)
        raise ValueError(
            f"Unsupported probability calibration method {unsupported[0]!r}; "
            f"expected one of: {valid}."
        )
    return normalized


def calibration_comparison_sealed_artifact_paths(
    source_analysis_dir: Path,
    *,
    methods: Sequence[str] = DEFAULT_CALIBRATION_COMPARISON_METHODS,
) -> dict[str, Path]:
    """Return the exact relative-path map covered by a v3 completion seal."""

    output_dir = probability_calibrations_dir(source_analysis_dir)
    selected_methods = _validate_methods(methods)
    paths = {
        filename: output_dir / filename
        for filename in CALIBRATION_COMPARISON_FILENAMES
        if filename != CALIBRATION_COMPARISON_COMPLETION_FILENAME
    }
    paths.update(
        {
            f"{method}/{filename}": output_dir / method / filename
            for method in selected_methods
            for filename in (
                "probability_calibration.json",
                "threshold_selection.json",
            )
        }
    )
    return dict(sorted(paths.items()))


def _stable_file_signature(path: Path) -> dict[str, int | str]:
    """Return a stable non-empty regular-file size and SHA-256 signature."""

    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(
            f"Calibration-comparison artifact is missing or invalid: {path}."
        )
    before = path.stat()
    if before.st_size <= 0:
        raise ValueError(f"Calibration-comparison artifact is empty: {path}.")
    digest = input_file_signature(path)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (
        after.st_size,
        after.st_mtime_ns,
    ):
        raise RuntimeError(
            f"Calibration-comparison artifact changed while hashing: {path}."
        )
    return {"sha256": digest, "size_bytes": int(after.st_size)}


def calibration_comparison_artifact_seal(
    source_analysis_dir: Path,
    *,
    methods: Sequence[str] = DEFAULT_CALIBRATION_COMPARISON_METHODS,
) -> dict[str, dict[str, int | str]]:
    """Hash the exact non-completion artifact set of one comparison."""

    return {
        relative_path: _stable_file_signature(path)
        for relative_path, path in calibration_comparison_sealed_artifact_paths(
            source_analysis_dir,
            methods=methods,
        ).items()
    }


def _csv_has_rows(path: Path, *, required_columns: frozenset[str]) -> bool:
    try:
        with path.open(encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            columns = frozenset(reader.fieldnames or ())
            first_row = next(reader, None)
    except (OSError, UnicodeError, csv.Error):
        return False
    return required_columns.issubset(columns) and first_row is not None


def _json_mapping(path: Path) -> Mapping[str, object] | None:
    try:
        with path.open(encoding="utf-8") as file:
            value = json.load(file)
    except (OSError, UnicodeError, ValueError):
        return None
    return value if isinstance(value, Mapping) and value else None


def calibration_comparison_artifacts_valid(
    source_analysis_dir: Path,
    *,
    completion: Mapping[str, object],
    methods: Sequence[str] = DEFAULT_CALIBRATION_COMPARISON_METHODS,
) -> bool:
    """Validate minimal formats plus exact embedded comparison metadata."""

    selected_methods = _validate_methods(methods)
    paths = calibration_comparison_sealed_artifact_paths(
        source_analysis_dir,
        methods=selected_methods,
    )
    metrics_json = _json_mapping(paths["calibration_metrics.json"])
    if metrics_json is None or set(metrics_json) != set(selected_methods):
        return False
    for method in selected_methods:
        if not isinstance(metrics_json.get(method), Mapping):
            return False
        for filename in (
            "probability_calibration.json",
            "threshold_selection.json",
        ):
            if _json_mapping(paths[f"{method}/{filename}"]) is None:
                return False
    if not _csv_has_rows(
        paths["calibration_metrics.csv"],
        required_columns=frozenset({"calibration_method"}),
    ):
        return False
    if not _csv_has_rows(
        paths["calibration_curve_points.csv"],
        required_columns=frozenset(
            {"method", "mean_predicted_probability", "observed_fraction"}
        ),
    ):
        return False
    try:
        if not paths["calibration_curves.png"].read_bytes().startswith(
            _PNG_SIGNATURE
        ):
            return False
        persisted = joblib.load(paths["calibrators.joblib"])
    except Exception:
        return False
    if not isinstance(persisted, Mapping) or set(persisted) != {
        "contract_version",
        "target_column",
        "methods",
        "calibrators",
        "decision_thresholds",
        "partition_metadata",
        "source_context",
    }:
        return False
    calibrators = persisted.get("calibrators")
    thresholds = persisted.get("decision_thresholds")
    return (
        persisted.get("contract_version")
        == CALIBRATION_COMPARISON_CONTRACT_VERSION
        and persisted.get("target_column") == completion.get("target_column")
        and persisted.get("methods") == list(selected_methods)
        and isinstance(calibrators, Mapping)
        and set(calibrators) == set(selected_methods)
        and isinstance(thresholds, Mapping)
        and set(thresholds) == set(selected_methods)
        and persisted.get("partition_metadata")
        == completion.get("partition_metadata")
        and persisted.get("source_context") == completion.get("source_context")
    )


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        value[key] = item
    return value


def _stable_file_bytes(path: Path) -> tuple[bytes, int]:
    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(f"Required sealed source is missing: {path}.")
    before = path.stat()
    payload = path.read_bytes()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (
        after.st_size,
        after.st_mtime_ns,
    ) or len(payload) != after.st_size:
        raise RuntimeError(f"Required sealed source changed while reading: {path}.")
    return payload, int(after.st_size)


def _source_context_run_variant(source_context: Mapping[str, object]) -> str:
    source_mode = source_context.get("source_mode")
    if source_mode == "existing_bundle_calibration_only":
        run_variant = source_context.get("run_variant")
        if not isinstance(run_variant, str) or not run_variant:
            raise ValueError("Calibration-only source context has no run variant.")
        return run_variant
    if source_mode != "fresh_fit_shared_heldout_predictions":
        raise ValueError(f"Unsupported calibration-comparison source mode: {source_mode!r}.")
    run_label = source_context.get("run_label")
    if run_label is not None and not isinstance(run_label, str):
        raise ValueError("Fresh-fit calibration run_label must be a string or null.")
    optuna_trials = source_context.get("optuna_trials")
    if type(optuna_trials) is not int or optuna_trials < 0:
        raise ValueError("Fresh-fit calibration optuna_trials must be non-negative.")
    return run_variant_slug(run_label, optuna=optuna_trials > 0)


def _validate_source_context_shape(source_context: Mapping[str, object]) -> None:
    common_fields = {
        "model_family",
        "model_profile",
        "model_name",
        "information_set",
        "split_strategy",
        "source_mode",
    }
    source_mode = source_context.get("source_mode")
    if source_mode == "fresh_fit_shared_heldout_predictions":
        expected_fields = common_fields | {"run_label", "optuna_trials"}
    elif source_mode == "existing_bundle_calibration_only":
        expected_fields = common_fields | {"run_variant", "split_plan"}
    else:
        raise ValueError(f"Unsupported calibration-comparison source mode: {source_mode!r}.")
    if set(source_context) != expected_fields:
        raise ValueError(
            "Unsealed calibration source context has an unexpected schema."
        )


def _manifest_source_binding(
    *,
    model_path: Path,
    run_manifest_path: Path,
    source_context: Mapping[str, object],
    target_column: str,
    expected_input_parquet_sha256: str,
) -> CalibrationComparisonSourceBinding:
    """Validate and capture the current model bundle and manifest identity."""

    manifest_bytes, _manifest_size = _stable_file_bytes(run_manifest_path)
    try:
        manifest = json.loads(
            manifest_bytes.decode("utf-8"),
            object_pairs_hook=_unique_json_object,
        )
    except (UnicodeError, ValueError) as exc:
        raise ValueError(
            f"Invalid run-generation manifest {run_manifest_path}: {exc}"
        ) from exc
    if not isinstance(manifest, Mapping) or set(manifest) != _RUN_MANIFEST_FIELDS:
        raise ValueError("Run-generation manifest has an unexpected schema.")
    run_id = manifest.get("run_id")
    if not isinstance(run_id, str) or _RUN_ID_PATTERN.fullmatch(run_id) is None:
        raise ValueError("Run-generation manifest has an invalid run_id.")
    if (
        manifest.get("manifest_version") != RUN_GENERATION_MANIFEST_VERSION
        or manifest.get("hash_algorithm") != RUN_GENERATION_HASH_ALGORITHM
        or not isinstance(manifest.get("created_at_utc"), str)
    ):
        raise ValueError("Run-generation manifest metadata is invalid.")

    manifest_context = manifest.get("context")
    if not isinstance(manifest_context, Mapping) or set(manifest_context) != set(
        RUN_GENERATION_CONTEXT_FIELDS
    ):
        raise ValueError("Run-generation context has an unexpected schema.")
    input_batch = manifest_context.get("input_batch")
    if input_batch is not None and (
        not isinstance(input_batch, Mapping)
        or set(input_batch) != set(INPUT_BATCH_CONTEXT_FIELDS)
    ):
        raise ValueError("Run-generation input-batch context is invalid.")
    expected_manifest_context = {
        "family": source_context.get("model_family"),
        "profile": source_context.get("model_profile"),
        "target": target_column,
        "split": source_context.get("split_strategy"),
        "information_set": source_context.get("information_set"),
        "run_variant": _source_context_run_variant(source_context),
    }
    if any(
        manifest_context.get(key) != expected
        for key, expected in expected_manifest_context.items()
    ):
        raise ValueError("Run-generation context does not match comparison source.")

    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, Mapping) or not artifacts:
        raise ValueError("Run-generation manifest has no artifact map.")
    seen_paths: set[str] = set()
    for role, entry in artifacts.items():
        if not isinstance(role, str) or not isinstance(entry, Mapping):
            raise ValueError("Run-generation artifact map is invalid.")
        if set(entry) != _RUN_MANIFEST_ARTIFACT_FIELDS:
            raise ValueError("Run-generation artifact entry has an invalid schema.")
        relative_path = entry.get("path")
        size_bytes = entry.get("size_bytes")
        digest = entry.get("sha256")
        relative = PurePosixPath(relative_path) if isinstance(relative_path, str) else None
        if (
            relative is None
            or relative.is_absolute()
            or ".." in relative.parts
            or relative_path in seen_paths
            or type(size_bytes) is not int
            or size_bytes <= 0
            or not isinstance(digest, str)
            or _SHA256_PATTERN.fullmatch(digest) is None
        ):
            raise ValueError("Run-generation artifact entry is invalid.")
        seen_paths.add(relative_path)

    model_entry = artifacts.get("model_bundle")
    if not isinstance(model_entry, Mapping):
        raise ValueError("Run-generation manifest has no model-bundle binding.")
    run_root = run_manifest_path.parent.resolve()
    resolved_model_path = model_path.resolve()
    try:
        expected_model_relative = resolved_model_path.relative_to(run_root).as_posix()
    except ValueError as exc:
        raise ValueError("Model bundle is outside the run-generation root.") from exc
    model_signature = _stable_file_signature(resolved_model_path)
    if model_entry.get("path") != expected_model_relative or dict(model_entry) != {
        "path": expected_model_relative,
        **model_signature,
    }:
        raise ValueError("Run-generation manifest does not bind the current model.")

    if (
        not isinstance(expected_input_parquet_sha256, str)
        or _SHA256_PATTERN.fullmatch(expected_input_parquet_sha256) is None
    ):
        raise ValueError("Expected input-Parquet SHA-256 is invalid.")
    return CalibrationComparisonSourceBinding(
        input_parquet_sha256=expected_input_parquet_sha256,
        model_bundle_sha256=str(model_signature["sha256"]),
        run_generation_id=run_id,
        run_manifest_sha256=sha256(manifest_bytes).hexdigest(),
    )


def calibration_comparison_source_binding(
    *,
    model_path: Path,
    run_manifest_path: Path,
    source_context: Mapping[str, object],
    target_column: str,
    expected_input_parquet_sha256: str,
) -> CalibrationComparisonSourceBinding:
    """Return the validated current source binding for sealing or resume."""

    return _manifest_source_binding(
        model_path=model_path,
        run_manifest_path=run_manifest_path,
        source_context=source_context,
        target_column=target_column,
        expected_input_parquet_sha256=expected_input_parquet_sha256,
    )


def _json_ready(value: object) -> object:
    if isinstance(value, Mapping):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    if isinstance(value, np.generic):
        return _json_ready(value.item())
    if isinstance(value, float):
        return value if np.isfinite(value) else None
    if isinstance(value, Path):
        return str(value)
    return value


def _atomic_write_json(value: Mapping[str, object], path: Path) -> None:
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    temporary_path.unlink(missing_ok=True)
    try:
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(_json_ready(value), file, indent=2)
        temporary_path.replace(path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def seal_probability_calibration_comparison(
    result: CalibrationComparisonResult,
    *,
    input_parquet: str | Path,
    expected_input_parquet_sha256: str,
    model_path: str | Path,
    run_manifest_path: str | Path,
) -> Path:
    """Atomically publish a v3 completion marker bound to final source files."""

    output_dir = result.output_dir
    source_analysis_dir = output_dir.parent / "analysis"
    if (
        probability_calibrations_dir(source_analysis_dir).resolve()
        != output_dir.resolve()
        or Path(run_manifest_path).parent.resolve() != output_dir.parent.resolve()
    ):
        raise ValueError(
            "Calibration comparison, run manifest, and canonical run root disagree."
        )
    completion_path = output_dir / CALIBRATION_COMPARISON_COMPLETION_FILENAME
    completion_path.unlink(missing_ok=True)
    base_metadata = result.completion_metadata
    expected_base_fields = CALIBRATION_COMPARISON_COMPLETION_FIELDS.difference(
        {"contract_version", "status", "seal"}
    )
    if set(base_metadata) != expected_base_fields:
        raise ValueError(
            "Unsealed calibration-comparison metadata has an unexpected schema."
        )
    target_column = base_metadata.get("target_column")
    methods = base_metadata.get("methods")
    partition_metadata = base_metadata.get("partition_metadata")
    source_context_value = base_metadata.get("source_context")
    if (
        not isinstance(target_column, str)
        or not target_column
        or not isinstance(methods, list)
        or not isinstance(partition_metadata, Mapping)
        or not isinstance(source_context_value, Mapping)
    ):
        raise ValueError("Unsealed calibration-comparison metadata is invalid.")
    selected_methods = _validate_methods(methods)
    source_context = dict(source_context_value)
    _validate_source_context_shape(source_context)

    current_input_signature = str(
        _stable_file_signature(Path(input_parquet))["sha256"]
    )
    binding = calibration_comparison_source_binding(
        model_path=Path(model_path),
        run_manifest_path=Path(run_manifest_path),
        source_context=source_context,
        target_column=target_column,
        expected_input_parquet_sha256=expected_input_parquet_sha256,
    )
    if current_input_signature != binding.input_parquet_sha256:
        raise ValueError(
            "Current input Parquet does not match the final model data contract."
        )
    sealed_source_context = {
        **source_context,
        "input_signature": current_input_signature,
    }
    if source_context.get("source_mode") == "existing_bundle_calibration_only":
        sealed_source_context["source_model_signature"] = (
            binding.model_bundle_sha256
        )

    atomic_joblib_dump(
        {
            "contract_version": CALIBRATION_COMPARISON_CONTRACT_VERSION,
            "target_column": target_column,
            "methods": list(selected_methods),
            "calibrators": result.calibrators,
            "decision_thresholds": result.decision_thresholds,
            "partition_metadata": dict(partition_metadata),
            "source_context": sealed_source_context,
        },
        output_dir / "calibrators.joblib",
    )
    unsealed_completion = {
        "contract_version": CALIBRATION_COMPARISON_CONTRACT_VERSION,
        "status": "complete",
        **base_metadata,
        "source_context": sealed_source_context,
    }
    if not calibration_comparison_artifacts_valid(
        source_analysis_dir=source_analysis_dir,
        completion=unsealed_completion,
        methods=selected_methods,
    ):
        raise ValueError(
            "Calibration-comparison artifacts do not satisfy their file formats."
        )
    artifact_seal = calibration_comparison_artifact_seal(
        source_analysis_dir,
        methods=selected_methods,
    )
    completion = {
        **unsealed_completion,
        "seal": {
            "hash_algorithm": "sha256",
            "input_parquet_sha256": current_input_signature,
            "model_bundle_sha256": binding.model_bundle_sha256,
            "run_generation_id": binding.run_generation_id,
            "run_manifest_sha256": binding.run_manifest_sha256,
            "artifacts": artifact_seal,
        },
    }
    if set(completion) != CALIBRATION_COMPARISON_COMPLETION_FIELDS:
        raise RuntimeError("Internal calibration-comparison completion schema error.")
    _atomic_write_json(completion, completion_path)
    return completion_path


def _expected_calibration_error(
    target: np.ndarray,
    positive_probability: np.ndarray,
    *,
    bin_count: int = 10,
) -> float:
    """Return equal-frequency expected calibration error for binary scores."""

    y_true = np.asarray(target, dtype=int)
    scores = np.asarray(positive_probability, dtype=float)
    if y_true.shape != scores.shape or y_true.size == 0:
        raise ValueError("target and positive_probability must be non-empty 1-D peers.")
    if bin_count <= 0:
        raise ValueError("bin_count must be positive.")
    quantile_edges = np.unique(
        np.quantile(scores, np.linspace(0.0, 1.0, min(bin_count, y_true.size) + 1))
    )
    if quantile_edges.size == 1:
        return abs(float(np.mean(y_true)) - float(np.mean(scores)))
    bin_indexes = np.searchsorted(quantile_edges[1:-1], scores, side="right")
    error = 0.0
    for bin_index in range(quantile_edges.size - 1):
        mask = bin_indexes == bin_index
        count = int(np.count_nonzero(mask))
        if count == 0:
            continue
        observed = float(np.mean(y_true[mask]))
        predicted = float(np.mean(scores[mask]))
        error += float(count / y_true.size) * abs(observed - predicted)
    return error


def _calibration_curve_rows(
    target: np.ndarray,
    probabilities_by_method: Mapping[str, np.ndarray],
) -> pd.DataFrame:
    from sklearn.calibration import calibration_curve

    y_true = np.asarray(target, dtype=int)
    rows: list[pd.DataFrame] = []
    for method, probabilities in probabilities_by_method.items():
        fraction_positive, mean_predicted = calibration_curve(
            y_true,
            np.asarray(probabilities, dtype=float)[:, 1],
            n_bins=10,
            strategy="quantile",
        )
        rows.append(
            pd.DataFrame(
                {
                    "method": method,
                    "mean_predicted_probability": mean_predicted,
                    "observed_fraction": fraction_positive,
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def _write_calibration_plot(points: pd.DataFrame, output_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot(
        [0.0, 1.0],
        [0.0, 1.0],
        linestyle="--",
        color="gray",
        linewidth=1.0,
        label="Perfect calibration",
    )
    for method, method_points in points.groupby("method", sort=False):
        ax.plot(
            method_points["mean_predicted_probability"],
            method_points["observed_fraction"],
            marker="o",
            linewidth=1.5,
            label=str(method),
        )
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel("Mean predicted probability")
    ax.set_ylabel("Observed fraction")
    ax.set_title("Probability calibration comparison")
    ax.legend(loc="upper left", fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=170)
    plt.close(fig)


def write_probability_calibration_comparison(
    source_analysis_dir: Path,
    *,
    target_column: str,
    calibration_target: np.ndarray,
    raw_calibration_probabilities: np.ndarray,
    threshold_target: np.ndarray,
    raw_threshold_probabilities: np.ndarray,
    test_target: np.ndarray,
    raw_test_probabilities: np.ndarray,
    partition_metadata: Mapping[str, float | str],
    device_type: str,
    objective_metric: str,
    min_precision: float,
    min_true_positives: int,
    min_predicted_positives: int,
    source_context: Mapping[str, object],
    methods: Sequence[str] = DEFAULT_CALIBRATION_COMPARISON_METHODS,
) -> CalibrationComparisonResult:
    """Fit and compare methods on shared calibration, threshold, and test rows."""

    selected_methods = _validate_methods(methods)
    output_dir = probability_calibrations_dir(source_analysis_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    completion_path = output_dir / CALIBRATION_COMPARISON_COMPLETION_FILENAME
    completion_path.unlink(missing_ok=True)

    normalized_test_probabilities = normalize_probabilities(
        raw_test_probabilities,
        2,
    )
    probabilities_by_method: dict[str, np.ndarray] = {
        "uncalibrated": normalized_test_probabilities
    }
    calibrators: dict[str, binary_decision.BinaryProbabilityCalibrator] = {}
    thresholds: dict[str, float] = {}
    metrics_by_method: dict[str, dict[str, float | str]] = {}
    raw_test_metrics = binary_decision._binary_probability_metrics(
        test_target,
        normalized_test_probabilities,
        prefix="raw_test",
    )

    for method in selected_methods:
        method_dir = output_dir / method
        calibrator, threshold = fit_streaming_probability_calibrator(
            target_column=target_column,
            calibration_target=calibration_target,
            raw_calibration_probabilities=raw_calibration_probabilities,
            threshold_target=threshold_target,
            raw_threshold_probabilities=raw_threshold_probabilities,
            class_count=2,
            output_dir=method_dir,
            partition_metadata=partition_metadata,
            device_type=device_type,
            objective_metric=objective_metric,
            min_precision=min_precision,
            min_true_positives=min_true_positives,
            min_predicted_positives=min_predicted_positives,
            method=method,
        )
        if calibrator is None or threshold is None:
            raise RuntimeError(
                f"Calibration comparison did not produce {method} fitted state."
            )
        calibrated = binary_decision.apply_probability_calibration(
            normalized_test_probabilities,
            calibrator,
            class_count=2,
        )
        method_metrics: dict[str, float | str] = dict(
            compute_extended_metrics(
                test_target,
                calibrated,
                class_count=2,
                positive_class_threshold=threshold,
            )
        )
        method_metrics.update(raw_test_metrics)
        method_metrics.update(
            binary_decision._binary_probability_metrics(
                test_target,
                calibrated,
                prefix="calibrated_test",
            )
        )
        method_metrics.update(
            {
                "calibration_method": method,
                "decision_threshold": float(threshold),
                "calibration_sample_count": float(len(calibration_target)),
                "calibration_positive_count": float(
                    np.count_nonzero(np.asarray(calibration_target) == 1)
                ),
                "calibration_negative_count": float(
                    np.count_nonzero(np.asarray(calibration_target) == 0)
                ),
                "test_expected_calibration_error": _expected_calibration_error(
                    test_target,
                    calibrated[:, 1],
                ),
            }
        )
        probabilities_by_method[method] = calibrated
        calibrators[method] = calibrator
        thresholds[method] = float(threshold)
        metrics_by_method[method] = method_metrics

    metrics_frame = pd.DataFrame(
        [metrics_by_method[method] for method in selected_methods]
    )
    metrics_frame.to_csv(output_dir / "calibration_metrics.csv", index=False)
    _atomic_write_json(
        {method: metrics_by_method[method] for method in selected_methods},
        output_dir / "calibration_metrics.json",
    )
    curve_points = _calibration_curve_rows(test_target, probabilities_by_method)
    curve_points.to_csv(output_dir / "calibration_curve_points.csv", index=False)
    _write_calibration_plot(curve_points, output_dir / "calibration_curves.png")
    atomic_joblib_dump(
        {
            "contract_version": CALIBRATION_COMPARISON_CONTRACT_VERSION,
            "target_column": target_column,
            "methods": list(selected_methods),
            "calibrators": calibrators,
            "decision_thresholds": thresholds,
            "partition_metadata": dict(partition_metadata),
            "source_context": dict(source_context),
        },
        output_dir / "calibrators.joblib",
    )
    completion_metadata = {
        "target_column": target_column,
        "methods": list(selected_methods),
        "shared_calibration_rows": int(len(calibration_target)),
        "shared_threshold_rows": int(len(threshold_target)),
        "shared_test_rows": int(len(test_target)),
        "partition_metadata": dict(partition_metadata),
        "source_context": dict(source_context),
        "interpretation": CALIBRATION_COMPARISON_INTERPRETATION,
    }
    return CalibrationComparisonResult(
        output_dir=output_dir,
        metrics=metrics_by_method,
        calibrators=calibrators,
        decision_thresholds=thresholds,
        completion_metadata=completion_metadata,
    )
