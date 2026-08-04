"""Power-plant outage modelling package."""

from importlib import import_module
from types import ModuleType


__all__ = ["analyze_ml_models", "data_io", "evaluation", "training"]


def __getattr__(name: str) -> ModuleType:
    """Load one public model subpackage on first access."""

    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = import_module(f"{__name__}.{name}")
    globals()[name] = module
    return module
