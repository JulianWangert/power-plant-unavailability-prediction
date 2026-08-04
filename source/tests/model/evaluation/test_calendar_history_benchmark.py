from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from model.analyze_ml_models import evaluate_calendar_history_benchmark as benchmark


def _synthetic_output_frame() -> pd.DataFrame:
    rows = []
    for information_set in benchmark.INFORMATION_SET_CHOICES:
        for (
            calendar_history_profile,
            baseline_profile,
            cohort,
        ) in benchmark.PROFILE_COMPARISONS:
            for split_strategy in benchmark.SPLIT_STRATEGY_CHOICES:
                for horizon_index, target_column in enumerate(
                    benchmark.START_TARGET_COLUMNS
                ):
                    improved = split_strategy == "resource_eic"
                    ap_delta = 0.001 if improved else -0.001
                    mcc_delta = 0.002
                    brier_delta = -0.0001
                    rows.append(
                        {
                            "information_set": information_set,
                            "cohort": cohort,
                            "calendar_history_profile": calendar_history_profile,
                            "baseline_profile": baseline_profile,
                            "split_strategy": split_strategy,
                            "target_column": target_column,
                            "horizon_index": horizon_index,
                            "population_identity_validated": True,
                            "model_data_batch_id": "batch-1",
                            "model_data_manifest_sha256": "a" * 64,
                            "baseline_run_generation_id": (
                                f"baseline-{information_set}-{cohort}-{horizon_index}"
                            ),
                            "calendar_history_run_generation_id": (
                                f"calendar-{information_set}-{cohort}-"
                                f"{split_strategy}-{horizon_index}"
                            ),
                            "baseline_prediction_path": (
                                f"baseline/{information_set}/{cohort}/"
                                f"{split_strategy}/{horizon_index}.parquet"
                            ),
                            "baseline_prediction_sha256": "b" * 64,
                            "calendar_history_prediction_path": (
                                f"calendar/{information_set}/{cohort}/"
                                f"{split_strategy}/{horizon_index}.parquet"
                            ),
                            "calendar_history_prediction_sha256": "c" * 64,
                            "baseline_raw_average_precision": 0.10,
                            "calendar_history_raw_average_precision": (0.10 + ap_delta),
                            "raw_average_precision_delta": ap_delta,
                            "raw_average_precision_direction": (
                                "improved" if improved else "degraded"
                            ),
                            "baseline_selected_threshold_mcc": 0.20,
                            "calendar_history_selected_threshold_mcc": 0.202,
                            "selected_threshold_mcc_delta": mcc_delta,
                            "selected_threshold_mcc_direction": "improved",
                            "baseline_calibrated_two_class_brier": 0.01,
                            "calendar_history_calibrated_two_class_brier": 0.0099,
                            "calibrated_two_class_brier_delta": brier_delta,
                            "calibrated_two_class_brier_direction": "improved",
                            "paired_comparison_id": (
                                f"compact-vs-broad-{information_set}-{cohort}-"
                                f"{split_strategy}-{horizon_index}"
                            ),
                            "sensitivity_confidence_level": 0.95,
                            "sensitivity_cluster_count": 20,
                            "sensitivity_few_clusters": True,
                            "sensitivity_cluster_unit": "resource_group_id",
                            "sensitivity_inference_method": (
                                "paired_cluster_multiplier_influence_function"
                            ),
                            "sensitivity_inference_scope": "fixed_fitted_models",
                            "sensitivity_dependence_scope": (
                                "arbitrary_within_resource_group"
                            ),
                            "sensitivity_multiplier_distribution": "rademacher",
                            "sensitivity_multiplier_draws": 9_999,
                            "paired_key_contract": "exact_keys",
                            "paired_target_contract": "exact_targets",
                            "paired_cluster_contract": "exact_clusters",
                            "raw_average_precision_ci_lower": ap_delta - 0.0005,
                            "raw_average_precision_ci_upper": ap_delta + 0.0005,
                            "raw_average_precision_standard_error": 0.00025,
                            "raw_average_precision_random_seed": 11,
                            "raw_average_precision_interval_difference": ap_delta,
                            "selected_threshold_mcc_ci_lower": mcc_delta - 0.001,
                            "selected_threshold_mcc_ci_upper": mcc_delta + 0.001,
                            "selected_threshold_mcc_standard_error": 0.0005,
                            "selected_threshold_mcc_random_seed": 12,
                            "selected_threshold_mcc_interval_difference": mcc_delta,
                        }
                    )
    return pd.DataFrame(rows)


def test_comparison_cells_cover_exact_72_cell_matrix() -> None:
    cells = benchmark.comparison_cells()

    assert len(cells) == benchmark.EXPECTED_CELL_COUNT == 72
    assert {
        (
            cell.information_set,
            cell.calendar_history.model_profile,
            cell.baseline.model_profile,
            cell.calendar_history.split_strategy,
            cell.calendar_history.target_column,
        )
        for cell in cells
    } == {
        (
            information_set,
            calendar_history_profile,
            baseline_profile,
            split_strategy,
            target_column,
        )
        for information_set in benchmark.INFORMATION_SET_CHOICES
        for (
            calendar_history_profile,
            baseline_profile,
            _cohort,
        ) in benchmark.PROFILE_COMPARISONS
        for split_strategy in benchmark.SPLIT_STRATEGY_CHOICES
        for target_column in benchmark.START_TARGET_COLUMNS
    }
    assert {cell.cohort for cell in cells} == {"full", "paired"}


def test_require_complete_grid_fails_before_partial_evaluation(tmp_path: Path) -> None:
    runs_roots = {
        information_set: tmp_path / information_set / "runs"
        for information_set in benchmark.INFORMATION_SET_CHOICES
    }
    with pytest.raises(
        benchmark.CalendarHistoryBenchmarkError,
        match="complete paired grid",
    ):
        benchmark.require_complete_grid(runs_roots)


def test_output_writer_records_direction_counts_and_hashes(tmp_path: Path) -> None:
    metrics = _synthetic_output_frame()
    output_csv = tmp_path / "calendar_history.csv"
    metadata_json = tmp_path / "calendar_history.json"

    outputs = benchmark.write_calendar_history_benchmark_outputs(
        metrics,
        output_csv=output_csv,
        metadata_json=metadata_json,
    )

    assert outputs.metrics_csv == output_csv
    metadata = json.loads(metadata_json.read_text(encoding="utf-8"))
    assert metadata["status"] == "final"
    assert metadata["row_count"] == 72
    assert metadata["scope"]["information_sets"] == list(
        benchmark.INFORMATION_SET_CHOICES
    )
    assert len(metadata["scope"]["profile_comparisons"]) == 2
    assert metadata["calendar_history_predictor_count"] == 18
    assert metadata["calendar_history_minus_cohort_matched_baseline_deltas"] is True
    assert metadata["conditional_resource_cluster_sensitivity"]["cell_count"] == 72
    ap_counts = metadata["direction_counts"]["raw_average_precision"]
    assert ap_counts["overall"] == {"degraded": 36, "improved": 36, "tied": 0}
    assert ap_counts["by_split"]["resource_eic"]["improved"] == 36
    assert ap_counts["by_information_set"]["known_at_t"] == {
        "degraded": 18,
        "improved": 18,
        "tied": 0,
    }
    assert ap_counts["by_cohort"]["paired"] == {
        "degraded": 18,
        "improved": 18,
        "tied": 0,
    }
    assert len(metadata["metrics_csv_sha256"]) == 64


def test_output_validation_rejects_missing_cell() -> None:
    metrics = _synthetic_output_frame().iloc[:-1].copy()

    with pytest.raises(
        benchmark.CalendarHistoryBenchmarkError,
        match="exactly 72",
    ):
        benchmark._validate_output_frame(metrics)


def test_runs_roots_require_both_information_sets(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="exactly the supported information sets"):
        benchmark._normalize_runs_roots({"known_at_t": tmp_path / "runs"})


def test_evaluator_uses_every_information_set_and_cohort_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs_roots = {
        information_set: tmp_path / information_set / "runs"
        for information_set in benchmark.INFORMATION_SET_CHOICES
    }
    audited: list[tuple[str, Path, str]] = []

    monkeypatch.setattr(
        benchmark, "require_complete_grid", lambda *_args, **_kwargs: None
    )
    monkeypatch.setattr(
        benchmark,
        "_validate_official_model_data_profiles",
        lambda *_args, **_kwargs: SimpleNamespace(
            batch_id="batch-1",
            manifest_sha256="a" * 64,
        ),
    )
    monkeypatch.setattr(
        benchmark,
        "_assert_model_data_batch_unchanged",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(benchmark, "sha256_file", lambda _path: "d" * 64)

    def fake_audit(
        spec: benchmark.ModelRunSpec,
        *,
        runs_root: Path,
        information_set: str,
        model_data_batch: object,
    ) -> dict[str, object]:
        del model_data_batch
        cohort = "paired" if "paired" in spec.model_profile else "full"
        audited.append((information_set, runs_root, spec.model_profile))
        population_digest = "-".join(
            (
                information_set,
                cohort,
                spec.split_strategy,
                spec.target_column,
            )
        )
        return {
            "model_data_batch_id": "batch-1",
            "model_data_manifest_sha256": "a" * 64,
            "test_population_digest": population_digest,
            "n_samples": 100,
            "positive_samples": 10,
            "negative_samples": 90,
            "resource_count": 20,
            "cluster_count": 20,
            "predictions_sha256": "d" * 64,
            "raw_average_precision": 0.1,
            "matthews_corrcoef": 0.2,
            "brier_multiclass": 0.01,
            "run_generation_id": (
                f"{information_set}-{spec.model_profile}-{spec.split_strategy}-"
                f"{spec.target_column}"
            ),
            "input_signature_digest": "e" * 64,
            "serialized_runtime_versions": '{"python":"3.14"}',
            "model_version": 8,
            "positive_class_threshold": 0.5,
            "run_manifest_path": "run_manifest.json",
        }

    monkeypatch.setattr(benchmark, "_strict_run_audit", fake_audit)
    monkeypatch.setattr(
        benchmark,
        "_paired_interval_evidence",
        lambda *_args, **_kwargs: {
            "paired_comparison_id": "compact-vs-broad",
            "sensitivity_confidence_level": 0.95,
            "sensitivity_cluster_count": 20,
            "sensitivity_few_clusters": True,
            "sensitivity_cluster_unit": "resource_group_id",
            "sensitivity_inference_method": (
                "paired_cluster_multiplier_influence_function"
            ),
            "sensitivity_inference_scope": "fixed_fitted_models",
            "sensitivity_dependence_scope": "arbitrary_within_resource_group",
            "sensitivity_multiplier_distribution": "rademacher",
            "sensitivity_multiplier_draws": 9_999,
            "paired_key_contract": "exact_keys",
            "paired_target_contract": "exact_targets",
            "paired_cluster_contract": "exact_clusters",
            "raw_average_precision_ci_lower": -0.001,
            "raw_average_precision_ci_upper": 0.001,
            "raw_average_precision_standard_error": 0.0005,
            "raw_average_precision_random_seed": 11,
            "raw_average_precision_interval_difference": 0.0,
            "selected_threshold_mcc_ci_lower": -0.001,
            "selected_threshold_mcc_ci_upper": 0.001,
            "selected_threshold_mcc_standard_error": 0.0005,
            "selected_threshold_mcc_random_seed": 12,
            "selected_threshold_mcc_interval_difference": 0.0,
        },
    )

    metrics = benchmark.evaluate_calendar_history_benchmark(runs_roots)

    assert len(metrics) == benchmark.EXPECTED_CELL_COUNT == 72
    assert len(audited) == 2 * benchmark.EXPECTED_CELL_COUNT
    assert {
        (information_set, runs_root)
        for information_set, runs_root, _model_profile in audited
    } == {
        (information_set, runs_roots[information_set].resolve())
        for information_set in benchmark.INFORMATION_SET_CHOICES
    }
