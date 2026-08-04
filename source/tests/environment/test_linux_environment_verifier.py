from __future__ import annotations

import base64
import hashlib
from importlib import metadata, util
import json
from pathlib import Path

import pytest


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
VERIFIER_PATH = PROJECT_ROOT / "environment/linux/verify_environment.py"
SPEC = util.spec_from_file_location("linux_environment_verifier", VERIFIER_PATH)
assert SPEC is not None and SPEC.loader is not None
verifier = util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)


def _record_hash(content: bytes) -> str:
    digest = hashlib.sha256(content).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _fake_provider_distribution(
    venv: Path,
    distribution_name: str = "lightgbm",
    module_name: str = "lightgbm",
) -> tuple[metadata.Distribution, Path]:
    site_packages = venv / "lib/python3.14/site-packages"
    native_file = site_packages / module_name / "lib/lib_provider.so"
    native_file.parent.mkdir(parents=True)
    native_content = b"native-provider"
    native_file.write_bytes(native_content)

    dist_info = site_packages / f"{distribution_name.replace('-', '_')}-1.0.dist-info"
    dist_info.mkdir()
    dist_info.joinpath("METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {distribution_name}\nVersion: 1.0\n",
        encoding="utf-8",
    )
    relative_native = native_file.relative_to(site_packages).as_posix()
    dist_info.joinpath("RECORD").write_text(
        (
            f"{relative_native},sha256={_record_hash(native_content)},"
            f"{len(native_content)}\n"
        ),
        encoding="utf-8",
    )
    return metadata.Distribution.at(dist_info), native_file


def test_native_record_hash_accepts_the_installed_provider(tmp_path: Path) -> None:
    venv = tmp_path / ".venv"
    distribution, native_file = _fake_provider_distribution(venv)

    verified = verifier._verify_native_record_hashes(
        distribution,
        "lightgbm",
        venv,
    )

    assert verified == (native_file.resolve(),)


def test_native_record_hash_rejects_an_overwritten_library(tmp_path: Path) -> None:
    venv = tmp_path / ".venv"
    distribution, native_file = _fake_provider_distribution(venv)
    native_file.write_bytes(b"standard-provider-overwrite")

    with pytest.raises(verifier.VerificationError, match="does not match"):
        verifier._verify_native_record_hashes(distribution, "lightgbm", venv)


def test_installed_distributions_ignore_source_tree_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    venv = tmp_path / ".venv"
    installed_info = venv / "lib/python3.14/site-packages/project-0.1.dist-info"
    source_info = tmp_path / "project/src/project.egg-info"
    for metadata_path in (installed_info, source_info):
        metadata_path.mkdir(parents=True)
        metadata_path.joinpath("METADATA").write_text(
            "Metadata-Version: 2.1\nName: project\nVersion: 0.1\n",
            encoding="utf-8",
        )
    distributions = [
        metadata.Distribution.at(installed_info),
        metadata.Distribution.at(source_info),
    ]
    monkeypatch.setattr(verifier.metadata, "distributions", lambda: distributions)

    installed = verifier._installed_distributions(venv)

    assert list(installed) == ["project"]
    assert installed["project"] == [distributions[0]]


def test_editable_source_requires_editable_local_direct_url(tmp_path: Path) -> None:
    source = tmp_path / "project source"
    source.mkdir()
    dist_info = tmp_path / "site-packages/project-0.1.dist-info"
    dist_info.mkdir(parents=True)
    dist_info.joinpath("METADATA").write_text(
        "Metadata-Version: 2.1\nName: project\nVersion: 0.1\n",
        encoding="utf-8",
    )
    dist_info.joinpath("direct_url.json").write_text(
        json.dumps(
            {
                "dir_info": {"editable": True},
                "url": source.as_uri(),
            }
        ),
        encoding="utf-8",
    )
    distribution = metadata.Distribution.at(dist_info)

    assert verifier._editable_source(distribution) == source.resolve()

    dist_info.joinpath("direct_url.json").write_text(
        json.dumps(
            {
                "dir_info": {"editable": False},
                "url": source.as_uri(),
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(verifier.VerificationError, match="not marked editable"):
        verifier._editable_source(distribution)


def test_locked_versions_are_loaded_without_duplicating_profile_pins(
    tmp_path: Path,
) -> None:
    lock_file = tmp_path / "pylock.toml"
    lock_file.write_text(
        """
lock-version = "1.0"

[[packages]]
name = "lightgbm"
version = "4.6.0"

[[packages]]
name = "amd-xgboost"
version = "3.1.1"

[[packages]]
name = "numpy"
version = "2.4.6"
""".strip(),
        encoding="utf-8",
    )

    assert verifier._locked_versions(lock_file) == {
        "lightgbm": "4.6.0",
        "amd-xgboost": "3.1.1",
        "numpy": "2.4.6",
    }


def test_locked_versions_require_both_model_providers(tmp_path: Path) -> None:
    lock_file = tmp_path / "pylock.toml"
    lock_file.write_text(
        """
lock-version = "1.0"

[[packages]]
name = "lightgbm"
version = "4.6.0"
""".strip(),
        encoding="utf-8",
    )

    with pytest.raises(verifier.VerificationError, match="amd-xgboost"):
        verifier._locked_versions(lock_file)
