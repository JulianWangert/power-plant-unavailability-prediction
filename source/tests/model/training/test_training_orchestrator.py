from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import joblib
import pandas as pd
import pytest

from model.artifact_contract import input_file_signature
from model.data_io.contracts import ACTIVE_TARGET_COLUMNS, START_TARGET_COLUMNS
from model.data_io.streaming.contracts import (
    CASE_CONTROL_SAMPLING_STRATEGY,
    StreamingSplit,
    StreamingSplitPlan,
    build_optuna_selection_contract,
    build_optuna_tuning_sampling_contract,
    serialize_streaming_split_plan,
)
from model.evaluation.binary_decision import (
    DEFAULT_OPTUNA_MIN_PRECISION,
    DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
    DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
)
from model.evaluation.calibration_comparison import (
    CALIBRATION_COMPARISON_INTERPRETATION,
    CALIBRATION_COMPARISON_CONTRACT_VERSION,
    CalibrationComparisonResult,
    DEFAULT_CALIBRATION_COMPARISON_METHODS,
    seal_probability_calibration_comparison,
)
from model.evaluation.probability_calibration import streaming_partition_metadata
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_FAMILY_LOGISTIC_REGRESSION,
    MODEL_FAMILY_PERSISTENCE,
)
from model.output_paths import (
    DEFAULT_RUN_VARIANT,
    fixed_threshold_evaluation_dir,
    grid_summary_output_dir,
    run_root_dir,
    target_slug,
)
from model.run_generation_contract import RunGenerationContext, publish_run_generation
from model.training.orchestrator import (
    LauncherCommandError,
    LauncherConfig,
    LauncherConfigurationError,
    LightGBMOptunaSettings,
    PROJECT_ROOT as ORCHESTRATOR_PROJECT_ROOT,
    TrainingLauncher,
    model_series_name,
)
from model.training.lightgbm_support import (
    OPTUNA_SEARCH_SPACE_VERSION,
)

PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
MODEL_DIR = PROJECT_ROOT / "src" / "model"
LOGISTIC_CMD_PATH = PROJECT_ROOT / "src" / "model" / "train_logistic_regression.cmd"
LIGHTGBM_SHELL_PATH = PROJECT_ROOT / "src" / "model" / "train_lightgbm.sh"
START_TARGET = "new_unplanned_outage_start_next_0_1h"
LATEST_START_TARGET = "new_unplanned_outage_start_next_96_168h"
ACTIVE_TARGET = "unplanned_outage_active_next_0_1h"


def _write_nonempty_files(paths: list[Path]) -> None:
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test artifact")


def _write_lightgbm_calibration_completion(
    launcher: TrainingLauncher,
    *,
    model_type: str = "baseline",
    split_strategy: str = "time",
    target_column: str = START_TARGET,
    source_mode: str = "existing_bundle_calibration_only",
) -> tuple[Path, Path, dict[str, object]]:
    run_dir = launcher._model_run_dir(
        model_family="lightgbm",
        model_type=model_type,
        split_strategy=split_strategy,
        target_column=target_column,
    )
    resolved_run_dir = launcher._project_path(run_dir)
    analysis_dir = resolved_run_dir / "analysis"
    comparison_dir = resolved_run_dir / "calibrations"
    comparison_dir.mkdir(parents=True, exist_ok=True)
    metrics_by_method = {
        method: {"calibration_method": method, "metric": 1.0}
        for method in DEFAULT_CALIBRATION_COMPARISON_METHODS
    }
    (comparison_dir / "calibration_metrics.json").write_text(
        json.dumps(metrics_by_method),
        encoding="utf-8",
    )
    (comparison_dir / "calibration_metrics.csv").write_text(
        "calibration_method,metric\nisotonic,1.0\nsigmoid,1.0\n",
        encoding="utf-8",
    )
    (comparison_dir / "calibration_curve_points.csv").write_text(
        "method,mean_predicted_probability,observed_fraction\n"
        "isotonic,0.5,0.5\nsigmoid,0.5,0.5\n",
        encoding="utf-8",
    )
    (comparison_dir / "calibration_curves.png").write_bytes(b"\x89PNG\r\n\x1a\nfixture")
    for method in DEFAULT_CALIBRATION_COMPARISON_METHODS:
        method_dir = comparison_dir / method
        method_dir.mkdir(parents=True)
        (method_dir / "probability_calibration.json").write_text(
            json.dumps({"applied": True, "method": method}),
            encoding="utf-8",
        )
        (method_dir / "threshold_selection.json").write_text(
            json.dumps({"decision_threshold": 0.5, "method": method}),
            encoding="utf-8",
        )

    input_path = launcher._project_path(
        Path(launcher.config.model_parquet_for_type(model_type))
    )
    input_path.parent.mkdir(parents=True, exist_ok=True)
    input_path.write_bytes(b"current input parquet")
    input_signature = input_file_signature(input_path)
    model_path = launcher._project_path(run_dir / "model" / "lightgbm_model.joblib")
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"data_contract": {"input_signature": input_signature}},
        model_path,
    )
    calibration_start: pd.Timestamp | None = None
    threshold_start: pd.Timestamp | None = None
    test_start: pd.Timestamp | None = None
    if split_strategy == "time":
        calibration_start = pd.Timestamp("2021-01-01T00:00:00Z")
        threshold_start = pd.Timestamp("2022-01-01T00:00:00Z")
        test_start = pd.Timestamp("2023-01-01T00:00:00Z")
        split_plan = StreamingSplitPlan(
            split_strategy=split_strategy,
            test_split=StreamingSplit(
                split_strategy=split_strategy,
                split_timestamp=test_start,
            ),
            calibration_start_timestamp=calibration_start,
            threshold_start_timestamp=threshold_start,
            test_start_timestamp=test_start,
        )
    else:
        split_plan = StreamingSplitPlan(
            split_strategy=split_strategy,
            test_split=StreamingSplit(
                split_strategy=split_strategy,
                test_resources=frozenset(("test",)),
            ),
            train_resources=frozenset(("train",)),
            calibration_resources=frozenset(("calibration",)),
            threshold_resources=frozenset(("threshold",)),
        )
    common_source_context: dict[str, object] = {
        "model_family": "analytics_lightgbm",
        "model_profile": model_type,
        "model_name": model_series_name("lightgbm", model_type),
        "information_set": launcher.config.information_set,
        "split_strategy": split_strategy,
        "source_mode": source_mode,
    }
    if source_mode == "fresh_fit_shared_heldout_predictions":
        source_context = {
            **common_source_context,
            "run_label": None,
            "optuna_trials": 0,
        }
    else:
        source_context = {
            **common_source_context,
            "run_variant": DEFAULT_RUN_VARIANT,
            "split_plan": serialize_streaming_split_plan(split_plan),
        }
    partition_metadata = streaming_partition_metadata(
        split_plan=split_plan,
        calibration_start_timestamp=calibration_start,
        threshold_start_timestamp=threshold_start,
        test_start_timestamp=test_start,
    )
    result = CalibrationComparisonResult(
        output_dir=comparison_dir,
        metrics=metrics_by_method,
        calibrators={
            method: {"method": method}
            for method in DEFAULT_CALIBRATION_COMPARISON_METHODS
        },
        decision_thresholds={
            method: 0.5 for method in DEFAULT_CALIBRATION_COMPARISON_METHODS
        },
        completion_metadata={
            "target_column": target_column,
            "methods": list(DEFAULT_CALIBRATION_COMPARISON_METHODS),
            "shared_calibration_rows": 10,
            "shared_threshold_rows": 10,
            "shared_test_rows": 10,
            "partition_metadata": partition_metadata,
            "source_context": source_context,
            "interpretation": CALIBRATION_COMPARISON_INTERPRETATION,
        },
    )
    analysis_dir.mkdir(parents=True, exist_ok=True)
    test_predictions = analysis_dir / "test_predictions.parquet"
    metrics_json = analysis_dir / "metrics.json"
    metrics_csv = analysis_dir / "metrics.csv"
    _write_nonempty_files([test_predictions, metrics_json, metrics_csv])
    manifest_path = publish_run_generation(
        resolved_run_dir,
        run_id="1" * 32,
        context=RunGenerationContext(
            family="analytics_lightgbm",
            profile=model_type,
            target=target_column,
            split=split_strategy,
            information_set=launcher.config.information_set,
            run_variant=DEFAULT_RUN_VARIANT,
            input_batch=None,
        ),
        model_bundle=model_path,
        test_predictions=test_predictions,
        metrics_json=metrics_json,
        metrics_csv=metrics_csv,
    )
    completion_path = seal_probability_calibration_comparison(
        result,
        input_parquet=input_path,
        expected_input_parquet_sha256=input_signature,
        model_path=model_path,
        run_manifest_path=manifest_path,
    )
    completion = json.loads(completion_path.read_text(encoding="utf-8"))
    return completion_path, model_path, completion


def _isolated_launcher_project(tmp_path: Path) -> tuple[Path, Path]:
    project_root = tmp_path / "project"
    project_root.mkdir()
    if os.name == "nt":
        fake_python = project_root / "fake-python.cmd"
        fake_python.write_bytes(b"@exit /b 0\r\n")
    else:
        fake_python = project_root / "fake-python.sh"
        fake_python.write_bytes(b"#!/usr/bin/env bash\nexit 0\n")
        fake_python.chmod(0o755)
    return project_root, fake_python


def _run_isolated_launcher(
    *,
    project_root: Path,
    fake_python: Path,
    overrides: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment.update(
        {
            "DRY_RUN": "1",
            "SKIP_COMPLETED_MODELS": "1",
            "PYTHON_BIN": fake_python.as_posix(),
            "MODEL_INFORMATION_SETS": "known_at_t known_futures",
            "MODEL_TYPES": "baseline",
            "RUN_LIGHTGBM_TIME": "0",
            "RUN_LIGHTGBM_RESOURCE_EIC": "0",
            "RUN_LOGISTIC_TIME": "0",
            "RUN_LOGISTIC_RESOURCE_EIC": "0",
            "RUN_CURRENT_STATE_TIME": "0",
            "RUN_CURRENT_STATE_RESOURCE_EIC": "0",
            **overrides,
        }
    )
    current_pythonpath = environment.get("PYTHONPATH")
    source_path = (PROJECT_ROOT / "src").as_posix()
    environment["PYTHONPATH"] = (
        source_path
        if not current_pythonpath
        else f"{source_path}{os.pathsep}{current_pythonpath}"
    )
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "model.training.orchestrator",
            "--project-root",
            project_root.as_posix(),
        ],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _write_logistic_completion_artifacts(project_root: Path) -> dict[str, Path]:
    default_dir = project_root / run_root_dir(
        Path("outputs/model/known_at_t"),
        model_family="logistic_regression",
        model_profile="baseline",
        split_strategy="time",
        target_column=START_TARGET,
    )
    fixed_dir = fixed_threshold_evaluation_dir(default_dir / "analysis")
    paths = {
        "run_manifest": default_dir / "run_manifest.json",
        "model": default_dir / "model/logistic_regression_model.joblib",
        "primary_metrics_json": default_dir / "analysis/metrics.json",
        "primary_metrics_csv": default_dir / "analysis/metrics.csv",
        "primary_report": default_dir / "analysis/classification_report.json",
        "primary_calibration": default_dir / "analysis/probability_calibration.json",
        "primary_threshold": default_dir / "analysis/threshold_selection.json",
        "predictions": default_dir / "analysis/test_predictions.parquet",
        "coefficients": default_dir / "analysis/coefficients.csv",
        "early_stopping_json": default_dir / "analysis/early_stopping.json",
        "early_stopping_csv": default_dir / "analysis/early_stopping.csv",
        "fixed_metrics_json": fixed_dir / "metrics.json",
        "fixed_metrics_csv": fixed_dir / "metrics.csv",
        "fixed_report": fixed_dir / "classification_report.json",
        "fixed_calibration": fixed_dir / "probability_calibration.json",
        "fixed_threshold": fixed_dir / "threshold_control.json",
    }
    _write_nonempty_files(list(paths.values()))
    paths["primary_calibration"].write_text('{"applied": true}', encoding="utf-8")
    paths["fixed_calibration"].write_text('{"applied": true}', encoding="utf-8")
    return paths


def _write_persistence_completion_artifacts(
    project_root: Path,
) -> dict[str, Path]:
    artifact_paths: dict[str, Path] = {}
    for profile in ("baseline", "paired_baseline"):
        for target_column in ACTIVE_TARGET_COLUMNS:
            run_dir = project_root / run_root_dir(
                Path("outputs/model/known_at_t"),
                model_family=MODEL_FAMILY_PERSISTENCE,
                model_profile=profile,
                split_strategy="time",
                target_column=target_column,
            )
            metrics_path = run_dir / "analysis/metrics.csv"
            if target_column == ACTIVE_TARGET:
                artifact_paths[f"{profile}_metrics_csv"] = metrics_path
                artifact_paths[f"{profile}_run_manifest"] = (
                    run_dir / "run_manifest.json"
                )
            _write_nonempty_files(
                [
                    run_dir / "run_manifest.json",
                    run_dir / "model/naive_current_state_model.joblib",
                    run_dir / "analysis/metrics.json",
                    metrics_path,
                    run_dir / "analysis/test_predictions.parquet",
                ]
            )
    return artifact_paths


def test_lightgbm_launcher_forwards_cli_arguments() -> None:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is required to exercise the shell launcher")
    environment = os.environ.copy()
    environment.update(
        {
            "PYTHON_BIN": sys.executable,
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )

    completed = subprocess.run(
        [bash, LIGHTGBM_SHELL_PATH.as_posix(), "--help"],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert "model.training.orchestrator" in completed.stdout
    assert "Run a model-training matrix" in completed.stdout


def test_model_directory_exposes_exactly_two_training_launchers() -> None:
    assert {path.name for path in MODEL_DIR.glob("train_*")} == {
        "train_lightgbm.sh",
        "train_logistic_regression.cmd",
    }


def test_internal_orchestrator_resolves_repository_root_after_move() -> None:
    assert ORCHESTRATOR_PROJECT_ROOT == PROJECT_ROOT


@pytest.mark.parametrize(
    ("model_family", "model_profile"),
    (
        ("analytics_lightgbm", "baseline"),
        ("analytics_logistic_regression", "smard"),
        ("analytics_naive_current_state", "paired_baseline"),
    ),
)
def test_current_model_validation_uses_complete_cli_contract(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    model_family: str,
    model_profile: str,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    captured: dict[str, object] = {}

    def run_validator(
        command: list[str],
        **kwargs: object,
    ) -> subprocess.CompletedProcess[str]:
        captured["command"] = command
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", run_validator)
    artifact_path = Path("runs/default/model/model.joblib")

    is_current = launcher._current_model_artifact(
        artifact_path=artifact_path,
        model_family=model_family,
        input_parquet="input.parquet",
        target_column=START_TARGET,
        split_strategy="time",
        model_profile=model_profile,
        run_variant="default",
    )

    assert is_current
    command = captured["command"]
    assert isinstance(command, list)
    assert command[:3] == [config.python_bin, "-m", "model.validate_model_artifact"]
    assert command[command.index("--artifact-path") + 1] == str(artifact_path)
    assert command[command.index("--model-family") + 1] == model_family
    assert command[command.index("--model-profile") + 1] == model_profile
    assert command[command.index("--run-variant") + 1] == "default"
    assert "--require-full-run" in command
    assert "--require-run-generation" in command


def _wrapper_command(wrapper_path: Path) -> list[str]:
    if wrapper_path.suffix == ".sh":
        bash = shutil.which("bash")
        if bash is None:
            pytest.skip("bash is required to exercise the shell wrapper")
        return [bash, wrapper_path.as_posix()]
    if os.name != "nt":
        pytest.skip("the cmd wrapper is only executable on Windows")
    command_interpreter = os.environ.get("COMSPEC") or shutil.which("cmd.exe")
    if command_interpreter is None:
        pytest.skip("cmd.exe is required to exercise the Windows wrapper")
    return [command_interpreter, "/d", "/c", str(wrapper_path)]


def _orchestrator_command() -> list[str]:
    return [sys.executable, "-m", "model.training.orchestrator"]


def _add_source_path(environment: dict[str, str]) -> None:
    source_path = str(PROJECT_ROOT / "src")
    current_pythonpath = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = (
        source_path
        if not current_pythonpath
        else f"{source_path}{os.pathsep}{current_pythonpath}"
    )


def test_logistic_launcher_schedules_only_logistic_commands(
    tmp_path: Path,
) -> None:
    environment = os.environ.copy()
    environment.update(
        {
            "DRY_RUN": "1",
            "MPLCONFIGDIR": str(tmp_path / "matplotlib"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHON_BIN": sys.executable,
            "RUN_ID": "wrapper-contract",
            "SKIP_COMPLETED_MODELS": "0",
        }
    )

    completed = subprocess.run(
        _wrapper_command(LOGISTIC_CMD_PATH),
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    output = " ".join(completed.stdout.split())
    assert "model.training.logistic_regression_cli" in output
    assert "model.training.lightgbm_cli" not in output
    assert "model.naive_current_state" not in output
    assert all(target in output for target in START_TARGET_COLUMNS)
    assert output.index(LATEST_START_TARGET) < output.index(START_TARGET)
    assert "--information-set known_at_t" in output
    assert "--information-set known_futures" in output
    assert "--downsampled" in output
    no_pegel_commands = [
        line
        for line in completed.stdout.splitlines()
        if "model.training.logistic_regression_cli" in line
        and "--model-type no_pegel_baseline" in line
    ]
    assert len(no_pegel_commands) == 36
    assert all("--downsampled" not in command for command in no_pegel_commands)


def test_public_launchers_default_to_skipping_validated_runs() -> None:
    lightgbm_shell = LIGHTGBM_SHELL_PATH.read_text(encoding="utf-8")
    assert 'SKIP_COMPLETED_MODELS="${SKIP_COMPLETED_MODELS:-1}"' in lightgbm_shell
    assert (
        'LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS="'
        '${LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS:-0}"' in lightgbm_shell
    )
    assert 'SKIP_COMPLETED_MODELS set "SKIP_COMPLETED_MODELS=1"' in (
        LOGISTIC_CMD_PATH.read_text(encoding="utf-8")
    )


def test_lightgbm_launcher_finishes_known_at_t_before_known_futures(
    tmp_path: Path,
) -> None:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is required to exercise the shell wrapper")
    environment = os.environ.copy()
    environment.update(
        {
            "DRY_RUN": "1",
            "LIGHTGBM_TARGETS": START_TARGET,
            "MPLCONFIGDIR": str(tmp_path / "matplotlib"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHON_BIN": sys.executable,
            "RUN_ID": "combined-lightgbm-wrapper-contract",
            "SKIP_COMPLETED_MODELS": "0",
            "MODEL_INFORMATION_SETS": "known_at_t known_futures",
            "MODEL_INFORMATION_SET_WORKERS": "2",
        }
    )

    completed = subprocess.run(
        [bash, LIGHTGBM_SHELL_PATH.as_posix()],
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    known_at_t_heading = (
        "==> LightGBM batch phase: standard known_at_t all-target matrix"
    )
    known_at_t_calendar_history_heading = (
        "==> LightGBM batch phase: compact known_at_t calendar-history onset matrix"
    )
    full_population_optuna_heading = (
        "==> LightGBM batch phase: nine-target full-population Optuna sensitivity"
    )
    downsampled_optuna_heading = (
        "==> LightGBM batch phase: nine-target downsampled Optuna sensitivity"
    )
    known_futures_heading = (
        "==> LightGBM batch phase: standard known_futures all-target matrix"
    )
    known_futures_calendar_history_heading = (
        "==> LightGBM batch phase: compact known_futures calendar-history onset matrix"
    )
    assert completed.stdout.count(known_at_t_heading) == 1
    assert completed.stdout.count(known_at_t_calendar_history_heading) == 1
    assert completed.stdout.count(full_population_optuna_heading) == 1
    assert completed.stdout.count(downsampled_optuna_heading) == 1
    assert completed.stdout.count(known_futures_heading) == 1
    assert completed.stdout.count(known_futures_calendar_history_heading) == 1
    output = completed.stdout.replace("\\", "/")
    assert (
        output.index(known_at_t_heading)
        < output.index(known_at_t_calendar_history_heading)
        < output.index(full_population_optuna_heading)
        < output.index(downsampled_optuna_heading)
        < output.index(known_futures_heading)
        < output.index(known_futures_calendar_history_heading)
    )
    known_at_t_output = output.split(known_at_t_heading, maxsplit=1)[1].split(
        known_at_t_calendar_history_heading,
        maxsplit=1,
    )[0]
    known_at_t_calendar_history_output = output.split(
        known_at_t_calendar_history_heading,
        maxsplit=1,
    )[1].split(full_population_optuna_heading, maxsplit=1)[0]
    full_population_optuna_output = output.split(
        full_population_optuna_heading,
        maxsplit=1,
    )[1].split(downsampled_optuna_heading, maxsplit=1)[0]
    downsampled_optuna_output = output.split(
        downsampled_optuna_heading,
        maxsplit=1,
    )[1].split(
        known_futures_heading,
        maxsplit=1,
    )[0]
    known_futures_output = output.split(known_futures_heading, maxsplit=1)[1].split(
        known_futures_calendar_history_heading,
        maxsplit=1,
    )[0]
    known_futures_calendar_history_output = output.split(
        known_futures_calendar_history_heading,
        maxsplit=1,
    )[1]

    known_at_t_commands = [
        line
        for line in known_at_t_output.splitlines()
        if "command:" in line and "model.training.lightgbm_cli" in line
    ]
    known_at_t_calendar_history_commands = [
        line
        for line in known_at_t_calendar_history_output.splitlines()
        if "command:" in line and "model.training.lightgbm_cli" in line
    ]
    full_population_optuna_commands = [
        line
        for line in full_population_optuna_output.splitlines()
        if "command:" in line and "model.training.lightgbm_cli" in line
    ]
    downsampled_optuna_commands = [
        line
        for line in downsampled_optuna_output.splitlines()
        if "command:" in line and "model.training.lightgbm_cli" in line
    ]
    known_futures_commands = [
        line
        for line in known_futures_output.splitlines()
        if "command:" in line and "model.training.lightgbm_cli" in line
    ]
    known_futures_calendar_history_commands = [
        line
        for line in known_futures_calendar_history_output.splitlines()
        if "command:" in line and "model.training.lightgbm_cli" in line
    ]

    assert len(known_at_t_commands) == 198
    assert all("--optuna-trials" not in command for command in known_at_t_commands)
    assert all(
        "--information-set known_at_t" in command for command in known_at_t_commands
    )
    assert all(
        target in known_at_t_output
        for target in (*START_TARGET_COLUMNS, *ACTIVE_TARGET_COLUMNS)
    )
    assert len(known_at_t_calendar_history_commands) == 4
    assert all(
        "--information-set known_at_t" in command
        and "--optuna 0" in command
        and "--downsampled" not in command
        for command in known_at_t_calendar_history_commands
    )
    assert {
        command.split("--model-type ", maxsplit=1)[1].split(maxsplit=1)[0]
        for command in known_at_t_calendar_history_commands
    } == {"calendar_history", "paired_calendar_history"}
    assert {
        command.split("--split-strategy ", maxsplit=1)[1].split(maxsplit=1)[0]
        for command in known_at_t_calendar_history_commands
    } == {"time", "resource_eic"}
    assert all(
        target in command
        for target in START_TARGET_COLUMNS
        for command in known_at_t_calendar_history_commands
    )
    assert all(
        target not in command
        for target in ACTIVE_TARGET_COLUMNS
        for command in known_at_t_calendar_history_commands
    )
    assert len(full_population_optuna_commands) == 1
    assert "--optuna-trials 100" in full_population_optuna_commands[0]
    assert "--downsampled" not in full_population_optuna_commands[0]
    assert "--information-set known_at_t" in full_population_optuna_commands[0]
    assert "--model-type baseline" in full_population_optuna_commands[0]
    assert "--split-strategy time" in full_population_optuna_commands[0]
    assert all(
        target in full_population_optuna_commands[0] for target in START_TARGET_COLUMNS
    )
    assert all(
        target not in full_population_optuna_commands[0]
        for target in ACTIVE_TARGET_COLUMNS
    )
    assert len(downsampled_optuna_commands) == 1
    assert "--optuna-trials 100" in downsampled_optuna_commands[0]
    assert "--downsampled" in downsampled_optuna_commands[0]
    assert "--information-set known_at_t" in downsampled_optuna_commands[0]
    assert "--model-type baseline" in downsampled_optuna_commands[0]
    assert "--split-strategy time" in downsampled_optuna_commands[0]
    assert all(
        target in downsampled_optuna_commands[0] for target in START_TARGET_COLUMNS
    )
    assert all(
        target not in downsampled_optuna_commands[0] for target in ACTIVE_TARGET_COLUMNS
    )
    assert len(known_futures_commands) == 198
    assert all("--optuna-trials" not in command for command in known_futures_commands)
    assert all(
        "--information-set known_futures" in command
        for command in known_futures_commands
    )
    assert all(
        target in known_futures_output
        for target in (*START_TARGET_COLUMNS, *ACTIVE_TARGET_COLUMNS)
    )
    assert len(known_futures_calendar_history_commands) == 4
    assert all(
        "--information-set known_futures" in command
        and "--optuna 0" in command
        and "--downsampled" not in command
        for command in known_futures_calendar_history_commands
    )
    assert {
        command.split("--model-type ", maxsplit=1)[1].split(maxsplit=1)[0]
        for command in known_futures_calendar_history_commands
    } == {"calendar_history", "paired_calendar_history"}
    assert {
        command.split("--split-strategy ", maxsplit=1)[1].split(maxsplit=1)[0]
        for command in known_futures_calendar_history_commands
    } == {"time", "resource_eic"}
    assert all(
        target in command
        for target in START_TARGET_COLUMNS
        for command in known_futures_calendar_history_commands
    )
    assert all(
        target not in command
        for target in ACTIVE_TARGET_COLUMNS
        for command in known_futures_calendar_history_commands
    )
    assert "combined-lightgbm-wrapper-contract/standard/known_at_t" in known_at_t_output
    assert (
        "combined-lightgbm-wrapper-contract/benchmark/calendar_history/known_at_t"
        in known_at_t_calendar_history_output
    )
    assert (
        "combined-lightgbm-wrapper-contract/optuna/full_population"
        in full_population_optuna_output
    )
    assert (
        "combined-lightgbm-wrapper-contract/optuna/downsampled"
        in downsampled_optuna_output
    )
    assert (
        "combined-lightgbm-wrapper-contract/standard/known_futures"
        in known_futures_output
    )
    assert (
        "combined-lightgbm-wrapper-contract/benchmark/calendar_history/known_futures"
        in known_futures_calendar_history_output
    )


def test_lightgbm_shell_continues_after_failed_batch_phase(tmp_path: Path) -> None:
    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("bash is required to exercise the shell wrapper")

    call_log = tmp_path / "launcher-calls.log"
    fake_python = tmp_path / "fake-python.sh"
    fake_python.write_text(
        "#!/usr/bin/env bash\n"
        'printf \'%s\\n\' "${RUN_ID}" >> "${LAUNCHER_CALL_LOG}"\n'
        'if [[ "${RUN_ID}" == *"optuna-full-population" ]]; then\n'
        "  exit 17\n"
        "fi\n",
        encoding="utf-8",
    )
    fake_python.chmod(0o755)
    environment = os.environ.copy()
    environment.update(
        {
            "LAUNCHER_CALL_LOG": str(call_log),
            "LOG_DIR": str(tmp_path / "logs"),
            "MPLCONFIGDIR": str(tmp_path / "matplotlib"),
            "PYTHON_BIN": str(fake_python),
            "RUN_ID": "continue-after-error",
        }
    )

    completed = subprocess.run(
        [bash, LIGHTGBM_SHELL_PATH.as_posix()],
        cwd=PROJECT_ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    attempted_phases = call_log.read_text(encoding="utf-8").splitlines()
    assert completed.returncode == 1
    assert len(attempted_phases) == 6
    assert any("optuna-full-population" in phase for phase in attempted_phases)
    assert any("calendar-history-known-futures" in phase for phase in attempted_phases)
    assert "continuing with the remaining phases" in completed.stderr
    assert "completed with 1 failed phase(s)" in completed.stderr


def test_single_plan_continues_after_failed_grid_step(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config = LauncherConfig.from_environment(
        {
            "DRY_RUN": "1",
            "MODEL_TYPES": "baseline paired_baseline",
            "RUN_LIGHTGBM_TIME": "1",
            "RUN_LIGHTGBM_RESOURCE_EIC": "0",
            "RUN_LOGISTIC_TIME": "0",
            "RUN_LOGISTIC_RESOURCE_EIC": "0",
            "RUN_CURRENT_STATE_TIME": "0",
            "RUN_CURRENT_STATE_RESOURCE_EIC": "0",
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    attempted_profiles: list[str] = []
    monkeypatch.setattr(launcher, "_prepare_single_plan", lambda: None)

    def run_grid(model_type: str, split_strategy: str) -> None:
        assert split_strategy == "time"
        attempted_profiles.append(model_type)
        if model_type == "baseline":
            raise LauncherCommandError(9)

    monkeypatch.setattr(launcher, "_run_lightgbm_grid", run_grid)

    with pytest.raises(LauncherCommandError) as error:
        launcher.run()

    assert error.value.returncode == 9
    assert attempted_profiles == ["baseline", "paired_baseline"]
    assert "continuing with the remaining steps" in capsys.readouterr().err


def test_no_pegel_profile_supports_lightgbm_and_logistic(tmp_path: Path) -> None:
    config = LauncherConfig.from_environment(
        {"MODEL_TYPES": "no_pegel_baseline"},
        project_root=tmp_path,
    )

    assert config.model_types == ("no_pegel_baseline",)
    assert config.model_parquet_for_type("no_pegel_baseline") == (
        "outputs/model/data_io/known_at_t.parquet"
    )
    assert config.run_logistic_time == "1"
    assert config.run_logistic_resource_eic == "1"


def test_calendar_history_profile_routes_to_lightgbm_only(tmp_path: Path) -> None:
    config = LauncherConfig.from_environment(
        {"MODEL_TYPES": "calendar_history"},
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})

    assert config.model_types == ("calendar_history",)
    assert config.model_parquet_for_type("calendar_history") == (
        "outputs/model/data_io/known_at_t.parquet"
    )
    assert launcher.lightgbm_model_types == ("calendar_history",)
    assert launcher.logistic_model_types == ()
    assert (
        model_series_name("lightgbm", "calendar_history") == "lightgbm_calendar_history"
    )


def test_paired_calendar_history_profile_routes_to_smard_cohort_only(
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment(
        {"MODEL_TYPES": "paired_calendar_history"},
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})

    assert config.model_types == ("paired_calendar_history",)
    assert config.model_parquet_for_type("paired_calendar_history") == (
        "outputs/model/data_io/known_at_t_smard.parquet"
    )
    assert launcher.lightgbm_model_types == ("paired_calendar_history",)
    assert launcher.logistic_model_types == ()
    assert (
        model_series_name("lightgbm", "paired_calendar_history")
        == "lightgbm_paired_calendar_history"
    )


def test_python_orchestrator_preserves_launcher_defaults(tmp_path: Path) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})

    assert config.model_types == ("baseline", "paired_baseline", "smard")
    assert config.cache_bounded_information_sets == (
        "known_at_t",
        "known_futures",
    )
    assert config.information_set_workers == 1
    assert config.lightgbm_device_type == "gpu"
    assert config.lightgbm_downsampled == "0"
    assert config.lightgbm_optuna == "0"
    assert config.logistic_downsampled == "0"
    assert config.logistic_targets_raw.split() == list(reversed(START_TARGET_COLUMNS))
    assert config.model_parquet_baseline == ("outputs/model/data_io/known_at_t.parquet")
    assert launcher._model_run_dir(
        model_family=MODEL_FAMILY_PERSISTENCE,
        model_type="baseline",
        split_strategy="time",
        target_column=ACTIVE_TARGET,
    ) == Path(
        "outputs/model/known_at_t/runs/persistence/baseline/time/"
        "outage_active_next_0_1h/default"
    )


@pytest.mark.parametrize("worker_count", ("0", "3", "invalid"))
def test_launcher_rejects_invalid_information_set_worker_count(
    tmp_path: Path,
    worker_count: str,
) -> None:
    with pytest.raises(
        LauncherConfigurationError,
        match="MODEL_INFORMATION_SET_WORKERS must be 1 or 2",
    ):
        LauncherConfig.from_environment(
            {"MODEL_INFORMATION_SET_WORKERS": worker_count},
            project_root=tmp_path,
        )


def test_parallel_information_set_workers_require_cache_bounded_sequence(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        LauncherConfigurationError,
        match="supported only by the cache-bounded",
    ):
        LauncherConfig.from_environment(
            {"MODEL_INFORMATION_SET_WORKERS": "2"},
            project_root=tmp_path,
        )


@pytest.mark.parametrize(
    "information_sets",
    (
        "known_futures known_at_t",
        "known_at_t known_at_t",
        "unknown",
    ),
)
def test_launcher_rejects_invalid_cache_bounded_information_sets(
    tmp_path: Path,
    information_sets: str,
) -> None:
    with pytest.raises(
        LauncherConfigurationError,
        match="MODEL_INFORMATION_SETS must be",
    ):
        LauncherConfig.from_environment(
            {
                "MODEL_TRAINING_SEQUENCE": "lightgbm_target_cache_bounded",
                "MODEL_INFORMATION_SETS": information_sets,
            },
            project_root=tmp_path,
        )


def test_lightgbm_cache_sequence_rejects_parallel_information_sets(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        LauncherConfigurationError,
        match="LightGBM sequence requires MODEL_INFORMATION_SET_WORKERS=1",
    ):
        LauncherConfig.from_environment(
            {
                "MODEL_TRAINING_SEQUENCE": "lightgbm_target_cache_bounded",
                "MODEL_INFORMATION_SET_WORKERS": "2",
            },
            project_root=tmp_path,
        )


def test_parallel_workers_require_both_cache_bounded_information_sets(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        LauncherConfigurationError,
        match="requires MODEL_INFORMATION_SETS",
    ):
        LauncherConfig.from_environment(
            {
                "MODEL_TRAINING_SEQUENCE": "logistic_target_cache_bounded",
                "MODEL_INFORMATION_SETS": "known_at_t",
                "MODEL_INFORMATION_SET_WORKERS": "2",
            },
            project_root=tmp_path,
        )


def test_launcher_accepts_optuna_without_downsampling(tmp_path: Path) -> None:
    config = LauncherConfig.from_environment(
        {"LIGHTGBM_OPTUNA": "1"},
        project_root=tmp_path,
    )

    assert config.lightgbm_optuna == "1"
    assert config.lightgbm_downsampled == "0"


def test_optuna_settings_do_not_expose_an_objective_choice() -> None:
    assert not hasattr(LightGBMOptunaSettings(), "objective_metric")


@pytest.mark.parametrize(
    ("downsampled", "expected_step_name", "expected_run_variant"),
    (
        (False, "known_at_t_lightgbm_time_optuna_selected", "optuna"),
        (
            True,
            "known_at_t_lightgbm_time_downsampled_optuna_selected",
            "downsampled_optuna",
        ),
    ),
)
def test_optuna_uses_python_owned_settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    downsampled: bool,
    expected_step_name: str,
    expected_run_variant: str,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "DRY_RUN": "1",
            "LIGHTGBM_DOWNSAMPLED": "1" if downsampled else "0",
            "LIGHTGBM_OPTUNA": "1",
        },
        project_root=tmp_path,
    )
    settings = LightGBMOptunaSettings(
        trials=17,
        timeout_seconds=90,
        early_stopping_rounds=25,
        training_rows=50_000,
        search_validation_rows=25_000,
        confirmation_validation_rows=10_000,
        confirmation_top_k=3,
        sampling_strategy="head",
    )
    launcher = TrainingLauncher(
        config,
        environment={},
        lightgbm_optuna_settings=settings,
    )
    launcher.lightgbm_requested_targets = (START_TARGET,)
    launcher.lightgbm_target_label = "selected"
    scheduled_steps: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        launcher,
        "_run_step",
        lambda name, command: scheduled_steps.append((name, list(command))),
    )

    launcher._run_lightgbm_grid("baseline", "time")

    assert len(scheduled_steps) == 1
    step_name, command = scheduled_steps[0]
    assert step_name == expected_step_name
    assert ("--downsampled" in command) is downsampled
    assert command[command.index("--optuna-trials") + 1] == "17"
    assert command[command.index("--optuna-timeout") + 1] == "90"
    assert "--optuna-objective-metric" not in command
    assert command[command.index("--optuna-early-stopping-rounds") + 1] == "25"
    assert command[command.index("--optuna-training-rows") + 1] == "50000"
    assert command[command.index("--optuna-search-validation-rows") + 1] == "25000"
    assert (
        command[command.index("--optuna-confirmation-validation-rows") + 1] == "10000"
    )
    assert command[command.index("--optuna-confirmation-top-k") + 1] == "3"
    assert command[command.index("--optuna-sampling-strategy") + 1] == "head"
    assert "--optuna" not in command
    assert (
        launcher._model_run_dir(
            model_family="lightgbm",
            model_type="baseline",
            split_strategy="time",
            target_column=START_TARGET,
            downsampled=downsampled,
            optuna=True,
        ).name
        == expected_run_variant
    )


def test_downsampled_completion_requires_the_expected_sampling_contract(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = LauncherConfig.from_environment(
        {"SKIP_COMPLETED_MODELS": "1"},
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    captured: dict[str, object] = {}

    monkeypatch.setattr(launcher, "_files_complete", lambda _paths: True)
    monkeypatch.setattr(
        launcher,
        "_probability_calibration_applied",
        lambda _path: True,
    )

    def current_artifact(**kwargs: object) -> bool:
        captured.update(kwargs)
        return True

    monkeypatch.setattr(launcher, "_current_model_artifact", current_artifact)

    assert launcher._model_run_complete(
        model_type="baseline",
        output_model_family="lightgbm",
        split_strategy="time",
        target_column=START_TARGET,
        model_filename="lightgbm_model.joblib",
        artifact_model_family="analytics_lightgbm",
        downsampled=True,
    )
    assert captured["training_sampling_strategy"] == CASE_CONTROL_SAMPLING_STRATEGY
    assert captured["run_variant"] == "downsampled"


def test_downsampled_logistic_grid_uses_distinct_run_variant(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "DRY_RUN": "1",
            "LOGISTIC_DOWNSAMPLED": "1",
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    launcher.logistic_requested_targets = (START_TARGET,)
    scheduled_steps: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        launcher,
        "_run_step",
        lambda name, command: scheduled_steps.append((name, list(command))),
    )

    launcher._run_logistic_grid("baseline", "time")

    assert len(scheduled_steps) == 1
    step_name, command = scheduled_steps[0]
    assert step_name == (
        "known_at_t_logistic_regression_time_downsampled_selected_targets"
    )
    assert "--downsampled" in command

    captured: dict[str, object] = {}

    def model_run_complete(**kwargs: object) -> bool:
        captured.update(kwargs)
        return True

    monkeypatch.setattr(launcher, "_model_run_complete", model_run_complete)

    assert launcher._logistic_complete("baseline", "time", START_TARGET)
    assert captured["downsampled"] is True
    extra_paths = captured["extra_paths"]
    assert isinstance(extra_paths, tuple)
    assert all("downsampled" in str(path) for path in extra_paths)


@pytest.mark.parametrize(
    ("downsampled", "expected_run_variant", "training_sampling_strategy"),
    (
        (False, "optuna", None),
        (True, "downsampled_optuna", CASE_CONTROL_SAMPLING_STRATEGY),
    ),
)
def test_optuna_completion_uses_distinct_artifact_contract(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    downsampled: bool,
    expected_run_variant: str,
    training_sampling_strategy: str | None,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "SKIP_COMPLETED_MODELS": "1",
            "LIGHTGBM_DOWNSAMPLED": "1" if downsampled else "0",
            "LIGHTGBM_OPTUNA": "1",
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    captured: dict[str, object] = {}
    required_paths: list[Path] = []

    def files_complete(paths: tuple[Path, ...]) -> bool:
        required_paths.extend(paths)
        return True

    monkeypatch.setattr(launcher, "_files_complete", files_complete)
    monkeypatch.setattr(
        launcher,
        "_probability_calibration_applied",
        lambda _path: True,
    )

    def current_artifact(**kwargs: object) -> bool:
        captured.update(kwargs)
        return True

    monkeypatch.setattr(launcher, "_current_model_artifact", current_artifact)

    assert not launcher._lightgbm_complete("baseline", "time", START_TARGET)

    run_dir = launcher._model_run_dir(
        model_family="lightgbm",
        model_type="baseline",
        split_strategy="time",
        target_column=START_TARGET,
        downsampled=downsampled,
        optuna=True,
    )
    best_params_path = tmp_path / run_dir / "analysis/optuna_best_params.json"
    best_params_path.parent.mkdir(parents=True, exist_ok=True)
    tuning_sampling_contract = build_optuna_tuning_sampling_contract(
        split_strategy="time",
        training_sampling_strategy=training_sampling_strategy,
        frame_sampling_strategy=launcher.lightgbm_optuna_settings.sampling_strategy,
        class_count=2,
    )
    settings = launcher.lightgbm_optuna_settings
    selection_contract = build_optuna_selection_contract(
        split_strategy="time",
        training_sampling_strategy=training_sampling_strategy,
        frame_sampling_strategy=settings.sampling_strategy,
        class_count=2,
        n_trials=settings.trials,
        timeout_seconds=settings.timeout_seconds,
        early_stopping_rounds=settings.early_stopping_rounds,
        training_rows=settings.training_rows,
        search_validation_rows=settings.search_validation_rows,
        confirmation_validation_rows=None,
        confirmation_top_k=settings.confirmation_top_k,
        min_precision=DEFAULT_OPTUNA_MIN_PRECISION,
        min_true_positives=DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
        min_predicted_positives=DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
        search_space_version=OPTUNA_SEARCH_SPACE_VERSION,
    )
    best_params_path.write_text(
        json.dumps(
            {
                "tuning_sampling_contract": tuning_sampling_contract,
                "selection_contract": selection_contract,
            }
        ),
        encoding="utf-8",
    )

    assert launcher._lightgbm_complete("baseline", "time", START_TARGET)
    assert captured["run_variant"] == expected_run_variant
    assert captured["training_sampling_strategy"] == training_sampling_strategy
    assert {path.name for path in required_paths} >= {
        "optuna_best_params.json",
        "optuna_trials.csv",
        "optuna_confirmation.csv",
    }
    assert all(expected_run_variant in str(path) for path in required_paths)

    non_ap_contract = dict(selection_contract)
    non_ap_contract["objective_metric"] = "log_loss"
    best_params_path.write_text(
        json.dumps({"selection_contract": non_ap_contract}),
        encoding="utf-8",
    )
    assert not launcher._lightgbm_complete("baseline", "time", START_TARGET)

    best_params_path.write_text(
        json.dumps({"tuning_sampling_contract": {"version": 1}}),
        encoding="utf-8",
    )
    assert not launcher._lightgbm_complete("baseline", "time", START_TARGET)

    for non_object_payload in ([], None):
        best_params_path.write_text(
            json.dumps(non_object_payload),
            encoding="utf-8",
        )
        assert not launcher._lightgbm_complete("baseline", "time", START_TARGET)


def test_completed_lightgbm_without_calibration_comparison_schedules_only_calibration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "DRY_RUN": "1",
            "SKIP_COMPLETED_MODELS": "1",
            "LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS": "1",
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    launcher.lightgbm_requested_targets = (START_TARGET,)
    launcher.lightgbm_target_label = "selected"
    scheduled_steps: list[tuple[str, list[str]]] = []
    skipped_steps: list[tuple[str, str]] = []

    monkeypatch.setattr(launcher, "_lightgbm_complete", lambda *_args: True)
    monkeypatch.setattr(
        launcher,
        "_lightgbm_calibration_comparison_complete",
        lambda *_args: False,
    )
    monkeypatch.setattr(
        launcher,
        "_run_step",
        lambda name, command: scheduled_steps.append((name, list(command))),
    )
    monkeypatch.setattr(
        launcher,
        "_skip_step",
        lambda name, reason: skipped_steps.append((name, reason)),
    )

    launcher._run_lightgbm_grid("baseline", "time")

    assert len(scheduled_steps) == 1
    step_name, command = scheduled_steps[0]
    assert step_name == "known_at_t_lightgbm_time_selected_calibration_only"
    assert command[:3] == [
        config.python_bin,
        "-m",
        "model.training.lightgbm_cli",
    ]
    assert "--calibration-only" in command
    assert command[command.index("--grid-targets") + 1] == START_TARGET
    assert all("--calibration-only" in scheduled for _, scheduled in scheduled_steps)
    assert skipped_steps == [
        (
            "known_at_t_lightgbm_time_selected",
            "complete base-model artifacts already exist for all requested targets",
        )
    ]


def test_completed_lightgbm_skips_calibration_refresh_when_disabled(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "DRY_RUN": "1",
            "SKIP_COMPLETED_MODELS": "1",
            "LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS": "0",
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    launcher.lightgbm_requested_targets = (START_TARGET,)
    launcher.lightgbm_target_label = "selected"
    skipped_steps: list[tuple[str, str]] = []

    monkeypatch.setattr(launcher, "_lightgbm_complete", lambda *_args: True)
    monkeypatch.setattr(
        launcher,
        "_lightgbm_calibration_comparison_complete",
        lambda *_args: pytest.fail(
            "Disabled calibration refresh must not inspect derived comparisons."
        ),
    )
    monkeypatch.setattr(
        launcher,
        "_run_step",
        lambda *_args: pytest.fail("A completed model must not schedule a CLI."),
    )
    monkeypatch.setattr(
        launcher,
        "_skip_step",
        lambda name, reason: skipped_steps.append((name, reason)),
    )

    launcher._run_lightgbm_grid("baseline", "time")

    assert skipped_steps == [
        (
            "known_at_t_lightgbm_time_selected",
            "complete base-model artifacts already exist for all requested targets",
        )
    ]


def test_lightgbm_calibration_completion_requires_current_contract(
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    completion_path, _model_path, completion = _write_lightgbm_calibration_completion(
        launcher
    )
    completion["contract_version"] = CALIBRATION_COMPARISON_CONTRACT_VERSION - 1
    completion_path.write_text(json.dumps(completion), encoding="utf-8")

    assert not launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )

    completion["contract_version"] = CALIBRATION_COMPARISON_CONTRACT_VERSION
    completion_path.write_text(json.dumps(completion), encoding="utf-8")

    assert launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )


@pytest.mark.parametrize("split_strategy", ("time", "resource_eic"))
def test_lightgbm_calibration_completion_accepts_exact_fresh_fit_context(
    split_strategy: str,
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    _write_lightgbm_calibration_completion(
        launcher,
        split_strategy=split_strategy,
        source_mode="fresh_fit_shared_heldout_predictions",
    )

    assert launcher._lightgbm_calibration_comparison_complete(
        "baseline", split_strategy, START_TARGET
    )


@pytest.mark.parametrize(
    ("section", "field", "replacement"),
    (
        ("completion", "target_column", ACTIVE_TARGET),
        ("source_context", "model_family", "analytics_logistic_regression"),
        ("source_context", "model_profile", "smard"),
        ("source_context", "model_name", "lightgbm_smard"),
        ("source_context", "information_set", "known_futures"),
        ("source_context", "split_strategy", "resource_eic"),
        ("source_context", "run_variant", "downsampled"),
        (
            "source_context",
            "source_mode",
            "unknown_comparison_source",
        ),
    ),
)
def test_lightgbm_calibration_completion_rejects_copied_target_or_run_context(
    section: str,
    field: str,
    replacement: str,
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    completion_path, _model_path, completion = _write_lightgbm_calibration_completion(
        launcher
    )
    container = completion if section == "completion" else completion[section]
    assert isinstance(container, dict)
    container[field] = replacement
    completion_path.write_text(json.dumps(completion), encoding="utf-8")

    assert not launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )


@pytest.mark.parametrize(
    "invalid_contract_part",
    (
        "non_positive_rows",
        "bad_input_signature",
        "noncanonical_split_plan",
        "mismatched_partition_metadata",
    ),
)
def test_lightgbm_calibration_completion_rejects_invalid_v3_metadata(
    invalid_contract_part: str,
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    completion_path, _model_path, completion = _write_lightgbm_calibration_completion(
        launcher
    )
    source_context = completion["source_context"]
    assert isinstance(source_context, dict)
    if invalid_contract_part == "non_positive_rows":
        completion["shared_calibration_rows"] = 0
    elif invalid_contract_part == "bad_input_signature":
        source_context["input_signature"] = "A" * 64
    elif invalid_contract_part == "noncanonical_split_plan":
        split_plan = source_context["split_plan"]
        assert isinstance(split_plan, dict)
        split_plan["unexpected"] = True
    else:
        completion["partition_metadata"] = {"split_strategy": "time"}
    completion_path.write_text(json.dumps(completion), encoding="utf-8")

    assert not launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )


@pytest.mark.parametrize(
    ("field", "replacement"),
    (
        ("run_label", "downsampled"),
        ("optuna_trials", 1),
    ),
)
def test_lightgbm_calibration_completion_rejects_wrong_fresh_fit_run_context(
    field: str,
    replacement: object,
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    completion_path, _model_path, completion = _write_lightgbm_calibration_completion(
        launcher,
        source_mode="fresh_fit_shared_heldout_predictions",
    )
    source_context = completion["source_context"]
    assert isinstance(source_context, dict)
    source_context[field] = replacement
    completion_path.write_text(json.dumps(completion), encoding="utf-8")

    assert not launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )


def test_lightgbm_calibration_completion_rejects_invalid_fresh_fit_partitions(
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    completion_path, _model_path, completion = _write_lightgbm_calibration_completion(
        launcher,
        source_mode="fresh_fit_shared_heldout_predictions",
    )
    partition_metadata = completion["partition_metadata"]
    assert isinstance(partition_metadata, dict)
    partition_metadata["threshold_start_timestamp"] = partition_metadata[
        "calibration_start_timestamp"
    ]
    completion_path.write_text(json.dumps(completion), encoding="utf-8")

    assert not launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )


def test_lightgbm_calibration_completion_rejects_changed_model_bundle(
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    _completion_path, model_path, _completion = _write_lightgbm_calibration_completion(
        launcher
    )

    assert launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )

    model_path.write_bytes(b"replacement model bundle")

    assert not launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )


def test_lightgbm_calibration_completion_rejects_swapped_derived_artifact(
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    _completion_path, model_path, _completion = _write_lightgbm_calibration_completion(
        launcher
    )

    assert launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )
    (model_path.parent.parent / "calibrations" / "calibration_metrics.csv").write_text(
        "calibration_method,metric\nisotonic,2.0\nsigmoid,2.0\n",
        encoding="utf-8",
    )

    assert not launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )


def test_lightgbm_calibration_completion_rejects_new_run_generation(
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    _completion_path, model_path, _completion = _write_lightgbm_calibration_completion(
        launcher
    )
    run_dir = model_path.parent.parent
    analysis_dir = run_dir / "analysis"

    assert launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )
    publish_run_generation(
        run_dir,
        run_id="2" * 32,
        context=RunGenerationContext(
            family="analytics_lightgbm",
            profile="baseline",
            target=START_TARGET,
            split="time",
            information_set="known_at_t",
            run_variant=DEFAULT_RUN_VARIANT,
            input_batch=None,
        ),
        model_bundle=model_path,
        test_predictions=analysis_dir / "test_predictions.parquet",
        metrics_json=analysis_dir / "metrics.json",
        metrics_csv=analysis_dir / "metrics.csv",
    )

    assert not launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )


def test_lightgbm_calibration_completion_rejects_unsealed_artifacts(
    tmp_path: Path,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    completion_path, _model_path, _completion = _write_lightgbm_calibration_completion(
        launcher
    )
    completion_path.unlink()

    assert not launcher._lightgbm_calibration_comparison_complete(
        "baseline", "time", START_TARGET
    )


def test_completed_lightgbm_with_calibration_comparison_skips_all_commands(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "DRY_RUN": "1",
            "SKIP_COMPLETED_MODELS": "1",
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    launcher.lightgbm_requested_targets = (START_TARGET,)
    launcher.lightgbm_target_label = "selected"
    skipped_steps: list[tuple[str, str]] = []

    monkeypatch.setattr(launcher, "_lightgbm_complete", lambda *_args: True)
    monkeypatch.setattr(
        launcher,
        "_lightgbm_calibration_comparison_complete",
        lambda *_args: True,
    )
    monkeypatch.setattr(
        launcher,
        "_run_step",
        lambda *_args: pytest.fail("A complete comparison must not schedule a CLI."),
    )
    monkeypatch.setattr(
        launcher,
        "_skip_step",
        lambda name, reason: skipped_steps.append((name, reason)),
    )

    launcher._run_lightgbm_grid("baseline", "time")

    assert skipped_steps == [
        (
            "known_at_t_lightgbm_time_selected",
            "complete base-model artifacts already exist for all requested targets",
        )
    ]


@pytest.mark.parametrize(
    ("optuna", "expected_variant"),
    ((False, "downsampled"), (True, "downsampled_optuna")),
)
def test_resume_rebuilds_grid_summary_from_exact_canonical_runs(
    tmp_path: Path,
    optuna: bool,
    expected_variant: str,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    targets = (START_TARGET, ACTIVE_TARGET)
    for index, target_column in enumerate(targets):
        run_dir = launcher._model_run_dir(
            model_family="lightgbm",
            model_type="baseline",
            split_strategy="time",
            target_column=target_column,
            downsampled=True,
            optuna=optuna,
        )
        metrics_path = tmp_path / run_dir / "analysis/metrics.json"
        metrics_path.parent.mkdir(parents=True)
        metrics_path.write_text(
            json.dumps({"raw_roc_auc": 0.7 + index / 10}),
            encoding="utf-8",
        )

    summary_dir = tmp_path / grid_summary_output_dir(
        Path("outputs/model/known_at_t"),
        model_family="lightgbm",
        model_profile="baseline",
        split_strategy="time",
        run_label="downsampled_1_to_9",
        optuna=optuna,
    )
    summary_dir.mkdir(parents=True)
    (summary_dir / "grid_metrics.json").write_text(
        '{"stale_target": {"raw_roc_auc": 0.1}}',
        encoding="utf-8",
    )
    (summary_dir / "grid_metadata.json").write_text(
        '{"preserved_detail": true}',
        encoding="utf-8",
    )

    launcher._refresh_grid_summary(
        model_family="lightgbm",
        model_type="baseline",
        split_strategy="time",
        target_columns=targets,
        downsampled=True,
        optuna=optuna,
    )

    metrics = json.loads(
        (summary_dir / "grid_metrics.json").read_text(encoding="utf-8")
    )
    metadata = json.loads(
        (summary_dir / "grid_metadata.json").read_text(encoding="utf-8")
    )
    assert list(metrics) == list(targets)
    assert metadata["target_columns"] == list(targets)
    assert metadata["run_variant"] == expected_variant
    assert "preserved_detail" not in metadata


@pytest.mark.parametrize(
    ("model_family", "model_type", "expected_model_name"),
    (
        ("lightgbm", "baseline", "lightgbm"),
        ("logistic_regression", "smard", "logistic_regression_smard"),
        (
            "persistence",
            "paired_baseline",
            "naive_current_state_paired_baseline",
        ),
    ),
)
def test_resume_summary_rebuild_supports_every_model_family(
    tmp_path: Path,
    model_family: str,
    model_type: str,
    expected_model_name: str,
) -> None:
    config = LauncherConfig.from_environment({}, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment={})
    run_dir = launcher._model_run_dir(
        model_family=model_family,
        model_type=model_type,
        split_strategy="resource_eic",
        target_column=START_TARGET,
    )
    metrics_path = tmp_path / run_dir / "analysis/metrics.json"
    metrics_path.parent.mkdir(parents=True)
    metrics_path.write_text('{"raw_roc_auc": 0.8}', encoding="utf-8")

    launcher._refresh_grid_summary(
        model_family=model_family,
        model_type=model_type,
        split_strategy="resource_eic",
        target_columns=(START_TARGET,),
    )

    summary_dir = tmp_path / grid_summary_output_dir(
        Path("outputs/model/known_at_t"),
        model_family=model_family,
        model_profile=model_type,
        split_strategy="resource_eic",
    )
    metadata = json.loads(
        (summary_dir / "grid_metadata.json").read_text(encoding="utf-8")
    )
    assert (summary_dir / "grid_metrics.csv").is_file()
    assert metadata["model_name"] == expected_model_name


@pytest.mark.parametrize(
    ("missing_artifact", "expects_training"),
    (
        (None, False),
        ("run_manifest", True),
        ("primary_metrics_csv", True),
        ("fixed_metrics_csv", True),
    ),
)
def test_logistic_skip_requires_primary_and_fixed_metrics_csv(
    tmp_path: Path,
    missing_artifact: str | None,
    expects_training: bool,
) -> None:
    project_root, fake_python = _isolated_launcher_project(tmp_path)
    artifact_paths = _write_logistic_completion_artifacts(project_root)
    if missing_artifact is not None:
        artifact_paths[missing_artifact].unlink()

    completed = _run_isolated_launcher(
        project_root=project_root,
        fake_python=fake_python,
        overrides={
            "RUN_LOGISTIC_TIME": "1",
            "LOGISTIC_TARGETS": START_TARGET,
        },
    )

    training_requested = "model.training.logistic_regression_cli" in completed.stdout
    assert training_requested is expects_training


@pytest.mark.parametrize(
    ("missing_artifact", "expected_command_count"),
    ((None, 0), ("baseline_metrics_csv", 1), ("baseline_run_manifest", 1)),
)
def test_persistence_skip_requires_complete_generation(
    tmp_path: Path,
    missing_artifact: str | None,
    expected_command_count: int,
) -> None:
    project_root, fake_python = _isolated_launcher_project(tmp_path)
    artifact_paths = _write_persistence_completion_artifacts(project_root)
    if missing_artifact is not None:
        artifact_paths[missing_artifact].unlink()

    completed = _run_isolated_launcher(
        project_root=project_root,
        fake_python=fake_python,
        overrides={"RUN_CURRENT_STATE_TIME": "1"},
    )

    command_count = completed.stdout.count("model.naive_current_state")
    assert command_count == expected_command_count
    if missing_artifact is not None:
        assert "--cohort-profile baseline" in completed.stdout


def test_default_orchestrator_dry_run_uses_complete_profile_split_matrix() -> None:
    environment = os.environ.copy()
    environment.update(
        {
            "DRY_RUN": "1",
            "PYTHON_BIN": Path(sys.executable).as_posix(),
        }
    )
    _add_source_path(environment)
    completed = subprocess.run(
        _orchestrator_command(),
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    step_names = re.findall(r"^==> (.+)$", completed.stdout, flags=re.MULTILINE)
    assert step_names == [
        "known_at_t_model_matrix_preflight",
        "known_at_t_lightgbm_time_all",
        "known_at_t_lightgbm_paired_baseline_time_all",
        "known_at_t_lightgbm_smard_time_all",
        "known_at_t_lightgbm_resource_eic_all",
        "known_at_t_lightgbm_paired_baseline_resource_eic_all",
        "known_at_t_lightgbm_smard_resource_eic_all",
        "known_at_t_naive_current_state_time_active",
        "known_at_t_naive_current_state_paired_baseline_time_active",
        "known_at_t_naive_current_state_resource_eic_active",
        "known_at_t_naive_current_state_paired_baseline_resource_eic_active",
        "known_at_t_logistic_regression_time_selected_targets",
        "known_at_t_logistic_regression_paired_baseline_time_selected_targets",
        "known_at_t_logistic_regression_smard_time_selected_targets",
        "known_at_t_logistic_regression_resource_eic_selected_targets",
        "known_at_t_logistic_regression_paired_baseline_resource_eic_selected_targets",
        "known_at_t_logistic_regression_smard_resource_eic_selected_targets",
    ]

    command_lines = [
        line.strip()
        for line in completed.stdout.splitlines()
        if line.strip().startswith("command:")
    ]
    preflight_commands = [line for line in command_lines if "model.preflight" in line]
    lightgbm_commands = [
        line for line in command_lines if "model.training.lightgbm_cli" in line
    ]
    logistic_commands = [
        line
        for line in command_lines
        if "model.training.logistic_regression_cli" in line
    ]
    current_state_commands = [
        line for line in command_lines if "model.naive_current_state" in line
    ]
    assert len(preflight_commands) == 1
    assert command_lines[0] == preflight_commands[0]
    preflight_command = preflight_commands[0]
    assert "--chunk-rows 500000" in preflight_command
    assert "--report-json" in preflight_command
    assert preflight_command.count("--matrix-group") == 16
    assert "early_stopping" in preflight_command
    assert "--limit" not in preflight_command
    assert len(lightgbm_commands) == 6
    assert len(logistic_commands) == 6
    assert len(current_state_commands) == 4
    assert all(
        "--matrix-preflight-complete" not in command
        for command in (
            *lightgbm_commands,
            *logistic_commands,
            *current_state_commands,
        )
    )
    for command in lightgbm_commands:
        assert "\\r" not in command
        assert command.count("new_unplanned_outage_start_next_") == 9
        assert command.count("unplanned_outage_active_next_") == 9
        assert "--device-type gpu" in command
        assert "--optuna 0" in command
    for command in logistic_commands:
        assert command.count("new_unplanned_outage_start_next_") == 9
        assert command.index(LATEST_START_TARGET) < command.index(START_TARGET)
        assert "--downsampled" not in command
    for command in current_state_commands:
        assert command.count("unplanned_outage_active_next_") == 9
        assert "new_unplanned_outage_start_next_" not in command
    assert (
        sum(
            "--input-parquet outputs/model/data_io/known_at_t.parquet" in command
            and "--cohort-profile baseline" in command
            for command in current_state_commands
        )
        == 2
    )
    assert (
        sum(
            "--input-parquet outputs/model/data_io/known_at_t_smard.parquet" in command
            and "--cohort-profile paired_baseline" in command
            for command in current_state_commands
        )
        == 2
    )
    assert all(
        "--model-type smard" not in command for command in current_state_commands
    )

    for commands in (lightgbm_commands, logistic_commands):
        assert sum("--model-type baseline" in command for command in commands) == 2
        assert (
            sum("--model-type paired_baseline" in command for command in commands) == 2
        )
        assert sum("--model-type smard" in command for command in commands) == 2
        assert (
            sum(
                "--input-parquet outputs/model/data_io/known_at_t.parquet" in command
                for command in commands
            )
            == 2
        )
        assert (
            sum(
                "--input-parquet outputs/model/data_io/known_at_t_smard.parquet"
                in command
                for command in commands
            )
            == 4
        )


def test_sequence_runs_each_family_information_sets_sequentially() -> None:
    environment = os.environ.copy()
    environment.update(
        {
            "DRY_RUN": "1",
            "PYTHON_BIN": Path(sys.executable).as_posix(),
            "MODEL_TYPES": "baseline",
            "SKIP_COMPLETED_MODELS": "0",
            "MODEL_INFORMATION_SETS": "known_at_t known_futures",
            "MODEL_TRAINING_SEQUENCE": (
                "lightgbm_both_then_downsampled_start_then_logistic_all"
            ),
        }
    )
    _add_source_path(environment)
    completed = subprocess.run(
        _orchestrator_command(),
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    phases = re.findall(
        r"^==> sequence phase: (.+)$",
        completed.stdout,
        flags=re.MULTILINE,
    )
    assert phases == [
        "known_at_t-lightgbm",
        "known_at_t-downsampled-start",
        "known_futures-lightgbm",
        "known_futures-downsampled-start",
        "known_at_t-logistic-all-start-targets",
        "known_at_t-logistic-downsampled-all-start-targets",
        "known_futures-logistic-all-start-targets",
        "known_futures-logistic-downsampled-all-start-targets",
    ]

    phase_outputs = {
        phase: completed.stdout.split(f"==> sequence phase: {phase}", maxsplit=1)[
            1
        ].split("==> sequence phase:", maxsplit=1)[0]
        for phase in phases
    }
    for information_set in ("known_at_t", "known_futures"):
        regular = phase_outputs[f"{information_set}-lightgbm"]
        regular_commands = [
            line
            for line in regular.splitlines()
            if "command:" in line and "model.training.lightgbm_cli" in line
        ]
        assert len(regular_commands) == 2
        assert all("--downsampled" not in command for command in regular_commands)
        assert (
            sum(
                command.count("new_unplanned_outage_start_next_")
                for command in regular_commands
            )
            == 18
        )
        assert (
            sum(
                command.count("unplanned_outage_active_next_")
                for command in regular_commands
            )
            == 18
        )

        downsampled = phase_outputs[f"{information_set}-downsampled-start"]
        downsampled_commands = [
            line
            for line in downsampled.splitlines()
            if "command:" in line and "model.training.lightgbm_cli" in line
        ]
        assert len(downsampled_commands) == 2
        assert all("--downsampled" in command for command in downsampled_commands)
        assert (
            sum(
                command.count("new_unplanned_outage_start_next_")
                for command in downsampled_commands
            )
            == 18
        )
        assert all(
            "unplanned_outage_active_next_" not in command
            for command in downsampled_commands
        )

        logistic = phase_outputs[f"{information_set}-logistic-all-start-targets"]
        logistic_commands = [
            line
            for line in logistic.splitlines()
            if "command:" in line and "model.training.logistic_regression_cli" in line
        ]
        assert len(logistic_commands) == 2
        assert (
            sum(
                command.count("new_unplanned_outage_start_next_")
                for command in logistic_commands
            )
            == 18
        )
        assert all(
            command.index(LATEST_START_TARGET) < command.index(START_TARGET)
            for command in logistic_commands
        )
        assert all("--downsampled" not in command for command in logistic_commands)

        downsampled_logistic = phase_outputs[
            f"{information_set}-logistic-downsampled-all-start-targets"
        ]
        downsampled_logistic_commands = [
            line
            for line in downsampled_logistic.splitlines()
            if "command:" in line and "model.training.logistic_regression_cli" in line
        ]
        assert len(downsampled_logistic_commands) == 2
        assert all(
            "--downsampled" in command for command in downsampled_logistic_commands
        )
        assert (
            sum(
                command.count("new_unplanned_outage_start_next_")
                for command in downsampled_logistic_commands
            )
            == 18
        )
        assert all(
            command.index(LATEST_START_TARGET) < command.index(START_TARGET)
            for command in downsampled_logistic_commands
        )
        assert all(
            "unplanned_outage_active_next_" not in command
            for command in downsampled_logistic_commands
        )


def _cache_bounded_target_sections(output: str) -> list[tuple[str, str]]:
    headings = re.findall(
        r"^==> cache-bounded target: (.+)$",
        output,
        flags=re.MULTILINE,
    )
    return [
        (
            heading,
            output.split(
                f"==> cache-bounded target: {heading}",
                maxsplit=1,
            )[1].split("==> cache-bounded target:", maxsplit=1)[0],
        )
        for heading in headings
    ]


def test_logistic_target_cache_sequence_groups_consumers_before_cleanup(
    tmp_path: Path,
) -> None:
    project_root, fake_python = _isolated_launcher_project(tmp_path)
    cache_root = tmp_path / "model-cache"
    targets = (LATEST_START_TARGET, START_TARGET)
    marker = (
        cache_root
        / "known_at_t/logistic_regression/baseline/time"
        / target_slug(targets[0])
        / "keep-in-dry-run"
    )
    marker.parent.mkdir(parents=True)
    marker.write_text("cache", encoding="utf-8")

    completed = _run_isolated_launcher(
        project_root=project_root,
        fake_python=fake_python,
        overrides={
            "MODEL_TRAINING_SEQUENCE": "logistic_target_cache_bounded",
            "MODEL_TYPES": "baseline paired_baseline smard",
            "LOGISTIC_TARGETS": " ".join(targets),
            "MODEL_CACHE_ROOT": str(cache_root),
            "SKIP_COMPLETED_MODELS": "0",
        },
    )

    output = completed.stdout
    assert output.count("model.preflight") == 2
    sections = _cache_bounded_target_sections(output)
    assert [heading for heading, _section in sections] == [
        f"{information_set}/logistic_regression/{target}"
        for information_set in ("known_at_t", "known_futures")
        for target in targets
    ]

    for heading, section in sections:
        information_set, _model_family, target = heading.split("/", maxsplit=2)
        other_target = targets[1] if target == targets[0] else targets[0]
        commands = [
            line
            for line in section.splitlines()
            if "command:" in line and "model.training.logistic_regression_cli" in line
        ]
        assert len(commands) == 12
        assert all(f"--grid-targets {target}" in command for command in commands)
        assert all(other_target not in command for command in commands)
        assert all(
            f"--information-set {information_set}" in command for command in commands
        )
        assert sum("--downsampled" in command for command in commands) == 6
        for model_type in ("baseline", "paired_baseline", "smard"):
            assert (
                sum(f"--model-type {model_type}" in command for command in commands)
                == 4
            )
        for split_strategy in ("time", "resource_eic"):
            assert (
                sum(
                    f"--split-strategy {split_strategy}" in command
                    for command in commands
                )
                == 6
            )

        cleanup_heading = (
            f"==> target cache cleanup: {information_set}/logistic_regression/{target}"
        )
        assert cleanup_heading in section
        assert section.rfind("model.training.logistic_regression_cli") < section.index(
            cleanup_heading
        )
        planned_paths = re.findall(r"^\s+planned: (.+)$", section, re.MULTILINE)
        assert len(planned_paths) == 6
        assert all(str(cache_root) in path for path in planned_paths)
        assert all(target_slug(target) in path for path in planned_paths)

    assert marker.read_text(encoding="utf-8") == "cache"


def test_lightgbm_target_cache_sequence_downsamples_only_start_targets(
    tmp_path: Path,
) -> None:
    project_root, fake_python = _isolated_launcher_project(tmp_path)
    cache_root = tmp_path / "model-cache"
    targets = (START_TARGET, ACTIVE_TARGET)
    marker = (
        cache_root
        / "known_at_t/lightgbm/baseline/time"
        / target_slug(targets[0])
        / "keep-in-dry-run"
    )
    marker.parent.mkdir(parents=True)
    marker.write_text("cache", encoding="utf-8")

    completed = _run_isolated_launcher(
        project_root=project_root,
        fake_python=fake_python,
        overrides={
            "MODEL_TRAINING_SEQUENCE": "lightgbm_target_cache_bounded",
            "MODEL_TYPES": "baseline smard",
            "LIGHTGBM_TARGETS": " ".join(targets),
            "MODEL_CACHE_ROOT": str(cache_root),
            "SKIP_COMPLETED_MODELS": "0",
        },
    )

    output = completed.stdout
    assert output.count("model.preflight") == 2
    known_at_t_preflight = output.index(
        "-m model.preflight --information-set known_at_t"
    )
    final_known_at_t_cleanup = output.index(
        f"==> target cache cleanup: known_at_t/lightgbm/{targets[-1]}"
    )
    known_futures_preflight = output.index(
        "-m model.preflight --information-set known_futures"
    )
    assert known_at_t_preflight < final_known_at_t_cleanup < known_futures_preflight
    sections = _cache_bounded_target_sections(output)
    assert [heading for heading, _section in sections] == [
        f"{information_set}/lightgbm/{target}"
        for information_set in ("known_at_t", "known_futures")
        for target in targets
    ]

    for heading, section in sections:
        information_set, _model_family, target = heading.split("/", maxsplit=2)
        other_target = targets[1] if target == targets[0] else targets[0]
        commands = [
            line
            for line in section.splitlines()
            if "command:" in line and "model.training.lightgbm_cli" in line
        ]
        expected_commands = 8 if target == START_TARGET else 4
        assert len(commands) == expected_commands
        assert all(f"--grid-targets {target}" in command for command in commands)
        assert all(other_target not in command for command in commands)
        assert all(
            f"--information-set {information_set}" in command for command in commands
        )
        expected_downsampled = 4 if target == START_TARGET else 0
        assert sum("--downsampled" in command for command in commands) == (
            expected_downsampled
        )
        for model_type in ("baseline", "smard"):
            expected_profile_commands = 4 if target == START_TARGET else 2
            assert (
                sum(f"--model-type {model_type}" in command for command in commands)
                == expected_profile_commands
            )
        for split_strategy in ("time", "resource_eic"):
            expected_split_commands = 4 if target == START_TARGET else 2
            assert (
                sum(
                    f"--split-strategy {split_strategy}" in command
                    for command in commands
                )
                == expected_split_commands
            )

        cleanup_heading = (
            f"==> target cache cleanup: {information_set}/lightgbm/{target}"
        )
        assert cleanup_heading in section
        assert section.rfind("model.training.lightgbm_cli") < section.index(
            cleanup_heading
        )
        planned_paths = re.findall(r"^\s+planned: (.+)$", section, re.MULTILINE)
        assert len(planned_paths) == 4
        assert all(str(cache_root) in path for path in planned_paths)
        assert all(target_slug(target) in path for path in planned_paths)

    assert marker.read_text(encoding="utf-8") == "cache"


@pytest.mark.parametrize(
    ("selected_information_set", "excluded_information_set"),
    (
        ("known_at_t", "known_futures"),
        ("known_futures", "known_at_t"),
    ),
)
def test_lightgbm_target_cache_sequence_can_select_one_information_set(
    tmp_path: Path,
    selected_information_set: str,
    excluded_information_set: str,
) -> None:
    project_root, fake_python = _isolated_launcher_project(tmp_path)

    completed = _run_isolated_launcher(
        project_root=project_root,
        fake_python=fake_python,
        overrides={
            "MODEL_TRAINING_SEQUENCE": "lightgbm_target_cache_bounded",
            "MODEL_INFORMATION_SETS": selected_information_set,
            "MODEL_TYPES": "baseline",
            "LIGHTGBM_TARGETS": START_TARGET,
        },
    )

    assert completed.stdout.count("model.preflight") == 1
    sections = _cache_bounded_target_sections(completed.stdout)
    assert [heading for heading, _section in sections] == [
        f"{selected_information_set}/lightgbm/{START_TARGET}"
    ]
    assert (
        f"-m model.preflight --information-set {selected_information_set}"
        in completed.stdout
    )
    assert f"--information-set {excluded_information_set}" not in completed.stdout
    assert (
        f"outputs/model/data_io/{selected_information_set}.parquet" in completed.stdout
    )
    assert (
        f"outputs/model/data_io/{excluded_information_set}.parquet"
        not in completed.stdout
    )


def test_cache_bounded_sequence_keeps_target_cache_when_training_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "MODEL_TRAINING_SEQUENCE": "logistic_target_cache_bounded",
            "MODEL_TYPES": "baseline",
            "LOGISTIC_TARGETS": START_TARGET,
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    cleanup_calls: list[tuple[str, str]] = []

    def prepare_single_plan(worker: TrainingLauncher) -> None:
        worker.logistic_requested_targets = (START_TARGET,)

    def fail_target(
        _worker: TrainingLauncher,
        *,
        model_family: str,
        target_column: str,
    ) -> None:
        raise RuntimeError(f"failed {model_family}/{target_column}")

    def record_cleanup(
        _worker: TrainingLauncher,
        *,
        model_family: str,
        target_column: str,
    ) -> None:
        cleanup_calls.append((model_family, target_column))

    monkeypatch.setattr(TrainingLauncher, "_prepare_single_plan", prepare_single_plan)
    monkeypatch.setattr(TrainingLauncher, "_run_cache_bounded_target", fail_target)
    monkeypatch.setattr(TrainingLauncher, "_cleanup_target_cache", record_cleanup)

    with pytest.raises(RuntimeError, match="failed logistic_regression"):
        launcher._run_cache_bounded_family_sequence(
            model_family=MODEL_FAMILY_LOGISTIC_REGRESSION
        )

    assert cleanup_calls == []


def test_cache_bounded_sequence_keeps_cache_when_artifact_validation_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "MODEL_TRAINING_SEQUENCE": "logistic_target_cache_bounded",
            "MODEL_TYPES": "baseline",
            "LOGISTIC_TARGETS": START_TARGET,
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    cleanup_calls: list[tuple[str, str]] = []

    def prepare_single_plan(worker: TrainingLauncher) -> None:
        worker.logistic_requested_targets = (START_TARGET,)

    def reject_artifacts(
        _worker: TrainingLauncher,
        *,
        model_family: str,
        target_column: str,
    ) -> None:
        raise LauncherConfigurationError(f"incomplete {model_family}/{target_column}")

    def record_cleanup(
        _worker: TrainingLauncher,
        *,
        model_family: str,
        target_column: str,
    ) -> None:
        cleanup_calls.append((model_family, target_column))

    monkeypatch.setattr(TrainingLauncher, "_prepare_single_plan", prepare_single_plan)
    monkeypatch.setattr(
        TrainingLauncher,
        "_run_cache_bounded_target",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        TrainingLauncher,
        "_require_cache_bounded_target_complete",
        reject_artifacts,
    )
    monkeypatch.setattr(TrainingLauncher, "_cleanup_target_cache", record_cleanup)

    with pytest.raises(LauncherConfigurationError, match="incomplete"):
        launcher._run_cache_bounded_family_sequence(
            model_family=MODEL_FAMILY_LOGISTIC_REGRESSION
        )

    assert cleanup_calls == []


def test_cache_bounded_validation_rejects_malformed_grid_metrics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "MODEL_TYPES": "baseline",
            "LOGISTIC_TARGETS": START_TARGET,
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})
    metrics_path = tmp_path / "completed-run/analysis/metrics.json"
    metrics_path.parent.mkdir(parents=True)
    metrics_path.write_text("{malformed", encoding="utf-8")

    monkeypatch.setattr(
        TrainingLauncher,
        "_logistic_complete",
        lambda *_args, **_kwargs: True,
    )
    monkeypatch.setattr(
        TrainingLauncher,
        "_model_run_dir",
        lambda *_args, **_kwargs: Path("completed-run"),
    )

    with pytest.raises(
        LauncherConfigurationError,
        match="Refusing target-cache cleanup",
    ):
        launcher._require_cache_bounded_target_complete(
            model_family=MODEL_FAMILY_LOGISTIC_REGRESSION,
            target_column=START_TARGET,
        )


def test_cache_bounded_lightgbm_validation_ignores_disabled_comparison_refresh(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = LauncherConfig.from_environment(
        {
            "MODEL_TYPES": "baseline",
            "LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS": "0",
        },
        project_root=tmp_path,
    )
    launcher = TrainingLauncher(config, environment={})

    monkeypatch.setattr(
        TrainingLauncher,
        "_lightgbm_complete",
        lambda *_args, **_kwargs: True,
    )
    monkeypatch.setattr(
        TrainingLauncher,
        "_lightgbm_calibration_comparison_complete",
        lambda *_args, **_kwargs: pytest.fail(
            "Disabled calibration refresh must not block cache cleanup."
        ),
    )
    monkeypatch.setattr(
        TrainingLauncher,
        "_model_run_dir",
        lambda *_args, **_kwargs: Path("completed-run"),
    )
    monkeypatch.setattr(
        TrainingLauncher,
        "_json_mapping_complete",
        lambda *_args, **_kwargs: True,
    )

    launcher._require_cache_bounded_target_complete(
        model_family=MODEL_FAMILY_LIGHTGBM,
        target_column=START_TARGET,
    )


def test_cache_bounded_sequence_requires_information_set_scoped_parquets(
    tmp_path: Path,
) -> None:
    environment = {
        "MODEL_TRAINING_SEQUENCE": "logistic_target_cache_bounded",
        "MODEL_PARQUET_BASELINE": "custom.parquet",
    }
    config = LauncherConfig.from_environment(environment, project_root=tmp_path)

    with pytest.raises(
        LauncherConfigurationError,
        match="cannot apply unsuffixed Parquet overrides safely",
    ):
        TrainingLauncher(config, environment=environment).run()


def test_cache_bounded_sequence_projects_scoped_parquet_overrides(
    tmp_path: Path,
) -> None:
    environment = {
        "MODEL_TRAINING_SEQUENCE": "logistic_target_cache_bounded",
        "MODEL_PARQUET_BASELINE_KNOWN_AT_T": "primary.parquet",
        "MODEL_PARQUET_BASELINE_KNOWN_FUTURES": "retrospective.parquet",
    }
    config = LauncherConfig.from_environment(environment, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment=environment)

    primary = launcher._cache_bounded_environment(
        information_set="known_at_t",
        model_family=MODEL_FAMILY_LOGISTIC_REGRESSION,
    )
    retrospective = launcher._cache_bounded_environment(
        information_set="known_futures",
        model_family=MODEL_FAMILY_LOGISTIC_REGRESSION,
    )

    assert primary["MODEL_PARQUET_BASELINE"] == "primary.parquet"
    assert retrospective["MODEL_PARQUET_BASELINE"] == "retrospective.parquet"


def test_cache_bounded_parallel_workers_receive_isolated_cache_roots(
    tmp_path: Path,
) -> None:
    cache_root = tmp_path / "model-cache"
    retrospective_cache = tmp_path / "retrospective-cache"
    environment = {
        "MODEL_TRAINING_SEQUENCE": "logistic_target_cache_bounded",
        "MODEL_INFORMATION_SET_WORKERS": "2",
        "MODEL_CACHE_ROOT": str(cache_root),
        "MODEL_CACHE_ROOT_KNOWN_FUTURES": str(retrospective_cache),
    }
    config = LauncherConfig.from_environment(environment, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment=environment)

    primary = launcher._cache_bounded_environment(
        information_set="known_at_t",
        model_family=MODEL_FAMILY_LOGISTIC_REGRESSION,
    )
    retrospective = launcher._cache_bounded_environment(
        information_set="known_futures",
        model_family=MODEL_FAMILY_LOGISTIC_REGRESSION,
    )

    assert primary["MODEL_CACHE_ROOT"] == str(cache_root / "known_at_t")
    assert retrospective["MODEL_CACHE_ROOT"] == str(retrospective_cache)
    assert primary["MODEL_INFORMATION_SET_WORKERS"] == "1"
    assert retrospective["MODEL_INFORMATION_SET_WORKERS"] == "1"


def test_cache_bounded_sequence_runs_two_information_sets_concurrently(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment = {
        "MODEL_TRAINING_SEQUENCE": "logistic_target_cache_bounded",
        "MODEL_INFORMATION_SET_WORKERS": "2",
    }
    config = LauncherConfig.from_environment(environment, project_root=tmp_path)
    launcher = TrainingLauncher(config, environment=environment)
    barrier = threading.Barrier(2)
    thread_ids: dict[str, int] = {}
    lock = threading.Lock()

    def record_worker(
        _launcher: TrainingLauncher,
        *,
        information_set: str,
        model_family: str,
    ) -> None:
        assert model_family == MODEL_FAMILY_LOGISTIC_REGRESSION
        with lock:
            thread_ids[information_set] = threading.get_ident()
        barrier.wait(timeout=5)

    monkeypatch.setattr(
        TrainingLauncher,
        "_run_cache_bounded_information_set",
        record_worker,
    )

    launcher._run_cache_bounded_family_sequence(
        model_family=MODEL_FAMILY_LOGISTIC_REGRESSION
    )

    assert set(thread_ids) == {"known_at_t", "known_futures"}
    assert len(set(thread_ids.values())) == 2


def test_smoke_preflight_matches_enabled_matrix_and_source_limit() -> None:
    environment = os.environ.copy()
    environment.update(
        {
            "DRY_RUN": "1",
            "PYTHON_BIN": Path(sys.executable).as_posix(),
            "SMOKE_TEST": "1",
            "MODEL_TYPES": "baseline",
            "RUN_LIGHTGBM_TIME": "0",
            "RUN_LIGHTGBM_RESOURCE_EIC": "0",
            "RUN_LOGISTIC_TIME": "1",
            "RUN_LOGISTIC_RESOURCE_EIC": "0",
            "RUN_CURRENT_STATE_TIME": "0",
            "RUN_CURRENT_STATE_RESOURCE_EIC": "0",
        }
    )
    _add_source_path(environment)
    completed = subprocess.run(
        _orchestrator_command(),
        cwd=PROJECT_ROOT,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    step_names = re.findall(r"^==> (.+)$", completed.stdout, flags=re.MULTILINE)
    assert step_names == [
        "known_at_t_model_matrix_preflight",
        "known_at_t_logistic_regression_time_selected_targets",
    ]
    preflight_command = next(
        line.strip()
        for line in completed.stdout.splitlines()
        if "command:" in line and "model.preflight" in line
    )
    assert preflight_command.count("--matrix-group") == 1
    assert "--limit 500000" in preflight_command
    assert "baseline time outputs/model/data_io/known_at_t.parquet" in preflight_command
    assert "paired_baseline" not in preflight_command
    assert "smard" not in preflight_command
