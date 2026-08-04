"""Command-line entry point for LightGBM training."""

from __future__ import annotations

import argparse

from model.data_io.feature_sets import (
    LIGHTGBM_MODEL_TYPE_CHOICES,
    MODEL_TYPE_BASELINE,
    MODEL_TYPE_CALENDAR_HISTORY,
    MODEL_TYPE_PAIRED_CALENDAR_HISTORY,
)
from model.data_io.contracts import (
    ACTIVE_TARGET_COLUMNS,
    DEFAULT_INFORMATION_SET,
    INFORMATION_SET_CHOICES,
    START_TARGET_COLUMNS,
    parquet_path_for_model_profile,
)
from model.data_io.streaming.contracts import (
    DEFAULT_SMOKE_TEST_ROW_LIMIT,
    MODEL_OPTUNA_VALIDATION_FRACTION,
    OPTUNA_SAMPLING_STRATEGIES,
    SPLIT_STRATEGY_CHOICES,
    SPLIT_STRATEGY_TIME,
)
from model.output_paths import (
    DOWNSAMPLED_RUN_LABEL,
    NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL,
    OPTUNA_RUN_LABEL,
)
from model.preflight import (
    ModelPreflightRequest,
    enforce_model_matrix_preflight,
)
from model.training.lightgbm import (
    DEFAULT_LIGHTGBM_PARQUET_BATCH_ROWS,
    DEFAULT_LIGHTGBM_DEVICE_TYPE,
    DEFAULT_OPTUNA_CONFIRMATION_TOP_K,
    DEFAULT_OPTUNA_CONFIRMATION_VALIDATION_ROWS,
    DEFAULT_OPTUNA_EARLY_STOPPING_ROUNDS,
    DEFAULT_OPTUNA_SAMPLING_STRATEGY,
    DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS,
    DEFAULT_OPTUNA_TRAINING_ROWS,
    DEFAULT_OPTUNA_TRIALS,
    DEFAULT_THRESHOLD_TUNING_ROWS,
    compare_existing_model_calibration_grid,
    compare_existing_model_calibrations,
    resolve_lightgbm_run_configuration,
    train_and_analyze_model,
    train_exponential_grid,
)


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("value must be a positive integer")
    return parsed


def _non_negative_int(value: str) -> int:
    parsed = int(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("value must be a non-negative integer")
    return parsed


def main() -> None:
    """Run the module command-line workflow."""
    parser = argparse.ArgumentParser(
        description="Train LightGBM on the known-at-t or known-futures target grid."
    )
    parser.add_argument(
        "--information-set",
        choices=INFORMATION_SET_CHOICES,
        default=DEFAULT_INFORMATION_SET,
        help=(
            "Predictor information set. Defaults to known_at_t; "
            "known_futures must be selected explicitly."
        ),
    )
    parser.add_argument(
        "--input-parquet",
        default=None,
        help=(
            "Optional feature Parquet override. By default the Parquet file matching "
            "--information-set is used."
        ),
    )
    parser.add_argument(
        "--model-type",
        choices=LIGHTGBM_MODEL_TYPE_CHOICES,
        default=MODEL_TYPE_BASELINE,
        help=(
            "Fixed feature/cohort profile. baseline uses all eligible resources, "
            f"{MODEL_TYPE_CALENDAR_HISTORY} keeps only technology, calendar, and "
            "causal outage-history predictors on the baseline rows, "
            f"{MODEL_TYPE_PAIRED_CALENDAR_HISTORY} keeps the same compact "
            "predictors on the complete SMARD cohort, "
            "no_pegel_baseline removes direct Pegel and station predictors from "
            "the baseline cohort, "
            "paired_baseline uses the complete SMARD cohort without SMARD predictors, "
            "and smard adds the fixed SMARD predictors to that cohort."
        ),
    )
    parser.add_argument(
        "--target", default=None, help="Train one boolean target column."
    )
    parser.add_argument(
        "--grid-targets",
        nargs="*",
        default=None,
        help="Optional target columns for the model grid. Overrides --target-group.",
    )
    parser.add_argument(
        "--target-group",
        choices=("start", "active", "all"),
        default="start",
        help="Default target grid to train when --grid-targets is not supplied.",
    )
    parser.add_argument(
        "--split-strategy",
        choices=SPLIT_STRATEGY_CHOICES,
        default=SPLIT_STRATEGY_TIME,
        help="Held-out split strategy. The split fractions are fixed by the model code.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help=f"Run against a fixed {DEFAULT_SMOKE_TEST_ROW_LIMIT:,}-row smoke-test budget.",
    )
    parser.add_argument(
        "--matrix-preflight-complete",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--defer-grid-summary",
        action="store_true",
        help=(
            "Leave the canonical grid summary unchanged; a coordinating launcher "
            "must refresh it after all target runs finish."
        ),
    )
    parser.add_argument(
        "--downsampled",
        action="store_true",
        help="Apply deterministic 1:9 case-control sampling to the training partition only.",
    )
    parser.add_argument(
        "--run-label",
        choices=(
            DOWNSAMPLED_RUN_LABEL,
            OPTUNA_RUN_LABEL,
            NO_CALIBRATION_70_10_20_THRESHOLD_RUN_LABEL,
        ),
        default=None,
        help="Optional fixed output label for comparable diagnostic runs.",
    )
    parser.add_argument(
        "--device-type",
        choices=("cpu", "cuda", "gpu"),
        default=DEFAULT_LIGHTGBM_DEVICE_TYPE,
        help=f"LightGBM device backend. Defaults to {DEFAULT_LIGHTGBM_DEVICE_TYPE!r}.",
    )
    parser.add_argument(
        "--chunk-rows",
        type=int,
        default=DEFAULT_LIGHTGBM_PARQUET_BATCH_ROWS,
        help=(
            "Maximum rows read per Parquet streaming batch. Defaults to "
            f"{DEFAULT_LIGHTGBM_PARQUET_BATCH_ROWS:,}."
        ),
    )
    parser.add_argument(
        "--optuna",
        type=int,
        choices=(0, 1),
        default=0,
        help=(
            "Enable Optuna. The trial count and runtime budget can be overridden "
            "with the dedicated Optuna options."
        ),
    )
    parser.add_argument(
        "--optuna-trials",
        type=_positive_int,
        default=None,
        help=(
            "Number of Optuna trials. Supplying this option also enables Optuna; "
            f"the enabled default is {DEFAULT_OPTUNA_TRIALS}."
        ),
    )
    parser.add_argument(
        "--optuna-timeout",
        type=_positive_int,
        default=None,
        help="Optional wall-clock timeout for each target's Optuna study in seconds.",
    )
    parser.add_argument(
        "--optuna-early-stopping-rounds",
        type=_positive_int,
        default=DEFAULT_OPTUNA_EARLY_STOPPING_ROUNDS,
        help=(
            "Validation rounds without improvement in the configured search "
            "early-stopping metric before a tuning fit "
            f"stops. Defaults to {DEFAULT_OPTUNA_EARLY_STOPPING_ROUNDS}."
        ),
    )
    parser.add_argument(
        "--optuna-training-rows",
        type=_positive_int,
        default=DEFAULT_OPTUNA_TRAINING_ROWS,
        help=(
            "Maximum rows in the bounded Optuna training sample. Downsampled "
            "runs apply case-control selection before this cap; unsampled runs "
            "retain the natural training distribution. "
            f"Defaults to {DEFAULT_OPTUNA_TRAINING_ROWS:,}."
        ),
    )
    parser.add_argument(
        "--optuna-search-validation-rows",
        type=_positive_int,
        default=DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS,
        help=(
            "Maximum naturally distributed rows in the Optuna search-validation "
            f"sample. Defaults to {DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS:,}."
        ),
    )
    parser.add_argument(
        "--optuna-confirmation-validation-rows",
        type=_non_negative_int,
        default=DEFAULT_OPTUNA_CONFIRMATION_VALIDATION_ROWS,
        help=(
            "Maximum naturally distributed rows in the later confirmation sample; "
            "use 0 for the full eligible confirmation window. Defaults to 0."
        ),
    )
    parser.add_argument(
        "--optuna-confirmation-top-k",
        type=_positive_int,
        default=DEFAULT_OPTUNA_CONFIRMATION_TOP_K,
        help=(
            "Number of search-stage candidates independently confirmed in the "
            f"later validation window. Defaults to {DEFAULT_OPTUNA_CONFIRMATION_TOP_K}."
        ),
    )
    parser.add_argument(
        "--threshold-tuning-rows",
        type=_non_negative_int,
        default=DEFAULT_THRESHOLD_TUNING_ROWS,
        help=(
            "Maximum rows used to select a decision threshold when Optuna is "
            "disabled; use 0 for all eligible rows. "
            f"Defaults to {DEFAULT_THRESHOLD_TUNING_ROWS:,}."
        ),
    )
    parser.add_argument(
        "--optuna-sampling-strategy",
        choices=OPTUNA_SAMPLING_STRATEGIES,
        default=DEFAULT_OPTUNA_SAMPLING_STRATEGY,
        help=(
            "Target-independent row selection for the bounded Optuna validation "
            "frame. Downsampled time-split Optuna training uses its fixed "
            "stratified case-control policy before the row cap."
        ),
    )
    parser.add_argument(
        "--disable-probability-calibration",
        action="store_true",
        help="Disable post-hoc probability calibration for time-split binary runs.",
    )
    parser.add_argument(
        "--calibration-only",
        action="store_true",
        help=(
            "Reuse completed LightGBM bundles and compare isotonic with sigmoid "
            "calibration without fitting the base models again."
        ),
    )
    parser.add_argument(
        "--threshold-validation-fraction",
        type=float,
        default=MODEL_OPTUNA_VALIDATION_FRACTION,
        help=(
            "Fraction of the threshold-selection row budget reserved for validation. "
            "For explicit time windows, the validation rows are loaded from the threshold block."
        ),
    )
    args = parser.parse_args()
    smoke_limit = DEFAULT_SMOKE_TEST_ROW_LIMIT if args.smoke_test else None
    optuna_enabled = bool(args.optuna) or args.optuna_trials is not None
    optuna_trials = (
        (args.optuna_trials or DEFAULT_OPTUNA_TRIALS) if optuna_enabled else 0
    )
    try:
        args.run_label, args.disable_probability_calibration = (
            resolve_lightgbm_run_configuration(
                run_label=args.run_label,
                downsampled=args.downsampled,
                optuna_trials=optuna_trials,
                disable_probability_calibration=(args.disable_probability_calibration),
                split_strategy=args.split_strategy,
            )
        )
    except ValueError as exc:
        parser.error(str(exc))
    single_target = args.target is not None
    if single_target:
        target_columns = (args.target,)
    elif args.grid_targets:
        target_columns = tuple(args.grid_targets)
    elif args.target_group == "active":
        target_columns = ACTIVE_TARGET_COLUMNS
    elif args.target_group == "all":
        target_columns = (
            *START_TARGET_COLUMNS,
            *ACTIVE_TARGET_COLUMNS,
        )
    else:
        target_columns = START_TARGET_COLUMNS
    if args.calibration_only and args.smoke_test:
        parser.error("--calibration-only cannot be combined with --smoke-test.")
    if args.calibration_only and args.disable_probability_calibration:
        parser.error(
            "--calibration-only cannot target the no-calibration training variant."
        )
    if not args.matrix_preflight_complete and not args.calibration_only:
        preflight_parquet = args.input_parquet or parquet_path_for_model_profile(
            args.information_set,
            args.model_type,
        )
        enforce_model_matrix_preflight(
            (
                ModelPreflightRequest(
                    profile=args.model_type,
                    input_parquet=preflight_parquet,
                    split_strategy=args.split_strategy,
                    target_column=target_column,
                    check_early_stopping=optuna_enabled,
                    information_set=args.information_set,
                )
                for target_column in target_columns
            ),
            limit=smoke_limit,
            chunk_rows=args.chunk_rows,
        )

    if args.calibration_only:
        comparison_args = {
            "input_parquet": args.input_parquet,
            "information_set": args.information_set,
            "model_type": args.model_type,
            "split_strategy": args.split_strategy,
            "chunk_rows": args.chunk_rows,
            "optuna_trials": optuna_trials,
            "downsampled": args.downsampled,
            "run_label": args.run_label,
        }
        if single_target:
            compare_existing_model_calibrations(
                target_column=target_columns[0],
                **comparison_args,
            )
        else:
            compare_existing_model_calibration_grid(
                target_columns=target_columns,
                **comparison_args,
            )
        return

    common_args = {
        "input_parquet": args.input_parquet,
        "information_set": args.information_set,
        "model_type": args.model_type,
        "split_strategy": args.split_strategy,
        "limit": smoke_limit,
        "chunk_rows": args.chunk_rows,
        "optuna_trials": optuna_trials,
        "optuna_timeout": args.optuna_timeout,
        "optuna_early_stopping_rounds": args.optuna_early_stopping_rounds,
        "threshold_tuning_rows": args.threshold_tuning_rows,
        "optuna_training_rows": args.optuna_training_rows,
        "optuna_search_validation_rows": args.optuna_search_validation_rows,
        "optuna_confirmation_validation_rows": (
            args.optuna_confirmation_validation_rows
        ),
        "optuna_confirmation_top_k": args.optuna_confirmation_top_k,
        "optuna_sampling_strategy": args.optuna_sampling_strategy,
        "threshold_validation_fraction": args.threshold_validation_fraction,
        "device_type": args.device_type,
        "disable_probability_calibration": args.disable_probability_calibration,
        "downsampled": args.downsampled,
        "run_label": args.run_label,
    }
    if single_target:
        train_and_analyze_model(target_column=target_columns[0], **common_args)
    else:
        train_exponential_grid(
            target_columns=target_columns,
            defer_grid_summary=args.defer_grid_summary,
            **common_args,
        )


if __name__ == "__main__":
    main()
