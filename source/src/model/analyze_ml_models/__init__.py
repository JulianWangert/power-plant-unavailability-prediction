"""Post-training model comparison and feature-importance entry points."""

from importlib import import_module
from types import ModuleType


__all__ = [
    "evaluate_calendar_history_benchmark",
    "evaluate_model_matrix",
    "generate_shap_reliance_figure",
    "model_performance_appendix",
    "plot_outage_start_feature_importance",
    "plot_test_positive_counts",
]


def __getattr__(name: str) -> ModuleType:
    """Load one post-training analysis module on first access."""

    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = import_module(f"{__name__}.{name}")
    globals()[name] = module
    return module
