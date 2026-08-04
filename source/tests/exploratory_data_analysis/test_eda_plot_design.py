from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from matplotlib.colors import SymLogNorm

from exploratory_data_analysis.associations.water_level_outages import quantile_rates
from exploratory_data_analysis.overview import descriptive_statistics
from exploratory_data_analysis.overview import multivariate_patterns


def _monthly_quantile_rates() -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    months = pd.period_range("2016-01", "2025-12", freq="M").astype(str)
    for level_index, quantile_level in enumerate(quantile_rates.QUANTILE_LEVELS):
        for month_index, month in enumerate(months):
            for status_index, business_type in enumerate(
                quantile_rates.OUTAGE_TYPES
            ):
                for quantile_index, quantile_class in enumerate(("p10", "p90")):
                    rows.append(
                        {
                            "month": month,
                            "quantile_level": quantile_level,
                            "business_type": business_type,
                            "quantile_class": quantile_class,
                            "quantile_order": quantile_index,
                            "outage_rate_per_1000_intervals": (
                                1.0
                                + level_index
                                + status_index
                                + quantile_index
                                + month_index / 100.0
                            ),
                        }
                    )
    return pd.DataFrame(rows)


def test_monthly_quantile_heatmaps_use_status_facets_and_sparse_year_ticks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_close = quantile_rates.plt.close
    rendered: list[object] = []
    monkeypatch.setattr(quantile_rates.plt, "close", rendered.append)

    quantile_rates.plot_monthly_rate_heatmaps(_monthly_quantile_rates(), tmp_path)

    assert len(rendered) == 2
    assert {
        path.name for path in tmp_path.glob("monthly_outage_rates_*.png")
    } == set(quantile_rates.MONTHLY_HEATMAP_FILENAMES.values())
    for figure in rendered:
        assert figure._suptitle is not None
        title = figure._suptitle.get_text()
        assert "monthly_q" not in title
        assert "overall_q" not in title
        assert "shared color scale" in title.lower()
        main_axes = figure.axes[: len(quantile_rates.OUTAGE_TYPES)]
        assert [axis.get_title() for axis in main_axes] == quantile_rates.OUTAGE_TYPES
        assert [tick.get_text() for tick in main_axes[0].get_yticklabels()] == [
            str(year) for year in range(2016, 2026)
        ]
        original_close(figure)


def test_feature_contrast_color_scale_does_not_clip_large_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frame = pd.DataFrame(
        {
            "outage_status": descriptive_statistics.OUTAGE_TYPES,
            "feature_label": ["Feature A", "Feature A"],
            "standardized_mean_difference": [10.5, -0.25],
        }
    )
    original_close = descriptive_statistics.plt.close
    rendered: list[object] = []
    monkeypatch.setattr(descriptive_statistics, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(descriptive_statistics.plt, "close", rendered.append)

    descriptive_statistics.plot_feature_contrast(frame)

    assert len(rendered) == 1
    figure = rendered[0]
    image = figure.axes[0].images[0]
    assert isinstance(image.norm, SymLogNorm)
    assert image.norm.vmax == pytest.approx(10.5)
    assert image.norm.vmin == pytest.approx(-10.5)
    assert "full observed range" in figure.axes[0].get_title().lower()
    assert "symmetric log" in figure.axes[1].get_ylabel().lower()
    assert (tmp_path / "feature_contrast_vs_no_outage.png").is_file()
    original_close(figure)


def _seasonality_rates() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "month": month,
                "hour": hour,
                "outage_status": outage_type,
                "rate_per_1000_intervals": (10.0 if status_index == 0 else 2.0)
                + month / 10.0
                + hour / 100.0,
            }
            for status_index, outage_type in enumerate(
                multivariate_patterns.OUTAGE_TYPES
            )
            for month in range(1, 13)
            for hour in range(24)
        ]
    )


def test_seasonality_statuses_share_one_faceted_color_scale(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_close = multivariate_patterns.plt.close
    rendered: list[object] = []
    monkeypatch.setattr(multivariate_patterns, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(multivariate_patterns.plt, "close", rendered.append)

    multivariate_patterns.plot_month_hour_heatmaps(_seasonality_rates())

    assert len(rendered) == 1
    figure = rendered[0]
    main_axes = figure.axes[: len(multivariate_patterns.OUTAGE_TYPES)]
    assert [axis.get_title() for axis in main_axes] == (
        multivariate_patterns.OUTAGE_TYPES
    )
    limits = [
        (axis.images[0].norm.vmin, axis.images[0].norm.vmax) for axis in main_axes
    ]
    assert limits[0] == limits[1]
    assert "same color scale" in figure._suptitle.get_text().lower()
    assert (tmp_path / "seasonality_month_hour_rates_by_status.png").is_file()
    assert not list(tmp_path.glob("seasonality_month_hour_rate_*.png"))
    original_close(figure)


def _stress_rates(*, start: bool) -> pd.DataFrame:
    value_column = (
        "new_unplanned_outage_start_rate_per_1000"
        if start
        else "unplanned_outage_rate_per_1000"
    )
    return pd.DataFrame(
        {
            "river_rank_bin_start": [0, 10, 20],
            "temperature_bin_start": [-5, 0, 5],
            "total_intervals": [10_000, 12_000, 11_000],
            value_column: [0.2, 0.6, 1.2] if start else [5.0, 12.0, 20.0],
        }
    )


def test_stress_outcomes_share_a_figure_but_keep_explicit_separate_scales(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_close = multivariate_patterns.plt.close
    rendered: list[object] = []
    monkeypatch.setattr(multivariate_patterns, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(multivariate_patterns.plt, "close", rendered.append)

    multivariate_patterns.plot_stress_heatmaps(
        _stress_rates(start=False),
        _stress_rates(start=True),
    )

    assert len(rendered) == 1
    figure = rendered[0]
    main_axes = figure.axes[:2]
    assert len(main_axes[0].texts) == 0
    assert len(main_axes[1].texts) == 0
    assert main_axes[0].images[0].norm.vmax == pytest.approx(20.0)
    assert main_axes[1].images[0].norm.vmax == pytest.approx(1.2)
    assert "separate scales" in figure._suptitle.get_text().lower()
    colorbar_labels = {axis.get_ylabel() for axis in figure.axes[2:]}
    assert colorbar_labels == {
        "Active hours per 1000 observed plant-hours",
        "New starts per 1000 eligible plant-hours",
    }
    assert (tmp_path / "stress_heatmaps_unplanned_status_and_starts.png").is_file()
    original_close(figure)
