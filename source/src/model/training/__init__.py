"""Public model-training paths and shared training support."""

from model.training import lightgbm_support
from model.training.common import (
    information_set_exclusions_from_parquet,
    model_cache_root,
    output_dir_for_information_set,
    resolve_model_run_name,
    save_information_set_metadata,
    shared_streaming_cache_dir,
    streaming_cache_dir,
    streaming_statistics_cache_dir,
    target_model_path,
    target_run_layout,
)
from model.training.lightgbm import (
    train_and_analyze_model as train_lightgbm_model,
    train_exponential_grid as train_lightgbm_grid,
)
from model.training.logistic_regression import (
    train_and_analyze_model as train_logistic_model,
    train_exponential_grid as train_logistic_grid,
)

__all__ = [
    "information_set_exclusions_from_parquet",
    "lightgbm_support",
    "model_cache_root",
    "output_dir_for_information_set",
    "resolve_model_run_name",
    "save_information_set_metadata",
    "shared_streaming_cache_dir",
    "streaming_cache_dir",
    "streaming_statistics_cache_dir",
    "target_model_path",
    "target_run_layout",
    "train_lightgbm_grid",
    "train_lightgbm_model",
    "train_logistic_grid",
    "train_logistic_model",
]
