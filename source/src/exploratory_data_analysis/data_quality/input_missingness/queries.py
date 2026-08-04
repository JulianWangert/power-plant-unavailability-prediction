"""SQL rendering and database reads for the input-missingness EDA."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection

from exploratory_data_analysis.common import LOCAL_TIMEZONE
from exploratory_data_analysis.data_quality.input_missingness.contracts import (
    INPUT_FAMILIES,
    InputFamily,
    ModelInputProfile,
    NativeSourceProfile,
)


CENTRAL_SCHEMA = "analytics"
CENTRAL_RELATION = "timeseries"


def quote_identifier(identifier: str) -> str:
    """Quote one PostgreSQL identifier."""

    return '"' + identifier.replace('"', '""') + '"'


def qualified_name(schema: str, relation: str) -> str:
    """Return a safely quoted schema-qualified relation name."""

    return f"{quote_identifier(schema)}.{quote_identifier(relation)}"


def ordered_unique(values: Iterable[str]) -> tuple[str, ...]:
    """Return values once while preserving their declared order."""

    return tuple(dict.fromkeys(values))


def central_input_columns(
    families: Iterable[InputFamily] = INPUT_FAMILIES,
) -> tuple[str, ...]:
    """Return the exact central input columns covered by the EDA."""

    return ordered_unique(column for family in families for column in family.columns)


def validate_relation_columns(
    connection: Connection,
    *,
    schema: str,
    relation: str,
    expected_columns: Iterable[str],
) -> None:
    """Raise when a documented relation is absent or lacks required columns."""

    available = {
        str(value)
        for value in connection.execute(
            text(
                """
                SELECT attribute.attname
                FROM pg_class AS relation
                JOIN pg_namespace AS namespace
                  ON namespace.oid = relation.relnamespace
                JOIN pg_attribute AS attribute
                  ON attribute.attrelid = relation.oid
                WHERE namespace.nspname = :schema
                  AND relation.relname = :relation
                  AND relation.relkind IN ('r', 'p', 'v', 'm', 'f')
                  AND attribute.attnum > 0
                  AND NOT attribute.attisdropped
                """
            ),
            {"schema": schema, "relation": relation},
        ).scalars()
    }
    if not available:
        raise RuntimeError(
            f"Required PostgreSQL relation {schema}.{relation} is unavailable."
        )

    missing = [column for column in expected_columns if column not in available]
    if missing:
        preview = ", ".join(missing[:10])
        suffix = "" if len(missing) <= 10 else f" (+{len(missing) - 10} more)"
        raise RuntimeError(
            f"Relation {schema}.{relation} is missing {len(missing)} documented "
            f"EDA columns: {preview}{suffix}."
        )


def read_query(
    connection: Connection,
    query: str,
    params: dict[str, object] | None = None,
) -> pd.DataFrame:
    """Execute one read-only EDA query on the shared connection."""

    return pd.read_sql_query(text(query), connection, params=params)


def non_null_alias(index: int) -> str:
    """Return the stable SQL alias for one non-null count."""

    return f"nonnull_{index:03d}"


def family_complete_alias(index: int) -> str:
    """Return the stable SQL alias for one complete-family count."""

    return f"family_complete_{index:03d}"


def family_fully_missing_alias(index: int) -> str:
    """Return the stable SQL alias for one all-fields-missing count."""

    return f"family_fully_missing_{index:03d}"


def _non_null_selects(columns: Iterable[str], *, alias: str) -> list[str]:
    return [
        f"count({alias}.{quote_identifier(column)}) AS {quote_identifier(non_null_alias(index))}"
        for index, column in enumerate(columns)
    ]


def _family_selects(
    families: Iterable[InputFamily],
    *,
    alias: str,
) -> list[str]:
    selects: list[str] = []
    for index, family in enumerate(families):
        all_present = " AND ".join(
            f"{alias}.{quote_identifier(column)} IS NOT NULL"
            for column in family.columns
        )
        all_missing = " AND ".join(
            f"{alias}.{quote_identifier(column)} IS NULL" for column in family.columns
        )
        selects.extend(
            [
                "count(*) FILTER (WHERE "
                f"{all_present}) AS {quote_identifier(family_complete_alias(index))}",
                "count(*) FILTER (WHERE "
                f"{all_missing}) AS {quote_identifier(family_fully_missing_alias(index))}",
            ]
        )
    return selects


def _grouped_select_sql(selects: Iterable[str]) -> str:
    values = list(selects)
    return ",\n       ".join(values)


def render_central_yearly_query(
    *,
    families: tuple[InputFamily, ...] = INPUT_FAMILIES,
) -> str:
    """Render yearly and overall missingness for central joined inputs."""

    columns = central_input_columns(families)
    selects = [
        "count(*) AS row_count",
        *_non_null_selects(columns, alias="scoped"),
        *_family_selects(families, alias="scoped"),
    ]
    return f"""
    WITH scoped AS NOT MATERIALIZED (
        SELECT source.*,
               EXTRACT(
                   YEAR FROM source."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}'
               )::integer AS analysis_year
        FROM {qualified_name(CENTRAL_SCHEMA, CENTRAL_RELATION)} AS source
        WHERE source.is_observed_study_hour IS TRUE
          AND EXTRACT(
                  YEAR FROM source."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}'
              ) <= :max_analysis_year
    )
    SELECT CASE
               WHEN GROUPING(scoped.analysis_year) = 1 THEN 'overall'
               ELSE 'year'
           END AS scope,
           scoped.analysis_year,
           {_grouped_select_sql(selects)}
    FROM scoped
    GROUP BY GROUPING SETS ((scoped.analysis_year), ())
    ORDER BY scoped.analysis_year NULLS LAST
    """


def render_central_resource_query(
    *,
    families: tuple[InputFamily, ...] = INPUT_FAMILIES,
) -> str:
    """Render resource-level family completeness on the central input grid."""

    selects = [
        "count(*) AS row_count",
        *_family_selects(families, alias="source"),
    ]
    return f"""
    SELECT source.resource_eic,
           {_grouped_select_sql(selects)}
    FROM {qualified_name(CENTRAL_SCHEMA, CENTRAL_RELATION)} AS source
    WHERE source.is_observed_study_hour IS TRUE
      AND EXTRACT(
              YEAR FROM source."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}'
          ) <= :max_analysis_year
    GROUP BY source.resource_eic
    ORDER BY source.resource_eic
    """


def _native_year_expression(profile: NativeSourceProfile) -> str | None:
    if profile.timestamp_column is not None:
        column = quote_identifier(profile.timestamp_column)
        return (
            f"EXTRACT(YEAR FROM source.{column} AT TIME ZONE "
            f"'{LOCAL_TIMEZONE}')::integer"
        )
    if profile.date_column is not None:
        return f"EXTRACT(YEAR FROM source.{quote_identifier(profile.date_column)})::integer"
    return None


def render_native_source_query(profile: NativeSourceProfile) -> str:
    """Render native-row null counts for one exact source relation."""

    selects = [
        "count(*) AS row_count",
        *_non_null_selects(profile.columns, alias="scoped"),
    ]
    year_expression = _native_year_expression(profile)
    predicates: list[str] = []
    if year_expression is not None:
        predicates.append(f"{year_expression} <= :max_analysis_year")
    if profile.scope_predicate is not None:
        predicates.append(f"({profile.scope_predicate})")
    where_sql = ""
    if predicates:
        where_sql = "WHERE " + "\n          AND ".join(predicates)

    if year_expression is None:
        return f"""
        SELECT 'overall'::text AS scope,
               NULL::integer AS analysis_year,
               {_grouped_select_sql(selects)}
        FROM {qualified_name(profile.schema, profile.relation)} AS scoped
        {where_sql.replace("source.", "scoped.")}
        """

    return f"""
    WITH scoped AS NOT MATERIALIZED (
        SELECT source.*,
               {year_expression} AS analysis_year
        FROM {qualified_name(profile.schema, profile.relation)} AS source
        {where_sql}
    )
    SELECT CASE
               WHEN GROUPING(scoped.analysis_year) = 1 THEN 'overall'
               ELSE 'year'
           END AS scope,
           scoped.analysis_year,
           {_grouped_select_sql(selects)}
    FROM scoped
    GROUP BY GROUPING SETS ((scoped.analysis_year), ())
    ORDER BY scoped.analysis_year NULLS LAST
    """


def render_model_completeness_query(profile: ModelInputProfile) -> str:
    """Render yearly rows containing any null fixed model feature."""

    if not profile.feature_columns:
        raise ValueError(f"Model profile {profile.dataset} has no feature columns.")
    feature_row = ", ".join(
        f"source.{quote_identifier(column)}" for column in profile.feature_columns
    )
    return f"""
    WITH scoped AS NOT MATERIALIZED (
        SELECT source.*,
               EXTRACT(
                   YEAR FROM source."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}'
               )::integer AS analysis_year
        FROM {qualified_name(profile.schema, profile.relation)} AS source
        WHERE EXTRACT(
                  YEAR FROM source."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}'
              ) <= :max_analysis_year
    )
    SELECT CASE
               WHEN GROUPING(scoped.analysis_year) = 1 THEN 'overall'
               ELSE 'year'
           END AS scope,
           scoped.analysis_year,
           count(*) AS row_count,
           count(DISTINCT scoped.resource_eic) AS resource_count,
           min(scoped."timestamp") AS min_timestamp,
           max(scoped."timestamp") AS max_timestamp,
           count(*) FILTER (
               WHERE NOT (ROW({feature_row.replace("source.", "scoped.")}) IS NOT NULL)
           ) AS rows_with_any_missing_feature
    FROM scoped
    GROUP BY GROUPING SETS ((scoped.analysis_year), ())
    ORDER BY scoped.analysis_year NULLS LAST
    """


def render_model_feature_query(profile: ModelInputProfile) -> str:
    """Render exact yearly and overall non-null counts for fixed model features."""

    selects = [
        "count(*) AS row_count",
        *_non_null_selects(profile.feature_columns, alias="scoped"),
    ]
    return f"""
    WITH scoped AS NOT MATERIALIZED (
        SELECT source.*,
               EXTRACT(
                   YEAR FROM source."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}'
               )::integer AS analysis_year
        FROM {qualified_name(profile.schema, profile.relation)} AS source
        WHERE EXTRACT(
                  YEAR FROM source."timestamp" AT TIME ZONE '{LOCAL_TIMEZONE}'
              ) <= :max_analysis_year
    )
    SELECT CASE
               WHEN GROUPING(scoped.analysis_year) = 1 THEN 'overall'
               ELSE 'year'
           END AS scope,
           scoped.analysis_year,
           {_grouped_select_sql(selects)}
    FROM scoped
    GROUP BY GROUPING SETS ((scoped.analysis_year), ())
    ORDER BY scoped.analysis_year NULLS LAST
    """
