"""Write the shared summary contract for one trained target grid."""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path

import pandas as pd


GRID_METRICS_CSV_FILENAME = "grid_metrics.csv"
GRID_METRICS_JSON_FILENAME = "grid_metrics.json"
GRID_METADATA_FILENAME = "grid_metadata.json"


def write_grid_summary(
    output_dir: Path,
    results: Mapping[str, Mapping[str, object]],
    *,
    metadata: Mapping[str, object],
) -> dict[str, Path]:
    """Write the invariant metrics and metadata files for a target grid."""

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    paths = {
        "metrics_csv": output_path / GRID_METRICS_CSV_FILENAME,
        "metrics_json": output_path / GRID_METRICS_JSON_FILENAME,
        "metadata_json": output_path / GRID_METADATA_FILENAME,
    }
    pd.DataFrame.from_dict(results, orient="index").rename_axis(
        "target_column"
    ).reset_index().to_csv(paths["metrics_csv"], index=False)
    with paths["metrics_json"].open("w", encoding="utf-8") as file:
        json.dump(dict(results), file, indent=2)
    with paths["metadata_json"].open("w", encoding="utf-8") as file:
        json.dump(dict(metadata), file, indent=2)
    return paths
