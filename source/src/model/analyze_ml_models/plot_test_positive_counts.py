"""Plot positive-class support across the outage target test grids."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import StrMethodFormatter
import numpy as np
import pandas as pd

from model.analyze_ml_models.evaluate_model_matrix import (
    ModelRunSpec,
    load_prediction_artifact,
)
from model.data_io.contracts import (
    ACTIVE_TARGET_COLUMNS,
    ANALYTICS_TARGET_WINDOWS_HOURS,
    DEFAULT_INFORMATION_SET,
    INFORMATION_SET_CHOICES,
    START_TARGET_COLUMNS,
    validate_information_set,
)
from model.data_io.streaming.contracts import SPLIT_STRATEGY_CHOICES
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_PROFILE_BASELINE,
    MODEL_PROFILES,
)
from model.output_paths import (
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
    DOWNSAMPLED_RUN_VARIANT,
    aggregate_summary_output_dir,
    model_run_layout_from_runs_root,
)
from model.run_generation_contract import (
    CORE_ARTIFACT_ROLES,
    InputBatchContext,
    RunGenerationContext,
    RunGenerationContractError,
    run_manifest_path,
    sha256_file,
    validate_run_generation,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
POSITIVE_COUNT_PLOT_CONTRACT_VERSION = 1
LIGHTGBM_RUN_GENERATION_FAMILY = "analytics_lightgbm"
LIGHTGBM_MODEL_FILENAME = "lightgbm_model.joblib"
DOWNSAMPLED_RUN_VARIANTS = (
    DOWNSAMPLED_RUN_VARIANT,
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
)
TARGET_GROUP_LABELS = {
    "start": "Outage-start targets",
    "active": "Outage-active targets",
}
SPLIT_LABELS = {
    "time": "Chronological split",
    "resource_eic": "Resource-disjoint split",
}
SPLIT_COLORS = {
    "time": "#0072B2",
    "resource_eic": "#D55E00",
}


@dataclass(frozen=True)
class TargetSpec:
    """One target cell in the start or active outage grid."""

    target_group: str
    target_column: str
    target_order: int
    window_lower_hour: int
    window_upper_hour: int

    @property
    def window_key(self) -> str:
        """Return the machine-readable horizon key."""

        return f"{self.window_lower_hour}_{self.window_upper_hour}h"

    @property
    def window_label(self) -> str:
        """Return the compact horizon label used in the figure."""

        return f"{self.window_lower_hour}\N{EN DASH}{self.window_upper_hour} h"


@dataclass(frozen=True)
class MissingCell:
    """One expected result whose metrics artifact is not available yet."""

    target_group: str
    target_column: str
    target_window: str
    split_strategy: str
    metrics_path: Path

    def as_dict(self) -> dict[str, object]:
        """Return the JSON-serializable audit representation."""

        return {
            "target_group": self.target_group,
            "target_column": self.target_column,
            "target_window": self.target_window,
            "split_strategy": self.split_strategy,
            "metrics_path": _portable_path(self.metrics_path),
        }


@dataclass(frozen=True)
class PositiveCountGrid:
    """Loaded positive-class counts and the corresponding completeness audit."""

    rows: pd.DataFrame
    missing_cells: tuple[MissingCell, ...]
    expected_cell_count: int

    @property
    def is_complete(self) -> bool:
        """Return whether every target/split cell was loaded."""

        return not self.missing_cells and len(self.rows) == self.expected_cell_count


def _target_specs() -> tuple[TargetSpec, ...]:
    specs: list[TargetSpec] = []
    for target_group, target_columns in (
        ("start", START_TARGET_COLUMNS),
        ("active", ACTIVE_TARGET_COLUMNS),
    ):
        if len(target_columns) != len(ANALYTICS_TARGET_WINDOWS_HOURS):
            raise RuntimeError(
                f"The {target_group} target grid and window contract disagree."
            )
        specs.extend(
            TargetSpec(
                target_group=target_group,
                target_column=target_column,
                target_order=target_order,
                window_lower_hour=lower_hour,
                window_upper_hour=upper_hour,
            )
            for target_order, (target_column, (lower_hour, upper_hour)) in enumerate(
                zip(target_columns, ANALYTICS_TARGET_WINDOWS_HOURS, strict=True)
            )
        )
    return tuple(specs)


TARGET_SPECS = _target_specs()


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description=(
            "Plot positive-class counts in the unchanged test partitions for "
            "the complete downsampled LightGBM start and active target grids."
        )
    )
    parser.add_argument(
        "--information-set",
        choices=INFORMATION_SET_CHOICES,
        default=DEFAULT_INFORMATION_SET,
        help="Model information set. Defaults to known_at_t.",
    )
    parser.add_argument(
        "--runs-root",
        type=Path,
        default=None,
        help="Optional run-root override; otherwise derived from --information-set.",
    )
    parser.add_argument(
        "--model-profile",
        choices=MODEL_PROFILES,
        default=MODEL_PROFILE_BASELINE,
        help="LightGBM model/cohort profile to read. Defaults to baseline.",
    )
    parser.add_argument(
        "--run-variant",
        choices=DOWNSAMPLED_RUN_VARIANTS,
        default=DOWNSAMPLED_RUN_VARIANT,
        help="Downsampled fit variant to read. Defaults to downsampled.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional output directory below which all plot artifacts are written.",
    )
    parser.add_argument(
        "--allow-incomplete",
        action="store_true",
        help=(
            "Write a clearly provisional figure from available cells instead of "
            "requiring both complete target grids and both split strategies."
        ),
    )
    return parser.parse_args()


def _portable_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT.resolve()))
    except ValueError:
        return str(path)


def _metrics_path(
    runs_root: Path,
    *,
    model_profile: str,
    target_column: str,
    split_strategy: str,
    run_variant: str,
) -> Path:
    return (
        model_run_layout_from_runs_root(
            runs_root,
            model_family=MODEL_FAMILY_LIGHTGBM,
            model_profile=model_profile,
            target_column=target_column,
            split_strategy=split_strategy,
            run_variant=run_variant,
        ).analysis_dir
        / "metrics.json"
    )


def _read_metrics(path: Path) -> dict[str, object]:
    try:
        with path.open(encoding="utf-8") as file:
            value = json.load(file)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid metrics JSON in {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Metrics artifact must contain a JSON object: {path}")
    return value


def _run_spec(
    *,
    model_profile: str,
    target_column: str,
    split_strategy: str,
    run_variant: str,
) -> ModelRunSpec:
    run_name = (
        MODEL_FAMILY_LIGHTGBM
        if model_profile == MODEL_PROFILE_BASELINE
        else f"{MODEL_FAMILY_LIGHTGBM}_{model_profile}"
    )
    return ModelRunSpec(
        model_family=MODEL_FAMILY_LIGHTGBM,
        model_profile=model_profile,
        split_strategy=split_strategy,
        target_column=target_column,
        run_name=run_name,
        prediction_model_type=model_profile,
        run_variant=run_variant,
    )


def _captured_run_manifest(run_root: Path) -> tuple[Path, bytes, dict[str, object]]:
    marker_path = run_manifest_path(run_root)
    if not marker_path.is_file() or marker_path.is_symlink():
        raise FileNotFoundError(
            f"Run-generation commit marker is missing or invalid: {marker_path}."
        )
    marker_bytes = marker_path.read_bytes()
    try:
        manifest = json.loads(marker_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RunGenerationContractError(
            f"Cannot parse run-generation commit marker {marker_path}: {exc}."
        ) from exc
    if not isinstance(manifest, dict):
        raise RunGenerationContractError(
            f"Run-generation commit marker must be a JSON object: {marker_path}."
        )
    return marker_path, marker_bytes, manifest


def _manifest_input_batch(
    manifest: Mapping[str, object],
    *,
    marker_path: Path,
) -> InputBatchContext:
    context = manifest.get("context")
    input_batch = context.get("input_batch") if isinstance(context, Mapping) else None
    if not isinstance(input_batch, Mapping):
        raise RunGenerationContractError(
            f"Run-generation marker has no input-batch provenance: {marker_path}."
        )
    batch_id = input_batch.get("batch_id")
    manifest_sha256 = input_batch.get("manifest_sha256")
    if not isinstance(batch_id, str) or not isinstance(manifest_sha256, str):
        raise RunGenerationContractError(
            f"Run-generation marker has invalid input-batch provenance: {marker_path}."
        )
    return InputBatchContext(
        batch_id=batch_id,
        manifest_sha256=manifest_sha256,
    )


def _manifest_additional_artifacts(
    manifest: Mapping[str, object],
    *,
    run_root: Path,
    marker_path: Path,
) -> dict[str, Path]:
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, Mapping):
        raise RunGenerationContractError(
            f"Run-generation marker has no artifact mapping: {marker_path}."
        )
    additional: dict[str, Path] = {}
    for role, value in artifacts.items():
        if role in CORE_ARTIFACT_ROLES:
            continue
        if (
            not isinstance(role, str)
            or not isinstance(value, Mapping)
            or not isinstance(value.get("path"), str)
        ):
            raise RunGenerationContractError(
                f"Run-generation marker has an invalid artifact entry: {marker_path}."
            )
        additional[role] = run_root / str(value["path"])
    return additional


def _manifest_artifact_sha256(
    manifest: Mapping[str, object],
    role: str,
) -> str:
    """Return one exact SHA-256 from a validated run-generation manifest."""

    artifacts = manifest.get("artifacts")
    entry = artifacts.get(role) if isinstance(artifacts, Mapping) else None
    sha256 = entry.get("sha256") if isinstance(entry, Mapping) else None
    if not isinstance(sha256, str) or re.fullmatch(r"[0-9a-f]{64}", sha256) is None:
        raise RunGenerationContractError(
            f"Validated run-generation manifest has no SHA-256 for {role!r}."
        )
    return sha256


def _validated_prediction_counts(
    metrics_path: Path,
    *,
    spec: ModelRunSpec,
    information_set: str,
) -> tuple[int, int, int]:
    analysis_dir = metrics_path.parent
    run_root = analysis_dir.parent
    marker_path, marker_bytes, manifest = _captured_run_manifest(run_root)
    predictions_path = analysis_dir / "test_predictions.parquet"
    validated_manifest = validate_run_generation(
        run_root,
        expected_context=RunGenerationContext(
            family=LIGHTGBM_RUN_GENERATION_FAMILY,
            profile=spec.model_profile,
            target=spec.target_column,
            split=spec.split_strategy,
            information_set=information_set,
            run_variant=spec.run_variant,
            input_batch=_manifest_input_batch(manifest, marker_path=marker_path),
        ),
        model_bundle=run_root / "model" / LIGHTGBM_MODEL_FILENAME,
        test_predictions=predictions_path,
        metrics_json=metrics_path,
        metrics_csv=analysis_dir / "metrics.csv",
        additional_artifacts=_manifest_additional_artifacts(
            manifest,
            run_root=run_root,
            marker_path=marker_path,
        ),
    )
    if marker_path.read_bytes() != marker_bytes:
        raise RunGenerationContractError(
            f"Run-generation commit marker changed during validation: {marker_path}."
        )
    predictions = load_prediction_artifact(
        predictions_path,
        spec=spec,
        information_set=information_set,
        retained_v1_manifest_sha256=_manifest_artifact_sha256(
            validated_manifest,
            "test_predictions",
        ),
    )
    if marker_path.read_bytes() != marker_bytes:
        raise RunGenerationContractError(
            f"Run-generation commit marker changed during validation: {marker_path}."
        )
    positive_count = int(predictions["target"].sum())
    n_test = len(predictions)
    return n_test, n_test - positive_count, positive_count


def _non_negative_integer(
    metrics: dict[str, object], field: str, *, path: Path
) -> int:
    if field not in metrics:
        raise KeyError(f"{path} is missing metric field {field!r}.")
    value = metrics[field]
    if isinstance(value, bool):
        raise ValueError(f"{path} has invalid count {field}={value!r}.")
    try:
        numeric_value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{path} has invalid count {field}={value!r}.") from exc
    if (
        not math.isfinite(numeric_value)
        or numeric_value < 0
        or not numeric_value.is_integer()
    ):
        raise ValueError(f"{path} has invalid count {field}={value!r}.")
    return int(numeric_value)


def _validate_metrics(
    metrics: dict[str, object],
    *,
    path: Path,
    target_column: str,
    run_variant: str,
) -> tuple[int, int, int]:
    if metrics.get("target_name") != target_column:
        raise ValueError(
            f"{path} targets {metrics.get('target_name')!r}; expected "
            f"{target_column!r}."
        )
    model_variant = metrics.get("model_variant")
    if not isinstance(model_variant, str) or "Downsampled" not in model_variant:
        raise ValueError(
            f"{path} does not identify a downsampled model variant: "
            f"{model_variant!r}."
        )
    contains_optuna = "Optuna" in model_variant
    expects_optuna = run_variant == DOWNSAMPLED_OPTUNA_RUN_VARIANT
    if contains_optuna != expects_optuna:
        raise ValueError(
            f"{path} reports model_variant={model_variant!r}, which disagrees "
            f"with run variant {run_variant!r}."
        )

    n_test = _non_negative_integer(metrics, "n_samples", path=path)
    negative_count = _non_negative_integer(metrics, "support_class_0", path=path)
    positive_count = _non_negative_integer(metrics, "support_class_1", path=path)
    if n_test <= 0 or negative_count <= 0 or positive_count <= 0:
        raise ValueError(f"{path} must report a non-empty two-class test set.")
    if negative_count + positive_count != n_test:
        raise ValueError(f"{path} class supports do not sum to n_samples.")
    return n_test, negative_count, positive_count


def load_test_positive_counts(
    runs_root: Path,
    *,
    information_set: str = DEFAULT_INFORMATION_SET,
    model_profile: str = MODEL_PROFILE_BASELINE,
    run_variant: str = DOWNSAMPLED_RUN_VARIANT,
    require_complete: bool = True,
    split_strategies: tuple[str, ...] = SPLIT_STRATEGY_CHOICES,
) -> PositiveCountGrid:
    """Load one positive test count per target, split, and selected fit variant."""

    runs_root = Path(runs_root).resolve()
    information_set = validate_information_set(information_set)
    if run_variant not in DOWNSAMPLED_RUN_VARIANTS:
        valid = ", ".join(DOWNSAMPLED_RUN_VARIANTS)
        raise ValueError(f"run_variant must be one of: {valid}.")
    unsupported_splits = set(split_strategies).difference(SPLIT_STRATEGY_CHOICES)
    if unsupported_splits:
        invalid = ", ".join(sorted(unsupported_splits))
        raise ValueError(f"Unsupported split strategies: {invalid}.")
    if not split_strategies:
        raise ValueError("At least one split strategy is required.")

    rows: list[dict[str, object]] = []
    missing_cells: list[MissingCell] = []
    for target_spec in TARGET_SPECS:
        for split_strategy in split_strategies:
            path = _metrics_path(
                runs_root,
                model_profile=model_profile,
                target_column=target_spec.target_column,
                split_strategy=split_strategy,
                run_variant=run_variant,
            )
            if not path.is_file():
                missing_cells.append(
                    MissingCell(
                        target_group=target_spec.target_group,
                        target_column=target_spec.target_column,
                        target_window=target_spec.window_key,
                        split_strategy=split_strategy,
                        metrics_path=path,
                    )
                )
                continue
            metrics = _read_metrics(path)
            n_test, negative_count, positive_count = _validate_metrics(
                metrics,
                path=path,
                target_column=target_spec.target_column,
                run_variant=run_variant,
            )
            prediction_counts = _validated_prediction_counts(
                path,
                spec=_run_spec(
                    model_profile=model_profile,
                    target_column=target_spec.target_column,
                    split_strategy=split_strategy,
                    run_variant=run_variant,
                ),
                information_set=information_set,
            )
            if prediction_counts != (n_test, negative_count, positive_count):
                raise ValueError(
                    f"{path} class supports disagree with the manifest-bound "
                    "test prediction artifact."
                )
            rows.append(
                {
                    "target_group": target_spec.target_group,
                    "target_group_label": TARGET_GROUP_LABELS[
                        target_spec.target_group
                    ],
                    "target_column": target_spec.target_column,
                    "target_order": target_spec.target_order,
                    "target_window": target_spec.window_key,
                    "target_window_label": target_spec.window_label,
                    "split_strategy": split_strategy,
                    "split_label": SPLIT_LABELS[split_strategy],
                    "n_test": n_test,
                    "negative_test_count": negative_count,
                    "positive_test_count": positive_count,
                    "test_prevalence": positive_count / n_test,
                    "model_family": MODEL_FAMILY_LIGHTGBM,
                    "model_profile": model_profile,
                    "run_variant": run_variant,
                    "test_distribution": "natural_unsampled",
                    "metrics_path": _portable_path(path),
                    "metrics_sha256": sha256_file(path),
                }
            )

    expected_cell_count = len(TARGET_SPECS) * len(split_strategies)
    if require_complete and missing_cells:
        missing = "\n".join(str(cell.metrics_path) for cell in missing_cells)
        raise FileNotFoundError(
            "Missing metrics artifacts for the complete positive-count grid:\n"
            f"{missing}"
        )
    if not rows:
        raise FileNotFoundError(
            f"No {run_variant!r} LightGBM metrics artifacts were found below "
            f"{Path(runs_root) / MODEL_FAMILY_LIGHTGBM / model_profile}."
        )

    frame = pd.DataFrame(rows)
    frame["_target_group_order"] = frame["target_group"].map(
        {"start": 0, "active": 1}
    )
    frame["_split_order"] = frame["split_strategy"].map(
        {split: index for index, split in enumerate(split_strategies)}
    )
    frame = frame.sort_values(
        ["_target_group_order", "target_order", "_split_order"],
        kind="mergesort",
    ).drop(columns=["_target_group_order", "_split_order"])
    return PositiveCountGrid(
        rows=frame.reset_index(drop=True),
        missing_cells=tuple(missing_cells),
        expected_cell_count=expected_cell_count,
    )


def _atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    temporary_path.unlink(missing_ok=True)
    try:
        frame.to_csv(temporary_path, index=False)
        temporary_path.replace(path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def _atomic_write_json(value: dict[str, object], path: Path) -> None:
    temporary_path = path.with_suffix(f"{path.suffix}.tmp")
    temporary_path.unlink(missing_ok=True)
    try:
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(value, file, indent=2)
        temporary_path.replace(path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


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


def _thin_space_integer(value: float) -> str:
    return f"{int(value):,}".replace(",", "\N{NARROW NO-BREAK SPACE}")


def save_positive_count_figure(
    grid: PositiveCountGrid,
    output_dir: Path,
    *,
    model_profile: str,
    run_variant: str,
) -> tuple[Path, Path]:
    """Save the central two-panel positive-class support figure."""

    png_path = output_dir / "test_positive_class_counts_by_target.png"
    pdf_path = output_dir / "test_positive_class_counts_by_target.pdf"
    fig, axes = plt.subplots(2, 1, figsize=(13.5, 8.7), sharex=True)
    x_positions = np.arange(len(ANALYTICS_TARGET_WINDOWS_HOURS), dtype=float)
    bar_width = 0.36

    for axis, target_group in zip(axes, ("start", "active"), strict=True):
        group_rows = grid.rows.loc[grid.rows["target_group"] == target_group]
        finite_value_count = 0
        for split_index, split_strategy in enumerate(SPLIT_STRATEGY_CHOICES):
            split_rows = group_rows.loc[
                group_rows["split_strategy"] == split_strategy
            ].set_index("target_order")
            values = np.array(
                [
                    (
                        float(split_rows.at[index, "positive_test_count"])
                        if index in split_rows.index
                        else np.nan
                    )
                    for index in range(len(ANALYTICS_TARGET_WINDOWS_HOURS))
                ]
            )
            offset = (split_index - 0.5) * bar_width
            bars = axis.bar(
                x_positions + offset,
                values,
                width=bar_width,
                color=SPLIT_COLORS[split_strategy],
                alpha=0.92,
            )
            for bar, value in zip(bars, values, strict=True):
                if not np.isfinite(value):
                    continue
                finite_value_count += 1
                axis.annotate(
                    _thin_space_integer(value),
                    xy=(bar.get_x() + bar.get_width() / 2, bar.get_height()),
                    xytext=(0, 3),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=7.2,
                    rotation=45,
                )
        axis.set_title(TARGET_GROUP_LABELS[target_group], loc="left", pad=8)
        axis.set_ylabel("Positive test cases")
        axis.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        axis.grid(True, axis="y", color="#d4d4d8", alpha=0.72, linewidth=0.75)
        axis.set_axisbelow(True)
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)
        if finite_value_count == 0:
            axis.set_ylim(0.0, 1.0)
            axis.set_yticks([])
            axis.text(
                0.5,
                0.5,
                "No completed result cells yet",
                transform=axis.transAxes,
                ha="center",
                va="center",
                color="#6b7280",
            )

    axes[-1].set_xticks(x_positions)
    axes[-1].set_xticklabels(
        [
            f"{lower_hour}\N{EN DASH}{upper_hour} h"
            for lower_hour, upper_hour in ANALYTICS_TARGET_WINDOWS_HOURS
        ]
    )
    axes[-1].set_xlabel("Forecast horizon")
    fig.suptitle(
        "Positive-class support in unchanged test partitions\n"
        f"LightGBM {model_profile}, {run_variant}",
        fontsize=14,
        y=0.985,
    )
    fig.legend(
        handles=[
            Patch(color=SPLIT_COLORS[split], label=SPLIT_LABELS[split])
            for split in SPLIT_STRATEGY_CHOICES
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, 0.922),
        ncol=2,
        frameon=False,
    )
    status_note = (
        f"Complete {grid.expected_cell_count}/{grid.expected_cell_count} result cells."
        if grid.is_complete
        else f"Provisional: {len(grid.rows)}/{grid.expected_cell_count} result cells."
    )
    fig.text(
        0.5,
        0.012,
        "Downsampling affects training only; test partitions retain their natural "
        f"class distribution. {status_note}",
        ha="center",
        fontsize=9,
        color="#4b5563",
    )
    fig.tight_layout(rect=(0.0, 0.045, 1.0, 0.895))
    for path in (png_path, pdf_path):
        _save_figure(fig, path)
    plt.close(fig)
    return png_path, pdf_path


def save_positive_count_outputs(
    grid: PositiveCountGrid,
    output_dir: Path,
    *,
    information_set: str,
    model_profile: str,
    run_variant: str,
) -> dict[str, Path]:
    """Persist plot data, provenance metadata, and the PNG/PDF figure pair."""

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "test_positive_class_counts_by_target.csv"
    json_path = output_dir / "test_positive_class_counts_by_target.json"
    _atomic_write_csv(grid.rows, csv_path)
    _atomic_write_json(
        {
            "contract_version": POSITIVE_COUNT_PLOT_CONTRACT_VERSION,
            "status": "complete" if grid.is_complete else "provisional",
            "information_set": information_set,
            "model_family": MODEL_FAMILY_LIGHTGBM,
            "model_profile": model_profile,
            "run_variant": run_variant,
            "downsampling_scope": "training_only",
            "test_distribution": "natural_unsampled",
            "expected_cells": grid.expected_cell_count,
            "available_cells": len(grid.rows),
            "missing_cells": [cell.as_dict() for cell in grid.missing_cells],
        },
        json_path,
    )
    png_path, pdf_path = save_positive_count_figure(
        grid,
        output_dir,
        model_profile=model_profile,
        run_variant=run_variant,
    )
    return {
        "csv": csv_path,
        "metadata": json_path,
        "png": png_path,
        "pdf": pdf_path,
    }


def main() -> None:
    """Generate the central positive-class test-support figure."""

    args = parse_args()
    information_set = validate_information_set(args.information_set)
    runs_root = (
        args.runs_root
        if args.runs_root is not None
        else MODEL_OUTPUT_ROOT / information_set / "runs"
    )
    grid = load_test_positive_counts(
        runs_root,
        information_set=information_set,
        model_profile=args.model_profile,
        run_variant=args.run_variant,
        require_complete=not args.allow_incomplete,
    )
    summary_name = (
        "test_positive_counts"
        if grid.is_complete
        else "test_positive_counts_provisional"
    )
    output_dir = (
        args.output_dir
        if args.output_dir is not None
        else aggregate_summary_output_dir(runs_root.parent, summary_name)
        / MODEL_FAMILY_LIGHTGBM
        / args.model_profile
        / args.run_variant
    )
    outputs = save_positive_count_outputs(
        grid,
        output_dir,
        information_set=information_set,
        model_profile=args.model_profile,
        run_variant=args.run_variant,
    )
    for path in outputs.values():
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
