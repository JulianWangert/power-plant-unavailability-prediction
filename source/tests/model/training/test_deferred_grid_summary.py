from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType

import pytest

from model.training import (
    lightgbm,
    lightgbm_cli,
    logistic_regression,
    logistic_regression_cli,
)


@pytest.mark.parametrize("training_module", (logistic_regression, lightgbm))
def test_grid_training_can_defer_the_canonical_summary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    training_module: ModuleType,
) -> None:
    monkeypatch.setattr(
        training_module,
        "train_and_analyze_model",
        lambda **_kwargs: {"average_precision": 0.5},
    )
    monkeypatch.setattr(
        training_module,
        "output_dir_for_information_set",
        lambda _information_set: pytest.fail("Deferred grid wrote summary output."),
    )
    monkeypatch.setattr(
        training_module,
        "write_grid_summary",
        lambda *_args, **_kwargs: pytest.fail("Deferred grid wrote a summary."),
    )

    results = training_module.train_exponential_grid(
        input_parquet=tmp_path / "input.parquet",
        target_columns=("target",),
        defer_grid_summary=True,
    )

    assert results == {"target": {"average_precision": 0.5}}


def test_lightgbm_grid_attempts_remaining_targets_after_one_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    attempted_targets: list[str] = []

    def train_target(**kwargs: object) -> dict[str, float]:
        target_column = str(kwargs["target_column"])
        attempted_targets.append(target_column)
        if target_column == "broken_target":
            raise RuntimeError("synthetic target failure")
        return {"average_precision": 0.5}

    monkeypatch.setattr(lightgbm, "train_and_analyze_model", train_target)

    with pytest.raises(lightgbm.LightGBMGridTrainingError) as error:
        lightgbm.train_exponential_grid(
            input_parquet=tmp_path / "input.parquet",
            target_columns=("first_target", "broken_target", "last_target"),
            defer_grid_summary=True,
        )

    assert attempted_targets == ["first_target", "broken_target", "last_target"]
    assert error.value.failures[0][0] == "broken_target"
    assert "synthetic target failure" in str(error.value)
    assert "continuing with the remaining grid targets" in capsys.readouterr().err


@pytest.mark.parametrize("training_module", (logistic_regression, lightgbm))
def test_grid_training_writes_the_canonical_summary_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    training_module: ModuleType,
) -> None:
    captured: dict[str, object] = {}
    monkeypatch.setattr(
        training_module,
        "train_and_analyze_model",
        lambda **_kwargs: {"average_precision": 0.5},
    )
    monkeypatch.setattr(
        training_module,
        "output_dir_for_information_set",
        lambda _information_set: tmp_path / "runs",
    )
    monkeypatch.setattr(
        training_module,
        "grid_summary_output_dir",
        lambda *_args, **_kwargs: tmp_path / "summary",
    )
    monkeypatch.setattr(
        training_module,
        "information_set_exclusions_from_parquet",
        lambda *_args, **_kwargs: (),
    )
    monkeypatch.setattr(
        training_module,
        "save_information_set_metadata",
        lambda *_args, **_kwargs: None,
    )

    def capture_summary(
        output_dir: Path,
        results: dict[str, dict[str, float]],
        *,
        metadata: dict[str, object],
    ) -> None:
        captured.update(
            output_dir=output_dir,
            results=results,
            metadata=metadata,
        )

    monkeypatch.setattr(training_module, "write_grid_summary", capture_summary)

    training_module.train_exponential_grid(
        input_parquet=tmp_path / "input.parquet",
        target_columns=("target",),
    )

    assert captured["output_dir"] == tmp_path / "summary"
    assert captured["results"] == {"target": {"average_precision": 0.5}}
    metadata = captured["metadata"]
    assert isinstance(metadata, dict)
    assert metadata["target_columns"] == ["target"]


@pytest.mark.parametrize("cli_module", (logistic_regression_cli, lightgbm_cli))
def test_grid_cli_forwards_deferred_summary_flag(
    monkeypatch: pytest.MonkeyPatch,
    cli_module: ModuleType,
) -> None:
    captured: dict[str, object] = {}
    monkeypatch.setattr(
        cli_module,
        "train_exponential_grid",
        lambda **kwargs: captured.update(kwargs),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "model_cli",
            "--grid-targets",
            "target",
            "--input-parquet",
            "unused.parquet",
            "--matrix-preflight-complete",
            "--defer-grid-summary",
        ],
    )

    cli_module.main()

    assert captured["target_columns"] == ("target",)
    assert captured["defer_grid_summary"] is True
