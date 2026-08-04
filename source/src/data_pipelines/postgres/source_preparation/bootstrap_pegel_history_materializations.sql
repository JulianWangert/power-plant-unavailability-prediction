-- PegelOnline history materializations.
-- Create empty current definitions in dependency order; incompatible objects fail closed.

BEGIN;

SET LOCAL TIME ZONE 'Europe/Berlin';

DO $dependencies$
DECLARE
    dependency record;
    actual_relation_kind "char";
BEGIN
    FOR dependency IN
        SELECT *
        FROM (
            VALUES
                ('pegel_online.water_level_history'),
                ('pegel_online.stations')
        ) AS dependencies(relation_name)
    LOOP
        SELECT relation.relkind
        INTO actual_relation_kind
        FROM pg_class AS relation
        WHERE relation.oid = to_regclass(dependency.relation_name);

        IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
            RAISE EXCEPTION
                '% must be an ordinary table before PegelOnline materializations are bootstrapped, found relkind %.',
                dependency.relation_name,
                actual_relation_kind;
        END IF;
    END LOOP;
END
$dependencies$;

CREATE MATERIALIZED VIEW IF NOT EXISTS
    pegel_online.water_level_history_15min AS
SELECT DISTINCT ON (pegel_nr, "timestamp")
    "timestamp",
    pegel_nr,
    value
FROM pegel_online.water_level_history
WHERE (EXTRACT(minute FROM "timestamp")::integer % 15) = 0
  AND EXTRACT(second FROM "timestamp") = 0::numeric
  AND "timestamp" >
      TIMESTAMPTZ '2016-01-01 00:00:00 Europe/Berlin'
ORDER BY pegel_nr, "timestamp", ctid
WITH NO DATA;

CREATE MATERIALIZED VIEW IF NOT EXISTS
    pegel_online.water_level_history_interpolated_15_min AS
WITH zeitraster AS (
    SELECT
        sub.pegel_nr,
        generate_series(
            sub.min_ts,
            sub.max_ts,
            '00:15:00'::interval
        ) AS ts
    FROM (
        SELECT
            source_new.pegel_nr,
            min(source_new."timestamp") AS min_ts,
            max(source_new."timestamp") AS max_ts
        FROM pegel_online.water_level_history_15min AS source_new
        GROUP BY source_new.pegel_nr
    ) AS sub
),
referenz_werte AS (
    SELECT
        source_new.pegel_nr,
        EXTRACT(dow FROM source_new."timestamp") AS wochentag,
        EXTRACT(hour FROM source_new."timestamp") AS stunde,
        EXTRACT(minute FROM source_new."timestamp") AS minute,
        avg(source_new.value) AS avg_value
    FROM pegel_online.water_level_history_15min AS source_new
    GROUP BY
        source_new.pegel_nr,
        EXTRACT(dow FROM source_new."timestamp"),
        EXTRACT(hour FROM source_new."timestamp"),
        EXTRACT(minute FROM source_new."timestamp")
),
basis_daten AS (
    SELECT
        z.ts,
        z.pegel_nr,
        m.value AS original_value,
        r.avg_value,
        m.value - r.avg_value AS lokaler_offset
    FROM zeitraster AS z
    LEFT JOIN pegel_online.water_level_history_15min AS m
      ON z.ts = m."timestamp"
     AND z.pegel_nr::text = m.pegel_nr::text
    LEFT JOIN referenz_werte AS r
      ON z.pegel_nr::text = r.pegel_nr::text
     AND EXTRACT(dow FROM z.ts) = r.wochentag
     AND EXTRACT(hour FROM z.ts) = r.stunde
     AND EXTRACT(minute FROM z.ts) = r.minute
),
offset_gruppierung AS (
    SELECT
        b.ts,
        b.pegel_nr,
        b.original_value,
        b.avg_value,
        b.lokaler_offset,
        count(b.lokaler_offset) OVER (
            PARTITION BY b.pegel_nr
            ORDER BY b.ts
        ) AS grp
    FROM basis_daten AS b
),
offset_berechnung AS (
    SELECT
        og.ts,
        og.pegel_nr,
        og.original_value,
        og.avg_value,
        first_value(og.lokaler_offset) OVER (
            PARTITION BY og.pegel_nr, og.grp
            ORDER BY og.ts
        ) AS korrigierter_offset
    FROM offset_gruppierung AS og
)
SELECT
    ts AS "timestamp",
    pegel_nr,
    CASE
        WHEN original_value IS NOT NULL THEN original_value
        ELSE round(
            avg_value + COALESCE(korrigierter_offset, 0::numeric),
            2
        )
    END AS value,
    CASE
        WHEN original_value IS NULL THEN 'interpoliert'::text
        ELSE 'original'::text
    END AS status
FROM offset_berechnung
WITH NO DATA;

CREATE MATERIALIZED VIEW IF NOT EXISTS
    pegel_online.water_level_reference_stats_monthly AS
WITH grouped AS MATERIALIZED (
    SELECT
        pegel_nr,
        EXTRACT(month FROM "timestamp") AS monat,
        percentile_cont(
            ARRAY[0.01, 0.10, 0.25, 0.50, 0.75, 0.90, 0.99]
                ::double precision[]
        ) WITHIN GROUP (
            ORDER BY value::double precision
        ) AS quantiles,
        avg(value) AS pegel_avg,
        count(*) AS datenpunkte_count
    FROM pegel_online.water_level_history_interpolated_15_min
    GROUP BY pegel_nr, EXTRACT(month FROM "timestamp")
)
SELECT
    pegel_nr,
    monat,
    quantiles[1] AS quantile_1_percent,
    quantiles[2] AS quantile_10_percent,
    quantiles[3] AS quantile_25_percent,
    quantiles[4] AS quantile_50_percent,
    quantiles[5] AS quantile_75_percent,
    quantiles[6] AS quantile_90_percent,
    quantiles[7] AS quantile_99_percent,
    pegel_avg,
    datenpunkte_count
FROM grouped
WITH NO DATA;

CREATE MATERIALIZED VIEW IF NOT EXISTS
    pegel_online.water_level_reference_stats_overall AS
WITH grouped AS MATERIALIZED (
    SELECT
        pegel_nr,
        percentile_cont(
            ARRAY[0.01, 0.10, 0.25, 0.50, 0.75, 0.90, 0.99]
                ::double precision[]
        ) WITHIN GROUP (
            ORDER BY value::double precision
        ) AS quantiles,
        avg(value) AS pegel_avg,
        count(*) AS datenpunkte_count
    FROM pegel_online.water_level_history_interpolated_15_min
    GROUP BY pegel_nr
)
SELECT
    pegel_nr,
    quantiles[1] AS quantile_1_percent,
    quantiles[2] AS quantile_10_percent,
    quantiles[3] AS quantile_25_percent,
    quantiles[4] AS quantile_50_percent,
    quantiles[5] AS quantile_75_percent,
    quantiles[6] AS quantile_90_percent,
    quantiles[7] AS quantile_99_percent,
    pegel_avg,
    datenpunkte_count
FROM grouped
WITH NO DATA;

CREATE MATERIALIZED VIEW IF NOT EXISTS
    pegel_online.stations_with_sufficient_water_level_history_15min AS
WITH daily_check AS (
    SELECT water_level_history_15min.pegel_nr
    FROM pegel_online.water_level_history_15min
    GROUP BY
        water_level_history_15min.pegel_nr,
        EXTRACT(year FROM water_level_history_15min."timestamp"),
        EXTRACT(month FROM water_level_history_15min."timestamp"),
        EXTRACT(day FROM water_level_history_15min."timestamp")
    HAVING count(*) < 32
)
SELECT
    s.uuid,
    s.number,
    s.shortname,
    s.longname,
    s.km,
    s.agency,
    s.longitude,
    s.latitude,
    s.water_shortname,
    s.water_longname,
    s.valid_from,
    s.valid_to
FROM pegel_online.stations AS s
JOIN (
    SELECT water_level_history.pegel_nr
    FROM pegel_online.water_level_history
    GROUP BY water_level_history.pegel_nr
    HAVING min(water_level_history."timestamp") <
        TIMESTAMPTZ '2016-12-31 00:00:00 Europe/Berlin'
) AS ph_filtered
  ON s.number::text = ph_filtered.pegel_nr::text
WHERE s.latitude IS NOT NULL
  AND s.longitude IS NOT NULL
  AND NOT (
      s.number::text IN (
          SELECT daily_check.pegel_nr::text
          FROM daily_check
      )
  )
WITH NO DATA;

DO $contract$
DECLARE
    expected_contract record;
    relation_oid oid;
    actual_relation_kind "char";
    actual_columns text[];
    actual_definition text;
BEGIN
    FOR expected_contract IN
        SELECT *
        FROM (
            VALUES
                (
                    'pegel_online.water_level_history_15min',
                    ARRAY[
                        'timestamp:timestamp with time zone:YES',
                        'pegel_nr:character varying(50):YES',
                        'value:numeric:YES'
                    ]::text[],
                    $definition$
                    SELECT DISTINCT ON (pegel_nr, "timestamp") "timestamp",
                        pegel_nr,
                        value
                       FROM pegel_online.water_level_history
                      WHERE (EXTRACT(minute FROM "timestamp")::integer % 15) = 0
                        AND EXTRACT(second FROM "timestamp") = 0::numeric
                        AND "timestamp" > '2016-01-01 00:00:00+01'::timestamp with time zone
                      ORDER BY pegel_nr, "timestamp", ctid
                    $definition$
                ),
                (
                    'pegel_online.water_level_history_interpolated_15_min',
                    ARRAY[
                        'timestamp:timestamp with time zone:YES',
                        'pegel_nr:character varying(50):YES',
                        'value:numeric:YES',
                        'status:text:YES'
                    ]::text[],
                    $definition$
                    WITH zeitraster AS (
                             SELECT sub.pegel_nr,
                                generate_series(sub.min_ts, sub.max_ts, '00:15:00'::interval) AS ts
                               FROM ( SELECT source_new.pegel_nr,
                                        min(source_new."timestamp") AS min_ts,
                                        max(source_new."timestamp") AS max_ts
                                       FROM pegel_online.water_level_history_15min source_new
                                      GROUP BY source_new.pegel_nr) sub
                            ), referenz_werte AS (
                             SELECT source_new.pegel_nr,
                                EXTRACT(dow FROM source_new."timestamp") AS wochentag,
                                EXTRACT(hour FROM source_new."timestamp") AS stunde,
                                EXTRACT(minute FROM source_new."timestamp") AS minute,
                                avg(source_new.value) AS avg_value
                               FROM pegel_online.water_level_history_15min source_new
                              GROUP BY source_new.pegel_nr, (EXTRACT(dow FROM source_new."timestamp")), (EXTRACT(hour FROM source_new."timestamp")), (EXTRACT(minute FROM source_new."timestamp"))
                            ), basis_daten AS (
                             SELECT z.ts,
                                z.pegel_nr,
                                m.value AS original_value,
                                r.avg_value,
                                m.value - r.avg_value AS lokaler_offset
                               FROM zeitraster z
                                 LEFT JOIN pegel_online.water_level_history_15min m ON z.ts = m."timestamp" AND z.pegel_nr::text = m.pegel_nr::text
                                 LEFT JOIN referenz_werte r ON z.pegel_nr::text = r.pegel_nr::text AND EXTRACT(dow FROM z.ts) = r.wochentag AND EXTRACT(hour FROM z.ts) = r.stunde AND EXTRACT(minute FROM z.ts) = r.minute
                            ), offset_gruppierung AS (
                             SELECT b.ts,
                                b.pegel_nr,
                                b.original_value,
                                b.avg_value,
                                b.lokaler_offset,
                                count(b.lokaler_offset) OVER (PARTITION BY b.pegel_nr ORDER BY b.ts) AS grp
                               FROM basis_daten b
                            ), offset_berechnung AS (
                             SELECT og.ts,
                                og.pegel_nr,
                                og.original_value,
                                og.avg_value,
                                first_value(og.lokaler_offset) OVER (PARTITION BY og.pegel_nr, og.grp ORDER BY og.ts) AS korrigierter_offset
                               FROM offset_gruppierung og
                            )
                     SELECT ts AS "timestamp",
                        pegel_nr,
                            CASE
                                WHEN original_value IS NOT NULL THEN original_value
                                ELSE round(avg_value + COALESCE(korrigierter_offset, 0::numeric), 2)
                            END AS value,
                            CASE
                                WHEN original_value IS NULL THEN 'interpoliert'::text
                                ELSE 'original'::text
                            END AS status
                       FROM offset_berechnung
                    $definition$
                ),
                (
                    'pegel_online.water_level_reference_stats_monthly',
                    ARRAY[
                        'pegel_nr:character varying(50):YES',
                        'monat:numeric:YES',
                        'quantile_1_percent:double precision:YES',
                        'quantile_10_percent:double precision:YES',
                        'quantile_25_percent:double precision:YES',
                        'quantile_50_percent:double precision:YES',
                        'quantile_75_percent:double precision:YES',
                        'quantile_90_percent:double precision:YES',
                        'quantile_99_percent:double precision:YES',
                        'pegel_avg:numeric:YES',
                        'datenpunkte_count:bigint:YES'
                    ]::text[],
                    $definition$
                    WITH grouped AS MATERIALIZED (
                             SELECT water_level_history_interpolated_15_min.pegel_nr,
                                EXTRACT(month FROM water_level_history_interpolated_15_min."timestamp") AS monat,
                                percentile_cont(ARRAY[0.01::double precision, 0.10::double precision, 0.25::double precision, 0.50::double precision, 0.75::double precision, 0.90::double precision, 0.99::double precision]) WITHIN GROUP (ORDER BY (water_level_history_interpolated_15_min.value::double precision)) AS quantiles,
                                avg(water_level_history_interpolated_15_min.value) AS pegel_avg,
                                count(*) AS datenpunkte_count
                               FROM pegel_online.water_level_history_interpolated_15_min
                              GROUP BY water_level_history_interpolated_15_min.pegel_nr, (EXTRACT(month FROM water_level_history_interpolated_15_min."timestamp"))
                            )
                     SELECT pegel_nr,
                        monat,
                        quantiles[1] AS quantile_1_percent,
                        quantiles[2] AS quantile_10_percent,
                        quantiles[3] AS quantile_25_percent,
                        quantiles[4] AS quantile_50_percent,
                        quantiles[5] AS quantile_75_percent,
                        quantiles[6] AS quantile_90_percent,
                        quantiles[7] AS quantile_99_percent,
                        pegel_avg,
                        datenpunkte_count
                       FROM grouped
                    $definition$
                ),
                (
                    'pegel_online.water_level_reference_stats_overall',
                    ARRAY[
                        'pegel_nr:character varying(50):YES',
                        'quantile_1_percent:double precision:YES',
                        'quantile_10_percent:double precision:YES',
                        'quantile_25_percent:double precision:YES',
                        'quantile_50_percent:double precision:YES',
                        'quantile_75_percent:double precision:YES',
                        'quantile_90_percent:double precision:YES',
                        'quantile_99_percent:double precision:YES',
                        'pegel_avg:numeric:YES',
                        'datenpunkte_count:bigint:YES'
                    ]::text[],
                    $definition$
                    WITH grouped AS MATERIALIZED (
                             SELECT water_level_history_interpolated_15_min.pegel_nr,
                                percentile_cont(ARRAY[0.01::double precision, 0.10::double precision, 0.25::double precision, 0.50::double precision, 0.75::double precision, 0.90::double precision, 0.99::double precision]) WITHIN GROUP (ORDER BY (water_level_history_interpolated_15_min.value::double precision)) AS quantiles,
                                avg(water_level_history_interpolated_15_min.value) AS pegel_avg,
                                count(*) AS datenpunkte_count
                               FROM pegel_online.water_level_history_interpolated_15_min
                              GROUP BY water_level_history_interpolated_15_min.pegel_nr
                            )
                     SELECT pegel_nr,
                        quantiles[1] AS quantile_1_percent,
                        quantiles[2] AS quantile_10_percent,
                        quantiles[3] AS quantile_25_percent,
                        quantiles[4] AS quantile_50_percent,
                        quantiles[5] AS quantile_75_percent,
                        quantiles[6] AS quantile_90_percent,
                        quantiles[7] AS quantile_99_percent,
                        pegel_avg,
                        datenpunkte_count
                       FROM grouped
                    $definition$
                ),
                (
                    'pegel_online.stations_with_sufficient_water_level_history_15min',
                    ARRAY[
                        'uuid:uuid:YES',
                        'number:character varying(50):YES',
                        'shortname:text:YES',
                        'longname:text:YES',
                        'km:numeric:YES',
                        'agency:text:YES',
                        'longitude:numeric:YES',
                        'latitude:numeric:YES',
                        'water_shortname:text:YES',
                        'water_longname:text:YES',
                        'valid_from:timestamp with time zone:YES',
                        'valid_to:timestamp with time zone:YES'
                    ]::text[],
                    $definition$
                    WITH daily_check AS (
                             SELECT water_level_history_15min.pegel_nr
                               FROM pegel_online.water_level_history_15min
                              GROUP BY water_level_history_15min.pegel_nr, (EXTRACT(year FROM water_level_history_15min."timestamp")), (EXTRACT(month FROM water_level_history_15min."timestamp")), (EXTRACT(day FROM water_level_history_15min."timestamp"))
                             HAVING count(*) < 32
                            )
                     SELECT s.uuid,
                        s.number,
                        s.shortname,
                        s.longname,
                        s.km,
                        s.agency,
                        s.longitude,
                        s.latitude,
                        s.water_shortname,
                        s.water_longname,
                        s.valid_from,
                        s.valid_to
                       FROM pegel_online.stations s
                         JOIN ( SELECT water_level_history.pegel_nr
                               FROM pegel_online.water_level_history
                              GROUP BY water_level_history.pegel_nr
                             HAVING min(water_level_history."timestamp") < '2016-12-31 00:00:00+01'::timestamp with time zone) ph_filtered ON s.number::text = ph_filtered.pegel_nr::text
                      WHERE s.latitude IS NOT NULL AND s.longitude IS NOT NULL AND NOT (s.number::text IN ( SELECT daily_check.pegel_nr::text AS pegel_nr
                               FROM daily_check))
                    $definition$
                )
        ) AS contracts(
            relation_name,
            expected_columns,
            expected_definition
        )
    LOOP
        relation_oid := to_regclass(expected_contract.relation_name);

        SELECT relation.relkind
        INTO actual_relation_kind
        FROM pg_class AS relation
        WHERE relation.oid = relation_oid;

        IF actual_relation_kind IS DISTINCT FROM 'm'::"char" THEN
            RAISE EXCEPTION
                '% must be a materialized view, found relkind %.',
                expected_contract.relation_name,
                actual_relation_kind;
        END IF;

        SELECT array_agg(
            format(
                '%s:%s:%s',
                attribute.attname,
                pg_catalog.format_type(
                    attribute.atttypid,
                    attribute.atttypmod
                ),
                CASE WHEN attribute.attnotnull THEN 'NO' ELSE 'YES' END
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

        actual_definition := regexp_replace(
            lower(pg_get_viewdef(relation_oid, true)),
            '[[:space:]();]',
            '',
            'g'
        );

        IF actual_definition IS DISTINCT FROM regexp_replace(
            lower(expected_contract.expected_definition),
            '[[:space:]();]',
            '',
            'g'
        ) THEN
            RAISE EXCEPTION
                '% materialized-view definition mismatch.',
                expected_contract.relation_name;
        END IF;
    END LOOP;
END
$contract$;

CREATE UNIQUE INDEX IF NOT EXISTS
    water_level_reference_stats_monthly_pegel_month_uidx
    ON pegel_online.water_level_reference_stats_monthly (pegel_nr, monat);
CREATE UNIQUE INDEX IF NOT EXISTS
    water_level_reference_stats_overall_pegel_uidx
    ON pegel_online.water_level_reference_stats_overall (pegel_nr);

DO $index_contract$
DECLARE
    expected_index record;
    index_oid oid;
    actual_index_columns text[];
    actual_table_oid oid;
    actual_access_method name;
    actual_is_unique boolean;
    actual_is_valid boolean;
    actual_is_ready boolean;
    actual_has_predicate boolean;
    actual_has_expression boolean;
BEGIN
    FOR expected_index IN
        SELECT *
        FROM (
            VALUES
                (
                    'water_level_reference_stats_monthly_pegel_month_uidx',
                    'pegel_online.water_level_reference_stats_monthly',
                    ARRAY['pegel_nr', 'monat']::text[]
                ),
                (
                    'water_level_reference_stats_overall_pegel_uidx',
                    'pegel_online.water_level_reference_stats_overall',
                    ARRAY['pegel_nr']::text[]
                )
        ) AS indexes(index_name, relation_name, expected_columns)
    LOOP
        index_oid := to_regclass(
            'pegel_online.' || expected_index.index_name
        );

        SELECT
            ARRAY(
                SELECT attribute.attname
                FROM unnest(index_definition.indkey::smallint[])
                    WITH ORDINALITY AS key_column(attnum, ordinality)
                JOIN pg_attribute AS attribute
                  ON attribute.attrelid = index_definition.indrelid
                 AND attribute.attnum = key_column.attnum
                ORDER BY key_column.ordinality
            ),
            index_definition.indrelid,
            access_method.amname,
            index_definition.indisunique,
            index_definition.indisvalid,
            index_definition.indisready,
            index_definition.indpred IS NOT NULL,
            index_definition.indexprs IS NOT NULL
        INTO
            actual_index_columns,
            actual_table_oid,
            actual_access_method,
            actual_is_unique,
            actual_is_valid,
            actual_is_ready,
            actual_has_predicate,
            actual_has_expression
        FROM pg_index AS index_definition
        JOIN pg_class AS index_relation
          ON index_relation.oid = index_definition.indexrelid
        JOIN pg_am AS access_method
          ON access_method.oid = index_relation.relam
        WHERE index_definition.indexrelid = index_oid;

        IF actual_index_columns IS DISTINCT FROM expected_index.expected_columns
           OR actual_table_oid IS DISTINCT FROM
                to_regclass(expected_index.relation_name)::oid
           OR actual_access_method IS DISTINCT FROM 'btree'::name
           OR actual_is_unique IS DISTINCT FROM true
           OR actual_is_valid IS DISTINCT FROM true
           OR actual_is_ready IS DISTINCT FROM true
           OR actual_has_predicate IS DISTINCT FROM false
           OR actual_has_expression IS DISTINCT FROM false THEN
            RAISE EXCEPTION
                'pegel_online.% index contract mismatch.',
                expected_index.index_name;
        END IF;
    END LOOP;
END
$index_contract$;

COMMENT ON MATERIALIZED VIEW
    pegel_online.water_level_history_15min IS
    'Distinct PegelOnline water-level measurements on the current 15-minute study raster.';
COMMENT ON MATERIALIZED VIEW
    pegel_online.water_level_history_interpolated_15_min IS
    'Complete 15-minute station rasters with original or time-pattern-interpolated water levels.';
COMMENT ON MATERIALIZED VIEW
    pegel_online.water_level_reference_stats_monthly IS
    'Monthly PegelOnline station quantiles, mean, and observation count.';
COMMENT ON MATERIALIZED VIEW
    pegel_online.water_level_reference_stats_overall IS
    'Station-wide PegelOnline quantiles, mean, and observation count.';
COMMENT ON MATERIALIZED VIEW
    pegel_online.stations_with_sufficient_water_level_history_15min IS
    'PegelOnline stations with coordinates, early-enough history, and sufficiently dense daily coverage.';

COMMIT;
