"""Orchestrate the class-imbalance analysis and command-line workflow."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from exploratory_data_analysis.common import (
    DEFAULT_MAX_ANALYSIS_YEAR,
    get_target_engine,
)
from exploratory_data_analysis.overview.class_imbalance.analysis import (
    add_distribution_metrics,
    add_doc_type_distribution_metrics,
    aggregate_doc_type_duplicate_rows,
    aggregate_duplicate_rows,
    build_overall_distribution,
    build_overall_doc_type_distribution,
    build_summary,
    complete_missing_class_rows,
)
from exploratory_data_analysis.overview.class_imbalance.contracts import (
    DEFAULT_SCHEMA,
    OUTPUT_DIR,
    OUTPUT_LAYOUT,
    STAGE_META_COLUMNS,
)
from exploratory_data_analysis.overview.class_imbalance.queries import (
    load_doc_type_stage_frames,
    load_stage_frames,
    stage_definitions,
)
from exploratory_data_analysis.overview.class_imbalance.reporting import (
    plot_new_outage_start_psr_share,
    plot_psr_stage_share,
    save_csv,
    write_markdown_report,
)
from exploratory_data_analysis.output_contract import EdaOutputLayout
from exploratory_data_analysis.paths import PROJECT_ROOT


def run_class_imbalance_analysis(
    *,
    schema: str = DEFAULT_SCHEMA,
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
    include_analytics: bool = True,
    output_dir: Path = OUTPUT_DIR,
) -> dict[str, pd.DataFrame]:
    """Run class imbalance analysis."""
    layout = (
        OUTPUT_LAYOUT
        if Path(output_dir) == OUTPUT_DIR
        else EdaOutputLayout.for_root(
            output_dir,
            domain="overview",
            workflow="class_imbalance",
        )
    )
    engine = get_target_engine()
    definitions = stage_definitions()

    raw_by_psr, skipped = load_stage_frames(
        engine,
        schema,
        max_analysis_year,
        include_analytics=include_analytics,
    )
    raw_by_psr = aggregate_duplicate_rows(raw_by_psr)
    by_psr_counts = complete_missing_class_rows(raw_by_psr, definitions)
    by_psr_distribution = add_distribution_metrics(
        by_psr_counts, [*STAGE_META_COLUMNS, "psr_type"]
    )
    overall_distribution = build_overall_distribution(by_psr_distribution)
    overall_summary = build_summary(overall_distribution, STAGE_META_COLUMNS)
    by_psr_summary = build_summary(
        by_psr_distribution, [*STAGE_META_COLUMNS, "psr_type"]
    )

    raw_doc_type_by_psr, doc_type_skipped = load_doc_type_stage_frames(
        engine,
        schema,
        max_analysis_year,
    )
    skipped.extend(doc_type_skipped)
    doc_type_by_psr_counts = aggregate_doc_type_duplicate_rows(raw_doc_type_by_psr)
    doc_type_by_psr_distribution = add_doc_type_distribution_metrics(
        doc_type_by_psr_counts,
        [*STAGE_META_COLUMNS, "psr_type", "class_label"],
    )
    doc_type_distribution = build_overall_doc_type_distribution(doc_type_by_psr_counts)

    layout.cleanup_from_manifest()
    layout.prepare()
    save_csv(overall_distribution, layout.tables / "class_imbalance_by_stage.csv")
    save_csv(
        by_psr_distribution,
        layout.tables / "class_imbalance_by_stage_psr_type.csv",
    )
    save_csv(overall_summary, layout.tables / "class_imbalance_stage_summary.csv")
    save_csv(
        by_psr_summary,
        layout.tables / "class_imbalance_stage_summary_by_psr_type.csv",
    )
    save_csv(
        doc_type_distribution,
        layout.tables / "doc_type_distribution_by_stage.csv",
    )
    save_csv(
        doc_type_by_psr_distribution,
        layout.tables / "doc_type_distribution_by_stage_psr_type.csv",
    )

    plot_psr_stage_share(
        by_psr_distribution,
        stage_key="hourly_current_status",
        output_path=layout.figures / "hourly_current_status_by_psr_type_percent.png",
        title="Hourly current outage status by PSR type",
    )
    plot_new_outage_start_psr_share(
        by_psr_distribution,
        stage_key="hourly_new_outage_starts",
        output_path=(
            layout.figures / "hourly_new_outage_starts_by_psr_type_percent.png"
        ),
        title=(
            "Hourly outage-state distribution and incidence of new outage starts "
            "by PSR type"
        ),
    )
    write_markdown_report(
        layout.reports / "class_imbalance_summary.md",
        max_analysis_year=max_analysis_year,
        overall_summary=overall_summary,
        doc_type_distribution=doc_type_distribution,
        skipped=skipped,
    )
    layout.finalize(
        generator=(
            "exploratory_data_analysis.overview.class_imbalance.workflow:"
            "run_class_imbalance_analysis"
        ),
        metadata={
            "max_analysis_year": max_analysis_year,
            "include_analytics": include_analytics,
            "stage_count": len(definitions),
        },
    )
    print(f"Class imbalance pipeline analysis written to: {layout.root}")
    return {
        "overall_distribution": overall_distribution,
        "by_psr_distribution": by_psr_distribution,
        "overall_summary": overall_summary,
        "by_psr_summary": by_psr_summary,
        "doc_type_distribution": doc_type_distribution,
        "doc_type_by_psr_distribution": doc_type_by_psr_distribution,
    }


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Build thesis-ready class-imbalance tables across raw outage data, "
            "hourly modelling rows, and analytics target windows."
        )
    )
    parser.add_argument(
        "--max-analysis-year", type=int, default=DEFAULT_MAX_ANALYSIS_YEAR
    )
    parser.add_argument(
        "--skip-analytics",
        action="store_true",
        help="Skip the optional ml.known_futures target-window distributions.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(OUTPUT_DIR.relative_to(PROJECT_ROOT)),
        help=f"Output directory relative to project root (default: {OUTPUT_DIR.relative_to(PROJECT_ROOT)}).",
    )
    return parser.parse_args()


def main() -> None:
    """Run the module command-line workflow."""
    args = parse_args()
    if args.max_analysis_year < 1:
        raise ValueError("--max-analysis-year must be a positive integer")
    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = PROJECT_ROOT / output_dir
    run_class_imbalance_analysis(
        max_analysis_year=args.max_analysis_year,
        include_analytics=not args.skip_analytics,
        output_dir=output_dir,
    )


if __name__ == "__main__":
    main()
