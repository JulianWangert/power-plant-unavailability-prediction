from pathlib import Path

from docs.scripts.generate_data_flow_diagram import (
    MATPLOTLIB_FONT,
    _box_text_layout,
    _font_points,
)
from docs.scripts.generate_optuna_training_flow import (
    CONFIRMATION_START_FRACTION,
    DEFAULT_CHRONOLOGICAL_PARTITIONING_OUTPUT,
    DEFAULT_OPTUNA_CONFIRMATION_TOP_K,
    DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS,
    DEFAULT_OPTUNA_TRAINING_ROWS,
    DEFAULT_TWO_STAGE_SELECTION_OUTPUT,
    INNER_VALIDATION_START_FRACTION,
    build_chronological_partitioning_diagram,
    build_chronological_partitioning_svg,
    build_two_stage_selection_diagram,
    build_two_stage_selection_svg,
    write_optuna_training_flow_assets,
)
from model.data_io.contracts import MODEL_SAFE_PURGE_HOURS
from model.data_io.streaming.contracts import CASE_CONTROL_NEGATIVES_PER_POSITIVE
from model.training.lightgbm_support import (
    DEFAULT_OPTUNA_CONFIRMATION_VALIDATION_ROWS,
    DEFAULT_OPTUNA_TRIALS,
)


README_PATH = Path("docs/modelling/optuna_training/README.md")


def test_chronological_partitioning_connects_outer_and_inner_sets() -> None:
    diagram = build_chronological_partitioning_diagram()
    svg = build_chronological_partitioning_svg()
    boxes = {box.key: box for box in diagram.boxes}

    assert INNER_VALIDATION_START_FRACTION == 0.48
    assert CONFIRMATION_START_FRACTION == 0.51
    assert '<title id="title">Chronological LightGBM data partitioning</title>' in svg
    assert 'role="img" aria-labelledby="title desc"' in svg
    assert DEFAULT_CHRONOLOGICAL_PARTITIONING_OUTPUT.read_text(encoding="utf-8") == svg

    for key, title in (
        ("chronological-search-validation-set", "Search-validation set"),
        ("chronological-confirmation-set", "Confirmation set"),
        ("chronological-calibration-set", "Calibration set"),
        ("chronological-threshold-selection-set", "Threshold-selection set"),
        ("chronological-test-set", "Test set"),
    ):
        assert boxes[key].title == title
        assert f'id="{key}"' in svg

    assert "48%" in svg
    assert "51%" in svg
    assert "60%" in svg
    assert "first 25%" in svg
    assert "later 75%" in svg
    assert svg.count(f"{MODEL_SAFE_PURGE_HOURS} h") >= 5
    assert any(connector.dashed for connector in diagram.connectors)
    assert boxes["outer-fitting-set"].title == "Outer fitting interval"
    assert "all eligible rows" in boxes["outer-fitting-set"].body
    assert f"1:{CASE_CONTROL_NEGATIVES_PER_POSITIVE}" in boxes[
        "outer-fitting-set"
    ].body
    assert "Natural-prevalence reservoir" in boxes[
        "chronological-optuna-training-set"
    ].body
    assert f"{DEFAULT_OPTUNA_TRAINING_ROWS:,}" in boxes[
        "chronological-optuna-training-set"
    ].body
    assert {
        "Eligible fitting interval",
        "Arm-specific Optuna fitting sample",
        "Purge / final test",
    } <= {item.text for item in diagram.legend}


def test_two_stage_selection_makes_refit_from_scratch_explicit() -> None:
    diagram = build_two_stage_selection_diagram()
    svg = build_two_stage_selection_svg()
    boxes = {box.key: box for box in diagram.boxes}
    box_text = "\n".join(f"{box.title}\n{box.body}" for box in diagram.boxes)

    assert (
        '<title id="title">Two-stage Optuna selection and final LightGBM refit</title>'
        in svg
    )
    assert DEFAULT_TWO_STAGE_SELECTION_OUTPUT.read_text(encoding="utf-8") == svg
    for key, title in (
        ("selection-search-validation-set", "Search-validation set"),
        ("selection-confirmation-set", "Confirmation set"),
        ("selection-calibration-set", "Calibration set"),
        ("selection-threshold-selection-set", "Threshold-selection set"),
        ("selection-test-set", "Test set"),
    ):
        assert boxes[key].title == title

    transfer_text = (
        "For each arm, only the confirmed hyperparameters and fixed search-derived "
        "boosting-iteration count are transferred; the fitted model is discarded and "
        "refitted from scratch."
    )
    assert boxes["selection-transfer-contract"].body == transfer_text
    assert "one new model per arm from scratch" in boxes["selection-final-refit"].body
    assert (
        "no early stopping or threshold reselection"
        in boxes["selection-confirm-top-k"].body
    )
    assert f"{DEFAULT_OPTUNA_TRAINING_ROWS:,}" in box_text
    assert f"{DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS:,}" in box_text
    assert (
        boxes["selection-optuna-search"].title
        == f"{DEFAULT_OPTUNA_TRIALS} Optuna trials per arm"
    )
    assert (
        boxes["selection-top-k"].title
        == f"Top {DEFAULT_OPTUNA_CONFIRMATION_TOP_K} candidates per arm"
    )
    assert "Natural-prevalence: fixed reservoir" in boxes[
        "selection-optuna-training-set"
    ].body
    assert (
        f"1:{CASE_CONTROL_NEGATIVES_PER_POSITIVE}"
        in boxes["selection-optuna-training-set"].body
    )
    assert "all eligible rows by default" in boxes["selection-confirmation-set"].body
    assert "Natural-prevalence: all eligible rows" in boxes[
        "selection-final-sampling"
    ].body
    assert f"Sampled: fresh 1:{CASE_CONTROL_NEGATIVES_PER_POSITIVE} pool" in boxes[
        "selection-final-sampling"
    ].body
    assert "Optuna row cap" in boxes["selection-final-sampling"].body
    assert not diagram.legend
    assert any(
        label.text == "Stage 1 · separate search and independent confirmation per arm"
        for label in diagram.labels
    )
    provenance_connector = next(
        connector
        for connector in diagram.connectors
        if connector.key == "eligible-source-to-confirmation-set"
    )
    assert provenance_connector.points[0] == (
        boxes["selection-eligible-source"].center_x,
        boxes["selection-eligible-source"].bottom,
    )
    assert provenance_connector.points[-1] == (
        boxes["selection-confirmation-set"].x,
        boxes["selection-confirmation-set"].center_y,
    )


def test_optuna_training_flow_writes_all_deterministic_vector_assets(
    tmp_path: Path,
) -> None:
    figure_dir = tmp_path / "docs" / "modelling" / "optuna_training"
    chronological_svg = figure_dir / "chronological_data_partitioning.svg"
    selection_svg = figure_dir / "two_stage_selection_and_refit.svg"
    thesis_images = tmp_path / "Thesis" / "images"

    written = write_optuna_training_flow_assets(
        chronological_svg,
        selection_svg,
        thesis_images_dir=thesis_images,
    )

    assert written[:2] == [chronological_svg, selection_svg]
    assert len(written) == 8
    expected_docs = (
        (chronological_svg, DEFAULT_CHRONOLOGICAL_PARTITIONING_OUTPUT),
        (selection_svg, DEFAULT_TWO_STAGE_SELECTION_OUTPUT),
    )
    for generated, repository_asset in expected_docs:
        thesis_svg = thesis_images / generated.name
        thesis_pdf = thesis_svg.with_suffix(".pdf")
        thesis_png = thesis_svg.with_suffix(".png")
        assert generated.read_bytes() == repository_asset.read_bytes()
        assert generated.read_bytes() == thesis_svg.read_bytes()
        assert thesis_pdf.read_bytes().startswith(b"%PDF")
        assert b"/Subtype /Image" not in thesis_pdf.read_bytes()
        assert thesis_png.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_optuna_training_diagrams_keep_text_inside_boxes() -> None:
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    for diagram in (
        build_chronological_partitioning_diagram(),
        build_two_stage_selection_diagram(),
    ):
        data_units_per_point = diagram.width / (diagram.figure_width_inches * 72)

        for box in diagram.boxes:
            title_lines, body_lines, title_y, body_y = _box_text_layout(box)
            assert title_y - box.title_size >= box.y
            if body_lines:
                final_body_baseline = (
                    body_y + (len(body_lines) - 1) * box.body_size * 1.2
                )
                assert final_body_baseline <= box.bottom
            horizontal_padding = 20 if box.compact else 26
            available_width = box.width - 2 * horizontal_padding
            line_groups = (
                (title_lines, box.title_size, "bold"),
                (body_lines, box.body_size, "normal"),
            )
            for lines, font_size, weight in line_groups:
                font = FontProperties(family=MATPLOTLIB_FONT, weight=weight)
                for line in lines:
                    if not line:
                        continue
                    text_path = TextPath(
                        (0, 0),
                        line,
                        prop=font,
                        size=_font_points(font_size, diagram),
                    )
                    rendered_width = (
                        text_path.get_extents().width * data_units_per_point
                    )
                    assert rendered_width <= available_width, (
                        f"{box.key!r} text exceeds its box: {line!r} "
                        f"({rendered_width:.1f} > {available_width})"
                    )


def test_optuna_readme_documents_the_two_figure_contract_and_defaults() -> None:
    readme = README_PATH.read_text(encoding="utf-8")
    normalized_readme = " ".join(readme.split())

    assert "chronological_data_partitioning.svg" in readme
    assert "two_stage_selection_and_refit.svg" in readme
    assert "technical_reference.svg" not in readme
    assert f"{DEFAULT_OPTUNA_TRIALS} trials" in readme
    assert f"{DEFAULT_OPTUNA_TRAINING_ROWS:,} rows" in readme
    assert f"{DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS:,} rows" in readme
    assert (
        f"`confirmation_validation_rows={DEFAULT_OPTUNA_CONFIRMATION_VALIDATION_ROWS}`"
        in readme
    )
    assert f"Top {DEFAULT_OPTUNA_CONFIRMATION_TOP_K}" in readme
    assert f"{MODEL_SAFE_PURGE_HOURS}-hour purge" in readme
    assert "both tuning arms" in normalized_readme
    assert "natural-prevalence arm" in normalized_readme
    assert "sampled arm" in normalized_readme
