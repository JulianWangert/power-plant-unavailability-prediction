# Platform Environments

This directory contains the reproducible, platform-specific development and
training environments. The repository root `pyproject.toml` remains the normal
installable project definition; the profiles here describe the complete managed
environments and may intentionally differ from it.

The generated [project structure](../docs/project_structure.md) lists the
current platform profiles, setup scripts, verification helpers, and storage
mount helper without maintaining a second directory tree here.

## Sources of Truth

- Root `pyproject.toml`: package metadata and the platform-neutral dependency
  contract for a regular installation. LightGBM is intentionally not a root
  dependency.
- `windows/pyproject.toml`: complete package input for the managed Windows
  resolver. It mirrors the root runtime and development requirements, may add
  Windows-only tools, and contains no LightGBM distribution.
- `linux/pyproject.toml`: complete package input for the managed Linux training
  environment. It is the sole LightGBM training profile and also includes AMD
  ROCm XGBoost.
- `pylock.toml`: generated resolver output. Never edit a lock file manually.

When a dependency applies to a regular installation and a managed platform,
update the root file and the affected platform profile, then regenerate its
lock. Platform-only changes belong only in the corresponding profile.

## Windows (Conda)

Requirements: Conda and `uv` on `PATH`.

```powershell
# Build or update the environment from the existing lock
.\environment\windows\setup.cmd

# Regenerate only the lock
.\environment\windows\setup.cmd --lock-only

# Regenerate the lock and immediately update the environment
.\environment\windows\setup.cmd --refresh-lock

# Remove the verified .conda environment and rebuild it
.\environment\windows\setup.cmd --recreate
```

The script creates `.conda` in the repository root, synchronizes its Python
distributions exactly to `windows/pylock.toml`, and then installs only this
project in editable mode with dependency resolution disabled. Ordinary setup
runs therefore remove stale or lock-external Python distributions, including an
editable project installation left by an earlier checkout. Use `--recreate`
only when the Conda environment itself is damaged or has moved, and never while
a training or inference process is using `.conda`.

The Windows profile does not install LightGBM. All reported LightGBM runs use
the managed Linux training profile.

## Linux (`venv` with ROCm)

Requirements for the intended GPU path are `uv`, a compatible ROCm
installation, a working host OpenCL runtime and ICD that expose the selected GPU,
and a host compatible with the selected wheel platform. LightGBM automatically
retries on CPU when GPU fitting fails; set `LIGHTGBM_DEVICE_TYPE=cpu` to select
that backend deliberately when no OpenCL device is available.

```bash
# Build or update the environment from the existing lock
bash environment/linux/setup.sh

# Regenerate only the lock
bash environment/linux/setup.sh --lock-only

# Regenerate the lock and immediately update the environment
bash environment/linux/setup.sh --refresh-lock

# Remove the verified .venv environment and rebuild it
bash environment/linux/setup.sh --recreate
```

`PYTHON_VERSION` defaults to `3.14`. `LINUX_PLATFORM` defaults to
`x86_64-manylinux_2_39`, which is required by the selected AMD XGBoost wheel.
The script creates `.venv` in the repository root and synchronizes it exactly
to `linux/pylock.toml`, removing packages that are not part of the managed
profile. It force-reinstalls standard LightGBM and AMD XGBoost during that
synchronization because alternative provider wheels can overlap their import
namespaces. The project is then installed editable with `--no-deps` so that the
Linux profile remains authoritative and the root dependency set does not
replace these packages. LightGBM uses the host OpenCL runtime for Radeon GPU
training, while XGBoost uses the AMD ROCm wheel.

After installation, `verify_environment.py` checks the provider versions
against the lock, rejects the unsupported AMD LightGBM wheel, standard XGBoost,
and stale `bachelor-projekt` metadata, validates the editable project source,
and confirms the imported modules and native-library RECORD hashes belong to
the target `.venv`. It also rejects missing, version-mismatched, duplicate, or
lock-external distributions. Setup fails if any postcondition is not met.

Use `--recreate` after moving the repository or when the environment is
damaged. The setup script rejects an activation script that still points to
another location. Never recreate the environment while a training or inference
process is using `.venv`.

`--lock-only` only regenerates the platform lock. `--refresh-lock` regenerates
the lock and then updates the environment. `--recreate` removes only a verified
project environment before rebuilding it.

## Windows model storage

The local Windows setup stores the complete model output tree in
`D:\bachelor_project_model`. The stable repository path `outputs/model` is a
directory junction to that root. `data_io` and `cache` are real subdirectories
below it, alongside durable runs, summaries, and training logs. Cache entries
are grouped below `cache/<information_set>/`, while shared dataset statistics
live below `cache/shared_statistics/`. LightGBM stores run-independent native
data below
`cache/<information_set>/lightgbm/<profile>/<split>/<target>/dataset/` and
contract-keyed Optuna frames below the sibling `tuning/` directory. Exporters
and model commands therefore keep using the same project-relative paths on
every machine.

If the junction must be recreated, first remove only the old junction or a
verified empty repository target so that `outputs/model` no longer exists,
then run PowerShell from the project root:

```powershell
New-Item -ItemType Directory -Force `
  -Path 'D:\bachelor_project_model\data_io', `
        'D:\bachelor_project_model\cache'
New-Item -ItemType Junction `
  -Path 'outputs/model' `
  -Target 'D:\bachelor_project_model'
```

## Linux/WSL model storage

The model pipeline keeps its complete project-facing output root at
`outputs/model`. The Linux helper bind-mounts one external model-storage root
there. Its `data_io` and `cache` directories are real subdirectories, matching
the Windows layout:

```bash
# WSL: uses /mnt/d/bachelor_project_model
bash environment/linux/mount_model_root.sh mount

# Native Linux or a different WSL volume
bash environment/linux/mount_model_root.sh mount /absolute/model/storage/root

# The environment-variable form is equivalent
MODEL_STORAGE_DIR=/absolute/model/storage/root \
  bash environment/linux/mount_model_root.sh mount

bash environment/linux/mount_model_root.sh status
bash environment/linux/mount_model_root.sh unmount
```

The source root must already exist. The script creates its real `data_io` and
`cache` subdirectories when needed, refuses to cover a non-empty unmounted
target, uses `sudo` only for `mount --bind` or `umount`, and leaves the project
target directory in place after unmounting. The mount is session-local; rerun
the command after rebooting or configure an equivalent host-level persistent
mount deliberately.

`outputs/model` must be a real Linux directory before mounting. A Windows
directory junction can appear in WSL as an unresolved symbolic link when its
target drive/path is unavailable. The helper detects that state before calling
`mkdir`, `mount`, or `umount` and reports how to repair the repository-side
junction from Windows; it never removes the link or its external target.
