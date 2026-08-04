"""Generate validated model-performance tables as a LaTeX audit artifact."""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re

import pandas as pd

from model.analyze_ml_models.model_performance_appendix import (
    APPENDIX_AUDIT_JSON_FILENAME,
    APPENDIX_EXPORT_CONTRACT_VERSION,
    APPENDIX_METRICS_FILENAME,
    APPENDIX_METRICS_JSON_FILENAME,
    APPENDIX_STATUS_FILENAME,
    CANONICAL_COLUMNS,
    IDENTITY_COLUMNS as APPENDIX_IDENTITY_COLUMNS,
    ModelPerformanceAppendixError,
    build_appendix_frame,
    expected_appendix_runs,
    export_model_performance_appendix,
)
from model.data_io.contracts import ACTIVE_TARGET_COLUMNS, START_TARGET_COLUMNS
from model.data_io.feature_sets import INFORMATION_SET_CHOICES


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = PROJECT_ROOT.parent
DEFAULT_TEX_OUTPUT_PATH = (
    PROJECT_ROOT
    / "outputs"
    / "model"
    / "model_performance_audit"
    / "validated_model_performance_cells.tex"
)
CURATED_THESIS_APPENDIX_PATH = (
    WORKSPACE_ROOT / "Thesis" / "appendix" / "model_performance_tables.tex"
)
DEFAULT_INFORMATION_SETS = INFORMATION_SET_CHOICES

TARGET_GROUP_ORDER = {"start": 0, "active": 1}
INFORMATION_SET_ORDER = {"known_at_t": 0, "known_futures": 1}
RUN_VARIANT_ORDER = {
    "default": 0,
    "downsampled": 1,
    "optuna": 2,
    "downsampled_optuna": 3,
}
MODEL_FAMILY_ORDER = {
    "lightgbm": 0,
    "logistic_regression": 1,
    "persistence": 2,
}
MODEL_PROFILE_ORDER = {
    "baseline": 0,
    "paired_baseline": 1,
    "smard": 2,
    "no_pegel_baseline": 3,
}
SPLIT_STRATEGY_ORDER = {"time": 0, "resource_eic": 1}

REQUIRED_COLUMNS = (
    "information_set",
    "model_family",
    "model_profile",
    "split_strategy",
    "target_group",
    "target_window",
    "run_variant",
    "downsampled",
    "n_samples",
    "positive_share",
    "raw_average_precision",
    "raw_roc_auc",
    "matthews_corrcoef",
    "precision_class_1",
    "recall_class_1",
    "positive_class_threshold",
    "validation_status",
)

IDENTITY_FIELDS = (
    "information_set",
    "model_family",
    "model_profile",
    "split_strategy",
    "target_group",
    "target_window",
    "run_variant",
)

APPENDIX_SHA256_FIELDS = (
    "model_data_manifest_sha256",
    "input_signature_digest",
    "test_population_digest",
    "metrics_json_sha256",
    "metrics_csv_sha256",
    "predictions_sha256",
    "run_manifest_sha256",
)
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
_RUN_GENERATION_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
_METRICS_JSON_FIELDS = frozenset(
    {"contract_version", "information_set", "row_count", "rows"}
)
_AUDIT_JSON_FIELDS = frozenset(
    {
        "contract_version",
        "information_set",
        "expected_run_count",
        "unexpected_prediction_paths",
        "rows",
    }
)
_STATUS_JSON_FIELDS = frozenset(
    {
        "contract_version",
        "information_set",
        "status",
        "expected_run_count",
        "complete_run_count",
        "error",
    }
)


@dataclass(frozen=True)
class ModelPerformanceRow:
    """One validated final-test metric row in the appendix export."""

    information_set: str
    model_family: str
    model_profile: str
    split_strategy: str
    target_group: str
    target_window: str
    run_variant: str
    downsampled: bool
    n_samples: int
    positive_share: float
    raw_average_precision: float
    raw_roc_auc: float
    matthews_corrcoef: float
    precision_class_1: float
    recall_class_1: float
    positive_class_threshold: float | None
    validation_status: str
    decision_rule: str = ""

    @property
    def identity(self) -> tuple[str, ...]:
        """Return the stable identity dimensions represented by this row."""

        return tuple(str(getattr(self, field)) for field in IDENTITY_FIELDS)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description=(
            "Export validated model-performance metrics and generate scoped "
            "LaTeX audit tables."
        )
    )
    parser.add_argument(
        "--information-set",
        action="append",
        dest="information_sets",
        default=None,
        help=(
            "Information set to export. Repeat for multiple information sets; "
            "defaults to known_at_t and known_futures."
        ),
    )
    parser.add_argument(
        "--metrics",
        action="append",
        dest="metrics_paths",
        type=Path,
        default=None,
        help=(
            "Existing canonical model_performance_metrics.csv with its current "
            "metrics, audit and status JSON sidecars to render without rerunning "
            "the audit. Repeat for multiple information sets."
        ),
    )
    parser.add_argument(
        "--tex-output",
        type=Path,
        default=DEFAULT_TEX_OUTPUT_PATH,
        help=(
            "Generated LaTeX audit file to write. The curated thesis appendix "
            "is reserved and cannot be used as this output."
        ),
    )
    parser.add_argument(
        "--print",
        action="store_true",
        dest="print_to_stdout",
        help="Also print the generated LaTeX to stdout.",
    )
    return parser.parse_args(argv)


def _required_text(
    row: Mapping[str, str], field: str, *, source: Path, row_number: int
) -> str:
    value = (row.get(field) or "").strip()
    if not value:
        raise ValueError(f"{source}:{row_number}: {field} must not be empty.")
    return value


def _parse_bool(value: str, *, source: Path, row_number: int) -> bool:
    normalized = value.strip().casefold()
    if normalized in {"1", "true", "yes"}:
        return True
    if normalized in {"0", "false", "no"}:
        return False
    raise ValueError(
        f"{source}:{row_number}: downsampled must be true or false, got {value!r}."
    )


def _parse_float(
    row: Mapping[str, str],
    field: str,
    *,
    source: Path,
    row_number: int,
    optional: bool = False,
) -> float | None:
    raw_value = (row.get(field) or "").strip()
    if optional and not raw_value:
        return None
    try:
        value = float(raw_value)
    except ValueError as exc:
        raise ValueError(
            f"{source}:{row_number}: {field} must be numeric, got {raw_value!r}."
        ) from exc
    if not math.isfinite(value):
        raise ValueError(f"{source}:{row_number}: {field} must be finite.")
    return value


def _row_from_mapping(
    row: Mapping[str, str], *, source: Path, row_number: int
) -> ModelPerformanceRow:
    n_samples_value = _parse_float(
        row, "n_samples", source=source, row_number=row_number
    )
    if n_samples_value is None or not n_samples_value.is_integer():
        raise ValueError(f"{source}:{row_number}: n_samples must be an integer.")

    return ModelPerformanceRow(
        information_set=_required_text(
            row, "information_set", source=source, row_number=row_number
        ),
        model_family=_required_text(
            row, "model_family", source=source, row_number=row_number
        ),
        model_profile=_required_text(
            row, "model_profile", source=source, row_number=row_number
        ),
        split_strategy=_required_text(
            row, "split_strategy", source=source, row_number=row_number
        ),
        target_group=_required_text(
            row, "target_group", source=source, row_number=row_number
        ),
        target_window=_required_text(
            row, "target_window", source=source, row_number=row_number
        ),
        run_variant=_required_text(
            row, "run_variant", source=source, row_number=row_number
        ),
        downsampled=_parse_bool(
            _required_text(row, "downsampled", source=source, row_number=row_number),
            source=source,
            row_number=row_number,
        ),
        n_samples=int(n_samples_value),
        positive_share=float(
            _parse_float(row, "positive_share", source=source, row_number=row_number)
        ),
        raw_average_precision=float(
            _parse_float(
                row,
                "raw_average_precision",
                source=source,
                row_number=row_number,
            )
        ),
        raw_roc_auc=float(
            _parse_float(row, "raw_roc_auc", source=source, row_number=row_number)
        ),
        matthews_corrcoef=float(
            _parse_float(row, "matthews_corrcoef", source=source, row_number=row_number)
        ),
        precision_class_1=float(
            _parse_float(row, "precision_class_1", source=source, row_number=row_number)
        ),
        recall_class_1=float(
            _parse_float(row, "recall_class_1", source=source, row_number=row_number)
        ),
        positive_class_threshold=_parse_float(
            row,
            "positive_class_threshold",
            source=source,
            row_number=row_number,
            optional=True,
        ),
        validation_status=_required_text(
            row, "validation_status", source=source, row_number=row_number
        ),
        decision_rule=(row.get("decision_rule") or "").strip(),
    )


def _read_metrics_csv_records(
    path: Path,
) -> tuple[Path, tuple[str, ...], list[dict[str, str]]]:
    source = Path(path)
    with source.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        fieldnames = tuple(reader.fieldnames or ())
        records: list[dict[str, str]] = []
        for row_number, row in enumerate(reader, start=2):
            if None in row:
                raise ValueError(
                    f"{source}:{row_number}: row has values outside the CSV schema."
                )
            records.append(
                {
                    str(key): "" if value is None else value
                    for key, value in row.items()
                }
            )
    return source, fieldnames, records


def load_metrics_csv(path: Path) -> list[ModelPerformanceRow]:
    """Load canonical model-performance rows from one CSV export."""

    source, fieldnames, records = _read_metrics_csv_records(path)
    missing = [field for field in REQUIRED_COLUMNS if field not in fieldnames]
    if missing:
        raise ValueError(
            f"{source} is missing required columns: {', '.join(missing)}."
        )
    rows = [
        _row_from_mapping(row, source=source, row_number=row_number)
        for row_number, row in enumerate(records, start=2)
    ]
    if not rows:
        raise ValueError(f"{source} contains no model-performance rows.")
    return rows


def _load_json_mapping(path: Path, *, label: str) -> dict[str, object]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"{label} sidecar is missing: {path}.") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{label} sidecar is not readable JSON: {path}.") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{label} sidecar must contain a JSON object: {path}.")
    return payload


def _assert_json_fields(
    payload: Mapping[str, object],
    expected_fields: frozenset[str],
    *,
    source: Path,
    label: str,
) -> None:
    actual_fields = frozenset(payload)
    if actual_fields != expected_fields:
        missing = sorted(expected_fields.difference(actual_fields))
        unexpected = sorted(actual_fields.difference(expected_fields))
        raise ValueError(
            f"{source} does not match the current {label} schema: "
            f"missing={missing}, unexpected={unexpected}."
        )


def _required_json_int(
    payload: Mapping[str, object], field: str, *, source: Path
) -> int:
    value = payload.get(field)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{source}: {field} must be an integer.")
    return value


def _validate_sidecar_header(
    payload: Mapping[str, object],
    expected_fields: frozenset[str],
    *,
    source: Path,
    label: str,
    information_set: str,
) -> None:
    _assert_json_fields(payload, expected_fields, source=source, label=label)
    expected_values = {
        "contract_version": APPENDIX_EXPORT_CONTRACT_VERSION,
        "information_set": information_set,
    }
    for field, expected in expected_values.items():
        actual = payload.get(field)
        if type(actual) is not type(expected) or actual != expected:
            raise ValueError(
                f"{source}: {field} must be {expected!r}; got {actual!r}."
            )


def _appendix_identity(
    row: Mapping[str, object], *, source: Path, row_number: int
) -> tuple[str, ...]:
    values: list[str] = []
    for field in APPENDIX_IDENTITY_COLUMNS:
        raw_value = row.get(field)
        value = str(raw_value).strip() if raw_value is not None else ""
        if not value:
            raise ValueError(
                f"{source}:{row_number}: {field} must not be empty."
            )
        values.append(value)
    return tuple(values)


def _expected_export_contract(
    records: Sequence[Mapping[str, str]], *, source: Path
) -> tuple[str, int]:
    information_sets = {
        (record.get("information_set") or "").strip() for record in records
    }
    if "" in information_sets or len(information_sets) != 1:
        raise ValueError(
            f"{source} must contain exactly one non-empty information_set."
        )
    information_set = next(iter(information_sets))
    specs = expected_appendix_runs(information_set)
    expected_by_run_id = {
        spec.run_id: tuple(
            str(getattr(spec, field)) for field in APPENDIX_IDENTITY_COLUMNS
        )
        for spec in specs
    }
    run_ids = [(record.get("run_id") or "").strip() for record in records]
    actual_counts = Counter(run_ids)
    duplicate_run_ids = sorted(
        run_id for run_id, count in actual_counts.items() if count != 1
    )
    missing = sorted(set(expected_by_run_id).difference(actual_counts))
    unexpected = sorted(set(actual_counts).difference(expected_by_run_id))
    if duplicate_run_ids or missing or unexpected or len(records) != len(specs):
        raise ValueError(
            f"{source} does not contain the exact {information_set} appendix identity "
            f"matrix: duplicate_run_ids={duplicate_run_ids[:3]}, missing={missing[:3]}, "
            f"unexpected={unexpected[:3]}, rows={len(records)}, "
            f"expected_rows={len(specs)}."
        )

    for row_number, record in enumerate(records, start=2):
        run_id = record["run_id"]
        identity = _appendix_identity(
            record,
            source=source,
            row_number=row_number,
        )
        if identity != expected_by_run_id[run_id]:
            raise ValueError(
                f"{source} does not contain the exact {information_set} appendix "
                f"identity matrix: {source}:{row_number} has an identity that does "
                "not match its run_id."
            )
        target_column = identity[3]
        target_group = (
            "start"
            if target_column in START_TARGET_COLUMNS
            else "active"
            if target_column in ACTIVE_TARGET_COLUMNS
            else ""
        )
        target_window = target_column.rsplit("_next_", maxsplit=1)[-1]
        if record.get("target_group") != target_group or record.get(
            "target_window"
        ) != target_window:
            raise ValueError(
                f"{source}:{row_number}: target metadata does not match "
                f"{target_column!r}."
            )
        if record.get("validation_status") != "complete":
            raise ValueError(
                f"{source}:{row_number}: validation_status must be 'complete'."
            )
        for field in APPENDIX_SHA256_FIELDS:
            if _SHA256_PATTERN.fullmatch(record.get(field, "")) is None:
                raise ValueError(
                    f"{source}:{row_number}: {field} must be a SHA-256 digest."
                )
        if _RUN_GENERATION_PATTERN.fullmatch(
            record.get("run_generation_id", "")
        ) is None:
            raise ValueError(
                f"{source}:{row_number}: run_generation_id is invalid."
            )
    return information_set, len(specs)


def _csv_value_matches_json(raw_value: str, json_value: object) -> bool:
    if json_value is None:
        return raw_value == ""
    if isinstance(json_value, bool):
        return raw_value.casefold() == str(json_value).casefold()
    if isinstance(json_value, int):
        try:
            return int(raw_value) == json_value
        except ValueError:
            return False
    if isinstance(json_value, float):
        try:
            csv_value = float(raw_value)
        except ValueError:
            return False
        return math.isfinite(csv_value) and math.isfinite(json_value) and math.isclose(
            csv_value,
            json_value,
            rel_tol=5e-15,
            abs_tol=5e-15,
        )
    return raw_value == str(json_value)


def _load_current_metrics_export(
    path: Path,
) -> tuple[str, tuple[ModelPerformanceRow, ...]]:
    source, fieldnames, records = _read_metrics_csv_records(path)
    if source.name != APPENDIX_METRICS_FILENAME:
        raise ValueError(
            f"{source} is not the canonical {APPENDIX_METRICS_FILENAME} export."
        )
    if fieldnames != tuple(CANONICAL_COLUMNS):
        raise ValueError(
            f"{source} does not match the current appendix CSV schema."
        )
    if not records:
        raise ValueError(f"{source} contains no model-performance rows.")
    information_set, expected_count = _expected_export_contract(
        records,
        source=source,
    )
    specs = expected_appendix_runs(information_set)

    metrics_sidecar = source.with_name(APPENDIX_METRICS_JSON_FILENAME)
    audit_sidecar = source.with_name(APPENDIX_AUDIT_JSON_FILENAME)
    status_sidecar = source.with_name(APPENDIX_STATUS_FILENAME)
    metrics_payload = _load_json_mapping(metrics_sidecar, label="Appendix metrics")
    audit_payload = _load_json_mapping(audit_sidecar, label="Appendix audit")
    status_payload = _load_json_mapping(status_sidecar, label="Appendix status")
    _validate_sidecar_header(
        metrics_payload,
        _METRICS_JSON_FIELDS,
        source=metrics_sidecar,
        label="appendix metrics JSON",
        information_set=information_set,
    )
    _validate_sidecar_header(
        audit_payload,
        _AUDIT_JSON_FIELDS,
        source=audit_sidecar,
        label="appendix audit JSON",
        information_set=information_set,
    )
    _validate_sidecar_header(
        status_payload,
        _STATUS_JSON_FIELDS,
        source=status_sidecar,
        label="appendix status JSON",
        information_set=information_set,
    )

    if (
        _required_json_int(metrics_payload, "row_count", source=metrics_sidecar)
        != expected_count
    ):
        raise ValueError(f"{metrics_sidecar}: row_count is not current.")
    if (
        _required_json_int(
            audit_payload,
            "expected_run_count",
            source=audit_sidecar,
        )
        != expected_count
        or audit_payload.get("unexpected_prediction_paths") != []
    ):
        raise ValueError(f"{audit_sidecar}: audit status is not current and complete.")
    expected_status = {
        "status": "complete",
        "expected_run_count": expected_count,
        "complete_run_count": expected_count,
        "error": "",
    }
    if any(
        type(status_payload.get(field)) is not type(expected)
        or status_payload.get(field) != expected
        for field, expected in expected_status.items()
    ):
        raise ValueError(f"{status_sidecar}: status sidecar is not complete.")

    audit_rows = audit_payload.get("rows")
    if (
        not isinstance(audit_rows, list)
        or len(audit_rows) != expected_count
        or not all(isinstance(row, dict) for row in audit_rows)
    ):
        raise ValueError(f"{audit_sidecar}: audit rows are not current and complete.")
    try:
        canonical = build_appendix_frame(pd.DataFrame(audit_rows), specs=specs)
    except (KeyError, ModelPerformanceAppendixError, TypeError, ValueError) as exc:
        raise ValueError(f"{audit_sidecar}: invalid appendix-v4 audit rows: {exc}") from exc
    canonical_records: list[dict[str, object]] = json.loads(
        canonical.to_json(orient="records", double_precision=15)
    )
    sidecar_information_set, sidecar_count = _expected_export_contract(
        canonical_records,
        source=audit_sidecar,
    )
    if sidecar_information_set != information_set or sidecar_count != expected_count:
        raise ValueError(f"{audit_sidecar}: audit rows use an inconsistent contract.")

    if metrics_payload.get("rows") != canonical_records:
        raise ValueError(
            f"{metrics_sidecar}: metrics rows are not bound to the v4 audit sidecar."
        )
    for row_number, (csv_row, canonical_row) in enumerate(
        zip(records, canonical_records, strict=True),
        start=2,
    ):
        mismatches = [
            field
            for field in CANONICAL_COLUMNS
            if not _csv_value_matches_json(csv_row.get(field, ""), canonical_row[field])
        ]
        if mismatches:
            raise ValueError(
                f"{source}:{row_number} is not bound to the metrics CSV sidecars: "
                f"{', '.join(mismatches[:5])}."
            )
    rows = tuple(
        _row_from_mapping(row, source=source, row_number=row_number)
        for row_number, row in enumerate(records, start=2)
    )
    return information_set, rows


def _validate_unit_interval(row: ModelPerformanceRow, field: str) -> None:
    value = getattr(row, field)
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{field} is outside [0, 1] for {'/'.join(row.identity)}.")


def validate_rows(
    rows: Sequence[ModelPerformanceRow],
    *,
    information_sets: Sequence[str] | None = None,
) -> tuple[ModelPerformanceRow, ...]:
    """Validate completeness properties needed by the audit renderer."""

    validated = tuple(rows)
    if not validated:
        raise ValueError("At least one model-performance row is required.")

    seen: set[tuple[str, ...]] = set()
    for row in validated:
        if row.validation_status.casefold() != "complete":
            raise ValueError(
                "The appendix accepts only complete validated rows; "
                f"{'/'.join(row.identity)} has status {row.validation_status!r}."
            )
        if row.target_group not in TARGET_GROUP_ORDER:
            raise ValueError(f"Unsupported target_group: {row.target_group!r}.")
        if row.n_samples <= 0:
            raise ValueError(
                f"n_samples must be positive for {'/'.join(row.identity)}."
            )
        for field in (
            "positive_share",
            "raw_average_precision",
            "raw_roc_auc",
            "precision_class_1",
            "recall_class_1",
        ):
            _validate_unit_interval(row, field)
        if not -1.0 <= row.matthews_corrcoef <= 1.0:
            raise ValueError(
                f"matthews_corrcoef is outside [-1, 1] for {'/'.join(row.identity)}."
            )
        if row.positive_class_threshold is not None and not (
            0.0 <= row.positive_class_threshold <= 1.0
        ):
            raise ValueError(
                "positive_class_threshold is outside [0, 1] for "
                f"{'/'.join(row.identity)}."
            )
        if row.run_variant.startswith("downsampled") != row.downsampled:
            raise ValueError(
                f"run_variant and downsampled disagree for {'/'.join(row.identity)}."
            )
        if row.identity in seen:
            raise ValueError(
                f"Duplicate model-performance row: {'/'.join(row.identity)}."
            )
        seen.add(row.identity)

    requested = tuple(dict.fromkeys(information_sets or ()))
    if requested:
        actual = {row.information_set for row in validated}
        missing_sets = [value for value in requested if value not in actual]
        unexpected_sets = sorted(actual - set(requested))
        if missing_sets or unexpected_sets:
            details = []
            if missing_sets:
                details.append(f"missing: {', '.join(missing_sets)}")
            if unexpected_sets:
                details.append(f"unexpected: {', '.join(unexpected_sets)}")
            raise ValueError("Information-set mismatch (" + "; ".join(details) + ").")
        for information_set in requested:
            present_groups = {
                row.target_group
                for row in validated
                if row.information_set == information_set
            }
            missing_groups = set(TARGET_GROUP_ORDER) - present_groups
            if missing_groups:
                raise ValueError(
                    f"{information_set} is missing target groups: "
                    f"{', '.join(sorted(missing_groups))}."
                )
    return validated


def _latex_escape_text(value: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(char, char) for char in value)


def _ordered_value(value: str, order: Mapping[str, int]) -> tuple[int, str]:
    return order.get(value, len(order)), value


def _window_key(value: str) -> tuple[int, int, str]:
    match = re.fullmatch(r"(?P<lower>\d+)_(?P<upper>\d+)h", value)
    if match is None:
        return (10**9, 10**9, value)
    return int(match.group("lower")), int(match.group("upper")), value


def _sort_key(row: ModelPerformanceRow) -> tuple[object, ...]:
    return (
        _ordered_value(row.information_set, INFORMATION_SET_ORDER),
        _ordered_value(row.run_variant, RUN_VARIANT_ORDER),
        _ordered_value(row.model_family, MODEL_FAMILY_ORDER),
        _ordered_value(row.model_profile, MODEL_PROFILE_ORDER),
        _ordered_value(row.split_strategy, SPLIT_STRATEGY_ORDER),
        _window_key(row.target_window),
    )


def _display_value(value: str, labels: Mapping[str, str]) -> str:
    return _latex_escape_text(labels.get(value, value))


def _display_window(value: str) -> str:
    match = re.fullmatch(r"(?P<lower>\d+)_(?P<upper>\d+)h", value)
    if match is None:
        return _latex_escape_text(value)
    return f"{match.group('lower')}--{match.group('upper')} h"


def _format_count(value: int) -> str:
    return f"{value:,}".replace(",", "{,}")


def _format_metric(value: float | None) -> str:
    return "--" if value is None else f"{value:.4f}"


def _format_prevalence(value: float) -> str:
    return f"{100.0 * value:.3f}\\%"


def _threshold_value(row: ModelPerformanceRow) -> float | None:
    if row.model_family == "persistence":
        return None
    if row.decision_rule.casefold() in {"deterministic", "persistence"}:
        return None
    return row.positive_class_threshold


def _append_target_table(
    lines: list[str], rows: Sequence[ModelPerformanceRow], target_group: str
) -> None:
    target_rows = sorted(
        (row for row in rows if row.target_group == target_group), key=_sort_key
    )
    if not target_rows:
        raise ValueError(f"No rows are available for target group {target_group!r}.")

    target_label = "outage-start" if target_group == "start" else "outage-active"
    table_label = f"tab:appendix-model-metrics-{target_group}"
    section_lines = [
        rf"\section{{Validated {target_label} metrics}}",
        rf"\label{{sec:appendix-model-metrics-{target_group}}}",
        "",
    ]
    if target_group == "start":
        table_preamble = [*section_lines, r"\begin{landscape}"]
    else:
        table_preamble = [r"\begin{landscape}", *section_lines]
    lines.extend(
        [
            *table_preamble,
            r"{\scriptsize",
            r"\setlength{\tabcolsep}{2pt}",
            r"\renewcommand{\arraystretch}{1.05}",
            (
                r"\begin{longtable}{@{}"
                r"L{0.065\linewidth}L{0.070\linewidth}L{0.075\linewidth}"
                r"L{0.060\linewidth}L{0.055\linewidth}L{0.070\linewidth}c"
                r"rrrrrrrr@{}}"
            ),
            rf"\caption{{Validated final-test metrics for {target_label} targets}}",
            rf"\label{{{table_label}}}\\",
            r"\hline",
            (
                r"Info. & Model & Profile & Split & Window & Fit & DS & "
                r"$n_{\mathrm{test}}$ & Prev. & Raw AP & Raw AUC & MCC & "
                r"$P_{+}$ & $R_{+}$ & $\tau$ \\"
            ),
            r"\hline",
            r"\endfirsthead",
            r"\multicolumn{15}{l}{\tablename\ \thetable{} -- continued}\\",
            r"\hline",
            (
                r"Info. & Model & Profile & Split & Window & Fit & DS & "
                r"$n_{\mathrm{test}}$ & Prev. & Raw AP & Raw AUC & MCC & "
                r"$P_{+}$ & $R_{+}$ & $\tau$ \\"
            ),
            r"\hline",
            r"\endhead",
            r"\hline",
            r"\endfoot",
        ]
    )

    information_labels = {"known_at_t": "At t", "known_futures": "Futures"}
    family_labels = {
        "lightgbm": "LightGBM",
        "logistic_regression": "Logistic",
        "persistence": "Persistence",
    }
    profile_labels = {
        "baseline": "Baseline",
        "paired_baseline": "Paired",
        "smard": "SMARD",
        "no_pegel_baseline": "No Pegel",
    }
    split_labels = {"time": "Time", "resource_eic": "EIC"}
    variant_labels = {
        "default": "Default",
        "downsampled": "DS 1:9",
        "optuna": "Optuna",
        "downsampled_optuna": "DS Optuna",
    }

    previous_group: tuple[str, str] | None = None
    for row in target_rows:
        current_group = (row.information_set, row.run_variant)
        if previous_group is not None and current_group != previous_group:
            lines.append(r"\hline")
        previous_group = current_group
        values = (
            _display_value(row.information_set, information_labels),
            _display_value(row.model_family, family_labels),
            _display_value(row.model_profile, profile_labels),
            _display_value(row.split_strategy, split_labels),
            _display_window(row.target_window),
            _display_value(row.run_variant, variant_labels),
            "Yes" if row.downsampled else "No",
            _format_count(row.n_samples),
            _format_prevalence(row.positive_share),
            _format_metric(row.raw_average_precision),
            _format_metric(row.raw_roc_auc),
            _format_metric(row.matthews_corrcoef),
            _format_metric(row.precision_class_1),
            _format_metric(row.recall_class_1),
            _format_metric(_threshold_value(row)),
        )
        lines.append(" & ".join(values) + r" \\")

    lines.extend([r"\end{longtable}", r"}", r"\end{landscape}", ""])


def build_latex(rows: Sequence[ModelPerformanceRow]) -> str:
    """Build the generated LaTeX audit chapter."""

    validated = validate_rows(rows)
    scope_counts: dict[tuple[str, str], int] = {}
    for row in validated:
        key = (row.information_set, row.run_variant)
        scope_counts[key] = scope_counts.get(key, 0) + 1
    variant_scope_labels = {
        "default": "default",
        "downsampled": "1:9-downsampled",
        "optuna": "Optuna",
        "downsampled_optuna": "1:9-downsampled Optuna",
    }
    scope_parts: list[str] = []
    for information_set in sorted(
        {row.information_set for row in validated},
        key=lambda value: _ordered_value(value, INFORMATION_SET_ORDER),
    ):
        variant_parts = []
        variants = sorted(
            {
                row.run_variant
                for row in validated
                if row.information_set == information_set
            },
            key=lambda value: _ordered_value(value, RUN_VARIANT_ORDER),
        )
        for run_variant in variants:
            count = scope_counts[(information_set, run_variant)]
            label = variant_scope_labels.get(
                run_variant, _latex_escape_text(run_variant)
            )
            variant_parts.append(f"{_format_count(count)} {label}")
        scope_parts.append(
            rf"\nolinkurl{{{information_set}}}: " + " and ".join(variant_parts)
        )
    scope_sentence = (
        "Export scope: "
        + "; ".join(scope_parts)
        + " cells. Information sets and fit variants not listed here are outside "
        "this generated snapshot."
    )
    lines = [
        r"% Generated audit artifact; not included automatically by the thesis.",
        (
            r"% Generated with power-plant-unavailability/docs/scripts/"
            r"generate_model_performance_tables.py."
        ),
        "",
        r"\chapter{Validated model-performance cells}",
        r"\label{ch:model-performance-cell-audit}",
        "",
        (
            "The following tables report every validated final-test cell included "
            "in this export without averaging across target windows. The information-set, model family, "
            "profile, split strategy, fit variant and downsampling status identify "
            "each fitted model."
        ),
        "",
        scope_sentence,
        "",
        (
            "Raw AP and raw AUC are ranking metrics computed from raw model "
            "probabilities. MCC, positive-class precision and recall use the "
            "selected decision rule. Prev. is the positive-class share in the test "
            "set; DS 1:9 denotes case-control training with up to nine negatives "
            "per positive. The deterministic persistence reference has no "
            "probability threshold, shown as --."
        ),
        "",
    ]
    for target_group in ("start", "active"):
        _append_target_table(lines, validated, target_group)
    return "\n".join(lines).rstrip() + "\n"


def export_and_load_rows(
    information_sets: Sequence[str],
) -> tuple[ModelPerformanceRow, ...]:
    """Run the canonical exporter and load its CSV for each information set."""

    requested = tuple(dict.fromkeys(information_sets))
    if not requested:
        raise ValueError("At least one information set is required.")
    rows: list[ModelPerformanceRow] = []
    for information_set in requested:
        csv_path = export_model_performance_appendix(information_set)
        exported_rows = load_metrics_csv(csv_path)
        unexpected = {
            row.information_set
            for row in exported_rows
            if row.information_set != information_set
        }
        if unexpected:
            raise ValueError(
                f"{csv_path} contains rows for unexpected information sets: "
                f"{', '.join(sorted(unexpected))}."
            )
        rows.extend(exported_rows)
    return validate_rows(rows, information_sets=requested)


def load_existing_rows(
    metrics_paths: Sequence[Path],
    *,
    information_sets: Sequence[str] | None = None,
) -> tuple[ModelPerformanceRow, ...]:
    """Load one or more already-audited canonical metric exports."""

    loaded = [_load_current_metrics_export(path) for path in metrics_paths]
    exported_information_sets = [information_set for information_set, _ in loaded]
    duplicate_information_sets = sorted(
        information_set
        for information_set, count in Counter(exported_information_sets).items()
        if count != 1
    )
    if duplicate_information_sets:
        raise ValueError(
            "Metrics reuse received duplicate information-set exports: "
            + ", ".join(duplicate_information_sets)
            + "."
        )
    rows = [row for _, export_rows in loaded for row in export_rows]
    requested = tuple(dict.fromkeys(information_sets or ()))
    if not requested:
        requested = tuple(exported_information_sets)
    return validate_rows(rows, information_sets=requested)


def validated_tex_output_path(path: Path) -> Path:
    """Resolve an audit output path without allowing thesis-appendix replacement."""

    resolved = Path(path).resolve()
    if resolved == CURATED_THESIS_APPENDIX_PATH.resolve():
        raise ValueError(
            "Refusing to overwrite the curated thesis model-result audit at "
            f"{CURATED_THESIS_APPENDIX_PATH}. The complete cell-level export is "
            "a separate audit artifact; choose an output outside that file."
        )
    return resolved


def _display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(WORKSPACE_ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def main(argv: Sequence[str] | None = None) -> None:
    """Export metrics and generate the separate LaTeX audit artifact."""

    args = parse_args(argv)
    tex_output_path = validated_tex_output_path(args.tex_output)
    if args.metrics_paths:
        rows = load_existing_rows(
            args.metrics_paths,
            information_sets=args.information_sets,
        )
    else:
        information_sets = args.information_sets or DEFAULT_INFORMATION_SETS
        rows = export_and_load_rows(information_sets)
    latex = build_latex(rows)

    tex_output_path.parent.mkdir(parents=True, exist_ok=True)
    tex_output_path.write_text(latex, encoding="utf-8")

    if args.print_to_stdout:
        print(latex)
    print(f"Wrote {_display_path(tex_output_path)}")


if __name__ == "__main__":
    main()
