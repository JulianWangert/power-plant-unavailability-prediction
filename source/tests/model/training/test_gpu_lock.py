from pathlib import Path

import pytest

from model.training import gpu_lock


def test_cpu_fit_bypasses_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        gpu_lock,
        "_try_acquire_file_lock",
        lambda lock_file: (_ for _ in ()).throw(AssertionError("lock used")),
    )

    with gpu_lock.exclusive_lightgbm_gpu_fit(
        requested_device_type="cpu",
        target_column="target",
    ):
        pass


def test_gpu_fit_waits_for_process_lock(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    lock_attempts = iter((False, True))
    released = []
    monkeypatch.setenv(
        gpu_lock.LIGHTGBM_GPU_LOCK_PATH_ENV,
        str(tmp_path / "gpu.lock"),
    )
    monkeypatch.setattr(
        gpu_lock,
        "_try_acquire_file_lock",
        lambda lock_file: next(lock_attempts),
    )
    monkeypatch.setattr(
        gpu_lock,
        "_release_file_lock",
        lambda lock_file: released.append(lock_file.fileno()),
    )
    monkeypatch.setattr(gpu_lock.time, "sleep", lambda seconds: None)

    with gpu_lock.exclusive_lightgbm_gpu_fit(
        requested_device_type="gpu",
        target_column="target",
    ):
        assert released == []

    stderr = capsys.readouterr().err
    assert "Waiting for exclusive LightGBM GPU access" in stderr
    assert "Acquired exclusive LightGBM GPU access" in stderr
    assert len(released) == 1


def test_gpu_lock_is_exclusive_across_open_file_handles(tmp_path: Path) -> None:
    lock_path = tmp_path / "gpu.lock"
    with lock_path.open("a+b") as first_lock, lock_path.open("a+b") as second_lock:
        assert gpu_lock._try_acquire_file_lock(first_lock)
        assert not gpu_lock._try_acquire_file_lock(second_lock)

        gpu_lock._release_file_lock(first_lock)
        assert gpu_lock._try_acquire_file_lock(second_lock)
        gpu_lock._release_file_lock(second_lock)
