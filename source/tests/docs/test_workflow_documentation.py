import re
from pathlib import Path
from urllib.parse import unquote


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)

MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")


def test_persistence_documentation_matches_the_strict_matrix() -> None:
    workflow = (PROJECT_ROOT / "docs" / "workflow_reference.md").read_text(
        encoding="utf-8"
    )

    assert "python -m model.naive_current_state --target-group all" not in workflow
    assert "for information_set in known_at_t known_futures" in workflow
    assert "for cohort in baseline paired_baseline" in workflow
    assert "for split in time resource_eic" in workflow
    assert '--target-group active' in workflow
    assert "all 72\nrequired cells" in workflow


def test_public_launcher_documentation_does_not_promise_internal_overrides() -> None:
    workflow = (PROJECT_ROOT / "docs" / "workflow_reference.md").read_text(
        encoding="utf-8"
    )

    assert "exactly two public training launchers" in workflow
    assert "MODEL_TYPES=no_pegel_baseline" not in workflow
    assert "Both launchers preflight" not in workflow
    assert "Advanced direct orchestrator use" in workflow
    assert "public\nwrappers deliberately overwrite" in workflow


def test_model_and_environment_guides_link_instead_of_duplicate() -> None:
    workflow = (PROJECT_ROOT / "docs" / "workflow_reference.md").read_text(
        encoding="utf-8"
    )
    modelling = (PROJECT_ROOT / "docs" / "modelling" / "README.md").read_text(
        encoding="utf-8"
    )
    environment = (PROJECT_ROOT / "environment" / "README.md").read_text(
        encoding="utf-8"
    )

    assert "event_alarm_evaluation.md" in workflow
    assert "event_alarm_evaluation.md" in modelling
    assert "natural-prevalence and sampled arms" in workflow
    assert "natural-prevalence and sampled arms" in modelling
    assert "only the downsampled arm" not in workflow
    assert "working host OpenCL runtime" in environment
    assert "|-- linux/" not in environment
    assert "docs/project_structure.md" in environment


def test_local_documentation_link_targets_exist() -> None:
    documentation_files = [
        path
        for path in PROJECT_ROOT.rglob("*.md")
        if not any(
            part in {".conda", ".git", ".venv", "data", "outputs"}
            for part in path.relative_to(PROJECT_ROOT).parts
        )
        and not (
            path.is_relative_to(PROJECT_ROOT / "docs" / "graphify")
            and path.name != "README.md"
        )
    ]

    missing: list[str] = []
    for document in documentation_files:
        text = document.read_text(encoding="utf-8")
        for raw_target in MARKDOWN_LINK.findall(text):
            target = raw_target.strip().strip("<>").split(maxsplit=1)[0]
            if not target or target.startswith(("#", "http://", "https://", "mailto:")):
                continue
            relative_target = unquote(target.split("#", maxsplit=1)[0])
            resolved = (document.parent / relative_target).resolve()
            if resolved.is_relative_to(PROJECT_ROOT) and not resolved.exists():
                missing.append(
                    f"{document.relative_to(PROJECT_ROOT)} -> {relative_target}"
                )

    assert not missing, "Missing local documentation targets:\n" + "\n".join(missing)
