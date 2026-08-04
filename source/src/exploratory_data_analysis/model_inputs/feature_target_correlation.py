"""Parquet-based feature-target correlation heatmaps for model time series."""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
import re

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from exploratory_data_analysis.output_contract import (
    EdaOutputLayout,
    eda_output_layout,
)
from exploratory_data_analysis.paths import PROJECT_ROOT
from model.data_io.contracts import (
    ANALYTICS_ACTIVE_TARGET_COLUMNS,
    ANALYTICS_START_TARGET_COLUMNS,
    CATEGORICAL_FEATURE_COLUMNS,
    DEFAULT_ANALYTICS_PARQUET_PATH,
    NON_FEATURE_COLUMNS,
    TARGET_COLUMNS,
)
from model.data_io.parquet_io import (
    iter_parquet_frame_batches,
    parquet_schema_columns,
)


OUTPUT_LAYOUT = eda_output_layout("model_inputs", "feature_target_correlation")
OUTPUT_DIR = OUTPUT_LAYOUT.root
DEFAULT_CHUNK_ROWS = 50_000
DEFAULT_MIN_PAIR_COUNT = 3
DEFAULT_OVERALL_TOP_N = 30
DEFAULT_PER_TARGET_TOP_N = 40
DEFAULT_PROGRESS_ROWS = 500_000
ANALYTICS_TARGET_COLUMNS = (
    *ANALYTICS_START_TARGET_COLUMNS,
    *ANALYTICS_ACTIVE_TARGET_COLUMNS,
)
BOOLEAN_TRUE_VALUES = {"1", "true", "t", "yes", "y"}
BOOLEAN_FALSE_VALUES = {"0", "false", "f", "no", "n"}


@dataclass(frozen=True)
class DatasetConfig:
    """One Parquet source and its documented target columns."""

    name: str
    input_parquet: Path
    target_columns: tuple[str, ...]


@dataclass(frozen=True)
class CorrelationResult:
    """Correlation outputs for one processed Parquet dataset."""

    dataset_name: str
    input_parquet: Path
    row_count: int
    feature_columns: tuple[str, ...]
    target_columns: tuple[str, ...]
    correlations: pd.DataFrame
    matrix: pd.DataFrame


class StreamingCorrelationAccumulator:
    """Accumulate pairwise Pearson correlations without storing all rows."""

    def __init__(
        self,
        feature_columns: Iterable[str],
        target_columns: Iterable[str],
        *,
        min_pair_count: int = DEFAULT_MIN_PAIR_COUNT,
    ) -> None:
        self.feature_columns = tuple(feature_columns)
        self.target_columns = tuple(target_columns)
        if not self.feature_columns:
            raise ValueError("At least one feature column is required.")
        if not self.target_columns:
            raise ValueError("At least one target column is required.")
        if min_pair_count < 2:
            raise ValueError("min_pair_count must be at least 2.")

        shape = (len(self.feature_columns), len(self.target_columns))
        self.min_pair_count = min_pair_count
        self.count = np.zeros(shape, dtype=np.float64)
        self.sum_x = np.zeros(shape, dtype=np.float64)
        self.sum_y = np.zeros(shape, dtype=np.float64)
        self.sum_x2 = np.zeros(shape, dtype=np.float64)
        self.sum_y2 = np.zeros(shape, dtype=np.float64)
        self.sum_xy = np.zeros(shape, dtype=np.float64)
        self.feature_origins = np.full(
            len(self.feature_columns), np.nan, dtype=np.float64
        )
        self.target_origins = np.full(
            len(self.target_columns), np.nan, dtype=np.float64
        )

    def update(self, feature_frame: pd.DataFrame, target_frame: pd.DataFrame) -> None:
        """Add one chunk of numeric feature and target values."""

        if list(feature_frame.columns) != list(self.feature_columns):
            raise ValueError(
                "Feature frame columns do not match the accumulator column order."
            )
        if list(target_frame.columns) != list(self.target_columns):
            raise ValueError(
                "Target frame columns do not match the accumulator column order."
            )
        if len(feature_frame) != len(target_frame):
            raise ValueError(
                "Feature and target frames must have the same number of rows."
            )
        if feature_frame.empty:
            return

        feature_values = feature_frame.to_numpy(dtype=np.float64, copy=True)
        target_values = target_frame.to_numpy(dtype=np.float64, copy=True)

        feature_mask = np.isfinite(feature_values)
        target_mask = np.isfinite(target_values)
        self._initialize_origins(feature_values, feature_mask, self.feature_origins)
        self._initialize_origins(target_values, target_mask, self.target_origins)

        # Pearson correlation is invariant to constant offsets. Accumulating
        # shifted values avoids catastrophic cancellation for epoch-like and
        # otherwise large-valued features while retaining pairwise null masks.
        feature_zero = np.where(
            feature_mask, feature_values - self.feature_origins, 0.0
        )
        target_zero = np.where(target_mask, target_values - self.target_origins, 0.0)
        feature_mask_float = feature_mask.astype(np.float64, copy=False)
        target_mask_float = target_mask.astype(np.float64, copy=False)

        self.count += feature_mask_float.T @ target_mask_float
        self.sum_x += feature_zero.T @ target_mask_float
        self.sum_y += feature_mask_float.T @ target_zero
        self.sum_x2 += np.square(feature_zero).T @ target_mask_float
        self.sum_y2 += feature_mask_float.T @ np.square(target_zero)
        self.sum_xy += feature_zero.T @ target_zero

    @staticmethod
    def _initialize_origins(
        values: np.ndarray, mask: np.ndarray, origins: np.ndarray
    ) -> None:
        missing_origins = np.flatnonzero(~np.isfinite(origins))
        for column_index in missing_origins:
            valid_rows = np.flatnonzero(mask[:, column_index])
            if valid_rows.size:
                origins[column_index] = values[valid_rows[0], column_index]

    def to_frame(self) -> pd.DataFrame:
        """Return long-form pairwise correlation statistics."""

        numerator = self.count * self.sum_xy - self.sum_x * self.sum_y
        denominator_x = self.count * self.sum_x2 - np.square(self.sum_x)
        denominator_y = self.count * self.sum_y2 - np.square(self.sum_y)
        with np.errstate(invalid="ignore"):
            denominator = np.sqrt(denominator_x * denominator_y)

        with np.errstate(divide="ignore", invalid="ignore"):
            correlation = numerator / denominator
        invalid_mask = (
            (self.count < self.min_pair_count)
            | (denominator_x <= 0.0)
            | (denominator_y <= 0.0)
            | ~np.isfinite(correlation)
        )
        correlation[invalid_mask] = np.nan

        rows: list[dict[str, object]] = []
        for feature_index, feature_name in enumerate(self.feature_columns):
            for target_index, target_name in enumerate(self.target_columns):
                rows.append(
                    {
                        "feature_name": feature_name,
                        "target_name": target_name,
                        "valid_pair_count": int(
                            self.count[feature_index, target_index]
                        ),
                        "correlation": correlation[feature_index, target_index],
                    }
                )
        frame = pd.DataFrame(rows)
        frame["abs_correlation"] = frame["correlation"].abs()
        return frame.sort_values(
            ["target_name", "abs_correlation", "feature_name"],
            ascending=[True, False, True],
            kind="mergesort",
        ).reset_index(drop=True)


def resolve_project_path(path_value: str | Path) -> Path:
    """Resolve relative paths against the project root."""

    candidate = Path(path_value)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def path_slug(value: str) -> str:
    """Return a readable lowercase filesystem segment."""

    slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_").lower()
    return slug or "unknown"


def read_parquet_schema(input_path: Path) -> list[str]:
    """Return Parquet schema columns without loading data rows."""

    return parquet_schema_columns(input_path)


def validate_expected_targets(
    header_columns: Iterable[str], expected_targets: Iterable[str]
) -> tuple[str, ...]:
    """Return expected targets after validating the Parquet schema."""

    columns = set(str(column) for column in header_columns)
    target_columns = tuple(expected_targets)
    missing_targets = [target for target in target_columns if target not in columns]
    if missing_targets:
        missing = ", ".join(missing_targets)
        raise KeyError(f"Missing target column(s) in Parquet schema: {missing}")
    return target_columns


def select_numeric_candidate_features(header_columns: Iterable[str]) -> tuple[str, ...]:
    """Return ordered input columns eligible for numeric correlation."""

    excluded_columns = (
        set(TARGET_COLUMNS)
        | set(NON_FEATURE_COLUMNS)
        | set(CATEGORICAL_FEATURE_COLUMNS)
    )
    return tuple(
        str(column) for column in header_columns if str(column) not in excluded_columns
    )


def coerce_numeric_series(series: pd.Series) -> pd.Series:
    """Return a float series for numeric and boolean-like Parquet columns."""

    if pd.api.types.is_bool_dtype(series):
        return series.astype("float64")
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce").astype("float64")

    normalized = series.astype("string").str.strip().str.lower()
    boolean_values = normalized.map(
        lambda value: (
            1.0
            if value in BOOLEAN_TRUE_VALUES
            else 0.0
            if value in BOOLEAN_FALSE_VALUES
            else np.nan
        )
    )
    numeric_values = pd.to_numeric(series, errors="coerce").astype("float64")
    return boolean_values.fillna(numeric_values).astype("float64")


def coerce_numeric_frame(frame: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    """Coerce selected columns to float values suitable for Pearson correlation."""

    numeric_columns = {
        column: coerce_numeric_series(frame[column]) for column in columns
    }
    return pd.DataFrame(numeric_columns, index=frame.index)


def iter_limited_parquet_batches(
    *,
    input_path: Path,
    use_columns: Iterable[str],
    chunk_rows: int,
    max_rows: int | None,
) -> Iterable[pd.DataFrame]:
    """Yield Parquet batches, optionally stopping after a raw-row limit."""

    if chunk_rows <= 0:
        raise ValueError("chunk_rows must be greater than 0.")
    if max_rows is not None and max_rows <= 0:
        raise ValueError("max_rows must be greater than 0 when provided.")

    loaded_rows = 0
    chunks = iter_parquet_frame_batches(
        input_path,
        columns=list(use_columns),
        batch_rows=chunk_rows,
    )
    for chunk in chunks:
        if max_rows is not None:
            remaining_rows = max_rows - loaded_rows
            if remaining_rows <= 0:
                break
            if len(chunk) > remaining_rows:
                chunk = chunk.head(remaining_rows).copy()
        loaded_rows += len(chunk)
        yield chunk
        if max_rows is not None and loaded_rows >= max_rows:
            break


def compute_correlations_from_parquet(
    config: DatasetConfig,
    *,
    chunk_rows: int = DEFAULT_CHUNK_ROWS,
    max_rows: int | None = None,
    min_pair_count: int = DEFAULT_MIN_PAIR_COUNT,
    progress_rows: int = DEFAULT_PROGRESS_ROWS,
) -> CorrelationResult:
    """Compute feature-target correlations for one documented model Parquet."""

    input_path = resolve_project_path(config.input_parquet)
    if not input_path.exists():
        raise FileNotFoundError(f"Parquet data not found: {input_path.resolve()}")

    header_columns = read_parquet_schema(input_path)
    target_columns = validate_expected_targets(header_columns, config.target_columns)
    feature_columns = select_numeric_candidate_features(header_columns)
    if not feature_columns:
        raise RuntimeError(
            f"No candidate input feature columns found in {input_path.resolve()}"
        )

    accumulator = StreamingCorrelationAccumulator(
        feature_columns,
        target_columns,
        min_pair_count=min_pair_count,
    )
    use_columns = (*feature_columns, *target_columns)
    row_count = 0
    next_progress = progress_rows

    for chunk in iter_limited_parquet_batches(
        input_path=input_path,
        use_columns=use_columns,
        chunk_rows=chunk_rows,
        max_rows=max_rows,
    ):
        feature_frame = coerce_numeric_frame(chunk, feature_columns)
        target_frame = coerce_numeric_frame(chunk, target_columns)
        accumulator.update(feature_frame, target_frame)
        row_count += len(chunk)
        if progress_rows > 0 and row_count >= next_progress:
            print(
                f"{config.name}: processed {row_count:,} Parquet rows from {input_path.name}"
            )
            next_progress += progress_rows

    if row_count == 0:
        raise RuntimeError(f"No Parquet rows were processed from {input_path.resolve()}")

    correlations = accumulator.to_frame()
    matrix = correlations.pivot(
        index="feature_name",
        columns="target_name",
        values="correlation",
    ).reindex(index=feature_columns, columns=target_columns)
    return CorrelationResult(
        dataset_name=config.name,
        input_parquet=input_path,
        row_count=row_count,
        feature_columns=feature_columns,
        target_columns=target_columns,
        correlations=correlations,
        matrix=matrix,
    )


def target_display_label(target_name: str) -> str:
    """Return a compact target label for plot axes."""

    if target_name.startswith("new_unplanned_outage_start_next_"):
        return "start " + target_name.removeprefix("new_unplanned_outage_start_next_")
    if target_name.startswith("unplanned_outage_active_next_"):
        return "active " + target_name.removeprefix("unplanned_outage_active_next_")
    return target_name


def sorted_heatmap_matrix(
    matrix: pd.DataFrame, *, top_n: int | None = None
) -> pd.DataFrame:
    """Return a matrix sorted by strongest absolute target correlation."""

    plot_matrix = matrix.dropna(how="all")
    if plot_matrix.empty:
        return plot_matrix
    order = (
        plot_matrix.abs()
        .max(axis=1)
        .sort_values(ascending=False, kind="mergesort")
        .index
    )
    if top_n is not None and top_n > 0:
        order = order[:top_n]
    return plot_matrix.loc[order]


def save_correlation_heatmap(
    matrix: pd.DataFrame,
    output_base: Path,
    *,
    title: str,
    top_n: int | None = None,
    annotate: bool = False,
) -> tuple[Path, Path] | None:
    """Save one correlation heatmap as PNG and PDF."""

    plot_matrix = sorted_heatmap_matrix(matrix, top_n=top_n)
    if plot_matrix.empty:
        return None

    output_base.parent.mkdir(parents=True, exist_ok=True)
    row_count, column_count = plot_matrix.shape
    figure_width = max(8.5, min(22.0, 5.0 + column_count * 0.62))
    figure_height = max(5.0, min(120.0, 2.0 + row_count * 0.22))
    figure, axis = plt.subplots(figsize=(figure_width, figure_height))
    color_map = plt.get_cmap("coolwarm").copy()
    color_map.set_bad("#f2f2f2")
    values = plot_matrix.to_numpy(dtype=float)
    image = axis.imshow(values, cmap=color_map, vmin=-1.0, vmax=1.0, aspect="auto")

    axis.set_xticks(np.arange(column_count))
    axis.set_xticklabels(
        [target_display_label(str(column)) for column in plot_matrix.columns],
        rotation=45,
        ha="right",
        fontsize=8 if column_count <= 20 else 6,
    )
    axis.set_yticks(np.arange(row_count))
    axis.set_yticklabels(
        [str(index) for index in plot_matrix.index],
        fontsize=max(3.0, min(7.0, 220.0 / max(row_count, 1))),
    )
    axis.set_xlabel("Target feature")
    axis.set_ylabel("Input feature")
    axis.set_title(title)
    axis.set_xticks(np.arange(-0.5, column_count, 1), minor=True)
    axis.set_yticks(np.arange(-0.5, row_count, 1), minor=True)
    axis.grid(which="minor", color="white", linewidth=0.25)
    axis.tick_params(which="minor", bottom=False, left=False)

    if annotate and row_count * column_count <= 120:
        for row_index in range(row_count):
            for column_index in range(column_count):
                value = values[row_index, column_index]
                if np.isfinite(value):
                    axis.text(
                        column_index,
                        row_index,
                        f"{value:.2f}",
                        ha="center",
                        va="center",
                        fontsize=7,
                        color="black",
                    )

    colorbar = figure.colorbar(image, ax=axis, fraction=0.025, pad=0.02)
    colorbar.set_label("Pearson correlation")
    figure.tight_layout()

    png_path = output_base.with_suffix(".png")
    pdf_path = output_base.with_suffix(".pdf")
    figure.savefig(png_path, dpi=200)
    figure.savefig(pdf_path)
    plt.close(figure)
    return png_path, pdf_path


def save_result_artifacts(
    result: CorrelationResult,
    output_dir: Path,
    *,
    per_target_top_n: int = DEFAULT_PER_TARGET_TOP_N,
    diagnostics_dir: Path | None = None,
) -> None:
    """Write one dataset's unique tables and per-target diagnostics."""

    artifact_dir = output_dir
    artifact_dir.mkdir(parents=True, exist_ok=True)
    result.correlations.to_csv(
        artifact_dir / "feature_target_correlations_long.csv", index=False
    )
    result.matrix.to_csv(artifact_dir / "feature_target_correlation_matrix.csv")

    per_target_dir = (
        artifact_dir / "per_target"
        if diagnostics_dir is None
        else diagnostics_dir / "per_target"
    )
    for target_column in result.target_columns:
        target_matrix = result.matrix[[target_column]].dropna(how="all")
        if target_matrix.empty:
            continue
        save_correlation_heatmap(
            target_matrix,
            per_target_dir / f"{path_slug(target_column)}_correlation_heatmap",
            title=f"{result.dataset_name.title()} correlations with {target_display_label(target_column)}",
            top_n=per_target_top_n if per_target_top_n > 0 else None,
            annotate=True,
        )


def build_combined_matrix(results: Iterable[CorrelationResult]) -> pd.DataFrame:
    """Return a target-wide correlation matrix across processed datasets."""

    matrices = [result.matrix for result in results]
    if not matrices:
        return pd.DataFrame()
    return pd.concat(matrices, axis=1)


def write_summary(
    output_path: Path,
    *,
    results: Iterable[CorrelationResult],
    chunk_rows: int,
    max_rows: int | None,
    overall_top_n: int,
    per_target_top_n: int,
) -> None:
    """Write a compact Markdown summary for the generated artifacts."""

    lines = [
        "# Timeseries Feature-Target Correlation",
        "",
        f"- Chunk rows: {chunk_rows:,}",
        f"- Row limit per Parquet file: {max_rows:,}"
        if max_rows is not None
        else "- Row limit per Parquet file: full file",
        (
            f"- Overall horizon heatmap rows: top {overall_top_n:,} input features "
            "by their strongest absolute correlation across all target horizons"
        ),
        (
            f"- Per-target heatmap rows: top {per_target_top_n:,} by absolute correlation"
            if per_target_top_n > 0
            else "- Per-target heatmap rows: all finite correlations"
        ),
        "- Correlation type: Pearson correlation on numeric/boolean inputs and boolean targets",
        (
            "- Excluded inputs: documented non-feature columns, all target columns, "
            "and configured categorical model inputs"
        ),
        "",
        "## Datasets",
    ]
    for result in results:
        relative_input: Path | str = result.input_parquet
        try:
            relative_input = result.input_parquet.relative_to(PROJECT_ROOT)
        except ValueError:
            pass
        finite_values = int(np.isfinite(result.matrix.to_numpy(dtype=float)).sum())
        lines.extend(
            [
                "",
                f"### {result.dataset_name}",
                "",
                f"- Input Parquet: `{relative_input}`",
                f"- Processed rows: {result.row_count:,}",
                f"- Candidate numeric/boolean input columns: {len(result.feature_columns):,}",
                f"- Target columns: {len(result.target_columns):,}",
                f"- Finite feature-target correlations: {finite_values:,}",
            ]
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def selected_dataset_configs(
    *,
    analytics_parquet: Path,
) -> list[DatasetConfig]:
    """Return the retrospective analytics Parquet configuration."""

    return [
        DatasetConfig(
            name="timeseries_analytics",
            input_parquet=analytics_parquet,
            target_columns=ANALYTICS_TARGET_COLUMNS,
        )
    ]


def run_analysis(
    *,
    analytics_parquet: Path = DEFAULT_ANALYTICS_PARQUET_PATH,
    output_dir: Path = OUTPUT_DIR,
    chunk_rows: int = DEFAULT_CHUNK_ROWS,
    max_rows: int | None = None,
    min_pair_count: int = DEFAULT_MIN_PAIR_COUNT,
    overall_top_n: int = DEFAULT_OVERALL_TOP_N,
    per_target_top_n: int = DEFAULT_PER_TARGET_TOP_N,
    progress_rows: int = DEFAULT_PROGRESS_ROWS,
) -> list[CorrelationResult]:
    """Run the Parquet correlation workflow and write canonical artifacts."""

    if overall_top_n < 1:
        raise ValueError("overall_top_n must be at least 1.")

    output_dir = resolve_project_path(output_dir)
    layout = EdaOutputLayout.for_root(
        output_dir,
        domain="model_inputs",
        workflow="feature_target_correlation",
    )

    results: list[CorrelationResult] = []
    for config in selected_dataset_configs(
        analytics_parquet=analytics_parquet,
    ):
        result = compute_correlations_from_parquet(
            config,
            chunk_rows=chunk_rows,
            max_rows=max_rows,
            min_pair_count=min_pair_count,
            progress_rows=progress_rows,
        )
        results.append(result)

    if not results:
        raise RuntimeError("No feature-target correlation datasets were configured.")

    if len(results) == 1:
        overall_matrix = results[0].matrix
        combined_correlations = None
    else:
        overall_matrix = build_combined_matrix(results)
        combined_correlations = pd.concat(
            [
                result.correlations.assign(dataset_name=result.dataset_name)
                for result in results
            ],
            ignore_index=True,
        )

    layout.cleanup_from_manifest()
    layout.prepare()

    if len(results) == 1:
        save_result_artifacts(
            results[0],
            layout.tables,
            per_target_top_n=per_target_top_n,
            diagnostics_dir=layout.figures / "diagnostics",
        )
    else:
        for result in results:
            dataset_slug = path_slug(result.dataset_name)
            save_result_artifacts(
                result,
                layout.tables / "datasets" / dataset_slug,
                per_target_top_n=per_target_top_n,
                diagnostics_dir=(
                    layout.figures / "diagnostics" / "datasets" / dataset_slug
                ),
            )
        overall_matrix.to_csv(
            layout.tables / "combined_feature_target_correlation_matrix.csv"
        )
        combined_correlations.to_csv(
            layout.tables / "combined_feature_target_correlations_long.csv",
            index=False,
        )

    if not overall_matrix.empty:
        save_correlation_heatmap(
            overall_matrix,
            layout.figures / "overall_feature_target_correlation_heatmap",
            title=(
                f"Top {overall_top_n} input features across target horizons\n"
                "Ranked by strongest absolute Pearson correlation"
            ),
            top_n=overall_top_n,
        )

    write_summary(
        layout.reports / "correlation_summary.md",
        results=results,
        chunk_rows=chunk_rows,
        max_rows=max_rows,
        overall_top_n=overall_top_n,
        per_target_top_n=per_target_top_n,
    )
    layout.finalize(
        generator=__name__,
        metadata={
            "dataset_count": len(results),
            "processed_row_count": sum(result.row_count for result in results),
            "feature_count": sum(len(result.feature_columns) for result in results),
            "target_count": sum(len(result.target_columns) for result in results),
            "min_pair_count": min_pair_count,
            "overall_top_n": overall_top_n,
            "per_target_top_n": per_target_top_n,
        },
    )
    print(f"Wrote feature-target correlation outputs to {layout.root.resolve()}")
    return results


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description=(
            "Create overall and per-target heatmaps for correlations between analytics "
            "model inputs and target columns."
        )
    )
    parser.add_argument(
        "--analytics-parquet",
        type=Path,
        default=DEFAULT_ANALYTICS_PARQUET_PATH,
        help="Path to the exported model Parquet. Defaults to known_at_t.parquet.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="Workflow root for canonical figures, tables, reports, and metadata.",
    )
    parser.add_argument(
        "--chunk-rows",
        type=int,
        default=DEFAULT_CHUNK_ROWS,
        help="Rows per Parquet batch.",
    )
    parser.add_argument(
        "--max-rows",
        type=int,
        default=None,
        help="Optional raw-row limit for a quick sample run. Omit for the full Parquet file.",
    )
    parser.add_argument(
        "--min-pair-count",
        type=int,
        default=DEFAULT_MIN_PAIR_COUNT,
        help="Minimum non-null feature-target pairs required for a correlation value.",
    )
    parser.add_argument(
        "--overall-top-n",
        type=int,
        default=DEFAULT_OVERALL_TOP_N,
        help=(
            "Number of input features shown in the compact all-horizon heatmap, "
            "ranked by strongest absolute correlation."
        ),
    )
    parser.add_argument(
        "--per-target-top-n",
        type=int,
        default=DEFAULT_PER_TARGET_TOP_N,
        help="Number of strongest input features shown in each per-target heatmap. Use 0 for all features.",
    )
    parser.add_argument(
        "--progress-rows",
        type=int,
        default=DEFAULT_PROGRESS_ROWS,
        help="Print progress after this many processed rows. Use 0 to disable progress output.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the command-line workflow."""

    args = parse_args()
    run_analysis(
        analytics_parquet=args.analytics_parquet,
        output_dir=args.output_dir,
        chunk_rows=args.chunk_rows,
        max_rows=args.max_rows,
        min_pair_count=args.min_pair_count,
        overall_top_n=args.overall_top_n,
        per_target_top_n=args.per_target_top_n,
        progress_rows=args.progress_rows,
    )


if __name__ == "__main__":
    main()
