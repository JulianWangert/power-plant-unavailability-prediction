"""Command-line entry point for logistic-regression training."""

from __future__ import annotations

import argparse
from pathlib import Path

from model.evaluation import binary_decision as common_binary_decision
from model.data_io.feature_sets import (
    LOGISTIC_MODEL_TYPE_CHOICES,
    MODEL_TYPE_BASELINE,
)
from model.data_io.contracts import (
    ACTIVE_TARGET_COLUMNS,
    DEFAULT_PARQUET_CHUNK_ROWS,
    DEFAULT_INFORMATION_SET,
    INFORMATION_SET_CHOICES,
    START_TARGET_COLUMNS,
    parquet_path_for_model_profile,
)
from model.data_io.streaming.contracts import (
    DEFAULT_SMOKE_TEST_ROW_LIMIT,
    SPLIT_STRATEGY_CHOICES,
    SPLIT_STRATEGY_TIME,
)
from model.preflight import (
    ModelPreflightRequest,
    enforce_model_matrix_preflight,
)
from model.training.logistic_regression import (
    DEFAULT_LOGISTIC_ALPHA,
    DEFAULT_LOGISTIC_EARLY_STOPPING_METRIC,
    DEFAULT_LOGISTIC_EARLY_STOPPING_MIN_DELTA,
    DEFAULT_LOGISTIC_EARLY_STOPPING_PATIENCE,
    DEFAULT_LOGISTIC_EARLY_STOPPING_VALIDATION_FRACTION,
    DEFAULT_LOGISTIC_L1_RATIO,
    DEFAULT_LOGISTIC_MIN_EPOCHS,
    DEFAULT_LOGISTIC_PENALTY,
    DEFAULT_LOGISTIC_STREAMING_EPOCHS,
    DEFAULT_THRESHOLD_MIN_PRECISION,
    DEFAULT_THRESHOLD_MIN_PREDICTED_POSITIVES,
    DEFAULT_THRESHOLD_MIN_TRUE_POSITIVES,
    DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
    LOGISTIC_EARLY_STOPPING_METRICS,
    LOGISTIC_PENALTY_CHOICES,
    train_and_analyze_model,
    train_exponential_grid,
)


def main() -> None:
    """Run the module command-line workflow."""
    parser = argparse.ArgumentParser(
        description="Train calibrated logistic regression on a selected information set."
    )
    parser.add_argument(
        "--information-set",
        choices=INFORMATION_SET_CHOICES,
        default=DEFAULT_INFORMATION_SET,
        help=(
            "Predictor information set; known_at_t is the theoretical time-t "
            "default, without historical publication-delay or forecast-issue replay."
        ),
    )
    parser.add_argument(
        "--model-type",
        choices=LOGISTIC_MODEL_TYPE_CHOICES,
        default=MODEL_TYPE_BASELINE,
        help=(
            "Fixed feature/cohort profile. baseline uses all eligible resources, "
            "no_pegel_baseline removes direct Pegel and station predictors from "
            "the full cohort, "
            "paired_baseline uses the complete SMARD cohort without SMARD predictors, "
            "and smard adds the fixed SMARD predictors to that cohort."
        ),
    )
    parser.add_argument(
        "--input-parquet",
        type=Path,
        default=None,
        help="Optional Parquet override. Defaults to the selected model export.",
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
        help="Use chronological time blocks or disjoint resource_eic groups.",
    )
    parser.add_argument(
        "--max-epochs",
        dest="max_iter",
        type=int,
        default=DEFAULT_LOGISTIC_STREAMING_EPOCHS,
        help="Maximum number of streaming SGD epochs before early stopping.",
    )
    parser.add_argument(
        "--min-epochs",
        type=int,
        default=DEFAULT_LOGISTIC_MIN_EPOCHS,
        help="Minimum epoch count considered by early stopping.",
    )
    parser.add_argument(
        "--early-stopping-patience",
        type=int,
        default=DEFAULT_LOGISTIC_EARLY_STOPPING_PATIENCE,
        help="Stop after this many non-improving validation epochs.",
    )
    parser.add_argument(
        "--early-stopping-min-delta",
        type=float,
        default=DEFAULT_LOGISTIC_EARLY_STOPPING_MIN_DELTA,
        help="Minimum validation-metric change required to count as improvement.",
    )
    parser.add_argument(
        "--early-stopping-validation-fraction",
        type=float,
        default=DEFAULT_LOGISTIC_EARLY_STOPPING_VALIDATION_FRACTION,
        help=(
            "Internal validation share carved from the 60%% training block by "
            "time or by disjoint resource_eic values."
        ),
    )
    parser.add_argument(
        "--early-stopping-metric",
        choices=LOGISTIC_EARLY_STOPPING_METRICS,
        default=DEFAULT_LOGISTIC_EARLY_STOPPING_METRIC,
        help="Metric used to select the refit epoch count.",
    )
    parser.add_argument(
        "--disable-early-stopping",
        action="store_true",
        help="Fit exactly --max-epochs and skip internal epoch selection.",
    )
    parser.add_argument(
        "--penalty",
        choices=LOGISTIC_PENALTY_CHOICES,
        default=DEFAULT_LOGISTIC_PENALTY,
        help="SGD logistic regularization penalty.",
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=DEFAULT_LOGISTIC_ALPHA,
        help="Regularization strength passed to SGDClassifier.",
    )
    parser.add_argument(
        "--l1-ratio",
        type=float,
        default=DEFAULT_LOGISTIC_L1_RATIO,
        help="Elastic-net L1 share; used only with --penalty elasticnet.",
    )
    parser.add_argument(
        "--threshold-objective-metric",
        choices=common_binary_decision.THRESHOLD_SELECTION_OBJECTIVE_METRICS,
        default=DEFAULT_THRESHOLD_SELECTION_OBJECTIVE_METRIC,
        help="Held-out objective used for binary decision-threshold selection.",
    )
    parser.add_argument(
        "--threshold-min-precision",
        type=float,
        default=DEFAULT_THRESHOLD_MIN_PRECISION,
        help="Preferred minimum positive precision during threshold selection.",
    )
    parser.add_argument(
        "--threshold-min-true-positives",
        type=int,
        default=DEFAULT_THRESHOLD_MIN_TRUE_POSITIVES,
        help="Preferred minimum true positives during threshold selection.",
    )
    parser.add_argument(
        "--threshold-min-predicted-positives",
        type=int,
        default=DEFAULT_THRESHOLD_MIN_PREDICTED_POSITIVES,
        help="Preferred minimum predicted positives during threshold selection.",
    )
    parser.add_argument(
        "--chunk-rows",
        type=int,
        default=DEFAULT_PARQUET_CHUNK_ROWS,
        help="Rows processed per Parquet batch.",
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
    args = parser.parse_args()
    smoke_limit = DEFAULT_SMOKE_TEST_ROW_LIMIT if args.smoke_test else None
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
    if not args.matrix_preflight_complete:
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
                    check_early_stopping=not args.disable_early_stopping,
                    information_set=args.information_set,
                )
                for target_column in target_columns
            ),
            limit=smoke_limit,
            chunk_rows=args.chunk_rows,
            early_stopping_validation_fraction=(
                args.early_stopping_validation_fraction
            ),
        )

    common_args = {
        "input_parquet": args.input_parquet,
        "information_set": args.information_set,
        "model_type": args.model_type,
        "split_strategy": args.split_strategy,
        "limit": smoke_limit,
        "downsampled": args.downsampled,
        "chunk_rows": args.chunk_rows,
        "max_iter": args.max_iter,
        "min_epochs": args.min_epochs,
        "early_stopping": not args.disable_early_stopping,
        "early_stopping_patience": args.early_stopping_patience,
        "early_stopping_min_delta": args.early_stopping_min_delta,
        "early_stopping_validation_fraction": args.early_stopping_validation_fraction,
        "early_stopping_metric": args.early_stopping_metric,
        "penalty": args.penalty,
        "alpha": args.alpha,
        "l1_ratio": args.l1_ratio,
        "threshold_objective_metric": args.threshold_objective_metric,
        "threshold_min_precision": args.threshold_min_precision,
        "threshold_min_true_positives": args.threshold_min_true_positives,
        "threshold_min_predicted_positives": args.threshold_min_predicted_positives,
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
