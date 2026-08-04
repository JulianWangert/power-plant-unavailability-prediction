"""Command-line workflow for model-input missingness analyses."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection

from exploratory_data_analysis.common import (
    DEFAULT_MIN_ANALYSIS_YEAR,
    DEFAULT_MAX_ANALYSIS_YEAR,
    LOCAL_TIMEZONE,
    get_target_engine,
)
from exploratory_data_analysis.data_quality.input_missingness.analysis import (
    central_column_metadata,
    model_column_metadata,
    native_column_metadata,
    population_counts_match,
    project_model_feature_missingness,
    reshape_column_counts,
    reshape_family_counts,
    reshape_model_completeness,
)
from exploratory_data_analysis.data_quality.input_missingness.contracts import (
    CANONICAL_MODEL_AUDIT_DATASETS,
    MODEL_INPUT_PROFILES,
    NATIVE_SOURCE_PROFILES,
    OUTPUT_DIR,
    OUTPUT_LAYOUT,
    ModelInputProfile,
)
from exploratory_data_analysis.data_quality.input_missingness.queries import (
    CENTRAL_RELATION,
    CENTRAL_SCHEMA,
    central_input_columns,
    read_query,
    render_central_resource_query,
    render_central_yearly_query,
    render_model_completeness_query,
    render_model_feature_query,
    render_native_source_query,
    validate_relation_columns,
)
from exploratory_data_analysis.data_quality.input_missingness.reporting import (
    write_reports,
)
from exploratory_data_analysis.output_contract import EdaOutputLayout


DEFAULT_STATEMENT_TIMEOUT_MINUTES = 45


def _configure_read_only_transaction(
    connection: Connection,
    *,
    statement_timeout_minutes: int,
) -> None:
    connection.execute(text("SET TRANSACTION READ ONLY"))
    connection.execute(text(f"SET LOCAL TIME ZONE '{LOCAL_TIMEZONE}'"))
    connection.execute(
        text(f"SET LOCAL statement_timeout = '{statement_timeout_minutes:d}min'")
    )


def _profile_by_dataset(dataset: str) -> ModelInputProfile:
    for profile in MODEL_INPUT_PROFILES:
        if profile.dataset == dataset:
            return profile
    raise KeyError(f"Unknown model input dataset: {dataset}")


def _load_central_tables(
    connection: Connection,
    *,
    max_analysis_year: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    columns = central_input_columns()
    validate_relation_columns(
        connection,
        schema=CENTRAL_SCHEMA,
        relation=CENTRAL_RELATION,
        expected_columns=("timestamp", "is_observed_study_hour", *columns),
    )

    print("Profiling joined central input columns by year...", flush=True)
    yearly_raw = read_query(
        connection,
        render_central_yearly_query(),
        {"max_analysis_year": max_analysis_year},
    )
    central_columns = reshape_column_counts(
        yearly_raw,
        columns=columns,
        dataset="central_joined_inputs",
        relation=f"{CENTRAL_SCHEMA}.{CENTRAL_RELATION}",
        column_metadata=central_column_metadata(),
    )
    central_families = reshape_family_counts(
        yearly_raw,
        dataset="central_joined_inputs",
        relation=f"{CENTRAL_SCHEMA}.{CENTRAL_RELATION}",
    )

    print("Profiling joined input-family coverage by resource...", flush=True)
    resource_raw = read_query(
        connection,
        render_central_resource_query(),
        {"max_analysis_year": max_analysis_year},
    )
    central_resources = reshape_family_counts(
        resource_raw,
        dataset="central_joined_inputs",
        relation=f"{CENTRAL_SCHEMA}.{CENTRAL_RELATION}",
        resource_column="resource_eic",
    )
    return central_columns, central_families, central_resources


def _load_native_source_missingness(
    connection: Connection,
    *,
    max_analysis_year: int,
) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for profile in NATIVE_SOURCE_PROFILES:
        validate_relation_columns(
            connection,
            schema=profile.schema,
            relation=profile.relation,
            expected_columns=profile.columns,
        )
        print(f"Profiling native source {profile.qualified_relation}...", flush=True)
        raw = read_query(
            connection,
            render_native_source_query(profile),
            {"max_analysis_year": max_analysis_year},
        )
        frames.append(
            reshape_column_counts(
                raw,
                columns=profile.columns,
                dataset=profile.name,
                relation=profile.qualified_relation,
                column_metadata=native_column_metadata(profile),
            )
        )
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _load_model_completeness(
    connection: Connection,
    *,
    max_analysis_year: int,
) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for profile in MODEL_INPUT_PROFILES:
        validate_relation_columns(
            connection,
            schema=profile.schema,
            relation=profile.relation,
            expected_columns=("timestamp", *profile.feature_columns),
        )
        print(
            f"Checking complete-case rows in {profile.qualified_relation}...",
            flush=True,
        )
        raw = read_query(
            connection,
            render_model_completeness_query(profile),
            {"max_analysis_year": max_analysis_year},
        )
        frames.append(reshape_model_completeness(raw, profile=profile))
    return pd.concat(frames, ignore_index=True)


def _load_direct_model_feature_missingness(
    connection: Connection,
    *,
    profile: ModelInputProfile,
    max_analysis_year: int,
) -> pd.DataFrame:
    print(
        f"Counting missing values for {len(profile.feature_columns):,} fixed "
        f"features in {profile.qualified_relation}...",
        flush=True,
    )
    raw = read_query(
        connection,
        render_model_feature_query(profile),
        {"max_analysis_year": max_analysis_year},
    )
    result = reshape_column_counts(
        raw,
        columns=profile.feature_columns,
        dataset=profile.dataset,
        relation=profile.qualified_relation,
        column_metadata=model_column_metadata(profile),
    )
    result["audit_source_relation"] = profile.qualified_relation
    result["population_projection"] = "direct audit"
    return result


def _load_model_feature_missingness(
    connection: Connection,
    *,
    completeness: pd.DataFrame,
    max_analysis_year: int,
) -> pd.DataFrame:
    audited: dict[str, pd.DataFrame] = {}
    for dataset in CANONICAL_MODEL_AUDIT_DATASETS:
        profile = _profile_by_dataset(dataset)
        audited[dataset] = _load_direct_model_feature_missingness(
            connection,
            profile=profile,
            max_analysis_year=max_analysis_year,
        )

    for target_profile in MODEL_INPUT_PROFILES:
        if target_profile.dataset in audited:
            continue
        canonical_dataset = f"known_futures_{target_profile.model_type}"
        canonical_profile = _profile_by_dataset(canonical_dataset)
        if population_counts_match(
            completeness,
            left_dataset=target_profile.dataset,
            right_dataset=canonical_dataset,
        ):
            audited[target_profile.dataset] = project_model_feature_missingness(
                audited[canonical_dataset],
                canonical_profile=canonical_profile,
                target_profile=target_profile,
            )
            print(
                f"Projected shared feature counts to {target_profile.qualified_relation} "
                "after verifying identical yearly row counts.",
                flush=True,
            )
        else:
            audited[target_profile.dataset] = _load_direct_model_feature_missingness(
                connection,
                profile=target_profile,
                max_analysis_year=max_analysis_year,
            )

    return pd.concat(
        [audited[profile.dataset] for profile in MODEL_INPUT_PROFILES],
        ignore_index=True,
    )


def run_input_missingness_analysis(
    *,
    max_analysis_year: int = DEFAULT_MAX_ANALYSIS_YEAR,
    statement_timeout_minutes: int = DEFAULT_STATEMENT_TIMEOUT_MINUTES,
    audit_native_sources: bool = True,
    audit_all_model_features: bool = True,
    output_dir: Path = OUTPUT_DIR,
) -> dict[str, pd.DataFrame]:
    """Run all configured missing-value analyses and persist their outputs."""

    if max_analysis_year < DEFAULT_MIN_ANALYSIS_YEAR:
        raise ValueError(
            "max_analysis_year must be at least "
            f"{DEFAULT_MIN_ANALYSIS_YEAR}."
        )
    if statement_timeout_minutes < 1:
        raise ValueError("statement_timeout_minutes must be greater than 0.")

    layout = (
        OUTPUT_LAYOUT
        if Path(output_dir) == OUTPUT_DIR
        else EdaOutputLayout.for_root(
            output_dir,
            domain="data_quality",
            workflow="input_missingness",
        )
    )
    engine = get_target_engine()
    try:
        with engine.connect() as connection:
            _configure_read_only_transaction(
                connection,
                statement_timeout_minutes=statement_timeout_minutes,
            )
            central_columns, central_families, central_resources = _load_central_tables(
                connection,
                max_analysis_year=max_analysis_year,
            )
            model_completeness = _load_model_completeness(
                connection,
                max_analysis_year=max_analysis_year,
            )
            model_features = (
                _load_model_feature_missingness(
                    connection,
                    completeness=model_completeness,
                    max_analysis_year=max_analysis_year,
                )
                if audit_all_model_features
                else pd.DataFrame()
            )
            native_sources = (
                _load_native_source_missingness(
                    connection,
                    max_analysis_year=max_analysis_year,
                )
                if audit_native_sources
                else pd.DataFrame()
            )
    finally:
        engine.dispose()

    tables = {
        "central_columns": central_columns,
        "central_families": central_families,
        "central_resources": central_resources,
        "native_sources": native_sources,
        "model_completeness": model_completeness,
        "model_features": model_features,
    }
    layout.cleanup_from_manifest()
    layout.prepare()
    write_reports(
        tables,
        max_analysis_year=max_analysis_year,
        layout=layout,
    )
    layout.finalize(
        generator=(
            "exploratory_data_analysis.data_quality.input_missingness.workflow:"
            "run_input_missingness_analysis"
        ),
        metadata={
            "max_analysis_year": max_analysis_year,
            "audit_native_sources": audit_native_sources,
            "audit_all_model_features": audit_all_model_features,
        },
    )
    print(f"Input missingness EDA written to: {layout.root}", flush=True)
    return tables


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Audit explicit and join-level missings in model input tables."
    )
    parser.add_argument(
        "--max-analysis-year",
        type=int,
        default=DEFAULT_MAX_ANALYSIS_YEAR,
    )
    parser.add_argument(
        "--statement-timeout-minutes",
        type=int,
        default=DEFAULT_STATEMENT_TIMEOUT_MINUTES,
    )
    parser.add_argument(
        "--skip-native-source-audit",
        action="store_true",
        help="Skip explicit null counts inside native source rows.",
    )
    parser.add_argument(
        "--skip-full-model-feature-audit",
        action="store_true",
        help="Skip exact per-feature null counts; model row completeness is still checked.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="Workflow root for figures, tables, reports, and metadata.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the command-line workflow."""

    args = parse_args()
    run_input_missingness_analysis(
        max_analysis_year=args.max_analysis_year,
        statement_timeout_minutes=args.statement_timeout_minutes,
        audit_native_sources=not args.skip_native_source_audit,
        audit_all_model_features=not args.skip_full_model_feature_audit,
        output_dir=args.output_dir,
    )


if __name__ == "__main__":
    main()
