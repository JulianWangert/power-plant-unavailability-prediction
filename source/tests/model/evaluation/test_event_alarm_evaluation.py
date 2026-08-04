from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from model.analyze_ml_models import evaluate_event_alarms as event_alarms
from model.data_io.contracts import START_TARGET_COLUMNS
from model.evaluation.reporting import TEST_PREDICTIONS_CONTRACT_VERSION


def _prediction_frame(
    *,
    targets: list[int],
    selected: list[int] | None = None,
    start: str = "2025-01-01T00:00:00Z",
    resource_eic: str = "resource-1",
) -> pd.DataFrame:
    timestamps = pd.date_range(start, periods=len(targets), freq="h", tz="UTC")
    return pd.DataFrame(
        {
            "resource_eic": resource_eic,
            "timestamp": timestamps,
            "target": targets,
            "selected_prediction": (
                [0] * len(targets) if selected is None else selected
            ),
        }
    )


def test_target_window_uses_discrete_inclusive_lead_hours() -> None:
    target_window = event_alarms.TargetWindow.from_target_column(
        "new_unplanned_outage_start_next_2_4h"
    )

    assert target_window.lower_hour == 2
    assert target_window.first_lead_hour == 3
    assert target_window.upper_hour == 4
    assert target_window.label == "2_4h"

    with pytest.raises(ValueError, match="Unsupported"):
        event_alarms.TargetWindow.from_target_column(
            "unplanned_outage_active_next_2_4h"
        )


def test_reference_events_map_positive_origin_to_next_hour() -> None:
    frame = _prediction_frame(targets=[0, 1, 0, 1])

    events = event_alarms.derive_reference_events(frame)

    assert events["origin_timestamp"].tolist() == [
        pd.Timestamp("2025-01-01T01:00:00Z"),
        pd.Timestamp("2025-01-01T03:00:00Z"),
    ]
    assert events["event_time"].tolist() == [
        pd.Timestamp("2025-01-01T02:00:00Z"),
        pd.Timestamp("2025-01-01T04:00:00Z"),
    ]


def test_alarm_suppression_retains_first_non_overlapping_window_per_resource() -> None:
    frame = _prediction_frame(
        targets=[0, 0, 0, 0],
        selected=[1, 1, 1, 1],
    )
    target_window = event_alarms.TargetWindow.from_target_column(
        "new_unplanned_outage_start_next_2_4h"
    )

    alarms = event_alarms.suppress_overlapping_alarms(
        frame,
        target_window=target_window,
    )

    assert alarms["alarm_time"].tolist() == [
        pd.Timestamp("2025-01-01T00:00:00Z"),
        pd.Timestamp("2025-01-01T02:00:00Z"),
    ]
    assert alarms["target_window_start"].tolist() == [
        pd.Timestamp("2025-01-01T03:00:00Z"),
        pd.Timestamp("2025-01-01T05:00:00Z"),
    ]


def test_event_metrics_apply_censoring_suppression_and_one_to_one_matching() -> None:
    reference = _prediction_frame(
        targets=[0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0],
    )
    horizon = _prediction_frame(
        targets=[1, 1, 0, 0, 0, 1, 1, 0, 0, 0, 0, 0],
        selected=[1, 1, 1, 0, 0, 1, 0, 0, 0, 0, 1, 0],
    )
    target_window = event_alarms.TargetWindow.from_target_column(
        "new_unplanned_outage_start_next_2_4h"
    )

    result = event_alarms.evaluate_horizon_predictions(
        reference,
        horizon,
        target_window=target_window,
    )

    assert result.metrics["input_origin_count"] == 12
    assert result.metrics["evaluated_origin_count"] == 9
    assert result.metrics["right_censored_origin_count"] == 3
    assert result.metrics["censored_selected_alarm_count"] == 1
    assert result.metrics["eligible_event_count"] == 2
    assert result.metrics["detected_event_count"] == 2
    assert result.metrics["event_detection_rate"] == pytest.approx(1.0)
    assert result.metrics["evaluated_raw_selected_alarm_count"] == 4
    assert result.metrics["deduplicated_alarm_count"] == 3
    assert result.metrics["suppressed_alarm_count"] == 1
    assert result.metrics["false_alarm_count"] == 1
    assert result.metrics["at_risk_resource_days"] == pytest.approx(9 / 24)
    assert result.metrics["false_alarms_per_at_risk_resource_day"] == pytest.approx(
        24 / 9
    )
    assert result.metrics["median_lead_time_hours"] == pytest.approx(4.0)
    assert result.metrics["deduplicated_alarms_per_detected_event"] == pytest.approx(
        1.5
    )


def test_greedy_one_to_one_matching_detects_only_one_event_per_alarm_window() -> None:
    reference = _prediction_frame(
        targets=[0, 0, 0, 1, 1, 0, 0, 0, 0],
    )
    horizon = _prediction_frame(
        targets=[1, 1, 1, 0, 0, 0, 0, 0, 0],
        selected=[1, 0, 0, 0, 0, 0, 0, 0, 0],
    )
    target_window = event_alarms.TargetWindow.from_target_column(
        "new_unplanned_outage_start_next_2_4h"
    )

    result = event_alarms.evaluate_horizon_predictions(
        reference,
        horizon,
        target_window=target_window,
    )

    assert result.eligible_events["event_time"].tolist() == [
        pd.Timestamp("2025-01-01T04:00:00Z"),
        pd.Timestamp("2025-01-01T05:00:00Z"),
    ]
    assert result.matches["event_time"].tolist() == [
        pd.Timestamp("2025-01-01T04:00:00Z")
    ]
    assert result.metrics["event_detection_rate"] == pytest.approx(0.5)
    assert result.metrics["missed_event_count"] == 1


def test_horizon_target_must_match_reconstructed_reference_events() -> None:
    reference = _prediction_frame(targets=[0, 0, 0, 1, 0, 0, 0, 0])
    inconsistent = _prediction_frame(targets=[0] * 8)
    target_window = event_alarms.TargetWindow.from_target_column(
        "new_unplanned_outage_start_next_2_4h"
    )

    with pytest.raises(
        event_alarms.EventAlarmEvaluationError,
        match="targets disagree",
    ):
        event_alarms.evaluate_horizon_predictions(
            reference,
            inconsistent,
            target_window=target_window,
        )


def test_no_detected_events_produce_explicit_undefined_ratios() -> None:
    reference = _prediction_frame(targets=[0, 0, 0, 0])
    horizon = _prediction_frame(
        targets=[0, 0, 0, 0],
        selected=[1, 0, 0, 0],
    )
    target_window = event_alarms.TargetWindow.from_target_column(
        START_TARGET_COLUMNS[0]
    )

    result = event_alarms.evaluate_horizon_predictions(
        reference,
        horizon,
        target_window=target_window,
    )

    assert np.isnan(result.metrics["event_detection_rate"])
    assert np.isnan(result.metrics["median_lead_time_hours"])
    assert np.isnan(result.metrics["deduplicated_alarms_per_detected_event"])
    assert result.metrics["false_alarm_count"] == 1
    assert result.metrics["false_alarms_per_at_risk_resource_day"] == pytest.approx(6.0)


def test_event_evaluation_rejects_prediction_without_run_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    batch = event_alarms.ModelDataBatchMetadata(
        batch_id="batch-1",
        manifest_sha256="f" * 64,
    )
    monkeypatch.setattr(
        event_alarms,
        "_validate_official_model_data_profiles",
        lambda _information_set, *, model_data_dir=None: batch,
    )
    spec = event_alarms._default_run_spec(
        split_strategy="time",
        target_column=START_TARGET_COLUMNS[0],
    )
    prediction_path = spec.analysis_dir(tmp_path) / "test_predictions.parquet"
    prediction_path.parent.mkdir(parents=True)
    frame = _prediction_frame(targets=[0, 1], selected=[0, 1])
    frame["resource_group_id"] = frame["resource_eic"]
    frame["raw_probability"] = [0.1, 0.9]
    frame["calibrated_probability"] = [0.1, 0.9]
    frame["split"] = "test"
    frame["split_strategy"] = spec.split_strategy
    frame["information_set"] = "known_at_t"
    frame["model_type"] = spec.prediction_model_type
    frame["profile"] = "known_at_t/baseline"
    frame["model_name"] = spec.run_name
    frame["target_name"] = spec.target_column
    frame["input_signature"] = "a" * 64
    frame["decision_threshold"] = 0.5
    frame["test_predictions_contract_version"] = (
        TEST_PREDICTIONS_CONTRACT_VERSION
    )
    frame.to_parquet(prediction_path, index=False)

    with pytest.raises(RuntimeError, match="commit marker"):
        event_alarms.evaluate_default_known_at_t_lightgbm(tmp_path)


def test_event_evaluation_audits_every_source_and_records_generation_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    batch = event_alarms.ModelDataBatchMetadata(
        batch_id="batch-1",
        manifest_sha256="f" * 64,
    )
    relocated_model_data_dir = tmp_path / "relocated-model-data"
    validated_model_data_dirs: list[Path | None] = []

    def fake_validate_model_data_profiles(
        information_set: str,
        *,
        model_data_dir: Path | None = None,
    ) -> event_alarms.ModelDataBatchMetadata:
        assert information_set == event_alarms.DEFAULT_INFORMATION_SET
        validated_model_data_dirs.append(model_data_dir)
        return batch

    monkeypatch.setattr(
        event_alarms,
        "_validate_official_model_data_profiles",
        fake_validate_model_data_profiles,
    )
    generation_ids: dict[str, str] = {}
    for split_strategy in event_alarms.SPLIT_STRATEGY_CHOICES:
        for target_column in START_TARGET_COLUMNS:
            spec = event_alarms._default_run_spec(
                split_strategy=split_strategy,
                target_column=target_column,
            )
            generation_ids[spec.run_id] = hashlib.sha256(
                spec.run_id.encode("utf-8")
            ).hexdigest()[:32]
            prediction_path = (
                spec.analysis_dir(tmp_path) / "test_predictions.parquet"
            )
            prediction_path.parent.mkdir(parents=True)
            prediction_path.write_bytes(spec.run_id.encode("utf-8"))
            manifest_path = prediction_path.parent.parent / "run_manifest.json"
            manifest_path.write_bytes(generation_ids[spec.run_id].encode("ascii"))

    audit_calls: list[str] = []
    load_calls: list[tuple[str, str]] = []
    stability_checks: list[event_alarms.ModelDataBatchMetadata] = []

    def fake_strict_run_audit(
        spec: event_alarms.ModelRunSpec,
        *,
        runs_root: Path,
        model_data_batch: event_alarms.ModelDataBatchMetadata,
    ) -> dict[str, object]:
        audit_calls.append(spec.run_id)
        prediction_path = (
            spec.analysis_dir(runs_root) / "test_predictions.parquet"
        )
        manifest_path = prediction_path.parent.parent / "run_manifest.json"
        return {
            "status": "complete",
            "model_data_batch_id": model_data_batch.batch_id,
            "model_data_manifest_sha256": model_data_batch.manifest_sha256,
            "run_generation_id": generation_ids[spec.run_id],
            "run_manifest_sha256": event_alarms.sha256_file(manifest_path),
            "predictions_sha256": event_alarms.sha256_file(prediction_path),
        }

    def fake_load_prediction_artifact(
        _path: Path,
        *,
        spec: event_alarms.ModelRunSpec,
        information_set: str,
        retained_v1_manifest_sha256: str,
    ) -> pd.DataFrame:
        assert information_set == "known_at_t"
        assert retained_v1_manifest_sha256 == event_alarms.sha256_file(_path)
        load_calls.append((spec.run_id, retained_v1_manifest_sha256))
        return _prediction_frame(targets=[0] * 200)

    monkeypatch.setattr(event_alarms, "_strict_run_audit", fake_strict_run_audit)
    monkeypatch.setattr(
        event_alarms,
        "load_prediction_artifact",
        fake_load_prediction_artifact,
    )
    monkeypatch.setattr(
        event_alarms,
        "_assert_model_data_batch_unchanged",
        stability_checks.append,
    )

    metrics = event_alarms.evaluate_default_known_at_t_lightgbm(
        tmp_path,
        model_data_dir=relocated_model_data_dir,
    )

    assert len(metrics) == len(audit_calls) == len(load_calls) == 18
    assert validated_model_data_dirs == [relocated_model_data_dir]
    assert stability_checks == [batch]
    assert len(set(metrics["run_generation_id"])) == 18
    assert set(metrics["model_data_batch_id"]) == {"batch-1"}
    assert set(metrics["model_data_manifest_sha256"]) == {"f" * 64}
    assert metrics["prediction_sha256"].str.fullmatch(r"[0-9a-f]{64}").all()
    assert metrics["run_manifest_sha256"].str.fullmatch(r"[0-9a-f]{64}").all()


def test_strict_run_audit_explicitly_enables_retained_reader(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = event_alarms._default_run_spec(
        split_strategy="time",
        target_column=START_TARGET_COLUMNS[0],
    )
    batch = event_alarms.ModelDataBatchMetadata(
        batch_id="batch-1",
        manifest_sha256="f" * 64,
    )
    captured: dict[str, object] = {}

    def capture_audit(*args: object, **kwargs: object) -> dict[str, object]:
        captured["args"] = args
        captured.update(kwargs)
        return {"status": "complete"}

    monkeypatch.setattr(event_alarms, "_audit_run", capture_audit)

    event_alarms._strict_run_audit(
        spec,
        runs_root=tmp_path,
        model_data_batch=batch,
    )

    assert captured["allow_historical_runtime_versions"] is True
    assert captured["require_full_metric_contract"] is True


def _provenance_metrics() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "split_strategy": ["time"],
            "target_column": [START_TARGET_COLUMNS[0]],
            "event_detection_rate": [0.5],
            "model_data_batch_id": ["batch-1"],
            "model_data_manifest_sha256": ["d" * 64],
            "run_generation_id": ["b" * 32],
            "run_manifest_path": ["run_manifest.json"],
            "run_manifest_sha256": ["c" * 64],
            "prediction_path": ["predictions.parquet"],
            "prediction_sha256": ["a" * 64],
            "reference_run_generation_id": ["b" * 32],
            "reference_run_manifest_path": ["run_manifest.json"],
            "reference_run_manifest_sha256": ["c" * 64],
            "reference_prediction_path": ["predictions.parquet"],
            "reference_prediction_sha256": ["a" * 64],
        }
    )


def test_output_writer_records_deterministic_definitions_and_csv_hash(
    tmp_path: Path,
) -> None:
    metrics = _provenance_metrics()
    output_csv = tmp_path / "event_alarm_evaluation.csv"
    metadata_json = tmp_path / "event_alarm_evaluation.json"

    outputs = event_alarms.write_event_alarm_outputs(
        metrics,
        output_csv=output_csv,
        metadata_json=metadata_json,
    )

    metadata = json.loads(metadata_json.read_text(encoding="utf-8"))
    assert outputs.metrics_csv == output_csv
    assert outputs.metadata_json == metadata_json
    assert pd.read_csv(output_csv)["event_detection_rate"].tolist() == [0.5]
    assert metadata["contract_version"] == 2
    assert len(metadata["metrics_csv_sha256"]) == 64
    assert "alarm_suppression" in metadata["definitions"]
    assert metadata["source_provenance"]["model_data_batch_id"] == "batch-1"
    assert metadata["source_provenance"]["run_generation_count"] == 1
    assert not output_csv.with_name(f"{output_csv.name}.tmp").exists()
    assert not metadata_json.with_name(f"{metadata_json.name}.tmp").exists()


@pytest.mark.parametrize(
    ("column", "invalid_value"),
    (
        ("model_data_batch_id", None),
        ("run_manifest_path", np.nan),
        ("reference_prediction_path", None),
        ("prediction_path", 17),
    ),
)
def test_output_provenance_rejects_non_string_source_values(
    column: str,
    invalid_value: object,
) -> None:
    metrics = _provenance_metrics()
    metrics[column] = metrics[column].astype(object)
    metrics.at[0, column] = invalid_value

    with pytest.raises(
        event_alarms.EventAlarmEvaluationError,
        match=column,
    ):
        event_alarms._output_provenance(metrics)
