from pathlib import Path


PROJECT_ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pyproject.toml").is_file()
)


def test_data_sources_document_the_current_external_feed_contract() -> None:
    source_text = (PROJECT_ROOT / "docs" / "data_sources.md").read_text(
        encoding="utf-8"
    )

    assert source_text.startswith("# Data Sources\n")
    assert "# Day-Ahead Load Forecast" not in source_text
    assert "%22selectedSubCategory%22:2" not in source_text
    assert 'process_type="A01"' in source_text
    assert "entsoe.day_ahead_load_forecast_dedicated_renewables" in source_text
    assert "entsoe.week_ahead_load_forecast" in source_text
    assert "entsoe.actual_generation" in source_text
    assert "entsoe.day_ahead_prices" in source_text
    assert "entsoe.unavailability_metadata" in source_text
    assert "entsoe.unavailability_periods" in source_text
    assert "https://archive-api.open-meteo.com/v1/archive" in source_text
    assert "2016-01-01 through 2025-12-31" in source_text
    assert (
        "https://historical-forecast-api.open-meteo.com/v1/forecast"
        in source_text
    )
    assert "2022-01-01 through 2026-01-31" in source_text
    assert "https://api.open-meteo.com/v1/forecast" in source_text
    assert "https://feiertage-api.de/api/" in source_text
    assert "## Marktstammdatenregister Generation Units" in source_text


def test_english_matching_guide_is_the_only_maintained_language_version() -> None:
    matching_directory = PROJECT_ROOT / "docs" / "matching"
    matching_index = (matching_directory / "README.md").read_text(encoding="utf-8")
    guide_text = (matching_directory / "name_matching_guide.md").read_text(
        encoding="utf-8"
    )
    ignore_text = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")

    assert (matching_directory / "name_matching_guide.md").is_file()
    assert not (matching_directory / "name_matching_guide_de.md").exists()
    assert "[Matching documentation](name_matching_guide.md)" in matching_index
    assert "name_matching_guide_de.md" not in matching_index
    assert "| Language | English |" in guide_text
    assert "name_matching_guide_de.md" not in guide_text
    assert "/docs/matching/name_matching_guide.md" not in ignore_text
