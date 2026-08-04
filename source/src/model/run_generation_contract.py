"""Atomic commit contract for one immutable model-run generation.

The manifest is a commit marker. Trainers write and close all selected artifacts
first, then atomically replace ``run_manifest.json`` with a new generation.
Consumers must validate the marker, its expected run context, expected artifact
paths, and every full-file SHA-256 before using a run for resume or evaluation.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
from typing import TypeAlias
from uuid import uuid4

from model.artifact_contract import (
    _sync_file,
    _sync_parent_directory,
    _temporary_sibling,
)
from model.output_paths import path_slug


RUN_GENERATION_MANIFEST_VERSION = 2
RUN_GENERATION_MANIFEST_FILENAME = "run_manifest.json"
RUN_GENERATION_HASH_ALGORITHM = "sha256"
RUN_GENERATION_CONTEXT_FIELDS = (
    "family",
    "profile",
    "target",
    "split",
    "information_set",
    "run_variant",
    "input_batch",
)
INPUT_BATCH_CONTEXT_FIELDS = ("batch_id", "manifest_sha256")
INPUT_BATCH_IDENTITY_FIELDS = ("batch_id",)
CORE_ARTIFACT_ROLES = (
    "model_bundle",
    "test_predictions",
    "metrics_json",
    "metrics_csv",
)
_CORE_ARTIFACT_FILENAMES = {
    "test_predictions": "test_predictions.parquet",
    "metrics_json": "metrics.json",
    "metrics_csv": "metrics.csv",
}
_MANIFEST_FIELDS = {
    "manifest_version",
    "run_id",
    "created_at_utc",
    "hash_algorithm",
    "context",
    "artifacts",
}
_ARTIFACT_FIELDS = {"path", "size_bytes", "sha256"}
_RUN_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
_ARTIFACT_ROLE_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
_HASH_CHUNK_BYTES = 1024 * 1024

ContextValue: TypeAlias = "RunGenerationContext | Mapping[str, object]"


class RunGenerationContractError(RuntimeError):
    """Raised when a published run generation violates its contract."""


@dataclass(frozen=True)
class InputBatchContext:
    """Model-data batch identity and manifest provenance used by one run."""

    batch_id: str
    manifest_sha256: str

    def as_manifest_value(self) -> dict[str, str]:
        """Return the nested JSON value stored in a run manifest."""

        value: dict[str, object] = {
            "batch_id": self.batch_id,
            "manifest_sha256": self.manifest_sha256,
        }
        normalized = _normalize_input_batch(value, error_type=ValueError)
        return {
            "batch_id": normalized["batch_id"],
            "manifest_sha256": normalized["manifest_sha256"],
        }


@dataclass(frozen=True)
class RunGenerationContext:
    """Expected model identity and immutable input-batch reference."""

    family: str
    profile: str
    target: str
    split: str
    information_set: str
    run_variant: str
    input_batch: InputBatchContext | None

    def as_manifest_value(self) -> dict[str, object]:
        """Return the strict JSON context stored in a run manifest."""

        value: dict[str, object] = {
            "family": self.family,
            "profile": self.profile,
            "target": self.target,
            "split": self.split,
            "information_set": self.information_set,
            "run_variant": self.run_variant,
            "input_batch": (
                None
                if self.input_batch is None
                else self.input_batch.as_manifest_value()
            ),
        }
        return _normalize_context(value, error_type=ValueError)


def new_run_id() -> str:
    """Return a new opaque run-generation identifier."""

    return uuid4().hex


def run_manifest_path(run_root: str | Path) -> Path:
    """Return the fixed commit-marker path for a model-run root."""

    return Path(run_root) / RUN_GENERATION_MANIFEST_FILENAME


def sha256_file(path: str | Path) -> str:
    """Return the full-file SHA-256 of one stable regular file."""

    artifact_path = Path(path)
    if not artifact_path.is_file() or artifact_path.is_symlink():
        raise FileNotFoundError(
            f"Cannot hash missing or non-regular file: {artifact_path}."
        )
    return str(_stable_file_signature(artifact_path)["sha256"])


def input_batch_context(
    input_parquet: str | Path,
    *,
    information_set: str | None = None,
    model_type: str | None = None,
    standalone_context: InputBatchContext | Mapping[str, object] | None = None,
) -> InputBatchContext | None:
    """Return the validated adjacent model-data batch identity, if present.

    Official model Parquets are identified by an adjacent ``manifest.json``.
    Their physical file and current manifest are validated with the existing
    model-data contract before the manifest's full SHA-256 is returned. Pass
    both profile dimensions to additionally prove the selected profile mapping.
    A standalone fixture has no official batch identity and therefore returns
    ``standalone_context`` or ``None`` explicitly.
    """

    input_path = Path(input_parquet)
    if not input_path.is_file() or input_path.is_symlink():
        raise FileNotFoundError(
            f"Model input Parquet does not exist or is invalid: {input_path}."
        )
    if (information_set is None) != (model_type is None):
        raise ValueError(
            "information_set and model_type must be supplied together for input "
            "batch context validation."
        )
    manifest_path = input_path.parent / "manifest.json"
    if manifest_path.is_symlink():
        raise RunGenerationContractError(
            f"Official model-data manifest must not be a symbolic link: {manifest_path}."
        )
    if not manifest_path.is_file():
        if standalone_context is None:
            return None
        if isinstance(standalone_context, InputBatchContext):
            normalized = standalone_context.as_manifest_value()
        elif isinstance(standalone_context, Mapping):
            normalized = _normalize_input_batch(
                standalone_context,
                error_type=ValueError,
            )
        else:
            raise TypeError(
                "standalone_context must be InputBatchContext, a mapping, or None."
            )
        return InputBatchContext(**normalized)
    if standalone_context is not None:
        raise ValueError(
            "standalone_context cannot override an adjacent official model-data "
            "manifest."
        )

    from model.data_io.parquet_contract import (
        load_model_data_manifest,
        validate_parquet_file_against_manifest,
        validate_parquet_file_for_profile,
    )

    signature_before = _stable_file_signature(manifest_path)
    if information_set is None:
        validate_parquet_file_against_manifest(input_path, manifest_path)
    else:
        if model_type is None:
            raise RunGenerationContractError(
                "model_type is required when information_set is provided."
            )
        validate_parquet_file_for_profile(
            input_path,
            information_set=information_set,
            model_type=model_type,
            manifest_path=manifest_path,
        )
    manifest = load_model_data_manifest(manifest_path)
    signature_after = _stable_file_signature(manifest_path)
    if signature_before != signature_after:
        raise RunGenerationContractError(
            "Official model-data manifest changed while its input-batch context "
            f"was being established: {manifest_path}."
        )
    batch_id = manifest.get("batch_id")
    if not isinstance(batch_id, str):
        raise RunGenerationContractError(
            f"Validated model-data manifest has no string batch_id: {manifest_path}."
        )
    return InputBatchContext(
        batch_id=batch_id,
        manifest_sha256=str(signature_after["sha256"]),
    )


def publish_run_generation(
    run_root: str | Path,
    *,
    run_id: str,
    context: ContextValue,
    model_bundle: str | Path,
    test_predictions: str | Path,
    metrics_json: str | Path,
    metrics_csv: str | Path,
    additional_artifacts: Mapping[str, str | Path] | None = None,
) -> Path:
    """Hash all selected artifacts and atomically publish a new run generation.

    Every artifact must already exist as a non-empty regular file below
    ``run_root``. The function never rewrites or removes artifacts. It writes the
    fully synced manifest to a temporary sibling and atomically replaces the
    fixed commit marker after all artifacts have been hashed. A parseable prior
    marker cannot be replaced with the same ``run_id``.
    """

    normalized_run_id = _validate_run_id(run_id, error_type=ValueError)
    normalized_context = _context_value(context, error_type=ValueError)
    root = _resolve_run_root(run_root)
    manifest_path = root / RUN_GENERATION_MANIFEST_FILENAME
    if manifest_path.is_symlink():
        raise RunGenerationContractError(
            f"Run-generation manifest must not be a symbolic link: {manifest_path}."
        )
    if manifest_path.is_file():
        try:
            previous_manifest = _read_manifest(manifest_path)
        except RunGenerationContractError:
            previous_manifest = None
        if previous_manifest is not None and previous_manifest.get("run_id") == (
            normalized_run_id
        ):
            raise RunGenerationContractError(
                "Refusing to reuse immutable run_id from the existing commit "
                f"marker: {normalized_run_id}."
            )

    artifacts = _artifact_path_mapping(
        model_bundle=model_bundle,
        test_predictions=test_predictions,
        metrics_json=metrics_json,
        metrics_csv=metrics_csv,
        additional_artifacts=additional_artifacts,
    )
    manifest_artifacts: dict[str, dict[str, int | str]] = {}
    resolved_artifact_paths: set[Path] = set()
    for role, artifact in sorted(artifacts.items()):
        resolved_path, relative_path = _resolve_artifact_path(
            root,
            artifact,
            role=role,
        )
        if resolved_path == manifest_path:
            raise ValueError("run_manifest.json cannot bind itself as an artifact.")
        if resolved_path in resolved_artifact_paths:
            raise ValueError(
                "Each run-generation role must bind a distinct file; duplicate "
                f"artifact path: {resolved_path}."
            )
        resolved_artifact_paths.add(resolved_path)
        _validate_core_artifact_filename(role, relative_path, error_type=ValueError)
        signature = _stable_file_signature(resolved_path)
        if int(signature["size_bytes"]) <= 0:
            raise ValueError(
                f"Run-generation artifact {role!r} is empty: {resolved_path}."
            )
        manifest_artifacts[role] = {
            "path": relative_path,
            "size_bytes": int(signature["size_bytes"]),
            "sha256": str(signature["sha256"]),
        }

    manifest: dict[str, object] = {
        "manifest_version": RUN_GENERATION_MANIFEST_VERSION,
        "run_id": normalized_run_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat().replace(
            "+00:00", "Z"
        ),
        "hash_algorithm": RUN_GENERATION_HASH_ALGORITHM,
        "context": normalized_context,
        "artifacts": manifest_artifacts,
    }
    _validate_manifest_structure(manifest)
    _publish_manifest_atomically(manifest_path, manifest)
    return manifest_path


def validate_run_generation(
    run_root: str | Path,
    *,
    expected_context: ContextValue,
    model_bundle: str | Path,
    test_predictions: str | Path,
    metrics_json: str | Path,
    metrics_csv: str | Path,
    additional_artifacts: Mapping[str, str | Path] | None = None,
    expected_run_id: str | None = None,
) -> dict[str, object]:
    """Validate one committed generation against context and file contents.

    A missing marker or artifact raises ``FileNotFoundError``. Malformed,
    modified, mixed, path-incompatible, or context-incompatible generations
    raise ``RunGenerationContractError``. ``expected_run_id`` is optional for a
    fresh final audit and should be supplied when a launcher persisted the
    identifier before training and is deciding whether to resume.
    """

    root = _resolve_run_root(run_root)
    manifest_path = root / RUN_GENERATION_MANIFEST_FILENAME
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise FileNotFoundError(
            f"Run-generation commit marker is missing or invalid: {manifest_path}."
        )
    manifest = _read_manifest(manifest_path)
    _validate_manifest_structure(manifest)

    actual_context = manifest["context"]
    if not isinstance(actual_context, Mapping):
        raise RunGenerationContractError("Run manifest context must be an object.")
    normalized_expected = _context_value(expected_context, error_type=ValueError)
    _validate_expected_context(actual_context, normalized_expected)

    actual_run_id = manifest["run_id"]
    if expected_run_id is not None:
        normalized_expected_run_id = _validate_run_id(
            expected_run_id,
            error_type=ValueError,
        )
        if actual_run_id != normalized_expected_run_id:
            raise RunGenerationContractError(
                "Run-generation run_id mismatch: expected "
                f"{normalized_expected_run_id!r}, found {actual_run_id!r}."
            )

    expected_artifacts = _artifact_path_mapping(
        model_bundle=model_bundle,
        test_predictions=test_predictions,
        metrics_json=metrics_json,
        metrics_csv=metrics_csv,
        additional_artifacts=additional_artifacts,
    )
    expected_relative_paths: dict[str, str] = {}
    expected_resolved_paths: set[Path] = set()
    for role, expected_path in sorted(expected_artifacts.items()):
        resolved_path, relative_path = _resolve_artifact_path(
            root,
            expected_path,
            role=role,
        )
        if resolved_path in expected_resolved_paths:
            raise ValueError(
                "Each expected run-generation role must identify a distinct file; "
                f"duplicate path: {resolved_path}."
            )
        expected_resolved_paths.add(resolved_path)
        _validate_core_artifact_filename(role, relative_path, error_type=ValueError)
        expected_relative_paths[role] = relative_path

    artifacts = manifest["artifacts"]
    if not isinstance(artifacts, Mapping):
        raise RunGenerationContractError("Run manifest artifacts must be an object.")
    if set(artifacts) != set(expected_relative_paths):
        missing = sorted(set(expected_relative_paths).difference(artifacts))
        unexpected = sorted(set(artifacts).difference(expected_relative_paths))
        raise RunGenerationContractError(
            "Run-generation artifact roles do not match the expected set: "
            f"missing={missing}, unexpected={unexpected}."
        )
    resolved_artifact_paths: set[Path] = set()
    for role, entry_value in sorted(artifacts.items()):
        if not isinstance(role, str) or not isinstance(entry_value, Mapping):
            raise RunGenerationContractError(
                "Run manifest artifact entries must map string roles to objects."
            )
        relative_path = entry_value["path"]
        if not isinstance(relative_path, str):
            raise RunGenerationContractError(
                f"Artifact {role!r} path must be a string."
            )
        expected_relative_path = expected_relative_paths[role]
        if relative_path != expected_relative_path:
            raise RunGenerationContractError(
                f"Run-generation artifact {role!r} path mismatch: expected "
                f"{expected_relative_path!r}, found {relative_path!r}."
            )
        artifact_path = _manifest_artifact_path(root, relative_path, role=role)
        if artifact_path in resolved_artifact_paths:
            raise RunGenerationContractError(
                "Run manifest binds one artifact path to multiple roles: "
                f"{artifact_path}."
            )
        resolved_artifact_paths.add(artifact_path)
        if not artifact_path.is_file() or artifact_path.is_symlink():
            raise FileNotFoundError(
                f"Run-generation artifact {role!r} is missing or invalid: "
                f"{artifact_path}."
            )
        actual_signature = _stable_file_signature(artifact_path)
        expected_size = entry_value["size_bytes"]
        expected_digest = entry_value["sha256"]
        if actual_signature["size_bytes"] != expected_size:
            raise RunGenerationContractError(
                f"Run-generation artifact {role!r} has size "
                f"{actual_signature['size_bytes']}, expected {expected_size}; the "
                "generation is incomplete, modified, or mixed."
            )
        if actual_signature["sha256"] != expected_digest:
            raise RunGenerationContractError(
                f"Run-generation artifact {role!r} failed its full SHA-256; the "
                "generation is modified or mixed."
            )
    return manifest


def validate_run_generation_artifact_binding(
    run_root: str | Path,
    *,
    role: str,
    artifact_path: str | Path,
) -> dict[str, object]:
    """Validate one artifact's exact full-file binding in a run manifest.

    This deliberately does not declare the complete run usable: callers that
    consume a complete generation must still use :func:`validate_run_generation`.
    It exists for retained readers that must prove the immutable serialized
    evidence they are about to normalize in memory before interpreting it.
    """

    root = _resolve_run_root(run_root)
    manifest_path = root / RUN_GENERATION_MANIFEST_FILENAME
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise FileNotFoundError(
            f"Run-generation commit marker is missing or invalid: {manifest_path}."
        )
    manifest = _read_manifest(manifest_path)
    _validate_manifest_structure(manifest)

    resolved_path, relative_path = _resolve_artifact_path(
        root,
        artifact_path,
        role=role,
    )
    artifacts = manifest["artifacts"]
    if not isinstance(artifacts, Mapping):
        raise RunGenerationContractError("Run manifest artifacts must be an object.")
    entry = artifacts.get(role)
    if not isinstance(entry, Mapping):
        raise RunGenerationContractError(
            f"Run manifest has no artifact binding for role {role!r}."
        )
    if entry.get("path") != relative_path:
        raise RunGenerationContractError(
            f"Run-generation artifact {role!r} path mismatch: expected "
            f"{relative_path!r}, found {entry.get('path')!r}."
        )
    actual_signature = _stable_file_signature(resolved_path)
    if entry.get("size_bytes") != actual_signature["size_bytes"]:
        raise RunGenerationContractError(
            f"Run-generation artifact {role!r} has size "
            f"{actual_signature['size_bytes']}, expected {entry.get('size_bytes')}; "
            "the generation is incomplete, modified, or mixed."
        )
    if entry.get("sha256") != actual_signature["sha256"]:
        raise RunGenerationContractError(
            f"Run-generation artifact {role!r} failed its full SHA-256; the "
            "generation is modified or mixed."
        )
    return manifest


def _artifact_path_mapping(
    *,
    model_bundle: str | Path,
    test_predictions: str | Path,
    metrics_json: str | Path,
    metrics_csv: str | Path,
    additional_artifacts: Mapping[str, str | Path] | None,
) -> dict[str, str | Path]:
    artifacts: dict[str, str | Path] = {
        "model_bundle": model_bundle,
        "test_predictions": test_predictions,
        "metrics_json": metrics_json,
        "metrics_csv": metrics_csv,
    }
    if additional_artifacts is None:
        return artifacts
    for role, path in additional_artifacts.items():
        _validate_artifact_role(role, error_type=ValueError)
        if role in artifacts:
            raise ValueError(
                f"Additional artifact role {role!r} collides with a core role."
            )
        if not isinstance(path, (str, Path)):
            raise TypeError(
                f"Additional artifact {role!r} path must be str or Path."
            )
        artifacts[role] = path
    return artifacts


def _resolve_run_root(run_root: str | Path) -> Path:
    path = Path(run_root)
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise FileNotFoundError(f"Model-run root does not exist: {path}.") from exc
    if not resolved.is_dir():
        raise NotADirectoryError(f"Model-run root is not a directory: {resolved}.")
    return resolved


def _resolve_artifact_path(
    root: Path,
    artifact: str | Path,
    *,
    role: str,
) -> tuple[Path, str]:
    _validate_artifact_role(role, error_type=ValueError)
    artifact_path = Path(artifact)
    candidate = artifact_path if artifact_path.is_absolute() else root / artifact_path
    if candidate.is_symlink():
        raise ValueError(
            f"Run-generation artifact {role!r} must not be a symbolic link: "
            f"{candidate}."
        )
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise FileNotFoundError(
            f"Required run-generation artifact {role!r} does not exist: {candidate}."
        ) from exc
    if not resolved.is_file():
        raise FileNotFoundError(
            f"Required run-generation artifact {role!r} is not a file: {resolved}."
        )
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(
            f"Run-generation artifact {role!r} resolves outside run root "
            f"{root}: {resolved}."
        ) from exc
    return resolved, relative.as_posix()


def _manifest_artifact_path(root: Path, relative_path: str, *, role: str) -> Path:
    pure_path = PurePosixPath(relative_path)
    if (
        not relative_path
        or "\\" in relative_path
        or ":" in relative_path
        or pure_path.is_absolute()
        or relative_path != pure_path.as_posix()
        or any(part in {"", ".", ".."} for part in pure_path.parts)
    ):
        raise RunGenerationContractError(
            f"Artifact {role!r} has non-canonical relative path {relative_path!r}."
        )
    candidate = root.joinpath(*pure_path.parts)
    if candidate.is_symlink():
        raise RunGenerationContractError(
            f"Run-generation artifact {role!r} must not be a symbolic link: "
            f"{candidate}."
        )
    resolved = candidate.resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise RunGenerationContractError(
            f"Artifact {role!r} escapes the run root: {relative_path!r}."
        ) from exc
    return resolved


def _stable_file_signature(path: Path) -> dict[str, int | str]:
    digest = sha256()
    try:
        with path.open("rb") as file:
            initial = os.fstat(file.fileno())
            while chunk := file.read(_HASH_CHUNK_BYTES):
                digest.update(chunk)
            final = os.fstat(file.fileno())
        current = path.stat()
    except OSError as exc:
        raise RunGenerationContractError(
            f"Could not hash stable run-generation artifact {path}: {exc}"
        ) from exc
    initial_identity = _stat_identity(initial)
    if initial_identity != _stat_identity(final) or initial_identity != _stat_identity(
        current
    ):
        raise RunGenerationContractError(
            f"Run-generation artifact changed while it was being hashed: {path}."
        )
    return {
        "size_bytes": int(current.st_size),
        "sha256": digest.hexdigest(),
    }


def _stat_identity(stat: os.stat_result) -> tuple[int, int, int, int]:
    return (
        int(stat.st_dev),
        int(stat.st_ino),
        int(stat.st_size),
        int(stat.st_mtime_ns),
    )


def _publish_manifest_atomically(
    manifest_path: Path,
    manifest: Mapping[str, object],
) -> None:
    payload = (
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    temporary_path = _temporary_sibling(manifest_path)
    try:
        with temporary_path.open("xb") as file:
            file.write(payload)
            file.flush()
        _sync_file(temporary_path)
        try:
            os.replace(temporary_path, manifest_path)
        except OSError as exc:
            raise RunGenerationContractError(
                f"Could not atomically replace run manifest {manifest_path}: {exc}"
            ) from exc
        _sync_parent_directory(manifest_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _read_manifest(path: Path) -> dict[str, object]:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_object_without_duplicate_keys,
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise RunGenerationContractError(
            f"Cannot read run-generation manifest {path}: {exc}"
        ) from exc
    if not isinstance(value, dict):
        raise RunGenerationContractError("Run-generation manifest must be an object.")
    return value


def _object_without_duplicate_keys(
    pairs: list[tuple[str, object]],
) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise RunGenerationContractError(
                f"Run-generation manifest contains duplicate JSON key {key!r}."
            )
        value[key] = item
    return value


def _validate_manifest_structure(manifest: Mapping[str, object]) -> None:
    _require_exact_keys(
        manifest,
        _MANIFEST_FIELDS,
        label="run manifest",
        error_type=RunGenerationContractError,
    )
    if manifest["manifest_version"] != RUN_GENERATION_MANIFEST_VERSION:
        raise RunGenerationContractError(
            "Unsupported run-generation manifest version: "
            f"{manifest['manifest_version']!r}."
        )
    _validate_run_id(manifest["run_id"], error_type=RunGenerationContractError)
    _validate_created_at(manifest["created_at_utc"])
    if manifest["hash_algorithm"] != RUN_GENERATION_HASH_ALGORITHM:
        raise RunGenerationContractError(
            "Run-generation manifest must use full-file SHA-256 signatures."
        )
    context = manifest["context"]
    if not isinstance(context, Mapping):
        raise RunGenerationContractError("Run manifest context must be an object.")
    _normalize_context(context, error_type=RunGenerationContractError)

    artifacts = manifest["artifacts"]
    if not isinstance(artifacts, Mapping):
        raise RunGenerationContractError("Run manifest artifacts must be an object.")
    missing_roles = sorted(set(CORE_ARTIFACT_ROLES).difference(artifacts))
    if missing_roles:
        raise RunGenerationContractError(
            "Run manifest is missing core artifact roles: " + ", ".join(missing_roles)
        )
    seen_paths: set[str] = set()
    for role, entry in artifacts.items():
        _validate_artifact_role(role, error_type=RunGenerationContractError)
        if not isinstance(entry, Mapping):
            raise RunGenerationContractError(
                f"Run manifest artifact {role!r} must be an object."
            )
        _require_exact_keys(
            entry,
            _ARTIFACT_FIELDS,
            label=f"artifact {role!r}",
            error_type=RunGenerationContractError,
        )
        path = entry["path"]
        if not isinstance(path, str):
            raise RunGenerationContractError(
                f"Artifact {role!r} path must be a string."
            )
        pure_path = PurePosixPath(path)
        if (
            not path
            or "\\" in path
            or ":" in path
            or pure_path.is_absolute()
            or path != pure_path.as_posix()
            or any(part in {"", ".", ".."} for part in pure_path.parts)
        ):
            raise RunGenerationContractError(
                f"Artifact {role!r} has non-canonical relative path {path!r}."
            )
        if path == RUN_GENERATION_MANIFEST_FILENAME:
            raise RunGenerationContractError(
                "run_manifest.json cannot bind itself as an artifact."
            )
        if path in seen_paths:
            raise RunGenerationContractError(
                f"Run manifest binds artifact path {path!r} more than once."
            )
        seen_paths.add(path)
        _validate_core_artifact_filename(
            role,
            path,
            error_type=RunGenerationContractError,
        )
        size = entry["size_bytes"]
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise RunGenerationContractError(
                f"Artifact {role!r} size_bytes must be a positive integer."
            )
        digest = entry["sha256"]
        if not isinstance(digest, str) or _SHA256_PATTERN.fullmatch(digest) is None:
            raise RunGenerationContractError(
                f"Artifact {role!r} has invalid SHA-256 value {digest!r}."
            )


def _context_value(
    context: ContextValue,
    *,
    error_type: type[Exception],
) -> dict[str, object]:
    if isinstance(context, RunGenerationContext):
        return context.as_manifest_value()
    if not isinstance(context, Mapping):
        raise TypeError("Run-generation context must be a context object or mapping.")
    return _normalize_context(context, error_type=error_type)


def _normalize_context(
    context: Mapping[str, object],
    *,
    error_type: type[Exception],
) -> dict[str, object]:
    _require_exact_keys(
        context,
        set(RUN_GENERATION_CONTEXT_FIELDS),
        label="run context",
        error_type=error_type,
    )
    normalized: dict[str, object] = {}
    for field in RUN_GENERATION_CONTEXT_FIELDS[:-1]:
        normalized[field] = _require_nonblank_string(
            context[field],
            label=f"context.{field}",
            error_type=error_type,
        )
    if path_slug(str(normalized["run_variant"])) != normalized["run_variant"]:
        raise error_type(
            "context.run_variant must be a normalized filesystem slug."
        )
    input_batch = context["input_batch"]
    if input_batch is None:
        normalized["input_batch"] = None
    elif isinstance(input_batch, Mapping):
        normalized["input_batch"] = _normalize_input_batch(
            input_batch,
            error_type=error_type,
        )
    else:
        raise error_type("context.input_batch must be an object or null.")
    return normalized


def _normalize_input_batch(
    input_batch: Mapping[str, object],
    *,
    error_type: type[Exception],
) -> dict[str, str]:
    _require_exact_keys(
        input_batch,
        set(INPUT_BATCH_CONTEXT_FIELDS),
        label="context.input_batch",
        error_type=error_type,
    )
    batch_id = _require_nonblank_string(
        input_batch["batch_id"],
        label="context.input_batch.batch_id",
        error_type=error_type,
    )
    manifest_digest = input_batch["manifest_sha256"]
    if (
        not isinstance(manifest_digest, str)
        or _SHA256_PATTERN.fullmatch(manifest_digest) is None
    ):
        raise error_type(
            "context.input_batch.manifest_sha256 must be 64 lowercase hex "
            "characters."
        )
    return {
        "batch_id": batch_id,
        "manifest_sha256": manifest_digest,
    }


def _validate_expected_context(
    actual: Mapping[str, object],
    expected: Mapping[str, object],
) -> None:
    for field in RUN_GENERATION_CONTEXT_FIELDS[:-1]:
        if actual[field] != expected[field]:
            raise RunGenerationContractError(
                f"Run-generation context.{field} mismatch: expected "
                f"{expected[field]!r}, found {actual[field]!r}."
            )
    actual_batch = actual["input_batch"]
    expected_batch = expected["input_batch"]
    if actual_batch is None or expected_batch is None:
        if actual_batch != expected_batch:
            raise RunGenerationContractError(
                "Run-generation context.input_batch mismatch: expected "
                f"{expected_batch!r}, found {actual_batch!r}."
            )
        return
    if not isinstance(actual_batch, Mapping) or not isinstance(expected_batch, Mapping):
        raise RunGenerationContractError("Run-generation input_batch is invalid.")
    for field in INPUT_BATCH_IDENTITY_FIELDS:
        if actual_batch[field] != expected_batch[field]:
            raise RunGenerationContractError(
                f"Run-generation context.input_batch.{field} mismatch: expected "
                f"{expected_batch[field]!r}, found {actual_batch[field]!r}."
            )


def _validate_core_artifact_filename(
    role: str,
    relative_path: str,
    *,
    error_type: type[Exception],
) -> None:
    filename = PurePosixPath(relative_path).name
    expected_filename = _CORE_ARTIFACT_FILENAMES.get(role)
    if expected_filename is not None and filename != expected_filename:
        raise error_type(
            f"Core artifact {role!r} must be named {expected_filename!r}, found "
            f"{filename!r}."
        )
    if role == "model_bundle" and PurePosixPath(filename).suffix != ".joblib":
        raise error_type(
            "Core artifact 'model_bundle' must use the .joblib filename suffix."
        )


def _validate_artifact_role(
    role: object,
    *,
    error_type: type[Exception],
) -> str:
    if not isinstance(role, str) or _ARTIFACT_ROLE_PATTERN.fullmatch(role) is None:
        raise error_type(
            "Artifact roles must start with a lowercase letter and contain only "
            f"lowercase letters, digits, or underscores: {role!r}."
        )
    return role


def _validate_run_id(value: object, *, error_type: type[Exception]) -> str:
    if not isinstance(value, str) or _RUN_ID_PATTERN.fullmatch(value) is None:
        raise error_type("run_id must be exactly 32 lowercase hexadecimal characters.")
    return value


def _validate_created_at(value: object) -> None:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise RunGenerationContractError(
            "created_at_utc must be an ISO-8601 UTC timestamp ending in 'Z'."
        )
    try:
        parsed = datetime.fromisoformat(value.removesuffix("Z") + "+00:00")
    except ValueError as exc:
        raise RunGenerationContractError(
            f"created_at_utc is not a valid timestamp: {value!r}."
        ) from exc
    if parsed.tzinfo != timezone.utc:
        raise RunGenerationContractError("created_at_utc must use UTC.")


def _require_nonblank_string(
    value: object,
    *,
    label: str,
    error_type: type[Exception],
) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise error_type(f"{label} must be a non-blank string without edge whitespace.")
    return value


def _require_exact_keys(
    value: Mapping[object, object],
    expected: set[str],
    *,
    label: str,
    error_type: type[Exception],
) -> None:
    actual = set(value)
    if actual == expected:
        return
    missing = sorted(expected.difference(actual), key=str)
    unexpected = sorted(actual.difference(expected), key=str)
    details: list[str] = []
    if missing:
        details.append("missing=" + repr(missing))
    if unexpected:
        details.append("unexpected=" + repr(unexpected))
    raise error_type(f"{label} has invalid fields ({'; '.join(details)}).")
