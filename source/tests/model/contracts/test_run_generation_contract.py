from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from model import run_generation_contract as contract_module
from model.run_generation_contract import (
    InputBatchContext,
    RunGenerationContext,
    RunGenerationContractError,
    input_batch_context,
    new_run_id,
    publish_run_generation,
    run_manifest_path,
    validate_run_generation,
)


RUN_ID_A = "0123456789abcdef0123456789abcdef"
RUN_ID_B = "fedcba9876543210fedcba9876543210"


def _context() -> RunGenerationContext:
    return RunGenerationContext(
        family="lightgbm",
        profile="baseline",
        target="unplanned_outage_24h",
        split="time",
        information_set="known_at_t",
        run_variant="default",
        input_batch=InputBatchContext(
            batch_id="batch-2026-07-15",
            manifest_sha256=sha256(b"model-data manifest").hexdigest(),
        ),
    )


def _write_artifacts(run_root: Path, *, marker: str = "first") -> dict[str, Path]:
    model_dir = run_root / "model"
    analysis_dir = run_root / "analysis"
    model_dir.mkdir(parents=True)
    analysis_dir.mkdir(parents=True)
    artifacts = {
        "model_bundle": model_dir / "lightgbm_model.joblib",
        "test_predictions": analysis_dir / "test_predictions.parquet",
        "metrics_json": analysis_dir / "metrics.json",
        "metrics_csv": analysis_dir / "metrics.csv",
        "classification_report_json": analysis_dir
        / "classification_report.json",
    }
    artifacts["model_bundle"].write_bytes(f"bundle-{marker}".encode())
    artifacts["test_predictions"].write_bytes(
        f"predictions-{marker}".encode()
    )
    artifacts["metrics_json"].write_text(
        json.dumps({"marker": marker}),
        encoding="utf-8",
    )
    artifacts["metrics_csv"].write_text(
        f"metric,value\nmarker,{marker}\n",
        encoding="utf-8",
    )
    artifacts["classification_report_json"].write_text(
        json.dumps({"report": marker}),
        encoding="utf-8",
    )
    return artifacts


def _publish(
    run_root: Path,
    artifacts: dict[str, Path],
    *,
    run_id: str = RUN_ID_A,
    context: RunGenerationContext | dict[str, object] | None = None,
) -> Path:
    return publish_run_generation(
        run_root,
        run_id=run_id,
        context=_context() if context is None else context,
        model_bundle=artifacts["model_bundle"],
        test_predictions=artifacts["test_predictions"],
        metrics_json=artifacts["metrics_json"],
        metrics_csv=artifacts["metrics_csv"],
        additional_artifacts={
            "classification_report_json": artifacts[
                "classification_report_json"
            ]
        },
    )


def _validate(
    run_root: Path,
    artifacts: dict[str, Path],
    *,
    expected_context: RunGenerationContext | dict[str, object] | None = None,
    expected_run_id: str | None = None,
) -> dict[str, object]:
    return validate_run_generation(
        run_root,
        expected_context=(
            _context() if expected_context is None else expected_context
        ),
        model_bundle=artifacts["model_bundle"],
        test_predictions=artifacts["test_predictions"],
        metrics_json=artifacts["metrics_json"],
        metrics_csv=artifacts["metrics_csv"],
        additional_artifacts={
            "classification_report_json": artifacts[
                "classification_report_json"
            ]
        },
        expected_run_id=expected_run_id,
    )


def test_publish_and_validate_binds_context_paths_and_full_file_hashes(
    tmp_path: Path,
) -> None:
    artifacts = _write_artifacts(tmp_path)

    manifest_path = _publish(
        tmp_path,
        artifacts,
        context=_context().as_manifest_value(),
    )

    assert manifest_path == tmp_path / "run_manifest.json"
    assert manifest_path == run_manifest_path(tmp_path)
    manifest = _validate(
        tmp_path,
        artifacts,
        expected_context=_context().as_manifest_value(),
        expected_run_id=RUN_ID_A,
    )
    assert manifest["run_id"] == RUN_ID_A
    assert manifest["manifest_version"] == 2
    assert manifest["context"] == _context().as_manifest_value()
    manifest_artifacts = manifest["artifacts"]
    assert isinstance(manifest_artifacts, dict)
    assert manifest_artifacts["model_bundle"]["path"] == (
        "model/lightgbm_model.joblib"
    )
    assert manifest_artifacts["test_predictions"]["path"] == (
        "analysis/test_predictions.parquet"
    )
    for role, path in artifacts.items():
        assert manifest_artifacts[role]["size_bytes"] == path.stat().st_size
        assert manifest_artifacts[role]["sha256"] == sha256(
            path.read_bytes()
        ).hexdigest()
    assert not list(tmp_path.glob(".run_manifest.json.*.tmp"))


def test_new_run_id_is_an_opaque_lowercase_hex_identifier() -> None:
    first = new_run_id()
    second = new_run_id()

    assert len(first) == 32
    assert first != second
    assert all(character in "0123456789abcdef" for character in first)


def test_rerun_replaces_stale_marker_only_after_new_generation_is_complete(
    tmp_path: Path,
) -> None:
    artifacts = _write_artifacts(tmp_path, marker="old")
    manifest_path = _publish(tmp_path, artifacts, run_id=RUN_ID_A)
    old_manifest_bytes = manifest_path.read_bytes()
    artifacts["test_predictions"].write_bytes(b"predictions-new")

    with pytest.raises(RunGenerationContractError, match="modified or mixed"):
        _validate(tmp_path, artifacts, expected_run_id=RUN_ID_A)
    assert manifest_path.read_bytes() == old_manifest_bytes

    _publish(tmp_path, artifacts, run_id=RUN_ID_B)
    manifest = _validate(tmp_path, artifacts, expected_run_id=RUN_ID_B)

    assert manifest["run_id"] == RUN_ID_B
    assert manifest_path.read_bytes() != old_manifest_bytes


def test_rerun_cannot_reuse_existing_immutable_run_id(tmp_path: Path) -> None:
    artifacts = _write_artifacts(tmp_path)
    manifest_path = _publish(tmp_path, artifacts, run_id=RUN_ID_A)
    original = manifest_path.read_bytes()

    with pytest.raises(RunGenerationContractError, match="reuse immutable run_id"):
        _publish(tmp_path, artifacts, run_id=RUN_ID_A)

    assert manifest_path.read_bytes() == original


def test_failed_manifest_replace_preserves_previous_generation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifacts = _write_artifacts(tmp_path, marker="old")
    manifest_path = _publish(tmp_path, artifacts, run_id=RUN_ID_A)
    previous = manifest_path.read_bytes()
    artifacts["metrics_json"].write_text('{"marker":"new"}', encoding="utf-8")

    def fail_replace(source: str | Path, destination: str | Path) -> None:
        del source, destination
        raise OSError("synthetic replace failure")

    monkeypatch.setattr(contract_module.os, "replace", fail_replace)
    with pytest.raises(RunGenerationContractError, match="synthetic replace failure"):
        _publish(tmp_path, artifacts, run_id=RUN_ID_B)

    assert manifest_path.read_bytes() == previous
    assert not list(tmp_path.glob(".run_manifest.json.*.tmp"))


def test_validator_rejects_missing_and_same_size_modified_artifacts(
    tmp_path: Path,
) -> None:
    artifacts = _write_artifacts(tmp_path)
    _publish(tmp_path, artifacts)
    original = artifacts["model_bundle"].read_bytes()
    artifacts["model_bundle"].write_bytes(b"x" * len(original))

    with pytest.raises(RunGenerationContractError, match="full SHA-256"):
        _validate(tmp_path, artifacts)

    artifacts["model_bundle"].unlink()
    with pytest.raises(FileNotFoundError, match="model_bundle"):
        _validate(tmp_path, artifacts)


def test_validator_rejects_manifest_copied_across_mixed_artifact_sets(
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first_artifacts = _write_artifacts(first_root, marker="first")
    second_artifacts = _write_artifacts(second_root, marker="second")
    first_manifest = _publish(first_root, first_artifacts)
    run_manifest_path(second_root).write_bytes(first_manifest.read_bytes())

    with pytest.raises(RunGenerationContractError, match="mixed"):
        _validate(second_root, second_artifacts)


def test_validator_rejects_bound_path_that_differs_from_expected_path(
    tmp_path: Path,
) -> None:
    artifacts = _write_artifacts(tmp_path)
    manifest_path = _publish(tmp_path, artifacts)
    alternate = tmp_path / "other" / "lightgbm_model.joblib"
    alternate.parent.mkdir()
    alternate.write_bytes(artifacts["model_bundle"].read_bytes())
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["model_bundle"]["path"] = (
        "other/lightgbm_model.joblib"
    )
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(RunGenerationContractError, match="path mismatch"):
        _validate(tmp_path, artifacts)


def test_validator_requires_the_expected_additional_role_set(tmp_path: Path) -> None:
    artifacts = _write_artifacts(tmp_path)
    _publish(tmp_path, artifacts)

    with pytest.raises(RunGenerationContractError, match="artifact roles"):
        validate_run_generation(
            tmp_path,
            expected_context=_context(),
            model_bundle=artifacts["model_bundle"],
            test_predictions=artifacts["test_predictions"],
            metrics_json=artifacts["metrics_json"],
            metrics_csv=artifacts["metrics_csv"],
        )


@pytest.mark.parametrize(
    ("path", "replacement", "message"),
    [
        (("family",), "logistic_regression", r"context\.family"),
        (("profile",), "smard", r"context\.profile"),
        (("target",), "unplanned_outage_48h", r"context\.target"),
        (("split",), "resource_eic", r"context\.split"),
        (("information_set",), "known_futures", r"context\.information_set"),
        (("run_variant",), "optuna", r"context\.run_variant"),
        (
            ("input_batch", "batch_id"),
            "another-batch",
            r"input_batch\.batch_id",
        ),
    ],
)
def test_validator_rejects_each_expected_context_mismatch(
    tmp_path: Path,
    path: tuple[str, ...],
    replacement: str,
    message: str,
) -> None:
    artifacts = _write_artifacts(tmp_path)
    _publish(tmp_path, artifacts)
    expected = deepcopy(_context().as_manifest_value())
    value: dict[str, object] = expected
    for component in path[:-1]:
        nested = value[component]
        assert isinstance(nested, dict)
        value = nested
    value[path[-1]] = replacement

    with pytest.raises(RunGenerationContractError, match=message):
        _validate(tmp_path, artifacts, expected_context=expected)


def test_validator_treats_manifest_sha256_as_provenance(tmp_path: Path) -> None:
    artifacts = _write_artifacts(tmp_path)
    _publish(tmp_path, artifacts)
    expected = deepcopy(_context().as_manifest_value())
    input_batch = expected["input_batch"]
    assert isinstance(input_batch, dict)
    input_batch["manifest_sha256"] = "f" * 64

    manifest = _validate(tmp_path, artifacts, expected_context=expected)

    assert manifest["context"] == _context().as_manifest_value()


def test_validator_rejects_missing_marker_and_wrong_expected_run_id(
    tmp_path: Path,
) -> None:
    artifacts = _write_artifacts(tmp_path)
    with pytest.raises(FileNotFoundError, match="commit marker"):
        _validate(tmp_path, artifacts)

    _publish(tmp_path, artifacts, run_id=RUN_ID_A)
    with pytest.raises(RunGenerationContractError, match="run_id mismatch"):
        _validate(tmp_path, artifacts, expected_run_id=RUN_ID_B)


def test_input_batch_context_is_explicit_for_standalone_parquet(
    tmp_path: Path,
) -> None:
    input_parquet = tmp_path / "fixture.parquet"
    input_parquet.write_bytes(b"standalone parquet fixture")
    custom = InputBatchContext(
        batch_id="fixture-v1",
        manifest_sha256=sha256(input_parquet.read_bytes()).hexdigest(),
    )

    assert input_batch_context(input_parquet) is None
    assert input_batch_context(
        input_parquet,
        standalone_context=custom,
    ) == custom


def test_input_batch_context_validates_selected_official_profile_and_digest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from model.data_io import parquet_contract

    input_parquet = tmp_path / "known_at_t.parquet"
    input_parquet.write_bytes(b"official parquet")
    manifest_path = tmp_path / "manifest.json"
    manifest_bytes = b'{"batch_id":"batch-42"}\n'
    manifest_path.write_bytes(manifest_bytes)
    calls: list[tuple[Path, str, str, Path]] = []

    def validate_profile(
        input_path: Path,
        *,
        information_set: str,
        model_type: str,
        manifest_path: Path,
    ) -> dict[str, object]:
        calls.append((input_path, information_set, model_type, manifest_path))
        return {}

    monkeypatch.setattr(
        parquet_contract,
        "validate_parquet_file_for_profile",
        validate_profile,
    )
    monkeypatch.setattr(
        parquet_contract,
        "load_model_data_manifest",
        lambda path: {"batch_id": "batch-42"},
    )

    value = input_batch_context(
        input_parquet,
        information_set="known_at_t",
        model_type="baseline",
    )

    assert value == InputBatchContext(
        batch_id="batch-42",
        manifest_sha256=sha256(manifest_bytes).hexdigest(),
    )
    assert calls == [
        (input_parquet, "known_at_t", "baseline", manifest_path)
    ]


def test_input_batch_context_rejects_manifest_digest_race(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from model.data_io import parquet_contract

    input_parquet = tmp_path / "known_at_t.parquet"
    input_parquet.write_bytes(b"official parquet")
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_bytes(b"old manifest")
    monkeypatch.setattr(
        parquet_contract,
        "validate_parquet_file_against_manifest",
        lambda *_args: {},
    )
    monkeypatch.setattr(
        parquet_contract,
        "load_model_data_manifest",
        lambda _path: {"batch_id": "batch-42"},
    )
    original_signature = contract_module._stable_file_signature
    call_count = 0

    def mutate_after_first_hash(path: Path) -> dict[str, int | str]:
        nonlocal call_count
        signature = original_signature(path)
        call_count += 1
        if call_count == 1:
            manifest_path.write_bytes(b"new manifest")
        return signature

    monkeypatch.setattr(
        contract_module,
        "_stable_file_signature",
        mutate_after_first_hash,
    )

    with pytest.raises(RunGenerationContractError, match="changed while"):
        input_batch_context(input_parquet)
