"""Validate that a serialized analytics model is the current runnable artifact."""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from pathlib import Path

from model.artifact_contract import load_current_model_bundle
from model.data_io.streaming.contracts import CASE_CONTROL_SAMPLING_STRATEGY
from model.evaluation.fixed_threshold import fixed_threshold_artifact_paths
from model.output_paths import (
    DOWNSAMPLED_OPTUNA_RUN_VARIANT,
    FIT_RUN_VARIANTS,
    NO_CALIBRATION_70_10_20_THRESHOLD_RUN_VARIANT,
    OPTUNA_RUN_VARIANT,
)
from model.run_generation_contract import (
    RunGenerationContext,
    input_batch_context,
    validate_run_generation,
)


MODEL_ARTIFACT_FILENAMES = {
    "analytics_lightgbm": "lightgbm_model.joblib",
    "analytics_logistic_regression": "logistic_regression_model.joblib",
    "analytics_naive_current_state": "naive_current_state_model.joblib",
}


def _additional_run_artifacts(
    *,
    model_family: str,
    bundle: Mapping[str, object],
    model_path: Path,
    analysis_dir: Path,
    run_variant: str,
) -> dict[str, Path]:
    if model_family == "analytics_naive_current_state":
        return {}
    additional = {
        "classification_report_json": analysis_dir / "classification_report.json",
    }
    if model_family == "analytics_lightgbm":
        class_count = bundle.get("class_count")
        calibrated = bundle.get("probability_calibrator") is not None
        no_calibration_variant = (
            run_variant == NO_CALIBRATION_70_10_20_THRESHOLD_RUN_VARIANT
        )
        if no_calibration_variant and class_count != 2:
            raise ValueError(
                "The uncalibrated LightGBM threshold variant requires a binary "
                "model bundle."
            )
        if no_calibration_variant and calibrated:
            raise ValueError(
                "The uncalibrated LightGBM threshold variant contains a "
                "probability calibrator."
            )
        if class_count == 2 and not no_calibration_variant and not calibrated:
            raise ValueError(
                "A calibrated binary LightGBM run variant has no probability "
                "calibrator."
            )
        booster_model_file = bundle.get("booster_model_file")
        if not isinstance(booster_model_file, str) or not booster_model_file:
            raise ValueError("Current LightGBM bundle has no native booster path.")
        booster_contract = bundle.get("native_booster_contract")
        generation = (
            booster_contract.get("generation")
            if isinstance(booster_contract, Mapping)
            else None
        )
        if isinstance(generation, str) and generation:
            resolved_model_path = model_path.resolve()
            booster_path = resolved_model_path.with_name(
                f"{resolved_model_path.stem}.{generation}.txt"
            )
        else:
            booster_path = Path(booster_model_file)
            if not booster_path.is_absolute():
                booster_path = model_path.resolve().parent / booster_path
        additional["native_booster"] = booster_path
        additional["threshold_selection_json"] = (
            analysis_dir / "threshold_selection.json"
        )
        if run_variant in {
            OPTUNA_RUN_VARIANT,
            DOWNSAMPLED_OPTUNA_RUN_VARIANT,
        }:
            additional.update(
                {
                    "optuna_best_params_json": (
                        analysis_dir / "optuna_best_params.json"
                    ),
                    "optuna_trials_csv": analysis_dir / "optuna_trials.csv",
                    "optuna_confirmation_csv": (
                        analysis_dir / "optuna_confirmation.csv"
                    ),
                }
            )
        if bundle.get("probability_calibrator") is not None:
            additional.update(
                {
                    "probability_calibration_json": (
                        analysis_dir / "probability_calibration.json"
                    ),
                    **fixed_threshold_artifact_paths(analysis_dir),
                }
            )
        return additional
    if model_family == "analytics_logistic_regression":
        additional.update(
            {
                "probability_calibration_json": analysis_dir
                / "probability_calibration.json",
                "threshold_selection_json": analysis_dir
                / "threshold_selection.json",
                "coefficients_csv": analysis_dir / "coefficients.csv",
                "early_stopping_json": analysis_dir / "early_stopping.json",
                "early_stopping_csv": analysis_dir / "early_stopping.csv",
            }
        )
        additional.update(fixed_threshold_artifact_paths(analysis_dir))
        return additional
    raise ValueError(f"Unsupported model family: {model_family!r}.")


def build_parser() -> argparse.ArgumentParser:
    """Build the current-artifact validation CLI parser."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact-path", required=True)
    parser.add_argument(
        "--model-family",
        required=True,
        choices=tuple(MODEL_ARTIFACT_FILENAMES),
    )
    parser.add_argument("--input-parquet", required=True)
    parser.add_argument("--target-column", required=True)
    parser.add_argument("--split-strategy", required=True)
    parser.add_argument("--information-set", required=True)
    parser.add_argument("--model-profile", required=True)
    parser.add_argument(
        "--run-variant",
        choices=FIT_RUN_VARIANTS,
        default=None,
        help=(
            "Expected canonical fit-variant directory; required with "
            "--require-run-generation."
        ),
    )
    parser.add_argument(
        "--require-full-run",
        action="store_true",
        help=(
            "Reject smoke- and train-limited artifacts; without an explicit "
            "sampling strategy, also require an unsampled fit."
        ),
    )
    parser.add_argument(
        "--expected-training-sampling-strategy",
        choices=(CASE_CONTROL_SAMPLING_STRATEGY,),
        default=None,
        help=(
            "Expected training-only sampling strategy for a full sensitivity run."
        ),
    )
    parser.add_argument(
        "--require-run-generation",
        action="store_true",
        help="Require and fully validate the final run-generation commit marker.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    """Reject an artifact unless every current run-identity field matches."""

    args = build_parser().parse_args(argv)
    if args.require_run_generation and args.run_variant is None:
        raise ValueError(
            "--run-variant is required with --require-run-generation."
        )
    bundle = load_current_model_bundle(
        args.artifact_path,
        expected_model_family=args.model_family,
        expected_input_parquet=args.input_parquet,
        expected_target_column=args.target_column,
        expected_split_strategy=args.split_strategy,
        expected_information_set=args.information_set,
        expected_model_profile=args.model_profile,
        require_full_run=args.require_full_run,
        expected_training_sampling_strategy=(
            args.expected_training_sampling_strategy
        ),
    )
    if not args.require_full_run and not args.require_run_generation:
        return
    batch_context = input_batch_context(
        args.input_parquet,
        information_set=args.information_set,
        model_type=args.model_profile,
    )
    if args.require_full_run and batch_context is None:
        raise ValueError(
            "A full resumable model run requires an adjacent validated official "
            "model-data manifest."
        )
    if not args.require_run_generation:
        return
    artifact_path = Path(args.artifact_path).resolve()
    expected_filename = MODEL_ARTIFACT_FILENAMES[args.model_family]
    if artifact_path.parent.name != "model" or artifact_path.name != expected_filename:
        raise ValueError(
            "Model artifact is not at the exact final run path "
            f"model/{expected_filename}: {artifact_path}."
        )
    run_root = artifact_path.parent.parent
    if run_root.name != args.run_variant:
        raise ValueError(
            "Model artifact fit-variant directory mismatch: expected "
            f"{args.run_variant!r}, found {run_root.name!r}."
        )
    analysis_dir = run_root / "analysis"
    validate_run_generation(
        run_root,
        expected_context=RunGenerationContext(
            family=args.model_family,
            profile=args.model_profile,
            target=args.target_column,
            split=args.split_strategy,
            information_set=args.information_set,
            run_variant=args.run_variant,
            input_batch=batch_context,
        ),
        model_bundle=artifact_path,
        test_predictions=analysis_dir / "test_predictions.parquet",
        metrics_json=analysis_dir / "metrics.json",
        metrics_csv=analysis_dir / "metrics.csv",
        additional_artifacts=_additional_run_artifacts(
            model_family=args.model_family,
            bundle=bundle,
            model_path=artifact_path,
            analysis_dir=analysis_dir,
            run_variant=args.run_variant,
        ),
    )


if __name__ == "__main__":
    main()
