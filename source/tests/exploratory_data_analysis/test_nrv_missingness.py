"""Tests for the NRV missing-value EDA workflow."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from data_pipelines.netztransparenz.import_rebap import _build_timestamp_series
from exploratory_data_analysis.data_quality import nrv_missingness
from exploratory_data_analysis.data_quality.nrv_missingness import (
    RELATION_PROFILES,
    RelationProfile,
    add_resource_interval_exposures,
    annotate_source_intervals_with_model_hours,
    build_point_cloud_timestamps,
    build_source_hourly,
    classify_model_missing_cells_by_timestamp,
    classify_model_missing_hours,
    parse_decimal_series,
    summarize_all_resource_missing_causes,
    summarize_feature_missingness,
    summarize_intervals,
)
from exploratory_data_analysis.output_contract import EdaOutputLayout


def test_relation_profiles_have_fixed_unique_nrv_contracts() -> None:
    assert {profile.relation for profile in RELATION_PROFILES} == {
        "analytics.timeseries_features",
        "ml.known_at_t",
        "ml.known_futures",
    }
    for profile in RELATION_PROFILES:
        assert profile.nrv_columns[0] == "nrv_saldo_mw"
        assert len(profile.nrv_columns) == len(set(profile.nrv_columns))


def test_rebap_importer_preserves_both_dst_fallback_hours() -> None:
    frame = pd.DataFrame(
        {
            "Datum": ["30.10.2016", "30.10.2016"],
            "Zeitzone": ["CEST", "CET"],
            "von": ["02A:00", "02B:00"],
        }
    )

    parsed = _build_timestamp_series(frame, Path("reBAP Punktewolke.csv"))

    assert parsed.tolist() == [
        pd.Timestamp("2016-10-30 00:00:00+00:00"),
        pd.Timestamp("2016-10-30 01:00:00+00:00"),
    ]


def test_parse_decimal_series_keeps_source_na_missing() -> None:
    values = pd.Series(["1.234,5", "707.500", "N.A.", " "])

    parsed = parse_decimal_series(values)

    assert parsed.iloc[0] == 1234.5
    assert parsed.iloc[1] == 707.5
    assert parsed.iloc[2:].isna().all()


def test_dst_marker_repair_preserves_both_repeated_hours() -> None:
    frame = pd.DataFrame(
        {
            "Datum": ["30.10.2016", "30.10.2016"],
            "Zeitzone": ["CEST", "CET"],
            "von": ["02A:00", "02B:00"],
        }
    )

    legacy = build_point_cloud_timestamps(frame, repair_dst_markers=False)
    repaired = build_point_cloud_timestamps(frame, repair_dst_markers=True)

    assert legacy.isna().all()
    assert repaired.tolist() == [
        pd.Timestamp("2016-10-30 00:00:00+00:00"),
        pd.Timestamp("2016-10-30 01:00:00+00:00"),
    ]
    assert repaired.equals(
        _build_timestamp_series(frame, Path("reBAP Punktewolke.csv"))
    )


@pytest.mark.parametrize(
    ("timezone", "wall_time"),
    [("CET", "02A:00"), ("CEST", "02B:00")],
)
def test_dst_marker_repair_rejects_contradictory_timezone_labels(
    timezone: str,
    wall_time: str,
) -> None:
    frame = pd.DataFrame(
        {
            "Datum": ["30.10.2016"],
            "Zeitzone": [timezone],
            "von": [wall_time],
        }
    )

    with pytest.raises(ValueError, match="contradict"):
        build_point_cloud_timestamps(frame, repair_dst_markers=True)


def test_model_missing_causes_use_hour_end_and_keep_legacy_counterfactual() -> None:
    quarter_timestamps = pd.to_datetime(
        [
            "2018-01-01 00:00Z",
            "2018-01-01 00:15Z",
            "2018-01-01 00:30Z",
            "2018-01-01 00:45Z",
            "2018-10-28 00:00Z",
            "2018-10-28 00:15Z",
            "2018-10-28 00:30Z",
            "2018-10-28 00:45Z",
        ],
        utc=True,
    )
    source_quarters = pd.DataFrame(
        {
            "timestamp_utc": quarter_timestamps,
            "legacy_parser_timestamp_utc": [
                *quarter_timestamps[:4],
                pd.NaT,
                pd.NaT,
                pd.NaT,
                pd.NaT,
            ],
            "nrv_saldo_mw": [pd.NA, pd.NA, pd.NA, pd.NA, 1.0, 2.0, 3.0, 4.0],
            "source_n_a": [True, True, True, True, False, False, False, False],
        }
    )
    model_frame = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                ["2018-01-01 01:00Z", "2018-10-28 01:00Z"], utc=True
            ),
            "nrv_saldo_mw": [pd.NA, 2.5],
        }
    )

    audit = classify_model_missing_hours(
        model_frame,
        build_source_hourly(source_quarters),
    )

    assert audit["missing_cause"].tolist() == ["source_incomplete", "available"]
    assert audit["timestamp_hour_utc"].tolist() == [
        pd.Timestamp("2018-01-01 01:00Z"),
        pd.Timestamp("2018-10-28 01:00Z"),
    ]
    assert audit["legacy_parser_counterfactual_drop_hour"].tolist() == [
        False,
        True,
    ]


def test_source_hour_contract_requires_four_distinct_numeric_quarters() -> None:
    timestamps = pd.to_datetime(
        [
            "2025-01-01 00:00Z",
            "2025-01-01 00:15Z",
            "2025-01-01 00:30Z",
            "2025-01-01 00:45Z",
            "2025-01-01 01:00Z",
            "2025-01-01 01:15Z",
            "2025-01-01 01:30Z",
            "2025-01-01 02:00Z",
            "2025-01-01 02:15Z",
            "2025-01-01 02:15Z",
            "2025-01-01 02:45Z",
            "2025-01-01 03:00Z",
            "2025-01-01 03:15Z",
            "2025-01-01 03:30Z",
            "2025-01-01 03:45Z",
            "2025-01-01 04:00Z",
            "2025-01-01 04:10Z",
            "2025-01-01 04:15Z",
            "2025-01-01 04:30Z",
            "2025-01-01 04:45Z",
        ],
        utc=True,
    )
    values: list[float | object] = [
        1.0,
        2.0,
        3.0,
        4.0,
        1.0,
        2.0,
        3.0,
        1.0,
        2.0,
        3.0,
        4.0,
        1.0,
        2.0,
        pd.NA,
        4.0,
        1.0,
        2.0,
        3.0,
        4.0,
        5.0,
    ]
    source_quarters = pd.DataFrame(
        {
            "timestamp_utc": timestamps,
            "legacy_parser_timestamp_utc": timestamps,
            "nrv_saldo_mw": values,
            "source_n_a": pd.Series(values).isna(),
        }
    )

    hourly = build_source_hourly(source_quarters)

    assert hourly["timestamp_hour_utc"].tolist() == list(
        pd.date_range("2025-01-01 01:00Z", periods=5, freq="h")
    )
    model = pd.DataFrame(
        {
            "timestamp": hourly["timestamp_hour_utc"],
            "nrv_saldo_mw": [1.0, 2.0, pd.NA, pd.NA, pd.NA],
        }
    )
    audit = classify_model_missing_hours(model, hourly)
    assert audit["source_hour_complete"].tolist() == [True, False, False, False, False]
    assert audit["missing_cause"].tolist() == [
        "available",
        "unexpected_available_from_incomplete_source",
        "source_incomplete",
        "source_incomplete",
        "source_incomplete",
    ]


def test_all_resource_missing_causes_reconcile_exact_cell_counts() -> None:
    quarter_timestamps = pd.to_datetime(
        [
            "2025-01-01 00:00Z",
            "2025-01-01 00:15Z",
            "2025-01-01 00:30Z",
            "2025-01-01 00:45Z",
            "2025-01-01 01:00Z",
            "2025-01-01 01:15Z",
            "2025-01-01 01:30Z",
            "2025-01-01 01:45Z",
        ],
        utc=True,
    )
    source_quarters = pd.DataFrame(
        {
            "timestamp_utc": quarter_timestamps,
            "legacy_parser_timestamp_utc": quarter_timestamps,
            "nrv_saldo_mw": [pd.NA, pd.NA, pd.NA, pd.NA, 1.0, 2.0, 3.0, 4.0],
            "source_n_a": [True, True, True, True, False, False, False, False],
        }
    )
    model_counts = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                ["2025-01-01 01:00Z", "2025-01-01 02:00Z"],
                utc=True,
            ),
            "model_cell_count": [3, 2],
            "base_missing_cell_count": [3, 1],
        }
    )

    audit = classify_model_missing_cells_by_timestamp(
        model_counts,
        build_source_hourly(source_quarters),
    )
    summary = summarize_all_resource_missing_causes(audit)

    assert audit["missing_cause"].tolist() == [
        "source_incomplete",
        "database_or_join_difference",
    ]
    assert dict(zip(summary["missing_cause"], summary["missing_cell_count"])) == {
        "database_or_join_difference": 1,
        "source_incomplete": 3,
    }
    assert summary["missing_cell_count"].sum() == 4


def test_source_interval_projection_uses_model_hour_end() -> None:
    quarter_timestamps = pd.to_datetime(
        [
            "2025-01-01 00:00Z",
            "2025-01-01 00:15Z",
            "2025-01-01 00:30Z",
            "2025-01-01 00:45Z",
        ],
        utc=True,
    )
    source_quarters = pd.DataFrame(
        {
            "timestamp_utc": quarter_timestamps,
            "legacy_parser_timestamp_utc": quarter_timestamps,
            "nrv_saldo_mw": [pd.NA, pd.NA, pd.NA, pd.NA],
            "source_n_a": [True, True, True, True],
        }
    )
    intervals = summarize_intervals(
        source_quarters,
        timestamp_column="timestamp_utc",
        missing_mask=source_quarters["nrv_saldo_mw"].isna(),
        interval=pd.Timedelta(minutes=15),
    )

    projected = annotate_source_intervals_with_model_hours(
        intervals,
        build_source_hourly(source_quarters),
        model_start_timestamp_utc=pd.Timestamp("2025-01-01 01:00Z"),
        model_end_timestamp_utc=pd.Timestamp("2025-01-01 01:00Z"),
    )

    assert projected.loc[0, "first_model_timestamp_utc"] == pd.Timestamp(
        "2025-01-01 01:00Z"
    )
    assert projected.loc[0, "last_model_timestamp_utc"] == pd.Timestamp(
        "2025-01-01 01:00Z"
    )
    assert projected.loc[0, "source_incomplete_hour_count"] == 1
    assert bool(projected.loc[0, "overlaps_model_profile"])


def test_summarize_intervals_splits_gaps_and_causes() -> None:
    frame = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                [
                    "2022-03-01 00:00Z",
                    "2022-03-01 01:00Z",
                    "2022-03-01 03:00Z",
                    "2022-03-01 04:00Z",
                ],
                utc=True,
            ),
            "cause": ["source_n_a", "source_n_a", "source_n_a", "parser"],
        }
    )

    intervals = summarize_intervals(
        frame,
        timestamp_column="timestamp",
        missing_mask=pd.Series([True, True, True, True]),
        interval=pd.Timedelta(hours=1),
        cause_column="cause",
    )

    assert intervals["observation_count"].tolist() == [2, 1, 1]
    assert intervals["missing_cause"].tolist() == [
        "source_n_a",
        "source_n_a",
        "parser",
    ]


def test_resource_interval_exposures_are_not_missing_cause_subtractions() -> None:
    source_hourly = pd.DataFrame(
        {
            "timestamp_hour_utc": pd.to_datetime(
                ["2018-01-01 01:00Z", "2018-10-28 01:00Z"], utc=True
            ),
            "source_quarter_count": [4, 4],
            "source_distinct_timestamp_count": [4, 4],
            "source_nrv_observation_count": [0, 4],
            "source_nrv_missing_quarter_count": [4, 0],
            "source_n_a_quarter_count": [4, 0],
            "legacy_parser_affected_quarter_count": [0, 4],
            "legacy_parser_quarter_count": [4, 0],
            "legacy_parser_distinct_timestamp_count": [4, 0],
            "legacy_parser_nrv_observation_count": [0, 0],
        }
    )
    resources = pd.DataFrame(
        {
            "resource_eic": ["full", "late"],
            "row_count": [10, 2],
            "base_missing_hour_count": [0, 0],
            "start_timestamp_utc": pd.to_datetime(
                ["2018-01-01 01:00Z", "2018-10-28 01:00Z"], utc=True
            ),
            "end_timestamp_utc": pd.to_datetime(
                ["2018-10-28 01:00Z", "2018-10-28 02:00Z"], utc=True
            ),
            "continuous_hourly_grid": [True, True],
        }
    )

    classified = add_resource_interval_exposures(resources, source_hourly)

    assert classified["source_incomplete_exposure_hour_count"].tolist() == [1, 0]
    assert classified[
        "legacy_parser_counterfactual_exposure_hour_count"
    ].tolist() == [1, 1]
    assert not any(
        column.endswith("unclassified_missing_hour_count")
        for column in classified.columns
    )


def test_feature_missingness_uses_only_profile_contract_columns() -> None:
    profile = RelationProfile(
        "test_profile",
        "test_schema.test_relation",
        ("nrv_saldo_mw", "nrv_saldo_mw_lag_1h"),
    )
    frame = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(
                ["2025-01-01 00:00Z", "2025-01-01 01:00Z"], utc=True
            ),
            "nrv_saldo_mw": [1.0, pd.NA],
            "nrv_saldo_mw_lag_1h": [pd.NA, 1.0],
            "nrv_saldo_mw_unexpected": [pd.NA, pd.NA],
        }
    )

    summary = summarize_feature_missingness(profile, "resource", frame)

    assert summary["feature_name"].tolist() == list(profile.nrv_columns)
    assert "nrv_saldo_mw_unexpected" not in summary["feature_name"].tolist()

    with pytest.raises(KeyError, match="nrv_saldo_mw_lag_1h"):
        summarize_feature_missingness(
            profile,
            "resource",
            frame.drop(columns=["nrv_saldo_mw_lag_1h"]),
        )


def test_relation_contract_validation_requires_explicit_profile_columns() -> None:
    profile = RelationProfile(
        "test_profile",
        "test_schema.test_relation",
        ("nrv_saldo_mw", "nrv_saldo_mw_lag_1h"),
    )
    available_columns = (
        "resource_eic",
        "timestamp",
        *profile.nrv_columns,
        "nrv_saldo_mw_unexpected",
    )

    nrv_missingness._validate_relation_profile_columns(
        profile,
        available_columns,
    )

    with pytest.raises(RuntimeError, match="nrv_saldo_mw_lag_1h"):
        nrv_missingness._validate_relation_profile_columns(
            profile,
            ("resource_eic", "timestamp", "nrv_saldo_mw"),
        )


def test_nrv_output_paths_separate_results_from_large_intermediates(
    tmp_path: Path,
) -> None:
    layout = EdaOutputLayout.for_root(
        tmp_path / "custom nrv",
        domain="data_quality",
        workflow="nrv_missingness",
    )

    paths = nrv_missingness._analysis_output_paths(layout)

    assert paths["summary"].parent == layout.tables
    assert paths["source_intervals"].parent == layout.tables
    assert paths["model_missing_hours"].parent == layout.intermediates
    assert paths["model_missingness_by_timestamp"].parent == layout.intermediates
    assert paths["markdown"].parent == layout.reports
    assert paths["monthly_png"].parent == layout.figures
    assert paths["monthly_pdf"].parent == layout.figures
    assert not any("artefacts" in path.parts for path in paths.values())


def test_nrv_loading_failure_preserves_previous_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_dir = tmp_path / "nrv missingness"
    layout = EdaOutputLayout.for_root(
        output_dir,
        domain="data_quality",
        workflow="nrv_missingness",
    )
    layout.prepare()
    previous_output = layout.reports / "previous.md"
    previous_output.write_text("previous\n", encoding="utf-8")
    layout.finalize(generator="tests:previous-run")
    previous_manifest = layout.manifest_path.read_bytes()

    def fail_loading(_source_file: Path) -> pd.DataFrame:
        raise ValueError("invalid source file")

    monkeypatch.setattr(nrv_missingness, "load_source_quarters", fail_loading)

    with pytest.raises(ValueError, match="invalid source file"):
        nrv_missingness.run_analysis(
            source_file=tmp_path / "broken-source.csv",
            output_dir=output_dir,
        )

    assert previous_output.read_text(encoding="utf-8") == "previous\n"
    assert layout.manifest_path.read_bytes() == previous_manifest
