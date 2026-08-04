"""Tests for the fail-closed model-performance appendix export."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess

import pandas as pd
import pytest

from docs.scripts import generate_model_performance_tables as latex_tables
from model.analyze_ml_models import evaluate_model_matrix as matrix
from model.analyze_ml_models import model_performance_appendix as appendix
from model.data_io.contracts import ACTIVE_TARGET_COLUMNS, START_TARGET_COLUMNS
from model.data_io.feature_sets import (
    MODEL_TYPE_CHOICES,
    MODEL_TYPE_NO_PEGEL_BASELINE,
)
from model.data_io.streaming.contracts import SPLIT_STRATEGY_CHOICES
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_FAMILY_LOGISTIC_REGRESSION,
    MODEL_FAMILY_PERSISTENCE,
)
from model.output_paths import (
    DEFAULT_RUN_VARIANT,
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
    DOWNSAMPLED_RUN_VARIANT,
    OPTUNA_RUN_VARIANT,
)
from model.training.orchestrator import LOGISTIC_TARGET_COLUMNS


def _audit_row(
    spec: matrix.ModelRunSpec,
    *,
    information_set: str = "known_at_t",
    population_digest: str = "a" * 64,
) -> dict[str, object]:
    target_group, target_window = matrix._target_metadata(spec.target_column)
    row: dict[str, object] = {
        "information_set": information_set,
        "target_group": target_group,
        "target_window": target_window,
        "target_column": spec.target_column,
        "model_family": spec.model_family,
        "model_profile": spec.model_profile,
        "split_strategy": spec.split_strategy,
        "run_variant": spec.run_variant,
        "downsampled": spec.run_variant in matrix.SAMPLED_RUN_VARIANTS,
        "training_sampling_strategy": (
            "case_control_1_to_9"
            if spec.run_variant in matrix.SAMPLED_RUN_VARIANTS
            else None
        ),
        "decision_rule": "selected_threshold",
        "status": "complete",
        "error": "",
        "n_samples": 100,
        "support_class_0": 90,
        "support_class_1": 10,
        "positive_share": 0.1,
        "resource_count": 20,
        "cluster_count": 20,
        "positive_class_threshold": 0.5,
        "ranking_probability_source": "raw",
        "probability_metric_source": "calibrated",
        "run_id": spec.run_id,
        "run_generation_id": "b" * 32,
        "model_data_batch_id": "batch-1",
        "model_data_manifest_sha256": "c" * 64,
        "model_runtime_compatible": True,
        "serialized_runtime_versions": "{}",
        "audit_runtime_versions": "{}",
        "input_signature_digest": "d" * 64,
        "test_population_digest": population_digest,
        "metrics_json_sha256": "e" * 64,
        "metrics_csv_sha256": "f" * 64,
        "predictions_sha256": "1" * 64,
        "run_manifest_path": "run_manifest.json",
        "run_manifest_sha256": "2" * 64,
        "model_path": "model/model.joblib",
        "metrics_path": "analysis/metrics.json",
        "metrics_csv_path": "analysis/metrics.csv",
        "prediction_path": "analysis/test_predictions.parquet",
    }
    for field in matrix.FULL_NUMERIC_METRIC_FIELDS:
        row.setdefault(field, 0.5)
    row.update(
        {
            "n_samples": 100,
            "n_classes": 2,
            "support_class_0": 90,
            "support_class_1": 10,
        }
    )
    return row


def _write_current_appendix_export(
    tmp_path: Path,
    information_set: str,
) -> Path:
    specs = appendix.expected_appendix_runs(information_set)
    audit = pd.DataFrame(
        [_audit_row(spec, information_set=information_set) for spec in specs]
    )
    metrics = appendix.build_appendix_frame(audit, specs=specs)
    output_dir = tmp_path / information_set
    output_dir.mkdir()
    appendix._write_audit_outputs(
        audit,
        output_dir=output_dir,
        information_set=information_set,
        expected_run_count=len(specs),
        unexpected_prediction_paths=(),
    )
    metrics_path = output_dir / appendix.APPENDIX_METRICS_FILENAME
    appendix._atomic_write_csv(metrics, metrics_path)
    appendix._atomic_write_json(
        {
            "contract_version": appendix.APPENDIX_EXPORT_CONTRACT_VERSION,
            "information_set": information_set,
            "row_count": len(metrics),
            "rows": appendix._frame_records(metrics),
        },
        output_dir / appendix.APPENDIX_METRICS_JSON_FILENAME,
    )
    appendix._write_status(
        output_dir=output_dir,
        information_set=information_set,
        audit=audit,
        expected_run_count=len(specs),
        status="complete",
    )
    return metrics_path


def test_expected_appendix_runs_include_every_known_at_t_launcher_run() -> None:
    specs = appendix.expected_appendix_runs()

    assert len(specs) == len({spec.run_id for spec in specs}) == 378
    assert Counter(spec.run_variant for spec in specs) == {
        DEFAULT_RUN_VARIANT: 252,
        DOWNSAMPLED_RUN_VARIANT: 108,
        OPTUNA_RUN_VARIANT: 9,
        DOWNSAMPLED_OPTUNA_RUN_VARIANT: 9,
    }
    assert Counter(spec.model_family for spec in specs) == {
        MODEL_FAMILY_LIGHTGBM: 216,
        MODEL_FAMILY_LOGISTIC_REGRESSION: 126,
        MODEL_FAMILY_PERSISTENCE: 36,
    }
    assert Counter(
        "start" if spec.target_column in START_TARGET_COLUMNS else "active"
        for spec in specs
    ) == {"start": 270, "active": 108}

    default_run_ids = {
        spec.run_id for spec in specs if spec.run_variant == DEFAULT_RUN_VARIANT
    }
    assert default_run_ids == {
        spec.run_id for spec in matrix.allowed_default_model_runs()
    }
    downsampled = [
        spec for spec in specs if spec.run_variant == DOWNSAMPLED_RUN_VARIANT
    ]
    assert all(spec.target_column in START_TARGET_COLUMNS for spec in downsampled)
    assert all(spec.model_family != MODEL_FAMILY_PERSISTENCE for spec in downsampled)
    optuna = [
        spec
        for spec in specs
        if spec.run_variant
        in (
            OPTUNA_RUN_VARIANT,
            DOWNSAMPLED_OPTUNA_RUN_VARIANT,
        )
    ]
    assert all(spec.model_family == MODEL_FAMILY_LIGHTGBM for spec in optuna)
    assert all(spec.model_profile == "baseline" for spec in optuna)
    assert all(spec.split_strategy == "time" for spec in optuna)


def test_known_futures_appendix_excludes_known_at_t_only_optuna_grid() -> None:
    specs = appendix.expected_appendix_runs("known_futures")

    assert len(specs) == len({spec.run_id for spec in specs}) == 360
    assert Counter(spec.run_variant for spec in specs) == {
        DEFAULT_RUN_VARIANT: 252,
        DOWNSAMPLED_RUN_VARIANT: 108,
    }
    assert len(appendix.expected_appendix_runs("known_at_t")) + len(specs) == 738


def test_appendix_rechecks_model_data_after_audit_before_writing_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = appendix.expected_appendix_runs("known_at_t")[0]
    model_data_path = (tmp_path / "known_at_t.parquet").resolve()
    model_data_path.write_bytes(b"validated model data")
    metadata = matrix.ModelDataBatchMetadata(
        batch_id="batch-1",
        manifest_sha256="f" * 64,
        profile_inputs={
            "baseline": matrix.ModelDataProfileInput(
                path=model_data_path,
                sha256=matrix.input_file_signature(model_data_path),
            )
        },
    )
    events: list[str] = []
    real_stability_check = appendix._assert_model_data_batch_unchanged

    def audit_run(*_args: object, **_kwargs: object) -> dict[str, object]:
        events.append("audit")
        model_data_path.write_bytes(b"mutated during audit")
        return _audit_row(spec)

    def unexpected_paths(*_args: object, **_kwargs: object) -> tuple[str, ...]:
        events.append("unexpected")
        return ()

    def assert_unchanged(batch: matrix.ModelDataBatchMetadata) -> None:
        events.append("stability")
        real_stability_check(batch)

    monkeypatch.setattr(appendix, "expected_appendix_runs", lambda *_args: (spec,))
    monkeypatch.setattr(
        appendix,
        "_validate_official_model_data_profiles",
        lambda *_args, **_kwargs: metadata,
    )
    monkeypatch.setattr(appendix, "_audit_run", audit_run)
    monkeypatch.setattr(appendix, "_unexpected_prediction_paths", unexpected_paths)
    monkeypatch.setattr(
        appendix, "_assert_model_data_batch_unchanged", assert_unchanged
    )
    monkeypatch.setattr(
        appendix,
        "_write_audit_outputs",
        lambda *_args, **_kwargs: pytest.fail(
            "Mutated model data must be rejected before audit outputs are written."
        ),
    )
    output_dir = tmp_path / "appendix"

    with pytest.raises(matrix.ModelMatrixAuditError, match="changed"):
        appendix.export_model_performance_appendix(output_dir=output_dir)

    assert events == ["audit", "unexpected", "stability"]
    assert not output_dir.exists()


@pytest.mark.parametrize(
    ("information_set", "expected_count"),
    (("known_at_t", 378), ("known_futures", 360)),
)
def test_metrics_reuse_accepts_only_the_current_complete_identity_matrix(
    information_set: str,
    expected_count: int,
    tmp_path: Path,
) -> None:
    metrics_path = _write_current_appendix_export(tmp_path, information_set)

    rows = latex_tables.load_existing_rows(
        (metrics_path,),
        information_sets=(information_set,),
    )

    assert len(rows) == expected_count
    assert {row.information_set for row in rows} == {information_set}


@pytest.mark.parametrize(
    "sidecar_filename",
    (
        appendix.APPENDIX_METRICS_JSON_FILENAME,
        appendix.APPENDIX_AUDIT_JSON_FILENAME,
        appendix.APPENDIX_STATUS_FILENAME,
    ),
)
def test_metrics_reuse_rejects_missing_v4_sidecars(
    sidecar_filename: str,
    tmp_path: Path,
) -> None:
    metrics_path = _write_current_appendix_export(tmp_path, "known_at_t")
    metrics_path.with_name(sidecar_filename).unlink()

    with pytest.raises(ValueError, match="sidecar is missing"):
        latex_tables.load_existing_rows((metrics_path,))


def test_metrics_reuse_rejects_stale_sidecar_contract(tmp_path: Path) -> None:
    metrics_path = _write_current_appendix_export(tmp_path, "known_at_t")
    sidecar_path = metrics_path.with_name(appendix.APPENDIX_METRICS_JSON_FILENAME)
    payload = json.loads(sidecar_path.read_text(encoding="utf-8"))
    payload["contract_version"] = appendix.APPENDIX_EXPORT_CONTRACT_VERSION - 1
    sidecar_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(
        ValueError,
        match=(f"contract_version must be {appendix.APPENDIX_EXPORT_CONTRACT_VERSION}"),
    ):
        latex_tables.load_existing_rows((metrics_path,))


def test_metrics_reuse_rejects_incomplete_status(tmp_path: Path) -> None:
    metrics_path = _write_current_appendix_export(tmp_path, "known_at_t")
    status_path = metrics_path.with_name(appendix.APPENDIX_STATUS_FILENAME)
    payload = json.loads(status_path.read_text(encoding="utf-8"))
    payload.update(
        {
            "status": "failed",
            "complete_run_count": 368,
            "error": "incomplete audit",
        }
    )
    status_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="status sidecar is not complete"):
        latex_tables.load_existing_rows((metrics_path,))


def test_metrics_reuse_rejects_truncated_csv(tmp_path: Path) -> None:
    metrics_path = _write_current_appendix_export(tmp_path, "known_at_t")
    metrics = pd.read_csv(metrics_path).iloc[:-1]
    metrics.to_csv(metrics_path, index=False)

    with pytest.raises(ValueError, match="exact known_at_t appendix identity matrix"):
        latex_tables.load_existing_rows((metrics_path,))


def test_metrics_reuse_rejects_same_size_wrong_identity_matrix(
    tmp_path: Path,
) -> None:
    metrics_path = _write_current_appendix_export(tmp_path, "known_at_t")
    metrics = pd.read_csv(metrics_path)
    metrics.loc[0, "model_profile"] = "stale_profile"
    metrics.to_csv(metrics_path, index=False)

    with pytest.raises(ValueError, match="exact known_at_t appendix identity matrix"):
        latex_tables.load_existing_rows((metrics_path,))


def test_metrics_reuse_rejects_broken_hash_binding(tmp_path: Path) -> None:
    metrics_path = _write_current_appendix_export(tmp_path, "known_at_t")
    metrics = pd.read_csv(metrics_path)
    replacement_hash = "9" * 64
    metrics.loc[0, "predictions_sha256"] = replacement_hash
    metrics.to_csv(metrics_path, index=False)
    metrics_json_path = metrics_path.with_name(appendix.APPENDIX_METRICS_JSON_FILENAME)
    payload = json.loads(metrics_json_path.read_text(encoding="utf-8"))
    payload["rows"][0]["predictions_sha256"] = replacement_hash
    metrics_json_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="not bound to the v4 audit sidecar"):
        latex_tables.load_existing_rows((metrics_path,))


def test_appendix_allows_documented_auxiliary_benchmark_outputs(
    tmp_path: Path,
) -> None:
    specs = appendix.expected_appendix_runs()
    auxiliary = matrix.documented_auxiliary_default_runs("known_at_t")[0]
    prediction_path = auxiliary.analysis_dir(tmp_path) / "test_predictions.parquet"
    prediction_path.parent.mkdir(parents=True)
    prediction_path.write_bytes(b"separately audited")

    assert (
        appendix._unexpected_prediction_paths(
            specs,
            tmp_path,
            information_set="known_at_t",
        )
        == ()
    )


def test_appendix_inventory_ignores_only_archived_known_at_t_no_identity_path(
    tmp_path: Path,
) -> None:
    specs = appendix.expected_appendix_runs()
    archived_path = next(
        iter(matrix.archived_no_identity_prediction_paths("known_at_t", tmp_path))
    )
    archived_path.parent.mkdir(parents=True)
    archived_path.write_bytes(b"archived predecessor output")

    assert (
        appendix._unexpected_prediction_paths(
            specs,
            tmp_path,
            information_set="known_at_t",
        )
        == ()
    )
    assert appendix._unexpected_prediction_paths(
        specs,
        tmp_path,
        information_set="known_futures",
    ) == (archived_path.relative_to(tmp_path).as_posix(),)


@pytest.mark.skipif(os.name != "nt", reason="NTFS junctions require Windows")
def test_appendix_inventory_rejects_child_junction_alias_of_archived_path(
    tmp_path: Path,
) -> None:
    specs = appendix.expected_appendix_runs()
    archived_path = next(
        iter(matrix.archived_no_identity_prediction_paths("known_at_t", tmp_path))
    )
    archived_path.parent.mkdir(parents=True)
    archived_path.write_bytes(b"archived predecessor output")
    alias_analysis_dir = (
        tmp_path
        / "lightgbm"
        / "rogue_no_identity_alias"
        / "time"
        / "outage_start_next_0_1h"
        / "default"
        / "analysis"
    )
    alias_analysis_dir.parent.mkdir(parents=True)
    try:
        completed = subprocess.run(
            [
                "cmd.exe",
                "/d",
                "/c",
                "mklink",
                "/J",
                str(alias_analysis_dir),
                str(archived_path.parent),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        pytest.skip(f"NTFS junctions are unavailable: {exc}")
    if completed.returncode != 0:
        pytest.skip(f"NTFS junctions are unavailable: {completed.stderr}")
    alias_path = alias_analysis_dir / "test_predictions.parquet"

    assert appendix._unexpected_prediction_paths(
        specs,
        tmp_path,
        information_set="known_at_t",
    ) == (alias_path.relative_to(tmp_path).as_posix(),)


def test_appendix_inventory_rejects_nondefault_no_identity_path(
    tmp_path: Path,
) -> None:
    specs = appendix.expected_appendix_runs()
    prediction_path = (
        tmp_path
        / "lightgbm"
        / "no_identity_baseline"
        / "time"
        / "outage_start_next_0_1h"
        / "downsampled"
        / "analysis"
        / "test_predictions.parquet"
    )
    prediction_path.parent.mkdir(parents=True)
    prediction_path.write_bytes(b"not archived")

    assert appendix._unexpected_prediction_paths(
        specs,
        tmp_path,
        information_set="known_at_t",
    ) == (prediction_path.relative_to(tmp_path).as_posix(),)


def test_appendix_identity_contract_matches_documented_launcher_grids() -> None:
    default_identities = {
        (
            spec.model_family,
            spec.model_profile,
            spec.split_strategy,
            spec.target_column,
        )
        for spec in matrix.allowed_default_model_runs()
    }
    all_targets = (*START_TARGET_COLUMNS, *ACTIVE_TARGET_COLUMNS)
    launcher_identities = {
        (MODEL_FAMILY_LIGHTGBM, profile, split, target)
        for profile in MODEL_TYPE_CHOICES
        for split in SPLIT_STRATEGY_CHOICES
        for target in all_targets
    }
    launcher_identities.update(
        {
            (MODEL_FAMILY_LOGISTIC_REGRESSION, profile, split, target)
            for profile in MODEL_TYPE_CHOICES
            for split in SPLIT_STRATEGY_CHOICES
            for target in LOGISTIC_TARGET_COLUMNS
        }
    )
    launcher_identities.update(
        {
            (MODEL_FAMILY_PERSISTENCE, profile, split, target)
            for profile in ("baseline", "paired_baseline")
            for split in SPLIT_STRATEGY_CHOICES
            for target in ACTIVE_TARGET_COLUMNS
        }
    )
    launcher_identities.update(
        {
            (
                MODEL_FAMILY_LIGHTGBM,
                MODEL_TYPE_NO_PEGEL_BASELINE,
                split,
                target,
            )
            for split in SPLIT_STRATEGY_CHOICES
            for target in all_targets
        }
    )
    launcher_identities.update(
        {
            (
                MODEL_FAMILY_LOGISTIC_REGRESSION,
                MODEL_TYPE_NO_PEGEL_BASELINE,
                split,
                target,
            )
            for split in SPLIT_STRATEGY_CHOICES
            for target in LOGISTIC_TARGET_COLUMNS
        }
    )

    assert default_identities == launcher_identities


def test_build_appendix_frame_keeps_default_and_downsampled_runs() -> None:
    default = next(
        spec
        for spec in matrix.expected_model_runs()
        if spec.model_family == MODEL_FAMILY_LIGHTGBM
        and spec.target_column == START_TARGET_COLUMNS[0]
    )
    downsampled = replace(default, run_variant=DOWNSAMPLED_RUN_VARIANT)

    result = appendix.build_appendix_frame(
        pd.DataFrame([_audit_row(downsampled), _audit_row(default)]),
        specs=(default, downsampled),
    )

    assert result["run_variant"].tolist() == [
        DEFAULT_RUN_VARIANT,
        DOWNSAMPLED_RUN_VARIANT,
    ]
    assert result["downsampled"].tolist() == [False, True]
    assert result["validation_status"].eq("complete").all()
    assert result.columns.tolist() == list(appendix.CANONICAL_COLUMNS)


def test_build_appendix_frame_sorts_windows_semantically() -> None:
    available = [
        spec
        for spec in matrix.expected_model_runs()
        if spec.model_family == MODEL_FAMILY_LIGHTGBM
        and spec.model_profile == "baseline"
        and spec.split_strategy == "time"
        and spec.target_column in START_TARGET_COLUMNS
    ]
    specs = (available[4], available[2], available[0])

    result = appendix.build_appendix_frame(
        pd.DataFrame([_audit_row(spec) for spec in specs]),
        specs=specs,
    )

    assert result["target_column"].tolist() == [
        START_TARGET_COLUMNS[0],
        START_TARGET_COLUMNS[2],
        START_TARGET_COLUMNS[4],
    ]


def test_build_appendix_frame_rejects_changed_downsampled_test_population() -> None:
    default = next(
        spec
        for spec in matrix.expected_model_runs()
        if spec.model_family == MODEL_FAMILY_LOGISTIC_REGRESSION
    )
    downsampled = replace(default, run_variant=DOWNSAMPLED_RUN_VARIANT)

    with pytest.raises(
        appendix.ModelPerformanceAppendixError,
        match="final-test populations differ",
    ):
        appendix.build_appendix_frame(
            pd.DataFrame(
                [
                    _audit_row(default),
                    _audit_row(downsampled, population_digest="9" * 64),
                ]
            ),
            specs=(default, downsampled),
        )


def test_build_appendix_frame_rejects_incorrect_positive_share() -> None:
    spec = matrix.expected_model_runs()[0]
    row = _audit_row(spec)
    row["positive_share"] = 0.2

    with pytest.raises(
        appendix.ModelPerformanceAppendixError,
        match="positive_share",
    ):
        appendix.build_appendix_frame(pd.DataFrame([row]), specs=(spec,))


def _latex_row(
    *,
    target_group: str,
    model_family: str = "lightgbm",
    run_variant: str = "default",
    downsampled: bool = False,
    threshold: float | None = 0.5,
) -> latex_tables.ModelPerformanceRow:
    return latex_tables.ModelPerformanceRow(
        information_set="known_at_t",
        model_family=model_family,
        model_profile="baseline",
        split_strategy="time",
        target_group=target_group,
        target_window="0_1h",
        run_variant=run_variant,
        downsampled=downsampled,
        n_samples=1_000,
        positive_share=0.01,
        raw_average_precision=0.1234,
        raw_roc_auc=0.8123,
        matthews_corrcoef=0.2345,
        precision_class_1=0.3456,
        recall_class_1=0.4567,
        positive_class_threshold=threshold,
        validation_status="complete",
        decision_rule=(
            "current_state" if model_family == "persistence" else "selected_threshold"
        ),
    )


def test_latex_renderer_separates_targets_and_variants() -> None:
    latex = latex_tables.build_latex(
        [
            _latex_row(target_group="start"),
            _latex_row(
                target_group="start",
                run_variant="downsampled",
                downsampled=True,
            ),
            _latex_row(
                target_group="active",
                model_family="persistence",
                threshold=None,
            ),
        ]
    )

    assert r"\label{tab:appendix-model-metrics-start}" in latex
    assert r"\label{tab:appendix-model-metrics-active}" in latex
    assert r"\chapter{Validated model-performance cells}" in latex
    assert r"\label{ch:model-performance-cell-audit}" in latex
    assert r"\label{ch:appendix-model-performance}" not in latex
    assert (
        r"Export scope: \nolinkurl{known_at_t}: 2 default and 1 1:9-downsampled cells."
        in latex
    )
    assert "outside this generated snapshot" in latex
    assert "Complete model-performance tables" not in latex
    assert latex.count(r"\begin{landscape}") == 2
    assert "DS 1:9 & Yes" in latex
    assert "Persistence" in latex
    assert "None" not in latex
    assert "nan" not in latex.casefold()


def test_default_latex_output_is_a_separate_model_audit() -> None:
    assert latex_tables.DEFAULT_TEX_OUTPUT_PATH == (
        latex_tables.PROJECT_ROOT
        / "outputs"
        / "model"
        / "model_performance_audit"
        / "validated_model_performance_cells.tex"
    )
    assert (
        latex_tables.DEFAULT_TEX_OUTPUT_PATH.resolve()
        != latex_tables.CURATED_THESIS_APPENDIX_PATH.resolve()
    )


def test_generator_refuses_to_replace_curated_thesis_appendix() -> None:
    with pytest.raises(ValueError, match="Refusing to overwrite the curated thesis"):
        latex_tables.main(
            (
                "--tex-output",
                str(latex_tables.CURATED_THESIS_APPENDIX_PATH),
            )
        )


def test_workflow_documents_the_separate_model_performance_audit() -> None:
    workflow = (latex_tables.PROJECT_ROOT / "docs" / "workflow_reference.md").read_text(
        encoding="utf-8"
    )

    assert "python -m docs.scripts.generate_model_performance_tables" in workflow
    assert (
        "outputs/model/model_performance_audit/validated_model_performance_cells.tex"
    ) in workflow
    assert "`../Thesis/appendix/model_performance_tables.tex`" in workflow
    assert "--appendix-index" not in workflow
    assert "known_at_t` audit matrix" in workflow
    assert "canonical combined audit export" in workflow
    assert "canonical all-run thesis export" not in workflow


@pytest.mark.parametrize(
    ("arguments", "expected_information_sets"),
    (
        ((), ("known_at_t", "known_futures")),
        (("--information-set", "known_at_t"), ("known_at_t",)),
    ),
)
def test_audit_renderer_defaults_to_both_information_sets(
    arguments: tuple[str, ...],
    expected_information_sets: tuple[str, ...],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[tuple[str, ...]] = []

    def fake_export(information_sets: tuple[str, ...]) -> tuple[object, ...]:
        captured.append(tuple(information_sets))
        return ()

    monkeypatch.setattr(latex_tables, "export_and_load_rows", fake_export)
    monkeypatch.setattr(latex_tables, "build_latex", lambda _rows: "generated\n")
    output_path = tmp_path / "model_performance_tables.tex"

    latex_tables.main((*arguments, "--tex-output", str(output_path)))

    assert captured == [expected_information_sets]
    assert output_path.read_text(encoding="utf-8") == "generated\n"
