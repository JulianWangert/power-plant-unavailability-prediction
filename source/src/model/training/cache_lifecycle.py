"""Safe lifecycle helpers for bounded per-target training caches."""

from __future__ import annotations

from collections.abc import Sequence
import os
from pathlib import Path
import shutil

from model.data_io.contracts import validate_information_set
from model.output_paths import path_slug, target_slug


TARGET_CACHE_PATH_DEPTH = 5


def _resolved_cache_root(cache_root: Path) -> Path:
    resolved_root = Path(cache_root).resolve()
    if resolved_root == Path(resolved_root.anchor):
        raise ValueError("The filesystem root cannot be used as a model cache root.")
    return resolved_root


def _absolute_path(path: Path) -> Path:
    return Path(os.path.abspath(path))


def _validate_target_cache_directory(cache_root: Path, directory: Path) -> Path:
    resolved_root = _resolved_cache_root(cache_root)
    absolute_directory = _absolute_path(Path(directory))
    try:
        relative_directory = absolute_directory.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError(
            f"Target cache directory must be below cache root '{resolved_root}': "
            f"{absolute_directory}"
        ) from error

    if len(relative_directory.parts) != TARGET_CACHE_PATH_DEPTH:
        raise ValueError(
            "Target cache directory must have the exact layout "
            "<cache-root>/<information-set>/<model-family>/<profile>/"
            f"<split>/<target>: {absolute_directory}"
        )

    information_set, *slug_parts = relative_directory.parts
    validate_information_set(information_set)
    if any(path_slug(part) != part for part in slug_parts):
        raise ValueError(
            f"Target cache path contains a non-normalized segment: "
            f"{absolute_directory}"
        )

    current_path = resolved_root
    for part in relative_directory.parts:
        current_path /= part
        if current_path.is_symlink():
            resolved_link = current_path.resolve(strict=False)
            try:
                resolved_link.relative_to(resolved_root)
            except ValueError as error:
                raise ValueError(
                    "Target cache path escapes the cache root through symlink "
                    f"'{current_path}' -> '{resolved_link}'."
                ) from error
            raise ValueError(
                "Symlinks are not supported inside a target cache path: "
                f"{current_path}"
            )

    resolved_directory = absolute_directory.resolve(strict=False)
    try:
        resolved_directory.relative_to(resolved_root)
    except ValueError as error:
        raise ValueError(
            f"Target cache directory resolves outside cache root '{resolved_root}': "
            f"{absolute_directory}"
        ) from error

    if absolute_directory.exists() and not absolute_directory.is_dir():
        raise NotADirectoryError(
            f"Target cache path is not a directory: {absolute_directory}"
        )
    return absolute_directory


def target_cache_directories(
    cache_root: Path,
    *,
    information_set: str,
    model_family: str,
    model_profiles: Sequence[str],
    split_strategies: Sequence[str],
    target_column: str,
) -> tuple[Path, ...]:
    """Return exact per-target cache directories for one launcher phase.

    The returned paths cover the Cartesian product of profiles and split
    strategies. Run-variant and shared cache scopes remain below or outside
    these paths, so deleting a returned directory removes all large variants
    for that target without touching ``shared_statistics``.

    Args:
        cache_root: Explicit model cache root.
        information_set: Valid model information-set identifier.
        model_family: Model-family path identity.
        model_profiles: Model profiles included in the target phase.
        split_strategies: Split strategies included in the target phase.
        target_column: Source target column whose normalized cache is returned.

    Returns:
        Unique, validated target cache directories in profile/split order.
    """

    resolved_root = _resolved_cache_root(cache_root)
    validated_information_set = validate_information_set(information_set)
    directories: list[Path] = []
    seen: set[Path] = set()
    for model_profile in model_profiles:
        for split_strategy in split_strategies:
            candidate = (
                resolved_root
                / validated_information_set
                / path_slug(model_family)
                / path_slug(model_profile)
                / path_slug(split_strategy)
                / target_slug(target_column)
            )
            validated_candidate = _validate_target_cache_directory(
                resolved_root,
                candidate,
            )
            if validated_candidate not in seen:
                directories.append(validated_candidate)
                seen.add(validated_candidate)
    return tuple(directories)


def delete_target_cache_directories(
    cache_root: Path,
    directories: Sequence[Path],
) -> tuple[Path, ...]:
    """Delete validated per-target cache directories below one cache root.

    All supplied paths are validated before the first deletion. Missing target
    directories are ignored, which keeps resumed and partially cached launcher
    runs idempotent.

    Args:
        cache_root: Explicit model cache root that bounds every deletion.
        directories: Exact per-target directories to remove.

    Returns:
        Existing target cache directories that were removed, in input order.
    """

    resolved_root = _resolved_cache_root(cache_root)
    validated_directories: list[Path] = []
    seen: set[Path] = set()
    for directory in directories:
        validated_directory = _validate_target_cache_directory(
            resolved_root,
            Path(directory),
        )
        if validated_directory not in seen:
            validated_directories.append(validated_directory)
            seen.add(validated_directory)

    removed_directories: list[Path] = []
    for directory in validated_directories:
        if not directory.exists():
            continue
        _validate_target_cache_directory(resolved_root, directory)
        shutil.rmtree(directory)
        removed_directories.append(directory)
    return tuple(removed_directories)


__all__ = [
    "delete_target_cache_directories",
    "target_cache_directories",
]
