@echo off
setlocal EnableExtensions

for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
pushd "%PROJECT_ROOT%" || exit /b 1

if not defined PYTHON_BIN set "PYTHON_BIN=%PROJECT_ROOT%\.conda\python.exe"
if not exist "%PYTHON_BIN%" (
  echo Python environment not found: "%PYTHON_BIN%" 1>&2
  popd
  exit /b 1
)

set "PYTHONUNBUFFERED=1"
set "PYTHONPATH=%PROJECT_ROOT%\src;%PYTHONPATH%"
if not defined MPLCONFIGDIR set "MPLCONFIGDIR=%PROJECT_ROOT%\outputs\model\.matplotlib"
if not defined SKIP_COMPLETED_MODELS set "SKIP_COMPLETED_MODELS=1"
if not defined RUN_ID set "RUN_ID=logistic-%RANDOM%-%RANDOM%"
if not defined LOGISTIC_TARGETS set "LOGISTIC_TARGETS=new_unplanned_outage_start_next_96_168h new_unplanned_outage_start_next_64_96h new_unplanned_outage_start_next_32_64h new_unplanned_outage_start_next_16_32h new_unplanned_outage_start_next_8_16h new_unplanned_outage_start_next_4_8h new_unplanned_outage_start_next_2_4h new_unplanned_outage_start_next_1_2h new_unplanned_outage_start_next_0_1h"
if not defined MODEL_INFORMATION_SETS set "MODEL_INFORMATION_SETS=known_at_t known_futures"
if not defined MODEL_INFORMATION_SET_WORKERS set "MODEL_INFORMATION_SET_WORKERS=1"

set "MODEL_TRAINING_SEQUENCE=logistic_target_cache_bounded"
set "MODEL_TYPES=baseline paired_baseline smard no_pegel_baseline"
set "RUN_LIGHTGBM_TIME=0"
set "RUN_LIGHTGBM_RESOURCE_EIC=0"
set "RUN_CURRENT_STATE_TIME=0"
set "RUN_CURRENT_STATE_RESOURCE_EIC=0"
set "RUN_LOGISTIC_TIME=1"
set "RUN_LOGISTIC_RESOURCE_EIC=1"
"%PYTHON_BIN%" -m model.training.orchestrator %*
set "EXIT_CODE=%ERRORLEVEL%"
popd
exit /b %EXIT_CODE%
