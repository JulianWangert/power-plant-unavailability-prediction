from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from model.analyze_ml_models import evaluate_historical_rate_benchmark as benchmark
from model.analyze_ml_models.evaluate_model_matrix import _test_population_digest


def _synthetic_metrics() -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for cohort in ("full", "paired"):
        for split_strategy in benchmark.SPLIT_STRATEGY_CHOICES:
            for horizon_index, target_column in enumerate(
                benchmark.START_TARGET_COLUMNS
            ):
                rows.append(
                    {
                        "cohort": cohort,
                        "split_strategy": split_strategy,
                        "target_column": target_column,
                        "population_identity_validated": True,
                        "raw_average_precision": 0.08,
                        "matthews_corrcoef": 0.12,
                        "positive_share": 0.02,
                        "decision_threshold": 0.03,
                        "broad_lightgbm_raw_average_precision": 0.10,
                        "compact_lightgbm_raw_average_precision": 0.09,
                        "rate_minus_broad_raw_average_precision": -0.02,
                        "rate_minus_compact_raw_average_precision": -0.01,
                        "rate_minus_broad_matthews_corrcoef": -0.03,
                        "rate_minus_compact_matthews_corrcoef": -0.02,
                        "history_kappa": benchmark.DEFAULT_HISTORY_KAPPA,
                        "model_data_batch_id": "batch-1",
                        "model_data_manifest_sha256": "a" * 64,
                        "reference_benchmark_csv": "reference.csv",
                        "reference_benchmark_csv_sha256": "b" * 64,
                        "reference_benchmark_metadata_json": "reference.json",
                        "reference_benchmark_metadata_sha256": "c" * 64,
                        "horizon_index": horizon_index,
                        "sensitivity_confidence_level": 0.95,
                        "sensitivity_cluster_count": 8,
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
                        "rate_minus_broad_raw_average_precision_interval_difference": -0.02,
                        "rate_minus_broad_raw_average_precision_ci_lower": -0.03,
                        "rate_minus_broad_raw_average_precision_ci_upper": -0.01,
                        "rate_minus_broad_raw_average_precision_standard_error": 0.005,
                        "rate_minus_compact_raw_average_precision_interval_difference": -0.01,
                        "rate_minus_compact_raw_average_precision_ci_lower": -0.02,
                        "rate_minus_compact_raw_average_precision_ci_upper": 0.0,
                        "rate_minus_compact_raw_average_precision_standard_error": 0.005,
                        "rate_minus_broad_matthews_corrcoef_interval_difference": -0.03,
                        "rate_minus_broad_matthews_corrcoef_ci_lower": -0.04,
                        "rate_minus_broad_matthews_corrcoef_ci_upper": -0.02,
                        "rate_minus_broad_matthews_corrcoef_standard_error": 0.005,
                        "rate_minus_compact_matthews_corrcoef_interval_difference": -0.02,
                        "rate_minus_compact_matthews_corrcoef_ci_lower": -0.03,
                        "rate_minus_compact_matthews_corrcoef_ci_upper": -0.01,
                        "rate_minus_compact_matthews_corrcoef_standard_error": 0.005,
                    }
                )
    return pd.DataFrame(rows)


def _write_reference_source(tmp_path: Path) -> tuple[Path, Path]:
    rows: list[dict[str, object]] = []
    profiles = {
        "full": ("baseline", "calendar_history"),
        "paired": ("paired_baseline", "paired_calendar_history"),
    }
    for information_set in ("known_at_t", "known_futures"):
        for cohort, (baseline_profile, compact_profile) in profiles.items():
            for split_strategy in benchmark.SPLIT_STRATEGY_CHOICES:
                for target_column in benchmark.START_TARGET_COLUMNS:
                    rows.append(
                        {
                            "information_set": information_set,
                            "cohort": cohort,
                            "model_family": "lightgbm",
                            "calendar_history_profile": compact_profile,
                            "baseline_profile": baseline_profile,
                            "run_variant": "default",
                            "split_strategy": split_strategy,
                            "target_column": target_column,
                            "n_samples": 100,
                            "positive_samples": 10,
                            "negative_samples": 90,
                            "resource_count": 8,
                            "resource_group_count": 8,
                            "test_population_digest": "a" * 64,
                            "population_identity_validated": True,
                            "model_data_batch_id": "batch-1",
                            "model_data_manifest_sha256": "b" * 64,
                            "baseline_run_generation_id": "c" * 32,
                            "calendar_history_run_generation_id": "d" * 32,
                            "baseline_input_signature_digest": "e" * 64,
                            "calendar_history_input_signature_digest": "e" * 64,
                            "baseline_prediction_path": "baseline.parquet",
                            "baseline_prediction_sha256": "f" * 64,
                            "calendar_history_prediction_path": "compact.parquet",
                            "calendar_history_prediction_sha256": "1" * 64,
                            "baseline_raw_average_precision": 0.10,
                            "calendar_history_raw_average_precision": 0.11,
                            "baseline_selected_threshold_mcc": 0.20,
                            "calendar_history_selected_threshold_mcc": 0.21,
                        }
                    )
    metrics_csv = tmp_path / "reference.csv"
    metadata_json = tmp_path / "reference.json"
    pd.DataFrame(rows).to_csv(metrics_csv, index=False)
    metadata_json.write_text(
        json.dumps(
            {
                "status": "final",
                "contract_version": benchmark.REFERENCE_CONTRACT_VERSION,
                "row_count": benchmark.EXPECTED_REFERENCE_CELL_COUNT,
                "metrics_csv_sha256": benchmark.sha256_file(metrics_csv),
                "pairing_contract": {"population_identity_validated": True},
            }
        ),
        encoding="utf-8",
    )
    return metrics_csv, metadata_json


def test_smoothed_historical_rate_uses_group_prior_and_counts() -> None:
    scores = benchmark.smoothed_historical_rate(
        positive_count=np.array([0, 1]),
        exposure_count=np.array([0, 4]),
        group_prior=np.array([0.1, 0.1]),
        kappa=10.0,
    )

    np.testing.assert_allclose(scores, np.array([0.1, 2.0 / 14.0]))


def test_smoothed_historical_rate_rejects_invalid_counts() -> None:
    with pytest.raises(ValueError, match="cannot exceed"):
        benchmark.smoothed_historical_rate(2, 1, 0.1)


def test_causal_history_releases_only_after_window_end() -> None:
    state = benchmark.CausalHistoryState(resource_count=2)
    state.schedule(
        window_end_ns=10,
        resources=np.array([0, 1]),
        target=np.array([1, 0]),
    )

    state.release_before(10)
    np.testing.assert_array_equal(state.exposure_count, np.array([0, 0]))

    state.release_before(11)
    np.testing.assert_array_equal(state.exposure_count, np.array([1, 1]))
    np.testing.assert_array_equal(state.positive_count, np.array([1, 0]))


def test_normalize_timestamp_converts_arrow_microseconds_to_nanoseconds() -> None:
    frame = pd.DataFrame(
        {
            "timestamp": pd.Series(
                pd.array(
                    ["2023-01-01T00:00:00Z"],
                    dtype="datetime64[us, UTC]",
                )
            )
        }
    )

    timestamp_ns = benchmark._normalize_timestamp(frame)

    assert str(frame["timestamp"].dtype) == "datetime64[ns, UTC]"
    assert timestamp_ns[0] == pd.Timestamp("2023-01-01T00:00:00Z").value


def test_missing_technology_uses_pooled_prior_even_when_seen_in_fit() -> None:
    prior = benchmark.PriorRates(
        technology_rates={"Gas": 0.2},
        pooled_rate=0.1,
        positive_count=1,
        exposure_count=10,
    )
    technology = benchmark._technology_values(
        pd.Series(["Gas", None, "  ", "Unknown"])
    )

    rates = benchmark._prior_values(technology, prior)

    np.testing.assert_allclose(rates, np.array([0.2, 0.1, 0.1, 0.1]))


def test_chunked_population_digest_matches_retained_prediction_digest() -> None:
    population = pd.DataFrame(
        {
            "resource_eic": ["A", "B", "A"],
            "timestamp": pd.to_datetime(
                ["2023-01-01T00:00Z", "2023-01-01T00:00Z", "2023-01-01T01:00Z"],
                utc=True,
            ),
            "resource_group_id": ["A", "B", "A"],
            "target": np.array([0, 1, 0], dtype=np.int8),
        }
    )
    digest = benchmark.CanonicalPopulationBuffer()
    for start, stop in ((0, 2), (2, 3)):
        chunk = population.iloc[start:stop]
        digest.append(
            resources=chunk["resource_eic"].to_numpy(object),
            timestamps=chunk["timestamp"],
            resource_groups=chunk["resource_group_id"].to_numpy(object),
            target=chunk["target"].to_numpy(np.int8),
        )

    canonical = population.sort_values(
        ["resource_eic", "timestamp"], kind="mergesort"
    ).reset_index(drop=True)
    assert digest.hexdigest() == _test_population_digest(canonical)


def test_score_buffer_canonicalizes_test_scores_by_resource() -> None:
    buffer = benchmark.ScoreBuffer(canonical_by_resource=True)
    buffer.append(
        np.array([0.2, 0.8]),
        np.array([0, 1], dtype=np.int8),
        resources=np.array(["B", "A"]),
    )
    buffer.append(
        np.array([0.3]),
        np.array([1], dtype=np.int8),
        resources=np.array(["B"]),
    )

    scores, target = buffer.arrays()

    np.testing.assert_allclose(scores, np.array([0.8, 0.2, 0.3]))
    np.testing.assert_array_equal(target, np.array([1, 0, 1], dtype=np.int8))


def test_output_writer_records_complete_scope_and_hash(tmp_path: Path) -> None:
    output_csv = tmp_path / "historical_rate.csv"
    metadata_json = tmp_path / "historical_rate.json"

    outputs = benchmark.write_outputs(
        _synthetic_metrics(),
        output_csv=output_csv,
        metadata_json=metadata_json,
    )

    assert outputs == (output_csv, metadata_json)
    metadata = json.loads(metadata_json.read_text(encoding="utf-8"))
    assert metadata["status"] == "final"
    assert metadata["row_count"] == benchmark.EXPECTED_CELL_COUNT == 36
    assert metadata["scope"]["cohorts"] == ["full", "paired"]
    assert metadata["scope"]["information_set_invariant_score"] is True
    assert metadata["conditional_resource_cluster_sensitivity"][
        "metric_interval_count"
    ] == 144
    assert metadata["direction_counts"]["raw_average_precision"]["broad"] == {
        "rate_higher": 0,
        "rate_lower": 36,
        "tied": 0,
    }
    assert len(metadata["metrics_csv_sha256"]) == 64


def test_output_validation_rejects_missing_cell() -> None:
    metrics = _synthetic_metrics().iloc[:-1].copy()

    with pytest.raises(benchmark.HistoricalRateBenchmarkError, match="35 instead of 36"):
        benchmark._validate_metrics(metrics)


def test_output_validation_rejects_noncanonical_kappa() -> None:
    metrics = _synthetic_metrics()
    metrics.loc[0, "history_kappa"] = 100.0

    with pytest.raises(benchmark.HistoricalRateBenchmarkError, match="fixed kappa=8760"):
        benchmark._validate_metrics(metrics)


def test_cli_does_not_offer_kappa_tuning() -> None:
    parser = benchmark.build_argument_parser()

    with pytest.raises(SystemExit):
        parser.parse_args(["--kappa", "100"])


def test_reference_loader_accepts_exact_hash_bound_matrix(tmp_path: Path) -> None:
    metrics_csv, metadata_json = _write_reference_source(tmp_path)

    source = benchmark.load_reference_benchmark_source(
        metrics_csv,
        metadata_json,
    )

    assert len(source.metrics) == benchmark.EXPECTED_REFERENCE_CELL_COUNT == 72
    assert source.metrics_sha256 == benchmark.sha256_file(metrics_csv)


def test_reference_loader_rejects_csv_changed_after_metadata(tmp_path: Path) -> None:
    metrics_csv, metadata_json = _write_reference_source(tmp_path)
    metrics_csv.write_text(
        metrics_csv.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )

    with pytest.raises(
        benchmark.HistoricalRateBenchmarkError,
        match="final hash-bound 72-cell export",
    ):
        benchmark.load_reference_benchmark_source(metrics_csv, metadata_json)
