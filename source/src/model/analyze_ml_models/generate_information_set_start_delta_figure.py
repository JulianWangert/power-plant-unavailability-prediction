"""Generate the descriptive cross-information-set LightGBM start delta figure.

The workflow reads the two final ``model_matrix_audit.csv`` exports and their
adjacent status sidecars. It selects the complete default full-baseline LightGBM
outage-start cells, proves exact test-population identity before subtracting
metrics, and writes a compact 2x2 figure plus hash-bound CSV/JSON provenance
outside ``outputs/model``.

Run from the repository root with:

``python -m model.analyze_ml_models.generate_information_set_start_delta_figure``
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import re

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from model.analyze_ml_models.evaluate_model_matrix import (
    ALLOWED_DEFAULT_MODEL_RUN_COUNT,
    EXPECTED_MODEL_RUN_COUNT,
    MODEL_COMPARISON_CONTRACT_VERSION,
    RETAINED_HISTORICAL_VALIDATION_MODE,
    allowed_default_model_runs,
    expected_model_runs,
)
from model.data_io.contracts import START_TARGET_COLUMNS
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
)
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_PROFILE_BASELINE,
)
from model.output_paths import DEFAULT_RUN_VARIANT
from model.run_generation_contract import sha256_file


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "outputs" / "thesis_figures"

OUTPUT_STEM = "information_set_lightgbm_start_deltas"
AUDIT_FILENAME = "model_matrix_audit.csv"
AUDIT_STATUS_FILENAME = "model_matrix_audit.json"
CONTRACT_VERSION = 2
SPLIT_STRATEGIES = ("time", "resource_eic")
SPLIT_LABELS = {
    "time": "Chronological split",
    "resource_eic": "Resource-disjoint split",
}
METRIC_COLUMNS = ("raw_average_precision", "matthews_corrcoef")
IDENTITY_COLUMNS = (
    "test_population_digest",
    "n_samples",
    "positive_samples",
    "resource_count",
)
OPTIONAL_ARTIFACT_HASH_COLUMNS = (
    "metrics_json_sha256",
    "metrics_csv_sha256",
    "predictions_sha256",
)
KEY_COLUMNS = ("split_strategy", "target_column")
REQUIRED_AUDIT_COLUMNS = {
    "run_id",
    "run_generation_id",
    "model_family",
    "model_profile",
    "split_strategy",
    "target_group",
    "target_window",
    "target_column",
    "run_variant",
    "downsampled",
    "status",
    "error",
    "run_manifest_path",
    "run_manifest_sha256",
    "n_samples",
    "positive_samples",
    "resource_count",
    "input_signature_digest",
    "test_population_digest",
    "raw_average_precision",
    "matthews_corrcoef",
    "model_data_batch_id",
    "model_data_manifest_sha256",
    "metrics_json_sha256",
    "metrics_csv_sha256",
    "predictions_sha256",
}
PROVENANCE_SOURCE_COLUMNS = (
    "run_id",
    "run_generation_id",
    "model_data_batch_id",
    "model_data_manifest_sha256",
    "metrics_json_sha256",
    "metrics_csv_sha256",
    "predictions_sha256",
    "raw_average_precision",
    "matthews_corrcoef",
)
HEX_SHA256 = re.compile(r"[0-9a-f]{64}")
HEX_RUN_GENERATION_ID = re.compile(r"[0-9a-f]{32}")
TARGET_WINDOW = re.compile(r"_next_(\d+)_(\d+)h$")


class InformationSetDeltaFigureError(RuntimeError):
    """Raised when the cross-information-set figure contract is not satisfied."""


@dataclass(frozen=True)
class AuditSource:
    """Validated selected rows and file identity for one audit export."""

    information_set: str
    path: Path
    sha256: str
    validation_mode: str
    total_rows: int
    rows: pd.DataFrame


@dataclass(frozen=True)
class FigureOutputs:
    """Paths written by the information-set delta workflow."""

    png: Path
    pdf: Path
    provenance_csv: Path
    provenance_json: Path


def default_audit_path(information_set: str) -> Path:
    """Return the final model-matrix audit path for one information set."""

    if information_set not in (
        INFORMATION_SET_KNOWN_AT_T,
        INFORMATION_SET_KNOWN_FUTURES,
    ):
        raise ValueError(f"Unsupported information set: {information_set!r}.")
    return (
        MODEL_OUTPUT_ROOT
        / information_set
        / "summaries"
        / "model_comparison"
        / AUDIT_FILENAME
    )


def _relative_label(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return str(resolved)


def _target_window(target_column: str) -> str:
    match = TARGET_WINDOW.search(target_column)
    if match is None:
        raise InformationSetDeltaFigureError(
            f"Unsupported outage-start target column: {target_column!r}."
        )
    return f"{match.group(1)}_{match.group(2)}h"


def _horizon_label(target_column: str) -> str:
    window = _target_window(target_column)
    lower, upper_with_h = window.split("_", maxsplit=1)
    return f"{lower}-{upper_with_h[:-1]} h"


def _require_columns(frame: pd.DataFrame, path: Path) -> None:
    missing = sorted(REQUIRED_AUDIT_COLUMNS.difference(frame.columns))
    if missing:
        raise InformationSetDeltaFigureError(
            f"{path} is missing required columns: {', '.join(missing)}."
        )


def _load_audit_status(path: Path) -> dict[str, object]:
    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(
            f"Missing or invalid model-matrix audit status: {path}."
        )
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise InformationSetDeltaFigureError(
            f"Could not read model-matrix audit status {path}: {exc}."
        ) from exc
    if not isinstance(value, dict):
        raise InformationSetDeltaFigureError(
            f"Model-matrix audit status must be a JSON object: {path}."
        )
    return value


def _validate_audit_status_contract(
    status: Mapping[str, object],
    *,
    path: Path,
    information_set: str,
    audit_csv_sha256: str,
) -> None:
    expected_fields: dict[str, object] = {
        "contract_version": MODEL_COMPARISON_CONTRACT_VERSION,
        "information_set": information_set,
        "audit_csv_sha256": audit_csv_sha256,
        "status": "complete",
        "expected_runs": EXPECTED_MODEL_RUN_COUNT,
        "allowed_default_runs": ALLOWED_DEFAULT_MODEL_RUN_COUNT,
        "missing_runs": 0,
        "invalid_runs": 0,
    }
    for field, expected in expected_fields.items():
        actual = status.get(field)
        if type(actual) is not type(expected) or actual != expected:
            raise InformationSetDeltaFigureError(
                f"Model-matrix audit status {path} has {field}="
                f"{actual!r}; expected {expected!r}."
            )
    validation_mode = status.get("validation_mode")
    if validation_mode not in {"strict", RETAINED_HISTORICAL_VALIDATION_MODE}:
        raise InformationSetDeltaFigureError(
            f"Model-matrix audit status {path} has validation_mode="
            f"{validation_mode!r}; expected a final strict validation mode."
        )
    for field in (
        "inconsistent_signature_profiles",
        "unexpected_default_prediction_artifacts",
    ):
        if status.get(field) != []:
            raise InformationSetDeltaFigureError(
                f"Model-matrix audit status {path} has non-empty {field}."
            )


def _validate_complete_audit(
    frame: pd.DataFrame,
    status: Mapping[str, object],
    *,
    information_set: str,
    status_path: Path,
) -> None:
    run_ids = frame["run_id"].astype(str)
    if run_ids.duplicated().any():
        raise InformationSetDeltaFigureError(
            f"{information_set} contains duplicate audit run_id values."
        )

    expected_run_ids = {spec.run_id for spec in expected_model_runs()}
    allowed_run_ids = {spec.run_id for spec in allowed_default_model_runs()}
    observed_run_ids = set(run_ids)
    missing_run_ids = sorted(expected_run_ids.difference(observed_run_ids))
    unexpected_run_ids = sorted(observed_run_ids.difference(allowed_run_ids))
    if missing_run_ids or unexpected_run_ids:
        raise InformationSetDeltaFigureError(
            f"{information_set} is not the current complete model matrix; "
            f"missing_run_ids={missing_run_ids}, "
            f"unexpected_run_ids={unexpected_run_ids}."
        )
    if not frame["status"].eq("complete").all():
        raise InformationSetDeltaFigureError(
            f"{information_set} final strict audit contains non-complete rows."
        )
    if not frame["error"].astype(str).str.strip().eq("").all():
        raise InformationSetDeltaFigureError(
            f"{information_set} final strict audit contains non-empty errors."
        )

    supplemental_count = len(observed_run_ids.difference(expected_run_ids))
    expected_counts = {
        "audited_runs": len(frame),
        "complete_runs": len(frame),
        "required_complete_runs": EXPECTED_MODEL_RUN_COUNT,
        "audited_supplemental_runs": supplemental_count,
    }
    for field, expected in expected_counts.items():
        actual = status.get(field)
        if type(actual) is not int or actual != expected:
            raise InformationSetDeltaFigureError(
                f"Model-matrix audit status {status_path} has {field}="
                f"{actual!r}; expected {expected!r} from the CSV."
            )

    batch_ids = frame["model_data_batch_id"].astype(str).str.strip().unique()
    manifest_hashes = (
        frame["model_data_manifest_sha256"].astype(str).str.strip().unique()
    )
    if (
        len(batch_ids) != 1
        or not batch_ids[0]
        or len(manifest_hashes) != 1
        or HEX_SHA256.fullmatch(manifest_hashes[0]) is None
    ):
        raise InformationSetDeltaFigureError(
            f"{information_set} audit rows do not share valid model-data provenance."
        )
    if (
        status.get("model_data_batch_id") != batch_ids[0]
        or status.get("model_data_manifest_sha256") != manifest_hashes[0]
    ):
        raise InformationSetDeltaFigureError(
            f"{information_set} audit rows disagree with sidecar provenance "
            f"in {status_path}."
        )


def _strict_false(series: pd.Series, *, label: str) -> None:
    normalized = series.astype(str).str.strip().str.lower()
    if not normalized.eq("false").all():
        raise InformationSetDeltaFigureError(f"{label} must be false for every cell.")


def _validate_hashes(frame: pd.DataFrame, *, information_set: str) -> None:
    run_generation_ids = frame["run_generation_id"].astype(str).str.strip()
    if not run_generation_ids.map(
        lambda value: HEX_RUN_GENERATION_ID.fullmatch(value) is not None
    ).all():
        raise InformationSetDeltaFigureError(
            f"{information_set} contains an invalid run_generation_id."
        )
    for column in (
        "run_manifest_sha256",
        "model_data_manifest_sha256",
        "input_signature_digest",
        "test_population_digest",
    ):
        values = frame[column].astype(str).str.strip()
        if not values.map(
            lambda value: HEX_SHA256.fullmatch(value) is not None
        ).all():
            raise InformationSetDeltaFigureError(
                f"{information_set} contains an invalid {column} value."
            )
    for column in OPTIONAL_ARTIFACT_HASH_COLUMNS:
        values = frame[column].astype(str).str.strip()
        if not values.map(
            lambda value: not value or HEX_SHA256.fullmatch(value) is not None
        ).all():
            raise InformationSetDeltaFigureError(
                f"{information_set} contains an invalid {column} value."
            )
    if not frame["run_manifest_path"].astype(str).str.strip().ne("").all():
        raise InformationSetDeltaFigureError(
            f"{information_set} contains an empty run_manifest_path."
        )


def _validate_numeric_columns(
    frame: pd.DataFrame,
    *,
    information_set: str,
) -> pd.DataFrame:
    validated = frame.copy()
    for column in ("n_samples", "positive_samples", "resource_count"):
        values = pd.to_numeric(validated[column], errors="coerce")
        if (
            values.isna().any()
            or (values <= 0).any()
            or not np.equal(values, np.floor(values)).all()
        ):
            raise InformationSetDeltaFigureError(
                f"{information_set} contains invalid {column} values."
            )
        validated[column] = values.astype(np.int64)
    limits = {
        "raw_average_precision": (0.0, 1.0),
        "matthews_corrcoef": (-1.0, 1.0),
    }
    for column, (lower, upper) in limits.items():
        values = pd.to_numeric(validated[column], errors="coerce")
        if values.isna().any() or not values.between(lower, upper).all():
            raise InformationSetDeltaFigureError(
                f"{information_set} contains invalid {column} values."
            )
        validated[column] = values.astype(float)
    return validated


def _validate_expected_grid(frame: pd.DataFrame, *, information_set: str) -> None:
    expected = {
        (split_strategy, target_column)
        for split_strategy in SPLIT_STRATEGIES
        for target_column in START_TARGET_COLUMNS
    }
    observed = set(
        frame.loc[:, KEY_COLUMNS].itertuples(index=False, name=None)
    )
    if frame.duplicated(list(KEY_COLUMNS)).any():
        raise InformationSetDeltaFigureError(
            f"{information_set} contains duplicate split/target cells."
        )
    if observed != expected:
        missing = sorted(expected.difference(observed))
        unexpected = sorted(observed.difference(expected))
        raise InformationSetDeltaFigureError(
            f"{information_set} does not contain the exact 18-cell start grid; "
            f"missing={missing}, unexpected={unexpected}."
        )
    expected_windows = frame["target_column"].map(_target_window)
    if not frame["target_window"].astype(str).equals(expected_windows):
        raise InformationSetDeltaFigureError(
            f"{information_set} target_window values disagree with target_column."
        )


def load_audit_source(path: Path, *, information_set: str) -> AuditSource:
    """Load and validate the exact default LightGBM start grid from one audit."""

    path = Path(path)
    if not path.is_file() or path.is_symlink():
        raise FileNotFoundError(f"Missing or invalid model-matrix audit: {path}.")
    audit_bytes = path.read_bytes()
    audit_sha256 = hashlib.sha256(audit_bytes).hexdigest()
    status_path = path.with_name(AUDIT_STATUS_FILENAME)
    status = _load_audit_status(status_path)
    _validate_audit_status_contract(
        status,
        path=status_path,
        information_set=information_set,
        audit_csv_sha256=audit_sha256,
    )
    frame = pd.read_csv(io.BytesIO(audit_bytes), keep_default_na=False)
    if frame.empty:
        raise InformationSetDeltaFigureError(f"Model-matrix audit is empty: {path}.")
    _require_columns(frame, path)
    _validate_hashes(frame, information_set=information_set)
    _validate_complete_audit(
        frame,
        status,
        information_set=information_set,
        status_path=status_path,
    )
    selected = frame.loc[
        frame["status"].eq("complete")
        & frame["run_variant"].eq(DEFAULT_RUN_VARIANT)
        & frame["model_family"].eq(MODEL_FAMILY_LIGHTGBM)
        & frame["model_profile"].eq(MODEL_PROFILE_BASELINE)
        & frame["target_group"].eq("start")
    ].copy()
    if selected.empty:
        raise InformationSetDeltaFigureError(
            f"{information_set} has no complete default full-baseline "
            "LightGBM start cells."
        )
    if not selected["error"].astype(str).str.strip().eq("").all():
        raise InformationSetDeltaFigureError(
            f"{information_set} complete cells contain non-empty errors."
        )
    _strict_false(
        selected["downsampled"],
        label=f"{information_set} selected downsampled flag",
    )
    selected = _validate_numeric_columns(selected, information_set=information_set)
    _validate_expected_grid(selected, information_set=information_set)
    if selected["run_id"].duplicated().any():
        raise InformationSetDeltaFigureError(
            f"{information_set} contains duplicate selected run_id values."
        )
    return AuditSource(
        information_set=information_set,
        path=path.resolve(),
        sha256=audit_sha256,
        validation_mode=str(status["validation_mode"]),
        total_rows=len(frame),
        rows=selected.reset_index(drop=True),
    )


def build_delta_provenance(
    known_at_t: AuditSource,
    known_futures: AuditSource,
) -> pd.DataFrame:
    """Validate cross-set identity and calculate retrospective metric deltas."""

    if known_at_t.information_set != INFORMATION_SET_KNOWN_AT_T:
        raise ValueError("known_at_t source has the wrong information-set label.")
    if known_futures.information_set != INFORMATION_SET_KNOWN_FUTURES:
        raise ValueError("known_futures source has the wrong information-set label.")

    source_columns = (
        *KEY_COLUMNS,
        "target_window",
        *IDENTITY_COLUMNS,
        *PROVENANCE_SOURCE_COLUMNS,
    )
    left = known_at_t.rows.loc[:, source_columns].rename(
        columns={
            column: f"{INFORMATION_SET_KNOWN_AT_T}_{column}"
            for column in source_columns
            if column not in KEY_COLUMNS
        }
    )
    right = known_futures.rows.loc[:, source_columns].rename(
        columns={
            column: f"{INFORMATION_SET_KNOWN_FUTURES}_{column}"
            for column in source_columns
            if column not in KEY_COLUMNS
        }
    )
    joined = left.merge(
        right,
        on=list(KEY_COLUMNS),
        how="outer",
        validate="one_to_one",
        indicator=True,
    )
    if not joined["_merge"].eq("both").all():
        unmatched = joined.loc[
            joined["_merge"] != "both", [*KEY_COLUMNS, "_merge"]
        ].to_dict(orient="records")
        raise InformationSetDeltaFigureError(
            f"Information-set audit grids do not match exactly: {unmatched}."
        )
    joined = joined.drop(columns="_merge")

    for column in ("target_window", *IDENTITY_COLUMNS):
        left_column = f"{INFORMATION_SET_KNOWN_AT_T}_{column}"
        right_column = f"{INFORMATION_SET_KNOWN_FUTURES}_{column}"
        matches = joined[left_column].eq(joined[right_column])
        if not matches.all():
            mismatch = joined.loc[
                ~matches,
                [*KEY_COLUMNS, left_column, right_column],
            ].iloc[0]
            raise InformationSetDeltaFigureError(
                "Cross-information-set population identity failed for "
                f"{column} at {mismatch['split_strategy']}/"
                f"{mismatch['target_column']}: "
                f"{mismatch[left_column]!r} != {mismatch[right_column]!r}."
            )

    for column in ("model_data_batch_id", "model_data_manifest_sha256"):
        left_column = f"{INFORMATION_SET_KNOWN_AT_T}_{column}"
        right_column = f"{INFORMATION_SET_KNOWN_FUTURES}_{column}"
        if not joined[left_column].eq(joined[right_column]).all():
            raise InformationSetDeltaFigureError(
                f"Information-set audits disagree on {column}."
            )

    horizon_rank = {
        target_column: index
        for index, target_column in enumerate(START_TARGET_COLUMNS)
    }
    split_rank = {
        split_strategy: index
        for index, split_strategy in enumerate(SPLIT_STRATEGIES)
    }
    joined["horizon_index"] = joined["target_column"].map(horizon_rank)
    joined["target_window"] = joined[
        f"{INFORMATION_SET_KNOWN_AT_T}_target_window"
    ]
    joined["test_population_digest"] = joined[
        f"{INFORMATION_SET_KNOWN_AT_T}_test_population_digest"
    ]
    for column in ("n_samples", "positive_samples", "resource_count"):
        joined[column] = joined[f"{INFORMATION_SET_KNOWN_AT_T}_{column}"]
    for metric in METRIC_COLUMNS:
        joined[f"{metric}_delta"] = (
            joined[f"{INFORMATION_SET_KNOWN_FUTURES}_{metric}"]
            - joined[f"{INFORMATION_SET_KNOWN_AT_T}_{metric}"]
        )
    joined["population_identity_validated"] = True
    joined["inference_scope"] = "retrospective_descriptive_no_paired_ci"
    joined["known_at_t_audit_path"] = _relative_label(known_at_t.path)
    joined["known_at_t_audit_sha256"] = known_at_t.sha256
    joined["known_futures_audit_path"] = _relative_label(known_futures.path)
    joined["known_futures_audit_sha256"] = known_futures.sha256

    output_columns = (
        "split_strategy",
        "target_window",
        "target_column",
        "horizon_index",
        "test_population_digest",
        "n_samples",
        "positive_samples",
        "resource_count",
        "population_identity_validated",
        "inference_scope",
        *(
            f"{information_set}_{column}"
            for information_set in (
                INFORMATION_SET_KNOWN_AT_T,
                INFORMATION_SET_KNOWN_FUTURES,
            )
            for column in PROVENANCE_SOURCE_COLUMNS
        ),
        "raw_average_precision_delta",
        "matthews_corrcoef_delta",
        "known_at_t_audit_path",
        "known_at_t_audit_sha256",
        "known_futures_audit_path",
        "known_futures_audit_sha256",
    )
    return (
        joined.sort_values(
            by=["split_strategy", "horizon_index"],
            key=lambda values: (
                values.map(split_rank)
                if values.name == "split_strategy"
                else values
            ),
            kind="mergesort",
        )
        .loc[:, output_columns]
        .reset_index(drop=True)
    )


def _figure_context() -> Mapping[str, object]:
    return {
        "font.family": "DejaVu Sans",
        "font.size": 9.5,
        "axes.titlesize": 10.5,
        "axes.labelsize": 9.5,
        "xtick.labelsize": 8.3,
        "ytick.labelsize": 8.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    }


def build_figure(data: pd.DataFrame) -> plt.Figure:
    """Build the 2x2 point-only AP/MCC delta figure."""

    required = {
        "split_strategy",
        "target_column",
        "horizon_index",
        "raw_average_precision_delta",
        "matthews_corrcoef_delta",
    }
    missing = sorted(required.difference(data.columns))
    if missing:
        raise KeyError(f"Delta data is missing columns: {', '.join(missing)}.")
    if len(data) != len(SPLIT_STRATEGIES) * len(START_TARGET_COLUMNS):
        raise InformationSetDeltaFigureError(
            "Delta figure requires exactly 18 validated cells."
        )

    metric_rows = (
        ("raw_average_precision_delta", "Delta raw average precision"),
        ("matthews_corrcoef_delta", "Delta MCC"),
    )
    horizon_labels = [_horizon_label(target) for target in START_TARGET_COLUMNS]
    with plt.rc_context(_figure_context()):
        fig, axes = plt.subplots(
            2,
            2,
            figsize=(8.9, 5.35),
            sharex=True,
            sharey="row",
            squeeze=False,
        )
        for row_index, (metric, label) in enumerate(metric_rows):
            row_values = pd.to_numeric(data[metric], errors="coerce").to_numpy(
                dtype=float
            )
            if not np.isfinite(row_values).all():
                raise InformationSetDeltaFigureError(
                    f"Delta figure contains non-finite {metric} values."
                )
            max_absolute = float(np.max(np.abs(row_values)))
            limit = max(1e-6, max_absolute * 1.12)
            for column_index, split_strategy in enumerate(SPLIT_STRATEGIES):
                ax = axes[row_index, column_index]
                rows = data.loc[
                    data["split_strategy"].eq(split_strategy)
                ].sort_values("horizon_index", kind="mergesort")
                if rows["horizon_index"].tolist() != list(
                    range(len(START_TARGET_COLUMNS))
                ):
                    raise InformationSetDeltaFigureError(
                        f"{split_strategy} does not contain all ordered horizons."
                    )
                ax.scatter(
                    rows["horizon_index"],
                    rows[metric],
                    color="#0072B2",
                    marker="o",
                    s=28,
                    zorder=3,
                )
                ax.axhline(
                    0.0,
                    color="#666666",
                    linestyle=(0, (2, 2)),
                    linewidth=1.0,
                    zorder=1,
                )
                ax.set_ylim(-limit, limit)
                ax.grid(axis="y", color="#D9D9D9", linewidth=0.6)
                ax.set_axisbelow(True)
                ax.margins(x=0.05)
                if row_index == 0:
                    ax.set_title(SPLIT_LABELS[split_strategy])
            axes[row_index, 0].set_ylabel(label)
        for ax in axes[-1, :]:
            ax.set_xticks(
                np.arange(len(horizon_labels)),
                horizon_labels,
                rotation=35,
                ha="right",
            )
            ax.set_xlabel("Forecast horizon")
        fig.suptitle(
            "LightGBM full-baseline outage-start deltas\n"
            "Future-information oracle - primary information set",
            fontsize=11.5,
        )
        fig.text(
            0.995,
            0.008,
            "Retrospective/descriptive point differences only - no paired CI",
            ha="right",
            va="bottom",
            fontsize=7.5,
            color="#666666",
        )
        fig.tight_layout(rect=(0.0, 0.045, 1.0, 0.93))
        return fig


def _atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.unlink(missing_ok=True)
    try:
        frame.to_csv(temporary, index=False)
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _atomic_write_json(value: Mapping[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.unlink(missing_ok=True)
    try:
        temporary.write_text(
            json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False),
            encoding="utf-8",
        )
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _save_figure(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.stem}.tmp{path.suffix}")
    temporary.unlink(missing_ok=True)
    metadata: dict[str, object]
    if path.suffix == ".pdf":
        metadata = {
            "Creator": "power-plant-unavailability information-set delta workflow",
            "CreationDate": None,
            "ModDate": None,
        }
    else:
        metadata = {
            "Software": "power-plant-unavailability information-set delta workflow"
        }
    try:
        fig.savefig(
            temporary,
            dpi=240 if path.suffix == ".png" else None,
            bbox_inches="tight",
            metadata=metadata,
        )
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _source_summary(source: AuditSource) -> dict[str, object]:
    batch_ids = source.rows["model_data_batch_id"].astype(str).unique().tolist()
    manifest_hashes = (
        source.rows["model_data_manifest_sha256"].astype(str).unique().tolist()
    )
    if len(batch_ids) != 1 or len(manifest_hashes) != 1:
        raise InformationSetDeltaFigureError(
            f"{source.information_set} selected cells have inconsistent model-data "
            "provenance."
        )
    return {
        "path": _relative_label(source.path),
        "sha256": source.sha256,
        "validation_mode": source.validation_mode,
        "file_size_bytes": source.path.stat().st_size,
        "total_audit_rows": source.total_rows,
        "selected_rows": len(source.rows),
        "model_data_batch_id": batch_ids[0],
        "model_data_manifest_sha256": manifest_hashes[0],
    }


def _validate_output_dir(output_dir: Path) -> Path:
    resolved = Path(output_dir).resolve()
    try:
        resolved.relative_to(MODEL_OUTPUT_ROOT.resolve())
    except ValueError:
        return resolved
    raise InformationSetDeltaFigureError(
        "Information-set delta outputs must be written outside outputs/model."
    )


def generate_information_set_start_delta_figure(
    *,
    known_at_t_audit: Path,
    known_futures_audit: Path,
    output_dir: Path,
) -> FigureOutputs:
    """Generate the figure and provenance after all fail-closed checks pass."""

    known_at_t = load_audit_source(
        known_at_t_audit,
        information_set=INFORMATION_SET_KNOWN_AT_T,
    )
    known_futures = load_audit_source(
        known_futures_audit,
        information_set=INFORMATION_SET_KNOWN_FUTURES,
    )
    provenance = build_delta_provenance(known_at_t, known_futures)
    source_summaries = {
        INFORMATION_SET_KNOWN_AT_T: _source_summary(known_at_t),
        INFORMATION_SET_KNOWN_FUTURES: _source_summary(known_futures),
    }

    output_dir = _validate_output_dir(output_dir)
    png_path = output_dir / f"{OUTPUT_STEM}.png"
    pdf_path = output_dir / f"{OUTPUT_STEM}.pdf"
    csv_path = output_dir / f"{OUTPUT_STEM}.csv"
    json_path = output_dir / f"{OUTPUT_STEM}.json"

    _atomic_write_csv(provenance, csv_path)
    figure = build_figure(provenance)
    try:
        _save_figure(figure, png_path)
        _save_figure(figure, pdf_path)
    finally:
        plt.close(figure)

    delta_summary = {}
    for metric in METRIC_COLUMNS:
        values = provenance[f"{metric}_delta"]
        delta_summary[metric] = {
            "minimum": float(values.min()),
            "maximum": float(values.max()),
            "positive_cells": int((values > 0.0).sum()),
            "negative_cells": int((values < 0.0).sum()),
            "zero_cells": int((values == 0.0).sum()),
        }
    json_payload = {
        "contract_version": CONTRACT_VERSION,
        "status": "final",
        "output_stem": OUTPUT_STEM,
        "comparison": "known_futures - known_at_t",
        "interpretation": (
            "Retrospective descriptive point differences only; no paired "
            "confidence intervals."
        ),
        "filters": {
            "status": "complete",
            "run_variant": DEFAULT_RUN_VARIANT,
            "model_family": MODEL_FAMILY_LIGHTGBM,
            "model_profile": MODEL_PROFILE_BASELINE,
            "target_group": "start",
            "downsampled": False,
        },
        "expected_split_strategies": list(SPLIT_STRATEGIES),
        "expected_target_columns": list(START_TARGET_COLUMNS),
        "population_identity_contract": list(IDENTITY_COLUMNS),
        "population_identity_validated": True,
        "cell_count": len(provenance),
        "input_audits": source_summaries,
        "delta_summary": delta_summary,
        "artifact_sha256": {
            png_path.name: sha256_file(png_path),
            pdf_path.name: sha256_file(pdf_path),
            csv_path.name: sha256_file(csv_path),
        },
    }
    _atomic_write_json(json_payload, json_path)
    return FigureOutputs(
        png=png_path,
        pdf=pdf_path,
        provenance_csv=csv_path,
        provenance_json=json_path,
    )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description=(
            "Generate the retrospective/descriptive known_futures-minus-known_at_t "
            "LightGBM start AP/MCC delta figure from two final model-matrix audits."
        )
    )
    parser.add_argument(
        "--known-at-t-audit",
        type=Path,
        default=default_audit_path(INFORMATION_SET_KNOWN_AT_T),
    )
    parser.add_argument(
        "--known-futures-audit",
        type=Path,
        default=default_audit_path(INFORMATION_SET_KNOWN_FUTURES),
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the information-set delta workflow from the command line."""

    args = parse_args(argv)
    outputs = generate_information_set_start_delta_figure(
        known_at_t_audit=args.known_at_t_audit,
        known_futures_audit=args.known_futures_audit,
        output_dir=args.output_dir,
    )
    print(f"Generated {OUTPUT_STEM}:")
    for path in (
        outputs.png,
        outputs.pdf,
        outputs.provenance_csv,
        outputs.provenance_json,
    ):
        print(f"  {_relative_label(path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
