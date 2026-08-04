from __future__ import annotations

from pathlib import Path

import pytest

from model.training.cache_lifecycle import (
    delete_target_cache_directories,
    target_cache_directories,
)
from model.training.common import model_cache_root


TARGET_COLUMN = "new_unplanned_outage_start_next_0_1h"


def test_model_cache_root_accepts_explicit_project_and_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODEL_CACHE_ROOT", "/ignored/process/cache")

    assert model_cache_root(
        project_root=tmp_path,
        environment={"MODEL_CACHE_ROOT": "runtime/model-cache"},
    ) == tmp_path / "runtime/model-cache"
    assert model_cache_root(project_root=tmp_path, environment={}) == (
        tmp_path / "outputs/model/cache"
    )


def test_target_cache_directories_cover_profiles_and_splits(
    tmp_path: Path,
) -> None:
    cache_root = tmp_path / "cache"

    directories = target_cache_directories(
        cache_root,
        information_set="known_at_t",
        model_family="logistic_regression",
        model_profiles=("baseline", "smard"),
        split_strategies=("time", "resource_group"),
        target_column=TARGET_COLUMN,
    )

    assert directories == (
        cache_root
        / "known_at_t/logistic_regression/baseline/time/"
        "outage_start_next_0_1h",
        cache_root
        / "known_at_t/logistic_regression/baseline/resource_group/"
        "outage_start_next_0_1h",
        cache_root
        / "known_at_t/logistic_regression/smard/time/"
        "outage_start_next_0_1h",
        cache_root
        / "known_at_t/logistic_regression/smard/resource_group/"
        "outage_start_next_0_1h",
    )


def test_delete_target_cache_directories_removes_only_target_scopes(
    tmp_path: Path,
) -> None:
    cache_root = tmp_path / "cache"
    directories = target_cache_directories(
        cache_root,
        information_set="known_at_t",
        model_family="lightgbm",
        model_profiles=("baseline", "smard"),
        split_strategies=("time",),
        target_column=TARGET_COLUMN,
    )
    for directory in directories:
        (directory / "dataset").mkdir(parents=True)
        (directory / "dataset/cache.bin").write_bytes(b"cache")
    sibling_target = (
        cache_root
        / "known_at_t/lightgbm/baseline/time/outage_start_next_1_2h/dataset"
    )
    sibling_target.mkdir(parents=True)
    shared_statistics = cache_root / "shared_statistics/logistic_regression/source"
    shared_statistics.mkdir(parents=True)

    removed = delete_target_cache_directories(cache_root, directories)

    assert removed == directories
    assert all(not directory.exists() for directory in directories)
    assert sibling_target.is_dir()
    assert shared_statistics.is_dir()


def test_delete_target_cache_directories_ignores_missing_and_deduplicates(
    tmp_path: Path,
) -> None:
    cache_root = tmp_path / "cache"
    directory = target_cache_directories(
        cache_root,
        information_set="known_futures",
        model_family="logistic_regression",
        model_profiles=("baseline",),
        split_strategies=("time",),
        target_column=TARGET_COLUMN,
    )[0]

    assert delete_target_cache_directories(
        cache_root,
        (directory, directory),
    ) == ()


def test_delete_target_cache_directories_validates_all_paths_before_deleting(
    tmp_path: Path,
) -> None:
    cache_root = tmp_path / "cache"
    valid_directory = target_cache_directories(
        cache_root,
        information_set="known_at_t",
        model_family="lightgbm",
        model_profiles=("baseline",),
        split_strategies=("time",),
        target_column=TARGET_COLUMN,
    )[0]
    valid_directory.mkdir(parents=True)

    with pytest.raises(ValueError, match="must be below cache root"):
        delete_target_cache_directories(
            cache_root,
            (valid_directory, tmp_path / "outside"),
        )

    assert valid_directory.is_dir()


@pytest.mark.parametrize(
    "relative_path",
    (
        "shared_statistics/logistic_regression/source/profile/split",
        "known_at_t/lightgbm/baseline/time",
        "known_at_t/lightgbm/baseline/time/target/default",
    ),
)
def test_delete_target_cache_directories_rejects_non_target_scopes(
    tmp_path: Path,
    relative_path: str,
) -> None:
    cache_root = tmp_path / "cache"

    with pytest.raises(ValueError):
        delete_target_cache_directories(
            cache_root,
            (cache_root / relative_path,),
        )


def test_delete_target_cache_directories_rejects_symlink_escape(
    tmp_path: Path,
) -> None:
    cache_root = tmp_path / "cache"
    outside = tmp_path / "outside"
    outside.mkdir()
    information_set_link = cache_root / "known_at_t"
    information_set_link.parent.mkdir()
    try:
        information_set_link.symlink_to(outside, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"Directory symlinks are unavailable: {error}")
    escaped_target = (
        information_set_link
        / "lightgbm/baseline/time/outage_start_next_0_1h"
    )

    with pytest.raises(ValueError, match="escapes the cache root through symlink"):
        delete_target_cache_directories(cache_root, (escaped_target,))

    assert outside.is_dir()


def test_delete_target_cache_directories_rejects_files(
    tmp_path: Path,
) -> None:
    cache_root = tmp_path / "cache"
    directory = target_cache_directories(
        cache_root,
        information_set="known_at_t",
        model_family="lightgbm",
        model_profiles=("baseline",),
        split_strategies=("time",),
        target_column=TARGET_COLUMN,
    )[0]
    directory.parent.mkdir(parents=True)
    directory.write_text("not a directory", encoding="utf-8")

    with pytest.raises(NotADirectoryError, match="not a directory"):
        delete_target_cache_directories(cache_root, (directory,))
