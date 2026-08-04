"""Evaluate thresholded outage-start predictions as deduplicated alarms.

The workflow is intentionally post-hoc. It reads the current default
``known_at_t`` LightGBM full-baseline final-test predictions, derives reference
event times from the 0--1 h target, suppresses overlapping alarm windows, and
reports event-level operating metrics for every split and start horizon.

Run from the repository root with:

``python -m model.analyze_ml_models.evaluate_event_alarms``
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Final

import numpy as np
import pandas as pd

from model.analyze_ml_models.evaluate_model_matrix import (
    ModelDataBatchMetadata,
    ModelRunSpec,
    _assert_model_data_batch_unchanged,
    _audit_run,
    _validate_official_model_data_profiles,
    load_prediction_artifact,
)
from model.data_io.contracts import (
    DEFAULT_INFORMATION_SET,
    START_TARGET_COLUMNS,
)
from model.data_io.streaming.contracts import SPLIT_STRATEGY_CHOICES
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_PROFILE_BASELINE,
)
from model.output_paths import DEFAULT_RUN_VARIANT
from model.run_generation_contract import run_manifest_path, sha256_file


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
DEFAULT_RUNS_ROOT = MODEL_OUTPUT_ROOT / DEFAULT_INFORMATION_SET / "runs"
DEFAULT_OUTPUT_CSV = (
    PROJECT_ROOT / "outputs" / "thesis_figures" / "event_alarm_evaluation.csv"
)
DEFAULT_METADATA_JSON = DEFAULT_OUTPUT_CSV.with_suffix(".json")

EVENT_ALARM_EVALUATION_CONTRACT_VERSION = 2
REFERENCE_TARGET_COLUMN = START_TARGET_COLUMNS[0]
TARGET_WINDOW_PATTERN = re.compile(r"^new_unplanned_outage_start_next_(\d+)_(\d+)h$")
RUN_GENERATION_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
HOUR_NS: Final[int] = int(pd.Timedelta(hours=1).value)
REQUIRED_PREDICTION_COLUMNS = {
    "resource_eic",
    "timestamp",
    "target",
    "selected_prediction",
}

EVALUATION_DEFINITIONS = {
    "event_truth": (
        "A positive 0--1 h target at origin t defines one reference event at "
        "t + 1 hour."
    ),
    "alarm": (
        "Each selected_prediction=1 row is a raw alarm issued at its origin timestamp."
    ),
    "alarm_suppression": (
        "Within each resource and horizon, retain the first chronological raw "
        "alarm. Suppress a later alarm when its inclusive target window "
        "[origin + a + 1 h, origin + b h] overlaps the most recently retained "
        "alarm window. A suppressed alarm does not extend the retained window."
    ),
    "event_eligibility": (
        "A reference event enters the denominator only when at least one "
        "evaluated at-risk origin for that horizon can target the event."
    ),
    "boundary_censoring": (
        "An origin is evaluated only when its complete target window lies "
        "inside the same resource's event-time support in the 0--1 h "
        "reference artifact."
    ),
    "matching": (
        "For each resource, process retained alarms chronologically and match "
        "each to the earliest still-unmatched eligible event in its inclusive "
        "target window. Each alarm and event can be used at most once."
    ),
    "at_risk_resource_day": (
        "One evaluated prediction row is one at-risk resource-hour; 24 such "
        "hours equal one at-risk resource-day."
    ),
    "false_alarm": "A retained alarm without a matched eligible event.",
    "lead_time": "Matched event timestamp minus alarm-origin timestamp in hours.",
}


class EventAlarmEvaluationError(RuntimeError):
    """Raised when event-level evaluation cannot be supported by the artifacts."""


@dataclass(frozen=True)
class TargetWindow:
    """One disjoint outage-start target window."""

    target_column: str
    lower_hour: int
    upper_hour: int

    @classmethod
    def from_target_column(cls, target_column: str) -> TargetWindow:
        """Parse one current outage-start target into its inclusive lead window."""

        if target_column not in START_TARGET_COLUMNS:
            raise ValueError(
                f"Unsupported outage-start target column: {target_column!r}."
            )
        match = TARGET_WINDOW_PATTERN.fullmatch(target_column)
        if match is None:
            raise ValueError(
                f"Cannot parse outage-start target window: {target_column!r}."
            )
        lower_hour, upper_hour = (int(value) for value in match.groups())
        if lower_hour < 0 or upper_hour <= lower_hour:
            raise ValueError(f"Invalid outage-start target window: {target_column!r}.")
        return cls(
            target_column=target_column,
            lower_hour=lower_hour,
            upper_hour=upper_hour,
        )

    @property
    def first_lead_hour(self) -> int:
        """Return the first included integer lead hour."""

        return self.lower_hour + 1

    @property
    def label(self) -> str:
        """Return the compact target-window label used in output tables."""

        return f"{self.lower_hour}_{self.upper_hour}h"


@dataclass(frozen=True)
class HorizonEvaluation:
    """Summary metrics and auditable event/alarm detail for one horizon."""

    metrics: dict[str, int | float]
    eligible_events: pd.DataFrame
    alarms: pd.DataFrame
    matches: pd.DataFrame


@dataclass(frozen=True)
class EventAlarmOutputs:
    """Paths written by the event/alarm evaluation workflow."""

    metrics_csv: Path
    metadata_json: Path


@dataclass(frozen=True)
class AuditedPredictionArtifact:
    """One prediction frame bound to its validated immutable generation."""

    frame: pd.DataFrame
    path: Path
    sha256: str
    run_generation_id: str
    manifest_path: Path
    manifest_sha256: str


def _validated_prediction_frame(
    frame: pd.DataFrame,
    *,
    label: str,
) -> pd.DataFrame:
    missing = sorted(REQUIRED_PREDICTION_COLUMNS.difference(frame.columns))
    if missing:
        raise KeyError(f"{label} is missing columns: {', '.join(missing)}.")
    if frame.empty:
        raise EventAlarmEvaluationError(f"{label} is empty.")

    resources = frame["resource_eic"].astype("string")
    if resources.isna().any() or resources.str.strip().eq("").any():
        raise EventAlarmEvaluationError(
            f"{label} contains missing or blank resource_eic values."
        )
    timestamps = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce").astype(
        "datetime64[ns, UTC]"
    )
    if timestamps.isna().any():
        raise EventAlarmEvaluationError(f"{label} contains invalid timestamps.")

    normalized = pd.DataFrame(
        {
            "resource_eic": resources,
            "timestamp": timestamps,
        }
    )
    for column in ("target", "selected_prediction"):
        values = pd.to_numeric(frame[column], errors="coerce")
        if values.isna().any() or not values.isin((0, 1)).all():
            raise EventAlarmEvaluationError(
                f"{label} contains non-binary {column} values."
            )
        normalized[column] = values.astype(np.int8)

    if normalized.duplicated(["resource_eic", "timestamp"]).any():
        raise EventAlarmEvaluationError(
            f"{label} contains duplicate (resource_eic, timestamp) keys."
        )
    return normalized.sort_values(
        ["resource_eic", "timestamp"], kind="mergesort"
    ).reset_index(drop=True)


def _derive_reference_events(reference_predictions: pd.DataFrame) -> pd.DataFrame:
    events = reference_predictions.loc[
        reference_predictions["target"].eq(1),
        ["resource_eic", "timestamp"],
    ].copy()
    events = events.rename(columns={"timestamp": "origin_timestamp"})
    events["event_time"] = events["origin_timestamp"] + pd.Timedelta(hours=1)
    if events.duplicated(["resource_eic", "event_time"]).any():
        raise EventAlarmEvaluationError(
            "The 0--1 h reference artifact maps multiple origins to one event."
        )
    return events.sort_values(
        ["resource_eic", "event_time"], kind="mergesort"
    ).reset_index(drop=True)


def derive_reference_events(reference_predictions: pd.DataFrame) -> pd.DataFrame:
    """Derive event times from positive 0--1 h final-test targets."""

    reference = _validated_prediction_frame(
        reference_predictions,
        label="0--1 h reference predictions",
    )
    return _derive_reference_events(reference)


def _add_target_windows(
    frame: pd.DataFrame,
    *,
    target_window: TargetWindow,
) -> pd.DataFrame:
    result = frame.copy()
    result["target_window_start"] = result["timestamp"] + pd.Timedelta(
        hours=target_window.first_lead_hour
    )
    result["target_window_end"] = result["timestamp"] + pd.Timedelta(
        hours=target_window.upper_hour
    )
    return result


def _reference_event_support(reference_predictions: pd.DataFrame) -> pd.DataFrame:
    support = (
        reference_predictions.groupby("resource_eic", sort=True, observed=True)[
            "timestamp"
        ]
        .agg(["min", "max"])
        .rename(columns={"min": "minimum_origin", "max": "maximum_origin"})
        .reset_index()
    )
    support["event_support_start"] = support["minimum_origin"] + pd.Timedelta(hours=1)
    support["event_support_end"] = support["maximum_origin"] + pd.Timedelta(hours=1)
    return support


def _censor_to_reference_support(
    predictions: pd.DataFrame,
    *,
    reference_predictions: pd.DataFrame,
    target_window: TargetWindow,
) -> tuple[pd.DataFrame, dict[str, int]]:
    with_windows = _add_target_windows(
        predictions,
        target_window=target_window,
    )
    support = _reference_event_support(reference_predictions)
    if support["resource_eic"].duplicated().any():
        raise EventAlarmEvaluationError(
            "The 0--1 h reference support is not unique by resource."
        )
    support_start = support.set_index("resource_eic")["event_support_start"]
    support_end = support.set_index("resource_eic")["event_support_end"]
    with_windows["event_support_start"] = with_windows["resource_eic"].map(
        support_start
    )
    with_windows["event_support_end"] = with_windows["resource_eic"].map(support_end)
    missing_support = (
        with_windows["event_support_start"].isna()
        | with_windows["event_support_end"].isna()
    )
    if missing_support.any():
        resources = ", ".join(
            with_windows.loc[missing_support, "resource_eic"]
            .astype(str)
            .drop_duplicates()
            .head(5)
        )
        raise EventAlarmEvaluationError(
            "Horizon predictions contain resources absent from the 0--1 h "
            f"reference artifact: {resources}."
        )

    left_censored = (
        with_windows["target_window_start"] < with_windows["event_support_start"]
    )
    right_censored = (
        with_windows["target_window_end"] > with_windows["event_support_end"]
    )
    evaluated = ~(left_censored | right_censored)
    counts = {
        "input_origin_count": int(len(with_windows)),
        "evaluated_origin_count": int(evaluated.sum()),
        "censored_origin_count": int((~evaluated).sum()),
        "left_censored_origin_count": int(left_censored.sum()),
        "right_censored_origin_count": int(right_censored.sum()),
        "censored_selected_alarm_count": int(
            with_windows.loc[~evaluated, "selected_prediction"].sum()
        ),
    }
    result = with_windows.loc[
        evaluated,
        [
            "resource_eic",
            "timestamp",
            "target",
            "selected_prediction",
            "target_window_start",
            "target_window_end",
        ],
    ].reset_index(drop=True)
    if result.empty:
        raise EventAlarmEvaluationError(
            f"No fully observed origins remain for {target_window.label}."
        )
    return result, counts


def _events_by_resource(events: pd.DataFrame) -> dict[str, np.ndarray]:
    return {
        str(resource): group["event_time"].array.asi8
        for resource, group in events.groupby("resource_eic", sort=False, observed=True)
    }


def _validate_target_consistency(
    predictions: pd.DataFrame,
    *,
    reference_events: pd.DataFrame,
) -> None:
    event_times = _events_by_resource(reference_events)
    expected = np.zeros(len(predictions), dtype=np.int8)
    for resource, indexes in predictions.groupby(
        "resource_eic", sort=False, observed=True
    ).indices.items():
        resource_events = event_times.get(str(resource))
        if resource_events is None:
            continue
        positions = np.asarray(indexes, dtype=np.int64)
        window_starts = predictions.loc[positions, "target_window_start"].array.asi8
        window_ends = predictions.loc[positions, "target_window_end"].array.asi8
        first_event = np.searchsorted(resource_events, window_starts, side="left")
        after_last_event = np.searchsorted(resource_events, window_ends, side="right")
        expected[positions] = (after_last_event > first_event).astype(np.int8)

    actual = predictions["target"].to_numpy(dtype=np.int8)
    mismatch = np.flatnonzero(actual != expected)
    if mismatch.size:
        preview = predictions.loc[
            mismatch[:5],
            ["resource_eic", "timestamp", "target"],
        ].copy()
        preview["reference_target"] = expected[mismatch[:5]]
        raise EventAlarmEvaluationError(
            "Horizon targets disagree with event times reconstructed from the "
            f"0--1 h reference on {mismatch.size} evaluated rows. Examples: "
            f"{preview.to_dict(orient='records')}"
        )


def _eligible_events(
    reference_events: pd.DataFrame,
    *,
    evaluated_predictions: pd.DataFrame,
    target_window: TargetWindow,
) -> pd.DataFrame:
    origin_times = {
        str(resource): group["timestamp"].array.asi8
        for resource, group in evaluated_predictions.groupby(
            "resource_eic", sort=False, observed=True
        )
    }
    eligible_parts: list[pd.DataFrame] = []
    for resource, group in reference_events.groupby(
        "resource_eic", sort=False, observed=True
    ):
        origins = origin_times.get(str(resource))
        if origins is None:
            continue
        event_ns = group["event_time"].array.asi8
        earliest_origin = event_ns - target_window.upper_hour * HOUR_NS
        latest_origin = event_ns - target_window.first_lead_hour * HOUR_NS
        first_origin = np.searchsorted(origins, earliest_origin, side="left")
        after_last_origin = np.searchsorted(origins, latest_origin, side="right")
        eligible = after_last_origin > first_origin
        if eligible.any():
            eligible_parts.append(group.loc[eligible])
    if not eligible_parts:
        return reference_events.iloc[0:0].copy()
    return (
        pd.concat(eligible_parts, ignore_index=True)
        .sort_values(["resource_eic", "event_time"], kind="mergesort")
        .reset_index(drop=True)
    )


def _suppress_overlapping_alarms(
    predictions_with_windows: pd.DataFrame,
) -> pd.DataFrame:
    selected = predictions_with_windows.loc[
        predictions_with_windows["selected_prediction"].eq(1),
        [
            "resource_eic",
            "timestamp",
            "target_window_start",
            "target_window_end",
        ],
    ].copy()
    selected = selected.sort_values(
        ["resource_eic", "timestamp"], kind="mergesort"
    ).reset_index(drop=True)
    if selected.empty:
        return selected.rename(columns={"timestamp": "alarm_time"})

    retained = np.zeros(len(selected), dtype=bool)
    for indexes in selected.groupby(
        "resource_eic", sort=False, observed=True
    ).indices.values():
        positions = np.asarray(indexes, dtype=np.int64)
        window_starts = selected.loc[positions, "target_window_start"].array.asi8
        window_ends = selected.loc[positions, "target_window_end"].array.asi8
        retained_window_end: int | None = None
        for position, window_start, window_end in zip(
            positions,
            window_starts,
            window_ends,
            strict=True,
        ):
            if retained_window_end is None or window_start > retained_window_end:
                retained[position] = True
                retained_window_end = int(window_end)
    return (
        selected.loc[retained]
        .rename(columns={"timestamp": "alarm_time"})
        .reset_index(drop=True)
    )


def suppress_overlapping_alarms(
    predictions: pd.DataFrame,
    *,
    target_window: TargetWindow,
) -> pd.DataFrame:
    """Causally suppress raw alarms whose target windows overlap."""

    validated = _validated_prediction_frame(
        predictions,
        label=f"{target_window.label} predictions",
    )
    return _suppress_overlapping_alarms(
        _add_target_windows(validated, target_window=target_window)
    )


def _match_alarms_to_events(
    alarms: pd.DataFrame,
    *,
    eligible_events: pd.DataFrame,
) -> pd.DataFrame:
    event_groups = {
        str(resource): group["event_time"].array.asi8
        for resource, group in eligible_events.groupby(
            "resource_eic", sort=False, observed=True
        )
    }
    matches: list[dict[str, object]] = []
    for resource, alarm_group in alarms.groupby(
        "resource_eic", sort=False, observed=True
    ):
        event_times = event_groups.get(str(resource))
        if event_times is None:
            continue
        matched = np.zeros(len(event_times), dtype=bool)
        for alarm in alarm_group.itertuples(index=False):
            start_ns = int(alarm.target_window_start.value)
            end_ns = int(alarm.target_window_end.value)
            event_index = int(np.searchsorted(event_times, start_ns, side="left"))
            while event_index < len(event_times) and matched[event_index]:
                event_index += 1
            if event_index >= len(event_times) or event_times[event_index] > end_ns:
                continue
            matched[event_index] = True
            event_ns = int(event_times[event_index])
            alarm_ns = int(alarm.alarm_time.value)
            matches.append(
                {
                    "resource_eic": str(resource),
                    "alarm_time": alarm.alarm_time,
                    "target_window_start": alarm.target_window_start,
                    "target_window_end": alarm.target_window_end,
                    "event_time": pd.Timestamp(event_ns, unit="ns", tz="UTC"),
                    "lead_time_hours": (event_ns - alarm_ns) / HOUR_NS,
                }
            )
    if not matches:
        return pd.DataFrame(
            {
                "resource_eic": pd.Series(dtype="string"),
                "alarm_time": pd.Series(dtype="datetime64[ns, UTC]"),
                "target_window_start": pd.Series(dtype="datetime64[ns, UTC]"),
                "target_window_end": pd.Series(dtype="datetime64[ns, UTC]"),
                "event_time": pd.Series(dtype="datetime64[ns, UTC]"),
                "lead_time_hours": pd.Series(dtype=float),
            }
        )
    return (
        pd.DataFrame(matches)
        .sort_values(["resource_eic", "alarm_time"], kind="mergesort")
        .reset_index(drop=True)
    )


def _ratio(numerator: int, denominator: int | float) -> float:
    if denominator == 0:
        return float("nan")
    return float(numerator / denominator)


def evaluate_horizon_predictions(
    reference_predictions: pd.DataFrame,
    horizon_predictions: pd.DataFrame,
    *,
    target_window: TargetWindow,
) -> HorizonEvaluation:
    """Evaluate one horizon against the common 0--1 h event reference."""

    reference = _validated_prediction_frame(
        reference_predictions,
        label="0--1 h reference predictions",
    )
    predictions = _validated_prediction_frame(
        horizon_predictions,
        label=f"{target_window.label} predictions",
    )
    reference_events = _derive_reference_events(reference)
    evaluated, censor_counts = _censor_to_reference_support(
        predictions,
        reference_predictions=reference,
        target_window=target_window,
    )
    _validate_target_consistency(
        evaluated,
        reference_events=reference_events,
    )
    eligible_events = _eligible_events(
        reference_events,
        evaluated_predictions=evaluated,
        target_window=target_window,
    )
    alarms = _suppress_overlapping_alarms(evaluated)
    matches = _match_alarms_to_events(
        alarms,
        eligible_events=eligible_events,
    )

    raw_alarm_count = int(evaluated["selected_prediction"].sum())
    alarm_count = int(len(alarms))
    detected_event_count = int(len(matches))
    eligible_event_count = int(len(eligible_events))
    false_alarm_count = alarm_count - detected_event_count
    at_risk_resource_hours = int(len(evaluated))
    at_risk_resource_days = at_risk_resource_hours / 24.0
    median_lead_time = (
        float(matches["lead_time_hours"].median())
        if detected_event_count
        else float("nan")
    )

    metrics: dict[str, int | float] = {
        **censor_counts,
        "evaluation_resource_count": int(evaluated["resource_eic"].nunique()),
        "reference_event_count_total": int(len(reference_events)),
        "eligible_event_count": eligible_event_count,
        "detected_event_count": detected_event_count,
        "missed_event_count": eligible_event_count - detected_event_count,
        "event_detection_rate": _ratio(
            detected_event_count,
            eligible_event_count,
        ),
        "evaluated_raw_selected_alarm_count": raw_alarm_count,
        "deduplicated_alarm_count": alarm_count,
        "suppressed_alarm_count": raw_alarm_count - alarm_count,
        "false_alarm_count": false_alarm_count,
        "at_risk_resource_hours": at_risk_resource_hours,
        "at_risk_resource_days": at_risk_resource_days,
        "false_alarms_per_at_risk_resource_day": _ratio(
            false_alarm_count,
            at_risk_resource_days,
        ),
        "median_lead_time_hours": median_lead_time,
        "deduplicated_alarms_per_detected_event": _ratio(
            alarm_count,
            detected_event_count,
        ),
    }
    return HorizonEvaluation(
        metrics=metrics,
        eligible_events=eligible_events,
        alarms=alarms,
        matches=matches,
    )


def _default_run_spec(
    *,
    split_strategy: str,
    target_column: str,
) -> ModelRunSpec:
    return ModelRunSpec(
        model_family=MODEL_FAMILY_LIGHTGBM,
        model_profile=MODEL_PROFILE_BASELINE,
        split_strategy=split_strategy,
        target_column=target_column,
        run_name=MODEL_FAMILY_LIGHTGBM,
        prediction_model_type=MODEL_PROFILE_BASELINE,
        run_variant=DEFAULT_RUN_VARIANT,
    )


def _relative_label(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def _strict_run_audit(
    spec: ModelRunSpec,
    *,
    runs_root: Path,
    model_data_batch: ModelDataBatchMetadata,
) -> dict[str, object]:
    """Run the complete model-matrix audit for one event-evaluation source."""

    return _audit_run(
        spec,
        runs_root=runs_root,
        information_set=DEFAULT_INFORMATION_SET,
        model_data_batch=model_data_batch,
        validate_model_bundle_semantics=True,
        recompute_prediction_metrics=True,
        require_full_metric_contract=True,
        allow_historical_runtime_versions=True,
    )


def _validated_audit_value(
    audit_row: Mapping[str, object],
    field: str,
    *,
    pattern: re.Pattern[str] | None = None,
) -> str:
    value = audit_row.get(field)
    if not isinstance(value, str) or not value.strip():
        raise EventAlarmEvaluationError(
            f"Strict run audit is missing a valid {field}."
        )
    normalized = value.strip()
    if pattern is not None and pattern.fullmatch(normalized) is None:
        raise EventAlarmEvaluationError(
            f"Strict run audit has an invalid {field}: {value!r}."
        )
    return normalized


def _assert_artifact_sha256(path: Path, expected_sha256: str, *, label: str) -> None:
    actual_sha256 = sha256_file(path)
    if actual_sha256 != expected_sha256:
        raise EventAlarmEvaluationError(
            f"{label} no longer matches its validated run generation: {path}."
        )


def _load_audited_prediction_artifact(
    spec: ModelRunSpec,
    *,
    runs_root: Path,
    model_data_batch: ModelDataBatchMetadata,
) -> AuditedPredictionArtifact:
    audit_row = _strict_run_audit(
        spec,
        runs_root=runs_root,
        model_data_batch=model_data_batch,
    )
    if audit_row.get("status") != "complete":
        raise EventAlarmEvaluationError(
            f"Strict run audit did not complete for {spec.run_id}."
        )
    for field, expected in (
        ("model_data_batch_id", model_data_batch.batch_id),
        ("model_data_manifest_sha256", model_data_batch.manifest_sha256),
    ):
        actual = _validated_audit_value(audit_row, field)
        if actual != expected:
            raise EventAlarmEvaluationError(
                f"Strict run audit reports {field}={actual!r}; expected {expected!r}."
            )

    prediction_sha256 = _validated_audit_value(
        audit_row,
        "predictions_sha256",
        pattern=SHA256_PATTERN,
    )
    generation_id = _validated_audit_value(
        audit_row,
        "run_generation_id",
        pattern=RUN_GENERATION_ID_PATTERN,
    )
    manifest_sha256 = _validated_audit_value(
        audit_row,
        "run_manifest_sha256",
        pattern=SHA256_PATTERN,
    )
    analysis_dir = spec.analysis_dir(runs_root)
    prediction_path = analysis_dir / "test_predictions.parquet"
    manifest_path = run_manifest_path(analysis_dir.parent)
    _assert_artifact_sha256(
        manifest_path,
        manifest_sha256,
        label="Run manifest",
    )
    _assert_artifact_sha256(
        prediction_path,
        prediction_sha256,
        label="Prediction artifact",
    )
    frame = load_prediction_artifact(
        prediction_path,
        spec=spec,
        information_set=DEFAULT_INFORMATION_SET,
        retained_v1_manifest_sha256=prediction_sha256,
    )
    _assert_artifact_sha256(
        prediction_path,
        prediction_sha256,
        label="Prediction artifact",
    )
    _assert_artifact_sha256(
        manifest_path,
        manifest_sha256,
        label="Run manifest",
    )
    return AuditedPredictionArtifact(
        frame=frame,
        path=prediction_path,
        sha256=prediction_sha256,
        run_generation_id=generation_id,
        manifest_path=manifest_path,
        manifest_sha256=manifest_sha256,
    )


def _validated_provenance_string(value: object, *, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EventAlarmEvaluationError(
            f"Event/alarm source provenance has invalid {field}: {value!r}."
        )
    return value.strip()


def _output_provenance(metrics: pd.DataFrame) -> dict[str, object]:
    required_columns = {
        "model_data_batch_id",
        "model_data_manifest_sha256",
        "run_generation_id",
        "run_manifest_path",
        "run_manifest_sha256",
        "prediction_path",
        "prediction_sha256",
        "reference_run_generation_id",
        "reference_run_manifest_path",
        "reference_run_manifest_sha256",
        "reference_prediction_path",
        "reference_prediction_sha256",
    }
    missing = sorted(required_columns.difference(metrics.columns))
    if missing:
        raise EventAlarmEvaluationError(
            "Event/alarm metrics are missing provenance columns: "
            + ", ".join(missing)
        )

    batch_ids = {
        _validated_provenance_string(value, field="model_data_batch_id")
        for value in metrics["model_data_batch_id"]
    }
    manifest_digests = {
        _validated_provenance_string(
            value,
            field="model_data_manifest_sha256",
        )
        for value in metrics["model_data_manifest_sha256"]
    }
    if len(batch_ids) != 1 or "" in batch_ids:
        raise EventAlarmEvaluationError(
            "Event/alarm metrics must reference one non-blank model-data batch."
        )
    if (
        len(manifest_digests) != 1
        or SHA256_PATTERN.fullmatch(next(iter(manifest_digests))) is None
    ):
        raise EventAlarmEvaluationError(
            "Event/alarm metrics must reference one valid model-data manifest SHA-256."
        )

    sources: dict[str, dict[str, str]] = {}
    for row in metrics.to_dict(orient="records"):
        for prefix in ("", "reference_"):
            generation_id = _validated_provenance_string(
                row[f"{prefix}run_generation_id"],
                field=f"{prefix}run_generation_id",
            )
            manifest_path_value = _validated_provenance_string(
                row[f"{prefix}run_manifest_path"],
                field=f"{prefix}run_manifest_path",
            )
            manifest_sha256 = _validated_provenance_string(
                row[f"{prefix}run_manifest_sha256"],
                field=f"{prefix}run_manifest_sha256",
            )
            prediction_path_value = _validated_provenance_string(
                row[f"{prefix}prediction_path"],
                field=f"{prefix}prediction_path",
            )
            prediction_sha256 = _validated_provenance_string(
                row[f"{prefix}prediction_sha256"],
                field=f"{prefix}prediction_sha256",
            )
            if RUN_GENERATION_ID_PATTERN.fullmatch(generation_id) is None:
                raise EventAlarmEvaluationError(
                    f"Invalid source run_generation_id: {generation_id!r}."
                )
            if (
                SHA256_PATTERN.fullmatch(manifest_sha256) is None
                or SHA256_PATTERN.fullmatch(prediction_sha256) is None
            ):
                raise EventAlarmEvaluationError(
                    "Event/alarm source provenance contains an invalid SHA-256."
                )
            source = {
                "run_generation_id": generation_id,
                "run_manifest_path": manifest_path_value,
                "run_manifest_sha256": manifest_sha256,
                "prediction_path": prediction_path_value,
                "prediction_sha256": prediction_sha256,
            }
            previous = sources.setdefault(generation_id, source)
            if previous != source:
                raise EventAlarmEvaluationError(
                    "One run generation maps to conflicting source provenance: "
                    f"{generation_id}."
                )

    ordered_sources = [sources[key] for key in sorted(sources)]
    return {
        "model_data_batch_id": next(iter(batch_ids)),
        "model_data_manifest_sha256": next(iter(manifest_digests)),
        "run_generation_count": len(ordered_sources),
        "run_generations": ordered_sources,
    }


def evaluate_default_known_at_t_lightgbm(
    runs_root: Path,
    *,
    model_data_dir: Path | None = None,
) -> pd.DataFrame:
    """Evaluate the complete default LightGBM start grid from current artifacts."""

    runs_root = Path(runs_root)
    model_data_batch = _validate_official_model_data_profiles(
        DEFAULT_INFORMATION_SET,
        model_data_dir=model_data_dir,
    )
    rows: list[dict[str, object]] = []
    for split_strategy in SPLIT_STRATEGY_CHOICES:
        reference_spec = _default_run_spec(
            split_strategy=split_strategy,
            target_column=REFERENCE_TARGET_COLUMN,
        )
        reference = _load_audited_prediction_artifact(
            reference_spec,
            runs_root=runs_root,
            model_data_batch=model_data_batch,
        )

        for target_column in START_TARGET_COLUMNS:
            target_window = TargetWindow.from_target_column(target_column)
            spec = _default_run_spec(
                split_strategy=split_strategy,
                target_column=target_column,
            )
            if target_column == REFERENCE_TARGET_COLUMN:
                horizon = reference
            else:
                horizon = _load_audited_prediction_artifact(
                    spec,
                    runs_root=runs_root,
                    model_data_batch=model_data_batch,
                )
            evaluation = evaluate_horizon_predictions(
                reference.frame,
                horizon.frame,
                target_window=target_window,
            )
            rows.append(
                {
                    "contract_version": EVENT_ALARM_EVALUATION_CONTRACT_VERSION,
                    "information_set": DEFAULT_INFORMATION_SET,
                    "model_family": MODEL_FAMILY_LIGHTGBM,
                    "model_profile": MODEL_PROFILE_BASELINE,
                    "run_variant": DEFAULT_RUN_VARIANT,
                    "model_data_batch_id": model_data_batch.batch_id,
                    "model_data_manifest_sha256": model_data_batch.manifest_sha256,
                    "split_strategy": split_strategy,
                    "target_column": target_column,
                    "target_window": target_window.label,
                    "first_lead_hour": target_window.first_lead_hour,
                    "last_lead_hour": target_window.upper_hour,
                    **evaluation.metrics,
                    "run_generation_id": horizon.run_generation_id,
                    "run_manifest_path": _relative_label(horizon.manifest_path),
                    "run_manifest_sha256": horizon.manifest_sha256,
                    "prediction_path": _relative_label(horizon.path),
                    "prediction_sha256": horizon.sha256,
                    "reference_run_generation_id": reference.run_generation_id,
                    "reference_run_manifest_path": _relative_label(
                        reference.manifest_path
                    ),
                    "reference_run_manifest_sha256": reference.manifest_sha256,
                    "reference_prediction_path": _relative_label(reference.path),
                    "reference_prediction_sha256": reference.sha256,
                }
            )
    _assert_model_data_batch_unchanged(model_data_batch)
    return pd.DataFrame(rows)


def write_event_alarm_outputs(
    metrics: pd.DataFrame,
    *,
    output_csv: Path,
    metadata_json: Path,
) -> EventAlarmOutputs:
    """Atomically write summary metrics and deterministic method metadata."""

    if metrics.empty:
        raise EventAlarmEvaluationError("Cannot write an empty event/alarm evaluation.")
    output_csv = Path(output_csv)
    metadata_json = Path(metadata_json)
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    metadata_json.parent.mkdir(parents=True, exist_ok=True)
    temporary_csv = output_csv.with_name(f"{output_csv.name}.tmp")
    temporary_json = metadata_json.with_name(f"{metadata_json.name}.tmp")
    temporary_csv.unlink(missing_ok=True)
    temporary_json.unlink(missing_ok=True)
    try:
        provenance = _output_provenance(metrics)
        metrics.to_csv(temporary_csv, index=False, lineterminator="\n")
        metadata = {
            "contract_version": EVENT_ALARM_EVALUATION_CONTRACT_VERSION,
            "scope": {
                "information_set": DEFAULT_INFORMATION_SET,
                "model_family": MODEL_FAMILY_LIGHTGBM,
                "model_profile": MODEL_PROFILE_BASELINE,
                "run_variant": DEFAULT_RUN_VARIANT,
                "split_strategies": list(SPLIT_STRATEGY_CHOICES),
                "target_columns": list(START_TARGET_COLUMNS),
            },
            "definitions": EVALUATION_DEFINITIONS,
            "source_provenance": provenance,
            "limitations": [
                (
                    "Metrics describe the stored final-test threshold decisions; "
                    "they do not estimate prospective alert utility."
                ),
                (
                    "One-to-one matching allows at most one detected event per "
                    "retained alarm window when several starts fall inside it."
                ),
                (
                    "For one-hour point windows, consecutive hourly alarms have "
                    "non-overlapping event times and are therefore not suppressed."
                ),
                (
                    "Chronological and resource-disjoint splits have different "
                    "test populations and should not be treated as paired estimates."
                ),
            ],
            "row_count": int(len(metrics)),
            "metrics_csv_sha256": sha256_file(temporary_csv),
        }
        temporary_json.write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary_csv.replace(output_csv)
        temporary_json.replace(metadata_json)
    except Exception:
        temporary_csv.unlink(missing_ok=True)
        temporary_json.unlink(missing_ok=True)
        raise
    return EventAlarmOutputs(
        metrics_csv=output_csv,
        metadata_json=metadata_json,
    )


def build_argument_parser() -> argparse.ArgumentParser:
    """Build the command-line interface."""

    parser = argparse.ArgumentParser(
        description=(
            "Evaluate default known_at_t LightGBM outage-start predictions as "
            "deduplicated event alarms."
        )
    )
    parser.add_argument(
        "--runs-root",
        type=Path,
        default=DEFAULT_RUNS_ROOT,
        help="Canonical known_at_t runs directory.",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=DEFAULT_OUTPUT_CSV,
        help="Destination for the 18-row summary CSV.",
    )
    parser.add_argument(
        "--model-data-dir",
        type=Path,
        default=None,
        help="Optional relocated directory containing the official model-data batch.",
    )
    parser.add_argument(
        "--metadata-json",
        type=Path,
        default=DEFAULT_METADATA_JSON,
        help="Destination for method definitions and output provenance.",
    )
    return parser


def main() -> None:
    """Run the fixed-scope event/alarm evaluation."""

    args = build_argument_parser().parse_args()
    metrics = evaluate_default_known_at_t_lightgbm(
        args.runs_root,
        model_data_dir=args.model_data_dir,
    )
    outputs = write_event_alarm_outputs(
        metrics,
        output_csv=args.output_csv,
        metadata_json=args.metadata_json,
    )
    print(
        f"Event/alarm evaluation complete: {len(metrics)} rows -> {outputs.metrics_csv}"
    )
    print(f"Definitions and provenance -> {outputs.metadata_json}")


if __name__ == "__main__":
    main()
