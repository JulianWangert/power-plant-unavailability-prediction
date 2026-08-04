#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
VENV_DIR="${PROJECT_ROOT}/.venv"
LOCK_FILE="${SCRIPT_DIR}/pylock.toml"
LOCK_OUTPUT="pylock.toml"
PYTHON_VERSION="${PYTHON_VERSION:-3.14}"
LINUX_PLATFORM="${LINUX_PLATFORM:-x86_64-manylinux_2_39}"

refresh_lock=0
lock_only=0
recreate=0

usage() {
  cat <<'EOF'
Usage: setup.sh [--refresh-lock] [--lock-only] [--recreate]

  --refresh-lock  Regenerate pylock.toml before installing.
  --lock-only     Regenerate pylock.toml and exit.
  --recreate      Remove a verified .venv environment before rebuilding.

PYTHON_VERSION defaults to 3.14.
LINUX_PLATFORM defaults to x86_64-manylinux_2_39 for AMD XGBoost.
EOF
}

for argument in "$@"; do
  case "${argument}" in
    --refresh-lock)
      refresh_lock=1
      ;;
    --lock-only)
      refresh_lock=1
      lock_only=1
      ;;
    --recreate)
      recreate=1
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: ${argument}" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if ! command -v uv >/dev/null 2>&1; then
  echo "uv is required. Install it and ensure that uv is available on PATH." >&2
  exit 1
fi

if [[ "${refresh_lock}" == "1" ]]; then
  (
    cd "${SCRIPT_DIR}"
    uv pip compile \
      --group linux \
      --python-platform "${LINUX_PLATFORM}" \
      --python-version "${PYTHON_VERSION}" \
      --output-file "${LOCK_OUTPUT}"
  )
fi

if [[ "${lock_only}" == "1" ]]; then
  echo "Wrote ${LOCK_FILE}"
  exit 0
fi

if [[ ! -f "${LOCK_FILE}" ]]; then
  echo "Missing lock file: ${LOCK_FILE}" >&2
  echo "Run $0 --lock-only first." >&2
  exit 1
fi

cd "${PROJECT_ROOT}"

if [[ "${recreate}" == "1" && -e "${VENV_DIR}" ]]; then
  if [[ "${VENV_DIR}" != "${PROJECT_ROOT}/.venv" || ! -f "${VENV_DIR}/pyvenv.cfg" ]]; then
    echo "Refusing to remove a directory that is not the project .venv: ${VENV_DIR}" >&2
    exit 1
  fi
  rm -rf -- "${VENV_DIR}"
fi

if [[ ! -e "${VENV_DIR}" ]]; then
  uv venv --python "${PYTHON_VERSION}" "${VENV_DIR}"
fi

if [[ ! -f "${VENV_DIR}/pyvenv.cfg" || ! -x "${VENV_DIR}/bin/python" ]]; then
  echo "Environment path is not a Linux virtual environment: ${VENV_DIR}" >&2
  exit 1
fi

if [[ ! -f "${VENV_DIR}/bin/activate" ]] || ! (
  source "${VENV_DIR}/bin/activate"
  [[ "${VIRTUAL_ENV:-}" == "${VENV_DIR}" ]]
  [[ "$(command -v python)" == "${VENV_DIR}/bin/python" ]]
); then
  echo "The project .venv is stale or was moved: ${VENV_DIR}" >&2
  echo "Re-run with --recreate after all processes using it have stopped." >&2
  exit 1
fi

# Reinstall both model providers because alternative wheels share and may have
# overwritten their import namespaces in an existing environment.
uv pip sync \
  --python "${VENV_DIR}/bin/python" \
  --reinstall-package lightgbm \
  --reinstall-package amd-xgboost \
  "${LOCK_FILE}"
# The root metadata describes the default install. Keep this ROCm profile
# authoritative instead of resolving its intentionally different dependencies.
uv pip install --python "${VENV_DIR}/bin/python" --no-deps --editable "${PROJECT_ROOT}"

"${VENV_DIR}/bin/python" "${SCRIPT_DIR}/verify_environment.py" \
  --lock-file "${LOCK_FILE}" \
  --project-root "${PROJECT_ROOT}" \
  --venv "${VENV_DIR}"

echo "Linux environment ready: ${VENV_DIR}"
echo "Activate it with: source ${VENV_DIR}/bin/activate"
