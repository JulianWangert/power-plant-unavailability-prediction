"""Validate the managed Linux ROCm environment after synchronization."""

from __future__ import annotations

import argparse
import base64
import hashlib
from importlib import import_module, metadata
import json
from pathlib import Path
import re
import sys
import tomllib
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname


MODEL_PROVIDERS = {
    "lightgbm": "lightgbm",
    "amd-xgboost": "xgboost",
}
FORBIDDEN_DISTRIBUTIONS = {
    "amd-lightgbm",
    "bachelor-projekt",
    "xgboost",
}


class VerificationError(RuntimeError):
    """Indicate that the installed environment violates the Linux profile."""


def _canonicalize_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def _load_toml(path: Path) -> dict[str, object]:
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise VerificationError(f"Cannot read TOML file {path}: {exc}") from exc


def _locked_versions(lock_file: Path) -> dict[str, str]:
    lock = _load_toml(lock_file)
    packages = lock.get("packages")
    if not isinstance(packages, list):
        raise VerificationError(f"Lock file has no package list: {lock_file}")

    locked_versions: dict[str, str] = {}
    for package in packages:
        if not isinstance(package, dict):
            continue
        name = package.get("name")
        version = package.get("version")
        if isinstance(name, str) and isinstance(version, str):
            locked_versions[_canonicalize_name(name)] = version

    missing = sorted(set(MODEL_PROVIDERS) - locked_versions.keys())
    if missing:
        raise VerificationError(
            f"Lock file is missing model providers: {', '.join(missing)}"
        )
    return locked_versions


def _project_identity(project_root: Path) -> tuple[str, str]:
    project_file = project_root.joinpath("pyproject.toml")
    project = _load_toml(project_file).get("project")
    if not isinstance(project, dict):
        raise VerificationError(f"Missing [project] table in {project_file}")

    name = project.get("name")
    version = project.get("version")
    if not isinstance(name, str) or not isinstance(version, str):
        raise VerificationError(f"Invalid project name or version in {project_file}")
    return _canonicalize_name(name), version


def _installed_distributions(venv: Path) -> dict[str, list[metadata.Distribution]]:
    installed: dict[str, list[metadata.Distribution]] = {}
    for distribution in metadata.distributions():
        distribution_root = Path(distribution.locate_file("")).resolve()
        if not _is_within(distribution_root, venv):
            continue
        name = distribution.metadata.get("Name")
        if not name:
            continue
        installed.setdefault(_canonicalize_name(name), []).append(distribution)
    return installed


def _require_distribution(
    installed: dict[str, list[metadata.Distribution]],
    name: str,
) -> metadata.Distribution:
    matches = installed.get(_canonicalize_name(name), [])
    if not matches:
        raise VerificationError(f"Required distribution is not installed: {name}")
    if len(matches) != 1:
        raise VerificationError(f"Distribution is installed more than once: {name}")
    return matches[0]


def _editable_source(distribution: metadata.Distribution) -> Path:
    direct_url_text = distribution.read_text("direct_url.json")
    if direct_url_text is None:
        raise VerificationError(
            f"Distribution {distribution.metadata['Name']} is not an editable install"
        )
    try:
        direct_url = json.loads(direct_url_text)
    except json.JSONDecodeError as exc:
        raise VerificationError("Project direct_url.json is invalid JSON") from exc
    if not isinstance(direct_url, dict):
        raise VerificationError("Project direct_url.json is not a JSON object")

    dir_info = direct_url.get("dir_info")
    if not isinstance(dir_info, dict) or dir_info.get("editable") is not True:
        raise VerificationError("Project installation is not marked editable")

    url = direct_url.get("url")
    if not isinstance(url, str):
        raise VerificationError("Project direct_url.json has no source URL")
    parsed_url = urlsplit(url)
    if parsed_url.scheme != "file" or parsed_url.netloc not in {"", "localhost"}:
        raise VerificationError(
            f"Project editable source is not a local file URL: {url}"
        )

    source_path = Path(url2pathname(unquote(parsed_url.path)))
    return source_path.resolve()


def _verify_project_install(
    installed: dict[str, list[metadata.Distribution]],
    project_root: Path,
    venv: Path,
) -> tuple[str, str]:
    project_name, project_version = _project_identity(project_root)
    project_distribution = _require_distribution(installed, project_name)
    if project_distribution.version != project_version:
        raise VerificationError(
            f"Installed project version {project_distribution.version} does not match "
            f"{project_version}"
        )

    metadata_root = Path(project_distribution.locate_file("")).resolve()
    if not _is_within(metadata_root, venv):
        raise VerificationError(
            f"Project metadata is outside the target environment: {metadata_root}"
        )

    editable_source = _editable_source(project_distribution)
    if editable_source != project_root.resolve():
        raise VerificationError(
            f"Project editable source is {editable_source}, "
            f"expected {project_root.resolve()}"
        )
    try:
        project_module = import_module("model")
    except Exception as exc:
        raise VerificationError(f"Cannot import the editable project: {exc}") from exc
    module_file = getattr(project_module, "__file__", None)
    if not isinstance(module_file, str):
        raise VerificationError("Editable project module has no file path: model")
    module_path = Path(module_file).resolve()
    if not _is_within(module_path, project_root / "src"):
        raise VerificationError(
            f"Editable project imports from {module_path}, expected {project_root / 'src'}"
        )
    return project_name, project_version


def _recorded_files(
    distribution: metadata.Distribution,
) -> dict[Path, metadata.PackagePath]:
    files = distribution.files
    if files is None:
        raise VerificationError(
            f"Distribution {distribution.metadata['Name']} has no RECORD file"
        )
    return {
        Path(distribution.locate_file(package_path)).resolve(): package_path
        for package_path in files
    }


def _verify_import_path(
    distribution: metadata.Distribution,
    module_name: str,
    venv: Path,
) -> Path:
    try:
        module = import_module(module_name)
    except Exception as exc:
        raise VerificationError(f"Cannot import {module_name}: {exc}") from exc

    module_file = getattr(module, "__file__", None)
    if not isinstance(module_file, str):
        raise VerificationError(f"Imported module has no file path: {module_name}")
    import_path = Path(module_file).resolve()
    if not _is_within(import_path, venv):
        raise VerificationError(
            f"{module_name} imports from outside the target environment: {import_path}"
        )
    if import_path not in _recorded_files(distribution):
        raise VerificationError(
            f"{module_name} import is not owned by {distribution.metadata['Name']}: "
            f"{import_path}"
        )
    return import_path


def _record_digest(path: Path, algorithm: str) -> str:
    try:
        with path.open("rb") as file:
            digest = hashlib.file_digest(file, algorithm).digest()
    except (OSError, ValueError) as exc:
        raise VerificationError(f"Cannot hash installed file {path}: {exc}") from exc
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _verify_record_hash(
    distribution: metadata.Distribution,
    installed_path: Path,
) -> None:
    recorded_files = _recorded_files(distribution)
    package_path = recorded_files.get(installed_path.resolve())
    if package_path is None:
        raise VerificationError(
            f"Installed file is not owned by {distribution.metadata['Name']}: "
            f"{installed_path}"
        )
    record_hash = package_path.hash
    if record_hash is None or record_hash.mode != "sha256":
        raise VerificationError(
            f"Installed file has no SHA-256 RECORD hash: {installed_path}"
        )
    actual_digest = _record_digest(installed_path, record_hash.mode)
    if actual_digest != record_hash.value:
        raise VerificationError(
            f"Installed file does not match {distribution.metadata['Name']} "
            f"RECORD: {installed_path}"
        )


def _verify_native_record_hashes(
    distribution: metadata.Distribution,
    module_name: str,
    venv: Path,
) -> tuple[Path, ...]:
    recorded_files = _recorded_files(distribution)
    native_files = [
        path
        for path, package_path in recorded_files.items()
        if package_path.parts[:1] == (module_name,) and ".so" in package_path.name
    ]
    if not native_files:
        raise VerificationError(
            f"{distribution.metadata['Name']} RECORD has no native "
            f"{module_name} library"
        )

    verified: list[Path] = []
    for native_path in native_files:
        if not _is_within(native_path, venv):
            raise VerificationError(
                f"Native library is outside the target environment: {native_path}"
            )
        if not native_path.is_file():
            raise VerificationError(f"Native library is missing: {native_path}")

        _verify_record_hash(distribution, native_path)
        verified.append(native_path)
    return tuple(verified)


def verify_environment(lock_file: Path, project_root: Path, venv: Path) -> list[str]:
    """Validate package ownership, versions, imports, and editable metadata.

    Args:
        lock_file: Generated Linux lock applied by the setup script.
        project_root: Expected source directory for the editable project install.
        venv: Linux virtual environment that must own all installed artifacts.

    Returns:
        Human-readable summaries for the verified project and model providers.

    Raises:
        VerificationError: If an installed artifact violates the Linux profile.
    """
    lock_file = lock_file.resolve()
    project_root = project_root.resolve()
    venv = venv.resolve()
    if Path(sys.prefix).resolve() != venv:
        raise VerificationError(
            f"Verifier runs in {Path(sys.prefix).resolve()}, expected {venv}"
        )

    locked_versions = _locked_versions(lock_file)
    installed = _installed_distributions(venv)
    forbidden = sorted(FORBIDDEN_DISTRIBUTIONS & installed.keys())
    if forbidden:
        raise VerificationError(
            f"Conflicting or stale distributions are installed: {', '.join(forbidden)}"
        )

    project_name, project_version = _project_identity(project_root)
    unexpected = sorted(installed.keys() - locked_versions.keys() - {project_name})
    if unexpected:
        raise VerificationError(
            f"Distributions outside the managed lock are installed: "
            f"{', '.join(unexpected)}"
        )
    for package_name, locked_version in locked_versions.items():
        distribution = _require_distribution(installed, package_name)
        if distribution.version != locked_version:
            raise VerificationError(
                f"Installed {package_name}=={distribution.version}, "
                f"but the lock requires {locked_version}"
            )

    project_name, project_version = _verify_project_install(
        installed,
        project_root,
        venv,
    )
    summaries = [f"{project_name}=={project_version} editable -> {project_root}"]

    for provider_name, module_name in MODEL_PROVIDERS.items():
        distribution = _require_distribution(installed, provider_name)
        locked_version = locked_versions[provider_name]
        if distribution.version != locked_version:
            raise VerificationError(
                f"Installed {provider_name}=={distribution.version}, "
                f"but the lock requires {locked_version}"
            )

        distribution_root = Path(distribution.locate_file("")).resolve()
        if not _is_within(distribution_root, venv):
            raise VerificationError(
                f"{provider_name} metadata is outside the target environment: "
                f"{distribution_root}"
            )
        import_path = _verify_import_path(distribution, module_name, venv)
        _verify_record_hash(distribution, import_path)
        native_paths = _verify_native_record_hashes(distribution, module_name, venv)
        summaries.append(
            f"{provider_name}=={locked_version} -> {import_path} "
            f"({len(native_paths)} native RECORD hash(es) verified)"
        )
    return summaries


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate the synchronized Linux ROCm environment."
    )
    parser.add_argument("--lock-file", required=True, type=Path)
    parser.add_argument("--project-root", required=True, type=Path)
    parser.add_argument("--venv", required=True, type=Path)
    return parser.parse_args()


def main() -> None:
    """Run the Linux environment post-install verification."""
    args = _parse_args()
    try:
        summaries = verify_environment(args.lock_file, args.project_root, args.venv)
    except VerificationError as exc:
        raise SystemExit(f"Linux environment verification failed: {exc}") from exc

    print("Linux ROCm environment verified:")
    for summary in summaries:
        print(f"  {summary}")


if __name__ == "__main__":
    main()
