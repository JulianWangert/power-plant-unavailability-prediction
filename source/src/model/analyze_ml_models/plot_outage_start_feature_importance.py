"""Plot feature-importance diagnostics for outage-start analytics targets."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from model.data_io.contracts import (
    ANALYTICS_TARGET_WINDOWS_HOURS,
    DEFAULT_INFORMATION_SET,
    INFORMATION_SET_CHOICES,
    validate_information_set,
)
from model.data_io.streaming.contracts import SPLIT_STRATEGY_CHOICES
from model.model_matrix_contract import (
    MODEL_FAMILY_LIGHTGBM,
    MODEL_FAMILIES,
    MODEL_PROFILE_BASELINE,
    MODEL_PROFILES,
)
from model.output_paths import (
    aggregate_summary_output_dir,
    model_run_layout_from_runs_root,
    target_slug,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
MODEL_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "model"
DEFAULT_MODEL_FAMILY = MODEL_FAMILY_LIGHTGBM
DEFAULT_MODEL_PROFILE = MODEL_PROFILE_BASELINE
DEFAULT_SPLIT_STRATEGY = "time"
DEFAULT_RUN_VARIANT = "default"
DEFAULT_OUTPUT_DIR = (
    aggregate_summary_output_dir(
        MODEL_OUTPUT_ROOT / DEFAULT_INFORMATION_SET,
        "outage_start_feature_importance",
    )
    / DEFAULT_MODEL_FAMILY
    / DEFAULT_MODEL_PROFILE
    / DEFAULT_SPLIT_STRATEGY
    / DEFAULT_RUN_VARIANT
)
RESOURCE_EIC_FEATURE = "resource_eic"
IMPORTANCE_COLUMN = "mean_abs_shap"
REQUIRED_IMPORTANCE_COLUMNS = {"feature", IMPORTANCE_COLUMN}


@dataclass(frozen=True)
class TargetWindow:
    """One outage-start analytics target window."""

    target_column: str
    target_slug: str
    window_key: str
    window_label: str


START_TARGET_WINDOWS = tuple(
    TargetWindow(
        target_column=f"new_unplanned_outage_start_next_{lower_hour}_{upper_hour}h",
        target_slug=target_slug(
            f"new_unplanned_outage_start_next_{lower_hour}_{upper_hour}h"
        ),
        window_key=f"{lower_hour}_{upper_hour}h",
        window_label=f"{lower_hour}-{upper_hour}h",
    )
    for lower_hour, upper_hour in ANALYTICS_TARGET_WINDOWS_HOURS
)
WINDOW_ORDER = tuple(window.window_key for window in START_TARGET_WINDOWS)
WINDOW_LABELS = {
    window.window_key: window.window_label for window in START_TARGET_WINDOWS
}

OUTAGE_HISTORY_FEATURE_LABELS = {
    "unplanned_outage_lag_1h": "Outage lag 1h",
    "unplanned_outage_lag_24h": "Outage lag 24h",
    "unplanned_outage_lag_7d": "Outage lag 7d",
    "unplanned_outage_count_prev_24h": "Count outages last 24h",
    "unplanned_outage_count_prev_7d": "Count outages last 7d",
    "unplanned_outage_ratio_prev_24h": "Average outages last 24h",
    "unplanned_outage_ratio_prev_7d": "Average outages last 7d",
}
OUTAGE_HISTORY_FEATURES = tuple(OUTAGE_HISTORY_FEATURE_LABELS)
OUTAGE_HISTORY_COLORS = {
    "unplanned_outage_lag_1h": "#0072B2",
    "unplanned_outage_lag_24h": "#56B4E9",
    "unplanned_outage_lag_7d": "#009E73",
    "unplanned_outage_count_prev_24h": "#D55E00",
    "unplanned_outage_count_prev_7d": "#E69F00",
    "unplanned_outage_ratio_prev_24h": "#CC79A7",
    "unplanned_outage_ratio_prev_7d": "#7B3294",
}
OUTAGE_HISTORY_MARKERS = {
    "unplanned_outage_lag_1h": "o",
    "unplanned_outage_lag_24h": "s",
    "unplanned_outage_lag_7d": "^",
    "unplanned_outage_count_prev_24h": "D",
    "unplanned_outage_count_prev_7d": "P",
    "unplanned_outage_ratio_prev_24h": "v",
    "unplanned_outage_ratio_prev_7d": "X",
}


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description=(
            "Plot SHAP feature importance for resource_eic and outage-history "
            "features across the outage-start analytics target grid."
        )
    )
    parser.add_argument(
        "--information-set",
        choices=INFORMATION_SET_CHOICES,
        default=DEFAULT_INFORMATION_SET,
        help="Model information set. Defaults to known_at_t.",
    )
    parser.add_argument(
        "--runs-root",
        type=Path,
        default=None,
        help="Optional run-root override; otherwise derived from --information-set.",
    )
    parser.add_argument(
        "--model-family",
        choices=MODEL_FAMILIES,
        default=DEFAULT_MODEL_FAMILY,
        help="Model family directory to read.",
    )
    parser.add_argument(
        "--model-profile",
        choices=MODEL_PROFILES,
        default=DEFAULT_MODEL_PROFILE,
        help="Model feature/cohort profile directory to read.",
    )
    parser.add_argument(
        "--split-strategy",
        choices=SPLIT_STRATEGY_CHOICES,
        default=DEFAULT_SPLIT_STRATEGY,
        help="Held-out split directory to read.",
    )
    parser.add_argument(
        "--run-variant",
        default=DEFAULT_RUN_VARIANT,
        help="Run variant folder to read, for example default, optuna or downsampled.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional output directory; otherwise written below the selected run root.",
    )
    parser.add_argument(
        "--allow-missing-targets",
        action="store_true",
        help="Plot available target windows instead of requiring the complete start grid.",
    )
    return parser.parse_args()


def _shap_importance_path(
    runs_root: Path,
    *,
    model_family: str,
    model_profile: str,
    split_strategy: str,
    target_window: TargetWindow,
    run_variant: str,
) -> Path:
    return (
        model_run_layout_from_runs_root(
            runs_root,
            model_family=model_family,
            model_profile=model_profile,
            split_strategy=split_strategy,
            target_column=target_window.target_column,
            run_variant=run_variant,
        ).analysis_dir
        / "shap"
        / "shap_feature_importance.csv"
    )


def _read_shap_importance(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    missing_columns = REQUIRED_IMPORTANCE_COLUMNS.difference(frame.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise KeyError(f"Missing required columns in {path}: {missing}")
    frame = frame[["feature", IMPORTANCE_COLUMN]].copy()
    frame[IMPORTANCE_COLUMN] = pd.to_numeric(frame[IMPORTANCE_COLUMN], errors="coerce")
    frame = frame.dropna(subset=["feature", IMPORTANCE_COLUMN])
    if frame.empty:
        raise ValueError(f"No valid feature-importance rows in {path}")
    return frame


def _existing_target_windows(
    runs_root: Path,
    *,
    model_family: str,
    model_profile: str,
    split_strategy: str,
    run_variant: str,
    require_complete: bool,
) -> list[tuple[TargetWindow, Path]]:
    rows: list[tuple[TargetWindow, Path]] = []
    missing_paths: list[Path] = []
    for target_window in START_TARGET_WINDOWS:
        path = _shap_importance_path(
            runs_root,
            model_family=model_family,
            model_profile=model_profile,
            split_strategy=split_strategy,
            target_window=target_window,
            run_variant=run_variant,
        )
        if path.is_file():
            rows.append((target_window, path))
        else:
            missing_paths.append(path)

    if require_complete and missing_paths:
        missing = "\n".join(str(path) for path in missing_paths)
        raise FileNotFoundError(
            f"Missing SHAP feature-importance files for the start grid:\n{missing}"
        )
    if not rows:
        raise FileNotFoundError(
            "No SHAP feature-importance files found below "
            f"{runs_root / model_family / model_profile / split_strategy} for "
            f"run variant {run_variant!r}"
        )
    return rows


def load_feature_importance_grid(
    runs_root: Path,
    *,
    model_family: str = DEFAULT_MODEL_FAMILY,
    model_profile: str = DEFAULT_MODEL_PROFILE,
    split_strategy: str = DEFAULT_SPLIT_STRATEGY,
    run_variant: str = DEFAULT_RUN_VARIANT,
    require_complete: bool = True,
) -> pd.DataFrame:
    """Load SHAP feature importance for all outage-start target windows."""

    rows: list[pd.DataFrame] = []
    for target_window, path in _existing_target_windows(
        runs_root,
        model_family=model_family,
        model_profile=model_profile,
        split_strategy=split_strategy,
        run_variant=run_variant,
        require_complete=require_complete,
    ):
        frame = _read_shap_importance(path)
        frame["target_column"] = target_window.target_column
        frame["target_slug"] = target_window.target_slug
        frame["target_window"] = target_window.window_key
        frame["target_label"] = target_window.window_label
        try:
            frame["importance_path"] = str(path.relative_to(PROJECT_ROOT))
        except ValueError:
            frame["importance_path"] = str(path)
        rows.append(frame)

    plot_data = pd.concat(rows, ignore_index=True)
    target_means = (
        plot_data.groupby("target_slug", observed=True)[IMPORTANCE_COLUMN]
        .mean()
        .rename("target_mean_abs_shap")
    )
    plot_data = plot_data.join(target_means, on="target_slug")
    plot_data["target_window"] = pd.Categorical(
        plot_data["target_window"],
        categories=WINDOW_ORDER,
        ordered=True,
    )
    return plot_data.sort_values(
        ["target_window", IMPORTANCE_COLUMN], ascending=[True, False]
    ).reset_index(drop=True)


def resource_eic_plot_data(feature_data: pd.DataFrame) -> pd.DataFrame:
    """Return plot rows for the resource_eic feature and the target mean."""

    resource_rows = feature_data.loc[
        feature_data["feature"] == RESOURCE_EIC_FEATURE
    ].copy()
    if resource_rows.empty:
        raise KeyError(
            f"Feature {RESOURCE_EIC_FEATURE!r} is not present in the loaded SHAP files."
        )

    missing_windows = set(
        feature_data["target_window"].astype(str).unique()
    ).difference(resource_rows["target_window"].astype(str).unique())
    if missing_windows:
        missing = ", ".join(sorted(missing_windows))
        raise KeyError(
            f"Feature {RESOURCE_EIC_FEATURE!r} is missing for target window(s): {missing}"
        )

    return resource_rows.sort_values("target_window").reset_index(drop=True)


def outage_history_plot_data(feature_data: pd.DataFrame) -> pd.DataFrame:
    """Return plot rows for outage-history state features."""

    outage_rows = feature_data.loc[
        feature_data["feature"].isin(OUTAGE_HISTORY_FEATURES)
    ].copy()
    if outage_rows.empty:
        raise KeyError(
            "None of the configured outage-history features are present in the loaded SHAP files."
        )

    loaded_windows = set(feature_data["target_window"].astype(str).unique())
    available_features = set(outage_rows["feature"].astype(str).unique())
    missing_features = set(OUTAGE_HISTORY_FEATURES).difference(available_features)
    if missing_features:
        missing = ", ".join(sorted(missing_features))
        raise KeyError(
            f"Missing outage-history feature(s) in the loaded SHAP files: {missing}"
        )

    for feature in OUTAGE_HISTORY_FEATURES:
        feature_windows = set(
            outage_rows.loc[outage_rows["feature"] == feature, "target_window"]
            .astype(str)
            .unique()
        )
        missing_windows = loaded_windows.difference(feature_windows)
        if missing_windows:
            missing = ", ".join(sorted(missing_windows))
            raise KeyError(
                f"Feature {feature!r} is missing for target window(s): {missing}"
            )

    outage_rows["feature_label"] = outage_rows["feature"].map(
        OUTAGE_HISTORY_FEATURE_LABELS
    )
    outage_rows["feature"] = pd.Categorical(
        outage_rows["feature"], categories=OUTAGE_HISTORY_FEATURES, ordered=True
    )
    return outage_rows.sort_values(["feature", "target_window"]).reset_index(drop=True)


def _window_positions(frame: pd.DataFrame) -> list[int]:
    return [
        WINDOW_ORDER.index(str(window)) for window in frame["target_window"].astype(str)
    ]


def _configure_axis(ax: object) -> None:
    ax.grid(True, axis="y", color="#d4d4d8", alpha=0.72, linewidth=0.75)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlim(-0.45, len(WINDOW_ORDER) - 0.55)
    ax.set_xticks(range(len(WINDOW_ORDER)))
    ax.set_xticklabels([WINDOW_LABELS[window] for window in WINDOW_ORDER], rotation=0)
    ax.set_xlabel("Outage-start target window")
    ax.set_ylabel("Mean absolute SHAP value")


def save_resource_eic_plot(
    plot_data: pd.DataFrame, output_dir: Path
) -> tuple[Path, Path, Path]:
    """Save the resource_eic feature-importance plot and plot-data CSV."""

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "outage_start_resource_eic_feature_importance.csv"
    png_path = output_dir / "outage_start_resource_eic_feature_importance.png"
    pdf_path = output_dir / "outage_start_resource_eic_feature_importance.pdf"
    plot_data.to_csv(csv_path, index=False)

    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    _configure_axis(ax)
    x_values = _window_positions(plot_data)
    ax.plot(
        x_values,
        plot_data[IMPORTANCE_COLUMN],
        marker="o",
        markersize=5.8,
        linewidth=2.2,
        color="#0072B2",
        label="Resource EIC",
    )
    ax.plot(
        x_values,
        plot_data["target_mean_abs_shap"],
        marker="s",
        markersize=5.2,
        linewidth=1.8,
        linestyle="--",
        color="#6b7280",
        label="Mean across all features",
    )
    ax.set_title(
        "Resource EIC feature importance across outage-start targets",
        loc="left",
        pad=10,
    )
    ax.legend(loc="upper right", frameon=False)
    fig.tight_layout()
    fig.savefig(png_path, dpi=220, bbox_inches="tight")
    fig.savefig(pdf_path, bbox_inches="tight")
    plt.close(fig)
    return png_path, pdf_path, csv_path


def save_outage_history_plot(
    plot_data: pd.DataFrame, output_dir: Path
) -> tuple[Path, Path, Path]:
    """Save the outage-history feature-importance plot and plot-data CSV."""

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "outage_start_outage_history_feature_importance.csv"
    png_path = output_dir / "outage_start_outage_history_feature_importance.png"
    pdf_path = output_dir / "outage_start_outage_history_feature_importance.pdf"
    plot_data.to_csv(csv_path, index=False)

    fig, ax = plt.subplots(figsize=(10.8, 6.0))
    _configure_axis(ax)
    for feature in OUTAGE_HISTORY_FEATURES:
        feature_data = plot_data.loc[
            plot_data["feature"].astype(str) == feature
        ].sort_values("target_window")
        if feature_data.empty:
            continue
        ax.plot(
            _window_positions(feature_data),
            feature_data[IMPORTANCE_COLUMN],
            marker=OUTAGE_HISTORY_MARKERS[feature],
            markersize=5.2,
            linewidth=1.9,
            color=OUTAGE_HISTORY_COLORS[feature],
            label=OUTAGE_HISTORY_FEATURE_LABELS[feature],
        )

    ax.set_title(
        "Outage-history feature importance across outage-start targets",
        loc="left",
        pad=10,
    )
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, frameon=False)
    fig.tight_layout(rect=(0.0, 0.08, 1.0, 1.0))
    fig.savefig(png_path, dpi=220, bbox_inches="tight")
    fig.savefig(pdf_path, bbox_inches="tight")
    plt.close(fig)
    return png_path, pdf_path, csv_path


def save_plots(
    feature_data: pd.DataFrame, output_dir: Path
) -> tuple[tuple[Path, Path, Path], tuple[Path, Path, Path]]:
    """Save both requested feature-importance plots."""

    return (
        save_resource_eic_plot(resource_eic_plot_data(feature_data), output_dir),
        save_outage_history_plot(outage_history_plot_data(feature_data), output_dir),
    )


def main() -> None:
    """Generate outage-start feature-importance plots."""

    args = parse_args()
    information_set = validate_information_set(args.information_set)
    runs_root = (
        args.runs_root
        if args.runs_root is not None
        else MODEL_OUTPUT_ROOT / information_set / "runs"
    )
    output_dir = (
        args.output_dir
        if args.output_dir is not None
        else aggregate_summary_output_dir(
            runs_root.parent, "outage_start_feature_importance"
        )
        / args.model_family
        / args.model_profile
        / args.split_strategy
        / args.run_variant
    )
    feature_data = load_feature_importance_grid(
        runs_root,
        model_family=args.model_family,
        model_profile=args.model_profile,
        split_strategy=args.split_strategy,
        run_variant=args.run_variant,
        require_complete=not args.allow_missing_targets,
    )
    resource_outputs, outage_outputs = save_plots(feature_data, output_dir)
    for path in (*resource_outputs, *outage_outputs):
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
