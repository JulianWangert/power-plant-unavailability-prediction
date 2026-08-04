@echo off
setlocal EnableExtensions

for %%I in ("%~dp0..\..") do set "PROJECT_ROOT=%%~fI"
set "ENV_DIR=%PROJECT_ROOT%\.conda"
set "LOCK_FILE=%~dp0pylock.toml"
set "LOCK_OUTPUT=pylock.toml"
set "PYTHON_VERSION=3.14"
set "REFRESH_LOCK=0"
set "LOCK_ONLY=0"
set "RECREATE=0"

:parse_args
if "%~1"=="" goto args_parsed
if /I "%~1"=="--refresh-lock" (
    set "REFRESH_LOCK=1"
    shift
    goto parse_args
)
if /I "%~1"=="--lock-only" (
    set "REFRESH_LOCK=1"
    set "LOCK_ONLY=1"
    shift
    goto parse_args
)
if /I "%~1"=="--recreate" (
    set "RECREATE=1"
    shift
    goto parse_args
)
if /I "%~1"=="--help" goto usage
if /I "%~1"=="-h" goto usage
echo Unknown argument: %~1 1>&2
goto usage_error

:args_parsed
where uv >nul 2>nul
if errorlevel 1 (
    echo uv is required. Install it and ensure that uv is available on PATH. 1>&2
    exit /b 1
)

if "%REFRESH_LOCK%"=="1" (
    pushd "%~dp0"
    uv pip compile --group windows --python-platform windows --python-version "%PYTHON_VERSION%" --output-file "%LOCK_OUTPUT%"
    if errorlevel 1 (
        popd
        exit /b 1
    )
    popd
)

if "%LOCK_ONLY%"=="1" (
    echo Wrote %LOCK_FILE%
    exit /b 0
)

if not exist "%LOCK_FILE%" (
    echo Missing lock file: %LOCK_FILE% 1>&2
    echo Run %~nx0 --lock-only first. 1>&2
    exit /b 1
)

where conda >nul 2>nul
if errorlevel 1 (
    echo conda is required to create the Windows environment. 1>&2
    exit /b 1
)

if "%RECREATE%"=="1" if exist "%ENV_DIR%" (
    if not exist "%ENV_DIR%\conda-meta" (
        echo Refusing to remove a directory that is not a Conda environment: %ENV_DIR% 1>&2
        exit /b 1
    )
    rmdir /s /q "%ENV_DIR%"
    if exist "%ENV_DIR%" (
        echo Could not remove %ENV_DIR% 1>&2
        exit /b 1
    )
)

if not exist "%ENV_DIR%" (
    call conda create --yes --prefix "%ENV_DIR%" "python=%PYTHON_VERSION%" pip
    if errorlevel 1 exit /b 1
)

if not exist "%ENV_DIR%\conda-meta" (
    echo Environment path is not a Conda environment: %ENV_DIR% 1>&2
    exit /b 1
)
if not exist "%ENV_DIR%\python.exe" (
    echo Missing Conda Python executable: %ENV_DIR%\python.exe 1>&2
    exit /b 1
)

uv pip sync --python "%ENV_DIR%\python.exe" "%LOCK_FILE%"
if errorlevel 1 exit /b 1
uv pip install --python "%ENV_DIR%\python.exe" --no-deps --editable "%PROJECT_ROOT%"
if errorlevel 1 exit /b 1
uv pip check --python "%ENV_DIR%\python.exe"
if errorlevel 1 exit /b 1

echo Windows environment ready: %ENV_DIR%
echo Activate it with: conda activate "%ENV_DIR%"
exit /b 0

:usage
echo Usage: %~nx0 [--refresh-lock] [--lock-only] [--recreate]
echo.
echo   --refresh-lock  Regenerate pylock.toml before installing.
echo   --lock-only     Regenerate pylock.toml and exit.
echo   --recreate      Remove a verified .conda environment before rebuilding.
exit /b 0

:usage_error
echo Usage: %~nx0 [--refresh-lock] [--lock-only] [--recreate] 1>&2
exit /b 2
