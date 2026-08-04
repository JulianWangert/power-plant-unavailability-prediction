"""Class-imbalance database queries and stage-loading helpers."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from exploratory_data_analysis.common import (
    DEFAULT_MIN_ANALYSIS_YEAR,
    LOCAL_TIMEZONE,
    model_hour_end_sql,
)
from exploratory_data_analysis.overview.class_imbalance.contracts import (
    ANALYTICS_START_TARGET_WINDOWS,
    COUNT_COLUMNS,
    CURRENT_STATUS_CLASS_LABELS,
    INTERVAL_HOURS_15MIN,
    NO_OUTAGE,
    ONGOING_PLANNED_LABEL,
    ONGOING_UNPLANNED_LABEL,
    OUTAGE_TYPES,
    PSR_RESOURCE_COUNT_COLUMN,
    STAGE_META_COLUMNS,
    START_EVENT_CLASS_LABELS,
    TARGET_NEGATIVE_LABEL,
    TARGET_POSITIVE_LABEL,
    UNKNOWN_DOC_TYPE,
    UNKNOWN_PSR_TYPE,
    StageDefinition,
)


def quote_identifier(identifier: str) -> str:
    """Return a PostgreSQL-quoted identifier."""
    return '"' + identifier.replace('"', '""') + '"'


def qualified_name(schema: str, object_name: str) -> str:
    """Return a schema-qualified PostgreSQL object name."""
    object_schema, object_table = split_object_name(schema, object_name)
    return f"{quote_identifier(object_schema)}.{quote_identifier(object_table)}"


def psr_lookup_name(schema: str) -> str:
    """Return the documented resource-to-PSR lookup view name."""
    return qualified_name(schema, "entsoe.psr_type_outage_power_plants")


def split_object_name(default_schema: str, object_name: str) -> tuple[str, str]:
    """Split optional schema-qualified object names."""

    if "." not in object_name:
        return default_schema, object_name
    object_schema, object_table = object_name.split(".", 1)
    return object_schema, object_table


def sql_literal(value: str) -> str:
    """Handle sql literal."""
    return "'" + value.replace("'", "''") + "'"


def normalize_psr_sql(expression: str) -> str:
    """Normalize psr SQL."""
    return f"COALESCE(NULLIF(TRIM({expression}), ''), {sql_literal(UNKNOWN_PSR_TYPE)})"


def normalize_doc_type_sql(expression: str) -> str:
    """Normalize doc type SQL."""
    return f"COALESCE(NULLIF(TRIM({expression}), ''), {sql_literal(UNKNOWN_DOC_TYPE)})"


def hourly_outage_status_cte(cleaned_table: str) -> str:
    """Return CTEs that collapse cleaned 15-minute outage intervals to hours."""
    model_timestamp = model_hour_end_sql('u."timestamp"')
    return f"""
        outage_hour_candidates AS MATERIALIZED (
            SELECT u.resource_eic,
                   {model_timestamp} AS "timestamp",
                   u.business_type,
                   u.doc_type,
                   row_number() OVER (
                       PARTITION BY u.resource_eic, {model_timestamp}
                       ORDER BY
                           CASE
                               WHEN u.business_type = 'Unplanned outage'::text THEN 0
                               WHEN u.business_type = 'Planned maintenance'::text THEN 1
                               ELSE 2
                           END,
                           u.available_mw,
                           u.created_at DESC NULLS LAST,
                           u.m_rid
                   ) AS rn
            FROM {cleaned_table} u
            WHERE u.business_type IN ('Planned maintenance', 'Unplanned outage')
              AND {year_filter_sql(model_timestamp)}
        ),
        outage_hourly AS MATERIALIZED (
            SELECT resource_eic,
                   "timestamp",
                   business_type,
                   doc_type
            FROM outage_hour_candidates
            WHERE rn = 1
        )
    """


def current_outage_class_sql(business_type_expression: str) -> str:
    """Return the current-status class for one business-type expression."""
    return f"""
    CASE
        WHEN {business_type_expression} = 'Unplanned outage'::text THEN 'Unplanned outage'
        WHEN {business_type_expression} = 'Planned maintenance'::text THEN 'Planned maintenance'
        ELSE {sql_literal(NO_OUTAGE)}
    END
    """


def target_status_sql(alias: str, target_column: str) -> str:
    """Handle target status SQL."""
    return f"""
    CASE
        WHEN {alias}.{quote_identifier(target_column)} THEN {sql_literal(TARGET_POSITIVE_LABEL)}
        ELSE {sql_literal(TARGET_NEGATIVE_LABEL)}
    END
    """


def analysis_start_sql() -> str:
    """Return the inclusive local-time start of the study population."""
    return (
        f"make_timestamptz({DEFAULT_MIN_ANALYSIS_YEAR}, 1, 1, 0, 0, 0, "
        f"'{LOCAL_TIMEZONE}')"
    )


def year_filter_sql(timestamp_expression: str) -> str:
    """Return the half-open timestamp filter for the study population."""
    return (
        f"{timestamp_expression} >= {analysis_start_sql()} "
        f"AND {timestamp_expression} < {analysis_end_sql()}"
    )


def analysis_end_sql() -> str:
    """Return the exclusive local-time cutoff following ``max_analysis_year``."""
    return (
        "make_timestamptz(CAST(:max_analysis_year AS integer) + 1, "
        f"1, 1, 0, 0, 0, '{LOCAL_TIMEZONE}')"
    )


def read_query(
    engine: Engine, query: str, params: dict[str, object] | None = None
) -> pd.DataFrame:
    """Run a SQL query and return the result as a DataFrame."""
    with engine.connect() as connection:
        return pd.read_sql_query(text(query), connection, params=params)


def object_exists(engine: Engine, schema: str, object_name: str) -> bool:
    """Return exists."""
    schema_name, relation_name = split_object_name(schema, object_name)
    frame = read_query(
        engine,
        """
        SELECT EXISTS (
            SELECT 1
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = :schema_name
              AND c.relname = :object_name
              AND c.relkind IN ('r', 'v', 'm')
        ) AS value
        """,
        {"schema_name": schema_name, "object_name": relation_name},
    )
    return bool(frame["value"].iloc[0])


def existing_columns(engine: Engine, schema: str, object_name: str) -> set[str]:
    """Handle existing columns."""
    schema_name, relation_name = split_object_name(schema, object_name)
    frame = read_query(
        engine,
        """
        SELECT a.attname AS column_name
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = :schema_name
          AND c.relname = :object_name
          AND a.attnum > 0
          AND NOT a.attisdropped
        """,
        {"schema_name": schema_name, "object_name": relation_name},
    )
    return set(frame["column_name"].astype(str))


def stage_definitions() -> dict[str, StageDefinition]:
    """Handle stage definitions."""
    definitions = {
        "raw_metadata_period_rows": StageDefinition(
            stage_order=10,
            stage_key="raw_metadata_period_rows",
            stage_label="Raw metadata-period rows",
            source_table="entsoe.unavailability_metadata + entsoe.unavailability_periods",
            aggregation_level="raw_source",
            observation_unit="metadata-period row",
            target_definition="Raw ENTSO-E outage records before latest-revision selection and time expansion.",
            expected_classes=OUTAGE_TYPES,
            stage_group="raw",
            include_in_core_plot=True,
        ),
        "raw_latest_events": StageDefinition(
            stage_order=20,
            stage_key="raw_latest_events",
            stage_label="Raw latest outage events",
            source_table="entsoe.unavailability_latest",
            aggregation_level="event",
            observation_unit="outage event",
            target_definition="Latest ENTSO-E outage events before 15-minute expansion.",
            expected_classes=OUTAGE_TYPES,
            stage_group="raw",
            include_in_core_plot=True,
        ),
        "cleaned_15min_intervals": StageDefinition(
            stage_order=30,
            stage_key="cleaned_15min_intervals",
            stage_label="Cleaned 15-min outage intervals",
            source_table="entsoe.unavailability_timeseries_cleaned",
            aggregation_level="15min",
            observation_unit="15-min outage interval",
            target_definition="Cleaned outage time series before hourly aggregation; overlapping outages are resolved by priority.",
            expected_classes=OUTAGE_TYPES,
            stage_group="timeseries",
            include_in_core_plot=True,
        ),
        "hourly_current_status": StageDefinition(
            stage_order=40,
            stage_key="hourly_current_status",
            stage_label="Hourly current-status rows",
            source_table="analytics.timeseries",
            aggregation_level="hourly",
            observation_unit="resource-hour",
            target_definition="Current hourly outage/no-outage class on the joined modelling base.",
            expected_classes=CURRENT_STATUS_CLASS_LABELS,
            stage_group="timeseries",
            include_in_core_plot=True,
        ),
        "hourly_new_outage_starts": StageDefinition(
            stage_order=45,
            stage_key="hourly_new_outage_starts",
            stage_label="Hourly new outage-start rows",
            source_table="analytics.timeseries",
            aggregation_level="hourly_new_start",
            observation_unit="resource-hour",
            target_definition=(
                "Current-hour new-start indicator for planned and unplanned outages; "
                "ongoing planned and unplanned outage hours without a new start are separated from No outage."
            ),
            expected_classes=START_EVENT_CLASS_LABELS,
            stage_group="timeseries",
            include_in_core_plot=True,
        ),
    }
    for index, (lower_hour, upper_hour) in enumerate(
        ANALYTICS_START_TARGET_WINDOWS, start=1
    ):
        key = f"analytics_target_next_{lower_hour}_{upper_hour}h"
        definitions[key] = StageDefinition(
            stage_order=100 + index,
            stage_key=key,
            stage_label=f"Analytics target {lower_hour}-{upper_hour}h",
            source_table="ml.known_futures",
            aggregation_level="disjoint_future_target",
            observation_unit="resource-hour target row",
            target_definition=f"Boolean target: new unplanned-outage start in (t+{lower_hour}h, t+{upper_hour}h].",
            expected_classes=(TARGET_NEGATIVE_LABEL, TARGET_POSITIVE_LABEL),
            stage_group="analytics",
            window_label=f"{lower_hour}-{upper_hour}h",
        )
    return definitions


def empty_count_frame() -> pd.DataFrame:
    """Handle empty count frame."""
    return pd.DataFrame(
        columns=["psr_type", "class_label", *COUNT_COLUMNS, PSR_RESOURCE_COUNT_COLUMN]
    )


def empty_doc_type_count_frame() -> pd.DataFrame:
    """Handle empty doc type count frame."""
    return pd.DataFrame(columns=["psr_type", "doc_type", "class_label", *COUNT_COLUMNS])


def ensure_count_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Ensure count columns."""
    if frame.empty:
        return empty_count_frame()
    result = frame.copy()
    for column in COUNT_COLUMNS:
        if column not in result.columns:
            result[column] = 0.0
        result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0.0)
    if PSR_RESOURCE_COUNT_COLUMN not in result.columns:
        result[PSR_RESOURCE_COUNT_COLUMN] = result["resource_count"]
    result[PSR_RESOURCE_COUNT_COLUMN] = pd.to_numeric(
        result[PSR_RESOURCE_COUNT_COLUMN],
        errors="coerce",
    ).fillna(0.0)
    result["psr_type"] = (
        result["psr_type"]
        .astype("string")
        .fillna(UNKNOWN_PSR_TYPE)
        .replace("", UNKNOWN_PSR_TYPE)
    )
    result["class_label"] = result["class_label"].astype("string").fillna("")
    return result[
        ["psr_type", "class_label", *COUNT_COLUMNS, PSR_RESOURCE_COUNT_COLUMN]
    ]


def ensure_doc_type_count_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Ensure doc type count columns."""
    if frame.empty:
        return empty_doc_type_count_frame()
    result = frame.copy()
    for column in COUNT_COLUMNS:
        if column not in result.columns:
            result[column] = 0.0
        result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0.0)
    result["psr_type"] = (
        result["psr_type"]
        .astype("string")
        .fillna(UNKNOWN_PSR_TYPE)
        .replace("", UNKNOWN_PSR_TYPE)
    )
    result["doc_type"] = (
        result["doc_type"]
        .astype("string")
        .fillna(UNKNOWN_DOC_TYPE)
        .replace("", UNKNOWN_DOC_TYPE)
    )
    result["class_label"] = result["class_label"].astype("string").fillna("")
    return result[["psr_type", "doc_type", "class_label", *COUNT_COLUMNS]]


def attach_stage(frame: pd.DataFrame, definition: StageDefinition) -> pd.DataFrame:
    """Attach stage."""
    if frame.empty:
        return pd.DataFrame(
            columns=[
                *STAGE_META_COLUMNS,
                "psr_type",
                "class_label",
                *COUNT_COLUMNS,
                PSR_RESOURCE_COUNT_COLUMN,
            ]
        )
    result = ensure_count_columns(frame)
    result.insert(0, "stage_group", definition.stage_group)
    result.insert(0, "target_definition", definition.target_definition)
    result.insert(0, "observation_unit", definition.observation_unit)
    result.insert(0, "aggregation_level", definition.aggregation_level)
    result.insert(0, "source_table", definition.source_table)
    result.insert(0, "stage_label", definition.stage_label)
    result.insert(0, "stage_key", definition.stage_key)
    result.insert(0, "stage_order", definition.stage_order)
    return result


def attach_doc_type_stage(
    frame: pd.DataFrame, definition: StageDefinition
) -> pd.DataFrame:
    """Attach doc type stage."""
    if frame.empty:
        return pd.DataFrame(
            columns=[
                *STAGE_META_COLUMNS,
                "psr_type",
                "doc_type",
                "class_label",
                *COUNT_COLUMNS,
            ]
        )
    result = ensure_doc_type_count_columns(frame)
    result.insert(0, "stage_group", definition.stage_group)
    result.insert(0, "target_definition", definition.target_definition)
    result.insert(0, "observation_unit", definition.observation_unit)
    result.insert(0, "aggregation_level", definition.aggregation_level)
    result.insert(0, "source_table", definition.source_table)
    result.insert(0, "stage_label", definition.stage_label)
    result.insert(0, "stage_key", definition.stage_key)
    result.insert(0, "stage_order", definition.stage_order)
    return result


def load_raw_metadata_period_rows(
    engine: Engine, schema: str, max_analysis_year: int
) -> pd.DataFrame:
    """Load raw metadata period rows."""
    metadata = qualified_name(schema, "entsoe.unavailability_metadata")
    periods = qualified_name(schema, "entsoe.unavailability_periods")
    return read_query(
        engine,
        f"""
        WITH filtered AS MATERIALIZED (
            SELECT {normalize_psr_sql("m.psr_type")} AS psr_type,
                   m.business_type AS class_label,
                   m.m_rid,
                   m.revision_number,
                   m.resource_eic,
                   GREATEST(p.period_start, {analysis_start_sql()}) AS period_start,
                   LEAST(p.period_end, {analysis_end_sql()}) AS period_end
            FROM {metadata} m
            JOIN {periods} p
              ON p.m_rid = m.m_rid
             AND p.revision_number = m.revision_number
            WHERE m.business_type IN ('Planned maintenance', 'Unplanned outage')
              AND p.period_start IS NOT NULL
              AND p.period_end IS NOT NULL
              AND p.period_start < {analysis_end_sql()}
              AND p.period_end > {analysis_start_sql()}
              AND p.period_end > p.period_start
        ),
        class_counts AS (
            SELECT psr_type,
                   class_label,
                   COUNT(*) AS observation_count,
                   COUNT(DISTINCT m_rid) AS event_count,
                   COUNT(DISTINCT resource_eic) AS resource_count,
                   COUNT(DISTINCT m_rid::text || '|' || COALESCE(revision_number::text, '')) AS revision_count,
                   SUM(EXTRACT(EPOCH FROM (period_end - period_start)) / 3600.0) AS duration_hours
            FROM filtered
            GROUP BY psr_type, class_label
        ),
        psr_counts AS (
            SELECT psr_type,
                   COUNT(DISTINCT resource_eic) AS {PSR_RESOURCE_COUNT_COLUMN}
            FROM filtered
            GROUP BY psr_type
        )
        SELECT class_counts.*,
               psr_counts.{PSR_RESOURCE_COUNT_COLUMN}
        FROM class_counts
        JOIN psr_counts
          ON psr_counts.psr_type = class_counts.psr_type
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_raw_latest_events(
    engine: Engine, schema: str, max_analysis_year: int
) -> pd.DataFrame:
    """Load raw latest events."""
    latest = qualified_name(schema, "entsoe.unavailability_latest")
    return read_query(
        engine,
        f"""
        WITH event_rows AS (
            SELECT m_rid,
                   business_type,
                   {normalize_psr_sql("psr_type")} AS psr_type,
                   resource_eic,
                   MIN(GREATEST(period_start, {analysis_start_sql()})) AS start_timestamp,
                   MAX(LEAST(period_end, {analysis_end_sql()})) AS end_timestamp,
                   SUM(
                       EXTRACT(
                           EPOCH FROM (
                               LEAST(period_end, {analysis_end_sql()})
                               - GREATEST(period_start, {analysis_start_sql()})
                           )
                       ) / 3600.0
                   ) AS duration_hours
            FROM {latest}
            WHERE business_type IN ('Planned maintenance', 'Unplanned outage')
              AND period_start IS NOT NULL
              AND period_end IS NOT NULL
              AND period_start < {analysis_end_sql()}
              AND period_end > {analysis_start_sql()}
              AND period_end > period_start
              AND m_rid IS NOT NULL
            GROUP BY m_rid, business_type, psr_type, resource_eic
        ),
        class_counts AS (
            SELECT psr_type,
                   business_type AS class_label,
                   COUNT(*) AS observation_count,
                   COUNT(*) AS event_count,
                   COUNT(DISTINCT resource_eic) AS resource_count,
                   SUM(duration_hours) AS duration_hours
            FROM event_rows
            GROUP BY psr_type, class_label
        ),
        psr_counts AS (
            SELECT psr_type,
                   COUNT(DISTINCT resource_eic) AS {PSR_RESOURCE_COUNT_COLUMN}
            FROM event_rows
            GROUP BY psr_type
        )
        SELECT class_counts.*,
               psr_counts.{PSR_RESOURCE_COUNT_COLUMN}
        FROM class_counts
        JOIN psr_counts
          ON psr_counts.psr_type = class_counts.psr_type
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_cleaned_15min_intervals(
    engine: Engine, schema: str, max_analysis_year: int
) -> pd.DataFrame:
    """Load cleaned 15min intervals."""
    cleaned = qualified_name(schema, "entsoe.unavailability_timeseries_cleaned")
    latest = qualified_name(schema, "entsoe.unavailability_latest")
    return read_query(
        engine,
        f"""
        WITH event_psr AS (
            SELECT m_rid,
                   {normalize_psr_sql("MAX(psr_type)")} AS psr_type
            FROM {latest}
            WHERE m_rid IS NOT NULL
            GROUP BY m_rid
        ),
        filtered AS MATERIALIZED (
            SELECT COALESCE(event_psr.psr_type, {sql_literal(UNKNOWN_PSR_TYPE)}) AS psr_type,
                   u.business_type AS class_label,
                   u.m_rid,
                   u.resource_eic
            FROM {cleaned} u
            LEFT JOIN event_psr
              ON event_psr.m_rid::text = u.m_rid::text
            WHERE u.business_type IN ('Planned maintenance', 'Unplanned outage')
              AND {year_filter_sql('u."timestamp"')}
        ),
        class_counts AS (
            SELECT psr_type,
                   class_label,
                   COUNT(*) AS observation_count,
                   COUNT(DISTINCT m_rid) AS event_count,
                   COUNT(DISTINCT resource_eic) AS resource_count,
                   COUNT(*) * {INTERVAL_HOURS_15MIN} AS duration_hours
            FROM filtered
            GROUP BY psr_type, class_label
        ),
        psr_counts AS (
            SELECT psr_type,
                   COUNT(DISTINCT resource_eic) AS {PSR_RESOURCE_COUNT_COLUMN}
            FROM filtered
            GROUP BY psr_type
        )
        SELECT class_counts.*,
               psr_counts.{PSR_RESOURCE_COUNT_COLUMN}
        FROM class_counts
        JOIN psr_counts
          ON psr_counts.psr_type = class_counts.psr_type
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_hourly_current_status(
    engine: Engine, schema: str, max_analysis_year: int
) -> pd.DataFrame:

    """Load hourly current status."""
    table = qualified_name(schema, "analytics.timeseries")
    psr_lookup = psr_lookup_name(schema)
    return read_query(
        engine,
        f"""
        WITH labelled AS MATERIALIZED (
            SELECT {normalize_psr_sql("p.psr_type")} AS psr_type,
                   {current_outage_class_sql("t.outage_business_type")} AS class_label,
                   t.resource_eic
            FROM {table} t
            LEFT JOIN {psr_lookup} p
              ON p.resource_eic = t.resource_eic
            WHERE t.resource_eic IS NOT NULL
              AND t.is_observed_study_hour IS TRUE
              AND {year_filter_sql('t."timestamp"')}
        ),
        class_counts AS (
            SELECT psr_type,
                   class_label,
                   COUNT(*) AS observation_count,
                   COUNT(DISTINCT resource_eic) AS resource_count,
                   COUNT(*)::double precision AS duration_hours
            FROM labelled
            GROUP BY psr_type, class_label
        ),
        psr_counts AS (
            SELECT psr_type,
                   COUNT(DISTINCT resource_eic) AS {PSR_RESOURCE_COUNT_COLUMN}
            FROM labelled
            GROUP BY psr_type
        )
        SELECT class_counts.*,
               psr_counts.{PSR_RESOURCE_COUNT_COLUMN}
        FROM class_counts
        JOIN psr_counts
          ON psr_counts.psr_type = class_counts.psr_type
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_hourly_new_outage_starts(
    engine: Engine, schema: str, max_analysis_year: int
) -> pd.DataFrame:
    """Load hourly new outage-start status."""
    table = qualified_name(schema, "analytics.timeseries")
    psr_lookup = psr_lookup_name(schema)
    latest = qualified_name(schema, "entsoe.unavailability_latest")
    model_start_timestamp = model_hour_end_sql("MIN(period_start)")
    return read_query(
        engine,
        f"""
        WITH events AS MATERIALIZED (
            SELECT m_rid,
                   resource_eic,
                   business_type,
                   {model_start_timestamp} AS "timestamp"
            FROM {latest}
            WHERE m_rid IS NOT NULL
              AND resource_eic IS NOT NULL
              AND business_type IN ('Planned maintenance', 'Unplanned outage')
              AND period_start < {analysis_end_sql()}
              AND period_end > period_start
            GROUP BY m_rid, resource_eic, business_type
            HAVING MIN(period_start) >= {analysis_start_sql()}
        ),
        event_starts AS MATERIALIZED (
            SELECT resource_eic,
                   "timestamp",
                   COUNT(*) FILTER (WHERE business_type = 'Unplanned outage') AS unplanned_start_count,
                   COUNT(*) FILTER (WHERE business_type = 'Planned maintenance') AS planned_start_count
            FROM events
            GROUP BY resource_eic, "timestamp"
        ),
        labelled AS MATERIALIZED (
            SELECT t.resource_eic,
                   t."timestamp",
                   {normalize_psr_sql("p.psr_type")} AS psr_type,
                   CASE
                       WHEN event_starts.unplanned_start_count > 0 THEN 'Unplanned outage'
                       WHEN event_starts.planned_start_count > 0 THEN 'Planned maintenance'
                       WHEN t.outage_business_type = 'Unplanned outage' THEN {sql_literal(ONGOING_UNPLANNED_LABEL)}
                       WHEN t.outage_business_type = 'Planned maintenance' THEN {sql_literal(ONGOING_PLANNED_LABEL)}
                       ELSE {sql_literal(NO_OUTAGE)}
                   END AS class_label,
                   CASE
                       WHEN event_starts.unplanned_start_count > 0 THEN event_starts.unplanned_start_count
                       WHEN event_starts.planned_start_count > 0 THEN event_starts.planned_start_count
                       ELSE 0
                   END AS start_event_count
            FROM {table} t
            LEFT JOIN event_starts
              ON event_starts.resource_eic = t.resource_eic
             AND event_starts."timestamp" = t."timestamp"
            LEFT JOIN {psr_lookup} p
              ON p.resource_eic = t.resource_eic
            WHERE t.resource_eic IS NOT NULL
              AND t.is_observed_study_hour IS TRUE
              AND {year_filter_sql('t."timestamp"')}
        ),
        class_counts AS (
            SELECT psr_type,
                   class_label,
                   COUNT(*) AS observation_count,
                   SUM(start_event_count) AS event_count,
                   COUNT(DISTINCT resource_eic) AS resource_count,
                   COUNT(*)::double precision AS duration_hours
            FROM labelled
            GROUP BY psr_type, class_label
        ),
        psr_counts AS (
            SELECT psr_type,
                   COUNT(DISTINCT resource_eic) AS {PSR_RESOURCE_COUNT_COLUMN}
            FROM labelled
            GROUP BY psr_type
        )
        SELECT class_counts.*,
               psr_counts.{PSR_RESOURCE_COUNT_COLUMN}
        FROM class_counts
        JOIN psr_counts
          ON psr_counts.psr_type = class_counts.psr_type
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_raw_metadata_doc_type_counts(
    engine: Engine, schema: str, max_analysis_year: int
) -> pd.DataFrame:
    """Load raw metadata doc type counts."""
    metadata = qualified_name(schema, "entsoe.unavailability_metadata")
    periods = qualified_name(schema, "entsoe.unavailability_periods")
    return read_query(
        engine,
        f"""
        SELECT {normalize_psr_sql("m.psr_type")} AS psr_type,
               {normalize_doc_type_sql("m.doc_type")} AS doc_type,
               m.business_type AS class_label,
               COUNT(*) AS observation_count,
               COUNT(DISTINCT m.m_rid) AS event_count,
               COUNT(DISTINCT m.resource_eic) AS resource_count,
               COUNT(DISTINCT m.m_rid::text || '|' || COALESCE(m.revision_number::text, '')) AS revision_count,
               SUM(
                   EXTRACT(
                       EPOCH FROM (
                           LEAST(p.period_end, {analysis_end_sql()})
                           - GREATEST(p.period_start, {analysis_start_sql()})
                       )
                   ) / 3600.0
               ) AS duration_hours
        FROM {metadata} m
        JOIN {periods} p
          ON p.m_rid = m.m_rid
         AND p.revision_number = m.revision_number
        WHERE m.business_type IN ('Planned maintenance', 'Unplanned outage')
          AND p.period_start IS NOT NULL
          AND p.period_end IS NOT NULL
          AND p.period_start < {analysis_end_sql()}
          AND p.period_end > {analysis_start_sql()}
          AND p.period_end > p.period_start
        GROUP BY psr_type, doc_type, class_label
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_raw_latest_doc_type_counts(
    engine: Engine, schema: str, max_analysis_year: int
) -> pd.DataFrame:
    """Load raw latest doc type counts."""
    latest = qualified_name(schema, "entsoe.unavailability_latest")
    return read_query(
        engine,
        f"""
        WITH event_rows AS (
            SELECT m_rid,
                   {normalize_doc_type_sql("doc_type")} AS doc_type,
                   business_type,
                   {normalize_psr_sql("psr_type")} AS psr_type,
                   resource_eic,
                   MIN(GREATEST(period_start, {analysis_start_sql()})) AS start_timestamp,
                   MAX(LEAST(period_end, {analysis_end_sql()})) AS end_timestamp,
                   SUM(
                       EXTRACT(
                           EPOCH FROM (
                               LEAST(period_end, {analysis_end_sql()})
                               - GREATEST(period_start, {analysis_start_sql()})
                           )
                       ) / 3600.0
                   ) AS duration_hours
            FROM {latest}
            WHERE business_type IN ('Planned maintenance', 'Unplanned outage')
              AND period_start IS NOT NULL
              AND period_end IS NOT NULL
              AND period_start < {analysis_end_sql()}
              AND period_end > {analysis_start_sql()}
              AND period_end > period_start
              AND m_rid IS NOT NULL
            GROUP BY m_rid, doc_type, business_type, psr_type, resource_eic
        )
        SELECT psr_type,
               doc_type,
               business_type AS class_label,
               COUNT(*) AS observation_count,
               COUNT(*) AS event_count,
               COUNT(DISTINCT resource_eic) AS resource_count,
               SUM(duration_hours) AS duration_hours
        FROM event_rows
        GROUP BY psr_type, doc_type, class_label
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_cleaned_15min_doc_type_counts(
    engine: Engine, schema: str, max_analysis_year: int
) -> pd.DataFrame:
    """Load cleaned 15min doc type counts."""
    cleaned = qualified_name(schema, "entsoe.unavailability_timeseries_cleaned")
    latest = qualified_name(schema, "entsoe.unavailability_latest")
    return read_query(
        engine,
        f"""
        WITH event_psr AS (
            SELECT m_rid,
                   {normalize_psr_sql("MAX(psr_type)")} AS psr_type
            FROM {latest}
            WHERE m_rid IS NOT NULL
            GROUP BY m_rid
        )
        SELECT COALESCE(event_psr.psr_type, {sql_literal(UNKNOWN_PSR_TYPE)}) AS psr_type,
               {normalize_doc_type_sql("u.doc_type")} AS doc_type,
               u.business_type AS class_label,
               COUNT(*) AS observation_count,
               COUNT(DISTINCT u.m_rid) AS event_count,
               COUNT(DISTINCT u.resource_eic) AS resource_count,
               COUNT(*) * {INTERVAL_HOURS_15MIN} AS duration_hours
        FROM {cleaned} u
        LEFT JOIN event_psr
          ON event_psr.m_rid::text = u.m_rid::text
        WHERE u.business_type IN ('Planned maintenance', 'Unplanned outage')
          AND {year_filter_sql('u."timestamp"')}
        GROUP BY psr_type, doc_type, class_label
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_hourly_doc_type_counts(
    engine: Engine, schema: str, max_analysis_year: int
) -> pd.DataFrame:
    """Load hourly doc type counts."""
    psr_lookup = psr_lookup_name(schema)
    cleaned = qualified_name(schema, "entsoe.unavailability_timeseries_cleaned")
    return read_query(
        engine,
        f"""
        WITH {hourly_outage_status_cte(cleaned)}
        SELECT {normalize_psr_sql("p.psr_type")} AS psr_type,
               {normalize_doc_type_sql("oh.doc_type")} AS doc_type,
               {current_outage_class_sql("oh.business_type")} AS class_label,
               COUNT(*) AS observation_count,
               COUNT(DISTINCT oh.resource_eic) AS resource_count,
               COUNT(*)::double precision AS duration_hours
        FROM outage_hourly oh
        LEFT JOIN {psr_lookup} p
          ON p.resource_eic = oh.resource_eic
        WHERE oh.resource_eic IS NOT NULL
        GROUP BY psr_type, doc_type, class_label
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_analytics_target_window(
    engine: Engine,
    schema: str,
    *,
    lower_hour: int,
    upper_hour: int,
    max_analysis_year: int,
) -> pd.DataFrame:
    """Load analytics target window."""
    table = qualified_name(schema, "ml.known_futures")
    psr_lookup = psr_lookup_name(schema)
    target_column = f"new_unplanned_outage_start_next_{lower_hour}_{upper_hour}h"
    return read_query(
        engine,
        f"""
        WITH filtered AS MATERIALIZED (
            SELECT {normalize_psr_sql("p.psr_type")} AS psr_type,
                   {target_status_sql("t", target_column)} AS class_label,
                   t.resource_eic
            FROM {table} t
            LEFT JOIN {psr_lookup} p
              ON p.resource_eic = t.resource_eic
            WHERE t.{quote_identifier(target_column)} IS NOT NULL
              AND t.resource_eic IS NOT NULL
              AND {year_filter_sql('t."timestamp"')}
        ),
        class_counts AS (
            SELECT psr_type,
                   class_label,
                   COUNT(*) AS observation_count,
                   COUNT(DISTINCT resource_eic) AS resource_count,
                   COUNT(*)::double precision AS duration_hours
            FROM filtered
            GROUP BY psr_type, class_label
        ),
        psr_counts AS (
            SELECT psr_type,
                   COUNT(DISTINCT resource_eic) AS {PSR_RESOURCE_COUNT_COLUMN}
            FROM filtered
            GROUP BY psr_type
        )
        SELECT class_counts.*,
               psr_counts.{PSR_RESOURCE_COUNT_COLUMN}
        FROM class_counts
        JOIN psr_counts
          ON psr_counts.psr_type = class_counts.psr_type
        """,
        {"max_analysis_year": max_analysis_year},
    )


def load_stage_frames(
    engine: Engine,
    schema: str,
    max_analysis_year: int,
    *,
    include_analytics: bool,
) -> tuple[pd.DataFrame, list[str]]:
    """Load stage frames."""
    definitions = stage_definitions()
    frames: list[pd.DataFrame] = []
    skipped: list[str] = []

    def append_if_available(
        stage_key: str,
        required_objects: tuple[str, ...],
        loader: Callable[[], pd.DataFrame],
    ) -> None:
        """Handle append if available."""
        missing = [
            object_name
            for object_name in required_objects
            if not object_exists(engine, schema, object_name)
        ]
        if missing:
            skipped.append(f"{stage_key}: missing {', '.join(missing)}")
            return
        print(f"Loading {stage_key}...")
        frame = loader()
        frames.append(attach_stage(frame, definitions[stage_key]))

    append_if_available(
        "raw_metadata_period_rows",
        ("entsoe.unavailability_metadata", "entsoe.unavailability_periods"),
        lambda: load_raw_metadata_period_rows(engine, schema, max_analysis_year),
    )
    append_if_available(
        "raw_latest_events",
        ("entsoe.unavailability_latest",),
        lambda: load_raw_latest_events(engine, schema, max_analysis_year),
    )
    append_if_available(
        "cleaned_15min_intervals",
        ("entsoe.unavailability_timeseries_cleaned", "entsoe.unavailability_latest"),
        lambda: load_cleaned_15min_intervals(engine, schema, max_analysis_year),
    )
    append_if_available(
        "hourly_current_status",
        (
            "analytics.timeseries",
            "entsoe.psr_type_outage_power_plants",
        ),
        lambda: load_hourly_current_status(engine, schema, max_analysis_year),
    )
    append_if_available(
        "hourly_new_outage_starts",
        (
            "analytics.timeseries",
            "entsoe.unavailability_latest",
            "entsoe.psr_type_outage_power_plants",
        ),
        lambda: load_hourly_new_outage_starts(engine, schema, max_analysis_year),
    )
    if not include_analytics:
        skipped.append("analytics targets: skipped by CLI option")
    elif object_exists(engine, schema, "ml.known_futures"):
        analytics_columns = existing_columns(engine, schema, "ml.known_futures")
        for lower_hour, upper_hour in ANALYTICS_START_TARGET_WINDOWS:
            target_column = (
                f"new_unplanned_outage_start_next_{lower_hour}_{upper_hour}h"
            )
            stage_key = f"analytics_target_next_{lower_hour}_{upper_hour}h"
            if target_column not in analytics_columns:
                skipped.append(f"{stage_key}: missing column {target_column}")
                continue
            print(f"Loading {stage_key}...")
            frame = load_analytics_target_window(
                engine,
                schema,
                lower_hour=lower_hour,
                upper_hour=upper_hour,
                max_analysis_year=max_analysis_year,
            )
            frames.append(attach_stage(frame, definitions[stage_key]))
    else:
        skipped.append("analytics targets: missing ml.known_futures")

    if not frames:
        return pd.DataFrame(
            columns=[
                *STAGE_META_COLUMNS,
                "psr_type",
                "class_label",
                *COUNT_COLUMNS,
                PSR_RESOURCE_COUNT_COLUMN,
            ]
        ), skipped
    return pd.concat(frames, ignore_index=True), skipped


def load_doc_type_stage_frames(
    engine: Engine,
    schema: str,
    max_analysis_year: int,
) -> tuple[pd.DataFrame, list[str]]:
    """Load doc type stage frames."""
    definitions = stage_definitions()
    frames: list[pd.DataFrame] = []
    skipped: list[str] = []

    def append_if_available(
        stage_key: str,
        required_objects: tuple[str, ...],
        loader: Callable[[], pd.DataFrame],
    ) -> None:
        """Handle append if available."""
        missing = [
            object_name
            for object_name in required_objects
            if not object_exists(engine, schema, object_name)
        ]
        if missing:
            skipped.append(f"doc_type {stage_key}: missing {', '.join(missing)}")
            return
        print(f"Loading doc_type {stage_key}...")
        frame = loader()
        frames.append(attach_doc_type_stage(frame, definitions[stage_key]))

    append_if_available(
        "raw_metadata_period_rows",
        ("entsoe.unavailability_metadata", "entsoe.unavailability_periods"),
        lambda: load_raw_metadata_doc_type_counts(engine, schema, max_analysis_year),
    )
    append_if_available(
        "raw_latest_events",
        ("entsoe.unavailability_latest",),
        lambda: load_raw_latest_doc_type_counts(engine, schema, max_analysis_year),
    )
    append_if_available(
        "cleaned_15min_intervals",
        ("entsoe.unavailability_timeseries_cleaned", "entsoe.unavailability_latest"),
        lambda: load_cleaned_15min_doc_type_counts(engine, schema, max_analysis_year),
    )
    append_if_available(
        "hourly_current_status",
        (
            "analytics.timeseries",
            "entsoe.unavailability_timeseries_cleaned",
            "entsoe.psr_type_outage_power_plants",
        ),
        lambda: load_hourly_doc_type_counts(engine, schema, max_analysis_year),
    )

    if not frames:
        return pd.DataFrame(
            columns=[
                *STAGE_META_COLUMNS,
                "psr_type",
                "doc_type",
                "class_label",
                *COUNT_COLUMNS,
            ]
        ), skipped
    return pd.concat(frames, ignore_index=True), skipped
