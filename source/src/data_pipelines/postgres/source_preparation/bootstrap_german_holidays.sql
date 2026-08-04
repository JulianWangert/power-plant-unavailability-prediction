-- ref.german_holidays
-- Canonical German-holiday source-table bootstrap; incompatible relations fail closed.

BEGIN;

CREATE SCHEMA IF NOT EXISTS ref;

CREATE TABLE IF NOT EXISTS ref.german_holidays (
    holiday_date date NOT NULL,
    holiday_name text NOT NULL,
    holiday_type text,
    scope text,
    state_code character varying(2) NOT NULL,
    bundesland text,
    CONSTRAINT pk_ref_german_holidays
        PRIMARY KEY (holiday_date, holiday_name, state_code)
);

DO $contract$
DECLARE
    actual_relation_kind "char";
    actual_columns text[];
    actual_primary_key text[];
BEGIN
    SELECT relation.relkind
    INTO actual_relation_kind
    FROM pg_class AS relation
    JOIN pg_namespace AS relation_schema
      ON relation_schema.oid = relation.relnamespace
    WHERE relation_schema.nspname = 'ref'
      AND relation.relname = 'german_holidays';

    IF actual_relation_kind IS DISTINCT FROM 'r'::"char" THEN
        RAISE EXCEPTION
            'ref.german_holidays must be an ordinary table, found relkind %.',
            actual_relation_kind;
    END IF;

    SELECT array_agg(
        format(
            '%s:%s:%s',
            attribute.attname,
            pg_catalog.format_type(attribute.atttypid, attribute.atttypmod),
            CASE WHEN attribute.attnotnull THEN 'NO' ELSE 'YES' END
        )
        ORDER BY attribute.attnum
    )
    INTO actual_columns
    FROM pg_attribute AS attribute
    WHERE attribute.attrelid = 'ref.german_holidays'::regclass
      AND attribute.attnum > 0
      AND NOT attribute.attisdropped;

    IF actual_columns IS DISTINCT FROM ARRAY[
        'holiday_date:date:NO',
        'holiday_name:text:NO',
        'holiday_type:text:YES',
        'scope:text:YES',
        'state_code:character varying(2):NO',
        'bundesland:text:YES'
    ]::text[] THEN
        RAISE EXCEPTION
            'ref.german_holidays column contract mismatch: %',
            actual_columns;
    END IF;

    SELECT array_agg(attribute.attname ORDER BY key_column.ordinality)
    INTO actual_primary_key
    FROM pg_constraint AS constraint_record
    CROSS JOIN LATERAL unnest(constraint_record.conkey)
        WITH ORDINALITY AS key_column(attnum, ordinality)
    JOIN pg_attribute AS attribute
      ON attribute.attrelid = constraint_record.conrelid
     AND attribute.attnum = key_column.attnum
    WHERE constraint_record.conrelid = 'ref.german_holidays'::regclass
      AND constraint_record.contype = 'p';

    IF actual_primary_key IS DISTINCT FROM
            ARRAY['holiday_date', 'holiday_name', 'state_code']::text[] THEN
        RAISE EXCEPTION
            'ref.german_holidays primary-key contract mismatch: %',
            actual_primary_key;
    END IF;
END
$contract$;

COMMENT ON TABLE ref.german_holidays IS
    'German holiday calendar by date, scope, and federal state.';

COMMIT;
