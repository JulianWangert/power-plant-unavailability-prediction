#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"

cd "${PROJECT_ROOT}"

if [[ -z "${PYTHON_BIN:-}" ]]; then
  if [[ -x "${PROJECT_ROOT}/.venv/bin/python" ]]; then
    PYTHON_BIN="${PROJECT_ROOT}/.venv/bin/python"
  elif [[ -x "${PROJECT_ROOT}/.conda/python.exe" ]]; then
    PYTHON_BIN="${PROJECT_ROOT}/.conda/python.exe"
  else
    PYTHON_BIN="python"
  fi
fi

export PYTHON_BIN
export PYTHONUNBUFFERED=1
export PYTHONPATH="${PROJECT_ROOT}/src${PYTHONPATH:+:${PYTHONPATH}}"
export MPLCONFIGDIR="${MPLCONFIGDIR:-${PROJECT_ROOT}/outputs/model/.matplotlib}"

BASE_RUN_ID="${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)-lightgbm}"
BASE_LOG_DIR="${LOG_DIR:-${PROJECT_ROOT}/outputs/model/training_logs/${BASE_RUN_ID}}"
SKIP_COMPLETED_MODELS="${SKIP_COMPLETED_MODELS:-1}"
LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS="${LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS:-0}"

export LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS

run_orchestrator() {
  "${PYTHON_BIN}" -m model.training.orchestrator "$@"
}

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  exec "${PYTHON_BIN}" -m model.training.orchestrator "$@"
fi

run_standard_phase() {
  local information_set="$1"
  shift
  (
    export RUN_ID="${BASE_RUN_ID}-standard-${information_set//_/-}"
    export LOG_DIR="${BASE_LOG_DIR}/standard/${information_set}"
    export SKIP_COMPLETED_MODELS
    export MODEL_TRAINING_SEQUENCE="lightgbm_target_cache_bounded"
    export MODEL_INFORMATION_SETS="${information_set}"
    export MODEL_INFORMATION_SET_WORKERS="1"
    export MODEL_TYPES="baseline paired_baseline smard no_pegel_baseline"
    export LIGHTGBM_TARGET_GROUP="all"
    export LIGHTGBM_TARGETS=""
    export LIGHTGBM_DOWNSAMPLED="0"
    export LIGHTGBM_OPTUNA="0"
    export RUN_LIGHTGBM_TIME="1"
    export RUN_LIGHTGBM_RESOURCE_EIC="1"
    export RUN_LOGISTIC_TIME="0"
    export RUN_LOGISTIC_RESOURCE_EIC="0"
    export RUN_CURRENT_STATE_TIME="0"
    export RUN_CURRENT_STATE_RESOURCE_EIC="0"
    run_orchestrator "$@"
  )
}

run_calendar_history_phase() {
  local information_set="$1"
  shift
  (
    export RUN_ID="${BASE_RUN_ID}-calendar-history-${information_set//_/-}"
    export LOG_DIR="${BASE_LOG_DIR}/benchmark/calendar_history/${information_set}"
    export SKIP_COMPLETED_MODELS
    export MODEL_TRAINING_SEQUENCE="single"
    export MODEL_INFORMATION_SET="${information_set}"
    export MODEL_INFORMATION_SET_WORKERS="1"
    export MODEL_TYPES="calendar_history paired_calendar_history"
    export LIGHTGBM_TARGET_GROUP="start"
    export LIGHTGBM_TARGETS=""
    export LIGHTGBM_DOWNSAMPLED="0"
    export LIGHTGBM_OPTUNA="0"
    export RUN_LIGHTGBM_TIME="1"
    export RUN_LIGHTGBM_RESOURCE_EIC="1"
    export RUN_LOGISTIC_TIME="0"
    export RUN_LOGISTIC_RESOURCE_EIC="0"
    export RUN_CURRENT_STATE_TIME="0"
    export RUN_CURRENT_STATE_RESOURCE_EIC="0"
    run_orchestrator "$@"
  )
}

run_optuna_phase() {
  local sampling_variant="$1"
  local downsampled="$2"
  shift 2
  (
    export RUN_ID="${BASE_RUN_ID}-optuna-${sampling_variant//_/-}"
    export LOG_DIR="${BASE_LOG_DIR}/optuna/${sampling_variant}"
    export SKIP_COMPLETED_MODELS
    export MODEL_TRAINING_SEQUENCE="single"
    export MODEL_INFORMATION_SET="known_at_t"
    export MODEL_INFORMATION_SET_WORKERS="1"
    export MODEL_TYPES="baseline"
    export LIGHTGBM_TARGET_GROUP="start"
    export LIGHTGBM_TARGETS=""
    export LIGHTGBM_DOWNSAMPLED="${downsampled}"
    export LIGHTGBM_OPTUNA="1"
    export RUN_LIGHTGBM_TIME="1"
    export RUN_LIGHTGBM_RESOURCE_EIC="0"
    export RUN_LOGISTIC_TIME="0"
    export RUN_LOGISTIC_RESOURCE_EIC="0"
    export RUN_CURRENT_STATE_TIME="0"
    export RUN_CURRENT_STATE_RESOURCE_EIC="0"
    export SMOKE_TEST="0"
    run_orchestrator "$@"
  )
}

FAILED_PHASES=()

run_batch_phase() {
  local phase_label="$1"
  local heading="$2"
  shift 2
  echo "==> LightGBM batch phase: ${heading}"
  local phase_status=0
  "$@" || phase_status=$?
  if (( phase_status != 0 )); then
    FAILED_PHASES+=("${phase_label} (exit ${phase_status})")
    echo "LightGBM batch phase failed: ${phase_label}; continuing with the remaining phases." >&2
  fi
}

run_batch_phase \
  "standard-known-at-t" \
  "standard known_at_t all-target matrix" \
  run_standard_phase "known_at_t" "$@"

echo
run_batch_phase \
  "calendar-history-known-at-t" \
  "compact known_at_t calendar-history onset matrix" \
  run_calendar_history_phase "known_at_t" "$@"

echo
run_batch_phase \
  "optuna-full-population" \
  "nine-target full-population Optuna sensitivity" \
  run_optuna_phase "full_population" "0" "$@"

echo
run_batch_phase \
  "optuna-downsampled" \
  "nine-target downsampled Optuna sensitivity" \
  run_optuna_phase "downsampled" "1" "$@"

echo
run_batch_phase \
  "standard-known-futures" \
  "standard known_futures all-target matrix" \
  run_standard_phase "known_futures" "$@"

echo
run_batch_phase \
  "calendar-history-known-futures" \
  "compact known_futures calendar-history onset matrix" \
  run_calendar_history_phase "known_futures" "$@"

if (( ${#FAILED_PHASES[@]} > 0 )); then
  echo >&2
  echo "LightGBM campaign completed with ${#FAILED_PHASES[@]} failed phase(s):" >&2
  printf '  - %s\n' "${FAILED_PHASES[@]}" >&2
  exit 1
fi
