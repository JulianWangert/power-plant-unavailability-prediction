from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from exploratory_data_analysis.model_inputs import feature_target_correlation
from exploratory_data_analysis.model_inputs.feature_target_correlation import (
    ANALYTICS_TARGET_COLUMNS,
    DatasetConfig,
    StreamingCorrelationAccumulator,
    compute_correlations_from_parquet,
    run_analysis,
    select_numeric_candidate_features,
    sorted_heatmap_matrix,
    validate_expected_targets,
)


def test_select_numeric_candidate_features_excludes_targets_and_categoricals() -> None:
    header_columns = [
        "resource_eic",
        "timestamp",
        "state",
        "nearest_station_number",
        "lat",
        "hourly_temperature_2m",
        "is_holiday",
        ANALYTICS_TARGET_COLUMNS[0],
        ANALYTICS_TARGET_COLUMNS[1],
    ]

    target_columns = validate_expected_targets(
        header_columns, ANALYTICS_TARGET_COLUMNS[:2]
    )
    feature_columns = select_numeric_candidate_features(header_columns)

    assert target_columns == ANALYTICS_TARGET_COLUMNS[:2]
    assert feature_columns == ("lat", "hourly_temperature_2m", "is_holiday")


def test_streaming_accumulator_matches_pandas_correlation() -> None:
    feature_frame = pd.DataFrame(
        {
            "x_positive": [0.0, 1.0, 2.0, 3.0],
            "x_negative": [3.0, 2.0, 1.0, 0.0],
            "x_constant": [1.0, 1.0, 1.0, 1.0],
        }
    )
    target_frame = pd.DataFrame({"target": [False, False, True, True]})

    accumulator = StreamingCorrelationAccumulator(
        feature_frame.columns, target_frame.columns
    )
    accumulator.update(feature_frame.iloc[:2], target_frame.iloc[:2].astype(float))
    accumulator.update(feature_frame.iloc[2:], target_frame.iloc[2:].astype(float))
    result = accumulator.to_frame()

    positive = result.loc[result["feature_name"] == "x_positive", "correlation"].iloc[0]
    negative = result.loc[result["feature_name"] == "x_negative", "correlation"].iloc[0]
    constant = result.loc[result["feature_name"] == "x_constant", "correlation"].iloc[0]

    expected_positive = feature_frame["x_positive"].corr(
        target_frame["target"].astype(float)
    )
    assert np.isclose(positive, expected_positive)
    assert np.isclose(negative, -expected_positive)
    assert np.isnan(constant)


def test_streaming_accumulator_is_stable_for_large_feature_offsets() -> None:
    feature_frame = pd.DataFrame({"epoch_like": 1.0e12 + np.arange(1_000, dtype=float)})
    target_frame = pd.DataFrame({"target": np.arange(1_000) >= 500})
    accumulator = StreamingCorrelationAccumulator(
        feature_frame.columns, target_frame.columns
    )

    for start in range(0, len(feature_frame), 37):
        accumulator.update(
            feature_frame.iloc[start : start + 37],
            target_frame.iloc[start : start + 37].astype(float),
        )

    actual = accumulator.to_frame()["correlation"].iloc[0]
    expected = feature_frame["epoch_like"].corr(target_frame["target"].astype(float))
    assert np.isclose(actual, expected, atol=1e-12)


def test_compute_correlations_from_parquet_uses_documented_targets(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "analytics.parquet"
    pd.DataFrame(
        {
            "resource_eic": ["a", "b", "c", "d"],
            "timestamp": pd.date_range("2024-01-01", periods=4, freq="h", tz="UTC"),
            "state": ["NW", "NW", "BY", "BY"],
            "lat": [50.0, 51.0, 52.0, 53.0],
            "hourly_temperature_2m": [1.0, 2.0, 3.0, 4.0],
            **{
                target_column: [False, False, True, True]
                for target_column in ANALYTICS_TARGET_COLUMNS
            },
        }
    ).to_parquet(input_parquet, index=False)

    result = compute_correlations_from_parquet(
        DatasetConfig("analytics", input_parquet, ANALYTICS_TARGET_COLUMNS),
        chunk_rows=2,
        max_rows=None,
        progress_rows=0,
    )

    assert result.row_count == 4
    assert result.target_columns == ANALYTICS_TARGET_COLUMNS
    assert list(result.matrix.index) == ["lat", "hourly_temperature_2m"]
    assert np.isclose(
        result.matrix.loc["lat", ANALYTICS_TARGET_COLUMNS[0]], 0.8944271909999159
    )


def test_sorted_heatmap_matrix_selects_top_features_across_horizons() -> None:
    matrix = pd.DataFrame(
        {
            "start_1h": [0.05, -0.80, 0.25, np.nan],
            "start_24h": [0.60, 0.10, -0.40, np.nan],
        },
        index=["later_peak", "early_peak", "moderate", "all_missing"],
    )

    result = sorted_heatmap_matrix(matrix, top_n=2)

    assert list(result.index) == ["early_peak", "later_peak"]
    assert list(result.columns) == ["start_1h", "start_24h"]


def test_run_analysis_writes_unique_tables_and_canonical_outputs(
    tmp_path: Path,
) -> None:
    analytics_parquet = tmp_path / "known_at_t.parquet"
    base_rows = {
        "resource_eic": ["a", "b", "c", "d"],
        "timestamp": pd.date_range("2024-01-01", periods=4, freq="h", tz="UTC"),
        "state": ["NW", "NW", "BY", "BY"],
        "lat": [50.0, 51.0, 52.0, 53.0],
        "hourly_temperature_2m": [1.0, 2.0, 3.0, 4.0],
    }
    pd.DataFrame(
        {
            **base_rows,
            **{
                target_column: [False, False, True, True]
                for target_column in ANALYTICS_TARGET_COLUMNS
            },
        }
    ).to_parquet(analytics_parquet, index=False)
    output_dir = tmp_path / "eda"
    run_analysis(
        analytics_parquet=analytics_parquet,
        output_dir=output_dir,
        chunk_rows=2,
        overall_top_n=1,
        progress_rows=0,
    )

    assert (
        output_dir / "tables" / "feature_target_correlation_matrix.csv"
    ).is_file()
    assert (
        output_dir / "tables" / "feature_target_correlations_long.csv"
    ).is_file()
    assert not (
        output_dir / "tables" / "combined_feature_target_correlation_matrix.csv"
    ).exists()
    assert not (
        output_dir / "tables" / "combined_feature_target_correlations_long.csv"
    ).exists()
    assert (
        output_dir
        / "figures"
        / "overall_feature_target_correlation_heatmap.png"
    ).is_file()
    assert (
        output_dir
        / "figures"
        / "diagnostics"
        / "per_target"
        / f"{ANALYTICS_TARGET_COLUMNS[0]}_correlation_heatmap.png"
    ).is_file()
    per_target_dir = output_dir / "figures" / "diagnostics" / "per_target"
    assert len(list(per_target_dir.glob("*_correlation_heatmap.png"))) == len(
        ANALYTICS_TARGET_COLUMNS
    )
    assert (output_dir / "reports" / "correlation_summary.md").is_file()

    manifest = json.loads(
        (output_dir / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["domain"] == "model_inputs"
    assert manifest["workflow"] == "feature_target_correlation"
    assert manifest["metadata"]["overall_top_n"] == 1
    artifact_paths = [artifact["path"] for artifact in manifest["artifacts"]]
    assert artifact_paths.count("tables/feature_target_correlation_matrix.csv") == 1
    assert artifact_paths.count("tables/feature_target_correlations_long.csv") == 1
    diagnostic = next(
        artifact
        for artifact in manifest["artifacts"]
        if artifact["path"].endswith(
            f"{ANALYTICS_TARGET_COLUMNS[0]}_correlation_heatmap.png"
        )
    )
    assert diagnostic["role"] == "diagnostic"

    summary = (output_dir / "reports" / "correlation_summary.md").read_text(
        encoding="utf-8"
    )
    assert "Overall horizon heatmap rows: top 1 input features" in summary


def test_run_analysis_rejects_unbounded_overall_heatmap(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="overall_top_n must be at least 1"):
        run_analysis(
            analytics_parquet=tmp_path / "unused.parquet",
            output_dir=tmp_path / "eda",
            overall_top_n=0,
            progress_rows=0,
        )


def test_loader_failure_preserves_previous_manifest_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_dir = tmp_path / "eda"
    layout = feature_target_correlation.EdaOutputLayout.for_root(
        output_dir,
        domain="model_inputs",
        workflow="feature_target_correlation",
    )
    layout.prepare()
    previous_table = layout.tables / "previous_correlations.csv"
    previous_table.write_text("feature,target\n", encoding="utf-8")
    layout.finalize(generator="tests.previous_feature_target_correlation")
    previous_manifest = layout.manifest_path.read_text(encoding="utf-8")

    def fail_parquet_load(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("parquet load failed")

    monkeypatch.setattr(
        feature_target_correlation,
        "compute_correlations_from_parquet",
        fail_parquet_load,
    )

    with pytest.raises(RuntimeError, match="parquet load failed"):
        feature_target_correlation.run_analysis(
            analytics_parquet=tmp_path / "missing.parquet",
            output_dir=output_dir,
            progress_rows=0,
        )

    assert previous_table.read_text(encoding="utf-8") == "feature,target\n"
    assert layout.manifest_path.read_text(encoding="utf-8") == previous_manifest
