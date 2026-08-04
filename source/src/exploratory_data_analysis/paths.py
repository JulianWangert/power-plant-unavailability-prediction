"""Shared filesystem paths for exploratory analysis workflows."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUTS_ROOT = PROJECT_ROOT / "outputs"
EDA_OUTPUTS_ROOT = OUTPUTS_ROOT / "exploratory_data_analysis"
