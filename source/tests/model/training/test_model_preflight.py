from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

from model import preflight as preflight_module
from model import naive_current_state
from model.data_io import (
    ACTIVE_TARGET_COLUMNS,
    DEFAULT_ANALYTICS_TARGET_COLUMN,
)
from model.data_io.streaming.contracts import (
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    StreamingSplit,
    StreamingSplitPlan,
)
from model.data_io.streaming.runtime import (
    infer_model_streaming_split_plan,
    validate_partition_class_counts,
)
from model.data_io.streaming import runtime as streaming_runtime
from model.preflight import (
    ModelPreflightError,
    ModelPreflightRequest,
    OUTER_PARTITIONS,
    count_time_partition_class_counts,
    main,
    preflight_model_matrix,
)
from model.training import lightgbm_cli, logistic_regression_cli


ACTIVE_TARGET = ACTIVE_TARGET_COLUMNS[0]


@pytest.mark.parametrize(
    ("positive_rows", "negative_rows", "passes"),
    [(19, 20, False), (20, 19, False), (20, 20, True)],
)
def test_partition_support_contract_accepts_exactly_twenty(
    positive_rows: int,
    negative_rows: int,
    passes: bool,
) -> None:
    counts = {
        partition: {
            "positives": positive_rows,
            "negatives": negative_rows,
        }
        for partition in ("train", "calibration", "threshold", "test")
    }

    if passes:
        validate_partition_class_counts(
            counts,
            target_column=ACTIVE_TARGET,
            context="test preflight",
        )
    else:
        with pytest.raises(RuntimeError, match=r"positives>=20"):
            validate_partition_class_counts(
                counts,
                target_column=ACTIVE_TARGET,
                context="test preflight",
            )


def _write_time_matrix_parquet(
    path: Path,
    *,
    sparse_calibration_positives: int,
) -> str:
    row_count = 5_000
    timestamps = pd.date_range(
        "2025-01-01",
        periods=row_count,
        freq="h",
        tz="UTC",
    )
    sparse_target = np.arange(row_count) % 2 == 0
    calibration_start = 3_000
    calibration_end_after_purge = 3_332
    sparse_target[calibration_start:calibration_end_after_purge] = False
    sparse_target[
        calibration_start : calibration_start + sparse_calibration_positives
    ] = True
    second_target = ACTIVE_TARGET_COLUMNS[1]
    pd.DataFrame(
        {
            "timestamp": timestamps,
            "resource_eic": np.resize(
                [f"resource_{index}" for index in range(8)],
                row_count,
            ),
            "unplanned_outage": False,
            ACTIVE_TARGET: np.arange(row_count) % 2 == 0,
            second_target: sparse_target,
        }
    ).to_parquet(path, index=False)
    return second_target


def test_full_time_matrix_collects_later_target_failure_before_training(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "time_matrix.parquet"
    sparse_target = _write_time_matrix_parquet(
        input_parquet,
        sparse_calibration_positives=19,
    )
    requests = [
        ModelPreflightRequest(
            profile="baseline",
            input_parquet=input_parquet,
            split_strategy=SPLIT_STRATEGY_TIME,
            target_column=ACTIVE_TARGET,
            check_early_stopping=True,
        ),
        ModelPreflightRequest(
            profile="baseline",
            input_parquet=input_parquet,
            split_strategy=SPLIT_STRATEGY_TIME,
            target_column=sparse_target,
        ),
    ]

    with pytest.raises(ModelPreflightError) as error:
        preflight_model_matrix(requests, chunk_rows=311)

    report = error.value.report
    assert report["status"] == "failed"
    assert report["source_row_limit"] is None
    support_failures = [
        failure
        for failure in report["failures"]
        if failure["kind"] == "insufficient_class_support"
    ]
    assert len(support_failures) == 1
    failure = support_failures[0]
    assert failure["profile"] == "baseline"
    assert failure["input_parquet"] == str(input_parquet.resolve())
    assert failure["split_strategy"] == SPLIT_STRATEGY_TIME
    assert failure["target_column"] == sparse_target
    assert failure["partition"] == "calibration"
    assert failure["rows"] == 332
    assert failure["positives"] == 19
    assert failure["negatives"] == 313
    assert failure["required_positive_rows"] == 20
    assert failure["required_negative_rows"] == 20
    good_partitions = {
        check["partition"]
        for check in report["checks"]
        if check["target_column"] == ACTIVE_TARGET
    }
    assert good_partitions == {
        "train",
        "calibration",
        "threshold",
        "test",
        "early_stopping_train",
        "early_stopping_validation",
    }


def test_full_time_matrix_accepts_exactly_twenty_positive_rows(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "time_matrix.parquet"
    sparse_target = _write_time_matrix_parquet(
        input_parquet,
        sparse_calibration_positives=20,
    )

    report = preflight_model_matrix(
        [
            ModelPreflightRequest(
                profile="baseline",
                input_parquet=input_parquet,
                split_strategy=SPLIT_STRATEGY_TIME,
                target_column=sparse_target,
            )
        ],
        chunk_rows=317,
    )

    calibration_check = next(
        check
        for check in report["checks"]
        if check["partition"] == "calibration"
    )
    assert report["status"] == "passed"
    assert calibration_check["positives"] == 20
    assert calibration_check["negatives"] == 312
    test_check = next(
        check
        for check in report["checks"]
        if check["partition"] == "test"
    )
    assert test_check["cluster_count"] == 8
    assert test_check["required_cluster_count"] == 8


def test_time_matrix_counts_explicit_groups_after_start_target_risk_set(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "start_target_cluster_gate.parquet"
    row_count = 5_000
    resource_values = np.resize(
        [f"resource_{index}" for index in range(9)],
        row_count,
    )
    group_by_resource = {
        "resource_0": "group_0",
        "resource_1": "group_0",
        **{
            f"resource_{index}": f"group_{index - 1}"
            for index in range(2, 9)
        },
    }
    pd.DataFrame(
        {
            "timestamp": pd.date_range(
                "2025-01-01",
                periods=row_count,
                freq="h",
                tz="UTC",
            ),
            "resource_eic": resource_values,
            "resource_group_id": [
                group_by_resource[resource] for resource in resource_values
            ],
            "unplanned_outage": resource_values == "resource_8",
            DEFAULT_ANALYTICS_TARGET_COLUMN: np.arange(row_count) % 2 == 0,
            ACTIVE_TARGET: np.arange(row_count) % 2 == 0,
        }
    ).to_parquet(input_parquet, index=False)

    with pytest.raises(ModelPreflightError) as error:
        preflight_model_matrix(
            [
                ModelPreflightRequest(
                    profile="paired_baseline",
                    input_parquet=input_parquet,
                    split_strategy=SPLIT_STRATEGY_TIME,
                    target_column=DEFAULT_ANALYTICS_TARGET_COLUMN,
                ),
                ModelPreflightRequest(
                    profile="paired_baseline",
                    input_parquet=input_parquet,
                    split_strategy=SPLIT_STRATEGY_TIME,
                    target_column=ACTIVE_TARGET,
                ),
            ],
            chunk_rows=317,
        )

    report = error.value.report
    cluster_failure = next(
        failure
        for failure in report["failures"]
        if failure["kind"] == "insufficient_test_clusters"
    )
    assert cluster_failure["cluster_count"] == 7
    assert cluster_failure["required_cluster_count"] == 8
    assert cluster_failure["cluster_unit"] == "resource_group_id"
    assert [failure["kind"] for failure in report["failures"]] == [
        "insufficient_test_clusters"
    ]
    active_test_check = next(
        check
        for check in report["checks"]
        if check["target_column"] == ACTIVE_TARGET
        and check["partition"] == "test"
    )
    assert active_test_check["cluster_count"] == 8
    assert report["contract"]["start_target_risk_set"] == (
        "unplanned_outage == 0"
    )
    assert report["contract"]["cluster_fallback"] == (
        "resource_eic when resource_group_id is absent"
    )


def test_time_matrix_applies_the_target_specific_source_limit(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "limited_time_matrix.parquet"
    _write_time_matrix_parquet(
        input_parquet,
        sparse_calibration_positives=20,
    )

    report = preflight_model_matrix(
        [
            ModelPreflightRequest(
                profile="baseline",
                input_parquet=input_parquet,
                split_strategy=SPLIT_STRATEGY_TIME,
                target_column=ACTIVE_TARGET,
            )
        ],
        limit=2_200,
        chunk_rows=317,
    )

    partition_rows = {
        check["partition"]: check["rows"]
        for check in report["checks"]
    }
    assert report["source_row_limit"] == 2_200
    assert partition_rows == {
        "train": 1_152,
        "calibration": 52,
        "threshold": 52,
        "test": 440,
    }


def test_preflight_cli_writes_failed_aggregate_report(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_parquet = tmp_path / "time_matrix.parquet"
    sparse_target = _write_time_matrix_parquet(
        input_parquet,
        sparse_calibration_positives=19,
    )
    report_path = tmp_path / "preflight.json"

    exit_code = main(
        [
            "--matrix-group",
            "baseline",
            SPLIT_STRATEGY_TIME,
            str(input_parquet),
            sparse_target,
            "outer",
            "--chunk-rows",
            "313",
            "--report-json",
            str(report_path),
        ]
    )

    captured = capsys.readouterr()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert exit_code == 1
    assert report["status"] == "failed"
    assert report["contract"]["minimum_is_inclusive"] is True
    assert "Model matrix preflight failed" in captured.err


def test_preflight_rejects_input_changed_during_counting(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "changing_time_matrix.parquet"
    _write_time_matrix_parquet(
        input_parquet,
        sparse_calibration_positives=20,
    )
    signatures = [
        {"path": str(input_parquet), "revision": "before"},
        {"path": str(input_parquet), "revision": "after"},
    ]
    monkeypatch.setattr(
        preflight_module,
        "input_file_signature",
        lambda _path: signatures.pop(0),
    )

    with pytest.raises(ModelPreflightError) as error:
        preflight_model_matrix(
            [
                ModelPreflightRequest(
                    profile="baseline",
                    input_parquet=input_parquet,
                    split_strategy=SPLIT_STRATEGY_TIME,
                    target_column=ACTIVE_TARGET,
                )
            ],
            chunk_rows=317,
        )

    input_failure = next(
        failure
        for failure in error.value.report["failures"]
        if failure["kind"] == "input_changed"
    )
    assert input_failure["initial_signature"]["revision"] == "before"
    assert input_failure["final_signature"]["revision"] == "after"


@pytest.mark.parametrize(
    ("cli_module", "training_attribute"),
    [
        (lightgbm_cli, "train_exponential_grid"),
        (logistic_regression_cli, "train_exponential_grid"),
        (naive_current_state, "evaluate_target_grid"),
    ],
)
def test_direct_grid_clis_finish_preflight_before_any_fit(
    monkeypatch: pytest.MonkeyPatch,
    cli_module: object,
    training_attribute: str,
) -> None:
    second_target = ACTIVE_TARGET_COLUMNS[1]
    captured_requests: list[ModelPreflightRequest] = []

    def fail_preflight(requests: object, **_kwargs: object) -> None:
        captured_requests.extend(list(requests))
        raise SystemExit(1)

    monkeypatch.setattr(
        cli_module,
        "enforce_model_matrix_preflight",
        fail_preflight,
    )
    monkeypatch.setattr(
        cli_module,
        training_attribute,
        lambda **_kwargs: pytest.fail("Training started before the grid preflight."),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "model_cli",
            "--grid-targets",
            ACTIVE_TARGET,
            second_target,
            "--input-parquet",
            "unused.parquet",
        ],
    )

    with pytest.raises(SystemExit) as error:
        cli_module.main()

    assert error.value.code == 1
    assert [request.target_column for request in captured_requests] == [
        ACTIVE_TARGET,
        second_target,
    ]
    assert {request.information_set for request in captured_requests} == {
        "known_at_t"
    }


def test_matrix_preflight_reports_profile_validation_before_split_planning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "known_at_t_smard.parquet"
    monkeypatch.setattr(
        preflight_module,
        "validate_parquet_input_for_profile",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("Model profile path does not match its manifest mapping")
        ),
    )
    monkeypatch.setattr(
        preflight_module,
        "infer_model_streaming_split_plan",
        lambda **_kwargs: pytest.fail(
            "Split planning started before profile validation."
        ),
    )

    with pytest.raises(ModelPreflightError) as error:
        preflight_model_matrix(
            [
                ModelPreflightRequest(
                    profile="baseline",
                    information_set="known_at_t",
                    input_parquet=input_parquet,
                    split_strategy=SPLIT_STRATEGY_TIME,
                    target_column=ACTIVE_TARGET,
                )
            ]
        )

    assert error.value.report["failures"] == [
        {
            "profile": "baseline",
            "information_set": "known_at_t",
            "input_parquet": str(input_parquet.resolve()),
            "split_strategy": SPLIT_STRATEGY_TIME,
            "target_column": ACTIVE_TARGET,
            "kind": "input_profile",
            "error": "Model profile path does not match its manifest mapping",
        }
    ]


def test_naive_paired_default_path_is_shared_by_evaluation_and_cli_preflight(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paired_parquet = tmp_path / "known_at_t_paired_baseline.parquet"
    selected_profiles: list[tuple[str, str]] = []

    def fixed_profile_path(information_set: str, model_profile: str) -> Path:
        selected_profiles.append((information_set, model_profile))
        return paired_parquet

    class EvaluationReached(RuntimeError):
        pass

    captured_inference: dict[str, object] = {}
    validated_profiles: list[tuple[Path, str | None, str | None]] = []

    def validate_profile(
        path: str | Path,
        *,
        information_set: str | None,
        model_type: str | None,
    ) -> Path:
        resolved_path = Path(path)
        validated_profiles.append((resolved_path, information_set, model_type))
        return resolved_path

    def stop_at_inference(**kwargs: object) -> None:
        captured_inference.update(kwargs)
        raise EvaluationReached

    monkeypatch.setattr(
        naive_current_state,
        "parquet_path_for_model_profile",
        fixed_profile_path,
    )
    monkeypatch.setattr(
        naive_current_state,
        "infer_model_streaming_split_plan",
        stop_at_inference,
    )
    monkeypatch.setattr(
        naive_current_state,
        "validate_parquet_input_for_profile",
        validate_profile,
    )
    monkeypatch.setattr(
        naive_current_state,
        "input_batch_context",
        lambda *_args, **_kwargs: None,
    )

    with pytest.raises(EvaluationReached):
        naive_current_state.evaluate_target_grid(
            target_columns=(ACTIVE_TARGET,),
            cohort_profile=naive_current_state.COHORT_PROFILE_PAIRED_BASELINE,
        )

    captured_requests: list[ModelPreflightRequest] = []

    def stop_at_preflight(requests: object, **_kwargs: object) -> None:
        captured_requests.extend(list(requests))
        raise SystemExit(1)

    monkeypatch.setattr(
        naive_current_state,
        "enforce_model_matrix_preflight",
        stop_at_preflight,
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "model_cli",
            "--cohort-profile",
            naive_current_state.COHORT_PROFILE_PAIRED_BASELINE,
            "--grid-targets",
            ACTIVE_TARGET,
        ],
    )

    with pytest.raises(SystemExit) as error:
        naive_current_state.main()

    assert error.value.code == 1
    assert captured_inference["input_parquet"] == paired_parquet
    assert len(captured_requests) == 1
    assert captured_requests[0].input_parquet == paired_parquet
    assert captured_requests[0].profile == "paired_baseline"
    assert captured_requests[0].information_set == "known_at_t"
    assert validated_profiles == [
        (paired_parquet, "known_at_t", "paired_baseline")
    ]
    assert selected_profiles == [
        ("known_at_t", "paired_baseline"),
        ("known_at_t", "paired_baseline"),
    ]


def test_time_count_excludes_start_targets_outside_the_risk_set(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "start_risk_set.parquet"
    timestamps = pd.date_range(
        "2025-01-01",
        periods=800,
        freq="h",
        tz="UTC",
    )
    target = np.arange(800) % 2 == 0
    anchor_state = np.zeros(800, dtype=bool)
    anchor_state[200] = True
    pd.DataFrame(
        {
            "timestamp": timestamps,
            "resource_eic": "resource_1",
            "unplanned_outage": anchor_state,
            DEFAULT_ANALYTICS_TARGET_COLUMN: target,
        }
    ).to_parquet(input_parquet, index=False)
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_TIME,
        test_split=StreamingSplit(
            split_strategy=SPLIT_STRATEGY_TIME,
            split_timestamp=timestamps[600],
        ),
        validation_start_timestamp=timestamps[100],
        calibration_start_timestamp=timestamps[200],
        threshold_start_timestamp=timestamps[400],
        test_start_timestamp=timestamps[600],
    )

    counts = count_time_partition_class_counts(
        input_parquet=input_parquet,
        split_plans={DEFAULT_ANALYTICS_TARGET_COLUMN: split_plan},
        chunk_rows=113,
    )

    assert counts[DEFAULT_ANALYTICS_TARGET_COLUMN]["calibration"] == {
        "rows": 199,
        "negatives": 100,
        "positives": 99,
    }


def test_time_count_rejects_resource_group_changes_across_chunks(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "changing_resource_group.parquet"
    timestamps = pd.date_range(
        "2025-01-01",
        periods=800,
        freq="h",
        tz="UTC",
    )
    pd.DataFrame(
        {
            "timestamp": timestamps,
            "resource_eic": "resource_1",
            "resource_group_id": np.where(
                np.arange(800) < 400,
                "plant_1",
                "plant_2",
            ),
            "unplanned_outage": False,
            ACTIVE_TARGET: np.arange(800) % 2 == 0,
        }
    ).to_parquet(input_parquet, index=False)
    split_plan = StreamingSplitPlan(
        split_strategy=SPLIT_STRATEGY_TIME,
        test_split=StreamingSplit(
            split_strategy=SPLIT_STRATEGY_TIME,
            split_timestamp=timestamps[600],
        ),
        calibration_start_timestamp=timestamps[200],
        threshold_start_timestamp=timestamps[400],
        test_start_timestamp=timestamps[600],
    )

    with pytest.raises(
        RuntimeError,
        match=r"Resource 'resource_1' maps to multiple resource_group_id values",
    ):
        count_time_partition_class_counts(
            input_parquet=input_parquet,
            split_plans={ACTIVE_TARGET: split_plan},
            chunk_rows=113,
        )


def _write_resource_matrix_parquet(path: Path) -> None:
    resources = [f"resource_{index:02d}" for index in range(40)]
    rows_per_resource = 10
    pd.DataFrame(
        {
            "timestamp": pd.date_range(
                "2025-01-01",
                periods=len(resources) * rows_per_resource,
                freq="h",
                tz="UTC",
            ),
            "resource_eic": np.repeat(resources, rows_per_resource),
            "unplanned_outage": False,
            ACTIVE_TARGET: np.tile([False, True], len(resources) * 5),
        }
    ).to_parquet(path, index=False)


def test_resource_matrix_rechecks_cached_assignment_at_twenty_rows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_parquet = tmp_path / "resource_matrix.parquet"
    _write_resource_matrix_parquet(input_parquet)
    request = ModelPreflightRequest(
        profile="baseline",
        input_parquet=input_parquet,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        target_column=ACTIVE_TARGET,
        check_early_stopping=True,
    )

    passing_report = preflight_model_matrix([request], chunk_rows=47)
    calibration_check = next(
        check
        for check in passing_report["checks"]
        if check["partition"] == "calibration"
    )
    validation_check = next(
        check
        for check in passing_report["checks"]
        if check["partition"] == "early_stopping_validation"
    )
    assert calibration_check["positives"] == 20
    assert calibration_check["negatives"] == 20
    assert validation_check["positives"] == 25
    assert validation_check["negatives"] == 25
    test_check = next(
        check
        for check in passing_report["checks"]
        if check["partition"] == "test"
    )
    assert test_check["cluster_count"] == 8

    plan = infer_model_streaming_split_plan(
        input_parquet=input_parquet,
        target_column=ACTIVE_TARGET,
        chunk_rows=47,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        validate_class_coverage=False,
    )
    frame = pd.read_parquet(input_parquet)
    calibration_resources = sorted(plan.calibration_resources)
    first_resource_mask = frame["resource_eic"].eq(calibration_resources[0])
    first_resource_indexes = frame.index[first_resource_mask]
    frame.loc[first_resource_indexes, ACTIVE_TARGET] = False
    frame.loc[first_resource_indexes[:4], ACTIVE_TARGET] = True
    frame.to_parquet(input_parquet, index=False)
    infer_model_streaming_split_plan(
        input_parquet=input_parquet,
        target_column=ACTIVE_TARGET,
        chunk_rows=47,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        validate_class_coverage=False,
    )
    monkeypatch.setattr(
        streaming_runtime.np.random,
        "default_rng",
        lambda *_args, **_kwargs: pytest.fail(
            "cached resource assignment was reshuffled"
        ),
    )
    outer_request = ModelPreflightRequest(
        profile=request.profile,
        input_parquet=request.input_parquet,
        split_strategy=request.split_strategy,
        target_column=request.target_column,
    )

    with pytest.raises(ModelPreflightError) as error:
        preflight_model_matrix([outer_request], chunk_rows=47)

    support_failures = [
        failure
        for failure in error.value.report["failures"]
        if failure["kind"] == "insufficient_class_support"
    ]
    assert any(
        failure["partition"] == "calibration"
        and failure["positives"] == 19
        and failure["negatives"] == 21
        for failure in support_failures
    )


def test_resource_counts_merge_early_stopping_scope_across_profiles(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "shared_resource_matrix.parquet"
    _write_resource_matrix_parquet(input_parquet)

    report = preflight_model_matrix(
        [
            ModelPreflightRequest(
                profile="a_outer_only",
                input_parquet=input_parquet,
                split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
                target_column=ACTIVE_TARGET,
            ),
            ModelPreflightRequest(
                profile="z_early_stopping",
                input_parquet=input_parquet,
                split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
                target_column=ACTIVE_TARGET,
                check_early_stopping=True,
            ),
        ],
        chunk_rows=47,
    )

    partitions_by_profile = {
        profile: {
            check["partition"]
            for check in report["checks"]
            if check["profile"] == profile
        }
        for profile in ("a_outer_only", "z_early_stopping")
    }
    assert partitions_by_profile["a_outer_only"] == set(OUTER_PARTITIONS)
    assert partitions_by_profile["z_early_stopping"] == {
        *OUTER_PARTITIONS,
        "early_stopping_train",
        "early_stopping_validation",
    }


def test_resource_preflight_reports_zero_class_without_plan_abort(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "zero_class_resource_matrix.parquet"
    _write_resource_matrix_parquet(input_parquet)
    plan = infer_model_streaming_split_plan(
        input_parquet=input_parquet,
        target_column=ACTIVE_TARGET,
        chunk_rows=47,
        split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
        validate_class_coverage=False,
    )
    frame = pd.read_parquet(input_parquet)
    frame.loc[
        frame["resource_eic"].isin(plan.calibration_resources),
        ACTIVE_TARGET,
    ] = False
    frame.to_parquet(input_parquet, index=False)

    with pytest.raises(ModelPreflightError) as error:
        preflight_model_matrix(
            [
                ModelPreflightRequest(
                    profile="baseline",
                    input_parquet=input_parquet,
                    split_strategy=SPLIT_STRATEGY_RESOURCE_EIC,
                    target_column=ACTIVE_TARGET,
                )
            ],
            chunk_rows=47,
        )

    report = error.value.report
    assert {
        check["partition"]
        for check in report["checks"]
    } == set(OUTER_PARTITIONS)
    calibration_failure = next(
        failure
        for failure in report["failures"]
        if failure.get("partition") == "calibration"
    )
    assert calibration_failure["kind"] == "insufficient_class_support"
    assert calibration_failure["positives"] == 0
    assert calibration_failure["negatives"] == 40
