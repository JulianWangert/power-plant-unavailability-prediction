-- Canonical bootstrap for the current SMARD evidence and manual-review contract.
-- Missing objects are created; incompatible current objects are rejected.

CREATE SCHEMA IF NOT EXISTS smard;

CREATE TABLE IF NOT EXISTS smard.power_plant_name_matches (
    geo_resource_eic text PRIMARY KEY,
    geo_resource_name text NOT NULL,
    geo_resource_name_norm text NOT NULL,
    proposed_smard_kraftwerk_raw text,
    proposed_smard_kraftwerk_display text,
    proposed_smard_kraftwerk_norm text,
    match_score double precision NOT NULL,
    runner_up_score double precision,
    candidate_count integer NOT NULL,
    score_margin double precision GENERATED ALWAYS AS (
        CASE
            WHEN runner_up_score IS NULL THEN NULL::double precision
            ELSE match_score - runner_up_score
        END
    ) STORED,
    name_is_ambiguous boolean GENERATED ALWAYS AS (
        candidate_count <> 1
        OR (
            runner_up_score IS NOT NULL
            AND match_score - runner_up_score < 5.0::double precision
        )
    ) STORED,
    accepted_by_policy boolean GENERATED ALWAYS AS (
        proposed_smard_kraftwerk_raw IS NOT NULL
        AND candidate_count = 1
        AND match_score >= 90.0::double precision
        AND (
            runner_up_score IS NULL
            OR match_score - runner_up_score >= 5.0::double precision
        )
    ) STORED,
    requires_manual_review boolean GENERATED ALWAYS AS (true) STORED,
    CONSTRAINT smard_match_score_range_check CHECK (
        match_score >= 0.0::double precision
        AND match_score <= 100.0::double precision
    ),
    CONSTRAINT smard_runner_up_score_range_check CHECK (
        runner_up_score IS NULL
        OR (
            runner_up_score >= 0.0::double precision
            AND runner_up_score <= match_score
        )
    ),
    CONSTRAINT smard_candidate_count_check CHECK (candidate_count >= 0),
    CONSTRAINT smard_candidate_payload_check CHECK (
        (
            candidate_count = 0
            AND proposed_smard_kraftwerk_raw IS NULL
            AND proposed_smard_kraftwerk_display IS NULL
            AND proposed_smard_kraftwerk_norm IS NULL
            AND match_score = 0.0::double precision
            AND runner_up_score IS NULL
        )
        OR (
            candidate_count >= 1
            AND proposed_smard_kraftwerk_raw IS NOT NULL
            AND proposed_smard_kraftwerk_display IS NOT NULL
            AND proposed_smard_kraftwerk_norm IS NOT NULL
        )
    )
);

CREATE TABLE IF NOT EXISTS smard.power_plant_name_match_reviews (
    geo_resource_eic text PRIMARY KEY,
    reviewed_proposed_smard_kraftwerk_raw text NOT NULL,
    accepted_smard_kraftwerk_raw text,
    is_accepted boolean NOT NULL,
    reviewed_by text NOT NULL,
    reviewed_at timestamp with time zone NOT NULL DEFAULT now(),
    review_note text NOT NULL,
    CONSTRAINT smard_match_review_decision_check CHECK (
        is_accepted = (accepted_smard_kraftwerk_raw IS NOT NULL)
    ),
    CONSTRAINT smard_match_review_eic_nonempty_check CHECK (
        btrim(geo_resource_eic) <> ''
    ),
    CONSTRAINT smard_match_review_proposal_nonempty_check CHECK (
        btrim(reviewed_proposed_smard_kraftwerk_raw) <> ''
    ),
    CONSTRAINT smard_match_review_acceptance_nonempty_check CHECK (
        accepted_smard_kraftwerk_raw IS NULL
        OR btrim(accepted_smard_kraftwerk_raw) <> ''
    ),
    CONSTRAINT smard_match_review_reviewer_nonempty_check CHECK (
        btrim(reviewed_by) <> ''
    ),
    CONSTRAINT smard_match_review_note_nonempty_check CHECK (
        btrim(review_note) <> ''
    )
);

DO $bootstrap$
DECLARE
    deviation_count integer;
BEGIN
    IF (
        SELECT relation.relkind
        FROM pg_class AS relation
        WHERE relation.oid = 'smard.power_plant_name_matches'::regclass
    ) <> 'r' THEN
        RAISE EXCEPTION
            'smard.power_plant_name_matches has an incompatible relation kind.';
    END IF;

    IF (
        SELECT relation.relkind
        FROM pg_class AS relation
        WHERE relation.oid = 'smard.power_plant_name_match_reviews'::regclass
    ) <> 'r' THEN
        RAISE EXCEPTION
            'smard.power_plant_name_match_reviews has an incompatible relation kind.';
    END IF;

    WITH expected_columns(
        table_name,
        ordinal_position,
        column_name,
        data_type,
        is_not_null,
        is_generated,
        is_identity,
        uses_default_collation,
        stored_expression
    ) AS (
        VALUES
            ('power_plant_name_matches', 1, 'geo_resource_eic', 'text', true, false, false, true, NULL::text),
            ('power_plant_name_matches', 2, 'geo_resource_name', 'text', true, false, false, true, NULL::text),
            ('power_plant_name_matches', 3, 'geo_resource_name_norm', 'text', true, false, false, true, NULL::text),
            ('power_plant_name_matches', 4, 'proposed_smard_kraftwerk_raw', 'text', false, false, false, true, NULL::text),
            ('power_plant_name_matches', 5, 'proposed_smard_kraftwerk_display', 'text', false, false, false, true, NULL::text),
            ('power_plant_name_matches', 6, 'proposed_smard_kraftwerk_norm', 'text', false, false, false, true, NULL::text),
            ('power_plant_name_matches', 7, 'match_score', 'double precision', true, false, false, true, NULL::text),
            ('power_plant_name_matches', 8, 'runner_up_score', 'double precision', false, false, false, true, NULL::text),
            ('power_plant_name_matches', 9, 'candidate_count', 'integer', true, false, false, true, NULL::text),
            (
                'power_plant_name_matches',
                10,
                'score_margin',
                'double precision',
                false,
                true,
                false,
                true,
                'CASE WHEN runner_up_score IS NULL THEN NULL::double precision ELSE match_score - runner_up_score END'
            ),
            (
                'power_plant_name_matches',
                11,
                'name_is_ambiguous',
                'boolean',
                false,
                true,
                false,
                true,
                'candidate_count <> 1 OR runner_up_score IS NOT NULL AND match_score - runner_up_score < 5.0::double precision'
            ),
            (
                'power_plant_name_matches',
                12,
                'accepted_by_policy',
                'boolean',
                false,
                true,
                false,
                true,
                'proposed_smard_kraftwerk_raw IS NOT NULL AND candidate_count = 1 AND match_score >= 90.0::double precision AND (runner_up_score IS NULL OR match_score - runner_up_score >= 5.0::double precision)'
            ),
            ('power_plant_name_matches', 13, 'requires_manual_review', 'boolean', false, true, false, true, 'true'),
            ('power_plant_name_match_reviews', 1, 'geo_resource_eic', 'text', true, false, false, true, NULL::text),
            ('power_plant_name_match_reviews', 2, 'reviewed_proposed_smard_kraftwerk_raw', 'text', true, false, false, true, NULL::text),
            ('power_plant_name_match_reviews', 3, 'accepted_smard_kraftwerk_raw', 'text', false, false, false, true, NULL::text),
            ('power_plant_name_match_reviews', 4, 'is_accepted', 'boolean', true, false, false, true, NULL::text),
            ('power_plant_name_match_reviews', 5, 'reviewed_by', 'text', true, false, false, true, NULL::text),
            ('power_plant_name_match_reviews', 6, 'reviewed_at', 'timestamp with time zone', true, false, false, true, 'now()'),
            ('power_plant_name_match_reviews', 7, 'review_note', 'text', true, false, false, true, NULL::text)
    ), actual_columns AS (
        SELECT
            relation.relname::text AS table_name,
            attribute.attnum::integer AS ordinal_position,
            attribute.attname::text AS column_name,
            format_type(attribute.atttypid, attribute.atttypmod) AS data_type,
            attribute.attnotnull AS is_not_null,
            attribute.attgenerated = 's' AS is_generated,
            attribute.attidentity <> '' AS is_identity,
            attribute.attcollation = type_row.typcollation
                AS uses_default_collation,
            pg_get_expr(
                default_row.adbin,
                default_row.adrelid,
                true
            ) AS stored_expression
        FROM pg_class AS relation
        JOIN pg_namespace AS namespace
          ON namespace.oid = relation.relnamespace
        JOIN pg_attribute AS attribute
          ON attribute.attrelid = relation.oid
        JOIN pg_type AS type_row
          ON type_row.oid = attribute.atttypid
        LEFT JOIN pg_attrdef AS default_row
          ON default_row.adrelid = attribute.attrelid
         AND default_row.adnum = attribute.attnum
        WHERE namespace.nspname = 'smard'
          AND relation.relname IN (
              'power_plant_name_matches',
              'power_plant_name_match_reviews'
          )
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    )
    SELECT count(*)
    INTO deviation_count
    FROM expected_columns AS expected
    FULL JOIN actual_columns AS actual
      USING (table_name, ordinal_position)
    WHERE actual.column_name IS DISTINCT FROM expected.column_name
       OR actual.data_type IS DISTINCT FROM expected.data_type
       OR actual.is_not_null IS DISTINCT FROM expected.is_not_null
       OR actual.is_generated IS DISTINCT FROM expected.is_generated
       OR actual.is_identity IS DISTINCT FROM expected.is_identity
       OR actual.uses_default_collation
            IS DISTINCT FROM expected.uses_default_collation
       OR regexp_replace(
              lower(coalesce(actual.stored_expression, '')),
              '[[:space:]()]',
              '',
              'g'
          ) IS DISTINCT FROM regexp_replace(
              lower(coalesce(expected.stored_expression, '')),
              '[[:space:]()]',
              '',
              'g'
          );

    IF deviation_count <> 0 THEN
        RAISE EXCEPTION
            'SMARD matching tables have % deviations from their exact column, nullability, generated-expression, default, identity, or collation contract.',
            deviation_count;
    END IF;

    WITH expected_constraints(
        table_name,
        constraint_name,
        constraint_type,
        key_columns,
        check_expression
    ) AS (
        VALUES
            ('power_plant_name_matches', 'power_plant_name_matches_pkey', 'p', ARRAY['geo_resource_eic']::text[], NULL::text),
            ('power_plant_name_matches', 'smard_match_score_range_check', 'c', NULL::text[], 'match_score >= 0.0::double precision AND match_score <= 100.0::double precision'),
            ('power_plant_name_matches', 'smard_runner_up_score_range_check', 'c', NULL::text[], 'runner_up_score IS NULL OR runner_up_score >= 0.0::double precision AND runner_up_score <= match_score'),
            ('power_plant_name_matches', 'smard_candidate_count_check', 'c', NULL::text[], 'candidate_count >= 0'),
            (
                'power_plant_name_matches',
                'smard_candidate_payload_check',
                'c',
                NULL::text[],
                'candidate_count = 0 AND proposed_smard_kraftwerk_raw IS NULL AND proposed_smard_kraftwerk_display IS NULL AND proposed_smard_kraftwerk_norm IS NULL AND match_score = 0.0::double precision AND runner_up_score IS NULL OR candidate_count >= 1 AND proposed_smard_kraftwerk_raw IS NOT NULL AND proposed_smard_kraftwerk_display IS NOT NULL AND proposed_smard_kraftwerk_norm IS NOT NULL'
            ),
            ('power_plant_name_match_reviews', 'power_plant_name_match_reviews_pkey', 'p', ARRAY['geo_resource_eic']::text[], NULL::text),
            ('power_plant_name_match_reviews', 'smard_match_review_decision_check', 'c', NULL::text[], 'is_accepted = (accepted_smard_kraftwerk_raw IS NOT NULL)'),
            ('power_plant_name_match_reviews', 'smard_match_review_eic_nonempty_check', 'c', NULL::text[], 'btrim(geo_resource_eic) <> ''''::text'),
            ('power_plant_name_match_reviews', 'smard_match_review_proposal_nonempty_check', 'c', NULL::text[], 'btrim(reviewed_proposed_smard_kraftwerk_raw) <> ''''::text'),
            ('power_plant_name_match_reviews', 'smard_match_review_acceptance_nonempty_check', 'c', NULL::text[], 'accepted_smard_kraftwerk_raw IS NULL OR btrim(accepted_smard_kraftwerk_raw) <> ''''::text'),
            ('power_plant_name_match_reviews', 'smard_match_review_reviewer_nonempty_check', 'c', NULL::text[], 'btrim(reviewed_by) <> ''''::text'),
            ('power_plant_name_match_reviews', 'smard_match_review_note_nonempty_check', 'c', NULL::text[], 'btrim(review_note) <> ''''::text')
    ), actual_constraints AS (
        SELECT
            relation.relname::text AS table_name,
            constraint_row.conname::text AS constraint_name,
            constraint_row.contype::text AS constraint_type,
            CASE
                WHEN constraint_row.contype = 'p' THEN (
                    SELECT array_agg(
                        attribute.attname::text
                        ORDER BY key_column.ordinality
                    )
                    FROM unnest(constraint_row.conkey)
                        WITH ORDINALITY AS key_column(attnum, ordinality)
                    JOIN pg_attribute AS attribute
                      ON attribute.attrelid = constraint_row.conrelid
                     AND attribute.attnum = key_column.attnum
                )
                ELSE NULL::text[]
            END AS key_columns,
            CASE
                WHEN constraint_row.contype = 'c' THEN pg_get_expr(
                    constraint_row.conbin,
                    constraint_row.conrelid,
                    true
                )
                ELSE NULL::text
            END AS check_expression,
            constraint_row.convalidated AS is_validated,
            constraint_row.condeferrable AS is_deferrable,
            constraint_row.condeferred AS is_deferred,
            constraint_row.connoinherit AS is_no_inherit
        FROM pg_constraint AS constraint_row
        JOIN pg_class AS relation
          ON relation.oid = constraint_row.conrelid
        JOIN pg_namespace AS namespace
          ON namespace.oid = relation.relnamespace
        WHERE namespace.nspname = 'smard'
          AND relation.relname IN (
              'power_plant_name_matches',
              'power_plant_name_match_reviews'
          )
          AND constraint_row.contype IN ('p', 'c', 'u', 'f', 'x')
    )
    SELECT count(*)
    INTO deviation_count
    FROM expected_constraints AS expected
    FULL JOIN actual_constraints AS actual
      USING (table_name, constraint_name)
    WHERE actual.constraint_type IS DISTINCT FROM expected.constraint_type
       OR actual.key_columns IS DISTINCT FROM expected.key_columns
       OR regexp_replace(
              lower(coalesce(actual.check_expression, '')),
              '[[:space:]()]',
              '',
              'g'
          ) IS DISTINCT FROM regexp_replace(
              lower(coalesce(expected.check_expression, '')),
              '[[:space:]()]',
              '',
              'g'
          )
       OR actual.is_validated IS DISTINCT FROM true
       OR actual.is_deferrable IS DISTINCT FROM false
       OR actual.is_deferred IS DISTINCT FROM false
       OR actual.is_no_inherit
            IS DISTINCT FROM (expected.constraint_type = 'p');

    IF deviation_count <> 0 THEN
        RAISE EXCEPTION
            'SMARD matching tables have % deviations from their exact primary-key and check-constraint contract.',
            deviation_count;
    END IF;
END
$bootstrap$;

CREATE INDEX IF NOT EXISTS smard_power_plant_name_matches_proposed_raw_idx
    ON smard.power_plant_name_matches (proposed_smard_kraftwerk_raw);

CREATE INDEX IF NOT EXISTS smard_power_plant_name_match_reviews_accepted_raw_idx
    ON smard.power_plant_name_match_reviews (accepted_smard_kraftwerk_raw)
    WHERE is_accepted;

DO $bootstrap$
DECLARE
    deviation_count integer;
BEGIN
    WITH expected_indexes(
        table_name,
        index_name,
        is_unique,
        is_primary,
        index_definition
    ) AS (
        VALUES
            (
                'power_plant_name_matches',
                'power_plant_name_matches_pkey',
                true,
                true,
                'CREATE UNIQUE INDEX power_plant_name_matches_pkey ON smard.power_plant_name_matches USING btree (geo_resource_eic)'
            ),
            (
                'power_plant_name_matches',
                'smard_power_plant_name_matches_proposed_raw_idx',
                false,
                false,
                'CREATE INDEX smard_power_plant_name_matches_proposed_raw_idx ON smard.power_plant_name_matches USING btree (proposed_smard_kraftwerk_raw)'
            ),
            (
                'power_plant_name_match_reviews',
                'power_plant_name_match_reviews_pkey',
                true,
                true,
                'CREATE UNIQUE INDEX power_plant_name_match_reviews_pkey ON smard.power_plant_name_match_reviews USING btree (geo_resource_eic)'
            ),
            (
                'power_plant_name_match_reviews',
                'smard_power_plant_name_match_reviews_accepted_raw_idx',
                false,
                false,
                'CREATE INDEX smard_power_plant_name_match_reviews_accepted_raw_idx ON smard.power_plant_name_match_reviews USING btree (accepted_smard_kraftwerk_raw) WHERE is_accepted'
            )
    ), actual_indexes AS (
        SELECT
            table_relation.relname::text AS table_name,
            index_relation.relname::text AS index_name,
            index_row.indisunique AS is_unique,
            index_row.indisprimary AS is_primary,
            index_row.indisvalid AS is_valid,
            index_row.indisready AS is_ready,
            index_row.indislive AS is_live,
            pg_get_indexdef(index_relation.oid) AS index_definition
        FROM pg_index AS index_row
        JOIN pg_class AS index_relation
          ON index_relation.oid = index_row.indexrelid
        JOIN pg_class AS table_relation
          ON table_relation.oid = index_row.indrelid
        JOIN pg_namespace AS namespace
          ON namespace.oid = table_relation.relnamespace
        WHERE namespace.nspname = 'smard'
          AND table_relation.relname IN (
              'power_plant_name_matches',
              'power_plant_name_match_reviews'
          )
    )
    SELECT count(*)
    INTO deviation_count
    FROM expected_indexes AS expected
    FULL JOIN actual_indexes AS actual
      USING (table_name, index_name)
    WHERE actual.is_unique IS DISTINCT FROM expected.is_unique
       OR actual.is_primary IS DISTINCT FROM expected.is_primary
       OR actual.is_valid IS DISTINCT FROM true
       OR actual.is_ready IS DISTINCT FROM true
       OR actual.is_live IS DISTINCT FROM true
       OR regexp_replace(
              lower(coalesce(actual.index_definition, '')),
              '[[:space:]()]',
              '',
              'g'
          ) IS DISTINCT FROM regexp_replace(
              lower(coalesce(expected.index_definition, '')),
              '[[:space:]()]',
              '',
              'g'
          );

    IF deviation_count <> 0 THEN
        RAISE EXCEPTION
            'SMARD matching tables have % deviations from their exact index contract.',
            deviation_count;
    END IF;

    IF to_regclass('smard.accepted_power_plant_name_matches') IS NULL THEN
        EXECUTE $view$
            CREATE VIEW smard.accepted_power_plant_name_matches AS
            SELECT
                evidence.geo_resource_eic,
                evidence.geo_resource_name,
                evidence.geo_resource_name_norm,
                reviews.accepted_smard_kraftwerk_raw
                    AS smard_kraftwerk_raw,
                evidence.proposed_smard_kraftwerk_raw,
                evidence.proposed_smard_kraftwerk_display,
                evidence.proposed_smard_kraftwerk_norm,
                evidence.match_score,
                evidence.runner_up_score,
                evidence.score_margin,
                evidence.candidate_count,
                evidence.name_is_ambiguous,
                evidence.accepted_by_policy,
                reviews.reviewed_proposed_smard_kraftwerk_raw,
                reviews.accepted_smard_kraftwerk_raw,
                reviews.is_accepted,
                reviews.reviewed_by,
                reviews.reviewed_at,
                reviews.review_note,
                (
                    reviews.accepted_smard_kraftwerk_raw
                    IS DISTINCT FROM evidence.proposed_smard_kraftwerk_raw
                ) AS match_was_overridden
            FROM smard.power_plant_name_matches AS evidence
            JOIN smard.power_plant_name_match_reviews AS reviews
              ON reviews.geo_resource_eic = evidence.geo_resource_eic
             AND reviews.reviewed_proposed_smard_kraftwerk_raw
                    = evidence.proposed_smard_kraftwerk_raw
            WHERE reviews.is_accepted
              AND reviews.accepted_smard_kraftwerk_raw IS NOT NULL
        $view$;
    END IF;

    IF (
        SELECT relation.relkind
        FROM pg_class AS relation
        WHERE relation.oid =
            'smard.accepted_power_plant_name_matches'::regclass
    ) <> 'v' THEN
        RAISE EXCEPTION
            'smard.accepted_power_plant_name_matches has an incompatible relation kind.';
    END IF;

    WITH expected_columns(
        ordinal_position,
        column_name,
        data_type
    ) AS (
        VALUES
            (1, 'geo_resource_eic', 'text'),
            (2, 'geo_resource_name', 'text'),
            (3, 'geo_resource_name_norm', 'text'),
            (4, 'smard_kraftwerk_raw', 'text'),
            (5, 'proposed_smard_kraftwerk_raw', 'text'),
            (6, 'proposed_smard_kraftwerk_display', 'text'),
            (7, 'proposed_smard_kraftwerk_norm', 'text'),
            (8, 'match_score', 'double precision'),
            (9, 'runner_up_score', 'double precision'),
            (10, 'score_margin', 'double precision'),
            (11, 'candidate_count', 'integer'),
            (12, 'name_is_ambiguous', 'boolean'),
            (13, 'accepted_by_policy', 'boolean'),
            (14, 'reviewed_proposed_smard_kraftwerk_raw', 'text'),
            (15, 'accepted_smard_kraftwerk_raw', 'text'),
            (16, 'is_accepted', 'boolean'),
            (17, 'reviewed_by', 'text'),
            (18, 'reviewed_at', 'timestamp with time zone'),
            (19, 'review_note', 'text'),
            (20, 'match_was_overridden', 'boolean')
    ), actual_columns AS (
        SELECT
            attribute.attnum::integer AS ordinal_position,
            attribute.attname::text AS column_name,
            format_type(attribute.atttypid, attribute.atttypmod) AS data_type
        FROM pg_attribute AS attribute
        WHERE attribute.attrelid =
            'smard.accepted_power_plant_name_matches'::regclass
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    )
    SELECT count(*)
    INTO deviation_count
    FROM expected_columns AS expected
    FULL JOIN actual_columns AS actual USING (ordinal_position)
    WHERE actual.column_name IS DISTINCT FROM expected.column_name
       OR actual.data_type IS DISTINCT FROM expected.data_type;

    IF deviation_count <> 0 THEN
        RAISE EXCEPTION
            'SMARD accepted-match view has % deviations from its exact column contract.',
            deviation_count;
    END IF;

    IF regexp_replace(
           lower(pg_get_viewdef(
               'smard.accepted_power_plant_name_matches'::regclass,
               true
           )),
           '[[:space:]();]',
           '',
           'g'
       ) IS DISTINCT FROM regexp_replace(
           lower(
               'SELECT evidence.geo_resource_eic,
                   evidence.geo_resource_name,
                   evidence.geo_resource_name_norm,
                   reviews.accepted_smard_kraftwerk_raw AS smard_kraftwerk_raw,
                   evidence.proposed_smard_kraftwerk_raw,
                   evidence.proposed_smard_kraftwerk_display,
                   evidence.proposed_smard_kraftwerk_norm,
                   evidence.match_score,
                   evidence.runner_up_score,
                   evidence.score_margin,
                   evidence.candidate_count,
                   evidence.name_is_ambiguous,
                   evidence.accepted_by_policy,
                   reviews.reviewed_proposed_smard_kraftwerk_raw,
                   reviews.accepted_smard_kraftwerk_raw,
                   reviews.is_accepted,
                   reviews.reviewed_by,
                   reviews.reviewed_at,
                   reviews.review_note,
                   reviews.accepted_smard_kraftwerk_raw IS DISTINCT FROM evidence.proposed_smard_kraftwerk_raw AS match_was_overridden
                FROM smard.power_plant_name_matches evidence
                JOIN smard.power_plant_name_match_reviews reviews
                  ON reviews.geo_resource_eic = evidence.geo_resource_eic
                 AND reviews.reviewed_proposed_smard_kraftwerk_raw = evidence.proposed_smard_kraftwerk_raw
                WHERE reviews.is_accepted
                  AND reviews.accepted_smard_kraftwerk_raw IS NOT NULL'
           ),
           '[[:space:]();]',
           '',
           'g'
       ) THEN
        RAISE EXCEPTION
            'smard.accepted_power_plant_name_matches has an incompatible view definition.';
    END IF;
END
$bootstrap$;

COMMENT ON TABLE smard.power_plant_name_matches IS
    'SMARD fuzzy-match evidence. Python writes the first nine columns; PostgreSQL generates diagnostics. No score activates a downstream match without a current manual review.';
COMMENT ON COLUMN smard.power_plant_name_matches.accepted_by_policy IS
    'Conservative evidence diagnostic: score >= 90, one raw candidate, and runner-up margin >= 5. This flag never activates a match by itself.';
COMMENT ON COLUMN smard.power_plant_name_matches.requires_manual_review IS
    'Always true in the evidence relation because every active SMARD mapping requires an explicit persisted review.';
COMMENT ON TABLE smard.power_plant_name_match_reviews IS
    'Persisted manual SMARD decisions. reviewed_proposed_smard_kraftwerk_raw binds the decision to the proposal that was inspected; accepted_smard_kraftwerk_raw may record a corrected source plant.';
COMMENT ON COLUMN smard.power_plant_name_match_reviews.accepted_smard_kraftwerk_raw IS
    'Explicitly accepted SMARD source plant, possibly correcting the fuzzy proposal; NULL records rejection.';
COMMENT ON VIEW smard.accepted_power_plant_name_matches IS
    'Only current, explicitly accepted manual SMARD decisions. match_score describes the fuzzy proposal and is not a quality score for a corrected accepted plant.';
