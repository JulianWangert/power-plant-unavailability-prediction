from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
POSTGRES_SOURCE_ROOT = Path("src/data_pipelines/postgres")


def _find_local_build_python() -> str:
    candidates = [
        sys.executable,
        os.environ.get("CONDA_PYTHON_EXE"),
        shutil.which("python"),
        shutil.which("python3"),
    ]
    checked: set[str] = set()
    for candidate in candidates:
        if not candidate:
            continue
        candidate_key = os.path.normcase(os.path.abspath(candidate))
        if candidate_key in checked:
            continue
        checked.add(candidate_key)
        try:
            probe = subprocess.run(
                [candidate, "-c", "import setuptools, wheel"],
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except OSError:
            continue
        if probe.returncode == 0:
            return candidate

    pytest.skip(
        "Distribution-content test requires a local Python interpreter with "
        "setuptools and wheel; no network installation is attempted."
    )


def _copy_distribution_sources(destination: Path) -> None:
    shutil.copy2(PROJECT_ROOT / "pyproject.toml", destination / "pyproject.toml")
    shutil.copy2(PROJECT_ROOT / "README.md", destination / "README.md")
    destination.joinpath("docs").mkdir()
    shutil.copy2(PROJECT_ROOT / "docs" / "README.md", destination / "docs/README.md")
    shutil.copytree(
        PROJECT_ROOT / "src",
        destination / "src",
        ignore=shutil.ignore_patterns("*.egg-info", "__pycache__", "*.pyc"),
    )


def _build_distributions(project_root: Path, output_dir: Path) -> tuple[Path, Path]:
    build_script = """
import sys
from pathlib import Path
from setuptools import build_meta

output_dir = Path(sys.argv[1])
output_dir.mkdir()
build_meta.build_wheel(str(output_dir))
build_meta.build_sdist(str(output_dir))
"""
    build_python = _find_local_build_python()
    completed = subprocess.run(
        [build_python, "-c", build_script, str(output_dir)],
        cwd=project_root,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr

    wheel_paths = list(output_dir.glob("*.whl"))
    sdist_paths = list(output_dir.glob("*.tar.gz"))
    assert len(wheel_paths) == 1
    assert len(sdist_paths) == 1
    return wheel_paths[0], sdist_paths[0]


def _expected_postgres_sql_paths() -> set[str]:
    return {
        path.relative_to(PROJECT_ROOT / "src").as_posix()
        for path in PROJECT_ROOT.joinpath(POSTGRES_SOURCE_ROOT).rglob("*.sql")
    }


def test_wheel_and_sdist_include_all_postgres_sql_resources(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    _copy_distribution_sources(project_root)
    wheel_path, sdist_path = _build_distributions(
        project_root,
        tmp_path / "distributions",
    )

    expected_wheel_paths = _expected_postgres_sql_paths()
    assert expected_wheel_paths
    with zipfile.ZipFile(wheel_path) as wheel:
        wheel_paths = set(wheel.namelist())
    assert expected_wheel_paths <= wheel_paths

    with tarfile.open(sdist_path, mode="r:gz") as sdist:
        sdist_paths = {
            "/".join(Path(member.name).parts[1:])
            for member in sdist.getmembers()
            if member.isfile()
        }
    expected_sdist_paths = {
        (Path("src") / path).as_posix() for path in expected_wheel_paths
    }
    assert expected_sdist_paths <= sdist_paths
