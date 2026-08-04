from __future__ import annotations

from pathlib import Path

from matplotlib.figure import Figure
import pandas as pd
import pytest

from exploratory_data_analysis.overview.class_imbalance import reporting
from exploratory_data_analysis.overview.class_imbalance.contracts import (
    NO_OUTAGE,
    ONGOING_PLANNED_LABEL,
    ONGOING_UNPLANNED_LABEL,
    PLANNED_CLASS_LABEL,
)


def test_new_outage_start_plot_uses_portrait_layout_and_thesis_ready_labels(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Figure] = {}

    def capture_close(figure: Figure) -> None:
        captured["figure"] = figure

    monkeypatch.setattr(reporting.plt, "close", capture_close)
    classes = (
        NO_OUTAGE,
        ONGOING_PLANNED_LABEL,
        ONGOING_UNPLANNED_LABEL,
        PLANNED_CLASS_LABEL,
        "Unplanned outage",
    )
    shares_by_class = {
        NO_OUTAGE: 80.0,
        ONGOING_PLANNED_LABEL: 12.0,
        ONGOING_UNPLANNED_LABEL: 7.5,
        PLANNED_CLASS_LABEL: 0.3,
        "Unplanned outage": 0.2,
    }
    rows = []
    for psr_type, resource_count in (("Large group", 12), ("Small group", 3)):
        for class_label in classes:
            share = shares_by_class[class_label]
            rows.append(
                {
                    "stage_key": "hourly_new_outage_starts",
                    "psr_type": psr_type,
                    "class_label": class_label,
                    "row_share_percent": share,
                    "observation_count": int(share * 1_000),
                    "psr_resource_count": resource_count,
                }
            )
    output_path = tmp_path / "outage_start_psr.png"
    title = (
        "Hourly outage-state distribution and incidence of new outage starts "
        "by PSR type"
    )

    reporting.plot_new_outage_start_psr_share(
        pd.DataFrame(rows),
        stage_key="hourly_new_outage_starts",
        output_path=output_path,
        title=title,
    )

    assert output_path.is_file()
    figure = captured["figure"]
    assert figure.get_figheight() > figure.get_figwidth()
    assert figure.axes[0].get_position().y0 > figure.axes[1].get_position().y1
    assert figure._suptitle is not None
    assert figure._suptitle.get_text() == title
    assert [axis.get_title() for axis in figure.axes] == [
        "Hourly state distribution",
        "New outage start rates",
    ]
    assert figure.axes[0].get_xlabel() == (
        "Share of resource-hours within PSR type [%]"
    )
    assert figure.axes[1].get_xlabel() == (
        "Share of resource-hours with a new outage start [%]"
    )
    full_legend = figure.axes[0].get_legend()
    zoom_legend = figure.axes[1].get_legend()
    assert full_legend is not None
    assert zoom_legend is not None
    assert [text.get_text() for text in full_legend.get_texts()] == [
        "No outage",
        "Ongoing planned outage",
        "Ongoing unplanned outage",
        "New planned outage start",
        "New unplanned outage start",
    ]
    assert [text.get_text() for text in zoom_legend.get_texts()] == [
        "New planned start",
        "New unplanned start",
    ]
    tick_labels = [tick.get_text() for tick in figure.axes[0].get_yticklabels()]
    assert any("Small group" in label and "3 units" in label for label in tick_labels)
    assert all("\u2020" not in label for label in tick_labels)
    assert all("EICs" not in label for label in tick_labels)
    zoom_tick_labels = [
        tick.get_text() for tick in figure.axes[1].get_yticklabels()
    ]
    assert zoom_tick_labels == ["Small group", "Large group"]
    assert all(
        "Small PSR groups" not in text.get_text() for text in figure.texts
    )
    figure.clear()
