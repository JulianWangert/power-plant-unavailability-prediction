from __future__ import annotations

from pathlib import Path
import re


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)


def _python_sources() -> list[Path]:
    return [
        *PROJECT_ROOT.joinpath("src").rglob("*.py"),
        *PROJECT_ROOT.joinpath("tests").rglob("*.py"),
        *PROJECT_ROOT.joinpath("docs", "scripts").rglob("*.py"),
    ]


def test_python_sources_do_not_patch_import_paths() -> None:
    offenders: list[str] = []
    path_patch_token = "sys" + ".path"
    src_finder_token = "_find" + "_src_dir"
    for path in _python_sources():
        source = path.read_text(encoding="utf-8")
        if path_patch_token in source or src_finder_token in source:
            offenders.append(str(path.relative_to(PROJECT_ROOT)))

    assert offenders == []


def test_documented_source_commands_use_module_invocation() -> None:
    command_pattern = re.compile(r"\bpython(?:3)?\s+src[/\\].+?\.py\b")
    offenders = []
    for path in (PROJECT_ROOT / "docs").rglob("*.md"):
        if command_pattern.search(path.read_text(encoding="utf-8")):
            offenders.append(str(path.relative_to(PROJECT_ROOT)))

    assert offenders == []
