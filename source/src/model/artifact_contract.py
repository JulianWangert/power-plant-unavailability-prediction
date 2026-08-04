"""Versioned data contracts and runtime provenance for model artifacts."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, fields, is_dataclass
from hashlib import blake2b, sha256
from importlib.metadata import PackageNotFoundError, version
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import platform
import re
from typing import Mapping, Protocol, TypeGuard
from uuid import uuid4

import joblib


MODEL_BUNDLE_CONTRACT_VERSION = 1
MODEL_DATA_CONTRACT_VERSION = 5
TRAINING_CACHE_CONTRACT_VERSION = 7
CURRENT_MODEL_VERSIONS = {
    "analytics_lightgbm": 6,
    "analytics_logistic_regression": 11,
    "analytics_naive_current_state": 4,
}
_READABLE_MODEL_VERSIONS = {
    "analytics_lightgbm": frozenset({5, 6}),
    "analytics_logistic_regression": frozenset({10, 11}),
    "analytics_naive_current_state": frozenset({4}),
}
_LEGACY_NUMERIC_FILL_VALUE_MODEL_VERSIONS = frozenset(
    {
        ("analytics_lightgbm", 5),
        ("analytics_logistic_regression", 10),
    }
)
_CURRENT_NUMERIC_FILL_VALUES_FIELD = "numeric_fill_values"
_LEGACY_NUMERIC_FILL_VALUES_FIELD = "medians"
CURRENT_LOGISTIC_IMPUTATION_STRATEGY = "mean"
LIGHTGBM_BOOSTER_CONTRACT_VERSION = 2
FILE_HASH_CHUNK_BYTES = 1024 * 1024
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
_RETAINED_MODEL_DATA_CONTRACT_VERSION = 4
_RETAINED_LIGHTGBM_BOOSTER_CONTRACT_VERSION = 1
_RETAINED_SIGNATURE_SAMPLE_BYTES = 64 * 1024
_RETAINED_SIGNATURE_FIELDS = frozenset(
    {"path", "size_bytes", "mtime_ns", "edge_blake2b"}
)
_RETAINED_DATA_CONTRACT_FIELDS = frozenset(
    {
        "version",
        "input_signature",
        "target_column",
        "split_plan",
        "source_limit",
        "train_limit",
        "training_sampling_strategy",
        "preprocessor_signature",
    }
)
_RETAINED_BOOSTER_CONTRACT_FIELDS = frozenset(
    {"version", "generation", "signature"}
)
_BLAKE2B_20_PATTERN = re.compile(r"[0-9a-f]{40}\Z")
_GENERATION_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
RUNTIME_PACKAGES = (
    "joblib",
    "lightgbm",
    "numpy",
    "pandas",
    "pyarrow",
    "scikit-learn",
)
LEARNED_MODEL_FAMILIES = frozenset(
    {"analytics_lightgbm", "analytics_logistic_regression"}
)
PERSISTENCE_MODEL_FAMILY = "analytics_naive_current_state"
FULL_RUN_LIMIT_FIELDS = (
    "source_limit",
    "train_limit",
)


class StaleModelArtifactError(RuntimeError):
    """Raised when a model artifact predates or violates the current contract."""


class NativeBoosterWriter(Protocol):
    """Protocol implemented by native LightGBM booster objects."""

    def save_model(self, filename: str) -> object:
        """Write the native booster to ``filename``."""


def _temporary_sibling(path: Path) -> Path:
    return path.with_name(f".{path.name}.{uuid4().hex}.tmp")


def _sync_file(path: Path) -> None:
    with path.open("rb+") as file:
        os.fsync(file.fileno())


def _sync_parent_directory(path: Path) -> None:
    if os.name == "nt":
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    try:
        directory_fd = os.open(path.parent, flags)
    except OSError:
        return
    try:
        os.fsync(directory_fd)
    except OSError:
        pass
    finally:
        os.close(directory_fd)


def atomic_joblib_dump(
    value: object,
    destination: str | Path,
    *,
    compress: int = 3,
) -> Path:
    """Serialize one Joblib artifact and atomically replace its destination."""

    destination_path = Path(destination)
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = _temporary_sibling(destination_path)
    try:
        joblib.dump(value, temporary_path, compress=compress)
        if not temporary_path.is_file() or temporary_path.stat().st_size <= 0:
            raise RuntimeError(
                f"Temporary Joblib artifact was not written completely: {temporary_path}"
            )
        _sync_file(temporary_path)
        os.replace(temporary_path, destination_path)
        _sync_parent_directory(destination_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return destination_path


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def contract_digest(value: object) -> str:
    """Return a deterministic digest for a JSON-compatible contract value."""

    return blake2b(_canonical_json(value).encode("utf-8"), digest_size=20).hexdigest()


def input_file_signature(input_path: str | Path) -> str:
    """Return the complete SHA-256 content hash of a file."""

    path = Path(input_path)
    if not path.is_file():
        raise FileNotFoundError(
            f"Model input or cache file does not exist: {path.resolve()}"
        )
    digest = sha256()
    with path.open("rb") as file:
        while chunk := file.read(FILE_HASH_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _is_file_content_signature(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and _SHA256_PATTERN.fullmatch(value) is not None


def _stable_retained_file_hashes(
    input_path: str | Path,
    *,
    label: str,
) -> tuple[int, str, str]:
    """Return the historical edge digest and current SHA-256 in one stable pass."""

    candidate = Path(input_path)
    if candidate.is_symlink() or not candidate.is_file():
        raise StaleModelArtifactError(
            f"{label} is missing or is not an immutable regular file: {candidate}."
        )
    path = candidate.resolve()
    complete_digest = sha256()
    prefix = bytearray()
    suffix = bytearray()
    try:
        with path.open("rb") as file:
            initial = os.fstat(file.fileno())
            while chunk := file.read(FILE_HASH_CHUNK_BYTES):
                complete_digest.update(chunk)
                if len(prefix) < _RETAINED_SIGNATURE_SAMPLE_BYTES:
                    remaining = _RETAINED_SIGNATURE_SAMPLE_BYTES - len(prefix)
                    prefix.extend(chunk[:remaining])
                if len(chunk) >= _RETAINED_SIGNATURE_SAMPLE_BYTES:
                    suffix = bytearray(chunk[-_RETAINED_SIGNATURE_SAMPLE_BYTES :])
                else:
                    suffix.extend(chunk)
                    if len(suffix) > _RETAINED_SIGNATURE_SAMPLE_BYTES:
                        del suffix[:-_RETAINED_SIGNATURE_SAMPLE_BYTES]
            final = os.fstat(file.fileno())
        current = path.stat()
    except OSError as exc:
        raise StaleModelArtifactError(
            f"{label} could not be hashed as stable retained evidence: {exc}"
        ) from exc

    def identity(value: os.stat_result) -> tuple[int, int, int, int]:
        return (
            int(value.st_dev),
            int(value.st_ino),
            int(value.st_size),
            int(value.st_mtime_ns),
        )

    if identity(initial) != identity(final) or identity(initial) != identity(current):
        raise StaleModelArtifactError(
            f"{label} changed while its retained signature was being verified."
        )
    if int(current.st_size) <= 0:
        raise StaleModelArtifactError(f"{label} is empty and cannot be retained.")

    edge_digest = blake2b(digest_size=20)
    edge_digest.update(prefix)
    if int(current.st_size) > _RETAINED_SIGNATURE_SAMPLE_BYTES:
        edge_digest.update(suffix)
    return int(current.st_size), edge_digest.hexdigest(), complete_digest.hexdigest()


def _validate_retained_signature_shape(
    signature: object,
    *,
    label: str,
) -> Mapping[str, object]:
    if not isinstance(signature, Mapping) or set(signature) != (
        _RETAINED_SIGNATURE_FIELDS
    ):
        raise StaleModelArtifactError(
            f"{label} does not use the exact retained v4 file-signature schema."
        )
    stored_path = signature.get("path")
    size_bytes = signature.get("size_bytes")
    mtime_ns = signature.get("mtime_ns")
    edge_digest = signature.get("edge_blake2b")
    if (
        not isinstance(stored_path, str)
        or not stored_path.strip()
        or "\x00" in stored_path
        or type(size_bytes) is not int
        or size_bytes <= 0
        or type(mtime_ns) is not int
        or mtime_ns < 0
        or not isinstance(edge_digest, str)
        or _BLAKE2B_20_PATTERN.fullmatch(edge_digest) is None
    ):
        raise StaleModelArtifactError(
            f"{label} contains an invalid retained v4 file signature."
        )
    return signature


def _validate_retained_manifest_binding(
    artifact_path: Path,
    *,
    role: str,
    run_root: Path,
    label: str,
) -> None:
    try:
        from model.run_generation_contract import (
            RunGenerationContractError,
            validate_run_generation_artifact_binding,
        )

        validate_run_generation_artifact_binding(
            run_root,
            role=role,
            artifact_path=artifact_path,
        )
    except (FileNotFoundError, RunGenerationContractError, ValueError) as exc:
        raise StaleModelArtifactError(
            f"{label} is not bound to an intact current run manifest."
        ) from exc


def _serialized_path_name(value: str) -> str:
    if "\\" in value:
        return PureWindowsPath(value).name
    return PurePosixPath(value).name


def _normalize_retained_lightgbm_booster(
    bundle: Mapping[str, object],
    *,
    artifact_path: Path,
    run_root: Path,
    label: str,
) -> tuple[str, dict[str, object]]:
    booster_contract = bundle.get("native_booster_contract")
    booster_model_file = bundle.get("booster_model_file")
    if (
        not isinstance(booster_contract, Mapping)
        or set(booster_contract) != _RETAINED_BOOSTER_CONTRACT_FIELDS
        or booster_contract.get("version")
        != _RETAINED_LIGHTGBM_BOOSTER_CONTRACT_VERSION
        or not isinstance(booster_model_file, str)
        or not booster_model_file.strip()
    ):
        raise StaleModelArtifactError(
            f"{label} does not use the exact retained LightGBM booster-v1 contract."
        )
    generation = booster_contract.get("generation")
    if (
        not isinstance(generation, str)
        or _GENERATION_PATTERN.fullmatch(generation) is None
    ):
        raise StaleModelArtifactError(
            f"{label} has an invalid retained native-booster generation."
        )
    expected_booster_path = artifact_path.resolve().with_name(
        f"{artifact_path.stem}.{generation}.txt"
    )
    if _serialized_path_name(booster_model_file) != expected_booster_path.name:
        raise StaleModelArtifactError(
            f"{label} points to a different retained native-booster generation."
        )
    signature = _validate_retained_signature_shape(
        booster_contract.get("signature"),
        label=f"{label} native booster",
    )
    _validate_retained_manifest_binding(
        expected_booster_path,
        role="native_booster",
        run_root=run_root,
        label=f"{label} native booster",
    )
    size_bytes, edge_digest, complete_digest = _stable_retained_file_hashes(
        expected_booster_path,
        label=f"{label} native booster",
    )
    if (
        signature.get("size_bytes") != size_bytes
        or signature.get("edge_blake2b") != edge_digest
    ):
        raise StaleModelArtifactError(
            f"{label} native booster does not match its retained v1 signature."
        )
    return str(expected_booster_path), {
        "version": LIGHTGBM_BOOSTER_CONTRACT_VERSION,
        "generation": generation,
        "signature": complete_digest,
    }


def _normalize_retained_model_bundle(
    bundle: Mapping[str, object],
    *,
    artifact_path: Path,
    expected_input_parquet: str | Path,
) -> Mapping[str, object] | None:
    """Normalize the one explicitly retained data-v4 schema in memory only."""

    data_contract = bundle.get("data_contract")
    if not isinstance(data_contract, Mapping) or data_contract.get("version") != (
        _RETAINED_MODEL_DATA_CONTRACT_VERSION
    ):
        return None
    label = str(artifact_path.resolve())
    if set(data_contract) != _RETAINED_DATA_CONTRACT_FIELDS:
        raise StaleModelArtifactError(
            f"{label} does not use the exact retained model-data-v4 schema."
        )
    if artifact_path.parent.name != "model":
        raise StaleModelArtifactError(
            f"{label} is outside the canonical manifest-bound model directory."
        )
    run_root = artifact_path.resolve().parent.parent
    _validate_retained_manifest_binding(
        artifact_path.resolve(),
        role="model_bundle",
        run_root=run_root,
        label=label,
    )
    signature = _validate_retained_signature_shape(
        data_contract.get("input_signature"),
        label=f"{label} input Parquet",
    )
    size_bytes, edge_digest, complete_digest = _stable_retained_file_hashes(
        expected_input_parquet,
        label=f"{label} input Parquet",
    )
    if (
        signature.get("size_bytes") != size_bytes
        or signature.get("edge_blake2b") != edge_digest
    ):
        raise StaleModelArtifactError(
            f"{label} does not match the selected retained input Parquet evidence."
        )

    bundle_contract = bundle.get("bundle_contract")
    model_family = (
        bundle_contract.get("model_family")
        if isinstance(bundle_contract, Mapping)
        else None
    )
    normalized = dict(bundle)
    normalized_data_contract = dict(data_contract)
    normalized_data_contract["version"] = MODEL_DATA_CONTRACT_VERSION
    normalized_data_contract["input_signature"] = complete_digest
    normalized["data_contract"] = normalized_data_contract
    if model_family == "analytics_lightgbm":
        booster_path, booster_contract = _normalize_retained_lightgbm_booster(
            bundle,
            artifact_path=artifact_path,
            run_root=run_root,
            label=label,
        )
        normalized["booster_model_file"] = booster_path
        normalized["native_booster_contract"] = booster_contract
    elif model_family in {
        "analytics_logistic_regression",
        "analytics_naive_current_state",
    }:
        if "booster_model_file" in bundle or "native_booster_contract" in bundle:
            raise StaleModelArtifactError(
                f"{label} mixes a retained non-LightGBM bundle with booster metadata."
            )
    else:
        raise StaleModelArtifactError(
            f"{label} has no explicitly retained model-family reader."
        )
    return normalized


def publish_lightgbm_bundle(
    *,
    booster: NativeBoosterWriter,
    bundle: Mapping[str, object],
    model_path: str | Path,
    compress: int = 3,
) -> Path:
    """Commit a native booster generation before atomically publishing its bundle."""

    destination = Path(model_path)
    bundle_contract = bundle.get("bundle_contract")
    if not isinstance(bundle_contract, Mapping) or bundle_contract.get(
        "model_family"
    ) != "analytics_lightgbm":
        raise ValueError("LightGBM publication requires its current bundle contract.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    generation = uuid4().hex
    booster_path = destination.with_name(f"{destination.stem}.{generation}.txt")
    temporary_booster_path = _temporary_sibling(booster_path)
    bundle_committed = False
    try:
        booster.save_model(str(temporary_booster_path))
        if (
            not temporary_booster_path.is_file()
            or temporary_booster_path.stat().st_size <= 0
        ):
            raise RuntimeError(
                "Native LightGBM booster was not written completely: "
                f"{temporary_booster_path}"
            )
        _sync_file(temporary_booster_path)
        os.replace(temporary_booster_path, booster_path)
        _sync_parent_directory(booster_path)

        booster_signature = input_file_signature(booster_path)
        committed_bundle = dict(bundle)
        committed_bundle["booster_model_file"] = str(booster_path.resolve())
        committed_bundle["native_booster_contract"] = {
            "version": LIGHTGBM_BOOSTER_CONTRACT_VERSION,
            "generation": generation,
            "signature": booster_signature,
        }
        atomic_joblib_dump(committed_bundle, destination, compress=compress)
        bundle_committed = True
    finally:
        temporary_booster_path.unlink(missing_ok=True)
        if not bundle_committed:
            booster_path.unlink(missing_ok=True)
    return booster_path


def _legacy_feature_preprocessor_state(preprocessor: object) -> dict[str, object]:
    raw_state = vars(preprocessor)
    has_current_field = _CURRENT_NUMERIC_FILL_VALUES_FIELD in raw_state
    has_legacy_field = _LEGACY_NUMERIC_FILL_VALUES_FIELD in raw_state
    if has_current_field == has_legacy_field:
        raise ValueError("Ambiguous numeric fill-value preprocessing state.")

    state: dict[str, object] = {}
    for data_field in fields(preprocessor):
        serialized_name = data_field.name
        if data_field.name == _CURRENT_NUMERIC_FILL_VALUES_FIELD:
            serialized_name = _LEGACY_NUMERIC_FILL_VALUES_FIELD
            source_name = (
                _LEGACY_NUMERIC_FILL_VALUES_FIELD
                if has_legacy_field
                else _CURRENT_NUMERIC_FILL_VALUES_FIELD
            )
            value = raw_state[source_name]
        else:
            value = getattr(preprocessor, data_field.name)
        state[serialized_name] = deepcopy(value)
    return state


def _legacy_preprocessor_state(preprocessor: object) -> object:
    from model.data_io.preprocessing import (
        FeaturePreprocessor,
        LogisticFeaturePreprocessor,
    )

    if isinstance(preprocessor, FeaturePreprocessor):
        return _legacy_feature_preprocessor_state(preprocessor)
    if isinstance(preprocessor, LogisticFeaturePreprocessor):
        state = {
            data_field.name: deepcopy(getattr(preprocessor, data_field.name))
            for data_field in fields(preprocessor)
            if data_field.name != "base_preprocessor"
        }
        state["base_preprocessor"] = _legacy_feature_preprocessor_state(
            preprocessor.base_preprocessor
        )
        return state
    if is_dataclass(preprocessor):
        return asdict(preprocessor)
    return {
        key: value
        for key, value in vars(preprocessor).items()
        if not key.startswith("_")
    }


def _preprocessor_state(
    preprocessor: object,
    *,
    legacy_numeric_fill_values_field: bool,
) -> object:
    if legacy_numeric_fill_values_field:
        return _legacy_preprocessor_state(preprocessor)
    if is_dataclass(preprocessor):
        return asdict(preprocessor)
    return {
        key: value
        for key, value in vars(preprocessor).items()
        if not key.startswith("_")
    }


def _preprocessor_signature_from_state(
    preprocessor: object,
    state: object,
) -> dict[str, object]:
    return {
        "type": f"{type(preprocessor).__module__}.{type(preprocessor).__qualname__}",
        "digest": contract_digest(state),
    }


def preprocessor_signature(preprocessor: object) -> dict[str, object]:
    """Return a deterministic signature of current fitted preprocessing state."""

    state = _preprocessor_state(
        preprocessor,
        legacy_numeric_fill_values_field=False,
    )
    return _preprocessor_signature_from_state(preprocessor, state)


def _preprocessor_signature_for_model_version(
    preprocessor: object,
    *,
    model_family: str,
    model_version: int,
) -> dict[str, object]:
    state = _preprocessor_state(
        preprocessor,
        legacy_numeric_fill_values_field=(
            model_family,
            model_version,
        )
        in _LEGACY_NUMERIC_FILL_VALUE_MODEL_VERSIONS,
    )
    return _preprocessor_signature_from_state(preprocessor, state)


def runtime_versions() -> dict[str, str]:
    """Return the Python and modelling-package versions used for an artifact."""

    versions = {"python": platform.python_version()}
    for package_name in RUNTIME_PACKAGES:
        try:
            versions[package_name] = version(package_name)
        except PackageNotFoundError:
            versions[package_name] = "not-installed"
    return versions


def current_model_version(model_family: str) -> int:
    """Return the artifact version written for one model family."""

    try:
        return CURRENT_MODEL_VERSIONS[model_family]
    except KeyError as exc:
        supported = ", ".join(sorted(CURRENT_MODEL_VERSIONS))
        raise ValueError(
            f"Unsupported model family {model_family!r}; expected one of: {supported}."
        ) from exc


def readable_model_versions(model_family: str) -> frozenset[int]:
    """Return the exact artifact versions accepted for one model family."""

    try:
        return _READABLE_MODEL_VERSIONS[model_family]
    except KeyError as exc:
        supported = ", ".join(sorted(_READABLE_MODEL_VERSIONS))
        raise ValueError(
            f"Unsupported model family {model_family!r}; expected one of: {supported}."
        ) from exc


def is_readable_model_version(
    model_family: str,
    model_version: object,
) -> TypeGuard[int]:
    """Return whether an artifact family/version pair has an explicit reader."""

    if type(model_version) is not int:
        return False
    try:
        return model_version in readable_model_versions(model_family)
    except ValueError:
        return False


def _feature_preprocessor_instances(preprocessor: object) -> tuple[object, ...]:
    from model.data_io.preprocessing import (
        FeaturePreprocessor,
        LogisticFeaturePreprocessor,
    )

    if isinstance(preprocessor, FeaturePreprocessor):
        return (preprocessor,)
    if isinstance(preprocessor, LogisticFeaturePreprocessor) and isinstance(
        preprocessor.base_preprocessor,
        FeaturePreprocessor,
    ):
        return (preprocessor.base_preprocessor,)
    return ()


def _validate_preprocessor_state_fields(
    preprocessor: object,
    *,
    model_family: str,
    model_version: int,
    label: str,
) -> None:
    """Validate the exact serialized fill-value field for one model version."""

    feature_preprocessors = _feature_preprocessor_instances(preprocessor)
    if not feature_preprocessors:
        return

    uses_legacy_field = (
        model_family,
        model_version,
    ) in _LEGACY_NUMERIC_FILL_VALUE_MODEL_VERSIONS
    for feature_preprocessor in feature_preprocessors:
        state = vars(feature_preprocessor)
        has_current_field = _CURRENT_NUMERIC_FILL_VALUES_FIELD in state
        has_legacy_field = _LEGACY_NUMERIC_FILL_VALUES_FIELD in state
        if has_current_field == has_legacy_field:
            raise StaleModelArtifactError(
                f"{label} has ambiguous numeric fill-value preprocessing state."
            )
        if not uses_legacy_field and has_legacy_field:
            raise StaleModelArtifactError(
                f"{label} uses the legacy numeric fill-value field with current "
                f"{model_family!r} model version {model_version}."
            )


def _normalize_preprocessor_state_for_runtime(
    preprocessor: object,
    *,
    model_family: str,
    model_version: int,
) -> None:
    if (
        model_family,
        model_version,
    ) not in _LEGACY_NUMERIC_FILL_VALUE_MODEL_VERSIONS:
        return
    for feature_preprocessor in _feature_preprocessor_instances(preprocessor):
        state = vars(feature_preprocessor)
        if _LEGACY_NUMERIC_FILL_VALUES_FIELD in state:
            state[_CURRENT_NUMERIC_FILL_VALUES_FIELD] = state.pop(
                _LEGACY_NUMERIC_FILL_VALUES_FIELD
            )


def build_training_data_contract(
    *,
    input_parquet: str | Path,
    target_column: str,
    split_plan: Mapping[str, object],
    preprocessor: object,
    source_limit: int | None,
    train_limit: int | None,
    training_sampling_strategy: str | None,
) -> dict[str, object]:
    """Build the data contract shared by caches and serialized bundles."""

    return {
        "version": MODEL_DATA_CONTRACT_VERSION,
        "input_signature": input_file_signature(input_parquet),
        "target_column": target_column,
        "split_plan": dict(split_plan),
        "source_limit": source_limit,
        "train_limit": train_limit,
        "training_sampling_strategy": training_sampling_strategy,
        "preprocessor_signature": preprocessor_signature(preprocessor),
    }


def build_bundle_contract(*, model_family: str) -> dict[str, object]:
    """Build the version/runtime contract for one serialized model bundle."""

    contract: dict[str, object] = {
        "version": MODEL_BUNDLE_CONTRACT_VERSION,
        "model_family": model_family,
        "model_version": current_model_version(model_family),
        "runtime_versions": runtime_versions(),
    }
    if model_family == "analytics_logistic_regression":
        contract["preprocessing_contract"] = {
            "numeric_imputation": CURRENT_LOGISTIC_IMPUTATION_STRATEGY,
            "numeric_missing_indicators": "training_missing_columns",
            "statistics_scope": "leakage_free_training_split",
        }
    return contract


def _validate_lightgbm_booster_artifact(
    bundle: Mapping[str, object],
    *,
    artifact_path: str | Path | None,
    label: str,
) -> None:
    booster_contract = bundle.get("native_booster_contract")
    booster_model_file = bundle.get("booster_model_file")
    if not isinstance(booster_contract, Mapping) or not isinstance(
        booster_model_file, str
    ):
        raise StaleModelArtifactError(
            f"{label} has no committed native-booster generation. Retrain the model."
        )
    if booster_contract.get("version") != LIGHTGBM_BOOSTER_CONTRACT_VERSION:
        raise StaleModelArtifactError(
            f"{label} uses an unsupported native-booster contract. Retrain the model."
        )
    generation = booster_contract.get("generation")
    signature = booster_contract.get("signature")
    if (
        not isinstance(generation, str)
        or not generation
        or not _is_file_content_signature(signature)
    ):
        raise StaleModelArtifactError(
            f"{label} has an invalid native-booster generation contract."
        )

    stored_booster_path = Path(booster_model_file)
    booster_path = stored_booster_path
    if not booster_path.is_absolute() and artifact_path is not None:
        booster_path = Path(artifact_path).resolve().parent / booster_path
    booster_path = booster_path.resolve()
    if artifact_path is not None:
        resolved_artifact_path = Path(artifact_path).resolve()
        expected_booster_path = resolved_artifact_path.with_name(
            f"{resolved_artifact_path.stem}.{generation}.txt"
        )
        if booster_path != expected_booster_path:
            if stored_booster_path.name != expected_booster_path.name:
                raise StaleModelArtifactError(
                    f"{label} points outside its committed native-booster generation."
                )
            # A complete run directory may be moved between operating systems or
            # mounted roots. In that case the serialized absolute path is stale,
            # but the immutable generation must still sit next to the bundle and
            # match the committed content hash below.
            booster_path = expected_booster_path
    elif not booster_path.name.endswith(f".{generation}.txt"):
        raise StaleModelArtifactError(
            f"{label} points to a different native-booster generation."
        )

    try:
        current_signature = input_file_signature(booster_path)
    except FileNotFoundError as exc:
        raise StaleModelArtifactError(
            f"{label} native-booster generation is missing: {booster_path}"
        ) from exc
    if signature != current_signature:
        raise StaleModelArtifactError(
            f"{label} native-booster generation does not match its committed signature."
        )


def _validate_expected_model_profile(
    bundle: Mapping[str, object],
    *,
    model_family: str,
    expected_model_profile: str,
    label: str,
) -> None:
    if model_family in LEARNED_MODEL_FAMILIES:
        information_set_metadata = bundle.get("information_set_metadata")
        if not isinstance(information_set_metadata, Mapping):
            raise StaleModelArtifactError(
                f"{label} has no model-profile metadata. Retrain the model."
            )
        model_profile = information_set_metadata.get("model_type")
    elif model_family == PERSISTENCE_MODEL_FAMILY:
        model_profile = bundle.get("cohort_profile")
    else:
        raise StaleModelArtifactError(
            f"{label} uses unsupported model family {model_family!r}."
        )
    if model_profile != expected_model_profile:
        raise StaleModelArtifactError(
            f"{label} belongs to model profile {model_profile!r}, expected "
            f"{expected_model_profile!r}."
        )


def _validate_full_run_contract(
    data_contract: Mapping[str, object],
    *,
    split_plan: Mapping[str, object],
    label: str,
    expected_training_sampling_strategy: str | None,
) -> None:
    for field in FULL_RUN_LIMIT_FIELDS:
        if field not in data_contract or data_contract[field] is not None:
            raise StaleModelArtifactError(
                f"{label} is not a full primary run: data_contract.{field} "
                f"must be present and null, found {data_contract.get(field)!r}."
            )
    sampling_strategy = data_contract.get("training_sampling_strategy")
    if "training_sampling_strategy" not in data_contract or (
        sampling_strategy != expected_training_sampling_strategy
    ):
        expected_label = (
            "null"
            if expected_training_sampling_strategy is None
            else repr(expected_training_sampling_strategy)
        )
        raise StaleModelArtifactError(
            f"{label} is not a full primary run: "
            "data_contract.training_sampling_strategy must be present and "
            f"{expected_label}, found {sampling_strategy!r}."
        )
    if (
        "source_row_limit" not in split_plan
        or split_plan["source_row_limit"] is not None
    ):
        raise StaleModelArtifactError(
            f"{label} is not a full primary run: split_plan.source_row_limit "
            "must be present and null, found "
            f"{split_plan.get('source_row_limit')!r}."
        )


def validate_model_bundle(
    bundle: Mapping[str, object],
    *,
    artifact_path: str | Path | None = None,
    expected_model_family: str | None = None,
    expected_input_parquet: str | Path | None = None,
    expected_target_column: str | None = None,
    expected_split_strategy: str | None = None,
    expected_information_set: str | None = None,
    expected_model_profile: str | None = None,
    require_full_run: bool = False,
    expected_training_sampling_strategy: str | None = None,
    validate_input_signature: bool = True,
) -> None:
    """Accept only a bundle matching the complete current runtime contract."""

    if expected_training_sampling_strategy is not None and not require_full_run:
        raise ValueError(
            "expected_training_sampling_strategy requires require_full_run=True."
        )
    label = str(Path(artifact_path).resolve()) if artifact_path is not None else "model bundle"
    bundle_contract = bundle.get("bundle_contract")
    data_contract = bundle.get("data_contract")
    if not isinstance(bundle_contract, Mapping) or not isinstance(data_contract, Mapping):
        raise StaleModelArtifactError(
            f"{label} has no current bundle/data contract and is stale. Retrain the model."
        )
    if bundle_contract.get("version") != MODEL_BUNDLE_CONTRACT_VERSION:
        raise StaleModelArtifactError(
            f"{label} uses unsupported bundle contract {bundle_contract.get('version')!r}; "
            "retrain the model."
        )
    if data_contract.get("version") != MODEL_DATA_CONTRACT_VERSION:
        raise StaleModelArtifactError(
            f"{label} uses unsupported data contract {data_contract.get('version')!r}; "
            "retrain the model."
        )
    model_family = bundle_contract.get("model_family")
    if not isinstance(model_family, str) or model_family not in CURRENT_MODEL_VERSIONS:
        raise StaleModelArtifactError(
            f"{label} uses unsupported model family {model_family!r}; retrain the model."
        )
    if expected_model_family is not None and model_family != expected_model_family:
        raise StaleModelArtifactError(
            f"{label} is a {model_family!r} artifact, expected "
            f"{expected_model_family!r}."
        )
    model_version = bundle_contract.get("model_version")
    if not is_readable_model_version(model_family, model_version):
        readable_versions = sorted(readable_model_versions(model_family))
        raise StaleModelArtifactError(
            f"{label} uses unsupported {model_family!r} model version "
            f"{model_version!r}; readable versions are {readable_versions}."
        )
    if model_family == "analytics_lightgbm":
        _validate_lightgbm_booster_artifact(
            bundle,
            artifact_path=artifact_path,
            label=label,
        )
    if (
        model_family == "analytics_logistic_regression"
        and bundle_contract.get("preprocessing_contract")
        != {
            "numeric_imputation": CURRENT_LOGISTIC_IMPUTATION_STRATEGY,
            "numeric_missing_indicators": "training_missing_columns",
            "statistics_scope": "leakage_free_training_split",
        }
    ):
        raise StaleModelArtifactError(
            f"{label} does not use the current logistic mean-imputation contract. "
            "Retrain the model."
        )
    split_plan = data_contract.get("split_plan")
    if not isinstance(split_plan, Mapping):
        raise StaleModelArtifactError(f"{label} does not contain a serialized split plan; retrain the model.")
    try:
        from model.data_io.streaming.contracts import deserialize_streaming_split_plan

        deserialize_streaming_split_plan(split_plan)
    except (KeyError, TypeError, ValueError) as exc:
        raise StaleModelArtifactError(
            f"{label} does not contain the current split-plan contract; retrain the model."
        ) from exc
    if expected_target_column is not None and data_contract.get("target_column") != expected_target_column:
        raise StaleModelArtifactError(
            f"{label} targets {data_contract.get('target_column')!r}, expected "
            f"{expected_target_column!r}."
        )
    if expected_split_strategy is not None and (
        split_plan.get("split_strategy") != expected_split_strategy
        or bundle.get("split_strategy") != expected_split_strategy
    ):
        raise StaleModelArtifactError(
            f"{label} does not match split strategy {expected_split_strategy!r}."
        )
    if expected_information_set is not None and bundle.get("information_set") != expected_information_set:
        raise StaleModelArtifactError(
            f"{label} belongs to information set {bundle.get('information_set')!r}, "
            f"expected {expected_information_set!r}."
        )
    if expected_model_profile is not None:
        _validate_expected_model_profile(
            bundle,
            model_family=model_family,
            expected_model_profile=expected_model_profile,
            label=label,
        )
    if require_full_run:
        _validate_full_run_contract(
            data_contract,
            split_plan=split_plan,
            label=label,
            expected_training_sampling_strategy=expected_training_sampling_strategy,
        )
    if "preprocessor_signature" not in data_contract:
        raise StaleModelArtifactError(f"{label} has no preprocessor contract and is stale. Retrain the model.")
    preprocessor = bundle.get("preprocessor")
    expected_preprocessor_signature = data_contract.get("preprocessor_signature")
    if preprocessor is not None:
        _validate_preprocessor_state_fields(
            preprocessor,
            model_family=model_family,
            model_version=model_version,
            label=label,
        )
    if expected_preprocessor_signature is not None:
        if preprocessor is None:
            raise StaleModelArtifactError(
                f"{label} preprocessor state does not match its data contract."
            )
        try:
            actual_preprocessor_signature = (
                _preprocessor_signature_for_model_version(
                    preprocessor,
                    model_family=model_family,
                    model_version=model_version,
                )
            )
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise StaleModelArtifactError(
                f"{label} contains invalid serialized preprocessing state."
            ) from exc
        if expected_preprocessor_signature != actual_preprocessor_signature:
            raise StaleModelArtifactError(f"{label} preprocessor state does not match its data contract.")
    if preprocessor is not None:
        _normalize_preprocessor_state_for_runtime(
            preprocessor,
            model_family=model_family,
            model_version=model_version,
        )
    input_signature = data_contract.get("input_signature")
    if not _is_file_content_signature(input_signature):
        raise StaleModelArtifactError(
            f"{label} has no valid input content hash; retrain the model."
        )
    if validate_input_signature:
        if expected_input_parquet is None:
            raise ValueError(
                "expected_input_parquet is required when validate_input_signature=True."
            )
        try:
            current_signature = input_file_signature(expected_input_parquet)
        except FileNotFoundError as exc:
            raise StaleModelArtifactError(
                f"{label} input Parquet file is unavailable, so the artifact cannot be "
                "verified: "
                f"{expected_input_parquet}"
            ) from exc
        if input_signature != current_signature:
            raise StaleModelArtifactError(
                f"{label} does not match the selected current input Parquet file. "
                "Retrain the model."
            )


def load_current_model_bundle(
    artifact_path: str | Path,
    *,
    expected_model_family: str,
    expected_input_parquet: str | Path,
    expected_target_column: str,
    expected_split_strategy: str,
    expected_information_set: str,
    expected_model_profile: str | None = None,
    require_full_run: bool = False,
    expected_training_sampling_strategy: str | None = None,
) -> Mapping[str, object]:
    """Load one Joblib bundle through its exact current or retained reader."""

    path = Path(artifact_path)
    if path.parent.name == "model":
        _validate_retained_manifest_binding(
            path.resolve(),
            role="model_bundle",
            run_root=path.resolve().parent.parent,
            label=str(path.resolve()),
        )
    try:
        bundle = joblib.load(path)
    except Exception as exc:
        raise StaleModelArtifactError(
            f"{path.resolve()} cannot be loaded by the current runtime. Retrain the model."
        ) from exc
    if not isinstance(bundle, Mapping):
        raise StaleModelArtifactError(
            f"{path.resolve()} is not a current model bundle. Retrain the model."
        )
    retained_bundle = _normalize_retained_model_bundle(
        bundle,
        artifact_path=path,
        expected_input_parquet=expected_input_parquet,
    )
    validated_bundle = bundle if retained_bundle is None else retained_bundle
    validate_model_bundle(
        validated_bundle,
        artifact_path=path,
        expected_model_family=expected_model_family,
        expected_input_parquet=expected_input_parquet,
        expected_target_column=expected_target_column,
        expected_split_strategy=expected_split_strategy,
        expected_information_set=expected_information_set,
        expected_model_profile=expected_model_profile,
        require_full_run=require_full_run,
        expected_training_sampling_strategy=expected_training_sampling_strategy,
        validate_input_signature=retained_bundle is None,
    )
    return validated_bundle
