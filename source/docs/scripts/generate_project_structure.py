"""Generate a Markdown tree view of the repository structure."""

from __future__ import annotations

import argparse
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "docs" / "project_structure.md"

EXCLUDED_DIRECTORIES = {
    ".agents",
    ".cache",
    ".codex",
    ".conda",
    ".eggs",
    ".git",
    ".idea",
    ".ipynb_checkpoints",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tmp",
    ".venv",
    ".vscode",
    "__pycache__",
    ".pnpm",
    "build",
    "dist",
    "env",
    "htmlcov",
    "node_modules",
    "pip-wheel-metadata",
    "tmp",
    "venv",
}

EXCLUDED_DIRECTORY_SUFFIXES = {
    ".egg-info",
}

OMITTED_DIRECTORY_NOTES = {
    "data": "raw/source-like inputs omitted",
    "outputs": "generated analysis and model artifacts omitted",
}

RESTRICTED_DIRECTORY_CHILDREN = {
    ("docs", "graphify"): frozenset({"README.md"}),
}

EXCLUDED_FILE_NAMES = {
    ".coverage",
    ".DS_Store",
    "coverage.xml",
    "Desktop.ini",
    "Thumbs.db",
}

EXCLUDED_SUFFIXES = {
    ".egg",
    ".feather",
    ".joblib",
    ".log",
    ".parquet",
    ".pickle",
    ".pkl",
    ".pyc",
    ".pyd",
    ".pyo",
    ".sqlite",
    ".sqlite3",
    ".tmp",
}


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Generate docs/project_structure.md as a Markdown tree."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=PROJECT_ROOT,
        help="Repository root to scan.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Markdown file to write. Defaults to docs/project_structure.md.",
    )
    parser.add_argument(
        "--directories-only",
        action="store_true",
        help=(
            "List directories only. Use --output ../Thesis/"
            "short_project_structure.md for the thesis artifact."
        ),
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=None,
        help="Maximum tree depth to expand. Omit for the full tree.",
    )
    parser.add_argument(
        "--print",
        action="store_true",
        dest="print_to_stdout",
        help="Also print the generated Markdown to stdout.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with an error instead of writing when the document is stale.",
    )
    return parser.parse_args()


def should_skip_file(path: Path) -> bool:
    """Return whether a file should be omitted from the documentation tree."""

    name = path.name
    if name in EXCLUDED_FILE_NAMES:
        return True
    if name == ".env" or (name.startswith(".env.") and name != ".env.sample"):
        return True
    return path.suffix.lower() in EXCLUDED_SUFFIXES


def should_skip_directory(path: Path) -> bool:
    """Return whether a generated or local-only directory should be omitted."""

    return path.name in EXCLUDED_DIRECTORIES or any(
        path.name.endswith(suffix) for suffix in EXCLUDED_DIRECTORY_SUFFIXES
    )


def sorted_children(directory: Path) -> list[Path]:
    """Return documented children with non-empty directories listed first."""

    allowed_children = RESTRICTED_DIRECTORY_CHILDREN.get(
        (directory.parent.name, directory.name)
    )
    children: list[Path] = []
    for child in directory.iterdir():
        if allowed_children is not None and child.name not in allowed_children:
            continue
        if not child.is_symlink() and child.is_dir() and should_skip_directory(child):
            continue
        if (
            not child.is_symlink()
            and child.is_dir()
            and child.name not in OMITTED_DIRECTORY_NOTES
            and not sorted_children(child)
        ):
            continue
        if not child.is_symlink() and child.is_file() and should_skip_file(child):
            continue
        children.append(child)

    return sorted(
        children,
        key=lambda child: (
            not (child.is_dir() and not child.is_symlink()),
            child.name.casefold(),
        ),
    )


def format_entry(path: Path) -> str:
    """Format one tree entry."""

    if path.is_symlink():
        return f"{path.name}@ (symbolic link; not expanded)"
    if not path.is_dir():
        return path.name

    note = OMITTED_DIRECTORY_NOTES.get(path.name)
    if note:
        return f"{path.name}/ ({note})"
    return f"{path.name}/"


def append_tree_lines(
    lines: list[str],
    directory: Path,
    prefix: str = "",
    depth: int = 0,
    max_depth: int | None = None,
    directories_only: bool = False,
) -> None:
    """Append ASCII tree lines for a directory."""

    if max_depth is not None and depth >= max_depth:
        return

    children = sorted_children(directory)
    if directories_only:
        children = [
            child
            for child in children
            if not child.is_symlink() and child.is_dir()
        ]
    for index, child in enumerate(children):
        is_last = index == len(children) - 1
        branch = "`-- " if is_last else "|-- "
        lines.append(f"{prefix}{branch}{format_entry(child)}")

        if (
            not child.is_symlink()
            and child.is_dir()
            and child.name not in OMITTED_DIRECTORY_NOTES
        ):
            extension = "    " if is_last else "|   "
            append_tree_lines(
                lines,
                child,
                prefix + extension,
                depth + 1,
                max_depth,
                directories_only,
            )


def build_tree(
    root: Path,
    max_depth: int | None,
    directories_only: bool = False,
) -> str:
    """Build the repository tree as a plain-text block."""

    lines = [f"{root.name}/"]
    append_tree_lines(
        lines,
        root,
        max_depth=max_depth,
        directories_only=directories_only,
    )
    return "\n".join(lines)


def build_markdown(
    root: Path,
    max_depth: int | None,
    directories_only: bool = False,
) -> str:
    """Build the complete Markdown document."""

    tree = build_tree(root, max_depth, directories_only=directories_only)
    if directories_only:
        directory_scope = "Directory tree only."
        if max_depth is not None:
            directory_scope += f" Maximum depth: {max_depth}."
        title = "# Short Project Structure"
        scope_lines = [
            directory_scope,
            "Omitted: local environments, Git internals, caches, raw data,",
            "generated outputs, and common binary/cache artifacts.",
        ]
        tree_lines = [tree]
    else:
        depth_note = "Full tree" if max_depth is None else f"Maximum depth: {max_depth}"
        title = "# Project Structure"
        scope_lines = [
            f"{depth_note}. Omitted: local environments, Git internals, caches, raw data,",
            "generated outputs, and common binary/cache artifacts.",
        ]
        tree_lines = ["```text", tree, "```"]

    return "\n".join(
        [
            title,
            "",
            *scope_lines,
            "",
            *tree_lines,
            "",
        ]
    )


def main() -> None:
    """Generate and write the Markdown project structure document."""

    args = parse_args()
    if args.max_depth is not None and args.max_depth < 0:
        raise ValueError("--max-depth must be 0 or greater")
    if args.directories_only and args.output is None:
        raise ValueError(
            "--directories-only requires --output; for the thesis artifact use "
            "--output ../Thesis/short_project_structure.md"
        )

    root = args.root.resolve()
    output_path = args.output or DEFAULT_OUTPUT_PATH
    if not output_path.is_absolute():
        output_path = root / output_path

    if not args.check:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.touch(exist_ok=True)

    markdown = build_markdown(
        root,
        args.max_depth,
        directories_only=args.directories_only,
    )

    try:
        relative_output = output_path.relative_to(root)
    except ValueError:
        relative_output = output_path

    if args.check:
        if not output_path.is_file():
            raise SystemExit(f"Missing generated document: {relative_output}")
        if output_path.read_bytes() != markdown.encode("utf-8"):
            raise SystemExit(
                f"Out-of-date generated document: {relative_output}. "
                "Run the generator without --check."
            )
        print(f"Current: {relative_output}")
    else:
        output_path.write_text(markdown, encoding="utf-8", newline="\n")
        print(f"Wrote {relative_output}")

    if args.print_to_stdout:
        print()
        print(markdown, end="")


if __name__ == "__main__":
    main()
