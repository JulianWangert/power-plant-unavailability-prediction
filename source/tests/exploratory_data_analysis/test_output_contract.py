from __future__ import annotations

import json
from pathlib import Path

import pytest

from exploratory_data_analysis.output_contract import (
    EdaOutputLayout,
    eda_output_layout,
    validate_eda_slug,
)


@pytest.mark.parametrize(
    "value",
    ["", ".", "..", "../overview", "overview/plots", "overview\\plots", "Overview", "two words", ".hidden", "a..b"],
)
def test_validate_eda_slug_rejects_unsafe_segments(value: str) -> None:
    with pytest.raises(ValueError, match="path slug"):
        validate_eda_slug(value)


def test_layout_exposes_and_prepares_canonical_directories(tmp_path: Path) -> None:
    layout = eda_output_layout(
        "data_quality",
        "input-missingness",
        base_dir=tmp_path,
    )

    layout.prepare()

    assert layout.root == tmp_path / "data_quality" / "input-missingness"
    assert layout.figures == layout.root / "figures"
    assert layout.tables == layout.root / "tables"
    assert layout.reports == layout.root / "reports"
    assert layout.metadata == layout.root / "metadata"
    assert layout.intermediates == layout.root / "intermediates"
    assert layout.manifest_path == layout.root / "manifest.json"
    assert all(
        directory.is_dir()
        for directory in (
            layout.figures,
            layout.tables,
            layout.reports,
            layout.metadata,
            layout.intermediates,
        )
    )


def test_layout_for_root_uses_explicit_root_and_canonical_manifest_identity(
    tmp_path: Path,
) -> None:
    explicit_root = tmp_path / "custom destination"
    layout = EdaOutputLayout.for_root(
        explicit_root,
        domain="data_quality",
        workflow="input_missingness",
    )
    layout.prepare()
    (layout.tables / "summary.csv").write_text("value\n1\n", encoding="utf-8")

    layout.finalize(generator="tests:explicit-root")

    assert layout.root == explicit_root
    assert layout.figures == explicit_root / "figures"
    manifest = json.loads(layout.manifest_path.read_text(encoding="utf-8"))
    assert manifest["domain"] == "data_quality"
    assert manifest["workflow"] == "input_missingness"


def test_layout_for_root_cleanup_cannot_escape_explicit_root(tmp_path: Path) -> None:
    explicit_root = tmp_path / "custom"
    layout = EdaOutputLayout.for_root(
        explicit_root,
        domain="data_quality",
        workflow="input_missingness",
    )
    layout.prepare()
    managed_file = layout.tables / "managed.csv"
    managed_file.write_text("value\n1\n", encoding="utf-8")
    outside_file = tmp_path / "outside.csv"
    outside_file.write_text("outside\n", encoding="utf-8")
    layout.manifest_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "domain": "data_quality",
                "workflow": "input_missingness",
                "artifacts": [
                    {"path": "tables/managed.csv"},
                    {"path": "../outside.csv"},
                ],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="safe relative path"):
        layout.cleanup_from_manifest()

    assert managed_file.is_file()
    assert outside_file.is_file()


def test_finalize_inventories_artifacts_deterministically(tmp_path: Path) -> None:
    layout = EdaOutputLayout(tmp_path, "overview", "class_imbalance")
    layout.prepare()
    diagnostics = layout.figures / "diagnostics"
    diagnostics.mkdir()
    (layout.tables / "summary.csv").write_text("value\n1\n", encoding="utf-8")
    (layout.figures / "primary.png").write_bytes(b"png")
    (diagnostics / "check.pdf").write_bytes(b"pdf")
    (layout.reports / "summary.md").write_text("# Summary\n", encoding="utf-8")
    (layout.metadata / "query.json").write_text("{}\n", encoding="utf-8")
    (layout.intermediates / "cache.parquet").write_bytes(b"parquet")

    manifest_path = layout.finalize(
        generator="exploratory_data_analysis.overview.class_imbalance.workflow:main",
        metadata={"population": "hourly resource states", "version": 1},
        artifact_roles={"tables/summary.csv": "primary"},
        artifact_metadata={
            "figures/primary.png": {"question": "How imbalanced are statuses?"}
        },
    )
    first_bytes = manifest_path.read_bytes()
    layout.finalize(
        generator="exploratory_data_analysis.overview.class_imbalance.workflow:main",
        metadata={"population": "hourly resource states", "version": 1},
        artifact_roles={"tables/summary.csv": "primary"},
        artifact_metadata={
            "figures/primary.png": {"question": "How imbalanced are statuses?"}
        },
    )

    assert manifest_path.read_bytes() == first_bytes
    manifest = json.loads(first_bytes)
    assert manifest["domain"] == "overview"
    assert manifest["workflow"] == "class_imbalance"
    assert manifest["metadata"]["population"] == "hourly resource states"
    assert [artifact["path"] for artifact in manifest["artifacts"]] == [
        "figures/diagnostics/check.pdf",
        "figures/primary.png",
        "intermediates/cache.parquet",
        "metadata/query.json",
        "reports/summary.md",
        "tables/summary.csv",
    ]
    artifacts = {artifact["path"]: artifact for artifact in manifest["artifacts"]}
    assert artifacts["figures/diagnostics/check.pdf"] == {
        "format": "pdf",
        "metadata": {},
        "path": "figures/diagnostics/check.pdf",
        "role": "diagnostic",
        "type": "figure",
    }
    assert artifacts["figures/primary.png"]["metadata"] == {
        "question": "How imbalanced are statuses?"
    }
    assert artifacts["tables/summary.csv"]["role"] == "primary"


def test_cleanup_only_removes_files_managed_by_manifest(tmp_path: Path) -> None:
    layout = EdaOutputLayout(tmp_path, "overview", "scope")
    layout.prepare()
    managed_figure = layout.figures / "managed.png"
    managed_table = layout.tables / "managed.csv"
    unmanaged_figure = layout.figures / "notes.png"
    unmanaged_root_file = layout.root / "keep.txt"
    managed_figure.write_bytes(b"managed")
    managed_table.write_text("managed\n", encoding="utf-8")
    layout.write_manifest(generator="tests:scope")
    unmanaged_figure.write_bytes(b"unmanaged")
    unmanaged_root_file.write_text("unmanaged\n", encoding="utf-8")

    deleted = layout.cleanup_from_manifest()

    assert deleted == (managed_figure, managed_table)
    assert not managed_figure.exists()
    assert not managed_table.exists()
    assert unmanaged_figure.is_file()
    assert unmanaged_root_file.is_file()
    assert layout.manifest_path.is_file()


@pytest.mark.parametrize("entry_kind", ["file", "directory"])
def test_finalize_rejects_unclassified_workflow_root_entries(
    tmp_path: Path,
    entry_kind: str,
) -> None:
    layout = EdaOutputLayout(tmp_path, "overview", "scope")
    layout.prepare()
    (layout.tables / "managed.csv").write_text("value\n1\n", encoding="utf-8")
    layout.finalize(generator="tests:previous-run")
    previous_manifest = layout.manifest_path.read_bytes()

    unclassified = layout.root / "legacy-output"
    if entry_kind == "file":
        unclassified.write_text("legacy\n", encoding="utf-8")
    else:
        unclassified.mkdir()

    with pytest.raises(ValueError, match="unclassified entries.*legacy-output"):
        layout.finalize(generator="tests:next-run")

    assert unclassified.exists()
    assert layout.manifest_path.read_bytes() == previous_manifest


def test_finalize_accepts_only_its_atomic_temp_file_at_workflow_root(
    tmp_path: Path,
) -> None:
    layout = EdaOutputLayout(tmp_path, "overview", "scope")
    layout.prepare()
    temporary_manifest = layout.root / ".manifest.json.tmp"
    temporary_manifest.write_text("interrupted write\n", encoding="utf-8")

    layout.finalize(generator="tests:scope")

    assert layout.manifest_path.is_file()
    assert not temporary_manifest.exists()


def test_cleanup_rejects_traversal_before_deleting_any_file(tmp_path: Path) -> None:
    layout = EdaOutputLayout(tmp_path, "overview", "scope")
    layout.prepare()
    managed_figure = layout.figures / "managed.png"
    managed_figure.write_bytes(b"managed")
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("outside\n", encoding="utf-8")
    layout.manifest_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "domain": "overview",
                "workflow": "scope",
                "artifacts": [
                    {"path": "figures/managed.png"},
                    {"path": "../../outside.txt"},
                ],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="safe relative path"):
        layout.cleanup_from_manifest()

    assert managed_figure.is_file()
    assert outside_file.is_file()


def test_manifest_overrides_must_reference_existing_canonical_files(
    tmp_path: Path,
) -> None:
    layout = EdaOutputLayout(tmp_path, "overview", "scope")

    with pytest.raises(ValueError, match="missing files"):
        layout.write_manifest(
            generator="tests:scope",
            artifact_roles={"figures/missing.png": "diagnostic"},
        )

    with pytest.raises(ValueError, match="safe relative path"):
        layout.write_manifest(
            generator="tests:scope",
            artifact_roles={"../outside.png": "diagnostic"},
        )
