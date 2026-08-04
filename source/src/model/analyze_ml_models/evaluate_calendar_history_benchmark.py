"""Evaluate the complete calendar/history LightGBM onset matrix.

The workflow compares each compact calendar/history profile with its
cohort-matched baseline for both information sets, both official split
strategies, and all nine outage-start horizons. Every run is manifest-bound and
fully audited, and every pair must share the exact final-test population digest
before descriptive deltas are written outside the immutable model-artifact
archive.

Run from the repository root with:

``python -m model.analyze_ml_models.evaluate_calendar_history_benchmark``
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from model.analyze_ml_models.evaluate_model_matrix import (
    DEFAULT_CONFIDENCE_LEVEL,
    DEFAULT_MULTIPLIER_DRAWS,
    DEFAULT_RANDOM_SEED,
    KEY_COLUMNS,
    ModelDataBatchMetadata,
    ModelRunSpec,
    PairedComparisonSpec,
    _assert_model_data_batch_unchanged,
    _audit_run,
    _evaluate_comparison,
    _validate_inference_configuration,
    _validate_official_model_data_profiles,
)
from model.data_io.contracts import START_TARGET_COLUMNS
from model.data_io.feature_sets import (
    CALENDAR_HISTORY_FEATURE_COLUMNS,
    INFORMATION_SET_CHOICES,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_PAIRED_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
)
from model.data_io.streaming.contracts import SPLIT_STRATEGY_CHOICES
from model.model_matrix_contract import MODEL_FAMILY_LIGHTGBM
from model.output_paths import DEFAULT_RUN_VARIANT
from model.run_generation_contract import sha256_file


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
DEFAULT_RUNS_ROOTS = {
    information_set: MODEL_OUTPUT_ROOT / information_set / "runs"
    for information_set in INFORMATION_SET_CHOICES
}
DEFAULT_OUTPUT_CSV = (
    PROJECT_ROOT
    / "outputs"
    / "thesis_figures"
    / "calendar_history_lightgbm_start_benchmark.csv"
)
DEFAULT_METADATA_JSON = DEFAULT_OUTPUT_CSV.with_suffix(".json")

CALENDAR_HISTORY_BENCHMARK_CONTRACT_VERSION = 3
PROFILE_COMPARISONS = (
    (MODEL_TYPE_CALENDAR_HISTORY, MODEL_TYPE_BASELINE, "full"),
    (
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
        MODEL_TYPE_PAIRED_BASELINE,
        "paired",
    ),
)
EXPECTED_CELL_COUNT = (
    len(INFORMATION_SET_CHOICES)
    * len(PROFILE_COMPARISONS)
    * len(SPLIT_STRATEGY_CHOICES)
    * len(START_TARGET_COLUMNS)
)
COMPARISON_ID = "calendar_history_minus_cohort_matched_baseline"
TIE_TOLERANCE = 1e-12
METRIC_DIRECTIONS = {
    "raw_average_precision": "higher",
    "selected_threshold_mcc": "higher",
    "calibrated_two_class_brier": "lower",
}
METRIC_DEFINITIONS = {
    "raw_average_precision": (
        "Average precision recomputed and contract-checked from target and "
        "raw_probability by the strict run audit."
    ),
    "selected_threshold_mcc": (
        "Matthews correlation coefficient recomputed and contract-checked from "
        "target and selected_prediction. Each run uses its own "
        "validation-selected threshold."
    ),
    "calibrated_two_class_brier": (
        "Mean row-wise sum of squared errors over probabilities (1-p, p) and "
        "the two-class one-hot target, using calibrated_probability; exposed as "
        "brier_multiclass by the strict run audit."
    ),
    "delta": (
        "Every delta is the compact calendar/history profile minus its "
        "cohort-matched baseline on an identical final-test population."
    ),
}
INTERVAL_METRICS = {
    "raw_average_precision": "raw_average_precision",
    "selected_threshold_mcc": "matthews_corrcoef",
}


class CalendarHistoryBenchmarkError(RuntimeError):
    """Raised when the compact benchmark cannot be supported."""


@dataclass(frozen=True)
class ComparisonCell:
    """One cohort-matched comparison on a fixed information set and target."""

    information_set: str
    cohort: str
    calendar_history: ModelRunSpec
    baseline: ModelRunSpec
    horizon_index: int


@dataclass(frozen=True)
class CalendarHistoryBenchmarkOutputs:
    """Paths written by the benchmark workflow."""

    metrics_csv: Path
    metadata_json: Path


def _run_spec(
    *,
    model_profile: str,
    split_strategy: str,
    target_column: str,
) -> ModelRunSpec:
    run_names = {
        MODEL_TYPE_BASELINE: MODEL_FAMILY_LIGHTGBM,
        MODEL_TYPE_CALENDAR_HISTORY: (
            f"{MODEL_FAMILY_LIGHTGBM}_{MODEL_TYPE_CALENDAR_HISTORY}"
        ),
        MODEL_TYPE_PAIRED_BASELINE: (
            f"{MODEL_FAMILY_LIGHTGBM}_{MODEL_TYPE_PAIRED_BASELINE}"
        ),
        MODEL_TYPE_PAIRED_CALENDAR_HISTORY: (
            f"{MODEL_FAMILY_LIGHTGBM}_{MODEL_TYPE_PAIRED_CALENDAR_HISTORY}"
        ),
    }
    try:
        run_name = run_names[model_profile]
    except KeyError as exc:
        raise ValueError(f"Unsupported benchmark profile: {model_profile!r}.") from exc
    return ModelRunSpec(
        model_family=MODEL_FAMILY_LIGHTGBM,
        model_profile=model_profile,
        split_strategy=split_strategy,
        target_column=target_column,
        run_name=run_name,
        prediction_model_type=model_profile,
        run_variant=DEFAULT_RUN_VARIANT,
    )


def comparison_cells() -> tuple[ComparisonCell, ...]:
    """Return the exact 72-cell calendar/history evaluation matrix."""

    cells = tuple(
        ComparisonCell(
            information_set=information_set,
            cohort=cohort,
            calendar_history=_run_spec(
                model_profile=calendar_history_profile,
                split_strategy=split_strategy,
                target_column=target_column,
            ),
            baseline=_run_spec(
                model_profile=baseline_profile,
                split_strategy=split_strategy,
                target_column=target_column,
            ),
            horizon_index=horizon_index,
        )
        for information_set in INFORMATION_SET_CHOICES
        for calendar_history_profile, baseline_profile, cohort in PROFILE_COMPARISONS
        for split_strategy in SPLIT_STRATEGY_CHOICES
        for horizon_index, target_column in enumerate(START_TARGET_COLUMNS)
    )
    if len(cells) != EXPECTED_CELL_COUNT:
        raise AssertionError(
            "Calendar/history grid has "
            f"{len(cells)} instead of {EXPECTED_CELL_COUNT} cells."
        )
    return cells


def _normalize_runs_roots(
    runs_roots: Mapping[str, Path] | None,
) -> dict[str, Path]:
    selected = DEFAULT_RUNS_ROOTS if runs_roots is None else runs_roots
    actual_information_sets = set(selected)
    expected_information_sets = set(INFORMATION_SET_CHOICES)
    if actual_information_sets != expected_information_sets:
        missing = sorted(expected_information_sets - actual_information_sets)
        unexpected = sorted(actual_information_sets - expected_information_sets)
        raise ValueError(
            "runs_roots must define exactly the supported information sets; "
            f"missing={missing}, unexpected={unexpected}."
        )
    return {
        information_set: Path(selected[information_set]).resolve()
        for information_set in INFORMATION_SET_CHOICES
    }


def _prediction_path(spec: ModelRunSpec, *, runs_root: Path) -> Path:
    return spec.analysis_dir(runs_root) / "test_predictions.parquet"


def _run_manifest_path(spec: ModelRunSpec, *, runs_root: Path) -> Path:
    return spec.analysis_dir(runs_root).parent / "run_manifest.json"


def require_complete_grid(
    runs_roots: Mapping[str, Path] | None = None,
    *,
    cells: tuple[ComparisonCell, ...] | None = None,
) -> None:
    """Fail unless every prediction and manifest in the 72-cell matrix exists."""

    normalized_runs_roots = _normalize_runs_roots(runs_roots)
    selected_cells = comparison_cells() if cells is None else cells
    required = [
        path
        for cell in selected_cells
        for spec in (cell.calendar_history, cell.baseline)
        for path in (
            _prediction_path(
                spec,
                runs_root=normalized_runs_roots[cell.information_set],
            ),
            _run_manifest_path(
                spec,
                runs_root=normalized_runs_roots[cell.information_set],
            ),
        )
    ]
    missing = [path for path in required if not path.is_file()]
    if missing:
        preview = ", ".join(str(path) for path in missing[:4])
        raise CalendarHistoryBenchmarkError(
            "The calendar/history benchmark requires the complete paired grid "
            f"before evaluation ({len(missing)} artifacts missing). First paths: "
            f"{preview}"
        )


def _strict_run_audit(
    spec: ModelRunSpec,
    *,
    runs_root: Path,
    information_set: str,
    model_data_batch: ModelDataBatchMetadata,
) -> dict[str, object]:
    return _audit_run(
        spec,
        runs_root=runs_root,
        information_set=information_set,
        model_data_batch=model_data_batch,
        validate_model_bundle_semantics=True,
        recompute_prediction_metrics=True,
        require_full_metric_contract=True,
        allow_historical_runtime_versions=True,
    )


def _nonempty(audit: Mapping[str, object], field: str, *, label: str) -> str:
    value = str(audit.get(field, "")).strip()
    if not value:
        raise CalendarHistoryBenchmarkError(
            f"{label} strict run audit is missing {field}."
        )
    return value


def _finite(audit: Mapping[str, object], field: str, *, label: str) -> float:
    try:
        value = float(audit[field])
    except (KeyError, TypeError, ValueError) as exc:
        raise CalendarHistoryBenchmarkError(
            f"{label} strict run audit has invalid {field}."
        ) from exc
    if not np.isfinite(value):
        raise CalendarHistoryBenchmarkError(
            f"{label} strict run audit has non-finite {field}."
        )
    return value


def _count(audit: Mapping[str, object], field: str, *, label: str) -> int:
    value = _finite(audit, field, label=label)
    if value < 0 or not value.is_integer():
        raise CalendarHistoryBenchmarkError(
            f"{label} strict run audit has invalid count {field}={value!r}."
        )
    return int(value)


def _runtime_versions(audit: Mapping[str, object], *, label: str) -> str:
    value = _nonempty(audit, "serialized_runtime_versions", label=label)
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise CalendarHistoryBenchmarkError(
            f"{label} strict run audit has invalid runtime JSON."
        ) from exc
    if not isinstance(parsed, Mapping) or not parsed:
        raise CalendarHistoryBenchmarkError(
            f"{label} strict run audit has no runtime mapping."
        )
    return json.dumps(parsed, sort_keys=True, separators=(",", ":"))


def _classify_delta(delta: float, *, direction: str) -> str:
    if not np.isfinite(delta):
        raise CalendarHistoryBenchmarkError("Metric deltas must be finite.")
    if abs(delta) <= TIE_TOLERANCE:
        return "tied"
    if direction == "higher":
        return "improved" if delta > 0.0 else "degraded"
    if direction == "lower":
        return "improved" if delta < 0.0 else "degraded"
    raise ValueError(f"Unsupported metric direction: {direction!r}.")


def _target_window(target_column: str) -> str:
    prefix = "new_unplanned_outage_start_next_"
    if not target_column.startswith(prefix) or not target_column.endswith("h"):
        raise ValueError(f"Unsupported outage-start target: {target_column!r}.")
    return target_column.removeprefix(prefix)


def _relative_label(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def _pair_value(
    calendar_audit: Mapping[str, object],
    baseline_audit: Mapping[str, object],
    field: str,
) -> str:
    calendar_value = _nonempty(calendar_audit, field, label="calendar/history")
    baseline_value = _nonempty(baseline_audit, field, label="baseline")
    if calendar_value != baseline_value:
        raise CalendarHistoryBenchmarkError(
            f"Paired strict run audits disagree on {field}: "
            f"{calendar_value} != {baseline_value}."
        )
    return baseline_value


def _paired_interval_evidence(
    cell: ComparisonCell,
    *,
    runs_root: Path,
    confidence_level: float,
    multiplier_draws: int,
    random_seed: int,
) -> dict[str, object]:
    """Return fixed-fit cluster-sensitivity evidence for one compact contrast."""

    comparison = PairedComparisonSpec(
        comparison_kind="calendar_history_vs_cohort_matched_baseline",
        candidate=cell.calendar_history,
        reference=cell.baseline,
    )
    audit_row, interval_rows = _evaluate_comparison(
        comparison,
        runs_root=runs_root,
        information_set=cell.information_set,
        confidence_level=confidence_level,
        multiplier_draws=multiplier_draws,
        random_seed=random_seed,
        allow_historical_runtime_versions=True,
    )
    intervals = {str(row["metric"]): row for row in interval_rows}
    missing = sorted(set(INTERVAL_METRICS.values()).difference(intervals))
    if missing:
        raise CalendarHistoryBenchmarkError(
            f"Paired interval calculation lacks metrics for {comparison.comparison_id}: "
            f"{', '.join(missing)}."
        )
    first = intervals["raw_average_precision"]
    evidence: dict[str, object] = {
        "paired_comparison_id": comparison.comparison_id,
        "sensitivity_confidence_level": float(first["confidence_level"]),
        "sensitivity_cluster_count": int(first["cluster_count"]),
        "sensitivity_few_clusters": bool(first["few_clusters"]),
        "sensitivity_cluster_unit": str(first["cluster_unit"]),
        "sensitivity_inference_method": str(first["inference_method"]),
        "sensitivity_inference_scope": str(first["inference_scope"]),
        "sensitivity_dependence_scope": str(first["dependence_scope"]),
        "sensitivity_multiplier_distribution": str(
            first["multiplier_distribution"]
        ),
        "sensitivity_multiplier_draws": int(first["multiplier_draws"]),
        "paired_key_contract": str(audit_row["key_contract"]),
        "paired_target_contract": str(audit_row["target_contract"]),
        "paired_cluster_contract": str(audit_row["cluster_contract"]),
    }
    for output_metric, interval_metric in INTERVAL_METRICS.items():
        interval = intervals[interval_metric]
        for field in (
            "confidence_level",
            "cluster_count",
            "few_clusters",
            "cluster_unit",
            "inference_method",
            "inference_scope",
            "dependence_scope",
            "multiplier_distribution",
            "multiplier_draws",
        ):
            if interval[field] != first[field]:
                raise CalendarHistoryBenchmarkError(
                    f"Paired interval metadata disagree for {comparison.comparison_id}."
                )
        evidence[f"{output_metric}_ci_lower"] = float(interval["ci_lower"])
        evidence[f"{output_metric}_ci_upper"] = float(interval["ci_upper"])
        evidence[f"{output_metric}_standard_error"] = float(
            interval["standard_error"]
        )
        evidence[f"{output_metric}_random_seed"] = int(interval["random_seed"])
        evidence[f"{output_metric}_interval_difference"] = float(
            interval["difference"]
        )
    return evidence


def evaluate_calendar_history_benchmark(
    runs_roots: Mapping[str, Path] | None = None,
    *,
    model_data_dir: Path | None = None,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    multiplier_draws: int = DEFAULT_MULTIPLIER_DRAWS,
    random_seed: int = DEFAULT_RANDOM_SEED,
) -> pd.DataFrame:
    """Audit and evaluate the complete cohort-matched LightGBM onset matrix."""

    _validate_inference_configuration(
        confidence_level=confidence_level,
        multiplier_draws=multiplier_draws,
    )
    normalized_runs_roots = _normalize_runs_roots(runs_roots)
    cells = comparison_cells()
    require_complete_grid(normalized_runs_roots, cells=cells)
    model_data_batches = {
        information_set: _validate_official_model_data_profiles(
            information_set,
            model_data_dir=model_data_dir,
        )
        for information_set in INFORMATION_SET_CHOICES
    }

    rows: list[dict[str, object]] = []
    for cell in cells:
        runs_root = normalized_runs_roots[cell.information_set]
        model_data_batch = model_data_batches[cell.information_set]
        calendar_audit = _strict_run_audit(
            cell.calendar_history,
            runs_root=runs_root,
            information_set=cell.information_set,
            model_data_batch=model_data_batch,
        )
        baseline_audit = _strict_run_audit(
            cell.baseline,
            runs_root=runs_root,
            information_set=cell.information_set,
            model_data_batch=model_data_batch,
        )
        for field in (
            "model_data_batch_id",
            "model_data_manifest_sha256",
            "test_population_digest",
            "n_samples",
            "positive_samples",
            "negative_samples",
            "resource_count",
            "cluster_count",
        ):
            _pair_value(calendar_audit, baseline_audit, field)

        calendar_path = _prediction_path(
            cell.calendar_history,
            runs_root=runs_root,
        )
        baseline_path = _prediction_path(cell.baseline, runs_root=runs_root)
        calendar_sha256 = _nonempty(
            calendar_audit,
            "predictions_sha256",
            label="calendar/history",
        )
        baseline_sha256 = _nonempty(
            baseline_audit,
            "predictions_sha256",
            label="baseline",
        )
        if sha256_file(calendar_path) != calendar_sha256:
            raise CalendarHistoryBenchmarkError(
                "Calendar/history predictions changed after strict audit: "
                f"{calendar_path}"
            )
        if sha256_file(baseline_path) != baseline_sha256:
            raise CalendarHistoryBenchmarkError(
                f"Baseline predictions changed after strict audit: {baseline_path}"
            )

        metric_values = {
            "raw_average_precision": (
                _finite(
                    calendar_audit,
                    "raw_average_precision",
                    label="calendar/history",
                ),
                _finite(
                    baseline_audit,
                    "raw_average_precision",
                    label="baseline",
                ),
            ),
            "selected_threshold_mcc": (
                _finite(
                    calendar_audit,
                    "matthews_corrcoef",
                    label="calendar/history",
                ),
                _finite(
                    baseline_audit,
                    "matthews_corrcoef",
                    label="baseline",
                ),
            ),
            "calibrated_two_class_brier": (
                _finite(
                    calendar_audit,
                    "brier_multiclass",
                    label="calendar/history",
                ),
                _finite(
                    baseline_audit,
                    "brier_multiclass",
                    label="baseline",
                ),
            ),
        }
        row: dict[str, object] = {
            "contract_version": CALENDAR_HISTORY_BENCHMARK_CONTRACT_VERSION,
            "comparison_id": COMPARISON_ID,
            "information_set": cell.information_set,
            "cohort": cell.cohort,
            "model_family": MODEL_FAMILY_LIGHTGBM,
            "calendar_history_profile": cell.calendar_history.model_profile,
            "baseline_profile": cell.baseline.model_profile,
            "run_variant": DEFAULT_RUN_VARIANT,
            "split_strategy": cell.calendar_history.split_strategy,
            "target_column": cell.calendar_history.target_column,
            "target_window": _target_window(cell.calendar_history.target_column),
            "horizon_index": cell.horizon_index,
            "n_samples": _count(baseline_audit, "n_samples", label="baseline"),
            "positive_samples": _count(
                baseline_audit,
                "positive_samples",
                label="baseline",
            ),
            "negative_samples": _count(
                baseline_audit,
                "negative_samples",
                label="baseline",
            ),
            "resource_count": _count(
                baseline_audit,
                "resource_count",
                label="baseline",
            ),
            "resource_group_count": _count(
                baseline_audit,
                "cluster_count",
                label="baseline",
            ),
            "test_population_digest": _pair_value(
                calendar_audit,
                baseline_audit,
                "test_population_digest",
            ),
            "population_identity_validated": True,
            "model_data_batch_id": model_data_batch.batch_id,
            "model_data_manifest_sha256": model_data_batch.manifest_sha256,
            "baseline_run_generation_id": _nonempty(
                baseline_audit,
                "run_generation_id",
                label="baseline",
            ),
            "calendar_history_run_generation_id": _nonempty(
                calendar_audit,
                "run_generation_id",
                label="calendar/history",
            ),
            "baseline_input_signature_digest": _nonempty(
                baseline_audit,
                "input_signature_digest",
                label="baseline",
            ),
            "calendar_history_input_signature_digest": _nonempty(
                calendar_audit,
                "input_signature_digest",
                label="calendar/history",
            ),
            "baseline_serialized_runtime_versions": _runtime_versions(
                baseline_audit,
                label="baseline",
            ),
            "calendar_history_serialized_runtime_versions": _runtime_versions(
                calendar_audit,
                label="calendar/history",
            ),
            "baseline_model_version": _count(
                baseline_audit,
                "model_version",
                label="baseline",
            ),
            "calendar_history_model_version": _count(
                calendar_audit,
                "model_version",
                label="calendar/history",
            ),
            "baseline_decision_threshold": _finite(
                baseline_audit,
                "positive_class_threshold",
                label="baseline",
            ),
            "calendar_history_decision_threshold": _finite(
                calendar_audit,
                "positive_class_threshold",
                label="calendar/history",
            ),
            "baseline_prediction_path": _relative_label(baseline_path),
            "baseline_prediction_sha256": baseline_sha256,
            "calendar_history_prediction_path": _relative_label(calendar_path),
            "calendar_history_prediction_sha256": calendar_sha256,
            "baseline_run_manifest_path": str(baseline_audit["run_manifest_path"]),
            "calendar_history_run_manifest_path": str(
                calendar_audit["run_manifest_path"]
            ),
            "inference_scope": (
                "fixed_fitted_models_and_observed_test_clusters_with_"
                "paired_resource_cluster_sensitivity"
            ),
        }
        interval_evidence = _paired_interval_evidence(
            cell,
            runs_root=runs_root,
            confidence_level=confidence_level,
            multiplier_draws=multiplier_draws,
            random_seed=random_seed,
        )
        for metric, (calendar_value, baseline_value) in metric_values.items():
            delta = calendar_value - baseline_value
            row[f"baseline_{metric}"] = baseline_value
            row[f"calendar_history_{metric}"] = calendar_value
            row[f"{metric}_delta"] = delta
            row[f"{metric}_direction"] = _classify_delta(
                delta,
                direction=METRIC_DIRECTIONS[metric],
            )
            interval_difference = interval_evidence.get(
                f"{metric}_interval_difference"
            )
            if interval_difference is not None and not np.isclose(
                delta,
                float(interval_difference),
                rtol=1e-10,
                atol=1e-12,
            ):
                raise CalendarHistoryBenchmarkError(
                    f"Paired interval point estimate disagrees with the strict audit "
                    f"for {cell.information_set}/{cell.cohort}/"
                    f"{cell.calendar_history.split_strategy}/"
                    f"{cell.calendar_history.target_column}/{metric}."
                )
        row.update(interval_evidence)
        rows.append(row)

    for model_data_batch in model_data_batches.values():
        _assert_model_data_batch_unchanged(model_data_batch)
    result = pd.DataFrame(rows)
    _validate_output_frame(result)
    return result


def direction_counts(metrics: pd.DataFrame) -> dict[str, object]:
    """Count compact-profile outcomes across every matrix dimension."""

    result: dict[str, object] = {}
    for metric, better_direction in METRIC_DIRECTIONS.items():
        column = f"{metric}_direction"
        overall = metrics[column].value_counts()
        grouped_counts = {
            dimension: {
                value: {
                    outcome: int(
                        metrics.loc[metrics[dimension].eq(value), column]
                        .value_counts()
                        .get(outcome, 0)
                    )
                    for outcome in ("improved", "degraded", "tied")
                }
                for value in values
            }
            for dimension, values in (
                ("information_set", INFORMATION_SET_CHOICES),
                ("cohort", tuple(cohort for _, _, cohort in PROFILE_COMPARISONS)),
                ("split_strategy", SPLIT_STRATEGY_CHOICES),
            )
        }
        result[metric] = {
            "better_calendar_history_delta_direction": better_direction,
            "overall": {
                outcome: int(overall.get(outcome, 0))
                for outcome in ("improved", "degraded", "tied")
            },
            "by_information_set": grouped_counts["information_set"],
            "by_cohort": grouped_counts["cohort"],
            "by_split": grouped_counts["split_strategy"],
        }
    return result


def delta_summaries(metrics: pd.DataFrame) -> dict[str, object]:
    """Summarize fixed-cell deltas without implying sampling uncertainty."""

    summary: dict[str, object] = {}
    for metric in METRIC_DIRECTIONS:
        column = f"{metric}_delta"
        summary[metric] = {
            "overall_median": float(metrics[column].median()),
            "overall_min": float(metrics[column].min()),
            "overall_max": float(metrics[column].max()),
            "by_information_set_median": {
                information_set: float(
                    metrics.loc[
                        metrics["information_set"].eq(information_set),
                        column,
                    ].median()
                )
                for information_set in INFORMATION_SET_CHOICES
            },
            "by_cohort_median": {
                cohort: float(
                    metrics.loc[metrics["cohort"].eq(cohort), column].median()
                )
                for _, _, cohort in PROFILE_COMPARISONS
            },
            "by_split_median": {
                split_strategy: float(
                    metrics.loc[
                        metrics["split_strategy"].eq(split_strategy),
                        column,
                    ].median()
                )
                for split_strategy in SPLIT_STRATEGY_CHOICES
            },
        }
    return summary


def _validate_output_frame(metrics: pd.DataFrame) -> None:
    if len(metrics) != EXPECTED_CELL_COUNT:
        raise CalendarHistoryBenchmarkError(
            f"Output requires exactly {EXPECTED_CELL_COUNT} comparison rows."
        )
    expected_keys = {
        (
            information_set,
            cohort,
            calendar_history_profile,
            baseline_profile,
            split_strategy,
            target_column,
        )
        for information_set in INFORMATION_SET_CHOICES
        for calendar_history_profile, baseline_profile, cohort in PROFILE_COMPARISONS
        for split_strategy in SPLIT_STRATEGY_CHOICES
        for target_column in START_TARGET_COLUMNS
    }
    actual_keys = set(
        zip(
            metrics["information_set"].astype(str),
            metrics["cohort"].astype(str),
            metrics["calendar_history_profile"].astype(str),
            metrics["baseline_profile"].astype(str),
            metrics["split_strategy"].astype(str),
            metrics["target_column"].astype(str),
            strict=True,
        )
    )
    if actual_keys != expected_keys or len(actual_keys) != len(metrics):
        raise CalendarHistoryBenchmarkError(
            "Output rows do not form the exact information-set, cohort-profile, "
            "split, and start-target matrix."
        )
    if not metrics["population_identity_validated"].eq(True).all():
        raise CalendarHistoryBenchmarkError(
            "Every row must have validated final-test population identity."
        )
    for field in ("model_data_batch_id", "model_data_manifest_sha256"):
        values = metrics[field].astype(str)
        if values.str.strip().eq("").any() or values.nunique() != 1:
            raise CalendarHistoryBenchmarkError(
                f"Every output row must share one non-empty {field}."
            )
    for metric in METRIC_DIRECTIONS:
        direction = metrics[f"{metric}_direction"]
        if not direction.isin(("improved", "degraded", "tied")).all():
            raise CalendarHistoryBenchmarkError(
                f"Output contains an invalid {metric} direction."
            )
        for prefix in ("baseline", "calendar_history"):
            values = pd.to_numeric(
                metrics[f"{prefix}_{metric}"],
                errors="coerce",
            )
            if values.isna().any() or not np.isfinite(values.to_numpy()).all():
                raise CalendarHistoryBenchmarkError(
                    f"Output contains invalid {prefix}_{metric} values."
                )
    for metric in INTERVAL_METRICS:
        delta = pd.to_numeric(metrics[f"{metric}_delta"], errors="coerce")
        interval_difference = pd.to_numeric(
            metrics[f"{metric}_interval_difference"], errors="coerce"
        )
        lower = pd.to_numeric(metrics[f"{metric}_ci_lower"], errors="coerce")
        upper = pd.to_numeric(metrics[f"{metric}_ci_upper"], errors="coerce")
        standard_error = pd.to_numeric(
            metrics[f"{metric}_standard_error"], errors="coerce"
        )
        values = np.column_stack((delta, interval_difference, lower, upper, standard_error))
        if not np.isfinite(values).all():
            raise CalendarHistoryBenchmarkError(
                f"Output contains invalid {metric} sensitivity values."
            )
        if not np.allclose(delta, interval_difference, rtol=1e-10, atol=1e-12):
            raise CalendarHistoryBenchmarkError(
                f"Output {metric} deltas disagree with interval point estimates."
            )
        if bool((lower > delta).any()) or bool((upper < delta).any()):
            raise CalendarHistoryBenchmarkError(
                f"Output {metric} sensitivity bands do not contain their estimates."
            )
        if bool((standard_error < 0.0).any()):
            raise CalendarHistoryBenchmarkError(
                f"Output contains a negative {metric} standard error."
            )
    confidence = pd.to_numeric(
        metrics["sensitivity_confidence_level"], errors="coerce"
    )
    multiplier_draws = pd.to_numeric(
        metrics["sensitivity_multiplier_draws"], errors="coerce"
    )
    cluster_count = pd.to_numeric(
        metrics["sensitivity_cluster_count"], errors="coerce"
    )
    if (
        confidence.isna().any()
        or not confidence.between(0.0, 1.0, inclusive="neither").all()
        or multiplier_draws.isna().any()
        or bool((multiplier_draws < 999).any())
        or cluster_count.isna().any()
        or bool((cluster_count < 8).any())
    ):
        raise CalendarHistoryBenchmarkError(
            "Output contains invalid cluster-sensitivity configuration."
        )


def _canonical_output_frame(metrics: pd.DataFrame) -> pd.DataFrame:
    information_set_order = {
        information_set: index
        for index, information_set in enumerate(INFORMATION_SET_CHOICES)
    }
    profile_order = {
        calendar_history_profile: index
        for index, (
            calendar_history_profile,
            _baseline_profile,
            _cohort,
        ) in enumerate(PROFILE_COMPARISONS)
    }
    split_order = {
        split_strategy: index
        for index, split_strategy in enumerate(SPLIT_STRATEGY_CHOICES)
    }
    target_order = {
        target_column: index for index, target_column in enumerate(START_TARGET_COLUMNS)
    }
    return (
        metrics.assign(
            __information_set_order=metrics["information_set"].map(
                information_set_order
            ),
            __profile_order=metrics["calendar_history_profile"].map(profile_order),
            __split_order=metrics["split_strategy"].map(split_order),
            __target_order=metrics["target_column"].map(target_order),
        )
        .sort_values(
            [
                "__information_set_order",
                "__profile_order",
                "__split_order",
                "__target_order",
            ],
            kind="mergesort",
        )
        .drop(
            columns=[
                "__information_set_order",
                "__profile_order",
                "__split_order",
                "__target_order",
            ]
        )
        .reset_index(drop=True)
    )


def _require_output_outside_model_root(path: Path) -> None:
    resolved = Path(path).resolve()
    if resolved == MODEL_OUTPUT_ROOT.resolve() or resolved.is_relative_to(
        MODEL_OUTPUT_ROOT.resolve()
    ):
        raise CalendarHistoryBenchmarkError(
            f"Benchmark outputs must stay outside the model-artifact root: {path}"
        )


def _source_prediction_set_digest(metrics: pd.DataFrame) -> str:
    digest = hashlib.sha256()
    for row in metrics.itertuples(index=False):
        for role in ("baseline", "calendar_history"):
            payload = "|".join(
                (
                    role,
                    str(row.information_set),
                    str(row.calendar_history_profile),
                    str(row.baseline_profile),
                    str(row.split_strategy),
                    str(row.target_column),
                    str(getattr(row, f"{role}_prediction_path")),
                    str(getattr(row, f"{role}_prediction_sha256")),
                )
            )
            digest.update(payload.encode("utf-8"))
            digest.update(b"\n")
    return digest.hexdigest()


def write_calendar_history_benchmark_outputs(
    metrics: pd.DataFrame,
    *,
    output_csv: Path,
    metadata_json: Path,
) -> CalendarHistoryBenchmarkOutputs:
    """Atomically write fixed-cell results and hash-bound provenance."""

    metrics = _canonical_output_frame(metrics)
    _validate_output_frame(metrics)
    output_csv = Path(output_csv)
    metadata_json = Path(metadata_json)
    _require_output_outside_model_root(output_csv)
    _require_output_outside_model_root(metadata_json)
    if output_csv.resolve() == metadata_json.resolve():
        raise CalendarHistoryBenchmarkError(
            "CSV and JSON outputs must use different filesystem paths."
        )
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    metadata_json.parent.mkdir(parents=True, exist_ok=True)
    temporary_csv = output_csv.with_name(f"{output_csv.name}.tmp")
    temporary_json = metadata_json.with_name(f"{metadata_json.name}.tmp")
    temporary_csv.unlink(missing_ok=True)
    temporary_json.unlink(missing_ok=True)
    try:
        metrics.to_csv(
            temporary_csv,
            index=False,
            lineterminator="\n",
            float_format="%.17g",
        )
        metadata: Mapping[str, object] = {
            "contract_version": CALENDAR_HISTORY_BENCHMARK_CONTRACT_VERSION,
            "status": "final",
            "comparison_id": COMPARISON_ID,
            "scope": {
                "information_sets": list(INFORMATION_SET_CHOICES),
                "model_family": MODEL_FAMILY_LIGHTGBM,
                "profile_comparisons": [
                    {
                        "cohort": cohort,
                        "calendar_history_profile": calendar_history_profile,
                        "baseline_profile": baseline_profile,
                    }
                    for (
                        calendar_history_profile,
                        baseline_profile,
                        cohort,
                    ) in PROFILE_COMPARISONS
                ],
                "run_variant": DEFAULT_RUN_VARIANT,
                "split_strategies": list(SPLIT_STRATEGY_CHOICES),
                "target_columns": list(START_TARGET_COLUMNS),
                "cell_count": EXPECTED_CELL_COUNT,
            },
            "calendar_history_predictors": list(CALENDAR_HISTORY_FEATURE_COLUMNS),
            "calendar_history_predictor_count": len(CALENDAR_HISTORY_FEATURE_COLUMNS),
            "pairing_contract": {
                "canonical_order": list(KEY_COLUMNS),
                "identical_fields": [
                    *KEY_COLUMNS,
                    "target",
                    "resource_group_id",
                ],
                "population_identity_validated": True,
                "population_digest": (
                    "sha256 of pandas row hashes over canonical resource_eic, "
                    "timestamp, resource_group_id, and target rows"
                ),
                "model_data_batch_id": str(metrics["model_data_batch_id"].iloc[0]),
                "model_data_manifest_sha256": str(
                    metrics["model_data_manifest_sha256"].iloc[0]
                ),
            },
            "metric_definitions": METRIC_DEFINITIONS,
            "calendar_history_minus_cohort_matched_baseline_deltas": True,
            "conditional_resource_cluster_sensitivity": {
                "included_metrics": list(INTERVAL_METRICS),
                "confidence_level": float(
                    metrics["sensitivity_confidence_level"].iloc[0]
                ),
                "cluster_unit": str(metrics["sensitivity_cluster_unit"].iloc[0]),
                "inference_method": str(
                    metrics["sensitivity_inference_method"].iloc[0]
                ),
                "inference_scope": str(
                    metrics["sensitivity_inference_scope"].iloc[0]
                ),
                "dependence_scope": str(
                    metrics["sensitivity_dependence_scope"].iloc[0]
                ),
                "multiplier_distribution": str(
                    metrics["sensitivity_multiplier_distribution"].iloc[0]
                ),
                "multiplier_draws": int(
                    metrics["sensitivity_multiplier_draws"].iloc[0]
                ),
                "few_cluster_cells": int(
                    metrics["sensitivity_few_clusters"].eq(True).sum()
                ),
                "cell_count": int(len(metrics)),
            },
            "direction_tie_absolute_tolerance": TIE_TOLERANCE,
            "direction_counts": direction_counts(metrics),
            "fixed_cell_delta_summaries": delta_summaries(metrics),
            "limitations": [
                (
                    "The comparison is descriptive for stored single fitted runs; "
                    "it does not quantify training-seed or split uncertainty."
                ),
                (
                    "The compact and cohort-matched baseline profiles are "
                    "independently fitted run generations, so small deltas cannot "
                    "be attributed solely to predictor scope."
                ),
                (
                    "Historical retained prediction contracts are accepted only "
                    "through their explicit run-manifest artifact binding; hashes, "
                    "row-level metrics, and population digests are still checked."
                ),
                (
                    "Both profiles use the same default LightGBM learner. The "
                    "comparison isolates predictor scope more directly than model "
                    "class and is not a smoothed-rate or discrete-time hazard "
                    "benchmark."
                ),
                (
                    "The conditional bands reweight observed resource clusters "
                    "while holding both fitted models and test rows fixed; they "
                    "are not repeated-fit, repeated-split, or population-coverage "
                    "confidence intervals."
                ),
                (
                    "Each run retains its own validation-selected decision "
                    "threshold, so MCC compares complete fitted decision pipelines."
                ),
                (
                    "Chronological and resource-disjoint rows use different test "
                    "populations and are never paired across split strategies."
                ),
            ],
            "row_count": int(len(metrics)),
            "source_prediction_artifact_count": int(2 * len(metrics)),
            "source_prediction_set_sha256": _source_prediction_set_digest(metrics),
            "run_generation_ids": sorted(
                {
                    *metrics["baseline_run_generation_id"].astype(str),
                    *metrics["calendar_history_run_generation_id"].astype(str),
                }
            ),
            "metrics_csv_sha256": sha256_file(temporary_csv),
        }
        temporary_json.write_text(
            json.dumps(metadata, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        temporary_csv.replace(output_csv)
        temporary_json.replace(metadata_json)
    except Exception:
        temporary_csv.unlink(missing_ok=True)
        temporary_json.unlink(missing_ok=True)
        raise
    return CalendarHistoryBenchmarkOutputs(
        metrics_csv=output_csv,
        metadata_json=metadata_json,
    )


def generate_calendar_history_benchmark(
    *,
    runs_roots: Mapping[str, Path] | None = None,
    output_csv: Path,
    metadata_json: Path,
    model_data_dir: Path | None = None,
    confidence_level: float = DEFAULT_CONFIDENCE_LEVEL,
    multiplier_draws: int = DEFAULT_MULTIPLIER_DRAWS,
    random_seed: int = DEFAULT_RANDOM_SEED,
) -> CalendarHistoryBenchmarkOutputs:
    """Evaluate the fixed grid and write outputs after complete validation."""

    metrics = evaluate_calendar_history_benchmark(
        runs_roots,
        model_data_dir=model_data_dir,
        confidence_level=confidence_level,
        multiplier_draws=multiplier_draws,
        random_seed=random_seed,
    )
    return write_calendar_history_benchmark_outputs(
        metrics,
        output_csv=output_csv,
        metadata_json=metadata_json,
    )


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate the full and paired calendar/history LightGBM profiles "
            "against their cohort-matched baselines across both information sets."
        )
    )
    parser.add_argument(
        "--known-at-t-runs-root",
        type=Path,
        default=DEFAULT_RUNS_ROOTS[INFORMATION_SET_CHOICES[0]],
        help="Canonical known_at_t runs directory.",
    )
    parser.add_argument(
        "--known-futures-runs-root",
        type=Path,
        default=DEFAULT_RUNS_ROOTS[INFORMATION_SET_CHOICES[1]],
        help="Canonical known_futures runs directory.",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=DEFAULT_OUTPUT_CSV,
        help="Destination for the 72-row paired metric CSV.",
    )
    parser.add_argument(
        "--metadata-json",
        type=Path,
        default=DEFAULT_METADATA_JSON,
        help="Destination for definitions and hash-bound provenance.",
    )
    parser.add_argument(
        "--model-data-dir",
        type=Path,
        default=None,
        help=(
            "Optional directory containing the official model-data Parquets "
            "and their shared batch manifest."
        ),
    )
    parser.add_argument(
        "--confidence-level",
        type=float,
        default=DEFAULT_CONFIDENCE_LEVEL,
        help="Central probability mass of each conditional sensitivity band.",
    )
    parser.add_argument(
        "--multiplier-draws",
        type=int,
        default=DEFAULT_MULTIPLIER_DRAWS,
        help="Number of deterministic Rademacher multiplier draws.",
    )
    parser.add_argument(
        "--random-seed",
        type=int,
        default=DEFAULT_RANDOM_SEED,
        help="Base seed used to derive comparison- and metric-specific draws.",
    )
    return parser


def main() -> None:
    args = build_argument_parser().parse_args()
    outputs = generate_calendar_history_benchmark(
        runs_roots={
            INFORMATION_SET_CHOICES[0]: args.known_at_t_runs_root,
            INFORMATION_SET_CHOICES[1]: args.known_futures_runs_root,
        },
        output_csv=args.output_csv,
        metadata_json=args.metadata_json,
        model_data_dir=args.model_data_dir,
        confidence_level=args.confidence_level,
        multiplier_draws=args.multiplier_draws,
        random_seed=args.random_seed,
    )
    print(
        "Calendar/history LightGBM benchmark complete: "
        f"{EXPECTED_CELL_COUNT} rows -> {outputs.metrics_csv}"
    )
    print(f"Definitions and provenance -> {outputs.metadata_json}")


if __name__ == "__main__":
    main()
