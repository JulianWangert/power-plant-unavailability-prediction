-- Fast routine preflight for model-view rebuilds, with an opt-in exhaustive audit.

BEGIN;

SET LOCAL TIME ZONE 'Europe/Berlin';

DO $validation$
DECLARE
    required_relation text;
    relation_oid regclass;
    has_rows boolean;
    has_invalid_forecast_weather boolean;
    actual_count bigint;
    invalid_count bigint;
    resource_count bigint;
    source_count bigint;
    allow_empty_relations text[] := ARRAY[
        'open_meteo.historical_rows_without_forecast',
        'open_meteo.historical_weather_forecast_synth'
    ];
    required_relations text[] := ARRAY[
        'entsoe.actual_generation',
        'entsoe.day_ahead_load_forecast_dedicated_renewables',
        'entsoe.day_ahead_load_processed',
        'entsoe.day_ahead_prices',
        'entsoe.day_ahead_prices_15min',
        'entsoe.unavailability_metadata',
        'entsoe.unavailability_periods',
        'entsoe.week_ahead_load_forecast',
        'geo.mastr_name_matches',
        'geo.resource_locations',
        'market.rebap_imbalance_prices',
        'open_meteo.historical_weather',
        'open_meteo.historical_weather_forecast',
        'open_meteo.forecast_error',
        'open_meteo.forecast_error_features',
        'open_meteo.historical_rows_without_forecast',
        'open_meteo.historical_weather_forecast_synth',
        'pegel_online.water_level_history',
        'pegel_online.water_level_history_15min',
        'pegel_online.water_level_history_interpolated_15_min',
        'pegel_online.water_level_reference_stats_monthly',
        'pegel_online.water_level_reference_stats_overall',
        'pegel_online.stations_with_sufficient_water_level_history_15min',
        'ref.german_holidays',
        'geo.power_plant_gauge_station_matches',
        'geo.evaluable_power_plant_gauge_station_matches',
        'smard.power_plant_generation',
        'smard.power_plant_blocks',
        'smard.power_plant_name_matches',
        'smard.power_plant_name_match_reviews',
        'smard.accepted_power_plant_name_matches'
    ];
BEGIN
    FOREACH required_relation IN ARRAY required_relations LOOP
        relation_oid := to_regclass(required_relation);
        IF relation_oid IS NULL THEN
            RAISE EXCEPTION 'Required repaired relation % does not exist.', required_relation;
        END IF;

        EXECUTE format('SELECT EXISTS (SELECT 1 FROM %s)', relation_oid)
        INTO has_rows;
        IF NOT has_rows AND NOT (required_relation = ANY(allow_empty_relations)) THEN
            RAISE EXCEPTION 'Required repaired relation % is empty.', required_relation;
        END IF;
    END LOOP;

    -- reBAP is a realized quarter-hour source.  Its timestamp axis is absolute
    -- UTC time even though the source CSV labels wall-clock rows as CET/CEST.
    -- A complete axis therefore retains both autumn fallback hours.  Native
    -- NRV N.A. values remain NULL; reBAP itself and every present value must be
    -- finite.
    WITH expected(ordinal_position, column_name, data_type) AS (
        VALUES
            (1, 'timestamp', 'timestamp with time zone'),
            (2, 'rebap_preis', 'double precision'),
            (3, 'nrv_saldo_mw', 'double precision')
    ),
    actual AS (
        SELECT
            attribute.attnum::integer AS ordinal_position,
            attribute.attname::text AS column_name,
            format_type(attribute.atttypid, attribute.atttypmod) AS data_type
        FROM pg_attribute attribute
        WHERE attribute.attrelid = 'market.rebap_imbalance_prices'::regclass
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    ),
    differences AS (
        (SELECT * FROM expected EXCEPT SELECT * FROM actual)
        UNION ALL
        (SELECT * FROM actual EXCEPT SELECT * FROM expected)
    )
    SELECT count(*)
    INTO invalid_count
    FROM differences;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'market.rebap_imbalance_prices violates its exact three-column type/order contract (% differences).',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO actual_count
    FROM (
        SELECT array_agg(
                   attribute.attname::text
                   ORDER BY key_column.ordinality
               ) AS column_names
        FROM pg_index index_definition
        CROSS JOIN LATERAL unnest(index_definition.indkey::smallint[])
            WITH ORDINALITY AS key_column(attnum, ordinality)
        JOIN pg_attribute attribute
          ON attribute.attrelid = index_definition.indrelid
         AND attribute.attnum = key_column.attnum
        WHERE index_definition.indrelid =
                  'market.rebap_imbalance_prices'::regclass
          AND index_definition.indisprimary
        GROUP BY index_definition.indexrelid
    ) primary_keys
    WHERE primary_keys.column_names = ARRAY['timestamp']::text[];
    IF actual_count <> 1 THEN
        RAISE EXCEPTION
            'market.rebap_imbalance_prices must preserve primary key (timestamp).';
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM market.rebap_imbalance_prices
    WHERE "timestamp" IS NULL
       OR "timestamp" IS DISTINCT FROM date_bin(
            INTERVAL '15 minutes',
            "timestamp",
            TIMESTAMPTZ '1970-01-01 00:00:00+00'
       )
       OR rebap_preis IS NULL
       OR rebap_preis::text IN ('NaN', 'Infinity', '-Infinity')
       OR (
            nrv_saldo_mw IS NOT NULL
            AND nrv_saldo_mw::text IN ('NaN', 'Infinity', '-Infinity')
       );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'market.rebap_imbalance_prices contains % invalid timestamp/reBAP/finite-value rows; native NRV NULLs alone are allowed.',
            invalid_count;
    END IF;

    SELECT
        count(*) FILTER (
            WHERE "timestamp" >= TIMESTAMPTZ '2015-01-01 00:00:00+01'
              AND "timestamp" < TIMESTAMPTZ '2026-01-01 00:00:00+01'
        ),
        count(DISTINCT "timestamp") FILTER (
            WHERE "timestamp" >= TIMESTAMPTZ '2015-01-01 00:00:00+01'
              AND "timestamp" < TIMESTAMPTZ '2026-01-01 00:00:00+01'
        )
    INTO actual_count, resource_count
    FROM market.rebap_imbalance_prices;
    SELECT (
        extract(epoch FROM (
            TIMESTAMPTZ '2026-01-01 00:00:00+01'
            - TIMESTAMPTZ '2015-01-01 00:00:00+01'
        )) / 900
    )::bigint
    INTO source_count;
    IF actual_count <> source_count OR resource_count <> source_count THEN
        RAISE EXCEPTION
            'market.rebap_imbalance_prices must have one unique absolute quarter-hour per model-source instant: expected %, found % rows / % timestamps.',
            source_count,
            actual_count,
            resource_count;
    END IF;

    -- Holidays are a sparse event calendar, not a daily grid.  Require the
    -- exact importer contract, one row per model join key, and complete state
    -- coverage per study year without fixing the naturally varying row count.
    WITH expected(ordinal_position, column_name, data_type) AS (
        VALUES
            (1, 'holiday_date', 'date'),
            (2, 'holiday_name', 'text'),
            (3, 'holiday_type', 'text'),
            (4, 'scope', 'text'),
            (5, 'state_code', 'character varying(2)'),
            (6, 'bundesland', 'text')
    ),
    actual AS (
        SELECT
            attribute.attnum::integer AS ordinal_position,
            attribute.attname::text AS column_name,
            format_type(attribute.atttypid, attribute.atttypmod) AS data_type
        FROM pg_attribute attribute
        WHERE attribute.attrelid = 'ref.german_holidays'::regclass
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    ),
    differences AS (
        (SELECT * FROM expected EXCEPT SELECT * FROM actual)
        UNION ALL
        (SELECT * FROM actual EXCEPT SELECT * FROM expected)
    )
    SELECT count(*)
    INTO invalid_count
    FROM differences;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'ref.german_holidays violates its exact six-column type/order contract (% differences).',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM ref.german_holidays
    WHERE holiday_date IS NULL
       OR holiday_name IS NULL
       OR btrim(holiday_name) = ''
       OR holiday_type IS NULL
       OR btrim(holiday_type) = ''
       OR holiday_type NOT IN ('fixed', 'movable')
       OR scope IS NULL
       OR btrim(scope) = ''
       OR scope NOT IN ('national', 'state')
       OR state_code IS NULL
       OR state_code NOT IN (
            'BB', 'BE', 'BW', 'BY', 'HB', 'HE', 'HH', 'MV',
            'NI', 'NW', 'RP', 'SH', 'SL', 'SN', 'ST', 'TH'
       )
       OR bundesland IS NULL
       OR btrim(bundesland) = '';
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'ref.german_holidays contains % rows violating its nonblank/state/scope/type contract.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT holiday_date, bundesland
        FROM ref.german_holidays
        GROUP BY holiday_date, bundesland
        HAVING count(*) > 1
    ) duplicate_join_keys;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'ref.german_holidays duplicates % (holiday_date, bundesland) model join keys.',
            invalid_count;
    END IF;

    WITH expected_years AS (
        SELECT generate_series(2016, 2025) AS holiday_year
    ),
    coverage AS (
        SELECT
            extract(year FROM holiday_date)::integer AS holiday_year,
            count(DISTINCT state_code) AS state_count,
            count(DISTINCT bundesland) AS bundesland_count
        FROM ref.german_holidays
        WHERE holiday_date >= DATE '2016-01-01'
          AND holiday_date < DATE '2026-01-01'
        GROUP BY extract(year FROM holiday_date)::integer
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected_years
    LEFT JOIN coverage USING (holiday_year)
    WHERE COALESCE(coverage.state_count, 0) <> 16
       OR COALESCE(coverage.bundesland_count, 0) <> 16;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'ref.german_holidays lacks complete 16-state coverage in % model years from 2016 through 2025.',
            invalid_count;
    END IF;

    -- Outage tables retain optional source fields and may contain period rows
    -- for revisions no longer present in the active metadata snapshot.  Those
    -- extraneous rows are ignored by the exact-key joins.  Validate the full
    -- consumed column types and primary keys, then fail only on the
    -- latest-revision unplanned signal that can enter the evaluable cohort.
    WITH expected(relation_name, column_name, data_type) AS (
        VALUES
            ('entsoe.unavailability_metadata', 'm_rid', 'character varying(50)'),
            ('entsoe.unavailability_metadata', 'revision_number', 'integer'),
            ('entsoe.unavailability_metadata', 'doc_type', 'text'),
            ('entsoe.unavailability_metadata', 'created_at', 'timestamp with time zone'),
            ('entsoe.unavailability_metadata', 'doc_status', 'text'),
            ('entsoe.unavailability_metadata', 'ts_start', 'timestamp with time zone'),
            ('entsoe.unavailability_metadata', 'ts_end', 'timestamp with time zone'),
            ('entsoe.unavailability_metadata', 'business_type', 'text'),
            ('entsoe.unavailability_metadata', 'MapCode', 'text'),
            ('entsoe.unavailability_metadata', 'MapTypeCode', 'text'),
            ('entsoe.unavailability_metadata', 'EIC', 'text'),
            ('entsoe.unavailability_metadata', 'resource_eic', 'text'),
            ('entsoe.unavailability_metadata', 'resource_name', 'text'),
            ('entsoe.unavailability_metadata', 'resource_location', 'text'),
            ('entsoe.unavailability_metadata', 'psr_type', 'text'),
            ('entsoe.unavailability_metadata', 'gen_unit_eic', 'text'),
            ('entsoe.unavailability_metadata', 'gen_unit_name', 'text'),
            ('entsoe.unavailability_metadata', 'nominal_power_mw', 'numeric'),
            ('entsoe.unavailability_periods', 'm_rid', 'character varying(50)'),
            ('entsoe.unavailability_periods', 'revision_number', 'integer'),
            ('entsoe.unavailability_periods', 'period_start', 'timestamp with time zone'),
            ('entsoe.unavailability_periods', 'period_end', 'timestamp with time zone'),
            ('entsoe.unavailability_periods', 'available_mw', 'numeric')
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    WHERE NOT EXISTS (
        SELECT 1
        FROM pg_attribute attribute
        WHERE attribute.attrelid = expected.relation_name::regclass
          AND attribute.attname = expected.column_name
          AND format_type(attribute.atttypid, attribute.atttypmod) =
                  expected.data_type
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'ENTSO-E outage sources have % missing or mistyped consumed columns.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO actual_count
    FROM (
        SELECT array_agg(
                   attribute.attname::text
                   ORDER BY key_column.ordinality
               ) AS column_names
        FROM pg_index index_definition
        CROSS JOIN LATERAL unnest(index_definition.indkey::smallint[])
            WITH ORDINALITY AS key_column(attnum, ordinality)
        JOIN pg_attribute attribute
          ON attribute.attrelid = index_definition.indrelid
         AND attribute.attnum = key_column.attnum
        WHERE index_definition.indrelid =
                  'entsoe.unavailability_metadata'::regclass
          AND index_definition.indisprimary
        GROUP BY index_definition.indexrelid
    ) primary_keys
    WHERE primary_keys.column_names =
              ARRAY['m_rid', 'revision_number']::text[];
    IF actual_count <> 1 THEN
        RAISE EXCEPTION
            'entsoe.unavailability_metadata must preserve primary key (m_rid, revision_number).';
    END IF;

    SELECT count(*)
    INTO actual_count
    FROM (
        SELECT array_agg(
                   attribute.attname::text
                   ORDER BY key_column.ordinality
               ) AS column_names
        FROM pg_index index_definition
        CROSS JOIN LATERAL unnest(index_definition.indkey::smallint[])
            WITH ORDINALITY AS key_column(attnum, ordinality)
        JOIN pg_attribute attribute
          ON attribute.attrelid = index_definition.indrelid
         AND attribute.attnum = key_column.attnum
        WHERE index_definition.indrelid =
                  'entsoe.unavailability_periods'::regclass
          AND index_definition.indisprimary
        GROUP BY index_definition.indexrelid
    ) primary_keys
    WHERE primary_keys.column_names = ARRAY[
        'm_rid',
        'revision_number',
        'period_start',
        'period_end'
    ]::text[];
    IF actual_count <> 1 THEN
        RAISE EXCEPTION
            'entsoe.unavailability_periods must preserve primary key (m_rid, revision_number, period_start, period_end).';
    END IF;

    WITH latest_unplanned AS MATERIALIZED (
        SELECT
            metadata.m_rid,
            metadata.revision_number,
            metadata.resource_eic
        FROM entsoe.unavailability_metadata metadata
        WHERE metadata.business_type = 'Unplanned outage'
          AND NULLIF(btrim(metadata.resource_eic), '') IS NOT NULL
          AND NOT EXISTS (
              SELECT 1
              FROM entsoe.unavailability_metadata newer
              WHERE newer.m_rid = metadata.m_rid
                AND newer.revision_number > metadata.revision_number
          )
    )
    SELECT EXISTS (
        SELECT 1
        FROM latest_unplanned metadata
        JOIN entsoe.unavailability_periods period
          ON period.m_rid = metadata.m_rid
         AND period.revision_number = metadata.revision_number
        JOIN geo.evaluable_power_plant_gauge_station_matches evaluable
          ON evaluable.resource_eic = metadata.resource_eic
        WHERE period.period_end > period.period_start
          AND period.period_start >= TIMESTAMPTZ '2016-01-01 00:00:00+01'
          AND period.period_start < TIMESTAMPTZ '2026-01-01 00:00:00+01'
    )
    INTO has_rows;
    IF NOT has_rows THEN
        RAISE EXCEPTION
            'ENTSO-E outage sources contain no valid latest-revision unplanned study-period start for an evaluable resource.';
    END IF;

    WITH latest_unplanned AS MATERIALIZED (
        SELECT
            metadata.m_rid,
            metadata.revision_number,
            metadata.resource_eic
        FROM entsoe.unavailability_metadata metadata
        WHERE metadata.business_type = 'Unplanned outage'
          AND NOT EXISTS (
              SELECT 1
              FROM entsoe.unavailability_metadata newer
              WHERE newer.m_rid = metadata.m_rid
                AND newer.revision_number > metadata.revision_number
          )
    )
    SELECT count(*)
    INTO invalid_count
    FROM latest_unplanned metadata
    JOIN entsoe.unavailability_periods period
      ON period.m_rid = metadata.m_rid
     AND period.revision_number = metadata.revision_number
    JOIN geo.evaluable_power_plant_gauge_station_matches evaluable
      ON evaluable.resource_eic = metadata.resource_eic
    WHERE period.period_start >= TIMESTAMPTZ '2015-01-01 00:00:00+01'
      AND period.period_start < TIMESTAMPTZ '2026-01-01 00:00:00+01'
      AND period.period_end <= period.period_start;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'ENTSO-E outage sources contain % invalid latest-revision unplanned intervals relevant to evaluable warm-up/study resources.',
            invalid_count;
    END IF;

    WITH required_columns(ordinal_position, column_name, data_type) AS (
        VALUES
            (1, 'Timestamp', 'timestamp with time zone'),
            (2, 'Kraftwerk', 'text'),
            (3, 'Block', 'text'),
            (4, 'Leistung_MW', 'double precision')
    ), actual_columns AS (
        SELECT
            attribute.attnum::integer AS ordinal_position,
            attribute.attname::text AS column_name,
            format_type(attribute.atttypid, attribute.atttypmod) AS data_type
        FROM pg_attribute attribute
        WHERE attribute.attrelid = 'smard.power_plant_generation'::regclass
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    )
    SELECT count(*)
    INTO invalid_count
    FROM required_columns expected
    FULL JOIN actual_columns actual USING (ordinal_position)
    WHERE actual.column_name IS DISTINCT FROM expected.column_name
       OR actual.data_type IS DISTINCT FROM expected.data_type;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'smard.power_plant_generation has % deviations from its exact four-column type/order contract.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO actual_count
    FROM (
        SELECT array_agg(
                   attribute.attname::text
                   ORDER BY key_column.ordinality
               ) AS column_names
        FROM pg_index index_definition
        CROSS JOIN LATERAL unnest(index_definition.indkey::smallint[])
            WITH ORDINALITY AS key_column(attnum, ordinality)
        JOIN pg_attribute attribute
          ON attribute.attrelid = index_definition.indrelid
         AND attribute.attnum = key_column.attnum
        WHERE index_definition.indrelid =
                  'smard.power_plant_generation'::regclass
          AND index_definition.indisprimary
        GROUP BY index_definition.indexrelid
    ) primary_keys
    WHERE primary_keys.column_names =
              ARRAY['Timestamp', 'Kraftwerk', 'Block']::text[];
    IF actual_count <> 1 THEN
        RAISE EXCEPTION
            'smard.power_plant_generation must preserve primary key (Timestamp, Kraftwerk, Block).';
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM smard.power_plant_generation
    WHERE "Timestamp" IS NULL
       OR "Timestamp" IS DISTINCT FROM date_bin(
            INTERVAL '15 minutes',
            "Timestamp",
            TIMESTAMPTZ '1970-01-01 00:00:00+00'
       )
       OR "Kraftwerk" IS NULL
       OR "Block" IS NULL
       OR "Leistung_MW" IS NULL
       OR "Leistung_MW"::text IN ('NaN', 'Infinity', '-Infinity');
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD contains % rows violating its absolute quarter-hour/non-null/finite source contract.',
            invalid_count;
    END IF;

    WITH required_columns(
        ordinal_position,
        column_name,
        data_type,
        is_generated
    ) AS (
        VALUES
            (1, 'geo_resource_eic', 'text', false),
            (2, 'geo_resource_name', 'text', false),
            (3, 'geo_resource_name_norm', 'text', false),
            (4, 'proposed_smard_kraftwerk_raw', 'text', false),
            (5, 'proposed_smard_kraftwerk_display', 'text', false),
            (6, 'proposed_smard_kraftwerk_norm', 'text', false),
            (7, 'match_score', 'double precision', false),
            (8, 'runner_up_score', 'double precision', false),
            (9, 'candidate_count', 'integer', false),
            (10, 'score_margin', 'double precision', true),
            (11, 'name_is_ambiguous', 'boolean', true),
            (12, 'accepted_by_policy', 'boolean', true),
            (13, 'requires_manual_review', 'boolean', true)
    ), actual_columns AS (
        SELECT
            attribute.attnum::integer AS ordinal_position,
            attribute.attname::text AS column_name,
            format_type(attribute.atttypid, attribute.atttypmod) AS data_type,
            attribute.attgenerated = 's' AS is_generated
        FROM pg_attribute attribute
        WHERE attribute.attrelid = 'smard.power_plant_name_matches'::regclass
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    )
    SELECT count(*)
    INTO invalid_count
    FROM required_columns expected
    FULL JOIN actual_columns actual USING (ordinal_position)
    WHERE actual.column_name IS DISTINCT FROM expected.column_name
       OR actual.data_type IS DISTINCT FROM expected.data_type
       OR actual.is_generated IS DISTINCT FROM expected.is_generated;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD match evidence table has % deviations from its exact 13-column/generated contract.',
            invalid_count;
    END IF;

    WITH required_columns(
        ordinal_position,
        column_name,
        data_type
    ) AS (
        VALUES
            (1, 'geo_resource_eic', 'text'),
            (2, 'reviewed_proposed_smard_kraftwerk_raw', 'text'),
            (3, 'accepted_smard_kraftwerk_raw', 'text'),
            (4, 'is_accepted', 'boolean'),
            (5, 'reviewed_by', 'text'),
            (6, 'reviewed_at', 'timestamp with time zone'),
            (7, 'review_note', 'text')
    ), actual_columns AS (
        SELECT
            attribute.attnum::integer AS ordinal_position,
            attribute.attname::text AS column_name,
            format_type(attribute.atttypid, attribute.atttypmod) AS data_type
        FROM pg_attribute attribute
        WHERE attribute.attrelid = 'smard.power_plant_name_match_reviews'::regclass
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    )
    SELECT count(*)
    INTO invalid_count
    FROM required_columns expected
    FULL JOIN actual_columns actual USING (ordinal_position)
    WHERE actual.column_name IS DISTINCT FROM expected.column_name
       OR actual.data_type IS DISTINCT FROM expected.data_type;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD manual-review table has % deviations from its exact contract.',
            invalid_count;
    END IF;

    WITH required_columns(column_name, data_type) AS (
        VALUES
            ('geo_resource_eic', 'text'),
            ('smard_kraftwerk_raw', 'text'),
            ('match_score', 'double precision'),
            ('reviewed_proposed_smard_kraftwerk_raw', 'text'),
            ('accepted_smard_kraftwerk_raw', 'text'),
            ('is_accepted', 'boolean'),
            ('reviewed_at', 'timestamp with time zone')
    ), actual_columns AS (
        SELECT
            attribute.attname::text AS column_name,
            format_type(attribute.atttypid, attribute.atttypmod) AS data_type
        FROM pg_attribute attribute
        WHERE attribute.attrelid = 'smard.accepted_power_plant_name_matches'::regclass
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    )
    SELECT count(*)
    INTO invalid_count
    FROM required_columns expected
    LEFT JOIN actual_columns actual USING (column_name)
    WHERE actual.column_name IS NULL
       OR actual.data_type IS DISTINCT FROM expected.data_type;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD accepted-match view is missing % required evidence/review bridge columns or types.',
            invalid_count;
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint constraint_row
        WHERE constraint_row.conrelid = 'smard.power_plant_name_matches'::regclass
          AND constraint_row.contype = 'p'
          AND (
                SELECT array_agg(attribute.attname::text ORDER BY key_column.ordinality)
                FROM unnest(constraint_row.conkey) WITH ORDINALITY key_column(attnum, ordinality)
                JOIN pg_attribute attribute
                  ON attribute.attrelid = constraint_row.conrelid
                 AND attribute.attnum = key_column.attnum
          ) = ARRAY['geo_resource_eic']::text[]
    ) THEN
        RAISE EXCEPTION
            'SMARD match table must preserve primary key (geo_resource_eic).';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint constraint_row
        WHERE constraint_row.conrelid = 'smard.power_plant_name_match_reviews'::regclass
          AND constraint_row.contype = 'p'
          AND (
                SELECT array_agg(attribute.attname::text ORDER BY key_column.ordinality)
                FROM unnest(constraint_row.conkey) WITH ORDINALITY key_column(attnum, ordinality)
                JOIN pg_attribute attribute
                  ON attribute.attrelid = constraint_row.conrelid
                 AND attribute.attnum = key_column.attnum
          ) = ARRAY['geo_resource_eic']::text[]
    ) THEN
        RAISE EXCEPTION
            'SMARD manual-review table must preserve primary key (geo_resource_eic).';
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM smard.power_plant_name_matches evidence
    WHERE evidence.score_margin IS DISTINCT FROM CASE
            WHEN evidence.runner_up_score IS NULL THEN NULL::double precision
            ELSE evidence.match_score - evidence.runner_up_score
          END
       OR evidence.name_is_ambiguous IS DISTINCT FROM (
            evidence.candidate_count <> 1
            OR (
                evidence.runner_up_score IS NOT NULL
                AND evidence.match_score - evidence.runner_up_score
                    < 5.0::double precision
            )
          )
       OR evidence.accepted_by_policy IS DISTINCT FROM (
            evidence.proposed_smard_kraftwerk_raw IS NOT NULL
            AND evidence.candidate_count = 1
            AND evidence.match_score >= 90.0::double precision
            AND (
                evidence.runner_up_score IS NULL
                OR evidence.match_score - evidence.runner_up_score
                    >= 5.0::double precision
            )
          )
       OR evidence.requires_manual_review IS DISTINCT FROM true;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD match evidence contains % rows violating generated diagnostics.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM smard.power_plant_name_match_reviews reviews
    LEFT JOIN smard.power_plant_name_matches evidence
      ON evidence.geo_resource_eic = reviews.geo_resource_eic
    WHERE evidence.geo_resource_eic IS NULL
       OR evidence.proposed_smard_kraftwerk_raw
            IS DISTINCT FROM reviews.reviewed_proposed_smard_kraftwerk_raw
       OR reviews.is_accepted
            IS DISTINCT FROM (reviews.accepted_smard_kraftwerk_raw IS NOT NULL)
       OR reviews.reviewed_by IS NULL
       OR btrim(reviews.reviewed_by) = ''
       OR reviews.review_note IS NULL
       OR btrim(reviews.review_note) = ''
       OR reviews.reviewed_at IS NULL
       OR (
            reviews.accepted_smard_kraftwerk_raw IS NOT NULL
            AND NOT EXISTS (
                SELECT 1
                FROM smard.power_plant_blocks blocks
                WHERE blocks."Kraftwerk" = reviews.accepted_smard_kraftwerk_raw
            )
       );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD manual reviews contain % stale, malformed, or unknown-source decisions.',
            invalid_count;
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM smard.accepted_power_plant_name_matches
    ) THEN
        RAISE EXCEPTION
            'SMARD accepted-match view is empty; the SMARD model cohort cannot be built.';
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM smard.accepted_power_plant_name_matches accepted
    WHERE accepted.geo_resource_eic IS NULL
       OR accepted.smard_kraftwerk_raw IS NULL
       OR accepted.match_score IS NULL
       OR accepted.is_accepted IS DISTINCT FROM true
       OR accepted.accepted_smard_kraftwerk_raw
            IS DISTINCT FROM accepted.smard_kraftwerk_raw
       OR NOT EXISTS (
            SELECT 1
            FROM geo.evaluable_power_plant_gauge_station_matches geo
            WHERE geo.resource_eic = accepted.geo_resource_eic
       )
       OR NOT EXISTS (
            SELECT 1
            FROM smard.power_plant_blocks blocks
            WHERE blocks."Kraftwerk" = accepted.smard_kraftwerk_raw
       );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD accepted-match view contains % rows invalid for the generation bridge.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM smard.accepted_power_plant_name_matches accepted
    WHERE NOT EXISTS (
        SELECT 1
        FROM smard.power_plant_name_match_reviews reviews
        JOIN smard.power_plant_name_matches evidence
          ON evidence.geo_resource_eic = reviews.geo_resource_eic
         AND evidence.proposed_smard_kraftwerk_raw
                = reviews.reviewed_proposed_smard_kraftwerk_raw
        WHERE reviews.geo_resource_eic = accepted.geo_resource_eic
          AND reviews.is_accepted
          AND reviews.accepted_smard_kraftwerk_raw
                = accepted.smard_kraftwerk_raw
    );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD accepted-match view contains % rows without an exact current manual confirmation.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM smard.power_plant_name_match_reviews reviews
    JOIN smard.power_plant_name_matches evidence
      ON evidence.geo_resource_eic = reviews.geo_resource_eic
     AND evidence.proposed_smard_kraftwerk_raw
            = reviews.reviewed_proposed_smard_kraftwerk_raw
    WHERE reviews.is_accepted
      AND NOT EXISTS (
            SELECT 1
            FROM smard.accepted_power_plant_name_matches accepted
            WHERE accepted.geo_resource_eic = reviews.geo_resource_eic
              AND accepted.smard_kraftwerk_raw
                    = reviews.accepted_smard_kraftwerk_raw
      );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'SMARD accepted-match view omits % current manually accepted decisions.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT geo_resource_eic
        FROM smard.accepted_power_plant_name_matches
        GROUP BY geo_resource_eic
        HAVING count(*) <> 1
    ) duplicate_acceptance;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'SMARD accepted-match view duplicates % geo resources.', invalid_count;
    END IF;

    SELECT count(*)
    INTO source_count
    FROM open_meteo.historical_rows_without_forecast;

    SELECT count(*),
           count(*) FILTER (
               WHERE date IS NULL
                  OR date IS DISTINCT FROM ("timestamp" AT TIME ZONE 'Europe/Berlin')::date
           )
    INTO actual_count, invalid_count
    FROM open_meteo.historical_weather_forecast_synth;

    IF actual_count <> source_count THEN
        RAISE EXCEPTION
            'Synthetic weather row count does not match its inference source: expected %, found %.',
            source_count,
            actual_count;
    END IF;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Synthetic weather violates Berlin-local date semantics for % rows.',
            invalid_count;
    END IF;

    WITH expected AS (
        SELECT DISTINCT resource_eic
        FROM geo.resource_locations
        WHERE resource_eic IS NOT NULL
          AND location_is_resolved
          AND lat IS NOT NULL
          AND lon IS NOT NULL
    ),
    actual AS (
        SELECT DISTINCT resource_eic
        FROM open_meteo.historical_weather_forecast_synth
    ),
    differences AS (
        (SELECT resource_eic FROM expected
         EXCEPT SELECT resource_eic FROM actual)
        UNION ALL
        (SELECT resource_eic FROM actual
         EXCEPT SELECT resource_eic FROM expected)
    )
    SELECT count(*)
    INTO invalid_count
    FROM differences;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Synthetic weather resource coverage differs from current geo resources by % EICs.',
            invalid_count;
    END IF;

    -- Match analytics.timeseries source priority for the theoretical
    -- historical forecast ladder.  Historical forecasts outrank synthetic
    -- backfills at the same key; current-run forecasts are checked separately.
    WITH study_forecast_lead_sources AS NOT MATERIALIZED (
        SELECT
            historical.resource_eic,
            historical."timestamp",
            historical.hourly_temperature_2m,
            historical.hourly_et0_fao_evapotranspiration,
            historical.hourly_rain,
            historical.hourly_snowfall,
            historical.hourly_snow_depth,
            historical.hourly_dew_point_2m,
            historical.hourly_relative_humidity_2m,
            historical.hourly_cloud_cover,
            historical.hourly_wind_speed_10m,
            historical.hourly_soil_temperature_0_to_7cm,
            historical.hourly_soil_moisture_0_to_7cm,
            historical.hourly_soil_moisture_7_to_28cm,
            historical.hourly_soil_temperature_7_to_28cm,
            historical.hourly_soil_moisture_28_to_100cm,
            historical.hourly_soil_moisture_100_to_255cm,
            historical.hourly_soil_temperature_28_to_100cm,
            historical.hourly_soil_temperature_100_to_255cm
        FROM open_meteo.historical_weather_forecast AS historical
        WHERE historical."timestamp" >=
                  TIMESTAMPTZ '2016-01-01 00:00:00 Europe/Berlin'
          AND historical."timestamp" <
                  TIMESTAMPTZ '2026-01-01 00:00:00 Europe/Berlin'
        UNION ALL
        SELECT
            synthetic.resource_eic,
            synthetic."timestamp",
            synthetic.hourly_temperature_2m,
            synthetic.hourly_et0_fao_evapotranspiration,
            synthetic.hourly_rain,
            synthetic.hourly_snowfall,
            synthetic.hourly_snow_depth,
            synthetic.hourly_dew_point_2m,
            synthetic.hourly_relative_humidity_2m,
            synthetic.hourly_cloud_cover,
            synthetic.hourly_wind_speed_10m,
            synthetic.hourly_soil_temperature_0_to_7cm,
            synthetic.hourly_soil_moisture_0_to_7cm,
            synthetic.hourly_soil_moisture_7_to_28cm,
            synthetic.hourly_soil_temperature_7_to_28cm,
            synthetic.hourly_soil_moisture_28_to_100cm,
            synthetic.hourly_soil_moisture_100_to_255cm,
            synthetic.hourly_soil_temperature_28_to_100cm,
            synthetic.hourly_soil_temperature_100_to_255cm
        FROM open_meteo.historical_weather_forecast_synth AS synthetic
        WHERE synthetic."timestamp" >=
                  TIMESTAMPTZ '2016-01-01 00:00:00 Europe/Berlin'
          AND synthetic."timestamp" <
                  TIMESTAMPTZ '2026-01-01 00:00:00 Europe/Berlin'
          AND NOT EXISTS (
              SELECT 1
              FROM open_meteo.historical_weather_forecast AS priority_one
              WHERE priority_one.resource_eic = synthetic.resource_eic
                AND priority_one."timestamp" = synthetic."timestamp"
          )
    )
    SELECT EXISTS (
        SELECT 1
        FROM study_forecast_lead_sources AS source
        WHERE source.hourly_temperature_2m IS NULL
           OR source.hourly_temperature_2m::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_et0_fao_evapotranspiration IS NULL
           OR source.hourly_et0_fao_evapotranspiration::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_rain IS NULL
           OR source.hourly_rain::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_snowfall IS NULL
           OR source.hourly_snowfall::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_snow_depth IS NULL
           OR source.hourly_snow_depth::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_dew_point_2m IS NULL
           OR source.hourly_dew_point_2m::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_relative_humidity_2m IS NULL
           OR source.hourly_relative_humidity_2m::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_cloud_cover IS NULL
           OR source.hourly_cloud_cover::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_wind_speed_10m IS NULL
           OR source.hourly_wind_speed_10m::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_soil_temperature_0_to_7cm IS NULL
           OR source.hourly_soil_temperature_0_to_7cm::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_soil_moisture_0_to_7cm IS NULL
           OR source.hourly_soil_moisture_0_to_7cm::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_soil_moisture_7_to_28cm IS NULL
           OR source.hourly_soil_moisture_7_to_28cm::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_soil_temperature_7_to_28cm IS NULL
           OR source.hourly_soil_temperature_7_to_28cm::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_soil_moisture_28_to_100cm IS NULL
           OR source.hourly_soil_moisture_28_to_100cm::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_soil_moisture_100_to_255cm IS NULL
           OR source.hourly_soil_moisture_100_to_255cm::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_soil_temperature_28_to_100cm IS NULL
           OR source.hourly_soil_temperature_28_to_100cm::text IN ('NaN', 'Infinity', '-Infinity')
           OR source.hourly_soil_temperature_100_to_255cm IS NULL
           OR source.hourly_soil_temperature_100_to_255cm::text IN ('NaN', 'Infinity', '-Infinity')
    )
    INTO has_invalid_forecast_weather;
    IF has_invalid_forecast_weather THEN
        RAISE EXCEPTION
            'Open-Meteo historical/synthetic study forecast-lead sources contain NULL or non-finite values in at least one of the 17 continuous variables.';
    END IF;

    IF lower(COALESCE(current_setting('pipeline.full_source_audit', true), 'off'))
       NOT IN ('1', 'on', 'true') THEN
        RAISE NOTICE
            'Routine source preflight passed; set pipeline.full_source_audit=on for the exhaustive audit.';
        RETURN;
    END IF;

    RAISE NOTICE 'Running optional exhaustive repaired-source audit.';

    SELECT count(*)
    INTO invalid_count
    FROM entsoe.week_ahead_load_forecast
    WHERE "timestamp" IS NULL
       OR min_forecasted_load_mw IS NULL
       OR max_forecasted_load_mw IS NULL
       OR min_forecasted_load_mw > max_forecasted_load_mw;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'A31 week-ahead load contains % invalid min/max rows.', invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM entsoe.actual_generation generation
    WHERE generation."timestamp" IS NULL
       OR NOT EXISTS (
           SELECT 1
           FROM jsonb_each(to_jsonb(generation) - 'timestamp') value_column
           WHERE value_column.value IS DISTINCT FROM 'null'::jsonb
       );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'ENTSO-E actual generation has % timestamps without a PSR value.', invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM entsoe.day_ahead_load_forecast_dedicated_renewables forecast
    WHERE forecast."timestamp" IS NULL
       OR forecast.solar_forecast_mw IS NULL
       OR forecast.wind_onshore_forecast_mw IS NULL
       OR (
            forecast.wind_offshore_forecast_mw IS NULL
            AND NOT (
                forecast."timestamp" >= TIMESTAMPTZ '2015-01-04 00:00:00 Europe/Berlin'
                AND forecast."timestamp" < TIMESTAMPTZ '2015-01-05 00:00:00 Europe/Berlin'
            )
       )
       OR (
            forecast."timestamp" = date_trunc('hour', forecast."timestamp", 'UTC')
           AND forecast.total_forecast_mw IS NULL
       );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'ENTSO-E A01 load/renewables has % rows outside its documented raw null contract.', invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM entsoe.day_ahead_prices
    WHERE "timestamp" IS NULL OR price_eur_mwh IS NULL;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'ENTSO-E day-ahead prices contains % null source rows.', invalid_count;
    END IF;

    FOREACH required_relation IN ARRAY ARRAY[
        'entsoe.actual_generation',
        'entsoe.day_ahead_load_forecast_dedicated_renewables'
    ] LOOP
        EXECUTE format(
            $coverage$
            WITH expected("timestamp") AS (
                SELECT generate_series(
                    TIMESTAMPTZ '2015-01-01 00:00:00+00',
                    TIMESTAMPTZ '2026-01-01 00:00:00+00' - INTERVAL '15 minutes',
                    INTERVAL '15 minutes'
                )
            ),
            actual AS (
                SELECT "timestamp"
                FROM %s
            ),
            differences AS (
                (SELECT "timestamp" FROM expected EXCEPT SELECT "timestamp" FROM actual)
                UNION ALL
                (SELECT "timestamp" FROM actual EXCEPT SELECT "timestamp" FROM expected)
            ),
            duplicate_keys AS (
                SELECT "timestamp"
                FROM actual
                GROUP BY "timestamp"
                HAVING count(*) <> 1
            )
            SELECT (SELECT count(*) FROM differences) + (SELECT count(*) FROM duplicate_keys)
            $coverage$,
            required_relation
        ) INTO invalid_count;
        IF invalid_count > 0 THEN
            RAISE EXCEPTION '% differs from its exact 15-minute key grid at % keys.',
                required_relation,
                invalid_count;
        END IF;
    END LOOP;

    WITH expected(local_date) AS (
        SELECT source_day::date
        FROM generate_series(
            DATE '2015-01-01',
            DATE '2025-12-31',
            INTERVAL '1 day'
        ) AS source_day
        WHERE source_day::date NOT BETWEEN DATE '2015-01-01' AND DATE '2015-01-18'
          AND source_day::date NOT BETWEEN DATE '2015-03-02' AND DATE '2015-03-08'
          AND source_day::date NOT BETWEEN DATE '2015-05-17' AND DATE '2015-05-24'
          AND source_day::date NOT BETWEEN DATE '2015-09-28' AND DATE '2015-10-04'
          AND source_day::date NOT BETWEEN DATE '2016-03-21' AND DATE '2016-03-27'
          AND source_day::date NOT BETWEEN DATE '2016-05-30' AND DATE '2016-06-05'
          AND source_day::date NOT BETWEEN DATE '2016-08-08' AND DATE '2016-08-14'
          AND source_day::date NOT BETWEEN DATE '2019-06-02' AND DATE '2019-06-09'
          AND source_day::date NOT BETWEEN DATE '2019-12-23' AND DATE '2019-12-29'
    ),
    actual AS (
        SELECT
            "timestamp",
            ("timestamp" AT TIME ZONE 'Europe/Berlin')::date AS local_date
        FROM entsoe.week_ahead_load_forecast
    ),
    differences AS (
        (SELECT local_date FROM expected EXCEPT SELECT local_date FROM actual)
        UNION ALL
        (SELECT local_date FROM actual EXCEPT SELECT local_date FROM expected)
    ),
    duplicate_dates AS (
        SELECT local_date
        FROM actual
        GROUP BY local_date
        HAVING count(*) <> 1
    ),
    non_midnight_rows AS (
        SELECT "timestamp"
        FROM actual
        WHERE "timestamp" IS DISTINCT FROM
            (local_date::timestamp AT TIME ZONE 'Europe/Berlin')
    )
    SELECT
        (SELECT count(*) FROM differences)
        + (SELECT count(*) FROM duplicate_dates)
        + (SELECT count(*) FROM non_midnight_rows)
    INTO invalid_count;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'ENTSO-E A31 week-ahead load differs from its documented available daily Europe/Berlin grid at % keys.',
            invalid_count;
    END IF;

    WITH expected("timestamp") AS (
        SELECT generate_series(
            TIMESTAMPTZ '2015-01-05 00:00:00 Europe/Berlin',
            TIMESTAMPTZ '2025-10-01 00:00:00 Europe/Berlin' - INTERVAL '1 hour',
            INTERVAL '1 hour'
        )
        UNION ALL
        SELECT generate_series(
            TIMESTAMPTZ '2025-10-01 00:00:00 Europe/Berlin',
            TIMESTAMPTZ '2026-01-01 00:00:00+00' - INTERVAL '15 minutes',
            INTERVAL '15 minutes'
        )
    ),
    actual AS (
        SELECT "timestamp"
        FROM entsoe.day_ahead_prices
    ),
    differences AS (
        (SELECT "timestamp" FROM expected EXCEPT SELECT "timestamp" FROM actual)
        UNION ALL
        (SELECT "timestamp" FROM actual EXCEPT SELECT "timestamp" FROM expected)
    ),
    duplicate_keys AS (
        SELECT "timestamp"
        FROM actual
        GROUP BY "timestamp"
        HAVING count(*) <> 1
    )
    SELECT (SELECT count(*) FROM differences) + (SELECT count(*) FROM duplicate_keys)
    INTO invalid_count
    ;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'entsoe.day_ahead_prices differs from its mixed-MTU grid at % timestamps.', invalid_count;
    END IF;

    WITH gap_filled AS (
        SELECT
            raw."timestamp",
            count(raw.total_forecast_mw) OVER (ORDER BY raw."timestamp") AS total_load_group,
            raw.total_forecast_mw,
            raw.solar_forecast_mw,
            raw.wind_offshore_forecast_mw,
            raw.wind_onshore_forecast_mw
        FROM entsoe.day_ahead_load_forecast_dedicated_renewables raw
    ),
    expected AS (
        SELECT
            "timestamp",
            first_value(total_forecast_mw) OVER (
                PARTITION BY total_load_group
                ORDER BY "timestamp"
            ) AS total_forecast_mw,
            solar_forecast_mw AS solar_mw,
            wind_offshore_forecast_mw AS wind_offshore_mw,
            wind_onshore_forecast_mw AS wind_onshore_mw
        FROM gap_filled
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN entsoe.day_ahead_load_processed derived USING ("timestamp")
    WHERE expected."timestamp" IS NULL
       OR derived."timestamp" IS NULL
       OR ROW(
              derived.total_forecast_mw,
              derived.solar_mw,
              derived.wind_offshore_mw,
              derived.wind_onshore_mw,
              derived.residual_load_mw
          ) IS DISTINCT FROM ROW(
              expected.total_forecast_mw,
              expected.solar_mw,
              expected.wind_offshore_mw,
              expected.wind_onshore_mw,
              expected.total_forecast_mw
                  - (expected.solar_mw + expected.wind_offshore_mw + expected.wind_onshore_mw)
          );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'entsoe.day_ahead_load_processed differs from raw A01 load for % rows.', invalid_count;
    END IF;

    WITH expected AS (
        SELECT
            expanded."timestamp",
            source.price_eur_mwh
        FROM entsoe.day_ahead_prices source
        CROSS JOIN LATERAL generate_series(
            source."timestamp",
            source."timestamp" + INTERVAL '45 minutes',
            INTERVAL '15 minutes'
        ) expanded("timestamp")
        WHERE source."timestamp" < TIMESTAMPTZ '2025-10-01 00:00:00 Europe/Berlin'

        UNION ALL

        SELECT source."timestamp",
               source.price_eur_mwh
        FROM entsoe.day_ahead_prices source
        WHERE source."timestamp" >= TIMESTAMPTZ '2025-10-01 00:00:00 Europe/Berlin'
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN entsoe.day_ahead_prices_15min derived USING ("timestamp")
    WHERE expected."timestamp" IS NULL
       OR derived."timestamp" IS NULL
       OR derived.price_eur_mwh IS DISTINCT FROM expected.price_eur_mwh;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'entsoe.day_ahead_prices_15min differs from raw prices for % rows.', invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM geo.mastr_name_matches
    WHERE (accepted_by_policy = 1 AND (
              mastr_einheit_id IS NULL
              OR decision_reason IS NULL
              OR requires_manual_review IS DISTINCT FROM false
          ))
       OR (mastr_einheit_id IS NOT NULL AND accepted_by_policy IS DISTINCT FROM 1);
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'geo.mastr_name_matches contains % inconsistent active matches.', invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT resource_eic
        FROM geo.resource_locations
        WHERE resource_eic IS NOT NULL
          AND location_is_resolved
          AND lat IS NOT NULL
          AND lon IS NOT NULL
        GROUP BY resource_eic
        HAVING count(DISTINCT (lat, lon)) > 1
    ) conflicting_locations;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'geo.resource_locations contains % resolved resources with conflicting coordinates.', invalid_count;
    END IF;

    WITH invalid_rows AS (
        SELECT resource_eic, "timestamp"
        FROM open_meteo.historical_weather
        WHERE resource_eic IS NULL
           OR "timestamp" IS NULL
           OR date IS NULL
           OR date IS DISTINCT FROM ("timestamp" AT TIME ZONE 'Europe/Berlin')::date
        UNION ALL
        SELECT resource_eic, "timestamp"
        FROM open_meteo.historical_weather_forecast
        WHERE resource_eic IS NULL
           OR "timestamp" IS NULL
           OR date IS NULL
           OR date IS DISTINCT FROM ("timestamp" AT TIME ZONE 'Europe/Berlin')::date
    )
    SELECT count(*)
    INTO invalid_count
    FROM invalid_rows;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Open-Meteo raw tables violate EIC identity/local-date semantics for % rows.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO resource_count
    FROM (
        SELECT DISTINCT resource_eic
        FROM geo.resource_locations
        WHERE resource_eic IS NOT NULL
          AND location_is_resolved
          AND lat IS NOT NULL
          AND lon IS NOT NULL
    ) resources;
    IF resource_count = 0 THEN
        RAISE EXCEPTION 'geo.resource_locations has no usable resolved resource coordinates.';
    END IF;

    WITH resources AS (
        SELECT DISTINCT resource_eic
        FROM geo.resource_locations
        WHERE resource_eic IS NOT NULL
          AND location_is_resolved
          AND lat IS NOT NULL
          AND lon IS NOT NULL
    ),
    expected AS (
        SELECT resources.resource_eic, grid."timestamp"
        FROM resources
        CROSS JOIN generate_series(
            TIMESTAMPTZ '2016-01-01 00:00:00 Europe/Berlin',
            TIMESTAMPTZ '2026-01-01 00:00:00 Europe/Berlin' - INTERVAL '1 hour',
            INTERVAL '1 hour'
        ) grid("timestamp")
    ),
    actual AS (
        SELECT resource_eic, "timestamp"
        FROM open_meteo.historical_weather
    ),
    differences AS (
        (SELECT resource_eic, "timestamp" FROM expected
         EXCEPT SELECT resource_eic, "timestamp" FROM actual)
        UNION ALL
        (SELECT resource_eic, "timestamp" FROM actual
         EXCEPT SELECT resource_eic, "timestamp" FROM expected)
    ),
    duplicate_keys AS (
        SELECT resource_eic, "timestamp"
        FROM actual
        GROUP BY resource_eic, "timestamp"
        HAVING count(*) <> 1
    )
    SELECT (SELECT count(*) FROM differences) + (SELECT count(*) FROM duplicate_keys)
    INTO invalid_count;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'open_meteo.historical_weather differs from its exact geo/hour key grid at % keys.', invalid_count;
    END IF;

    WITH resources AS (
        SELECT DISTINCT resource_eic
        FROM geo.resource_locations
        WHERE resource_eic IS NOT NULL
          AND location_is_resolved
          AND lat IS NOT NULL
          AND lon IS NOT NULL
    ),
    expected AS (
        SELECT resources.resource_eic, grid."timestamp"
        FROM resources
        CROSS JOIN generate_series(
            TIMESTAMPTZ '2022-01-01 00:00:00 Europe/Berlin',
            TIMESTAMPTZ '2026-02-01 00:00:00 Europe/Berlin' - INTERVAL '1 hour',
            INTERVAL '1 hour'
        ) grid("timestamp")
    ),
    actual AS (
        SELECT resource_eic, "timestamp"
        FROM open_meteo.historical_weather_forecast
    ),
    differences AS (
        (SELECT resource_eic, "timestamp" FROM expected
         EXCEPT SELECT resource_eic, "timestamp" FROM actual)
        UNION ALL
        (SELECT resource_eic, "timestamp" FROM actual
         EXCEPT SELECT resource_eic, "timestamp" FROM expected)
    ),
    duplicate_keys AS (
        SELECT resource_eic, "timestamp"
        FROM actual
        GROUP BY resource_eic, "timestamp"
        HAVING count(*) <> 1
    )
    SELECT (SELECT count(*) FROM differences) + (SELECT count(*) FROM duplicate_keys)
    INTO invalid_count;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'open_meteo.historical_weather_forecast differs from its exact geo/hour key grid at % keys.',
            invalid_count;
    END IF;

    WITH expected AS (
        SELECT real.resource_eic,
               real."timestamp",
               real.date,
               to_jsonb(real) - ARRAY[
                   'resource_eic', 'date', 'timestamp'
               ] AS real_payload,
               to_jsonb(forecast) - ARRAY[
                   'resource_eic', 'date', 'timestamp'
               ] AS forecast_payload
        FROM open_meteo.historical_weather real
        JOIN open_meteo.historical_weather_forecast forecast
          USING (resource_eic, "timestamp")
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN open_meteo.forecast_error actual USING (resource_eic, "timestamp")
    WHERE expected."timestamp" IS NULL
       OR actual."timestamp" IS NULL
       OR actual.date IS DISTINCT FROM expected.date
       OR EXISTS (
           SELECT 1
           FROM jsonb_each(expected.real_payload) field
           WHERE (to_jsonb(actual) -> ('real_' || field.key)) IS DISTINCT FROM field.value
       )
        OR EXISTS (
            SELECT 1
            FROM jsonb_each(expected.forecast_payload) field
            WHERE (to_jsonb(actual) -> ('forecast_' || field.key)) IS DISTINCT FROM field.value
        )
        OR EXISTS (
            SELECT 1
            FROM jsonb_each(expected.real_payload) field
            WHERE (to_jsonb(actual) -> (field.key || '_error')) IS DISTINCT FROM COALESCE(
                to_jsonb(
                    (field.value #>> '{}')::double precision
                    - (expected.forecast_payload ->> field.key)::double precision
                ),
                'null'::jsonb
            )
        );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'open_meteo.forecast_error differs from repaired raw weather for % rows.', invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM open_meteo.forecast_error expected
    FULL JOIN open_meteo.forecast_error_features actual USING (resource_eic, "timestamp")
    WHERE expected."timestamp" IS NULL
       OR actual."timestamp" IS NULL
       OR EXISTS (
           SELECT 1
           FROM jsonb_each(
               to_jsonb(expected) - ARRAY['resource_eic', 'timestamp']
           ) field
           WHERE (to_jsonb(actual) -> field.key) IS DISTINCT FROM field.value
       );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'open_meteo.forecast_error_features is stale for % base rows.', invalid_count;
    END IF;

    WITH expected AS (
        SELECT real.resource_eic,
               real."timestamp",
               real.date,
               to_jsonb(real) - ARRAY[
                   'resource_eic', 'date', 'timestamp'
               ] AS real_payload
        FROM open_meteo.historical_weather real
        LEFT JOIN open_meteo.historical_weather_forecast forecast
          USING (resource_eic, "timestamp")
        WHERE forecast."timestamp" IS NULL
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN open_meteo.historical_rows_without_forecast actual
      USING (resource_eic, "timestamp")
    WHERE expected."timestamp" IS NULL
       OR actual."timestamp" IS NULL
       OR actual.date IS DISTINCT FROM expected.date
       OR EXISTS (
           SELECT 1
           FROM jsonb_each(expected.real_payload) field
           WHERE (to_jsonb(actual) -> ('real_' || field.key)) IS DISTINCT FROM field.value
       );
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'open_meteo.historical_rows_without_forecast differs from repaired raw weather for % rows.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO source_count
    FROM open_meteo.historical_rows_without_forecast;
    SELECT count(*)
    INTO actual_count
    FROM open_meteo.historical_weather_forecast_synth;
    IF actual_count <> source_count THEN
        RAISE EXCEPTION
            'Synthetic weather row count does not match its inference source: expected %, found %.',
            source_count,
            actual_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM open_meteo.historical_rows_without_forecast source
    FULL JOIN open_meteo.historical_weather_forecast_synth synth
      USING (resource_eic, "timestamp")
    WHERE source."timestamp" IS NULL OR synth."timestamp" IS NULL;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'Synthetic weather keys differ from the inference source by % rows.', invalid_count;
    END IF;

    WITH required_columns(
        ordinal_position,
        column_name,
        data_type,
        is_nullable
    ) AS (
        VALUES
            (1, 'timestamp', 'timestamp with time zone', false),
            (2, 'pegel_nr', 'character varying(50)', false),
            (3, 'value', 'numeric', true)
    ), actual_columns AS (
        SELECT
            attribute.attnum::integer AS ordinal_position,
            attribute.attname::text AS column_name,
            format_type(attribute.atttypid, attribute.atttypmod) AS data_type,
            NOT attribute.attnotnull AS is_nullable
        FROM pg_attribute AS attribute
        WHERE attribute.attrelid =
                  'pegel_online.water_level_history'::regclass
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    )
    SELECT count(*)
    INTO invalid_count
    FROM required_columns AS expected
    FULL JOIN actual_columns AS actual USING (ordinal_position)
    WHERE actual.column_name IS DISTINCT FROM expected.column_name
       OR actual.data_type IS DISTINCT FROM expected.data_type
       OR actual.is_nullable IS DISTINCT FROM expected.is_nullable;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'pegel_online.water_level_history has % deviations from its exact three-column type/order/nullability contract.',
            invalid_count;
    END IF;

    SELECT count(*)
    INTO actual_count
    FROM (
        SELECT array_agg(
                   attribute.attname::text
                   ORDER BY key_column.ordinality
               ) AS column_names
        FROM pg_index AS index_definition
        CROSS JOIN LATERAL unnest(index_definition.indkey::smallint[])
            WITH ORDINALITY AS key_column(attnum, ordinality)
        JOIN pg_attribute AS attribute
          ON attribute.attrelid = index_definition.indrelid
         AND attribute.attnum = key_column.attnum
        WHERE index_definition.indrelid =
                  'pegel_online.water_level_history'::regclass
          AND index_definition.indisprimary
        GROUP BY index_definition.indexrelid
    ) AS primary_keys
    WHERE primary_keys.column_names =
              ARRAY['pegel_nr', 'timestamp']::text[];
    IF actual_count <> 1 THEN
        RAISE EXCEPTION
            'pegel_online.water_level_history must preserve primary key (pegel_nr, timestamp).';
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM pegel_online.water_level_history
    WHERE "timestamp" IS NULL
       OR "timestamp" IS DISTINCT FROM date_bin(
            INTERVAL '15 minutes',
            "timestamp",
            TIMESTAMPTZ '1970-01-01 00:00:00+00'
       )
       OR pegel_nr IS NULL
       OR pegel_nr !~ '^[0-9]{1,50}$'
       OR value IS NULL
       OR value::text IN ('NaN', 'Infinity', '-Infinity');
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'PegelOnline W history contains % rows violating its absolute quarter-hour/station/non-null/finite source contract.',
            invalid_count;
    END IF;

    WITH expected AS (
        SELECT DISTINCT ON (pegel_nr, "timestamp")
               pegel_nr,
               "timestamp",
               value
        FROM pegel_online.water_level_history
        WHERE (EXTRACT(minute FROM "timestamp")::integer % 15) = 0
          AND EXTRACT(second FROM "timestamp") = 0
          AND "timestamp" > TIMESTAMPTZ '2016-01-01 00:00:00 Europe/Berlin'
        ORDER BY pegel_nr, "timestamp", ctid
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN pegel_online.water_level_history_15min actual
      USING (pegel_nr, "timestamp")
    WHERE expected."timestamp" IS NULL
       OR actual."timestamp" IS NULL
       OR actual.value IS DISTINCT FROM expected.value;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'PegelOnline 15-minute materialization differs from raw history for % rows.', invalid_count;
    END IF;

    WITH time_grid AS (
        SELECT station.pegel_nr,
               generate_series(station.min_ts, station.max_ts, INTERVAL '15 minutes') AS "timestamp"
        FROM (
            SELECT pegel_nr, min("timestamp") AS min_ts, max("timestamp") AS max_ts
            FROM pegel_online.water_level_history_15min
            GROUP BY pegel_nr
        ) station
    ),
    reference_values AS (
        SELECT pegel_nr,
               EXTRACT(dow FROM "timestamp") AS weekday,
               EXTRACT(hour FROM "timestamp") AS hour,
               EXTRACT(minute FROM "timestamp") AS minute,
               avg(value) AS avg_value
        FROM pegel_online.water_level_history_15min
        GROUP BY pegel_nr,
                 EXTRACT(dow FROM "timestamp"),
                 EXTRACT(hour FROM "timestamp"),
                 EXTRACT(minute FROM "timestamp")
    ),
    base_data AS (
        SELECT grid."timestamp",
               grid.pegel_nr,
               measurements.value AS original_value,
               reference.avg_value,
               measurements.value - reference.avg_value AS local_offset
        FROM time_grid grid
        LEFT JOIN pegel_online.water_level_history_15min measurements
          USING (pegel_nr, "timestamp")
        LEFT JOIN reference_values reference
          ON reference.pegel_nr::text = grid.pegel_nr::text
         AND reference.weekday = EXTRACT(dow FROM grid."timestamp")
         AND reference.hour = EXTRACT(hour FROM grid."timestamp")
         AND reference.minute = EXTRACT(minute FROM grid."timestamp")
    ),
    offset_groups AS (
        SELECT base_data.*,
               count(local_offset) OVER (
                   PARTITION BY pegel_nr
                   ORDER BY "timestamp"
               ) AS offset_group
        FROM base_data
    ),
    expected AS (
        SELECT "timestamp",
               pegel_nr,
               CASE
                   WHEN original_value IS NOT NULL THEN original_value
                   ELSE round(
                       avg_value + COALESCE(
                           first_value(local_offset) OVER (
                               PARTITION BY pegel_nr, offset_group
                               ORDER BY "timestamp"
                           ),
                           0::numeric
                       ),
                       2
                   )
               END AS value,
               CASE
                   WHEN original_value IS NULL THEN 'interpoliert'::text
                   ELSE 'original'::text
               END AS status
        FROM offset_groups
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN pegel_online.water_level_history_interpolated_15_min actual
      USING (pegel_nr, "timestamp")
    WHERE expected."timestamp" IS NULL
       OR actual."timestamp" IS NULL
       OR actual.value IS DISTINCT FROM expected.value
       OR actual.status IS DISTINCT FROM expected.status;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION
            'Interpolated PegelOnline history differs from its exact grid/value/status formula for % rows.',
            invalid_count;
    END IF;

    WITH grouped AS MATERIALIZED (
        SELECT pegel_nr,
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
    ),
    expected AS (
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
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN pegel_online.water_level_reference_stats_monthly actual
      USING (pegel_nr, monat)
    WHERE expected.pegel_nr IS NULL
       OR actual.pegel_nr IS NULL
       OR actual.quantile_1_percent IS DISTINCT FROM expected.quantile_1_percent
       OR actual.quantile_10_percent IS DISTINCT FROM expected.quantile_10_percent
       OR actual.quantile_25_percent IS DISTINCT FROM expected.quantile_25_percent
       OR actual.quantile_50_percent IS DISTINCT FROM expected.quantile_50_percent
       OR actual.quantile_75_percent IS DISTINCT FROM expected.quantile_75_percent
       OR actual.quantile_90_percent IS DISTINCT FROM expected.quantile_90_percent
       OR actual.quantile_99_percent IS DISTINCT FROM expected.quantile_99_percent
       OR actual.pegel_avg IS DISTINCT FROM expected.pegel_avg
       OR actual.datenpunkte_count IS DISTINCT FROM expected.datenpunkte_count;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'Monthly PegelOnline reference statistics are stale for % station-months.', invalid_count;
    END IF;

    WITH grouped AS MATERIALIZED (
        SELECT pegel_nr,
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
    ),
    expected AS (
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
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN pegel_online.water_level_reference_stats_overall actual
      USING (pegel_nr)
    WHERE expected.pegel_nr IS NULL
       OR actual.pegel_nr IS NULL
       OR actual.quantile_1_percent IS DISTINCT FROM expected.quantile_1_percent
       OR actual.quantile_10_percent IS DISTINCT FROM expected.quantile_10_percent
       OR actual.quantile_25_percent IS DISTINCT FROM expected.quantile_25_percent
       OR actual.quantile_50_percent IS DISTINCT FROM expected.quantile_50_percent
       OR actual.quantile_75_percent IS DISTINCT FROM expected.quantile_75_percent
       OR actual.quantile_90_percent IS DISTINCT FROM expected.quantile_90_percent
       OR actual.quantile_99_percent IS DISTINCT FROM expected.quantile_99_percent
       OR actual.pegel_avg IS DISTINCT FROM expected.pegel_avg
       OR actual.datenpunkte_count IS DISTINCT FROM expected.datenpunkte_count;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'Overall PegelOnline reference statistics are stale for % stations.', invalid_count;
    END IF;

    WITH daily_check AS (
        SELECT pegel_nr
        FROM pegel_online.water_level_history_15min
        GROUP BY pegel_nr,
                 EXTRACT(year FROM "timestamp"),
                 EXTRACT(month FROM "timestamp"),
                 EXTRACT(day FROM "timestamp")
        HAVING count(*) < 32
    ),
    expected AS (
        SELECT stations.uuid,
               stations.number,
               stations.shortname,
               stations.longname,
               stations.km,
               stations.agency,
               stations.longitude,
               stations.latitude,
               stations.water_shortname,
               stations.water_longname,
               stations.valid_from,
               stations.valid_to
        FROM pegel_online.stations stations
        JOIN (
            SELECT pegel_nr
            FROM pegel_online.water_level_history
            GROUP BY pegel_nr
            HAVING min("timestamp") < TIMESTAMPTZ '2016-12-31 00:00:00 Europe/Berlin'
        ) history
          ON stations.number::text = history.pegel_nr::text
        WHERE stations.latitude IS NOT NULL
          AND stations.longitude IS NOT NULL
          AND NOT EXISTS (
              SELECT 1
              FROM daily_check
              WHERE daily_check.pegel_nr::text = stations.number::text
          )
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN pegel_online.stations_with_sufficient_water_level_history_15min actual
      USING (number)
    WHERE expected.number IS NULL
       OR actual.number IS NULL
       OR to_jsonb(actual) IS DISTINCT FROM to_jsonb(expected);
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'Sufficient PegelOnline station materialization is stale for % stations.', invalid_count;
    END IF;

    WITH opsd_enrichment AS (
        SELECT opsd.eic_code_plant,
               max(opsd.name_bnetza) AS name_bnetza,
               max(opsd.company) AS company,
               max(opsd.street) AS street,
               max(opsd.postcode) AS postcode,
               max(opsd.city) AS city,
               max(opsd.state) AS state,
               max(opsd.status) AS status
        FROM geo.opsd_conventional_power_plants_de opsd
        WHERE opsd.eic_code_plant IS NOT NULL
        GROUP BY opsd.eic_code_plant
    ),
    mastr_mapping AS (
        SELECT DISTINCT ON (resolution.resource_eic)
               resolution.resource_eic AS entsoe_mrid,
               units."Anzeige-Name der Einheit",
               units."Betriebs-Status",
               units."Bundesland",
               units."Postleitzahl",
               units."Ort",
               units."Straße",
               units."Name des Anlagenbetreibers (nur Org.)"
        FROM geo.resource_location_resolutions resolution
        JOIN geo.mastr_name_matches matches
          ON matches.entsoe_mrid = resolution.resource_eic
        JOIN geo.mastr_units units
          ON units."MaStR-Nr. der Einheit" = matches.mastr_einheit_id
         AND units."Koordinate: Breitengrad (WGS84)" = resolution.lat
         AND units."Koordinate: Längengrad (WGS84)" = resolution.lon
        WHERE resolution.location_source = 'mastr'
          AND resolution.is_resolved
          AND matches.accepted_by_policy = 1::numeric
          AND matches.requires_manual_review IS FALSE
          AND matches.mastr_einheit_id IS NOT NULL
        ORDER BY
            resolution.resource_eic,
            matches.mastr_einheit_id,
            matches.entsoe_rowid
    ),
    power_plants AS (
        SELECT locations.resource_eic,
               locations."MapCode",
               locations."MapTypeCode",
               locations."EIC",
               locations.resource_name,
               locations.resource_location,
               locations.psr_type,
               locations.gen_unit_eic,
               locations.gen_unit_name,
               locations.entsoe_nominal_power_mw,
               locations.opsd_match_level,
               locations.opsd_match_eic,
               locations.nominal_power_mw,
               locations.nominal_power_mw_source,
               locations.nominal_power_mw_missing,
               locations."letzte Aenderung",
               locations.lat,
               locations.lon,
               COALESCE(
                   NULLIF(opsd.name_bnetza, ''::text),
                   NULLIF(mastr."Anzeige-Name der Einheit", ''::text),
                   locations.resource_name
               ) AS name_bnetza,
               COALESCE(
                   NULLIF(opsd.company, ''::text),
                   mastr."Name des Anlagenbetreibers (nur Org.)"
               ) AS company,
               COALESCE(NULLIF(opsd.street, ''::text), mastr."Straße") AS street,
               COALESCE(NULLIF(opsd.postcode, ''::text), mastr."Postleitzahl") AS postcode,
               COALESCE(NULLIF(opsd.city, ''::text), mastr."Ort") AS city,
               COALESCE(NULLIF(opsd.state, ''::text), mastr."Bundesland") AS state,
               COALESCE(NULLIF(opsd.status, ''::text), mastr."Betriebs-Status") AS status,
               opsd.eic_code_plant
        FROM geo.resource_locations locations
        LEFT JOIN opsd_enrichment opsd
          ON opsd.eic_code_plant = locations.resource_eic
        LEFT JOIN mastr_mapping mastr
          ON mastr.entsoe_mrid = locations.resource_eic
        WHERE locations.location_is_resolved
    ),
    expected AS (
        SELECT plants.resource_eic,
               plants."MapCode",
               plants."MapTypeCode",
               plants."EIC",
               plants.resource_name,
               plants.resource_location,
               plants.psr_type,
               plants.gen_unit_eic,
               plants.gen_unit_name,
               plants.entsoe_nominal_power_mw,
               plants.opsd_match_level,
               plants.opsd_match_eic,
               plants.nominal_power_mw,
               plants.nominal_power_mw_source,
               plants.nominal_power_mw_missing,
               plants."letzte Aenderung",
               plants.lat,
               plants.lon,
               plants.name_bnetza,
               plants.company,
               plants.street,
               plants.postcode,
               plants.city,
               plants.state,
               plants.status,
               plants.eic_code_plant,
               nearest.nearest_station_uuid,
               nearest.nearest_station_number,
               nearest.nearest_station_shortname,
               nearest.nearest_station_longname,
               nearest.nearest_station_km,
               nearest.nearest_station_agency,
               nearest.nearest_station_longitude,
               nearest.nearest_station_latitude,
               nearest.nearest_station_water_shortname,
               nearest.nearest_station_water_longname,
               nearest.nearest_station_valid_from,
               nearest.nearest_station_valid_to,
               nearest.distance_to_station_km
        FROM power_plants plants
        CROSS JOIN LATERAL (
            SELECT candidate.uuid AS nearest_station_uuid,
                   candidate.number AS nearest_station_number,
                   candidate.shortname AS nearest_station_shortname,
                   candidate.longname AS nearest_station_longname,
                   candidate.km AS nearest_station_km,
                   candidate.agency AS nearest_station_agency,
                   candidate.longitude AS nearest_station_longitude,
                   candidate.latitude AS nearest_station_latitude,
                   candidate.water_shortname AS nearest_station_water_shortname,
                   candidate.water_longname AS nearest_station_water_longname,
                   candidate.valid_from AS nearest_station_valid_from,
                   candidate.valid_to AS nearest_station_valid_to,
                   candidate.distance_to_station_km
            FROM (
                SELECT stations.*,
                       2.0::double precision * 6371.0088::double precision * asin(
                           sqrt(
                               GREATEST(
                                   0.0::double precision,
                                   LEAST(
                                       1.0::double precision,
                                       power(
                                           sin(
                                               radians(
                                                   stations.latitude::double precision
                                                   - plants.lat::double precision
                                               ) / 2.0::double precision
                                           ),
                                           2
                                       )
                                       + cos(radians(plants.lat::double precision))
                                       * cos(radians(stations.latitude::double precision))
                                       * power(
                                           sin(
                                               radians(
                                                   stations.longitude::double precision
                                                   - plants.lon::double precision
                                               ) / 2.0::double precision
                                           ),
                                           2
                                       )
                                   )
                                )
                            )
                        ) AS distance_to_station_km
                FROM pegel_online.stations_with_sufficient_water_level_history_15min stations
                WHERE plants.lat IS NOT NULL
                  AND plants.lon IS NOT NULL
                  AND stations.latitude IS NOT NULL
                  AND stations.longitude IS NOT NULL
            ) candidate
            ORDER BY
                candidate.distance_to_station_km,
                candidate.number,
                candidate.uuid
            LIMIT 1
        ) nearest
    )
    SELECT count(*)
    INTO invalid_count
    FROM expected
    FULL JOIN geo.power_plant_gauge_station_matches actual USING (resource_eic)
    WHERE expected.resource_eic IS NULL
       OR actual.resource_eic IS NULL
       OR to_jsonb(actual) IS DISTINCT FROM to_jsonb(expected);
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'Geo gauge matching differs from current locations/stations for % rows.', invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT resource_eic
        FROM geo.power_plant_gauge_station_matches
        GROUP BY resource_eic
        HAVING count(*) <> 1
    ) duplicates;
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'Geo gauge matching has non-unique rows for % resources.', invalid_count;
    END IF;

    SELECT count(*)
    INTO invalid_count
    FROM (
        SELECT *
        FROM geo.power_plant_gauge_station_matches
        WHERE distance_to_station_km < 30::double precision
    ) expected
    FULL JOIN geo.evaluable_power_plant_gauge_station_matches actual USING (resource_eic)
    WHERE expected.resource_eic IS NULL
       OR actual.resource_eic IS NULL
       OR to_jsonb(actual) IS DISTINCT FROM to_jsonb(expected);
    IF invalid_count > 0 THEN
        RAISE EXCEPTION 'Evaluable geo gauge materialization differs from its <30 km source for % rows.', invalid_count;
    END IF;

    RAISE NOTICE 'Repaired source validation passed; model views may be rebuilt.';
END
$validation$;

COMMIT;
