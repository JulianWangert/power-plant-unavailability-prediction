"""Canonical filesystem contract for exploratory-analysis outputs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import json
from pathlib import Path
import re

from exploratory_data_analysis.paths import EDA_OUTPUTS_ROOT


MANIFEST_SCHEMA_VERSION = 1
_MANIFEST_TEMP_FILENAME = ".manifest.json.tmp"
_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:[_-][a-z0-9]+)*$")
_CANONICAL_DIRECTORIES = (
    ("figures", "figure", "primary"),
    ("tables", "table", "supporting"),
    ("reports", "report", "primary"),
    ("metadata", "metadata", "supporting"),
    ("intermediates", "intermediate", "intermediate"),
)
_CANONICAL_DIRECTORY_NAMES = frozenset(
    directory_name for directory_name, _artifact_type, _role in _CANONICAL_DIRECTORIES
)


def validate_eda_slug(value: str, *, field_name: str = "slug") -> str:
    """Return a safe EDA path segment or reject a non-canonical value.

    Args:
        value: Lowercase domain or workflow identifier.
        field_name: Identifier used in validation errors.

    Returns:
        The unchanged, validated slug.

    Raises:
        ValueError: If ``value`` is not a canonical single path segment.
    """

    if not isinstance(value, str) or not _SLUG_PATTERN.fullmatch(value):
        raise ValueError(
            f"{field_name} must be a lowercase path slug containing only "
            "letters, digits, underscores, or hyphens."
        )
    return value


def _safe_relative_path(value: str | Path, *, field_name: str) -> Path:
    text = str(value)
    normalized = text.replace("\\", "/")
    parts = normalized.split("/")
    if (
        not normalized
        or normalized.startswith("/")
        or re.match(r"^[A-Za-z]:", normalized)
        or any(part in {"", ".", ".."} for part in parts)
        or "\x00" in normalized
    ):
        raise ValueError(f"{field_name} must be a safe relative path.")
    return Path(*parts)


def _validate_generator(generator: str) -> str:
    if (
        not isinstance(generator, str)
        or not generator
        or generator != generator.strip()
        or any(ord(character) < 32 for character in generator)
    ):
        raise ValueError("generator must be a non-empty, printable identifier.")
    return generator


@dataclass(frozen=True)
class EdaOutputLayout:
    """Canonical directories and manifest for one EDA workflow."""

    base_dir: Path
    domain: str
    workflow: str
    _root_override: Path | None = field(
        default=None,
        init=False,
        repr=False,
        compare=False,
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "base_dir", Path(self.base_dir))
        if self._root_override is not None:
            object.__setattr__(self, "_root_override", Path(self._root_override))
        validate_eda_slug(self.domain, field_name="domain")
        validate_eda_slug(self.workflow, field_name="workflow")

    @classmethod
    def for_root(
        cls,
        root: Path,
        *,
        domain: str,
        workflow: str,
    ) -> EdaOutputLayout:
        """Return a canonical layout anchored at an explicit workflow root.

        This constructor is intended for command-line ``output_dir`` overrides.
        The supplied directory is used directly while the canonical domain and
        workflow identifiers remain available for manifest validation.
        """

        workflow_root = Path(root)
        layout = cls(
            base_dir=workflow_root,
            domain=domain,
            workflow=workflow,
        )
        object.__setattr__(layout, "_root_override", workflow_root)
        return layout

    @property
    def root(self) -> Path:
        """Return the root directory owned by this workflow."""

        if self._root_override is not None:
            return self._root_override
        return self.base_dir / self.domain / self.workflow

    @property
    def figures(self) -> Path:
        """Return the canonical figure directory."""

        return self.root / "figures"

    @property
    def tables(self) -> Path:
        """Return the canonical table directory."""

        return self.root / "tables"

    @property
    def reports(self) -> Path:
        """Return the canonical report directory."""

        return self.root / "reports"

    @property
    def metadata(self) -> Path:
        """Return the canonical metadata directory."""

        return self.root / "metadata"

    @property
    def intermediates(self) -> Path:
        """Return the canonical intermediate-artifact directory."""

        return self.root / "intermediates"

    @property
    def manifest_path(self) -> Path:
        """Return the workflow manifest path."""

        return self.root / "manifest.json"

    def prepare(self) -> None:
        """Create every canonical output directory for this workflow."""

        for directory in (
            self.figures,
            self.tables,
            self.reports,
            self.metadata,
            self.intermediates,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def _validate_root_entries(self) -> None:
        """Reject entries that are not part of the workflow output contract."""

        if not self.root.exists():
            return
        if not self.root.is_dir():
            raise ValueError(
                f"EDA workflow root must be a directory: {self.root}"
            )

        invalid_entries: list[str] = []
        for entry in self.root.iterdir():
            if entry.name in _CANONICAL_DIRECTORY_NAMES:
                if not entry.is_dir():
                    invalid_entries.append(f"{entry.name} (expected directory)")
                continue
            if entry.name in {self.manifest_path.name, _MANIFEST_TEMP_FILENAME}:
                if not entry.is_file():
                    invalid_entries.append(f"{entry.name} (expected file)")
                continue
            invalid_entries.append(entry.name)

        if invalid_entries:
            entries = ", ".join(sorted(invalid_entries))
            raise ValueError(
                "EDA workflow root contains unclassified entries: " f"{entries}."
            )

    def validate_root(self) -> None:
        """Validate that the workflow root contains only canonical entries."""

        self._validate_root_entries()

    def _canonical_relative_path(
        self,
        value: str | Path,
        *,
        field_name: str,
    ) -> Path:
        relative_path = _safe_relative_path(value, field_name=field_name)
        if relative_path.parts[0] not in _CANONICAL_DIRECTORY_NAMES:
            valid_directories = ", ".join(sorted(_CANONICAL_DIRECTORY_NAMES))
            raise ValueError(
                f"{field_name} must be below a canonical directory: "
                f"{valid_directories}."
            )
        candidate = self.root / relative_path
        resolved_root = self.root.resolve(strict=False)
        resolved_candidate = candidate.resolve(strict=False)
        if not resolved_candidate.is_relative_to(resolved_root):
            raise ValueError(f"{field_name} escapes the workflow root.")
        return relative_path

    def cleanup_from_manifest(self) -> tuple[Path, ...]:
        """Delete files managed by the previous manifest and nothing else.

        All manifest paths are validated before the first file is removed. A
        malformed or traversing path therefore cannot cause partial cleanup.

        Returns:
            Deleted artifact paths in deterministic order.
        """

        if not self.manifest_path.is_file():
            return ()

        payload = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("EDA manifest must contain a JSON object.")
        if payload.get("schema_version") != MANIFEST_SCHEMA_VERSION:
            raise ValueError("EDA manifest has an unsupported schema version.")
        if payload.get("domain") != self.domain or payload.get("workflow") != self.workflow:
            raise ValueError("EDA manifest does not belong to this workflow layout.")

        artifacts = payload.get("artifacts")
        if not isinstance(artifacts, list):
            raise ValueError("EDA manifest artifacts must be a list.")

        candidates: dict[str, Path] = {}
        for index, artifact in enumerate(artifacts):
            if not isinstance(artifact, dict) or not isinstance(
                artifact.get("path"), str
            ):
                raise ValueError(f"EDA manifest artifact {index} has no valid path.")
            relative_path = self._canonical_relative_path(
                artifact["path"], field_name=f"artifacts[{index}].path"
            )
            candidates[relative_path.as_posix()] = self.root / relative_path

        for candidate in candidates.values():
            if candidate.exists() and not candidate.is_file():
                raise ValueError(
                    f"Managed artifact path is not a file: {candidate}"
                )

        deleted: list[Path] = []
        for relative_name in sorted(candidates):
            candidate = candidates[relative_name]
            if candidate.is_file():
                candidate.unlink()
                deleted.append(candidate)
        return tuple(deleted)

    def _normalize_artifact_mapping(
        self,
        values: Mapping[str | Path, object] | None,
        *,
        field_name: str,
    ) -> dict[str, object]:
        normalized: dict[str, object] = {}
        for path, value in (values or {}).items():
            relative_path = self._canonical_relative_path(
                path, field_name=f"{field_name} key"
            )
            normalized[relative_path.as_posix()] = value
        return normalized

    def _inventory(
        self,
        *,
        artifact_roles: Mapping[str | Path, str] | None,
        artifact_metadata: Mapping[str | Path, Mapping[str, object]] | None,
    ) -> list[dict[str, object]]:
        role_overrides = self._normalize_artifact_mapping(
            artifact_roles, field_name="artifact_roles"
        )
        metadata_overrides = self._normalize_artifact_mapping(
            artifact_metadata, field_name="artifact_metadata"
        )
        artifacts: list[dict[str, object]] = []

        for directory_name, artifact_type, default_role in _CANONICAL_DIRECTORIES:
            directory = self.root / directory_name
            if not directory.is_dir():
                continue
            for artifact_path in directory.rglob("*"):
                if not artifact_path.is_file():
                    continue
                relative_path = artifact_path.relative_to(self.root)
                self._canonical_relative_path(
                    relative_path, field_name="inventoried artifact path"
                )
                relative_name = relative_path.as_posix()
                role = role_overrides.get(relative_name, default_role)
                if (
                    directory_name == "figures"
                    and len(relative_path.parts) > 1
                    and relative_path.parts[1] == "diagnostics"
                    and relative_name not in role_overrides
                ):
                    role = "diagnostic"
                if not isinstance(role, str):
                    raise ValueError("Artifact roles must be strings.")
                validate_eda_slug(role, field_name="artifact role")

                artifact_metadata_value = metadata_overrides.get(relative_name, {})
                if not isinstance(artifact_metadata_value, Mapping):
                    raise ValueError("Artifact metadata must be a mapping.")
                artifacts.append(
                    {
                        "path": relative_name,
                        "type": artifact_type,
                        "role": role,
                        "format": artifact_path.suffix.lower().removeprefix(".")
                        or "unknown",
                        "metadata": dict(artifact_metadata_value),
                    }
                )

        artifacts.sort(key=lambda artifact: str(artifact["path"]))
        inventoried_paths = {str(artifact["path"]) for artifact in artifacts}
        unknown_overrides = (
            set(role_overrides) | set(metadata_overrides)
        ) - inventoried_paths
        if unknown_overrides:
            unknown = ", ".join(sorted(unknown_overrides))
            raise ValueError(f"Artifact overrides reference missing files: {unknown}.")
        return artifacts

    def write_manifest(
        self,
        *,
        generator: str,
        metadata: Mapping[str, object] | None = None,
        artifact_roles: Mapping[str | Path, str] | None = None,
        artifact_metadata: Mapping[str | Path, Mapping[str, object]] | None = None,
    ) -> Path:
        """Inventory canonical artifacts and atomically write their manifest.

        Args:
            generator: Importable module or workflow identifier that made the files.
            metadata: Workflow-level provenance and semantic metadata.
            artifact_roles: Optional role overrides keyed by relative artifact path.
            artifact_metadata: Optional per-artifact metadata keyed by relative path.

        Returns:
            The written manifest path.
        """

        self._validate_root_entries()
        self.prepare()
        self._validate_root_entries()
        generator_name = _validate_generator(generator)
        manifest_metadata = dict(metadata or {})
        artifacts = self._inventory(
            artifact_roles=artifact_roles,
            artifact_metadata=artifact_metadata,
        )
        payload: dict[str, object] = {
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "domain": self.domain,
            "workflow": self.workflow,
            "generator": generator_name,
            "metadata": manifest_metadata,
            "artifacts": artifacts,
        }
        serialized = json.dumps(
            payload,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        ) + "\n"
        temporary_path = self.manifest_path.with_name(_MANIFEST_TEMP_FILENAME)
        try:
            temporary_path.write_text(serialized, encoding="utf-8")
            temporary_path.replace(self.manifest_path)
        finally:
            temporary_path.unlink(missing_ok=True)
        return self.manifest_path

    def finalize(
        self,
        *,
        generator: str,
        metadata: Mapping[str, object] | None = None,
        artifact_roles: Mapping[str | Path, str] | None = None,
        artifact_metadata: Mapping[str | Path, Mapping[str, object]] | None = None,
    ) -> Path:
        """Finalize a workflow by writing its deterministic artifact manifest."""

        return self.write_manifest(
            generator=generator,
            metadata=metadata,
            artifact_roles=artifact_roles,
            artifact_metadata=artifact_metadata,
        )


def eda_output_layout(
    domain: str,
    workflow: str,
    *,
    base_dir: Path = EDA_OUTPUTS_ROOT,
) -> EdaOutputLayout:
    """Return the canonical output layout for one EDA workflow."""

    return EdaOutputLayout(base_dir=base_dir, domain=domain, workflow=workflow)
