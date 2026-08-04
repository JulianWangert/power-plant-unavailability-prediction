"""Behavioral tests for the SMARD generation import entry point and CSV reader."""

from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import Double, Text
from sqlalchemy.dialects.postgresql import TIMESTAMP

from data_pipelines.smard import import_generation_time_series as smard_import


def _exact_target_columns() -> list[dict[str, object]]:
    return [
        {
            "name": "Timestamp",
            "type": TIMESTAMP(timezone=True),
            "nullable": False,
        },
        {"name": "Kraftwerk", "type": Text(), "nullable": False},
        {"name": "Block", "type": Text(), "nullable": False},
        {"name": "Leistung_MW", "type": Double(), "nullable": True},
    ]


class _TargetInspector:
    def __init__(
        self,
        *,
        columns: list[dict[str, object]] | None = None,
        primary_key: tuple[str, ...] = ("Timestamp", "Kraftwerk", "Block"),
        exists: bool = True,
    ) -> None:
        self.columns = columns or _exact_target_columns()
        self.primary_key = primary_key
        self.exists = exists

    def has_table(self, _name: str, *, schema: str | None = None) -> bool:
        _ = schema
        return self.exists

    def get_columns(
        self,
        _name: str,
        *,
        schema: str | None = None,
    ) -> list[dict[str, object]]:
        _ = schema
        return self.columns

    def get_pk_constraint(
        self,
        _name: str,
        *,
        schema: str | None = None,
    ) -> dict[str, object]:
        _ = schema
        return {"constrained_columns": list(self.primary_key)}


def test_read_csv_from_bytes_retries_with_latin_1() -> None:
    raw_csv = "Datum von;Generation [MW]\n01.01.2024;Jänschwalde\n".encode(
        "latin-1"
    )

    frame = smard_import._read_csv_from_bytes(raw_csv)

    assert frame.to_dict(orient="records") == [
        {"Datum von": "01.01.2024", "Generation [MW]": "Jänschwalde"}
    ]


def test_read_csv_from_bytes_reports_supported_encoding_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempted_encodings: list[str] = []

    def fail_read_csv(*_args: object, encoding: str, **_kwargs: object) -> pd.DataFrame:
        attempted_encodings.append(encoding)
        raise pd.errors.ParserError(f"invalid {encoding} input")

    monkeypatch.setattr(smard_import.pd, "read_csv", fail_read_csv)

    with pytest.raises(ValueError, match="supported encodings") as error_info:
        smard_import._read_csv_from_bytes(b"invalid")

    assert attempted_encodings == ["utf-8", "latin-1"]
    assert isinstance(error_info.value.__cause__, pd.errors.ParserError)


def test_reshape_generation_rejects_non_finite_values() -> None:
    normalized = pd.DataFrame(
        {
            "Datum von": [pd.Timestamp("2024-01-01T00:00:00Z")],
            "Plant|||Block": [float("inf")],
        }
    )

    with pytest.raises(ValueError, match="non-finite MW"):
        smard_import._reshape_generation_frame(normalized)


def test_main_uses_repository_smard_data_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received_paths: list[Path] = []
    monkeypatch.setattr(smard_import, "process_smard_zips", received_paths.append)

    smard_import.main()

    assert len(received_paths) == 1
    assert received_paths[0].parts[-2:] == ("data", "smard")


def test_missing_generation_target_names_canonical_bootstrap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        smard_import,
        "inspect",
        lambda _engine: _TargetInspector(exists=False),
    )

    with pytest.raises(
        ValueError,
        match="bootstrap_smard_power_plant_generation.sql",
    ):
        smard_import._validate_generation_target_contract(
            object(),
            "smard.power_plant_generation",
        )


def test_generation_target_accepts_exact_current_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        smard_import,
        "inspect",
        lambda _engine: _TargetInspector(),
    )

    smard_import._validate_generation_target_contract(
        object(),
        "smard.power_plant_generation",
    )


@pytest.mark.parametrize(
    "defect",
    ["columns", "timestamp_precision", "nullability", "primary_key"],
)
def test_generation_target_rejects_every_schema_contract_defect(
    defect: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    columns = _exact_target_columns()
    primary_key = ("Timestamp", "Kraftwerk", "Block")
    if defect == "columns":
        columns[1]["name"] = "Plant"
    elif defect == "timestamp_precision":
        columns[0]["type"] = TIMESTAMP(timezone=True, precision=0)
    elif defect == "nullability":
        columns[3]["nullable"] = False
    else:
        primary_key = ("Kraftwerk", "Timestamp", "Block")

    monkeypatch.setattr(
        smard_import,
        "inspect",
        lambda _engine: _TargetInspector(
            columns=columns,
            primary_key=primary_key,
        ),
    )

    with pytest.raises(ValueError) as error_info:
        smard_import._validate_generation_target_contract(
            object(),
            "smard.power_plant_generation",
        )

    message = str(error_info.value)
    assert "bootstrap_smard_power_plant_generation.sql" in message
    assert "existing relations are not migrated" in message
