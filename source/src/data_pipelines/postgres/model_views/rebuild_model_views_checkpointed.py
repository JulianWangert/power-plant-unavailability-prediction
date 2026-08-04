"""Rebuild model relations in separately committed, resumable phases.

Both rebuild runners first commit canonical geography, selectively repair
historical weather whose stored coordinates changed, and only then build model
relations.  This runner additionally checkpoints the base, feature, and
entry-view phases independently and can resume at the failed model phase with
``--start-at``.
"""

from __future__ import annotations

import argparse

from sqlalchemy import text
from sqlalchemy.engine import Connection

from data_pipelines.postgres.model_views import rebuild_model_views
from environment.configloader import POSTGRES_DEFAULT_SECTION, get_postgres_engine


PHASES = ("base", "features", "entry")
BASE_SCRIPT_ORDER = (
    *rebuild_model_views.MODEL_SCHEMA_BOOTSTRAP_ORDER,
    "mv_smard_generation_by_resource_hour.sql",
    "v_timeseries_history_warmup.sql",
    "mv_timeseries.sql",
)
FEATURE_SCRIPT_ORDER = ("mv_timeseries_features.sql",)

BASE_REQUIRED_COLUMNS = {
    "commissioned_on",
    "decommissioned_on",
    "is_history_warmup_hour",
    "is_observed_study_hour",
    "last_entsoe_unplanned_outage_at",
    "nominal_power_mw",
    "nominal_power_mw_missing",
    "nominal_power_mw_source",
    "opsd_match_eic",
    "opsd_match_level",
    "outage_available_power_mw",
    "outage_available_power_percent",
    "outage_business_type",
    "outage_capacity_consistent",
    "outage_event_active",
    "outage_nominal_power_mw",
    "outage_unavailable_power_mw",
    "pegel_wert_including_interpolation",
    "pegel_wert_status",
    "psr_type",
}
FEATURE_REQUIRED_COLUMNS = {
    "asset_age_years",
    "commissioned_on_missing",
    "day_ahead_residual_load_share",
    "has_observed_prior_unplanned_outage_end",
    "has_observed_prior_unplanned_outage_start",
    "hours_since_last_unplanned_outage_end",
    "hours_since_last_unplanned_outage_start",
    "is_history_warmup_hour",
    "is_observed_study_hour",
    "nominal_power_mw",
    "nominal_power_mw_missing",
    "new_unplanned_outage_end",
    "new_unplanned_outage_start",
    "outage_available_power_mw",
    "outage_available_power_percent",
    "outage_business_type",
    "outage_capacity_consistent",
    "outage_event_active",
    "outage_history_365d_complete",
    "outage_history_observed_hours_prev_30d",
    "outage_history_observed_hours_prev_90d",
    "outage_history_observed_hours_prev_365d",
    "outage_nominal_power_mw",
    "outage_unavailable_power_mw",
    "pegel_wert_delta_24h",
    "pegel_wert_delta_72h",
    "pegel_wert_station_causal_zscore",
    "psr_type",
    "smard_observed_hours_prev_24h",
    "smard_observed_hours_prev_168h",
    "unplanned_outage_count_prev_24h",
    "unplanned_outage_count_prev_7d",
    "unplanned_outage_ratio_prev_24h",
    "unplanned_outage_ratio_prev_7d",
    "unplanned_outage_ratio_prev_30d",
    "unplanned_outage_ratio_prev_90d",
    "unplanned_outage_ratio_prev_365d",
    "unplanned_outage_starts_prev_30d",
    "unplanned_outage_starts_prev_90d",
    "unplanned_outage_starts_prev_365d",
}
MODEL_REQUIRED_COLUMNS = {
    "asset_age_years",
    "day_ahead_residual_load_share",
    "has_observed_prior_unplanned_outage_end",
    "has_observed_prior_unplanned_outage_start",
    "hours_since_last_unplanned_outage_end",
    "hours_since_last_unplanned_outage_start",
    "nominal_power_mw",
    "pegel_wert_delta_prev_24h",
    "pegel_wert_delta_prev_72h",
    "pegel_wert_station_causal_zscore",
    "psr_type",
    "unplanned_outage_count_prev_24h",
    "unplanned_outage_count_prev_7d",
    "unplanned_outage_ratio_prev_24h",
    "unplanned_outage_ratio_prev_7d",
    "unplanned_outage_ratio_prev_30d",
    "unplanned_outage_ratio_prev_90d",
    "unplanned_outage_ratio_prev_365d",
    "unplanned_outage_starts_prev_30d",
    "unplanned_outage_starts_prev_90d",
    "unplanned_outage_starts_prev_365d",
}
MODEL_FORBIDDEN_COLUMNS = {
    "analytics_unplanned_outage_count_prev_24h",
    "analytics_unplanned_outage_count_prev_7d",
    "analytics_unplanned_outage_ratio_prev_24h",
    "analytics_unplanned_outage_ratio_prev_7d",
    "available_mw",
    "available_mw_percent",
    "daily_sunrise",
    "daily_sunset",
    "is_history_warmup_hour",
    "is_observed_study_hour",
    "new_unplanned_outage_end",
    "new_unplanned_outage_start",
    "nominal_power_mw_missing",
    "commissioned_on_missing",
    "outage_available_power_mw",
    "outage_available_power_percent",
    "outage_business_type",
    "outage_capacity_consistent",
    "outage_event_active",
    "outage_history_365d_complete",
    "outage_history_observed_hours_prev_30d",
    "outage_history_observed_hours_prev_90d",
    "outage_history_observed_hours_prev_365d",
    "outage_nominal_power_mw",
    "outage_unavailable_power_mw",
    "nominal_power_mw_source",
    "opsd_match_eic",
    "opsd_match_level",
    "pegel_wert_including_interpolation",
    "pegel_wert_status",
    "smard_block_count",
    "smard_generation_available",
    "smard_generation_quarter_count",
    "smard_generation_row_count",
    "smard_observed_hours_prev_24h",
    "smard_observed_hours_prev_168h",
}
MODEL_VIEWS = (
    ("ml", "known_at_t"),
    ("ml", "known_futures"),
    ("ml", "known_at_t_smard"),
    ("ml", "known_futures_smard"),
)

TARGET_COLUMNS = (
    "new_unplanned_outage_start_next_0_1h",
    "new_unplanned_outage_start_next_1_2h",
    "new_unplanned_outage_start_next_2_4h",
    "new_unplanned_outage_start_next_4_8h",
    "new_unplanned_outage_start_next_8_16h",
    "new_unplanned_outage_start_next_16_32h",
    "new_unplanned_outage_start_next_32_64h",
    "new_unplanned_outage_start_next_64_96h",
    "new_unplanned_outage_start_next_96_168h",
    "unplanned_outage_active_next_0_1h",
    "unplanned_outage_active_next_1_2h",
    "unplanned_outage_active_next_2_4h",
    "unplanned_outage_active_next_4_8h",
    "unplanned_outage_active_next_8_16h",
    "unplanned_outage_active_next_16_32h",
    "unplanned_outage_active_next_32_64h",
    "unplanned_outage_active_next_64_96h",
    "unplanned_outage_active_next_96_168h",
)


def _relation_columns(
    connection: Connection,
    schema_name: str,
    relation_name: str,
) -> set[str]:
    return set(
        connection.execute(
            text(
                """
                SELECT a.attname
                FROM pg_attribute AS a
                JOIN pg_class AS c
                  ON c.oid = a.attrelid
                JOIN pg_namespace AS n
                  ON n.oid = c.relnamespace
                WHERE n.nspname = :schema_name
                  AND c.relname = :relation_name
                  AND c.relkind IN ('v', 'm')
                  AND a.attnum > 0
                  AND NOT a.attisdropped
                """
            ),
            {
                "schema_name": schema_name,
                "relation_name": relation_name,
            },
        ).scalars()
    )


def _validate_relation_columns(
    connection: Connection,
    schema_name: str,
    relation_name: str,
    *,
    required: set[str],
    forbidden: set[str] | None = None,
) -> None:
    columns = _relation_columns(connection, schema_name, relation_name)
    if not columns:
        raise RuntimeError(f"Missing relation {schema_name}.{relation_name}.")

    missing = sorted(required - columns)
    unexpected = sorted((forbidden or set()) & columns)
    if missing or unexpected:
        details: list[str] = []
        if missing:
            details.append(f"missing columns={missing}")
        if unexpected:
            details.append(f"forbidden columns={unexpected}")
        raise RuntimeError(
            f"Invalid columns for {schema_name}.{relation_name}: " + "; ".join(details)
        )


def _assert_no_invalid_rows(
    connection: Connection,
    check_name: str,
    invalid_rows_sql: str,
) -> None:
    """Fail a checkpoint when an invariant query can produce one bad row."""

    has_invalid_row = connection.execute(
        text(f"SELECT EXISTS ({invalid_rows_sql})")
    ).scalar_one()
    if has_invalid_row:
        raise RuntimeError(f"Post-build invariant failed: {check_name}.")


def _validate_base_invariants(connection: Connection) -> None:
    """Validate grain, study grid, static metadata, and outage-event semantics."""

    _assert_no_invalid_rows(
        connection,
        "analytics.timeseries key and outage-event contract",
        """
        SELECT 1
        FROM analytics.timeseries AS t
        WHERE t.resource_eic IS NULL
           OR t."timestamp" IS NULL
           OR t."timestamp" <> date_trunc('hour', t."timestamp")
           OR t.is_history_warmup_hour IS NULL
           OR t.is_observed_study_hour IS NULL
           OR t.is_history_warmup_hour = t.is_observed_study_hour
           OR (
                t.is_history_warmup_hour
                AND (
                    t."timestamp" < TIMESTAMPTZ '2015-01-01 00:00:00+01'
                    OR t."timestamp" >= TIMESTAMPTZ '2016-01-01 00:00:00+01'
                )
           )
           OR (
                t.is_observed_study_hour
                AND (
                    t."timestamp" < TIMESTAMPTZ '2016-01-01 00:00:00+01'
                    OR t."timestamp" >= TIMESTAMPTZ '2026-01-01 00:00:00+01'
                )
           )
           OR t.nominal_power_mw_missing IS NULL
           OR (t.nominal_power_mw IS NULL)
                IS DISTINCT FROM t.nominal_power_mw_missing
           OR (t.nominal_power_mw IS NULL)
                IS DISTINCT FROM (t.nominal_power_mw_source IS NULL)
           OR t.nominal_power_mw <= 0
           OR t.nominal_power_mw_source NOT IN (
                'opsd_plant_2016',
                'opsd_single_block_2016'
           )
           OR (t.opsd_match_level IS NULL)
                IS DISTINCT FROM (t.opsd_match_eic IS NULL)
           OR t.opsd_match_level NOT IN ('plant', 'block')
           OR t.outage_event_active IS NULL
           OR t.pegel_wert_status NOT IN ('original', 'interpoliert')
           OR (
                t.pegel_wert_status = 'original'
                AND t.pegel_wert IS DISTINCT FROM
                    t.pegel_wert_including_interpolation
           )
           OR (
                t.pegel_wert_status = 'interpoliert'
                AND t.pegel_wert IS NOT NULL
           )
           OR (
                NOT t.outage_event_active
                AND (
                    t.outage_business_type IS NOT NULL
                    OR t.outage_nominal_power_mw IS NOT NULL
                    OR t.outage_available_power_mw IS NOT NULL
                    OR t.outage_capacity_consistent IS NOT NULL
                    OR t.outage_unavailable_power_mw IS NOT NULL
                    OR t.outage_available_power_percent IS NOT NULL
                )
           )
           OR (
                t.outage_event_active
                AND t.outage_capacity_consistent IS NULL
           )
           OR (
                t.outage_capacity_consistent IS TRUE
                AND (
                    t.outage_nominal_power_mw IS NULL
                    OR t.outage_nominal_power_mw <= 0
                    OR t.outage_available_power_mw IS NULL
                    OR t.outage_available_power_mw < 0
                    OR t.outage_available_power_mw > t.outage_nominal_power_mw
                    OR t.outage_unavailable_power_mw IS NULL
                    OR abs(
                        t.outage_unavailable_power_mw
                        - (t.outage_nominal_power_mw - t.outage_available_power_mw)
                    ) > 1e-9
                    OR t.outage_available_power_percent IS NULL
                    OR abs(
                        t.outage_available_power_percent
                        - 100.0 * t.outage_available_power_mw
                          / t.outage_nominal_power_mw
                    ) > 1e-9
                )
           )
           OR (
                t.outage_capacity_consistent IS FALSE
                AND (
                    t.outage_unavailable_power_mw IS NOT NULL
                    OR t.outage_available_power_percent IS NOT NULL
                )
           )
        LIMIT 1
        """,
    )
    _assert_no_invalid_rows(
        connection,
        "analytics.timeseries static nominal power",
        """
        SELECT 1
        FROM analytics.timeseries AS t
        LEFT JOIN geo.evaluable_power_plant_gauge_station_matches AS identity
          ON identity.resource_eic = t.resource_eic
        WHERE identity.resource_eic IS NULL
           OR t.nominal_power_mw
                IS DISTINCT FROM identity.nominal_power_mw
           OR t.nominal_power_mw_source
                IS DISTINCT FROM identity.nominal_power_mw_source
           OR t.nominal_power_mw_missing
                IS DISTINCT FROM identity.nominal_power_mw_missing
           OR t.opsd_match_level
                IS DISTINCT FROM identity.opsd_match_level
           OR t.opsd_match_eic
                IS DISTINCT FROM identity.opsd_match_eic
        LIMIT 1
        """,
    )
    _assert_no_invalid_rows(
        connection,
        "analytics.timeseries canonical OPSD lifecycle examples",
        """
        SELECT 1
        FROM (VALUES
            (
                '11WD2WILK000286V'::text,
                'block'::text,
                '11WD2WILH0001255'::text,
                DATE '2015-10-30'
            ),
            (
                '11WD7NIED-B-KW-5'::text,
                'plant'::text,
                '11WD7NIED-B-KW-5'::text,
                DATE '1963-01-01'
            )
        ) AS expected(resource_eic, match_level, match_eic, commissioned_on)
        WHERE NOT EXISTS (
            SELECT 1
            FROM analytics.timeseries AS actual
            WHERE actual.resource_eic = expected.resource_eic
              AND actual.opsd_match_level = expected.match_level
              AND actual.opsd_match_eic = expected.match_eic
              AND actual.commissioned_on = expected.commissioned_on
        )
           OR EXISTS (
                SELECT 1
                FROM analytics.timeseries AS actual
                WHERE actual.resource_eic = expected.resource_eic
                  AND (
                      actual.opsd_match_level
                          IS DISTINCT FROM expected.match_level
                      OR actual.opsd_match_eic
                          IS DISTINCT FROM expected.match_eic
                      OR actual.commissioned_on
                          IS DISTINCT FROM expected.commissioned_on
                  )
           )
        LIMIT 1
        """,
    )
    _assert_no_invalid_rows(
        connection,
        "analytics.timeseries hourly resource grid",
        """
        SELECT 1
        FROM analytics.timeseries
        GROUP BY resource_eic
        HAVING count(*) <> 96432
            OR min("timestamp")
                <> TIMESTAMPTZ '2015-01-01 00:00:00+01'
            OR max("timestamp")
                <> TIMESTAMPTZ '2025-12-31 23:00:00+01'
            OR count(*) <> (
                   extract(
                       epoch FROM max("timestamp") - min("timestamp")
                   )::bigint / 3600 + 1
               )
            OR count(*) FILTER (WHERE is_history_warmup_hour) <> 8760
            OR count(*) FILTER (WHERE is_observed_study_hour) <> 87672
            OR min("timestamp") FILTER (WHERE is_history_warmup_hour)
                <> TIMESTAMPTZ '2015-01-01 00:00:00+01'
            OR max("timestamp") FILTER (WHERE is_history_warmup_hour)
                <> TIMESTAMPTZ '2015-12-31 23:00:00+01'
            OR min("timestamp") FILTER (WHERE is_observed_study_hour)
                <> TIMESTAMPTZ '2016-01-01 00:00:00+01'
            OR max("timestamp") FILTER (WHERE is_observed_study_hour)
                <> TIMESTAMPTZ '2025-12-31 23:00:00+01'
            OR count(*) FILTER (WHERE is_observed_study_hour) <> (
                   extract(
                       epoch FROM
                           max("timestamp") FILTER (WHERE is_observed_study_hour)
                           - min("timestamp") FILTER (WHERE is_observed_study_hour)
                   )::bigint / 3600 + 1
               )
            OR max("timestamp") FILTER (WHERE is_history_warmup_hour)
                   + INTERVAL '1 hour'
               <> min("timestamp") FILTER (WHERE is_observed_study_hour)
        LIMIT 1
        """,
    )
    _assert_no_invalid_rows(
        connection,
        "analytics.timeseries frozen panel size",
        """
        SELECT 1
        WHERE (SELECT count(*) FROM analytics.timeseries) <> 6750240
           OR (
               SELECT count(DISTINCT resource_eic)
               FROM analytics.timeseries
            ) <> 70
        LIMIT 1
        """,
    )


def _validate_feature_invariants(connection: Connection) -> None:
    """Validate feature grain, target horizon support, and history support."""

    _assert_no_invalid_rows(
        connection,
        "analytics.timeseries_features duplicate grain",
        """
        SELECT 1
        FROM analytics.timeseries_features
        GROUP BY resource_eic, "timestamp"
        HAVING count(*) > 1
        LIMIT 1
        """,
    )
    _assert_no_invalid_rows(
        connection,
        "analytics.timeseries_features key set",
        """
        SELECT 1
        FROM analytics.timeseries AS t
        FULL JOIN analytics.timeseries_features AS f
          USING (resource_eic, "timestamp")
        WHERE t.resource_eic IS NULL OR f.resource_eic IS NULL
        LIMIT 1
        """,
    )
    _assert_no_invalid_rows(
        connection,
        "analytics.timeseries_features exact outage transitions",
        """
        SELECT 1
        FROM analytics.timeseries_features AS f
        JOIN analytics.timeseries AS current_hour
          USING (resource_eic, "timestamp")
        LEFT JOIN analytics.timeseries AS predecessor
          ON predecessor.resource_eic = current_hour.resource_eic
         AND predecessor."timestamp"
                = current_hour."timestamp" - INTERVAL '1 hour'
        WHERE f.is_history_warmup_hour
                IS DISTINCT FROM current_hour.is_history_warmup_hour
           OR f.is_observed_study_hour
                IS DISTINCT FROM current_hour.is_observed_study_hour
           OR f.is_history_warmup_hour = f.is_observed_study_hour
           OR f.new_unplanned_outage_start IS DISTINCT FROM (
                  COALESCE(current_hour.unplanned_outage, false)
                  AND predecessor.resource_eic IS NOT NULL
                  AND COALESCE(predecessor.unplanned_outage, false) IS FALSE
              )
           OR f.new_unplanned_outage_end IS DISTINCT FROM (
                  NOT COALESCE(current_hour.unplanned_outage, false)
                  AND predecessor.resource_eic IS NOT NULL
                  AND COALESCE(predecessor.unplanned_outage, false) IS TRUE
              )
        LIMIT 1
        """,
    )

    target_is_null = " OR ".join(
        f'f."{column_name}" IS NULL' for column_name in TARGET_COLUMNS
    )
    target_is_not_null = " OR ".join(
        f'f."{column_name}" IS NOT NULL' for column_name in TARGET_COLUMNS
    )
    _assert_no_invalid_rows(
        connection,
        "analytics.timeseries_features targets and history support",
        f"""
        WITH observed_bounds AS (
            SELECT
                resource_eic,
                min("timestamp") AS observed_start,
                max("timestamp") AS observed_end
            FROM analytics.timeseries_features
            WHERE is_observed_study_hour
            GROUP BY resource_eic
        )
        SELECT 1
        FROM analytics.timeseries_features AS f
        JOIN observed_bounds AS bounds USING (resource_eic)
        WHERE f.resource_eic IS NULL
           OR f."timestamp" IS NULL
           OR f.outage_history_observed_hours_prev_30d NOT BETWEEN 0 AND 720
           OR f.outage_history_observed_hours_prev_90d NOT BETWEEN 0 AND 2160
           OR f.outage_history_observed_hours_prev_365d NOT BETWEEN 0 AND 8760
           OR f.outage_history_365d_complete IS DISTINCT FROM
                (f.outage_history_observed_hours_prev_365d = 8760)
           OR f.smard_observed_hours_prev_24h NOT BETWEEN 0 AND 24
           OR f.smard_observed_hours_prev_168h NOT BETWEEN 0 AND 168
           OR (
                f."timestamp" = bounds.observed_start
                AND (
                    f.outage_history_observed_hours_prev_365d <> 8760
                    OR f.outage_history_365d_complete IS NOT TRUE
                )
           )
           OR (
                f.is_observed_study_hour
                AND f."timestamp" <= bounds.observed_end - interval '168 hours'
                AND ({target_is_null})
           )
           OR (
                NOT f.is_observed_study_hour
                AND ({target_is_not_null})
           )
        LIMIT 1
        """,
    )


def rebuild_base_phase(section: str, *, rebuild_outage_views: bool = False) -> None:
    """Commit the SMARD bridge and base time series as one checkpoint.

    The SQL scripts contain their own post-build ``DO`` gates.  Re-running the
    equivalent Python scans here would read the newly materialized base a
    second time without adding an independent checkpoint guarantee.
    """

    engine = get_postgres_engine(section=section)
    try:
        print("Starting checkpoint phase: base", flush=True)
        rebuild_model_views.rebuild_geo_and_sync_location_weather(
            engine,
            rebuild_outage_views=rebuild_outage_views,
        )
        with engine.begin() as connection:
            rebuild_model_views.set_local_calendar_timezone(connection)
            rebuild_model_views.execute_script_order_on_connection(
                connection,
                BASE_SCRIPT_ORDER,
            )
            _validate_relation_columns(
                connection,
                "analytics",
                "timeseries",
                required=BASE_REQUIRED_COLUMNS,
            )
        print("Committed checkpoint phase: base", flush=True)
    finally:
        engine.dispose()


def rebuild_feature_phase(
    section: str,
    *,
    validate_existing_base: bool = True,
) -> None:
    """Commit the expensive shared feature materialization as one checkpoint.

    ``validate_existing_base`` is true for a resume that reuses a base from an
    earlier process.  A consecutive base -> features run already passed the
    embedded base SQL gates and therefore only needs the cheap schema check.
    """

    engine = get_postgres_engine(section=section)
    try:
        print("Starting checkpoint phase: features", flush=True)
        with engine.begin() as connection:
            rebuild_model_views.set_local_calendar_timezone(connection)
            _validate_relation_columns(
                connection,
                "analytics",
                "timeseries",
                required=BASE_REQUIRED_COLUMNS,
            )
            if validate_existing_base:
                _validate_base_invariants(connection)
            rebuild_model_views.drop_dependent_model_views(connection)
            rebuild_model_views.execute_script_order_on_connection(
                connection,
                FEATURE_SCRIPT_ORDER,
            )
            _validate_relation_columns(
                connection,
                "analytics",
                "timeseries_features",
                required=FEATURE_REQUIRED_COLUMNS,
            )
        print("Committed checkpoint phase: features", flush=True)
    finally:
        engine.dispose()


def rebuild_entry_phase(
    section: str,
    *,
    validate_existing_features: bool = True,
) -> None:
    """Commit and validate the four final model entry views.

    ``validate_existing_features`` is true for an entry-only resume.  Features
    built immediately before this phase already passed their embedded SQL
    gates, so the full feature scan can be skipped in that case.
    """

    engine = get_postgres_engine(section=section)
    try:
        print("Starting checkpoint phase: entry", flush=True)
        with engine.begin() as connection:
            rebuild_model_views.set_local_calendar_timezone(connection)
            _validate_relation_columns(
                connection,
                "analytics",
                "timeseries_features",
                required=FEATURE_REQUIRED_COLUMNS,
            )
            if validate_existing_features:
                _validate_feature_invariants(connection)
            rebuild_model_views.execute_script_order_on_connection(
                connection,
                rebuild_model_views.ENTRY_VIEW_SCRIPT_ORDER,
            )
            for schema_name, relation_name in MODEL_VIEWS:
                required_columns = (
                    MODEL_REQUIRED_COLUMNS
                    | set(TARGET_COLUMNS)
                    | {
                        "resource_eic",
                        "timestamp",
                        "unplanned_outage",
                    }
                )
                if relation_name.endswith("_smard"):
                    required_columns.add("resource_group_id")
                _validate_relation_columns(
                    connection,
                    schema_name,
                    relation_name,
                    required=required_columns,
                    forbidden=MODEL_FORBIDDEN_COLUMNS,
                )
            # v_model_information_sets.sql also fails this transaction when
            # an entry view is empty or either final cohort lacks usable
            # start/active label support.
        print("Committed checkpoint phase: entry", flush=True)
    finally:
        engine.dispose()


def rebuild_checkpointed(
    section: str,
    *,
    start_at: str = "base",
    stop_after: str = "entry",
    rebuild_outage_views: bool = False,
) -> None:
    """Run the selected consecutive phases and preserve earlier commits on failure."""

    start_index = PHASES.index(start_at)
    stop_index = PHASES.index(stop_after)
    if start_index > stop_index:
        raise ValueError("--start-at must not come after --stop-after.")
    if rebuild_outage_views and start_at != "base":
        raise ValueError("--with-outage-views requires --start-at base.")

    phase_functions = {
        "base": lambda: rebuild_base_phase(
            section,
            rebuild_outage_views=rebuild_outage_views,
        ),
        "features": lambda: rebuild_feature_phase(
            section,
            validate_existing_base=start_at == "features",
        ),
        "entry": lambda: rebuild_entry_phase(
            section,
            validate_existing_features=start_at == "entry",
        ),
    }
    for phase_name in PHASES[start_index : stop_index + 1]:
        try:
            phase_functions[phase_name]()
        except Exception:
            print(
                f"Checkpoint phase {phase_name!r} failed. Earlier phases remain "
                f"committed; resume with --start-at {phase_name}.",
                flush=True,
            )
            raise


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Rebuild the model dependency chain in separately committed, "
            "resumable phases."
        )
    )
    parser.add_argument("--section", default=POSTGRES_DEFAULT_SECTION)
    parser.add_argument("--start-at", choices=PHASES, default="base")
    parser.add_argument("--stop-after", choices=PHASES, default="entry")
    parser.add_argument(
        "--with-outage-views",
        action="store_true",
        help="Rebuild entsoe.unavailability* in the base checkpoint.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print relation and active-query status without rebuilding.",
    )
    args = parser.parse_args()

    if args.status:
        rebuild_model_views.print_status(args.section)
        return
    rebuild_checkpointed(
        args.section,
        start_at=args.start_at,
        stop_after=args.stop_after,
        rebuild_outage_views=args.with_outage_views,
    )


if __name__ == "__main__":
    main()
