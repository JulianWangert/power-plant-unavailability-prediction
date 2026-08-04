"""Tests for the provenance-bound thesis result figure workflow."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from model.analyze_ml_models import evaluate_model_matrix as matrix
from model.analyze_ml_models import generate_thesis_result_figures as figures
from model.output_paths import DOWNSAMPLED_OPTUNA_RUN_VARIANT
from model.run_generation_contract import (
    InputBatchContext,
    RunGenerationContext,
    publish_run_generation,
    sha256_file,
)


BATCH = InputBatchContext(batch_id="batch-1", manifest_sha256="a" * 64)


def _default_spec() -> matrix.ModelRunSpec:
    return next(
        spec
        for spec in matrix.expected_model_runs()
        if spec.model_family == matrix.MODEL_FAMILY_LIGHTGBM
        and spec.model_profile == matrix.MODEL_PROFILE_BASELINE
        and spec.split_strategy == "time"
        and spec.target_column == matrix.START_TARGET_COLUMNS[0]
    )


def _persistence_specs() -> tuple[matrix.ModelRunSpec, matrix.ModelRunSpec]:
    target = matrix.START_TARGET_COLUMNS[0].replace(
        "new_unplanned_outage_start",
        "unplanned_outage_active",
    )
    lookup = {
        (
            spec.model_family,
            spec.model_profile,
            spec.split_strategy,
            spec.target_column,
        ): spec
        for spec in matrix.allowed_default_model_runs()
    }
    return (
        lookup[
            (
                matrix.MODEL_FAMILY_LIGHTGBM,
                matrix.MODEL_PROFILE_BASELINE,
                "resource_eic",
                target,
            )
        ],
        lookup[
            (
                matrix.MODEL_FAMILY_PERSISTENCE,
                matrix.MODEL_PROFILE_BASELINE,
                "resource_eic",
                target,
            )
        ],
    )


def _smard_specs() -> tuple[matrix.ModelRunSpec, matrix.ModelRunSpec]:
    lookup = {
        (
            spec.model_family,
            spec.model_profile,
            spec.split_strategy,
            spec.target_column,
        ): spec
        for spec in matrix.allowed_default_model_runs()
    }
    target = matrix.START_TARGET_COLUMNS[0]
    return (
        lookup[
            (
                matrix.MODEL_FAMILY_LIGHTGBM,
                matrix.MODEL_PROFILE_SMARD,
                "resource_eic",
                target,
            )
        ],
        lookup[
            (
                matrix.MODEL_FAMILY_LIGHTGBM,
                matrix.MODEL_PROFILE_PAIRED_BASELINE,
                "resource_eic",
                target,
            )
        ],
    )


def _prediction_frame(
    spec: matrix.ModelRunSpec,
    *,
    information_set: str = figures.INFORMATION_SET,
) -> pd.DataFrame:
    target = np.array([0, 1, 0, 1, 0, 1], dtype=np.int8)
    calibrated = np.array([0.1, 0.8, 0.3, 0.7, 0.2, 0.9])
    return pd.DataFrame(
        {
            "resource_eic": ["r1", "r1", "r2", "r2", "r3", "r3"],
            "resource_group_id": ["r1", "r1", "r2", "r2", "r3", "r3"],
            "timestamp": pd.date_range("2025-01-01", periods=6, freq="h", tz="UTC"),
            "target": target,
            "raw_probability": calibrated,
            "calibrated_probability": calibrated,
            "selected_prediction": (calibrated >= 0.5).astype(np.int8),
            "split": "test",
            "split_strategy": spec.split_strategy,
            "information_set": information_set,
            "model_type": spec.prediction_model_type,
            "profile": f"{information_set}/{spec.prediction_model_type}",
            "model_name": spec.run_name,
            "target_name": spec.target_column,
            "input_signature": "b" * 64,
            "decision_threshold": 0.5,
            "test_predictions_contract_version": (
                matrix.TEST_PREDICTIONS_CONTRACT_VERSION
            ),
        }
    )


def _metrics(spec: matrix.ModelRunSpec) -> dict[str, object]:
    return {
        "n_samples": 6,
        "support_class_0": 3,
        "support_class_1": 3,
        "raw_average_precision": 1.0,
        "average_precision": 1.0,
        "raw_roc_auc": 1.0,
        "roc_auc": 1.0,
        "matthews_corrcoef": 1.0,
        "f1_class_1": 1.0,
        "brier_multiclass": 0.1,
        "ranking_probability_source": "raw",
        "probability_metric_source": "calibrated",
        "target_name": spec.target_column,
    }


def _write_run(
    runs_root: Path,
    spec: matrix.ModelRunSpec,
    *,
    predictions: pd.DataFrame | None = None,
    information_set: str = figures.INFORMATION_SET,
) -> figures.SensitivityRunEvidence:
    analysis_dir = spec.analysis_dir(runs_root)
    analysis_dir.mkdir(parents=True)
    prediction_path = analysis_dir / "test_predictions.parquet"
    (
        predictions
        if predictions is not None
        else _prediction_frame(spec, information_set=information_set)
    ).to_parquet(
        prediction_path,
        index=False,
    )
    metrics = _metrics(spec)
    metrics_path = analysis_dir / "metrics.json"
    metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
    metrics_csv_path = analysis_dir / "metrics.csv"
    pd.DataFrame([metrics]).to_csv(metrics_csv_path, index=False)
    model_path = analysis_dir.parent / "model" / "lightgbm_model.joblib"
    model_path.parent.mkdir()
    model_path.write_bytes(b"test model bundle")
    manifest_path = publish_run_generation(
        analysis_dir.parent,
        run_id=("1" if spec.run_variant == "default" else "2") * 32,
        context=RunGenerationContext(
            family="analytics_lightgbm",
            profile=spec.model_profile,
            target=spec.target_column,
            split=spec.split_strategy,
            information_set=information_set,
            run_variant=spec.run_variant,
            input_batch=BATCH,
        ),
        model_bundle=model_path,
        test_predictions=prediction_path,
        metrics_json=metrics_path,
        metrics_csv=metrics_csv_path,
    )
    if information_set == figures.INFORMATION_SET:
        return figures._validate_sensitivity_run(spec, runs_root=runs_root)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return figures.SensitivityRunEvidence(
        spec=spec,
        run_generation_id=str(manifest["run_id"]),
        input_batch=BATCH,
        metrics=metrics,
        run_manifest_path=manifest_path,
        run_manifest_sha256=sha256_file(manifest_path),
        metrics_path=metrics_path,
        metrics_sha256=str(manifest["artifacts"]["metrics_json"]["sha256"]),
        predictions_path=prediction_path,
        predictions_sha256=str(manifest["artifacts"]["test_predictions"]["sha256"]),
    )


def _write_provisional_comparison(
    comparison_dir: Path,
    runs_root: Path,
    evidence: figures.SensitivityRunEvidence,
    *,
    information_set: str = figures.INFORMATION_SET,
) -> None:
    comparison_dir.mkdir(parents=True)
    spec = evidence.spec
    analysis_dir = spec.analysis_dir(runs_root)
    metrics_row = {
        "run_id": spec.run_id,
        "run_generation_id": evidence.run_generation_id,
        "model_data_batch_id": BATCH.batch_id,
        "model_data_manifest_sha256": BATCH.manifest_sha256,
        "model_family": spec.model_family,
        "model_profile": spec.model_profile,
        "split_strategy": spec.split_strategy,
        "target_group": "start",
        "target_window": "0-1 h",
        "target_column": spec.target_column,
        "n_samples": 6,
        "negative_samples": 3,
        "positive_samples": 3,
        "resource_count": 3,
        "cluster_count": 3,
        "input_signature_digest": "b" * 64,
        "raw_roc_auc": 1.0,
        "raw_average_precision": 1.0,
        "positive_share": 0.5,
        "matthews_corrcoef": 1.0,
        "primary_ranking_probability_source": "raw_probability",
        "prediction_path": (analysis_dir / "test_predictions.parquet")
        .relative_to(runs_root)
        .as_posix(),
        "metrics_path": (analysis_dir / "metrics.json")
        .relative_to(runs_root)
        .as_posix(),
        "metrics_csv_path": (analysis_dir / "metrics.csv")
        .relative_to(runs_root)
        .as_posix(),
        "model_path": (analysis_dir.parent / "model" / "lightgbm_model.joblib")
        .relative_to(runs_root)
        .as_posix(),
    }
    matrix_metrics_path = comparison_dir / figures.SOURCE_METRICS_FILENAME
    matrix_summary_path = comparison_dir / figures.SOURCE_SUMMARY_FILENAME
    pd.DataFrame([metrics_row]).to_csv(matrix_metrics_path, index=False)
    pd.DataFrame([{"run_count": 1}]).to_csv(matrix_summary_path, index=False)
    audit_row = {
        **metrics_row,
        "run_variant": spec.run_variant,
        "status": "complete",
        "error": "",
        "run_manifest_path": evidence.run_manifest_path.relative_to(
            runs_root
        ).as_posix(),
        "test_population_digest": "",
        "metrics_json_sha256": evidence.metrics_sha256,
        "metrics_csv_sha256": "",
        "predictions_sha256": evidence.predictions_sha256,
    }
    audit_path = comparison_dir / figures.SOURCE_AUDIT_FILENAME
    pd.DataFrame([audit_row]).to_csv(audit_path, index=False)
    (comparison_dir / figures.SOURCE_AUDIT_STATUS_FILENAME).write_text(
        json.dumps(
            {
                "contract_version": matrix.MODEL_COMPARISON_CONTRACT_VERSION,
                "information_set": information_set,
                "audit_csv_sha256": sha256_file(audit_path),
                "csv_sha256": {
                    path.name: sha256_file(path)
                    for path in (audit_path, matrix_metrics_path, matrix_summary_path)
                },
                "validation_mode": "provisional_stored_metrics",
                "status": "failed",
                "expected_runs": matrix.EXPECTED_MODEL_RUN_COUNT,
                "complete_runs": 1,
                "model_data_batch_id": BATCH.batch_id,
                "model_data_manifest_sha256": BATCH.manifest_sha256,
            }
        ),
        encoding="utf-8",
    )
    (comparison_dir / figures.SOURCE_PROVISIONAL_STATUS_FILENAME).write_text(
        json.dumps(
            {
                "status": "provisional",
                "included_runs": 1,
                "paired_inference_included": False,
                "run_generation_sha256_validated": True,
                "metrics_json_csv_crosschecked": True,
            }
        ),
        encoding="utf-8",
    )


def _write_final_comparison(
    comparison_dir: Path,
    runs_root: Path,
    evidence: figures.SensitivityRunEvidence,
    *,
    raw_average_precision: float = 1.0,
    validation_mode: str = "strict",
) -> None:
    _write_provisional_comparison(comparison_dir, runs_root, evidence)
    (comparison_dir / figures.SOURCE_PROVISIONAL_STATUS_FILENAME).unlink()

    metrics_path = comparison_dir / figures.SOURCE_METRICS_FILENAME
    metrics = pd.read_csv(metrics_path)
    metrics.loc[0, "raw_average_precision"] = raw_average_precision
    metrics.to_csv(metrics_path, index=False)

    audit_path = comparison_dir / figures.SOURCE_AUDIT_FILENAME
    audit = pd.read_csv(audit_path, keep_default_na=False)
    audit.loc[0, "raw_average_precision"] = raw_average_precision
    audit.to_csv(audit_path, index=False)

    spec = evidence.spec
    comparison_id = f"self-check:{spec.run_id}"
    paired_audit_path = comparison_dir / figures.SOURCE_PAIRED_AUDIT_FILENAME
    pd.DataFrame(
        [
            {
                "comparison_id": comparison_id,
                "comparison_kind": "self_check",
                "candidate_run_id": spec.run_id,
                "reference_run_id": spec.run_id,
                "split_strategy": spec.split_strategy,
                "target_column": spec.target_column,
                "status": "complete",
                "error": "",
                "row_count": 6,
                "cluster_count": 40,
                "key_contract": "exact_resource_eic_timestamp_identity",
                "target_contract": "exact_binary_target_identity",
                "cluster_contract": "exact_resource_group_id_identity",
                "model_data_batch_id": BATCH.batch_id,
                "model_data_manifest_sha256": BATCH.manifest_sha256,
            }
        ]
    ).to_csv(paired_audit_path, index=False)

    paired_intervals_path = comparison_dir / figures.SOURCE_PAIRED_INTERVALS_FILENAME
    pd.DataFrame(
        [
            {
                "comparison_id": comparison_id,
                "comparison_kind": "self_check",
                "candidate_run_id": spec.run_id,
                "reference_run_id": spec.run_id,
                "candidate_model_profile": spec.model_profile,
                "reference_model_profile": spec.model_profile,
                "split_strategy": spec.split_strategy,
                "target_column": spec.target_column,
                "metric": metric,
                "metric_input": (
                    "selected_prediction"
                    if metric == "matthews_corrcoef"
                    else "raw_probability"
                ),
                "candidate_decision_threshold": 0.5,
                "reference_decision_threshold": 0.5,
                "candidate_predicted_positive_count": 3,
                "reference_predicted_positive_count": 3,
                "decision_rule_scope": (
                    "persisted_fixed_per_run_no_reselection"
                    if metric == "matthews_corrcoef"
                    else "not_applicable_raw_ranking_metric"
                ),
                "row_count": 6,
                "positive_count": 3,
                "negative_count": 3,
                "candidate_value": 0.6,
                "reference_value": 0.6,
                "difference": 0.0,
                "ci_lower": -0.05,
                "ci_upper": 0.05,
                "standard_error": 0.02,
                "confidence_level": 0.95,
                "cluster_count": 40,
                "few_clusters": False,
                "cluster_unit": "resource_group_id",
                "inference_method": "paired_cluster_multiplier_influence_function",
                "inference_scope": (
                    "conditional_on_fixed_fitted_models_calibrators_decision_rules_"
                    "and_observed_test_clusters"
                ),
                "dependence_scope": (
                    "arbitrary_within_resource_group; independent_between_groups"
                ),
                "multiplier_distribution": "rademacher",
                "multiplier_draws": 9_999,
                "random_seed": 42,
                "model_data_batch_id": BATCH.batch_id,
                "model_data_manifest_sha256": BATCH.manifest_sha256,
            }
            for metric in matrix.PAIRED_INFERENCE_METRICS
        ]
    ).to_csv(paired_intervals_path, index=False)

    status_path = comparison_dir / figures.SOURCE_AUDIT_STATUS_FILENAME
    status = json.loads(status_path.read_text(encoding="utf-8"))
    csv_paths = (
        audit_path,
        metrics_path,
        comparison_dir / figures.SOURCE_SUMMARY_FILENAME,
        paired_audit_path,
        paired_intervals_path,
    )
    status.update(
        {
            "audit_csv_sha256": sha256_file(audit_path),
            "csv_sha256": {path.name: sha256_file(path) for path in csv_paths},
            "validation_mode": validation_mode,
            "status": "complete",
        }
    )
    status_path.write_text(json.dumps(status), encoding="utf-8")


def _capture_saved_figure(
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, object]:
    captured: dict[str, object] = {}

    def capture(fig: object, output_dir: Path, stem: str) -> list[Path]:
        captured.update({"figure": fig, "output_dir": output_dir, "stem": stem})
        return []

    monkeypatch.setattr(figures, "_save_figure_pair", capture)
    return captured


def _start_ap_plot_frame() -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for split in figures.SPLIT_STRATEGIES:
        for label, lift in (("Logistic regression", 2.0), ("LightGBM", 3.0)):
            for horizon_index in range(len(matrix.START_TARGET_COLUMNS)):
                prevalence = 0.01 * (horizon_index + 1)
                rows.append(
                    {
                        "figure_id": figures.FIGURE_IDS["start_ap"],
                        "split_strategy": split,
                        "candidate_label": label,
                        "horizon_index": horizon_index,
                        "value": prevalence * lift,
                        "reference_value": prevalence,
                    }
                )
    return pd.DataFrame(rows)


def _persistence_plot_frame() -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for split in figures.SPLIT_STRATEGIES:
        cluster_count = 65 if split == "time" else 14
        few_clusters = split == "resource_eic"
        for horizon_index in range(len(matrix.START_TARGET_COLUMNS)):
            difference = 0.01 * (horizon_index + 1)
            mcc_difference = 0.015 * (horizon_index + 1)
            rows.append(
                {
                    "figure_id": figures.FIGURE_IDS["persistence"],
                    "split_strategy": split,
                    "metric": "raw_average_precision",
                    "horizon_index": horizon_index,
                    "value": difference,
                    "candidate_value": 0.2 + difference,
                    "reference_value": 0.2,
                    "inference_interval_included": True,
                    "ci_lower": difference - 0.004,
                    "ci_upper": difference + 0.004,
                    "confidence_level": 0.95,
                    "cluster_count": cluster_count,
                    "few_clusters": few_clusters,
                }
            )
            rows.append(
                {
                    "figure_id": figures.FIGURE_IDS["persistence"],
                    "split_strategy": split,
                    "metric": "matthews_corrcoef",
                    "horizon_index": horizon_index,
                    "value": mcc_difference,
                    "candidate_value": 0.4 + mcc_difference,
                    "reference_value": 0.4,
                    "inference_interval_included": True,
                    "ci_lower": mcc_difference - 0.008,
                    "ci_upper": mcc_difference + 0.008,
                    "confidence_level": 0.95,
                    "cluster_count": cluster_count,
                    "few_clusters": few_clusters,
                }
            )
            rows.append(
                {
                    "figure_id": figures.FIGURE_IDS["persistence"],
                    "split_strategy": split,
                    "metric": "f1_class_1",
                    "horizon_index": horizon_index,
                    "value": 99.0,
                    "candidate_value": 99.0,
                    "reference_value": 0.0,
                    "inference_interval_included": False,
                    "ci_lower": np.nan,
                    "ci_upper": np.nan,
                    "confidence_level": np.nan,
                    "cluster_count": np.nan,
                    "few_clusters": np.nan,
                }
            )
    return pd.DataFrame(rows)


def _smard_forest_plot_frame() -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for target_group, figure_id in (
        ("start", figures.FIGURE_IDS["smard_start"]),
        ("active", figures.FIGURE_IDS["smard_active"]),
    ):
        for split in figures.SPLIT_STRATEGIES:
            cluster_count = 65 if split == "time" else 14
            few_clusters = split == "resource_eic"
            for horizon_index in range(len(matrix.START_TARGET_COLUMNS)):
                difference = 0.002 * (horizon_index - 4)
                rows.append(
                    {
                        "figure_id": figure_id,
                        "target_group": target_group,
                        "split_strategy": split,
                        "metric": "raw_average_precision",
                        "horizon_index": horizon_index,
                        "value": difference,
                        "inference_interval_included": True,
                        "ci_lower": difference - 0.003,
                        "ci_upper": difference + 0.003,
                        "confidence_level": 0.95,
                        "cluster_count": cluster_count,
                        "few_clusters": few_clusters,
                    }
                )
    return pd.DataFrame(rows)


def test_streaming_pair_check_requires_exact_ordered_identity(tmp_path: Path) -> None:
    default_spec = _default_spec()
    tuned_spec = replace(
        default_spec,
        run_variant=DOWNSAMPLED_OPTUNA_RUN_VARIANT,
    )
    default = _write_run(tmp_path / "matching" / "runs", default_spec)
    tuned = _write_run(tmp_path / "matching" / "runs", tuned_spec)

    row_count, digest = figures.compare_prediction_identity_streaming(
        default,
        tuned,
        batch_rows=2,
    )

    assert row_count == 6
    assert len(digest) == 64

    retained_root = tmp_path / "retained" / "runs"
    retained_default_frame = _prediction_frame(default_spec)
    retained_tuned_frame = _prediction_frame(tuned_spec)
    for frame in (retained_default_frame, retained_tuned_frame):
        frame["test_predictions_contract_version"] = (
            matrix.RETAINED_TEST_PREDICTIONS_CONTRACT_VERSION
        )
    retained_default = _write_run(
        retained_root,
        default_spec,
        predictions=retained_default_frame,
    )
    retained_tuned = _write_run(
        retained_root,
        tuned_spec,
        predictions=retained_tuned_frame,
    )
    retained_rows, retained_digest = figures.compare_prediction_identity_streaming(
        retained_default,
        retained_tuned,
        batch_rows=2,
    )
    assert retained_rows == row_count
    assert retained_digest == digest

    mismatched_root = tmp_path / "mismatched" / "runs"
    mismatched_default = _write_run(mismatched_root, default_spec)
    reordered = (
        _prediction_frame(tuned_spec).iloc[[1, 0, 2, 3, 4, 5]].reset_index(drop=True)
    )
    mismatched_tuned = _write_run(
        mismatched_root,
        tuned_spec,
        predictions=reordered,
    )
    with pytest.raises(figures.ThesisResultFigureError, match="identical ordered"):
        figures.compare_prediction_identity_streaming(
            mismatched_default,
            mismatched_tuned,
            batch_rows=3,
        )


def test_sensitivity_validation_rejects_manifest_hash_mismatch(tmp_path: Path) -> None:
    spec = _default_spec()
    evidence = _write_run(tmp_path / "runs", spec)
    evidence.metrics_path.write_text(
        evidence.metrics_path.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )

    with pytest.raises(Exception, match="SHA-256|hash|changed|modified"):
        figures._validate_sensitivity_run(spec, runs_root=tmp_path / "runs")


def test_exact_population_digest_requires_matching_strict_identity() -> None:
    digest = "c" * 64
    candidate = pd.Series(
        {
            "run_id": "candidate",
            "n_samples": 6,
            "positive_samples": 3,
            "positive_share": 0.5,
            "test_population_digest": digest,
        }
    )
    reference = candidate.copy()
    reference["run_id"] = "reference"

    assert figures._exact_test_population_digest(candidate, reference) == digest

    missing = reference.copy()
    missing["test_population_digest"] = ""
    with pytest.raises(figures.ThesisResultFigureError, match="strict test-population"):
        figures._exact_test_population_digest(candidate, missing)

    mismatched = reference.copy()
    mismatched["test_population_digest"] = "d" * 64
    with pytest.raises(figures.ThesisResultFigureError, match="different validated"):
        figures._exact_test_population_digest(candidate, mismatched)


@pytest.mark.parametrize(
    ("spec_factory", "comparison_kind"),
    (
        (_persistence_specs, "lightgbm_vs_persistence"),
        (_smard_specs, "smard_vs_paired_baseline"),
    ),
    ids=("persistence", "smard"),
)
@pytest.mark.parametrize(
    "metric",
    ("raw_average_precision", "matthews_corrcoef"),
    ids=("raw-ap", "mcc"),
)
def test_paired_metric_metadata_preserves_few_cluster_warning(
    spec_factory: Callable[[], tuple[matrix.ModelRunSpec, matrix.ModelRunSpec]],
    comparison_kind: str,
    metric: str,
) -> None:
    candidate, reference = spec_factory()
    comparison_id = f"{candidate.run_id}:vs:{reference.run_id}"
    interval = pd.DataFrame(
        [
            {
                "comparison_id": comparison_id,
                "comparison_kind": comparison_kind,
                "candidate_run_id": candidate.run_id,
                "reference_run_id": reference.run_id,
                "split_strategy": candidate.split_strategy,
                "target_column": candidate.target_column,
                "metric": metric,
                "metric_input": (
                    "selected_prediction"
                    if metric == "matthews_corrcoef"
                    else "raw_probability"
                ),
                "candidate_decision_threshold": 0.35,
                "reference_decision_threshold": 0.65,
                "candidate_predicted_positive_count": 4,
                "reference_predicted_positive_count": 2,
                "decision_rule_scope": (
                    "persisted_fixed_per_run_no_reselection"
                    if metric == "matthews_corrcoef"
                    else "not_applicable_raw_ranking_metric"
                ),
                "row_count": 6,
                "positive_count": 3,
                "negative_count": 3,
                "candidate_value": 0.8,
                "reference_value": 0.7,
                "difference": 0.1,
                "ci_lower": 0.04,
                "ci_upper": 0.16,
                "standard_error": 0.03,
                "confidence_level": 0.95,
                "cluster_count": 14,
                "few_clusters": True,
                "cluster_unit": "resource_group_id",
                "inference_method": ("paired_cluster_multiplier_influence_function"),
                "inference_scope": "conditional_on_fixed_models",
                "dependence_scope": "within_cluster",
                "multiplier_distribution": "rademacher",
                "multiplier_draws": 9999,
                "random_seed": 7,
            }
        ]
    )
    audit = pd.DataFrame(
        [
            {
                "comparison_id": comparison_id,
                "candidate_run_id": candidate.run_id,
                "reference_run_id": reference.run_id,
                "split_strategy": candidate.split_strategy,
                "target_column": candidate.target_column,
                "row_count": 6,
                "cluster_count": 14,
                "key_contract": "exact_resource_eic_timestamp_identity",
                "target_contract": "exact_binary_target_identity",
                "cluster_contract": "exact_resource_group_id_identity",
            }
        ]
    )
    source = figures.ComparisonSource(
        information_set=figures.INFORMATION_SET,
        state="final",
        metrics=pd.DataFrame(),
        audit=pd.DataFrame(),
        status={},
        source_hashes={},
        paired_audit=audit,
        paired_intervals=interval,
    )
    population = pd.Series(
        {
            "run_id": candidate.run_id,
            "n_samples": 6,
            "positive_samples": 3,
            "positive_share": 0.5,
            "test_population_digest": "e" * 64,
        }
    )
    reference_population = population.copy()
    reference_population["run_id"] = reference.run_id

    metadata = figures._paired_metric_interval_metadata(
        source,
        candidate,
        reference,
        metric=metric,
        candidate_row=population,
        reference_row=reference_population,
        candidate_value=0.8,
        reference_value=0.7,
    )

    assert metadata["inference_interval_included"] is True
    assert metadata["confidence_level"] == pytest.approx(0.95)
    assert metadata["cluster_count"] == 14
    assert metadata["few_clusters"] is True
    assert metadata["metric_input"] == (
        "selected_prediction" if metric == "matthews_corrcoef" else "raw_probability"
    )
    assert metadata["ci_lower"] == pytest.approx(0.04)
    assert metadata["ci_upper"] == pytest.approx(0.16)


def test_start_ap_uses_unconnected_points_and_prevalence_lift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_saved_figure(monkeypatch)

    paths = figures._plot_start_average_precision(
        _start_ap_plot_frame(),
        output_dir=tmp_path,
        provisional=False,
    )

    assert paths == []
    assert captured["stem"] == figures.FIGURE_IDS["start_ap"]
    figure = captured["figure"]
    assert hasattr(figure, "axes")
    axes = np.asarray(figure.axes, dtype=object).reshape(2, 2)
    for axis in axes[0, :]:
        assert len(axis.lines) == 0
        assert len(axis.collections) == 3
    for axis in axes[1, :]:
        assert len(axis.lines) == 1
        assert len(axis.collections) == 2
    logistic_lift = np.asarray(axes[1, 0].collections[0].get_offsets())[:, 1]
    lightgbm_lift = np.asarray(axes[1, 0].collections[1].get_offsets())[:, 1]
    np.testing.assert_allclose(logistic_lift, 2.0)
    np.testing.assert_allclose(lightgbm_lift, 3.0)
    assert axes[0, 0].get_ylim() == pytest.approx(axes[0, 1].get_ylim())
    assert axes[1, 0].get_ylim() == pytest.approx(axes[1, 1].get_ylim())
    figures.plt.close(figure)


def test_start_mcc_uses_unconnected_points(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_saved_figure(monkeypatch)
    frame = _start_ap_plot_frame().assign(figure_id=figures.FIGURE_IDS["start_mcc"])

    paths = figures._plot_start_mcc(
        frame,
        output_dir=tmp_path,
        provisional=False,
    )

    assert paths == []
    assert captured["stem"] == figures.FIGURE_IDS["start_mcc"]
    figure = captured["figure"]
    assert hasattr(figure, "axes")
    for axis in figure.axes:
        assert len(axis.lines) == 1
        assert len(axis.collections) == 2
        first_x = np.asarray(axis.collections[0].get_offsets())[:, 0]
        second_x = np.asarray(axis.collections[1].get_offsets())[:, 0]
        assert np.all(first_x < second_x)
    figures.plt.close(figure)


def test_persistence_plot_is_two_by_two_with_shared_row_scales(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_saved_figure(monkeypatch)

    paths = figures._plot_persistence_comparison(
        _persistence_plot_frame(),
        output_dir=tmp_path,
        provisional=False,
    )

    assert paths == []
    assert captured["stem"] == figures.FIGURE_IDS["persistence"]
    figure = captured["figure"]
    assert hasattr(figure, "axes")
    axes = np.asarray(figure.axes, dtype=object).reshape(2, 2)
    assert axes[0, 0].get_ylabel() == "Delta raw AP"
    assert axes[1, 0].get_ylabel() == "Delta MCC\n(selected threshold)"
    assert "cluster sensitivity" in axes[0, 0].get_title()
    assert "paired CI" not in axes[0, 0].get_title()
    assert "few-cluster caution" in axes[0, 1].get_title()
    assert axes[0, 0].get_ylim() == pytest.approx(axes[0, 1].get_ylim())
    assert axes[1, 0].get_ylim() == pytest.approx(axes[1, 1].get_ylim())
    mcc_limits = axes[1, 0].get_ylim()
    assert mcc_limits[0] == pytest.approx(-mcc_limits[1])
    assert 0.16 < mcc_limits[1] < 0.17
    assert all(
        any(
            len(line.get_ydata()) == 2 and np.allclose(line.get_ydata(), [0.0, 0.0])
            for line in axis.lines
        )
        for axis in axes[1, :]
    )
    assert all(
        "F1" not in axis.get_ylabel() and "F1" not in axis.get_title()
        for axis in axes.flat
    )
    assert all(len(axis.collections) == 1 for axis in axes[1, :])
    footer = next(
        text for text in figure.texts if "selected-threshold MCC" in text.get_text()
    )
    suptitle = next(
        text
        for text in figure.texts
        if text.get_text() == "LightGBM versus persistence (full cohort)"
    )
    assert axes[0, 0].title.get_fontsize() == pytest.approx(12.0)
    assert axes[1, 0].xaxis.label.get_fontsize() == pytest.approx(11.5)
    assert axes[1, 0].get_xticklabels()[0].get_fontsize() == pytest.approx(9.5)
    assert suptitle.get_fontsize() == pytest.approx(13.0)
    assert footer.get_fontsize() == pytest.approx(9.5)
    figures.plt.close(figure)


def test_smard_raw_ap_forest_separates_groups_and_marks_few_clusters(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = _capture_saved_figure(monkeypatch)

    paths = figures._plot_smard_raw_ap_forest(
        _smard_forest_plot_frame(),
        output_dir=tmp_path,
        provisional=False,
    )

    assert paths == []
    assert (
        captured["stem"]
        == "lightgbm_smard_vs_paired_baseline_raw_ap_forest"
        == figures.SMARD_RAW_AP_FOREST_STEM
    )
    figure = captured["figure"]
    assert hasattr(figure, "axes")
    axes = np.asarray(figure.axes, dtype=object).reshape(2, 2)
    assert axes[0, 0].get_title().startswith("Start | Chronological split")
    assert axes[1, 0].get_title().startswith("Active | Chronological split")
    assert "cluster sensitivity" in axes[0, 0].get_title()
    assert "paired CI" not in axes[0, 0].get_title()
    assert all(
        "few-cluster caution" in axes[row_index, 1].get_title()
        for row_index in range(2)
    )
    reference_xlim = axes[0, 0].get_xlim()
    assert all(axis.get_xlim() == pytest.approx(reference_xlim) for axis in axes.flat)
    assert axes[0, 0].get_ylabel() == "Look-ahead target window"
    assert axes[1, 0].get_ylabel() == "Look-ahead target window"
    figures.plt.close(figure)


def test_main_provenance_requests_smard_raw_ap_and_mcc_intervals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    monkeypatch.setattr(
        figures,
        "build_start_figure_provenance",
        lambda source, *, runs_root: [],
    )
    monkeypatch.setattr(
        figures,
        "_sample_prevalence_cell",
        lambda *args, **kwargs: {},
    )

    def capture_delta(
        source: figures.ComparisonSource,
        candidate: matrix.ModelRunSpec,
        reference: matrix.ModelRunSpec,
        **kwargs: object,
    ) -> dict[str, object]:
        calls.append(
            {
                "candidate_profile": candidate.model_profile,
                "reference_profile": reference.model_profile,
                **kwargs,
            }
        )
        return {"figure_id": kwargs["figure_id"]}

    monkeypatch.setattr(figures, "_delta_cell", capture_delta)
    source = figures.ComparisonSource(
        information_set=figures.INFORMATION_SET,
        state="final",
        metrics=pd.DataFrame(),
        audit=pd.DataFrame(),
        status={},
        source_hashes={},
        paired_audit=pd.DataFrame(),
        paired_intervals=pd.DataFrame(),
    )

    figures.build_main_figure_provenance(source, runs_root=tmp_path)

    smard_calls = [
        call
        for call in calls
        if call["candidate_profile"] == matrix.MODEL_PROFILE_SMARD
        and call["reference_profile"] == matrix.MODEL_PROFILE_PAIRED_BASELINE
    ]
    assert len(smard_calls) == 108
    for metric in ("raw_average_precision", "matthews_corrcoef"):
        assert (
            sum(
                call["metric"] == metric
                and call["include_strict_paired_interval"] is True
                for call in smard_calls
            )
            == 36
        )
    assert all(
        call["include_strict_paired_interval"] is False
        for call in smard_calls
        if call["metric"] == "brier_multiclass"
    )


def test_provisional_source_is_explicit_and_never_auto_discovered(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    evidence = _write_run(runs_root, _default_spec())
    comparison_dir = tmp_path / "comparison"
    _write_provisional_comparison(comparison_dir, runs_root, evidence)

    with pytest.raises(figures.ThesisResultFigureError, match="allow-incomplete"):
        figures.load_comparison_source(comparison_dir, allow_incomplete=False)

    source = figures.load_comparison_source(comparison_dir, allow_incomplete=True)

    assert source.state == "provisional"
    assert source.metrics["run_id"].tolist() == [_default_spec().run_id]
    with pytest.raises(FileNotFoundError, match="model-matrix metrics"):
        figures.load_comparison_source(
            tmp_path / "another_comparison",
            allow_incomplete=True,
        )


def test_comparison_source_rejects_wrong_information_set(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    evidence = _write_run(runs_root, _default_spec())
    comparison_dir = tmp_path / "comparison"
    _write_provisional_comparison(comparison_dir, runs_root, evidence)
    status_path = comparison_dir / figures.SOURCE_AUDIT_STATUS_FILENAME
    status = json.loads(status_path.read_text(encoding="utf-8"))
    status["information_set"] = "known_futures"
    status_path.write_text(json.dumps(status), encoding="utf-8")

    with pytest.raises(figures.ThesisResultFigureError, match="information_set"):
        figures.load_comparison_source(comparison_dir, allow_incomplete=True)


def test_comparison_source_rejects_audit_csv_hash_mismatch(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    evidence = _write_run(runs_root, _default_spec())
    comparison_dir = tmp_path / "comparison"
    _write_provisional_comparison(comparison_dir, runs_root, evidence)
    audit_path = comparison_dir / figures.SOURCE_AUDIT_FILENAME
    audit_path.write_bytes(audit_path.read_bytes() + b"\n")

    with pytest.raises(figures.ThesisResultFigureError, match="audit_csv_sha256"):
        figures.load_comparison_source(comparison_dir, allow_incomplete=True)


def test_final_comparison_source_accepts_one_exact_bound_csv_generation(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    evidence = _write_run(runs_root, _default_spec())
    comparison_dir = tmp_path / "comparison"
    _write_final_comparison(comparison_dir, runs_root, evidence)

    source = figures.load_comparison_source(
        comparison_dir,
        allow_incomplete=False,
    )

    assert source.state == "final"
    assert {
        Path(path).name for path in source.source_hashes if Path(path).suffix == ".csv"
    } == set(figures.FINAL_SOURCE_CSV_FILENAMES)


def test_final_comparison_source_accepts_only_exact_retained_validation_mode(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    evidence = _write_run(runs_root, _default_spec())
    comparison_dir = tmp_path / "comparison"
    _write_final_comparison(
        comparison_dir,
        runs_root,
        evidence,
        validation_mode=matrix.RETAINED_HISTORICAL_VALIDATION_MODE,
    )

    source = figures.load_comparison_source(
        comparison_dir,
        allow_incomplete=False,
    )

    assert source.state == "final"
    assert source.status["validation_mode"] == (
        matrix.RETAINED_HISTORICAL_VALIDATION_MODE
    )

    status_path = comparison_dir / figures.SOURCE_AUDIT_STATUS_FILENAME
    status = json.loads(status_path.read_text(encoding="utf-8"))
    status["validation_mode"] = f"{matrix.RETAINED_HISTORICAL_VALIDATION_MODE}_extra"
    status_path.write_text(json.dumps(status), encoding="utf-8")
    with pytest.raises(figures.ThesisResultFigureError, match="accepted final"):
        figures.load_comparison_source(comparison_dir, allow_incomplete=False)


@pytest.mark.parametrize(
    "filename",
    (
        figures.SOURCE_METRICS_FILENAME,
        figures.SOURCE_SUMMARY_FILENAME,
        figures.SOURCE_PAIRED_AUDIT_FILENAME,
        figures.SOURCE_PAIRED_INTERVALS_FILENAME,
    ),
)
def test_final_comparison_source_rejects_tampered_bound_csv(
    filename: str,
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    evidence = _write_run(runs_root, _default_spec())
    comparison_dir = tmp_path / "comparison"
    _write_final_comparison(comparison_dir, runs_root, evidence)
    path = comparison_dir / filename
    path.write_bytes(path.read_bytes() + b"\n")

    with pytest.raises(figures.ThesisResultFigureError, match="csv_sha256"):
        figures.load_comparison_source(comparison_dir, allow_incomplete=False)


def test_final_comparison_source_rejects_cross_generation_metrics_mix(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    evidence = _write_run(runs_root, _default_spec())
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    _write_final_comparison(
        first_dir,
        runs_root,
        evidence,
        raw_average_precision=0.8,
    )
    _write_final_comparison(
        second_dir,
        runs_root,
        evidence,
        raw_average_precision=0.7,
    )
    first_metrics = first_dir / figures.SOURCE_METRICS_FILENAME
    second_metrics = second_dir / figures.SOURCE_METRICS_FILENAME
    first_metrics.write_bytes(second_metrics.read_bytes())

    with pytest.raises(figures.ThesisResultFigureError, match="csv_sha256"):
        figures.load_comparison_source(first_dir, allow_incomplete=False)


def test_incomplete_workflow_publishes_gaps_and_atomic_provenance(
    tmp_path: Path,
) -> None:
    runs_root = tmp_path / "runs"
    evidence = _write_run(runs_root, _default_spec())
    comparison_dir = tmp_path / "comparison"
    _write_provisional_comparison(comparison_dir, runs_root, evidence)
    output_dir = tmp_path / "figures"

    paths = figures.generate_thesis_result_figures(
        runs_root=runs_root,
        comparison_dir=comparison_dir,
        output_dir=output_dir,
        allow_incomplete=True,
        prediction_batch_rows=2,
    )

    assert all((output_dir / f"{stem}.png").is_file() for stem in figures.FIGURE_STEMS)
    assert all((output_dir / f"{stem}.pdf").is_file() for stem in figures.FIGURE_STEMS)
    assert (output_dir / f"{figures.SMARD_RAW_AP_FOREST_STEM}.png").is_file()
    assert (output_dir / f"{figures.SMARD_RAW_AP_FOREST_STEM}.pdf").is_file()
    status = json.loads(paths["provenance_json"].read_text(encoding="utf-8"))
    provenance = pd.read_csv(paths["provenance_csv"])
    assert status["status"] == "provisional"
    assert status["inference_intervals_included"] is False
    assert status["no_pegel_sensitivity_included"] is True
    assert status["missing_cells"] > 0
    sensitivity = provenance.loc[
        provenance["figure_id"] == figures.FIGURE_IDS["sensitivity"]
    ]
    assert len(sensitivity) == 27
    assert sensitivity["value"].isna().all()
    persistence_ap = provenance.loc[
        (provenance["figure_id"] == figures.FIGURE_IDS["persistence"])
        & (provenance["metric"] == "raw_average_precision")
    ]
    assert len(persistence_ap) == 18
    assert not persistence_ap["inference_interval_included"].astype(bool).any()
    no_pegel = provenance.loc[
        provenance["figure_id"].isin(
            (
                figures.FIGURE_IDS["no_pegel_start"],
                figures.FIGURE_IDS["no_pegel_active"],
            )
        )
    ]
    assert len(no_pegel) == 108
    assert no_pegel["value"].isna().all()
    assert f"{figures.SMARD_RAW_AP_FOREST_STEM}.png" in status["artifact_sha256"]
    assert f"{figures.SMARD_RAW_AP_FOREST_STEM}.pdf" in status["artifact_sha256"]
    assert not list(output_dir.glob("*.tmp"))


def test_known_futures_preview_omits_known_at_t_optuna_panel(tmp_path: Path) -> None:
    runs_root = tmp_path / "known_futures" / "runs"
    evidence = _write_run(
        runs_root,
        _default_spec(),
        information_set="known_futures",
    )
    comparison_dir = tmp_path / "known_futures" / "comparison"
    _write_provisional_comparison(
        comparison_dir,
        runs_root,
        evidence,
        information_set="known_futures",
    )
    output_dir = tmp_path / "known_futures" / "figures"

    paths = figures.generate_thesis_result_figures(
        runs_root=runs_root,
        comparison_dir=comparison_dir,
        output_dir=output_dir,
        information_set="known_futures",
        allow_incomplete=True,
    )

    status = json.loads(paths["provenance_json"].read_text(encoding="utf-8"))
    assert status["figure_set"] == "start_preview"
    assert status["optuna_sensitivity_included"] is False
    assert status["no_pegel_sensitivity_included"] is False
    assert status["expected_cells"] == 72
    assert status["missing_cells"] == 70
    assert (output_dir / "baseline_start_average_precision.png").is_file()
    assert (output_dir / "baseline_start_mcc.pdf").is_file()
    assert not (output_dir / "lightgbm_downsampled_optuna_start_deltas.png").exists()
    assert not (
        output_dir / "lightgbm_no_pegel_vs_full_baseline_start_deltas.png"
    ).exists()
