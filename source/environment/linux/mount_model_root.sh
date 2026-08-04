#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"
TARGET_DIR="${PROJECT_ROOT}/outputs/model"
DEFAULT_WSL_SOURCE="/mnt/d/bachelor_project_model"
DATA_IO_DIR_NAME="data_io"
CACHE_DIR_NAME="cache"

usage() {
  cat <<EOF
Usage:
  mount_model_root.sh mount [SOURCE]
  mount_model_root.sh status
  mount_model_root.sh unmount

Bind-mount the complete model storage root SOURCE at:
  ${TARGET_DIR}

SOURCE precedence:
  1. Positional SOURCE argument
  2. MODEL_STORAGE_DIR
  3. Existing WSL default:
     ${DEFAULT_WSL_SOURCE}

SOURCE must be an existing absolute directory. The script creates real
${DATA_IO_DIR_NAME}/ and ${CACHE_DIR_NAME}/ subdirectories below SOURCE when
needed. The target must be empty unless it already resolves to SOURCE. Mounts
are session-local and must be recreated after a reboot unless the host
configures an equivalent persistent mount.
EOF
}

fail() {
  echo "error: $*" >&2
  exit 1
}

require_command() {
  command -v "$1" >/dev/null 2>&1 || fail "Required command is unavailable: $1"
}

run_privileged() {
  if [[ "${EUID}" -eq 0 ]]; then
    "$@"
    return
  fi

  require_command sudo
  sudo "$@"
}

unresolved_target_link() {
  [[ -L "${TARGET_DIR}" && ! -e "${TARGET_DIR}" ]]
}

unresolved_target_message() {
  cat <<EOF
Model output target is an unresolved symbolic link or Windows junction:
  ${TARGET_DIR}
No mount operation was attempted. Repair or remove only this repository-side
link from Windows, verify that its external target still exists, then create a
real Linux directory at outputs/model before using this bind-mount helper.
EOF
}

show_status() {
  if unresolved_target_link; then
    unresolved_target_message
    return
  fi

  if [[ ! -e "${TARGET_DIR}" ]]; then
    echo "Model output target does not exist: ${TARGET_DIR}"
    return
  fi

  if mountpoint -q -- "${TARGET_DIR}"; then
    echo "Model output root is mounted:"
    findmnt --mountpoint "${TARGET_DIR}"
    return
  fi

  echo "Model output root is not a bind mount: ${TARGET_DIR}"
  echo "Resolved target: $(realpath -e -- "${TARGET_DIR}")"
}

resolve_source() {
  local explicit_source="${1:-}"
  local source_dir

  if [[ -n "${explicit_source}" ]]; then
    source_dir="${explicit_source}"
  elif [[ -n "${MODEL_STORAGE_DIR:-}" ]]; then
    source_dir="${MODEL_STORAGE_DIR}"
  elif [[ -n "${MODEL_DATA_IO_STORAGE_DIR:-}" ]]; then
    fail "MODEL_DATA_IO_STORAGE_DIR belongs to the data_io-only layout; set MODEL_STORAGE_DIR to the complete model storage root instead."
  elif [[ -d "${DEFAULT_WSL_SOURCE}" ]]; then
    source_dir="${DEFAULT_WSL_SOURCE}"
  else
    fail "No source directory supplied. Pass SOURCE or set MODEL_STORAGE_DIR."
  fi

  [[ "${source_dir}" == /* ]] || fail "SOURCE must be an absolute path: ${source_dir}"
  [[ -d "${source_dir}" ]] || fail "SOURCE is not an existing directory: ${source_dir}"
  realpath -e -- "${source_dir}"
}

ensure_source_layout() {
  local source_dir="$1"
  local required_dir

  for required_dir in \
    "${source_dir}/${DATA_IO_DIR_NAME}" \
    "${source_dir}/${CACHE_DIR_NAME}"; do
    [[ ! -L "${required_dir}" ]] || fail "Model storage subdirectory must not be a symbolic link: ${required_dir}"
    mkdir -p -- "${required_dir}" || fail "Could not create model storage subdirectory: ${required_dir}"
    [[ -d "${required_dir}" ]] || fail "Model storage path is not a directory: ${required_dir}"
  done
}

mount_model_root() {
  local source_dir
  local resolved_target
  local first_target_entry

  if unresolved_target_link; then
    unresolved_target_message >&2
    fail "Refusing to replace or follow the unresolved model output link."
  fi

  source_dir="$(resolve_source "${1:-}")"
  ensure_source_layout "${source_dir}"
  mkdir -p -- "$(dirname -- "${TARGET_DIR}")" "${TARGET_DIR}"

  if mountpoint -q -- "${TARGET_DIR}"; then
    echo "Model output root is already mounted; no changes made."
    findmnt --mountpoint "${TARGET_DIR}"
    return
  fi

  resolved_target="$(realpath -e -- "${TARGET_DIR}")"
  if [[ "${resolved_target}" == "${source_dir}" ]]; then
    echo "Model data target already resolves to the requested source: ${source_dir}"
    return
  fi

  if [[ -L "${TARGET_DIR}" ]]; then
    fail "Target is a symbolic link to another location: ${resolved_target}"
  fi

  case "${source_dir}/" in
    "${resolved_target}/"*)
      fail "SOURCE must not be located inside the model output target."
      ;;
  esac
  case "${resolved_target}/" in
    "${source_dir}/"*)
      fail "Model output target must not be located inside SOURCE."
      ;;
  esac

  first_target_entry="$(find "${TARGET_DIR}" -mindepth 1 -maxdepth 1 -print -quit)"
  if [[ -n "${first_target_entry}" ]]; then
    fail "Target is not empty; refusing to hide existing data: ${TARGET_DIR}"
  fi

  run_privileged mount --bind "${source_dir}" "${TARGET_DIR}"
  mountpoint -q -- "${TARGET_DIR}" || fail "Bind mount did not become active."
  echo "Mounted complete model storage:"
  echo "  source: ${source_dir}"
  echo "  target: ${TARGET_DIR}"
  echo "  data:   ${TARGET_DIR}/${DATA_IO_DIR_NAME}"
  echo "  cache:  ${TARGET_DIR}/${CACHE_DIR_NAME}"
}

unmount_model_root() {
  if unresolved_target_link; then
    unresolved_target_message
    echo "Model output root is not mounted; no changes made: ${TARGET_DIR}"
    return
  fi

  if [[ ! -e "${TARGET_DIR}" ]] || ! mountpoint -q -- "${TARGET_DIR}"; then
    echo "Model output root is not mounted; no changes made: ${TARGET_DIR}"
    return
  fi

  run_privileged umount "${TARGET_DIR}"
  if mountpoint -q -- "${TARGET_DIR}"; then
    fail "Model output root remains mounted: ${TARGET_DIR}"
  fi
  echo "Unmounted complete model storage: ${TARGET_DIR}"
}

action="${1:-}"
case "${action}" in
  --help|-h|help)
    usage
    exit 0
    ;;
  mount)
    [[ "$#" -le 2 ]] || fail "mount accepts at most one SOURCE argument."
    ;;
  status|unmount)
    [[ "$#" -eq 1 ]] || fail "${action} does not accept additional arguments."
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac

[[ "$(uname -s)" == "Linux" ]] || fail "This script supports Linux and WSL only."
require_command realpath
require_command mountpoint
require_command findmnt

case "${action}" in
  mount)
    mount_model_root "${2:-}"
    ;;
  status)
    show_status
    ;;
  unmount)
    unmount_model_root
    ;;
esac
