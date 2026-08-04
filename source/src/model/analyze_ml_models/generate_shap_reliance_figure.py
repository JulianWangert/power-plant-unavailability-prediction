"""Generate the publication-facing positive-class SHAP reliance figure."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Mapping
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd
import shap

from model.artifact_contract import input_file_signature, load_current_model_bundle
from model.data_io.contracts import DEFAULT_INFORMATION_SET
from model.data_io.feature_sets import MODEL_TYPE_BASELINE
from model.data_io.preprocessing import FeaturePreprocessor, coerce_target
from model.data_io.streaming import SPLIT_STRATEGY_TIME, deserialize_streaming_split_plan
from model.data_io.streaming.preprocessing import chunk_to_streaming_matrix
from model.data_io.streaming.runtime import (
    _finalize_stratified_feature_reservoir,
    _stratified_sample_capacities,
    _update_stratified_feature_reservoir,
    iter_streaming_partition_chunks,
)
from model.evaluation.reporting import (
    SHAP_BEESWARM_FEATURE_COUNT,
    SHAP_SAMPLE_RANDOM_STATE,
    save_shap_beeswarm,
)
from model.model_matrix_contract import MODEL_FAMILY_LIGHTGBM
from model.output_paths import model_run_layout_from_runs_root


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
DEFAULT_RUNS_ROOT = MODEL_OUTPUT_ROOT / DEFAULT_INFORMATION_SET / "runs"
DEFAULT_INPUT_PARQUET = (
    MODEL_OUTPUT_ROOT / "data_io" / f"{DEFAULT_INFORMATION_SET}.parquet"
)
TARGET_COLUMN = "new_unplanned_outage_start_next_0_1h"
MODEL_BUNDLE_FILENAME = "lightgbm_model.joblib"
SOURCE_IMPORTANCE_FILENAME = "shap_feature_importance.csv"
OUTPUT_STEM = "shap_known_at_t_baseline_time_start_0_1h_beeswarm"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "outputs" / "thesis_figures" / f"{OUTPUT_STEM}.png"
DEFAULT_SAMPLE_ROWS = 1000
DEFAULT_CHUNK_ROWS = 250_000
RAW_MARGIN_CLASS_NAME = "unplanned outage"


def _source_run_layout(runs_root: Path):
    return model_run_layout_from_runs_root(
        runs_root,
        model_family=MODEL_FAMILY_LIGHTGBM,
        model_profile=MODEL_TYPE_BASELINE,
        split_strategy=SPLIT_STRATEGY_TIME,
        target_column=TARGET_COLUMN,
    )


def _load_stratified_test_sample(
    *,
    input_parquet: Path,
    target_column: str,
    split_plan: object,
    preprocessor: FeaturePreprocessor,
    class_count: int,
    max_rows: int,
    chunk_rows: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Reproduce the class-stratified test-feature reservoir without prediction."""

    if max_rows <= 0:
        raise ValueError("max_rows must be positive.")
    feature_names = preprocessor.get_native_feature_names()
    capacities = _stratified_sample_capacities(
        max_rows=max_rows,
        class_count=class_count,
    )
    rngs = [
        np.random.default_rng(
            np.random.SeedSequence([SHAP_SAMPLE_RANDOM_STATE, class_index])
        )
        for class_index in range(class_count)
    ]
    reservoir: np.ndarray | None = None
    fill_counts = np.zeros(class_count, dtype=np.int64)
    seen_counts = np.zeros(class_count, dtype=np.int64)

    for chunk in iter_streaming_partition_chunks(
        input_parquet=input_parquet,
        target_column=target_column,
        split=split_plan.test_split,
        split_partition="test",
        chunk_rows=chunk_rows,
        include_all_targets=False,
        allowed_feature_columns=feature_names,
    ):
        target = coerce_target(chunk, target_column=target_column).astype(
            np.int32,
            copy=False,
        )
        features = chunk_to_streaming_matrix(chunk, preprocessor)
        reservoir, fill_counts, seen_counts = _update_stratified_feature_reservoir(
            reservoir,
            fill_counts,
            seen_counts,
            features,
            target,
            capacities=capacities,
            rngs=rngs,
        )

    sample, sample_target = _finalize_stratified_feature_reservoir(
        reservoir,
        capacities=capacities,
        fill_counts=fill_counts,
        feature_count=len(feature_names),
    )
    if len(sample) != int(fill_counts.sum()):
        raise RuntimeError("The SHAP feature reservoir could not be finalized exactly.")
    return sample, sample_target


def _validate_reproduced_importance(
    values: np.ndarray,
    *,
    feature_names: list[str],
    source_path: Path,
) -> float:
    """Require reproduced mean absolute values to match the archived SHAP CSV."""

    source = pd.read_csv(source_path)
    required_columns = {"feature", "mean_abs_shap"}
    missing = required_columns.difference(source.columns)
    if missing:
        raise ValueError(
            f"Archived SHAP importance is missing required column(s): {sorted(missing)}"
        )
    if source["feature"].duplicated().any():
        raise ValueError("Archived SHAP importance contains duplicate features.")
    archived = source.set_index("feature")["mean_abs_shap"]
    missing_features = sorted(set(feature_names).difference(archived.index))
    if missing_features:
        raise ValueError(
            "Archived SHAP importance does not cover the model features: "
            f"{missing_features}"
        )

    reproduced = np.mean(np.abs(values), axis=0)
    expected = archived.loc[feature_names].to_numpy(dtype=float)
    maximum_difference = float(np.max(np.abs(reproduced - expected)))
    if not np.allclose(reproduced, expected, rtol=1e-10, atol=1e-12):
        raise RuntimeError(
            "Reproduced SHAP values do not match the archived explanation sample; "
            f"maximum mean-absolute difference={maximum_difference:.3e}."
        )
    return maximum_difference


def _atomic_write_json(value: Mapping[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary_path.write_text(
            json.dumps(value, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def generate_shap_reliance_figure(
    *,
    runs_root: Path,
    input_parquet: Path,
    output_path: Path,
    max_display: int = SHAP_BEESWARM_FEATURE_COUNT,
    sample_rows: int = DEFAULT_SAMPLE_ROWS,
    chunk_rows: int = DEFAULT_CHUNK_ROWS,
) -> tuple[Path, Path]:
    """Generate the validated positive-class TreeSHAP beeswarm and provenance."""

    runs_root = Path(runs_root)
    input_parquet = Path(input_parquet)
    output_path = Path(output_path)
    if output_path.resolve().is_relative_to(MODEL_OUTPUT_ROOT.resolve()):
        raise ValueError("The publication figure must not overwrite model-run artifacts.")

    run_layout = _source_run_layout(runs_root)
    model_bundle_path = run_layout.model_path(MODEL_BUNDLE_FILENAME)
    run_manifest_path = run_layout.manifest_path
    source_importance_path = run_layout.analysis_dir / "shap" / SOURCE_IMPORTANCE_FILENAME
    bundle = load_current_model_bundle(
        model_bundle_path,
        expected_model_family="analytics_lightgbm",
        expected_input_parquet=input_parquet,
        expected_target_column=TARGET_COLUMN,
        expected_split_strategy=SPLIT_STRATEGY_TIME,
        expected_information_set=DEFAULT_INFORMATION_SET,
        expected_model_profile=MODEL_TYPE_BASELINE,
        require_full_run=True,
        expected_training_sampling_strategy=None,
    )
    preprocessor = bundle.get("preprocessor")
    if not isinstance(preprocessor, FeaturePreprocessor):
        raise TypeError("The source bundle does not contain a LightGBM preprocessor.")
    model = bundle.get("model")
    if model is None:
        raise ValueError("The source bundle does not contain a fitted model.")
    class_count = bundle.get("class_count")
    if class_count != 2:
        raise ValueError("The publication SHAP figure requires a binary model.")
    data_contract = bundle.get("data_contract")
    if not isinstance(data_contract, Mapping):
        raise ValueError("The source bundle does not contain a data contract.")
    serialized_split_plan = data_contract.get("split_plan")
    if not isinstance(serialized_split_plan, Mapping):
        raise ValueError("The source bundle does not contain a split plan.")
    split_plan = deserialize_streaming_split_plan(serialized_split_plan)

    sample, sample_target = _load_stratified_test_sample(
        input_parquet=input_parquet,
        target_column=TARGET_COLUMN,
        split_plan=split_plan,
        preprocessor=preprocessor,
        class_count=class_count,
        max_rows=sample_rows,
        chunk_rows=chunk_rows,
    )
    class_counts = np.bincount(sample_target, minlength=class_count)[:class_count]
    expected_class_count = sample_rows // class_count
    if class_counts.tolist() != [expected_class_count, expected_class_count]:
        raise RuntimeError(
            "The explanation sample is not the required balanced binary sample: "
            f"{class_counts.tolist()}."
        )

    feature_names = preprocessor.get_native_feature_names()
    sample_frame = pd.DataFrame(sample, columns=feature_names)
    explainer = shap.TreeExplainer(
        model,
        model_output="raw",
        feature_perturbation="tree_path_dependent",
    )
    explanation = explainer(sample_frame)
    positive_values = np.asarray(explanation.values, dtype=float)
    if positive_values.shape != sample.shape:
        raise RuntimeError(
            "Binary TreeSHAP output does not match the explanation sample: "
            f"values={positive_values.shape}, sample={sample.shape}."
        )
    maximum_importance_difference = _validate_reproduced_importance(
        positive_values,
        feature_names=feature_names,
        source_path=source_importance_path,
    )

    categorical_feature_names = set(preprocessor.categorical_feature_columns)
    save_shap_beeswarm(
        output_path,
        positive_values,
        sample,
        feature_names=feature_names,
        categorical_feature_names=categorical_feature_names,
        class_name=RAW_MARGIN_CLASS_NAME,
        max_display=max_display,
    )
    mean_abs = np.mean(np.abs(positive_values), axis=0)
    displayed_indexes = np.argsort(mean_abs)[::-1][:max_display]
    displayed_features = [feature_names[index] for index in displayed_indexes]
    provenance_path = output_path.with_suffix(".json")
    _atomic_write_json(
        {
            "contract_version": 1,
            "source": {
                "model_bundle": str(model_bundle_path.resolve()),
                "model_bundle_sha256": input_file_signature(model_bundle_path),
                "run_manifest": str(run_manifest_path.resolve()),
                "run_manifest_sha256": input_file_signature(run_manifest_path),
                "input_parquet": str(input_parquet.resolve()),
                "input_parquet_sha256": data_contract["input_signature"],
                "archived_shap_importance": str(source_importance_path.resolve()),
                "archived_shap_importance_sha256": input_file_signature(
                    source_importance_path
                ),
                "maximum_reproduced_mean_abs_difference": (
                    maximum_importance_difference
                ),
            },
            "explanation": {
                "target_column": TARGET_COLUMN,
                "class_index": 1,
                "class_name": RAW_MARGIN_CLASS_NAME,
                "sample_strategy": "deterministic_class_stratified_reservoir",
                "sample_random_state": SHAP_SAMPLE_RANDOM_STATE,
                "sample_rows": int(len(sample)),
                "sample_class_counts": class_counts.tolist(),
                "model_output": "raw",
                "feature_perturbation": "tree_path_dependent",
                "shap_version": version("shap"),
            },
            "plot": {
                "max_display": max_display,
                "displayed_features": displayed_features,
                "categorical_features_shown_in_grey": [
                    feature
                    for feature in displayed_features
                    if feature in categorical_feature_names
                ],
                "numerical_features_coloured_by_value": True,
                "output_png": str(output_path.resolve()),
                "output_png_sha256": input_file_signature(output_path),
            },
        },
        provenance_path,
    )
    return output_path, provenance_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate the validated positive-class thesis SHAP beeswarm."
    )
    parser.add_argument("--runs-root", type=Path, default=DEFAULT_RUNS_ROOT)
    parser.add_argument("--input-parquet", type=Path, default=DEFAULT_INPUT_PARQUET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--max-display", type=int, default=SHAP_BEESWARM_FEATURE_COUNT)
    parser.add_argument("--sample-rows", type=int, default=DEFAULT_SAMPLE_ROWS)
    parser.add_argument("--chunk-rows", type=int, default=DEFAULT_CHUNK_ROWS)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_path, provenance_path = generate_shap_reliance_figure(
        runs_root=args.runs_root,
        input_parquet=args.input_parquet,
        output_path=args.output,
        max_display=args.max_display,
        sample_rows=args.sample_rows,
        chunk_rows=args.chunk_rows,
    )
    print(f"Wrote {output_path}")
    print(f"Wrote {provenance_path}")


if __name__ == "__main__":
    main()
