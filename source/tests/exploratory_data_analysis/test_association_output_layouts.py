from __future__ import annotations

from collections.abc import Callable, Iterator
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from exploratory_data_analysis.associations.water_level_outages import quantile_rates
from exploratory_data_analysis.associations.water_level_outages import (
    rank_distribution,
)
from exploratory_data_analysis.timeseries.water_level import workflow as water_level


def _seed_previous_output(
    workflow_root: Path,
    *,
    workflow: str,
) -> tuple[Path, str]:
    layout = quantile_rates.EdaOutputLayout.for_root(
        workflow_root,
        domain="associations",
        workflow=workflow,
    )
    layout.prepare()
    previous_table = layout.tables / "previous_result.csv"
    previous_table.write_text("value\n1\n", encoding="utf-8")
    layout.finalize(generator=f"tests.previous_{workflow}")
    return previous_table, layout.manifest_path.read_text(encoding="utf-8")


def _quantile_counts(*, quantile_level: str, monthly: bool) -> pd.DataFrame:
    rows = []
    for business_type, count in (
        ("No outage", 90),
        ("Planned maintenance", 7),
        ("Unplanned outage", 3),
    ):
        row: dict[str, object] = {
            "quantile_level": quantile_level,
            "quantile_class": "q1",
            "business_type": business_type,
            "count": count,
        }
        if monthly:
            row["month"] = "2025-01"
        rows.append(row)
    return pd.DataFrame(rows)


def test_quantile_outputs_use_canonical_directories_and_compact_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow_root = tmp_path / "custom_quantile_root"
    monkeypatch.setattr(
        quantile_rates,
        "parse_args",
        lambda: SimpleNamespace(max_analysis_year=2025, output_dir=workflow_root),
    )
    monkeypatch.setattr(quantile_rates, "get_target_engine", object)
    monkeypatch.setattr(
        quantile_rates,
        "load_quantile_status_counts",
        lambda _engine, *, quantile_level, monthly, **_kwargs: _quantile_counts(
            quantile_level=quantile_level,
            monthly=monthly,
        ),
    )

    def fake_plot_quantile_outputs(
        *,
        rates_overall: pd.DataFrame,
        rates_monthly: pd.DataFrame,
        output_dir: Path,
    ) -> None:
        assert not rates_overall.empty
        assert not rates_monthly.empty
        (output_dir / "overall_outage_rate_monthly_q.png").write_bytes(b"figure")

    monkeypatch.setattr(
        quantile_rates,
        "plot_quantile_outputs",
        fake_plot_quantile_outputs,
    )

    quantile_rates.main()

    assert (workflow_root / "figures" / "overall_outage_rate_monthly_q.png").is_file()
    assert (workflow_root / "tables" / "quantile_outage_rates_overall.csv").is_file()
    summary_path = workflow_root / "metadata" / quantile_rates.SUMMARY_FILENAME
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert set(summary) == {
        "source_view",
        "study_population_filter",
        "min_analysis_year",
        "max_analysis_year",
        "row_counts",
    }
    assert summary_path.stat().st_size < 4_096
    assert (workflow_root / "metadata" / "quantile_types.json").is_file()
    assert not (workflow_root / "artefacts").exists()

    manifest = json.loads((workflow_root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == "associations"
    assert manifest["workflow"] == "water_level_quantile_rates"
    assert all(
        artifact["path"].split("/", maxsplit=1)[0]
        in {"figures", "tables", "reports", "metadata", "intermediates"}
        for artifact in manifest["artifacts"]
    )


def test_rank_distribution_outputs_use_figures_and_tables(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow_root = tmp_path / "custom_rank_root"
    counts = pd.DataFrame(
        {
            "business_type_normalized": ["No outage", "No outage"],
            "river_rank_percent": [0.0, 100.0],
            "interval_count": [10, 10],
        }
    )
    stats = pd.DataFrame(
        {
            "business_type_normalized": ["No outage"],
            "median_percent": [50.0],
        }
    )
    monkeypatch.setattr(
        rank_distribution,
        "parse_args",
        lambda: SimpleNamespace(max_analysis_year=2025, output_dir=workflow_root),
    )
    monkeypatch.setattr(
        rank_distribution,
        "load_distribution_inputs",
        lambda _max_analysis_year: (counts, stats),
    )

    def fake_run(
        _counts: pd.DataFrame,
        _stats: pd.DataFrame,
        output_dir: Path,
    ) -> None:
        (output_dir / rank_distribution.CDF_OUTPUT_NAME).write_bytes(b"figure")

    monkeypatch.setattr(rank_distribution, "run_cumulative_density_analysis", fake_run)

    rank_distribution.main()

    assert (workflow_root / "figures" / rank_distribution.CDF_OUTPUT_NAME).is_file()
    assert (workflow_root / "tables" / "river_level_rank_binned_counts.csv").is_file()
    assert (
        workflow_root / "tables" / "river_level_rank_distribution_stats.csv"
    ).is_file()
    assert not (workflow_root / "figures" / "water_level_rank_by_status.png").exists()
    manifest = json.loads((workflow_root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["workflow"] == "water_level_rank_distribution"


def test_quantile_loader_failure_preserves_previous_manifest_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow_root = tmp_path / "quantile"
    previous_table, previous_manifest = _seed_previous_output(
        workflow_root,
        workflow="water_level_quantile_rates",
    )
    monkeypatch.setattr(
        quantile_rates,
        "parse_args",
        lambda: SimpleNamespace(max_analysis_year=2025, output_dir=workflow_root),
    )
    monkeypatch.setattr(quantile_rates, "get_target_engine", object)

    def fail_load(*_args: object, **_kwargs: object) -> pd.DataFrame:
        raise RuntimeError("quantile load failed")

    monkeypatch.setattr(quantile_rates, "load_quantile_status_counts", fail_load)

    with pytest.raises(RuntimeError, match="quantile load failed"):
        quantile_rates.main()

    assert previous_table.read_text(encoding="utf-8") == "value\n1\n"
    assert (workflow_root / "manifest.json").read_text(
        encoding="utf-8"
    ) == previous_manifest


def test_rank_loader_failure_preserves_previous_manifest_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow_root = tmp_path / "rank"
    previous_table, previous_manifest = _seed_previous_output(
        workflow_root,
        workflow="water_level_rank_distribution",
    )
    monkeypatch.setattr(
        rank_distribution,
        "parse_args",
        lambda: SimpleNamespace(max_analysis_year=2025, output_dir=workflow_root),
    )

    def fail_load(_max_analysis_year: int) -> tuple[pd.DataFrame, pd.DataFrame]:
        raise RuntimeError("rank load failed")

    monkeypatch.setattr(rank_distribution, "load_distribution_inputs", fail_load)

    with pytest.raises(RuntimeError, match="rank load failed"):
        rank_distribution.main()

    assert previous_table.read_text(encoding="utf-8") == "value\n1\n"
    assert (workflow_root / "manifest.json").read_text(
        encoding="utf-8"
    ) == previous_manifest


@pytest.mark.parametrize(
    ("module", "workflow"),
    [
        (quantile_rates, "water_level_quantile_rates"),
        (rank_distribution, "water_level_rank_distribution"),
    ],
)
def test_no_data_run_replaces_previous_manifest_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    module: object,
    workflow: str,
) -> None:
    workflow_root = tmp_path / workflow
    previous_table, _previous_manifest = _seed_previous_output(
        workflow_root,
        workflow=workflow,
    )
    monkeypatch.setattr(
        module,
        "parse_args",
        lambda: SimpleNamespace(max_analysis_year=2025, output_dir=workflow_root),
    )
    if module is quantile_rates:
        monkeypatch.setattr(quantile_rates, "get_target_engine", object)
        monkeypatch.setattr(
            quantile_rates,
            "load_quantile_status_counts",
            lambda *_args, **_kwargs: pd.DataFrame(),
        )
    else:
        monkeypatch.setattr(
            rank_distribution,
            "load_distribution_inputs",
            lambda _max_analysis_year: (pd.DataFrame(), pd.DataFrame()),
        )

    module.main()

    assert not previous_table.exists()
    manifest = json.loads(
        (workflow_root / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["metadata"]["status"] == "no_data"


def test_water_level_timeseries_are_grouped_below_safe_resource_directories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow_root = tmp_path / "custom_timeseries_root"
    frame = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(["2025-01-01"]),
            "water_level": [100.0],
            "business_type_normalized": ["No outage"],
        }
    )
    monkeypatch.setattr(
        water_level,
        "parse_args",
        lambda: SimpleNamespace(max_analysis_year=2025, output_dir=workflow_root),
    )
    monkeypatch.setattr(
        water_level,
        "iter_resource_timeseries_data",
        lambda **_kwargs: iter([("../unsafe/EIC", "Plant", frame)]),
    )

    def write_named(
        name: str,
    ) -> Callable[[pd.DataFrame, Path, str, str], None]:
        def writer(
            _frame: pd.DataFrame,
            output_dir: Path,
            _resource_eic: str,
            _resource_name: str,
        ) -> None:
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / name).write_bytes(b"figure")

        return writer

    monkeypatch.setattr(
        water_level,
        "plot_per_resource_eic",
        write_named("timeseries.png"),
    )
    monkeypatch.setattr(
        water_level,
        "plot_daily_per_resource_eic",
        write_named("timeseries_daily.png"),
    )
    monkeypatch.setattr(
        water_level,
        "plot_per_resource_eic_percent",
        write_named("timeseries_percent.png"),
    )
    monkeypatch.setattr(
        water_level,
        "plot_daily_per_resource_eic_percent",
        write_named("timeseries_daily_percent.png"),
    )
    monkeypatch.setattr(water_level, "iter_year_frames", lambda _frame: [])

    water_level.main()

    safe_name = water_level.sanitize_filename("../unsafe/EIC")
    resource_root = workflow_root / "figures" / "by_resource" / safe_name
    assert safe_name == "unsafe_EIC"
    assert (resource_root / "timeseries_daily.png").is_file()
    assert (resource_root / "timeseries_daily_percent.png").is_file()
    assert not (resource_root / "timeseries.png").exists()
    assert not (resource_root / "timeseries_percent.png").exists()
    assert not (workflow_root / "timeseries.png").exists()
    assert not (workflow_root / safe_name).exists()
    manifest = json.loads((workflow_root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == "timeseries"
    assert manifest["workflow"] == "water_level"
    assert all(
        artifact["path"].startswith("figures/by_resource/")
        for artifact in manifest["artifacts"]
    )


def test_water_level_stream_failure_preserves_published_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow_root = tmp_path / "custom_timeseries_root"
    layout = water_level.EdaOutputLayout.for_root(
        workflow_root,
        domain="timeseries",
        workflow="water_level",
    )
    layout.prepare()
    previous = layout.tables / "previous.csv"
    previous.write_text("value\n1\n", encoding="utf-8")
    layout.finalize(generator="tests.previous_water_level")
    previous_manifest = layout.manifest_path.read_bytes()
    frame = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(["2025-01-01"]),
            "water_level": [100.0],
            "business_type_normalized": ["No outage"],
        }
    )
    monkeypatch.setattr(
        water_level,
        "parse_args",
        lambda: SimpleNamespace(
            max_analysis_year=2025,
            output_dir=workflow_root,
            include_diagnostics=False,
        ),
    )

    def failing_stream() -> Iterator[tuple[str, str, pd.DataFrame]]:
        yield ("resource", "Plant", frame)
        raise RuntimeError("stream failed")

    monkeypatch.setattr(
        water_level,
        "iter_resource_timeseries_data",
        lambda **_kwargs: failing_stream(),
    )

    def write_daily(
        _frame: pd.DataFrame,
        output_dir: Path,
        _resource_eic: str,
        _resource_name: str,
    ) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "daily.png").write_bytes(b"figure")

    monkeypatch.setattr(water_level, "plot_daily_per_resource_eic", write_daily)
    monkeypatch.setattr(
        water_level,
        "plot_daily_per_resource_eic_percent",
        write_daily,
    )

    with pytest.raises(RuntimeError, match="stream failed"):
        water_level.main()

    assert previous.read_text(encoding="utf-8") == "value\n1\n"
    assert layout.manifest_path.read_bytes() == previous_manifest
    assert not list(tmp_path.glob(".custom_timeseries_root.staging-*"))
