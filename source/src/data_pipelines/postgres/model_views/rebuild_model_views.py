"""Rebuild model feature materializations and entry views in dependency order."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine


from environment.configloader import POSTGRES_DEFAULT_SECTION, get_postgres_engine


MODEL_VIEW_SCRIPT_DIR = Path(__file__).resolve().parent
SOURCE_PREPARATION_SCRIPT_DIR = MODEL_VIEW_SCRIPT_DIR.parent / "source_preparation"
MATCHING_SCRIPT_DIR = MODEL_VIEW_SCRIPT_DIR.parent / "matching"
LOCAL_TIME_ZONE_STATEMENT = "SET LOCAL TIME ZONE 'Europe/Berlin'"
SMARD_MATCH_CONTRACT_BOOTSTRAP_ORDER = ("bootstrap_smard_match_contract.sql",)
OPEN_METEO_SYNC_STATE_BOOTSTRAP_ORDER = (
    "bootstrap_open_meteo_historical_sync_state.sql",
)
GEO_LOCATION_SCRIPT_ORDER = ("rebuild_geo_location_views.sql",)
MODEL_SCHEMA_BOOTSTRAP_ORDER = ("bootstrap_model_schemas.sql",)
MODEL_VIEW_SCRIPT_ORDER = (
    *MODEL_SCHEMA_BOOTSTRAP_ORDER,
    "mv_smard_generation_by_resource_hour.sql",
    "v_timeseries_history_warmup.sql",
    "mv_timeseries.sql",
    "mv_timeseries_features.sql",
    "v_model_information_sets.sql",
)
PRE_TIMESERIES_SCRIPT_ORDER = (
    *MODEL_SCHEMA_BOOTSTRAP_ORDER,
    "mv_smard_generation_by_resource_hour.sql",
    "v_timeseries_history_warmup.sql",
)
NO_DATA_TIMESERIES_AND_DOWNSTREAM_SCRIPT_ORDER = (
    "mv_timeseries.sql",
    "mv_timeseries_features.sql",
    "v_model_information_sets.sql",
)
ENTRY_VIEW_SCRIPT_ORDER = ("v_model_information_sets.sql",)
FEATURE_AND_ENTRY_VIEW_SCRIPT_ORDER = (
    "mv_timeseries_features.sql",
    *ENTRY_VIEW_SCRIPT_ORDER,
)
OUTAGE_VIEW_SCRIPT_ORDER = (
    "create_entsoe_unavailability_views.sql",
    "create_entsoe_outage_power_plant_scope_views.sql",
)

DEPENDENT_RELATIONS = (
    ("ml", "known_at_t_smard"),
    ("ml", "known_futures_smard"),
    ("ml", "known_at_t"),
    ("ml", "known_futures"),
    ("analytics", "timeseries_features"),
)
BASE_TIMESERIES_RELATION = ("analytics", "timeseries")
HISTORY_WARMUP_RELATION = ("analytics", "timeseries_history_warmup")
SMARD_GENERATION_BRIDGE_RELATION = ("analytics", "smard_generation_by_resource_hour")
POPULATED_ONLY_VALIDATION_START = "-- BEGIN POPULATED-ONLY VALIDATION"
POPULATED_ONLY_VALIDATION_END = "-- END POPULATED-ONLY VALIDATION"
NO_DATA_MATERIALIZED_VIEW_SCRIPT_NAMES = frozenset(
    {
        "mv_timeseries.sql",
        "mv_timeseries_features.sql",
    }
)
NO_DATA_SCRIPT_NAMES = frozenset(
    {
        *NO_DATA_TIMESERIES_AND_DOWNSTREAM_SCRIPT_ORDER,
        *FEATURE_AND_ENTRY_VIEW_SCRIPT_ORDER,
    }
)


def quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def qualified_name(schema: str, relation_name: str) -> str:
    return f"{quote_identifier(schema)}.{quote_identifier(relation_name)}"


def execute_sql(
    connection: Connection, statement_name: str, statement_sql: str
) -> None:
    print(f"Executing {statement_name}...", flush=True)
    connection.execute(text(statement_sql))
    print(f"Finished {statement_name}.", flush=True)


def set_local_calendar_timezone(connection: Connection) -> None:
    """Make calendar-derived SQL deterministic for the current transaction."""

    connection.exec_driver_sql(LOCAL_TIME_ZONE_STATEMENT)


def render_script_sql(
    script_name: str,
    statement_sql: str,
    *,
    with_data: bool = True,
) -> str:
    """Render model-view SQL for a populated or definition-only rebuild."""

    if with_data:
        return statement_sql
    if script_name not in NO_DATA_SCRIPT_NAMES:
        raise ValueError(
            "WITH NO DATA is supported only for the feature and entry-view scripts."
        )

    if script_name in NO_DATA_MATERIALIZED_VIEW_SCRIPT_NAMES:
        if statement_sql.count("WITH DATA;") != 1:
            raise ValueError(
                f"{script_name} must contain exactly one WITH DATA clause."
            )
        statement_sql = statement_sql.replace("WITH DATA;", "WITH NO DATA;")

    start_count = statement_sql.count(POPULATED_ONLY_VALIDATION_START)
    end_count = statement_sql.count(POPULATED_ONLY_VALIDATION_END)
    if start_count != end_count or start_count < 1:
        raise ValueError(
            f"{script_name} must contain one or more balanced populated-only "
            "validation blocks."
        )

    validation_pattern = re.compile(
        rf"{re.escape(POPULATED_ONLY_VALIDATION_START)}.*?"
        rf"{re.escape(POPULATED_ONLY_VALIDATION_END)}\r?\n?",
        flags=re.DOTALL,
    )
    return validation_pattern.sub("", statement_sql)


def drop_dependent_model_views(
    connection: Connection, *, include_base_timeseries: bool = False
) -> None:
    """Drop dependent model relations without CASCADE."""

    relations = list(DEPENDENT_RELATIONS)
    if include_base_timeseries:
        relations.append(BASE_TIMESERIES_RELATION)
        relations.append(SMARD_GENERATION_BRIDGE_RELATION)
        relations.append(HISTORY_WARMUP_RELATION)

    for schema_name, relation_name in relations:
        relkind = connection.execute(
            text(
                """
                SELECT c.relkind
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = :schema_name
                  AND c.relname = :relation_name
                  AND c.relkind IN ('v', 'm')
                """
            ),
            {"schema_name": schema_name, "relation_name": relation_name},
        ).scalar_one_or_none()
        if relkind is None:
            continue

        drop_kind = "VIEW" if relkind == "v" else "MATERIALIZED VIEW"
        statement_name = f"drop {schema_name}.{relation_name}"
        execute_sql(
            connection,
            statement_name,
            f"DROP {drop_kind} {qualified_name(schema_name, relation_name)}",
        )


def execute_script_order_on_connection(
    connection: Connection,
    script_order: tuple[str, ...],
    *,
    with_data: bool = True,
) -> None:
    """Execute an ordered set of SQL files on one transaction connection."""

    for script_name in script_order:
        if script_name in (
            *OUTAGE_VIEW_SCRIPT_ORDER,
            *OPEN_METEO_SYNC_STATE_BOOTSTRAP_ORDER,
        ):
            script_dir = SOURCE_PREPARATION_SCRIPT_DIR
        elif script_name in (
            *SMARD_MATCH_CONTRACT_BOOTSTRAP_ORDER,
            *GEO_LOCATION_SCRIPT_ORDER,
        ):
            script_dir = MATCHING_SCRIPT_DIR
        else:
            script_dir = MODEL_VIEW_SCRIPT_DIR
        script_path = script_dir / script_name
        statement_sql = script_path.read_text(encoding="utf-8")
        statement_sql = render_script_sql(
            script_name,
            statement_sql,
            with_data=with_data,
        )
        execute_sql(connection, script_name, statement_sql)


def execute_script_order(section: str, script_order: tuple[str, ...]) -> None:
    """Execute an ordered set of SQL files atomically."""

    engine = get_postgres_engine(section=section)
    with engine.begin() as connection:
        set_local_calendar_timezone(connection)
        execute_script_order_on_connection(connection, script_order)


def synchronize_location_changed_historical_weather(engine: Engine) -> bool:
    """Refresh historical weather only for proven coordinate changes."""

    from data_pipelines.open_meteo.api import (
        historical_weather,
        historical_weather_forecast,
    )
    from data_pipelines.open_meteo.api.historical_sync import (
        list_historical_resources_with_location_changes,
        sync_historical_source,
    )
    from data_pipelines.open_meteo.api.open_meteo_common import (
        create_openmeteo_client,
    )

    jobs = (
        (
            historical_weather.SYNC_CONFIG,
            historical_weather.fetch_historical_weather_for_location,
        ),
        (
            historical_weather_forecast.SYNC_CONFIG,
            historical_weather_forecast.fetch_historical_forecast_for_location,
        ),
    )
    resources_by_relation = {
        config.table: list_historical_resources_with_location_changes(
            engine,
            source_relation=config.table,
        )
        for config, _fetch_period in jobs
    }
    if not any(resources_by_relation.values()):
        print(
            "Historical Open-Meteo coordinates already match canonical locations; "
            "no API refresh required.",
            flush=True,
        )
        return False

    for source_relation, resource_eics in resources_by_relation.items():
        print(
            f"Location-scoped Open-Meteo refresh plan for {source_relation}: "
            f"{len(resource_eics)} resource(s) ({', '.join(resource_eics)}).",
            flush=True,
        )

    openmeteo_client = create_openmeteo_client()
    for config, fetch_period in jobs:
        for resource_eic in resources_by_relation[config.table]:
            sync_historical_source(
                engine=engine,
                openmeteo_client=openmeteo_client,
                fetch_period=fetch_period,
                config=config,
                resource_eic=resource_eic,
            )
    return True


def refresh_open_meteo_derived_materializations(engine: Engine) -> None:
    """Refresh the derived Open-Meteo MV chain after raw coordinate repairs."""

    from data_pipelines.postgres.source_preparation.rebuild_open_meteo_views import (
        refresh_materialized_views_on_engine,
    )

    refresh_materialized_views_on_engine(engine, "open_meteo")


def rebuild_geo_checkpoint(
    engine: Engine,
    *,
    rebuild_outage_views: bool = False,
) -> None:
    """Validate persistent contracts and rebuild canonical Geo without source data."""

    with engine.begin() as connection:
        set_local_calendar_timezone(connection)
        execute_script_order_on_connection(
            connection,
            SMARD_MATCH_CONTRACT_BOOTSTRAP_ORDER,
        )
        execute_script_order_on_connection(
            connection,
            OPEN_METEO_SYNC_STATE_BOOTSTRAP_ORDER,
        )
        drop_dependent_model_views(
            connection,
            include_base_timeseries=True,
        )
        if rebuild_outage_views:
            execute_script_order_on_connection(connection, OUTAGE_VIEW_SCRIPT_ORDER)
        execute_script_order_on_connection(connection, GEO_LOCATION_SCRIPT_ORDER)
    print("Committed canonical geo checkpoint.", flush=True)


def rebuild_geo_and_sync_location_weather(
    engine: Engine,
    *,
    rebuild_outage_views: bool = False,
) -> None:
    """Rebuild canonical Geo, then repair stale historical weather."""

    rebuild_geo_checkpoint(
        engine,
        rebuild_outage_views=rebuild_outage_views,
    )
    synchronize_location_changed_historical_weather(engine)
    refresh_open_meteo_derived_materializations(engine)


def rebuild_geo_only(
    section: str,
    *,
    rebuild_outage_views: bool = False,
) -> None:
    """Build the data-free Geo checkpoint without Open-Meteo synchronization."""

    engine = get_postgres_engine(section=section)
    try:
        rebuild_geo_checkpoint(
            engine,
            rebuild_outage_views=rebuild_outage_views,
        )
    finally:
        engine.dispose()


def rebuild_model_views(
    section: str,
    *,
    rebuild_outage_views: bool = False,
) -> None:
    """Recreate model materialized views and entry views."""

    engine = get_postgres_engine(section=section)
    try:
        rebuild_geo_and_sync_location_weather(
            engine,
            rebuild_outage_views=rebuild_outage_views,
        )
        with engine.begin() as connection:
            set_local_calendar_timezone(connection)
            execute_script_order_on_connection(connection, MODEL_VIEW_SCRIPT_ORDER)
    finally:
        engine.dispose()


def rebuild_through_timeseries_definitions(
    section: str,
    *,
    rebuild_outage_views: bool = False,
) -> None:
    """Build upstream data and install timeseries/downstream definitions only."""

    engine = get_postgres_engine(section=section)
    try:
        rebuild_geo_and_sync_location_weather(
            engine,
            rebuild_outage_views=rebuild_outage_views,
        )
        with engine.begin() as connection:
            set_local_calendar_timezone(connection)
            execute_script_order_on_connection(
                connection,
                PRE_TIMESERIES_SCRIPT_ORDER,
            )
            execute_script_order_on_connection(
                connection,
                NO_DATA_TIMESERIES_AND_DOWNSTREAM_SCRIPT_ORDER,
                with_data=False,
            )
        print(
            "Committed upstream materializations and WITH NO DATA model definitions; "
            "analytics.timeseries was not populated.",
            flush=True,
        )
    finally:
        engine.dispose()


def rebuild_entry_views(section: str) -> None:
    """Recreate only the model entry views on an existing feature materialization."""

    execute_script_order(section, ENTRY_VIEW_SCRIPT_ORDER)


def rebuild_feature_and_entry_views(
    section: str,
    *,
    with_data: bool = True,
) -> None:
    """Recreate the shared feature materialization and dependent entry views."""

    engine = get_postgres_engine(section=section)
    with engine.begin() as connection:
        set_local_calendar_timezone(connection)
        # Current entry views depend on the shared feature materialization.
        drop_dependent_model_views(connection)
        if with_data:
            execute_script_order_on_connection(
                connection,
                FEATURE_AND_ENTRY_VIEW_SCRIPT_ORDER,
            )
        else:
            execute_script_order_on_connection(
                connection,
                FEATURE_AND_ENTRY_VIEW_SCRIPT_ORDER,
                with_data=False,
            )


def print_status(section: str) -> None:
    """Print relation and active-query status for model rebuild objects."""

    engine = get_postgres_engine(section=section)
    with engine.connect() as connection:
        relation_rows = connection.execute(
            text(
                """
                SELECT wanted.schema_name,
                       wanted.relation_name,
                       c.relkind,
                       c.reltuples::bigint AS estimated_rows,
                       m.ispopulated
                FROM (VALUES
                    ('analytics', 'smard_generation_by_resource_hour'),
                    ('analytics', 'timeseries_history_warmup'),
                    ('analytics', 'timeseries'),
                    ('analytics', 'timeseries_features'),
                    ('ml', 'known_at_t'),
                    ('ml', 'known_futures'),
                    ('ml', 'known_at_t_smard'),
                    ('ml', 'known_futures_smard')
                ) AS wanted(schema_name, relation_name)
                LEFT JOIN pg_namespace n
                  ON n.nspname = wanted.schema_name
                LEFT JOIN pg_class c
                  ON c.relnamespace = n.oid
                 AND c.relname = wanted.relation_name
                LEFT JOIN pg_matviews m
                  ON m.schemaname = n.nspname
                 AND m.matviewname = c.relname
                ORDER BY wanted.schema_name, wanted.relation_name
                """
            )
        ).mappings()
        print("Model relation status:", flush=True)
        for row in relation_rows:
            relkind = row["relkind"]
            if relkind == "m":
                kind = "materialized_view"
            elif relkind == "v":
                kind = "view"
            elif relkind is None:
                kind = "missing"
            else:
                kind = str(relkind)
            populated = row["ispopulated"]
            populated_text = "" if populated is None else f", populated={populated}"
            print(
                f"- {row['schema_name']}.{row['relation_name']}: "
                f"{kind}, estimated_rows={row['estimated_rows']}{populated_text}",
                flush=True,
            )

        activity_rows = connection.execute(
            text(
                """
                SELECT pid,
                       state,
                       wait_event_type,
                       wait_event,
                       now() - query_start AS runtime,
                       left(query, 160) AS query
                FROM pg_stat_activity
                WHERE datname = current_database()
                  AND pid <> pg_backend_pid()
                  AND state <> 'idle'
                ORDER BY query_start NULLS LAST
                """
            )
        ).mappings()
        print("Active database work:", flush=True)
        active_count = 0
        for row in activity_rows:
            active_count += 1
            print(
                f"- pid={row['pid']} state={row['state']} "
                f"wait={row['wait_event_type']}/{row['wait_event']} "
                f"runtime={row['runtime']} query={row['query']}",
                flush=True,
            )
        if active_count == 0:
            print("- none", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Rebuild analytics.timeseries, analytics.timeseries_features, and the "
            "known_at_t / known_futures model entry views."
        )
    )
    parser.add_argument("--section", default=POSTGRES_DEFAULT_SECTION)
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print model relation status and active database work without rebuilding.",
    )
    parser.add_argument(
        "--entry-views-only",
        action="store_true",
        help="Rebuild the known_at_t and known_futures entry views.",
    )
    parser.add_argument(
        "--features-and-entry-views-only",
        action="store_true",
        help="Rebuild analytics.timeseries_features and then all model entry views.",
    )
    parser.add_argument(
        "--with-outage-views",
        action="store_true",
        help="Rebuild entsoe.unavailability* views before rebuilding model materializations.",
    )
    parser.add_argument(
        "--with-no-data",
        action="store_true",
        help=(
            "Create analytics.timeseries_features without populating it and recreate "
            "its entry-view definitions; requires --features-and-entry-views-only."
        ),
    )
    parser.add_argument(
        "--through-timeseries-definitions",
        action="store_true",
        help=(
            "Build canonical geo and pre-timeseries objects, selectively refresh "
            "coordinate-changed historical weather, and create analytics.timeseries "
            "plus downstream model relations WITH NO DATA."
        ),
    )
    parser.add_argument(
        "--geo-only",
        action="store_true",
        help=(
            "Bootstrap persistent contracts, safely drop dependent model views, "
            "and rebuild canonical Geo without Open-Meteo synchronization."
        ),
    )

    args = parser.parse_args()
    if args.with_no_data and not args.features_and_entry_views_only:
        parser.error("--with-no-data requires --features-and-entry-views-only.")
    if args.through_timeseries_definitions and (
        args.entry_views_only or args.features_and_entry_views_only or args.with_no_data
    ):
        parser.error(
            "--through-timeseries-definitions cannot be combined with an only-mode, "
            "or --with-no-data."
        )
    if args.geo_only and (
        args.entry_views_only
        or args.features_and_entry_views_only
        or args.with_no_data
        or args.through_timeseries_definitions
    ):
        parser.error(
            "--geo-only cannot be combined with another only-mode, "
            "--with-no-data, or --through-timeseries-definitions."
        )
    if args.status and (
        args.entry_views_only
        or args.features_and_entry_views_only
        or args.with_no_data
        or args.through_timeseries_definitions
        or args.geo_only
        or args.with_outage_views
    ):
        parser.error("--status cannot be combined with a rebuild option.")
    if args.status:
        print_status(args.section)
        return
    if args.entry_views_only:
        rebuild_entry_views(args.section)
        return
    if args.features_and_entry_views_only:
        rebuild_feature_and_entry_views(
            args.section,
            with_data=not args.with_no_data,
        )
        return
    if args.through_timeseries_definitions:
        rebuild_through_timeseries_definitions(
            args.section,
            rebuild_outage_views=args.with_outage_views,
        )
        return
    if args.geo_only:
        rebuild_geo_only(
            args.section,
            rebuild_outage_views=args.with_outage_views,
        )
        return
    rebuild_model_views(
        args.section,
        rebuild_outage_views=args.with_outage_views,
    )


if __name__ == "__main__":
    main()
