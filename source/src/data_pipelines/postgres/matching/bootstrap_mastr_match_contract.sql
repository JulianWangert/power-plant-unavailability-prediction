-- geo.mastr_name_matches
-- Canonical, idempotent current-schema bootstrap; incompatible relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS geo;

CREATE TABLE IF NOT EXISTS geo.mastr_name_matches (
    entsoe_rowid text,
    entsoe_mrid text NOT NULL,
    entsoe_long_name text,
    entsoe_display_name text,
    selected_entsoe_name text,
    selected_source_column text,
    mastr_rowid text,
    mastr_einheit_id text,
    mastr_name text,
    match_score numeric,
    long_name_score text,
    display_name_score text,
    accepted_by_policy numeric,
    proposed_mastr_rowid bigint,
    proposed_mastr_einheit_id text,
    proposed_mastr_name text,
    candidate_count integer,
    name_is_ambiguous boolean,
    location_consistent boolean,
    fuel_consistent boolean,
    capacity_consistent boolean,
    capacity_difference_ratio double precision,
    decision_reason text,
    requires_manual_review boolean,
    CONSTRAINT pk_geo_mastr_name_matches PRIMARY KEY (entsoe_mrid)
);

DO $contract$
DECLARE
    actual_relation_kind "char";
    actual_persistence "char";
    actual_row_security boolean;
    actual_force_row_security boolean;
    deviation_count integer;
BEGIN
    SELECT
        relation.relkind,
        relation.relpersistence,
        relation.relrowsecurity,
        relation.relforcerowsecurity
    INTO
        actual_relation_kind,
        actual_persistence,
        actual_row_security,
        actual_force_row_security
    FROM pg_class AS relation
    JOIN pg_namespace AS relation_schema
      ON relation_schema.oid = relation.relnamespace
    WHERE relation_schema.nspname = 'geo'
      AND relation.relname = 'mastr_name_matches';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char"
       OR actual_persistence IS DISTINCT FROM 'p'::"char"
       OR actual_row_security IS DISTINCT FROM false
       OR actual_force_row_security IS DISTINCT FROM false THEN
        RAISE EXCEPTION
            'geo.mastr_name_matches must be a permanent ordinary table without row-level security; found relkind=%, persistence=%, row_security=%, force_row_security=%.',
            actual_relation_kind,
            actual_persistence,
            actual_row_security,
            actual_force_row_security;
    END IF;

    WITH expected_columns(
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
            (1, 'entsoe_rowid', 'text', false, false, false, true, NULL::text),
            (2, 'entsoe_mrid', 'text', true, false, false, true, NULL::text),
            (3, 'entsoe_long_name', 'text', false, false, false, true, NULL::text),
            (4, 'entsoe_display_name', 'text', false, false, false, true, NULL::text),
            (5, 'selected_entsoe_name', 'text', false, false, false, true, NULL::text),
            (6, 'selected_source_column', 'text', false, false, false, true, NULL::text),
            (7, 'mastr_rowid', 'text', false, false, false, true, NULL::text),
            (8, 'mastr_einheit_id', 'text', false, false, false, true, NULL::text),
            (9, 'mastr_name', 'text', false, false, false, true, NULL::text),
            (10, 'match_score', 'numeric', false, false, false, true, NULL::text),
            (11, 'long_name_score', 'text', false, false, false, true, NULL::text),
            (12, 'display_name_score', 'text', false, false, false, true, NULL::text),
            (13, 'accepted_by_policy', 'numeric', false, false, false, true, NULL::text),
            (14, 'proposed_mastr_rowid', 'bigint', false, false, false, true, NULL::text),
            (15, 'proposed_mastr_einheit_id', 'text', false, false, false, true, NULL::text),
            (16, 'proposed_mastr_name', 'text', false, false, false, true, NULL::text),
            (17, 'candidate_count', 'integer', false, false, false, true, NULL::text),
            (18, 'name_is_ambiguous', 'boolean', false, false, false, true, NULL::text),
            (19, 'location_consistent', 'boolean', false, false, false, true, NULL::text),
            (20, 'fuel_consistent', 'boolean', false, false, false, true, NULL::text),
            (21, 'capacity_consistent', 'boolean', false, false, false, true, NULL::text),
            (22, 'capacity_difference_ratio', 'double precision', false, false, false, true, NULL::text),
            (23, 'decision_reason', 'text', false, false, false, true, NULL::text),
            (24, 'requires_manual_review', 'boolean', false, false, false, true, NULL::text)
    ), actual_columns AS (
        SELECT
            attribute.attnum::integer AS ordinal_position,
            attribute.attname::text AS column_name,
            pg_catalog.format_type(attribute.atttypid, attribute.atttypmod)
                AS data_type,
            attribute.attnotnull AS is_not_null,
            attribute.attgenerated = 's' AS is_generated,
            attribute.attidentity <> '' AS is_identity,
            attribute.attcollation = type_record.typcollation
                AS uses_default_collation,
            pg_get_expr(
                default_record.adbin,
                default_record.adrelid,
                true
            ) AS stored_expression
        FROM pg_attribute AS attribute
        JOIN pg_type AS type_record
          ON type_record.oid = attribute.atttypid
        LEFT JOIN pg_attrdef AS default_record
          ON default_record.adrelid = attribute.attrelid
         AND default_record.adnum = attribute.attnum
        WHERE attribute.attrelid = 'geo.mastr_name_matches'::regclass
          AND attribute.attnum > 0
          AND NOT attribute.attisdropped
    )
    SELECT count(*)
    INTO deviation_count
    FROM expected_columns AS expected
    FULL JOIN actual_columns AS actual USING (ordinal_position)
    WHERE actual.column_name IS DISTINCT FROM expected.column_name
       OR actual.data_type IS DISTINCT FROM expected.data_type
       OR actual.is_not_null IS DISTINCT FROM expected.is_not_null
       OR actual.is_generated IS DISTINCT FROM expected.is_generated
       OR actual.is_identity IS DISTINCT FROM expected.is_identity
       OR actual.uses_default_collation
            IS DISTINCT FROM expected.uses_default_collation
       OR actual.stored_expression IS DISTINCT FROM expected.stored_expression;

    IF deviation_count <> 0 THEN
        RAISE EXCEPTION
            'geo.mastr_name_matches has % deviations from its exact 24-column, nullability, default, identity, generated-expression, or collation contract.',
            deviation_count;
    END IF;

    WITH expected_constraints(
        constraint_name,
        constraint_type,
        key_columns
    ) AS (
        VALUES
            (
                'pk_geo_mastr_name_matches',
                'p',
                ARRAY['entsoe_mrid']::text[]
            )
    ), actual_constraints AS (
        SELECT
            constraint_record.conname::text AS constraint_name,
            constraint_record.contype::text AS constraint_type,
            ARRAY(
                SELECT attribute.attname::text
                FROM unnest(constraint_record.conkey)
                    WITH ORDINALITY AS key_column(attnum, ordinality)
                JOIN pg_attribute AS attribute
                  ON attribute.attrelid = constraint_record.conrelid
                 AND attribute.attnum = key_column.attnum
                ORDER BY key_column.ordinality
            ) AS key_columns,
            constraint_record.convalidated AS is_validated,
            constraint_record.condeferrable AS is_deferrable,
            constraint_record.condeferred AS is_deferred,
            constraint_record.connoinherit AS is_no_inherit
        FROM pg_constraint AS constraint_record
        WHERE constraint_record.conrelid = 'geo.mastr_name_matches'::regclass
          AND constraint_record.contype IN ('p', 'c', 'u', 'f', 'x')
    )
    SELECT count(*)
    INTO deviation_count
    FROM expected_constraints AS expected
    FULL JOIN actual_constraints AS actual USING (constraint_name)
    WHERE actual.constraint_type IS DISTINCT FROM expected.constraint_type
       OR actual.key_columns IS DISTINCT FROM expected.key_columns
       OR actual.is_validated IS DISTINCT FROM true
       OR actual.is_deferrable IS DISTINCT FROM false
       OR actual.is_deferred IS DISTINCT FROM false
       OR actual.is_no_inherit IS DISTINCT FROM true;

    IF deviation_count <> 0 THEN
        RAISE EXCEPTION
            'geo.mastr_name_matches has % deviations from its exact primary-key contract.',
            deviation_count;
    END IF;
END
$contract$;

DO $index_contract$
DECLARE
    deviation_count integer;
BEGIN
    WITH expected_indexes(
        index_name,
        index_columns,
        access_method,
        is_unique,
        is_primary,
        index_definition
    ) AS (
        VALUES
            (
                'pk_geo_mastr_name_matches',
                ARRAY['entsoe_mrid']::text[],
                'btree'::name,
                true,
                true,
                'CREATE UNIQUE INDEX pk_geo_mastr_name_matches ON geo.mastr_name_matches USING btree (entsoe_mrid)'
            )
    ), actual_indexes AS (
        SELECT
            index_relation.relname::text AS index_name,
            ARRAY(
                SELECT attribute.attname::text
                FROM unnest(index_record.indkey::smallint[])
                    WITH ORDINALITY AS key_column(attnum, ordinality)
                JOIN pg_attribute AS attribute
                  ON attribute.attrelid = index_record.indrelid
                 AND attribute.attnum = key_column.attnum
                ORDER BY key_column.ordinality
            ) AS index_columns,
            access_method.amname AS access_method,
            index_record.indisunique AS is_unique,
            index_record.indisprimary AS is_primary,
            index_record.indisvalid AS is_valid,
            index_record.indisready AS is_ready,
            index_record.indislive AS is_live,
            index_record.indpred IS NOT NULL AS has_predicate,
            index_record.indexprs IS NOT NULL AS has_expression,
            pg_get_indexdef(index_relation.oid) AS index_definition
        FROM pg_index AS index_record
        JOIN pg_class AS index_relation
          ON index_relation.oid = index_record.indexrelid
        JOIN pg_am AS access_method
          ON access_method.oid = index_relation.relam
        WHERE index_record.indrelid = 'geo.mastr_name_matches'::regclass
    )
    SELECT count(*)
    INTO deviation_count
    FROM expected_indexes AS expected
    FULL JOIN actual_indexes AS actual USING (index_name)
    WHERE actual.index_columns IS DISTINCT FROM expected.index_columns
       OR actual.access_method IS DISTINCT FROM expected.access_method
       OR actual.is_unique IS DISTINCT FROM expected.is_unique
       OR actual.is_primary IS DISTINCT FROM expected.is_primary
       OR actual.is_valid IS DISTINCT FROM true
       OR actual.is_ready IS DISTINCT FROM true
       OR actual.is_live IS DISTINCT FROM true
       OR actual.has_predicate IS DISTINCT FROM false
       OR actual.has_expression IS DISTINCT FROM false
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
            'geo.mastr_name_matches has % deviations from its exact index contract.',
            deviation_count;
    END IF;
END
$index_contract$;

COMMENT ON TABLE geo.mastr_name_matches IS
    'Deterministic ENTSO-E-to-MaStR proposals; active mastr_einheit_id is populated only for evidence-accepted matches.';
COMMENT ON COLUMN geo.mastr_name_matches.accepted_by_policy IS
    'One when the deterministic name and source-context policy accepts the proposed MaStR unit; zero otherwise.';
COMMENT ON COLUMN geo.mastr_name_matches.proposed_mastr_einheit_id IS
    'Best deterministic candidate, retained for review even when the active match is rejected.';
COMMENT ON COLUMN geo.mastr_name_matches.requires_manual_review IS
    'True when name ambiguity, a weak score, or conflicting source context prevents automatic use.';

COMMIT;
