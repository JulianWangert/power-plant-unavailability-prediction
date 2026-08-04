"""Environment and configuration helper for generate sample config."""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _resolve_project_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def create_sample_config(
    source_file: str | Path = "src/environment/.env",
    target_file: str | Path = "src/environment/.env.sample",
) -> None:
    """Create a sanitized sample containing only assignment keys and placeholders."""
    source_path = _resolve_project_path(source_file)
    target_path = _resolve_project_path(target_file)

    if not source_path.exists():
        raise FileNotFoundError(f"Environment source file was not found: {source_path}")

    source_lines = source_path.read_text(encoding="utf-8").splitlines()
    sample_lines: list[str] = []
    for raw_line in source_lines:
        stripped = raw_line.strip()
        if not stripped:
            sample_lines.append("")
            continue
        if stripped.startswith("#"):
            continue

        line = stripped
        if line.lower().startswith("export "):
            line = line[7:].strip()

        if "=" not in line:
            raise ValueError(f"Malformed environment assignment in {source_path}: {raw_line!r}")

        key, _value = line.split("=", 1)
        normalized_key = key.strip()
        if not normalized_key:
            raise ValueError(f"Empty environment key in {source_path}: {raw_line!r}")
        sample_lines.append(f"{normalized_key}=DummyValue")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text("\n".join(sample_lines) + "\n", encoding="utf-8")

    print(f"Success: {target_path} was created.")


if __name__ == "__main__":
    create_sample_config()
