from __future__ import annotations

from pathlib import Path
import re
import shlex
import tomllib


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)


def _load_toml(relative_path: str) -> dict[str, object]:
    with PROJECT_ROOT.joinpath(relative_path).open("rb") as file:
        return tomllib.load(file)


def _requirement_names(requirements: list[str]) -> set[str]:
    names: set[str] = set()
    for requirement in requirements:
        match = re.match(r"[A-Za-z0-9_.-]+", requirement)
        assert match is not None
        names.add(match.group().lower().replace("_", "-"))
    return names


def _locked_packages(relative_path: str) -> dict[str, str]:
    lock = _load_toml(relative_path)
    assert lock["lock-version"] == "1.0"
    assert lock["created-by"] == "uv"
    packages = lock["packages"]
    assert isinstance(packages, list)
    return {str(package["name"]): str(package["version"]) for package in packages}


def _assert_exact_requirements_locked(
    requirements: list[str],
    locked_packages: dict[str, str],
) -> None:
    for requirement in requirements:
        match = re.match(r"([A-Za-z0-9_.-]+)==([^;\s]+)", requirement)
        if match is None:
            continue
        name = match.group(1).lower().replace("_", "-")
        assert locked_packages[name] == match.group(2)


def test_platform_locks_cover_their_declared_profiles() -> None:
    project = _load_toml("pyproject.toml")
    windows_profile = _load_toml("environment/windows/pyproject.toml")
    linux_profile = _load_toml("environment/linux/pyproject.toml")
    project_metadata = project["project"]
    assert isinstance(project_metadata, dict)
    optional_dependencies = project_metadata["optional-dependencies"]
    assert isinstance(optional_dependencies, dict)
    windows_groups = windows_profile["dependency-groups"]
    linux_groups = linux_profile["dependency-groups"]
    assert isinstance(windows_groups, dict)
    assert isinstance(linux_groups, dict)
    assert "dependency-groups" not in project
    assert "uv" not in project.get("tool", {})

    root_requirements = [
        *project_metadata["dependencies"],
        *optional_dependencies["dev"],
    ]
    windows_requirements = windows_groups["windows"]
    linux_requirements = linux_groups["linux"]
    assert set(root_requirements) <= set(windows_requirements)

    root_requirement_names = _requirement_names(root_requirements)
    windows_requirement_names = _requirement_names(windows_requirements)
    linux_requirement_names = _requirement_names(linux_requirements)
    assert "lightgbm" not in root_requirement_names
    assert "lightgbm" not in windows_requirement_names
    assert "lightgbm" in linux_requirement_names

    windows_packages = _locked_packages("environment/windows/pylock.toml")
    linux_packages = _locked_packages("environment/linux/pylock.toml")

    assert _requirement_names(windows_requirements) <= windows_packages.keys()
    assert _requirement_names(linux_requirements) <= linux_packages.keys()
    _assert_exact_requirements_locked(windows_requirements, windows_packages)
    _assert_exact_requirements_locked(linux_requirements, linux_packages)
    assert "xgboost" in windows_packages
    assert {"lightgbm", "amd-lightgbm", "amd-xgboost"}.isdisjoint(
        windows_packages.keys()
    )
    assert {"lightgbm", "amd-xgboost"} <= linux_packages.keys()
    assert {"amd-lightgbm", "xgboost"}.isdisjoint(linux_packages.keys())
    assert {"pytest", "ruff"} <= _requirement_names(linux_requirements)

    uv_configuration = linux_profile["tool"]["uv"]
    assert uv_configuration["sources"]["amd-xgboost"]["index"] == "amd-rocm"
    amd_index = next(
        index for index in uv_configuration["index"] if index["name"] == "amd-rocm"
    )
    assert amd_index["explicit"] is True
    assert amd_index["ignore-error-codes"] == [403]


def test_setup_scripts_use_the_matching_lock_files() -> None:
    windows_script = PROJECT_ROOT.joinpath("environment/windows/setup.cmd").read_text(
        encoding="utf-8"
    )
    linux_script = PROJECT_ROOT.joinpath("environment/linux/setup.sh").read_text(
        encoding="utf-8"
    )

    assert "pylock.toml" in windows_script
    assert "pylock.toml" in linux_script
    assert "--group windows" in windows_script
    assert "--python-platform windows" in windows_script
    assert 'set "LOCK_OUTPUT=pylock.toml"' in windows_script
    assert '--output-file "%LOCK_OUTPUT%"' in windows_script
    assert 'uv pip sync --python "%ENV_DIR%\\python.exe" "%LOCK_FILE%"' in (
        windows_script
    )
    assert (
        'uv pip install --python "%ENV_DIR%\\python.exe" --requirement '
        '"%LOCK_FILE%"'
    ) not in windows_script
    assert 'uv pip check --python "%ENV_DIR%\\python.exe"' in windows_script
    assert "--group linux" in linux_script
    assert 'LOCK_OUTPUT="pylock.toml"' in linux_script
    assert 'cd "${SCRIPT_DIR}"' in linux_script
    assert '--output-file "${LOCK_OUTPUT}"' in linux_script
    assert "x86_64-manylinux_2_39" in linux_script
    linux_tokens = shlex.split(linux_script, comments=True, posix=True)
    sync_start = linux_tokens.index("sync") - 2
    sync_end = linux_tokens.index("uv", sync_start + 1)
    sync_command = linux_tokens[sync_start:sync_end]
    assert sync_command[:3] == ["uv", "pip", "sync"]
    assert "${LOCK_FILE}" in sync_command
    assert "--requirement" not in sync_command
    assert sync_command.count("--reinstall-package") == 2
    assert "lightgbm" in sync_command
    assert "amd-xgboost" in sync_command
    assert "The project .venv is stale or was moved" in linux_script
    assert "--recreate after all processes using it have stopped" in linux_script
    assert "--no-deps --editable" in linux_script
    assert '"${SCRIPT_DIR}/verify_environment.py"' in linux_script
    assert linux_script.index("--no-deps --editable") < linux_script.index(
        '"${SCRIPT_DIR}/verify_environment.py"'
    )
    assert "-m pip check" not in linux_script


def test_linux_mount_helper_fails_closed_on_unresolved_windows_junctions() -> None:
    script = PROJECT_ROOT.joinpath(
        "environment/linux/mount_model_root.sh"
    ).read_text(encoding="utf-8")

    assert '[[ -L "${TARGET_DIR}" && ! -e "${TARGET_DIR}" ]]' in script
    assert "unresolved symbolic link or Windows junction" in script
    assert "No mount operation was attempted" in script
    assert script.index("if unresolved_target_link; then", script.index("mount_model_root()")) < (
        script.index('mkdir -p -- "$(dirname -- "${TARGET_DIR}")" "${TARGET_DIR}"')
    )
