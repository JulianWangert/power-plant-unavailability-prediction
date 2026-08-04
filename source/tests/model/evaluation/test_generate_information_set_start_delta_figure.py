"""Tests for the cross-information-set LightGBM start delta figure."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import pytest

from model.analyze_ml_models import (
    generate_information_set_start_delta_figure as deltas,
)
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
)
from model.run_generation_contract import sha256_file


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _audit_frame(
    information_set: str,
    *,
    ap_offset: float = 0.0,
    mcc_offset: float = 0.0,
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for spec in deltas.expected_model_runs():
        split_index = deltas.SPLIT_STRATEGIES.index(spec.split_strategy)
        is_start = spec.target_column in deltas.START_TARGET_COLUMNS
        horizon_index = (
            deltas.START_TARGET_COLUMNS.index(spec.target_column) if is_start else 0
        )
        target_window = (
            deltas._target_window(spec.target_column) if is_start else "not_applicable"
        )
        cell = f"{spec.split_strategy}|{spec.target_column}"
        run_prefix = f"{information_set}|{spec.run_id}"
        rows.append(
            {
                "run_id": spec.run_id,
                "run_generation_id": _digest(f"{run_prefix}|generation")[:32],
                "model_family": spec.model_family,
                "model_profile": spec.model_profile,
                "split_strategy": spec.split_strategy,
                "target_group": "start" if is_start else "type",
                "target_window": target_window,
                "target_column": spec.target_column,
                "run_variant": spec.run_variant,
                "downsampled": False,
                "status": "complete",
                "error": "",
                "run_manifest_path": f"{spec.run_id}/run_manifest.json",
                "run_manifest_sha256": _digest(f"{run_prefix}|manifest"),
                "n_samples": 1_000 + 100 * split_index,
                "positive_samples": 10 + horizon_index,
                "resource_count": 65 if spec.split_strategy == "time" else 14,
                "input_signature_digest": _digest(
                    f"{information_set}|{spec.model_profile}|input"
                ),
                "test_population_digest": _digest(cell),
                "raw_average_precision": 0.10
                + 0.01 * horizon_index
                + ap_offset,
                "matthews_corrcoef": 0.01 * horizon_index + mcc_offset,
                "model_data_batch_id": "batch-1",
                "model_data_manifest_sha256": "a" * 64,
                "metrics_json_sha256": "",
                "metrics_csv_sha256": "",
                "predictions_sha256": "",
            }
        )
    return pd.DataFrame(rows)


def _status_path(audit_path: Path) -> Path:
    return audit_path.with_name(deltas.AUDIT_STATUS_FILENAME)


def _write_audit(
    path: Path,
    frame: pd.DataFrame,
    *,
    information_set: str,
    validation_mode: str = "strict",
) -> None:
    frame.to_csv(path, index=False)
    _status_path(path).write_text(
        json.dumps(
            {
                "contract_version": deltas.MODEL_COMPARISON_CONTRACT_VERSION,
                "information_set": information_set,
                "audit_csv_sha256": sha256_file(path),
                "validation_mode": validation_mode,
                "status": "complete",
                "expected_runs": deltas.EXPECTED_MODEL_RUN_COUNT,
                "allowed_default_runs": deltas.ALLOWED_DEFAULT_MODEL_RUN_COUNT,
                "audited_runs": len(frame),
                "complete_runs": len(frame),
                "required_complete_runs": deltas.EXPECTED_MODEL_RUN_COUNT,
                "audited_supplemental_runs": (
                    len(frame) - deltas.EXPECTED_MODEL_RUN_COUNT
                ),
                "model_data_batch_id": "batch-1",
                "model_data_manifest_sha256": "a" * 64,
                "missing_runs": 0,
                "invalid_runs": 0,
                "inconsistent_signature_profiles": [],
                "unexpected_default_prediction_artifacts": [],
            }
        ),
        encoding="utf-8",
    )


def _write_audits(tmp_path: Path) -> tuple[Path, Path]:
    known_at_t_path = tmp_path / "known_at_t" / deltas.AUDIT_FILENAME
    known_futures_path = tmp_path / "known_futures" / deltas.AUDIT_FILENAME
    known_at_t_path.parent.mkdir(parents=True)
    known_futures_path.parent.mkdir(parents=True)
    _write_audit(
        known_at_t_path,
        _audit_frame(INFORMATION_SET_KNOWN_AT_T),
        information_set=INFORMATION_SET_KNOWN_AT_T,
    )
    _write_audit(
        known_futures_path,
        _audit_frame(
            INFORMATION_SET_KNOWN_FUTURES,
            ap_offset=0.02,
            mcc_offset=-0.03,
        ),
        information_set=INFORMATION_SET_KNOWN_FUTURES,
    )
    return known_at_t_path, known_futures_path


def _selected_row_index(frame: pd.DataFrame) -> int:
    selected = frame.index[
        frame["model_family"].eq("lightgbm")
        & frame["model_profile"].eq("baseline")
        & frame["target_group"].eq("start")
    ]
    assert len(selected) == 18
    return int(selected[0])


def _rewrite_status(audit_path: Path, **updates: object) -> None:
    path = _status_path(audit_path)
    status = json.loads(path.read_text(encoding="utf-8"))
    status.update(updates)
    path.write_text(json.dumps(status), encoding="utf-8")


def _refresh_audit_binding(audit_path: Path) -> None:
    _rewrite_status(audit_path, audit_csv_sha256=sha256_file(audit_path))


def _load_delta_data(
    known_at_t_path: Path,
    known_futures_path: Path,
) -> pd.DataFrame:
    known_at_t = deltas.load_audit_source(
        known_at_t_path,
        information_set=INFORMATION_SET_KNOWN_AT_T,
    )
    known_futures = deltas.load_audit_source(
        known_futures_path,
        information_set=INFORMATION_SET_KNOWN_FUTURES,
    )
    return deltas.build_delta_provenance(known_at_t, known_futures)


def test_build_delta_provenance_validates_grid_and_calculates_deltas(
    tmp_path: Path,
) -> None:
    known_at_t_path, known_futures_path = _write_audits(tmp_path)

    data = _load_delta_data(known_at_t_path, known_futures_path)

    assert len(data) == 18
    assert data["horizon_index"].tolist() == list(range(9)) * 2
    assert data["population_identity_validated"].eq(True).all()
    assert data["inference_scope"].eq(
        "retrospective_descriptive_no_paired_ci"
    ).all()
    assert data["raw_average_precision_delta"].tolist() == pytest.approx(
        [0.02] * 18
    )
    assert data["matthews_corrcoef_delta"].tolist() == pytest.approx(
        [-0.03] * 18
    )
    assert data["known_at_t_audit_sha256"].eq(
        sha256_file(known_at_t_path)
    ).all()
    assert data["known_futures_audit_sha256"].eq(
        sha256_file(known_futures_path)
    ).all()


def test_manifest_bound_retained_strict_audit_is_an_explicit_final_source(
    tmp_path: Path,
) -> None:
    known_at_t_path = tmp_path / "known_at_t" / deltas.AUDIT_FILENAME
    known_futures_path = tmp_path / "known_futures" / deltas.AUDIT_FILENAME
    known_at_t_path.parent.mkdir(parents=True)
    known_futures_path.parent.mkdir(parents=True)
    for path, information_set in (
        (known_at_t_path, INFORMATION_SET_KNOWN_AT_T),
        (known_futures_path, INFORMATION_SET_KNOWN_FUTURES),
    ):
        _write_audit(
            path,
            _audit_frame(information_set),
            information_set=information_set,
            validation_mode=deltas.RETAINED_HISTORICAL_VALIDATION_MODE,
        )

    source = deltas.load_audit_source(
        known_at_t_path,
        information_set=INFORMATION_SET_KNOWN_AT_T,
    )

    assert source.validation_mode == deltas.RETAINED_HISTORICAL_VALIDATION_MODE
    assert deltas._source_summary(source)["validation_mode"] == (
        deltas.RETAINED_HISTORICAL_VALIDATION_MODE
    )


@pytest.mark.parametrize(
    ("column", "replacement"),
    (
        ("test_population_digest", "f" * 64),
        ("n_samples", 1_001),
        ("positive_samples", 99),
        ("resource_count", 99),
    ),
)
def test_population_identity_mismatch_fails_before_writing(
    tmp_path: Path,
    column: str,
    replacement: object,
) -> None:
    known_at_t_path, known_futures_path = _write_audits(tmp_path)
    future = pd.read_csv(known_futures_path, keep_default_na=False)
    future.loc[_selected_row_index(future), column] = replacement
    future.to_csv(known_futures_path, index=False)
    _refresh_audit_binding(known_futures_path)
    output_dir = tmp_path / "figure"

    with pytest.raises(
        deltas.InformationSetDeltaFigureError,
        match="population identity failed",
    ):
        deltas.generate_information_set_start_delta_figure(
            known_at_t_audit=known_at_t_path,
            known_futures_audit=known_futures_path,
            output_dir=output_dir,
        )

    assert not output_dir.exists()


def test_missing_grid_cell_fails_closed(tmp_path: Path) -> None:
    known_at_t_path, known_futures_path = _write_audits(tmp_path)
    future = pd.read_csv(known_futures_path, keep_default_na=False)
    future.loc[_selected_row_index(future), "target_group"] = "type"
    future.to_csv(known_futures_path, index=False)
    _refresh_audit_binding(known_futures_path)

    with pytest.raises(
        deltas.InformationSetDeltaFigureError,
        match="exact 18-cell start grid",
    ):
        deltas.generate_information_set_start_delta_figure(
            known_at_t_audit=known_at_t_path,
            known_futures_audit=known_futures_path,
            output_dir=tmp_path / "figure",
        )


def test_sidecarless_audit_fails_closed(tmp_path: Path) -> None:
    _known_at_t_path, known_futures_path = _write_audits(tmp_path)
    _status_path(known_futures_path).unlink()

    with pytest.raises(FileNotFoundError, match="model-matrix audit status"):
        deltas.load_audit_source(
            known_futures_path,
            information_set=INFORMATION_SET_KNOWN_FUTURES,
        )


def test_information_set_sources_cannot_be_swapped(tmp_path: Path) -> None:
    known_at_t_path, known_futures_path = _write_audits(tmp_path)

    with pytest.raises(
        deltas.InformationSetDeltaFigureError,
        match="information_set",
    ):
        deltas.generate_information_set_start_delta_figure(
            known_at_t_audit=known_futures_path,
            known_futures_audit=known_at_t_path,
            output_dir=tmp_path / "figure",
        )


def test_audit_csv_tampering_fails_sidecar_hash_binding(tmp_path: Path) -> None:
    _known_at_t_path, known_futures_path = _write_audits(tmp_path)
    future = pd.read_csv(known_futures_path, keep_default_na=False)
    future.loc[
        _selected_row_index(future),
        "raw_average_precision",
    ] = 0.999
    future.to_csv(known_futures_path, index=False)

    with pytest.raises(
        deltas.InformationSetDeltaFigureError,
        match="audit_csv_sha256",
    ):
        deltas.load_audit_source(
            known_futures_path,
            information_set=INFORMATION_SET_KNOWN_FUTURES,
        )


def test_cross_generation_csv_sidecar_pair_fails_closed(tmp_path: Path) -> None:
    _known_at_t_path, known_futures_path = _write_audits(tmp_path)
    other_path = tmp_path / "other_generation" / deltas.AUDIT_FILENAME
    other_path.parent.mkdir()
    _write_audit(
        other_path,
        _audit_frame(INFORMATION_SET_KNOWN_FUTURES, ap_offset=0.25),
        information_set=INFORMATION_SET_KNOWN_FUTURES,
    )
    known_futures_path.write_bytes(other_path.read_bytes())

    with pytest.raises(
        deltas.InformationSetDeltaFigureError,
        match="audit_csv_sha256",
    ):
        deltas.load_audit_source(
            known_futures_path,
            information_set=INFORMATION_SET_KNOWN_FUTURES,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("contract_version", deltas.MODEL_COMPARISON_CONTRACT_VERSION - 1),
        ("validation_mode", "provisional_stored_metrics"),
        ("status", "failed"),
        ("required_complete_runs", deltas.EXPECTED_MODEL_RUN_COUNT - 1),
    ),
)
def test_nonfinal_or_incomplete_audit_status_fails_closed(
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    _known_at_t_path, known_futures_path = _write_audits(tmp_path)
    _rewrite_status(known_futures_path, **{field: value})

    with pytest.raises(deltas.InformationSetDeltaFigureError, match=field):
        deltas.load_audit_source(
            known_futures_path,
            information_set=INFORMATION_SET_KNOWN_FUTURES,
        )


def test_missing_current_run_manifest_hash_column_fails_closed(
    tmp_path: Path,
) -> None:
    _known_at_t_path, known_futures_path = _write_audits(tmp_path)
    future = pd.read_csv(known_futures_path, keep_default_na=False).drop(
        columns="run_manifest_sha256"
    )
    future.to_csv(known_futures_path, index=False)
    _refresh_audit_binding(known_futures_path)

    with pytest.raises(
        deltas.InformationSetDeltaFigureError,
        match="run_manifest_sha256",
    ):
        deltas.load_audit_source(
            known_futures_path,
            information_set=INFORMATION_SET_KNOWN_FUTURES,
        )


def test_sidecar_provenance_must_match_audit_rows(tmp_path: Path) -> None:
    _known_at_t_path, known_futures_path = _write_audits(tmp_path)
    _rewrite_status(known_futures_path, model_data_manifest_sha256="b" * 64)

    with pytest.raises(
        deltas.InformationSetDeltaFigureError,
        match="sidecar provenance",
    ):
        deltas.load_audit_source(
            known_futures_path,
            information_set=INFORMATION_SET_KNOWN_FUTURES,
        )


def test_figure_has_point_only_panels_and_shared_row_scales(
    tmp_path: Path,
) -> None:
    known_at_t_path, known_futures_path = _write_audits(tmp_path)
    data = _load_delta_data(known_at_t_path, known_futures_path)

    figure = deltas.build_figure(data)
    try:
        assert len(figure.axes) == 4
        assert figure.axes[0].get_ylim() == pytest.approx(
            figure.axes[1].get_ylim()
        )
        assert figure.axes[2].get_ylim() == pytest.approx(
            figure.axes[3].get_ylim()
        )
        for axis in figure.axes:
            assert len(axis.collections) == 1
            assert len(axis.collections[0].get_offsets()) == 9
            assert len(axis.lines) == 1
            assert len(axis.lines[0].get_xdata()) == 2
        assert any(
            "Future-information oracle - primary information set"
            in text.get_text()
            for text in figure.texts
        )
        assert all("known_" not in text.get_text() for text in figure.texts)
        assert any("no paired CI" in text.get_text() for text in figure.texts)
    finally:
        plt.close(figure)


def test_generation_writes_hash_bound_pdf_png_csv_and_json(
    tmp_path: Path,
) -> None:
    known_at_t_path, known_futures_path = _write_audits(tmp_path)
    output_dir = tmp_path / "thesis_figures"

    outputs = deltas.generate_information_set_start_delta_figure(
        known_at_t_audit=known_at_t_path,
        known_futures_audit=known_futures_path,
        output_dir=output_dir,
    )

    expected_paths = (
        outputs.png,
        outputs.pdf,
        outputs.provenance_csv,
        outputs.provenance_json,
    )
    assert all(path.is_file() and path.stat().st_size > 0 for path in expected_paths)
    assert all(path.stem == deltas.OUTPUT_STEM for path in expected_paths)
    provenance = pd.read_csv(outputs.provenance_csv)
    metadata = json.loads(outputs.provenance_json.read_text(encoding="utf-8"))
    assert len(provenance) == 18
    assert metadata["status"] == "final"
    assert metadata["contract_version"] == deltas.CONTRACT_VERSION == 2
    assert metadata["comparison"] == "known_futures - known_at_t"
    assert metadata["population_identity_validated"] is True
    assert metadata["cell_count"] == 18
    assert metadata["input_audits"]["known_at_t"]["sha256"] == sha256_file(
        known_at_t_path
    )
    assert metadata["input_audits"]["known_futures"]["sha256"] == sha256_file(
        known_futures_path
    )
    for path in (outputs.png, outputs.pdf, outputs.provenance_csv):
        assert metadata["artifact_sha256"][path.name] == sha256_file(path)
    assert not list(output_dir.glob("*.tmp"))


def test_output_under_model_artifact_root_is_rejected(tmp_path: Path) -> None:
    known_at_t_path, known_futures_path = _write_audits(tmp_path)

    with pytest.raises(
        deltas.InformationSetDeltaFigureError,
        match="outside outputs/model",
    ):
        deltas.generate_information_set_start_delta_figure(
            known_at_t_audit=known_at_t_path,
            known_futures_audit=known_futures_path,
            output_dir=deltas.MODEL_OUTPUT_ROOT / "forbidden",
        )
