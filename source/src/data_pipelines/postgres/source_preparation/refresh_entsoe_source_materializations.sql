-- Canonical ENTSO-E source transformations and refresh order.
-- Missing materialized views are created; incompatible definitions fail closed.

BEGIN;

SET LOCAL TIME ZONE 'Europe/Berlin';

CREATE SCHEMA IF NOT EXISTS entsoe;

DO $dependency_contract$
DECLARE
    required_relation text;
    relation_kind "char";
BEGIN
    FOREACH required_relation IN ARRAY ARRAY[
        'entsoe.day_ahead_load_forecast_dedicated_renewables',
        'entsoe.day_ahead_prices'
    ]::text[] LOOP
        SELECT relation.relkind
        INTO relation_kind
        FROM pg_class AS relation
        WHERE relation.oid = to_regclass(required_relation);

        IF relation_kind IS DISTINCT FROM 'r'::"char" THEN
            RAISE EXCEPTION
                '% must be an ordinary table before ENTSO-E source transformations are rebuilt, found relkind %.',
                required_relation,
                relation_kind;
        END IF;
    END LOOP;
END
$dependency_contract$;

CREATE MATERIALIZED VIEW IF NOT EXISTS entsoe.day_ahead_load_processed AS
WITH gap_filled AS (
    SELECT
        raw."timestamp",
        count(raw.total_forecast_mw) OVER (
            ORDER BY raw."timestamp"
        ) AS total_load_group,
        raw.total_forecast_mw,
        raw.solar_forecast_mw,
        raw.wind_offshore_forecast_mw,
        raw.wind_onshore_forecast_mw
    FROM entsoe.day_ahead_load_forecast_dedicated_renewables AS raw
),
forward_filled AS (
    SELECT
        gap_filled."timestamp",
        first_value(gap_filled.total_forecast_mw) OVER (
            PARTITION BY gap_filled.total_load_group
            ORDER BY gap_filled."timestamp"
        ) AS total_forecast_mw,
        gap_filled.solar_forecast_mw AS solar_mw,
        gap_filled.wind_offshore_forecast_mw AS wind_offshore_mw,
        gap_filled.wind_onshore_forecast_mw AS wind_onshore_mw
    FROM gap_filled
)
SELECT
    "timestamp",
    total_forecast_mw,
    solar_mw,
    wind_offshore_mw,
    wind_onshore_mw,
    total_forecast_mw
        - (solar_mw + wind_offshore_mw + wind_onshore_mw)
        AS residual_load_mw
FROM forward_filled
ORDER BY "timestamp"
WITH NO DATA;

CREATE MATERIALIZED VIEW IF NOT EXISTS entsoe.day_ahead_prices_15min AS
SELECT
    expanded."timestamp",
    source.price_eur_mwh
FROM entsoe.day_ahead_prices AS source
CROSS JOIN LATERAL generate_series(
    source."timestamp",
    source."timestamp" + INTERVAL '45 minutes',
    INTERVAL '15 minutes'
) AS expanded("timestamp")
WHERE source."timestamp" < TIMESTAMPTZ '2025-10-01 00:00:00+02'
UNION ALL
SELECT
    source."timestamp",
    source.price_eur_mwh
FROM entsoe.day_ahead_prices AS source
WHERE source."timestamp" >= TIMESTAMPTZ '2025-10-01 00:00:00+02'
WITH NO DATA;

DO $contract$
DECLARE
    expected_contract record;
    relation_oid oid;
    relation_kind "char";
    actual_columns text[];
    actual_definition text;
BEGIN
    FOR expected_contract IN
        SELECT *
        FROM (
            VALUES
                (
                    'entsoe.day_ahead_load_processed',
                    ARRAY[
                        'timestamp:timestamp with time zone',
                        'total_forecast_mw:double precision',
                        'solar_mw:double precision',
                        'wind_offshore_mw:double precision',
                        'wind_onshore_mw:double precision',
                        'residual_load_mw:double precision'
                    ]::text[],
                    $load_definition$
                    WITH gap_filled AS (
                             SELECT raw."timestamp",
                                count(raw.total_forecast_mw) OVER (ORDER BY raw."timestamp") AS total_load_group,
                                raw.total_forecast_mw,
                                raw.solar_forecast_mw,
                                raw.wind_offshore_forecast_mw,
                                raw.wind_onshore_forecast_mw
                               FROM entsoe.day_ahead_load_forecast_dedicated_renewables raw
                            ), forward_filled AS (
                             SELECT gap_filled."timestamp",
                                first_value(gap_filled.total_forecast_mw) OVER (PARTITION BY gap_filled.total_load_group ORDER BY gap_filled."timestamp") AS total_forecast_mw,
                                gap_filled.solar_forecast_mw AS solar_mw,
                                gap_filled.wind_offshore_forecast_mw AS wind_offshore_mw,
                                gap_filled.wind_onshore_forecast_mw AS wind_onshore_mw
                               FROM gap_filled
                            )
                     SELECT "timestamp",
                        total_forecast_mw,
                        solar_mw,
                        wind_offshore_mw,
                        wind_onshore_mw,
                        total_forecast_mw - (solar_mw + wind_offshore_mw + wind_onshore_mw) AS residual_load_mw
                       FROM forward_filled
                      ORDER BY "timestamp"
                    $load_definition$::text
                ),
                (
                    'entsoe.day_ahead_prices_15min',
                    ARRAY[
                        'timestamp:timestamp with time zone',
                        'price_eur_mwh:double precision'
                    ]::text[],
                    $price_definition$
                    SELECT expanded."timestamp",
                        source.price_eur_mwh
                       FROM entsoe.day_ahead_prices source
                         CROSS JOIN LATERAL generate_series(source."timestamp", source."timestamp" + '00:45:00'::interval, '00:15:00'::interval) expanded("timestamp")
                      WHERE source."timestamp" < '2025-10-01 00:00:00+02'::timestamp with time zone
                    UNION ALL
                     SELECT source."timestamp",
                        source.price_eur_mwh
                       FROM entsoe.day_ahead_prices source
                      WHERE source."timestamp" >= '2025-10-01 00:00:00+02'::timestamp with time zone
                    $price_definition$::text
                )
        ) AS contracts(
            relation_name,
            expected_columns,
            expected_definition
        )
    LOOP
        relation_oid := to_regclass(expected_contract.relation_name);

        SELECT relation.relkind
        INTO relation_kind
        FROM pg_class AS relation
        WHERE relation.oid = relation_oid;

        IF relation_kind IS DISTINCT FROM 'm'::"char" THEN
            RAISE EXCEPTION
                '% must be a materialized view, found relkind %.',
                expected_contract.relation_name,
                relation_kind;
        END IF;

        SELECT array_agg(
            format(
                '%s:%s',
                attribute.attname,
                pg_catalog.format_type(
                    attribute.atttypid,
                    attribute.atttypmod
                )
            )
            ORDER BY attribute.attnum
        )
        INTO actual_columns
        FROM pg_attribute AS attribute
        WHERE attribute.attrelid = relation_oid
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped;

        IF actual_columns IS DISTINCT FROM expected_contract.expected_columns THEN
            RAISE EXCEPTION
                '% column contract mismatch: %',
                expected_contract.relation_name,
                actual_columns;
        END IF;

        actual_definition := pg_get_viewdef(relation_oid, true);
        IF regexp_replace(
               actual_definition,
               '[[:space:]();]',
               '',
               'g'
           ) IS DISTINCT FROM regexp_replace(
               expected_contract.expected_definition,
               '[[:space:]();]',
               '',
               'g'
           ) THEN
            RAISE EXCEPTION
                '% definition contract mismatch.',
                expected_contract.relation_name;
        END IF;
    END LOOP;
END
$contract$;

REFRESH MATERIALIZED VIEW entsoe.day_ahead_load_processed;
REFRESH MATERIALIZED VIEW entsoe.day_ahead_prices_15min;

COMMENT ON MATERIALIZED VIEW entsoe.day_ahead_load_processed IS
    'Database-owned A01 total-load forward fill and residual-load calculation in MW; renewable source nulls are not imputed.';
COMMENT ON MATERIALIZED VIEW entsoe.day_ahead_prices_15min IS
    'Exact 15-minute ENTSO-E day-ahead price raster: hourly prices are expanded before delivery day 2025-10-01; native 15-minute prices are preserved from that delivery day.';

COMMIT;
