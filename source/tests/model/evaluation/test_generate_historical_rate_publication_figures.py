"""Tests for the publication-only historical-rate figure extension."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from model.analyze_ml_models import (
    generate_historical_rate_publication_figures as publication,
)
from model.data_io.contracts import START_TARGET_COLUMNS


def _sha(value: int) -> str:
    return f"{value:064x}"


def _sources() -> tuple[publication.PublishedSource, publication.RateSource]:
    published_rows: list[dict[str, object]] = []
    rate_rows: list[dict[str, object]] = []
    cell_index = 0
    for cohort in ("full", "paired"):
        for split in publication.SPLITS:
            for horizon_index, target in enumerate(START_TARGET_COLUMNS):
                cell_index += 1
                prevalence = (10 + horizon_index) / (1_000 + cell_index)
                broad_ap = 0.10 + horizon_index / 100.0
                broad_mcc = 0.05 + horizon_index / 100.0
                compact_ap = broad_ap + 0.005
                compact_mcc = broad_mcc + 0.005
                broad_run_id = f"generation-{cohort}-{split}-{horizon_index}"
                compact_run_id = f"compact-generation-{cohort}-{split}-{horizon_index}"
                broad_prediction_sha256 = _sha(cell_index * 10 + 1)
                compact_prediction_sha256 = _sha(cell_index * 10 + 2)
                rate_rows.append(
                    {
                        "contract_version": (
                            publication.HISTORICAL_RATE_BENCHMARK_CONTRACT_VERSION
                        ),
                        "cohort": cohort,
                        "information_set": "known_at_t",
                        "split_strategy": split,
                        "target_column": target,
                        "target_window": str(horizon_index),
                        "horizon_index": horizon_index,
                        "history_kappa": 8_760.0,
                        "history_availability_rule": (
                            "origin_timestamp_plus_upper_hour_strictly_before_prediction_timestamp"
                        ),
                        "threshold_strict_constraints_satisfied": True,
                        "n_samples": 1_000 + cell_index,
                        "positive_samples": 10 + horizon_index,
                        "negative_samples": 990 + cell_index - horizon_index,
                        "positive_share": prevalence,
                        "raw_average_precision": broad_ap - 0.02,
                        "matthews_corrcoef": broad_mcc - 0.02,
                        "broad_lightgbm_raw_average_precision": broad_ap,
                        "broad_lightgbm_matthews_corrcoef": broad_mcc,
                        "compact_lightgbm_raw_average_precision": compact_ap,
                        "compact_lightgbm_matthews_corrcoef": compact_mcc,
                        "test_population_digest": _sha(cell_index),
                        "population_identity_validated": True,
                        "broad_prediction_sha256": broad_prediction_sha256,
                        "broad_run_id": broad_run_id,
                        "compact_prediction_sha256": compact_prediction_sha256,
                        "compact_run_id": compact_run_id,
                        "model_data_batch_id": "batch-1",
                        "model_data_manifest_sha256": "a" * 64,
                    }
                )
                if cohort == "full":
                    for figure_id, metric, broad_value in (
                        (
                            publication.FULL_AP_ID,
                            "raw_average_precision",
                            broad_ap,
                        ),
                        (publication.FULL_MCC_ID, "matthews_corrcoef", broad_mcc),
                    ):
                        for label_index, candidate_label in enumerate(
                            ("Logistic regression", "LightGBM"), start=1
                        ):
                            is_broad = candidate_label == "LightGBM"
                            value = broad_value if is_broad else broad_value - 0.01
                            published_rows.append(
                                {
                                    "figure_id": figure_id,
                                    "metric": metric,
                                    "split_strategy": split,
                                    "target_column": target,
                                    "candidate_label": candidate_label,
                                    "reference_label": (
                                        "Test prevalence"
                                        if metric == "raw_average_precision"
                                        else ""
                                    ),
                                    "value": value,
                                    "candidate_value": value,
                                    "reference_value": (
                                        prevalence
                                        if metric == "raw_average_precision"
                                        else float("nan")
                                    ),
                                    "candidate_run_id": f"full-run-{label_index}",
                                    "candidate_run_generation_id": (
                                        broad_run_id
                                        if is_broad
                                        else f"logistic-{split}-{horizon_index}"
                                    ),
                                    "candidate_predictions_sha256": (
                                        broad_prediction_sha256
                                        if is_broad
                                        else _sha(cell_index * 10 + 3)
                                    ),
                                }
                            )
                else:
                    for metric, broad_value in (
                        ("raw_average_precision", broad_ap),
                        ("matthews_corrcoef", broad_mcc),
                    ):
                        published_rows.append(
                            {
                                "figure_id": publication.SMARD_DELTA_ID,
                                "metric": metric,
                                "split_strategy": split,
                                "target_column": target,
                                "candidate_label": "LightGBM, SMARD",
                                "reference_label": "LightGBM, paired baseline",
                                "value": 0.01,
                                "candidate_value": broad_value + 0.01,
                                "reference_value": broad_value,
                                "candidate_run_id": f"smard/{split}/{target}",
                                "reference_run_id": f"paired/{split}/{target}",
                                "candidate_run_generation_id": (
                                    f"smard-generation-{split}-{horizon_index}"
                                ),
                                "reference_run_generation_id": broad_run_id,
                                "candidate_predictions_sha256": _sha(
                                    cell_index * 10 + 4
                                ),
                                "reference_predictions_sha256": (
                                    broad_prediction_sha256
                                ),
                            }
                        )
    published = publication.PublishedSource(
        frame=pd.DataFrame(published_rows),
        csv_path=Path("published.csv"),
        json_path=Path("published.json"),
        csv_sha256="b" * 64,
        json_sha256="c" * 64,
    )
    rate = publication.RateSource(
        frame=pd.DataFrame(rate_rows),
        metadata={"direction_counts": {}},
        csv_path=Path("rate.csv"),
        json_path=Path("rate.json"),
        csv_sha256="d" * 64,
        json_sha256="e" * 64,
    )
    return published, rate


def _write_rate_pair(tmp_path: Path) -> tuple[Path, Path]:
    _, rate = _sources()
    csv_path = tmp_path / "rate.csv"
    json_path = tmp_path / "rate.json"
    rate.frame.to_csv(csv_path, index=False)
    metadata = {
        "contract_version": publication.HISTORICAL_RATE_BENCHMARK_CONTRACT_VERSION,
        "status": "final",
        "row_count": 36,
        "metrics_csv_sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
        "scope": {
            "information_set": "known_at_t",
            "information_set_invariant_score": True,
            "cohorts": ["full", "paired"],
            "split_strategies": list(publication.SPLITS),
            "target_columns": list(START_TARGET_COLUMNS),
            "cell_count": 36,
        },
        "population_contract": {"all_cells_validated": True},
        "model_data_batch_ids": ["batch-1"],
        "model_data_manifest_sha256": ["a" * 64],
    }
    json_path.write_text(json.dumps(metadata), encoding="utf-8")
    return csv_path, json_path


def test_build_publication_rows_recovers_four_absolute_figures() -> None:
    published, rate = _sources()

    rows = publication.build_publication_rows(published, rate)

    assert len(rows) == 252
    assert rows["figure_id"].value_counts().to_dict() == (publication.FIGURE_ROW_COUNTS)
    full = rows.loc[
        (rows["figure_id"] == publication.FULL_AP_ID)
        & (rows["split_strategy"] == "time")
        & (rows["target_column"] == START_TARGET_COLUMNS[0])
    ].set_index("candidate_label")
    assert full.loc["Logistic regression", "value"] == pytest.approx(0.09)
    assert full.loc["Default LightGBM", "value"] == pytest.approx(0.10)
    assert full.loc["Compact LightGBM", "value"] == pytest.approx(0.105)
    assert full.loc["Historical rate", "value"] == pytest.approx(0.08)
    assert full.loc["Compact LightGBM", "source_run_generation_id"] == (
        "compact-generation-full-time-0"
    )
    paired = rows.loc[
        (rows["figure_id"] == publication.SMARD_AP_ID)
        & (rows["split_strategy"] == "time")
        & (rows["target_column"] == START_TARGET_COLUMNS[0])
    ].set_index("candidate_label")
    assert paired.loc["LightGBM, paired baseline", "value"] == pytest.approx(0.10)
    assert paired.loc["LightGBM, SMARD", "value"] == pytest.approx(0.11)
    assert paired.loc["Historical rate", "value"] == pytest.approx(0.08)
    assert set(rows["published_provenance_csv_sha256"]) == {"b" * 64}
    assert set(rows["historical_rate_json_sha256"]) == {"e" * 64}


def test_build_publication_rows_rejects_run_generation_mismatch() -> None:
    published, rate = _sources()
    rate.frame.loc[0, "broad_run_id"] = "wrong-generation"

    with pytest.raises(
        publication.HistoricalRatePublicationFigureError,
        match="Full LightGBM binding differs",
    ):
        publication.build_publication_rows(published, rate)


def test_load_rate_source_validates_counts_and_hash_bound_metadata(
    tmp_path: Path,
) -> None:
    csv_path, json_path = _write_rate_pair(tmp_path)

    source = publication.load_rate_source(csv_path, json_path)

    assert len(source.frame) == 36
    assert source.frame["population_identity_validated"].all()
    assert source.csv_sha256 == hashlib.sha256(csv_path.read_bytes()).hexdigest()

    frame = pd.read_csv(csv_path)
    frame.loc[0, "positive_share"] = 2.0
    frame.to_csv(csv_path, index=False)
    metadata = json.loads(json_path.read_text(encoding="utf-8"))
    metadata["metrics_csv_sha256"] = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    json_path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(
        publication.HistoricalRatePublicationFigureError,
        match="invalid prevalence",
    ):
        publication.load_rate_source(csv_path, json_path)


def test_final_json_rejects_duplicate_keys(tmp_path: Path) -> None:
    path = tmp_path / "duplicate.json"
    path.write_text(
        '{"contract_version":1,"status":"final","status":"final"}',
        encoding="utf-8",
    )

    with pytest.raises(
        publication.HistoricalRatePublicationFigureError,
        match="duplicate key",
    ):
        publication._read_final_json(
            path,
            label="test JSON",
            contract_version=1,
        )


def test_generate_writes_exact_figure_pairs_and_hash_bound_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    published, rate = _sources()
    monkeypatch.setattr(publication, "load_published_source", lambda *args: published)
    monkeypatch.setattr(publication, "load_rate_source", lambda *args: rate)

    def fake_plot(
        data: pd.DataFrame,
        *,
        output_dir: Path,
        provisional: bool,
        figure_id: str,
        series_styles: object,
    ) -> list[Path]:
        assert not provisional
        assert (
            len(data.loc[data["figure_id"] == figure_id])
            == (publication.FIGURE_ROW_COUNTS[figure_id])
        )
        labels = [label for label, _, _ in series_styles]
        if figure_id in (publication.FULL_AP_ID, publication.FULL_MCC_ID):
            assert labels == [
                "Logistic regression",
                "Default LightGBM",
                "Compact LightGBM",
                "Historical rate",
            ]
        paths = [output_dir / f"{figure_id}.png", output_dir / f"{figure_id}.pdf"]
        for path in paths:
            path.write_bytes(f"{figure_id}:{path.suffix}".encode())
        return paths

    monkeypatch.setattr(publication, "_plot_start_average_precision", fake_plot)
    monkeypatch.setattr(publication, "_plot_start_mcc", fake_plot)
    output_dir = tmp_path / "publication"

    result = publication.generate_publication_figures(output_dir=output_dir)

    expected_figures = {
        f"{figure_id}{suffix}"
        for figure_id in publication.FIGURE_IDS
        for suffix in (".png", ".pdf")
    }
    assert expected_figures.issubset({path.name for path in output_dir.iterdir()})
    assert result["row_count"] == 252
    metadata = json.loads(
        (output_dir / publication.PROVENANCE_JSON_FILENAME).read_text(encoding="utf-8")
    )
    assert set(metadata["artefact_sha256"]) == {
        *expected_figures,
        publication.PROVENANCE_CSV_FILENAME,
    }
    provenance_csv = output_dir / publication.PROVENANCE_CSV_FILENAME
    assert metadata["artefact_sha256"][publication.PROVENANCE_CSV_FILENAME] == (
        hashlib.sha256(provenance_csv.read_bytes()).hexdigest()
    )
    assert len(pd.read_csv(provenance_csv)) == 252


def test_output_directory_rejects_d_drive() -> None:
    with pytest.raises(
        publication.HistoricalRatePublicationFigureError,
        match="must not write",
    ):
        publication._safe_output_directory(Path("D:/immutable-model-root"))
