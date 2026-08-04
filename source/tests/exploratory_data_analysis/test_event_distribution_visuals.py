from __future__ import annotations

from pathlib import Path

from matplotlib.figure import Figure
import numpy as np
import pandas as pd
import pytest

from exploratory_data_analysis.outages import event_distribution


def _event_starts(counts: dict[tuple[int, int], int]) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    event_number = 0
    for (month, hour), count in counts.items():
        for _ in range(count):
            rows.append(
                {
                    "business_type": "Planned maintenance",
                    "m_rid": f"event-{event_number}",
                    "start_month": month,
                    "start_hour": hour,
                }
            )
            event_number += 1
    return pd.DataFrame(rows)


def test_duration_ecdf_keeps_the_full_tail_on_a_log_axis(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Figure] = {}

    def capture_close(figure: Figure) -> None:
        captured["figure"] = figure

    monkeypatch.setattr(event_distribution.plt, "close", capture_close)
    frame = pd.DataFrame(
        {
            "business_type": ["Planned maintenance"] * 6,
            "duration_hours": [0.25, 1.0, 2.0, 10.0, 100.0, 1_000.0],
        }
    )
    output_path = tmp_path / "duration_ecdf.png"

    event_distribution._plot_duration_ecdf(
        frame, "Planned maintenance", output_path
    )

    assert output_path.is_file()
    axis = captured["figure"].axes[0]
    ecdf_line = next(line for line in axis.lines if line.get_label() == "Empirical CDF")
    assert axis.get_xscale() == "log"
    assert axis.get_xlabel() == "Event duration [hours, logarithmic scale]"
    assert float(np.max(ecdf_line.get_xdata())) == 1_000.0
    assert float(ecdf_line.get_ydata()[-1]) == 100.0
    captured["figure"].clear()


def test_month_hour_start_interaction_removes_both_marginals() -> None:
    frame = _event_starts(
        {
            (1, 0): 20,
            (1, 1): 10,
            (2, 0): 10,
            (2, 1): 50,
        }
    )

    interaction = event_distribution._build_month_hour_start_interaction(
        frame, "Planned maintenance"
    ).set_index(["start_month", "start_hour"])

    assert len(interaction) == 12 * 24
    assert interaction.loc[(1, 0), "expected_event_starts"] == pytest.approx(10.0)
    assert interaction.loc[(1, 0), "pearson_residual"] == pytest.approx(
        (20.0 - 10.0) / np.sqrt(10.0)
    )
    assert interaction.loc[(1, 1), "expected_event_starts"] == pytest.approx(20.0)
    assert interaction.loc[(2, 0), "expected_event_starts"] == pytest.approx(20.0)
    assert interaction.loc[(2, 1), "expected_event_starts"] == pytest.approx(40.0)
    assert not interaction.loc[(3, 2), "has_sufficient_expected_count"]
    assert np.isnan(interaction.loc[(3, 2), "pearson_residual"])


def test_month_hour_interaction_plot_explains_metric_and_low_support(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Figure] = {}

    def capture_close(figure: Figure) -> None:
        captured["figure"] = figure

    monkeypatch.setattr(event_distribution.plt, "close", capture_close)
    interaction = event_distribution._build_month_hour_start_interaction(
        _event_starts({(1, 0): 20, (1, 1): 10, (2, 0): 10, (2, 1): 50}),
        "Planned maintenance",
    )
    output_path = tmp_path / "event_start_month_hour_interaction.png"

    event_distribution._plot_month_hour_start_interaction(
        interaction,
        "Planned maintenance",
        output_path,
    )

    assert output_path.is_file()
    figure = captured["figure"]
    plot_axis, colorbar_axis = figure.axes
    assert "Month and hour marginals removed" in plot_axis.get_title()
    assert colorbar_axis.get_ylabel().startswith("Pearson residual")
    assert any("expected count < 5" in text.get_text() for text in figure.texts)
    assert any("98th percentile" in text.get_text() for text in figure.texts)
    assert list(plot_axis.get_xticks()) == list(range(0, 24, 2))
    figure.clear()


def test_dimension_analysis_uses_new_duration_and_interaction_output_names(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(event_distribution, "OUTPUT_DIR", tmp_path / "figures")
    monkeypatch.setattr(event_distribution, "TABLES_DIR", tmp_path / "tables")
    monkeypatch.setattr(
        event_distribution,
        "_plot_bar_metric",
        lambda *_args, **_kwargs: None,
    )
    captured_paths: dict[str, Path] = {}
    monkeypatch.setattr(
        event_distribution,
        "_plot_duration_ecdf",
        lambda _frame, _outage_type, output_path: captured_paths.__setitem__(
            "duration", output_path
        ),
    )
    monkeypatch.setattr(
        event_distribution,
        "_plot_month_hour_start_interaction",
        lambda _frame, _outage_type, output_path: captured_paths.__setitem__(
            "interaction", output_path
        ),
    )
    frame = pd.DataFrame(
        {
            "business_type": ["Planned maintenance"],
            "m_rid": ["event-1"],
            "duration_hours": [1.0],
            "unavailable_mwh": [2.0],
            "start_year": [2020],
            "start_month": [1],
            "start_weekday": [2],
            "start_hour": [3],
        }
    )

    event_distribution._save_dimension_analysis(
        frame, outage_type="Planned maintenance"
    )

    assert captured_paths["duration"].name == "planned_maintenance_duration_ecdf.png"
    assert (
        captured_paths["interaction"].name
        == "planned_maintenance_event_start_month_hour_interaction.png"
    )
    assert (
        tmp_path
        / "tables"
        / "by_status"
        / "planned_maintenance"
        / "planned_maintenance_event_start_month_hour_interaction.csv"
    ).is_file()
