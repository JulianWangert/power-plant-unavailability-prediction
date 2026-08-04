"""Shared output path helpers for model training artifacts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re


DOWNSAMPLED_RUN_LABEL = "downsampled_1_to_9"
OPTUNA_RUN_LABEL = "optuna"
NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL = "no_calibration_70_10_20_threshold"
ALLOWED_RUN_LABELS = (
    DOWNSAMPLED_RUN_LABEL,
    OPTUNA_RUN_LABEL,
    NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL,
)
DEFAULT_RUN_VARIANT = "default"
DOWNSAMPLED_RUN_VARIANT = "downsampled"
OPTUNA_RUN_VARIANT = "optuna"
DOWNSAMPLED_OPTUNA_RUN_VARIANT = "downsampled_optuna"
FIXED_THRESHOLD_RUN_VARIANT = "threshold_0_5"
NO_CALIBRATION_70_10_20_THRESHOLD_RUN_VARIANT = (
    NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL
)
FIT_RUN_VARIANTS = (
    DEFAULT_RUN_VARIANT,
    DOWNSAMPLED_RUN_VARIANT,
    OPTUNA_RUN_VARIANT,
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
    NO_CALIBRATION_70_10_20_THRESHOLD_RUN_VARIANT,
)

RUNS_DIR_NAME = "runs"
MODEL_ARTIFACT_DIR_NAME = "model"
ANALYSIS_ARTIFACT_DIR_NAME = "analysis"
EVALUATIONS_DIR_NAME = "evaluations"
CALIBRATIONS_DIR_NAME = "calibrations"
SUMMARIES_DIR_NAME = "summaries"
GRID_TARGET_SLUG = "target_grid"
DATASET_CACHE_SCOPE = "dataset"
TUNING_CACHE_SCOPE = "tuning"
SHARED_MODEL_CACHE_SCOPES = (DATASET_CACHE_SCOPE, TUNING_CACHE_SCOPE)


@dataclass(frozen=True)
class ModelRunLayout:
    """Canonical directories belonging to one fitted model run."""

    run_dir: Path

    @property
    def model_dir(self) -> Path:
        """Return the directory containing serialized model artifacts."""

        return self.run_dir / MODEL_ARTIFACT_DIR_NAME

    @property
    def analysis_dir(self) -> Path:
        """Return the directory containing the primary run evaluation."""

        return self.run_dir / ANALYSIS_ARTIFACT_DIR_NAME

    @property
    def evaluations_dir(self) -> Path:
        """Return the directory containing evaluation-only controls."""

        return self.run_dir / EVALUATIONS_DIR_NAME

    @property
    def calibrations_dir(self) -> Path:
        """Return the directory containing fitted calibration alternatives."""

        return self.run_dir / CALIBRATIONS_DIR_NAME

    @property
    def manifest_path(self) -> Path:
        """Return the atomic run-generation marker path."""

        return self.run_dir / "run_manifest.json"

    def model_path(self, filename: str) -> Path:
        """Return one filename below the canonical model directory."""

        if (
            not filename
            or filename in {".", ".."}
            or "\\" in filename
            or Path(filename).name != filename
        ):
            raise ValueError("filename must be a non-empty basename.")
        return self.model_dir / filename

    def evaluation_dir(self, evaluation_name: str) -> Path:
        """Return one evaluation-only output directory below this fit."""

        normalized_name = path_slug(evaluation_name)
        if normalized_name != evaluation_name:
            raise ValueError("evaluation_name must already be a normalized path slug.")
        return self.evaluations_dir / normalized_name

    def prepare(self) -> None:
        """Create the invariant directory pair for a fitted model run."""

        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.analysis_dir.mkdir(parents=True, exist_ok=True)


def normalize_run_label(run_label: str | None) -> str | None:
    """Return a supported output run label or reject unsupported labels."""

    if run_label is None or run_label == "":
        return None
    if run_label not in ALLOWED_RUN_LABELS:
        valid_values = ", ".join(ALLOWED_RUN_LABELS)
        raise ValueError(f"run_label must be one of: {valid_values}.")
    return run_label


def path_slug(value: str) -> str:
    """Return a readable lowercase filesystem segment."""

    slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("._-").lower()
    return slug or "unknown"


def target_slug(target_column: str) -> str:
    """Return the plot-oriented target slug used in model output paths."""

    if target_column.startswith("new_unplanned_outage_"):
        label = f"outage_{target_column.removeprefix('new_unplanned_outage_')}"
    elif target_column.startswith("unplanned_outage_"):
        label = f"outage_{target_column.removeprefix('unplanned_outage_')}"
    else:
        label = target_column
    return path_slug(label)


def run_variant_slug(run_label: str | None, *, optuna: bool = False) -> str:
    """Return the human-readable run variant path segment."""

    normalized_run_label = normalize_run_label(run_label)
    downsampled = normalized_run_label == DOWNSAMPLED_RUN_LABEL
    tuned = optuna or normalized_run_label == OPTUNA_RUN_LABEL
    no_calibration_threshold = (
        normalized_run_label == NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL
    )
    if downsampled and tuned:
        return DOWNSAMPLED_OPTUNA_RUN_VARIANT
    if downsampled:
        return DOWNSAMPLED_RUN_VARIANT
    if tuned:
        return OPTUNA_RUN_VARIANT
    if no_calibration_threshold:
        return NO_CALIBRATION_70_10_20_THRESHOLD_RUN_VARIANT
    return DEFAULT_RUN_VARIANT


def fixed_threshold_run_variant(source_run_variant: str) -> str:
    """Return the logical identity for a calibrated fixed-0.5 evaluation."""

    source = path_slug(source_run_variant)
    if source == DEFAULT_RUN_VARIANT:
        return FIXED_THRESHOLD_RUN_VARIANT
    return f"{source}_{FIXED_THRESHOLD_RUN_VARIANT}"


def model_run_layout(
    base_dir: Path,
    *,
    model_family: str,
    model_profile: str,
    target_column: str,
    split_strategy: str,
    run_label: str | None = None,
    optuna: bool = False,
) -> ModelRunLayout:
    """Return the normalized layout for one fitted model run.

    Every identity dimension has its own directory segment. In particular, the
    baseline profile and time split are never implicit in a flattened model name.
    """

    return model_run_layout_from_runs_root(
        Path(base_dir) / RUNS_DIR_NAME,
        model_family=model_family,
        model_profile=model_profile,
        target_column=target_column,
        split_strategy=split_strategy,
        run_label=run_label,
        optuna=optuna,
    )


def model_run_layout_from_runs_root(
    runs_root: Path,
    *,
    model_family: str,
    model_profile: str,
    target_column: str,
    split_strategy: str,
    run_label: str | None = None,
    optuna: bool = False,
    run_variant: str | None = None,
) -> ModelRunLayout:
    """Return a canonical layout below an explicit ``runs`` directory."""

    if run_variant is not None:
        if run_label is not None or optuna:
            raise ValueError(
                "run_variant cannot be combined with run_label or optuna."
            )
        normalized_variant = path_slug(run_variant)
        if normalized_variant != run_variant:
            raise ValueError("run_variant must already be a normalized path slug.")
    else:
        normalized_variant = run_variant_slug(run_label, optuna=optuna)

    return ModelRunLayout(
        Path(runs_root)
        / path_slug(model_family)
        / path_slug(model_profile)
        / path_slug(split_strategy)
        / target_slug(target_column)
        / normalized_variant
    )


def run_root_dir(
    base_dir: Path,
    *,
    model_family: str,
    model_profile: str,
    target_column: str,
    split_strategy: str,
    run_label: str | None = None,
    optuna: bool = False,
) -> Path:
    """Return the canonical root for one fitted model run."""

    return model_run_layout(
        base_dir,
        model_family=model_family,
        model_profile=model_profile,
        target_column=target_column,
        split_strategy=split_strategy,
        run_label=run_label,
        optuna=optuna,
    ).run_dir


def fixed_threshold_evaluation_dir(source_analysis_dir: Path) -> Path:
    """Return the fixed-threshold control directory inside one fitted run."""

    analysis_dir = Path(source_analysis_dir)
    if analysis_dir.name != ANALYSIS_ARTIFACT_DIR_NAME:
        raise ValueError(
            "source_analysis_dir must be the canonical analysis directory of a fit."
        )
    return ModelRunLayout(analysis_dir.parent).evaluation_dir(
        FIXED_THRESHOLD_RUN_VARIANT
    )


def probability_calibrations_dir(source_analysis_dir: Path) -> Path:
    """Return the calibration-family directory inside one fitted run."""

    analysis_dir = Path(source_analysis_dir)
    if analysis_dir.name != ANALYSIS_ARTIFACT_DIR_NAME:
        raise ValueError(
            "source_analysis_dir must be the canonical analysis directory of a fit."
        )
    return ModelRunLayout(analysis_dir.parent).calibrations_dir


def grid_summary_output_dir(
    base_dir: Path,
    *,
    model_family: str,
    model_profile: str,
    split_strategy: str,
    run_label: str | None = None,
    optuna: bool = False,
) -> Path:
    """Return the summary directory for one trained target grid."""

    return (
        Path(base_dir)
        / SUMMARIES_DIR_NAME
        / GRID_TARGET_SLUG
        / path_slug(model_family)
        / path_slug(model_profile)
        / path_slug(split_strategy)
        / run_variant_slug(run_label, optuna=optuna)
    )


def model_cache_dir(
    base_dir: Path,
    *,
    model_family: str,
    model_profile: str,
    target_column: str,
    split_strategy: str,
    run_label: str | None = None,
    optuna: bool = False,
) -> Path:
    """Return a cache directory mirroring the canonical run identity."""

    return (
        Path(base_dir)
        / path_slug(model_family)
        / path_slug(model_profile)
        / path_slug(split_strategy)
        / target_slug(target_column)
        / run_variant_slug(run_label, optuna=optuna)
    )


def shared_model_cache_dir(
    base_dir: Path,
    *,
    model_family: str,
    model_profile: str,
    target_column: str,
    split_strategy: str,
    cache_scope: str,
) -> Path:
    """Return a run-independent cache directory for one semantic data scope."""

    if cache_scope not in SHARED_MODEL_CACHE_SCOPES:
        valid_scopes = ", ".join(SHARED_MODEL_CACHE_SCOPES)
        raise ValueError(f"cache_scope must be one of: {valid_scopes}.")
    return (
        Path(base_dir)
        / path_slug(model_family)
        / path_slug(model_profile)
        / path_slug(split_strategy)
        / target_slug(target_column)
        / cache_scope
    )


def aggregate_summary_output_dir(base_dir: Path, summary_name: str) -> Path:
    """Return a normalized directory for cross-run analysis outputs."""

    normalized_name = path_slug(summary_name)
    if normalized_name != summary_name:
        raise ValueError("summary_name must already be a normalized path slug.")
    return Path(base_dir) / SUMMARIES_DIR_NAME / normalized_name
