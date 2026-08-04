from __future__ import annotations

from pathlib import Path

import pytest


from environment.generate_sample_config import create_sample_config


def test_sample_config_drops_comments_and_values(tmp_path: Path) -> None:
    source = tmp_path / ".env"
    target = tmp_path / ".env.sample"
    source.write_text(
        "# local note that must not be copied\nDATABASE_ECHO=false\nSECRET_TOKEN=real-value\n",
        encoding="utf-8",
    )

    create_sample_config(source, target)

    assert target.read_text(encoding="utf-8") == (
        "DATABASE_ECHO=DummyValue\nSECRET_TOKEN=DummyValue\n"
    )


def test_sample_config_rejects_malformed_lines(tmp_path: Path) -> None:
    source = tmp_path / ".env"
    source.write_text("not-an-assignment\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Malformed environment assignment"):
        create_sample_config(source, tmp_path / ".env.sample")


def test_sample_config_raises_for_missing_source(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        create_sample_config(tmp_path / "missing.env", tmp_path / ".env.sample")
