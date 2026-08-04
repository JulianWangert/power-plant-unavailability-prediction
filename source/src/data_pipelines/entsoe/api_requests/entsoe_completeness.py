"""Coverage checks shared by ENTSO-E time-series importers."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from database.postgres_relations import (
    inspector_get_columns,
    inspector_has_table,
    quote_existing_identifier,
    relation_sql,
)


def year_has_complete_timestamp_grid(
    engine: Engine,
    year: int,
    table_name: str,
    frequency: str,
    *,
    required_non_null_columns: tuple[str, ...] = (),
    required_any_non_null_columns: tuple[str, ...] = (),
    required_anchor_column: str | None = None,
    anchor_frequency: str | None = None,
) -> bool:
    """Return whether a yearly UTC grid satisfies its source-value contract.

    The check deliberately verifies the complete regular timestamp grid rather
    than treating an arbitrary non-empty partial year as complete. Columns in
    ``required_non_null_columns`` must all be populated at every timestamp.
    Columns in ``required_any_non_null_columns`` require at least one populated
    source value per timestamp. An optional anchor contract additionally
    requires one non-null anchor value exactly at every fixed-width period start.
    """

    year_start = pd.Timestamp(year=year, month=1, day=1, tz="UTC")
    year_end = pd.Timestamp(year=year + 1, month=1, day=1, tz="UTC")
    return period_has_complete_timestamp_grid(
        engine,
        year_start,
        year_end,
        table_name,
        frequency,
        required_non_null_columns=required_non_null_columns,
        required_any_non_null_columns=required_any_non_null_columns,
        required_anchor_column=required_anchor_column,
        anchor_frequency=anchor_frequency,
    )


def period_has_complete_timestamp_grid(
    engine: Engine,
    period_start: pd.Timestamp,
    period_end: pd.Timestamp,
    table_name: str,
    frequency: str,
    *,
    required_non_null_columns: tuple[str, ...] = (),
    required_any_non_null_columns: tuple[str, ...] = (),
    required_anchor_column: str | None = None,
    anchor_frequency: str | None = None,
) -> bool:
    """Return whether a half-open UTC period has exactly the expected grid and values."""

    if period_start.tzinfo is None or period_end.tzinfo is None:
        raise ValueError("ENTSO-E completeness periods must be timezone-aware.")
    normalized_start = period_start.tz_convert("UTC")
    normalized_end = period_end.tz_convert("UTC")
    if normalized_end <= normalized_start:
        raise ValueError("ENTSO-E completeness period_end must be later than period_start.")
    if (required_anchor_column is None) != (anchor_frequency is None):
        raise ValueError(
            "required_anchor_column and anchor_frequency must either both be set or both be omitted."
        )

    inspector = inspect(engine)
    if not inspector_has_table(inspector, table_name):
        return False

    table_columns = {
        str(column["name"])
        for column in inspector_get_columns(inspector, table_name)
    }
    required_columns = {
        "timestamp",
        *required_non_null_columns,
        *required_any_non_null_columns,
    }
    if required_anchor_column is not None:
        required_columns.add(required_anchor_column)
    missing_columns = sorted(required_columns.difference(table_columns))
    if missing_columns:
        raise RuntimeError(
            f"Cannot verify ENTSO-E coverage because {table_name} is missing required columns: "
            f"{missing_columns}. Provision the documented current schema before reimporting data."
        )

    non_null_predicate = "".join(
        f" AND actual.{quote_existing_identifier(column)} IS NOT NULL"
        for column in required_non_null_columns
    )
    any_non_null_predicate = ""
    if required_any_non_null_columns:
        alternatives = " OR ".join(
            f"actual.{quote_existing_identifier(column)} IS NOT NULL"
            for column in required_any_non_null_columns
        )
        any_non_null_predicate = f" AND ({alternatives})"

    anchor_predicate = "TRUE"
    if required_anchor_column is not None:
        anchor_column_sql = quote_existing_identifier(required_anchor_column)
        anchor_predicate = f"""
            NOT EXISTS (
                SELECT 1
                FROM generate_series(
                    :year_start,
                    :year_end - CAST(:anchor_frequency AS interval),
                    CAST(:anchor_frequency AS interval)
                ) AS anchor_period(period_start)
                WHERE NOT EXISTS (
                    SELECT 1
                    FROM {relation_sql(table_name)} AS anchor
                    WHERE anchor."timestamp" = anchor_period.period_start
                      AND anchor.{anchor_column_sql} IS NOT NULL
                )
            )
        """

    try:
        with engine.connect() as connection:
            result = connection.execute(
                text(
                    f"""
                    SELECT
                        NOT EXISTS (
                            SELECT 1
                            FROM generate_series(
                                :year_start,
                                :year_end - CAST(:frequency AS interval),
                                CAST(:frequency AS interval)
                            ) AS expected("timestamp")
                            WHERE NOT EXISTS (
                                SELECT 1
                                FROM {relation_sql(table_name)} AS actual
                                WHERE actual."timestamp" = expected."timestamp"
                                {non_null_predicate}
                                {any_non_null_predicate}
                            )
                        )
                        AND (
                            SELECT count(*)
                            FROM {relation_sql(table_name)} AS actual_count
                            WHERE actual_count."timestamp" >= :year_start
                              AND actual_count."timestamp" < :year_end
                        ) = (
                            SELECT count(*)
                            FROM generate_series(
                                :year_start,
                                :year_end - CAST(:frequency AS interval),
                                CAST(:frequency AS interval)
                            ) AS expected_count("timestamp")
                        )
                        AND ({anchor_predicate})
                    """
                ),
                {
                    "year_start": normalized_start,
                    "year_end": normalized_end,
                    "frequency": frequency,
                    "anchor_frequency": anchor_frequency,
                },
            ).scalar_one()
        return bool(result)
    except SQLAlchemyError as exc:
        raise RuntimeError(
            f"Could not verify ENTSO-E timestamp coverage for {table_name} in "
            f"[{normalized_start}, {normalized_end}); "
            "the database error must be resolved before starting an API reimport."
        ) from exc
