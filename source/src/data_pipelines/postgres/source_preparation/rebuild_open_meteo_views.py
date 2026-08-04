"""Rebuild PostgreSQL materialized views derived from Open-Meteo tables."""

from __future__ import annotations

import argparse
from dataclasses import dataclass

from sqlalchemy import Connection, text
from sqlalchemy.engine import Engine


from environment.configloader import get_postgres_engine


@dataclass(frozen=True)
class WeatherColumn:
    """Open-Meteo weather column metadata used for SQL generation."""

    name: str
    include_rolling_features: bool = True


OPEN_METEO_WEATHER_COLUMNS: tuple[WeatherColumn, ...] = (
    WeatherColumn("hourly_temperature_2m"),
    WeatherColumn("hourly_et0_fao_evapotranspiration"),
    WeatherColumn("hourly_rain"),
    WeatherColumn("hourly_snowfall"),
    WeatherColumn("hourly_snow_depth"),
    WeatherColumn("hourly_dew_point_2m"),
    WeatherColumn("hourly_relative_humidity_2m"),
    WeatherColumn("hourly_weather_code", include_rolling_features=False),
    WeatherColumn("hourly_cloud_cover"),
    WeatherColumn("hourly_wind_speed_10m"),
    WeatherColumn("hourly_soil_temperature_0_to_7cm"),
    WeatherColumn("hourly_soil_moisture_0_to_7cm"),
    WeatherColumn("hourly_soil_moisture_7_to_28cm"),
    WeatherColumn("hourly_soil_temperature_7_to_28cm"),
    WeatherColumn("hourly_soil_moisture_28_to_100cm"),
    WeatherColumn("hourly_soil_moisture_100_to_255cm"),
    WeatherColumn("hourly_soil_temperature_28_to_100cm"),
    WeatherColumn("hourly_soil_temperature_100_to_255cm"),
    WeatherColumn("daily_weather_code", include_rolling_features=False),
    WeatherColumn("daily_temperature_2m_mean"),
    WeatherColumn("daily_temperature_2m_max"),
    WeatherColumn("daily_temperature_2m_min"),
    WeatherColumn("daily_sunshine_duration"),
    WeatherColumn("daily_sunrise", include_rolling_features=False),
    WeatherColumn("daily_sunset", include_rolling_features=False),
    WeatherColumn("daily_precipitation_sum"),
    WeatherColumn("daily_rain_sum"),
    WeatherColumn("daily_snowfall_sum"),
    WeatherColumn("daily_shortwave_radiation_sum"),
    WeatherColumn("daily_et0_fao_evapotranspiration"),
    WeatherColumn("daily_wind_speed_10m_max"),
)

OPEN_METEO_TABLE_COLUMNS: tuple[str, ...] = (
    "resource_eic",
    "date",
    "timestamp",
    *(column.name for column in OPEN_METEO_WEATHER_COLUMNS),
)

MATERIALIZED_VIEW_DROP_ORDER: tuple[str, ...] = (
    "historical_rows_without_forecast",
    "forecast_error_features",
    "forecast_error",
)

MATERIALIZED_VIEW_CREATE_ORDER: tuple[str, ...] = (
    "forecast_error",
    "forecast_error_features",
    "historical_rows_without_forecast",
)
LOCAL_TIME_ZONE_STATEMENT = "SET LOCAL TIME ZONE 'Europe/Berlin'"


def quote_identifier(identifier: str) -> str:
    """Return a PostgreSQL quoted identifier."""

    return '"' + identifier.replace('"', '""') + '"'


def qualified_name(schema: str, object_name: str) -> str:
    """Return a schema-qualified PostgreSQL object name."""

    return f"{quote_identifier(schema)}.{quote_identifier(object_name)}"


def set_local_calendar_timezone(connection: Connection) -> None:
    """Make calendar-derived SQL deterministic for the current transaction."""

    connection.exec_driver_sql(LOCAL_TIME_ZONE_STATEMENT)


def comma_join(expressions: list[str], indent: str = "    ") -> str:
    """Join SQL select expressions with comma/newline formatting."""

    return ",\n".join(f"{indent}{expression}" for expression in expressions)


def weather_column_names(*, rolling_only: bool = False) -> list[str]:
    """Return configured Open-Meteo weather column names."""

    return [
        column.name
        for column in OPEN_METEO_WEATHER_COLUMNS
        if not rolling_only or column.include_rolling_features
    ]


def sql_select_alias(
    source_alias: str, column_name: str, alias: str | None = None
) -> str:
    """Build a quoted select expression with an optional alias."""

    expression = f"{source_alias}.{quote_identifier(column_name)}"
    if alias is None:
        return expression
    return f"{expression} AS {quote_identifier(alias)}"


def time_feature_expressions(timestamp_expression: str) -> list[str]:
    """Build timestamp-derived cyclical feature expressions."""

    return [
        f"EXTRACT(hour FROM {timestamp_expression})::integer AS {quote_identifier('hour')}",
        f"EXTRACT(doy FROM {timestamp_expression})::integer AS {quote_identifier('day_of_year')}",
        f"EXTRACT(month FROM {timestamp_expression})::integer AS {quote_identifier('month')}",
        (
            "sin(2::double precision * pi() * "
            f"EXTRACT(hour FROM {timestamp_expression})::double precision / 24.0::double precision) "
            f"AS {quote_identifier('hour_sin')}"
        ),
        (
            "cos(2::double precision * pi() * "
            f"EXTRACT(hour FROM {timestamp_expression})::double precision / 24.0::double precision) "
            f"AS {quote_identifier('hour_cos')}"
        ),
        (
            "sin(2::double precision * pi() * "
            f"EXTRACT(doy FROM {timestamp_expression})::double precision / 365.25::double precision) "
            f"AS {quote_identifier('doy_sin')}"
        ),
        (
            "cos(2::double precision * pi() * "
            f"EXTRACT(doy FROM {timestamp_expression})::double precision / 365.25::double precision) "
            f"AS {quote_identifier('doy_cos')}"
        ),
        (
            "sin(2::double precision * pi() * "
            f"EXTRACT(month FROM {timestamp_expression})::double precision / 12.0::double precision) "
            f"AS {quote_identifier('month_sin')}"
        ),
        (
            "cos(2::double precision * pi() * "
            f"EXTRACT(month FROM {timestamp_expression})::double precision / 12.0::double precision) "
            f"AS {quote_identifier('month_cos')}"
        ),
    ]


def rolling_feature_aliases(alias_prefix: str) -> list[str]:
    """Return generated rolling feature aliases for a source weather column."""

    return [
        f"{alias_prefix}_lag_1h",
        f"{alias_prefix}_lag_3h",
        f"{alias_prefix}_lag_6h",
        f"{alias_prefix}_lag_24h",
        f"{alias_prefix}_delta_1h",
        f"{alias_prefix}_delta_24h",
        f"{alias_prefix}_avg_24h",
        f"{alias_prefix}_avg_7d",
        f"{alias_prefix}_avg_14d",
        f"{alias_prefix}_min_24h",
        f"{alias_prefix}_max_24h",
        f"{alias_prefix}_range_24h",
        f"{alias_prefix}_std_24h",
    ]


def rolling_feature_expressions(value_expression: str, alias_prefix: str) -> list[str]:
    """Build lag, delta and rolling-window features for a weather value."""

    return [
        f"lag({value_expression}, 1) OVER w AS {quote_identifier(f'{alias_prefix}_lag_1h')}",
        f"lag({value_expression}, 3) OVER w AS {quote_identifier(f'{alias_prefix}_lag_3h')}",
        f"lag({value_expression}, 6) OVER w AS {quote_identifier(f'{alias_prefix}_lag_6h')}",
        f"lag({value_expression}, 24) OVER w AS {quote_identifier(f'{alias_prefix}_lag_24h')}",
        f"{value_expression} - lag({value_expression}, 1) OVER w AS {quote_identifier(f'{alias_prefix}_delta_1h')}",
        f"{value_expression} - lag({value_expression}, 24) OVER w AS {quote_identifier(f'{alias_prefix}_delta_24h')}",
        f"avg({value_expression}) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS {quote_identifier(f'{alias_prefix}_avg_24h')}",
        f"avg({value_expression}) OVER (w ROWS BETWEEN 167 PRECEDING AND CURRENT ROW) AS {quote_identifier(f'{alias_prefix}_avg_7d')}",
        f"avg({value_expression}) OVER (w ROWS BETWEEN 335 PRECEDING AND CURRENT ROW) AS {quote_identifier(f'{alias_prefix}_avg_14d')}",
        f"min({value_expression}) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS {quote_identifier(f'{alias_prefix}_min_24h')}",
        f"max({value_expression}) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS {quote_identifier(f'{alias_prefix}_max_24h')}",
        (
            f"max({value_expression}) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) - "
            f"min({value_expression}) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) "
            f"AS {quote_identifier(f'{alias_prefix}_range_24h')}"
        ),
        f"stddev({value_expression}) OVER (w ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS {quote_identifier(f'{alias_prefix}_std_24h')}",
    ]


def materialized_view_sql(
    schema: str, view_name: str, select_sql: str, *, with_data: bool
) -> str:
    """Wrap a SELECT statement in CREATE MATERIALIZED VIEW SQL."""

    data_clause = "WITH DATA" if with_data else "WITH NO DATA"
    return f"CREATE MATERIALIZED VIEW {qualified_name(schema, view_name)} AS\n{select_sql}\n{data_clause};"


def build_forecast_error_select(schema: str) -> str:
    """Build SELECT SQL for forecast_error."""

    select_expressions = [
        'h."timestamp"',
        'h."date"',
        'h."resource_eic"',
    ]
    select_expressions.extend(
        sql_select_alias("h", column, f"real_{column}")
        for column in weather_column_names()
    )
    select_expressions.extend(
        sql_select_alias("f", column, f"forecast_{column}")
        for column in weather_column_names()
    )
    select_expressions.extend(
        (
            f"h.{quote_identifier(column)}::double precision - "
            f"f.{quote_identifier(column)}::double precision AS {quote_identifier(f'{column}_error')}"
        )
        for column in weather_column_names()
    )

    return (
        "SELECT\n"
        f"{comma_join(select_expressions)}\n"
        f"FROM {qualified_name(schema, 'historical_weather')} h\n"
        f"JOIN {qualified_name(schema, 'historical_weather_forecast')} f\n"
        '    ON h."timestamp" = f."timestamp"\n'
        '   AND h."resource_eic"::text = f."resource_eic"::text'
    )


def build_forecast_error_features_select(schema: str) -> str:
    """Build SELECT SQL for forecast_error_features."""

    base_expressions = [
        'm."timestamp"',
        'm."date"',
        'm."resource_eic"',
    ]
    base_expressions.extend(
        sql_select_alias("m", f"real_{column}") for column in weather_column_names()
    )
    base_expressions.extend(
        sql_select_alias("m", f"forecast_{column}") for column in weather_column_names()
    )
    base_expressions.extend(
        (
            f"m.{quote_identifier(f'{column}_error')} "
            f"AS {quote_identifier(f'{column}_error')}"
        )
        for column in weather_column_names()
    )
    base_expressions.extend(time_feature_expressions('m."timestamp"'))

    rolling_aliases: list[str] = []
    for column in weather_column_names(rolling_only=True):
        alias_prefix = f"real_{column}"
        rolling_aliases.extend(rolling_feature_aliases(alias_prefix))
        base_expressions.extend(
            rolling_feature_expressions(
                f"m.{quote_identifier(alias_prefix)}", alias_prefix
            )
        )

    output_columns = [
        "timestamp",
        "date",
        "resource_eic",
        *(f"real_{column}" for column in weather_column_names()),
        *(f"forecast_{column}" for column in weather_column_names()),
        *(f"{column}_error" for column in weather_column_names()),
        "hour",
        "day_of_year",
        "month",
        "hour_sin",
        "hour_cos",
        "doy_sin",
        "doy_cos",
        "month_sin",
        "month_cos",
        *rolling_aliases,
    ]

    return (
        "WITH base AS (\n"
        "    SELECT\n"
        f"{comma_join(base_expressions, indent='        ')}\n"
        f"    FROM {qualified_name(schema, 'forecast_error')} m\n"
        '    WINDOW w AS (PARTITION BY m."resource_eic" ORDER BY m."timestamp")\n'
        ")\n"
        "SELECT\n"
        f"{comma_join([quote_identifier(column) for column in output_columns])}\n"
        "FROM base"
    )


def build_historical_rows_without_forecast_select(schema: str) -> str:
    """Build SELECT SQL for historical_rows_without_forecast."""

    base_expressions = [
        'real."timestamp"',
        'real."date"',
        'real."resource_eic"',
    ]
    base_expressions.extend(
        sql_select_alias("real", column, f"real_{column}")
        for column in weather_column_names()
    )
    base_expressions.extend(time_feature_expressions('real."timestamp"'))

    rolling_aliases: list[str] = []
    for column in weather_column_names(rolling_only=True):
        alias_prefix = f"real_{column}"
        rolling_aliases.extend(rolling_feature_aliases(alias_prefix))
        base_expressions.extend(
            rolling_feature_expressions(
                f"real.{quote_identifier(column)}", alias_prefix
            )
        )

    output_columns = [
        "timestamp",
        "date",
        "resource_eic",
        *(f"real_{column}" for column in weather_column_names()),
        "hour",
        "day_of_year",
        "month",
        "hour_sin",
        "hour_cos",
        "doy_sin",
        "doy_cos",
        "month_sin",
        "month_cos",
        *rolling_aliases,
    ]

    return (
        "WITH base AS (\n"
        "    SELECT\n"
        f"{comma_join(base_expressions, indent='        ')}\n"
        f"    FROM {qualified_name(schema, 'historical_weather')} real\n"
        f"    LEFT JOIN {qualified_name(schema, 'historical_weather_forecast')} f\n"
        '        ON f."timestamp" = real."timestamp"\n'
        '       AND f."resource_eic"::text = real."resource_eic"::text\n'
        '    WHERE f."timestamp" IS NULL\n'
        '    WINDOW w AS (PARTITION BY real."resource_eic" ORDER BY real."timestamp")\n'
        ")\n"
        "SELECT\n"
        f"{comma_join([quote_identifier(column) for column in output_columns])}\n"
        "FROM base"
    )


def build_rebuild_statements(schema: str, *, with_data: bool) -> list[tuple[str, str]]:
    """Build all DROP and CREATE statements in dependency order."""

    statements: list[tuple[str, str]] = [
        (
            f"drop_{view_name}",
            f"DROP MATERIALIZED VIEW IF EXISTS {qualified_name(schema, view_name)};",
        )
        for view_name in MATERIALIZED_VIEW_DROP_ORDER
    ]
    statements.extend(
        [
            (
                "create_open_meteo_forecast_error",
                materialized_view_sql(
                    schema,
                    "forecast_error",
                    build_forecast_error_select(schema),
                    with_data=with_data,
                ),
            ),
            (
                "create_open_meteo_forecast_error_features",
                materialized_view_sql(
                    schema,
                    "forecast_error_features",
                    build_forecast_error_features_select(schema),
                    with_data=with_data,
                ),
            ),
            (
                "create_open_meteo_historical_rows_without_forecast",
                materialized_view_sql(
                    schema,
                    "historical_rows_without_forecast",
                    build_historical_rows_without_forecast_select(schema),
                    with_data=with_data,
                ),
            ),
        ]
    )
    return statements


def fetch_object_columns(
    connection: Connection, schema: str, object_name: str
) -> set[str]:
    """Fetch column names for a table or view from information_schema."""

    rows = connection.execute(
        text(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = :schema_name
              AND table_name = :object_name
            """
        ),
        {"schema_name": schema, "object_name": object_name},
    ).scalars()
    return {str(row) for row in rows}


def validate_required_columns(connection: Connection, schema: str) -> None:
    """Validate that current Open-Meteo tables expose the expected columns."""

    table_names = (
        "historical_weather",
        "historical_weather_forecast",
    )
    expected_columns = set(OPEN_METEO_TABLE_COLUMNS)

    for table_name in table_names:
        actual_columns = fetch_object_columns(connection, schema, table_name)
        missing_columns = sorted(expected_columns - actual_columns)
        if missing_columns:
            raise RuntimeError(
                f"{schema}.{table_name} is missing expected Open-Meteo columns: "
                f"{', '.join(missing_columns)}"
            )


def validate_required_objects(connection: Connection, schema: str) -> None:
    """Validate base objects needed by the rebuilt materialized views."""

    required_objects = (
        "historical_weather",
        "historical_weather_forecast",
    )

    for object_name in required_objects:
        regclass = connection.execute(
            text("SELECT to_regclass(:qualified_name)"),
            {"qualified_name": f"{schema}.{object_name}"},
        ).scalar_one()
        if regclass is None:
            raise RuntimeError(
                f"Required database object does not exist: {schema}.{object_name}"
            )


def print_sql(statements: list[tuple[str, str]]) -> None:
    """Print generated SQL statements."""

    for statement_name, statement_sql in statements:
        print(f"-- {statement_name}")
        print(statement_sql)
        print()


def execute_rebuild(section: str, schema: str, *, with_data: bool) -> None:
    """Validate schema and execute all materialized-view rebuild statements."""

    engine = get_postgres_engine(section=section)
    statements = build_rebuild_statements(schema, with_data=with_data)

    with engine.begin() as connection:
        set_local_calendar_timezone(connection)
        validate_required_objects(connection, schema)
        validate_required_columns(connection, schema)

        for statement_name, statement_sql in statements:
            print(f"Executing {statement_name}...")
            connection.execute(text(statement_sql))


def fetch_materialized_view_status(
    section: str, schema: str
) -> list[tuple[str, bool | None]]:
    """Return population status for the managed materialized views."""

    engine = get_postgres_engine(section=section)
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                """
                SELECT matviewname, ispopulated
                FROM pg_matviews
                WHERE schemaname = :schema_name
                """
            ),
            {"schema_name": schema},
        ).mappings()
        status_by_name = {
            str(row["matviewname"]): bool(row["ispopulated"]) for row in rows
        }

    return [
        (view_name, status_by_name.get(view_name))
        for view_name in MATERIALIZED_VIEW_CREATE_ORDER
    ]


def print_materialized_view_status(section: str, schema: str) -> None:
    """Print population status for the managed materialized views."""

    for view_name, is_populated in fetch_materialized_view_status(section, schema):
        if is_populated is None:
            status = "missing"
        elif is_populated:
            status = "populated"
        else:
            status = "not populated"
        print(f"{schema}.{view_name}: {status}")


def refresh_materialized_views_on_engine(
    engine: Engine,
    schema: str,
) -> None:
    """Refresh the full managed dependency chain atomically on one engine."""

    with engine.begin() as connection:
        set_local_calendar_timezone(connection)
        validate_required_objects(connection, schema)
        validate_required_columns(connection, schema)
        for target_view in MATERIALIZED_VIEW_CREATE_ORDER:
            print(f"Refreshing {schema}.{target_view}...")
            connection.execute(
                text(f"REFRESH MATERIALIZED VIEW {qualified_name(schema, target_view)}")
            )


def refresh_materialized_views(section: str, schema: str) -> None:
    """Refresh the full managed dependency chain using project configuration."""
    engine = get_postgres_engine(section=section)
    try:
        refresh_materialized_views_on_engine(engine, schema)
    finally:
        engine.dispose()


def main() -> None:
    """Run the module command-line workflow."""
    parser = argparse.ArgumentParser(
        description="Rebuild Open-Meteo-derived PostgreSQL materialized views with the current weather schema."
    )
    parser.add_argument(
        "--section",
        default="local PostgreSQL powerplant_unavailability",
        help="PostgreSQL section from src/environment/.env.",
    )
    parser.add_argument(
        "--schema",
        default="open_meteo",
        help="Target PostgreSQL schema for the materialized views.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print generated SQL instead of executing it.",
    )
    parser.add_argument(
        "--with-no-data",
        action="store_true",
        help="Create materialized views WITH NO DATA for a faster DDL-only rebuild.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print whether the managed materialized views are populated, then exit.",
    )
    parser.add_argument(
        "--refresh-only",
        action="store_true",
        help="Atomically refresh the complete existing materialized-view chain.",
    )
    args = parser.parse_args()
    with_data = not args.with_no_data
    statements = build_rebuild_statements(args.schema, with_data=with_data)

    if args.status:
        print_materialized_view_status(args.section, args.schema)
        return

    if args.refresh_only:
        if args.with_no_data:
            parser.error("--with-no-data cannot be combined with --refresh-only.")
        if args.dry_run:
            print_sql(
                [
                    (
                        f"refresh_{view_name}",
                        f"REFRESH MATERIALIZED VIEW {qualified_name(args.schema, view_name)};",
                    )
                    for view_name in MATERIALIZED_VIEW_CREATE_ORDER
                ]
            )
            return
        refresh_materialized_views(args.section, args.schema)
        print("Open-Meteo materialized views refreshed.")
        return

    if args.dry_run:
        print_sql(statements)
        return

    execute_rebuild(args.section, args.schema, with_data=with_data)
    print("Open-Meteo materialized views rebuilt.")


if __name__ == "__main__":
    main()
