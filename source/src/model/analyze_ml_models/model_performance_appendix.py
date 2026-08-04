"""Build a fail-closed appendix export from canonical model-run artifacts."""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pandas as pd

from model.analyze_ml_models.evaluate_model_matrix import (
    FULL_NUMERIC_METRIC_FIELDS,
    MODEL_OUTPUT_ROOT,
    SAMPLED_RUN_VARIANTS,
    ModelDataBatchMetadata,
    ModelRunSpec,
    _atomic_write_csv,
    _atomic_write_json,
    _audit_run,
    _assert_model_data_batch_unchanged,
    _failed_audit_row,
    _prediction_inventory_identity,
    _validate_official_model_data_profiles,
    allowed_default_model_runs,
    archived_no_identity_prediction_paths,
    documented_auxiliary_default_runs,
)
from model.data_io.contracts import (
    ACTIVE_TARGET_COLUMNS,
    DEFAULT_INFORMATION_SET,
    START_TARGET_COLUMNS,
    validate_information_set,
)
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    MODEL_TYPE_NO_PEGEL_BASELINE,
)
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_FAMILY_LOGISTIC_REGRESSION,
    MODEL_FAMILY_PERSISTENCE,
    MODEL_PROFILE_BASELINE,
    MODEL_PROFILE_PAIRED_BASELINE,
    MODEL_PROFILE_SMARD,
)
from model.output_paths import (
    DEFAULT_RUN_VARIANT,
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
    DOWNSAMPLED_RUN_VARIANT,
    OPTUNA_RUN_VARIANT,
    aggregate_summary_output_dir,
)

APPENDIX_EXPORT_CONTRACT_VERSION = 5
EXPECTED_KNOWN_AT_T_APPENDIX_RUN_COUNT = 378
EXPECTED_KNOWN_FUTURES_APPENDIX_RUN_COUNT = 360
APPENDIX_SUMMARY_NAME = "model_performance_appendix"
APPENDIX_METRICS_FILENAME = "model_performance_metrics.csv"
APPENDIX_METRICS_JSON_FILENAME = "model_performance_metrics.json"
APPENDIX_AUDIT_FILENAME = "model_performance_audit.csv"
APPENDIX_AUDIT_JSON_FILENAME = "model_performance_audit.json"
APPENDIX_STATUS_FILENAME = "model_performance_status.json"

IDENTITY_COLUMNS = (
    "model_family",
    "model_profile",
    "split_strategy",
    "target_column",
    "run_variant",
)
PAIR_IDENTITY_COLUMNS = (
    "model_family",
    "model_profile",
    "split_strategy",
    "target_column",
)
PAIR_EQUAL_COLUMNS = (
    "n_samples",
    "support_class_0",
    "support_class_1",
    "resource_count",
    "cluster_count",
    "input_signature_digest",
    "test_population_digest",
)
ADDITIONAL_NUMERIC_METRIC_FIELDS = tuple(
    field
    for field in FULL_NUMERIC_METRIC_FIELDS
    if field not in {"n_samples", "support_class_0", "support_class_1"}
)
CANONICAL_COLUMNS = (
    "information_set",
    "target_group",
    "target_window",
    "target_column",
    "model_family",
    "model_profile",
    "split_strategy",
    "run_variant",
    "downsampled",
    "training_sampling_strategy",
    "decision_rule",
    "validation_status",
    "n_samples",
    "support_class_0",
    "support_class_1",
    "positive_share",
    "resource_count",
    "cluster_count",
    *ADDITIONAL_NUMERIC_METRIC_FIELDS,
    "positive_class_threshold",
    "ranking_probability_source",
    "probability_metric_source",
    "run_id",
    "run_generation_id",
    "model_data_batch_id",
    "model_data_manifest_sha256",
    "model_runtime_compatible",
    "serialized_runtime_versions",
    "audit_runtime_versions",
    "input_signature_digest",
    "test_population_digest",
    "metrics_json_sha256",
    "metrics_csv_sha256",
    "predictions_sha256",
    "run_manifest_path",
    "run_manifest_sha256",
    "model_path",
    "metrics_path",
    "metrics_csv_path",
    "prediction_path",
)

FAMILY_ORDER = {
    MODEL_FAMILY_LIGHTGBM: 0,
    MODEL_FAMILY_LOGISTIC_REGRESSION: 1,
    MODEL_FAMILY_PERSISTENCE: 2,
}
PROFILE_ORDER = {
    MODEL_PROFILE_BASELINE: 0,
    MODEL_PROFILE_PAIRED_BASELINE: 1,
    MODEL_PROFILE_SMARD: 2,
    MODEL_TYPE_NO_PEGEL_BASELINE: 3,
}
SPLIT_ORDER = {"time": 0, "resource_eic": 1}
VARIANT_ORDER = {
    DEFAULT_RUN_VARIANT: 0,
    DOWNSAMPLED_RUN_VARIANT: 1,
    OPTUNA_RUN_VARIANT: 2,
    DOWNSAMPLED_OPTUNA_RUN_VARIANT: 3,
}
TARGET_ORDER = {
    target: index
    for index, target in enumerate((*START_TARGET_COLUMNS, *ACTIVE_TARGET_COLUMNS))
}


class ModelPerformanceAppendixError(RuntimeError):
    """Raised when an appendix export is incomplete or scientifically invalid."""


def expected_appendix_runs(
    information_set: str = DEFAULT_INFORMATION_SET,
) -> tuple[ModelRunSpec, ...]:
    """Return all documented launcher runs for one information set."""

    information_set = validate_information_set(information_set)
    default_specs = allowed_default_model_runs()
    downsampled_specs = tuple(
        replace(spec, run_variant=DOWNSAMPLED_RUN_VARIANT)
        for spec in default_specs
        if (
            spec.model_family == MODEL_FAMILY_LIGHTGBM
            and spec.model_profile != MODEL_TYPE_NO_PEGEL_BASELINE
            and spec.target_column in START_TARGET_COLUMNS
        )
        or (
            spec.model_family == MODEL_FAMILY_LOGISTIC_REGRESSION
            and spec.model_profile != MODEL_TYPE_NO_PEGEL_BASELINE
        )
    )
    optuna_specs = (
        tuple(
            replace(spec, run_variant=run_variant)
            for run_variant in (
                OPTUNA_RUN_VARIANT,
                DOWNSAMPLED_OPTUNA_RUN_VARIANT,
            )
            for spec in default_specs
            if spec.model_family == MODEL_FAMILY_LIGHTGBM
            and spec.model_profile == MODEL_PROFILE_BASELINE
            and spec.split_strategy == "time"
            and spec.target_column in START_TARGET_COLUMNS
        )
        if information_set == INFORMATION_SET_KNOWN_AT_T
        else ()
    )
    specs = (*default_specs, *downsampled_specs, *optuna_specs)
    expected_count = (
        EXPECTED_KNOWN_AT_T_APPENDIX_RUN_COUNT
        if information_set == INFORMATION_SET_KNOWN_AT_T
        else EXPECTED_KNOWN_FUTURES_APPENDIX_RUN_COUNT
    )
    if len(specs) != expected_count:
        raise AssertionError(
            f"Appendix matrix has {len(specs)} instead of {expected_count} runs."
        )
    run_ids = [spec.run_id for spec in specs]
    if len(run_ids) != len(set(run_ids)):
        raise AssertionError("Appendix matrix contains duplicate run identities.")
    return specs


def _frame_records(frame: pd.DataFrame) -> list[dict[str, object]]:
    return json.loads(frame.to_json(orient="records", double_precision=15))


def _expected_prediction_paths(
    specs: Iterable[ModelRunSpec],
    runs_root: Path,
) -> set[str]:
    return {
        _prediction_inventory_identity(
            spec.analysis_dir(runs_root) / "test_predictions.parquet",
            runs_root,
        )
        for spec in specs
    }


def _unexpected_prediction_paths(
    specs: Sequence[ModelRunSpec],
    runs_root: Path,
    *,
    information_set: str,
) -> tuple[str, ...]:
    inventory_root = Path(runs_root).resolve()
    expected = _expected_prediction_paths(
        (*specs, *documented_auxiliary_default_runs(information_set)),
        inventory_root,
    )
    expected.update(
        _prediction_inventory_identity(path, inventory_root)
        for path in archived_no_identity_prediction_paths(
            information_set,
            inventory_root,
        )
    )
    found: set[str] = set()
    for run_variant in (
        DEFAULT_RUN_VARIANT,
        DOWNSAMPLED_RUN_VARIANT,
        OPTUNA_RUN_VARIANT,
        DOWNSAMPLED_OPTUNA_RUN_VARIANT,
    ):
        found.update(
            _prediction_inventory_identity(path, inventory_root)
            for path in inventory_root.glob(
                f"**/{run_variant}/analysis/test_predictions.parquet"
            )
        )
    return tuple(sorted(found.difference(expected)))


def _sort_appendix_frame(frame: pd.DataFrame) -> pd.DataFrame:
    ranked = frame.assign(
        _target_group_rank=frame["target_group"].map({"start": 0, "active": 1}),
        _variant_rank=frame["run_variant"].map(VARIANT_ORDER),
        _family_rank=frame["model_family"].map(FAMILY_ORDER),
        _profile_rank=frame["model_profile"].map(PROFILE_ORDER),
        _split_rank=frame["split_strategy"].map(SPLIT_ORDER),
        _target_rank=frame["target_column"].map(TARGET_ORDER),
    )
    rank_columns = [column for column in ranked.columns if column.startswith("_")]
    if ranked[rank_columns].isna().any().any():
        raise ModelPerformanceAppendixError(
            "Appendix rows contain an unsupported identity or target value."
        )
    ranked = ranked.sort_values(
        [
            "information_set",
            "_target_group_rank",
            "_variant_rank",
            "_family_rank",
            "_profile_rank",
            "_split_rank",
            "_target_rank",
        ],
        kind="mergesort",
    )
    return ranked.drop(columns=rank_columns).reset_index(drop=True)


def _assert_expected_identities(
    frame: pd.DataFrame,
    specs: Sequence[ModelRunSpec],
) -> None:
    expected = {
        (
            spec.model_family,
            spec.model_profile,
            spec.split_strategy,
            spec.target_column,
            spec.run_variant,
        )
        for spec in specs
    }
    actual_keys = [
        tuple(row)
        for row in frame.loc[:, IDENTITY_COLUMNS].itertuples(
            index=False,
            name=None,
        )
    ]
    counts = Counter(actual_keys)
    duplicates = sorted(key for key, count in counts.items() if count != 1)
    actual = set(actual_keys)
    missing = sorted(expected.difference(actual))
    unexpected = sorted(actual.difference(expected))
    if duplicates or missing or unexpected or len(frame) != len(specs):
        raise ModelPerformanceAppendixError(
            "Appendix identity matrix is not exact: "
            f"duplicates={duplicates[:3]}, missing={missing[:3]}, "
            f"unexpected={unexpected[:3]}, rows={len(frame)}, "
            f"expected_rows={len(specs)}."
        )


def _assert_sampled_test_populations(frame: pd.DataFrame) -> None:
    defaults = frame.loc[frame["run_variant"] == DEFAULT_RUN_VARIANT].set_index(
        list(PAIR_IDENTITY_COLUMNS)
    )
    if not defaults.index.is_unique:
        raise ModelPerformanceAppendixError(
            "Appendix default matrix contains duplicate paired identities."
        )
    for run_variant in SAMPLED_RUN_VARIANTS:
        sampled = frame.loc[frame["run_variant"] == run_variant].set_index(
            list(PAIR_IDENTITY_COLUMNS)
        )
        if not sampled.index.is_unique:
            raise ModelPerformanceAppendixError(
                "Appendix sampled-variant matrix contains duplicate paired "
                f"identities for {run_variant}."
            )
        for identity, sampled_row in sampled.iterrows():
            if identity not in defaults.index:
                raise ModelPerformanceAppendixError(
                    f"{run_variant} appendix run has no default pair: {identity}."
                )
            default_row = defaults.loc[identity]
            mismatches = [
                column
                for column in PAIR_EQUAL_COLUMNS
                if str(default_row[column]) != str(sampled_row[column])
            ]
            if mismatches:
                raise ModelPerformanceAppendixError(
                    "Default/sampled final-test populations differ for "
                    f"{run_variant}/{identity}: {', '.join(mismatches)}."
                )


def build_appendix_frame(
    audit_rows: pd.DataFrame,
    *,
    specs: Sequence[ModelRunSpec] | None = None,
    unexpected_prediction_paths: Sequence[str] = (),
) -> pd.DataFrame:
    """Validate audited rows and return the canonical appendix metric table."""

    expected_specs = tuple(specs) if specs is not None else expected_appendix_runs()
    frame = audit_rows.copy()
    if unexpected_prediction_paths:
        raise ModelPerformanceAppendixError(
            "Unexpected default/downsampled prediction artifacts: "
            + ", ".join(unexpected_prediction_paths[:5])
        )
    if len(frame) == 0:
        raise ModelPerformanceAppendixError("Appendix audit produced no rows.")
    incomplete = frame.loc[frame["status"] != "complete"]
    if not incomplete.empty:
        preview = "; ".join(
            f"{row.run_id}: {row.status} ({row.error})"
            for row in incomplete.head(5).itertuples()
        )
        raise ModelPerformanceAppendixError(
            f"Appendix audit has {len(incomplete)} incomplete runs: {preview}"
        )
    _assert_expected_identities(frame, expected_specs)
    _assert_sampled_test_populations(frame)
    frame["validation_status"] = frame["status"]
    missing_columns = sorted(set(CANONICAL_COLUMNS).difference(frame.columns))
    if missing_columns:
        raise ModelPerformanceAppendixError(
            "Appendix rows are missing canonical columns: " + ", ".join(missing_columns)
        )
    numeric_columns = (
        "n_samples",
        "support_class_0",
        "support_class_1",
        "positive_share",
        *ADDITIONAL_NUMERIC_METRIC_FIELDS,
    )
    numeric = frame.loc[:, numeric_columns].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(numeric.to_numpy(dtype=float)).all():
        raise ModelPerformanceAppendixError(
            "Appendix rows contain missing or non-finite canonical metrics."
        )
    if not np.allclose(
        numeric["positive_share"].to_numpy(dtype=float),
        numeric["support_class_1"].to_numpy(dtype=float)
        / numeric["n_samples"].to_numpy(dtype=float),
        rtol=1e-12,
        atol=1e-12,
    ):
        raise ModelPerformanceAppendixError(
            "Appendix positive_share values disagree with class support."
        )
    return _sort_appendix_frame(frame.loc[:, CANONICAL_COLUMNS])


def _remove_final_outputs(output_dir: Path) -> None:
    for filename in (APPENDIX_METRICS_FILENAME, APPENDIX_METRICS_JSON_FILENAME):
        (output_dir / filename).unlink(missing_ok=True)


def _write_audit_outputs(
    audit: pd.DataFrame,
    *,
    output_dir: Path,
    information_set: str,
    expected_run_count: int,
    unexpected_prediction_paths: Sequence[str],
) -> None:
    _atomic_write_csv(audit, output_dir / APPENDIX_AUDIT_FILENAME)
    _atomic_write_json(
        {
            "contract_version": APPENDIX_EXPORT_CONTRACT_VERSION,
            "information_set": information_set,
            "expected_run_count": expected_run_count,
            "unexpected_prediction_paths": list(unexpected_prediction_paths),
            "rows": _frame_records(audit),
        },
        output_dir / APPENDIX_AUDIT_JSON_FILENAME,
    )


def _write_status(
    *,
    output_dir: Path,
    information_set: str,
    audit: pd.DataFrame,
    expected_run_count: int,
    status: str,
    error: str = "",
) -> None:
    _atomic_write_json(
        {
            "contract_version": APPENDIX_EXPORT_CONTRACT_VERSION,
            "information_set": information_set,
            "status": status,
            "expected_run_count": expected_run_count,
            "complete_run_count": int((audit["status"] == "complete").sum()),
            "error": error,
        },
        output_dir / APPENDIX_STATUS_FILENAME,
    )


def export_model_performance_appendix(
    information_set: str = DEFAULT_INFORMATION_SET,
    *,
    runs_root: Path | None = None,
    output_dir: Path | None = None,
    model_data_dir: Path | None = None,
) -> Path:
    """Audit one complete information set and write canonical CSV/JSON exports."""

    information_set = validate_information_set(information_set)
    resolved_runs_root = (
        Path(runs_root)
        if runs_root is not None
        else MODEL_OUTPUT_ROOT / information_set / "runs"
    )
    resolved_output_dir = (
        Path(output_dir)
        if output_dir is not None
        else aggregate_summary_output_dir(
            resolved_runs_root.parent,
            APPENDIX_SUMMARY_NAME,
        )
    )
    specs = expected_appendix_runs(information_set)
    model_data_batch: ModelDataBatchMetadata = _validate_official_model_data_profiles(
        information_set,
        model_data_dir=model_data_dir,
    )
    rows: list[dict[str, object]] = []
    for spec in specs:
        try:
            row = _audit_run(
                spec,
                runs_root=resolved_runs_root,
                information_set=information_set,
                model_data_batch=model_data_batch,
                validate_model_bundle_semantics=True,
                recompute_prediction_metrics=True,
                require_full_metric_contract=True,
                allow_historical_runtime_versions=True,
            )
        except FileNotFoundError as exc:
            row = _failed_audit_row(
                spec,
                runs_root=resolved_runs_root,
                status="missing",
                error=exc,
            )
        except Exception as exc:
            row = _failed_audit_row(
                spec,
                runs_root=resolved_runs_root,
                status="invalid",
                error=exc,
            )
        row["information_set"] = information_set
        rows.append(row)
    audit = pd.DataFrame(rows)
    unexpected = _unexpected_prediction_paths(
        specs,
        resolved_runs_root,
        information_set=information_set,
    )
    _assert_model_data_batch_unchanged(model_data_batch)
    _write_audit_outputs(
        audit,
        output_dir=resolved_output_dir,
        information_set=information_set,
        expected_run_count=len(specs),
        unexpected_prediction_paths=unexpected,
    )
    try:
        appendix = build_appendix_frame(
            audit,
            specs=specs,
            unexpected_prediction_paths=unexpected,
        )
    except Exception as exc:
        _remove_final_outputs(resolved_output_dir)
        _write_status(
            output_dir=resolved_output_dir,
            information_set=information_set,
            audit=audit,
            expected_run_count=len(specs),
            status="failed",
            error=str(exc),
        )
        if isinstance(exc, ModelPerformanceAppendixError):
            raise
        raise ModelPerformanceAppendixError(str(exc)) from exc

    csv_path = resolved_output_dir / APPENDIX_METRICS_FILENAME
    _atomic_write_csv(appendix, csv_path)
    _atomic_write_json(
        {
            "contract_version": APPENDIX_EXPORT_CONTRACT_VERSION,
            "information_set": information_set,
            "row_count": len(appendix),
            "rows": _frame_records(appendix),
        },
        resolved_output_dir / APPENDIX_METRICS_JSON_FILENAME,
    )
    _write_status(
        output_dir=resolved_output_dir,
        information_set=information_set,
        audit=audit,
        expected_run_count=len(specs),
        status="complete",
    )
    return csv_path


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit canonical model runs and export appendix metrics."
    )
    parser.add_argument(
        "--information-set",
        default=DEFAULT_INFORMATION_SET,
        help="Information-set contract to export (default: known_at_t).",
    )
    parser.add_argument("--runs-root", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--model-data-dir", type=Path)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    output_path = export_model_performance_appendix(
        args.information_set,
        runs_root=args.runs_root,
        output_dir=args.output_dir,
        model_data_dir=args.model_data_dir,
    )
    print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
