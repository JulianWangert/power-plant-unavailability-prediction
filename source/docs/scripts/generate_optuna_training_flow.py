"""Generate the time-split Optuna training-flow diagrams for both tuning arms.

The default command writes two complementary SVGs:

    python -m docs.scripts.generate_optuna_training_flow

Optional thesis PDF and PNG outputs use the shared Matplotlib renderer from the
source-to-timeseries diagram generator.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from docs.scripts.generate_data_flow_diagram import (
    AMBER_FILL,
    AMBER_STROKE,
    BLUE_FILL,
    BLUE_STROKE,
    FLOW_FIGURE_WIDTH_INCHES,
    GREEN_FILL,
    GREEN_STROKE,
    PURPLE_FILL,
    PURPLE_STROKE,
    TEAL_FILL,
    TEAL_STROKE,
    YELLOW_FILL,
    YELLOW_STROKE,
    Box,
    Connector,
    Diagram,
    LegendItem,
    TextLabel,
    render_matplotlib,
    render_svg,
)
from model.data_io.contracts import MODEL_SAFE_PURGE_HOURS
from model.data_io.streaming.contracts import (
    CASE_CONTROL_NEGATIVES_PER_POSITIVE,
    MODEL_OPTUNA_VALIDATION_FRACTION,
    MODEL_TRAIN_FRACTION,
    OPTUNA_SEARCH_VALIDATION_TIME_SHARE,
)
from model.training.lightgbm_support import (
    DEFAULT_OPTUNA_CONFIRMATION_TOP_K,
    DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS,
    DEFAULT_OPTUNA_TRAINING_ROWS,
    DEFAULT_OPTUNA_TRIALS,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OPTUNA_FIGURE_DIR = PROJECT_ROOT / "docs" / "modelling" / "optuna_training"
DEFAULT_CHRONOLOGICAL_PARTITIONING_OUTPUT = (
    DEFAULT_OPTUNA_FIGURE_DIR / "chronological_data_partitioning.svg"
)
DEFAULT_TWO_STAGE_SELECTION_OUTPUT = (
    DEFAULT_OPTUNA_FIGURE_DIR / "two_stage_selection_and_refit.svg"
)
CHRONOLOGICAL_PARTITIONING_WIDTH = 4000
CHRONOLOGICAL_PARTITIONING_HEIGHT = 1200
TWO_STAGE_SELECTION_WIDTH = 4000
TWO_STAGE_SELECTION_HEIGHT = 1480
NEUTRAL_FILL = "#f4f4f5"
NEUTRAL_STROKE = "#71717a"

INNER_VALIDATION_START_FRACTION = MODEL_TRAIN_FRACTION * (
    1.0 - MODEL_OPTUNA_VALIDATION_FRACTION
)
CONFIRMATION_START_FRACTION = (
    INNER_VALIDATION_START_FRACTION
    + (MODEL_TRAIN_FRACTION - INNER_VALIDATION_START_FRACTION)
    * OPTUNA_SEARCH_VALIDATION_TIME_SHARE
)


def _percent(value: float) -> str:
    return f"{value:.0%}"


def _node(
    key: str,
    x: int,
    y: int,
    width: int,
    height: int,
    title: str,
    body: str = "",
    *,
    fill: str,
    stroke: str,
    title_size: int = 27,
    body_size: int = 21,
    wrap_chars: int = 42,
    stroke_width: int = 3,
    accessible_name: str | None = None,
) -> Box:
    """Return one centered compact node for the Optuna flow."""

    return Box(
        key=key,
        x=x,
        y=y,
        width=width,
        height=height,
        title=title,
        body=body,
        fill=fill,
        stroke=stroke,
        title_size=title_size,
        body_size=body_size,
        wrap_chars=wrap_chars,
        title_align="middle",
        body_align="middle",
        compact=True,
        stroke_width=stroke_width,
        accessible_name=accessible_name,
    )


def build_chronological_partitioning_diagram() -> Diagram:
    """Build the concise outer and nested inner chronological split diagram."""

    outer_fit = _node(
        "outer-fitting-set",
        80,
        210,
        2010,
        170,
        "Outer fitting interval",
        (
            "Source rows for the arm-specific final refit: all eligible rows "
            f"or a fresh 1:{CASE_CONTROL_NEGATIVES_PER_POSITIVE} sample"
        ),
        fill=YELLOW_FILL,
        stroke=YELLOW_STROKE,
        wrap_chars=85,
    )
    outer_purge = _node(
        "outer-calibration-purge",
        2090,
        210,
        170,
        170,
        f"{MODEL_SAFE_PURGE_HOURS} h\npurge",
        fill=NEUTRAL_FILL,
        stroke=NEUTRAL_STROKE,
        title_size=19,
        wrap_chars=12,
    )
    calibration = _node(
        "chronological-calibration-set",
        2260,
        210,
        350,
        170,
        "Calibration set",
        "Fit probability calibration",
        fill=BLUE_FILL,
        stroke=BLUE_STROKE,
        title_size=24,
        body_size=19,
        wrap_chars=25,
    )
    calibration_purge = _node(
        "calibration-threshold-purge",
        2610,
        210,
        100,
        170,
        f"{MODEL_SAFE_PURGE_HOURS} h\npurge",
        fill=NEUTRAL_FILL,
        stroke=NEUTRAL_STROKE,
        title_size=14,
        wrap_chars=9,
    )
    threshold = _node(
        "chronological-threshold-selection-set",
        2710,
        210,
        400,
        170,
        "Threshold-selection set",
        "Select the MCC decision threshold",
        fill=TEAL_FILL,
        stroke=TEAL_STROKE,
        title_size=23,
        body_size=18,
        wrap_chars=29,
    )
    threshold_purge = _node(
        "threshold-test-purge",
        3110,
        210,
        100,
        170,
        f"{MODEL_SAFE_PURGE_HOURS} h\npurge",
        fill=NEUTRAL_FILL,
        stroke=NEUTRAL_STROKE,
        title_size=14,
        wrap_chars=9,
    )
    test = _node(
        "chronological-test-set",
        3210,
        210,
        710,
        170,
        "Test set",
        "One-time final evaluation only",
        fill=NEUTRAL_FILL,
        stroke=NEUTRAL_STROKE,
        wrap_chars=42,
    )

    optuna_training = _node(
        "chronological-optuna-training-set",
        80,
        605,
        1050,
        180,
        "Arm-specific Optuna training set",
        (
            "Natural-prevalence reservoir or "
            f"1:{CASE_CONTROL_NEGATIVES_PER_POSITIVE} case-control pool; each "
            f"arm is capped at {DEFAULT_OPTUNA_TRAINING_ROWS:,} rows"
        ),
        fill=PURPLE_FILL,
        stroke=PURPLE_STROKE,
        wrap_chars=58,
    )
    search_purge = _node(
        "inner-search-purge",
        1130,
        605,
        150,
        180,
        f"{MODEL_SAFE_PURGE_HOURS} h\npurge",
        fill=NEUTRAL_FILL,
        stroke=NEUTRAL_STROKE,
        title_size=18,
        wrap_chars=11,
    )
    search_validation = _node(
        "chronological-search-validation-set",
        1280,
        605,
        340,
        180,
        "Search-validation set",
        "Early stopping and trial ranking",
        fill=BLUE_FILL,
        stroke=BLUE_STROKE,
        title_size=22,
        body_size=18,
        wrap_chars=25,
    )
    confirmation_purge = _node(
        "inner-confirmation-purge",
        1620,
        605,
        150,
        180,
        f"{MODEL_SAFE_PURGE_HOURS} h\npurge",
        fill=NEUTRAL_FILL,
        stroke=NEUTRAL_STROKE,
        title_size=18,
        wrap_chars=11,
    )
    confirmation = _node(
        "chronological-confirmation-set",
        1770,
        605,
        320,
        180,
        "Confirmation set",
        "Independent Top-K comparison",
        fill=TEAL_FILL,
        stroke=TEAL_STROKE,
        title_size=22,
        body_size=18,
        wrap_chars=24,
    )

    boxes = (
        outer_fit,
        outer_purge,
        calibration,
        calibration_purge,
        threshold,
        threshold_purge,
        test,
        optuna_training,
        search_purge,
        search_validation,
        confirmation_purge,
        confirmation,
    )
    connectors = (
        Connector(
            ((outer_fit.x, outer_fit.bottom), (outer_fit.x, optuna_training.y)),
            dashed=True,
            arrow_end=False,
        ),
        Connector(
            (
                (outer_fit.right, outer_fit.bottom),
                (outer_fit.right, confirmation.bottom),
            ),
            dashed=True,
            arrow_end=False,
        ),
    )
    labels = (
        TextLabel(
            1085,
            515,
            "Optuna selection partitions nested inside the outer fitting interval",
            size=23,
            weight="700",
        ),
        TextLabel(80, 855, "0%", size=21, anchor="start", weight="700"),
        TextLabel(1280, 855, "48%", size=21, weight="700"),
        TextLabel(1770, 855, "51%", size=21, weight="700"),
        TextLabel(2260, 855, "60%", size=21, weight="700"),
        TextLabel(2700, 855, "70%", size=21, weight="700"),
        TextLabel(3210, 855, "80%", size=21, weight="700"),
        TextLabel(3920, 855, "100%", size=21, anchor="end", weight="700"),
        TextLabel(
            2000,
            950,
            (
                "The 48–60% inner holdout is split in time: its first 25% feeds "
                "search validation and its later 75% feeds confirmation"
            ),
            size=22,
        ),
    )
    legend = (
        LegendItem(
            100,
            1090,
            YELLOW_FILL,
            YELLOW_STROKE,
            "Eligible fitting interval",
            text_size=19,
        ),
        LegendItem(
            820,
            1090,
            PURPLE_FILL,
            PURPLE_STROKE,
            "Arm-specific Optuna fitting sample",
            text_size=19,
        ),
        LegendItem(
            1580,
            1090,
            BLUE_FILL,
            BLUE_STROKE,
            "Search validation / calibration",
            text_size=19,
        ),
        LegendItem(
            2580,
            1090,
            TEAL_FILL,
            TEAL_STROKE,
            "Confirmation / threshold",
            text_size=19,
        ),
        LegendItem(
            3400,
            1090,
            NEUTRAL_FILL,
            NEUTRAL_STROKE,
            "Purge / final test",
            text_size=19,
        ),
    )
    return Diagram(
        title="Chronological LightGBM data partitioning",
        subtitle=(
            "Nominal time boundaries · intervals and purge gaps are schematic, "
            "not to scale"
        ),
        description=(
            "The two Optuna arms share the same chronological partitions. The natural-"
            "prevalence arm draws a capped reservoir sample for tuning and rereads every "
            "eligible outer-fitting row for its final fit; the sampled arm uses a capped "
            f"1:{CASE_CONTROL_NEGATIVES_PER_POSITIVE} case-control pool for tuning and a "
            "fresh pool at the same ratio for its final fit. Inside the outer fitting "
            "interval, the search-validation set occupies the first quarter of the nominal "
            "48-to-60-percent inner holdout, and the later confirmation set occupies the "
            "remaining three quarters. Separate calibration, threshold-selection, and test "
            "sets follow, with every downstream boundary protected by the fixed 168-hour "
            "purge."
        ),
        boxes=boxes,
        connectors=connectors,
        labels=labels,
        legend=legend,
        width=CHRONOLOGICAL_PARTITIONING_WIDTH,
        height=CHRONOLOGICAL_PARTITIONING_HEIGHT,
        figure_width_inches=FLOW_FIGURE_WIDTH_INCHES,
        subtitle_margin=260,
    )


def build_two_stage_selection_diagram() -> Diagram:
    """Build the concise two-stage selection and fresh-refit diagram."""

    source = _node(
        "selection-eligible-source",
        80,
        285,
        600,
        210,
        "Chronological source rows",
        "One source; both arms use the same time-assigned selection blocks",
        fill=YELLOW_FILL,
        stroke=YELLOW_STROKE,
        wrap_chars=38,
    )
    trial_training = _node(
        "selection-optuna-training-set",
        850,
        170,
        620,
        190,
        "Arm-specific Optuna training sample",
        (
            "Natural-prevalence: fixed reservoir\n"
            f"Sampled: fixed 1:{CASE_CONTROL_NEGATIVES_PER_POSITIVE} pool\n"
            f"Maximum {DEFAULT_OPTUNA_TRAINING_ROWS:,} rows per arm; shared by its trials"
        ),
        fill=PURPLE_FILL,
        stroke=PURPLE_STROKE,
        wrap_chars=36,
    )
    search_validation = _node(
        "selection-search-validation-set",
        850,
        460,
        620,
        190,
        "Search-validation set",
        (
            f"Shared natural-distribution block; maximum "
            f"{DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS:,} rows; early stopping and ranking"
        ),
        fill=BLUE_FILL,
        stroke=BLUE_STROKE,
        wrap_chars=36,
    )
    optuna_search = _node(
        "selection-optuna-search",
        1650,
        315,
        600,
        210,
        f"{DEFAULT_OPTUNA_TRIALS} Optuna trials per arm",
        "Search separately within each arm; rank trials by average precision",
        fill=AMBER_FILL,
        stroke=AMBER_STROKE,
        wrap_chars=38,
    )
    top_k = _node(
        "selection-top-k",
        2450,
        315,
        520,
        210,
        f"Top {DEFAULT_OPTUNA_CONFIRMATION_TOP_K} candidates per arm",
        "Advance each arm's strongest search results to the later holdout",
        fill=AMBER_FILL,
        stroke=AMBER_STROKE,
        wrap_chars=34,
    )
    confirmation = _node(
        "selection-confirmation-set",
        2450,
        670,
        520,
        200,
        "Confirmation set",
        "Shared later natural-distribution holdout; all eligible rows by default",
        fill=TEAL_FILL,
        stroke=TEAL_STROKE,
        wrap_chars=34,
    )
    confirmation_evaluation = _node(
        "selection-confirm-top-k",
        3190,
        430,
        680,
        250,
        "Confirm Top-K per arm",
        (
            "Refit each candidate with fixed search-derived boosting iterations; "
            "no early stopping or threshold reselection"
        ),
        fill=TEAL_FILL,
        stroke=TEAL_STROKE,
        wrap_chars=43,
    )
    transfer = _node(
        "selection-transfer-contract",
        780,
        905,
        2840,
        150,
        "Selection-to-refit contract",
        (
            "For each arm, only the confirmed hyperparameters and fixed search-derived "
            "boosting-iteration count are transferred; the fitted model is discarded and "
            "refitted from scratch."
        ),
        fill=GREEN_FILL,
        stroke=GREEN_STROKE,
        title_size=24,
        body_size=20,
        wrap_chars=145,
    )

    final_source = _node(
        "selection-fresh-final-source",
        80,
        1200,
        650,
        205,
        "Fresh outer fitting interval",
        "Reread the eligible fitting rows for both arms before the calibration purge",
        fill=YELLOW_FILL,
        stroke=YELLOW_STROKE,
        wrap_chars=41,
    )
    final_sampling = _node(
        "selection-final-sampling",
        850,
        1200,
        650,
        205,
        "Arm-specific final fitting data",
        (
            "Natural-prevalence: all eligible rows\n"
            f"Sampled: fresh 1:{CASE_CONTROL_NEGATIVES_PER_POSITIVE} pool\n"
            "Neither retains the Optuna row cap"
        ),
        fill=PURPLE_FILL,
        stroke=PURPLE_STROKE,
        wrap_chars=41,
    )
    final_refit = _node(
        "selection-final-refit",
        1620,
        1200,
        650,
        205,
        "Final LightGBM refit",
        "Train one new model per arm from scratch on its fresh final fitting data",
        fill=GREEN_FILL,
        stroke=GREEN_STROKE,
        wrap_chars=40,
    )
    calibration = _node(
        "selection-calibration-set",
        2390,
        1200,
        450,
        205,
        "Calibration set",
        "Fit probability calibration per arm",
        fill=BLUE_FILL,
        stroke=BLUE_STROKE,
        title_size=24,
        body_size=19,
        wrap_chars=27,
    )
    threshold = _node(
        "selection-threshold-selection-set",
        2960,
        1200,
        500,
        205,
        "Threshold-selection set",
        "Choose the MCC threshold per arm",
        fill=TEAL_FILL,
        stroke=TEAL_STROKE,
        title_size=23,
        body_size=19,
        wrap_chars=31,
    )
    test = _node(
        "selection-test-set",
        3580,
        1200,
        340,
        205,
        "Test set",
        "One-time final evaluation per arm",
        fill=NEUTRAL_FILL,
        stroke=NEUTRAL_STROKE,
        title_size=24,
        body_size=18,
        wrap_chars=22,
    )

    boxes = (
        source,
        trial_training,
        search_validation,
        optuna_search,
        top_k,
        confirmation,
        confirmation_evaluation,
        transfer,
        final_source,
        final_sampling,
        final_refit,
        calibration,
        threshold,
        test,
    )
    connectors = (
        Connector(
            (
                (source.right, source.center_y),
                (760, source.center_y),
                (760, trial_training.center_y),
                (trial_training.x, trial_training.center_y),
            )
        ),
        Connector(
            (
                (source.right, source.center_y),
                (760, source.center_y),
                (760, search_validation.center_y),
                (search_validation.x, search_validation.center_y),
            )
        ),
        Connector(
            (
                (source.center_x, source.bottom),
                (source.center_x, confirmation.center_y),
                (confirmation.x, confirmation.center_y),
            ),
            color=YELLOW_STROKE,
            key="eligible-source-to-confirmation-set",
        ),
        Connector(
            (
                (trial_training.right, trial_training.center_y),
                (1560, trial_training.center_y),
                (1560, optuna_search.center_y),
                (optuna_search.x, optuna_search.center_y),
            )
        ),
        Connector(
            (
                (search_validation.right, search_validation.center_y),
                (1560, search_validation.center_y),
                (1560, optuna_search.center_y),
                (optuna_search.x, optuna_search.center_y),
            )
        ),
        Connector(
            ((optuna_search.right, optuna_search.center_y), (top_k.x, top_k.center_y))
        ),
        Connector(
            (
                (top_k.right, top_k.center_y),
                (3070, top_k.center_y),
                (3070, confirmation_evaluation.center_y),
                (confirmation_evaluation.x, confirmation_evaluation.center_y),
            )
        ),
        Connector(
            (
                (confirmation.right, confirmation.center_y),
                (3070, confirmation.center_y),
                (3070, confirmation_evaluation.center_y),
                (confirmation_evaluation.x, confirmation_evaluation.center_y),
            )
        ),
        Connector(
            (
                (confirmation_evaluation.center_x, confirmation_evaluation.bottom),
                (confirmation_evaluation.center_x, transfer.y),
            )
        ),
        Connector(
            (
                (final_source.right, final_source.center_y),
                (final_sampling.x, final_sampling.center_y),
            )
        ),
        Connector(
            (
                (final_sampling.right, final_sampling.center_y),
                (final_refit.x, final_refit.center_y),
            )
        ),
        Connector(
            (
                (transfer.center_x, transfer.bottom),
                (transfer.center_x, 1120),
                (final_refit.center_x, 1120),
                (final_refit.center_x, final_refit.y),
            ),
            color=GREEN_STROKE,
            dashed=True,
        ),
        Connector(
            (
                (final_refit.right, final_refit.center_y),
                (calibration.x, calibration.center_y),
            )
        ),
        Connector(
            (
                (calibration.right, calibration.center_y),
                (threshold.x, threshold.center_y),
            )
        ),
        Connector(((threshold.right, threshold.center_y), (test.x, test.center_y))),
    )
    labels = (
        TextLabel(
            80,
            125,
            "Stage 1 · separate search and independent confirmation per arm",
            size=24,
            anchor="start",
            weight="700",
        ),
        TextLabel(
            1580,
            740,
            "same chronological source · later holdout block",
            size=20,
            color=YELLOW_STROKE,
            weight="700",
        ),
        TextLabel(
            80,
            1135,
            "Stage 2 · final refit and outer evaluation",
            size=24,
            anchor="start",
            weight="700",
        ),
    )
    return Diagram(
        title="Two-stage Optuna selection and final LightGBM refit",
        subtitle=(
            "Both tuning arms · shared time split · arm-specific fitting populations"
        ),
        description=(
            f"Each tuning arm runs {DEFAULT_OPTUNA_TRIALS} trials on a fixed sample capped "
            f"at {DEFAULT_OPTUNA_TRAINING_ROWS:,} rows. The natural-prevalence arm uses a "
            f"target-independent reservoir, while the sampled arm uses a 1:"
            f"{CASE_CONTROL_NEGATIVES_PER_POSITIVE} case-control pool. Both use the same "
            f"natural-distribution search-validation block of at most "
            f"{DEFAULT_OPTUNA_SEARCH_VALIDATION_ROWS:,} rows. The best "
            f"{DEFAULT_OPTUNA_CONFIRMATION_TOP_K} candidates per arm are compared on the "
            "later confirmation set without additional early stopping or threshold "
            "reselection. For each arm, only the confirmed hyperparameters and fixed "
            "search-derived boosting-iteration count are transferred. The natural-"
            "prevalence arm then rereads every eligible outer-fitting row, while the sampled "
            f"arm draws a fresh 1:{CASE_CONTROL_NEGATIVES_PER_POSITIVE} pool. A new model is "
            "fitted from scratch without the Optuna row cap before separate calibration, "
            "threshold selection, and one-time testing."
        ),
        boxes=boxes,
        connectors=connectors,
        labels=labels,
        legend=(),
        width=TWO_STAGE_SELECTION_WIDTH,
        height=TWO_STAGE_SELECTION_HEIGHT,
        figure_width_inches=FLOW_FIGURE_WIDTH_INCHES,
        subtitle_margin=260,
    )


def build_chronological_partitioning_svg() -> str:
    """Return the accessible chronological partitioning SVG document."""

    return render_svg(build_chronological_partitioning_diagram())


def build_two_stage_selection_svg() -> str:
    """Return the accessible two-stage selection and refit SVG document."""

    return render_svg(build_two_stage_selection_diagram())


def _absolute_path(path: Path) -> Path:
    return path if path.is_absolute() else Path.cwd() / path


def write_optuna_training_flow_assets(
    chronological_output_path: Path,
    selection_output_path: Path,
    *,
    thesis_images_dir: Path | None = None,
) -> list[Path]:
    """Write both SVGs and optional synchronized thesis PDF/PNG assets."""

    diagrams = (
        (
            _absolute_path(chronological_output_path),
            build_chronological_partitioning_diagram(),
        ),
        (_absolute_path(selection_output_path), build_two_stage_selection_diagram()),
    )
    targets = list(diagrams)
    if thesis_images_dir is not None:
        thesis_dir = _absolute_path(thesis_images_dir)
        for output_path, diagram in diagrams:
            thesis_stem = thesis_dir / output_path.stem
            for suffix in (".svg", ".pdf", ".png"):
                targets.append((thesis_stem.with_suffix(suffix), diagram))

    written: list[Path] = []
    seen: set[Path] = set()
    for target, target_diagram in targets:
        resolved = target.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.suffix.lower() == ".svg":
            target.write_text(
                render_svg(target_diagram),
                encoding="utf-8",
                newline="\n",
            )
        else:
            render_matplotlib(target_diagram, target)
        written.append(target)
    return written


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Generate the time-split Optuna training diagrams for both tuning arms."
    )
    parser.add_argument(
        "--chronological-output",
        type=Path,
        default=DEFAULT_CHRONOLOGICAL_PARTITIONING_OUTPUT,
        help=(
            "Chronological partitioning SVG path. Defaults to "
            f"{DEFAULT_CHRONOLOGICAL_PARTITIONING_OUTPUT.relative_to(PROJECT_ROOT)}."
        ),
    )
    parser.add_argument(
        "--selection-output",
        type=Path,
        default=DEFAULT_TWO_STAGE_SELECTION_OUTPUT,
        help=(
            "Two-stage selection SVG path. Defaults to "
            f"{DEFAULT_TWO_STAGE_SELECTION_OUTPUT.relative_to(PROJECT_ROOT)}."
        ),
    )
    parser.add_argument(
        "--thesis-images-dir",
        type=Path,
        help="Also write matching SVG, vector PDF, and 300 dpi PNG thesis assets.",
    )
    return parser.parse_args()


def main() -> None:
    """Generate the requested Optuna training-flow assets."""

    args = parse_args()
    written = write_optuna_training_flow_assets(
        args.chronological_output,
        args.selection_output,
        thesis_images_dir=args.thesis_images_dir,
    )
    for path in written:
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
