"""CSV, figure, and Markdown reporting for input missingness."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from exploratory_data_analysis.common import DEFAULT_MIN_ANALYSIS_YEAR
from exploratory_data_analysis.data_quality.input_missingness.contracts import (
    OUTPUT_LAYOUT,
)
from exploratory_data_analysis.output_contract import EdaOutputLayout


TABLE_FILENAMES: dict[str, str] = {
    "central_columns": "central_input_column_missingness.csv",
    "central_families": "central_input_family_missingness_by_year.csv",
    "central_resources": "central_input_family_missingness_by_resource.csv",
    "native_sources": "native_source_column_missingness.csv",
    "model_completeness": "model_table_completeness.csv",
    "model_features": "model_feature_missingness.csv",
}

INFORMATION_SET_LABELS: dict[str, str] = {
    "known_at_t": "Known at prediction time",
    "known_futures": "Known futures",
}
MODEL_TYPE_LABELS: dict[str, str] = {
    "baseline": "Baseline",
    "smard": "SMARD",
}


def write_tables(
    tables: Mapping[str, pd.DataFrame],
    *,
    layout: EdaOutputLayout = OUTPUT_LAYOUT,
) -> None:
    """Write all available tidy analysis tables as CSV."""

    layout.tables.mkdir(parents=True, exist_ok=True)
    for name, filename in TABLE_FILENAMES.items():
        frame = tables.get(name, pd.DataFrame())
        frame.to_csv(layout.tables / filename, index=False)


def _annotate_heatmap(ax: plt.Axes, values: np.ndarray) -> None:
    for row_index in range(values.shape[0]):
        for column_index in range(values.shape[1]):
            value = values[row_index, column_index]
            if not np.isfinite(value):
                label = "–"
            elif 0 < abs(value) < 0.1:
                label = f"{value:.3f}"
            elif 0 < abs(value) < 1:
                label = f"{value:.2f}"
            else:
                label = f"{value:.1f}"
            color = "white" if np.isfinite(value) and value >= 55 else "black"
            ax.text(
                column_index,
                row_index,
                label,
                ha="center",
                va="center",
                fontsize=7,
                color=color,
            )


def plot_central_family_heatmap(
    family_missingness: pd.DataFrame,
    *,
    layout: EdaOutputLayout = OUTPUT_LAYOUT,
) -> Path | None:
    """Plot joined-input missingness by family and analysis year."""

    yearly = family_missingness.loc[
        family_missingness.get("scope", pd.Series(dtype="string")) == "year"
    ].copy()
    if yearly.empty:
        return None

    matrix = yearly.pivot(
        index="family_label",
        columns="analysis_year",
        values="rows_with_any_missing_percent",
    ).sort_index()
    values = matrix.to_numpy(dtype=float)
    masked = np.ma.masked_invalid(values)

    fig, ax = plt.subplots(
        figsize=(max(10.0, 0.8 * len(matrix.columns)), max(6.0, 0.42 * len(matrix)))
    )
    image = ax.imshow(masked, aspect="auto", cmap="YlOrRd", vmin=0, vmax=100)
    ax.set_xticks(np.arange(len(matrix.columns)))
    ax.set_xticklabels([str(int(year)) for year in matrix.columns])
    ax.set_yticks(np.arange(len(matrix.index)))
    ax.set_yticklabels(matrix.index)
    ax.set_xlabel("Analysis year (Europe/Berlin)")
    ax.set_ylabel("Joined input family")
    ax.set_title("Rows with at least one missing field in each input family [%]")
    _annotate_heatmap(ax, values)
    colorbar = fig.colorbar(image, ax=ax, pad=0.02)
    colorbar.set_label("Rows with any missing field [%]")
    fig.tight_layout()
    output_path = layout.figures / "central_input_family_missingness_by_year.png"
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return output_path


def plot_model_completeness(
    completeness: pd.DataFrame,
    *,
    layout: EdaOutputLayout = OUTPUT_LAYOUT,
) -> Path | None:
    """Plot the share of rows containing any missing fixed feature."""

    if completeness.empty:
        return None
    overall = completeness.loc[completeness["scope"] == "overall"].copy()
    if overall.empty:
        return None
    overall = overall.sort_values(
        "rows_with_any_missing_feature_percent", ascending=True
    )

    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    bars = ax.barh(
        overall["dataset"],
        overall["rows_with_any_missing_feature_percent"],
        color="#d95f02",
    )
    ax.set_xlim(0, 100)
    ax.set_xlabel("Rows with at least one missing fixed feature [%]")
    ax.set_ylabel("Model input table")
    ax.set_title("Complete-case coverage of fixed model feature contracts")
    ax.grid(axis="x", alpha=0.25)
    for bar, value in zip(
        bars,
        overall["rows_with_any_missing_feature_percent"],
        strict=True,
    ):
        ax.text(
            min(float(value) + 1.0, 99.0),
            bar.get_y() + bar.get_height() / 2,
            f"{float(value):.2f}%",
            va="center",
            ha="left" if float(value) < 96 else "right",
            fontsize=9,
        )
    fig.tight_layout()
    output_path = layout.figures / "model_table_rows_with_missing_features.png"
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return output_path


def _with_model_dimensions(feature_missingness: pd.DataFrame) -> pd.DataFrame:
    result = feature_missingness.copy()
    dataset = result["dataset"].astype("string")
    if "model_type" not in result:
        result["model_type"] = dataset.str.rsplit("_", n=1).str[-1]
    if "information_set" not in result:
        result["information_set"] = dataset.str.rsplit("_", n=1).str[0]
    return result


def _prepare_model_feature_panels(
    feature_missingness: pd.DataFrame,
    *,
    top_n: int = 12,
) -> list[tuple[str, pd.DataFrame]]:
    """Separate shared feature gaps from information-set-specific gaps."""

    if feature_missingness.empty:
        return []
    overall = feature_missingness.loc[
        feature_missingness["scope"] == "overall"
    ].copy()
    if overall.empty:
        return []
    overall = _with_model_dimensions(overall)
    overall["missing_percent"] = pd.to_numeric(
        overall["missing_percent"], errors="coerce"
    )
    overall["missing_count"] = pd.to_numeric(
        overall["missing_count"], errors="coerce"
    ).fillna(0)

    panels: list[tuple[str, pd.DataFrame]] = []
    model_types = list(dict.fromkeys(overall["model_type"].astype(str)))
    for model_type in model_types:
        model_rows = overall.loc[
            overall["model_type"].astype(str) == model_type
        ].copy()
        information_sets = list(
            dict.fromkeys(model_rows["information_set"].astype(str))
        )
        model_label = MODEL_TYPE_LABELS.get(
            model_type, model_type.replace("_", " ").title()
        )

        if len(information_sets) < 2:
            subset = (
                model_rows.loc[model_rows["missing_count"] > 0]
                .nlargest(top_n, "missing_percent")
                .sort_values("missing_percent", ascending=True)
                .assign(display_label=lambda frame: frame["column"].astype(str))
            )
            if not subset.empty:
                panels.append((f"{model_label} model", subset))
            continue

        feature_sets = [
            set(
                model_rows.loc[
                    model_rows["information_set"].astype(str) == information_set,
                    "column",
                ].astype(str)
            )
            for information_set in information_sets
        ]
        shared_features = set.intersection(*feature_sets)
        shared_rows = model_rows.loc[
            model_rows["column"].astype(str).isin(shared_features)
        ].copy()
        rate_spread = shared_rows.groupby("column", sort=False)[
            "missing_percent"
        ].agg(lambda values: float(values.max() - values.min()))
        equal_shared_features = set(
            rate_spread.loc[np.isclose(rate_spread, 0.0, atol=1e-6)].index.astype(
                str
            )
        )

        shared_subset = (
            shared_rows.loc[
                shared_rows["column"].astype(str).isin(equal_shared_features)
                & (shared_rows["missing_count"] > 0)
            ]
            .drop_duplicates(subset=["column"])
            .nlargest(top_n, "missing_percent")
            .sort_values("missing_percent", ascending=True)
            .assign(display_label=lambda frame: frame["column"].astype(str))
        )
        if not shared_subset.empty:
            panels.append(
                (
                    f"{model_label} model · shared by both information sets",
                    shared_subset,
                )
            )

        specific_rows = model_rows.loc[
            ~model_rows["column"].astype(str).isin(equal_shared_features)
            & (model_rows["missing_count"] > 0)
        ].copy()
        if not specific_rows.empty:
            specific_rows["display_label"] = specific_rows.apply(
                lambda row: (
                    INFORMATION_SET_LABELS.get(
                        str(row["information_set"]),
                        str(row["information_set"]).replace("_", " ").title(),
                    )
                    + " · "
                    + str(row["column"])
                ),
                axis=1,
            )
            selected_features = (
                specific_rows.groupby("column", sort=False)["missing_percent"]
                .max()
                .nlargest(top_n)
                .index
            )
            specific_subset = specific_rows.loc[
                specific_rows["column"].isin(selected_features)
            ].sort_values(["missing_percent", "column"], ascending=[True, True])
            panels.append(
                (
                    f"{model_label} model · additional or differing features",
                    specific_subset,
                )
            )

    return panels


def plot_top_model_features(
    feature_missingness: pd.DataFrame,
    *,
    layout: EdaOutputLayout = OUTPUT_LAYOUT,
) -> Path | None:
    """Plot shared feature gaps once and information-set-specific gaps separately."""

    panels = _prepare_model_feature_panels(feature_missingness)
    if not panels:
        return None

    column_count = min(2, len(panels))
    row_count = int(np.ceil(len(panels) / column_count))
    row_height = max(5.0, 0.34 * max(len(panel) for _title, panel in panels))
    fig, axes = plt.subplots(
        row_count,
        column_count,
        figsize=(9.5 * column_count, row_height * row_count + 0.4),
        squeeze=False,
    )
    flat_axes = axes.ravel()
    for axis, (title, subset) in zip(flat_axes, panels, strict=False):
        bars = axis.barh(
            subset["display_label"], subset["missing_percent"], color="#7570b3"
        )
        upper_limit = min(
            100.0,
            max(5.0, float(subset["missing_percent"].max()) * 1.28),
        )
        axis.set_xlim(0, upper_limit)
        axis.set_title(title, fontsize=11)
        axis.set_xlabel("Missing values [%]")
        axis.grid(axis="x", alpha=0.25)
        axis.tick_params(axis="y", labelsize=7.5)
        for bar, value in zip(bars, subset["missing_percent"], strict=True):
            axis.text(
                min(float(value) + upper_limit * 0.012, upper_limit * 0.985),
                bar.get_y() + bar.get_height() / 2,
                f"{float(value):.3f}%",
                va="center",
                ha="left" if float(value) < upper_limit * 0.94 else "right",
                fontsize=7,
            )
    for axis in flat_axes[len(panels) :]:
        axis.set_visible(False)
    fig.suptitle(
        "Most incomplete fixed model features without information-set duplicates",
        fontsize=14,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    output_path = layout.figures / "top_missing_model_features.png"
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return output_path


def _aggregate_native_source_nulls(
    native_missingness: pd.DataFrame,
) -> pd.DataFrame:
    """Aggregate native null counts while retaining column detail in source tables."""

    if native_missingness.empty:
        return pd.DataFrame()
    overall = native_missingness.loc[
        (native_missingness["scope"] == "overall")
        & (native_missingness["column_role"] == "input value")
    ].copy()
    if overall.empty:
        return pd.DataFrame()
    overall["missing_count"] = pd.to_numeric(
        overall["missing_count"], errors="coerce"
    ).fillna(0)
    overall["row_count"] = pd.to_numeric(
        overall["row_count"], errors="coerce"
    ).fillna(0)
    overall["has_explicit_null"] = overall["missing_count"] > 0
    summary = (
        overall.groupby("family_label", sort=False, as_index=False)
        .agg(
            audited_fields=("column", "nunique"),
            incomplete_fields=("has_explicit_null", "sum"),
            missing_field_cells=("missing_count", "sum"),
            audited_field_cells=("row_count", "sum"),
        )
        .loc[lambda frame: frame["incomplete_fields"] > 0]
        .copy()
    )
    if summary.empty:
        return summary
    summary["incomplete_field_percent"] = (
        summary["incomplete_fields"] / summary["audited_fields"] * 100.0
    )
    summary["explicit_null_cell_percent"] = np.divide(
        summary["missing_field_cells"] * 100.0,
        summary["audited_field_cells"],
        out=np.full(len(summary), np.nan, dtype=float),
        where=summary["audited_field_cells"].to_numpy(dtype=float) > 0,
    )
    return summary.sort_values("explicit_null_cell_percent", ascending=True)


def plot_native_source_nulls(
    native_missingness: pd.DataFrame,
    *,
    layout: EdaOutputLayout = OUTPUT_LAYOUT,
) -> Path | None:
    """Plot source-family summaries of explicit nulls in present native rows."""

    summary = _aggregate_native_source_nulls(native_missingness)
    if summary.empty:
        return None

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(16.0, max(5.5, 0.55 * len(summary))),
        sharey=True,
    )
    y_positions = np.arange(len(summary))
    field_bars = axes[0].barh(
        y_positions,
        summary["incomplete_field_percent"],
        color="#1b9e77",
    )
    cell_values = summary["explicit_null_cell_percent"].to_numpy(dtype=float)
    finite_positive = cell_values[np.isfinite(cell_values) & (cell_values > 0)]
    axes[1].scatter(
        cell_values,
        y_positions,
        color="#d95f02",
        s=58,
        zorder=3,
    )
    axes[0].set_title("Fields containing at least one explicit NULL")
    axes[0].set_xlabel("Share of audited input fields [%]")
    axes[0].set_ylabel("Native source family")
    axes[0].set_yticks(y_positions)
    axes[0].set_yticklabels(summary["family_label"])
    axes[0].set_xlim(0, 108)
    axes[0].grid(axis="x", alpha=0.25)
    axes[1].set_title("Explicit NULL rate across all audited field cells")
    axes[1].set_xlabel("Explicit NULL field cells [%; logarithmic scale]")
    if finite_positive.size:
        axes[1].set_xscale("log")
        axes[1].set_xlim(
            float(finite_positive.min()) * 0.55,
            min(120.0, float(finite_positive.max()) * 1.65),
        )
    axes[1].grid(axis="x", which="major", alpha=0.25)
    axes[1].grid(axis="x", which="minor", alpha=0.08)
    for axis in axes:
        axis.tick_params(axis="y", labelsize=8)
    for bar, incomplete, audited in zip(
        field_bars,
        summary["incomplete_fields"],
        summary["audited_fields"],
        strict=True,
    ):
        value = bar.get_width()
        axes[0].text(
            value - 1.0 if value >= 96 else value + 0.8,
            bar.get_y() + bar.get_height() / 2,
            f"{int(incomplete)} / {int(audited)}",
            va="center",
            ha="right" if value >= 96 else "left",
            fontsize=8,
            color="white" if value >= 96 else "black",
        )
    for y_position, value in zip(
        y_positions, summary["explicit_null_cell_percent"], strict=True
    ):
        label = (
            f"{float(value):.4f}%"
            if 0 < float(value) < 0.01
            else f"{float(value):.3f}%"
        )
        axes[1].text(
            float(value) * 1.10,
            y_position,
            label,
            va="center",
            ha="left",
            fontsize=8,
        )
    fig.suptitle(
        "Explicit NULLs in native source rows, aggregated by source family",
        fontsize=14,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    output_path = layout.figures / "native_source_explicit_nulls.png"
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return output_path


def _format_int(value: object) -> str:
    if pd.isna(value):
        return "n/a"
    return f"{int(value):,}"


def _format_percent(value: object) -> str:
    if pd.isna(value):
        return "n/a"
    return f"{float(value):.3f}%"


def write_markdown_summary(
    tables: Mapping[str, pd.DataFrame],
    *,
    max_analysis_year: int,
    layout: EdaOutputLayout = OUTPUT_LAYOUT,
) -> Path:
    """Write a thesis-oriented index and compact results summary."""

    central_families = tables.get("central_families", pd.DataFrame())
    central_resources = tables.get("central_resources", pd.DataFrame())
    native_sources = tables.get("native_sources", pd.DataFrame())
    model_completeness = tables.get("model_completeness", pd.DataFrame())
    model_features = tables.get("model_features", pd.DataFrame())

    lines = [
        "# Input Missingness EDA",
        "",
        (
            f"Panel analyses cover Europe/Berlin calendar years "
            f"{DEFAULT_MIN_ANALYSIS_YEAR}--{max_analysis_year} and require "
            "`is_observed_study_hour = true`; the 2015 history warm-up is "
            "excluded. Native-source audits retain their separately scoped "
            "source history through the same upper cutoff."
        ),
        "",
        "## Method",
        "",
        "- Native-source nulls count explicit SQL `NULL` values only among rows that exist in each documented input relation.",
        "- Joined-family missingness is measured on `analytics.timeseries`. `Fully missing` means that every audited field of a family is null after the join; this is a coverage signal, but it cannot by itself prove that no native row existed.",
        "- Model-table completeness uses the fixed feature contracts of the four final `ml` model views. Each view requires 8,760 preceding outage-history support hours and enforces target/profile guards; the 2015 support rows are not model rows. This does not assert complete-case feature rows.",
        "- Percentages are descriptive data-quality results and do not establish causal relationships.",
        "",
        "## Model Input Tables",
        "",
    ]

    overall_models = model_completeness.loc[
        model_completeness.get("scope", pd.Series(dtype="string")) == "overall"
    ]
    if overall_models.empty:
        lines.append("- Full model-table completeness audit was not run.")
    else:
        for row in overall_models.itertuples(index=False):
            lines.append(
                f"- `{row.relation}`: {_format_int(row.row_count)} rows, "
                f"{_format_int(row.feature_count)} fixed features, "
                f"{_format_percent(row.rows_with_any_missing_feature_percent)} "
                "of rows contain at least one missing feature."
            )
    lines.extend(["", "## Dominant Fixed-Feature Gaps", ""])

    overall_features = model_features.loc[
        model_features.get("scope", pd.Series(dtype="string")) == "overall"
    ].copy()
    if overall_features.empty or overall_models.empty:
        lines.append("- Exact per-feature model missingness was not audited.")
    else:
        for model_row in overall_models.itertuples(index=False):
            dataset_features = overall_features.loc[
                (overall_features["dataset"] == model_row.dataset)
                & (overall_features["missing_count"] > 0)
            ]
            missing_feature_count = len(dataset_features)
            if dataset_features.empty:
                largest_description = "none"
            else:
                largest = dataset_features.nlargest(3, "missing_percent")
                largest_description = "; ".join(
                    f"`{row.column}` ({_format_percent(row.missing_percent)})"
                    for row in largest.itertuples(index=False)
                )
            lines.append(
                f"- `{model_row.relation}`: {_format_int(missing_feature_count)} / "
                f"{_format_int(model_row.feature_count)} fixed feature columns contain "
                f"nulls; largest shares: {largest_description}."
            )

    lines.extend(["", "## Joined Input Families", ""])

    overall_families = central_families.loc[
        central_families.get("scope", pd.Series(dtype="string")) == "overall"
    ]
    yearly_families = central_families.loc[
        central_families.get("scope", pd.Series(dtype="string")) == "year"
    ]
    if not overall_families.empty:
        row_count = overall_families.iloc[0]["row_count"]
        year_values = pd.to_numeric(
            yearly_families.get("analysis_year", pd.Series(dtype="float64")),
            errors="coerce",
        ).dropna()
        resource_count = central_resources.get(
            "resource_eic", pd.Series(dtype="string")
        ).nunique()
        scope_parts = [f"{_format_int(row_count)} resource-hour rows"]
        if resource_count:
            scope_parts.append(f"{_format_int(resource_count)} resources")
        if not year_values.empty:
            scope_parts.append(
                f"calendar years {int(year_values.min())}–{int(year_values.max())}"
            )
        lines.append(f"Audited population: {', '.join(scope_parts)}.")
        lines.append("")
    reported_family_count = 0
    for row in overall_families.sort_values(
        "rows_with_any_missing_percent", ascending=False
    ).itertuples(index=False):
        if int(row.rows_with_any_missing) == 0:
            continue
        reported_family_count += 1
        lines.append(
            f"- {row.family_label}: "
            f"{_format_percent(row.rows_with_any_missing_percent)} with any missing field; "
            f"{_format_percent(row.fully_missing_percent)} with all audited family fields missing."
        )
    if reported_family_count == 0:
        lines.append("- No joined input-family missings were found.")

    lines.extend(["", "## Explicit Native-Row NULLs", ""])
    native_overall = native_sources.loc[
        (native_sources.get("scope", pd.Series(dtype="string")) == "overall")
        & (native_sources.get("missing_count", pd.Series(dtype="int64")) > 0)
    ].copy()
    if native_overall.empty:
        lines.append(
            "- No explicit native-row nulls were found, or the native audit was skipped."
        )
    else:
        native_overall = native_overall.sort_values(
            ["missing_percent", "family_label", "column"],
            ascending=[False, True, True],
        )
        for row in native_overall.itertuples(index=False):
            lines.append(
                f"- `{row.source_relation}.{row.column}` ({row.column_role}): "
                f"{_format_int(row.missing_count)} / {_format_int(row.row_count)} "
                f"({_format_percent(row.missing_percent)})."
            )

    lines.extend(
        [
            "",
            "## Documented Interpretation Boundaries",
            "",
            "- The ENTSO-E day-ahead source preserves 96 missing wind-offshore quarter-hours on 2015-01-04; the derived residual load remains null for those rows.",
            "- Historical week-ahead source days missing in 2015, 2016, and 2019 remain absent rather than being imputed.",
            "- Synthetic historical weather deliberately leaves weather codes and selected unmodelled daily targets null; `analytics.timeseries` reconstructs the documented daily aggregates from hourly values.",
        ]
    )
    weather_code_features = overall_features.loc[
        overall_features.get("column", pd.Series(dtype="string"))
        .astype("string")
        .str.contains("weather_code", na=False)
    ]
    if not weather_code_features.empty and (
        weather_code_features["missing_count"] == 0
    ).all():
        lines.append(
            "- The current model views source their `hourly_weather_code` contract "
            "from observed analytics weather. The exact feature audit therefore "
            "reports no missing weather-code values despite the synthetic "
            "forecast-code nulls."
        )
    lines.extend(
        [
            "- Lifecycle shutdown and decommissioning fields are optional eligibility/audit metadata, not fixed model predictors; null values can represent active resources rather than an unknown measurement.",
            "- SMARD rows exist only for accepted resource matches and complete four-quarter UTC source hours. The baseline model tables do not require SMARD coverage.",
        ]
    )
    smard_features = overall_features.loc[
        overall_features.get("column", pd.Series(dtype="string"))
        .astype("string")
        .str.startswith("smard_", na=False)
    ]
    if not smard_features.empty and (smard_features["missing_count"] == 0).all():
        lines.append(
            "- All audited `smard_*` columns in the two SMARD-enhanced fixed "
            "model contracts are complete after that profile guard."
        )
    lines.extend(
        [
            "- The companion `data_quality/nrv_missingness` analysis aligns source intervals to model hour-end timestamps, classifies incomplete source hours, and separately audits autumn DST timestamps rejected by the legacy parser; the production importer normalizes these timestamps.",
            "- Logistic preprocessing learns training-set means for numeric imputation and adds an unscaled missing indicator for every numeric input that is incomplete in the fitting block, plus an explicit missing dummy for every active categorical input. Unknown non-empty categories remain all-zero with a zero missing dummy; LightGBM retains native numeric and categorical missing values. No category is inferred. This EDA reports the pre-imputation database inputs.",
            "",
            "## Output Files",
            "",
            "- CSV tables in `tables/` contain the exact counts intended for thesis tables and reproducibility checks; the native-source table retains every complete source-column name.",
            "- PNG files in `figures/` visualize annual family coverage, model-table completeness, source-family-level native nulls, and shared versus information-set-specific fixed-feature gaps.",
        ]
    )
    if model_features.empty:
        lines.extend(
            [
                "- The per-feature model audit was skipped; `model_feature_missingness.csv` is empty.",
            ]
        )
    lines.append("")

    output_path = layout.reports / "input_missingness_summary.md"
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def write_reports(
    tables: Mapping[str, pd.DataFrame],
    *,
    max_analysis_year: int,
    layout: EdaOutputLayout = OUTPUT_LAYOUT,
) -> list[Path]:
    """Persist tables, figures, and the Markdown summary."""

    layout.prepare()
    write_tables(tables, layout=layout)
    outputs: list[Path] = []
    for plot_path in (
        plot_central_family_heatmap(tables["central_families"], layout=layout),
        plot_model_completeness(tables["model_completeness"], layout=layout),
        plot_top_model_features(tables["model_features"], layout=layout),
        plot_native_source_nulls(tables["native_sources"], layout=layout),
    ):
        if plot_path is not None:
            outputs.append(plot_path)
    outputs.append(
        write_markdown_summary(
            tables,
            max_analysis_year=max_analysis_year,
            layout=layout,
        )
    )
    return outputs
