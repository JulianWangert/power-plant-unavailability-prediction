"""Cross-process coordination for LightGBM GPU fits."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import sys
import tempfile
import time
from typing import BinaryIO


LIGHTGBM_GPU_LOCK_PATH_ENV = "LIGHTGBM_GPU_LOCK_PATH"
GPU_LOCK_POLL_SECONDS = 1.0


def lightgbm_gpu_lock_path() -> Path:
    """Return the process-shared lock path used for LightGBM GPU fits."""

    configured_path = os.environ.get(LIGHTGBM_GPU_LOCK_PATH_ENV)
    if configured_path:
        return Path(configured_path)
    return Path(tempfile.gettempdir()) / "power-plant-unavailability-lightgbm-gpu.lock"


def _prepare_windows_lock_file(lock_file: BinaryIO) -> None:
    lock_file.seek(0, os.SEEK_END)
    if lock_file.tell() == 0:
        lock_file.write(b"\0")
        lock_file.flush()
    lock_file.seek(0)


def _try_acquire_file_lock(lock_file: BinaryIO) -> bool:
    if os.name == "nt":
        import msvcrt

        _prepare_windows_lock_file(lock_file)
        try:
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                return False
            raise
        return True

    import fcntl

    try:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


def _release_file_lock(lock_file: BinaryIO) -> None:
    if os.name == "nt":
        import msvcrt

        lock_file.seek(0)
        msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
        return

    import fcntl

    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


@contextmanager
def exclusive_lightgbm_gpu_fit(
    *,
    requested_device_type: str,
    target_column: str,
) -> Iterator[None]:
    """Serialize GPU fits across training processes on the same host.

    CPU fits bypass the lock. Operating-system locks are released automatically
    when a process exits, so a persistent lock file does not become stale.
    """

    if requested_device_type == "cpu":
        yield
        return

    lock_path = lightgbm_gpu_lock_path()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as lock_file:
        waited = False
        while not _try_acquire_file_lock(lock_file):
            if not waited:
                print(
                    "Waiting for exclusive LightGBM GPU access: "
                    f"target={target_column}, lock={lock_path}",
                    file=sys.stderr,
                    flush=True,
                )
                waited = True
            time.sleep(GPU_LOCK_POLL_SECONDS)
        if waited:
            print(
                f"Acquired exclusive LightGBM GPU access: target={target_column}",
                file=sys.stderr,
                flush=True,
            )
        try:
            yield
        finally:
            _release_file_lock(lock_file)
