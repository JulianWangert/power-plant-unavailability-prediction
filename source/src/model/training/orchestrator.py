"""Internal orchestration for the repository's supported training matrices."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import importlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

from model.data_io.contracts import (
    ACTIVE_TARGET_COLUMNS,
    INFORMATION_SET_CHOICES,
    START_TARGET_COLUMNS,
)
from model.data_io.feature_sets import (
    INFORMATION_SET_KNOWN_AT_T,
    INFORMATION_SET_KNOWN_FUTURES,
    LIGHTGBM_MODEL_TYPE_CHOICES,
    LOGISTIC_MODEL_TYPE_CHOICES,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_NO_PEGEL_BASELINE,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
)
from model.data_io.preprocessing import get_target_class_count
from model.data_io.streaming.contracts import (
    CASE_CONTROL_SAMPLING_STRATEGY,
    OPTUNA_SAMPLING_STRATEGIES,
    SPLIT_STRATEGY_RESOURCE_EIC,
    SPLIT_STRATEGY_TIME,
    build_optuna_selection_contract,
    deserialize_streaming_split_plan,
    serialize_streaming_split_plan,
)
from model.evaluation.binary_decision import (
    DEFAULT_OPTUNA_MIN_PRECISION,
    DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
    DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
)
from model.evaluation.calibration_comparison import (
    CALIBRATION_COMPARISON_ARTIFACT_SIGNATURE_FIELDS,
    CALIBRATION_COMPARISON_COMPLETION_FIELDS,
    CALIBRATION_COMPARISON_CONTRACT_VERSION,
    CALIBRATION_COMPARISON_INTERPRETATION,
    CALIBRATION_COMPARISON_SEAL_FIELDS,
    DEFAULT_CALIBRATION_COMPARISON_METHODS,
    calibration_comparison_artifact_seal,
    calibration_comparison_artifact_paths,
    calibration_comparison_artifacts_valid,
    calibration_comparison_source_binding,
)
from model.evaluation.probability_calibration import streaming_partition_metadata
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_FAMILY_LOGISTIC_REGRESSION,
    MODEL_FAMILY_PERSISTENCE,
)
from model.output_paths import (
    DEFAULT_RUN_VARIANT,
    DOWNSAMPLED_RUN_LABEL,
    fixed_threshold_evaluation_dir,
    grid_summary_output_dir,
    probability_calibrations_dir,
    run_root_dir,
    run_variant_slug,
    target_slug,
)
from model.training.cache_lifecycle import (
    delete_target_cache_directories,
    target_cache_directories,
)
from model.training.common import model_cache_root
from model.training.lightgbm_support import OPTUNA_SEARCH_SPACE_VERSION


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)
MODEL_OUTPUT_DIR = Path("outputs/model")
LIGHTGBM_MODULE = "model.training.lightgbm_cli"
LOGISTIC_MODULE = "model.training.logistic_regression_cli"
CURRENT_STATE_MODULE = "model.naive_current_state"
MODEL_ARTIFACT_VALIDATOR_MODULE = "model.validate_model_artifact"
MODEL_PREFLIGHT_MODULE = "model.preflight"
SMOKE_TEST_ROW_LIMIT = "500000"
MODEL_TYPES = LIGHTGBM_MODEL_TYPE_CHOICES
INFORMATION_SETS = INFORMATION_SET_CHOICES
SINGLE_SEQUENCE = "single"
FULL_TRAINING_SEQUENCE = "lightgbm_both_then_downsampled_start_then_logistic_all"
LOGISTIC_TARGET_CACHE_SEQUENCE = "logistic_target_cache_bounded"
LIGHTGBM_TARGET_CACHE_SEQUENCE = "lightgbm_target_cache_bounded"
TRAINING_SEQUENCES = (
    SINGLE_SEQUENCE,
    FULL_TRAINING_SEQUENCE,
    LOGISTIC_TARGET_CACHE_SEQUENCE,
    LIGHTGBM_TARGET_CACHE_SEQUENCE,
)
LOGISTIC_TARGET_COLUMNS = tuple(reversed(START_TARGET_COLUMNS))
DEFAULT_LOGISTIC_TARGETS = " ".join(LOGISTIC_TARGET_COLUMNS)
CACHE_BOUNDED_SPLIT_STRATEGIES = ("time", "resource_eic")
CACHE_BOUNDED_PARQUET_VARIABLES = (
    "MODEL_PARQUET_BASELINE",
    "MODEL_PARQUET_SMARD",
    "MODEL_PARQUET_PAIRED_BASELINE",
)
TRUE_VALUES = frozenset(("1", "true", "TRUE", "yes", "YES"))
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
RUN_GENERATION_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
REQUIRED_DEPENDENCIES = (
    "joblib",
    "lightgbm",
    "matplotlib",
    "numpy",
    "pandas",
    "pyarrow",
    "shap",
    "sklearn",
)
OPTUNA_REQUIRED_DEPENDENCIES = ("optuna",)


class LauncherConfigurationError(ValueError):
    """Indicate that launcher environment configuration is invalid."""


class LauncherCommandError(RuntimeError):
    """Indicate that one model-training subprocess failed."""

    def __init__(self, returncode: int) -> None:
        super().__init__(f"Training command exited with status {returncode}.")
        self.returncode = returncode


def flag_enabled(value: str) -> bool:
    """Return whether an environment-style boolean flag is enabled."""

    return value in TRUE_VALUES


def _matches_json_contract(value: object, expected: object) -> bool:
    """Return whether two values have exactly the same finite JSON form."""

    try:
        return json.dumps(
            value,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ) == json.dumps(
            expected,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    except (TypeError, ValueError):
        return False


def _fresh_fit_partition_metadata_complete(
    value: object,
    *,
    split_strategy: str,
) -> bool:
    """Validate the exact partition summary emitted during a fresh fit."""

    if not isinstance(value, dict) or value.get("split_strategy") != split_strategy:
        return False
    if split_strategy == SPLIT_STRATEGY_TIME:
        timestamp_fields = (
            "calibration_start_timestamp",
            "threshold_start_timestamp",
            "test_start_timestamp",
        )
        if set(value) != {"split_strategy", *timestamp_fields}:
            return False
        timestamp_values = [value.get(field) for field in timestamp_fields]
        if not all(isinstance(item, str) for item in timestamp_values):
            return False
        try:
            timestamps = [datetime.fromisoformat(item) for item in timestamp_values]
        except ValueError:
            return False
        return (
            all(
                timestamp.tzinfo is not None
                and timestamp.utcoffset() is not None
                and str(timestamp) == raw_value
                for timestamp, raw_value in zip(
                    timestamps, timestamp_values, strict=True
                )
            )
            and timestamps[0] < timestamps[1] < timestamps[2]
        )
    if split_strategy == SPLIT_STRATEGY_RESOURCE_EIC:
        count_fields = (
            "train_resource_count",
            "calibration_resource_count",
            "threshold_resource_count",
            "test_resource_count",
        )
        if set(value) != {"split_strategy", *count_fields}:
            return False
        return all(
            type(value.get(field)) is float
            and math.isfinite(value[field])
            and value[field] > 0.0
            and value[field].is_integer()
            for field in count_fields
        )
    return False


def resolve_target_columns(target_group: str) -> tuple[str, ...]:
    """Return target columns for a launcher target-group name."""

    if target_group == "active":
        return tuple(ACTIVE_TARGET_COLUMNS)
    if target_group == "all":
        return (*START_TARGET_COLUMNS, *ACTIVE_TARGET_COLUMNS)
    if target_group == "start":
        return tuple(START_TARGET_COLUMNS)
    raise LauncherConfigurationError(f"Unsupported target group: {target_group}")


def model_series_name(model_base: str, model_type: str) -> str:
    """Return the training CLI's model-series name for a profile."""

    if model_type == "baseline":
        return model_base
    if model_type == MODEL_TYPE_CALENDAR_HISTORY:
        return f"{model_base}_calendar_history"
    if model_type == MODEL_TYPE_PAIRED_CALENDAR_HISTORY:
        return f"{model_base}_paired_calendar_history"
    if model_type == MODEL_TYPE_NO_PEGEL_BASELINE:
        return f"{model_base}_no_pegel_baseline"
    if model_type == "paired_baseline":
        return f"{model_base}_paired_baseline"
    if model_type == "smard":
        return f"{model_base}_smard"
    raise LauncherConfigurationError(f"Unsupported model type: {model_type}")


def _environment_value(
    environment: Mapping[str, str],
    name: str,
    default: str,
    *,
    preserve_empty: bool = False,
) -> str:
    value = environment.get(name)
    if value is None or (value == "" and not preserve_empty):
        return default
    return value


def _default_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


@dataclass(frozen=True)
class LightGBMOptunaSettings:
    """Python-owned settings shared by the two LightGBM Optuna variants."""

    trials: int = 100
    timeout_seconds: int | None = None
    early_stopping_rounds: int = 100
    training_rows: int = 160_000
    search_validation_rows: int = 100_000
    confirmation_validation_rows: int = 0
    confirmation_top_k: int = 5
    sampling_strategy: str = "reservoir"

    def __post_init__(self) -> None:
        if self.trials <= 0:
            raise LauncherConfigurationError("Optuna trials must be positive.")
        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            raise LauncherConfigurationError("Optuna timeout must be positive.")
        if self.early_stopping_rounds <= 0:
            raise LauncherConfigurationError(
                "Optuna early-stopping rounds must be positive."
            )
        if self.training_rows <= 0:
            raise LauncherConfigurationError("Optuna training rows must be positive.")
        if self.search_validation_rows <= 0:
            raise LauncherConfigurationError(
                "Optuna search-validation rows must be positive."
            )
        if self.confirmation_validation_rows < 0:
            raise LauncherConfigurationError(
                "Optuna confirmation-validation rows must be non-negative."
            )
        if self.confirmation_top_k <= 0:
            raise LauncherConfigurationError(
                "Optuna confirmation top-k must be positive."
            )
        if self.sampling_strategy not in OPTUNA_SAMPLING_STRATEGIES:
            valid_values = ", ".join(OPTUNA_SAMPLING_STRATEGIES)
            raise LauncherConfigurationError(
                f"Optuna sampling strategy must be one of: {valid_values}."
            )


DEFAULT_OPTUNA_SETTINGS = LightGBMOptunaSettings()


@dataclass(frozen=True)
class LauncherConfig:
    """Resolved environment configuration for one launcher invocation."""

    project_root: Path
    python_bin: str
    run_id: str
    log_dir: Path
    training_sequence: str
    information_set: str
    cache_bounded_information_sets: tuple[str, ...]
    information_set_workers: int
    model_types: tuple[str, ...]
    run_lightgbm_time: str
    run_lightgbm_resource_eic: str
    run_logistic_time: str
    run_logistic_resource_eic: str
    run_current_state_time: str
    run_current_state_resource_eic: str
    skip_completed_models: str
    lightgbm_refresh_completed_calibrations: str
    dry_run: str
    model_parquet_baseline: str
    model_parquet_smard: str
    model_parquet_paired_baseline: str
    lightgbm_target_group: str
    lightgbm_targets_raw: str
    lightgbm_downsampled: str
    lightgbm_optuna: str
    logistic_targets_raw: str
    logistic_downsampled: str
    current_state_target_group: str
    logistic_max_epochs: str
    logistic_min_epochs: str
    logistic_early_stopping: str
    logistic_early_stopping_patience: str
    logistic_early_stopping_min_delta: str
    logistic_early_stopping_validation_fraction: str
    logistic_early_stopping_metric: str
    logistic_penalty: str
    logistic_alpha: str
    logistic_l1_ratio: str
    logistic_threshold_objective_metric: str
    logistic_threshold_min_precision: str
    logistic_threshold_min_true_positives: str
    logistic_threshold_min_predicted_positives: str
    logistic_chunk_rows: str
    lightgbm_device_type: str
    lightgbm_chunk_rows: str
    current_state_chunk_rows: str
    model_preflight_chunk_rows: str
    smoke_test: str
    mplconfigdir: Path

    @classmethod
    def from_environment(
        cls,
        environment: Mapping[str, str],
        *,
        project_root: Path = PROJECT_ROOT,
    ) -> LauncherConfig:
        """Resolve one launcher configuration from environment variables.

        Args:
            environment: Environment values projected by the public launchers.
            project_root: Repository root used for default output paths.

        Returns:
            Validated launcher configuration.
        """

        root = project_root.resolve()
        information_set = _environment_value(
            environment,
            "MODEL_INFORMATION_SET",
            "known_at_t",
        )
        if information_set not in INFORMATION_SETS:
            raise LauncherConfigurationError(
                "MODEL_INFORMATION_SET must be known_at_t or known_futures."
            )

        training_sequence = _environment_value(
            environment,
            "MODEL_TRAINING_SEQUENCE",
            SINGLE_SEQUENCE,
        )
        if training_sequence not in TRAINING_SEQUENCES:
            raise LauncherConfigurationError(
                f"Unsupported MODEL_TRAINING_SEQUENCE: {training_sequence}."
            )

        requested_cache_bounded_information_sets = tuple(
            _environment_value(
                environment,
                "MODEL_INFORMATION_SETS",
                " ".join(INFORMATION_SETS),
            ).split()
        )
        valid_cache_bounded_information_sets = (
            (INFORMATION_SET_KNOWN_AT_T,),
            (INFORMATION_SET_KNOWN_FUTURES,),
            INFORMATION_SETS,
        )
        if training_sequence in {
            LOGISTIC_TARGET_CACHE_SEQUENCE,
            LIGHTGBM_TARGET_CACHE_SEQUENCE,
        }:
            if (
                requested_cache_bounded_information_sets
                not in valid_cache_bounded_information_sets
            ):
                raise LauncherConfigurationError(
                    "MODEL_INFORMATION_SETS must be known_at_t, known_futures, or "
                    "'known_at_t known_futures' in that order."
                )
            cache_bounded_information_sets = requested_cache_bounded_information_sets
        else:
            cache_bounded_information_sets = INFORMATION_SETS

        information_set_workers_raw = _environment_value(
            environment,
            "MODEL_INFORMATION_SET_WORKERS",
            "1",
        )
        try:
            information_set_workers = int(information_set_workers_raw)
        except ValueError as exc:
            raise LauncherConfigurationError(
                "MODEL_INFORMATION_SET_WORKERS must be 1 or 2."
            ) from exc
        if information_set_workers not in (1, len(INFORMATION_SETS)):
            raise LauncherConfigurationError(
                "MODEL_INFORMATION_SET_WORKERS must be 1 or 2."
            )
        if (
            information_set_workers > 1
            and training_sequence == LIGHTGBM_TARGET_CACHE_SEQUENCE
        ):
            raise LauncherConfigurationError(
                "The cache-bounded LightGBM sequence requires "
                "MODEL_INFORMATION_SET_WORKERS=1 so known_at_t finishes before "
                "known_futures starts."
            )
        if (
            information_set_workers > 1
            and training_sequence != LOGISTIC_TARGET_CACHE_SEQUENCE
        ):
            raise LauncherConfigurationError(
                "MODEL_INFORMATION_SET_WORKERS=2 is supported only by the "
                "cache-bounded Logistic family sequence."
            )
        if information_set_workers > len(cache_bounded_information_sets):
            raise LauncherConfigurationError(
                "MODEL_INFORMATION_SET_WORKERS=2 requires "
                "MODEL_INFORMATION_SETS='known_at_t known_futures'."
            )

        model_types = tuple(
            _environment_value(
                environment,
                "MODEL_TYPES",
                "baseline paired_baseline smard",
            ).split()
        )
        if not model_types:
            raise LauncherConfigurationError(
                "MODEL_TYPES must contain baseline, calendar_history, "
                "paired_calendar_history, no_pegel_baseline, paired_baseline, "
                "smard, or a combination."
            )
        unsupported_model_types = [
            model_type for model_type in model_types if model_type not in MODEL_TYPES
        ]
        if unsupported_model_types:
            raise LauncherConfigurationError(
                "MODEL_TYPES must contain only baseline, calendar_history, "
                "paired_calendar_history, no_pegel_baseline, paired_baseline, "
                "and smard; "
                f"got {unsupported_model_types[0]}."
            )

        run_id = _environment_value(environment, "RUN_ID", _default_run_id())
        log_dir = Path(
            _environment_value(
                environment,
                "LOG_DIR",
                str(root / "outputs/model/training_logs" / run_id),
            )
        )
        baseline_parquet = _environment_value(
            environment,
            "MODEL_PARQUET_BASELINE",
            f"outputs/model/data_io/{information_set}.parquet",
        )
        smard_parquet = _environment_value(
            environment,
            "MODEL_PARQUET_SMARD",
            f"outputs/model/data_io/{information_set}_smard.parquet",
        )
        lightgbm_downsampled = _environment_value(
            environment, "LIGHTGBM_DOWNSAMPLED", "0"
        )
        lightgbm_optuna = _environment_value(environment, "LIGHTGBM_OPTUNA", "0")
        run_logistic_time = _environment_value(
            environment,
            "RUN_LOGISTIC_TIME",
            "1",
        )
        run_logistic_resource_eic = _environment_value(
            environment,
            "RUN_LOGISTIC_RESOURCE_EIC",
            "1",
        )
        return cls(
            project_root=root,
            python_bin=_environment_value(
                environment,
                "PYTHON_BIN",
                sys.executable,
            ),
            run_id=run_id,
            log_dir=log_dir,
            training_sequence=training_sequence,
            information_set=information_set,
            cache_bounded_information_sets=cache_bounded_information_sets,
            information_set_workers=information_set_workers,
            model_types=model_types,
            run_lightgbm_time=_environment_value(environment, "RUN_LIGHTGBM_TIME", "1"),
            run_lightgbm_resource_eic=_environment_value(
                environment, "RUN_LIGHTGBM_RESOURCE_EIC", "1"
            ),
            run_logistic_time=run_logistic_time,
            run_logistic_resource_eic=run_logistic_resource_eic,
            run_current_state_time=_environment_value(
                environment, "RUN_CURRENT_STATE_TIME", "1"
            ),
            run_current_state_resource_eic=_environment_value(
                environment, "RUN_CURRENT_STATE_RESOURCE_EIC", "1"
            ),
            skip_completed_models=_environment_value(
                environment, "SKIP_COMPLETED_MODELS", "0"
            ),
            lightgbm_refresh_completed_calibrations=_environment_value(
                environment,
                "LIGHTGBM_REFRESH_COMPLETED_CALIBRATIONS",
                "1",
            ),
            dry_run=_environment_value(environment, "DRY_RUN", "0"),
            model_parquet_baseline=baseline_parquet,
            model_parquet_smard=smard_parquet,
            model_parquet_paired_baseline=_environment_value(
                environment,
                "MODEL_PARQUET_PAIRED_BASELINE",
                smard_parquet,
            ),
            lightgbm_target_group=_environment_value(
                environment, "LIGHTGBM_TARGET_GROUP", "all"
            ),
            lightgbm_targets_raw=_environment_value(
                environment,
                "LIGHTGBM_TARGETS",
                "",
                preserve_empty=True,
            ),
            lightgbm_downsampled=lightgbm_downsampled,
            lightgbm_optuna=lightgbm_optuna,
            logistic_targets_raw=_environment_value(
                environment,
                "LOGISTIC_TARGETS",
                DEFAULT_LOGISTIC_TARGETS,
            ),
            logistic_downsampled=_environment_value(
                environment, "LOGISTIC_DOWNSAMPLED", "0"
            ),
            current_state_target_group=_environment_value(
                environment, "CURRENT_STATE_TARGET_GROUP", "active"
            ),
            logistic_max_epochs=_environment_value(
                environment, "LOGISTIC_MAX_EPOCHS", "20"
            ),
            logistic_min_epochs=_environment_value(
                environment, "LOGISTIC_MIN_EPOCHS", "3"
            ),
            logistic_early_stopping=_environment_value(
                environment, "LOGISTIC_EARLY_STOPPING", "1"
            ),
            logistic_early_stopping_patience=_environment_value(
                environment, "LOGISTIC_EARLY_STOPPING_PATIENCE", "5"
            ),
            logistic_early_stopping_min_delta=_environment_value(
                environment, "LOGISTIC_EARLY_STOPPING_MIN_DELTA", "0.0001"
            ),
            logistic_early_stopping_validation_fraction=_environment_value(
                environment,
                "LOGISTIC_EARLY_STOPPING_VALIDATION_FRACTION",
                "0.2",
            ),
            logistic_early_stopping_metric=_environment_value(
                environment, "LOGISTIC_EARLY_STOPPING_METRIC", "log_loss"
            ),
            logistic_penalty=_environment_value(environment, "LOGISTIC_PENALTY", "l2"),
            logistic_alpha=_environment_value(environment, "LOGISTIC_ALPHA", "0.0001"),
            logistic_l1_ratio=_environment_value(
                environment, "LOGISTIC_L1_RATIO", "0.15"
            ),
            logistic_threshold_objective_metric=_environment_value(
                environment,
                "LOGISTIC_THRESHOLD_OBJECTIVE_METRIC",
                "matthews_corrcoef",
            ),
            logistic_threshold_min_precision=_environment_value(
                environment, "LOGISTIC_THRESHOLD_MIN_PRECISION", "0.05"
            ),
            logistic_threshold_min_true_positives=_environment_value(
                environment, "LOGISTIC_THRESHOLD_MIN_TRUE_POSITIVES", "5"
            ),
            logistic_threshold_min_predicted_positives=_environment_value(
                environment, "LOGISTIC_THRESHOLD_MIN_PREDICTED_POSITIVES", "50"
            ),
            logistic_chunk_rows=_environment_value(
                environment, "LOGISTIC_CHUNK_ROWS", "100000"
            ),
            lightgbm_device_type=_environment_value(
                environment, "LIGHTGBM_DEVICE_TYPE", "gpu"
            ),
            lightgbm_chunk_rows=_environment_value(
                environment, "LIGHTGBM_CHUNK_ROWS", "500000"
            ),
            current_state_chunk_rows=_environment_value(
                environment, "CURRENT_STATE_CHUNK_ROWS", "500000"
            ),
            model_preflight_chunk_rows=_environment_value(
                environment, "MODEL_PREFLIGHT_CHUNK_ROWS", "500000"
            ),
            smoke_test=_environment_value(environment, "SMOKE_TEST", "0"),
            mplconfigdir=Path(
                _environment_value(
                    environment,
                    "MPLCONFIGDIR",
                    str(root / "outputs/model/.matplotlib"),
                )
            ),
        )

    @property
    def training_enabled(self) -> bool:
        """Return whether at least one training grid is enabled."""

        return any(
            flag_enabled(value)
            for value in (
                self.run_lightgbm_time,
                self.run_lightgbm_resource_eic,
                self.run_logistic_time,
                self.run_logistic_resource_eic,
                self.run_current_state_time,
                self.run_current_state_resource_eic,
            )
        )

    @property
    def current_state_enabled(self) -> bool:
        """Return whether a current-state grid is enabled."""

        return flag_enabled(self.run_current_state_time) or flag_enabled(
            self.run_current_state_resource_eic
        )

    def model_parquet_for_type(self, model_type: str) -> str:
        """Return the configured parquet path for a model profile."""

        if model_type in {
            "baseline",
            MODEL_TYPE_CALENDAR_HISTORY,
            MODEL_TYPE_NO_PEGEL_BASELINE,
        }:
            return self.model_parquet_baseline
        if model_type == "paired_baseline":
            return self.model_parquet_paired_baseline
        if model_type == MODEL_TYPE_PAIRED_CALENDAR_HISTORY:
            return self.model_parquet_paired_baseline
        if model_type == "smard":
            return self.model_parquet_smard
        raise LauncherConfigurationError(f"Unsupported model type: {model_type}")


class TrainingLauncher:
    """Build, validate, and execute the configured model-training plan."""

    def __init__(
        self,
        config: LauncherConfig,
        *,
        environment: Mapping[str, str] | None = None,
        lightgbm_optuna_settings: LightGBMOptunaSettings = (DEFAULT_OPTUNA_SETTINGS),
    ) -> None:
        self.config = config
        self.environment = dict(os.environ if environment is None else environment)
        self.lightgbm_optuna_settings = lightgbm_optuna_settings
        self.lightgbm_requested_targets: tuple[str, ...] = ()
        self.lightgbm_target_label = config.lightgbm_target_group
        self.logistic_requested_targets: tuple[str, ...] = ()
        self.logistic_target_label = "selected_targets"
        self.current_state_requested_targets: tuple[str, ...] = ()
        self.defer_grid_summary = False

    @property
    def lightgbm_model_types(self) -> tuple[str, ...]:
        """Return configured profiles supported by LightGBM."""

        return tuple(
            model_type
            for model_type in self.config.model_types
            if model_type in LIGHTGBM_MODEL_TYPE_CHOICES
        )

    @property
    def logistic_model_types(self) -> tuple[str, ...]:
        """Return configured profiles supported by Logistic regression."""

        return tuple(
            model_type
            for model_type in self.config.model_types
            if model_type in LOGISTIC_MODEL_TYPE_CHOICES
        )

    def _model_types_for_family(self, model_family: str) -> tuple[str, ...]:
        if model_family == MODEL_FAMILY_LIGHTGBM:
            return self.lightgbm_model_types
        if model_family == MODEL_FAMILY_LOGISTIC_REGRESSION:
            return self.logistic_model_types
        raise LauncherConfigurationError(
            f"Unsupported model family for profile routing: {model_family}."
        )

    @staticmethod
    def _run_resilient_step(
        *,
        label: str,
        action: Callable[[], None],
        failures: list[tuple[str, Exception]],
    ) -> bool:
        try:
            action()
        except (LauncherCommandError, LauncherConfigurationError) as exc:
            returncode = exc.returncode if isinstance(exc, LauncherCommandError) else 1
            failures.append((label, exc))
            print(
                f"Training step failed: {label}; exit={returncode}; "
                f"cause={exc}; continuing with the remaining steps.",
                file=sys.stderr,
                flush=True,
            )
            return False
        return True

    @staticmethod
    def _raise_recorded_failures(
        failures: Sequence[tuple[str, Exception]],
    ) -> None:
        if not failures:
            return
        print(
            f"Training plan completed with {len(failures)} failed step(s):",
            file=sys.stderr,
        )
        for label, exc in failures:
            returncode = exc.returncode if isinstance(exc, LauncherCommandError) else 1
            print(f"  - {label} (exit {returncode})", file=sys.stderr)
        command_failure = next(
            (exc for _label, exc in failures if isinstance(exc, LauncherCommandError)),
            None,
        )
        if command_failure is not None:
            raise LauncherCommandError(command_failure.returncode)
        details = "; ".join(f"{label}: {exc}" for label, exc in failures)
        raise LauncherConfigurationError(
            f"Training plan completed with configuration failures: {details}"
        )

    def run(self) -> None:
        """Execute the configured sequence or single training plan."""

        if self.config.training_sequence == LOGISTIC_TARGET_CACHE_SEQUENCE:
            self._run_cache_bounded_family_sequence(
                model_family=MODEL_FAMILY_LOGISTIC_REGRESSION
            )
            return
        if self.config.training_sequence == LIGHTGBM_TARGET_CACHE_SEQUENCE:
            self._run_cache_bounded_family_sequence(model_family=MODEL_FAMILY_LIGHTGBM)
            return
        if self.config.training_sequence == FULL_TRAINING_SEQUENCE:
            self._run_full_sequence()
            return

        self._prepare_single_plan()

        failures: list[tuple[str, Exception]] = []

        if flag_enabled(self.config.run_lightgbm_time):
            for model_type in self.lightgbm_model_types:
                self._run_resilient_step(
                    label=f"lightgbm/{model_type}/time",
                    action=lambda model_type=model_type: self._run_lightgbm_grid(
                        model_type, "time"
                    ),
                    failures=failures,
                )
        if flag_enabled(self.config.run_lightgbm_resource_eic):
            for model_type in self.lightgbm_model_types:
                self._run_resilient_step(
                    label=f"lightgbm/{model_type}/resource_eic",
                    action=lambda model_type=model_type: self._run_lightgbm_grid(
                        model_type, "resource_eic"
                    ),
                    failures=failures,
                )

        if flag_enabled(self.config.run_current_state_time):
            for model_type in ("baseline", "paired_baseline"):
                self._run_resilient_step(
                    label=f"naive_current_state/{model_type}/time",
                    action=lambda model_type=model_type: self._run_current_state_grid(
                        model_type, "time"
                    ),
                    failures=failures,
                )
        if flag_enabled(self.config.run_current_state_resource_eic):
            for model_type in ("baseline", "paired_baseline"):
                self._run_resilient_step(
                    label=f"naive_current_state/{model_type}/resource_eic",
                    action=lambda model_type=model_type: self._run_current_state_grid(
                        model_type, "resource_eic"
                    ),
                    failures=failures,
                )

        if flag_enabled(self.config.run_logistic_time):
            for model_type in self.logistic_model_types:
                self._run_resilient_step(
                    label=f"logistic_regression/{model_type}/time",
                    action=lambda model_type=model_type: self._run_logistic_grid(
                        model_type, "time"
                    ),
                    failures=failures,
                )
        if flag_enabled(self.config.run_logistic_resource_eic):
            for model_type in self.logistic_model_types:
                self._run_resilient_step(
                    label=f"logistic_regression/{model_type}/resource_eic",
                    action=lambda model_type=model_type: self._run_logistic_grid(
                        model_type, "resource_eic"
                    ),
                    failures=failures,
                )

        self._raise_recorded_failures(failures)

        print()
        print(f"Training plan finished. Logs: {self.config.log_dir}")

    def _prepare_single_plan(self) -> None:
        """Resolve, validate, and preflight one configured training plan."""

        self._resolve_target_grids()
        if not flag_enabled(self.config.dry_run):
            self._project_path(self.config.log_dir).mkdir(
                parents=True,
                exist_ok=True,
            )
            self._project_path(self.config.mplconfigdir).mkdir(
                parents=True,
                exist_ok=True,
            )
            if self.config.training_enabled:
                self._check_dependencies()
                self._require_training_inputs()

        if self.config.training_enabled:
            self._run_model_matrix_preflight()

    def _resolve_target_grids(self) -> None:
        if self.config.lightgbm_targets_raw:
            self.lightgbm_requested_targets = tuple(
                self.config.lightgbm_targets_raw.split()
            )
            self.lightgbm_target_label = "selected"
        else:
            self.lightgbm_requested_targets = resolve_target_columns(
                self.config.lightgbm_target_group
            )
            self.lightgbm_target_label = self.config.lightgbm_target_group
        self.logistic_requested_targets = tuple(
            self.config.logistic_targets_raw.split()
        )
        self.current_state_requested_targets = resolve_target_columns(
            self.config.current_state_target_group
        )

        if not self.lightgbm_requested_targets:
            raise LauncherConfigurationError(
                "The LightGBM target grid must not be empty."
            )
        if not self.logistic_requested_targets:
            raise LauncherConfigurationError("LOGISTIC_TARGETS must not be empty.")
        if not self.current_state_requested_targets:
            raise LauncherConfigurationError(
                "The current-state target grid must not be empty."
            )

    def _run_cache_bounded_family_sequence(self, *, model_family: str) -> None:
        """Run one model family target by target and release large target caches."""

        if model_family not in {
            MODEL_FAMILY_LIGHTGBM,
            MODEL_FAMILY_LOGISTIC_REGRESSION,
        }:
            raise LauncherConfigurationError(
                f"Unsupported cache-bounded model family: {model_family}."
            )
        generic_parquet_overrides = tuple(
            variable
            for variable in CACHE_BOUNDED_PARQUET_VARIABLES
            if self.environment.get(variable, "").strip()
        )
        if generic_parquet_overrides:
            override_names = ", ".join(generic_parquet_overrides)
            raise LauncherConfigurationError(
                "Cache-bounded sequences span both information sets and cannot "
                f"apply unsuffixed Parquet overrides safely: {override_names}. "
                "Use the _KNOWN_AT_T and _KNOWN_FUTURES suffixed variables."
            )

        failures: list[tuple[str, Exception]] = []
        if self.config.information_set_workers == 1:
            for information_set in self.config.cache_bounded_information_sets:
                self._run_resilient_step(
                    label=f"{information_set}/{model_family}",
                    action=lambda information_set=information_set: (
                        self._run_cache_bounded_information_set(
                            information_set=information_set,
                            model_family=model_family,
                        )
                    ),
                    failures=failures,
                )
        else:
            with ThreadPoolExecutor(
                max_workers=self.config.information_set_workers,
                thread_name_prefix=f"{model_family}-information-set",
            ) as executor:
                futures = tuple(
                    (
                        information_set,
                        executor.submit(
                            self._run_cache_bounded_information_set,
                            information_set=information_set,
                            model_family=model_family,
                        ),
                    )
                    for information_set in self.config.cache_bounded_information_sets
                )
                for information_set, future in futures:
                    self._run_resilient_step(
                        label=f"{information_set}/{model_family}",
                        action=future.result,
                        failures=failures,
                    )

        self._raise_recorded_failures(failures)

        print()
        print(f"Training plan finished. Logs: {self.config.log_dir}")

    def _run_cache_bounded_information_set(
        self,
        *,
        information_set: str,
        model_family: str,
    ) -> None:
        """Run one information set with an isolated planner and cache namespace."""

        child_environment = self._cache_bounded_environment(
            information_set=information_set,
            model_family=model_family,
        )
        child_config = LauncherConfig.from_environment(
            child_environment,
            project_root=self.config.project_root,
        )
        planner = TrainingLauncher(
            child_config,
            environment=child_environment,
            lightgbm_optuna_settings=self.lightgbm_optuna_settings,
        )

        print()
        print(f"==> cache-bounded information set: {information_set}/{model_family}")
        planner._prepare_single_plan()
        requested_targets = (
            planner.logistic_requested_targets
            if model_family == MODEL_FAMILY_LOGISTIC_REGRESSION
            else planner.lightgbm_requested_targets
        )
        failures: list[tuple[str, Exception]] = []
        for target_column in requested_targets:
            print()
            print(
                "==> cache-bounded target: "
                f"{information_set}/{model_family}/{target_column}"
            )

            def run_target(target_column: str = target_column) -> None:
                planner._run_cache_bounded_target(
                    model_family=model_family,
                    target_column=target_column,
                )
                planner._require_cache_bounded_target_complete(
                    model_family=model_family,
                    target_column=target_column,
                )
                planner._cleanup_target_cache(
                    model_family=model_family,
                    target_column=target_column,
                )

            planner._run_resilient_step(
                label=f"{information_set}/{model_family}/{target_column}",
                action=run_target,
                failures=failures,
            )
        planner._raise_recorded_failures(failures)
        planner._refresh_cache_bounded_grid_summaries(
            model_family=model_family,
            target_columns=requested_targets,
        )

    def _cache_bounded_environment(
        self,
        *,
        information_set: str,
        model_family: str,
    ) -> dict[str, str]:
        child_environment = self.environment.copy()
        information_set_suffix = information_set.upper()
        for variable in CACHE_BOUNDED_PARQUET_VARIABLES:
            child_environment.pop(variable, None)
            scoped_variable = f"{variable}_{information_set_suffix}"
            scoped_value = self.environment.get(scoped_variable, "").strip()
            if scoped_value:
                child_environment[variable] = scoped_value

        scoped_cache_variable = f"MODEL_CACHE_ROOT_{information_set_suffix}"
        scoped_cache_root = self.environment.get(scoped_cache_variable, "").strip()
        if scoped_cache_root:
            child_environment["MODEL_CACHE_ROOT"] = scoped_cache_root
        elif self.config.information_set_workers > 1:
            cache_base = model_cache_root(
                project_root=self.config.project_root,
                environment=self.environment,
            )
            child_environment["MODEL_CACHE_ROOT"] = str(cache_base / information_set)

        family_label = (
            "logistic"
            if model_family == MODEL_FAMILY_LOGISTIC_REGRESSION
            else "lightgbm"
        )
        child_run_id = (
            f"{self.config.run_id}-{information_set}-{family_label}-cache-bounded"
        )
        child_environment.update(
            {
                "PYTHON_BIN": self.config.python_bin,
                "MODEL_TRAINING_SEQUENCE": SINGLE_SEQUENCE,
                "MODEL_INFORMATION_SET_WORKERS": "1",
                "MODEL_INFORMATION_SET": information_set,
                "MODEL_TYPES": " ".join(self.config.model_types),
                "RUN_ID": child_run_id,
                "LOG_DIR": str(
                    self.config.log_dir / f"{information_set}-{family_label}"
                ),
                "RUN_LIGHTGBM_TIME": (
                    "1" if model_family == MODEL_FAMILY_LIGHTGBM else "0"
                ),
                "RUN_LIGHTGBM_RESOURCE_EIC": (
                    "1" if model_family == MODEL_FAMILY_LIGHTGBM else "0"
                ),
                "RUN_LOGISTIC_TIME": (
                    "1" if model_family == MODEL_FAMILY_LOGISTIC_REGRESSION else "0"
                ),
                "RUN_LOGISTIC_RESOURCE_EIC": (
                    "1" if model_family == MODEL_FAMILY_LOGISTIC_REGRESSION else "0"
                ),
                "RUN_CURRENT_STATE_TIME": "0",
                "RUN_CURRENT_STATE_RESOURCE_EIC": "0",
                "LIGHTGBM_TARGET_GROUP": self.config.lightgbm_target_group,
                "LIGHTGBM_TARGETS": self.config.lightgbm_targets_raw,
                "LIGHTGBM_DOWNSAMPLED": "0",
                "LIGHTGBM_OPTUNA": "0",
                "LOGISTIC_TARGETS": self.config.logistic_targets_raw,
                "LOGISTIC_DOWNSAMPLED": "0",
            }
        )
        return child_environment

    def _run_cache_bounded_target(
        self,
        *,
        model_family: str,
        target_column: str,
    ) -> None:
        target_label = target_slug(target_column)
        if model_family == MODEL_FAMILY_LOGISTIC_REGRESSION:
            for downsampled in (False, True):
                worker_config = replace(
                    self.config,
                    logistic_downsampled="1" if downsampled else "0",
                )
                worker = TrainingLauncher(
                    worker_config,
                    environment=self.environment,
                    lightgbm_optuna_settings=self.lightgbm_optuna_settings,
                )
                worker.logistic_requested_targets = (target_column,)
                worker.logistic_target_label = target_label
                worker.defer_grid_summary = True
                for split_strategy in CACHE_BOUNDED_SPLIT_STRATEGIES:
                    for model_type in worker.logistic_model_types:
                        if downsampled and model_type == MODEL_TYPE_NO_PEGEL_BASELINE:
                            continue
                        worker._run_logistic_grid(model_type, split_strategy)
            return

        downsampled_variants = (
            (False, True) if target_column in START_TARGET_COLUMNS else (False,)
        )
        for downsampled in downsampled_variants:
            worker_config = replace(
                self.config,
                lightgbm_downsampled="1" if downsampled else "0",
                lightgbm_optuna="0",
            )
            worker = TrainingLauncher(
                worker_config,
                environment=self.environment,
                lightgbm_optuna_settings=self.lightgbm_optuna_settings,
            )
            worker.lightgbm_requested_targets = (target_column,)
            worker.lightgbm_target_label = target_label
            worker.defer_grid_summary = True
            for split_strategy in CACHE_BOUNDED_SPLIT_STRATEGIES:
                for model_type in worker.lightgbm_model_types:
                    if downsampled and model_type == MODEL_TYPE_NO_PEGEL_BASELINE:
                        continue
                    worker._run_lightgbm_grid(model_type, split_strategy)

    def _require_cache_bounded_target_complete(
        self,
        *,
        model_family: str,
        target_column: str,
    ) -> None:
        """Refuse cleanup unless every durable run in one target group is complete."""

        if flag_enabled(self.config.dry_run):
            return

        if model_family == MODEL_FAMILY_LOGISTIC_REGRESSION:
            downsampled_variants = (False, True)
        else:
            downsampled_variants = (
                (False, True) if target_column in START_TARGET_COLUMNS else (False,)
            )

        incomplete_runs: list[str] = []
        for downsampled in downsampled_variants:
            verifier_config = replace(
                self.config,
                skip_completed_models="1",
                logistic_downsampled=("1" if downsampled else "0"),
                lightgbm_downsampled=("1" if downsampled else "0"),
                lightgbm_optuna="0",
            )
            verifier = TrainingLauncher(
                verifier_config,
                environment=self.environment,
                lightgbm_optuna_settings=self.lightgbm_optuna_settings,
            )
            for split_strategy in CACHE_BOUNDED_SPLIT_STRATEGIES:
                for model_type in self._model_types_for_family(model_family):
                    if downsampled and model_type == MODEL_TYPE_NO_PEGEL_BASELINE:
                        continue
                    if model_family == MODEL_FAMILY_LOGISTIC_REGRESSION:
                        complete = verifier._logistic_complete(
                            model_type,
                            split_strategy,
                            target_column,
                        )
                    else:
                        complete = verifier._lightgbm_complete(
                            model_type,
                            split_strategy,
                            target_column,
                        )
                        if complete and flag_enabled(
                            verifier.config.lightgbm_refresh_completed_calibrations
                        ):
                            complete = (
                                verifier._lightgbm_calibration_comparison_complete(
                                    model_type,
                                    split_strategy,
                                    target_column,
                                )
                            )
                    run_dir = verifier._model_run_dir(
                        model_family=model_family,
                        model_type=model_type,
                        split_strategy=split_strategy,
                        target_column=target_column,
                        downsampled=downsampled,
                    )
                    complete = complete and verifier._json_mapping_complete(
                        run_dir / "analysis/metrics.json"
                    )
                    if not complete:
                        run_variant = (
                            DOWNSAMPLED_RUN_LABEL
                            if downsampled
                            else DEFAULT_RUN_VARIANT
                        )
                        incomplete_runs.append(
                            f"{model_type}/{split_strategy}/{run_variant}"
                        )

        if incomplete_runs:
            details = ", ".join(incomplete_runs)
            raise LauncherConfigurationError(
                "Refusing target-cache cleanup because durable artifacts are "
                f"incomplete for {self.config.information_set}/{model_family}/"
                f"{target_column}: {details}."
            )

    def _cleanup_target_cache(
        self,
        *,
        model_family: str,
        target_column: str,
    ) -> None:
        cache_root = model_cache_root(
            project_root=self.config.project_root,
            environment=self.environment,
        )
        directories = target_cache_directories(
            cache_root,
            information_set=self.config.information_set,
            model_family=model_family,
            model_profiles=self._model_types_for_family(model_family),
            split_strategies=CACHE_BOUNDED_SPLIT_STRATEGIES,
            target_column=target_column,
        )

        print()
        print(
            "==> target cache cleanup: "
            f"{self.config.information_set}/{model_family}/{target_column}"
        )
        if flag_enabled(self.config.dry_run):
            for directory in directories:
                print(f"    planned: {directory}")
            return

        removed = set(delete_target_cache_directories(cache_root, directories))
        for directory in directories:
            action = "removed" if directory in removed else "absent"
            print(f"    {action}: {directory}")

    def _refresh_cache_bounded_grid_summaries(
        self,
        *,
        model_family: str,
        target_columns: Sequence[str],
    ) -> None:
        if flag_enabled(self.config.dry_run):
            return

        variant_targets: tuple[tuple[bool, tuple[str, ...]], ...]
        if model_family == MODEL_FAMILY_LOGISTIC_REGRESSION:
            variant_targets = (
                (False, tuple(target_columns)),
                (True, tuple(target_columns)),
            )
        else:
            variant_targets = (
                (False, tuple(target_columns)),
                (
                    True,
                    tuple(
                        target_column
                        for target_column in target_columns
                        if target_column in START_TARGET_COLUMNS
                    ),
                ),
            )

        for downsampled, current_targets in variant_targets:
            if not current_targets:
                continue
            for split_strategy in CACHE_BOUNDED_SPLIT_STRATEGIES:
                for model_type in self._model_types_for_family(model_family):
                    if downsampled and model_type == MODEL_TYPE_NO_PEGEL_BASELINE:
                        continue
                    self._refresh_grid_summary(
                        model_family=model_family,
                        model_type=model_type,
                        split_strategy=split_strategy,
                        target_columns=current_targets,
                        downsampled=downsampled,
                    )

    def _run_full_sequence(self) -> None:
        phase_specs = []
        for information_set in INFORMATION_SETS:
            phase_specs.append(
                (
                    f"{information_set}-lightgbm",
                    information_set,
                    "1",
                    "0",
                    "0",
                    "0",
                    "all",
                    "0",
                    "",
                )
            )
            phase_specs.append(
                (
                    f"{information_set}-downsampled-start",
                    information_set,
                    "1",
                    "1",
                    "0",
                    "0",
                    "start",
                    "0",
                    "",
                )
            )
        for information_set in INFORMATION_SETS:
            phase_specs.append(
                (
                    f"{information_set}-logistic-all-start-targets",
                    information_set,
                    "0",
                    "0",
                    "1",
                    "0",
                    "all",
                    "0",
                    DEFAULT_LOGISTIC_TARGETS,
                )
            )
            phase_specs.append(
                (
                    f"{information_set}-logistic-downsampled-all-start-targets",
                    information_set,
                    "0",
                    "0",
                    "1",
                    "0",
                    "all",
                    "1",
                    DEFAULT_LOGISTIC_TARGETS,
                )
            )
        failures: list[tuple[str, Exception]] = []
        for (
            phase,
            information_set,
            run_lightgbm,
            downsampled,
            run_logistic,
            optuna,
            lightgbm_target_group,
            logistic_downsampled,
            logistic_targets,
        ) in phase_specs:
            print()
            print(f"==> sequence phase: {phase}")
            child_run_id = f"{self.config.run_id}-{phase}"
            child_environment = self.environment.copy()
            for variable in (
                "MODEL_PARQUET_BASELINE",
                "MODEL_PARQUET_SMARD",
                "MODEL_PARQUET_PAIRED_BASELINE",
            ):
                child_environment.pop(variable, None)
            child_environment.update(
                {
                    "PYTHON_BIN": self.config.python_bin,
                    "MODEL_TRAINING_SEQUENCE": SINGLE_SEQUENCE,
                    "MODEL_INFORMATION_SET": information_set,
                    "RUN_ID": child_run_id,
                    "LOG_DIR": str(
                        self.config.project_root
                        / "outputs/model/training_logs"
                        / child_run_id
                    ),
                    "RUN_LIGHTGBM_TIME": run_lightgbm,
                    "RUN_LIGHTGBM_RESOURCE_EIC": run_lightgbm,
                    "RUN_LOGISTIC_TIME": run_logistic,
                    "RUN_LOGISTIC_RESOURCE_EIC": run_logistic,
                    "RUN_CURRENT_STATE_TIME": "0",
                    "RUN_CURRENT_STATE_RESOURCE_EIC": "0",
                    "LIGHTGBM_TARGET_GROUP": lightgbm_target_group,
                    "LIGHTGBM_TARGETS": "",
                    "LIGHTGBM_DOWNSAMPLED": downsampled,
                    "LIGHTGBM_OPTUNA": optuna,
                    "LOGISTIC_TARGETS": logistic_targets,
                    "LOGISTIC_DOWNSAMPLED": logistic_downsampled,
                }
            )
            child_config = LauncherConfig.from_environment(
                child_environment,
                project_root=self.config.project_root,
            )
            child_launcher = TrainingLauncher(
                child_config,
                environment=child_environment,
            )
            self._run_resilient_step(
                label=f"sequence/{phase}",
                action=child_launcher.run,
                failures=failures,
            )
        self._raise_recorded_failures(failures)

    def _project_path(self, path: Path | str) -> Path:
        candidate = Path(path)
        if candidate.is_absolute():
            return candidate
        return self.config.project_root / candidate

    def _command_environment(self) -> dict[str, str]:
        environment = self.environment.copy()
        src_path = str(self.config.project_root / "src")
        current_pythonpath = environment.get("PYTHONPATH")
        environment["PYTHONPATH"] = (
            src_path
            if not current_pythonpath
            else f"{src_path}{os.pathsep}{current_pythonpath}"
        )
        environment["PYTHONUNBUFFERED"] = "1"
        environment["MPLCONFIGDIR"] = str(self.config.mplconfigdir)
        return environment

    def _python_command(self, module: str, *arguments: str) -> list[str]:
        return [self.config.python_bin, "-m", module, *arguments]

    def _lightgbm_optuna_arguments(self) -> list[str]:
        """Return the launcher-owned CLI projection of the Python Optuna settings."""

        if not flag_enabled(self.config.lightgbm_optuna):
            return ["--optuna", "0"]
        settings = self.lightgbm_optuna_settings
        arguments = [
            "--optuna-trials",
            str(settings.trials),
            "--optuna-early-stopping-rounds",
            str(settings.early_stopping_rounds),
            "--optuna-training-rows",
            str(settings.training_rows),
            "--optuna-search-validation-rows",
            str(settings.search_validation_rows),
            "--optuna-confirmation-validation-rows",
            str(settings.confirmation_validation_rows),
            "--optuna-confirmation-top-k",
            str(settings.confirmation_top_k),
            "--optuna-sampling-strategy",
            settings.sampling_strategy,
        ]
        if settings.timeout_seconds is not None:
            arguments.extend(("--optuna-timeout", str(settings.timeout_seconds)))
        return arguments

    def _run_step(self, name: str, command: Sequence[str]) -> None:
        log_path = self.config.log_dir / f"{name}.log"
        print()
        print(f"==> {name}")
        print(f"    log: {log_path}")
        if flag_enabled(self.config.dry_run):
            print(f"    command: {shlex.join(command)}")
            return

        resolved_log_path = self._project_path(log_path)
        with resolved_log_path.open("w", encoding="utf-8") as log_file:
            process = subprocess.Popen(
                list(command),
                cwd=self.config.project_root,
                env=self._command_environment(),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if process.stdout is None:
                raise RuntimeError("Training subprocess did not expose stdout.")
            for line in process.stdout:
                print(line, end="", flush=True)
                log_file.write(line)
                log_file.flush()
            returncode = process.wait()
        if returncode != 0:
            raise LauncherCommandError(returncode)

    @staticmethod
    def _skip_step(name: str, reason: str) -> None:
        print()
        print(f"==> {name}")
        print(f"    skipped: {reason}")

    def _check_dependencies(self) -> None:
        missing: list[str] = []
        dependencies = (
            (*REQUIRED_DEPENDENCIES, *OPTUNA_REQUIRED_DEPENDENCIES)
            if flag_enabled(self.config.lightgbm_optuna)
            else REQUIRED_DEPENDENCIES
        )
        for package in dependencies:
            try:
                importlib.import_module(package)
            except Exception as exc:  # noqa: BLE001 - import failures vary by package
                missing.append(f"{package}: {exc}")
        if missing:
            raise LauncherConfigurationError(
                "Missing Python dependencies:\n" + "\n".join(missing)
            )

    def _require_training_inputs(self) -> None:
        required_paths = [
            self.config.model_parquet_for_type(model_type)
            for model_type in self.config.model_types
        ]
        if self.config.current_state_enabled:
            required_paths.extend(
                (
                    self.config.model_parquet_baseline,
                    self.config.model_parquet_paired_baseline,
                )
            )
        for path in required_paths:
            if not self._project_path(path).is_file():
                raise LauncherConfigurationError(f"Required file is missing: {path}")

    def _files_complete(self, paths: Sequence[Path]) -> bool:
        return all(
            (resolved := self._project_path(path)).is_file()
            and resolved.stat().st_size > 0
            for path in paths
        )

    def _json_mapping_complete(self, path: Path) -> bool:
        """Return whether one required JSON artifact is a readable object."""

        try:
            with self._project_path(path).open(encoding="utf-8") as file:
                payload = json.load(file)
        except (OSError, ValueError):
            return False
        return isinstance(payload, dict)

    def _probability_calibration_applied(self, metadata_path: Path) -> bool:
        try:
            with self._project_path(metadata_path).open(encoding="utf-8") as file:
                metadata = json.load(file)
        except (OSError, ValueError):
            return False
        return isinstance(metadata, dict) and metadata.get("applied") is True

    def _current_model_artifact(
        self,
        *,
        artifact_path: Path,
        model_family: str,
        input_parquet: str,
        target_column: str,
        split_strategy: str,
        model_profile: str,
        run_variant: str,
        training_sampling_strategy: str | None = None,
    ) -> bool:
        arguments = [
            "--artifact-path",
            str(artifact_path),
            "--model-family",
            model_family,
            "--input-parquet",
            input_parquet,
            "--target-column",
            target_column,
            "--split-strategy",
            split_strategy,
            "--information-set",
            self.config.information_set,
            "--model-profile",
            model_profile,
            "--run-variant",
            run_variant,
            "--require-full-run",
            "--require-run-generation",
        ]
        if training_sampling_strategy is not None:
            arguments.extend(
                (
                    "--expected-training-sampling-strategy",
                    training_sampling_strategy,
                )
            )
        command = self._python_command(
            MODEL_ARTIFACT_VALIDATOR_MODULE,
            *arguments,
        )
        completed = subprocess.run(
            command,
            cwd=self.config.project_root,
            env=self._command_environment(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return completed.returncode == 0

    def _model_run_dir(
        self,
        *,
        model_family: str,
        model_type: str,
        split_strategy: str,
        target_column: str,
        downsampled: bool = False,
        optuna: bool = False,
    ) -> Path:
        run_label = DOWNSAMPLED_RUN_LABEL if downsampled else None
        return run_root_dir(
            MODEL_OUTPUT_DIR / self.config.information_set,
            model_family=model_family,
            model_profile=model_type,
            target_column=target_column,
            split_strategy=split_strategy,
            run_label=run_label,
            optuna=optuna,
        )

    def _refresh_grid_summary(
        self,
        *,
        model_family: str,
        model_type: str,
        split_strategy: str,
        target_columns: Sequence[str],
        downsampled: bool = False,
        optuna: bool = False,
    ) -> None:
        """Rebuild one derived grid summary from validated per-run metrics."""

        from model.evaluation.grid_summary import write_grid_summary

        run_label = DOWNSAMPLED_RUN_LABEL if downsampled else None
        results: dict[str, Mapping[str, object]] = {}
        for target_column in target_columns:
            run_dir = self._model_run_dir(
                model_family=model_family,
                model_type=model_type,
                split_strategy=split_strategy,
                target_column=target_column,
                downsampled=downsampled,
                optuna=optuna,
            )
            metrics_path = self._project_path(run_dir / "analysis/metrics.json")
            try:
                with metrics_path.open(encoding="utf-8") as file:
                    metrics = json.load(file)
            except (OSError, ValueError) as exc:
                raise LauncherConfigurationError(
                    f"Cannot rebuild grid summary from {metrics_path}: {exc}"
                ) from exc
            if not isinstance(metrics, dict):
                raise LauncherConfigurationError(
                    f"Grid metrics must be a JSON object: {metrics_path}"
                )
            results[target_column] = metrics

        output_dir = self._project_path(
            grid_summary_output_dir(
                MODEL_OUTPUT_DIR / self.config.information_set,
                model_family=model_family,
                model_profile=model_type,
                split_strategy=split_strategy,
                run_label=run_label,
                optuna=optuna,
            )
        )
        model_base = {
            MODEL_FAMILY_LIGHTGBM: "lightgbm",
            MODEL_FAMILY_LOGISTIC_REGRESSION: "logistic_regression",
            MODEL_FAMILY_PERSISTENCE: "naive_current_state",
        }.get(model_family)
        if model_base is None:
            raise LauncherConfigurationError(
                f"Unsupported grid-summary model family: {model_family}"
            )
        metadata: dict[str, object] = {
            "model_family": model_family,
            "model_profile": model_type,
            "model_name": model_series_name(model_base, model_type),
            "information_set": self.config.information_set,
            "split_strategy": split_strategy,
            "run_variant": run_variant_slug(run_label, optuna=optuna),
            "input_parquet": self.config.model_parquet_for_type(model_type),
            "target_columns": list(target_columns),
        }
        write_grid_summary(output_dir, results, metadata=metadata)

    def _model_run_complete(
        self,
        *,
        model_type: str,
        output_model_family: str,
        split_strategy: str,
        target_column: str,
        model_filename: str,
        artifact_model_family: str,
        downsampled: bool = False,
        optuna: bool = False,
        extra_paths: Sequence[Path] = (),
    ) -> bool:
        if not flag_enabled(self.config.skip_completed_models):
            return False
        run_dir = self._model_run_dir(
            model_family=output_model_family,
            model_type=model_type,
            split_strategy=split_strategy,
            target_column=target_column,
            downsampled=downsampled,
            optuna=optuna,
        )
        analysis_dir = run_dir / "analysis"
        fixed_analysis_dir = fixed_threshold_evaluation_dir(analysis_dir)
        model_path = run_dir / "model" / model_filename
        required_paths = (
            run_dir / "run_manifest.json",
            model_path,
            analysis_dir / "metrics.json",
            analysis_dir / "metrics.csv",
            analysis_dir / "classification_report.json",
            analysis_dir / "probability_calibration.json",
            analysis_dir / "threshold_selection.json",
            analysis_dir / "test_predictions.parquet",
            fixed_analysis_dir / "metrics.json",
            fixed_analysis_dir / "metrics.csv",
            fixed_analysis_dir / "classification_report.json",
            fixed_analysis_dir / "probability_calibration.json",
            fixed_analysis_dir / "threshold_control.json",
            *extra_paths,
        )
        return (
            self._files_complete(required_paths)
            and self._current_model_artifact(
                artifact_path=model_path,
                model_family=artifact_model_family,
                input_parquet=self.config.model_parquet_for_type(model_type),
                target_column=target_column,
                split_strategy=split_strategy,
                model_profile=model_type,
                run_variant=run_variant_slug(
                    DOWNSAMPLED_RUN_LABEL if downsampled else None,
                    optuna=optuna,
                ),
                training_sampling_strategy=(
                    CASE_CONTROL_SAMPLING_STRATEGY if downsampled else None
                ),
            )
            and self._probability_calibration_applied(
                analysis_dir / "probability_calibration.json"
            )
            and self._probability_calibration_applied(
                fixed_analysis_dir / "probability_calibration.json"
            )
        )

    def _lightgbm_complete(
        self,
        model_type: str,
        split_strategy: str,
        target_column: str,
    ) -> bool:
        downsampled = flag_enabled(self.config.lightgbm_downsampled)
        optuna = flag_enabled(self.config.lightgbm_optuna)
        run_dir = self._model_run_dir(
            model_family=MODEL_FAMILY_LIGHTGBM,
            model_type=model_type,
            split_strategy=split_strategy,
            target_column=target_column,
            downsampled=downsampled,
            optuna=optuna,
        )
        optuna_paths = (
            (
                run_dir / "analysis/optuna_best_params.json",
                run_dir / "analysis/optuna_trials.csv",
                run_dir / "analysis/optuna_confirmation.csv",
            )
            if optuna
            else ()
        )
        model_complete = self._model_run_complete(
            model_type=model_type,
            output_model_family=MODEL_FAMILY_LIGHTGBM,
            split_strategy=split_strategy,
            target_column=target_column,
            model_filename="lightgbm_model.joblib",
            artifact_model_family="analytics_lightgbm",
            downsampled=downsampled,
            optuna=optuna,
            extra_paths=optuna_paths,
        )
        if not model_complete or not optuna:
            return model_complete
        return self._optuna_selection_contract_complete(
            self._project_path(run_dir / "analysis/optuna_best_params.json"),
            split_strategy=split_strategy,
            target_column=target_column,
            training_sampling_strategy=(
                CASE_CONTROL_SAMPLING_STRATEGY if downsampled else None
            ),
        )

    def _optuna_selection_contract_complete(
        self,
        artifact_path: Path,
        *,
        split_strategy: str,
        target_column: str,
        training_sampling_strategy: str | None,
    ) -> bool:
        try:
            with artifact_path.open(encoding="utf-8") as file:
                payload = json.load(file)
        except (OSError, ValueError, json.JSONDecodeError):
            return False
        if not isinstance(payload, dict):
            return False
        if split_strategy != SPLIT_STRATEGY_TIME:
            return False
        settings = self.lightgbm_optuna_settings
        expected_contract = build_optuna_selection_contract(
            split_strategy=split_strategy,
            training_sampling_strategy=training_sampling_strategy,
            frame_sampling_strategy=settings.sampling_strategy,
            class_count=get_target_class_count(target_column),
            n_trials=settings.trials,
            timeout_seconds=settings.timeout_seconds,
            early_stopping_rounds=settings.early_stopping_rounds,
            training_rows=settings.training_rows,
            search_validation_rows=settings.search_validation_rows,
            confirmation_validation_rows=(
                None
                if settings.confirmation_validation_rows == 0
                else settings.confirmation_validation_rows
            ),
            confirmation_top_k=settings.confirmation_top_k,
            min_precision=DEFAULT_OPTUNA_MIN_PRECISION,
            min_true_positives=DEFAULT_OPTUNA_MIN_TRUE_POSITIVES,
            min_predicted_positives=DEFAULT_OPTUNA_MIN_PREDICTED_POSITIVES,
            search_space_version=OPTUNA_SEARCH_SPACE_VERSION,
        )
        return payload.get("selection_contract") == expected_contract

    def _lightgbm_calibration_comparison_complete(
        self,
        model_type: str,
        split_strategy: str,
        target_column: str,
    ) -> bool:
        """Return whether the derived isotonic/sigmoid comparison is complete."""

        downsampled = flag_enabled(self.config.lightgbm_downsampled)
        optuna = flag_enabled(self.config.lightgbm_optuna)
        run_dir = self._model_run_dir(
            model_family=MODEL_FAMILY_LIGHTGBM,
            model_type=model_type,
            split_strategy=split_strategy,
            target_column=target_column,
            downsampled=downsampled,
            optuna=optuna,
        )
        analysis_dir = run_dir / "analysis"
        paths = calibration_comparison_artifact_paths(analysis_dir)
        if not self._files_complete(paths):
            return False
        completion_path = self._project_path(
            probability_calibrations_dir(analysis_dir) / "calibration_comparison.json"
        )
        try:
            with completion_path.open(encoding="utf-8") as file:
                metadata = json.load(file)
        except (OSError, ValueError):
            return False
        if (
            not isinstance(metadata, dict)
            or set(metadata) != CALIBRATION_COMPARISON_COMPLETION_FIELDS
            or metadata.get("contract_version")
            != CALIBRATION_COMPARISON_CONTRACT_VERSION
            or metadata.get("status") != "complete"
            or metadata.get("target_column") != target_column
            or metadata.get("methods") != list(DEFAULT_CALIBRATION_COMPARISON_METHODS)
            or metadata.get("interpretation") != CALIBRATION_COMPARISON_INTERPRETATION
        ):
            return False
        if any(
            type(metadata.get(field)) is not int or metadata[field] <= 0
            for field in (
                "shared_calibration_rows",
                "shared_threshold_rows",
                "shared_test_rows",
            )
        ):
            return False

        source_context = metadata.get("source_context")
        partition_metadata = metadata.get("partition_metadata")
        seal = metadata.get("seal")
        if (
            not isinstance(source_context, dict)
            or not isinstance(partition_metadata, dict)
            or not isinstance(seal, dict)
            or set(seal) != CALIBRATION_COMPARISON_SEAL_FIELDS
            or seal.get("hash_algorithm") != "sha256"
        ):
            return False
        for field in (
            "input_parquet_sha256",
            "model_bundle_sha256",
            "run_manifest_sha256",
        ):
            value = seal.get(field)
            if not isinstance(value, str) or SHA256_PATTERN.fullmatch(value) is None:
                return False
        run_generation_id = seal.get("run_generation_id")
        if (
            not isinstance(run_generation_id, str)
            or RUN_GENERATION_ID_PATTERN.fullmatch(run_generation_id) is None
        ):
            return False
        sealed_artifacts = seal.get("artifacts")
        if not isinstance(sealed_artifacts, dict) or not sealed_artifacts:
            return False
        for relative_path, signature in sealed_artifacts.items():
            if (
                not isinstance(relative_path, str)
                or not isinstance(signature, dict)
                or set(signature) != CALIBRATION_COMPARISON_ARTIFACT_SIGNATURE_FIELDS
                or type(signature.get("size_bytes")) is not int
                or signature["size_bytes"] <= 0
                or not isinstance(signature.get("sha256"), str)
                or SHA256_PATTERN.fullmatch(signature["sha256"]) is None
            ):
                return False

        common_source_values = {
            "model_family": "analytics_lightgbm",
            "model_profile": model_type,
            "model_name": model_series_name("lightgbm", model_type),
            "information_set": self.config.information_set,
            "split_strategy": split_strategy,
        }
        input_signature = source_context.get("input_signature")
        if (
            not isinstance(input_signature, str)
            or SHA256_PATTERN.fullmatch(input_signature) is None
            or seal.get("input_parquet_sha256") != input_signature
        ):
            return False

        source_mode = source_context.get("source_mode")
        source_model_signature: str | None = None
        if source_mode == "fresh_fit_shared_heldout_predictions":
            expected_source_context = {
                **common_source_values,
                "run_label": DOWNSAMPLED_RUN_LABEL if downsampled else None,
                "optuna_trials": (
                    self.lightgbm_optuna_settings.trials if optuna else 0
                ),
                "input_signature": input_signature,
                "source_mode": source_mode,
            }
            if not _matches_json_contract(
                source_context,
                expected_source_context,
            ) or not _fresh_fit_partition_metadata_complete(
                partition_metadata,
                split_strategy=split_strategy,
            ):
                return False
        elif source_mode == "existing_bundle_calibration_only":
            source_model_value = source_context.get("source_model_signature")
            if (
                not isinstance(source_model_value, str)
                or SHA256_PATTERN.fullmatch(source_model_value) is None
            ):
                return False
            source_model_signature = source_model_value
            serialized_split_plan = source_context.get("split_plan")
            if not isinstance(serialized_split_plan, dict):
                return False
            expected_source_context = {
                **common_source_values,
                "run_variant": run_variant_slug(
                    DOWNSAMPLED_RUN_LABEL if downsampled else None,
                    optuna=optuna,
                ),
                "source_model_signature": source_model_signature,
                "input_signature": input_signature,
                "split_plan": serialized_split_plan,
                "source_mode": source_mode,
            }
            if not _matches_json_contract(source_context, expected_source_context):
                return False
            try:
                split_plan = deserialize_streaming_split_plan(serialized_split_plan)
            except (TypeError, ValueError, OverflowError):
                return False
            canonical_split_plan = serialize_streaming_split_plan(split_plan)
            if (
                not _matches_json_contract(
                    serialized_split_plan,
                    canonical_split_plan,
                )
                or split_plan.split_strategy != split_strategy
            ):
                return False
            expected_partition_metadata = streaming_partition_metadata(
                split_plan=split_plan,
                calibration_start_timestamp=(split_plan.calibration_start_timestamp),
                threshold_start_timestamp=split_plan.threshold_start_timestamp,
                test_start_timestamp=split_plan.test_start_timestamp,
            )
            if not _matches_json_contract(
                partition_metadata,
                expected_partition_metadata,
            ):
                return False
        else:
            return False

        model_path = self._project_path(run_dir / "model" / "lightgbm_model.joblib")
        manifest_path = self._project_path(run_dir / "run_manifest.json")
        try:
            binding = calibration_comparison_source_binding(
                model_path=model_path,
                run_manifest_path=manifest_path,
                source_context=source_context,
                target_column=target_column,
                expected_input_parquet_sha256=input_signature,
            )
        except (OSError, RuntimeError, ValueError):
            return False
        if (
            binding.input_parquet_sha256 != input_signature
            or binding.model_bundle_sha256 != seal.get("model_bundle_sha256")
            or binding.run_generation_id != run_generation_id
            or binding.run_manifest_sha256 != seal.get("run_manifest_sha256")
            or (
                source_model_signature is not None
                and source_model_signature != binding.model_bundle_sha256
            )
        ):
            return False

        resolved_analysis_dir = self._project_path(analysis_dir)
        if not calibration_comparison_artifacts_valid(
            resolved_analysis_dir,
            completion=metadata,
            methods=DEFAULT_CALIBRATION_COMPARISON_METHODS,
        ):
            return False
        try:
            current_artifact_seal = calibration_comparison_artifact_seal(
                resolved_analysis_dir,
                methods=DEFAULT_CALIBRATION_COMPARISON_METHODS,
            )
        except (OSError, RuntimeError, ValueError):
            return False
        return _matches_json_contract(sealed_artifacts, current_artifact_seal)

    def _logistic_complete(
        self,
        model_type: str,
        split_strategy: str,
        target_column: str,
    ) -> bool:
        downsampled = flag_enabled(self.config.logistic_downsampled)
        run_dir = self._model_run_dir(
            model_family=MODEL_FAMILY_LOGISTIC_REGRESSION,
            model_type=model_type,
            split_strategy=split_strategy,
            target_column=target_column,
            downsampled=downsampled,
        )
        return self._model_run_complete(
            model_type=model_type,
            output_model_family=MODEL_FAMILY_LOGISTIC_REGRESSION,
            split_strategy=split_strategy,
            target_column=target_column,
            model_filename="logistic_regression_model.joblib",
            artifact_model_family="analytics_logistic_regression",
            downsampled=downsampled,
            extra_paths=(
                run_dir / "analysis/coefficients.csv",
                run_dir / "analysis/early_stopping.json",
                run_dir / "analysis/early_stopping.csv",
            ),
        )

    def _current_state_complete(
        self,
        cohort_profile: str,
        split_strategy: str,
        target_column: str,
    ) -> bool:
        if not flag_enabled(self.config.skip_completed_models):
            return False
        run_dir = self._model_run_dir(
            model_family=MODEL_FAMILY_PERSISTENCE,
            model_type=cohort_profile,
            split_strategy=split_strategy,
            target_column=target_column,
        )
        model_path = run_dir / "model/naive_current_state_model.joblib"
        return self._files_complete(
            (
                run_dir / "run_manifest.json",
                model_path,
                run_dir / "analysis/metrics.json",
                run_dir / "analysis/metrics.csv",
                run_dir / "analysis/test_predictions.parquet",
            )
        ) and self._current_model_artifact(
            artifact_path=model_path,
            model_family="analytics_naive_current_state",
            input_parquet=self.config.model_parquet_for_type(cohort_profile),
            target_column=target_column,
            split_strategy=split_strategy,
            model_profile=cohort_profile,
            run_variant=DEFAULT_RUN_VARIANT,
        )

    def _run_model_matrix_preflight(self) -> None:
        arguments = [
            "--information-set",
            self.config.information_set,
            "--chunk-rows",
            self.config.model_preflight_chunk_rows,
            "--early-stopping-validation-fraction",
            self.config.logistic_early_stopping_validation_fraction,
            "--report-json",
            str(self.config.log_dir / "model_matrix_preflight.json"),
        ]
        if flag_enabled(self.config.smoke_test):
            arguments.extend(("--limit", SMOKE_TEST_ROW_LIMIT))
        logistic_scope = (
            "early_stopping"
            if flag_enabled(self.config.logistic_early_stopping)
            else "outer"
        )
        lightgbm_scope = (
            "early_stopping" if flag_enabled(self.config.lightgbm_optuna) else "outer"
        )
        lightgbm_targets = ",".join(self.lightgbm_requested_targets)
        logistic_targets = ",".join(self.logistic_requested_targets)
        current_state_targets = ",".join(self.current_state_requested_targets)

        for model_type in self.lightgbm_model_types:
            model_parquet = self.config.model_parquet_for_type(model_type)
            if flag_enabled(self.config.run_lightgbm_time):
                arguments.extend(
                    (
                        "--matrix-group",
                        model_type,
                        "time",
                        model_parquet,
                        lightgbm_targets,
                        lightgbm_scope,
                    )
                )
            if flag_enabled(self.config.run_lightgbm_resource_eic):
                arguments.extend(
                    (
                        "--matrix-group",
                        model_type,
                        "resource_eic",
                        model_parquet,
                        lightgbm_targets,
                        lightgbm_scope,
                    )
                )

        for model_type in self.logistic_model_types:
            model_parquet = self.config.model_parquet_for_type(model_type)
            if flag_enabled(self.config.run_logistic_time):
                arguments.extend(
                    (
                        "--matrix-group",
                        model_type,
                        "time",
                        model_parquet,
                        logistic_targets,
                        logistic_scope,
                    )
                )
            if flag_enabled(self.config.run_logistic_resource_eic):
                arguments.extend(
                    (
                        "--matrix-group",
                        model_type,
                        "resource_eic",
                        model_parquet,
                        logistic_targets,
                        logistic_scope,
                    )
                )

        for enabled, split_strategy in (
            (self.config.run_current_state_time, "time"),
            (self.config.run_current_state_resource_eic, "resource_eic"),
        ):
            if not flag_enabled(enabled):
                continue
            for model_type in ("baseline", "paired_baseline"):
                arguments.extend(
                    (
                        "--matrix-group",
                        model_type,
                        split_strategy,
                        self.config.model_parquet_for_type(model_type),
                        current_state_targets,
                        "outer",
                    )
                )

        self._run_step(
            f"{self.config.information_set}_model_matrix_preflight",
            self._python_command(MODEL_PREFLIGHT_MODULE, *arguments),
        )

    def _run_lightgbm_grid(self, model_type: str, split_strategy: str) -> None:
        downsampled = flag_enabled(self.config.lightgbm_downsampled)
        optuna = flag_enabled(self.config.lightgbm_optuna)
        refresh_completed_calibrations = flag_enabled(
            self.config.lightgbm_refresh_completed_calibrations
        )
        remaining_targets = list(self.lightgbm_requested_targets)
        calibration_only_targets: list[str] = []
        if flag_enabled(self.config.skip_completed_models):
            remaining_targets = []
            for target_column in self.lightgbm_requested_targets:
                if self._lightgbm_complete(
                    model_type,
                    split_strategy,
                    target_column,
                ):
                    if not refresh_completed_calibrations:
                        print(
                            "Skipping completed LightGBM target: "
                            f"{model_type}/{split_strategy}/{target_column}",
                            file=sys.stderr,
                        )
                    elif self._lightgbm_calibration_comparison_complete(
                        model_type,
                        split_strategy,
                        target_column,
                    ):
                        print(
                            "Skipping completed LightGBM target: "
                            f"{model_type}/{split_strategy}/{target_column}",
                            file=sys.stderr,
                        )
                    else:
                        calibration_only_targets.append(target_column)
                        print(
                            "Scheduling calibration-only LightGBM comparison: "
                            f"{model_type}/{split_strategy}/{target_column}",
                            file=sys.stderr,
                        )
                else:
                    remaining_targets.append(target_column)

        run_variant = run_variant_slug(
            DOWNSAMPLED_RUN_LABEL if downsampled else None,
            optuna=optuna,
        )
        run_variant_label = self.lightgbm_target_label
        if run_variant != DEFAULT_RUN_VARIANT:
            run_variant_label = f"{run_variant}_{run_variant_label}"
        step_name = (
            f"{self.config.information_set}_"
            f"{model_series_name('lightgbm', model_type)}_"
            f"{split_strategy}_{run_variant_label}"
        )
        if calibration_only_targets:
            calibration_arguments = [
                "--calibration-only",
                "--grid-targets",
                *calibration_only_targets,
                "--information-set",
                self.config.information_set,
                "--model-type",
                model_type,
                "--input-parquet",
                self.config.model_parquet_for_type(model_type),
                "--split-strategy",
                split_strategy,
                "--chunk-rows",
                self.config.lightgbm_chunk_rows,
                *self._lightgbm_optuna_arguments(),
            ]
            if downsampled:
                calibration_arguments.append("--downsampled")
            self._run_step(
                f"{step_name}_calibration_only",
                self._python_command(LIGHTGBM_MODULE, *calibration_arguments),
            )
        if flag_enabled(self.config.skip_completed_models) and not remaining_targets:
            if not flag_enabled(self.config.dry_run) and not self.defer_grid_summary:
                self._refresh_grid_summary(
                    model_family=MODEL_FAMILY_LIGHTGBM,
                    model_type=model_type,
                    split_strategy=split_strategy,
                    target_columns=self.lightgbm_requested_targets,
                    downsampled=downsampled,
                    optuna=optuna,
                )
            self._skip_step(
                step_name,
                "complete base-model artifacts already exist for all requested targets",
            )
            return

        arguments = [
            "--grid-targets",
            *remaining_targets,
            "--information-set",
            self.config.information_set,
            "--model-type",
            model_type,
            "--input-parquet",
            self.config.model_parquet_for_type(model_type),
            "--split-strategy",
            split_strategy,
            "--device-type",
            self.config.lightgbm_device_type,
            "--chunk-rows",
            self.config.lightgbm_chunk_rows,
            *self._lightgbm_optuna_arguments(),
        ]
        if not flag_enabled(self.config.dry_run):
            arguments.append("--matrix-preflight-complete")
        if flag_enabled(self.config.smoke_test):
            arguments.append("--smoke-test")
        if downsampled:
            arguments.append("--downsampled")
        if self.defer_grid_summary:
            arguments.append("--defer-grid-summary")
        self._run_step(
            step_name,
            self._python_command(LIGHTGBM_MODULE, *arguments),
        )
        if (
            flag_enabled(self.config.skip_completed_models)
            and not flag_enabled(self.config.dry_run)
            and not self.defer_grid_summary
        ):
            self._refresh_grid_summary(
                model_family=MODEL_FAMILY_LIGHTGBM,
                model_type=model_type,
                split_strategy=split_strategy,
                target_columns=self.lightgbm_requested_targets,
                downsampled=downsampled,
                optuna=optuna,
            )

    def _run_logistic_grid(self, model_type: str, split_strategy: str) -> None:
        downsampled = flag_enabled(self.config.logistic_downsampled)
        remaining_targets = list(self.logistic_requested_targets)
        if flag_enabled(self.config.skip_completed_models):
            remaining_targets = []
            for target_column in self.logistic_requested_targets:
                if self._logistic_complete(
                    model_type,
                    split_strategy,
                    target_column,
                ):
                    print(
                        "Skipping completed logistic target: "
                        f"{model_type}/{split_strategy}/{target_column}",
                        file=sys.stderr,
                    )
                else:
                    remaining_targets.append(target_column)

        run_variant_label = self.logistic_target_label
        if downsampled:
            run_variant_label = f"downsampled_{run_variant_label}"
        step_name = (
            f"{self.config.information_set}_"
            f"{model_series_name('logistic_regression', model_type)}_"
            f"{split_strategy}_{run_variant_label}"
        )
        if flag_enabled(self.config.skip_completed_models) and not remaining_targets:
            if not flag_enabled(self.config.dry_run) and not self.defer_grid_summary:
                self._refresh_grid_summary(
                    model_family=MODEL_FAMILY_LOGISTIC_REGRESSION,
                    model_type=model_type,
                    split_strategy=split_strategy,
                    target_columns=self.logistic_requested_targets,
                    downsampled=downsampled,
                )
            self._skip_step(
                step_name,
                "complete model artifacts already exist for all requested targets",
            )
            return

        arguments = [
            "--grid-targets",
            *remaining_targets,
            "--information-set",
            self.config.information_set,
            "--model-type",
            model_type,
            "--input-parquet",
            self.config.model_parquet_for_type(model_type),
            "--split-strategy",
            split_strategy,
            "--max-epochs",
            self.config.logistic_max_epochs,
            "--min-epochs",
            self.config.logistic_min_epochs,
            "--early-stopping-patience",
            self.config.logistic_early_stopping_patience,
            "--early-stopping-min-delta",
            self.config.logistic_early_stopping_min_delta,
            "--early-stopping-validation-fraction",
            self.config.logistic_early_stopping_validation_fraction,
            "--early-stopping-metric",
            self.config.logistic_early_stopping_metric,
            "--penalty",
            self.config.logistic_penalty,
            "--alpha",
            self.config.logistic_alpha,
            "--l1-ratio",
            self.config.logistic_l1_ratio,
            "--threshold-objective-metric",
            self.config.logistic_threshold_objective_metric,
            "--threshold-min-precision",
            self.config.logistic_threshold_min_precision,
            "--threshold-min-true-positives",
            self.config.logistic_threshold_min_true_positives,
            "--threshold-min-predicted-positives",
            self.config.logistic_threshold_min_predicted_positives,
            "--chunk-rows",
            self.config.logistic_chunk_rows,
        ]
        if not flag_enabled(self.config.dry_run):
            arguments.append("--matrix-preflight-complete")
        if not flag_enabled(self.config.logistic_early_stopping):
            arguments.append("--disable-early-stopping")
        if flag_enabled(self.config.smoke_test):
            arguments.append("--smoke-test")
        if downsampled:
            arguments.append("--downsampled")
        if self.defer_grid_summary:
            arguments.append("--defer-grid-summary")
        self._run_step(
            step_name,
            self._python_command(LOGISTIC_MODULE, *arguments),
        )
        if (
            flag_enabled(self.config.skip_completed_models)
            and not flag_enabled(self.config.dry_run)
            and not self.defer_grid_summary
        ):
            self._refresh_grid_summary(
                model_family=MODEL_FAMILY_LOGISTIC_REGRESSION,
                model_type=model_type,
                split_strategy=split_strategy,
                target_columns=self.logistic_requested_targets,
                downsampled=downsampled,
            )

    def _run_current_state_grid(
        self,
        cohort_profile: str,
        split_strategy: str,
    ) -> None:
        remaining_targets = list(self.current_state_requested_targets)
        if flag_enabled(self.config.skip_completed_models):
            remaining_targets = []
            for target_column in self.current_state_requested_targets:
                if self._current_state_complete(
                    cohort_profile,
                    split_strategy,
                    target_column,
                ):
                    print(
                        "Skipping completed current-state target: "
                        f"{cohort_profile}/{split_strategy}/{target_column}",
                        file=sys.stderr,
                    )
                else:
                    remaining_targets.append(target_column)

        model_series = model_series_name("naive_current_state", cohort_profile)
        step_name = (
            f"{self.config.information_set}_{model_series}_"
            f"{split_strategy}_{self.config.current_state_target_group}"
        )
        if flag_enabled(self.config.skip_completed_models) and not remaining_targets:
            if not flag_enabled(self.config.dry_run):
                self._refresh_grid_summary(
                    model_family=MODEL_FAMILY_PERSISTENCE,
                    model_type=cohort_profile,
                    split_strategy=split_strategy,
                    target_columns=self.current_state_requested_targets,
                )
            self._skip_step(
                step_name,
                "complete model artifacts already exist for all requested targets",
            )
            return

        arguments = [
            "--information-set",
            self.config.information_set,
            "--input-parquet",
            self.config.model_parquet_for_type(cohort_profile),
            "--cohort-profile",
            cohort_profile,
            "--grid-targets",
            *remaining_targets,
            "--split-strategy",
            split_strategy,
            "--chunk-rows",
            self.config.current_state_chunk_rows,
        ]
        if not flag_enabled(self.config.dry_run):
            arguments.append("--matrix-preflight-complete")
        if flag_enabled(self.config.smoke_test):
            arguments.append("--smoke-test")
        self._run_step(
            step_name,
            self._python_command(CURRENT_STATE_MODULE, *arguments),
        )
        if flag_enabled(self.config.skip_completed_models) and not flag_enabled(
            self.config.dry_run
        ):
            self._refresh_grid_summary(
                model_family=MODEL_FAMILY_PERSISTENCE,
                model_type=cohort_profile,
                split_strategy=split_strategy,
                target_columns=self.current_state_requested_targets,
            )


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run a model-training matrix configured through launcher environment "
            "variables."
        )
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=PROJECT_ROOT,
        help=argparse.SUPPRESS,
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """Run the model-training launcher CLI."""

    arguments = _build_argument_parser().parse_args(argv)
    try:
        config = LauncherConfig.from_environment(
            os.environ,
            project_root=arguments.project_root,
        )
        TrainingLauncher(config).run()
    except LauncherCommandError as exc:
        raise SystemExit(exc.returncode) from None
    except LauncherConfigurationError as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
